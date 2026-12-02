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


def public_origin():
    return os.environ.get("AI_WRAPPED_PUBLIC_URL", PUBLIC_ORIGIN).rstrip("/")


def starter_prompt():
    return (
        "Create my AI Wrapped using " + public_origin() + "/mcp. "
        "Read the guide at " + public_origin() + "/guide. "
        "Use only aggregate usage I can share. Ask me for a short summary if needed. "
        "Give me the prefilled browser link to review my report and generate the cards."
    )


def guide_text():
    origin = public_origin()
    return f"""# AI Wrapped without a connector

When the user asks to create AI Wrapped with this link, prepare a share-safe recap and turn it into a prefilled browser link. The browser runs the renderer after the user reviews the report and chooses Generate cards.

1. Use the name of this assistant product as `assistant` (for example, Claude). Use the requested date range and only evidence available in the conversation, a permitted usage source, or information supplied by the user. Ask for a short usage summary when needed. A single verified count is enough to generate a cover. For a sample requested by the user, link to {origin}/mcp#sample.
2. Build a JSON object like the example below. Include only sections you can support. Use aggregate numbers and share-safe summaries. Keep raw prompts, private identifying details, credentials, and internal project names out of the report.
3. If you can reliably URL-encode UTF-8, give the user a clickable link made from `{origin}/mcp#report=` followed by the compact JSON object encoded as a URL component. In JavaScript use `encodeURIComponent(JSON.stringify(payload))`. Include the reminder “Review the report and click Generate cards.” The link includes the report in its fragment. It should be kept private if it contains personal data.
4. If you cannot generate the encoded link, return the JSON in a code block and link to {origin}/mcp#create so the user can paste it. Skip this fallback if you provided the prefilled link.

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
    html = html.replace("{{desktop_url}}", "claude://claude.ai/new?q=" + quote(prompt, safe=""))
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
