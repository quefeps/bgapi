"""Platform-neutral text layouts for Blockman and Discord messages.

The module is optional and dependency-free. A document is authored once as a
:class:`Card` and rendered for RongCloud (plain text) or Discord (content or
embed). It deliberately does not change the existing ``send_text`` APIs.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

DISCORD_CONTENT_LIMIT = 2000
DISCORD_EMBED_TITLE_LIMIT = 256
DISCORD_EMBED_DESCRIPTION_LIMIT = 4096
DISCORD_EMBED_FIELDS_LIMIT = 25
DISCORD_EMBED_FIELD_NAME_LIMIT = 256
DISCORD_EMBED_FIELD_VALUE_LIMIT = 1024
DISCORD_EMBED_FOOTER_LIMIT = 2048
GAME_COLOR_RE = re.compile(r"▢[0-9A-Fa-f]{8}")
_ELLIPSIS = "..."


def _is_zero_width(char: str) -> bool:
    if char in ("\u200b", "\u200c", "\u200d", "\ufe0f"):
        return True
    return unicodedata.combining(char) != 0


def display_width(text: str) -> int:
    """Return the approximate visible width of text.

    Game color tags are zero-width. Wide East Asian characters and emoji count
    as two columns; combining marks and zero-width joiners count as zero.
    """

    value = GAME_COLOR_RE.sub("", str(text))
    width = 0
    for char in value:
        if _is_zero_width(char):
            continue
        if unicodedata.east_asian_width(char) in ("W", "F"):
            width += 2
        else:
            width += 1
    return width


def strip_game_colors(text: str) -> str:
    """Remove ``▢RRGGBBAA`` style tags from text."""
    return GAME_COLOR_RE.sub("", str(text))


def truncate(text: str, width: int, *, ellipsis: str = _ELLIPSIS) -> str:
    """Truncate text to a visible width, preserving game color tags."""
    if width <= 0:
        return ""
    source = str(text)
    if display_width(source) <= width:
        return source
    suffix_width = display_width(ellipsis)
    budget = max(0, width - suffix_width)
    out: list[str] = []
    used = 0
    for unit, unit_width in _units(source):
        if unit_width == 0:
            out.append(unit)
            continue
        if used + unit_width > budget:
            break
        out.append(unit)
        used += unit_width
    return "".join(out).rstrip() + ellipsis


def wrap_text(text: str, width: int) -> list[str]:
    """Wrap text to a visible width without counting color tags."""
    if width <= 0:
        return []
    paragraphs = str(text).split("\n")
    lines: list[str] = []
    for paragraph in paragraphs:
        words = paragraph.split(" ")
        current = ""
        current_width = 0
        for word in words:
            word_width = display_width(word)
            if not current:
                if word_width <= width:
                    current, current_width = word, word_width
                else:
                    chunks = _split_visible(word, width)
                    lines.extend(chunks[:-1])
                    current = chunks[-1]
                    current_width = display_width(current)
                continue
            if current_width + 1 + word_width <= width:
                current += " " + word
                current_width += 1 + word_width
                continue
            lines.append(current)
            current, current_width = "", 0
            if word_width <= width:
                current, current_width = word, word_width
            else:
                chunks = _split_visible(word, width)
                lines.extend(chunks[:-1])
                current = chunks[-1]
                current_width = display_width(current)
        lines.append(current)
    return lines


def _units(text: str) -> Iterable[tuple[str, int]]:
    index = 0
    while index < len(text):
        match = GAME_COLOR_RE.match(text, index)
        if match:
            yield match.group(0), 0
            index = match.end()
            continue
        char = text[index]
        yield char, 0 if _is_zero_width(char) else (2 if unicodedata.east_asian_width(char) in ("W", "F") else 1)
        index += 1


def _split_visible(text: str, width: int) -> list[str]:
    chunks: list[str] = []
    current: list[str] = []
    current_width = 0
    for unit, unit_width in _units(text):
        if unit_width and current_width + unit_width > width:
            chunks.append("".join(current))
            current = []
            current_width = 0
        current.append(unit)
        current_width += unit_width
    if current:
        chunks.append("".join(current))
    return chunks or [""]


def escape_discord(text: str) -> str:
    """Escape user-provided Discord Markdown and mention syntax."""
    value = strip_game_colors(str(text))
    for char in ("\\", "*", "_", "~", "`", "|", ">", "[", "]"):
        value = value.replace(char, "\\" + char)
    value = value.replace("@everyone", "@\u200beveryone")
    value = value.replace("@here", "@\u200bhere")
    value = value.replace("<@", "<\u200b@")
    return value


def _truncate_chars(text: str, limit: int) -> str:
    if limit <= 0:
        return ""
    if len(text) <= limit:
        return text
    if limit <= len(_ELLIPSIS):
        return text[:limit]
    return text[: limit - len(_ELLIPSIS)] + _ELLIPSIS


def _pad(text: str, width: int, align: str) -> str:
    current = display_width(text)
    if current >= width:
        return truncate(text, width)
    padding = width - current
    if align == "right":
        return " " * padding + text
    if align == "center":
        left = padding // 2
        return " " * left + text + " " * (padding - left)
    return text + " " * padding


@dataclass(frozen=True, slots=True)
class Color:
    """A game color tag in the form ``▢AARRGGBB``."""

    value: str

    def __post_init__(self) -> None:
        raw = str(self.value).strip().lstrip("#").upper()
        if len(raw) == 6:
            raw = "FF" + raw
        if len(raw) != 8 or any(char not in "0123456789ABCDEF" for char in raw):
            raise ValueError("color must be 6 or 8 hexadecimal digits")
        object.__setattr__(self, "value", raw)

    @property
    def tag(self) -> str:
        return "▢" + self.value


class Block:
    """Base class for a card block."""


@dataclass(frozen=True, slots=True)
class Line(Block):
    text: str

    def __str__(self) -> str:
        return str(self.text)


@dataclass(frozen=True, slots=True)
class KeyValue(Block):
    key: str
    value: Any
    separator: str = ": "


@dataclass(frozen=True, slots=True)
class Divider(Block):
    char: str = "-"
    length: int | None = None


@dataclass(frozen=True, slots=True)
class Spacer(Block):
    count: int = 1


@dataclass(frozen=True, slots=True)
class Badge(Block):
    text: str
    prefix: str = "["
    suffix: str = "]"


@dataclass(frozen=True, slots=True)
class ProgressBar(Block):
    value: int | float
    maximum: int | float = 100
    width: int = 12
    filled: str = "█"
    empty: str = "░"
    label: str | None = None


@dataclass(frozen=True, slots=True)
class Table(Block):
    columns: Sequence[str]
    rows: Sequence[Sequence[Any]]
    widths: Sequence[int] | None = None
    alignments: Sequence[str] | None = None


class Section(Block):
    """A titled or untitled group of blocks."""

    __slots__ = ("title", "children")

    def __init__(self, *children: Block | str, title: str | None = None):
        if children and isinstance(children[0], str) and title is None:
            title = children[0]
            children = children[1:]
        self.title = title
        self.children = tuple(
            child if isinstance(child, Block) else Line(str(child))
            for child in children
        )


@dataclass(slots=True)
class Card:
    """A platform-neutral document that can be rendered for chat clients."""

    title: str
    sections: Sequence[Section | Block] = field(default_factory=tuple)
    subtitle: str | None = None
    footer: str | None = None
    color: int | str | None = None
    game_color: Color | str | None = None

    def render(self, platform: str, **kwargs: Any) -> str | dict[str, Any]:
        name = platform.strip().lower()
        if name in ("rongcloud", "blockman", "game"):
            return self.render_rongcloud(**kwargs)
        if name == "discord":
            return self.render_discord(**kwargs)
        raise ValueError("platform must be 'rongcloud' or 'discord'")

    def render_rongcloud(self, *, width: int = 32) -> str:
        lines: list[str] = []
        if self.title:
            lines.extend(wrap_text(self.title, width))
        if self.subtitle:
            lines.extend(wrap_text(self.subtitle, width))
        for block in self.sections:
            lines.extend(_render_plain_block(block, width))
        if self.footer:
            lines.extend(wrap_text(self.footer, width))
        while lines and not lines[-1]:
            lines.pop()
        if self.game_color is not None and lines:
            color = self.game_color if isinstance(self.game_color, Color) else Color(self.game_color)
            lines[0] = color.tag + lines[0]
        return "\n".join(lines)

    def render_discord(self, *, mode: str = "content", limit: int | None = None) -> str | dict[str, Any]:
        if mode == "content":
            return self._render_discord_content(limit=limit)
        if mode == "embed":
            return self._render_discord_embed()
        raise ValueError("Discord mode must be 'content' or 'embed'")

    def _render_discord_content(self, *, limit: int | None = None) -> str:
        lines: list[str] = []
        if self.title:
            lines.append("**" + escape_discord(self.title) + "**")
        if self.subtitle:
            lines.append(escape_discord(self.subtitle))
        for block in self.sections:
            lines.extend(_render_discord_block(block))
        if self.footer:
            lines.append(escape_discord(self.footer))
        content = "\n".join(lines).strip()
        return _truncate_chars(content, DISCORD_CONTENT_LIMIT if limit is None else limit)

    def _render_discord_embed(self) -> dict[str, Any]:
        description: list[str] = []
        fields: list[dict[str, str]] = []
        if self.subtitle:
            description.append(escape_discord(self.subtitle))
        for block in self.sections:
            if isinstance(block, Section):
                if block.title:
                    value = _render_discord_value(block.children)
                    if value and len(fields) < DISCORD_EMBED_FIELDS_LIMIT:
                        fields.append({
                            "name": _truncate_chars(escape_discord(block.title), DISCORD_EMBED_FIELD_NAME_LIMIT),
                            "value": _truncate_chars(value, DISCORD_EMBED_FIELD_VALUE_LIMIT),
                            "inline": False,
                        })
                    elif value:
                        description.append(value)
                else:
                    value = _render_discord_value(block.children)
                    if value:
                        description.append(value)
            else:
                value = _render_discord_value((block,))
                if value:
                    description.append(value)
        embed: dict[str, Any] = {}
        if self.title:
            embed["title"] = _truncate_chars(escape_discord(self.title), DISCORD_EMBED_TITLE_LIMIT)
        text = "\n".join(description).strip()
        if text:
            embed["description"] = _truncate_chars(text, DISCORD_EMBED_DESCRIPTION_LIMIT)
        if fields:
            embed["fields"] = fields
        if self.footer:
            embed["footer"] = {
                "text": _truncate_chars(escape_discord(self.footer), DISCORD_EMBED_FOOTER_LIMIT)
            }
        color = _discord_color(self.color)
        if color is not None:
            embed["color"] = color
        return embed


def _render_plain_block(block: Block | str, width: int) -> list[str]:
    if isinstance(block, str):
        return wrap_text(block, width)
    if isinstance(block, Line):
        return wrap_text(block.text, width)
    if isinstance(block, KeyValue):
        return wrap_text(f"{block.key}{block.separator}{block.value}", width)
    if isinstance(block, Divider):
        length = block.length if block.length is not None else min(max(width, 1), 16)
        return [block.char * length]
    if isinstance(block, Spacer):
        return [""] * max(0, int(block.count))
    if isinstance(block, Badge):
        return wrap_text(f"{block.prefix}{block.text}{block.suffix}", width)
    if isinstance(block, ProgressBar):
        return _render_progress(block, width)
    if isinstance(block, Table):
        return _render_table(block, width)
    if isinstance(block, Section):
        lines: list[str] = []
        if block.title:
            lines.extend(wrap_text(block.title, width))
        for child in block.children:
            lines.extend(_render_plain_block(child, width))
        return lines
    return []


def _render_progress(block: ProgressBar, width: int) -> list[str]:
    maximum = float(block.maximum)
    ratio = 0.0 if maximum <= 0 else max(0.0, min(1.0, float(block.value) / maximum))
    bar_width = max(1, min(int(block.width), max(1, width - 4)))
    filled = round(bar_width * ratio)
    bar = block.filled * filled + block.empty * (bar_width - filled)
    label = f"{block.label} " if block.label else ""
    return wrap_text(f"{label}{bar}", width)


def _render_table(block: Table, width: int) -> list[str]:
    columns = tuple(str(column) for column in block.columns)
    if not columns:
        return []
    rows = [[str(cell) for cell in row] for row in block.rows]
    if block.widths is not None:
        widths = [max(1, int(value)) for value in block.widths]
    else:
        widths = [display_width(column) for column in columns]
        for row in rows:
            for index, cell in enumerate(row[: len(widths)]):
                widths[index] = max(widths[index], display_width(cell))
    alignments = tuple(block.alignments or ("left",) * len(widths))
    gaps = max(0, len(widths) - 1)
    available = max(len(widths), width - gaps)
    while sum(widths) > available:
        largest = max(range(len(widths)), key=lambda index: widths[index])
        if widths[largest] <= 1:
            break
        widths[largest] -= 1
    header = " ".join(_pad(columns[i], widths[i], alignments[i]) for i in range(len(widths)))
    separator = " ".join("-" * widths[i] for i in range(len(widths)))
    lines = [header, separator]
    for row in rows:
        cells = [
            _pad(row[i] if i < len(row) else "", widths[i], alignments[i])
            for i in range(len(widths))
        ]
        lines.append(" ".join(cells).rstrip())
    return [truncate(line, width) for line in lines]


def _code_block(text: str) -> str:
    longest = max((len(match) for match in re.findall(r"`+", text)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}\n{text}\n{fence}"


def _render_discord_block(block: Block | str) -> list[str]:
    if isinstance(block, str):
        return [escape_discord(block)]
    if isinstance(block, Section):
        lines: list[str] = []
        if block.title:
            lines.append("**" + escape_discord(block.title) + "**")
        for child in block.children:
            lines.extend(_render_discord_block(child))
        return lines
    if isinstance(block, Divider):
        return ["-" * (block.length or 12)]
    if isinstance(block, Spacer):
        return [""] * max(0, int(block.count))
    if isinstance(block, Table):
        return [_code_block("\n".join(_render_table(block, 120)))]
    if isinstance(block, ProgressBar):
        return [escape_discord(line) for line in _render_progress(block, 32)]
    if isinstance(block, Badge):
        return [escape_discord(f"{block.prefix}{block.text}{block.suffix}")]
    if isinstance(block, KeyValue):
        return [f"**{escape_discord(block.key)}:** {escape_discord(str(block.value))}"]
    if isinstance(block, Line):
        return [escape_discord(block.text)]
    return []


def _render_discord_value(blocks: Sequence[Block | str]) -> str:
    lines: list[str] = []
    for block in blocks:
        lines.extend(_render_discord_block(block))
    return "\n".join(lines).strip()


def _discord_color(value: int | str | None) -> int | None:
    if value is None:
        return None
    if isinstance(value, int):
        return value if 0 <= value <= 0xFFFFFF else None
    raw = str(value).strip().lstrip("#")
    try:
        color = int(raw, 16)
    except ValueError:
        return None
    return color if 0 <= color <= 0xFFFFFF else None
