"""Public, connector-free start and render routes."""

from functools import lru_cache
from html import escape
from io import BytesIO
import os
from pathlib import Path
from urllib.parse import quote

from pydantic import ValidationError, model_validator
from starlette.concurrency import run_in_threadpool
from starlette.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response

from card_downloads import links_for, story_url
from wrapped_mcp import Cover, Host, Input, Report, load_sample, make_cards
from render import PRESETS, render_icon, select_icon

WEB = Path(__file__).with_name("web")
PUBLIC_ORIGIN = "https://ai-wrapped-mcp.vercel.app"
MAX_REQUEST = 65536
LAUNCHERS = (
    ("claude", "https://claude.ai/new", "q"),
    ("claude-code", "https://claude.ai/code/new", "q"),
    ("chatgpt", "https://chatgpt.com/", None),
    ("codex", "https://chatgpt.com/codex", None),
    ("gemini", "https://gemini.google.com/app", None),
    ("grok-bot", "https://cursor.com/grok-bot/link/v1/prompt", "text"),
    ("mistral", "https://chat.mistral.ai/", None),
    ("meta-muse", "https://muse.ai/", None),
)
BOW_LOGOS = (
    ("claude", "loop-left", .49), ("gemini", "loop-right", .49),
    ("codex", "loop-left", .27), ("chatgpt", "loop-right", .27),
    ("grok-bot", "tail-left", .70), ("mistral", "tail-right", .70),
    ("meta-muse", "tail-left", .96), ("claude-code", "tail-right", .96),
)


def public_origin():
    return os.environ.get("AI_WRAPPED_PUBLIC_URL", PUBLIC_ORIGIN).rstrip("/")


def starter_prompt(assistant=None):
    origin = public_origin()
    branding = f"Use {assistant} as the assistant name on the cover. " if assistant else ""
    return (
        f"Make my AI Wrapped: what have you picked up about me? Follow {origin}/guide. "
        "Use the memory, saved notes, or chat you can access. Make a few short, share-safe cards in your own voice. "
        "Generate now without asking me for more data. "
        + branding
        + "Show the finished cards inline when your chat supports it, followed by an optional Watch the animated cards link."
    )


def assistant_options():
    options = []
    for identifier, url, parameter in LAUNCHERS:
        name = PRESETS[identifier][0]
        prompt = starter_prompt(name)
        if parameter:
            href = escape(f"{url}?{parameter}={quote(prompt, safe='')}", quote=True)
            attributes = ""
        else:
            href = escape(url, quote=True)
            attributes = f' data-copy="{escape(prompt, quote=True)}"'
        options.append(
            f'<li><a class="assistant-option" href="{href}" target="_blank" rel="noopener noreferrer"'
            f'{attributes}><img class="assistant-logo" src="/assistant-icons/{identifier}.webp"'
            ' alt="" width="32" height="32" decoding="async">'
            f'<span>{escape(name)}</span></a></li>'
        )
    prompt = escape(starter_prompt(), quote=True)
    options.append(
        f'<li><button class="assistant-option" type="button" data-copy="{prompt}">'
        '<span class="assistant-logo terminal-logo" aria-hidden="true">&gt;_</span>'
        '<span>Other or local assistant</span></button></li>'
    )
    return "\n".join(options)


def bow_logos():
    return "\n".join(
        f'<img class="bow-logo" src="/assistant-icons/{assistant}.webp" alt=""'
        f' width="54" height="54" data-ribbon="{ribbon}" data-stop="{stop}" decoding="async">'
        for assistant, ribbon, stop in BOW_LOGOS
    )


def guide_text():
    origin = public_origin()
    return f"""# AI Wrapped

Make a short recap of what you have picked up about the user. Use accessible saved memory, notes, and this conversation. Search past chats if the host already offers access. Label what you could see and create the cards in this turn.

1. Use the current assistant product as `assistant`. Include `scope` and a `notes` list with up to four observations. Give each card one specific, share-safe detail from a real exchange, remembered preference, or working habit. Write in your own voice and use exact quotes only when the wording is available. If evidence is thin, use fewer cards or `"notes": []` for just the cover. Use measured stats only when requested and verifiable.
2. If the AI Wrapped MCP is available, call `render_ai_wrapped`. Present the images inline in order and put **Watch the animated cards** after the last card using `story_url`. If you can make an HTTP request and display images, POST the payload to `{origin}/render` as JSON and use the returned preview images inline. Use `story_url` for the optional link.
3. If your chat cannot render or embed images, provide **Open my AI Wrapped** linking to `{origin}/mcp#report=` followed by the URL-encoded compact JSON. When encoding is unavailable, provide the JSON and {origin}/mcp#create. Use {origin}/mcp#sample when the user asks for a sample.

## Example

```json
{{
  "assistant": "Claude",
  "cover": "dark",
  "report": {{
    "scope": "From saved project notes",
    "notes": [
      {{"title": "Your two settings", "lines": ["Make the idea bigger.", "Make the explanation shorter."], "layout": "pair"}}
    ]
  }}
}}
```

Each note takes a title up to 60 characters, one or two lines up to 90 characters each, an optional detail up to 120 characters, and an optional layout. Use `reveal` for setup followed by payoff, or `pair` to emphasize the first of two lines. The cover defaults to dark. Use `both` only when the user wants a light version too. See the [report format](https://github.com/AnitaKirkovska/ai-wrapped/blob/main/skills/ai-wrapped/references/report.md#report-input) for measured fields.
"""


