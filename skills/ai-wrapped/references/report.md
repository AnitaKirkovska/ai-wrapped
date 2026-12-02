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

### Notes deck

Use an object with a short `scope` that states what the assistant could access and a `notes` list of zero to four observations. The cover always reads **Your AI has notes.** The other cards use the supplied titles in order. Choose each title based on the actual observation. [Illustrative notes deck](notes-example.json)

Each note has a `title` up to 60 characters, one or two `lines` up to 90 characters each, and an optional `detail` up to 120 characters. The default `reveal` layout emphasizes the second line of a pair. Use `"layout": "pair"` to emphasize the first line. An empty list gives a cover-only report. The notes deck takes precedence when present.

### Measured recap

Use a JSON object. The renderer always creates a cover and fills up to four story slots with the available evidence. Each card section is optional. The first listed variant in each slot takes precedence if more than one is supplied. See [example.json](example.json) for a measured sample. Use `"sample": true` for illustrative values, which adds a visible sample-data mark.

| Slot | Field | Contents |
| --- | --- | --- |
| Cover | `scope` | Actual date range where known and a short source note, such as “From saved project notes” or “This conversation only.” Include it with the cards. |
| Cover | `overview` | `value` and `label` for the main metric. Optional `stats` with up to four `{value, label}` entries. With only scope, the cover uses “Your AI Wrapped.” |
| Themes | `obsessions` | One to five `{label, count}` categories. Assign one primary category per item in the classified subset. The script calculates the chart and percentages. |
| Themes | `themes` | One to four entries about observed themes. Each has a `label` and an optional `description`. |
| Personality | `personality` | A short `lead` and a highlighted `name` grounded in the user's working patterns. Add a `description` if it gives a new detail. |
| Work or usage rhythm | `build` | A verified outcome `{value, label}` and up to three additional outcome metrics in `stats`. Use a label that matches the evidence, such as “projects started.” |
| Work or usage rhythm | `work` | A short `headline` describing the work mix, up to three `highlights`, and an optional `timeline` for an evidenced change across the period. |
| Work or usage rhythm | `rhythm` | One to four `{value, label}` timing metrics, such as busiest month, busiest day of the week, daytime or late-night activity, and longest streak. |
| Habit | `toxic_trait` | One or two `lines` for a recurring phrase or share-safe paraphrase. Include `count` and `count_label` together only when the repetition is measurable. |
| Habit | `signature_move` | One or two short `lines` and an optional `description` of a specific observed technique or habit. Use the assistant's own words and keep the tone playful. |

Notes may support a qualitative mix of work and a rough timeline. Percentages, rankings, and account-wide activity need records that cover the claim. Use the current conversation when the host has no wider access, and omit stories that lack support.

Use a provided export to compute conversation and prompt totals, average messages per conversation, and measured topic counts within its actual coverage. Use sufficiently complete timestamps for timing and streaks. Use the user's timezone if known, define any time-of-day buckets, and count streaks as consecutive calendar days with observed activity. Values may be nonnegative integers or short display strings such as `"14.2M"`. Omit unavailable metrics. Distinguish zero from missing data and reconcile duplicates in a mixed-source report before aggregating.

Each stats card prints one featured value and its label. The topics card shows the leading share. Put the strongest timing value first in `rhythm`. Secondary metrics and topic counts appear in the renderer's `additional_stats` output and in the browser's **More stats** section.

The browser story can include up to three `moments` entries with `title`, `detail`, and an optional `when`. Choose specific, share-safe events or before-and-after moments from the actual evidence. The PNGs retain their existing five story slots.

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
