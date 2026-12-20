#!/usr/bin/env python3
"""Rebuild the SIGNAL archive index.html by scanning newsletters/newsletter_*.html.

v12.1: reproduces the site's light paper-style archive (Space Grotesk /
JetBrains Mono, issue cards with lead headline + "Read the issue") and pulls
each issue's title from its newsletter HTML's viral lead card
(`<div class="card viral">` -> `<div class="card-title">`), falling back to the
first card title, then the <title> tag. Run after a --publish run (the
workflow does this automatically on the publish path):

    python3 build_index.py

Does NOT commit or push; the workflow does that after review.
"""
import glob
import html
import os
import re
from datetime import datetime

NEWSLETTERS_DIR = "newsletters"
INDEX_FILE = "index.html"

CSS = """
    :root {
      --sg-bg: #FFFFFF;
      --sg-surface: #F3F6FB;
      --sg-text: #111827;
      --sg-text-2: #374151;
      --sg-muted: #4A5468;
      --sg-accent: #0E7490;
      --sg-decor: #00D4FF;
      --sg-line: #E5E9F0;
      --sg-header: #0B1220;
      --sg-on-dark: #FFFFFF;
      --sg-header-accent: #22D3EE;
      --sg-header-muted: #9AA4B8;
      --sg-chip: #0B5566;
      --sg-chip-bg: #E6F4F7;
      --sg-chip-gulf: #9A3412;
      --sg-chip-gulf-bg: #FDF0E6;
    }
    @media (prefers-color-scheme: dark) {
      :root {
        --sg-bg: #0B1220;
        --sg-surface: #131B2E;
        --sg-text: #E6EAF2;
        --sg-text-2: #E6EAF2;
        --sg-muted: #9AA4B8;
        --sg-accent: #22D3EE;
        --sg-line: #24334D;
      }
    }
    * { box-sizing: border-box; }
    html, body { margin: 0; padding: 0; }
    body {
      font-family: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      background: var(--sg-bg); color: var(--sg-text);
      padding: 40px 16px; line-height: 1.6; font-size: 17px;
      -webkit-font-smoothing: antialiased;
    }
    a { color: var(--sg-accent); }
    .container {
      max-width: 640px; margin: 0 auto; background: var(--sg-bg);
      border: 1px solid var(--sg-line); border-radius: 6px; overflow: hidden;
    }
    .masthead {
      padding: 36px 44px 32px; background: var(--sg-header);
      color: var(--sg-on-dark); border-bottom: 3px solid var(--sg-decor);
    }
    .masthead-top {
      display: flex; justify-content: space-between; align-items: center;
      font-family: "JetBrains Mono", monospace; font-size: 10px; letter-spacing: 2.4px;
      color: var(--sg-header-muted); text-transform: uppercase; margin-bottom: 22px;
    }
    .masthead-top .dot {
      width: 6px; height: 6px; border-radius: 50%; background: var(--sg-decor);
      display: inline-block; margin-right: 8px; vertical-align: middle;
    }
    .masthead h1 {
      font-family: "Space Grotesk", sans-serif; font-weight: 700; font-size: 54px;
      line-height: 1; letter-spacing: -1.8px; margin: 0 0 14px; color: var(--sg-on-dark);
    }
    .masthead h1 .end-dot { color: var(--sg-decor); }
    .masthead .subtitle {
      font-size: 15px; color: rgba(255,255,255,0.85); max-width: 480px;
      margin: 0 0 6px; line-height: 1.55;
    }
    .masthead .meta {
      font-family: "JetBrains Mono", monospace; font-size: 11px; letter-spacing: 1.6px;
      color: var(--sg-header-muted); text-transform: uppercase;
    }
    .hero { padding: 28px 44px; border-bottom: 1px solid var(--sg-line); background: var(--sg-surface); }
    .hero-label {
      font-family: "JetBrains Mono", monospace; font-size: 11px; letter-spacing: 2.4px;
      text-transform: uppercase; color: var(--sg-accent); margin: 0 0 8px;
    }
    .hero-meta {
      font-family: "JetBrains Mono", monospace; font-size: 11px; letter-spacing: 1px;
      color: var(--sg-muted); margin: 0 0 10px; text-transform: uppercase;
    }
    .hero h2 {
      font-family: "Space Grotesk", sans-serif; font-weight: 700; font-size: 26px;
      line-height: 1.25; letter-spacing: -0.3px; margin: 0 0 12px;
    }
    .hero h2 a { color: var(--sg-text); text-decoration: none; }
    .hero h2 a:hover { color: var(--sg-accent); }
    .hero-thirty { margin: 0 0 16px; padding-left: 18px; font-size: 15px; line-height: 1.6; color: var(--sg-text-2); }
    .hero-thirty li { margin-bottom: 4px; }
    .hero-button {
      display: inline-block; font-family: "JetBrains Mono", monospace; font-size: 12px;
      font-weight: 600; letter-spacing: 1.5px; text-transform: uppercase;
      color: var(--sg-on-dark); background: var(--sg-text);
      padding: 14px 28px; border-radius: 3px; text-decoration: none; min-height: 44px;
    }
    .hero-button:hover { background: var(--sg-accent); }
    .filters { padding: 22px 44px 0; display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
    .filters input[type="search"] {
      flex: 1; min-width: 200px; font-family: "Inter", sans-serif; font-size: 15px;
      padding: 10px 12px; border: 1px solid var(--sg-line); border-radius: 4px;
      background: var(--sg-bg); color: var(--sg-text);
    }
    .filter-chip {
      font-family: "JetBrains Mono", monospace; font-size: 10px; letter-spacing: 1px;
      text-transform: uppercase; color: var(--sg-muted); background: var(--sg-bg);
      border: 1px solid var(--sg-line); padding: 8px 12px; border-radius: 3px;
      cursor: pointer; min-height: 44px;
    }
    .filter-chip.active { color: var(--sg-on-dark); background: var(--sg-accent); border-color: var(--sg-accent); }
    .section-header {
      padding: 28px 44px 14px; display: flex; align-items: center; gap: 14px;
      border-bottom: 1px solid var(--sg-line); background: var(--sg-bg);
    }
    .section-header .index {
      font-family: "JetBrains Mono", monospace; font-weight: 600;
      font-size: 11px; color: var(--sg-accent); letter-spacing: 1.5px;
    }
    .section-header h2 {
      font-family: "Space Grotesk", sans-serif; font-weight: 700; font-size: 19px;
      letter-spacing: 0.5px; text-transform: uppercase; color: var(--sg-text); margin: 0;
    }
    .section-header .rule { flex: 1; height: 2px; background: linear-gradient(90deg, var(--sg-text), transparent); }
    .intro { padding: 28px 44px 8px; font-size: 16px; color: var(--sg-text-2); line-height: 1.65; }
    .intro p { margin: 0 0 12px; }
    .archive { padding: 14px 44px 32px; }
    .issue-card { display: flex; flex-direction: column; padding: 22px 0; border-bottom: 1px solid var(--sg-line); gap: 8px; }
    .issue-card:last-child { border-bottom: none; }
    .issue-meta {
      display: flex; align-items: center; gap: 14px;
      font-family: "JetBrains Mono", monospace; font-size: 10.5px; letter-spacing: 1.8px;
      text-transform: uppercase; color: var(--sg-muted);
    }
    .issue-meta .num {
      display: inline-block; padding: 4px 9px; border: 1px solid var(--sg-text);
      background: var(--sg-bg); color: var(--sg-text); font-weight: 600; letter-spacing: 1.5px;
    }
    .issue-card h3 {
      font-family: "Space Grotesk", sans-serif; font-weight: 700; font-size: 22px;
      line-height: 1.32; letter-spacing: -0.3px; margin: 4px 0 0; color: var(--sg-text);
    }
    .issue-card h3 a { color: var(--sg-text); text-decoration: none; border-bottom: 2px solid transparent; transition: border-color 0.15s ease, color 0.15s ease; }
    .issue-card h3 a:hover { color: var(--sg-accent); border-bottom-color: var(--sg-accent); }
    .issue-tags { margin: 2px 0 0; }
    .tag-chip {
      display: inline-block; font-family: "JetBrains Mono", monospace; font-size: 10px;
      letter-spacing: 1px; text-transform: uppercase; color: var(--sg-chip);
      background: var(--sg-chip-bg); padding: 2px 7px; border-radius: 3px; margin-right: 6px;
    }
    .tag-chip.tag-gulf { color: var(--sg-chip-gulf); background: var(--sg-chip-gulf-bg); }
    .issue-card .read-link {
      display: inline-flex; align-items: center; gap: 8px; margin-top: 8px;
      font-family: "JetBrains Mono", monospace; font-size: 11px; font-weight: 600;
      letter-spacing: 1.5px; text-transform: uppercase; color: var(--sg-accent);
      text-decoration: none; padding-bottom: 3px; border-bottom: 1px solid var(--sg-accent);
      align-self: flex-start; transition: color 0.2s ease, border-color 0.2s ease;
    }
    .issue-card .read-link:hover { color: var(--sg-accent); border-bottom-color: var(--sg-accent); }
    .issue-card .read-link::after { content: "->"; }
    .archive-gap { padding: 18px 0; color: var(--sg-muted); font-style: italic; border-bottom: 1px solid var(--sg-line); }
    .archive-empty { padding: 30px 0; color: var(--sg-muted); font-style: italic; text-align: center; }
    .cta {
      padding: 36px 44px 40px; text-align: center; background: var(--sg-surface);
      border-top: 2px solid var(--sg-text); border-bottom: 1px solid var(--sg-line);
    }
    .cta .label {
      font-family: "JetBrains Mono", monospace; font-size: 10px; letter-spacing: 2px;
      color: var(--sg-accent); text-transform: uppercase; margin-bottom: 12px; display: block; font-weight: 600;
    }
    .cta h3 {
      font-family: "Space Grotesk", sans-serif; font-weight: 700; font-size: 27px;
      color: var(--sg-text); margin: 0 0 12px; letter-spacing: -0.5px;
    }
    .cta p { font-size: 14.5px; color: var(--sg-text-2); margin: 0 auto 22px; line-height: 1.6; max-width: 460px; }
    .cta .cta-buttons { display: inline-flex; flex-wrap: wrap; justify-content: center; gap: 12px; margin-top: 4px; }
    .cta a.button {
      display: inline-block; padding: 14px 30px; font-family: "JetBrains Mono", monospace;
      font-size: 12px; font-weight: 600; letter-spacing: 2px; text-transform: uppercase;
      color: var(--sg-on-dark); background: var(--sg-text); text-decoration: none; border-radius: 3px;
      transition: transform 0.15s ease, background 0.15s ease;
    }
    .cta a.button:hover { transform: translateY(-1px); background: var(--sg-accent); }
    .cta a.button.alt { background: var(--sg-bg); color: var(--sg-text); border: 1.5px solid var(--sg-text); }
    .cta a.button.alt:hover { background: var(--sg-text); color: var(--sg-on-dark); }
    .colophon { padding: 26px 44px 32px; text-align: center; background: var(--sg-bg); }
    .colophon .sig {
      font-family: "JetBrains Mono", monospace; font-size: 10px; letter-spacing: 2px;
      color: var(--sg-muted); text-transform: uppercase; margin-bottom: 6px;
    }
    .colophon p { font-size: 12.5px; color: var(--sg-muted); margin: 0; line-height: 1.55; }
    @media (max-width: 600px) {
      body { padding: 16px 8px; }
      .masthead { padding: 28px 22px 24px; }
      .masthead h1 { font-size: 42px; }
      .hero { padding: 22px; }
      .filters { padding: 18px 22px 0; }
      .section-header { padding: 24px 22px 12px; }
      .intro, .archive { padding-left: 22px; padding-right: 22px; }
      .cta { padding: 30px 22px 34px; }
      .colophon { padding: 22px 22px 28px; }
      .issue-card h3 { font-size: 19px; }
    }
"""

