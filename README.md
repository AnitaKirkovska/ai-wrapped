# AI Wrapped

Turn your chats, saved notes, or usage data into a recap of up to five cards. The cover takes the icon of the assistant you're using. The other cards use grainy gradients, pixel typography, and a different color for each story.

## Start with one link

Open [AI Wrapped](https://ai-wrapped-mcp.vercel.app/mcp) and choose your assistant. Supported draft links prefill the prompt. The other options open their assistant and copy the prompt for pasting. You can also paste the same URL into your assistant and ask, “Create my AI Wrapped with this link.” The [public guide](https://ai-wrapped-mcp.vercel.app/guide) tells the assistant to search its available history or notes and generate using the evidence it finds. The report link opens a chapter-by-chapter recap, including any available moments and all card downloads.

With notes or a single chat, the cards can show recurring themes, working style, work highlights, and a signature move. When records support it, the recap can show usage totals, topic shares, or a usage rhythm card. Each report states what its sources cover.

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

The hosted connector returns individual cards and full-resolution PNG links that expire after an hour. Use share-safe aggregates and short summaries. The renderer processes the report in memory and regenerates the cards from each encrypted download link.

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
