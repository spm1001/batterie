"""What a person typed into a quoted message, read from the HTML part.

Gmail writes each email twice. When you answer between the lines of a quote, its
HTML shows your words outside the quote, but its plain-text part often marks them
'>' like the text they answer, so quote stripping deletes them (Sameer's own
reply, 26 Dec 2026: two of three answers lost without a word). The HTML also keeps
the original's lines unwrapped, so a line typed INSIDE the quote can be compared
with the original line by line, however short it is: "No." or a changed figure.

Two kinds of finding:
- own text between or after quoted lines. The markup proves whose it is, so nothing
  else is asked of it.
- a line inside the quote that the earlier message lacks. That proves less: gateways
  and clients add text too. So the lines either side must be next to each other in the
  original, and legal footers, header lines and links never count. New lines at the very
  end have nothing after them, as a gateway's notice does, so they are kept only when
  something else shows the writer was typing in there.
Pure stdlib: the slim build has no BeautifulSoup.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from difflib import SequenceMatcher
from html.parser import HTMLParser

_BLOCKS = frozenset("p div br tr li ul ol table blockquote h1 h2 h3 h4 h5 h6 pre hr".split())
_VOID = frozenset("br hr img input meta link wbr col area base source".split())
_HIDDEN = frozenset(("style", "script", "head", "title"))
_FORWARD = re.compile(r"-{3,}\s*(?:forwarded|original) message|^begin forwarded message", re.IGNORECASE)
_WORDS = re.compile(r"\w+")
# Stands in for a picture when a message is quoted: mostly in our own drafts' quotes.
_STAND_IN = re.compile(r"\[(?:image|cid)\b[^\]]*\]", re.IGNORECASE)
_SAME_LINE = 0.5  # share of words two lines must have in common to be one line, edited


@dataclass
class Line:
    depth: int  # how many quotes it sits inside
    text: str


@dataclass
class Typed:
    after: str       # the quoted line it follows
    text: str
    was: str = ""    # the original line, when it was changed rather than added
    own: bool = True  # outside the quote in the markup


@dataclass
class Earlier:
    """An earlier message's lines, and their words, worked out once however often it is quoted."""
    text: list[str]
    keys: list[str]

    @classmethod
    def of(cls, lines: list[Line]) -> "Earlier":
        kept = [(line.text, key) for line in lines if (key := _key(line.text))]
        return cls([t for t, _ in kept], [k for _, k in kept])