HEAD = """<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="light dark">
  <title>SIGNAL // Weekly AI Intelligence Briefing</title>
  <meta name="description" content="A weekly AI intelligence briefing curated for leaders and professionals. The viral story, strategic moves, MENA developments, and one practical tip -- every Monday.">
  <meta property="og:title" content="SIGNAL // Weekly AI Intelligence Briefing">
  <meta property="og:description" content="A weekly AI intelligence briefing curated for leaders. One brief a week. No noise.">
  <meta property="og:type" content="website">
  <meta property="og:url" content="https://hjt-bit.github.io/ai-news-agent/">
  <meta property="og:image" content="https://hjt-bit.github.io/ai-news-agent/assets/signal_og_card.png">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="SIGNAL // Weekly AI Intelligence Briefing">
  <meta name="twitter:description" content="A weekly AI intelligence briefing curated for leaders. One brief a week. No noise.">
  <meta name="twitter:image" content="https://hjt-bit.github.io/ai-news-agent/assets/signal_og_card.png">
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Space+Grotesk:wght@500;600;700&family=JetBrains+Mono:wght@400;500;600&display=swap" rel="stylesheet">
  <style>
""" + CSS + """
  </style>
</head>
"""

INTRO = """    <div class="section-header">
      <span class="index">00 //</span>
      <h2>What This Is</h2>
      <span class="rule"></span>
    </div>
    <div class="intro">
      <p>Every Monday at 08:00 GST, SIGNAL delivers exactly what matters in AI -- in five minutes. The viral story of the week, two strategic moves for leaders, two MENA developments, two consumer signals, and one practical tip you can use the same day.</p>
      <p>Built by an autonomous agent. Reviewed and shipped each week.</p>
    </div>
"""

