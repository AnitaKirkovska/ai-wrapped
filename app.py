"""ASGI entry point for the AI Wrapped connector."""

from io import BytesIO
import os
import re

from cryptography.fernet import InvalidToken
from mcp.server.transport_security import TransportSecuritySettings
from starlette.responses import HTMLResponse, Response
from starlette.routing import Route

from card_downloads import open_ticket
from wrapped_mcp import make_cards, server


async def home(_request):
    return HTMLResponse("""<!doctype html><html lang="en"><meta charset="utf-8">
<title>AI Wrapped MCP</title><h1>AI Wrapped</h1>
<p>Add this site's <code>/mcp</code> URL as a connector, then ask:
<q>Show me a sample AI Wrapped.</q></p>
<p><a href="https://github.com/AnitaKirkovska/ai-wrapped">Source and setup</a></p></html>""")


def download(request):
    stem = request.path_params["filename"].removesuffix(".png")
    if not re.fullmatch(r"0[1-5]-[a-z-]+", stem) or request.path_params["filename"] != f"{stem}.png":
        return Response(status_code=404)
    try:
        report, assistant, theme = open_ticket(request.path_params["ticket"])
        images, _ = make_cards(report, assistant, theme, only=stem)
    except (InvalidToken, ValueError, OSError, UnicodeError):
        return Response("The download link expired or is invalid.", status_code=410)
    if not images:
        return Response(status_code=404)
    with BytesIO() as content:
        images[0][1].save(content, "PNG")
        data = content.getvalue()
    return Response(data, media_type="image/png", headers={
        "Content-Disposition": f'attachment; filename="{stem}.png"',
        "Cache-Control": "private, no-store",
        "Referrer-Policy": "no-referrer",
    })


def transport_security():
    hosts = {
        "127.0.0.1", "127.0.0.1:*", "localhost", "localhost:*", "testserver",
        "ai-wrapped-mcp.vercel.app",
        os.environ.get("VERCEL_URL"),
        os.environ.get("VERCEL_PROJECT_PRODUCTION_URL"),
    }
    hosts.update(os.environ.get("AI_WRAPPED_ALLOWED_HOSTS", "").split())
    origins = {
        "http://127.0.0.1:*", "http://localhost:*", "https://claude.ai", "https://claude.com",
        "https://chatgpt.com", "https://gemini.google.com",
    }
    origins.update(f"https://{host}" for host in hosts if host and host.endswith(".vercel.app"))
    origins.update(os.environ.get("AI_WRAPPED_ALLOWED_ORIGINS", "").split())
    return TransportSecuritySettings(allowed_hosts=sorted(filter(None, hosts)),
                                     allowed_origins=sorted(origins))


app = server.streamable_http_app(
    streamable_http_path="/mcp",
    stateless_http=True,
    json_response=True,
    max_request_body_size=65536,
    transport_security=transport_security(),
)
app.routes.extend([Route("/", home), Route("/cards/{ticket}/{filename}", download)])
