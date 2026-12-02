---
name: ai-wrapped
description: Create a shareable AI Wrapped year-in-review, shorter usage recap, or design sample with the current assistant's icon. Generate themed cards from measured usage or qualitative patterns in accessible chats, saved notes, and project activity.
---

# AI Wrapped

1. Identify the **assistant hosting this run**, using the host's identity or the user's explicit choice. Pass it to the renderer with `--assistant`. The recognized choices are Codex, Grok Bot, Claude, Claude Code, Gemini, Mistral, Meta Muse, and ChatGPT. For a local model or other assistant, pass its name and an available icon file using `--icon`. When a host exposes its own icon or the user supplies one, that file takes precedence. Use `auto` only when an identity marker is available. Follow [host routing](references/report.md#assistant-icons) for ambiguous cases.
2. First search the past chats, saved notes, memory, and project activity already accessible. Use any supplied export or figures and fall back to what the current conversation shows. Use the requested period or the current calendar year to date when the evidence covers it. Label the actual dates and sources. For limited history, use qualitative stories about themes, working style, work highlights, and a grounded signature move. Look for concrete turning points and moments alongside any verifiable counts and trends. Build the JSON described in [report inputs](references/report.md#report-input).
3. Use short headlines and labels, with a brief supporting phrase only where it adds a detail. Run [the renderer](scripts/render.py) with Python 3.10+ and Pillow 10.1+ in the existing runtime or a task-local environment. Give each run a fresh output directory. Keep the large assistant icon on the cover and use the four colored templates for the story cards. Use `--cover both` when the user wants both themes.
4. Generate in this turn without requesting an export, numbers, confirmation, or review. Use a branded cover when the evidence supports no other card. Open the generated PNGs to check icon identity, labels, and legibility. Return the individual cards listed in the renderer’s JSON output and one short scope note. Keep the underlying export and raw prompts out of the shareable output. Use [the sample](references/example.json) only when the user asks for a design preview.

From the skill directory:

```bash
python3 scripts/render.py /path/to/report.json --assistant codex --out /path/to/outputs --cover both
```
