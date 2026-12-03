#!/usr/bin/env python3
"""Offline review-mode dry run for SIGNAL Phase 1b (Stage 2 baseline).

Renders a full issue through the real generate_newsletter() pipeline with
every network/LLM boundary stubbed, using the same fixture shapes as
test_v10.py (mk_article / passing_fixture). No network calls, no publishing,
no Kit/Beehiiv API calls. The rendered HTML is the "after" sample for
Phase 1b: it shows what the agent's template produces in the five-part
story format.

Run from the repository root:
    python3 audit/dryrun.py
Output:
    audit/dryrun_after.html  (copy of review/newsletter_YYYY_MM_DD.html)

Zero live network calls: link resolution is stubbed the way test_v10.py
does it, fixture links are plausible news URLs, and the
run installs a socket blocker before the pipeline starts — any live
socket call fails the run loudly instead of silently reaching the network.
After rendering, tools/qa_issue.py runs in-process on the output with
stubbed links; the dry run exits 1 if QA FAILs.

Stubbed (network/LLM boundary only — all local scoring, selection QA,
rendering and template code runs for real):
    fetch_recent_news, fetch_podcast_topics, filter_ai_relevance,
    select_articles, analyze_article, fact_check_stories,
    cull_unverifiable_stories, generate_tip_of_week,
    generate_social_derivatives, generate_take_suggestions, _link_resolves,
    rewrite_opener, maybe_create_beehiiv_draft, maybe_create_kit_draft.
"""
import os
import shutil
import sys
import types
from datetime import datetime, timedelta

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO_ROOT)
os.chdir(REPO_ROOT)

# Hermetic import (same as test_v10.py): the sandbox has no network installs,
# so stub the optional/heavy modules before importing agent. No real LLM or
# feed parsing is used — every network/LLM boundary is stubbed below anyway.
sys.modules["openai"] = types.ModuleType("openai")
sys.modules["openai"].OpenAI = lambda **kwargs: None  # never called; all LLM calls stubbed
_fake_fp = types.ModuleType("feedparser")
_fake_fp.parse = lambda *a, **k: types.SimpleNamespace(entries=[], feed={})
sys.modules["feedparser"] = _fake_fp

import agent  # noqa: E402


def mk_article(title, link, source="TestSource", summary="A test summary.",
               magnitude=7.0):
    return {
        "title": title, "link": link, "source": source, "summary": summary,
        "published": datetime.combine(
            agent._issue_date() - timedelta(days=2), datetime.min.time()),
        "_score": 70, "_ai_relevance": 8,
        "_magnitude_score": magnitude, "_key_figures": ["$1B"],
    }


def build_fixtures():
    """Fixture issue: 1 viral, 2 business, 2 everyday, 2 region,
    2 KSA + 2 UAE Gulf Watch one-liners. All titles/summaries are test
    data (generic, from the test_v10.py fixture style). Links are
    plausible news URLs with article paths."""
    viral = mk_article("OpenAI launches new reasoning model",
                       "https://www.theverge.com/ai/2026/11/23/openai-new-reasoning-model",
                       magnitude=9.0)
    biz = [
        mk_article("Anthropic raises funding round",
                   "https://www.reuters.com/technology/anthropic-funding-round-2026-11-23/",
                   magnitude=8.0),
        mk_article("Microsoft expands AI cloud in Europe",
                   "https://www.bloomberg.com/news/articles/microsoft-expands-ai-cloud-europe",
                   magnitude=7.5),
    ]
    eve = [
        mk_article("New AI gadget for consumers",
                   "https://www.wired.com/story/new-ai-gadget-consumers/",
                   magnitude=7.2),
        mk_article("ChatGPT gets voice mode upgrade",
                   "https://techcrunch.com/2026/11/23/chatgpt-voice-mode-upgrade/",
                   magnitude=7.0),
    ]
    me = [
        mk_article("Saudi fund backs AI datacenter",
                   "https://www.arabnews.com/node/saudi-fund-backs-ai-datacenter",
                   source="Arab News",
                   summary="Saudi Arabia's PIF backs a new AI datacenter in Riyadh.",
                   magnitude=7.4),
        mk_article("UAE launches national AI agent",
                   "https://www.thenationalnews.com/uae/uae-launches-national-ai-agent",
                   source="The National",
                   summary="The UAE launches a national AI agent for government services.",
                   magnitude=7.1),
    ]
    gw = [
        mk_article("Saudi Arabia approves AI research fund",
                   "https://www.arabnews.com/node/saudi-ai-research-fund", source="Arab News",
                   summary="Saudi Arabia approves a new AI research fund in Riyadh.",
                   magnitude=6.5),
        mk_article("Riyadh hosts global AI summit",
                   "https://www.arabnews.com/node/riyadh-ai-summit", source="Arab News",
                   summary="Riyadh hosts a global AI summit with Saudi ministers.",
                   magnitude=6.4),
        mk_article("Dubai opens AI campus for startups",
                   "https://www.thenationalnews.com/uae/dubai-ai-campus-startups", source="The National",
                   summary="Dubai opens an AI campus for startups in the UAE.",
                   magnitude=6.3),
        mk_article("Abu Dhabi fund invests in AI chips",
                   "https://www.thenationalnews.com/uae/abu-dhabi-fund-ai-chips", source="The National",
                   summary="An Abu Dhabi fund invests in AI chips in the UAE.",
                   magnitude=6.2),
    ]
    return viral, biz, eve, me, gw


