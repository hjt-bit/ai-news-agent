#!/usr/bin/env python3
"""Standalone QA for a finished SIGNAL issue (Phase 1 / P1-16).

Usage:
    python tools/qa_issue.py newsletters/newsletter_YYYY_MM_DD.html

Runs every HTML-level check from P1-2, P1-3, P1-5, P1-6, P1-7, P1-11 and P1-15
plus the Phase 1b five-part format, budget and Mono checks against the
rendered file, using the agent's own check functions. Prints PASS/WARN/FAIL
per check and exits 1 on any FAIL, 0 otherwise.

Link checks (P1-7) make real HEAD requests. check_issue() accepts a
status_fn(url) -> int for tests; the CLI always uses the live checker.
"""
import os
import re
import sys
import types

# The QA tool only uses agent's pure HTML checks, so it must run even where
# the agent's runtime deps are not installed (same stub pattern as
# test_v10.py; CI installs the real packages from requirements.txt first).
try:
    import feedparser  # noqa: F401
except ImportError:
    _fp = types.ModuleType("feedparser")
    _fp.parse = lambda *a, **k: types.SimpleNamespace(entries=[], feed={})
    sys.modules["feedparser"] = _fp
try:
    import openai  # noqa: F401
except ImportError:
    _oa = types.ModuleType("openai")
    _oa.OpenAI = lambda **kwargs: types.SimpleNamespace(
        chat=types.SimpleNamespace(
            completions=types.SimpleNamespace(create=lambda **kw: None)))
    sys.modules["openai"] = _oa

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import agent  # noqa: E402

SECTION_ANCHORS = ("lead", "strategy", "region", "consumer", "tip")
TAP_TARGETS = (".header-subscribe", ".email-capture a.ec-button",
               ".cta-section .button", ".share-bar a.share-btn", ".ts-row")


def _style_block(html):
    m = re.search(r"<style>(.*?)</style>", html, re.S)
    return m.group(1) if m else ""


def _rule_has_min_height(style, selector):
    for block in style.split("}"):
        if block.split("{")[0].strip() == selector:
            return "min-height: 44px" in block
    return False


