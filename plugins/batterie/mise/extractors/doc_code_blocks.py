"""
Google Docs native code blocks, rendered as fenced markdown (mise-en-space-vivupi).

Docs has a native code block (Insert > Building blocks > Code block), and
since some point after 23 Jul 2026 Drive's markdown import turns a ``` fence
into one. In documents.get it arrives as ordinary paragraphs bracketed by a
private-use marker, U+E907 (measured 28 Nov 2026 on an ITV import):

    paragraph  "\\ue907" + "def add(a, b):\\n"   <- marker opens the block,
    paragraph  "    return a + b  # sum\\n"          first line follows it
    paragraph  "\\n"
    paragraph  "print(add(1, 2))\\n"
    paragraph  "\\ue907" + "\\n"                     <- marker alone closes it

The runs inside are split by syntax highlighting, all in a monospace font, so
rendering them run by run gave per-word backtick spans (`def` `add(a, b):`).
This pass groups the bracketed paragraphs into one synthetic element,
{"codeBlock": "<fenced markdown>"}, which the extractor emits verbatim. The
block's language reaches the text/markdown export (```py) but not the Docs
API, so the fence carries none.

Two guards keep a block from swallowing prose, because older docs are not so
tidy: the mangled imports of July 2026 carried the marker on a block's first
line with no closing marker (handoffs/2026-07-23). So a paragraph with text
but no monospace run ends the block (code lines are always monospace), and a
marker followed by text inside a block opens a new block rather than closing.
"""

from typing import Any, Iterator

CODE_BLOCK_MARKER = "\ue907"
# The extractor's own inline-code fonts (extractors/docs.py _apply_text_formatting).
_MONOSPACE = {"Courier New", "Roboto Mono", "Consolas", "Source Code Pro", "Monaco",
              "Menlo", "Fira Code", "JetBrains Mono", "Inconsolata"}


def _runs(paragraph: dict[str, Any]) -> list[dict[str, Any]]:
    return [el["textRun"] for el in paragraph.get("elements", []) if "textRun" in el]


def _paragraph_text(paragraph: dict[str, Any]) -> str:
    return "".join(r.get("content") or "" for r in _runs(paragraph))  # null content occurs (test_negative_paths)


def _is_prose(paragraph: dict[str, Any], text: str) -> bool:
    """Text with no monospace run: never a code line."""
    if not text.strip():
        return False
    fonts = {((r.get("textStyle") or {}).get("weightedFontFamily") or {}).get("fontFamily") for r in _runs(paragraph)}
    return not fonts & _MONOSPACE


def _fence(lines: list[str]) -> dict[str, Any]:
    body = "\n".join(line.replace("\v", "\n") for line in lines)
    fence = "```"
    while fence in body:  # a code line that is itself a fence needs a longer one
        fence += "`"
    return {"codeBlock": f"{fence}\n{body}\n{fence}\n"}


def group_code_blocks(elements: list[dict[str, Any]]) -> Iterator[dict[str, Any]]:
    """Yield elements unchanged, except each marker-bracketed run of paragraphs,
    which becomes one {"codeBlock": ...} element. An unclosed block (no closing
    marker before the elements end, or prose) is still emitted as code."""
    lines: list[str] | None = None
    for element in elements:
        paragraph = element.get("paragraph")
        text = _paragraph_text(paragraph) if paragraph is not None else None
        if lines is not None:
            if paragraph is None or text is None or (not text.startswith(CODE_BLOCK_MARKER) and _is_prose(paragraph, text)):
                yield _fence(lines)  # a table, break or prose ends the block; handled below
                lines = None
            elif text.startswith(CODE_BLOCK_MARKER):
                rest = text[len(CODE_BLOCK_MARKER):].removesuffix("\n")
                yield _fence(lines)
                lines = [rest] if rest else None  # marker + text: the next block's opening line
                continue
            else:
                lines.append(text.removesuffix("\n"))
                continue
        if text is not None and text.startswith(CODE_BLOCK_MARKER):
            lines = [text[len(CODE_BLOCK_MARKER):].removesuffix("\n")]
            continue
        yield element
    if lines is not None:
        yield _fence(lines)
