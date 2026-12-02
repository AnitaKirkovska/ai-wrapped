# AI Wrapped

See what your assistant has picked up about you in a cover and up to four notes. The cover uses the active assistant's icon. Each observation gets its own grainy, pixel-type card.

## Start with one link

Open [AI Wrapped](https://ai-wrapped-mcp.vercel.app/mcp) and choose your assistant. Supported draft links prefill the prompt. The other options open their assistant and copy the prompt for pasting. You can also paste the same URL into your assistant and ask, “Create my AI Wrapped with this link.” The assistant uses the memory, notes, or conversation it can access. Where the chat supports it, the cards appear inline with a **Watch the animated cards** link. The viewer keeps the motion inside the artwork. [Assistant guide](https://ai-wrapped-mcp.vercel.app/guide)

One remembered preference or a concrete exchange is enough to make a note. The measured recap format is available when requested and supported by the records. Each report states what its sources cover.

## Add the optional MCP connector

In Claude, go to **Customize → Connectors → Add custom connector**. Use **AI Wrapped** as the name and paste this URL.

```text
https://ai-wrapped-mcp.vercel.app/mcp
```

Choose **No sign in** if prompted. Then ask **“Show me a sample AI Wrapped.”** To make a personal recap, ask **“Make my AI Wrapped using the usage data you can access.”** The connector gives the assistant its workflow and can render the cards from a usage summary you supply. [Claude connector setup](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp)

For Claude Code, add the same remote connector from a terminal.

```bash
claude mcp add --transport http ai-wrapped https://ai-wrapped-mcp.vercel.app/mcp
```

The hosted connector returns lightweight images for chat and full-resolution PNG links that expire after an hour. The optional animated viewer can regenerate the deck from a share-safe report. The renderer processes reports in memory.

## Use the skill locally

The reusable [AI Wrapped skill](skills/ai-wrapped/SKILL.md) lives in `skills/ai-wrapped`. It includes the templates, Pixel Code Bold, the Python renderer, and an example report. Keep the folder intact when installing it. [Setup for different assistants](skills/ai-wrapped/references/report.md#use-on-different-hosts)

## Run your own MCP

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python wrapped_mcp.py
```

This starts the stdio transport. For Streamable HTTP, use `.venv/bin/python -m uvicorn app:app` and connect to `http://127.0.0.1:8000/mcp`. See [self-hosting](docs/hosting.md) for custom domains, assistant icon assets, and PNG download links.

Assistant marks identify the corresponding products and belong to their owners. [Pixel Code Bold license](skills/ai-wrapped/assets/fonts/OFL.txt)
