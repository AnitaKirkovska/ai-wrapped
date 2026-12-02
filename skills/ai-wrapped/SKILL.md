---
name: ai-wrapped
description: Turn a user's AI usage into shareable AI Wrapped cards with the current assistant's icon. Use for an AI year-in-review, a shorter usage recap, or an AI Wrapped design sample. Render the established cover, obsessions, personality, projects, and toxic trait cards from evidence-backed summaries.
---

# AI Wrapped

1. Identify the **assistant hosting this run**, using the host's identity or the user's explicit choice. Pass it to the renderer with `--assistant`. The recognized choices are Codex, Grok Bot, Claude, Claude Code, Gemini, Mistral, Meta Muse, and ChatGPT. For a local model or other assistant, pass its name and an available icon file using `--icon`. When a host exposes its own icon or the user supplies one, that file takes precedence. Use `auto` only when an identity marker is available. Follow [host routing](references/report.md#assistant-icons) for ambiguous cases.
2. First search past chats, saved notes, memory, and project activity the host already exposes. Use the current conversation, a supplied export, or supplied figures when available. Use the requested period. For a year-in-review without a stated period, use the current calendar year to date when evidence covers it. State the actual dates and sources when coverage is narrower. Build the JSON described in [report inputs](references/report.md#report-input). Use only substantiated counts. Omit unavailable stats and stories. Treat personality and the recurring habit as interpretations of the available activity. Paraphrase private prompts into a shareable phrase.
3. Run [the renderer](scripts/render.py) with Python 3.10+ and Pillow 10.1+ in the existing runtime or a task-local environment. Give each run a fresh output directory. The bundled backgrounds define the layout, grain, edge ribbons, and colors. Keep the large assistant icon on the cover and use the four colored templates for the story cards. Use `--cover both` when the user wants both themes.
4. Open the generated PNGs to check icon identity, labels, and legibility. Return the individual cards listed in the renderer’s JSON output, the actual usage period, and any unavailable stories. Keep the underlying export and raw prompts out of the shareable output. Generate in this turn from the best verified evidence. Use a branded cover when there are no usable counts or stories. Use [the sample](references/example.json) only when the user asks for a design preview.

From the skill directory:

```bash
python3 scripts/render.py /path/to/report.json --assistant codex --out /path/to/outputs --cover both
```
