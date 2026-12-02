#!/usr/bin/env python3
"""Render the AI Wrapped designs from a scoped and verified report."""

import argparse
from io import BytesIO
from functools import lru_cache
import json
import os
from pathlib import Path
from random import Random
import re
import sys
from tempfile import TemporaryDirectory
from urllib.error import URLError
from urllib.request import urlopen

try:
    from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps
except ImportError:
    raise SystemExit("AI Wrapped requires Pillow. See scripts/requirements.txt.") from None


ASSETS = Path(__file__).resolve().parents[1] / "assets"
MAC_APPS = Path("/Applications")
CHATGPT_APP = MAC_APPS / "ChatGPT.app/Contents/Resources"
CLAUDE_APP = MAC_APPS / "Claude.app/Contents/Resources"
LOCAL_ICONS = {
    "chatgpt.webp": CHATGPT_APP / "icon-chatgpt.png",
    "codex-dark.webp": CHATGPT_APP / "icon-codex-dark-color.png",
    "codex-light.webp": CHATGPT_APP / "icon-codex-light.png",
    "claude.webp": CLAUDE_APP / "electron.icns",
    "claude-code.webp": CLAUDE_APP / "ion-dist/images/install-hub/claude_code_terminal-icon.png",
    "claude-code-dark.webp": CLAUDE_APP / "ion-dist/images/install-hub/claude_code_terminal-icon-dark.png",
    "grok-bot.webp": MAC_APPS / "Grok Bot.app/Contents/Resources/icon.icns",
}
WIDTH, HEIGHT = 1080, 1350
LEFT, RIGHT, CENTER = 84, 996, 540
IVORY = "#faf9f4"
GRAY = "#d6d0c4"
RULE = "#3d3c3b"
FRAME_COLORS = {
    "01": "#50495d",
    "02": "#536645",
    "03": "#725641",
    "04": "#416768",
    "05": "#724950",
}
PRESETS = {
    "codex": ("Codex", "codex-dark.webp", "codex-light.webp"),
    "grok-bot": ("Grok Bot", "grok-bot.webp", "grok-bot.webp"),
    "claude": ("Claude", "claude.webp", "claude.webp"),
    "claude-code": ("Claude Code", "claude-code-dark.webp", "claude-code.webp"),
    "gemini": ("Gemini", "gemini.webp", "gemini.webp"),
    "mistral": ("Mistral", "mistral.webp", "mistral.webp"),
    "meta-muse": ("Meta Muse", "meta-muse.webp", "meta-muse.webp"),
    "chatgpt": ("ChatGPT", "chatgpt.webp", "chatgpt.webp"),
}
ALIASES = {
    "openai-codex": "codex",
    "grokbot": "grok-bot", "xai-grok-bot": "grok-bot",
    "anthropic-claude": "claude", "claude-desktop": "claude",
    "gemini-cli": "gemini", "google-gemini": "gemini",
    "vibe": "mistral", "mistral-vibe": "mistral", "vibe-code": "mistral",
    "mistral-ai": "mistral", "le-chat": "mistral",
    "muse": "meta-muse", "muse-from-meta": "meta-muse", "chat-gpt": "chatgpt",
}
RUNTIME_MARKERS = {
    "CODEX_THREAD_ID": "codex",
    "CLAUDECODE": "claude-code",
    "GEMINI_CLI": "gemini",
}


def identify(assistant, custom_icon):
    """Resolve explicit host identity first, then unambiguous runtime markers."""
    name = assistant.strip()
    if name.casefold() == "auto":
        name = os.environ.get("AI_WRAPPED_ASSISTANT", "").strip()
    if name.casefold() == "auto" or not name:
        hosts = {host for key, host in RUNTIME_MARKERS.items() if os.environ.get(key)}
        if len(hosts) > 1:
            raise ValueError("Multiple runtimes are present. Pass the current host with --assistant.")
        if hosts:
            name = hosts.pop()
        elif custom_icon:
            name = "Custom assistant"
        else:
            raise ValueError("The current assistant is unclear. Pass its name with --assistant.")
    identifier = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    identifier = ALIASES.get(identifier, identifier)
    if identifier in PRESETS:
        return PRESETS[identifier][0], PRESETS[identifier][1:]
    return name, ()


