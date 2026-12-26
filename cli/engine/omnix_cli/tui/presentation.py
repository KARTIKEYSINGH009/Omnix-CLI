"""Terminal-native branding, semantic themes, readable output and artifact diffs."""

from __future__ import annotations

import difflib
import os
import re
from collections.abc import Callable
from dataclasses import dataclass, field

from prompt_toolkit.document import Document
from prompt_toolkit.formatted_text import StyleAndTextTuples
from prompt_toolkit.lexers import Lexer
from prompt_toolkit.styles import Style

from omnix_cli.tui.workspace import artifact_snapshot as artifact_snapshot
from omnix_cli.tui.workspace import clean as clean
from omnix_cli.tui.workspace import project_context as project_context

PIXEL_MARK = (
    "         BBAAAAAAB          ",
    "     BAWWWWWWWWWWWWWAAB     ",
    "   BWWWWWWWWWWWWWWWWWWWAB   ",
    "  AWWWWWWWAAB   BAAAAAAAAB  ",
    " AWWWWWWWA        BAAAAAAAB ",
    " AWWWWWWWB         BAAAAAAB ",
    " BWWWWWWWA         AAAAAAAB ",
    "  AWWWWWAABB    BBAAAAAAAB  ",
    "   BAAAAAAAAAAAAAAAAAAAAB   ",
    "      BAAAAAAAAAAAAAAB      ",
    "          BBBBBBBB          ",
)
THEMES = ("black", "blue", "white", "light", "terminal", "mono", "slate")


def ascii_mode() -> bool:
    return os.environ.get("OMNIX_ASCII", "").lower() in {"1", "true", "yes"}


def logo() -> StyleAndTextTuples:
    glyph = "#" if ascii_mode() else "█"
    tones = {"W": "class:logo.light", "A": "class:accent", "B": "class:logo.shadow"}
    return _logo_rows(glyph, tones)


def _logo_rows(glyph: str, tones: dict[str, str]) -> StyleAndTextTuples:
    result: StyleAndTextTuples = []
    for index, row in enumerate(PIXEL_MARK):
        result.extend((tones.get(c, ""), glyph if c != " " else " ") for c in row)
        if index < len(PIXEL_MARK) - 1:
            result.append(("", "\n"))
    return result


def theme_style(theme: str, no_color: bool = False) -> Style:
    if no_color or theme == "mono":
        return Style.from_dict({"selected": "reverse", "heading": "bold"})
    if theme == "terminal":
        return Style.from_dict(
            {
                "selected": "reverse",
                "heading": "bold",
                "add": "ansigreen",
                "delete": "ansired",
                "error": "ansired",
                "warning": "ansiyellow",
            }
        )
    light = theme in {"light", "white"}
    black = theme == "black"
    if black:
        return Style.from_dict(
            {
                "": "bg:#000000 #f2f2f2",
                "base": "bg:#000000 #f2f2f2",
                "input": "bg:#111111 #f2f2f2",
                "context": "bg:#111111 #f2f2f2",
                "muted": "#a6a6a6",
                "accent": "#e4e4e7",
                "heading": "bold #ffffff",
                "selected": "noreverse bg:#303030 #ffffff",
                "add": "bg:#183322 #a9e4ba",
                "delete": "bg:#3a2226 #f0b2ba",
                "error": "#f0adb6",
                "warning": "#eacb93",
                "logo.light": "#f2f2f2",
                "logo.shadow": "#777777",
            }
        )
    return Style.from_dict(
        {
            "": "bg:#eef2f7 #17273d" if light else "bg:#182333 #eaf1fc",
            "base": "bg:#eef2f7 #17273d" if light else "bg:#182333 #eaf1fc",
            "input": "bg:#dce5ef #17273d" if light else "bg:#223246 #eaf1fc",
            "context": "bg:#dce5ef #17273d" if light else "bg:#223246 #eaf1fc",
            "muted": "#435975" if light else "#b2c2d8",
            "accent": "#2559ad" if light else "#a6c8ff",
            "heading": "bold #2559ad" if light else "bold #a6c8ff",
            "selected": "noreverse bg:#2559ad #ffffff" if light else "noreverse bg:#304c75 #eaf1fc",
            "add": "bg:#d4eadc #185b31" if light else "bg:#203c36 #b4e5c2",
            "delete": "bg:#f4dce1 #842d3e" if light else "bg:#422d3b #f0b2ba",
            "error": "#842d3e" if light else "#f0adb6",
            "warning": "#755019" if light else "#eacb93",
            "logo.light": "#2559ad" if light else "#d9e9ff",
            "logo.shadow": "#435975" if light else "#6a91cf",
        }
    )


class TranscriptLexer(Lexer):
    def lex_document(self, document: Document) -> Callable[[int], StyleAndTextTuples]:
        def line(number: int) -> StyleAndTextTuples:
            text = document.lines[number]
            style = ""
            if text.startswith("+ "):
                style = "class:add"
            elif text.startswith("- "):
                style = "class:delete"
            elif text.startswith(("Failed", "Interrupted")):
                style = "class:error"
            elif text.startswith(("You", "Master", "Running /", "Saved artifact", "@@")):
                style = "class:heading"
            return [(style, text)]

        return line


@dataclass
class Patch:
    path: str
    before: str
    after: str
    expanded: bool = True

    def lines(self) -> list[str]:
        raw = list(difflib.unified_diff(self.before.splitlines(), self.after.splitlines(), n=3))
        added = sum(x.startswith("+") and not x.startswith("+++") for x in raw)
        removed = sum(x.startswith("-") and not x.startswith("---") for x in raw)
        summary = f"Saved artifact {clean(self.path)} (+{added} -{removed})"
        if not self.expanded:
            return [summary + " [collapsed; /changes to expand]"]
        result = [summary, "  old   new  content"]
        old = new = 0
        for row in raw[2:202]:
            if row.startswith("@@"):
                match = re.match(r"@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@", row)
                if match:
                    old, new = map(int, match.groups())
                result.append(row)
            elif row.startswith("+"):
                result.append(f"+      {new:>4}  {clean(row[1:])}")
                new += 1
            elif row.startswith("-"):
                result.append(f"- {old:>4}        {clean(row[1:])}")
                old += 1
            else:
                result.append(f"  {old:>4} {new:>4}  {clean(row[1:])}")
                old += 1
                new += 1
        if len(raw) > 202:
            result.append(
                "[Patch display limited to 200 lines; inspect the saved artifact for more.]"
            )
        result.append("Generated content saved locally; application source was not applied.")
        return result


@dataclass
class Entry:
    heading: str
    text: str = ""
    patches: list[Patch] = field(default_factory=list)

    def render(self) -> str:
        blocks = [clean(self.heading), clean(self.text)]
        blocks.extend("\n".join(p.lines()) for p in self.patches)
        return "\n".join(x for x in blocks if x)


def artifact_changes(before: dict[str, str], after: dict[str, str]) -> list[Patch]:
    return [
        Patch(path, before.get(path, ""), body)
        for path, body in after.items()
        if before.get(path) != body
    ]
