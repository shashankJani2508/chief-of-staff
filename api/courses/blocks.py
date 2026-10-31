"""The Block schema: a faithful TRANSCRIPTION of a handwritten page (docs/COURSES_CONTRACT.md, CHANGE 2).

Every model forbids unknown fields, so nothing the model invents outside the schema survives. Any word the
model could not read is `[?]`, and code (not trust) then marks the block `uncertain`.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

MAX_BLOCKS = 300
MAX_TEXT = 4000
UNREADABLE = "[?]"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class _Texty(_Strict):
    @model_validator(mode="after")
    def _flag_unreadable(self) -> Any:
        if hasattr(self, "text") and UNREADABLE in str(self.text) and hasattr(self, "uncertain"):
            self.uncertain = True
        return self


class TextBlock(_Texty):
    type: Literal["text"] = "text"
    text: str = Field(max_length=MAX_TEXT)
    style: Literal["normal", "heading", "underlined", "struck"] = "normal"
    uncertain: bool = False


class BulletBlock(_Texty):
    type: Literal["bullet"] = "bullet"
    level: int = Field(default=0, ge=0, le=4)
    text: str = Field(max_length=MAX_TEXT)
    uncertain: bool = False


class CheckboxBlock(_Texty):
    type: Literal["checkbox"] = "checkbox"
    checked: bool = False
    level: int = Field(default=0, ge=0, le=4)
    text: str = Field(max_length=MAX_TEXT)
    uncertain: bool = False


class BoxBlock(_Strict):
    type: Literal["box"] = "box"
    children: list[Block] = Field(max_length=MAX_BLOCKS)


class TableBlock(_Strict):
    type: Literal["table"] = "table"
    rows: list[list[str]] = Field(max_length=200)


class Node(_Strict):
    text: str = Field(max_length=MAX_TEXT)
    children: list[Node] = Field(default_factory=list, max_length=100)


class TreeBlock(_Strict):
    type: Literal["tree"] = "tree"
    root: Node


class DiagramNode(_Strict):
    id: str = Field(max_length=40)
    text: str = Field(max_length=MAX_TEXT)
    boxed: bool = False


class DiagramEdge(_Strict):
    from_: str = Field(alias="from", max_length=40)
    to: str = Field(max_length=40)
    label: str | None = Field(default=None, max_length=MAX_TEXT)


class DiagramBlock(_Strict):
    type: Literal["diagram"] = "diagram"
    nodes: list[DiagramNode] = Field(max_length=100)
    edges: list[DiagramEdge] = Field(default_factory=list, max_length=200)


class DrawingBlock(_Strict):
    type: Literal["drawing"] = "drawing"
    note: str = Field(max_length=500)


Block = Annotated[
    TextBlock | BulletBlock | CheckboxBlock | BoxBlock | TableBlock | TreeBlock | DiagramBlock | DrawingBlock,
    Field(discriminator="type"),
]

BoxBlock.model_rebuild()
Node.model_rebuild()


class Transcription(_Strict):
    """What the vision model returns (and what PATCH accepts): the page as ordered blocks."""

    blocks: list[Block] = Field(max_length=MAX_BLOCKS)


def flatten(block: Any) -> list[str]:
    """Readable plain lines for search indexing only (never shown as the note)."""
    t = block.type
    if t in ("text", "bullet"):
        return [block.text]
    if t == "checkbox":
        return [f"{'[x]' if block.checked else '[ ]'} {block.text}"]
    if t == "box":
        return [line for child in block.children for line in flatten(child)]
    if t == "table":
        return [" | ".join(row) for row in block.rows]
    if t == "tree":
        out: list[str] = []

        def walk(n: Node, depth: int) -> None:
            out.append(f"{'  ' * depth}{n.text}")
            for c in n.children:
                walk(c, depth + 1)

        walk(block.root, 0)
        return out
    if t == "diagram":
        names = {n.id: n.text for n in block.nodes}
        lines = [n.text for n in block.nodes]
        lines += [f"{names.get(e.from_, e.from_)} -> {names.get(e.to, e.to)}" + (f" ({e.label})" if e.label else "")
                  for e in block.edges]
        return lines
    return [block.note]