@lru_cache(maxsize=128)
def font(style, size):
    if style == "pixel":
        return ImageFont.truetype(str(ASSETS / "fonts" / "PixelCode-Bold.otf"), size)
    mac = "/System/Library/Fonts"
    windows = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    linux = "/usr/share/fonts/truetype"
    candidates = {
        "regular": [
            (f"{mac}/HelveticaNeue.ttc", 0), (windows / "arial.ttf", 0),
            (f"{linux}/liberation2/LiberationSans-Regular.ttf", 0),
            ("DejaVuSans.ttf", 0),
        ],
        "bold": [
            (f"{mac}/HelveticaNeue.ttc", 1), (windows / "arialbd.ttf", 0),
            (f"{linux}/liberation2/LiberationSans-Bold.ttf", 0),
            ("DejaVuSans-Bold.ttf", 0),
        ],
        "mono": [(f"{mac}/Menlo.ttc", 0), (windows / "consola.ttf", 0), ("DejaVuSansMono.ttf", 0)],
    }[style]
    for path, index in candidates:
        try:
            return ImageFont.truetype(str(path), size, index=index)
        except OSError:
            pass
    return ImageFont.load_default(size=size)


def text(value, key):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} must be a nonempty string.")
    return " ".join(value.split())


def metric(value, key):
    if type(value) is int and value >= 0:
        return f"{value:,}"
    return text(value, key)


def mapping(value, key):
    if not isinstance(value, dict):
        raise ValueError(f"{key} must be an object.")
    return value


def metric_pair(entry, key):
    item = mapping(entry, key)
    return metric(item.get("value"), f"{key}.value"), text(item.get("label"), f"{key}.label")


def supporting(data, cap, key):
    entries = data.get("stats", [])
    if not isinstance(entries, list) or len(entries) > cap:
        raise ValueError(f"{key}.stats must contain up to {cap} entries.")
    return [metric_pair(entry, f"{key}.stats[{i}]") for i, entry in enumerate(entries)]


def load_background(stem):
    with Image.open(ASSETS / "backgrounds" / f"{stem}.webp") as source:
        image = source.convert("RGB")
    if stem.startswith("01-"):
        return image
    # Restore fine print grain after compressing the backgrounds for skill bundles.
    texture = Random(int(stem[:2]))
    samples = tuple(Image.frombytes("L", (WIDTH, HEIGHT), texture.randbytes(WIDTH * HEIGHT))
                    for _ in range(2))
    grain = Image.blend(*samples, 0.5).point([round(128 + (v - 128) * 6 / 128) for v in range(256)])
    return ImageChops.add(image, Image.merge("RGB", (grain, grain, grain)), offset=-128)


def line_width(face, value):
    x1, _, x2, _ = face.getbbox(value, anchor="ls")
    return x2 - x1


def fit_text(value, style, size, width):
    face = font(style, size)
    while line_width(face, value) > width:
        next_size = max(1, int(size * width / line_width(face, value)))
        if next_size == size:
            next_size -= 1
        if next_size < 16:
            raise ValueError("Text is too long for a card. Use a shorter display phrase.")
        size = next_size
        face = font(style, size)
    return face


def write(draw, value, x, baseline, size, style="regular", fill=IVORY,
          align="left", width=912):
    face = fit_text(value, style, size, width)
    left, _, right, _ = face.getbbox(value, anchor="ls")
    anchor = {"left": left, "center": (left + right) / 2, "right": right}[align]
    draw.text((round(x - anchor), baseline), value, font=face, fill=fill, anchor="ls")


def wrapped(value, style, size, width, max_lines):
    for candidate in range(size, 23, -2):
        face = font(style, candidate)
        parts, line = [], ""
        for word in value.split():
            next_line = f"{line} {word}".strip()
            if line and line_width(face, next_line) > width:
                parts.append(line)
                line = word
            else:
                line = next_line
        parts.append(line)
        if len(parts) <= max_lines and all(line_width(face, row) <= width for row in parts):
            return parts, candidate
    raise ValueError("Text is too long for a card. Use a shorter display phrase.")


def subtitle(draw, value, tint):
    write(draw, value.upper(), CENTER, 143, 29, "mono", tint, align="center")


def divider(draw, y, tint=RULE):
    draw.rectangle((LEFT, y, RIGHT, y + 1), fill=tint)


def short_divider(draw, y, tint=RULE):
    draw.line((CENTER - 44, y, CENTER + 44, y), fill=tint, width=2)


