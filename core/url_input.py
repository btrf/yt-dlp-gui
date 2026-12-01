"""Turn pasted text into a single link.

Links arrive in many shapes: a clean URL, a line copied from the log panel
(``[youtube] Extracting URL: https://...``), a chat message with commentary
around the link, or a selection that starts in the middle of a word. yt-dlp
treats such text as one invalid URL, so the link is extracted before the
command is built.
"""

from __future__ import annotations

import re

# Anything up to the next whitespace or quote. Trailing punctuation is trimmed
# afterwards, so "(see https://example.com/a)." keeps the link only.
_URL_RE = re.compile(r"https?://[^\s\"'<>]+", re.IGNORECASE)
_TRAILING = ".,;:!?)]}>\"'"


def extract_url(text: str) -> str:
    """Return the first http(s) link in ``text``, or the stripped text.

    Text without a link is returned unchanged (apart from stripping) because
    yt-dlp also accepts shortcuts such as ``ytsearch5:cats``.
    """
    for line in text.splitlines():
        match = _URL_RE.search(line)
        if match:
            return match.group(0).rstrip(_TRAILING)
    return text.strip()
