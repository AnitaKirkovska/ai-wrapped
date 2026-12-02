"""Short-lived links for full-resolution cards, without file storage."""

import json
import os
import zlib

from cryptography.fernet import Fernet, InvalidToken

TTL_SECONDS = 3600


def cipher():
    key = os.environ.get("AI_WRAPPED_DOWNLOAD_KEY")
    return Fernet(key.encode("ascii")) if key else None


def links_for(report, assistant, cover, names):
    codec = cipher()
    host = os.environ.get("VERCEL_PROJECT_PRODUCTION_URL")
    base_url = os.environ.get("AI_WRAPPED_PUBLIC_URL") or (f"https://{host}" if host else None)
    if not codec or not base_url:
        return None
    body = json.dumps([report, assistant, cover], separators=(",", ":"), ensure_ascii=False)
    ticket = codec.encrypt(zlib.compress(body.encode("utf-8"))).decode("ascii")
    return [
        {"file": f"{name}.png", "url": f"{base_url.rstrip('/')}/cards/{ticket}/{name}.png"}
        for name in names
    ]


def open_ticket(ticket):
    codec = cipher()
    if not codec or len(ticket) > 8192:
        raise InvalidToken
    plaintext = codec.decrypt(ticket.encode("ascii"), ttl=TTL_SECONDS)
    return json.loads(zlib.decompress(plaintext).decode("utf-8"))
