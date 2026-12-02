"""ASGI entry point for the AI Wrapped connector."""

from io import BytesIO
import os
import re

from cryptography.fernet import InvalidToken
from mcp.server.transport_security import TransportSecuritySettings
from starlette.responses import Response
from starlette.routing import Route

from browser_flow import assistant_icon, browser_render, guide, landing, sample_cover
from card_downloads import open_ticket
from wrapped_mcp import make_cards, note_sprite, server


def download(request):
    stem = request.path_params["filename"].removesuffix(".png")
    if not re.fullmatch(r"0[1-5]-[a-z-]+", stem) or request.path_params["filename"] != f"{stem}.png":
        return Response(status_code=404)
    sprite = request.query_params.get("layers") == "1"
    try:
        report, assistant, theme = open_ticket(request.path_params["ticket"])
        if sprite:
            image = note_sprite(report, assistant, theme, stem)
        else:
            images, _ = make_cards(report, assistant, theme, only=stem)
            image = images[0][1] if images else None
    except (InvalidToken, ValueError, OSError, UnicodeError):
        return Response("The download link expired or is invalid.", status_code=410)
    if image is None:
        return Response(status_code=404)
    with BytesIO() as content:
        if sprite:
            image.save(content, "WEBP", lossless=True, method=1)
        else:
            image.save(content, "PNG")
        data = content.getvalue()
    headers = {"Cache-Control": "private, no-store", "Referrer-Policy": "no-referrer"}
    if sprite:
        return Response(data, media_type="image/webp", headers=headers)
    disposition = "inline" if request.query_params.get("preview") == "1" else "attachment"
    return Response(data, media_type="image/png", headers={
        **headers,
        "Content-Disposition": f'{disposition}; filename="{stem}.png"',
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
app.routes.insert(0, Route("/mcp", landing, methods=["GET"]))
app.routes.extend([
    Route("/", landing), Route("/guide", guide), Route("/sample-cover.webp", sample_cover),
    Route("/assistant-icons/{assistant}.webp", assistant_icon),
    Route("/render", browser_render, methods=["POST"]),
    Route("/cards/{ticket}/{filename}", download),
])
