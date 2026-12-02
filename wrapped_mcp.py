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
from pydantic import BaseModel, ConfigDict, Field

from card_downloads import links_for, story_url

ROOT = Path(__file__).resolve().parent
SKILL = ROOT / "skills" / "ai-wrapped"
if (ROOT / "runtime-icons").is_dir():
    os.environ.setdefault("AI_WRAPPED_ICON_DIR", str(ROOT / "runtime-icons"))
sys.path.insert(0, str(SKILL / "scripts"))
from render import make_cards

GUIDE = """When the user asks for an AI Wrapped, run this workflow:
1. Identify the assistant product hosting this chat and pass its name (for example Claude, Claude Code, Codex, Grok Bot, Gemini, Mistral, or Meta Muse). Use the active product, even if it runs a different underlying model. A custom local assistant can use its name and initials.
2. If the user asks to try the connector or see a sample, call preview_ai_wrapped immediately. It uses visibly marked sample data.
3. Search past chats, saved notes, memory, project activity, and supplied exports that are already accessible. Use the current conversation when there is no usable history. Label the actual scope. Track what you can verify from those records.
4. Use measured stats when the records support them. With notes or a limited chat, use qualitative cards for recurring themes, personality, work highlights and evidence-backed shifts over time, and a signature move. Include a few concrete, share-safe milestones or surprises in moments if supported. Leave unavailable sections out and generate an assistant-branded cover if no usable story is visible. Keep percentages, account-wide totals, and precise dates for records that support them. Send share-safe summaries and aggregates only.
5. Choose one featured value per stats card and give it a short label. Put the most telling value first in rhythm. Secondary figures appear in the recap details. Keep supporting copy to one short line where it adds a new detail. Call render_ai_wrapped in this turn without asking for an export, numbers, confirmation, or review. Offer the story_url as a named link, such as Open my AI Wrapped, when present. Show the cards and PNG download links when provided. Include a short scope note.
"""

server = MCPServer(
    "AI Wrapped", instructions=GUIDE, version="1.0.0",
    description="Turn accessible chats, notes, or usage data into shareable cards with your assistant’s icon.",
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


class Report(Input):
    scope: Text = Field(description="Actual date range and source coverage, such as saved project notes or this conversation only.")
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


def encode_image(image):
    with BytesIO() as output:
        image.save(output, format="JPEG", quality=86, optimize=True)
        return b64encode(output.getvalue()).decode("ascii")


def cards_as_content(report, assistant, theme):
    try:
        images, metadata = make_cards(report, assistant, theme)
    except (ValueError, OSError) as exc:
        raise ValueError(f"Could not render the report: {exc}") from None
    files = [name for name, _ in images]
    links = links_for(report, assistant, theme, files)
    details = {
        **metadata,
        "sample": bool(report.get("sample")),
        "cards": [f"{name}.jpg" for name in files],
        "dimensions": "1080 × 1350",
    }
    if links:
        details["png_downloads"] = links
        details["downloads_expire_in_minutes"] = 60
        details["story_url"] = story_url(report, assistant, theme)
    content = [TextContent(type="text", text=json.dumps(details, ensure_ascii=False))]
    content.extend(ImageContent(type="image", mimeType="image/jpeg", data=encode_image(image))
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
    report = json.loads((SKILL / "references" / "example.json").read_text(encoding="utf-8"))
    return cards_as_content(report, assistant, cover)


@server.tool(title="Render my AI Wrapped", annotations=ANNOTATIONS, structured_output=False)
def render_ai_wrapped(assistant: Host, report: Report, cover: Cover = "dark") -> list[TextContent | ImageContent]:
    """Render the user's Wrapped now using accessible evidence and the active assistant product. Use themes, work, and signature_move for observed stories from notes or a limited chat. Use overview and obsessions for measured usage and topic counts, and rhythm for measured timing. Include only grounded findings and return the cards without requesting an export or review."""
    return cards_as_content(report.model_dump(exclude_none=True), assistant, cover)


if __name__ == "__main__":
    server.run(transport="stdio")
