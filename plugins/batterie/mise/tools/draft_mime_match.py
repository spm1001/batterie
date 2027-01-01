"""
Text matching and replacement helpers for Gmail draft MIME parts (mise-gujuku, mise-jigegu).

Pure functions — split from tools/draft_mime.py to keep both modules well under
the 500-line module cap.

Matching runs in tiers (orchestrated by tools/draft_mime.plan_draft_edit):
1. Strict (wrap=False, fold_quotes=False): exact whitespace and quotes (plus HTML
   entity spellings like &amp;, &#39;, &apos;, &quot; in text/html). Never disturbs
   edits that already match verbatim.
2. Soft-wrap (wrap=True, fold_quotes=False): single ASCII spaces (" ") may match a
   single soft-wrap newline (never blank/whitespace-only paragraph breaks; multi-space
   runs like "  " remain literal; quoted lines only cross same-depth ">" prefixes).
3. Quote-folded without wrap (wrap=False, fold_quotes=True): folds straight/curly
   quotes without enabling wrapping, so an unrelated line break elsewhere does not
   interfere when only quotes differ.
4. Quote-folded with wrap (wrap=True, fold_quotes=True): both soft-wrap and quote
   folding together as the final fallback.
"""

from __future__ import annotations

import html
import re

_QUOTE_CHARS = "'\"\u2018\u2019\u201c\u201d"
_QUOTE_PREFIX = re.compile(r"^[ \t]*(?:>[ \t]*)*")

# Single soft-wrap gap (for a single literal " " in find): never matches blank or
# whitespace-only paragraph break lines, never matches 2+ spaces, never eats literal ">".
_WRAP_SPACE_GAP = r"(?: |(?<![\r\n])[ \t]*\r?\n[ \t]*(?![ \t]*(?:\r?\n|$)))"

# Markup a match must never land in: comments, style/script bodies, and tags
# (whose attributes — alt, title, style, href — are not the text a reader sees).
_HTML_NON_TEXT = re.compile(
    r"(<!--.*?-->|<style\b.*?</style\s*>|<script\b.*?</script\s*>|<[^>]*>)",
    re.S | re.I,
)

# A character reference in a text node: &amp; &#39; &#x27; &nbsp;
_CHAR_REF = re.compile(r"&(?:#[0-9]+|#[xX][0-9a-fA-F]+|[A-Za-z][A-Za-z0-9]*);")


def _crlf_normalised(text: str, message_crlf: bool) -> bool:
    """True when it is safe to edit text in LF form and convert back to CRLF.

    Every line break is CRLF — or there is none, in a CRLF message, so that a
    replacement carrying a line break does not insert a bare LF."""
    if "\r\n" in text:
        return "\n" not in text.replace("\r\n", "")
    return "\n" not in text and message_crlf


def html_forms(find: str) -> list[str]:
    """The spellings a plain-text phrase may take in an HTML source, verbatim first."""
    base = html.escape(find, quote=False)
    forms = [find, base]
    for apos in ("'", "&#39;", "&#x27;"):
        for quot in ('"', "&quot;"):
            forms.append(base.replace("'", apos).replace('"', quot))
    seen: list[str] = []
    for f in forms:
        if f not in seen:
            seen.append(f)
    return seen


def html_replacement(content: str) -> str:
    """Plain-text replacement rendered for the HTML part: escaped, line breaks as <br>."""
    # quote=False: the replacement only ever lands in a text node (see _edit_html).
    return html.escape(content, quote=False).replace("\n", "<br>")


def _text_segments(source: str) -> list[str]:
    """source split so that even indexes are text nodes and odd ones are markup."""
    return _HTML_NON_TEXT.split(source)


def visible_text_count(source: str, find: str) -> int:
    """How often find appears in the HTML's visible text — a diagnostic, never an edit target."""
    visible = "".join(_text_segments(source)[0::2])
    visible = html.unescape(visible).replace("\xa0", " ")
    squash = lambda s: re.sub(r"\s+", " ", s)
    return squash(visible).count(squash(find))


def _quote_depth(line: str) -> int:
    m = _QUOTE_PREFIX.match(line)
    return m.group(0).count(">") if m else 0


