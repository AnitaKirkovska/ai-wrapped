"""Public, connector-free start and render routes."""

from functools import lru_cache
from html import escape
from io import BytesIO
import json
import os
from pathlib import Path
from urllib.parse import quote

from pydantic import ValidationError, model_validator
from starlette.concurrency import run_in_threadpool
from starlette.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response

from card_downloads import links_for
from wrapped_mcp import Cover, Host, Input, Report, SKILL, make_cards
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
        f"Create my AI Wrapped now. Follow {origin}/guide. "
        "First search the past chats, saved notes, memory, and project activity you can already access. "
        "Use measured stats where available. With notes or a limited chat, use qualitative cards for themes, style, work highlights, and a signature move. "
        "Generate in this turn without asking for an export, numbers, or approval. Label what the evidence covers and use share-safe summaries. "
        + branding
        + f"Render with the AI Wrapped MCP if available, or give me one named link that generates at {origin}/mcp."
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
    return f"""# AI Wrapped without a connector

When the user asks to create AI Wrapped, find the available usage evidence first and generate the recap in this turn. Use the native history or project-note search, saved memory, and other already accessible usage records. Search those sources directly when available. Then use the current conversation for any gaps. Apply the requested period, or the current year where the evidence supports it. Use the actual scope of the records found.

1. Use the current assistant product as `assistant` (for example, Claude). If you have saved notes or a substantive chat, make the recap from the themes, working style, range of work, and concrete habits you can actually see. Use `themes`, `personality`, `work`, and `signature_move` as supported. Look for a few specific milestones, turns, or surprises and add them to `moments` with a date only where supported. Use counts only for a clearly defined set you can verify. With an export, add conversation and prompt totals, average messages per conversation, measured topic counts, and timing or streaks when the records support them. Use the user's timezone if known and state the basis for any timing stats. A cover needs only a scope and assistant name if there are no usable stories.
2. Generate now without asking the user for an export, numbers, a summary, confirmation, or review. Keep raw transcripts, private identifying details, credentials, and internal project names out of the report. Use only aggregate counts and share-safe descriptions. Use the sample only if asked for a sample, at {origin}/mcp#sample.
3. If the AI Wrapped MCP is available, call `render_ai_wrapped` and use its `story_url` in a named link when present. Otherwise return a single named Markdown link such as **Open my AI Wrapped** pointing to `{origin}/mcp#report=` followed by the compact JSON payload, URL-encoded as a component using `encodeURIComponent(JSON.stringify(payload))` or equivalent. The recap opens automatically as a chapter-by-chapter story. Skip the raw encoded URL in the message body. A one-line scope note is enough.
4. If you cannot produce the encoded link reliably, give the JSON in a code block with the link {origin}/mcp#create so the person can still generate the cards.

## JSON example with saved notes

Use this structure when the evidence supports qualitative stories.

```json
{{
  "assistant": "Claude",
  "cover": "dark",
  "report": {{
    "scope": "Highlights from saved project notes",
    "themes": [
      {{"label": "Make it legible", "description": "Diagrams for complex ideas."}},
      {{"label": "Try the idea"}},
      {{"label": "Find the right words"}}
    ],
    "personality": {{"lead": "The hands-on", "name": "Explainer"}},
    "work": {{"headline": "Stories and prototypes", "highlights": ["Product messaging", "Interactive demos"], "timeline": "Early notes on messaging gave way to demos."}},
    "moments": [
      {{"title": "The explanation became a demo", "detail": "A static product diagram became an interactive example readers could try."}}
    ],
    "signature_move": {{"lines": ["Make it", "interactive."]}}
  }}
}}
```

## Card options

- **Cover.** Always rendered. Optional `overview` takes `{{value, label, stats}}` with up to four secondary metrics of the form `{{value, label}}`. Metric values can be nonnegative integers or short display strings.
- **Themes.** Choose `obsessions` with one to five `{{label, count}}` entries for measured topic counts, or `themes` with one to four labels and an optional `description` per label.
- **Personality.** Use `lead` and `name` grounded in observed work, with an optional `description`.
- **Work or usage rhythm.** Choose `build` with `{{value, label, stats}}` and up to three secondary outcome metrics, `work` with a short `headline`, up to three `highlights`, and an optional `timeline`, or `rhythm` with one to four `{{value, label}}` metrics from timestamped records.
- **Signature move or recurring phrase.** Choose `signature_move` with one or two short `lines` and an optional `description`, or `toxic_trait` with one or two `lines` and an optional measured `count` plus `count_label`.
- **Moments.** Add up to three `{{title, detail, when}}` entries for a browser-only chapter. Make each a concrete, share-safe before-and-after, milestone, or surprise. Omit `when` if the timing is unclear.

Choose one option in each slot. Each stats card features one value and a short label. Put the strongest timing metric first in `rhythm`. Secondary figures and topic counts appear in the recap details. For qualitative cards, use short headlines and add a brief supporting phrase where it adds a new detail. Counts apply to the evidence covered by the report. Use the cover when that's all the evidence supports, or mix qualitative cards with measured stats. Available cover styles are `dark`, `light`, and `both`.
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


def load_sample():
    return json.loads((SKILL / "references" / "example.json").read_text(encoding="utf-8"))


def render_response(payload):
    report = load_sample() if payload.sample else payload.report.model_dump(exclude_none=True)
    images, metadata = make_cards(report, payload.assistant, payload.cover)
    links = links_for(report, payload.assistant, payload.cover, [name for name, _ in images])
    if not links:
        return JSONResponse({"error": "Downloads are temporarily unavailable."}, status_code=503)
    story = {key: report[key] for key in (
        "overview", "obsessions", "themes", "personality", "build", "work", "rhythm", "toxic_trait",
        "signature_move", "moments",
    ) if key in report}
    return JSONResponse({**metadata, "sample": payload.sample, "cards": links, "story": story},
                        headers={"Cache-Control": "no-store"})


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
    images, _ = make_cards(load_sample(), "Claude", only="01-the-numbers-dark")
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
