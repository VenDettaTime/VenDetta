"""
VenDetta v25.1 — Perfect Arabic + English Unicode BiDi Engine for PySide6 / Qt6
Fixes ALL mixed Arabic/English/Number scrambling in QLabel, QPushButton, and RichText:
  - Forces RTL paragraph base direction with RLM (\u200F) + RLI (\u2067)...PDI (\u2069)
    even when a line starts with a neutral emoji (🆘, ⚡, 👑, 🪙, 👤)!
  - Isolates every English/Numeric/Game-Term run (e.g. `100K`, `125 FPS`, `Gold: 10,527`,
    `Yellow/Blue Zone`, `Albion Journal (J)`, `Draith`, `T4.1`) inside Unicode LRI (\u2066)...PDI (\u2069)
    so tokens NEVER split (`100` separated from `K` or `125` separated from `FPS`) or flip!
  - Preserves HTML tags untouched while fixing text nodes inside RichText HTML!
"""

import re

_ARABIC_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]")
_HTML_TAG_RE = re.compile(r"(<[^>]+>)")
# Matches Latin/numeric game terms, versions, prices, stats, shortcuts, e.g.:
# "100K", "125 FPS", "Gold: 10,527", "Yellow/Blue Zone", "T4.1", "0–25K", "[F6]", "(J)", "Draith", "39.48M"
_LTR_RUN_RE = re.compile(
    r"(?:[\[\(]?[+\-~]?[A-Za-z0-9]+(?:[._:/\-\u2013,+%'\u2019][A-Za-z0-9]+)*[%+KMBkmb]?[\]\)]?(?:(?:\s*[:/]\s*|\s+)[\[\(]?[+\-~]?[A-Za-z0-9]+(?:[._:/\-\u2013,+%'\u2019][A-Za-z0-9]+)*[%+KMBkmb]?[\]\)]?)*)"
)

RLM = "\u200F"
LRI = "\u2066"
RLI = "\u2067"
PDI = "\u2069"


def _isolate_ltr_tokens(segment: str) -> str:
    if not segment or not _ARABIC_RE.search(segment):
        # Even if segment has no Arabic (e.g. inside an HTML tag's text node in an RTL label),
        # wrapping pure LTR run in LRI..PDI keeps it ordered properly.
        return segment
    def _wrap(m: re.Match) -> str:
        tok = m.group(0)
        # Don't wrap bare punctuation-only matches
        if not any(ch.isalnum() for ch in tok):
            return tok
        return f"{LRI}{tok}{PDI}"
    return _LTR_RUN_RE.sub(_wrap, segment)


def fix_bidi(text: str) -> str:
    """Safely fixes mixed Arabic + English BiDi rendering for Qt6 labels & buttons."""
    if not isinstance(text, str) or not text:
        return text
    if not _ARABIC_RE.search(text):
        return text
    # Avoid double-wrapping
    if RLI in text or "dir='rtl'" in text or 'dir="rtl"' in text:
        return text

    # RichText HTML handling
    if "<" in text and ">" in text and re.search(r"</?(b|span|div|br|p|i|u|font)\b", text, re.I):
        parts = _HTML_TAG_RE.split(text)
        fixed_parts = []
        for part in parts:
            if not part or part.startswith("<"):
                fixed_parts.append(part)
            else:
                if _ARABIC_RE.search(part):
                    fixed_parts.append(_isolate_ltr_tokens(part))
                else:
                    # Pure English/number chunk between HTML tags inside an Arabic rich-text block
                    if any(ch.isalnum() for ch in part):
                        fixed_parts.append(f"{LRI}{part}{PDI}")
                    else:
                        fixed_parts.append(part)
        return f"<div dir='rtl' style='direction:rtl;unicode-bidi:embed;'>{''.join(fixed_parts)}</div>"

    # Plain multi-line text handling
    out_lines = []
    for line in text.split("\n"):
        if _ARABIC_RE.search(line):
            iso = _isolate_ltr_tokens(line)
            out_lines.append(f"{RLM}{RLI}{iso}{PDI}")
        else:
            out_lines.append(line)
    return "\n".join(out_lines)


def install_qt_bidi_hook():
    """Installs a lightweight, zero-overhead BiDi fixer on QLabel & QPushButton globally."""
    try:
        from PySide6.QtWidgets import QLabel, QPushButton
    except Exception:
        return
    if getattr(QLabel, "_vd_bidi_patched", False):
        return

    _orig_lbl_init = QLabel.__init__
    _orig_lbl_set = QLabel.setText
    _orig_btn_init = QPushButton.__init__
    _orig_btn_set = QPushButton.setText

    def _lbl_init(self, *args, **kwargs):
        if args and isinstance(args[0], str):
            args = (fix_bidi(args[0]),) + args[1:]
        _orig_lbl_init(self, *args, **kwargs)

    def _lbl_set(self, text):
        _orig_lbl_set(self, fix_bidi(text) if isinstance(text, str) else text)

    def _btn_init(self, *args, **kwargs):
        if args and isinstance(args[0], str):
            args = (fix_bidi(args[0]),) + args[1:]
        elif len(args) >= 2 and isinstance(args[1], str):
            args = (args[0], fix_bidi(args[1])) + args[2:]
        _orig_btn_init(self, *args, **kwargs)

    def _btn_set(self, text):
        _orig_btn_set(self, fix_bidi(text) if isinstance(text, str) else text)

    QLabel.__init__ = _lbl_init
    QLabel.setText = _lbl_set
    QLabel._vd_bidi_patched = True
    QPushButton.__init__ = _btn_init
    QPushButton.setText = _btn_set
    QPushButton._vd_bidi_patched = True