def check_issue(path, link_status_fn=None):
    """Run the HTML-level QA checks on one finished issue file.

    Returns (passed, checks) where checks is a list of (status, message).
    passed is False when any check FAILs.
    """
    with open(path, encoding="utf-8") as f:
        html = f.read()
    checks = []

    # P1-2: story limits on rendered HTML.
    counts = agent._count_rendered_stories(html)
    for name, limit in agent.STORY_LIMITS.items():
        n = counts.get(name, 0)
        if n > limit:
            checks.append(("FAIL", f"Section {name} has {n} stories; limit {limit}"))
        else:
            checks.append(("PASS", f"Section {name} has {n} stories (limit {limit})"))

    # P1-3: word budgets (Phase 1b: reading area over 1,100 FAIL, over 950 WARN).
    total = agent.count_reading_words(html)
    if total > agent.WORD_BUDGETS["reading_area_total"]:
        checks.append(("FAIL", f"Reading area has {total} words; "
                       f"limit {agent.WORD_BUDGETS['reading_area_total']}"))
    elif total > agent.WORD_BUDGETS["reading_area_warn"]:
        checks.append(("WARN", f"Reading area has {total} words; over the "
                       f"{agent.WORD_BUDGETS['reading_area_warn']}-word warn threshold"))
    else:
        checks.append(("PASS", f"Reading area has {total} words"))
    for label, words in agent._block_word_counts(html):
        budget = agent.WORD_BUDGETS.get(label)
        if budget is not None and words > budget:
            checks.append(("WARN", f"Block {label} has {words} words; budget {budget}"))

    # Phase 1b: the five-part story format, new budgets, figure rules and
    # verb variety on the rendered HTML (agent.check_issue_format).
    checks += agent.check_issue_format(html)

    # Phase 1b: 30-second rows (14 words) and Number-of-the-week context
    # (15 words) on the rendered HTML.
    for m in re.finditer(r'<a class="ts-row"[^>]*>(.*?)</a>', html, re.S):
        inner = re.sub(r'<span class="tag-chip[^"]*">[^<]*</span>', "",
                       m.group(1))
        text = re.sub(r"<[^>]+>", "", inner).strip()
        n = agent._count_words(text)
        if n > agent.WORD_BUDGETS["thirty_seconds_row"]:
            checks.append(("FAIL", f"30-second row over "
                           f"{agent.WORD_BUDGETS['thirty_seconds_row']} words "
                           f"({n}): {text[:40]}"))
    _nctx = re.search(r'<p class="number-context">(.*?)</p>', html, re.S)
    if _nctx:
        n = agent._count_words(re.sub(r"<[^>]+>", "", _nctx.group(1)))
        if n > agent.WORD_BUDGETS["number_context"]:
            checks.append(("FAIL", f"Number-of-the-week context over "
                           f"{agent.WORD_BUDGETS['number_context']} words ({n})"))
        else:
            checks.append(("PASS", "Number-of-the-week context is within budget"))

    # Phase 1b / D3: the meta line carries the issue number, a real date in
    # DD MMM YYYY form, and the reading time.
    if re.search(r"ISSUE #\d+ (?:&middot;|·) \d{2} [A-Z]{3} \d{4}", html):
        checks.append(("PASS", "Meta line has issue number and a DD MMM YYYY date"))
    else:
        checks.append(("FAIL", "Meta line is not 'ISSUE #NNN · DD MMM YYYY · N-MIN READ'"))

    # Phase 1b / V5: JetBrains Mono only on the allow-list.
    _style = _style_block(html)
    _mono_bad = agent.mono_allowlist_violations(_style)
    for sel in _mono_bad:
        checks.append(("FAIL", f"JetBrains Mono used outside the allow-list: {sel}"))
    if not _mono_bad:
        checks.append(("PASS", "JetBrains Mono only on the allow-list (V5)"))

    # P1-5: every Gulf Watch item has a one-line summary (20 words or fewer).
    for m in re.finditer(r'<a class="gulf-item"[^>]*>(.*?)</a>', html, re.S):
        inner = m.group(1)
        head = re.search(r'<span class="gulf-headline">(.*?)</span>', inner, re.S)
        title = (re.sub(r"<[^>]+>", "", head.group(1)).strip() if head else "?")
        sm = re.search(r'<span class="gulf-summary">(.*?)</span>', inner, re.S)
        if not sm:
            checks.append(("FAIL", f"Gulf Watch item has no one-line summary: "
                           f"{title[:50]}"))
        elif agent._count_words(re.sub(r"<[^>]+>", "", sm.group(1))) > agent.WORD_BUDGETS["gulf_watch_line"]:
            checks.append(("FAIL", f"Gulf Watch summary over "
                           f"{agent.WORD_BUDGETS['gulf_watch_line']} words: {title[:50]}"))

    # P1-6: style sheet and language lint.
    _lint16 = agent.lint_issue(html)
    for msg in _lint16:
        checks.append(("WARN", msg))
    if not _lint16:
        checks.append(("PASS", "Style lint: no casing, jargon, figure, "
                       "personal-term or action-verb warnings"))

    # P1-7: link domain and typo checks (live HEAD requests by default).
    checks += agent.check_issue_links(html, status_fn=link_status_fn)

    # P1-11: section anchors, 30-second links, tag chips, card order,
    #        masthead reading time.
    for anchor in SECTION_ANCHORS:
        if f'id="{anchor}"' in html:
            checks.append(("PASS", f"Section anchor id=\"{anchor}\" present"))
        else:
            checks.append(("FAIL", f"Missing section anchor id=\"{anchor}\""))
    for m in re.finditer(r'<a class="ts-row"[^>]*href="#([^"]+)"', html):
        target = m.group(1)
        if f'id="{target}"' in html:
            checks.append(("PASS", f"30-second row links to #{target}"))
        else:
            checks.append(("FAIL", f"30-second row links to missing #{target}"))
    for m in re.finditer(r'<span class="tag-chip[^"]*">([^<]*)</span>', html):
        tag = m.group(1).strip()
        if tag.upper() in [t.upper() for t in agent.TOPIC_TAGS]:
            checks.append(("PASS", f"Tag chip is a D10 tag: {tag}"))
        else:
            checks.append(("FAIL", f"Tag chip is not a D10 tag: {tag}"))
    for label, block in agent._story_block_texts(html):
        if label not in ("lead", "strategic", "region", "consumer"):
            continue
        # Phase 1b: every story uses the same five-part order — tag chip,
        # headline, So what, bullets, Do this week, source line. Phase 1c
        # part 3: region stories are normal cards, so every headline is
        # .card-title.
        _head = "card-title"
        markers = [("tag-chip", "tag chip"), (_head, "headline"),
                   ("card-sowhat", "So what"), ("card-bullets", "bullets"),
                   ("card-action", "Do this week"),
                   ("sources-line", "source line")]
        positions = []
        for needle, name in markers:
            i = block.find(needle)
            if i != -1:
                positions.append((i, name))
        if positions != sorted(positions):
            checks.append(("FAIL", f"Card elements out of order in a {label} card"))
        for needle, name in (("card-sowhat", "So what"),
                             ("card-bullets", "bullets"),
                             ("card-action", "Do this week"),
                             ("sources-line", "source line")):
            if needle not in block:
                checks.append(("FAIL", f"{label} card is missing its {name}"))
    meta = re.search(r"(\d+)-MIN READ", html)
    if meta and meta.group(1) == agent.reading_time_text(total).split("-")[0]:
        checks.append(("PASS", f"Masthead reading time matches the counted words "
                       f"({meta.group(1)}-MIN READ)"))
    elif meta:
        checks.append(("FAIL", f"Masthead reading time is {meta.group(1)}-MIN READ "
                       f"but the counted words give "
                       f"{agent.reading_time_text(total)}"))
    else:
        checks.append(("FAIL", "Masthead has no reading time"))

    # P1-15: accessibility and mobile.
    if '<html lang="en">' in html:
        checks.append(("PASS", "Page declares lang=en"))
    else:
        checks.append(("FAIL", "Page does not declare lang=en"))
    h1s = len(re.findall(r"<h1[\s>]", html))
    if h1s == 1:
        checks.append(("PASS", "Exactly one h1"))
    else:
        checks.append(("FAIL", f"Page has {h1s} h1 elements; expected 1"))
    h2s = len(re.findall(r"<h2[\s>]", html))
    # Phase 1c part 3: the Gulf header carries a second class
    # (class="section-header section-header-gulf"), so match the class
    # token followed by a quote or whitespace, not just a closing quote.
    headers = len(re.findall(r'class="section-header[\s"]', html))
    if h2s == headers and h2s > 0:
        checks.append(("PASS", f"One h2 per section ({h2s})"))
    else:
        checks.append(("FAIL", f"Page has {h2s} h2 elements for "
                       f"{headers} section headers"))
    for img in re.findall(r"<img [^>]*>", html):
        if "alt=" in img and "width=" in img and "height=" in img:
            checks.append(("PASS", "Image has alt, width and height"))
        else:
            checks.append(("FAIL", f"Image is missing alt, width or height: "
                           f"{img[:80]}"))
    style = _style_block(html)
    for selector in TAP_TARGETS:
        if _rule_has_min_height(style, selector):
            checks.append(("PASS", f"Tap target {selector} is at least 44px"))
        else:
            checks.append(("FAIL", f"Tap target {selector} is below 44px"))

    passed = not any(s == "FAIL" for s, _ in checks)
    return passed, checks