def fake_analysis(article, audience):
    """Deterministic analysis dict in the exact schema analyze_article
    returns, built only from the fixture title/summary (no invented facts).
    Phase 1b: returns BOTH the canonical five-part fields (so_what,
    bullets, do_this_week) and the legacy aliases, so the renderers take
    the same path the real pipeline does."""
    title = article["title"]
    if audience in ("business", "viral"):
        # Vary the action verb per story (P1-6: max 2 actions may share a verb).
        if "Anthropic" in title:
            action = "Check your vendor exposure to the new round this week"
            so_what = "A big funding round reprices AI vendors for enterprise buyers."
            bullets = ["Anthropic closed a new round with existing backers.",
                       "Terms were not disclosed in the announcement."]
        elif "Microsoft" in title:
            action = "Map your cloud spend against the new pricing this week"
            so_what = "Cloud pricing shifts change what AI workloads cost to run."
            bullets = ["Microsoft added new regions for its AI cloud services.",
                       "Enterprise customers get lower latency in Europe."]
        else:
            action = "Ask your CTO to price the change this week"
            so_what = "A new reasoning model changes what Gulf buyers pay for AI this year."
            bullets = ["OpenAI's new model tops reasoning benchmarks in early tests.",
                       "The launch puts $1B of annual AI spend up for review."]
        return {
            "headline": title,
            "so_what": so_what,
            "why_you_care": so_what,
            "bullets": bullets,
            "what_happened": " ".join(bullets),
            "do_this_week": action,
            "leader_action": action,
            "gulf_lens": "",
        }
    if audience == "middle_east":
        if "Saudi" in title:
            so_what = "Saudi Arabia's PIF backs a new AI datacenter in Riyadh."
            bullets = ["The fund committed capital to a Riyadh datacenter project.",
                       "Construction starts next year with local partners."]
            action = "Track the datacenter build for your vendor shortlist"
        else:
            so_what = "The UAE launches a national AI agent for government services."
            bullets = ["The agent will handle government services for residents.",
                       "It launches with Arabic and English support."]
            action = "Watch the rollout for your government clients"
        return {
            "headline": title,
            "so_what": so_what,
            "tldr": so_what,
            "bullets": bullets,
            "what_happened": " ".join(bullets),
            "do_this_week": action,
            "leader_action": action,
        }
    if "gadget" in title.lower():
        so_what = "It saves time on everyday tasks"
        bullets = ["A new AI gadget you can try today.",
                   "Setup takes five minutes with no account needed."]
        action = "Try it once this week"
    else:
        so_what = "Voice mode makes ChatGPT faster to use hands-free."
        bullets = ["ChatGPT voice mode now handles longer conversations.",
                   "It works in the app with no extra cost."]
        action = "Test voice mode on your next drive"
    return {  # everyday
        "headline": title,
        "so_what": so_what,
        "tldr": so_what,
        "bullets": bullets,
        "in_plain_english": " ".join(bullets),
        "why_you_care": so_what,
        "what_to_do": action,
        "do_this_week": action,
    }


