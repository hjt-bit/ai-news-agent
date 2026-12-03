#!/usr/bin/env python3
"""V13 first-screen measurement for SIGNAL Phase 1b (no headless browser
in this VM, so V13 is verified by measurement, not a screenshot).

Question: does the 5th "This week in 30 seconds" row fit within a
375x844 viewport after the Phase 1b tighter budgets + mobile fixes?

Method: read audit/029_rebuilt.html, take the ACTUAL header / take /
30-seconds text, and lay it out with the ACTUAL CSS values from the
template's <style> block (font sizes, line-heights, paddings, margins,
min-heights). Line counts come from a character-width model: average
glyph width 0.52em for Space Grotesk headlines, 0.50em for Inter body
(the usual 0.45-0.55em range for these faces at these sizes). The
script also prints a +10% char-width sensitivity case.

This is an ESTIMATE, not a render: it cannot prove V13. It is recorded
as "fixed by D; needs a reviewer render to confirm".
"""
import html as _html
import math
import os
import re
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(REPO_ROOT, "audit", "029_rebuilt.html")
VIEWPORT_W = 375
VIEWPORT_H = 844
# Mobile margins: take-block / thirty-seconds / number-card 20px each side.
CONTENT_W = VIEWPORT_W - 20 - 20


def _text(fragment):
    return _html.unescape(re.sub(r"<[^>]+>", " ", fragment or "")).strip()


def _lines(text, font_px, width, factor):
    """Lines needed for `text` at `font_px` in `width` px."""
    if not text:
        return 0
    return max(1, math.ceil(len(text) * font_px * factor / width))


def measure(path=None, char_factor_body=0.50, char_factor_head=0.52):
    """Measure the first screen of the HTML at `path` (default: the
    rebuilt #029 in audit/). Returns (rows, fifth_bottom_px)."""
    src = open(path or PATH, encoding="utf-8").read()
    rows = []

    def add(name, height, note=""):
        rows.append((name, height, note))
        return sum(h for _, h, _ in rows)

    # --- site header: padding 20px top, 16px bottom -------------------
    header_m = re.search(r'<header class="site-header">(.*?)</header>',
                         src, re.S)
    header_html = header_m.group(1) if header_m else ""
    wordmark = _text(re.search(r'class="site-wordmark">(.*?)<',
                               header_html, re.S).group(1))
    meta = _text(re.search(r'class="site-meta">(.*?)</p>',
                           header_html, re.S).group(1))
    total = 0
    total += 20  # header padding-top
    # wordmark: 24px Space Grotesk, line-height ~1.2 (no explicit value)
    wl = _lines(wordmark, 24, CONTENT_W, char_factor_head)
    total += wl * 24 * 1.2
    total += 10  # .site-meta margin-top
    ml = _lines(meta, 11, CONTENT_W, char_factor_body)
    total += ml * 11 * 1.6  # body line-height 1.6
    total += 44  # .header-subscribe min-height
    total += 16  # header padding-bottom
    add("site-header", total,
        f"wordmark {wl} line(s), meta {ml} line(s), subscribe 44px")

    # --- take block: margin-top 24 ------------------------------------
    take_m = re.search(r'<div class="take-block"[^>]*>(.*)</div>\s*'
                       r'<div class="thirty-seconds"',
                       src, re.S)
    take_html = take_m.group(1) if take_m else ""
    label = _text(re.search(r'class="take-label">(.*?)</p>',
                            take_html, re.S).group(1))
    headline = _text(re.search(r'class="take-headline">(.*?)</p>',
                               take_html, re.S).group(1))
    rest = _text(re.search(r'class="take-rest">(.*?)</p>',
                           take_html, re.S).group(1))
    byline = _text(re.search(r'class="take-byline">(.*?)</div>',
                             take_html, re.S).group(1))
    total = 24  # .take-block margin-top
    total += 11 * 1.6 + 8  # label + margin-bottom
    hl = _lines(headline, 26, CONTENT_W, char_factor_head)
    total += hl * 26 * 1.18 + 10  # headline, line-height 1.18, margin-bottom
    rl = _lines(rest, 14.5, CONTENT_W, char_factor_body)
    total += rl * 14.5 * 1.6 + 12  # rest, margin-bottom
    total += 32  # byline: 32px headshot dominates
    add("take-block", total,
        f"label 1 line, headline {hl} line(s), rest {rl} line(s), byline 32px")

    # --- thirty-seconds: margin-top 18, border 1, padding-top 16 ------
    ts_m = re.search(r'<div class="thirty-seconds">(.*?)</div>\s*'
                     r'<div class="number-card"',
                     src, re.S)
    ts_html = ts_m.group(1) if ts_m else ""
    ts_label = _text(re.search(r'class="thirty-label[^"]*">(.*?)</p>',
                               ts_html, re.S).group(1))
    total = 18 + 1 + 16  # margin-top + border-top + padding-top
    total += 11 * 1.6 + 10  # label + margin-bottom
    add("thirty-seconds (label)", total, f"label: {ts_label!r}")
    # Each .ts-row: 15px, line-height 1.4, min-height 44px, margin-bottom 8.
    # The tag chip sits inline at the start of the first line.
    fifth_bottom = None
    for i, m in enumerate(re.finditer(
            r'<a class="ts-row"[^>]*>(.*?)</a>', ts_html, re.S)):
        inner = m.group(1)
        chip_m = re.search(r'<span class="tag-chip[^"]*">(.*?)</span>',
                           inner, re.S)
        chip = chip_m.group(1).strip() if chip_m else ""
        text = _text(re.sub(r'<span class="tag-chip[^"]*">.*?</span>', "",
                            inner, re.S))
        # Chip width: 10px mono text + 14px horizontal padding.
        chip_w = len(chip) * 10 * 0.6 + 14 if chip else 0
        text_w = len(text) * 15 * char_factor_body
        first_line_room = CONTENT_W - chip_w
        if text_w <= first_line_room:
            lines = 1
        else:
            lines = 1 + math.ceil((text_w - first_line_room) / CONTENT_W)
        height = max(lines * 15 * 1.4, 44)
        cum = sum(h for _, h, _ in rows) + height
        if i == 4:
            fifth_bottom = cum
        add(f"30s row {i + 1}", height + 8,
            f"{lines} line(s), chip {chip!r}, bottom at {cum:.0f}px")
    return rows, fifth_bottom


def main():
    rows, fifth = measure()
    print(f"Viewport: {VIEWPORT_W}x{VIEWPORT_H}  Content width: {CONTENT_W}px")
    print(f"{'component':<28} {'height':>7}  note")
    for name, h, note in rows:
        print(f"{name:<28} {h:>7.0f}  {note}")
    print(f"\nBottom of 5th 30-seconds row: {fifth:.0f}px "
          f"(viewport height {VIEWPORT_H}px)")
    print(f"Headroom: {VIEWPORT_H - fifth:.0f}px "
          f"({'FITS' if fifth <= VIEWPORT_H else 'CUT OFF'})")
    # Sensitivity: 10% wider glyphs.
    _, fifth_wide = measure(char_factor_body=0.55, char_factor_head=0.57)
    print(f"Sensitivity (+10% char width): 5th row bottom {fifth_wide:.0f}px "
          f"({'FITS' if fifth_wide <= VIEWPORT_H else 'CUT OFF'})")
    print("\nV13: fixed by D (tighter budgets + mobile fixes); "
          "needs a reviewer render to confirm — NOT marked PASS.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
