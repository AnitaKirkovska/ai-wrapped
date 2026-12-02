"""AI Wrapped MCP tools and portable render workflow."""

from base64 import b64encode
from io import BytesIO
import json
import os
from pathlib import Path
import sys
from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import ImageContent, TextContent, ToolAnnotations
from PIL import Image
from pydantic import BaseModel, ConfigDict, Field

from card_downloads import links_for, story_url

ROOT = Path(__file__).resolve().parent
SKILL = ROOT / "skills" / "ai-wrapped"
if (ROOT / "runtime-icons").is_dir():
    os.environ.setdefault("AI_WRAPPED_ICON_DIR", str(ROOT / "runtime-icons"))
sys.path.insert(0, str(SKILL / "scripts"))
from render import make_cards, note_sprite

GUIDE = """When the user asks for an AI Wrapped, run this workflow:
1. Identify the assistant product hosting this chat and pass its name (for example Claude, Claude Code, Codex, Grok Bot, Gemini, Mistral, or Meta Muse). Use the active product, even if it runs a different underlying model. A custom local assistant can use its name and initials.
2. If the user asks to try the connector or see a sample, call preview_ai_wrapped immediately. It uses visibly marked sample data.
3. Use accessible memory, saved notes, and the current conversation. Search past chats if the host already offers access. Scope the recap to those sources. A single remembered preference, concrete exchange, or working habit can support a card.
4. Default to the notes field. Use the few strongest observations about the user, up to four. Give each card one specific, share-safe detail in your own voice. Keep the tone playful and use exact quotes only when you have the wording. Choose titles that fit the observations. Return an empty notes list to render the cover alone when there are no usable observations. Use the measured report fields when the user specifically wants usage stats and the records support them.
5. Call render_ai_wrapped in this turn without asking the user for an export or approval. Present the returned images inline, in order. Include one short scope note if useful. After the cards, add one optional named link, Watch the animated cards, using story_url when present. If the host cannot display the images, offer the card links it supports.
"""

server = MCPServer(
    "AI Wrapped", instructions=GUIDE, version="1.0.0",
    description="Show what your assistant has picked up about you in shareable cards with an optional animated deck.",
)
ANNOTATIONS = ToolAnnotations(readOnlyHint=True, destructiveHint=False,
                              idempotentHint=True, openWorldHint=True)

