# Render a report

## Assistant icons

The report depicts the app or assistant that hosted the activity. If the user specifically asks for a model-themed cover, use the official model icon they provide and explain the choice. A model identifier alone is insufficient to identify its host app.

| Assistant | Renderer ID | Icon source |
| --- | --- | --- |
| Codex | `codex` | Installed ChatGPT desktop bundle, the Codex app icons |
| Grok Bot | `grok-bot` | Installed Grok Bot macOS app bundle |
| Claude | `claude` | Installed Claude desktop bundle, the macOS app icon |
| Claude Code | `claude-code` | Installed Claude desktop bundle, the Claude Code terminal icon |
| Gemini | `gemini` | [Google's Gemini app listing](https://apps.apple.com/us/app/google-gemini/id6477489729) |
| Mistral | `mistral` | [Vibe by Mistral's app listing](https://apps.apple.com/us/app/le-chat-by-mistral-ai/id6740410176) |
| Meta Muse | `meta-muse` | [Meta's Muse app listing](https://apps.apple.com/us/app/muse-from-meta/id6760173601) |
| ChatGPT | `chatgpt` | Installed ChatGPT desktop bundle, the ChatGPT app icon |

Pass the known ID explicitly when the agent knows its host. The script accepts `AI_WRAPPED_ASSISTANT` as an explicit environment override and can infer Codex, Claude Code, or Gemini CLI from their runtime markers. For an unknown or ambiguous context, use the product name from the user or host. A locally installed app by itself does not establish the identity of the active host.

For open-source or custom assistants, use the icon supplied by their interface, an installed app icon, or an official raster asset. Prefer the assistant interface's icon when multiple models share the same app. The renderer accepts a local PNG, JPEG, WebP, ICO, or ICNS file. Convert SVG logos to PNG before rendering. If the assistant has no available icon, a named custom assistant gets a neutral initials tile. An unknown runtime with no name should be resolved before generating a branded cover.

```bash
python3 scripts/render.py /path/to/report.json --assistant "My local assistant" --icon /path/to/icon.png --out /path/to/cards
```

A local icon, configured icon directory, or available vendor asset supplies the artwork. If an icon is unavailable, the renderer uses initials. The original icon artwork identifies the associated product. Pixel Code Bold is bundled under the [SIL Open Font License](https://github.com/qwerasd205/PixelCode/blob/main/LICENSE). The renderer uses the platform's sans-serif and monospaced fonts for the smaller type.

## Report input

Use a JSON object. The five sections are optional so partial sources remain usable. The renderer always creates a cover and creates each additional card with an available section. See [example.json](example.json) for a complete sample. Use `"sample": true` for illustrative values, which adds a visible sample-data mark.

| Field | Contents |
| --- | --- |
| `scope` | Optional date range and short coverage note. Include it in the reply with the cards. |
| `overview` | `value` and `label` for the main metric. Optional `stats` with up to four `{value, label}` entries. A cover without this section uses the “Your AI Wrapped” title. |
| `obsessions` | One to five `{label, count}` categories. Use counts from a defined classified subset and one primary category per item. If you group extra themes, put them under “Other.” The script calculates the chart and percentages. |
| `personality` | A short `lead`, a highlighted `name`, and a short `description` grounded in the user's working patterns. |
| `build` | A verified outcome `{value, label}` and optional `stats` with up to three additional verified outcomes. Use language that matches the evidence, such as “projects started” if shipping cannot be confirmed. |
| `toxic_trait` | One or two `lines` for a recurring phrase or share-safe paraphrase. Include `count` and `count_label` together only when the repetition is measurable. Keep the tone playful. |

Values may be nonnegative integers or display strings such as `"14.2M"`. Omit unavailable metrics. Distinguish zero from missing data. Count conversations, prompts, and days only across the available evidence and selected period. Use the user's timezone when aggregating days. A project outcome needs confirmation from the available source. In a mixed-source report, reconcile duplicates before aggregating.

In environments that support shell scripts, render locally. If the host can author a report but cannot execute Python, provide the prepared JSON and run the bundle in a local runtime that has Pillow. The renderer itself works from the JSON and local icon assets.

## Use on different hosts

Extract the ZIP with the `ai-wrapped` directory intact. Use the host's normal skill import for sessions that expose it, and keep Python 3.10+ and Pillow available wherever the renderer runs.

| Surface | Setup |
| --- | --- |
| Codex, Gemini CLI, and Mistral Vibe Code | Put the `ai-wrapped` folder under the project's `.agents/skills/` directory. Invoke by name. [Codex](https://learn.chatgpt.com/docs/build-skills#where-codex-loads-local-skills), [Gemini CLI](https://geminicli.com/docs/cli/skills/#discovery-tiers), [Vibe Code](https://docs.mistral.ai/vibe/code/cli/skills#skill-locations) |
| Claude Code | Put the folder under the project's `.claude/skills/` directory and invoke `/ai-wrapped`. [Claude Code skills](https://code.claude.com/docs/en/skills#choose-where-skills-load) |
| Grok Bot | Use the bundle as files for a one-time run. When the Bot can run the renderer, ask it to save the process as an AI Wrapped skill. [Grok Bot skills](https://docs.grok.com/grok-bot/skills-routines-and-automations#save-a-skill) |
| Meta Muse | Use a Muse usage summary or an export you provide as report input and run the renderer with `--assistant meta-muse`. The Muse help describes built-in skills. [Muse skills](https://www.meta.com/en-gb/help/superintelligence/2797651547267109/) |
| Local and open-source assistants | Use their Agent Skills setup if supported, or run the same renderer locally. Pass the host identity and supply its logo with `--icon` to use custom artwork. |