def main(argv):
    if len(argv) != 2:
        print("usage: python tools/qa_issue.py "
              "newsletters/newsletter_YYYY_MM_DD.html", file=sys.stderr)
        return 2
    path = argv[1]
    if not os.path.exists(path):
        print(f"qa_issue.py: no such file: {path}", file=sys.stderr)
        return 2
    # Phase 1d: CI/test aid — SIGNAL_QA_STUB_LINKS=1 makes the CLI use a
    # stub link checker (every link resolves) so the P1-16 CLI test does
    # not need the internet. The live checker is still the default; the
    # stub only replaces the HTTP layer (agent._link_status), and the test
    # still asserts exit 0 on a valid issue.
    stub = os.environ.get("SIGNAL_QA_STUB_LINKS") == "1"
    passed, checks = check_issue(
        path, link_status_fn=(lambda url: 200) if stub else None)
    icon = {"PASS": "\u2713", "WARN": "\u26a0", "FAIL": "\u2717"}
    for status, msg in checks:
        print(f"  {icon[status]} [{status}] {msg}")
    fails = sum(1 for s, _ in checks if s == "FAIL")
    warns = sum(1 for s, _ in checks if s == "WARN")
    print(f"  Result: {'PASS' if passed else 'FAIL'} "
          f"({fails} fail, {warns} warn, "
          f"{len(checks) - fails - warns} pass) — {path}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