Text = Annotated[str, Field(min_length=1, max_length=200)]
Label = Annotated[str, Field(min_length=1, max_length=90)]
Host = Annotated[str, Field(min_length=1, max_length=60)]
Count = Annotated[int, Field(strict=True, ge=0, le=10**15)]
Cover = Literal["dark", "light", "both"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Metric(Input):
    value: Count | Label
    label: Label


class Overview(Metric):
    stats: list[Metric] = Field(default_factory=list, max_length=4)


class Build(Metric):
    stats: list[Metric] = Field(default_factory=list, max_length=3)


class Topic(Input):
    label: Label
    count: Annotated[Count, Field(gt=0)]


class Theme(Input):
    label: Label
    description: Annotated[str, Field(min_length=1, max_length=140)] | None = None


class Personality(Input):
    lead: Label
    name: Label
    description: Text | None = None


class Habit(Input):
    lines: list[Label] = Field(min_length=1, max_length=2)
    count: Count | None = None
    count_label: Label | None = None


class Work(Input):
    headline: Label
    highlights: list[Label] = Field(default_factory=list, max_length=3)
    timeline: Text | None = Field(default=None, description="A concise, evidenced shift across the covered period.")


class SignatureMove(Input):
    lines: list[Label] = Field(min_length=1, max_length=2)
    description: Text | None = None


class Moment(Input):
    title: Label
    detail: Text
    when: Label | None = None


class Note(Input):
    title: Annotated[str, Field(min_length=1, max_length=60)]
    lines: list[Label] = Field(min_length=1, max_length=2)
    detail: Annotated[str, Field(min_length=1, max_length=120)] | None = None
    layout: Literal["reveal", "pair"] = "reveal"


class Report(Input):
    scope: Text = Field(description="Actual date range and source coverage, such as saved project notes or this conversation only.")
    notes: list[Note] | None = Field(default=None, max_length=4, description="Default deck. One observed user behavior per card, in the assistant's voice. An empty list renders the cover alone.")
    overview: Overview | None = None
    obsessions: list[Topic] | None = Field(default=None, min_length=1, max_length=5, description="Measured topic counts. Use this or themes.")
    themes: list[Theme] | None = Field(default=None, min_length=1, max_length=4, description="Observed themes and interpretations, without counts or rankings.")
    personality: Personality | None = None
    build: Build | None = Field(default=None, description="Measured output. Choose one of build, work, or rhythm.")
    work: Work | None = Field(default=None, description="Observed work mix, highlights, and optional timeline.")
    rhythm: list[Metric] | None = Field(default=None, min_length=1, max_length=4, description="Measured usage timing. Put the featured value first and any other metrics in the entries that follow.")
    toxic_trait: Habit | None = Field(default=None, description="An observed recurring phrase. Use this or signature_move.")
    signature_move: SignatureMove | None = Field(default=None, description="A concrete observed working habit or technique, in your own words.")
    moments: list[Moment] | None = Field(default=None, min_length=1, max_length=3, description="Specific share-safe milestones or surprises from accessible evidence. Include dates only when known.")


def encode_image(image, size, quality):
    with BytesIO() as output:
        if image.size != size:
            image = image.resize(size, resample=Image.Resampling.LANCZOS)
        image.save(output, format="JPEG", quality=quality, optimize=True)
        return b64encode(output.getvalue()).decode("ascii")


def cards_as_content(report, assistant, theme):
    try:
        images, metadata = make_cards(report, assistant, theme)
    except (ValueError, OSError) as exc:
        raise ValueError(f"Could not render the report: {exc}") from None
    files = [name for name, _ in images]
    notes_deck = metadata.get("deck_style") == "notes"
    size, quality = ((720, 900), 76) if notes_deck else ((1080, 1350), 86)
    links = links_for(report, assistant, theme, files)
    details = {
        **metadata,
        "sample": bool(report.get("sample")),
        "cards": [f"{name}.jpg" for name in files],
        "dimensions": f"{size[0]} × {size[1]}",
    }
    if links:
        details["png_downloads"] = links
        details["downloads_expire_in_minutes"] = 60
        details["story_url"] = story_url(report, assistant, theme)
    content = [TextContent(type="text", text=json.dumps(details, ensure_ascii=False))]
    content.extend(ImageContent(type="image", mimeType="image/jpeg", data=encode_image(image, size, quality))
                   for _, image in images)
    return content


@server.resource("ai-wrapped://guide", name="AI Wrapped workflow", mime_type="text/plain")
def workflow() -> str:
    return GUIDE


@server.prompt(name="ai_wrapped", title="Make my AI Wrapped")
def prompt() -> str:
    return GUIDE


@server.tool(title="Get the AI Wrapped workflow", annotations=ANNOTATIONS)
def start_ai_wrapped() -> str:
    """Start here when the user asks to make a personal AI Wrapped."""
    return GUIDE


@server.tool(title="Preview AI Wrapped", annotations=ANNOTATIONS, structured_output=False)
def preview_ai_wrapped(assistant: Host, cover: Cover = "dark") -> list[TextContent | ImageContent]:
    """Render a visibly labeled sample with the current assistant's icon. Use when the user wants to test the connector or see the design. assistant is the active host product, such as Claude, Codex, Gemini, Grok Bot, Mistral, or Meta Muse."""
    return cards_as_content(load_sample(), assistant, cover)


def load_sample():
    return json.loads((SKILL / "references" / "notes-example.json").read_text(encoding="utf-8"))


@server.tool(title="Render my AI Wrapped", annotations=ANNOTATIONS, structured_output=False)
def render_ai_wrapped(assistant: Host, report: Report, cover: Cover = "dark") -> list[TextContent | ImageContent]:
    """Render the user's AI Wrapped now. Use notes for a few personal observations from accessible memory or chat. Show the returned images inline and offer story_url as the optional Watch the animated cards link. For a measured recap the user requests, use the verified usage fields."""
    return cards_as_content(report.model_dump(exclude_none=True), assistant, cover)


if __name__ == "__main__":
    server.run(transport="stdio")
