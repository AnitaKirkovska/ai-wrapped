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
COLOR_PAIRS = (
    ("#a2e532", "#d0f958"),
    ("#21b7f0", "#55e2f8"),
    ("#f27b35", "#ffad61"),
    ("#f85279", "#ff8191"),
    ("#ffd342", "#ffe47b"),
)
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


def stat_row(draw, records, y, value_size, label_size, ink, muted, gutter=18):
    stride = (RIGHT - LEFT) / len(records)
    for index, (value, label) in enumerate(records):
        x = LEFT + index * stride
        write(draw, value, x, y, value_size, "pixel", ink, width=stride - gutter)
        write(draw, label, x, y + round(value_size * 0.86), label_size,
              fill=muted, width=stride - gutter + 6)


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
    ink, muted, rule = (
        ("#17151c", "#4e4a55", "#e7e5eb") if theme == "light"
        else ("#f8f6ff", "#c5c0d0", "#423c53")
    )
    draw = ImageDraw.Draw(image)
    if "overview" in report:
        overview = report["overview"]
        value, label = metric_pair(overview, "overview")
        write(draw, value, CENTER, 992, 171, "pixel", ink, align="center")
        write(draw, label, CENTER, 1068, 44, fill=ink, align="center")
        stats = supporting(overview, 4, "overview")
        if stats:
            divider(draw, 1131, rule)
            stat_row(draw, stats, 1213, 49, 25, ink, muted)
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


def bar(image, values):
    # Size each segment from the same integer counts used for the labels.
    w, h = RIGHT - LEFT, 92
    total = sum(values)
    endpoints = [0] + [round(w * sum(values[:i]) / total) for i in range(1, len(values)+1)]
    segments = [(x, end, hex_rgb(a), hex_rgb(b)) for (x, end), (a, b)
                in zip(zip(endpoints, endpoints[1:]), COLOR_PAIRS)]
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
    for x in endpoints[1:-1]:
        if 0 < x < w-1:
            outline.rectangle((x-1, 0, x, h), fill="#1b2812")
    mask = Image.new("L", (w, h))
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w-1, h-1), radius=15, fill=255)
    image.paste(chart, (LEFT, 640), mask)


def obsessions(entries):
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
    counts = [count for _, count in topics]
    shares = round_shares(counts)
    stem = "02-your-ai-obsessions"
    image = load_background(stem)
    draw = ImageDraw.Draw(image)
    subtitle(draw, "Your AI obsessions", "#e3f4c2")
    rows, size = wrapped(topics[0][0], "bold", 131, 518, 2)
    first_baseline = 543 - 138 * (len(rows) - 1)
    for index, row in enumerate(rows):
        write(draw, row, LEFT, first_baseline + 138*index, size, "bold", width=518)
    write(draw, f"{shares[0]}%", RIGHT, 541, 181, "pixel", "#c8fa54", align="right", width=380)
    bar(image, counts)
    for index, ((label, _), share) in enumerate(zip(topics[1:], shares[1:])):
        baseline = 844 + index * 106
        draw.ellipse((LEFT, baseline-23, LEFT+18, baseline-5), fill=COLOR_PAIRS[index+1][0])
        write(draw, label, 124, baseline, 37, width=710)
        write(draw, f"{share}%", RIGHT, baseline, 41, align="right", width=148)
        if index < len(topics) - 2:
            divider(draw, baseline + 36)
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
    write(draw, value, CENTER, 743, 560, "pixel", "#5cf1f9", align="center", width=800)
    write(draw, label, CENTER, 850, 61, align="center")
    stats = supporting(data, 3, "build")
    if stats:
        divider(draw, 1015)
        stat_row(draw, stats, 1144, 71, 33, IVORY, "#bcdadd")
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


def rhythm(entries):
    if not isinstance(entries, list) or not 1 <= len(entries) <= 4:
        raise ValueError("rhythm must contain one to four metrics.")
    image = load_background("04-what-you-actually-built")
    draw = ImageDraw.Draw(image)
    subtitle(draw, "Your usage rhythm", "#c1f6f7")
    metrics = [metric_pair(entry, f"rhythm[{i}]") for i, entry in enumerate(entries)]
    midpoint = (len(entries) + 1) // 2
    if len(entries) < 3:
        stat_row(draw, metrics, 701, 139, 44, "#5cf1f9", IVORY, gutter=54)
    else:
        stat_row(draw, metrics[:midpoint], 527, 117, 41, "#5cf1f9", IVORY, gutter=54)
        divider(draw, 742)
        stat_row(draw, metrics[midpoint:], 949, 117, 41, "#5cf1f9", IVORY, gutter=54)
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
    if len(quote) == 2:
        write(draw, quote[0], CENTER, 518, 182, "bold", align="center")
    write(draw, quote[-1], CENTER, 733 if len(quote) == 2 else 630, 174, "pixel", "#ff6d74", align="center")
    if "count" in data or "count_label" in data:
        divider(draw, 978)
        value = metric(data.get("count"), "toxic_trait.count")
        label = text(data.get("count_label"), "toxic_trait.count_label")
        write(draw, value, 150, 1148, 107, "pixel", width=212)
        write(draw, label, 379, 1144, 43, fill="#ffd8d5", width=617)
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


def make_cards(report, assistant, theme="dark", custom_icon=None, only=None):
    name, preset_icons = identify(assistant, custom_icon)
    report = mapping(report, "report")
    if "sample" in report and type(report["sample"]) is not bool:
        raise ValueError("sample must be true or false.")
    scope = text(report["scope"], "scope") if "scope" in report else None
    modes = ("dark", "light") if theme == "both" else (theme,)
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
        draw = ImageDraw.Draw(image)
        light = stem.endswith("-light")
        frame = "#c6bdd1" if light else FRAME_COLORS[stem[:2]]
        draw.rectangle((38, 43, WIDTH - 39, HEIGHT - 49), outline=frame, width=2)
        if report.get("sample"):
            write(draw, "SAMPLE DATA", CENTER, 1326, 17, "mono",
                  "#4e4a55" if light else "#c5c0d0", align="center")

    icon_sources = {mode: select_icon(name, preset_icons, mode, custom_icon)[1] for mode in modes}
    icon_source = next(iter(icon_sources.values())) if len(set(icon_sources.values())) == 1 else icon_sources
    return images, {"assistant": name, "icon_source": icon_source, "scope": scope}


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