def main():
    viral, biz, eve, me, gw = build_fixtures()
    all_articles = [viral] + biz + eve + me + gw

    def fake_fetch(days=None):
        return list(all_articles)

    def fake_podcast():
        return [], ""

    def fake_filter(articles):
        for a in articles:
            a["_ai_relevance"] = 8
        return list(articles)

    def fake_select(articles, viral_article=None):
        picks = {"business": list(biz), "everyday": list(eve),
                 "middle_east": list(me), "gulf_watch": []}
        # Phase 1b: Gulf Watch must never duplicate a story already used
        # in a track — the old fixture let backfill pull a Gulf Watch item
        # into the region slot while it stayed in Gulf Watch, which QA
        # FAILs as "Gulf Watch duplicates main regional list".
        used = {viral["link"]}
        for track in ("business", "everyday", "middle_east"):
            used |= {a["link"] for a in picks[track]}
        for art in gw:
            if art["link"] in used:
                continue
            country = agent.classify_gulf_country(art)
            if country is None:
                continue
            art["_gulf_country"] = country
            picks["gulf_watch"].append(art)
            used.add(art["link"])
        return picks

    def fake_fact_check(v, picks):
        for art in [v] + picks.get("business", []) + picks.get("everyday", []) \
                + picks.get("middle_east", []):
            art["_fact_check"] = {
                "confidence": "HIGH", "claim_searched": "fixture",
                "corroborating_sources": ["a", "b"],
                "contradicting_sources": []}
        return v, picks

    def fake_cull(v, picks):
        total = 1 + len(picks.get("business", [])) \
            + len(picks.get("everyday", [])) + len(picks.get("middle_east", []))
        return v, picks, {"total_before": total, "exclusions": [],
                          "lead_swapped": None}

    def fake_tip():
        return {"title": "Test tip: chain prompts for better drafts",
                "what": "Chain two short prompts instead of one long one.",
                "try_this": "Split your next prompt into a draft step and a tighten step.",
                "link_url": "https://github.com/hjt-bit/ai-news-agent",
                "link_label": "See the repo"}

    def fake_derivatives(brief):
        return {"linkedin_post": {"hook": "fixture", "bullets": [], "cta": ""},
                "ig_carousel_outline": {"slides": []},
                "reel_script_outline": {"hook": "", "beats": [], "cta": ""}}

    def fake_take_suggestions(viral_pair, biz_pairs, me_items):
        return {"suggestions": [{
            "story": "Fixture take",
            "angles": [{"angle": "Fixture angle one",
                        "why_it_matters_regionally": "Fixture relevance",
                        "provocation": "Fixture provocation"}]}]}

    # --- apply the stubs (network/LLM boundary only) ---
    agent.fetch_recent_news = fake_fetch
    agent.fetch_podcast_topics = fake_podcast
    agent.filter_ai_relevance = fake_filter
    agent.select_articles = fake_select
    agent.analyze_article = fake_analysis
    agent.fact_check_stories = fake_fact_check
    agent.cull_unverifiable_stories = fake_cull
    agent.generate_tip_of_week = fake_tip
    agent.generate_social_derivatives = fake_derivatives
    agent.generate_take_suggestions = fake_take_suggestions
    agent._link_resolves = lambda url, timeout=6: True
    agent._link_status = lambda url, timeout=6: 200  # Phase 1 / P1-7
    agent.rewrite_opener = lambda article, data: data.get("why_you_care")
    def fake_thirty_seconds(story_pairs):
        """Phase 1 / P1-4: deterministic 30-second summary + number of the
        week, built only from the fixture stories (no LLM, no invented facts)."""
        pairs = list(story_pairs or [])[:5]
        bullets = [{"text": (d.get("headline") or a["title"]),
                    "story_link": a["link"]} for a, d in pairs]
        return ({"bullets": bullets,
                 "number": {"figure": "$1B",
                            "context": "at stake in the lead story",
                            "story_link": pairs[0][0]["link"]}}, [])

    agent.maybe_create_beehiiv_draft = lambda *a, **k: None
    agent.maybe_create_kit_draft = lambda *a, **k: None
    agent.build_thirty_seconds = fake_thirty_seconds

    print("Running offline review-mode dry run (no network, no publishing)...")
    # Phase 1b / A2: prove zero live network calls — any socket use fails
    # the run loudly instead of silently reaching the network.
    import socket as _socket
    _real_socket = _socket.socket
    _real_create_connection = _socket.create_connection

    def _blocked_socket(*a, **k):
        raise RuntimeError("dry run: blocked a live network call")

    _socket.socket = _blocked_socket
    _socket.create_connection = _blocked_socket
    try:
        # Pin the viral lead: with all fixtures tied on score, auto-detection
        # picked a Gulf Watch item as the viral, which tripped entity dedup
        # (the Saudi region story dropped, backfilled by a Gulf Watch item).
        agent.generate_newsletter(
            publish=False, force_lead="OpenAI launches new reasoning model")
    finally:
        _socket.socket = _real_socket
        _socket.create_connection = _real_create_connection

    # generate_newsletter chdirs into review/; the HTML lands there.
    review_dir = os.path.join(REPO_ROOT, "review")
    rendered = sorted(f for f in os.listdir(review_dir)
                      if f.startswith("newsletter_") and f.endswith(".html"))
    if not rendered:
        print("ERROR: no newsletter HTML rendered into review/")
        return 1
    src = os.path.join(review_dir, rendered[0])
    dst = os.path.join(REPO_ROOT, "audit", "dryrun_after.html")
    shutil.copyfile(src, dst)
    os.chdir(REPO_ROOT)
    print(f"Rendered: {src}")
    print(f"Saved after-sample: {dst} ({os.path.getsize(dst)} bytes)")

    # Phase 1b: run tools/qa_issue.py in-process on the rendered output,
    # with link resolution stubbed the way test_v10.py does it.
    sys.path.insert(0, os.path.join(REPO_ROOT, "tools"))
    import qa_issue
    passed, _checks = qa_issue.check_issue(dst, link_status_fn=lambda url: 200)
    for status, msg in _checks:
        if status == "FAIL":
            print(f"  QA FAIL: {msg}")
    print(f"  QA gate on {dst}: {'PASS' if passed else 'FAIL'}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