def _quote_continuation(content: str, find: str, depth: int) -> str:
    """Prefix continuation lines inside a quote ONLY when the caller did not already quote them."""
    if not depth or "\n" not in content or "\n" in find:
        return content
    lines = content.split("\n")
    prefix = "> " * depth
    return "\n".join(
        [lines[0]] + [ln if _quote_depth(ln) >= depth else prefix + ln for ln in lines[1:]]
    )


def _plain_token_regex(token: str, fold_quotes: bool) -> str:
    if not fold_quotes:
        return re.escape(token)
    out: list[str] = []
    for ch in token:
        if ch in "'\u2018\u2019":
            out.append(r"['\u2018\u2019]")
        elif ch in '"\u201c\u201d':
            out.append(r'["\u201c\u201d]')
        else:
            out.append(re.escape(ch))
    return "".join(out)


def _plain_pattern(
    find: str,
    *,
    wrap: bool,
    fold_quotes: bool,
    quote_depth: int = 0,
) -> re.Pattern[str]:
    """Compile plain-text matcher; only single ' ' tokens expand to soft-wrap gaps."""
    if quote_depth > 0:
        q_prefix = r"[ \t]*>" * quote_depth + r"[ \t]*"
        gap = rf"(?: |(?<![\r\n])[ \t]*\r?\n{q_prefix}(?![ \t]*(?:\r?\n|$)))"
    else:
        gap = _WRAP_SPACE_GAP

    line_pats: list[str] = []
    for line in find.split("\n"):
        pieces = [p for p in re.split(r"([ \t]+)", line) if p]
        parts: list[str] = []
        for piece in pieces:
            if wrap and piece == " ":
                parts.append(gap)
            elif piece[0] in " \t":
                parts.append(re.escape(piece))
            else:
                parts.append(_plain_token_regex(piece, fold_quotes))
        line_pats.append("".join(parts))
    return re.compile(r"\r?\n".join(line_pats))


def _quoted_blocks(body: str) -> list[tuple[int, int, int]]:
    """Contiguous runs of lines sharing quote depth >= 1: [(start, end, depth)]."""
    blocks: list[tuple[int, int, int]] = []
    pos = 0
    cur_start = -1
    cur_depth = 0
    for line in body.splitlines(keepends=True):
        depth = _quote_depth(line)
        if depth > 0 and depth == cur_depth:
            pass
        else:
            if cur_depth > 0:
                blocks.append((cur_start, pos, cur_depth))
            cur_start = pos if depth > 0 else -1
            cur_depth = depth
        pos += len(line)
    if cur_depth > 0:
        blocks.append((cur_start, pos, cur_depth))
    return blocks


def _html_token_regex(token: str, fold_quotes: bool) -> str:
    """Per-character HTML regex handling mixed entity spellings (and optional quote folding)."""
    out: list[str] = []
    for ch in token:
        if ch == "&":
            out.append(r"(?:&amp;|&)")
        elif ch == "<":
            out.append(r"(?:&lt;|<)")
        elif ch == ">":
            out.append(r"(?:&gt;|>)")
        elif ch == "'" or (fold_quotes and ch in "\u2018\u2019"):
            out.append(
                r"(?:'|&#0*39;|&#[xX]0*27;|&apos;|[\u2018\u2019]|&[lr]squo;|&#0*821[67];|&#[xX]0*201[89];)"
                if fold_quotes else r"(?:'|&#0*39;|&#[xX]0*27;|&apos;)"
            )
        elif ch == '"' or (fold_quotes and ch in "\u201c\u201d"):
            out.append(
                r'(?:"|&quot;|&#0*34;|&#[xX]0*22;|[\u201c\u201d]|&[lr]dquo;|&#0*822[01];|&#[xX]0*201[cCdD];)'
                if fold_quotes else r'(?:"|&quot;|&#0*34;|&#[xX]0*22;)'
            )
        else:
            out.append(re.escape(ch))
    return "".join(out)


