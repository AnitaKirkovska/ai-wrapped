# Self-host AI Wrapped MCP

Install the root `requirements.txt` in a Python environment. The same server exposes stdio through `wrapped_mcp.py` and an ASGI Streamable HTTP endpoint through `app:app`.

## HTTP

Run `python -m uvicorn app:app`. The MCP route is `/mcp`. For an HTTPS deployment, configure `AI_WRAPPED_ALLOWED_HOSTS` with your hostnames separated by spaces. If your client sends an `Origin` header, add that origin to `AI_WRAPPED_ALLOWED_ORIGINS` when needed. The included Vercel configuration uses its standard project domains.

## Icons

The renderer uses the host product name to pick an icon. It can read recognized Mac app assets and vendor app imagery. To provision your own artwork, use `AI_WRAPPED_ICON_DIR` or put the files in a local `runtime-icons/` directory next to `app.py`. Use the filenames in the renderer’s `PRESETS` map. The local skill also accepts a custom image with `--icon`. If the renderer cannot source an icon, it uses an initials tile.

## PNG download links

Set `AI_WRAPPED_DOWNLOAD_KEY` to a Fernet key and `AI_WRAPPED_PUBLIC_URL` to your public origin. Generate a key locally with `python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'` and keep it in your secret store. The hosted Vercel project can use `VERCEL_PROJECT_PRODUCTION_URL` as its origin.

The links expire after an hour. Anyone with a valid link can download the card it references until expiry. Each link contains the encrypted report needed to regenerate that card. The renderer does not store reports or generated images in a database.

For tool discovery, a report schema, and a sample, connect the MCP and call `start_ai_wrapped` or `preview_ai_wrapped`.