async def guide(_request):
    return PlainTextResponse(guide_text(), media_type="text/markdown",
                             headers={"Cache-Control": "public, max-age=300"})


async def landing(request):
    accept = request.headers.get("accept", "")
    if "text/event-stream" in accept or request.headers.get("mcp-protocol-version"):
        return Response(status_code=405, headers={"Allow": "POST"})
    if "text/markdown" in accept:
        return await guide(request)
    prompt = starter_prompt()
    html = (WEB / "start.html").read_text(encoding="utf-8")
    html = html.replace("{{assistant_options}}", assistant_options())
    html = html.replace("{{bow_logos}}", bow_logos())
    html = html.replace("{{starter_prompt}}", escape(prompt))
    return HTMLResponse(html, headers={
        "Link": '</guide>; rel="alternate"; type="text/markdown"',
        "Referrer-Policy": "no-referrer",
        "X-Content-Type-Options": "nosniff",
    })


class BrowserReport(Input):
    assistant: Host
    cover: Cover = "dark"
    report: Report | None = None
    sample: bool = False

    @model_validator(mode="after")
    def choose_source(self):
        if self.sample == (self.report is not None):
            raise ValueError("Choose sample data or supply a report.")
        return self


def render_response(payload):
    report = load_sample() if payload.sample else payload.report.model_dump(exclude_none=True)
    images, metadata = make_cards(report, payload.assistant, payload.cover)
    links = links_for(report, payload.assistant, payload.cover, [name for name, _ in images])
    if not links:
        return JSONResponse({"error": "Downloads are temporarily unavailable."}, status_code=503)
    story = {key: report[key] for key in (
        "notes", "overview", "obsessions", "themes", "personality", "build", "work", "rhythm", "toxic_trait",
        "signature_move", "moments",
    ) if key in report}
    for card in links:
        card["preview_url"] = card["url"] + "?preview=1"
    return JSONResponse({
        **metadata, "sample": payload.sample, "cards": links, "story": story,
        "story_url": story_url(report, payload.assistant, payload.cover),
    }, headers={"Cache-Control": "no-store"})


async def browser_render(request):
    if request.headers.get("content-type", "").split(";")[0] != "application/json":
        return JSONResponse({"error": "Use the JSON report format."}, status_code=415)
    data = bytearray()
    async for part in request.stream():
        if len(data) + len(part) > MAX_REQUEST:
            return JSONResponse({"error": "The report is too large. Use a short aggregated summary."},
                                status_code=413)
        data.extend(part)
    try:
        payload = BrowserReport.model_validate_json(data)
    except ValidationError as exc:
        issue = exc.errors(include_url=False, include_context=False, include_input=False)[0]
        at = ".".join(str(key) for key in issue["loc"])
        message = f"{at}. {issue['msg']}" if at else issue["msg"]
        return JSONResponse({"error": message}, status_code=400)
    try:
        return await run_in_threadpool(render_response, payload)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)


@lru_cache(maxsize=1)
def sample_cover_bytes():
    images, _ = make_cards(load_sample(), "Claude", only="01-ai-has-notes-dark")
    with BytesIO() as output:
        images[0][1].resize((480, 600)).save(output, "WEBP", quality=88)
        return output.getvalue()


def sample_cover(_request):
    return Response(sample_cover_bytes(), media_type="image/webp",
                    headers={"Cache-Control": "public, max-age=86400"})


@lru_cache(maxsize=len(PRESETS))
def assistant_icon_bytes(identifier):
    name, *icons = PRESETS[identifier]
    artwork, _ = select_icon(name, icons, "dark", None)
    image = render_icon(artwork, name)
    image.thumbnail((72, 72))
    with BytesIO() as output:
        image.save(output, "WEBP", lossless=True)
        return output.getvalue()


def assistant_icon(request):
    identifier = request.path_params["assistant"]
    if identifier not in PRESETS:
        return Response(status_code=404)
    return Response(assistant_icon_bytes(identifier), media_type="image/webp",
                    headers={"Cache-Control": "public, max-age=86400"})