def _html_find_pattern(find: str, *, wrap: bool, fold_quotes: bool) -> re.Pattern[str]:
    """Regex matching find inside one HTML text node (entities, optional source wraps/quotes)."""
    line_pats: list[str] = []
    for line in find.split("\n"):
        pieces = [p for p in re.split(r"([ \t]+)", line) if p]
        parts: list[str] = []
        for piece in pieces:
            if wrap and piece == " ":
                parts.append(_WRAP_SPACE_GAP)
            elif piece[0] in " \t":
                parts.append(re.escape(piece))
            else:
                parts.append(_html_token_regex(piece, fold_quotes))
        line_pats.append("".join(parts))
    return re.compile(r"\r?\n".join(line_pats))


def _normalise_wrap(text: str, quote_depth: int = 0) -> str:
    if quote_depth > 0:
        q_prefix = r"[ \t]*>" * quote_depth + r"[ \t]*"
        return re.sub(rf"[ \t]*\r?\n{q_prefix}", " ", text)
    return re.sub(r"[ \t]*\r?\n[ \t]*", " ", text)


def _classify_plain_form(
    matched: list[tuple[str, int]], find: str, *, fold_quotes: bool,
) -> str:
    """Honest form label for plain-text hits: verbatim | wrapped | quote-folded."""
    saw_wrap = False
    find_ws = re.sub(r"\s+", " ", find)
    for text, depth in matched:
        if text == find:
            continue
        if fold_quotes:
            norm = _normalise_wrap(text, depth) if "\n" in text else text
            if re.sub(r"\s+", " ", norm) != find_ws:
                return "quote-folded"
        saw_wrap = True
    return "wrapped" if saw_wrap else "verbatim"


def _classify_html_form(matched: list[str], find: str, *, fold_quotes: bool) -> str:
    """Honest form label for HTML hits: verbatim | html-escaped | wrapped | quote-folded."""
    saw_entity = False
    saw_wrap = False
    find_ws = re.sub(r"\s+", " ", find)
    for raw_hit in matched:
        if raw_hit == find:
            continue
        unescaped = html.unescape(raw_hit)
        if fold_quotes and re.sub(r"\s+", " ", unescaped) != find_ws:
            return "quote-folded"
        if unescaped != raw_hit:
            saw_entity = True
        else:
            saw_wrap = True
    if saw_entity:
        return "html-escaped"
    return "wrapped" if saw_wrap else "verbatim"


def _leading_wrap_from_blank_line(body: str, start: int, end: int, *, quoted: bool) -> bool:
    """True when a leading-space wrap matched across a blank / whitespace-only line."""
    span = body[start:end]
    if not span.lstrip(" \t").startswith(("\n", "\r\n")):
        return False
    prev_ls = body.rfind("\n", 0, start) + 1
    strip_chars = " \t\r>" if quoted else " \t\r"
    return not body[prev_ls:start].lstrip(strip_chars)