def frame_card(image, frame, sample, light=False):
    draw = ImageDraw.Draw(image)
    draw.rectangle((38, 43, WIDTH - 39, HEIGHT - 49), outline=frame, width=2)
    if sample:
        write(draw, "SAMPLE DATA", CENTER, 1326, 17, "mono",
              "#4e4a55" if light else "#c5c0d0", align="center")


def centered_block(draw, value, middle, size, style, ink, width=840, max_lines=3):
    try:
        rows, size = wrapped(value, style, size, width, max_lines)
    except ValueError:
        span = (len(value) + max_lines - 1) // max_lines
        rows, size = [value[i:i + span] for i in range(0, len(value), span)], 26
    for i, row in enumerate(rows):
        baseline = round(middle + (i - (len(rows) - 1) / 2) * size * 1.14 + size * .32)
        write(draw, row, CENTER, baseline, size, style, ink, align="center", width=width)


def main_stat(draw, value, label, tint):
    write(draw, value, CENTER, 743, 560, "pixel", tint, align="center", width=800)
    write(draw, label, CENTER, 850, 61, align="center", width=860)


@lru_cache(maxsize=16)
def public_icon_bytes(name):
    registry = json.loads((ASSETS / "icons/sources.json").read_text(encoding="utf-8"))
    url = registry.get(name)
    if url:
        try:
            with urlopen(url, timeout=3) as response:
                content = response.read(512 * 1024 + 1)
                if len(content) <= 512 * 1024:
                    return content
        except (URLError, TimeoutError):
            pass
    return None


def select_icon(name, preset_icons, theme, custom_icon):
    if custom_icon:
        return custom_icon, "supplied artwork"
    if preset_icons:
        filename = preset_icons[theme == "light"]
        configured_dir = os.environ.get("AI_WRAPPED_ICON_DIR")
        local = LOCAL_ICONS.get(filename)
        provisioned = (Path(configured_dir) / filename if configured_dir
                       else ASSETS / "icons" / filename)
        if provisioned.is_file():
            return provisioned, "assistant icon"
        if local and local.is_file():
            return local, "installed app icon"
        raw = public_icon_bytes(name)
        if raw:
            return BytesIO(raw), "public app icon"
    return None, "initials tile"


def render_icon(path, name):
    if path:
        with Image.open(path) as source:
            image = ImageOps.exif_transpose(source).convert("RGBA")
        bounds = image.getchannel("A").point(lambda value: 255 if value >= 16 else 0).getbbox()
        if not bounds:
            raise ValueError("The assistant icon is transparent. Supply a visible icon file.")
        return ImageOps.contain(image.crop(bounds), (378, 378), Image.Resampling.LANCZOS)

    words = re.findall(r"[^\W_]+", name, flags=re.UNICODE)
    initials = "".join(word[0] for word in words[:2]).upper() or "AI"
    icon = Image.new("RGBA", (378, 378))
    draw = ImageDraw.Draw(icon)
    draw.rounded_rectangle((0, 0, 377, 377), radius=76, fill="#fbfaf5")
    write(draw, initials, 189, 240, 141, "pixel", "#17151c", align="center", width=305)
    return icon