class _Lines(HTMLParser):
    """An email's HTML as lines, each knowing how deeply it is quoted."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.lines: list[Line] = []
        self.words: list[str] = []
        self.depth = 0
        self.open: list[tuple[str, bool, bool]] = []  # (tag, is a quote, is hidden or an attribution)

    def _flush(self) -> None:
        text = " ".join(_STAND_IN.sub(" ", "".join(self.words)).split())
        self.words = []
        if text:
            self.lines.append(Line(self.depth, text))

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _BLOCKS:
            self._flush()
        if tag in _VOID:
            return
        a = dict(attrs)
        cls = a.get("class") or ""
        # Gmail's indent button also makes a <blockquote>, with no quote class: that is the
        # writer's own text (mise-herizi).
        quote = tag == "blockquote" and ("gmail_quote" in cls or a.get("type") == "cite")
        self.open.append((tag, quote, tag in _HIDDEN or "gmail_attr" in cls))
        self.depth += quote

    def handle_endtag(self, tag: str) -> None:
        if tag in _BLOCKS:
            self._flush()
        if not any(t == tag for t, _, _ in self.open):
            return
        while self.open:
            t, quote, _ = self.open.pop()
            self.depth -= quote
            if t == tag:
                return

    def handle_data(self, data: str) -> None:
        if not any(hidden for _, _, hidden in self.open):
            self.words.append(data)

    def close(self) -> None:
        super().close()
        self._flush()


def html_lines(html: str | None) -> list[Line]:
    """The email's lines, up to a forwarded message: what follows is someone else's."""
    if not html:
        return []
    parser = _Lines()
    parser.feed(html)
    parser.close()
    for i, line in enumerate(parser.lines):
        if _FORWARD.search(line.text):
            return parser.lines[:i]
    return parser.lines


def _key(text: str) -> str:
    return " ".join(_WORDS.findall(text.lower()))


def typed_outside(lines: list[Line]) -> list[Typed]:
    """The writer's own text among the quoted lines, when some of it is BETWEEN them.

    Text only above or only below the quote is an ordinary reply or a signature, which
    the plain-text part already carries.
    """
    quoted = [i for i, line in enumerate(lines) if line.depth]
    if not quoted or not any(line.depth == 0 for line in lines[quoted[0]:quoted[-1]]):
        return []
    found: list[Typed] = []
    after = ""
    for line in lines[quoted[0]:]:
        if line.depth:
            after = line.text
        elif found and found[-1].after == after:
            found[-1].text += "\n" + line.text
        else:
            found.append(Typed(after, line.text))
    return found


def typed_inside(lines: list[Line], earlier: Earlier, ignore: Callable[[str], bool], typing: bool) -> list[Typed]:
    """Lines added to or changed in the quote, against one earlier message's lines.

    typing: whether the reply already shows its writer was typing in the quote.
    """
    quoted = Earlier.of([line for line in lines if line.depth and not ignore(line.text)])
    quote, a, b = quoted.text, earlier.keys, quoted.keys
    found: list[Typed] = []
    tail: list[Typed] = []
    blocks = SequenceMatcher(None, a, b, autojunk=False).get_opcodes()
    for n, (op, i1, i2, j1, j2) in enumerate(blocks):
        if op not in ("insert", "replace"):
            continue
        # The same words broken into lines at a different width: nothing was typed.
        if "".join(a[i1:i2]).replace(" ", "") == "".join(b[j1:j2]).replace(" ", ""):
            continue
        # Matched on both sides, so taking the passage out restores the original.
        between = 0 < n < len(blocks) - 1
        add = found if between else tail if n else None
        old, new = list(range(i1, i2)), list(range(j1, j2))
        for j in new:
            text, after = quote[j], quote[j - 1] if j else ""
            if op == "insert":
                if add is not None:
                    add.append(Typed(after, text, own=False))
                continue
            # A line cut short by re-wrapping reads as a change; its words are all still there.
            if f" {b[j]} " in f" {' '.join(a[i1:i2])} " and len(b[j].split()) > 3:
                continue
            twin = next((i for i in old if _overlap(a[i], b[j]) >= _SAME_LINE), None)
            if twin is None:
                # Every original line must still be there in some form; otherwise
                # this is different text, not an answer among the lines.
                if add is not None and all(any(_overlap(a[i], b[k]) >= _SAME_LINE for k in new) for i in old):
                    add.append(Typed(after, text, own=False))
            elif b[j].startswith(a[twin] + " "):  # typed on the end of the line
                found.append(Typed(earlier.text[twin], _tail(text, len(a[twin].split())), own=False))
            elif between:
                found.append(Typed(after, text, was=earlier.text[twin], own=False))
    return found + tail if found or typing else found


def _overlap(a: str, b: str) -> float:
    """Share of the shorter line's words found, in order, in the other."""
    x, y = a.split(), b.split()
    if not x or not y:
        return 0.0
    same = sum(m.size for m in SequenceMatcher(None, x, y, autojunk=False).get_matching_blocks())
    return same / len(x)


def _tail(text: str, words: int) -> str:
    """The text after its first `words` words."""
    ends = [m.end() for m in _WORDS.finditer(text)]
    return text[ends[words - 1]:].lstrip(" ?!.,:;)-–—") if words <= len(ends) else text


def find_typed(lines: list[Line], earlier: list[Earlier], ignore: Callable[[str], bool], points_in: bool = False) -> list[Typed]:
    """Everything typed among a reply's quoted lines, in the order it appears.

    earlier: each earlier message, oldest first. The quote is compared with the one it
    shares most lines with. points_in: the reply says "see below" or similar.
    """
    quote = {_key(line.text) for line in lines if line.depth} - {""}
    if not quote:
        return []
    found = typed_outside(lines)
    share, best = max(((sum(k in quote for k in e.keys), n) for n, e in enumerate(earlier)), default=(0, 0))
    if share >= 2 or (share and share == len(earlier[best].keys)):
        found += typed_inside(lines, earlier[best], ignore, typing=points_in or bool(found))
    where = {line.text: i for i, line in reversed(list(enumerate(lines)))}
    return sorted(found, key=lambda t: where.get(t.after, 0))