def _edit_plain_with_form(
    text: str,
    find: str,
    content: str,
    message_crlf: bool,
    *,
    wrap: bool = True,
    fold_quotes: bool = False,
) -> tuple[int, str, str]:
    crlf = _crlf_normalised(text, message_crlf)
    body = text.replace("\r\n", "\n") if crlf else text
    f = find.replace("\r\n", "\n") if crlf else find
    c = content.replace("\r\n", "\n") if crlf else content

    if not wrap and not fold_quotes:
        n = body.count(f)
        if n == 0:
            return 0, text, "verbatim"
        if "\n" not in c or "\n" in f:
            updated = body.replace(f, c)
            return n, (updated.replace("\n", "\r\n") if crlf else updated), "verbatim"
        hits_strict: list[tuple[int, int, str]] = []
        pos = 0
        while True:
            at = body.find(f, pos)
            if at < 0:
                break
            line_start = body.rfind("\n", 0, at) + 1
            depth = _quote_depth(body[line_start:at])
            hits_strict.append((at, at + len(f), _quote_continuation(c, f, depth)))
            pos = at + len(f)
        out_s: list[str] = []
        cur = 0
        for s, e, rep in hits_strict:
            out_s.append(body[cur:s])
            out_s.append(rep)
            cur = e
        out_s.append(body[cur:])
        updated = "".join(out_s)
        return len(hits_strict), (updated.replace("\n", "\r\n") if crlf else updated), "verbatim"

    # Pass 1: unquoted (and any unwrapped) matches — zero ">" in gap, zero backtracking.
    pat0 = _plain_pattern(f, wrap=wrap, fold_quotes=fold_quotes, quote_depth=0)
    hits0: list[tuple[int, int, str, int]] = []
    single_line_find = "\n" not in f
    f_newlines = f.count("\n")
    for m in pat0.finditer(body):
        s, e = m.start(), m.end()
        line_start = body.rfind("\n", 0, s) + 1
        depth = _quote_depth(body[line_start:s])
        # Never allow pat0 (depth-0 wrap gap) to soft-wrap out of a quoted line or blank line.
        if m.group(0).count("\n") > f_newlines:
            if (
                depth != 0
                or any(_quote_depth(ln) > 0 for ln in m.group(0).splitlines()[:-1])
                or _leading_wrap_from_blank_line(body, s, e, quoted=False)
            ):
                continue
        hits0.append((s, e, _quote_continuation(c, f, depth), depth))

    # Pass 2: same-depth wrapped matches inside quoted blocks (depth >= 1).
    # Monotonic pointer against sorted hits0 keeps overlap filtering strictly O(N).
    quoted_hits: list[tuple[int, int, str, int]] = []
    if wrap and single_line_find and " " in f and ">" in body:
        hi = 0
        n_hits0 = len(hits0)
        for b_start, b_end, depth in _quoted_blocks(body):
            pat_q = _plain_pattern(f, wrap=True, fold_quotes=fold_quotes, quote_depth=depth)
            for m in pat_q.finditer(body, b_start, b_end):
                s, e = m.start(), m.end()
                if "\n" not in m.group(0):
                    continue  # unwrapped hits already found in hits0
                while hi < n_hits0 and hits0[hi][1] <= s:
                    hi += 1
                if hi < n_hits0 and hits0[hi][0] < e:
                    continue
                if _leading_wrap_from_blank_line(body, s, e, quoted=True):
                    continue
                quoted_hits.append((s, e, _quote_continuation(c, f, depth), depth))

    hits = hits0 + quoted_hits
    if not hits:
        return 0, text, "verbatim"
    if quoted_hits:
        hits.sort(key=lambda h: h[0])
    matched = [(body[s:e], d) for s, e, _, d in hits]
    out: list[str] = []
    cur = 0
    for s, e, rep, _ in hits:
        out.append(body[cur:s])
        out.append(rep)
        cur = e
    out.append(body[cur:])
    updated = "".join(out)
    form = _classify_plain_form(matched, f, fold_quotes=fold_quotes)
    return len(hits), (updated.replace("\n", "\r\n") if crlf else updated), form


def _edit_plain(
    text: str, find: str, content: str, message_crlf: bool, *, fold_quotes: bool = False,
) -> tuple[int, str]:
    """Back-compat wrapper used by unit tests (default wrap=True)."""
    n, updated, _ = _edit_plain_with_form(
        text, find, content, message_crlf, wrap=True, fold_quotes=fold_quotes,
    )
    return n, updated


def _edit_html(
    text: str, find: str, content: str, *, wrap: bool = False, fold_quotes: bool = False,
) -> tuple[int, str, str]:
    """Count across HTML spellings of find, in text nodes only."""
    pattern = _html_find_pattern(find, wrap=wrap, fold_quotes=fold_quotes)
    rep = html_replacement(content)
    segments = _text_segments(text)
    matched: list[str] = []
    total = 0
    for at in range(0, len(segments), 2):
        segment = segments[at]
        refs = [(m.start(), m.end()) for m in _CHAR_REF.finditer(segment)]
        hits: list[re.Match[str]] = []
        pos = 0
        while True:
            m = pattern.search(segment, pos)
            if m is None:
                break
            # A match may cover a whole character reference ('&amp;') but never
            # begin or end inside one ('amp' in '&amp;', '39' in '&#39;').
            if any(lo < m.start() < hi or lo < m.end() < hi for lo, hi in refs):
                pos = m.start() + 1
                continue
            hits.append(m)
            pos = m.end() if m.end() > m.start() else m.start() + 1
        for m in reversed(hits):
            segment = segment[:m.start()] + rep + segment[m.end():]
        matched.extend(m.group(0) for m in hits)
        segments[at] = segment
        total += len(hits)
    form = _classify_html_form(matched, find, fold_quotes=fold_quotes)
    return total, "".join(segments), form
