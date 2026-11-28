"""
Fence detection for markdown bound for Drive's markdown → Google Doc import.

History, because the module's name outlived its first job. Until 28 Nov 2026
this held `convert_fenced_blocks`, which rewrote every fenced block into
per-line inline-code spans before `do(create)`/`do(overwrite)` upload: on
23 Jul 2026 (mise-sejule) Google's import mangled code blocks into per-word
code runs, and inline code was the only form that imported clean.

Re-checked 28 Nov 2026 (mise-en-space-vivupi), live on the ITV Workspace:
raw fenced markdown (a language-tagged ``` block with indentation and a blank
line, plus a bare fence) imported as a NATIVE Docs code block — bracketed by
U+E907 in documents.get, syntax-highlighted runs in Roboto Mono, whitespace
kept — and the text/markdown export returned the fence intact (```py). The
mangle is gone, so the rewrite only degraded the result (inline pills where
Google now makes a real code block) and was retired. The Garni round-trip
probe saw the same clean import on 17 Aug 2026. The read side renders native
code blocks back as fences: extractors/doc_code_blocks.py.

What stays is the fence pattern, which the footnote and chip passes use to
mask code before parsing (tools/doc_footnotes.py, tools/doc_chips.py).
"""

import re

# Opening fence: optional indent, ``` or ~~~ (3+), optional info string.
# CommonMark forbids backticks in the info string of a backtick fence —
# that's what keeps `` `inline` `` usage from matching here.
_FENCE_OPEN_RE = re.compile(r"^(\s*)(`{3,}|~{3,})[ \t]*([^`\n]*)$")
