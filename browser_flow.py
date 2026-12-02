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

WEB = Path(__file__).with_name("web")
PUBLIC_ORIGIN = "https://ai-wrapped-mcp.vercel.app"
MAX_REQUEST = 65536
LAUNCHERS = (
    ("Claude", "https://claude.ai/new", "q"),
    ("Claude Code", "https://claude.ai/code/new", "q"),
    ("ChatGPT", "https://chatgpt.com/", None),
    ("Codex", "https://chatgpt.com/codex", None),
    ("Gemini", "https://gemini.google.com/app", None),
    ("Grok Bot", "https://cursor.com/grok-bot/link/v1/prompt", "text"),
    ("Mistral", "https://chat.mistral.ai/", None),
    ("Meta Muse", "https://muse.ai/", None),
)


def public_origin():
    return os.environ.get("AI_WRAPPED_PUBLIC_URL", PUBLIC_ORIGIN).rstrip("/")


def starter_prompt(assistant=None):
    origin = public_origin()
    branding = f"Use {assistant} as the assistant name on the cover. " if assistant else ""
    return (
        f"Create my AI Wrapped now. Follow {origin}/guide. "
        "First search the past chats, saved notes, memory, and project activity you can already access. "
        "Use whatever verified evidence you find, even if it only covers this chat. "
        "Generate without asking me for numbers or approval. Use share-safe aggregates, omit unavailable counts, and label the actual scope. "
        + branding
        + f"Render with the AI Wrapped MCP if available, or give me one named link that generates at {origin}/mcp."
    )


def assistant_options():
    options = []
    for name, url, parameter in LAUNCHERS:
        prompt = starter_prompt(name)
        draft = "Opens app with a draft" if name == "Grok Bot" else "Opens with a draft"
        if parameter:
            href = escape(f"{url}?{parameter}={quote(prompt, safe='')}", quote=True)
            attributes = ""
            action = draft
        else:
            href = escape(url, quote=True)
            attributes = f' data-copy="{escape(prompt, quote=True)}"'
            action = "Copies prompt for pasting"
        options.append(
            f'<li><a class="assistant-option" href="{href}" target="_blank" rel="noopener noreferrer"'
            f'{attributes}><span>{escape(name)}</span><small>{action}</small></a></li>'
        )
    prompt = escape(starter_prompt(), quote=True)
    options.append(
        f'<li><button class="assistant-option" type="button" data-copy="{prompt}">'
        '<span>Other or local assistant</span><small>Copies prompt</small></button></li>'
    )
    return "\n".join(options)


def guide_text():
    origin = public_origin()
    return f"""# AI Wrapped without a connector

When the user asks to create AI Wrapped, find the available usage evidence first and generate the recap in this turn. Use the native history or project-note search, saved memory, and other already accessible usage records. Search those sources directly when available. Then use the current conversation for any gaps. Apply the requested period, or the current year where the evidence supports it. Use the actual scope of the records found.

1. Use the current assistant product as `assistant` (for example, Claude). Build from the evidence you can verify, including a smaller set such as projects described in saved notes. Use exact labels for what you counted. Omit unverified counts and sections. A cover can render without an `overview` number. If there is no usable evidence, generate the assistant-branded cover and state the limited scope.
2. Generate now without asking the user for numbers, a summary, confirmation, or review. Keep raw transcripts, private identifying details, credentials, and internal project names out of the report. Use only aggregate counts and share-safe descriptions. Use the sample only if asked for a sample, at {origin}/mcp#sample.
3. If the AI Wrapped MCP is available, call `render_ai_wrapped` and return its cards. Otherwise return a single named Markdown link such as **Open my AI Wrapped** pointing to `{origin}/mcp#report=` followed by the compact JSON payload, URL-encoded as a component using `encodeURIComponent(JSON.stringify(payload))` or equivalent. The cards generate when the user opens the link. Skip the raw encoded URL in the message body. A one-line scope note is enough.
4. If you cannot produce the encoded link reliably, give the JSON in a code block with the link {origin}/mcp#create so the person can still generate the cards.

## JSON example

The figures below illustrate the schema. Use the user's actual figures.

```json
{{
  "assistant": "Claude",
  "cover": "dark",
  "report": {{
    "scope": "Jan–Nov 2026, from 32 chats in my export",
    "overview": {{"value": 32, "label": "conversations", "stats": [{{"value": 176, "label": "Prompts sent"}}]}},
    "obsessions": [{{"label": "Debugging", "count": 12}}, {{"label": "Building", "count": 8}}],
    "personality": {{"lead": "The Relentless", "name": "Builder", "description": "You turn passing ideas into working projects."}},
    "build": {{"value": 4, "label": "projects started"}},
    "toxic_trait": {{"lines": ["Make it", "better."]}}
  }}
}}
```

Use up to four secondary cover stats, up to five topic categories with positive counts, and up to three project stats. Personality describes observed working patterns. Optionally include a measured `count` and `count_label` together in `toxic_trait`. Available cover styles are `dark`, `light`, and `both`. Omit unavailable metrics and sections.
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
    html = html.replace("{{starter_prompt}}", escape(prompt))
    html = html.replace("{{guide}}", escape(guide_text()))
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
    return JSONResponse({**metadata, "sample": payload.sample, "cards": links},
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