def cover(report, theme, name, preset_icons, custom_icon, scope):
    stem = f"01-the-numbers-{theme}"
    image = load_background(stem)
    icon_path, _ = select_icon(name, preset_icons, theme, custom_icon)
    icon = render_icon(icon_path, name)
    image.paste(icon, (CENTER - icon.width // 2, 496 - icon.height // 2), icon)
    ink, muted = (
        ("#17151c", "#4e4a55") if theme == "light"
        else ("#f8f6ff", "#c5c0d0")
    )
    draw = ImageDraw.Draw(image)
    if "overview" in report:
        value, label = metric_pair(report["overview"], "overview")
        write(draw, value, CENTER, 1011, 196, "pixel", ink, align="center")
        write(draw, label, CENTER, 1098, 48, fill=ink, align="center")
    else:
        write(draw, "Your AI Wrapped", CENTER, 1020, 109, "pixel", ink, align="center")
        if scope:
            try:
                rows, size = wrapped(scope, "regular", 35, 740, 3)
            except ValueError:
                rows, size = [], 35  # Long coverage notes still appear in the report metadata.
            if rows:
                short_divider(draw, 1054, muted)
            for i, row in enumerate(rows):
                write(draw, row, CENTER, 1111 + i * 46, size, fill=muted, align="center")
    return stem, image


def notes_cover(mode, name, preset_icons, custom_icon, sample):
    light = mode == "light"
    base = load_background(f"01-the-numbers-{mode}")
    frame_card(base, "#c6bdd1" if light else FRAME_COLORS["01"], sample, light)
    logo = Image.new("RGBA", base.size)
    words = Image.new("RGBA", base.size)
    artwork, _ = select_icon(name, preset_icons, mode, custom_icon)
    icon = render_icon(artwork, name)
    logo.paste(icon, (CENTER - icon.width // 2, 496 - icon.height // 2))
    draw = ImageDraw.Draw(words)
    ink, muted = ("#17151c", "#4e4a55") if light else ("#f8f6ff", "#c5c0d0")
    write(draw, "Your AI has notes.", CENTER, 990, 109, "pixel", ink, align="center")
    write(draw, "Here’s what I’ve picked up about you.", CENTER, 1080, 44,
          fill=muted, align="center")
    return base, logo, words


NOTE_PALETTES = (
    ("05-your-ai-toxic-trait", "#ffdad4", "#ff7686"),
    ("02-your-ai-obsessions", "#e3f4c2", "#c8fa54"),
    ("03-your-ai-personality", "#ffdbaf", "#ffaa56"),
    ("04-what-you-actually-built", "#c1f6f7", "#5cf1f9"),
)


def note_art(note, position, sample):
    note = mapping(note, "note")
    lines = note.get("lines")
    if not isinstance(lines, list) or not 1 <= len(lines) <= 2:
        raise ValueError("note.lines must contain one or two lines.")
    layout = note.get("layout", "reveal")
    if layout not in ("reveal", "pair"):
        raise ValueError("note.layout must be reveal or pair.")
    background, soft, accent = NOTE_PALETTES[position]
    base = load_background(background)
    frame_card(base, FRAME_COLORS[background[:2]], sample)
    subtitle(ImageDraw.Draw(base), text(note.get("title"), "note.title"), soft)
    first = Image.new("RGBA", base.size)
    second = Image.new("RGBA", base.size)
    first_line = text(lines[0], "note.lines[0]")
    if len(lines) == 1:
        centered_block(ImageDraw.Draw(first), first_line, 650, 137, "pixel", accent)
    else:
        pair = layout == "pair"
        centered_block(ImageDraw.Draw(first), first_line, 455, 132 if pair else 87,
                       "pixel" if pair else "bold", accent if pair else IVORY)
        centered_block(ImageDraw.Draw(second), text(lines[1], "note.lines[1]"), 774,
                       76 if pair else 123, "bold" if pair else "pixel", IVORY if pair else accent)
    if note.get("detail"):
        draw = ImageDraw.Draw(second)
        short_divider(draw, 1005, soft)
        centered_block(draw, text(note["detail"], "note.detail"), 1106, 43, "regular", soft, 752)
    return base, first, second


def notes_art(report, name, preset_icons, theme, custom_icon, only=None):
    notes = report.get("notes")
    if not isinstance(notes, list) or len(notes) > len(NOTE_PALETTES):
        raise ValueError("notes must contain up to four cards.")
    modes = ("dark", "light") if theme == "both" else (theme,)
    for mode in modes:
        stem = f"01-ai-has-notes-{mode}"
        if not only or only == stem:
            yield stem, notes_cover(mode, name, preset_icons, custom_icon, report.get("sample"))
    for position, note in enumerate(notes):
        stem = f"0{position + 2}-note"
        if not only or only == stem:
            yield stem, note_art(note, position, report.get("sample"))


def note_sprite(report, assistant, theme, stem):
    """Pack the background and two reveals into one image for the viewer."""
    if "notes" not in report:
        return None
    name, preset_icons = identify(assistant, None)
    for _, layers in notes_art(report, name, preset_icons, theme, None, only=stem):
        strip = Image.new("RGBA", (WIDTH * len(layers), HEIGHT))
        for i, layer in enumerate(layers):
            strip.paste(layer, (i * WIDTH, 0))
        return strip
    return None


def round_shares(counts):
    total = sum(counts)
    fractions = [divmod(100 * count, total) for count in counts]
    shares = [whole for whole, _ in fractions]
    order = sorted(range(len(shares)), key=lambda i: fractions[i][1], reverse=True)
    for i in order[:100 - sum(shares)]:
        shares[i] += 1
    return shares


def hex_rgb(value):
    return bytes.fromhex(value.removeprefix("#"))


def bar(image, leading_count, total):
    # The bright segment matches the share featured above it.
    w, h = RIGHT - LEFT, 92
    split = round(w * leading_count / total)
    segments = (
        (0, split, hex_rgb("#a2e532"), hex_rgb("#d0f958")),
        (split, w, hex_rgb("#374e29"), hex_rgb("#3d5530")),
    )
    texture = Random(112)
    pixels = bytearray()
    for y in range(h):
        for x0, x1, start, end in segments:
            for x in range(x0, x1):
                mix = 0.83 * (x - x0) / max(1, x1 - x0 - 1) + 0.17 * (y / (h - 1))
                grain = (texture.random() + texture.random() - 1.0) * 9
                pixels.extend(max(0, min(255, round(a + (b-a)*mix + grain)))
                              for a, b in zip(start, end))
    chart = Image.frombytes("RGB", (w, h), bytes(pixels))
    outline = ImageDraw.Draw(chart)
    if 0 < split < w - 1:
        outline.rectangle((split - 1, 0, split, h), fill="#1b2812")
    mask = Image.new("L", (w, h))
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w-1, h-1), radius=15, fill=255)
    image.paste(chart, (LEFT, 962), mask)


def topic_counts(entries):
    if not isinstance(entries, list) or not 1 <= len(entries) <= 5:
        raise ValueError("obsessions must contain one to five categories.")
    topics = []
    for index, entry in enumerate(entries):
        topic = mapping(entry, f"obsessions[{index}]")
        count = topic.get("count")
        if type(count) is not int or count <= 0:
            raise ValueError(f"obsessions[{index}].count must be a positive integer.")
        topics.append((text(topic.get("label"), f"obsessions[{index}].label"), count))
    topics.sort(key=lambda item: item[1], reverse=True)
    return topics


def obsessions(entries):
    topics = topic_counts(entries)
    counts = [count for _, count in topics]
    stem = "02-your-ai-obsessions"
    image = load_background(stem)
    draw = ImageDraw.Draw(image)
    subtitle(draw, "Your AI obsessions", "#e3f4c2")
    main_stat(draw, f"{round_shares(counts)[0]}%", topics[0][0], "#c8fa54")
    bar(image, counts[0], sum(counts))
    return stem, image


def themes(entries):
    if not isinstance(entries, list) or not 1 <= len(entries) <= 4:
        raise ValueError("themes must contain one to four entries.")
    image = load_background("02-your-ai-obsessions")
    draw = ImageDraw.Draw(image)
    subtitle(draw, "Your recurring themes", "#e3f4c2")
    first_baseline, stride, headline_size = (
        (646, 0, 124), (478, 330, 92), (382, 285, 78), (323, 237, 70),
    )[len(entries) - 1]
    for i, entry in enumerate(entries):
        topic = mapping(entry, f"themes[{i}]")
        baseline = first_baseline + i * stride
        label = text(topic.get("label"), f"themes[{i}].label")
        write(draw, label, LEFT, baseline, headline_size, "pixel", "#c8fa54")
        if "description" in topic:
            description = text(topic["description"], f"themes[{i}].description")
            rows, size = wrapped(description, "regular", 37, 824, 3)
            for j, row in enumerate(rows):
                write(draw, row, LEFT, baseline + 58 + j * 42, size, fill=GRAY)
        if i < len(entries) - 1:
            divider(draw, baseline + 178)
    return "02-your-recurring-themes", image


def personality(data):
    data = mapping(data, "personality")
    stem = "03-your-ai-personality"
    image = load_background(stem)
    draw = ImageDraw.Draw(image)
    subtitle(draw, "Your AI personality", "#ffdbaf")
    write(draw, text(data.get("lead"), "personality.lead"), CENTER, 491, 128, "bold", align="center")
    write(draw, text(data.get("name"), "personality.name"), CENTER, 707, 192, "pixel", "#ffaa45", align="center")
    if "description" in data:
        short_divider(draw, 810, "#a27855")
        rows, size = wrapped(text(data["description"], "personality.description"), "regular", 43, 720, 3)
        for i, row in enumerate(rows):
            write(draw, row, CENTER, 905+i*63, size, fill=IVORY if i == 0 else GRAY, align="center")
    return stem, image


def build(data):
    value, label = metric_pair(data, "build")
    stem = "04-what-you-actually-built"
    image = load_background(stem)
    draw = ImageDraw.Draw(image)
    subtitle(draw, "What you actually built", "#c1f6f7")
    main_stat(draw, value, label, "#5cf1f9")
    return stem, image


def work(data):
    data = mapping(data, "work")
    highlights = data.get("highlights", [])
    if not isinstance(highlights, list) or len(highlights) > 3:
        raise ValueError("work.highlights must contain up to three entries.")
    image = load_background("04-what-you-actually-built")
    draw = ImageDraw.Draw(image)
    subtitle(draw, "What you worked on", "#c1f6f7")
    headline = text(data.get("headline"), "work.headline")
    rows, size = wrapped(headline, "pixel", 137, 870, 2)
    for i, row in enumerate(rows):
        write(draw, row, CENTER, 533 + (i - len(rows) + 1) * (size + 18),
              size, "pixel", "#5cf1f9", align="center")
    for i, entry in enumerate(highlights):
        write(draw, text(entry, f"work.highlights[{i}]"), CENTER, 664 + i * 76,
              49, align="center", width=820)
    if "timeline" in data:
        divider(draw, 934, FRAME_COLORS["04"])
        timeline = text(data["timeline"], "work.timeline")
        rows, size = wrapped(timeline, "regular", 38, 800, 3)
        for i, row in enumerate(rows):
            write(draw, row, CENTER, 1026 + i * 47, size, fill=GRAY, align="center")
    return "04-what-you-worked-on", image


def rhythm_metrics(entries):
    if not isinstance(entries, list) or not 1 <= len(entries) <= 4:
        raise ValueError("rhythm must contain one to four metrics.")
    return [metric_pair(entry, f"rhythm[{i}]") for i, entry in enumerate(entries)]


def rhythm(entries):
    value, label = rhythm_metrics(entries)[0]
    image = load_background("04-what-you-actually-built")
    draw = ImageDraw.Draw(image)
    subtitle(draw, "Your usage rhythm", "#c1f6f7")
    main_stat(draw, value, label, "#5cf1f9")
    return "04-your-usage-rhythm", image


def toxic_trait(data):
    data = mapping(data, "toxic_trait")
    lines = data.get("lines")
    if not isinstance(lines, list) or not 1 <= len(lines) <= 2:
        raise ValueError("toxic_trait.lines must contain one or two short lines.")
    quote = [text(part, "toxic_trait.lines").strip("“”\"") for part in lines]
    quote[0] = "“" + quote[0]
    quote[-1] = quote[-1] + "”"
    stem = "05-your-ai-toxic-trait"
    image = load_background(stem)
    draw = ImageDraw.Draw(image)
    subtitle(draw, "Your AI toxic trait", "#ffdad4")
    if "count" in data or "count_label" in data:
        value = metric(data.get("count"), "toxic_trait.count")
        label = text(data.get("count_label"), "toxic_trait.count_label")
        main_stat(draw, value, label, "#ff6d74")
        short_divider(draw, 937, "#a66a71")
        for i, line in enumerate(quote):
            write(draw, line, CENTER, 1022 + i * 58, 46, align="center", width=824)
    else:
        if len(quote) == 2:
            write(draw, quote[0], CENTER, 518, 182, "bold", align="center")
        write(draw, quote[-1], CENTER, 733 if len(quote) == 2 else 630,
              174, "pixel", "#ff6d74", align="center")
    return stem, image


def signature_move(data):
    data = mapping(data, "signature_move")
    lines = data.get("lines")
    if not isinstance(lines, list) or not 1 <= len(lines) <= 2:
        raise ValueError("signature_move.lines must contain one or two short lines.")
    image = load_background("05-your-ai-toxic-trait")
    draw = ImageDraw.Draw(image)
    subtitle(draw, "Your signature move", "#ffdad4")
    if len(lines) == 2:
        write(draw, text(lines[0], "signature_move.lines[0]"), CENTER, 516,
              126, "bold", align="center")
    write(draw, text(lines[-1], "signature_move.lines"), CENTER,
          723 if len(lines) == 2 else 627, 142, "pixel", "#ff6d74", align="center")
    if "description" in data:
        short_divider(draw, 824, "#a66a71")
        description = text(data["description"], "signature_move.description")
        rows, size = wrapped(description, "regular", 43, 740, 3)
        for i, row in enumerate(rows):
            write(draw, row, CENTER, 922 + i * 63, size, fill=GRAY, align="center")
    return "05-your-signature-move", image


def additional_stats(report):
    metrics = []
    if "overview" in report:
        metrics.extend(supporting(report["overview"], 4, "overview"))
    if "obsessions" in report:
        metrics.extend((metric(count, "topic count"), label)
                       for label, count in topic_counts(report["obsessions"]))
    if "build" in report:
        metrics.extend(supporting(report["build"], 3, "build"))
    elif "rhythm" in report:
        metrics.extend(rhythm_metrics(report["rhythm"])[1:])
    return [{"value": value, "label": label} for value, label in metrics]


def make_cards(report, assistant, theme="dark", custom_icon=None, only=None):
    name, preset_icons = identify(assistant, custom_icon)
    report = mapping(report, "report")
    if "sample" in report and type(report["sample"]) is not bool:
        raise ValueError("sample must be true or false.")
    scope = text(report["scope"], "scope") if "scope" in report else None
    modes = ("dark", "light") if theme == "both" else (theme,)
    if "notes" in report:
        images = []
        for stem, (base, first, second) in notes_art(report, name, preset_icons, theme, custom_icon, only):
            base.paste(first, mask=first.getchannel("A"))
            base.paste(second, mask=second.getchannel("A"))
            images.append((stem, base))
        sources = {mode: select_icon(name, preset_icons, mode, custom_icon)[1] for mode in modes}
        source = next(iter(sources.values())) if len(set(sources.values())) == 1 else sources
        return images, {"assistant": name, "icon_source": source, "scope": scope, "deck_style": "notes"}
    modes = tuple(mode for mode in modes if not only or only == f"01-the-numbers-{mode}")
    images = [cover(report, mode, name, preset_icons, custom_icon, scope) for mode in modes]
    slots = (
        (("obsessions", "02-your-ai-obsessions", obsessions),
         ("themes", "02-your-recurring-themes", themes)),
        (("personality", "03-your-ai-personality", personality),),
        (("build", "04-what-you-actually-built", build),
         ("work", "04-what-you-worked-on", work),
         ("rhythm", "04-your-usage-rhythm", rhythm)),
        (("toxic_trait", "05-your-ai-toxic-trait", toxic_trait),
         ("signature_move", "05-your-signature-move", signature_move)),
    )
    for slot in slots:
        for key, stem, render in slot:
            if key in report:
                if not only or only == stem:
                    images.append(render(report[key]))
                break

    for stem, image in images:
        light = stem.endswith("-light")
        frame = "#c6bdd1" if light else FRAME_COLORS[stem[:2]]
        frame_card(image, frame, report.get("sample"), light)

    icon_sources = {mode: select_icon(name, preset_icons, mode, custom_icon)[1] for mode in modes}
    icon_source = next(iter(icon_sources.values())) if len(set(icon_sources.values())) == 1 else icon_sources
    metadata = {"assistant": name, "icon_source": icon_source, "scope": scope}
    if not only and (stats := additional_stats(report)):
        metadata["additional_stats"] = stats
    return images, metadata


def run(args):
    report = json.loads(args.report.read_text(encoding="utf-8"))
    images, metadata = make_cards(report, args.assistant, args.cover, args.icon)

    args.out.mkdir(exist_ok=True, parents=True)
    paths = []
    with TemporaryDirectory(dir=args.out) as temporary:
        folder = Path(temporary)
        for stem, image in images:
            filename = f"{stem}.png"
            image.save(folder / filename)
            paths.append(args.out / filename)
        for destination in paths:
            (folder / destination.name).replace(destination)
    return {**metadata, "cards": [str(path) for path in paths]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path, help="JSON in the format described in references/report.md")
    parser.add_argument("--out", type=Path, required=True, help="Directory for the PNG files")
    parser.add_argument("--assistant", default="auto", help="Host assistant name or auto")
    parser.add_argument("--icon", type=Path, help="Optional raster icon, overriding the bundled icon")
    parser.add_argument("--cover", choices=("dark", "light", "both"), default="dark")
    try:
        print(json.dumps(run(parser.parse_args()), indent=2, ensure_ascii=False))
    except (ValueError, OSError) as exc:
        parser.exit(2, f"AI Wrapped: {exc}\n")


if __name__ == "__main__":
    main()