CTA_FOOTER = """    <div class="cta">
      <span class="label">// Subscribe</span>
      <h3>Get SIGNAL every Monday.</h3>
      <p>Curated AI intelligence for leaders and professionals. One brief a week. No noise. Unsubscribe anytime.</p>
      <div class="cta-buttons">
        <a class="button" href="https://www.linkedin.com/newsletters/signal-7459465103449468928/">Subscribe on LinkedIn</a>
        <a class="button alt" href="https://signal-6.kit.com/70ccec5969">Subscribe by email</a>
      </div>
    </div>

    <footer class="colophon">
      <div class="sig">// SIGNAL // by an autonomous AI agent</div>
      <p>Curated each Monday from RSS feeds across MIT Tech Review, OpenAI, AI News, VentureBeat, TechCrunch, The Verge, Wired, The National, Wamda and Arab News.<br>Represents personal views, not those of any employer.</p>
    </footer>
"""


def _issue_number_from_date(datestr):
    """Mirror the agent's date-based issue numbering: issue #001 = week of 2026-05-10."""
    try:
        issue_001 = datetime(2026, 5, 10)
        d = datetime.strptime(datestr, "%Y_%m_%d")
        return max(1, ((d - issue_001).days + 3) // 7 + 1)
    except ValueError:
        return None


def _pretty_date(datestr):
    try:
        return datetime.strptime(datestr, "%Y_%m_%d").strftime("%B %d, %Y").upper()
    except ValueError:
        return datestr


def _short_updated(datestr):
    try:
        return datetime.strptime(datestr, "%Y_%m_%d").strftime("%b %d, %Y").upper()
    except ValueError:
        return datestr


def _extract_headline(path):
    """Pull the issue's lead headline from its newsletter HTML."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            raw = f.read()
    except OSError:
        return None
    # 1. viral lead card
    m = re.search(r'<div class="card viral">\s*<(?:div|h3) class="card-title">(.*?)</(?:div|h3)>', raw, re.S)
    # 2. first card title of any kind
    if not m:
        m = re.search(r'<(?:div|h3) class="card-title">(.*?)</(?:div|h3)>', raw, re.S)
    if m:
        text = re.sub(r"<[^>]+>", "", m.group(1))
        return html.unescape(text).strip() or None
    # 3. page <title>
    m = re.search(r"<title>(.*?)</title>", raw, re.S | re.I)
    if m:
        return html.unescape(m.group(1)).strip() or None
    return None


def _signal_issue_number(raw, datestr):
    """Phase 1 / P1-8: issue number from the signal:issue meta tag when the
    file has one, else the date-based formula (pre-Phase-1 issues)."""
    m = re.search(r'<meta name="signal:issue" content="(\d+)"', raw)
    if m:
        return int(m.group(1))
    return _issue_number_from_date(datestr)


def _has_noindex(raw):
    """Phase 1 / P1-8: a duplicate/test issue carries noindex (D3)."""
    return 'content="noindex"' in raw


FILTER_JS = """
(function () {
  var q = document.getElementById('q');
  var cards = document.querySelectorAll('.issue-card');
  var chips = document.querySelectorAll('[data-filter]');
  var tag = '';
  function apply() {
    var needle = (q.value || '').toLowerCase();
    cards.forEach(function (c) {
      var hay = (c.getAttribute('data-headline') || '').toLowerCase();
      var tags = (c.getAttribute('data-tags') || '').split(',');
      var ok = (!needle || hay.indexOf(needle) > -1) &&
               (!tag || tags.indexOf(tag) > -1);
      c.style.display = ok ? '' : 'none';
    });
    chips.forEach(function (ch) {
      ch.classList.toggle('active', ch.getAttribute('data-filter') === tag);
    });
  }
  q.addEventListener('input', apply);
  chips.forEach(function (ch) {
    ch.addEventListener('click', function () {
      tag = tag === ch.getAttribute('data-filter') ? '' : ch.getAttribute('data-filter');
      apply();
    });
  });
})();
"""

ARCHIVE_HEADER = """    <div class="section-header">
      <span class="index">01 //</span>
      <h2>The Archive</h2>
      <span class="rule"></span>
    </div>
"""


def _issue_tags(raw):
    """Phase 1 / P1-14: tags from the signal:tags meta, else []."""
    m = re.search(r'<meta name="signal:tags" content="([^"]*)"', raw)
    if not m:
        return []
    return [t.strip() for t in m.group(1).split(",") if t.strip()]


def _issue_lead(raw, path):
    """Phase 1 / P1-14: lead headline from signal:lead, else the card fallback."""
    m = re.search(r'<meta name="signal:lead" content="([^"]*)"', raw)
    if m:
        return html.unescape(m.group(1)).strip() or None
    return _extract_headline(path)


def _issue_reading_time(raw):
    """Phase 1 / P1-14: 'N-min read' from the issue's header meta line."""
    m = re.search(r"(\d+-min read)", raw)
    return m.group(1) if m else ""


def _issue_thirty_bullets(raw):
    """Phase 1 / P1-14: the 5 thirty-second bullets, if the block exists."""
    rows = re.findall(r'<a class="ts-row"[^>]*>(.*?)</a>', raw, re.S)
    bullets = []
    for row in rows[:5]:
        text = html.unescape(re.sub(r"<[^>]+>", "", row)).strip()
        if text:
            bullets.append(text)
    return bullets


def _hero_date(datestr):
    try:
        return datetime.strptime(datestr, "%Y_%m_%d").strftime("%d %b %Y").upper()
    except ValueError:
        return datestr


def build_index():
    pattern = os.path.join(NEWSLETTERS_DIR, "newsletter_*.html")
    files = sorted(glob.glob(pattern), reverse=True)
    issues = []  # newest first; one record per real issue number (D3)
    seen_numbers = set()
    gap_after = None  # insert the D4 gap line before this index in `issues`
    for path in files:
        m = re.search(r"newsletter_(\d{4}_\d{2}_\d{2})\.html$", path)
        if not m:
            continue
        datestr = m.group(1)
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                raw = f.read()
        except OSError:
            continue
        if _has_noindex(raw):
            continue
        num = _signal_issue_number(raw, datestr)
        if num is None or num in seen_numbers:
            continue  # an older duplicate of an already-listed issue (D3)
        seen_numbers.add(num)
        # Phase 1 / P1-8 (D4): #020 is missing — mark the gap where it would be.
        if num < 20 and gap_after is None and any(n > 20 for n in seen_numbers):
            gap_after = len(issues)
        issues.append({
            "num": num, "datestr": datestr, "href": path.replace(os.sep, "/"),
            "title": _issue_lead(raw, path) or ("ISSUE #%03d" % num),
            "tags": _issue_tags(raw),
            "reading_time": _issue_reading_time(raw),
            "thirty": _issue_thirty_bullets(raw),
        })

    # Hero: the latest real issue.
    hero_html = ""
    if issues:
        latest = issues[0]
        _meta = "ISSUE #%03d &middot; %s" % (latest["num"], _hero_date(latest["datestr"]))
        if latest["reading_time"]:
            _meta += " &middot; " + html.escape(latest["reading_time"])
        _bullets = ""
        if latest["thirty"]:
            _items = "".join("<li>" + html.escape(b) + "</li>"
                             for b in latest["thirty"])
            _bullets = '<ul class="hero-thirty">' + _items + "</ul>"
        hero_html = (
            '    <section class="hero">\n'
            '      <p class="hero-label">Latest issue</p>\n'
            '      <p class="hero-meta">' + _meta + '</p>\n'
            '      <h2><a href="' + html.escape(latest["href"], quote=True) + '">'
            + html.escape(latest["title"]) + '</a></h2>\n'
            + _bullets +
            '      <a class="hero-button" href="' + html.escape(latest["href"], quote=True) + '">Read the issue &rarr;</a>\n'
            '    </section>\n'
        )

    # Search box + tag filter chips (vanilla inline JS; the full list is in
    # the page, so it shows with JS off).
    all_tags = sorted({t for i in issues for t in i["tags"]})
    chips = "".join(
        '<button type="button" class="filter-chip" data-filter="'
        + html.escape(t, quote=True) + '">' + html.escape(t.upper()) + '</button>'
        for t in all_tags)
    filters_html = (
        '    <div class="filters">\n'
        '      <input type="search" id="q" placeholder="Search issues by headline\u2026" aria-label="Search issues">\n'
        + chips + '\n    </div>\n'
    )

    cards = []
    for idx, iss in enumerate(issues):
        if gap_after is not None and idx == gap_after:
            cards.append('      <p class="archive-gap">No issue on Sep 21, 2026.</p>')
        _tags_html = ""
        if iss["tags"]:
            _chips = "".join(
                '<span class="tag-chip' + (' tag-gulf' if t == "Gulf" else '') + '">'
                + html.escape(t.upper()) + '</span>' for t in iss["tags"])
            _tags_html = '        <p class="issue-tags">' + _chips + '</p>\n'
        cards.append(
            '      <article class="issue-card" data-headline="'
            + html.escape(iss["title"], quote=True) + '" data-tags="'
            + html.escape(",".join(iss["tags"]), quote=True) + '">\n'
            '        <div class="issue-meta">\n'
            '          <span class="num">ISSUE #' + "%03d" % iss["num"] + '</span>\n'
            '          <span>' + html.escape(_pretty_date(iss["datestr"])) + '</span>\n'
            '        </div>\n'
            '        <h3><a href="' + html.escape(iss["href"], quote=True) + '">'
            + html.escape(iss["title"]) + '</a></h3>\n'
            + _tags_html +
            '        <a class="read-link" href="' + html.escape(iss["href"], quote=True) + '">Read the issue</a>\n'
            '      </article>'
        )

    if cards:
        cards_html = "\n".join(cards)
    else:
        cards_html = '      <p class="archive-empty">No issues yet.</p>'

    n = len(issues)
    updated = _short_updated(issues[0]["datestr"]) if issues else ""
    page = (
        '<!DOCTYPE html>\n<html lang="en">\n' + HEAD + '<body>\n'
        '  <main class="container">\n'
        '    <header class="masthead">\n'
        '      <div class="masthead-top">\n'
        '        <span><span class="dot"></span>SIGNAL // ARCHIVE</span>\n'
        '        <span>UPDATED ' + html.escape(updated) + '</span>\n'
        '      </div>\n'
        '      <h1>SIGNAL<span class="end-dot">.</span></h1>\n'
        '      <p class="subtitle">A weekly AI intelligence briefing curated for leaders and professionals. One brief a week. Five minutes. No noise.</p>\n'
        '      <div class="meta">' + str(n) + ' issues archived . curated by an autonomous agent</div>\n'
        '    </header>\n\n'
        + hero_html + '\n'
        + INTRO
        + ARCHIVE_HEADER
        + filters_html +
        '    <div class="archive">\n' + cards_html + '\n    </div>\n\n'
        + CTA_FOOTER +
        '  </main>\n<script>' + FILTER_JS + '</script>\n</body>\n</html>\n'
    )
    with open(INDEX_FILE, "w", encoding="utf-8") as f:
        f.write(page)
    print("Rebuilt %s with %d issue(s)." % (INDEX_FILE, n))




if __name__ == "__main__":
    build_index()