def cut_from(body: str, typed: list[Typed]) -> str:
    """The body without the answers the block below will carry, so none appears twice."""
    for t in reversed(typed):
        words = t.text.split()
        if not t.own or not words:
            continue
        hits = list(re.finditer(r"(?<!\S)" + r"\s+".join(map(re.escape, words)) + r"(?!\S)", body))
        if hits:
            body = body[:hits[-1].start()] + body[hits[-1].end():]
    return re.sub(r"\n{3,}", "\n\n", body).strip()


def render_typed(typed: list[Typed]) -> str:
    """Each passage under the quoted line it answers or changes."""
    parts = ["**Typed into the quoted message** (each under the line it follows):"]
    last = None
    for t in typed:
        if t.was:
            parts.append(f"> {t.was}\n\nchanged in the quote to: {t.text}")
        else:
            if t.after and t.after != last:
                parts.append(f"> {t.after}")
            parts.append(t.text)
        last = None if t.was else t.after
    return "\n\n".join(parts)


class _IndentBlocks(HTMLParser):
    """Collect text inside Gmail-style indent blockquotes (not gmail_quote / cite)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.chunks: list[str] = []
        self._stack: list[tuple[str, bool, bool]] = []  # (tag, is_quote, is_indent)
        self._quote_depth = 0
        self._indent_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _VOID:
            return
        a = dict(attrs)
        cls = (a.get("class") or "").lower()
        style = (a.get("style") or "").lower().replace(" ", "")
        is_quote = tag == "blockquote" and ("gmail_quote" in cls or a.get("type") == "cite")
        is_indent = (
            tag == "blockquote"
            and not is_quote
            and self._quote_depth == 0
            and ("border:none" in style or "margin:00040px" in style)
        )
        self._stack.append((tag, is_quote, is_indent))
        self._quote_depth += is_quote
        self._indent_depth += is_indent

    def handle_endtag(self, tag: str) -> None:
        if not any(t == tag for t, _, _ in self._stack):
            return
        while self._stack:
            t, is_quote, is_indent = self._stack.pop()
            self._quote_depth -= is_quote
            self._indent_depth -= is_indent
            if t == tag:
                return

    def handle_data(self, data: str) -> None:
        if self._indent_depth > 0 and self._quote_depth == 0:
            self.chunks.append(data)


def unquote_indented(plain: str, html: str | None) -> str:
    """Strip the '>' prefix Gmail adds to author-indented blockquotes (mise-herizi).

    Gmail's indent button wraps text in <blockquote style="margin:0 0 0 40px;border:none">
    and prefixes it with '>' in text/plain, so quote stripping deleted the author's
    own indented paragraphs. Un-prefixing only lines whose words appear in an
    unquoted indent blockquote keeps them in place without touching real quotes.
    """
    if not html or ">" not in plain or "<blockquote" not in html.lower():
        return plain
    parser = _IndentBlocks()
    parser.feed(html)
    parser.close()
    indent_words = _key(" ".join(parser.chunks))
    if not indent_words:
        return plain
    lines = plain.split("\n")
    unquoted_idx: set[int] = set()
    out = list(lines)
    for i, line in enumerate(lines):
        stripped = line.lstrip()
        if stripped.startswith(">") and not stripped.startswith(">>"):
            inner = stripped[1:].lstrip(" ")
            wk = _key(inner)
            if wk and wk in indent_words:
                out[i] = inner
                unquoted_idx.add(i)
    # Also turn bare '>' blank spacer lines sitting directly between unquoted indent lines into ''
    for i, line in enumerate(lines):
        if line.strip() == ">" and (i - 1) in unquoted_idx and (i + 1) in unquoted_idx:
            out[i] = ""
    return "\n".join(out)
