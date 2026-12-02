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

from card_downloads import links_for

ROOT = Path(__file__).resolve().parent
SKILL = ROOT / "skills" / "ai-wrapped"
if (ROOT / "runtime-icons").is_dir():
    os.environ.setdefault("AI_WRAPPED_ICON_DIR", str(ROOT / "runtime-icons"))
sys.path.insert(0, str(SKILL / "scripts"))
from render import make_cards

GUIDE = """When the user asks for an AI Wrapped, run this workflow:
1. Identify the assistant product hosting this chat and pass its name (for example Claude, Claude Code, Codex, Grok Bot, Gemini, Mistral, or Meta Muse). Use the active product, even if it runs a different underlying model. Ask for the name if unclear. A custom local assistant can use its name and initials.
2. If the user asks to try the connector or see a sample, call preview_ai_wrapped immediately. It uses visibly marked sample data.
3. For a real recap, gather only the usage figures, dates, and working patterns the user supplies or the assistant can legitimately access. Ask for an export or a summary if you have no usable evidence. Count only the accessible period and never invent metrics or projects shipped. Keep raw transcripts, credentials, and private identifying details out of tool calls. Use aggregate figures and share-safe summaries only.
4. Build the report with the available sections and call render_ai_wrapped. Include the actual date range or coverage in scope. Show the individual cards and their PNG download links when provided. Note any missing sections. The renderer applies the approved design and the host icon.
"""

server = MCPServer(
    "AI Wrapped", instructions=GUIDE, version="1.0.0",
    description="Turn your AI usage into a five-card recap with your assistant’s icon.",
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


class Personality(Input):
    lead: Label
    name: Label
    description: Text


class Habit(Input):
    lines: list[Label] = Field(min_length=1, max_length=2)
    count: Count | None = None
    count_label: Label | None = None


class Report(Input):
    scope: Text = Field(description="Actual date range and source coverage, such as Jan–Nov 2026, 32 exported chats.")
    overview: Overview | None = None
    obsessions: list[Topic] | None = Field(default=None, min_length=1, max_length=5)
    personality: Personality | None = None
    build: Build | None = None
    toxic_trait: Habit | None = None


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
    """Render share-ready cards from the user's scoped aggregate usage and share-safe copy. Set assistant to your active host product. Include only available metrics and measured topic counts. A topic chart uses counts from the classified subset. The optional traits and outcomes must be grounded in the supplied evidence."""
    return cards_as_content(report.model_dump(exclude_none=True), assistant, cover)


if __name__ == "__main__":
    server.run(transport="stdio")
