"""
Credential-shaped strings in deposited text (mise-en-space-ruvibu).

A fetch of an activation email, an API-key thread or a secrets doc writes the
credential, in cleartext, into .mise/ in the caller's working tree. Nothing
is wrong with the fetch, which is why nothing warned. This detector lets the
fetch say so at the moment it matters.

Precision over recall: a cue that fires on every password-reset email gets
ignored. Every pattern is either a vendor's own key prefix (which has no
innocent spelling) or a label word right next to a random-looking value. The
findings carry the KIND and LINE only, never the matched text, because the
cue lands in the transcript, which travels further than the deposit.

Measured on 1,694 real deposits on the atelier, 28 Nov 2026: 2 hits after the
URL cut (below), both plausible real credentials. A cold review then found
labels, ticket ids and version strings firing ('Token: ITVX-CAMPAIGN-2026-0001'),
hence the random-looking test on every value.
"""

import re
from dataclasses import dataclass

# Vendor-prefixed keys: the prefix is the evidence. (kind, lowercase trigger, pattern)
_PREFIXED: tuple[tuple[str, str, re.Pattern[str]], ...] = (
    ("private key block", "-----begin", re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |ENCRYPTED |PGP )?PRIVATE KEY(?: BLOCK)?-----")),
    ("AWS access key", "akia", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("AWS access key", "asia", re.compile(r"\bASIA[0-9A-Z]{16}\b")),
    ("Google API key", "aiza", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("Google OAuth secret", "gocspx", re.compile(r"\bGOCSPX-[0-9A-Za-z_\-]{20,}")),
    ("GitHub token", "gh", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{22,})")),
    ("Slack token", "xox", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("Stripe live key", "_live_", re.compile(r"\b[sr]k_live_[0-9A-Za-z]{20,}")),
    ("Anthropic API key", "sk-ant-", re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{20,}")),
    ("OpenAI API key", "sk-", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_\-]{32,}")),
    ("JSON web token", "eyj", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")),
)

# A label word, a short separator ("is", ":", "="), then a value of 16+
# characters. The value must also look random (_random_looking).
_LABEL_TRIGGERS = ("key", "token", "secret", "password", "passcode", "bearer")
_LABELLED = re.compile(
    r"(?i)\b(?:api[ _-]?key|access[ _-]?key|secret(?:[ _-]?key)?|client[ _-]?secret|"
    r"auth(?:entication)?[ _-]?token|access[ _-]?token|bearer|token|password|passcode)"
    r"\b[\s*_`\"']{0,3}(?:is\b:?|:|=)[\s*_`\"']{0,3}(?!https?://)([A-Za-z0-9_\-+/=.]{16,})"
)

# URLs are cut out before matching: on the real deposits every labelled hit
# and every JWT before this cut was a link's query string (?token=…, a
# calendar or tracking link), which would have made the cue fire on ordinary
# meeting mail.
_URL = re.compile(r"https?://\S+|\]\([^)]*\)|<[^>\s]*://[^>]*>")

# Cheap gate before any regex: a line holding none of these cannot match.
# Without it the scan cost ~0.5 s per MB of deposit (cold review, 28 Nov 2026).
_TRIGGERS = tuple(dict.fromkeys([t for _, t, _ in _PREFIXED] + list(_LABEL_TRIGGERS)))
_SEGMENT = re.compile(r"[A-Za-z0-9]+")


@dataclass(frozen=True)
class SecretFinding:
    kind: str
    line: int


def _random_looking(value: str, min_run: int) -> bool:
    """A run of min_run+ letters-and-digits mixing both: what generated keys have
    and labels, versions and ticket ids ('ITVX-CAMPAIGN-2026-0001') don't."""
    return any(len(seg) >= min_run and any(c.isdigit() for c in seg) and any(c.isalpha() for c in seg)
               for seg in _SEGMENT.findall(value))


def find_secrets(text: str) -> list[SecretFinding]:
    """Credential-shaped strings in text, as (kind, 1-based line). Never the text itself.

    Lines are counted on newlines only, as Read numbers them: splitlines()
    would also break on the form feeds PDF deposits keep between pages.
    """
    found: list[SecretFinding] = []
    whole = text.lower()
    present = [t for t in _TRIGGERS if t in whole]
    if not present:
        return found
    for n, raw_line in enumerate(text.split("\n"), 1):
        lowered = raw_line.lower()
        if not any(t in lowered for t in present):
            continue
        line = _URL.sub(" ", raw_line)
        kind = next((k for k, trig, pattern in _PREFIXED if trig in lowered and (m := pattern.search(line))
                     and (k != "OpenAI API key" or _random_looking(m.group(0)[3:], 16))), None)
        if kind is None and any(t in lowered for t in _LABEL_TRIGGERS):
            m = _LABELLED.search(line)
            if m and _random_looking(m.group(1), 8):
                kind = "labelled credential"
        if kind:
            found.append(SecretFinding(kind, n))
    return found
