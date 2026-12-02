---
name: ai-wrapped
description: Create AI Wrapped cards about what the assistant has picked up about the user. Use accessible memory, notes, or current chat. Also supports measured usage recaps and design samples when requested.
---

# AI Wrapped

1. Identify the **assistant hosting this run**, using the host's identity or the user's explicit choice. Pass it to the renderer with `--assistant`. The recognized choices are Codex, Grok Bot, Claude, Claude Code, Gemini, Mistral, Meta Muse, and ChatGPT. For a local model or other assistant, pass its name and an available icon file using `--icon`. When a host exposes its own icon or the user supplies one, that file takes precedence. Use `auto` only when an identity marker is available. Follow [host routing](references/report.md#assistant-icons) for ambiguous cases.
2. Use accessible memory, saved notes, and the current chat. Search past chats if the host already offers access. Build a short `notes` deck in your own voice, with one share-safe preference, habit, or concrete exchange per card. Use exact quotes only when the wording is available. Let the evidence determine the length. An empty `notes` list renders the cover alone. See [report inputs](references/report.md#report-input) for the JSON and for measured recaps when requested.
3. Generate in this turn without requesting an export, numbers, confirmation, or review. Use the AI Wrapped MCP if available, or run [the renderer](scripts/render.py) with Python 3.10+ and Pillow 10.1+ in a fresh output directory. Use `--cover both` when the user wants both themes. Keep raw transcripts and sensitive details out of the cards.
4. Display the finished cards individually in chat when the host supports images. Add **Watch the animated cards** after the cards when the MCP gives you a `story_url`. Include a brief scope note when helpful. Use [the sample](references/notes-example.json) only when the user asks for a design preview.

From the skill directory:

```bash
python3 scripts/render.py /path/to/report.json --assistant codex --out /path/to/outputs --cover both
```
