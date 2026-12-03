#!/usr/bin/env python3
"""Word counter for SIGNAL newsletter HTML (Phase 1 audit, A3).

Usage: python3 audit/wordcount.py <path-to-newsletter.html>

Reading area = from Hasan's take (<div class="hasan-take">) to the end of
the Tip of the Week (<div class="tip-block">). Excludes the masthead, bio,
subscribe blocks, share buttons and footer.

Prints the total reading-area word count, the reading time (words / 230,
rounded up), and the word count of every story block (Take, Lead, each
Strategic / Region / Consumer story, Gulf Watch items, Tip), plus the
card-body-only count for each story card (the what_happened equivalent,
which the agent schema caps at 18-26 words).

Stdlib only. Reads the file; writes nothing.
"""
import html
import math
import re
import sys


def strip_tags(s):
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    return s


def word_count(s):
    # Count only tokens containing at least one alphanumeric character, so
    # punctuation left standing alone after a stripped link tag (e.g. the
    # "." after "them</a>.") is not counted as a word.
    return len([t for t in strip_tags(s).split() if re.search(r"[A-Za-z0-9]", t)])


def balanced_div_end(raw, start):
    """Return the index just past the </div> matching the <div ...> at start."""
    depth = 0
    i = start
    while i < len(raw):
        m = re.search(r"<div\b[^>]*>|</div>", raw[i:])
        if not m:
            return len(raw)
        tag = m.group(0)
        if tag.startswith("</"):
            depth -= 1
            if depth == 0:
                return i + m.end()
        else:
            depth += 1
        i += m.end()
    return len(raw)


def main():
    if len(sys.argv) != 2:
        print("usage: wordcount.py <newsletter.html>", file=sys.stderr)
        sys.exit(2)
    path = sys.argv[1]
    raw = open(path, encoding="utf-8", errors="replace").read()

    # Phase 1 / P1-3: the Take block is <div ... id="take"> in v12.19 issues;
    # pre-Phase-1 issues use <div class="hasan-take">.
    import re as _re
    _m = _re.search(r'<div[^>]*\bid="take"', raw)
    take_start = _m.start() if _m else raw.find('<div class="hasan-take">')
    if take_start == -1:
        print("ERROR: no Take block found (id=\"take\" or hasan-take)", file=sys.stderr)
        sys.exit(1)
    tip_start = raw.find('<div class="tip-block">')
    if tip_start == -1:
        print("ERROR: no <div class=\"tip-block\"> found", file=sys.stderr)
        sys.exit(1)
    tip_end = balanced_div_end(raw, tip_start)
    reading = raw[take_start:tip_end]

    total = word_count(reading)
    print(f"file: {path}")
    print(f"reading-area words: {total}")
    print(f"reading time: {math.ceil(total / 230)}-min read ({total} / 230, rounded up)")
    print()

    # Hasan's take
    m = re.search(r'<p class="hasan-take-text">(.*?)</p>', raw, re.S)
    if m:
        print(f"  Hasan's take: {word_count(m.group(1))} words")

    # Lead (viral card) — whole card and body-only
    m = re.search(r'<div class="card viral">(.*?)</div>\s*</div>', raw, re.S)
    if not m:
        m = re.search(r'<div class="card viral">(.*)', raw, re.S)
    if m:
        card = m.group(1)
        # body-only: the card-body paragraph
        b = re.search(r'<p class="card-body">(.*?)</p>', card, re.S)
        body_w = word_count(b.group(1)) if b else 0
        print(f"  Lead (whole card): {word_count(card)} words "
              f"(body only: {body_w})")

    # Strategic + Consumer cards (plain <div class="card">), in document order
    cards = re.findall(r'<div class="card">\s*<div class="card-title">(.*?)</div>\s*'
                       r'<p class="card-angle">(.*?)</p>\s*'
                       r'(?:<p class="card-tldr">.*?</p>\s*)?'
                       r'<p class="card-body">(.*?)</p>',
                       raw, re.S)
    # Fallback: any <div class="card"> block
    if not cards:
        blocks = re.findall(r'<div class="card">(.*?)</div>\s*</div>', raw, re.S)
        for i, blk in enumerate(blocks):
            print(f"  Card {i + 1}: {word_count(blk)} words")
    else:
        for i, (title, angle, body) in enumerate(cards):
            whole = word_count(title + " " + angle + " " + body)
            print(f"  Card {i + 1} [{strip_tags(title)[:45]}]: "
                  f"{whole} words (body only: {word_count(body)})")

    # Region items
    for i, blk in enumerate(re.findall(r'<div class="me-item">(.*?)</div>', raw, re.S)):
        print(f"  Region {i + 1}: {word_count(blk)} words")

    # Gulf Watch items (headline words only — bare links, no summary)
    gw = re.findall(r'<span class="gulf-headline">(.*?)</span>', raw, re.S)
    if gw:
        print(f"  Gulf Watch: {len(gw)} items, "
              f"{sum(word_count(g) for g in gw)} headline words total "
              f"(no summaries)")

    # Tip
    m = re.search(r'<div class="tip-block">(.*)', raw, re.S)
    if m:
        tip = m.group(1)
        tip = tip.split('<div class="email-capture">')[0]
        print(f"  Tip of the Week: {word_count(tip)} words")


if __name__ == "__main__":
    main()
