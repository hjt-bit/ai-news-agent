"""
SIGNAL Agent v10 — Test Suite
Hermetic tests for the v10 fail-closed pipeline: review gate, prompt-injection
hardening, fact-check UNVERIFIED/CONTRADICTED, HTML escaping, tip URL
validation, single-analysis, QA enforcement, take placeholder, social
derivatives, and build_index.

No live network calls: Serper/Beehiiv HTTP is monkey-patched out everywhere.
Run: python3 test_v10.py
"""

import copy
import json
import os
import re
import sys
import types
from datetime import date, datetime, timedelta

# ─── Fake OpenAI (stubbed BEFORE importing agent_v10) ─────────────────────────

class FakeMessage:
    def __init__(self, content):
        self.content = content

class FakeChoice:
    def __init__(self, content):
        self.message = FakeMessage(content)

class FakeResponse:
    def __init__(self, content):
        self.choices = [FakeChoice(content)]

# Optional per-test overrides for the fake LLM
RAISE_ON = None
REWRITE_OPENER_RESPONSE = "fallback opener"          # set to a prompt substring to simulate an LLM failure
REL_SCORES = {}         # article-index -> relevance score for the relevance filter

class FakeCompletions:
    def create(self, **kwargs):
        # v10: system message is FIRST, user prompt SECOND — scan all messages.
        text = " ".join(m.get("content", "") for m in kwargs.get("messages", []))
        if RAISE_ON and RAISE_ON in text:
            raise RuntimeError("simulated LLM failure")
        if "AI-relevance classifier" in text:
            return FakeResponse(json.dumps(REL_SCORES))
        elif "editorial judgment engine" in text:
            return FakeResponse('{"0": {"financial": 9, "user_impact": 8, "novelty": 9, "brand": 10, "virality": 9, "key_figures": ["$60 billion", "all-stock deal"]}, "1": {"financial": 3, "user_impact": 6, "novelty": 5, "brand": 7, "virality": 4, "key_figures": ["750 million users"]}, "2": {"financial": 6, "user_impact": 7, "novelty": 6, "brand": 8, "virality": 5, "key_figures": ["$5 billion"]}}')
        elif "editor of SIGNAL" in text:
            return FakeResponse('{"business": [0, 1, 2], "everyday": [3, 4, 5], "middle_east": []}')
        elif "tight, scannable newsletter cards" in text:
            return FakeResponse('{"headline": "Test Headline", "why_you_care": "The angle readers care about", "what_happened": "Something happened", "leader_action": "Take this action"}')
        elif "Rewrite ONLY the opener" in text:
            return FakeResponse(json.dumps({"why_you_care": REWRITE_OPENER_RESPONSE}))
        elif "NOVEL, non-obvious AI tip" in text:
            # v10 schema: title/tool_name/url/one_liner/how_to/why_now
            return FakeResponse('{"title": "Test Tip", "tool_name": "TestTool", "url": "https://example.com/tool", "one_liner": "A great tip", "how_to": "Step 1, Step 2", "why_now": "Because reasons"}')
        elif "OUTLINES" in text:
            return FakeResponse(json.dumps({
                "linkedin_post": {"hook": "hook idea", "bullets": ["b1"], "cta": "cta idea"},
                "ig_carousel_outline": {"slides": [{"headline": "s1", "visual": "v1"}]},
                "reel_script_outline": {"hook": "h", "beats": ["b1"], "cta": "c"},
            }))
        elif "TAKE SUGGESTIONS" in text:
            return FakeResponse(json.dumps({
                "suggestions": [
                    {"story": "Test Viral Story",
                     "angles": [
                         {"angle": "Suggested take one", "why_it_matters_regionally": "Regional relevance one",
                          "provocation": "Provocative question one?"},
                         {"angle": "Suggested take two", "why_it_matters_regionally": "Regional relevance two",
                          "provocation": "Provocative statement two."},
                     ]},
                ]
            }))
        else:
            return FakeResponse('{}')

class FakeChat:
    completions = FakeCompletions()

class FakeClient:
    chat = FakeChat()

fake_openai = types.ModuleType("openai")
fake_openai.OpenAI = lambda **kwargs: FakeClient()
sys.modules["openai"] = fake_openai

# Stub feedparser too (sandbox has no network installs; CI installs the real
# package from requirements.txt before running tests)
fake_feedparser = types.ModuleType("feedparser")
fake_feedparser.parse = lambda *a, **k: types.SimpleNamespace(entries=[], feed={})
sys.modules["feedparser"] = fake_feedparser

sys.path.insert(0, os.path.dirname(__file__))
try:
    import agent as agent          # repo live filename (paste target)
except ImportError:
    import agent_v10 as agent      # standalone zip filename

# ─── Test utilities ──────────────────────────────────────────────────────────
passed = 0
failed = 0

def check(condition, label):
    global passed, failed
    if condition:
        passed += 1
        print(f"  PASS  {label}")
    else:
        failed += 1
        print(f"  FAIL  {label}")

def reset_flags():
    for key, val in agent.RUN_FLAGS.items():
        if isinstance(val, bool):
            agent.RUN_FLAGS[key] = False
        elif isinstance(val, int):
            agent.RUN_FLAGS[key] = 0
        else:
            agent.RUN_FLAGS[key] = []

def banner(title):
    print("=" * 60)
    print(f"  {title}")
    print("=" * 60)

def mk_article(title, link, source="TestSource", summary="A test summary."):
    # v12.18 rule 11: a clean fixture carries a real publication date inside
    # the issue's seven-day window (issue Monday minus 2 days).
    return {"title": title, "link": link, "source": source, "summary": summary,
            "published": datetime.combine(agent._issue_date() - timedelta(days=2), datetime.min.time()),
            "_score": 70, "_ai_relevance": 8,
            "_magnitude_score": 7.5, "_key_figures": ["$1B"]}

def passing_fixture(confidence="HIGH"):
    """A minimal issue that should pass QA cleanly."""
    viral = mk_article("OpenAI launches new reasoning model", "https://techcrunch.com/ai-model")
    viral["_magnitude_score"] = 9.0
    viral["_fact_check"] = {"confidence": confidence, "claim_searched": "x",
                            "corroborating_sources": ["a", "b", "c"], "contradicting_sources": []}
    biz = [mk_article("Anthropic raises funding round", "https://venturebeat.com/anthropic-funding")]
    biz[0]["_magnitude_score"] = 7.5
    biz[0]["_fact_check"] = {"confidence": "MEDIUM", "claim_searched": "x",
                             "corroborating_sources": ["a"], "contradicting_sources": []}
    eve = [mk_article("New AI gadget for consumers", "https://theverge.com/ai-gadget")]
    eve[0]["_fact_check"] = {"confidence": "MEDIUM", "claim_searched": "x",
                             "corroborating_sources": ["a"], "contradicting_sources": []}
    me = [mk_article("Saudi fund backs AI datacenter", "https://arabnews.com/saudi-ai",
                     source="Arab News")]
    me[0]["_fact_check"] = {"confidence": "MEDIUM", "claim_searched": "x",
                            "corroborating_sources": ["a"], "contradicting_sources": []}
    picks = {"business": biz, "everyday": eve, "middle_east": me}
    tip = {"title": "Prompt chaining tip", "tool_name": "ChatGPT",
           "url": "https://example.com/tool", "one_liner": "x", "how_to": "x", "why_now": "x"}
    return viral, picks, tip

agent.client = FakeClient()

# ─── Phase 1 / P1-0: hermetic QA report ──────────────────────────────────────
# run_qa_checks() writes qa_report.md into the cwd on every call. Left alone,
# the suite rewrites the repo's real qa_report.md on every run (new timestamp
# + test-fixture contents), so `git status` is never clean after a test run.
# Redirect the write into a temp dir whenever the cwd is the repo root; when
# a test has chdir'd elsewhere (e.g. the cull-failsafe bundle test), the
# write goes to that cwd exactly as before.
import tempfile as _tempfile
_QA_REPORT_TMPDIR = _tempfile.mkdtemp(prefix="signal_qa_report_")
_orig_write_qa_report = agent._write_qa_report
def _hermetic_write_qa_report(checks, passed):
    if os.getcwd() == os.path.dirname(os.path.abspath(__file__)):
        _cwd = os.getcwd()
        try:
            os.chdir(_QA_REPORT_TMPDIR)
            _orig_write_qa_report(checks, passed)
        finally:
            os.chdir(_cwd)
    else:
        _orig_write_qa_report(checks, passed)
agent._write_qa_report = _hermetic_write_qa_report

# ─── TEST 1: v10 scaffold — dead code gone, new constants present ────────────
banner("v10 TEST 1 — Scaffold (cleanup + new config)")
reset_flags()
check(not hasattr(agent, "FORCED_LEAD"), "FORCED_LEAD constant removed")
check(not hasattr(agent, "FORCED_ISSUE"), "FORCED_ISSUE constant removed")
check(not hasattr(agent, "TEASER_MODE"), "TEASER_MODE removed")
check(not hasattr(agent, "score_articles"), "dead score_articles() v1 removed")
check(hasattr(agent, "RUN_FLAGS"), "RUN_FLAGS exists")
check(hasattr(agent, "REVIEW_DIR") and agent.REVIEW_DIR == "review", "REVIEW_DIR == 'review'")
check(hasattr(agent, "AUTHOR_NAME"), "AUTHOR_NAME TODO field exists")
check(hasattr(agent, "BEEHIIV_API_KEY"), "BEEHIIV_API_KEY placeholder exists")
check(hasattr(agent, "SYSTEM_GUARD"), "SYSTEM_GUARD prompt-injection guard exists")
check(callable(agent.parse_args), "parse_args() exists")
check(callable(agent.generate_social_derivatives), "generate_social_derivatives() exists")
check(callable(agent.generate_take_suggestions), "generate_take_suggestions() exists")

# ─── TEST 2: CLI args — review mode default, publish opt-in ──────────────────
banner("v10 TEST 2 — CLI args (review-by-default)")
args = agent.parse_args([])
check(args.publish is False, "default run is NOT publish (review mode)")
check(args.force_lead is None, "--force-lead defaults to None")
check(args.force_issue is None, "--force-issue defaults to None")
args = agent.parse_args(["--publish", "--force-lead", "openai", "--force-issue", "21"])
check(args.publish is True, "--publish opt-in works")
check(args.force_lead == "openai", "--force-lead captured")
check(args.force_issue == 21, "--force-issue captured")

# ─── TEST 3: AI-relevance filter — normal + fail-closed ──────────────────────
banner("v10 TEST 3 — Relevance filter (normal + fail-closed)")
reset_flags()
# 12 articles: 11 pass at threshold 6 -> no safety fallback -> run stays clean
mock_articles = [
    {"title": f"AI story number {i}", "link": f"https://example.com/{i}",
     "source": "TechCrunch AI", "summary": "An AI story.", "published": None,
     "_score": 80, "_score_breakdown": {}}
    for i in range(12)
]
REL_SCORES = {str(i): 9 for i in range(11)}
REL_SCORES["11"] = 3  # one weak article, rejected
filtered = agent.filter_ai_relevance(copy.deepcopy(mock_articles))
check(len(filtered) == 11, f"filter removes the one low-relevance article (got {len(filtered)})")
check(agent.RUN_FLAGS["relevance_degraded"] is False, "clean filter run is not flagged")

# Fail-closed: LLM error -> everything marked -1, excluded (even through the
# safety fallback), flag set — unscored articles never pass.
RAISE_ON = "AI-relevance classifier"
reset_flags()
failed_batch = copy.deepcopy(mock_articles)
filtered = agent.filter_ai_relevance(failed_batch)
RAISE_ON = None
check(len(filtered) == 0, "LLM error -> all articles excluded (fail closed, not passed through)")
check(all(a.get("_ai_relevance") == -1 for a in failed_batch), "failed batch marked -1 (cannot pass)")
check(agent.RUN_FLAGS["relevance_degraded"] is True, "LLM error sets relevance_degraded flag")
reset_flags()

# ─── TEST 4: Viral detection — magnitude + explicit force_lead ────────────────
banner("v10 TEST 4 — Viral detection (+ explicit one-off force)")
test_articles = [
    {"title": "OpenAI ChatGPT Health", "link": "https://x.com/1", "source": "A",
     "summary": "Health feature", "_score": 90, "_magnitude_score": 7.1, "_key_figures": []},
    {"title": "SpaceX Acquires Cursor $60B", "link": "https://x.com/2", "source": "B",
     "summary": "Acquisition", "_score": 85, "_magnitude_score": 9.2, "_key_figures": ["$60 billion"]},
]
viral, _ = agent.detect_viral_story(test_articles)
check(viral is not None and "SpaceX" in viral["title"], "auto-detect picks highest magnitude")
reset_flags()
viral2, _ = agent.detect_viral_story(test_articles, force_lead="chatgpt health")
check(viral2 is not None and "Health" in viral2["title"], "explicit force_lead overrides auto-detect")
check(len(agent.RUN_FLAGS["forced_overrides"]) == 1, "forced override recorded in review flags")
reset_flags()
viral3, _ = agent.detect_viral_story(test_articles, force_lead="chatgpt")
check(viral3 is not None and "Health" in viral3["title"], "single-keyword force_lead works")
reset_flags()

# ─── TEST 5: Fact checker — hermetic (no live network) ───────────────────────
banner("v10 TEST 5 — Fact checker (hermetic: real code, stubbed network)")
import urllib.request
from unittest import mock

class _FakeHTTPResp:
    def __init__(self, payload): self._payload = payload
    def read(self): return self._payload.encode("utf-8")
    def __enter__(self): return self
    def __exit__(self, *a): return False

orig_urlopen = urllib.request.urlopen
FAKE_SERPER_JSON = ""
def _fake_urlopen(req, timeout=10):
    if FAKE_SERPER_JSON == "__RAISE__":
        raise OSError("simulated network failure")
    return _FakeHTTPResp(FAKE_SERPER_JSON)
urllib.request.urlopen = _fake_urlopen
reset_flags()

def _serper_json(results):
    # v11: Serper API shape — {"organic": [{"link":..., "title":...}, ...]}
    return json.dumps({"organic": [{"link": u, "title": t} for u, t in results]})

# 5a: honest corroboration — self-source excluded, irrelevant results ignored.
#     Claim from "OpenAI Blog": reuters corroborates (2+ token overlap);
#     openai.com is the story's own outlet (excluded); recipe blog ignored.
with mock.patch.dict(os.environ, {"SERPER_API_KEY": "test-serper-key"}):
    FAKE_SERPER_JSON = _serper_json([
        ("https://www.reuters.com/tech/openai-model", "OpenAI launches new reasoning model today"),
        ("https://www.bloomberg.com/ai", "OpenAI launches new reasoning model today"),
        ("https://openai.com/blog/new-model", "OpenAI launches new reasoning model today"),
        ("https://recipes.example.com/x", "Best chocolate cake recipe for birthdays"),
    ])
    corr, contra, ok = agent._search_corroboration("OpenAI launches new reasoning model", "OpenAI Blog")
    check(ok is True, "successful search returns search_ok=True")
    check(len(corr) == 2, f"2 independent corroborating sources (self excluded, irrelevant ignored) — got {len(corr)}")
    check(contra == [], "no contradiction signals")
    check(agent.RUN_FLAGS["fact_check_degraded"] is False, "successful search is not flagged")
    v, _ = agent.fact_check_stories(
        mk_article("OpenAI launches new reasoning model", "https://x.com/v", source="OpenAI Blog"),
        {"business": [], "everyday": [], "middle_east": []})
    check(v["_fact_check"]["confidence"] == "MEDIUM", "2 corroborating -> MEDIUM")

    # 5b: contradiction signals -> CONTRADICTED
    FAKE_SERPER_JSON = _serper_json([
        ("https://www.reuters.com/x", "OpenAI model safety claims debunked by researchers"),
    ])
    corr, contra, ok = agent._search_corroboration("OpenAI model safety claims validated", "Some Blog")
    check(ok is True and len(contra) == 1, "contradiction signal detected")
    v, _ = agent.fact_check_stories(
        mk_article("OpenAI model safety claims validated", "https://x.com/v2"),
        {"business": [], "everyday": [], "middle_east": []})
    check(v["_fact_check"]["confidence"] == "CONTRADICTED", "contradiction -> CONTRADICTED")

    # 5c: search failure -> UNVERIFIED (never LOW-pass), run flagged
    FAKE_SERPER_JSON = "__RAISE__"
    reset_flags()
    v, _ = agent.fact_check_stories(
        mk_article("Some AI story", "https://x.com/v3"),
        {"business": [], "everyday": [], "middle_east": []})
    check(v["_fact_check"]["confidence"] == "UNVERIFIED", "search failure -> UNVERIFIED (not LOW)")
    check(agent.RUN_FLAGS["fact_check_degraded"] is True, "search failure flags the run")

# 5d (v11): SERPER_API_KEY unset -> search skipped, UNVERIFIED, never crashes
reset_flags()
_saved_serper = os.environ.pop("SERPER_API_KEY", None)
try:
    corr, contra, ok = agent._search_corroboration("OpenAI launches new model", "Some Blog")
    check(ok is False and corr == [] and contra == [], "no key -> zero sources, search_ok=False")
    check(agent.RUN_FLAGS["fact_check_degraded"] is True, "missing key flags the run (degraded)")
finally:
    if _saved_serper is not None:
        os.environ["SERPER_API_KEY"] = _saved_serper
urllib.request.urlopen = orig_urlopen
reset_flags()

# ─── TEST 6: QA — clean fixture passes ───────────────────────────────────────
banner("v10 TEST 6 — QA passes on a clean issue")
reset_flags()
viral, picks, tip = passing_fixture()
qa_passed, qa_checks = agent.run_qa_checks(viral, picks, tip, [])
msgs = [m for _, m in qa_checks]
check(qa_passed is True, "clean issue passes QA")
check(any("v10 Fact-check" in m for m in msgs), "QA includes v10 fact-check check")
check(any("v10 Analysis" in m for m in msgs), "QA includes v10 analysis check")
check(any("v10 Render" in m for m in msgs), "QA includes v10 render check")
check(any("v10 Relevance" in m for m in msgs), "QA includes v10 relevance check")
reset_flags()

# ─── TEST 7 (v11): QA cull — fact-check failures removed before render ────────
banner("v11 TEST 7 — QA cull replaces per-story fact-check FAILs")
check(agent.FACT_CHECK_MIN_CONFIDENCE == "MEDIUM", "FACT_CHECK_MIN_CONFIDENCE default is MEDIUM (reject unverifiable)")
for conf in ("UNVERIFIED", "CONTRADICTED", "LOW"):
    reset_flags()
    viral, picks, tip = passing_fixture(confidence=conf)  # bad-confidence viral lead
    viral2, picks2, report = agent.cull_unverifiable_stories(viral, picks)
    check(len(report["exclusions"]) == 1, f"{conf} viral lead culled (1 exclusion)")
    check(report["exclusions"][0]["confidence"] == conf, f"exclusion records confidence={conf}")
    check(all(set(e.keys()) >= {"title", "section", "confidence", "reason", "evidence"}
              for e in report["exclusions"]), "exclusion records title/section/confidence/reason/evidence")
    qa_passed, qa_checks = agent.run_qa_checks(viral2, picks2, tip, [], cull_report=report)
    fails = [m for s, m in qa_checks if s == "FAIL"]
    check(not any("Fact-check" in m for m in fails),
          f"no fact-check FAIL after cull ({conf}) — no double counting")
    check(any("v10 QA exclusions (1 story/stories removed before render" in m
              for _, m in qa_checks), "exclusions section present in QA report")
# LOW is kept when the bar is LOW
orig_min = agent.FACT_CHECK_MIN_CONFIDENCE
agent.FACT_CHECK_MIN_CONFIDENCE = "LOW"
reset_flags()
viral, picks, tip = passing_fixture(confidence="LOW")
_, _, report = agent.cull_unverifiable_stories(viral, picks)
agent.FACT_CHECK_MIN_CONFIDENCE = orig_min
check(len(report["exclusions"]) == 0, "FACT_CHECK_MIN_CONFIDENCE=LOW keeps LOW-confidence stories")
reset_flags()
# Legacy path (no cull_report): old per-story FAIL semantics preserved
viral, picks, tip = passing_fixture(confidence="CONTRADICTED")
qa_passed, qa_checks = agent.run_qa_checks(viral, picks, tip, [])
check(qa_passed is False and any("Fact-check: CONTRADICTED" in m for _, m in qa_checks),
      "legacy QA (no cull_report) still FAILs contradicted stories")
reset_flags()

# ─── TEST 8: QA — fail-closed run flags block publish ────────────────────────
banner("v10 TEST 8 — QA fails on degraded run flags")
cases = [("relevance_degraded", True), ("render_hollow", True)]
for flag, val in cases:
    reset_flags()
    agent.RUN_FLAGS[flag] = val
    viral, picks, tip = passing_fixture()
    qa_passed, _ = agent.run_qa_checks(viral, picks, tip, [])
    check(qa_passed is False, f"{flag}=True -> QA FAIL")
reset_flags()
agent.RUN_FLAGS["analysis_failures"] = 2
viral, picks, tip = passing_fixture()
qa_passed, _ = agent.run_qa_checks(viral, picks, tip, [])
check(qa_passed is False, "analysis_failures=2 -> QA FAIL")
reset_flags()

# ─── TEST 9: analyze_article — failure marked, never silent {} ───────────────
banner("v10 TEST 9 — Analysis fail-closed (no silent {})")
reset_flags()
RAISE_ON = "tight, scannable newsletter cards"
data = agent.analyze_article(mk_article("T", "https://x.com/t"), "business")
RAISE_ON = None
check(data.get("_analysis_failed") is True, "LLM failure marks _analysis_failed=True")
check(agent.RUN_FLAGS["analysis_failures"] == 1, "analysis failure increments RUN_FLAGS")
check(data != {}, "never returns a silent empty dict")
reset_flags()

# ─── TEST 10: HTML escaping in renderers ─────────────────────────────────────
banner("v10 TEST 10 — HTML escaping (prompt-injection hardening)")
evil = mk_article('<script>alert("x")</script> Evil Title', "https://x.com/evil")
evil["source"] = 'Evil <b>Source</b>'
evil_data = {"headline": 'Evil <b>headline</b>', "tldr": 'T <img src=x onerror=y>',
             "what_happened": "W", "why_it_matters": "M", "business_impact": "B",
             "leader_action": "A", "link_url": "https://x.com/evil"}
html_out = agent.render_viral_block(evil, evil_data)
check("<script>" not in html_out, "no raw <script> in rendered card")
check("<b>headline</b>" not in html_out, "LLM headline HTML is escaped")
check("<img" not in html_out, "LLM tldr <img> is escaped")
check("&lt;b&gt;Source&lt;/b&gt;" in html_out, "RSS source name is escaped")
# Fallback path: no headline in analysis -> RSS title is rendered (escaped)
no_headline = {k: v for k, v in evil_data.items() if k != "headline"}
html_out2 = agent.render_viral_block(evil, no_headline)
check("<script>" not in html_out2, "fallback RSS title <script> is escaped")
check("&lt;script&gt;" in html_out2, "escaped title entity present in fallback")

# ─── TEST 11: Tip URL validation ─────────────────────────────────────────────
banner("v10 TEST 11 — Tip URL allow-list validation")
check(agent._validate_tip_url("https://openai.com/blog").startswith("https://openai.com"),
      "https URL kept")
check(agent._validate_tip_url("https://blog.google/products/gemini/").startswith("https://blog.google"),
      "blog.google URL kept")
check(agent._validate_tip_url("https://mobile.androidauthority.com/google-gemini-overlay-shopping-context-suggestions-3739210/").startswith("https://mobile.androidauthority.com"),
      "androidauthority.com URL kept (#030 audit: specific Gemini shopping report)")
check(agent._validate_tip_url("javascript:alert(1)").startswith("https://hjt-bit.github.io"),
      "javascript: URL falls back to safe default")
check(agent._validate_tip_url("not a url").startswith("https://hjt-bit.github.io"),
      "garbage URL falls back to safe default")
check(agent._validate_tip_url("").startswith("https://hjt-bit.github.io"),
      "empty URL falls back to safe default")
evil_tip = {"title": "T", "one_liner": "x", "how_to": "x", "link_url": "javascript:alert(1)"}
tip_html = agent.render_tip_block(evil_tip)
check("javascript:" not in tip_html, "evil tip URL never rendered")

# ─── v12.10: Hasan's Take removed ─────────────────────────────────────────────
# NOTE (Phase 1 / P1-11a, design C — Hasan Nov 28): the Take is BACK, thesis-first,
# so the two checks below are superseded by his decision. The agent still never
# writes the take: render_take_block only formats the placeholder / his words.
banner("v12.10 — Hasan's Take removed from the newsletter")
check(not hasattr(agent, "get_hasan_take"), "get_hasan_take() is gone")
check(hasattr(agent, "render_take_block"), "P1-11a design C restores render_take_block()")
check(not hasattr(agent, "TAKE_MODE"), "TAKE_MODE constant is gone")
check("{take_block}" in agent.HTML_TEMPLATE, "P1-11a web template has the take slot")
check("01b //" not in agent.build_email_html("020", "September 28, 2026"),
      "email build has no take section")
check("Hasan Jad's Take" not in agent.build_email_html("020", "September 28, 2026"),
      "email build has no take copy")
# take suggestions still exist — they now feed the LinkedIn post he writes himself
check(callable(agent.generate_take_suggestions), "generate_take_suggestions() still exists")

# NOTE (Phase 1 / P1-11a, design C): the masthead byline is gone; the author
# line now lives in the take byline ("Hasan Jad's take · AI, decoded for MENA leaders").
check("AI, decoded for MENA leaders" in
      agent.render_take_block("First sentence. Rest.",
                             '<img src="https://x.com/p.jpg" alt="Hasan Jad">'),
      "P1-11a the take byline carries the author line")

# ─── TEST 13: Social derivatives schema ─────────────────────────────────────
banner("v10 TEST 13 — Social derivatives (structured JSON outlines)")
deriv = agent.generate_social_derivatives("SIGNAL #001 — brief text")
check(isinstance(deriv, dict), "returns a dict")
check("linkedin_post" in deriv and "ig_carousel_outline" in deriv and "reel_script_outline" in deriv,
      "has all three derivative keys")
check(isinstance(deriv["linkedin_post"], dict), "linkedin_post is an outline object")

# ─── TEST 14: build_index.py (Phase 1 / P1-0: hermetic) ─────────────────────
# The old TEST 14 ran build_index.py against the real repo: it created
# newsletters/newsletter_2026_09_14.html and rewrote index.html in place,
# so every suite run left `git status` dirty. The hermetic version copies
# the archive into a temp dir, builds there, and leaves the repo untouched.
banner("v10 TEST 14 — build_index.py (hermetic)")
import shutil
import subprocess
import tempfile
_repo_root = os.path.dirname(os.path.abspath(__file__))
with tempfile.TemporaryDirectory() as _td14:
    shutil.copytree(os.path.join(_repo_root, "newsletters"),
                    os.path.join(_td14, "newsletters"))
    shutil.copy(os.path.join(_repo_root, "build_index.py"),
                os.path.join(_td14, "build_index.py"))
    r = subprocess.run([sys.executable, "build_index.py"],
                       capture_output=True, text=True, cwd=_td14)
    _idx14 = os.path.join(_td14, "index.html")
    _idx14_text = open(_idx14, encoding="utf-8").read() if os.path.exists(_idx14) else ""
    check(r.returncode == 0 and "newsletter_2026_09_28.html" in _idx14_text,
          f"build_index.py builds archive index in a temp dir ({r.stderr.strip()[:80]})")
    check(not os.path.exists(os.path.join(_repo_root, "newsletters",
                                          "newsletter_2026_09_14.html")),
          "hermetic TEST 14 leaves no fixture file in the real newsletters/")

# ─── TEST 15: Take suggestions — schema, markdown, fail-soft ─────────────────
banner("v10 TEST 15 — Take suggestions (schema, markdown, fail-soft)")
reset_flags()
viral_pair = (mk_article("Viral story", "https://x.com/v"),
              {"headline": "Viral Headline", "tldr": "Viral summary",
               "business_impact": "Viral impact"})
biz_pairs = [(mk_article("Biz story", "https://x.com/b"),
              {"headline": "Biz Headline", "tldr": "Biz summary",
               "business_impact": "Biz impact"})]
me_items = [(mk_article("ME story", "https://x.com/m", source="Arab News"),
             {"headline": "ME Headline", "tldr": "ME summary"})]

# 15a: schema — story + exactly 2 complete angles per entry
sugg = agent.generate_take_suggestions(viral_pair, biz_pairs, me_items)
check(isinstance(sugg, dict) and "suggestions" in sugg, "returns a dict with 'suggestions'")
entry = sugg["suggestions"][0]
check(entry.get("story") == "Test Viral Story", "entry carries a story headline")
check(len(entry["angles"]) == 2, "exactly 2 angles per entry")
check(all(set(a.keys()) >= {"angle", "why_it_matters_regionally", "provocation"}
          for a in entry["angles"]),
      "every angle has angle + regional relevance + provocation")
check(agent.RUN_FLAGS["take_suggestions_failed"] is False, "clean run is not flagged")

# 15b: markdown rendering — draft header, angles, provocations
agent._write_take_suggestions_md(sugg, "/tmp/take_suggestions_test.md", "020", "September 20, 2026")
md = open("/tmp/take_suggestions_test.md", encoding="utf-8").read()
check("DRAFT" in md and "Never publish verbatim" in md,
      "markdown header marks output as non-publishable drafts")
check("## 1." in md and "Test Viral Story" in md, "markdown renders story entries")
check("Provocation" in md and "Why it matters regionally" in md,
      "markdown renders angles + provocations")

# 15c: fail-soft — LLM failure sets flag, returns None, placeholder md written
reset_flags()
RAISE_ON = "TAKE SUGGESTIONS"
sugg_fail = agent.generate_take_suggestions(viral_pair, biz_pairs, me_items)
RAISE_ON = None
check(sugg_fail is None, "LLM failure returns None (does not raise)")
check(agent.RUN_FLAGS["take_suggestions_failed"] is True, "LLM failure sets the run flag")
agent._write_take_suggestions_md(sugg_fail, "/tmp/take_suggestions_fail.md", "020", "September 20, 2026")
md_fail = open("/tmp/take_suggestions_fail.md", encoding="utf-8").read()
check("failed" in md_fail.lower(), "placeholder md notes generation failed")
reset_flags()

# ─── TEST 16 (v11): Serper request shape + graceful degradation ───────────────
banner("v11 TEST 16 — Serper API request shape (hermetic)")
import urllib.request as _urlreq
captured = {}
class _SerperResp:
    def read(self): return json.dumps({"organic": []}).encode("utf-8")
    def __enter__(self): return self
    def __exit__(self, *a): return False
def _capture_urlopen(req, timeout=10):
    captured["url"] = req.full_url
    captured["method"] = req.get_method()
    captured["headers"] = dict(req.header_items())
    captured["data"] = req.data
    return _SerperResp()
with mock.patch.dict(os.environ, {"SERPER_API_KEY": "test-serper-key"}):
    _urlreq.urlopen = _capture_urlopen
    try:
        corr, contra, ok = agent._search_corroboration("Anthropic releases new model", "Some Blog")
    finally:
        _urlreq.urlopen = orig_urlopen
check(captured.get("url") == "https://google.serper.dev/search", "Serper endpoint used")
check(captured.get("method") == "POST", "Serper called with POST")
_hdrs = {k.lower(): v for k, v in captured.get("headers", {}).items()}
check("x-api-key" in _hdrs, "X-API-KEY header sent")
check("test-serper-key" not in json.dumps(captured.get("data", b"").decode("utf-8", errors="ignore")),
      "API key never appears in request body/logs")
_body = json.loads(captured["data"].decode("utf-8"))
check("q" in _body and "Anthropic releases new model" in _body["q"], "claim sent as query")
check(ok is True and corr == [], "empty organic results -> ok with zero sources")

# ─── TEST 17 (v11): markdown tip URLs stripped before validation ──────────────
banner("v11 TEST 17 — Markdown link tip URLs")
check(agent._strip_markdown_link("[NotebookLM](https://notebooklm.google.com/x)") == "https://notebooklm.google.com/x",
      "markdown link -> raw URL extracted")
check(agent._strip_markdown_link("https://openai.com/blog") == "https://openai.com/blog",
      "plain URL unchanged")
check(agent._validate_tip_url("[My Tool](https://github.com/org/tool)").startswith("https://github.com"),
      "markdown-wrapped allow-listed URL passes validation")
check(agent._validate_tip_url("[Evil](javascript:alert(1))").startswith("https://hjt-bit.github.io"),
      "markdown-wrapped evil URL still falls back")

# ─── TEST 18 (v11): Beehiiv draft — draft-only payload, graceful skip ─────────
banner("v11 TEST 18 — Beehiiv draft creation (hermetic, draft-only)")
beehiiv_calls = []
class _BeehiivResp:
    status = 200
    def read(self): return json.dumps({"data": {"id": "post_123", "status": "draft"}}).encode("utf-8")
    def __enter__(self): return self
    def __exit__(self, *a): return False
def _beehiiv_urlopen(req, timeout=10):
    beehiiv_calls.append(req)
    return _BeehiivResp()
# 18a: skipped gracefully when secrets absent
_saved = (os.environ.pop("BEEHIIV_API_KEY", None), os.environ.pop("BEEHIIV_PUBLICATION_ID", None))
try:
    check(agent.create_beehiiv_draft_post("T", "<p>x</p>") is None, "absent secrets -> None, no crash")
finally:
    if _saved[0] is not None: os.environ["BEEHIIV_API_KEY"] = _saved[0]
    if _saved[1] is not None: os.environ["BEEHIIV_PUBLICATION_ID"] = _saved[1]
# 18b: draft-only payload when secrets present
with mock.patch.dict(os.environ, {"BEEHIIV_API_KEY": "test-beehiiv-key", "BEEHIIV_PUBLICATION_ID": "pub_test123"}):
    _urlreq.urlopen = _beehiiv_urlopen
    try:
        post_id = agent.create_beehiiv_draft_post("SIGNAL #020 — Test", "<p>body</p>", subtitle="sub")
    finally:
        _urlreq.urlopen = orig_urlopen
check(post_id == "post_123", "returns created post id")
check(len(beehiiv_calls) == 1, "exactly one HTTP call made")
_req = beehiiv_calls[0]
check(_req.full_url == "https://api.beehiiv.com/v2/publications/pub_test123/posts", "Beehiiv v2 create-post endpoint")
check(_req.get_method() == "POST", "draft created with POST")
_payload = json.loads(_req.data.decode("utf-8"))
check(_payload.get("status") == "draft", "status is draft")
check(_payload.get("status") != "confirmed", "status is never confirmed")
check("scheduled_at" not in _payload, "no scheduled_at (never auto-scheduled)")
check(_payload.get("title") == "SIGNAL #020 — Test", "title passed through")
check("Authorization" in dict(_req.header_items()) or "Authorization" in _req.headers, "Bearer auth header sent")
# 18c: HTTP failure degrades gracefully, never raises
def _fail_urlopen(req, timeout=10):
    raise urllib.request.HTTPError(req.full_url, 403, "Forbidden", {}, None)
with mock.patch.dict(os.environ, {"BEEHIIV_API_KEY": "k", "BEEHIIV_PUBLICATION_ID": "pub_x"}):
    _urlreq.urlopen = _fail_urlopen
    try:
        check(agent.create_beehiiv_draft_post("T", "<p>x</p>") is None, "HTTP 403 -> None, no crash")
    finally:
        _urlreq.urlopen = orig_urlopen

# ─── TEST 19 (v11): YouTube transcript — version-agnostic, never crashes ─────
banner("v11 TEST 19 — YouTube transcript fetch (hermetic)")
class _Snippet:
    def __init__(self, text): self.text = text
# 1.x style: instance.fetch()
fake_yt1 = types.ModuleType("youtube_transcript_api")
class _API1x:
    def fetch(self, video_id, languages=None):
        return [_Snippet("hello"), _Snippet("world")]
fake_yt1.YouTubeTranscriptApi = _API1x
sys.modules["youtube_transcript_api"] = fake_yt1
try:
    check(agent._fetch_youtube_transcript("abc123") == "hello world", "1.x fetch() API works")
finally:
    del sys.modules["youtube_transcript_api"]
# 0.x style: static get_transcript()
fake_yt0 = types.ModuleType("youtube_transcript_api")
class _API0x:
    @staticmethod
    def get_transcript(video_id, languages=None):
        return [{"text": "legacy"}, {"text": "transcript"}]
fake_yt0.YouTubeTranscriptApi = _API0x
sys.modules["youtube_transcript_api"] = fake_yt0
try:
    check(agent._fetch_youtube_transcript("abc123") == "legacy transcript", "0.x get_transcript() API works")
finally:
    del sys.modules["youtube_transcript_api"]
# failure -> "" with warning, never raises
fake_yt_fail = types.ModuleType("youtube_transcript_api")
class _APIFail:
    def fetch(self, video_id, languages=None):
        raise RuntimeError("no transcript")
fake_yt_fail.YouTubeTranscriptApi = _APIFail
sys.modules["youtube_transcript_api"] = fake_yt_fail
try:
    check(agent._fetch_youtube_transcript("abc123") == "", "fetch failure -> empty string, no crash")
finally:
    del sys.modules["youtube_transcript_api"]
# unknown API shape -> "" , never raises
fake_yt_weird = types.ModuleType("youtube_transcript_api")
class _APIWeird:
    pass
fake_yt_weird.YouTubeTranscriptApi = _APIWeird
sys.modules["youtube_transcript_api"] = fake_yt_weird
try:
    check(agent._fetch_youtube_transcript("abc123") == "", "unknown API shape -> empty string, no crash")
finally:
    del sys.modules["youtube_transcript_api"]

# ─── TEST 20 (v11): headshot wiring — empty URL hides photo, no broken img ────
banner("v11 TEST 20 — Author headshot wiring")
_saved_photo = agent.AUTHOR_PHOTO_URL
try:
    agent.AUTHOR_PHOTO_URL = ""
    ctx = agent._author_context()
    check(ctx["author_photo_html"] == "", "empty URL -> no photo HTML")
    check("<img" not in ctx["author_photo_html"], "no broken <img> when unset")
    agent.AUTHOR_PHOTO_URL = "https://example.com/headshot.jpg"
    ctx2 = agent._author_context()
    check('src="https://example.com/headshot.jpg"' in ctx2["author_photo_html"], "set URL -> img rendered")
finally:
    agent.AUTHOR_PHOTO_URL = _saved_photo


# ─── TEST 21 (v11): QA cull — verify first, build only from survivors ─────────
banner("v11 TEST 21 — QA cull: verify first, build only from survivors")

def fc_article(title, link, confidence, mag=7.0, source="TestSource"):
    a = mk_article(title, link, source=source)
    a["_magnitude_score"] = mag
    a["_fact_check"] = {
        "confidence": confidence, "claim_searched": "x",
        "corroborating_sources": ["ok story (reuters)"] if confidence in ("HIGH", "MEDIUM") else [],
        "contradicting_sources": ["story debunked by experts (reuters)"]
        if confidence == "CONTRADICTED" else [],
    }
    return a

def cull_fixture():
    viral = fc_article("Viral AI breakthrough verified", "https://reuters.com/viral-ai", "HIGH", mag=9.0)
    biz = [
        fc_article("Solid enterprise AI deal", "https://bloomberg.com/ai-deal", "MEDIUM", mag=8.0),
        fc_article("Fake Chinese nuclear AI story", "https://techcrunch.com/fake-nuke", "CONTRADICTED", mag=7.0),
        fc_article("Unverifiable rumor mill story", "https://ft.com/rumor", "LOW", mag=6.0),
    ]
    eve = [fc_article("Consumer AI gadget launch", "https://theverge.com/gadget", "MEDIUM", mag=7.2)]
    me = [fc_article("Gulf AI datacenter opens", "https://arabnews.com/datacenter", "UNVERIFIED",
                     mag=7.4, source="Arab News")]
    picks = {"business": biz, "everyday": eve, "middle_east": me}
    tip = {"title": "Fresh test tip", "tool_name": "X", "url": "https://example.com",
           "one_liner": "x", "how_to": "x", "why_now": "x"}
    return viral, picks, tip

# 21a: cull removes failing stories pre-render; exclusions fully recorded
reset_flags()
viral, picks, tip = cull_fixture()
viral2, picks2, report = agent.cull_unverifiable_stories(viral, picks)
ex = report["exclusions"]
check(len(ex) == 3, f"3 failing stories culled (got {len(ex)})")
check({e["confidence"] for e in ex} == {"CONTRADICTED", "LOW", "UNVERIFIED"},
      "all failing confidences culled")
check(all(set(e.keys()) >= {"title", "section", "confidence", "reason", "evidence"} for e in ex),
      "every exclusion records title/section/confidence/reason/evidence")
check(any(e["section"] == "business" and "contradicted" in e["reason"] for e in ex),
      "contradiction reason recorded")
check(any("debunked" in e["evidence"] for e in ex if e["confidence"] == "CONTRADICTED"),
      "contradicting evidence attached to exclusion")
check([a["title"] for a in picks2["business"]] == ["Solid enterprise AI deal"],
      "business section keeps only the survivor")
check(len(picks2["middle_east"]) == 0, "UNVERIFIED regional story culled (section left short)")
check(viral2["title"] == "Viral AI breakthrough verified", "verified viral lead untouched")
check(report["total_before"] == 6, "total_before counts viral + all sections")
check(report["lead_swapped"] is None, "no lead swap when lead survives")

# 21b: downstream render contains no culled titles
data = {"headline": "H", "tldr": "T", "what_happened": "W", "why_it_matters": "M",
        "business_impact": "B", "leader_action": "A", "link_url": "https://bloomberg.com/ai-deal"}
rendered = "".join(agent.render_business_card(a, data) for a in picks2["business"])
check("Fake Chinese nuclear AI story" not in rendered and "Unverifiable rumor" not in rendered,
      "culled titles absent from rendered business cards")
check("H" in rendered, "survivor's analysis rendered as a card")

# 21c: section counts WARN (not FAIL) after cull shrinkage
qa_passed, qa_checks = agent.run_qa_checks(viral2, picks2, tip, [], cull_report=report)
fails = [m for s, m in qa_checks if s == "FAIL"]
check(not fails, f"no FAILs on a cull-shrunk issue (got {fails})")
check(qa_passed is True, "cull-shrunk issue passes QA")
warns = [m for s, m in qa_checks if s == "WARN"]
check(any("Strategic Briefing has 1 stor(ies) after QA exclusions (was 3)" in m for m in warns),
      "section-count downgraded to WARN with (was N)")
check(any("From the Region is empty after QA exclusions (was 1)" in m for m in warns),
      "emptied-by-cull region section WARNs instead of FAILing")

# 21d: tally line + no double counting
msgs = [m for _, m in qa_checks]
check(any("v10 Fact-check: 6 stories checked, 3 excluded, 3 verified at MEDIUM+" in m for m in msgs),
      "fact-check tally line: checked/excluded/verified")
check(not any("Fake Chinese nuclear" in m or "Unverifiable rumor" in m or "Gulf AI datacenter" in m
              for s, m in qa_checks if s == "FAIL"),
      "culled story never appears as a FAIL (no double counting)")

# 21e: viral lead culled -> highest-magnitude survivor promoted
reset_flags()
v_bad = fc_article("Hallucinated viral scoop", "https://reuters.com/bad-scoop", "CONTRADICTED", mag=9.9)
p_bad = {"business": [fc_article("Enterprise AI deal", "https://bloomberg.com/deal", "MEDIUM", mag=8.2),
                      fc_article("AI chip funding", "https://techcrunch.com/chips", "MEDIUM", mag=7.1)],
         "everyday": [], "middle_east": []}
v_new, p_new, rep = agent.cull_unverifiable_stories(v_bad, p_bad)
check(v_new is not None and v_new["title"] == "Enterprise AI deal",
      "culled lead replaced by highest-magnitude survivor")
check(all(a["title"] != "Enterprise AI deal" for a in p_new["business"]),
      "promoted story removed from its section")
check(rep["lead_swapped"] == {"from": "Hallucinated viral scoop", "to": "Enterprise AI deal"},
      "lead swap recorded in cull report")
qa2_passed, qa2_checks = agent.run_qa_checks(v_new, p_new, tip, [], cull_report=rep)
check(any("Viral lead swapped after cull" in m for _, m in qa2_checks),
      "lead swap noted in QA report")

# 21f: failsafe trips past one-third (strictly greater)
reset_flags()
doms = ["reuters.com", "bloomberg.com", "techcrunch.com", "ft.com", "theverge.com",
        "wired.com", "venturebeat.com", "arstechnica.com", "theguardian.com"]
arts = [fc_article(f"Story {i}", f"https://{doms[i]}/s{i}",
                   "CONTRADICTED" if i < 4 else "MEDIUM", mag=7.0) for i in range(9)]
v_ok = fc_article("Good lead", "https://reuters.com/good-lead", "HIGH", mag=9.0)
p_fs = {"business": arts[:3], "everyday": arts[3:6], "middle_east": arts[6:9]}
_, _, rep_fs = agent.cull_unverifiable_stories(v_ok, p_fs)
check(agent.cull_failsafe_tripped(rep_fs) is True, "4 of 10 excluded (>1/3) trips failsafe")
arts2 = [fc_article(f"Story {i}", f"https://{doms[i]}/t{i}",
                    "CONTRADICTED" if i < 3 else "MEDIUM", mag=7.0) for i in range(9)]
p_ok = {"business": arts2[:3], "everyday": arts2[3:6], "middle_east": arts2[6:9]}
_, _, rep_ok = agent.cull_unverifiable_stories(v_ok, p_ok)
check(agent.cull_failsafe_tripped(rep_ok) is False, "3 of 10 excluded (=1/3) does not trip failsafe")
check(agent.cull_failsafe_tripped({"exclusions": [], "total_before": 0}) is False,
      "empty issue does not trip failsafe")

# 21g: failsafe bundle written, QA FAILs with clear message
import tempfile
cwd = os.getcwd()
tmpd = tempfile.mkdtemp()
try:
    os.chdir(tmpd)
    agent.write_cull_failsafe_bundle(rep_fs, "September 20, 2026")
    # write_cull_failsafe_bundle chdirs into review/ itself
    check(os.path.exists("qa_report.md"), "failsafe writes review/qa_report.md")
    qr = open("qa_report.md", encoding="utf-8").read()
    check("excessive exclusions" in qr and "FAIL" in qr,
          "failsafe QA report FAILs with clear message")
    check("EXCLUDED [CONTRADICTED]" in qr, "exclusion details in failsafe bundle")
    check(os.path.exists("REVIEW_SUMMARY.md"), "failsafe writes review/REVIEW_SUMMARY.md")
finally:
    os.chdir(cwd)

# 21h: stories with no _fact_check metadata are kept (fact-checker disabled path)
reset_flags()
plain = mk_article("Unfactchecked story", "https://reuters.com/plain")
v3, p3, rep3 = agent.cull_unverifiable_stories(
    fc_article("Lead", "https://reuters.com/lead2", "HIGH", mag=9.0),
    {"business": [plain], "everyday": [], "middle_east": []})
check(len(rep3["exclusions"]) == 0 and len(p3["business"]) == 1,
      "story without _fact_check metadata is kept")


# ─── v12.1 TESTS — code-enforced editorial QA (checks 18/19/20/21) ──────────

# 22a: banned phrases detected in the why_you_care opener (v12.4 field)
reset_flags()
art_bp = mk_article("TestCo raises funding", "https://reuters.com/bp1")
data_bp = {"why_you_care": "This could reshape the landscape for startups",
           "leader_action": "Pilot TestCo in one team this quarter",
           "headline": "TestCo raises funding", "what_happened": "TestCo raised $10M"}
_, checks_bp = agent.run_qa_checks(art_bp, {"business": [art_bp], "everyday": [], "middle_east": []},
                                   None, None, analysis_pairs=[(art_bp, data_bp)])
check(any(s == "FAIL" and "banned phrase" in m for s, m in checks_bp),
      "check 18 FAILs on banned phrase in the opener")

# 22b: clean copy passes check 18
reset_flags()
data_clean = {"why_you_care": "Cuts onboarding time by 30 percent",
              "leader_action": "Pilot TestCo in one team this quarter",
              "headline": "TestCo raises funding", "what_happened": "TestCo raised $10M"}
_, checks_clean = agent.run_qa_checks(art_bp, {"business": [art_bp], "everyday": [], "middle_east": []},
                                      None, None, analysis_pairs=[(art_bp, data_clean)])
check(any(s == "PASS" and "no banned" in m for s, m in checks_clean),
      "check 18 PASSes on clean copy")

# 22c: banned leader-action opener detected
reset_flags()
data_opener = {"why_it_matters": "Cuts onboarding time",
               "business_impact": "Revenue impact",
               "leader_action": "Consider piloting TestCo soon",
               "headline": "TestCo raises", "tldr": "Raised money", "what_happened": "Raised $10M"}
_, checks_op = agent.run_qa_checks(art_bp, {"business": [art_bp], "everyday": [], "middle_east": []},
                                   None, None, analysis_pairs=[(art_bp, data_opener)])
check(any(s == "FAIL" and "banned opener" in m for s, m in checks_op),
      "check 19 FAILs on banned leader-action opener")

# 22d: decisive opener passes check 19
reset_flags()
_, checks_op2 = agent.run_qa_checks(art_bp, {"business": [art_bp], "everyday": [], "middle_east": []},
                                    None, None, analysis_pairs=[(art_bp, data_clean)])
check(any(s == "PASS" and "openers decisive" in m for s, m in checks_op2),
      "check 19 PASSes on decisive opener")

# 22e: status upgrade detected (source "in talks", analysis claims "announced") → FAIL
reset_flags()
art_status = mk_article("TestCo in talks to acquire StartupX", "https://reuters.com/st1",
                        summary="TestCo is reportedly in talks to acquire StartupX, sources say.")
data_status = {"why_it_matters": "Consolidation signal",
               "business_impact": "Competitive pressure",
               "leader_action": "Map exposure to StartupX",
               "headline": "TestCo launches acquisition of StartupX",
               "tldr": "TestCo acquired StartupX", "what_happened": "TestCo announced it has closed the deal"}
_, checks_st = agent.run_qa_checks(art_status, {"business": [art_status], "everyday": [], "middle_east": []},
                                   None, None, analysis_pairs=[(art_status, data_status)])
check(any(s == "FAIL" and "Status precision" in m for s, m in checks_st),
      "check 20 FAILs on status upgrade (in talks -> announced)")

# 22f: matching status passes check 20
reset_flags()
data_status_ok = {"why_it_matters": "Consolidation signal",
                  "business_impact": "Competitive pressure",
                  "leader_action": "Map exposure to StartupX",
                  "headline": "TestCo in talks to acquire StartupX",
                  "tldr": "TestCo reportedly considering StartupX deal",
                  "what_happened": "TestCo is in talks to acquire StartupX per sources"}
_, checks_st2 = agent.run_qa_checks(art_status, {"business": [art_status], "everyday": [], "middle_east": []},
                                    None, None, analysis_pairs=[(art_status, data_status_ok)])
check(any(s == "PASS" and "no status upgrades" in m for s, m in checks_st2),
      "check 20 PASSes when analysis matches source status")

# 22i: module constants contain all approved banned phrases/openers
check(len(agent.BANNED_OPENER_PHRASES) == 16,
      "16 banned opener phrases in module constant")
check(len(agent.BANNED_LEADER_ACTION_OPENERS) == 7,
      "7 banned openers in module constant")
check("could reshape the landscape" in agent.BANNED_OPENER_PHRASES and
      "competitive positioning" in agent.BANNED_OPENER_PHRASES,
      "banned opener constant has expected entries")
check("keep an eye on" in agent.BANNED_LEADER_ACTION_OPENERS,
      "banned opener constant has expected entry")


# ─── v12.1 TESTS — Monday-of-publication issue date + take sentence rule ───

# 23a: _parse_explicit_date accepts a valid Monday
reset_flags()
agent._ISSUE_DATE = None
check(agent._parse_explicit_date("2026-09-28") == date(2026, 9, 28),
      "_parse_explicit_date accepts a valid Monday")

# 23b: _parse_explicit_date rejects malformed dates with a clear error
for bad in ["2026/09/22", "22-09-2026", "not-a-date", "", "2026-13-01", "2026-09-2"]:
    try:
        agent._parse_explicit_date(bad)
        check(False, f"_parse_explicit_date rejects malformed {bad!r}")
    except ValueError as e:
        check("YYYY-MM-DD" in str(e), f"_parse_explicit_date rejects malformed {bad!r}")

# 23c: _parse_explicit_date rejects valid non-Monday dates
for non_mon, day in [("2026-09-29", "Tuesday"), ("2026-09-27", "Sunday"),
                     ("2026-09-26", "Saturday"), ("2026-09-22", "Tuesday")]:
    try:
        agent._parse_explicit_date(non_mon)
        check(False, f"_parse_explicit_date rejects non-Monday {non_mon}")
    except ValueError as e:
        check("Monday" in str(e) and day in str(e),
              f"_parse_explicit_date rejects non-Monday {non_mon} ({day})")

# 23d: explicit PUBLICATION_DATE is preferred, pins reruns, drives formats
reset_flags()
saved_pub = os.environ.pop("PUBLICATION_DATE", None)
try:
    os.environ["PUBLICATION_DATE"] = "2026-09-28"
    agent._ISSUE_DATE = None
    check(agent._issue_date() == date(2026, 9, 28) and agent._issue_date().weekday() == 0,
          "explicit PUBLICATION_DATE Monday becomes the issue date")
    check(agent._issue_date_str() == "2026_09_28",
          "_issue_date_str() is YYYY_MM_DD")
    check(agent._issue_date_display() == "September 28, 2026",
          "_issue_date_display() is 'Month DD, YYYY'")
    # delayed reruns on different run dates keep the same pinned issue date
    for run_day in [datetime(2026, 9, 27), datetime(2026, 10, 4), datetime(2026, 10, 11)]:
        agent._ISSUE_DATE = None
        check(agent._issue_date(now=run_day) == date(2026, 9, 28),
              f"delayed rerun on {run_day.date()} keeps pinned issue date")
    # invalid explicit date fails fast with a clear error
    os.environ["PUBLICATION_DATE"] = "2026-09-29"  # a Tuesday
    agent._ISSUE_DATE = None
    try:
        agent._issue_date()
        check(False, "invalid PUBLICATION_DATE raises on _issue_date()")
    except ValueError as e:
        check("Monday" in str(e), "invalid PUBLICATION_DATE raises clear Monday error")
finally:
    if saved_pub is not None:
        os.environ["PUBLICATION_DATE"] = saved_pub
    else:
        os.environ.pop("PUBLICATION_DATE", None)
    agent._ISSUE_DATE = None

# 23e: without PUBLICATION_DATE, run-day resolution (Sun -> upcoming Mon,
# Mon -> same Mon, Tue-Sat -> most recent Mon). 2026-09-28 is a Monday.
saved_pub = os.environ.pop("PUBLICATION_DATE", None)
try:
    for label, run_dt, expected in [
        ("Sunday", datetime(2026, 9, 27), date(2026, 9, 28)),
        ("Monday", datetime(2026, 9, 28), date(2026, 9, 28)),
        ("Tuesday", datetime(2026, 9, 29), date(2026, 9, 28)),
        ("Wednesday", datetime(2026, 9, 30), date(2026, 9, 28)),
        ("Thursday", datetime(2026, 10, 1), date(2026, 9, 28)),
        ("Friday", datetime(2026, 10, 2), date(2026, 9, 28)),
        ("Saturday", datetime(2026, 10, 3), date(2026, 10, 5)),
    ]:
        agent._ISSUE_DATE = None
        got = agent._issue_date(now=run_dt)
        check(got == expected and got.weekday() == 0,
              f"{label} run resolves to Monday {expected}")
finally:
    if saved_pub is not None:
        os.environ["PUBLICATION_DATE"] = saved_pub
    agent._ISSUE_DATE = None

# 23f: _issue_date accepts a plain date for `now` too
agent._ISSUE_DATE = None
check(agent._issue_date(now=date(2026, 9, 27)) == date(2026, 9, 28),
      "_issue_date(now=date) resolves like datetime input")
agent._ISSUE_DATE = None



# 23i: check 20 does not fire when the analysis status is weaker than the source
reset_flags()
data_weaker = {"why_it_matters": "Consolidation signal",
               "business_impact": "Competitive pressure",
               "leader_action": "Map exposure to StartupX",
               "headline": "TestCo reportedly considering StartupX deal",
               "tldr": "TestCo is in talks per sources",
               "what_happened": "Talks are reportedly ongoing"}
art_announced = mk_article("TestCo announced StartupX acquisition", "https://reuters.com/st2",
                           summary="TestCo announced it will acquire StartupX.")
_, checks_weaker = agent.run_qa_checks(art_announced, {"business": [art_announced], "everyday": [], "middle_east": []},
                                       None, None, analysis_pairs=[(art_announced, data_weaker)])
check(any(s == "PASS" and "no status upgrades" in m for s, m in checks_weaker),
      "check 20 PASSes when analysis status is weaker than source (no false upgrade)")


# ─── TEST 24 (v12.2): Kit broadcast draft — draft-only payload, graceful skip ──
banner("v12.2 TEST 24 — Kit broadcast draft creation (hermetic, draft-only)")
kit_calls = []
class _KitResp:
    status = 201
    def read(self): return json.dumps({"data": {"broadcast": {"id": "bcast_456"}}}).encode("utf-8")
    def __enter__(self): return self
    def __exit__(self, *a): return False
def _kit_urlopen(req, timeout=10):
    kit_calls.append(req)
    return _KitResp()
# 24a: skipped gracefully when the secret is absent
_kit_saved = os.environ.pop("KIT_API_KEY", None)
try:
    check(agent.create_kit_broadcast_draft("T", "<p>x</p>") is None, "absent KIT_API_KEY -> None, no crash")
finally:
    if _kit_saved is not None: os.environ["KIT_API_KEY"] = _kit_saved
# 24b: draft-only payload when the secret is present
with mock.patch.dict(os.environ, {"KIT_API_KEY": "test-kit-key"}):
    _urlreq.urlopen = _kit_urlopen
    try:
        bcast_id = agent.create_kit_broadcast_draft("SIGNAL #020 — Test", "<p>body</p>", preview_text="prev")
    finally:
        _urlreq.urlopen = orig_urlopen
check(bcast_id == "bcast_456", "returns created broadcast id (nested data.broadcast shape)")
check(len(kit_calls) == 1, "exactly one HTTP call made")
_kreq = kit_calls[0]
check(_kreq.full_url == "https://api.kit.com/v4/broadcasts", "Kit v4 broadcasts endpoint")
check(_kreq.get_method() == "POST", "draft created with POST")
_kpayload = json.loads(_kreq.data.decode("utf-8"))
check(_kpayload.get("send_at") is None, "send_at is null (never scheduled)")
check("scheduled_at" not in _kpayload, "no scheduled_at (never auto-scheduled)")
check(_kpayload.get("public") is False, "public is false (archive stays human-gated)")
check(_kpayload.get("subject") == "SIGNAL #020 — Test", "subject passed through")
check(_kpayload.get("preview_text") == "prev", "preview_text passed through")
_kheaders = {_k.lower(): v for _k, v in _kreq.header_items()}
check(_kheaders.get("x-kit-api-key") == "test-kit-key", "X-Kit-Api-Key header sent")
check("test-kit-key" not in json.dumps(_kpayload), "API key never appears in the payload")
# 24c: HTTP failure degrades gracefully, never raises
def _kit_fail_urlopen(req, timeout=10):
    raise urllib.request.HTTPError(req.full_url, 401, "Unauthorized", {}, None)
with mock.patch.dict(os.environ, {"KIT_API_KEY": "k"}):
    _urlreq.urlopen = _kit_fail_urlopen
    try:
        check(agent.create_kit_broadcast_draft("T", "<p>x</p>") is None, "HTTP 401 -> None, no crash")
    finally:
        _urlreq.urlopen = orig_urlopen


# ─── v12.4 TESTS — zero-redundancy story anatomy ─────────────────────────
# Each line earns its place: headline (WHAT) → bold "Why you care" opener
# (SO WHAT, never restates the headline) → body (details absent from the
# headline) → leader action. The summary-style tldr is retired from
# business/viral cards; the opener unifies with the everyday card's voice.

# 24a: analyzer prompt — why_you_care opener + anti-restatement rule, no tldr
captured_prompts = []
_orig_create = FakeCompletions.create
def _spy_create(self, **kwargs):
    captured_prompts.append(" ".join(m.get("content", "") for m in kwargs.get("messages", [])))
    return _orig_create(self, **kwargs)
FakeCompletions.create = _spy_create
try:
    agent.analyze_article(mk_article("BizCo launches AI suite", "https://x.com/biz"), audience="business")
finally:
    FakeCompletions.create = _orig_create
biz_prompt = next(t for t in captured_prompts if "tight, scannable newsletter cards" in t)
check('"why_you_care"' in biz_prompt,
      "v12.4 analyzer schema requests the why_you_care opener")
check('"tldr"' not in biz_prompt and '"why_it_matters"' not in biz_prompt
      and '"business_impact"' not in biz_prompt,
      "v12.4 analyzer schema drops tldr/why_it_matters/business_impact")
check("NO REPETITION" in biz_prompt,
      "v12.4 analyzer prompt carries the anti-restatement rule")

# 24b: renderer anatomy — opener, body, action; nothing else
card_data = {"headline": "TestCo raises $10M",
             "why_you_care": "Gulf VCs are doubling down on AI infrastructure spend",
             "what_happened": "TestCo closed a $10M round led by Gulf Capital on Tuesday",
             "leader_action": "Shortlist TestCo for your Q4 AI infrastructure pilot"}
art24 = mk_article("TestCo raises $10M", "https://x.com/t24")
vh = agent.render_viral_block(art24, card_data)
check('<p class="card-sowhat"><strong>So what:</strong>' in vh,
      "v12.4 viral card opens with the bold So-what line (Phase 1b)")
check('<li>TestCo closed a $10M round' in vh,
      "v12.4 viral card renders the facts as bullets (Phase 1b)")
check('<p class="card-action"><strong>Do this week:</strong>' in vh,
      "v12.4 viral card keeps the Do-this-week action (Phase 1b)")
check("card-tldr" not in vh and "Why it matters" not in vh and "meta-grid" not in vh,
      "v12.4 viral card drops tldr / stake-line / grid remnants")
bh = agent.render_business_card(art24, card_data)
check('<p class="card-sowhat"><strong>So what:</strong>' in bh and "card-tldr" not in bh,
      "v12.4 business card uses the new anatomy")

# 24c: check 18 scans the opener; legacy fields are ignored
reset_flags()
art24b = mk_article("TestCo raises funding", "https://reuters.com/24c")
data_bad_opener = {"why_you_care": "This could reshape the landscape for startups",
                   "why_it_matters": "legacy field, ignored",
                   "headline": "TestCo raises funding", "what_happened": "TestCo raised $10M",
                   "leader_action": "Pilot TestCo in one team this quarter"}
_, checks_bo = agent.run_qa_checks(art24b, {"business": [art24b], "everyday": [], "middle_east": []},
                                   None, None, analysis_pairs=[(art24b, data_bad_opener)])
check(any(s == "FAIL" and "banned phrase" in m for s, m in checks_bo),
      "v12.4 check 18 FAILs on a banned phrase in the opener")
reset_flags()
data_clean_opener = dict(data_bad_opener, why_you_care="Cuts model training costs by a third")
_, checks_co = agent.run_qa_checks(art24b, {"business": [art24b], "everyday": [], "middle_east": []},
                                  None, None, analysis_pairs=[(art24b, data_clean_opener)])
check(any(s == "PASS" and "no banned" in m for s, m in checks_co),
      "v12.4 check 18 PASSes on a clean opener")

# 24d: redundancy WARN — opener restating the headline vs a fresh opener
reset_flags()
art24c = mk_article("Anthropic Signs $11.6 Billion Cloud Deal with Akamai", "https://x.com/24d")
data_repeat = {"why_you_care": "Anthropic signs $11.6 billion cloud deal with Akamai",
               "headline": "Anthropic Signs $11.6 Billion Cloud Deal with Akamai",
               "what_happened": "Seven-year agreement for cloud services",
               "leader_action": "Benchmark cloud renewals this quarter"}
_, checks_rp = agent.run_qa_checks(art24c, {"business": [art24c], "everyday": [], "middle_east": []},
                                  None, None, analysis_pairs=[(art24c, data_repeat)])
check(any(s == "WARN" and "restate" in m for s, m in checks_rp),
      "v12.4 redundancy check WARNs when the opener restates the headline")
reset_flags()
data_fresh = dict(data_repeat,
                  why_you_care="Cloud pricing power is shifting to AI labs — expect tougher renewals")
_, checks_fr = agent.run_qa_checks(art24c, {"business": [art24c], "everyday": [], "middle_east": []},
                                  None, None, analysis_pairs=[(art24c, data_fresh)])
check(any(s == "PASS" and "Redundancy" in m for s, m in checks_fr),
      "v12.4 redundancy check PASSes on a fresh opener")

# 24e: status precision now covers the opener
reset_flags()
art24d = mk_article("TestCo in talks to acquire StartupX", "https://reuters.com/24e",
                    summary="TestCo is reportedly in talks to acquire StartupX, sources say.")
data_up = {"why_you_care": "TestCo launched the acquisition of StartupX",
           "headline": "TestCo in talks to acquire StartupX",
           "what_happened": "TestCo is in talks to acquire StartupX per sources",
           "leader_action": "Map exposure to StartupX"}
_, checks_up = agent.run_qa_checks(art24d, {"business": [art24d], "everyday": [], "middle_east": []},
                                   None, None, analysis_pairs=[(art24d, data_up)])
check(any(s == "FAIL" and "Status precision" in m for s, m in checks_up),
      "v12.4 status precision catches an upgrade inside the opener")


# ─── v12.5 TESTS — concrete openers, no corporate mush ─────────────────
# The opener must carry a concrete anchor (number, named actor, specific
# cost/revenue/risk). Mush phrases FAIL via check 18; abstract nouns WARN
# via the new check 23.

# 25a: prompt carries the concreteness formula
captured_p = []
_oc = FakeCompletions.create
def _spy2(self, **kwargs):
    captured_p.append(" ".join(m.get("content", "") for m in kwargs.get("messages", [])))
    return _oc(self, **kwargs)
FakeCompletions.create = _spy2
try:
    agent.analyze_article(mk_article("BizCo launches AI suite", "https://x.com/biz"), audience="business")
finally:
    FakeCompletions.create = _oc
biz_p = next(t for t in captured_p if "tight, scannable newsletter cards" in t)
check("concrete anchor" in biz_p,
      "v12.5 analyzer prompt requires a concrete anchor in the opener")
check("Formula:" in biz_p and "specific consequence" in biz_p,
      "v12.5 opener spec uses the consequence formula")

# 25b: mush phrases FAIL check 18 (the live Anthropic opener pattern)
reset_flags()
art25 = mk_article("Anthropic Signs $11.6 Billion Cloud Deal with Akamai", "https://x.com/25")
data_mush = {"why_you_care": "This partnership signals a major investment in cloud infrastructure, impacting competitive positioning in AI services",
             "headline": "Anthropic Signs $11.6 Billion Cloud Deal with Akamai",
             "what_happened": "Anthropic will pay Akamai $11.6 billion over seven years",
             "leader_action": "Benchmark your cloud renewals against AI-lab rates before Q4"}
_, checks_mush = agent.run_qa_checks(art25, {"business": [art25], "everyday": [], "middle_east": []},
                                    None, None, analysis_pairs=[(art25, data_mush)])
check(any(s == "FAIL" and "banned phrase" in m for s, m in checks_mush),
      "v12.5 check 18 FAILs on corporate-mush opener")

# 25c: abstract nouns WARN via check 23; anchored opener passes clean
reset_flags()
data_abs = dict(data_mush, why_you_care="The AI ecosystem is entering a new paradigm for enterprises")
_, checks_abs = agent.run_qa_checks(art25, {"business": [art25], "everyday": [], "middle_east": []},
                                   None, None, analysis_pairs=[(art25, data_abs)])
check(any(s == "WARN" and "Concreteness" in m for s, m in checks_abs),
      "v12.5 check 23 WARNs on an abstract-noun opener")
reset_flags()
data_sharp = dict(data_mush,
                  why_you_care="AI labs just became cloud price-setters — Gulf enterprises face tougher Q4 renewals")
_, checks_sharp = agent.run_qa_checks(art25, {"business": [art25], "everyday": [], "middle_east": []},
                                      None, None, analysis_pairs=[(art25, data_sharp)])
check(any(s == "PASS" and "Concreteness" in m for s, m in checks_sharp),
      "v12.5 check 23 PASSes on an anchored opener")
check(not any(s in ("FAIL", "WARN") and ("banned phrase" in m or "restate" in m or "Concreteness" in m)
              for s, m in checks_sharp),
      "v12.5 sharp opener triggers no editorial FAIL/WARN")


# ─── v12.6 TESTS — self-correction loop for mushy openers ─────────────
# A violating opener triggers exactly one surgical rewrite; a still-bad
# rewrite keeps the original so QA flags it for Hasan.

# 26a: violation detector
check(agent._opener_violations({"why_you_care": "This signals a major shift in the industry"}) != [],
      "v12.6 detector flags a banned mush phrase")
check(agent._opener_violations({"why_you_care": "The AI ecosystem enters a new paradigm"}) != [],
      "v12.6 detector flags abstract nouns")
check(agent._opener_violations({"why_you_care": "AI labs just became cloud price-setters for Gulf firms"}) == [],
      "v12.6 detector passes a concrete opener")

# 26b: successful rewrite replaces the opener
reset_flags()
REWRITE_OPENER_RESPONSE = "AI labs just became cloud price-setters — Gulf firms face tougher Q4 renewals"
art26 = mk_article("Anthropic Signs $11.6 Billion Cloud Deal with Akamai", "https://x.com/26")
data26 = {"why_you_care": "This partnership signals a major investment in cloud infrastructure",
          "headline": "Anthropic Signs $11.6 Billion Cloud Deal with Akamai",
          "what_happened": "Anthropic will pay Akamai $11.6 billion over seven years",
          "leader_action": "Benchmark cloud renewals this quarter"}
sharp = agent._sharpen_pair(art26, dict(data26), "business")
check(sharp["why_you_care"] == REWRITE_OPENER_RESPONSE,
      "v12.6 surgical rewrite replaces a mushy opener")
check(agent.RUN_FLAGS["opener_rewrites"] == 1,
      "v12.6 rewrite increments the opener_rewrites flag")
check(sharp["headline"] == data26["headline"] and sharp["leader_action"] == data26["leader_action"],
      "v12.6 rewrite leaves other card fields untouched")

# 26c: still-bad rewrite keeps the original for QA to flag
reset_flags()
REWRITE_OPENER_RESPONSE = "This marks a significant step for the ecosystem"
stuck = agent._sharpen_pair(art26, dict(data26), "business")
check(stuck["why_you_care"] == data26["why_you_care"],
      "v12.6 keeps the original when the rewrite is still unusable")
check(agent.RUN_FLAGS["opener_rewrites"] == 0,
      "v12.6 no rewrite counted when the candidate fails validation")

# 26d: clean openers skip the LLM entirely
reset_flags()
calls = []
_oc3 = FakeCompletions.create
def _spy3(self, **kwargs):
    calls.append(1)
    return _oc3(self, **kwargs)
FakeCompletions.create = _spy3
try:
    agent._sharpen_pair(art26, {"why_you_care": "AI labs just became cloud price-setters for Gulf firms",
                               "headline": "h", "what_happened": "w", "leader_action": "a"}, "business")
finally:
    FakeCompletions.create = _oc3
check(calls == [], "v12.6 no LLM call when the opener is already clean")

# 26e: prompt's banned list matches the constant (no drift)
reset_flags()
captured_q = []
_oc4 = FakeCompletions.create
def _spy4(self, **kwargs):
    captured_q.append(" ".join(m.get("content", "") for m in kwargs.get("messages", [])))
    return _oc4(self, **kwargs)
FakeCompletions.create = _spy4
try:
    agent.analyze_article(mk_article("BizCo launches AI suite", "https://x.com/biz"), audience="business")
finally:
    FakeCompletions.create = _oc4
biz_q = next(t for t in captured_q if "tight, scannable newsletter cards" in t)
check(all(p in biz_q for p in agent.BANNED_OPENER_PHRASES),
      "v12.6 prompt banned list matches the module constant")


# ─── v12.8 TESTS — Gulf Watch (KSA/UAE strip) ─────────────────────────────────
banner("v12.8 TESTS — Gulf Watch (KSA/UAE strip)")

# 1. classifier
ksa_art = mk_article("SDAIA launches new Arabic LLM in Riyadh", "https://x.com/ksa1",
                     summary="Saudi Arabia's data authority unveils the model.")
uae_art = mk_article("MGX backs $2B Dubai AI campus", "https://x.com/uae1",
                     summary="Abu Dhabi fund MGX leads the round.")
egy_art = mk_article("Egyptian fintech raises round", "https://x.com/egy1",
                     summary="Cairo startup closes seed funding.")
both_art = mk_article("Saudi-UAE AI partnership announced", "https://x.com/both1",
                      summary="Riyadh and Dubai join forces on compute.")
check(agent.classify_gulf_country(ksa_art) == "KSA", "classifier tags SDAIA/Riyadh story as KSA")
check(agent.classify_gulf_country(uae_art) == "UAE", "classifier tags MGX/Dubai story as UAE")
check(agent.classify_gulf_country(egy_art) is None, "classifier returns None for non-Gulf regional story")
check(agent.classify_gulf_country(both_art) == "KSA", "classifier tie-breaks to KSA")
check(agent.classify_gulf_country(None) is None, "classifier handles None article")
check(agent.classify_gulf_country(mk_article("Spiffy gadgets review", "https://x.com/n")) is None,
      "classifier word boundaries stop 'pif' matching inside 'spiffy'")

# 2. _select_gulf_watch: skips used links, skips non-Gulf, caps 2/country (Phase 1 / P1-2)
cands = [
    mk_article("SDAIA launches Arabic LLM in Riyadh", "https://x.com/k1", source="TahawulTech"),
    mk_article("PIF backs Humain expansion", "https://x.com/k2", source="Arab News (Business)"),
    mk_article("NEOM cognitive city AI zone", "https://x.com/k3", source="Wamda"),
    mk_article("MGX Dubai AI campus", "https://x.com/u1", source="TahawulTech"),
    mk_article("G42 Abu Dhabi supercomputer", "https://x.com/u2", source="Wamda"),
    mk_article("Mubadala AI fund III", "https://x.com/u3", source="Wamda"),
    mk_article("Egyptian fintech raises", "https://x.com/e1", source="Wamda"),
]
used = {"https://x.com/k1"}  # already picked into a track
gw = agent._select_gulf_watch(cands, used)
check([a["link"] for a in gw] == ["https://x.com/k2", "https://x.com/k3",
                                  "https://x.com/u1", "https://x.com/u2"],
      "select caps 2/country, skips used links and non-Gulf, keeps rank order")
check(all(a["_gulf_country"] in ("KSA", "UAE") for a in gw), "_gulf_country set on all picks")
check("https://x.com/k2" in used and "https://x.com/u2" in used,
      "used_links mutated so tracks can't double-pick")

# 3. render: list after the region cards when items exist, honest-empty when not
html = agent.render_middle_east_block([], gw)
check("Also this week in the Gulf" in html and "Saudi Arabia" in html, "list renders with country groups")
check('<p class="gulf-country">Saudi Arabia</p>' in html
      and '<p class="gulf-country">UAE</p>' in html, "list has KSA and UAE country sub-headings")
check("PIF backs Humain expansion" in html and 'href="https://x.com/k2"' in html,
      "strip one-liner carries headline and source link")
html_none = agent.render_middle_east_block(
    [(mk_article("Riyadh AI summit", "https://x.com/m"),
      {"headline": "Riyadh hosts AI summit", "tldr": "Big regional moment."})], [])
check("nothing padded" in html_none and "No qualifying KSA/UAE" in html_none,
      "v12.14 honest-empty note renders instead of padding")

# 3b. v12.11: empty country columns are hidden (no dangling headers)
uae_only = [a for a in gw if a["_gulf_country"] == "UAE"]
html_uae = agent.render_middle_east_block([], uae_only)
check("Also this week in the Gulf" in html_uae and "UAE" in html_uae,
      "list renders with only the UAE group when KSA is empty")
check("Saudi Arabia" not in html_uae, "empty KSA group hidden in web render")
email_uae = agent._email_gulf_watch(uae_only)
check("Also this week in the Gulf" in email_uae and "Saudi Arabia" not in email_uae,
      "empty KSA group hidden in email render")
check('width="100%"' in email_uae, "single email column spans full width")
ksa_only = [a for a in gw if a["_gulf_country"] == "KSA"]
html_ksa = agent.render_middle_east_block([], ksa_only)
check("Saudi Arabia" in html_ksa and "&#x1f1e6;&#x1f1ea;" not in html_ksa,
      "list renders with only the KSA group when UAE is empty")

# 4. QA helper
st, msg = agent._check_gulf_watch({"middle_east": [], "gulf_watch": gw})
check(st == "PASS", f"gulf QA passes clean picks ({msg})")
st, _ = agent._check_gulf_watch({"middle_east": [gw[0]], "gulf_watch": gw})
check(st == "FAIL", "gulf QA fails when a one-liner duplicates the main list")
bad = mk_article("Berlin AI lab opens", "https://x.com/b1")
bad["_gulf_country"] = "KSA"
st, _ = agent._check_gulf_watch({"middle_east": [], "gulf_watch": [bad]})
check(st == "FAIL", "gulf QA fails on a non-KSA/UAE story in the strip")
st, _ = agent._check_gulf_watch({"middle_east": [], "gulf_watch": []})
check(st == "WARN", "v12.14 gulf QA warns (not passes) when the strip is empty")
ksa_solo = [a for a in gw if a["_gulf_country"] == "KSA"]
st, msg = agent._check_gulf_watch({"middle_east": [], "gulf_watch": ksa_solo})
check(st == "FAIL", f"v12.14 gulf QA fails when a country is missing ({msg})")
one_outlet = [dict(a, source="Wamda") for a in gw if a["_gulf_country"] == "KSA"][:1] + \
             [dict(a, source="Wamda") for a in gw if a["_gulf_country"] == "UAE"][:1]
st, msg = agent._check_gulf_watch({"middle_east": [], "gulf_watch": one_outlet})
check(st == "FAIL", f"v12.14 gulf QA fails when all items share one outlet ({msg})")


# ─── v12.9 TESTS — email-safe HTML for Kit ────────────────────────────────────
banner("v12.9 TESTS — email-safe HTML (Kit broadcasts)")

def _email_fixtures():
    v = mk_article("OpenAI launches reasoning model", "https://x.com/v", source="TechCrunch")
    vd = {"headline": "OpenAI's new reasoning model", "why_you_care": "Cheaper agents for you.",
          "what_happened": "OpenAI shipped it.", "leader_action": "Pilot it."}
    b = (mk_article("Anthropic raises", "https://x.com/b", source="Reuters"),
         {"headline": "Anthropic raises $5B", "why_you_care": "More competition.",
          "what_happened": "Round closed.", "leader_action": "Watch pricing."})
    e = (mk_article("New AI photo app", "https://x.com/e", source="The Verge"),
         {"headline": "Photo app goes viral", "tldr": "Fun app",
          "in_plain_english": "It edits photos.", "why_you_care": "Your team will use it.",
          "what_to_do": "Try it."})
    m = (mk_article("Riyadh AI summit", "https://x.com/m", source="TahawulTech"),
         {"headline": "Riyadh hosts AI summit", "tldr": "Big regional moment."})
    g1 = mk_article("SDAIA launches model", "https://x.com/g1", source="Arab News (Business)")
    g1["_gulf_country"] = "KSA"
    g2 = mk_article("MGX Dubai campus", "https://x.com/g2", source="Wamda")
    g2["_gulf_country"] = "UAE"
    tip = {"title": "Use Projects", "what": "Organize chats", "try_this": "Make one today",
           "link_url": "https://chatgpt.com", "link_label": "Open ChatGPT"}
    return v, vd, b, e, m, [g1, g2], tip

_v, _vd, _b, _e, _m, _gw, _tip = _email_fixtures()
_eh = agent.build_email_html("020", "September 28, 2026", viral=_v, viral_data=_vd,
                             biz_pairs=[_b], eve_pairs=[_e], me_items=[_m],
                             gulf_watch=_gw, tip=_tip)
check("SIGN" in _eh and "ISSUE #020" in _eh,
      "P1-11a email has the dark header + issue meta")
for section in ["The Lead", "Strategy", "The Gulf",
                "Consumer", "Tip of the week"]:
    check(section in _eh, f"email html has section: {section}")
check("01b //" not in _eh, "email html has no take section (v12.10)")
check("Also this week in the Gulf" in _eh and "Saudi Arabia" in _eh, "email html has Gulf Watch list")
check("Use Projects" in _eh and "Make one today" in _eh, "email html has tip content")
check("Big regional moment." in _eh, "email html has regional item tldr")
check("var(--" not in _eh, "email html has no CSS variables")
check("display:flex" not in _eh and "display: flex" not in _eh, "email html has no flexbox")
check("<table" in _eh, "email html is table-based")
check(agent.PAGES_BASE_URL in _eh, "email html links the archive")
check("Forward this to a colleague who should read it." in _eh
      and "Forwarded this? Subscribe" in _eh and agent.KIT_SIGNUP_URL in _eh,
      "P1-11a email footer has the forward line + subscribe link (Kit URL)")

# escaping
_evil = mk_article("<script>alert(1)</script>", "https://x.com/evil", source="Evil")
_evil_data = {"headline": "<script>alert(1)</script>", "why_you_care": "x",
              "what_happened": "y", "leader_action": "z"}
_eh2 = agent.build_email_html("020", "September 28, 2026",
                             biz_pairs=[(_evil, _evil_data)])
check("<script>" not in _eh2 and "&lt;script&gt;" in _eh2, "email html escapes headlines")

# no gulf -> honest-empty note (v12.14: never pad)
_eh3 = agent.build_email_html("020", "September 28, 2026", me_items=[_m])
check("nothing padded" in _eh3, "email honest-empty Gulf Watch note when no Gulf stories")

# wiring: Kit draft receives the email-safe build, not the web HTML
_captured = {}
_orig_kit = agent.create_kit_broadcast_draft
def _fake_kit(subject, html, preview_text=""):
    _captured.update(subject=subject, html=html, preview=preview_text)
    return "bcast-123"
agent.create_kit_broadcast_draft = _fake_kit
try:
    _bid = agent.maybe_create_kit_draft("020", "September 28, 2026", viral=_v,
                                        viral_data=_vd, biz_pairs=[_b],
                                        eve_pairs=[_e], me_items=[_m],
                                        gulf_watch=_gw, tip=_tip)
finally:
    agent.create_kit_broadcast_draft = _orig_kit
check(_bid == "bcast-123", "maybe_create_kit_draft returns the broadcast id")
check("var(--" not in _captured["html"] and "<table" in _captured["html"],
      "Kit draft carries email-safe HTML, not the web template")
check("SIGNAL #020" in _captured["subject"], "Kit draft subject line is correct")


# ─── v12.14 TESTS — editorial rules + expanded Middle East ────────────────────
banner("v12.14 TESTS — editorial rules + expanded Middle East")

# rule 5: story caps
check(agent.TOP_BUSINESS == 2, "v12.14 cap: 2 strategic stories")
check(agent.TOP_EVERYDAY == 2, "v12.14 cap: 2 consumer stories")
check(agent.TOP_MIDDLE_EAST == 2, "v12.14 cap: 2 regional stories")

# rule 7: placeholders exist and are never written by the agent
# (Phase 1 / P1-11a: the take is rendered by render_take_block, so the web
# template no longer carries the raw placeholder — it is in the rendered take,
# HTML-escaped, and in the rendered email.)
check(agent._h(agent.HASAN_TAKE_PLACEHOLDER) in
      agent.render_take_block(agent.HASAN_TAKE_PLACEHOLDER),
      "v12.14 rendered take carries the [HASAN'S TAKE] placeholder")
check(agent.HASAN_ANGLE_PLACEHOLDER not in agent.HTML_TEMPLATE,
      "v12.14 web template never renders the [HASAN'S ANGLE] placeholder (Phase 1b D6)")
_eh_take = agent.build_email_html("020", "September 28, 2026",
                                   viral=_v, viral_data=_vd)
check(agent._h(agent.HASAN_TAKE_PLACEHOLDER) in _eh_take,
      "v12.14 email template carries the [HASAN'S TAKE] placeholder")
check(agent.HASAN_ANGLE_PLACEHOLDER not in _eh_take,
      "v12.14 email never renders the [HASAN'S ANGLE] placeholder (Phase 1b D6)")

# rule 8: exactly two subscribe blocks + share buttons once, at the end
check(agent.HTML_TEMPLATE.count("{email_capture_top}") == 1 and
      agent.HTML_TEMPLATE.count("{email_capture_bottom}") == 1,
      "v12.14 web template has exactly two subscribe blocks (intro + end)")
check(agent.HTML_TEMPLATE.count("{share_bar}") == 1,
      "v12.14 web template renders share buttons once")
check("{beehiiv_strip_btn}" not in agent.HTML_TEMPLATE and
      "{beehiiv_main_btn}" not in agent.HTML_TEMPLATE and
      "{share_bar_bottom}" not in agent.HTML_TEMPLATE and
      "subscribe-strip" not in agent.HTML_TEMPLATE,
      "v12.14 web template drops LinkedIn strip, Beehiiv buttons, extra share bar")

# rule 8: layout checker on synthetic pages
_good_html = ('<div class="email-capture">a</div><div class="email-capture">b</div>'
              '<div class="share-bar">s</div>'
              f'{agent._h(agent.AUTHOR_TAGLINE)}'
              f'{agent.HASAN_TAKE_PLACEHOLDER}')
_lc = agent._check_rendered_layout(_good_html, _good_html)
check(all(s == "PASS" for s, _ in _lc), "v12.14 layout checker passes a correct page")
_bad_html = '<div class="email-capture">a</div><div class="share-bar">s</div><div class="share-bar">s2</div>'
_lc2 = agent._check_rendered_layout(_bad_html, _bad_html)
check(any(s == "FAIL" and "subscribe" in m for s, m in _lc2),
      "v12.14 layout checker fails one subscribe block")
check(any(s == "FAIL" and "share-bar" in m for s, m in _lc2),
      "v12.14 layout checker fails two share bars")
# Phase 1b / D6: a rendered angle placeholder fails the layout check.
_lc3 = agent._check_rendered_layout(
    _good_html + agent.HASAN_ANGLE_PLACEHOLDER,
    _good_html + agent.HASAN_ANGLE_PLACEHOLDER)
check(any(s == "FAIL" and "ANGLE" in m for s, m in _lc3),
      "v12.14 layout checker fails a rendered HASAN'S ANGLE placeholder (Phase 1b D6)")

# rule 3: realism patterns catch negotiate-with-subject / implement-a-tool
check(any(re.search(p, "negotiate better terms with OpenAI") for p in agent.BANNED_LEADER_ACTION_PATTERNS),
      "v12.14 realism: 'negotiate with X' is banned")
check(any(re.search(p, "implement the new API this week".lower()) for p in agent.BANNED_LEADER_ACTION_PATTERNS),
      "v12.14 realism: 'implement the API' is banned")
check(not any(re.search(p, "ask your team what this means for the renewal budget") for p in agent.BANNED_LEADER_ACTION_PATTERNS),
      "v12.14 realism: legitimate executive actions pass")

# rule 1+2+3+4+6+9: the editorial self-check (hermetic: no link liveness)
_sc_v = mk_article("Anthropic invests $11.6B in Akamai cloud", "https://x.com/deal", source="Reuters")
_sc_vd = {"headline": "Anthropic's $11.6B cloud deal",
          "why_you_care": "Anthropic's $11.6B cloud deal shows scale.",
          "what_happened": "Terms signed.", "leader_action": "Negotiate with Akamai for better rates."}
_sc_tip = {"title": "Use Custom GPT for everything", "what": "Create a custom GPT",
           "try_this": "Do it now", "link_url": agent.TIP_URL_FALLBACK,
           "_tip_url_fallback": True}
_sc = agent._editorial_self_check(_sc_v, _sc_vd, [], [], [], _sc_tip,
                                  {"gulf_watch": []}, check_links=False)
_by_label = {label: (status, detail) for status, label, detail in _sc}
check(_by_label["Deal direction matches the source"][0] == "REVIEW",
      "v12.14 self-check flags deal stories for human direction review")
check(_by_label["No 'Why you care' restates its headline"][0] == "FAIL",
      "v12.14 self-check fails an opener that restates the headline")
check(_by_label["Leader actions pass the 'executive could do this this week?' test"][0] == "FAIL",
      "v12.14 self-check fails a negotiate-with-subject action")
check(_by_label["Gulf Watch has KSA + UAE from different outlets"][0] == "REVIEW",
      "v12.14 self-check reviews an empty Gulf Watch")
check(_by_label["Tip is recent and not basic"][0] == "FAIL",
      "v12.14 self-check fails a basic tip with a fallback link")
check(_by_label["Draft marked DRAFT — pending Hasan's review"][0] == "PASS",
      "v12.14 self-check always records the DRAFT marker")
_g1s = mk_article("SDAIA launches", "https://x.com/k9", source="Arab News")
_g1s["_gulf_country"] = "KSA"
_g2s = mk_article("MGX campus", "https://x.com/u9", source="Wamda")
_g2s["_gulf_country"] = "UAE"
_sc_ok = agent._editorial_self_check(
    None, None,
    [(mk_article("Fine story", "https://x.com/ok", source="Reuters"),
      {"headline": "A fine headline", "why_you_care": "The Gulf angle nobody saw.",
       "what_happened": "It happened.", "leader_action": "Watch the renewal pricing."})],
    [], [],
    {"title": "New Copilot feature", "what": "Try the fresh agents mode",
     "try_this": "Open it", "link_url": "https://support.microsoft.com/x"},
    {"gulf_watch": [_g1s, _g2s]}, check_links=False)
check(all(s == "PASS" for s, _, _ in _sc_ok), "v12.14 self-check passes a clean issue")

# rule 11 (v12.18): seven-day window + a link for every named source (GPT-5.1, #028)
def _sc_label(arts, check_links=False):
    _tip = {"title": "New Copilot feature", "what": "Try the fresh agents mode",
            "try_this": "Open it", "link_url": "https://support.microsoft.com/x"}
    res = agent._editorial_self_check(None, None, arts, [], [], _tip,
                                      {"gulf_watch": []}, check_links=check_links)
    return {label: (status, detail) for status, label, detail in res}

_ANALYSIS = {"headline": "A headline", "why_you_care": "The Gulf angle nobody saw.",
             "what_happened": "It happened.", "leader_action": "Watch the renewal pricing."}
# 8) dateless story fails (fail-closed)
_dateless = mk_article("Dateless story", "https://x.com/d1", source="Reuters")
_dateless["published"] = None
check(_sc_label([(_dateless, dict(_ANALYSIS))])
      ["Every story's source was published inside the issue's 7-day window"][0] == "FAIL",
      "v12.18 rule 11: a story with no publication date FAILS the window check")
# 8) year-old story fails (GPT-5.1: Nov 12, 2025 in a Nov 2026 issue)
_old = mk_article("Year-old story", "https://x.com/d2", source="OpenAI")
_old["published"] = datetime(2025, 11, 12)
check(_sc_label([(_old, dict(_ANALYSIS))])
      ["Every story's source was published inside the issue's 7-day window"][0] == "FAIL",
      "v12.18 rule 11: a story published a year ago FAILS the window check")
# 8) in-window story passes
_fresh = mk_article("Fresh story", "https://x.com/d3", source="Reuters")
check(_sc_label([(_fresh, dict(_ANALYSIS))])
      ["Every story's source was published inside the issue's 7-day window"][0] == "PASS",
      "v12.18 rule 11: a story published inside the window PASSES")
# 9) a publication named with no link fails
_named = mk_article("Nvidia loses its founder", "https://x.com/d4", source="Nvidia")
_named_analysis = dict(_ANALYSIS, why_you_care="Bloomberg reported the Beijing link.")
check(_sc_label([(_named, _named_analysis)])
      ["Every publication named in a story has a working link to its article"][0] == "FAIL",
      "v12.18 rule 11: naming Bloomberg with no Bloomberg link FAILS")
# 9) the same story with a recorded Bloomberg link passes
_linked = mk_article("Nvidia loses its founder", "https://x.com/d5", source="Nvidia")
_linked["source_links"] = [("Bloomberg", "https://www.bloomberg.com/news/articles/2026-11-12/x")]
check(_sc_label([(_linked, _named_analysis)])
      ["Every publication named in a story has a working link to its article"][0] == "PASS",
      "v12.18 rule 11: a recorded Bloomberg link PASSES the named-source check")
# the date parser never invents a year: a bare month/day is unparseable
check(agent._parse_serper_news_date("Nov 12") is None,
      "v12.18 rule 11: a bare month/day with no year is not a date")
check(agent._parse_serper_news_date("Nov 12, 2026") is not None,
      "v12.18 rule 11: a fully dated string still parses")

# rule 9: review summary leads with DRAFT + the self-check
import tempfile
with tempfile.TemporaryDirectory() as _td:
    agent._write_review_summary(out_dir=_td, publish=False, qa_passed=True,
                                qa_checks=[("PASS", "ok")], issue_number_str="022",
                                today="October 5, 2026", viral=None, tip=None,
                                files=[], self_check=_sc)
    _rs = open(os.path.join(_td, "REVIEW_SUMMARY.md"), encoding="utf-8").read()
check("DRAFT" in _rs and "pending Hasan's review" in _rs,
      "v12.14 review summary carries the DRAFT banner")
check("Editorial self-check" in _rs and _rs.index("Editorial self-check") < _rs.index("QA failures"),
      "v12.14 self-check sits at the top of the review summary")
check("FILL HASAN'S VOICE" in _rs and "DEAL DIRECTION" in _rs,
      "v12.14 review summary lists placeholder + deal-direction human actions")

# rule 4: Serper News discovery wires Saudi outlets in as Middle East items
def _serper_news_json(items):
    # Serper News shape: {"news": [{"title", "link", "snippet", "date", "source"}]}
    return json.dumps({"news": items})

FAKE_SERPER_JSON = _serper_news_json([
    {"title": "SDAIA announces new Arabic model",
     "link": "https://www.arabnews.com/node/123",
     "snippet": "Riyadh's AI authority launched a model in Saudi Arabia.",
     "date": "1 day ago", "source": "Arab News"},
    {"title": "Old story out of window",
     "link": "https://example.com/old",
     "snippet": "Stale.", "date": "30 days ago", "source": "Example"},
])
_urlreq.urlopen = _fake_urlopen
try:
    with mock.patch.dict(os.environ, {"SERPER_" + "API_KEY": "test-serper-key"}):
        _me_found = agent.fetch_serper_middle_east(days=7)
finally:
    _urlreq.urlopen = orig_urlopen
    FAKE_SERPER_JSON = ""
check(len(_me_found) == 1 and _me_found[0]["source"] == "Arab News" and
      _me_found[0]["link"] == "https://www.arabnews.com/node/123",
      "v12.16 Serper News discovery returns the publisher's exact article URL")
check(agent.classify_gulf_country(_me_found[0]) == "KSA",
      "v12.16 Saudi-outlet stories classify as KSA for Gulf Watch")
check("Arab News" in agent.MIDDLE_EAST_SOURCES,
      "v12.16 Serper 'Arab News' counts as a MENA source")

# rule 4: v12.17 top-source queries are wired in
_q = " ".join(agent.ME_DISCOVERY_QUERIES)
check("HUMAIN" in _q and "MGX" in _q and "arabnews.com" in _q and
      "thenationalnews.com" in _q and len(agent.ME_DISCOVERY_QUERIES) >= 8,
      "v12.17 discovery carries top-source anchored queries (HUMAIN/MGX/Arab News/The National)")

# rule 4: missing Serper key degrades gracefully (empty pool, never crashes)
_saved_key = os.environ.pop("SERPER_" + "API_KEY", None)
try:
    check(agent.fetch_serper_middle_east(days=7) == [],
          "v12.16 missing SERPER_API_KEY -> empty ME pool, no crash")
finally:
    if _saved_key is not None:
        os.environ["SERPER_" + "API_KEY"] = _saved_key

# rule 6: tip URL validation flags fallbacks
check(agent._validate_tip_url("https://not-a-real-site.example/x") == agent.TIP_URL_FALLBACK,
      "v12.14 unrecognized tip URL falls back to the archive URL")
check(agent._validate_tip_url("https://muse.ai") == "https://muse.ai",
      "tip URL allow-list includes muse.ai (Meta's own product, #032)")
check(agent._validate_tip_url("https://www.muse.ai/start") == "https://www.muse.ai/start",
      "tip URL allow-list matches muse.ai subdomains")

# edition name (#032 Muse Launch Edition): web template + email header
check("{edition_label}" in agent.HTML_TEMPLATE,
      "edition label placeholder is in the web template")
check(".site-edition" in agent.HTML_TEMPLATE,
      "edition label has a CSS rule in the web template")
check("MUSE LAUNCH EDITION" in agent.build_email_html(
    "032", "2026-12-14", edition_name="Muse Launch Edition"),
    "email header renders the edition name")
check("MUSE LAUNCH EDITION" not in agent.build_email_html("032", "2026-12-14"),
      "email header omits the edition line when no edition name")

# prompts carry the v12.14 editorial rules
import inspect as _inspect
check("DEAL DIRECTION" in _inspect.getsource(agent.analyze_article),
      "v12.14 accuracy/deal-direction rules are in the analysis prompt")
check("RECENCY RULE" in _inspect.getsource(agent.generate_tip_of_week),
      "v12.14 30-day recency rule is in the tip prompt")
check("V12.14" in _inspect.getsource(agent.analyze_article),
      "v12.14 sourcing preference is in the regional prompt")


# ─── v12.15 TESTS — Threads-native format wired into the agent ────────────────
banner("v12.15 TESTS — Threads-native format (Sep 28 2026 decision)")

check(agent.EXPORT_THREADS is True, "v12.15 EXPORT_THREADS flag is on")

_b2 = (mk_article("MGX commits to Stargate", "https://x.com/b2", source="Bloomberg"),
       {"headline": "MGX backs Stargate with $20B", "why_you_care": "Gulf money shapes AI infra.",
        "what_happened": "Commitment signed.", "leader_action": "Watch the partner list."})

_cwd = os.getcwd()
with tempfile.TemporaryDirectory() as _td:
    os.chdir(_td)
    try:
        _tf = agent.export_threads_post("September 28, 2026", "022",
                                        (_v, _vd), [_b, _b2], [_e], [_m], _tip)
        _tt = open(_tf, encoding="utf-8").read()
    finally:
        os.chdir(_cwd)
check(os.path.basename(_tf).startswith("threads_post_") and _tf.endswith(".md"),
      "v12.15 export writes threads_post_<date>.md")

for _h in ["## POST 1", "## POST 2", "## POST 3", "## POST 4", "## POST 5",
           "MIDWEEK DRIP POSTS", "### Drip 1", "### Drip 2"]:
    check(_h in _tt, f"v12.15 thread has section: {_h}")

# hook-first: POST 1 leads with the viral lead's take, linkless, no promo line
_hook_body = _tt.split("## POST 2")[0]
check("Cheaper agents for you" in _hook_body,
      "v12.15 hook leads with the viral story's take")
check("http" not in _hook_body and "issue is out" not in _tt.lower(),
      "v12.15 hook is linkless and never says the issue is out")
check("🧵" in _hook_body, "v12.15 hook marks the thread")

# one story per reply
for _headline in ["Anthropic raises $5B", "Photo app goes viral", "Riyadh hosts AI summit"]:
    check(_headline in _tt, f"v12.15 story reply carries: {_headline}")
check("→ " in _tt, "v12.15 story replies carry the leader action")

# the newsletter URL appears exactly once, and only in the final reply
_post5 = _tt.split("## POST 5")[1]
check(_tt.count("http") == 2,
      "v12.15 file has exactly two URLs (issue link + subscribe)")
check("http" in _post5 and "http" not in _tt.split("## POST 5")[0],
      "v12.15 links live ONLY in the final reply")
check(agent.PAGES_BASE_URL in _post5,
      "v12.15 final reply links the issue archive")

# drip posts are standalone and linkless
_drips = _tt.split("MIDWEEK DRIP POSTS")[1]
check("http" not in _drips, "v12.15 drip posts are linkless")
check("MGX backs Stargate" in _drips, "v12.15 drip posts reuse leftover stories")

# sanitizer strips URLs that slip into story copy (end-to-end)
_evil_data = dict(_vd); _evil_data["why_you_care"] = "See https://evil.example/x for details."
with tempfile.TemporaryDirectory() as _td2:
    os.chdir(_td2)
    try:
        _tf2 = agent.export_threads_post("September 28, 2026", "022",
                                         (_v, _evil_data), [_b], [_e], [_m], _tip)
        _tt2 = open(_tf2, encoding="utf-8").read()
    finally:
        os.chdir(_cwd)
check("evil.example" not in _tt2.split("## POST 5")[0],
      "v12.15 URL sanitizer strips links from linkless posts")

# empty issue: fail-closed, no thread generated
with tempfile.TemporaryDirectory() as _td3:
    os.chdir(_td3)
    try:
        _tf3 = agent.export_threads_post("September 28, 2026", "022",
                                         None, [], [], [], None)
        _tt3 = open(_tf3, encoding="utf-8").read()
    finally:
        os.chdir(_cwd)
check("No stories qualified" in _tt3,
      "v12.15 empty issue writes a skipped-thread note, not a thread")

# helper units: truncation keeps posts within the Threads limit
check(len(agent._threads_trunc("word " * 400)) <= agent.THREADS_POST_MAX and
      agent._threads_trunc("word " * 400).endswith("…"),
      "v12.15 _threads_trunc caps post length safely")

# wiring: the pipeline calls the export
import inspect as _inspect2
check("export_threads_post" in _inspect2.getsource(agent.generate_newsletter),
      "v12.15 generate_newsletter calls export_threads_post")


# ─── Phase 1 / P1-1: block repeat leads ─────────────────────────────────────
banner("Phase 1 / P1-1 — Block repeat leads")
check("nvidia" in agent.PREVIOUS_LEADS and "jensen" in agent.PREVIOUS_LEADS
      and "huang" in agent.PREVIOUS_LEADS,
      "P1-1 PREVIOUS_LEADS adds nvidia, jensen, huang")
_recent = agent.recent_lead_subjects(n=4)
check(isinstance(_recent, set) and "nvidia" in _recent,
      "P1-1 recent_lead_subjects() includes 'nvidia' from a recent lead")
check("huang" in _recent,
      "P1-1 recent_lead_subjects() includes 'huang' from a recent lead")
# Fixture dir: newest real issue led on Nvidia; an older duplicate number
# (same signal:issue, earlier date) must NOT count (D3: latest-dated wins).
import tempfile as _tf1
_td1 = _tf1.mkdtemp()
open(os.path.join(_td1, "newsletter_2026_11_22.html"), "w", encoding="utf-8").write(
    '<html><head><meta name="signal:issue" content="029"></head><body>'
    '<div class="card viral"><div class="card-title">OpenAI launches model</div></div>'
    '</body></html>')
open(os.path.join(_td1, "newsletter_2026_11_23.html"), "w", encoding="utf-8").write(
    '<html><head><meta name="signal:issue" content="029"></head><body>'
    '<div class="card viral"><div class="card-title">Nvidia doubles revenue</div></div>'
    '</body></html>')
_fx_subj = agent.recent_lead_subjects(n=1, newsletters_dir=_td1)
check("nvidia" in _fx_subj and "openai" not in _fx_subj,
      "P1-1 recent_lead_subjects() keeps only the latest-dated file per issue (D3)")
# An Nvidia story is not chosen as lead when a recent issue led on Nvidia.
_p1_articles = [
    {"title": "Nvidia unveils new Blackwell chip", "link": "https://x.com/n1", "source": "A",
     "summary": "Nvidia chip news", "_score": 95, "_magnitude_score": 9.5, "_key_figures": []},
    {"title": "OpenAI launches new reasoning model", "link": "https://x.com/o1", "source": "B",
     "summary": "OpenAI model news", "_score": 90, "_magnitude_score": 8.5, "_key_figures": []},
]
reset_flags()
_p1_viral, _ = agent.detect_viral_story(_p1_articles)
check(_p1_viral is not None and "OpenAI" in _p1_viral["title"],
      "P1-1 Nvidia story is not chosen as lead when a recent issue led on Nvidia")
# --force-lead on an excluded subject is still allowed, with the WARN recorded.
reset_flags()
_p1_forced, _ = agent.detect_viral_story(_p1_articles, force_lead="nvidia blackwell")
check(_p1_forced is not None and "Nvidia" in _p1_forced["title"],
      "P1-1 --force-lead still allows an excluded subject")
check(any(m.startswith("Repeat lead:") for m in agent.RUN_FLAGS["forced_overrides"]),
      "P1-1 forced repeat lead records the 'frame as what changed' WARN")
reset_flags()
agent.RUN_FLAGS["forced_overrides"].append(
    "Repeat lead: frame as what changed since last week, 150 words max")
_qa_p, _qa_c = agent.run_qa_checks(_p1_articles[0],
                                   {"business": [], "everyday": [], "middle_east": []},
                                   {"title": "T"}, [])
check(any(st == "WARN" and m.startswith("Repeat lead:") for st, m in _qa_c),
      "P1-1 QA surfaces the repeat-lead WARN for a forced lead")
reset_flags()


# ─── Phase 1 / P1-2: enforce story limits on rendered HTML ──────────────────
banner("Phase 1 / P1-2 — Enforce story limits on rendered HTML")
check(agent.GULF_WATCH_PER_COUNTRY == 2, "P1-2 Gulf Watch cap is 2 per country")
_data2 = {"headline": "H", "tldr": "T", "what_happened": "W", "why_you_care": "Y",
          "leader_action": "A"}
_three_biz = [mk_article(f"Biz story {i}", f"https://x.com/b{i}") for i in range(3)]
_html3 = "".join(agent.render_business_card(a, _data2) for a in _three_biz)
_counts3 = agent._count_rendered_stories(_html3)
check(_counts3.get("Strategic") == 3, "P1-2 rendered-HTML counter counts 3 Strategic cards")
_qa_p, _qa_c = agent.run_qa_checks(
    None, {"business": _three_biz, "everyday": [], "middle_east": []},
    {"title": "T"}, [], rendered_html=_html3)
check(any(st == "FAIL" and m == "Section Strategic has 3 stories; limit 2"
          for st, m in _qa_c),
      "P1-2 rendered issue with 3 Strategic stories FAILs")
_qa_p2, _qa_c2 = agent.run_qa_checks(
    None, {"business": _three_biz, "everyday": [], "middle_east": []},
    {"title": "T"}, [])
check(any(st == "FAIL" and "Section Strategic has 3 stories; limit 2" in m
          for st, m in _qa_c2),
      "P1-2 picks with 3 Strategic stories FAIL even without rendered HTML")
_two_biz = _three_biz[:2]
_html2 = "".join(agent.render_business_card(a, _data2) for a in _two_biz)
_qa_p3, _qa_c3 = agent.run_qa_checks(
    None, {"business": _two_biz, "everyday": [], "middle_east": []},
    {"title": "T"}, [], rendered_html=_html2)
check(not any(st == "FAIL" and "Section Strategic" in m for st, m in _qa_c3),
      "P1-2 2 Strategic stories do not trip the limit")


# ─── Phase 1 / P1-3: word budgets and 950/1,100-word caps ─────────────────
banner("Phase 1 / P1-3 — Word budgets and 950/1,100-word caps (Phase 1b)")
check(agent.WORD_BUDGETS["reading_area_total"] == 1100,
      "P1-3 reading-area FAIL threshold is 1,100 (Phase 1b)")
check(agent.WORD_BUDGETS["reading_area_warn"] == 950,
      "P1-3 reading-area WARN threshold is 950 (Phase 1b)")
check(agent.WORD_BUDGETS["lead"] == 130 and agent.WORD_BUDGETS["strategic"] == 80
      and agent.WORD_BUDGETS["region"] == 80 and agent.WORD_BUDGETS["consumer"] == 60
      and agent.WORD_BUDGETS["take"] == 60 and agent.WORD_BUDGETS["tip"] == 70
      and agent.WORD_BUDGETS["gulf_watch_line"] == 20
      and agent.WORD_BUDGETS["thirty_seconds_row"] == 14
      and agent.WORD_BUDGETS["number_context"] == 15,
      "P1-3 per-block budgets match Phase 1b (take 60, lead 130, strat/region 80, consumer 60, gw 20, tip 70, 30s row 14, number 15)")
_w = "word "
_fx3 = ('<div class="hasan-take">' + _w * 10 + '</div>'
       '<div class="card viral"><div class="card-title">' + _w * 10 + '</div>'
       '<ul class="card-bullets"><li>' + _w * 100 + '</li></ul>'
       '<p class="sources-line">Source: <a href="https://x.com">X &rarr;</a></p></div>'
       '<div class="tip-block">' + _w * 20 + '</div>')
check(agent.count_reading_words(_fx3) == 140,
      "P1-3 count_reading_words counts take+lead+tip and excludes the source line")
import inspect as _insp3
check("word budget" in _insp3.getsource(agent.analyze_article).lower()
      and "130 words" in _insp3.getsource(agent.analyze_article)
      and "80 words" in _insp3.getsource(agent.analyze_article),
      "P1-3 word budgets are in the analyze_article prompt")
check("70 words" in _insp3.getsource(agent.generate_tip_of_week),
      "P1-3 tip prompt caps the tip at 70 words")
def _words_html(n_take, n_lead_body, n_tip):
    return ('<div class="hasan-take">' + _w * n_take + '</div>'
            '<div class="card viral"><div class="card-title">' + _w * 10 + '</div>'
            '<ul class="card-bullets"><li>' + _w * n_lead_body + '</li></ul></div>'
            '<div class="tip-block">' + _w * n_tip + '</div>')
# Phase 1b: a 1,200-word issue FAILs; a 1,000-word issue WARNs (not FAILs).
_qa_p, _qa_c = agent.run_qa_checks(
    None, {"business": [], "everyday": [], "middle_east": []},
    {"title": "T"}, [], rendered_html=_words_html(5, 1180, 5))
check(any(st == "FAIL" and "Reading area has 1200 words; limit 1100" in m for st, m in _qa_c),
      "P1-3 a 1,200-word issue FAILs the reading-area cap")
_qa_p2, _qa_c2 = agent.run_qa_checks(
    None, {"business": [], "everyday": [], "middle_east": []},
    {"title": "T"}, [], rendered_html=_words_html(5, 980, 5))
check(any(st == "WARN" and "Reading area has 1000 words" in m for st, m in _qa_c2)
      and not any(st == "FAIL" and "Reading area" in m for st, m in _qa_c2),
      "P1-3 a 1,000-word issue WARNs (over 950) but does not FAIL")
# A 90-word Strategic story WARNs (headline 10 + body 80 = 90 > 80).
_fx_strat = ('<div class="hasan-take">' + _w * 5 + '</div>'
            '<div class="card viral"><div class="card-title">' + _w * 10 + '</div>'
            '<ul class="card-bullets"><li>' + _w * 10 + '</li></ul></div>'
            '<div class="card strategic"><div class="card-title">' + _w * 10 + '</div>'
            '<ul class="card-bullets"><li>' + _w * 80 + '</li></ul></div>'
            '<div class="tip-block">' + _w * 5 + '</div>')
_qa_p3, _qa_c3 = agent.run_qa_checks(
    None, {"business": [], "everyday": [], "middle_east": []},
    {"title": "T"}, [], rendered_html=_fx_strat)
check(any(st == "WARN" and "Block strategic has 90 words; budget 80" in m
          for st, m in _qa_c3),
      "P1-3 a 90-word Strategic story WARNs against its 80-word budget")


# ─── Phase 1 / P1-4: 30-second summary and number of the week ───────────────
banner("Phase 1 / P1-4 — 30-second summary and number of the week")
def _s4_pairs():
    arts = []
    for i, (title, tag) in enumerate([
            ("OpenAI launches new reasoning model", "Product"),
            ("Anthropic raises funding round", "Funding"),
            ("Microsoft expands AI cloud in Europe", "Enterprise"),
            ("Saudi fund backs AI datacenter", "Gulf"),
            ("UAE launches national AI agent", "Gulf")]):
        a = mk_article(title, f"https://x.com/s{i}")
        d = {"headline": title,
             "why_you_care": ("A $1B shift in what Gulf buyers pay for AI this year"
                              if i == 0 else f"{title} matters for Gulf buyers"),
             "what_happened": f"{title} was announced this week",
             "tag": tag}
        arts.append((a, d))
    return arts

def _s4_valid_json():
    return json.dumps({
        "bullets": [
            {"text": "OpenAI launches new reasoning model", "story_link": "https://x.com/s0"},
            {"text": "Anthropic raises funding round", "story_link": "https://x.com/s1"},
            {"text": "Microsoft expands AI cloud in Europe", "story_link": "https://x.com/s2"},
            {"text": "Saudi fund backs AI datacenter", "story_link": "https://x.com/s3"},
            {"text": "UAE launches national AI agent", "story_link": "https://x.com/s4"}],
        "number": {"figure": "$1B", "context": "at stake in the OpenAI launch",
                   "story_link": "https://x.com/s0"}})

_orig_guarded = agent._guarded_chat
def _fake_guarded_ok(prompt, temperature, model=None):
    return FakeResponse(_s4_valid_json())
agent._guarded_chat = _fake_guarded_ok
try:
    _thirty, _warns = agent.build_thirty_seconds(_s4_pairs())
finally:
    agent._guarded_chat = _orig_guarded
check(_thirty is not None and len(_thirty["bullets"]) == 5,
      "P1-4 valid input builds a 5-bullet 30-second summary")
check(_thirty is not None and _thirty["number"]["figure"] == "$1B",
      "P1-4 number of the week carries the figure from its story")
_stories4 = [{"link": a["link"], "tag": d.get("tag"), "anchor": f"story-{i}"}
             for i, (a, d) in enumerate(_s4_pairs())]
_ts_html = agent.render_thirty_seconds(_thirty, _stories4)
check("This week in 30 seconds" in _ts_html and _ts_html.count('class="ts-row"') == 5,
      "P1-4 valid input renders the 30-second block with 5 rows")
check('href="#story-0"' in _ts_html and "Gulf" in _ts_html,
      "P1-4 30-second rows link to story anchors and carry tag chips")
_num_html = agent.render_number_block(_thirty["number"])
check("Number of the week" in _num_html and "$1B" in _num_html,
      "P1-4 valid input renders the number-of-the-week block")
_fields4 = {a["link"]: d for a, d in _s4_pairs()}
_v4 = agent.validate_thirty_seconds(_thirty, _fields4)
check(all(st == "PASS" for st, _ in _v4),
      "P1-4 a valid summary passes validation")
# Each FAIL condition.
import copy as _copy4
_bad_link = _copy4.deepcopy(_thirty); _bad_link["bullets"][0]["story_link"] = "https://x.com/nowhere"
check(any(st == "FAIL" and "not in the issue" in m for st, m in
          agent.validate_thirty_seconds(_bad_link, _fields4)),
      "P1-4 FAIL when a bullet links to a story not in the issue")
_bad_fig = _copy4.deepcopy(_thirty); _bad_fig["number"]["figure"] = "$999B"
check(any(st == "FAIL" and "figure" in m for st, m in
          agent.validate_thirty_seconds(_bad_fig, _fields4)),
      "P1-4 FAIL when the number figure is not in its story")
_bad_n = _copy4.deepcopy(_thirty); _bad_n["bullets"] = _bad_n["bullets"][:4]
check(any(st == "FAIL" and "expected 5" in m for st, m in
          agent.validate_thirty_seconds(_bad_n, _fields4)),
      "P1-4 FAIL when there are not exactly 5 bullets")
_bad_long = _copy4.deepcopy(_thirty)
_bad_long["bullets"][0]["text"] = "word " * 15
check(any(st == "FAIL" and "14 words" in m for st, m in
          agent.validate_thirty_seconds(_bad_long, _fields4)),
      "P1-4 FAIL when a bullet is over 14 words")
_bad_ctx = _copy4.deepcopy(_thirty); _bad_ctx["number"]["context"] = "word " * 16
check(any(st == "FAIL" and "15 words" in m for st, m in
          agent.validate_thirty_seconds(_bad_ctx, _fields4)),
      "P1-4 FAIL when the number context is over 15 words")
# LLM failure: both blocks are left out, with a WARN — never placeholder text.
def _fake_guarded_boom(prompt, temperature, model=None):
    raise RuntimeError("LLM down")
agent._guarded_chat = _fake_guarded_boom
try:
    _thirty_fail, _warns_fail = agent.build_thirty_seconds(_s4_pairs())
finally:
    agent._guarded_chat = _orig_guarded
check(_thirty_fail is None and any("WARN" in w or "omitted" in w for w in _warns_fail),
      "P1-4 LLM failure leaves both blocks out with a WARN")
check(agent.render_thirty_seconds(None, _stories4) == ""
      and agent.render_number_block(None) == "",
      "P1-4 a missing summary renders nothing (no placeholder text)")


# ─── Phase 1 / P1-5: one-line summaries in Gulf Watch ──────────────────────
banner("Phase 1 / P1-5 — One-line summaries in Gulf Watch")
_gw_ksa = mk_article("Saudi Arabia approves AI research fund",
                     "https://arabnews.com/saudi-ai-fund", source="Arab News",
                     summary="Saudi Arabia approves a new AI research fund in Riyadh.")
_gw_ksa["_gulf_country"] = "KSA"
_gw_uae = mk_article("Dubai opens AI campus for startups",
                     "https://wam.ae/dubai-ai-campus", source="WAM",
                     summary="Dubai opens an AI campus for startups in the UAE.")
_gw_uae["_gulf_country"] = "UAE"
_gw_nosum = mk_article("Riyadh hosts global AI summit",
                       "https://arabnews.com/riyadh-ai-summit", source="Arab News",
                       summary="")
_gw_nosum["_gulf_country"] = "KSA"
_gw_long = mk_article("Abu Dhabi fund invests in AI chips",
                      "https://wam.ae/abudhabi-ai-chips", source="WAM",
                      summary=" ".join(["word"] * 30) + ".")
_gw_long["_gulf_country"] = "UAE"
check(agent.gulf_watch_summary(_gw_ksa) is not None
      and agent._count_words(agent.gulf_watch_summary(_gw_ksa)) <= 25,
      "P1-5 a short source snippet is a valid Gulf Watch summary")
check(agent.gulf_watch_summary(_gw_nosum) is None,
      "P1-5 an item with no summary has no valid summary")
check(agent.gulf_watch_summary(_gw_long) is None,
      "P1-5 a 30-word summary is rejected")
_html_gw = agent.render_middle_east_block([], [_gw_ksa, _gw_uae, _gw_nosum, _gw_long])
check("Saudi Arabia approves AI research fund" in _html_gw
      and "Dubai opens AI campus" in _html_gw,
      "P1-5 valid Gulf Watch items render")
check("Riyadh hosts global AI summit" not in _html_gw
      and "Abu Dhabi fund invests in AI chips" not in _html_gw,
      "P1-5 items without a valid summary are dropped, never shown bare")
check('class="gulf-summary"' in _html_gw
      and "approves a new AI research fund in Riyadh" in _html_gw,
      "P1-5 the summary shows under each Gulf Watch headline")
_qa_p, _qa_c = agent.run_qa_checks(
    None, {"business": [], "everyday": [], "middle_east": [],
           "gulf_watch": [_gw_ksa, _gw_uae, _gw_nosum, _gw_long]},
    {"title": "T"}, [])
check(any(st == "WARN" and "no valid summary" in m for st, m in _qa_c),
      "P1-5 QA warns for Gulf Watch items dropped for lack of a valid summary")
# Rule 4: a "Gulf-wide" item does not count as KSA.
_gw_wide = mk_article("Gulf-wide AI pact signed by six states",
                      "https://x.com/gulfwide", source="WAM",
                      summary="Six Gulf states sign a Gulf-wide AI pact.")
check(agent.classify_gulf_country(_gw_wide) is None,
      "P1-5 a Gulf-wide item classifies as neither KSA nor UAE")


# ─── Phase 1 / P1-6: style sheet and language lint ──────────────────────────
banner("Phase 1 / P1-6 — Style sheet and language lint")
check(agent.STYLE_CASING == {"NVIDIA": "Nvidia", "Open AI": "OpenAI", "Humain": "HUMAIN",
                             "Sdaia": "SDAIA", "Mbzuai": "MBZUAI"},
      "P1-6 style casing map matches the brief")
check(agent.MAX_FIGURES_PER_STORY == 3 and agent.MAX_SAME_ACTION_VERB == 2,
      "P1-6 figure and action-verb caps are 3 and 2")
_fx6 = ('<p>NVIDIA announced a deal. <a href="https://x.com/NVIDIA">NVIDIA</a> '
        'The board said "NVIDIA will rise".</p>')
check(any("NVIDIA" in w and "Nvidia" in w for w in agent.lint_issue(_fx6)),
      "P1-6 casing WARN logged for NVIDIA in text")
_fixed6 = agent._fix_casing(_fx6)
check("Nvidia announced a deal" in _fixed6, "P1-6 casing fixed in text nodes")
check('href="https://x.com/NVIDIA"' in _fixed6,
      "P1-6 casing never changed inside an href")
check('"NVIDIA will rise"' in _fixed6,
      "P1-6 text inside quotation marks is exempt from casing fixes")
check(any("GAAP" in w for w in agent.lint_issue("<p>The GAAP rules changed.</p>")),
      "P1-6 jargon without an explanation WARNs")
check(not any("GAAP" in w for w in agent.lint_issue(
    "<p>The GAAP (generally accepted accounting principles) rules changed.</p>")),
    "P1-6 jargon with a parenthetical explanation does not WARN")
_fx_fig = ('<div class="card strategic"><div class="card-title">H</div>'
           '<p class="card-body">It raised $5B at a $10B valuation, up 20%, '
           'with 3GW of capacity.</p></div>')
check(any("figures" in w for w in agent.lint_issue(_fx_fig)),
      "P1-6 a story with more than 3 figures WARNs")
_fx_year = ('<div class="card strategic"><div class="card-title">H</div>'
            '<p class="card-body">In 2026 it raised $5B, up 20%.</p></div>')
check(not any("figures" in w for w in agent.lint_issue(_fx_year)),
      "P1-6 dates and years do not count as figures")
check(any("affair" in w for w in agent.lint_issue(
    "<p>The affair dominated the news.</p>")),
    "P1-6 personal term WARNs with the quoted sentence")
check(not any("affair" in w for w in agent.lint_issue(
    "<p>The government-affairs team met.</p>")),
    "P1-6 'government-affairs' does not trigger the personal-term rule")
_fx_act = "".join(
    f'<div class="card strategic"><p class="card-action">'
    f'<strong>Leader action:</strong> Ask your team about item {i}.</p></div>'
    for i in range(3))
check(any("ask" in w.lower() for w in agent.lint_issue(_fx_act)),
      "P1-6 more than 2 Leader actions starting with the same word WARNs")
import inspect as _insp6
_src6 = _insp6.getsource(agent.analyze_article)
check("at most 3 figures" in _src6 and "Watch:" in _src6
      and "other than Ask" in _src6,
      "P1-6 style rules are in the analyze_article prompt")


# ─── Phase 1 / P1-7: link domain and typo checks (Hasan Q7) ─────────────────
banner("Phase 1 / P1-7 — Link domain and typo checks (Hasan Q7)")
check(agent.OFFICIAL_DOMAINS == {"thefederalregister.org": "federalregister.gov"},
      "P1-7 official-domain map has thefederalregister.org -> federalregister.gov")
check(agent.URL_TYPO_WORDS.get("novemebr") == "november"
      and agent.URL_TYPO_WORDS.get("goverment") == "government",
      "P1-7 typo map has novemebr -> november, goverment -> government")
def _stub_status_200(url, timeout=6):
    return 200
_fx_m = ('<p><a href="https://thefederalregister.org/documents/2026/01/01/x">Doc</a></p>')
check(any(st == "FAIL" and "federalregister.gov" in m for st, m in
          agent.check_issue_links(_fx_m, status_fn=_stub_status_200)),
      "P1-7 a mirror domain FAILs")
_fx_t = ('<p><a href="https://mediaoffice.ae/en/news/2026/novemebr/18-11/x">Dubai</a></p>')
_w7 = agent.check_issue_links(_fx_t, status_fn=_stub_status_200)
check(any(st == "WARN" and "novemebr" in m for st, m in _w7),
      "P1-7 'novemebr' in a URL WARNs")
check(any("publisher's own URL, leave as is" in m for _, m in _w7),
      "P1-7 a typo URL that returns 200 gets the publisher's-own-URL note")
def _stub_status_403(url, timeout=6):
    return 403
_r403 = agent.check_issue_links('<a href="https://x.com/a">A</a>', status_fn=_stub_status_403)
check(any(st == "WARN" and "bot-gated" in m for st, m in _r403)
      and not any(st == "FAIL" for st, m in _r403),
      "P1-7 403 WARNs bot-gated, never FAILs")
def _stub_status_404(url, timeout=6):
    return 404
check(any(st == "FAIL" for st, m in
          agent.check_issue_links('<a href="https://x.com/a">A</a>', status_fn=_stub_status_404)),
      "P1-7 404 FAILs")
def _stub_status_0(url, timeout=6):
    return 0
check(any(st == "FAIL" for st, m in
          agent.check_issue_links('<a href="https://x.com/a">A</a>', status_fn=_stub_status_0)),
      "P1-7 no connection (000) FAILs")
import urllib.request as _urlreq7
import urllib.error as _urlerr7
class _Resp7:
    def __init__(self, status):
        self.status = status
    def __enter__(self):
        return self
    def __exit__(self, *a):
        return False
_orig_open7 = _urlreq7.urlopen
try:
    _urlreq7.urlopen = lambda req, timeout=6: _Resp7(403)
    check(agent._link_status("https://x.com/a") == 403,
          "P1-7 _link_status returns the HTTP status")
    def _boom7(req, timeout=6):
        raise _urlerr7.URLError("nope")
    _urlreq7.urlopen = _boom7
    check(agent._link_status("https://x.com/a") == 0,
          "P1-7 _link_status returns 0 on no connection")
finally:
    _urlreq7.urlopen = _orig_open7
# Stored #029: the novemebr typo is flagged; thefederalregister.org is NOT
# (already fixed to federalregister.gov — L4 flags it only when present).
_029 = open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "newsletters", "newsletter_2026_11_23.html"),
            encoding="utf-8").read()
_r29 = agent.check_issue_links(_029, status_fn=_stub_status_200)
check(any(st == "WARN" and "novemebr" in m for st, m in _r29),
      "P1-7 #029 flags the novemebr typo")
check(not any("thefederalregister.org" in m for _, m in _r29),
      "P1-7 #029 does not flag thefederalregister.org (already fixed)")
_qa_p7, _qa_c7 = agent.run_qa_checks(
    None, {"business": [], "everyday": [], "middle_east": []},
    {"title": "T"}, [], rendered_html=_fx_m, check_links=True,
    link_status_fn=_stub_status_200)
check(any(st == "FAIL" and "federalregister.gov" in m for st, m in _qa_c7),
      "P1-7 QA flags a mirror domain in rendered HTML")


# ─── Phase 1 / P1-8: archive numbering, bio, docs ──────────────────────────
banner("Phase 1 / P1-8 — Archive numbering, bio, docs")
check(agent.AUTHOR_TAGLINE == "I help the region's biggest brands put AI to work.",
      "P1-8 author tagline matches D2 exactly")
check(all(not str(v).startswith("TODO") for v in agent.SOCIAL_LINKS.values()),
      "P1-8 no SOCIAL_LINKS entry starts with TODO")
check('<meta name="signal:issue" content="{issue_number}">' in agent.HTML_TEMPLATE,
      "P1-8 new issues write a signal:issue meta tag")
import shutil as _sh8
import subprocess as _sp8
_repo8 = os.path.dirname(os.path.abspath(__file__))
with tempfile.TemporaryDirectory() as _td8:
    _sh8.copy(os.path.join(_repo8, "build_index.py"), os.path.join(_td8, "build_index.py"))
    os.makedirs(os.path.join(_td8, "newsletters"))
    def _issue8(name, num, noindex=False, lead="Lead headline"):
        _meta = f'<meta name="signal:issue" content="{num:03d}">'
        _ni = '<meta name="robots" content="noindex">' if noindex else ""
        open(os.path.join(_td8, "newsletters", name), "w", encoding="utf-8").write(
            f'<html><head>{_meta}{_ni}<title>SIGNAL</title></head><body>'
            f'<div class="card viral"><div class="card-title">{lead}</div></div>'
            f'</body></html>')
    _issue8("newsletter_2026_11_23.html", 29, lead="Nvidia doubles revenue")
    _issue8("newsletter_2026_11_16.html", 28, lead="Anthropic raises funds")
    _issue8("newsletter_2026_11_09.html", 27, lead="Older lead")
    _issue8("newsletter_2026_11_08.html", 27, noindex=True, lead="Duplicate lead")
    r = _sp8.run([sys.executable, "build_index.py"], capture_output=True, text=True, cwd=_td8)
    _idx8 = open(os.path.join(_td8, "index.html"), encoding="utf-8").read()
    check(r.returncode == 0 and _idx8.count("ISSUE #027") == 1,
          "P1-8 build_index lists each issue number once")
    check("Duplicate lead" not in _idx8 and "Older lead" in _idx8,
          "P1-8 build_index skips noindex files")
    check("Nvidia doubles revenue" in _idx8 and "Anthropic raises funds" in _idx8,
          "P1-8 build_index shows each issue with its lead headline")
_repo8_news = os.path.join(_repo8, "newsletters")
_029_html = open(os.path.join(_repo8_news, "newsletter_2026_11_23.html"),
                 encoding="utf-8").read()
check('<meta name="signal:issue" content="029">' in _029_html,
      "P1-8 the real #029 file carries the signal:issue tag")
_dup_html = open(os.path.join(_repo8_news, "newsletter_2026_05_03.html"),
                 encoding="utf-8").read()
check('content="noindex"' in _dup_html
      and "newsletter_2026_05_11.html" in _dup_html,
      "P1-8 a duplicate file has noindex and a canonical link to the real issue")
check(not os.path.exists(os.path.join(_repo8, "CHANHELOG.md")),
      "P1-8 CHANHELOG.md is deleted")
_readme8 = open(os.path.join(_repo8, "README.md"), encoding="utf-8").read()
check("17:00 GST" in _readme8 and "08:00 GST" in _readme8
      and "TOP_BUSINESS" in _readme8,
      "P1-8 README states the review-bundle and issue times")


# ─── Phase 1 / P1-9: voice rules and Gulf lens ─────────────────────────────────
banner("Phase 1 / P1-9 — Voice rules and Gulf lens")
import inspect as _insp9
_src9 = _insp9.getsource(agent.analyze_article)
check("Vary sentence length" in _src9
      and "Never write three short sentences in a row" in _src9
      and "Use plain words a busy executive reads on a phone" in _src9
      and "Don't restate a figure you already gave" in _src9,
      "P1-9 voice rules are in the analyze_article prompt")
check("gulf_lens" in _src9 and "For Gulf buyers" in _src9,
      "P1-9 the prompt asks for a Gulf lens")
check(agent.GULF_ENTITIES == ["HUMAIN", "SDAIA", "PIF", "G42", "DEWA", "MGX",
                              "NEOM", "MBZUAI", "Aramco", "stc", "du", "e&",
                              "ADNOC", "TDRA"],
      "P1-9 Gulf entity list matches the brief")
check(agent.validate_gulf_lens("", "anything") == ("", []),
      "P1-9 an empty lens stays empty")
_good9, _w9 = agent.validate_gulf_lens("For Gulf buyers, cheaper models cut costs",
                                       "Nvidia cuts prices")
check(_good9 != "" and not _w9, "P1-9 a valid lens is kept")
_d9, _w9 = agent.validate_gulf_lens("For Gulf buyers, a $5B deal lands", "text")
check(_d9 == "" and any("figure" in m for _, m in _w9),
      "P1-9 a lens with a digit is dropped")
_d9, _w9 = agent.validate_gulf_lens(" ".join(["word"] * 26), "text")
check(_d9 == "" and any("25 words" in m for _, m in _w9),
      "P1-9 a lens over 25 words is dropped")
_d9, _w9 = agent.validate_gulf_lens("For Gulf buyers, HUMAIN will benefit",
                                    "Nvidia cuts prices")
check(_d9 == "" and any("HUMAIN" in m for _, m in _w9),
      "P1-9 a lens naming an org not in the story is dropped")
_d9, _w9 = agent.validate_gulf_lens("For Gulf buyers, HUMAIN will benefit",
                                    "HUMAIN signs a deal with Nvidia")
check(_d9 != "" and not _w9,
      "P1-9 a lens naming an org in the story is kept")
_art9 = mk_article("Nvidia cuts chip prices", "https://x.com/a", "TechCrunch",
                   "Nvidia cuts prices; HUMAIN signs a deal")
_data9 = {"headline": "Nvidia cuts chip prices",
          "why_you_care": "Cheaper chips mean lower costs",
          "what_happened": "Prices fall", "leader_action": "Watch prices",
          "gulf_lens": "For Gulf buyers, cheaper models cut costs"}
check("for Gulf buyers, cheaper models cut costs"
      in agent.render_business_card(_art9, _data9)
      and "Gulf lens:" not in agent.render_business_card(_art9, _data9),
      "P1-9 a valid lens folds into the So what line (Phase 1b)")
_data9b = dict(_data9, gulf_lens="For Gulf buyers, a $5B deal lands")
check("Gulf lens:" not in agent.render_business_card(_art9, _data9b),
      "P1-9 a breaking lens renders nothing")
_me9 = agent.render_middle_east_block(
    [(_art9, {"headline": "H", "tldr": "T",
              "gulf_lens": "For Gulf buyers, cheaper models cut costs"})])
check("Gulf lens:" not in _me9,
      "P1-9 From the Region stories get no Gulf lens line")
_e9 = agent.build_email_html("#001", "Mon, 30 Nov 2026",
                             biz_pairs=[(_art9, _data9)], tip={"title": "T"})
check("for Gulf buyers, cheaper models cut costs" in _e9,
      "P1-9 the email card folds the Gulf lens into So what (Phase 1b)")
_qa_p9, _qa_c9 = agent.run_qa_checks(
    None, {"business": [_art9], "everyday": [], "middle_east": []},
    {"title": "T"}, [], analysis_pairs=[(_art9, _data9b)])
check(any(st == "WARN" and "Gulf lens dropped" in m for st, m in _qa_c9),
      "P1-9 QA warns when a lens is dropped")


# ─── Phase 1 / P1-10: design tokens and typography ─────────────────────────────
banner("Phase 1 / P1-10 — Design tokens and typography")
import re as _re10
_style10 = agent.HTML_TEMPLATE.split("<style>")[1].split("</style>")[0]
_root10 = _re10.search(r":root\s*\{([^}]*)\}", _style10).group(1)
for _tok, _val in [("--sg-bg", "#FFFFFF"), ("--sg-surface", "#F3F6FB"),
                   ("--sg-text", "#111827"), ("--sg-muted", "#4A5468"),
                   ("--sg-accent", "#0E7490"), ("--sg-decor", "#00D4FF")]:
    check(f"{_tok}: {_val}" in _root10, f"P1-10 token {_tok} is {_val} (D11 light)")
_rest10 = _style10.replace(_root10, "")
# The brief allows hex in the dark-mode token definitions too (P1-12).
_dark10 = _re10.search(r"@media \(prefers-color-scheme: dark\)\s*\{[^}]*:root\s*\{([^}]*)\}",
                       _style10)
if _dark10:
    _rest10 = _rest10.replace(_dark10.group(1), "")
check(_re10.search(r"#[0-9a-fA-F]{3,8}\b", _rest10) is None,
      "P1-10 no hex colour outside the :root token block")
_vars10 = set(_re10.findall(r"var\(--([a-z0-9-]+)\)", _style10))
check(_vars10 and all(v.startswith("sg-") for v in _vars10),
      "P1-10 every var() in the template is an --sg-* token")
_blocks10 = _style10.split("}")
_mono10 = sum(1 for b in _blocks10 if "JetBrains Mono" in b)
check(_mono10 <= 3, f"P1-10 JetBrains Mono in {_mono10} rule block(s) (max 3)")
check("font-size: 17px" in _style10,
      "P1-10 body type is 17px on mobile (D13)")
check("min-width: 601px" in _style10 and "font-size: 18px" in _style10,
      "P1-10 body type is 18px on desktop (D13)")
check("max-width: 640px" in _style10,
      "P1-10 content max width is 640px (D13)")
check('rel="preconnect" href="https://fonts.googleapis.com"' in agent.HTML_TEMPLATE
      and "display=swap" in agent.HTML_TEMPLATE,
      "P1-10 font preconnects and display=swap are present")


# ─── Phase 1 / P1-11: story cards, reading time, section nav ───────────────────
banner("Phase 1 / P1-11 — Story cards, reading time, section nav")
check(agent.TOPIC_TAGS == ["Funding", "Regulation", "Infrastructure", "Product",
                           "Enterprise", "Gulf", "Research"],
      "P1-11 topic tags are the D10 list")
check(agent._validate_tag("Funding") == "Funding"
      and agent._validate_tag("gossip") == "",
      "P1-11 only D10 tags validate; anything else is dropped")
check(agent.reading_time_text(230) == "1-MIN READ"
      and agent.reading_time_text(231) == "2-MIN READ"
      and agent.reading_time_text(0) == "1-MIN READ"
      and agent.reading_time_text(460) == "2-MIN READ",
      "P1-11 reading time is ceil(words / 230), at least 1 min (D12); "
      "#030 audit: uppercase (N-MIN READ)")
check('class="tag-chip tag-gulf"' in agent._tag_chip_html({"tag": "Gulf"})
      and "Gulf" in agent._tag_chip_html({"tag": "Gulf"})
      and 'class="tag-chip"' in agent._tag_chip_html({"tag": "Funding"})
      and "tag-gulf" not in agent._tag_chip_html({"tag": "Funding"})
      and agent._tag_chip_html({"tag": "gossip"}) == "",
      "#030 audit Gulf tag chip uses the tag-gulf class (orange); "
      "other tags do not; invalid tags are dropped")
_src11 = _insp9.getsource(agent.analyze_article)
check('"tag"' in _src11 and "Funding" in _src11,
      "P1-11 analyze_article asks for a D10 tag")
_data11 = dict(_data9, tag="Funding")
_h11 = agent.render_business_card(_art9, _data11)
check("tag-chip" in _h11 and "Funding" in _h11
      and _h11.index("tag-chip") < _h11.index("card-title"),
      "P1-11 a valid tag renders as a chip before the headline")
check("tag-chip" not in agent.render_business_card(_art9, dict(_data9, tag="gossip")),
      "P1-11 an invalid tag renders no chip")
_i11 = [_h11.index(x) for x in ("tag-chip", "card-title", "card-sowhat",
                                "card-bullets", "card-action",
                                "sources-line")]
check(_i11 == sorted(_i11),
      "P1-11 card order: chip, headline, So what, bullets, Do this week, source (Phase 1b)")
check("Read full story" not in _h11,
      "P1-11 no separate 'Read full story' link (Phase 1b)")
check('id="lead"' in agent.HTML_TEMPLATE
      and 'id="strategy"' in agent.HTML_TEMPLATE
      and 'id="region"' in agent.HTML_TEMPLATE
      and 'id="consumer"' in agent.HTML_TEMPLATE,
      "P1-11 section headings carry lead/strategy/region/consumer anchors")
check('id="tip"' in agent.render_tip_block({"title": "T"}),
      "P1-11 the tip block carries the tip anchor")
check("{reading_time}" in agent.HTML_TEMPLATE,
      "P1-11 the masthead shows the reading time")
_style11 = agent.HTML_TEMPLATE.split("<style>")[1].split("</style>")[0]
check("border-left: 3px solid var(--sg-accent)" in _style11
      and "background: var(--sg-surface)" in _style11,
      "P1-11 the Leader action is a callout box (accent border, surface bg)")
_qa_p11, _qa_c11 = agent.run_qa_checks(
    None, {"business": [_art9], "everyday": [], "middle_east": []},
    {"title": "T"}, [], analysis_pairs=[(_art9, dict(_data9, tag="gossip"))])
check(any(st == "WARN" and "Story tag dropped" in m for st, m in _qa_c11),
      "P1-11 QA warns when a tag is dropped")


# ─── Phase 1 / P1-11a: dark header, thesis-first, subscribe placement (design C) ─
banner("Phase 1 / P1-11a — Dark header, thesis-first, subscribe placement (design C)")
_f11a, _r11a = agent._split_first_sentence("AI is now infrastructure. Costs fall fast.")
check(_f11a == "AI is now infrastructure." and _r11a == "Costs fall fast.",
      "P1-11a the take splits on its first sentence")
_t11a = agent.render_take_block("AI is now infrastructure. Costs fall fast.",
                                '<img src="https://x.com/p.jpg" alt="Hasan Jad">')
check('id="take"' in _t11a and "THE WEEK IN ONE LINE" in _t11a,
      "P1-11a the take block has the id and the label")
check(_t11a.index("AI is now infrastructure.") < _t11a.index("Costs fall fast."),
      "P1-11a the take headline is the first sentence, the rest below it")
check('alt="Hasan Jad"' in _t11a
      and "Hasan Jad&#8217;s take" in _t11a,
      "P1-11a the take byline has the headshot and Hasan's take line")
check("\u201c" not in _t11a and "\u201d" not in _t11a,
      "P1-11a no pull quote in curly quotes")
_tpl11a = agent.HTML_TEMPLATE
_order11a = [_tpl11a.index(x) for x in
             ('<header class="site-header">', "{take_block}", "{thirty_seconds_block}",
              "{number_block}", 'id="lead"', "{email_capture_top}",
              'id="strategy"', "{email_capture_bottom}", '<div class="cta-section">')]
check(_order11a == sorted(_order11a),
      "P1-11a web order: header, take, 30 seconds, number, lead, subscribe, rest, closing subscribe, share")
check("Get it every Monday" in _tpl11a and "{signup_url}" in _tpl11a,
      "P1-11a the header links to the signup URL")
check("ISSUE #{issue_number}" in _tpl11a and "{date_short}" in _tpl11a
      and "{reading_time}" in _tpl11a,
      "P1-11a the header meta line is ISSUE #NNN, date, reading time")
check("masthead" not in _tpl11a,
      "P1-11a the old masthead is gone")
_style11a = _tpl11a.split("<style>")[1].split("</style>")[0]
check("--sg-header-accent: #22D3EE" in _style11a
      and "--sg-header-muted: #9AA4B8" in _style11a,
      "P1-11a header tokens are #22D3EE and #9AA4B8")
check("min-height: 44px" in _style11a,
      "P1-11a the header link tap target is at least 44px")
check("font-size: 26px" in _style11a and "line-height: 1.18" in _style11a,
      "P1-11a the take headline is 26px at 1.18 line height")
check("border-top: 1px solid var(--sg-line)" in _style11a,
      "P1-11a the 30-second block has the 1px divider line")
_e11a = agent.build_email_html(
    "#001", "November 30, 2026",
    viral=_art9, viral_data=dict(_data9, tag="Funding"),
    take_text="AI is now infrastructure. Costs fall fast.",
    thirty_seconds={"bullets": [{"text": "Nvidia cuts prices",
                                 "story_link": "https://x.com/a"}],
                    "number": {"figure": "$1B", "context": "at stake",
                               "story_link": "https://x.com/a"}},
    number_of_week={"figure": "$1B", "context": "at stake",
                    "story_link": "https://x.com/a"},
    reading_time="3-min read", tip={"title": "T"},
    story_tags={"https://x.com/a": "Funding"})
check("background:#0b1220" in _e11a,
      "P1-11a the email header is a dark table cell")
_order_e11a = [_e11a.index(x) for x in
               ("SIGN", "THE WEEK IN ONE LINE", "THIS WEEK IN 30 SECONDS",
                "NUMBER OF THE WEEK", "The Lead", "Tip of the week",
                "Forward this to a colleague who should read it.")]
check(_order_e11a == sorted(_order_e11a),
      "P1-11a email order: header, take, 30 seconds, number, lead, tip, forward line")
check("Forwarded this? Subscribe" in _e11a,
      "P1-11a the email ends with the Forwarded-this subscribe link")
check("Subscribe free" not in _e11a,
      "P1-11a the email has no subscribe box before its last section")


# ─── Phase 1 / P1-12: dark mode ──────────────────────────────────────────────────
banner("Phase 1 / P1-12 — Dark mode")
def _lum12(hexcol):
    hexcol = hexcol.lstrip("#")
    r, g, b = (int(hexcol[i:i + 2], 16) / 255 for i in (0, 2, 4))
    def _lin(c):
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = _lin(r), _lin(g), _lin(b)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b
def contrast_ratio(a, b):
    la, lb = _lum12(a), _lum12(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)
check('<meta name="color-scheme" content="light dark">' in agent.HTML_TEMPLATE,
      "P1-12 the color-scheme meta is present")
_style12 = agent.HTML_TEMPLATE.split("<style>")[1].split("</style>")[0]
check("@media (prefers-color-scheme: dark)" in _style12,
      "P1-12 the dark-mode media query exists")
_dark12 = _style12.split("@media (prefers-color-scheme: dark)")[1]
for _tok, _val in [("--sg-bg", "#0B1220"), ("--sg-surface", "#131B2E"),
                   ("--sg-text", "#E6EAF2"), ("--sg-muted", "#9AA4B8"),
                   ("--sg-accent", "#22D3EE")]:
    check(f"{_tok}: {_val}" in _dark12, f"P1-12 dark token {_tok} is {_val} (D11 dark)")
for _fg, _bg, _label in [
        ("#111827", "#FFFFFF", "light text on bg"),
        ("#111827", "#F3F6FB", "light text on surface"),
        ("#4A5468", "#FFFFFF", "light muted on bg"),
        ("#4A5468", "#F3F6FB", "light muted on surface"),
        ("#0E7490", "#FFFFFF", "light accent on bg"),
        ("#E6EAF2", "#0B1220", "dark text on bg"),
        ("#E6EAF2", "#131B2E", "dark text on surface"),
        ("#9AA4B8", "#0B1220", "dark muted on bg"),
        ("#9AA4B8", "#131B2E", "dark muted on surface"),
        ("#22D3EE", "#0B1220", "dark accent on bg")]:
    _r12 = contrast_ratio(_fg, _bg)
    check(_r12 >= 4.5, f"P1-12 {_label} reaches 4.5:1 ({_r12:.2f}:1)")
check("--sg-line:" in _dark12,
      "P1-12 the dark theme redefines the line colour (borders stay visible)")


# ─── Phase 1 / P1-13: email visual parity ───────────────────────────────────────
banner("Phase 1 / P1-13 — Email visual parity")
_e13 = agent.build_email_html(
    "#001", "November 30, 2026",
    viral=_art9, viral_data=dict(_data9, tag="Funding"),
    biz_pairs=[(_art9, dict(_data9, tag="Regulation"))],
    eve_pairs=[(_art9, dict(_data9, tag="Product",
                            tldr="Friendly tldr", in_plain_english="Plain English",
                            what_to_do="Try it today"))],
    take_text="AI is now infrastructure. Costs fall fast.",
    thirty_seconds={"bullets": [{"text": "Nvidia cuts prices",
                                 "story_link": "https://x.com/a"}],
                    "number": {"figure": "$1B", "context": "at stake",
                               "story_link": "https://x.com/a"}},
    number_of_week={"figure": "$1B", "context": "at stake",
                    "story_link": "https://x.com/a"},
    reading_time="3-min read", tip={"title": "T"},
    story_tags={"https://x.com/a": "Funding"})
check(">FUNDING</span>" in _e13 and ">REGULATION</span>" in _e13
      and ">PRODUCT</span>" in _e13,
      "P1-13 email cards show tag chips as inline spans")
check("background:#f3f6fb;border-left:3px solid #0e7490" in _e13,
      "P1-13 the email Leader action is a callout box (surface bg, 3px left border)")
check("font-size:36px" in _e13,
      "P1-13 the email Number figure is 36px bold Arial")
check("THIS WEEK IN 30 SECONDS" in _e13 and "THE WEEK IN ONE LINE" in _e13
      and "3-min read" in _e13,
      "P1-13 the email shows the take, 30-second block and reading time")
check(len(_e13) < 100000,
      f"P1-13 the finished email is under 100KB ({len(_e13)} bytes)")
check("var(--" not in _e13, "P1-13 the email has no var()")
check("display:flex" not in _e13 and "display: flex" not in _e13,
      "P1-13 the email has no flexbox")
check("<style" not in _e13, "P1-13 the email has no <style> block")
check('name="color-scheme"' in _e13 and 'name="supported-color-schemes"' in _e13,
      "P1-13 the email carries the color-scheme metas")
check("max-width:600px" in _e13, "P1-13 the email is 600px max, table layout")


# ─── Phase 1 / P1-14: archive homepage hero, search and filters ────────────────
banner("Phase 1 / P1-14 — Archive homepage hero, search and filters")
check('<meta name="signal:tags" content="{issue_tags}">' in agent.HTML_TEMPLATE,
      "P1-14 new issues write a signal:tags meta tag")
check('<meta name="signal:lead" content="{issue_lead}">' in agent.HTML_TEMPLATE,
      "P1-14 new issues write a signal:lead meta tag")
check(agent._issue_meta_values(
    [(_art9, dict(_data9, tag="Funding")), (_art9, dict(_data9, tag="Gulf"))],
    _art9, _data9) == ("Funding, Gulf", "Nvidia cuts chip prices"),
    "P1-14 issue meta values collect the sorted tags and the lead headline")
import shutil as _sh14
import subprocess as _sp14
_repo14 = os.path.dirname(os.path.abspath(__file__))
with tempfile.TemporaryDirectory() as _td14:
    _sh14.copy(os.path.join(_repo14, "build_index.py"),
               os.path.join(_td14, "build_index.py"))
    os.makedirs(os.path.join(_td14, "newsletters"))
    def _issue14(name, num, tags=None, lead=None, thirty=None, read_time=None):
        _parts = [f'<meta name="signal:issue" content="{num:03d}">']
        if tags:
            _parts.append(f'<meta name="signal:tags" content="{tags}">')
        if lead:
            _parts.append(f'<meta name="signal:lead" content="{lead}">')
        _ts = ""
        if thirty:
            _rows = "".join(
                f'<a class="ts-row" href="#story-{i}"><span class="tag-chip">FUNDING</span> {b}</a>'
                for i, b in enumerate(thirty))
            _ts = f'<div class="thirty-seconds">{_rows}</div>'
        _meta = f'ISSUE #{num:03d} &middot; 30 NOV 2026 &middot; {read_time}' if read_time else ""
        _card = (f'<div class="card viral"><div class="card-title">{lead or "Untitled"}</div></div>'
                 if lead is None else "")
        open(os.path.join(_td14, "newsletters", name), "w", encoding="utf-8").write(
            f'<html><head>{"".join(_parts)}<title>SIGNAL</title></head><body>'
            f'<p class="site-meta">{_meta}</p>{_ts}{_card}</body></html>')
    _issue14("newsletter_2026_11_23.html", 29, tags="Funding,Gulf",
             lead="Nvidia doubles revenue",
             thirty=["Bullet one", "Bullet two", "Bullet three", "Bullet four",
                     "Bullet five"],
             read_time="3-min read")
    _issue14("newsletter_2026_11_16.html", 28, tags="Regulation",
             lead="Anthropic raises funds")
    _issue14("newsletter_2026_11_09.html", 27, lead=None)
    _issue14("newsletter_2026_11_08.html", 27, lead=None)
    # The 2026_11_08 duplicate carries noindex in the P1-8 fixture style.
    _dup14 = open(os.path.join(_td14, "newsletters", "newsletter_2026_11_08.html"),
                  encoding="utf-8").read()
    open(os.path.join(_td14, "newsletters", "newsletter_2026_11_08.html"),
         "w", encoding="utf-8").write(
        _dup14.replace("<title>", '<meta name="robots" content="noindex"><title>'))
    r = _sp14.run([sys.executable, "build_index.py"], capture_output=True, text=True, cwd=_td14)
    _idx14 = open(os.path.join(_td14, "index.html"), encoding="utf-8").read()
    check(r.returncode == 0, "P1-14 build_index runs clean")
    _hero14 = _idx14.split('class="hero"')[1].split("</section>")[0]
    check("newsletter_2026_11_23.html" in _hero14
          and "Nvidia doubles revenue" in _hero14,
          "P1-14 the hero links to the newest real issue with its lead headline")
    check("3-min read" in _hero14, "P1-14 the hero shows the reading time")
    check(_hero14.count("<li>") == 5,
          "P1-14 the hero shows the 5 thirty-second bullets")
    check(_idx14.count("ISSUE #027") == 1,
          "P1-14 each issue is listed once")
    check("Older lead" not in _idx14 and "Untitled" in _idx14,
          "P1-14 an older issue without signal metas falls back to its card title")
    check(_idx14.count('class="tag-chip') == 3,
          "P1-14 tag chips appear for tagged issues only (2 + 1, none for the old issue)")
    check('id="q"' in _idx14 and 'data-filter="Funding"' in _idx14,
          "P1-14 the search box and tag filter chips are above the list")
    _js14 = _idx14.split("<script>")[1].split("</script>")[0]
    check(len(_js14) <= 5120, f"P1-14 the filter script is vanilla and under 5KB ({len(_js14)} bytes)")
    check("Nvidia doubles revenue" in _idx14 and "Anthropic raises funds" in _idx14
          and "Untitled" in _idx14,
          "P1-14 the full list is in the page with no JS run")
    check(_idx14.count('class="cta"') == 1 and "subscribe-strip" not in _idx14,
          "P1-14 the subscribe block appears exactly once")
    check('name="color-scheme"' in _idx14,
          "P1-14 the archive page carries the color-scheme meta")


# ─── Phase 1 / P1-15: accessibility and mobile ──────────────────────────────────
banner("Phase 1 / P1-15 — Accessibility and mobile")
import re as _re15
check('<html lang="en">' in agent.HTML_TEMPLATE, "P1-15 the page declares lang=en")
check(agent.HTML_TEMPLATE.count("<h1") == 1,
      "P1-15 exactly one h1 (SIGNAL + issue)")
check(agent.HTML_TEMPLATE.count("<h2>") == 4
      and "<h2>" in agent.render_tip_block({"title": "T"}),
      "P1-15 one h2 per section (lead, strategy, region, consumer, tip)")
check("<h2>The Viral Lead</h2>" not in _insp9.getsource(agent.generate_newsletter),
      "P1-15 generate adds no second lead heading (the template's id=lead header is the one)")
_h15 = agent.render_business_card(_art9, dict(_data9, tag="Funding"))
check("<h3" in _h15 and "</h3>" in _h15,
      "P1-15 a story headline is an h3")
_me15 = agent.render_middle_east_block([(_art9, {"headline": "H", "tldr": "T"})])
check("<h3" in _me15, "P1-15 a region headline is an h3")
_old_photo15 = agent.AUTHOR_PHOTO_URL
try:
    agent.AUTHOR_PHOTO_URL = "https://x.com/p.jpg"
    _ph15 = agent._author_context()["author_photo_html"]
finally:
    agent.AUTHOR_PHOTO_URL = _old_photo15
check('alt="Hasan Jad"' in _ph15 and 'width="32"' in _ph15
      and 'height="32"' in _ph15,
      "P1-15 the headshot has alt Hasan Jad plus width and height")
_t15 = agent.render_take_block("First sentence. Rest.", _ph15)
check(all("alt=" in _img and "width=" in _img and "height=" in _img
          for _img in _re15.findall(r"<img [^>]*>", _t15)),
      "P1-15 every img has alt, width and height")
_style15 = agent.HTML_TEMPLATE.split("<style>")[1].split("</style>")[0]
for _sel15 in (".header-subscribe", ".email-capture a.ec-button",
               ".cta-section .button", ".share-bar a.share-btn", ".ts-row"):
    _rule15 = [b for b in _style15.split("}") if b.split("{")[0].strip() == _sel15]
    check(_rule15 and "min-height: 44px" in _rule15[0],
          f"P1-15 {_sel15} tap target is at least 44px")
check(_re15.search(r"min-width:\s*[1-9]",
                   _style15.replace("@media (min-width: 601px)", "")) is None,
      "P1-15 no min-width that forces horizontal scrolling at 320px")
check("max-width: 640px" in _style15,
      "P1-15 the content column is max-width based (shrinks to 320px)")

banner("Phase 1 / P1-16 — Standalone QA for finished issues")
import os as _os16
import tempfile as _tempfile16
import subprocess as _subprocess16
sys.path.insert(0, _os16.path.join(_os16.path.dirname(_os16.path.abspath(__file__)), "tools"))
import qa_issue as _qa16

_tmp16 = _tempfile16.mkdtemp()
_valid16 = """<!DOCTYPE html><html lang="en"><head>
<meta name="color-scheme" content="light dark"><style>
.header-subscribe { min-height: 44px; }
.email-capture a.ec-button { min-height: 44px; }
.cta-section .button { min-height: 44px; }
.share-bar a.share-btn { min-height: 44px; }
.ts-row { min-height: 44px; }
</style></head><body>
<header class="site-header"><h1 class="site-wordmark">SIGNAL</h1>
<p class="site-meta">ISSUE #030 · 30 NOV 2026 · 1-MIN READ</p></header>
<div class="take-block" id="take">
<p class="take-label">THE WEEK IN ONE LINE</p>
<p class="take-headline">AI is now infrastructure.</p>
<p class="take-byline"><img src="https://example.com/p.jpg" alt="Hasan Jad" width="32" height="32">Hasan Jad's take</p>
</div>
<div class="thirty-seconds"><a class="ts-row" href="#story-0"><span class="tag-chip">Funding</span> Short bullet</a></div>
<div class="section-header" id="lead"><span class="index">01 //</span><h2>The Lead</h2></div>
<div class="card viral" id="story-0"><span class="tag-chip">Funding</span>
<h3 class="card-title">Nvidia doubles revenue</h3>
<p class="card-sowhat"><strong>So what:</strong> Cheaper chips mean lower costs for everyone.</p>
<ul class="card-bullets"><li>Nvidia reported record revenue this week.</li>
<li>Data Center grew fast.</li></ul>
<p class="card-action"><strong>Do this week:</strong> Watch prices before signing.</p>
<p class="sources-line"><strong>Source:</strong> <a href="https://example.com/">Example &rarr;</a></p></div>
<div class="section-header" id="strategy"><span class="index">02 //</span><h2>Strategic Briefing</h2></div>
<div class="section-header" id="region"><span class="index">03 //</span><h2>From the Region</h2></div>
<div class="section-header" id="consumer"><span class="index">04 //</span><h2>Consumer Signals</h2></div>
<div class="section-header" id="tip"><span class="index">05 //</span><h2>Tip of the Week</h2></div>
<div class="tip-block"><div class="tip-title">Use Projects</div><p class="tip-body">Keep a project per client.</p></div>
</body></html>"""


def _run16(html, name):
    _p16 = _os16.path.join(_tmp16, name)
    open(_p16, "w", encoding="utf-8").write(html)
    return _qa16.check_issue(_p16, link_status_fn=lambda url: 200)


_ok16, _c16 = _run16(_valid16, "valid.html")
check(_ok16 and not any(s == "FAIL" for s, _ in _c16),
      "P1-16 qa_issue.py passes a valid finished issue")
# Phase 1d: the CLI test stubs the link checks (SIGNAL_QA_STUB_LINKS=1)
# so it does not need the internet — it mocks the HTTP layer the link
# checker uses (agent._link_status) and still asserts exit 0 on a valid
# issue.
_env16 = dict(_os16.environ)
_env16["SIGNAL_QA_STUB_LINKS"] = "1"
_r16 = _subprocess16.run([sys.executable, "tools/qa_issue.py",
                          _os16.path.join(_tmp16, "valid.html")],
                         capture_output=True, text=True, env=_env16)
check(_r16.returncode == 0,
      "P1-16 qa_issue.py exits 0 on a valid issue")
_strat16 = ('<div class="card strategic"><span class="tag-chip">Funding</span>'
            '<h3 class="card-title">T</h3>'
            '<p class="card-sowhat"><strong>So what:</strong> X</p>'
            '<ul class="card-bullets"><li>Body.</li><li>More body.</li></ul>'
            '<p class="card-action"><strong>Do this week:</strong> Watch this</p>'
            '<p class="sources-line"><strong>Source:</strong> '
            '<a href="https://example.com/b">Example &rarr;</a></p></div>')
_over16 = _valid16.replace('</body>', _strat16 * 3 + '</body>')
_ok16b, _c16b = _run16(_over16, "over.html")
check(not _ok16b and any("Section Strategic has 3 stories; limit 2" in m
                         for s, m in _c16b if s == "FAIL"),
      "P1-16 qa_issue.py FAILs an over-limit section")
check(_subprocess16.run([sys.executable, "tools/qa_issue.py",
                         _os16.path.join(_tmp16, "over.html")],
                        capture_output=True, text=True, env=_env16).returncode == 1,
      "P1-16 qa_issue.py exits 1 on a FAIL")
_ok16c, _c16c = _qa16.check_issue("newsletters/newsletter_2026_11_23.html",
                                  link_status_fn=lambda url: 200)
check(not _ok16c and any("Reading area" in m and "words" in m
                         for s, m in _c16c if s == "FAIL"),
      "P1-16 (Q2) qa_issue.py FAILs #029 for the word cap")
check(any("Section Strategic has 3 stories" in m or
          "Section Consumer has 3 stories" in m or
          "Section Gulf Watch UAE has 3 stories" in m
          for s, m in _c16c if s == "FAIL"),
      "P1-16 (Q2) qa_issue.py FAILs #029 for the story count")
check(any("novemebr" in m for s, m in _c16c if s == "WARN")
      and not any("novemebr" in m for s, m in _c16c if s == "FAIL"),
      "P1-16 (Q2) qa_issue.py WARNs (never FAILs) #029 for novemebr")
_wf16 = open(".github/workflows/qa-issue.yml", encoding="utf-8").read()
check("tools/qa_issue.py" in _wf16 and "newsletters/newsletter_*.html" in _wf16
      and "on:" in _wf16,
      "P1-16 workflow runs qa_issue.py on changed newsletter files")
check("git commit" not in _wf16 and "git push" not in _wf16
      and "--publish" not in _wf16 and "gh " not in _wf16,
      "P1-16 workflow is report only: no commits, no publishing")
_cl16 = open("audit/EDITOR_CHECKLIST.md", encoding="utf-8").read()
check("Write `issues/content_YYYY_MM_DD.json`" in _cl16
      and "python tools/build_issue.py" in _cl16
      and "Fix every FAIL" in _cl16,
      "P1-16 checklist leads with the 5-step content-file workflow")
check("C1." in _cl16 and "L4." in _cl16 and "Reading-area total 1,100" in _cl16,
      "P1-16 checklist keeps the manual C1–C12/L1–L4 steps as an appendix "
      "with the Phase 1b budgets")

banner("Phase 1 / P1-17 — Single builder for hand-finished issues")

# Renderer extensions: fact bullets, Sources line, Region Do this week.
_art17 = {"title": "T", "link": "https://example.com/a", "source": "Example",
          "summary": "Body text."}
_data17 = {"tag": "Funding", "headline": "T headline", "so_what": "Why.",
           "bullets": ["First paragraph here.", "Second paragraph here."],
           "do_this_week": "Do the thing.", "sources": []}
_viral17 = agent.render_viral_block(_art17, _data17)
check(_viral17.count("<li>") == 2
      and "First paragraph here." in _viral17
      and "Second paragraph here." in _viral17,
      "P1-17 two fact bullets render as two list items (Phase 1b)")
_data17b = dict(_data17, sources=[
    {"name": "Reuters", "url": "https://example.com/r"},
    {"name": "Bloomberg", "url": "https://example.com/b"}])
_biz17 = agent.render_business_card(_art17, _data17b)
check('class="sources-line"' in _biz17 and "Sources:" in _biz17
      and 'href="https://example.com/r"' in _biz17
      and 'href="https://example.com/b"' in _biz17,
      "P1-17 a Sources line links every named source")
check('class="sources-line"' in agent.render_business_card(_art17, _data17)
      and "Source:" in agent.render_business_card(_art17, _data17)
      and 'href="https://example.com/a"'
      in agent.render_business_card(_art17, _data17),
      "P1-17 a story with no named sources falls back to its article link as the Source line (Phase 1b)")
check("Reuters" not in agent._strip_source_lines(_biz17),
      "P1-17 the Sources line is excluded from word counts")
_me17 = agent.render_middle_east_block(
    [({"title": "H", "link": "https://example.com/m", "source": "Example",
       "summary": "S."},
      {"headline": "H", "so_what": "Why it matters.",
       "bullets": ["One fact here.", "Two facts here."],
       "do_this_week": "Do X", "sources": []})], [])
check('class="card-action"' in _me17 and "Do X" in _me17,
      "P1-17 a Region item renders its Do this week as .card-action (Phase 1b)")
check('class="card-action"' not in agent.render_middle_east_block(
    [({"title": "H", "link": "https://example.com/m", "source": "Example",
       "summary": "S."},
      {"headline": "H", "so_what": "Why it matters.",
       "bullets": ["One fact here.", "Two facts here."],
       "do_this_week": "", "sources": []})], []),
      "P1-17 a Region item with no Do this week renders no .card-action (Phase 1b)")
_eve17 = agent.render_everyday_card(
    _art17, {"tag": "Product", "headline": "H", "tldr": "",
             "in_plain_english": "Plain English here.", "why_you_care": "Why.",
             "what_to_do": "Try it.", "gulf_lens": "", "sources": []})
check("card-tldr" not in _eve17 and "Plain English here." in _eve17,
      "P1-17 an everyday card skips an empty tldr line")
try:
    _es17 = agent._email_card(
        "H", [("So what", "W")], link="https://example.com/a", source="Example",
        sources=[{"name": "Reuters", "url": "https://example.com/r"},
                 {"name": "Bloomberg", "url": "https://example.com/b"}])
    check("Sources:" in _es17 and "https://example.com/r" in _es17
          and "https://example.com/b" in _es17,
          "P1-17 the email card renders a Sources line")
except TypeError:
    check(False, "P1-17 the email card renders a Sources line")
_email17 = agent.build_email_html(
    "029", "2026-11-23",
    me_items=[({"title": "H", "link": "https://example.com/m", "source": "Example",
                "summary": "S."},
               {"headline": "H", "so_what": "Why it matters.",
                "bullets": ["One fact here.", "Two facts here."],
                "do_this_week": "Do X", "sources": []})])
check("Do this week" in _email17 and "Do X" in _email17,
      "P1-17 the email Region card carries the Do this week action (Phase 1b)")
check("def _share_bar_html" in _insp9.getsource(agent)
      and "def _email_capture_html" in _insp9.getsource(agent),
      "P1-17 share bar and email capture are shared helpers, not copied HTML")

# Builder: schema, QA gate, rebuilt #029.
sys.path.insert(0, _os16.path.join(_os16.path.dirname(_os16.path.abspath(__file__)), "tools"))
import build_issue as _bi17
_valid17 = {
    "issue_number": "030", "date": "2026-11-30",
    "take": "AI is now infrastructure.",
    "take_approved": True,
    "thirty_seconds": {"bullets": [
        {"text": "Nvidia doubled revenue.", "story_link": "https://example.com/a"},
        {"text": "Anthropic raised record funds.", "story_link": "https://example.com/b"},
        {"text": "Washington rewrote chip rules.", "story_link": "https://example.com/c"},
        {"text": "HUMAIN shipped Arabic voice.", "story_link": "https://example.com/m"},
        {"text": "Neon brings frontier smarts cheaply.", "story_link": "https://example.com/e"}]},
    "number_of_week": {"figure": "$119.5B", "context": "raised by Anthropic in total",
                       "story_link": "https://example.com/b"},
    "lead": {"tag": "Enterprise", "headline": "Nvidia doubled revenue",
             "so_what": "Why.", "bullets": ["Nvidia doubled revenue.",
             "Data Center grew fast."], "do_this_week": "Ask your team.",
             "link": "https://example.com/a",
             "source": "Example", "sources": []},
    "strategic": [
        {"tag": "Funding", "headline": "Anthropic raised $119.5B",
         "so_what": "Why.", "bullets": ["Anthropic raised $119.5B in total.",
         "Shares began trading this week."], "do_this_week": "Check contracts.",
         "link": "https://example.com/b",
         "source": "Example", "sources": []},
        {"tag": "Regulation", "headline": "Washington rewrote chip rules",
         "so_what": "Why.", "bullets": ["Washington rewrote the rules.",
         "Licences now apply more widely."], "do_this_week": "Get legal to re-check.",
         "link": "https://example.com/c",
         "source": "Example", "sources": []}],
    "region": [
        {"tag": "Gulf", "headline": "HUMAIN shipped Arabic voice",
         "so_what": "Why.", "bullets": ["HUMAIN shipped voice AI.",
         "It supports Saudi dialects."], "do_this_week": "Test it.",
         "link": "https://example.com/m",
         "source": "Example", "sources": []}],
    "gulf_watch": {"ksa": [{"title": "SDAIA launches Year of AI",
                            "link": "https://example.com/ksa",
                            "source": "Example",
                            "summary": "SDAIA brings AI to Saudi universities."}],
                   "uae": [{"title": "du launches sovereign AI",
                            "link": "https://example.com/uae",
                            "source": "Example",
                            "summary": "du launched sovereign AI for the UAE."}]},
    "consumer": [
        {"tag": "Product", "headline": "Neon brings frontier smarts cheaply",
         "so_what": "Why.", "bullets": ["Neon is fast and cheap.",
         "It launched this week."], "do_this_week": "Benchmark it.",
         "link": "https://example.com/e",
         "source": "Example", "sources": []}],
    "tip": {"title": "Use Projects", "what": "Keep a project per client.",
            "try_this": "Open a project and add a note.",
            "link_url": "https://notebooklm.google.com", "link_label": "NotebookLM"},
}
try:
    _bi17.validate_content(_valid17)
    _schema_ok17 = True
except Exception:
    _schema_ok17 = False
check(_schema_ok17, "P1-17 the schema accepts a valid content file")
_bad17 = dict(_valid17)
del _bad17["take"]
try:
    _bi17.validate_content(_bad17)
    _schema_bad17 = False
except Exception:
    _schema_bad17 = True
check(_schema_bad17, "P1-17 the schema rejects a content file missing a field")
_p17 = _os16.path.join(_tmp16, "content_2026_11_30.json")
open(_p17, "w", encoding="utf-8").write(json.dumps(_valid17))
_web17 = _os16.path.join(_tmp16, "newsletter_2026_11_30.html")
_mail17 = _os16.path.join(_tmp16, "newsletter_2026_11_30_email.html")
try:
    _bi17.build_issue(_p17, _web17, _mail17, link_status_fn=lambda url: 200)
    _built17 = _os16.path.exists(_web17) and _os16.path.exists(_mail17)
except Exception as _e17:
    print(f"    (build error: {_e17})")
    _built17 = False
check(_built17, "P1-17 the builder writes web and email output for valid content")
if _built17:
    _ok17, _c17 = _qa16.check_issue(_web17, link_status_fn=lambda url: 200)
    check(_ok17, "P1-17 the builder output passes qa_issue.py")
    check(not any("Card elements out of order" in m for s, m in _c17
                  if s == "FAIL"),
          "P1-17 the consumer card order check matches the consumer layout")

# Regression tests for bugs P1-17 found in earlier tasks.
check(any(l == "lead" for l, _ in agent._story_block_texts(
    agent.render_viral_block(_art17, _data17, anchor="story-0"))),
      "P1-17 word-count blocks find anchored story cards (P1-4 anchors)")
check(not any("fonts.googleapis.com" in m for _, m in
              agent.check_issue_links(
                  '<link rel="preconnect" href="https://fonts.googleapis.com">'
                  '<a href="https://example.com/">x</a>',
                  status_fn=lambda u: 404 if "fonts.g" in u else 200)),
      "P1-17 the link checker skips <link> tags (font preconnects)")
_big17 = json.loads(json.dumps(_valid17))
_big17["lead"]["bullets"] = ["Word. " * 400] * 4
_p17b = _os16.path.join(_tmp16, "content_big.json")
open(_p17b, "w", encoding="utf-8").write(json.dumps(_big17))
_web17b = _os16.path.join(_tmp16, "big.html")
_raised17 = False
try:
    _bi17.build_issue(_p17b, _web17b, _mail17 + ".big",
                      link_status_fn=lambda url: 200)
except SystemExit:
    _raised17 = True
check(_raised17 and not _os16.path.exists(_web17b),
      "P1-17 the builder refuses to write on a QA FAIL")
if (_os16.path.exists("issues/content_2026_11_23.json")
        and _os16.path.exists("audit/029_rebuilt.html")):
    _ok17c, _c17c = _qa16.check_issue("audit/029_rebuilt.html",
                                      link_status_fn=lambda url: 200)
    check(_ok17c and not any(s == "FAIL" for s, _ in _c17c),
          "P1-17 the rebuilt #029 passes qa_issue.py")

banner("Phase 1 / Stage 4 — verification-found fix: escaped take placeholder")
# _check_rendered_layout looked for the RAW placeholder string, but the take
# is HTML-escaped by render_take_block (R7), so the check failed on every
# render since P1-11a. The check must accept the escaped form too.
_web17f = agent.render_take_block(agent.HASAN_TAKE_PLACEHOLDER, "")
_mail17f = agent.build_email_html("030", "2026-11-30",
                                  take_text=agent.HASAN_TAKE_PLACEHOLDER)
_lay17f = agent._check_rendered_layout(_web17f, _mail17f)
check(any(s == "PASS" and "HASAN'S TAKE" in m and "web" in m
          for s, m in _lay17f),
      "Stage 4 the layout check accepts the escaped take placeholder (web)")
check(any(s == "PASS" and "HASAN'S TAKE" in m and "email" in m
          for s, m in _lay17f),
      "Stage 4 the layout check accepts the escaped take placeholder (email)")


# ─── Phase 1b — Five-part story format, tighter budgets, mobile fixes ────────
banner("Phase 1b — Five-part story format, tighter budgets, mobile fixes")

def _try1b(name, *a, **k):
    """Call a Phase 1b function if it exists yet; None otherwise (so the
    new tests FAIL cleanly before the fix instead of crashing the suite)."""
    fn = getattr(agent, name, None)
    if fn is None:
        return None
    try:
        return fn(*a, **k)
    except Exception:
        return None

def _css1b(style, selector):
    """The CSS rule body for `selector`, or "" when the selector is absent."""
    parts = style.split(selector)
    if len(parts) < 2:
        return ""
    return parts[1].split("}")[0]

# B: new word budgets (replace the P1-3 budgets and the D5 1,400/1,200 thresholds).
check(agent.WORD_BUDGETS == {"take": 60, "thirty_seconds_row": 14,
                             "number_context": 15, "lead": 130,
                             "strategic": 80, "region": 80, "consumer": 60,
                             "gulf_watch_line": 20, "tip": 70,
                             "reading_area_total": 1100,
                             "reading_area_warn": 950},
      "Phase 1b WORD_BUDGETS are take 60, 30s row 14, number ctx 15, lead 130, "
      "strat/region 80, consumer 60, gw 20, tip 70, area 1100/950")
# A 1,200-word issue FAILs; a 1,000-word issue WARNs (over 950) but does not FAIL.
_qa_1b, _qc_1b = agent.run_qa_checks(
    None, {"business": [], "everyday": [], "middle_east": []},
    {"title": "T"}, [], rendered_html=_words_html(5, 1180, 5))
check(any(st == "FAIL" and "Reading area has 1200 words; limit 1100" in m
          for st, m in _qc_1b),
      "Phase 1b a 1,200-word issue FAILs the 1,100-word reading-area cap")
_qa_1b2, _qc_1b2 = agent.run_qa_checks(
    None, {"business": [], "everyday": [], "middle_east": []},
    {"title": "T"}, [], rendered_html=_words_html(5, 980, 5))
check(any(st == "WARN" and "Reading area has 1000 words" in m for st, m in _qc_1b2)
      and not any(st == "FAIL" and "Reading area" in m for st, m in _qc_1b2),
      "Phase 1b a 1,000-word issue WARNs (over 950) but does not FAIL")
# A 90-word Strategic story WARNs against its 80-word budget (headline 10 + body 80).
_fx_1b_strat = ('<div class="hasan-take">' + _w * 5 + '</div>'
               '<div class="card viral"><div class="card-title">' + _w * 10 + '</div>'
               '<p class="card-body">' + _w * 10 + '</p></div>'
               '<div class="card strategic"><div class="card-title">' + _w * 10 + '</div>'
               '<p class="card-body">' + _w * 80 + '</p></div>'
               '<div class="tip-block">' + _w * 5 + '</div>')
_qa_1b3, _qc_1b3 = agent.run_qa_checks(
    None, {"business": [], "everyday": [], "middle_east": []},
    {"title": "T"}, [], rendered_html=_fx_1b_strat)
check(any(st == "WARN" and "Block strategic has 90 words; budget 80" in m
          for st, m in _qc_1b3),
      "Phase 1b a 90-word Strategic story WARNs against its 80-word budget")

# B: the five-part format validator.
_p1b_good = {"headline": "Nvidia doubles revenue",
             "so_what": "Nvidia lost its founder-CEO and doubled revenue in the same week.",
             "bullets": ["Q3 revenue was $115.8B, up 103% year over year.",
                         "Data Center revenue was $107.6B."],
             "do_this_week": "Ask your team which AI suppliers are still founder-led bets.",
             "tag": "Infrastructure",
             "sources": [{"name": "Nvidia", "url": "https://example.com/n"}]}
_v1b = _try1b("validate_story_format", _p1b_good, _art9, kind="lead")
check(_v1b is not None and all(st == "PASS" for st, _ in _v1b),
      "Phase 1b a valid five-part story passes format validation")
def _fails1b(data, kind="lead", article=None):
    v = _try1b("validate_story_format", data, article or _art9, kind=kind)
    return v if v is not None else []
check(any(st == "FAIL" and "headline" in m.lower() for st, m in _fails1b(
    dict(_p1b_good, headline="One two three four five six seven eight nine ten eleven"))),
    "Phase 1b FAIL when the headline is over 10 words")
check(any(st == "FAIL" and "So what" in m for st, m in _fails1b(
    dict(_p1b_good, so_what="word " * 31))),
    "Phase 1b FAIL when So what is over 30 words")
check(any(st == "FAIL" and "restates" in m for st, m in _fails1b(
    dict(_p1b_good, so_what="Nvidia doubles revenue again."))),
    "Phase 1b FAIL when So what repeats the headline's fact")
check(any(st == "FAIL" and "bullets" in m for st, m in _fails1b(
    dict(_p1b_good, bullets=["Only one bullet here."]))),
    "Phase 1b FAIL when a story has fewer than 2 bullets")
check(any(st == "FAIL" and "bullet" in m.lower() for st, m in _fails1b(
    dict(_p1b_good, bullets=["word " * 19, "Short bullet."]))),
    "Phase 1b FAIL when a bullet is over 18 words")
check(any(st == "FAIL" and "bullets" in m for st, m in _fails1b(
    dict(_p1b_good, bullets=["One.", "Two.", "Three.", "Four.", "Five."]))),
    "Phase 1b FAIL when a Lead has more than 4 bullets")
check(any(st == "FAIL" and "Do this week" in m for st, m in _fails1b(
    dict(_p1b_good, do_this_week="word " * 16))),
    "Phase 1b FAIL when Do this week is over 15 words")
check(any(st == "FAIL" and "figures" in m for st, m in _fails1b(
    dict(_p1b_good, bullets=["$1B and $2B and 3% and 4%.", "Plain bullet."]))),
    "Phase 1b FAIL when a story has more than 3 figures")
check(any(st == "FAIL" and "For Gulf buyers" in m for st, m in _fails1b(
    dict(_p1b_good, so_what="For Gulf buyers, cheaper models cut costs."))),
    "Phase 1b FAIL when a sentence starts with 'For Gulf buyers'")
_art_1b_nosrc = {"title": "T", "link": "", "source": "", "summary": ""}
check(any(st == "FAIL" and "source" in m.lower() for st, m in _fails1b(
    dict(_p1b_good, sources=[]), kind="lead", article=_art_1b_nosrc)),
    "Phase 1b FAIL when a story has no source line")
# The canonicalizer maps the pipeline's legacy fields onto the five parts.
_leg_1b = {"headline": "Nvidia cuts chip prices",
           "why_you_care": "Cheaper chips mean lower costs",
           "what_happened": "Prices fall this week. Demand stays strong.",
           "leader_action": "Watch prices", "gulf_lens": "", "tag": "Enterprise"}
_canon_1b = _try1b("_five_part", _leg_1b, _art9, "business")
check(_canon_1b is not None
      and _canon_1b["so_what"] == "Cheaper chips mean lower costs"
      and _canon_1b["bullets"] == ["Prices fall this week.", "Demand stays strong."]
      and _canon_1b["do_this_week"] == "Watch prices",
      "Phase 1b legacy fields map onto So what / bullets / Do this week")
# A valid Gulf lens folds into So what (one sentence, never starting with
# "For Gulf buyers"), when the combined line stays within 30 words.
_canon_1b_lens = _try1b("_five_part", dict(_leg_1b, gulf_lens="For Gulf buyers, cheaper models cut costs"), _art9, "business")
check(_canon_1b_lens is not None
      and "for Gulf buyers, cheaper models cut costs" in _canon_1b_lens["so_what"]
      and not _canon_1b_lens["so_what"].startswith("For Gulf buyers"),
      "Phase 1b a valid Gulf lens folds into So what mid-sentence")

# B: renderers produce exactly the five parts, in order, with no "Read full story".
def _order1b(html, markers):
    """Marker positions in order, or None when a marker is missing."""
    try:
        pos = [html.index(m) for m in markers]
    except ValueError:
        return None
    return pos
_r1b = agent.render_business_card(_art9, dict(_p1b_good, tag="Infrastructure"))
_i1b = _order1b(_r1b, ("tag-chip", "card-title", "card-sowhat",
                       "card-bullets", "card-action", "sources-line"))
check(_i1b is not None and _i1b == sorted(_i1b) and "So what:" in _r1b
      and "Do this week:" in _r1b and "Source:" in _r1b
      and "Read full story" not in _r1b,
      "Phase 1b business card order: chip, headline, So what, bullets, Do this week, Source")
check("Source:" in _r1b and "Nvidia &rarr;" in _r1b
      and 'href="https://example.com/n"' in _r1b,
      "Phase 1b the source line links the publication with an arrow")
_r1b_lead = agent.render_viral_block(_art9, dict(_p1b_good, tag="Infrastructure"))
check("card-sowhat" in _r1b_lead and "card-bullets" in _r1b_lead
      and "Read full story" not in _r1b_lead,
      "Phase 1b the Lead renders the same five parts")
_r1b_eve = agent.render_everyday_card(
    _art9, {"tag": "Product", "headline": "H", "tldr": "Friendly summary here.",
            "in_plain_english": "Plain English here.", "why_you_care": "Why it matters.",
            "what_to_do": "Try it.", "gulf_lens": "", "sources": []})
_i1b_eve = _order1b(_r1b_eve, ("tag-chip", "card-title", "card-sowhat",
                               "card-bullets", "card-action", "sources-line"))
check(_i1b_eve is not None and _i1b_eve == sorted(_i1b_eve)
      and "Read full story" not in _r1b_eve,
      "Phase 1b the consumer card uses the same five-part order (D9)")
_r1b_me = agent.render_middle_east_block(
    [({"title": "H", "link": "https://example.com/m", "source": "Example",
       "summary": "S."},
      {"headline": "H", "tldr": "Why it matters for the region.",
       "what_happened": "First fact here. Second fact here.",
       "leader_action": "Do X", "sources": []})], [])
check("card-sowhat" in _r1b_me and "card-bullets" in _r1b_me
      and "card-action" in _r1b_me and "Read more" not in _r1b_me
      and "Read full story" not in _r1b_me,
      "Phase 1b a Region item renders the same five parts, no Read-more link")
# The email card renders the same five parts, with the source line as the link.
try:
    _e1b = agent._email_card(
        "H", [("So what", "Why it matters."), ("Do this week", "Try it today.")],
        link="https://example.com/a", source="Example",
        bullets=["First fact here.", "Second fact here."],
        sources=[{"name": "Reuters", "url": "https://example.com/r"}])
except TypeError:
    _e1b = ""
check("So what:" in _e1b and "Do this week:" in _e1b and "Source:" in _e1b
      and "Read full story" not in _e1b and "First fact here." in _e1b,
      "Phase 1b the email card renders So what, bullets, Do this week, Source")

# B: 30-second rows are 14 words max now; the number context is 15.
_bad_1b_ts = _copy4.deepcopy(_thirty)
_bad_1b_ts["bullets"][0]["text"] = "word " * 15
check(any(st == "FAIL" and "14 words" in m for st, m in
          agent.validate_thirty_seconds(_bad_1b_ts, _fields4)),
      "Phase 1b FAIL when a 30-second bullet is over 14 words")
check("14 words or fewer" in _insp9.getsource(agent.build_thirty_seconds),
      "Phase 1b the 30-second builder asks for 14-word bullets")
# Duplication WARN: a figure in more than two story blocks.
_dup_1b = ('<div class="card viral"><h3 class="card-title">A</h3>'
           '<p class="card-bullets"><li>$9B deal lands.</li></p></div>'
           '<div class="card strategic"><h3 class="card-title">B</h3>'
           '<p class="card-bullets"><li>$9B deal lands.</li></p></div>'
           '<div class="card strategic"><h3 class="card-title">C</h3>'
           '<p class="card-bullets"><li>$9B deal lands.</li></p></div>')
_cfmt_1b = _try1b("check_issue_format", _dup_1b)
check(_cfmt_1b is not None
      and any(st == "WARN" and "$9B" in m for st, m in _cfmt_1b),
      "Phase 1b WARN when a figure appears in more than two story blocks")
# Number of the week must not be the figure already in the Lead's 30-second row.
_num_1b = ('<div class="thirty-seconds">'
           '<a class="ts-row" href="#story-0">Lead story with $7B inside.</a></div>'
           '<div class="number-card"><p class="number-figure">$7B</p></div>'
           '<div class="card viral" id="story-0"></div>')
_cfmt_1b2 = _try1b("check_issue_format", _num_1b)
check(_cfmt_1b2 is not None
      and any(st == "WARN" and "$7B" in m for st, m in _cfmt_1b2),
      "Phase 1b WARN when the Number of the week repeats the Lead 30-second figure")

# A1: JetBrains Mono allow-list — only section numbers, the issue/date line,
# tag chips and the mono labels may use it.
_mono_1b = _try1b("mono_allowlist_violations",
                  agent.HTML_TEMPLATE.split("<style>")[1].split("</style>")[0])
check(_mono_1b is not None and _mono_1b == [],
      "Phase 1b V5: the template uses JetBrains Mono only on the allow-list")
_bad_mono_1b = (".card .source-link { font-family: \"JetBrains Mono\", monospace; } "
               ".tag-chip { font-family: \"JetBrains Mono\", monospace; }")
_mono_1b2 = _try1b("mono_allowlist_violations", _bad_mono_1b)
check(_mono_1b2 is not None and ".card .source-link" in _mono_1b2,
      "Phase 1b V5: Mono on a source link is a violation")
check(_mono_1b2 is not None and ".tag-chip" not in _mono_1b2,
      "Phase 1b V5: Mono on a tag chip is allowed")

# A3: link checker — 10s timeout, 1 retry after 3s, FAIL only if both fail.
import inspect as _insp1b
check(_insp1b.signature(agent._link_status).parameters["timeout"].default == 10,
      "Phase 1b the link checker uses a 10-second timeout")
_calls_1b = {"n": 0}
def _flaky_1b(url, timeout=10):
    _calls_1b["n"] += 1
    return 0 if _calls_1b["n"] == 1 else 200
if hasattr(agent, "time") and hasattr(agent, "LINK_CHECK_RETRY_DELAY"):
    _orig_sleep_1b = agent.time.sleep
    agent.time.sleep = lambda s: None
    try:
        agent.LINK_CHECK_RETRY_DELAY = 0
        _r_1b = agent.check_issue_links('<a href="https://x.com/a">A</a>',
                                        status_fn=_flaky_1b)
        check(_calls_1b["n"] == 2 and not any(st == "FAIL" for st, m in _r_1b),
              "Phase 1b retry: first attempt fails, second succeeds, no FAIL")
        _r_1b2 = agent.check_issue_links('<a href="https://x.com/a">A</a>',
                                         status_fn=lambda url, timeout=10: 0)
        check(any(st == "FAIL" for st, m in _r_1b2),
              "Phase 1b double failure: both attempts fail, FAIL")
    finally:
        agent.time.sleep = _orig_sleep_1b
        agent.LINK_CHECK_RETRY_DELAY = 3
else:
    check(False, "Phase 1b retry: first attempt fails, second succeeds, no FAIL")
    check(False, "Phase 1b double failure: both attempts fail, FAIL")

# A2: the dry run makes no live network calls — fixture links are plausible
# news URLs (no httpbin.org), and link resolution is stubbed in dryrun.py.
_dry_src_1b = open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "audit", "dryrun.py"), encoding="utf-8").read()
check("httpbin.org" not in _dry_src_1b,
      "Phase 1b the dry-run fixture has no httpbin.org links")
check("_link_status" in _dry_src_1b and "lambda url" in _dry_src_1b,
      "Phase 1b the dry run stubs link resolution")

# D3: the header meta line parses ISO dates too.
check(agent._date_short_display("2026-11-23") == "23 NOV 2026",
      "Phase 1b the meta line shows 23 NOV 2026 for an ISO date")
check(agent._date_short_display("November 23, 2026") == "23 NOV 2026",
      "Phase 1b the meta line still shows 23 NOV 2026 for a long date")

# D: design fixes in the web template.
_style_1b = agent.HTML_TEMPLATE.split("<style>")[1].split("</style>")[0]
check("radial-gradient" not in _style_1b,
      "Phase 1b D1: no radial background gradients anywhere")
_mob_1b = _style_1b.split("@media (max-width: 600px)")[1].split("@media")[0]
_mob_body_1b = _mob_1b.split("body")[1].split("}")[0]
check("padding: 0" in _mob_body_1b,
      "Phase 1b D1: mobile body padding is 0")
check("border: none" in _mob_1b and "box-shadow: none" in _mob_1b
      and "border-radius: 0" in _mob_1b,
      "Phase 1b D1: mobile .wrap has no border, shadow or radius")
check("margin-left: 20px" in _mob_1b and "margin-right: 20px" in _mob_1b,
      "Phase 1b D1: mobile take / 30-seconds / number-card side margins are 20px")
check("background:" not in _css1b(_style_1b, ".card .card-title")
      and "display: inline-block" not in _css1b(_style_1b, ".card .card-title"),
      "Phase 1b D4: story headlines are plain text, no background box")
check("font-size: 20px" in _css1b(_style_1b, ".card.viral .card-title"),
      "Phase 1b D4: the Lead headline is 20px")
check("font-size: 17px" in _css1b(_style_1b, ".card .card-title"),
      "Phase 1b D4: other story headlines are 17px")
_src_1b = _css1b(_style_1b, ".sources-line")
check("font-size: 12px" in _src_1b and "color: var(--sg-muted)" in _src_1b,
      "Phase 1b D5: the source line is 12px, muted")
_src_a_1b = _css1b(_style_1b, ".sources-line a")
check("text-decoration: none" in _src_a_1b
      and "color: var(--sg-accent)" in _src_a_1b,
      "Phase 1b D5: the source link is accent, no underline")
check("The AI stories that matter, in five minutes flat." in agent.HTML_TEMPLATE
      and "Curated for leaders" in agent.HTML_TEMPLATE
      and "Every Monday" in agent.HTML_TEMPLATE
      and "Dubai 08:00 GST" in agent.HTML_TEMPLATE,
      "Phase 1b D8: the footer carries the tagline and the curated line")
check("--sg-tip-bg" in _style_1b.split("@media (prefers-color-scheme: dark)")[1]
      and "--sg-tip-rule" in _style_1b.split("@media (prefers-color-scheme: dark)")[1],
      "Phase 1b D10: the tip block uses dark tokens in dark mode")
# D2: the byline headshot renders from the repo asset by default.
check(agent.AUTHOR_PHOTO_URL.startswith("https://")
      and "hasan-headshot.jpg" in agent.AUTHOR_PHOTO_URL,
      "Phase 1b D2: the headshot defaults to the repo asset URL")
_ph_1b = agent._author_context()["author_photo_html"]
check('alt="Hasan Jad"' in _ph_1b and 'width="32"' in _ph_1b
      and 'height="32"' in _ph_1b,
      "Phase 1b D2: the byline headshot is 32px round, alt Hasan Jad")
# D6: an empty HASAN'S ANGLE renders nothing; D7: subscribe boxes.
check(agent.HASAN_ANGLE_PLACEHOLDER not in agent.HTML_TEMPLATE,
      "Phase 1b D6: the web template carries no angle placeholder")
check(agent.HASAN_ANGLE_PLACEHOLDER not in
      agent.build_email_html("020", "September 28, 2026",
                             viral=_v, viral_data=_vd),
      "Phase 1b D6: the email renders no angle placeholder when empty")
_cap_1b = agent._email_capture_html()
check("Get SIGNAL every Monday" in _cap_1b and ">Subscribe<" in _cap_1b
      and "ec-sub" not in _cap_1b,
      "Phase 1b D7: subscribe boxes say Get SIGNAL every Monday / Subscribe, no sub-line")
# D3 meta line: the rebuilt #029 carries the real number, date and reading time.
if os.path.exists("audit/029_rebuilt.html"):
    _rb_1b = open("audit/029_rebuilt.html", encoding="utf-8").read()
    check("ISSUE #029" in _rb_1b and "23 NOV 2026" in _rb_1b
          and "-MIN READ" in _rb_1b,
          "Phase 1b D3: the rebuilt #029 meta line is ISSUE #029, 23 NOV 2026, N-MIN READ")
    check('<p class="hasan-angle">' not in _rb_1b and "HASAN'S ANGLE" not in _rb_1b,
          "Phase 1b D6: the rebuilt #029 renders no angle block")
    check("$119.5B" not in _rb_1b and "$93.5B" in _rb_1b,
          "Phase 1b C: the rebuilt #029 uses $93.5B IPO, never $119.5B")

# C: the #029 demo content uses $93.5B IPO everywhere, placement in a bullet.
# (The file's "note" field documents the fix and names the old figure, so
# the everywhere-check scopes to the story fields, not the note.)
_c29_1b = json.load(open("issues/content_2026_11_23.json", encoding="utf-8"))
_c29_str_1b = json.dumps(_c29_1b)
_c29_nonnote_1b = {k: v for k, v in _c29_1b.items() if k != "note"}
check("$119.5B" not in json.dumps(_c29_nonnote_1b) and "$93.5B" in _c29_str_1b,
      "Phase 1b C: the #029 demo uses $93.5B IPO everywhere")
check(_c29_1b["lead"]["tag"] == "Infrastructure",
      "Phase 1b C: the Nvidia story is tagged Infrastructure")
check(any("$26.0B" in b for b in _c29_1b["strategic"][0].get("bullets", [])),
      "Phase 1b C: the private placement (~$26.0B) is in a bullet, not the headline")
# E: the rebuilt #029 passes qa_issue.py and stays within the new budgets.
if os.path.exists("audit/029_rebuilt.html"):
    _ok_1b, _c_1b = _qa16.check_issue("audit/029_rebuilt.html",
                                      link_status_fn=lambda url: 200)
    check(_ok_1b and not any(s == "FAIL" for s, _ in _c_1b),
          "Phase 1b E: the rebuilt #029 passes qa_issue.py")
    _words_1b = agent.count_reading_words(_rb_1b)
    check(_words_1b <= 950,
          f"Phase 1b E: the rebuilt #029 reading area is {_words_1b} words (target <= 950)")


banner("Phase 1c — take_approved gate for the weekly rhythm")
# The take is published only after Hasan approves it in his weekly-rhythm
# reply. The schema requires take_approved (boolean, never defaulting to
# true). A content file missing it is rejected by validation; one with it
# false passes validation but the builder gate refuses to write.
_c1c = json.loads(json.dumps(_valid17))
_c1c["take_approved"] = True
try:
    _bi17.validate_content(_c1c)
    _ok1c = True
except Exception:
    _ok1c = False
check(_ok1c, "Phase 1c the schema accepts a content file with take_approved true")
_c1c_missing = json.loads(json.dumps(_valid17))
del _c1c_missing["take_approved"]
try:
    _bi17.validate_content(_c1c_missing)
    _bad1c = False
except Exception:
    _bad1c = True
check(_bad1c, "Phase 1c the schema rejects a content file missing take_approved")
_c1c_false = json.loads(json.dumps(_valid17))
_c1c_false["take_approved"] = False
try:
    _bi17.validate_content(_c1c_false)
    _ok1c_false = True
except Exception:
    _ok1c_false = False
check(_ok1c_false,
      "Phase 1c the schema accepts take_approved false (the builder gate refuses it)")
_p1c = _os16.path.join(_tmp16, "content_take_unapproved.json")
open(_p1c, "w", encoding="utf-8").write(json.dumps(_c1c_false))
_web1c = _os16.path.join(_tmp16, "unapproved.html")
_mail1c = _os16.path.join(_tmp16, "unapproved_email.html")
_raised1c = False
try:
    _bi17.build_issue(_p1c, _web1c, _mail1c, link_status_fn=lambda url: 200)
except SystemExit:
    _raised1c = True
check(_raised1c and not _os16.path.exists(_web1c)
      and not _os16.path.exists(_mail1c),
      "Phase 1c the builder refuses to write when take_approved is false")
_p1c_ok = _os16.path.join(_tmp16, "content_take_approved.json")
open(_p1c_ok, "w", encoding="utf-8").write(json.dumps(_c1c))
_web1c_ok = _os16.path.join(_tmp16, "approved.html")
_mail1c_ok = _os16.path.join(_tmp16, "approved_email.html")
try:
    _bi17.build_issue(_p1c_ok, _web1c_ok, _mail1c_ok,
                      link_status_fn=lambda url: 200)
    _built1c = _os16.path.exists(_web1c_ok) and _os16.path.exists(_mail1c_ok)
except Exception as _e1c:
    print(f"    (build error: {_e1c})")
    _built1c = False
check(_built1c, "Phase 1c the builder writes when take_approved is true")


banner("Phase 1c part 3 — clearer section headers")
# New headers replace the "NN //" + title + long hairline: a 28x28 number
# tab, a title, a purpose line (<=8 words) and a short accent bar. The
# Gulf section uses the orange accent, sits on a #FFF8F2 band, and its
# Gulf Watch is a plain list (KSA then UAE) after the region cards.
import re as _re1c3
_expected1c3 = [
    ("01", "The Lead", "The one story to know this week"),
    ("02", "Strategy", "Moves that change your AI decisions"),
    ("03", "The Gulf", "What moved in Saudi Arabia and the UAE"),
    ("04", "Consumer", "What your customers will use next"),
    ("05", "Tip of the week", "One thing to try this week"),
]
try:
    _headers1c3 = agent.SECTION_HEADERS
except Exception:
    _headers1c3 = None
check(_headers1c3 is not None and list(_headers1c3) == list(_expected1c3),
      "Phase 1c part 3 SECTION_HEADERS has the five exact names and purpose lines")
for _num, _title, _purpose in (_headers1c3 or []):
    _w1c3 = len(str(_purpose).split())
    check(_w1c3 <= 8,
          f"Phase 1c part 3 purpose line for {_title} is {_w1c3} words (max 8)")
# Build a full issue from the fixture content and check the rendered web
# HTML and email HTML end to end.
_p1c3 = _os16.path.join(_tmp16, "content_030_part3.json")
open(_p1c3, "w", encoding="utf-8").write(json.dumps(_valid17))
_web1c3 = _os16.path.join(_tmp16, "newsletter_030_part3.html")
_mail1c3 = _os16.path.join(_tmp16, "newsletter_030_part3_email.html")
try:
    _bi17.build_issue(_p1c3, _web1c3, _mail1c3,
                      link_status_fn=lambda url: 200)
    _built1c3 = _os16.path.exists(_web1c3) and _os16.path.exists(_mail1c3)
except Exception as _e1c3:
    print(f"    (build error: {_e1c3})")
    _built1c3 = False
check(_built1c3, "Phase 1c part 3 the fixture issue builds (web + email)")
_html1c3 = open(_web1c3, encoding="utf-8").read() if _built1c3 else ""
_mail_html1c3 = open(_mail1c3, encoding="utf-8").read() if _built1c3 else ""
for _num, _title, _purpose in _expected1c3:
    check(f'<span class="section-tab">{_num}</span>' in _html1c3
          and f"<h2>{_title}</h2>" in _html1c3
          and f'<p class="section-purpose">{_purpose}</p>' in _html1c3,
          f"Phase 1c part 3 web header {_num} {_title} has tab, title and purpose line")
check('class="index"' not in _html1c3 and 'class="rule"' not in _html1c3,
      "Phase 1c part 3 the old 'NN //' index and long hairline are gone")
check('class="section-header section-header-gulf"' in _html1c3,
      "Phase 1c part 3 the Gulf header carries the orange section-header-gulf class")
check('class="gulf-band"' in _html1c3,
      "Phase 1c part 3 the Gulf section sits in a gulf-band wrapper")
check('class="card region"' in _html1c3 and 'class="me-item"' not in _html1c3
      and 'class="me-headline"' not in _html1c3 and 'class="me-block"' not in _html1c3,
      "Phase 1c part 3 region stories are normal .card cards; the grey .me-block is gone")
check("Also this week in the Gulf" in _html1c3,
      "Phase 1c part 3 Gulf Watch is titled 'Also this week in the Gulf'")
_ksa1c3 = _html1c3.find("https://example.com/ksa")
_uae1c3 = _html1c3.find("https://example.com/uae")
check(0 < _ksa1c3 < _uae1c3,
      "Phase 1c part 3 Gulf Watch lists KSA items before UAE items")
for _link, _label in (("https://example.com/ksa", "KSA"),
                      ("https://example.com/uae", "UAE")):
    _m1c3 = _re1c3.search(r'<a class="gulf-item"[^>]*href="' + _re1c3.escape(_link) +
                          r'"[^>]*>(.*?)</a>', _html1c3, re.S)
    _ok1c3 = bool(_m1c3 and "gulf-headline" in _m1c3.group(1)
                   and "gulf-summary" in _m1c3.group(1)
                   and "gulf-source" in _m1c3.group(1))
    check(_ok1c3,
          f"Phase 1c part 3 Gulf Watch {_label} item has headline, summary and source")
# CSS tokens: the tab, Gulf tab, band and Gulf accent are tokens, and the
# Gulf tab/bar resolve to #9A3412.
_style1c3 = agent.HTML_TEMPLATE.split("<style>")[1].split("</style>")[0]
_root1c3 = _re1c3.search(r":root\s*\{([^}]*)\}", _style1c3).group(1)
for _tok, _val in [("--sg-tab-bg", "#0B1220"), ("--sg-tab-fg", "#22D3EE"),
                   ("--sg-gulf-tab-bg", "#9A3412"),
                   ("--sg-gulf-tab-fg", "#FFFFFF"),
                   ("--sg-gulf-band", "#FFF8F2"),
                   ("--sg-gulf-accent", "#9A3412")]:
    check(f"{_tok}: {_val}" in _root1c3,
          f"Phase 1c part 3 token {_tok} is {_val}")
_dark1c3 = _style1c3.split("@media (prefers-color-scheme: dark)")[1]
for _tok, _val in [("--sg-tab-bg", "#22D3EE"), ("--sg-tab-fg", "#0B1220"),
                   ("--sg-gulf-tab-bg", "#FDF0E6"),
                   ("--sg-gulf-tab-fg", "#9A3412"),
                   ("--sg-gulf-band", "#1A1410")]:
    check(f"{_tok}: {_val}" in _dark1c3,
          f"Phase 1c part 3 dark token {_tok} is {_val}")
check(".section-header-gulf .section-tab" in _style1c3
      and "var(--sg-gulf-tab-bg)" in _style1c3,
      "Phase 1c part 3 the Gulf tab uses the orange token")
check(".section-header-gulf .section-bar" in _style1c3
      and "var(--sg-gulf-accent)" in _style1c3,
      "Phase 1c part 3 the Gulf accent bar uses the orange token")
check(".section-tab" in agent.MONO_ALLOWLIST,
      "Phase 1c part 3 the number tab is in the JetBrains Mono allow-list")
_mono1c3 = agent.mono_allowlist_violations(_style1c3)
check(_mono1c3 == [],
      f"Phase 1c part 3 no JetBrains Mono outside the allow-list ({_mono1c3})")
# Dark-mode contrast (4.5:1) for every new text/background pair.
for _fg, _bg, _label in [
        ("#22D3EE", "#0B1220", "tab number on tab (light)"),
        ("#FFFFFF", "#9A3412", "Gulf tab number on Gulf tab (light)"),
        ("#111827", "#FFF8F2", "Gulf title on band (light)"),
        ("#4A5468", "#FFF8F2", "Gulf purpose on band (light)"),
        ("#0B1220", "#22D3EE", "tab number on tab (dark)"),
        ("#9A3412", "#FDF0E6", "Gulf tab number on Gulf tab (dark)"),
        ("#E6EAF2", "#1A1410", "Gulf title on band (dark)"),
        ("#9AA4B8", "#1A1410", "Gulf purpose on band (dark)")]:
    _r1c3 = contrast_ratio(_fg, _bg)
    check(_r1c3 >= 4.5,
          f"Phase 1c part 3 contrast {_label} reaches 4.5:1 ({_r1c3:.2f}:1)")
# Email headers: table cells, inline styles, Arial, no var()/flex/<style>.
try:
    _es1c3 = agent._email_section("01", "The Lead",
                                  "The one story to know this week")
    _esg1c3 = agent._email_section("03", "The Gulf",
                                   "What moved in Saudi Arabia and the UAE",
                                   gulf=True)
except Exception:
    _es1c3 = ""
    _esg1c3 = ""
check("28px" in _es1c3 and "background:#0b1220" in _es1c3.replace(" ", "")
      and ">01<" in _es1c3 and "The Lead" in _es1c3
      and "The one story to know this week" in _es1c3,
      "Phase 1c part 3 email header has a 28px tab, title and purpose line")
check("width:32px" in _es1c3.replace(" ", "") and "#0e7490" in _es1c3,
      "Phase 1c part 3 email header has a 32px accent bar")
check("#9a3412" in _esg1c3 and "The Gulf" in _esg1c3,
      "Phase 1c part 3 email Gulf header uses the orange tab and bar")
check("var(" not in _mail_html1c3 and "display:flex" not in _mail_html1c3
      and "<style>" not in _mail_html1c3,
      "Phase 1c part 3 the email has no var(), flex or <style> block")
check("The one story to know this week" in _mail_html1c3
      and "What moved in Saudi Arabia and the UAE" in _mail_html1c3
      and "Also this week in the Gulf" in _mail_html1c3,
      "Phase 1c part 3 the built email carries the purpose lines and Gulf list title")
# V13: the 5th "30 seconds" row bottom at 375x844 must be 820px or less.
# The header changes sit below the 30-seconds block, so this is a guard:
# it must keep passing. Measured on the real #029 demo content.
import os as _os1c3
sys.path.insert(0, _os1c3.path.join(_os1c3.path.dirname(_os1c3.path.abspath(__file__)), "audit"))
try:
    import measure_first_screen as _mfs1c3
    _demo1c3 = json.loads(open("issues/content_2026_11_23.json",
                               encoding="utf-8").read())
    _demo1c3["take_approved"] = True
    _p1c3d = _os16.path.join(_tmp16, "content_029_part3.json")
    open(_p1c3d, "w", encoding="utf-8").write(json.dumps(_demo1c3))
    _web1c3d = _os16.path.join(_tmp16, "newsletter_029_part3.html")
    _mail1c3d = _os16.path.join(_tmp16, "newsletter_029_part3_email.html")
    _bi17.build_issue(_p1c3d, _web1c3d, _mail1c3d,
                      link_status_fn=lambda url: 200)
    _rows1c3, _fifth1c3 = _mfs1c3.measure(path=_web1c3d)
    # qa_issue.py must count the Gulf header's compound class
    # (section-header section-header-gulf) as a section header, so the
    # one-h2-per-section check still passes on a built issue.
    _ok1c3h, _c1c3h = _qa16.check_issue(_web1c3d, link_status_fn=lambda url: 200)
    check(any(s == "PASS" and "One h2 per section" in m for s, m in _c1c3h),
          "Phase 1c part 3 qa_issue.py counts the Gulf header (compound class) as a section header")
except BaseException as _e1c3:
    # SystemExit (the builder refusing to write on a QA FAIL) is a
    # BaseException, not an Exception — catch it so a failed build fails
    # this check instead of killing the whole suite.
    print(f"    (V13 measure error: {_e1c3})")
    _fifth1c3 = None
check(_fifth1c3 is not None and _fifth1c3 <= 820,
      f"Phase 1c part 3 V13 5th 30-seconds row bottom is {_fifth1c3}px at 375x844 (max 820)")

# Phase 1c part 2: the mobile cascade fix. No selector in the mobile
# @media (max-width: 600px) block may also have a base rule (same
# selector, outside any media query) that appears AFTER the mobile block
# in the emitted CSS — same specificity means the later base rule wins
# and keeps desktop margins on phones (real render: 5th 30-seconds row
# bottom 854px at 375x844; must be 820 or less). Parse the final
# rendered CSS from the builder output, not the template source.
def _css_top_rules_1c2(css):
    """Yield (selector, body_start, body_end, rule_end) for each top-level
    rule in `css`. @media blocks are yielded as a single rule (their
    inner rules are NOT yielded); comments are skipped."""
    i, n = 0, len(css)
    while i < n:
        if css.startswith("/*", i):
            _end1c2 = css.find("*/", i + 2)
            i = n if _end1c2 == -1 else _end1c2 + 2
            continue
        if css[i].isspace():
            i += 1
            continue
        _brace1c2 = css.find("{", i)
        if _brace1c2 == -1:
            break
        _sel1c2 = css[i:_brace1c2].strip()
        _depth1c2, _j1c2 = 1, _brace1c2 + 1
        while _j1c2 < n and _depth1c2:
            if css[_j1c2] == "{":
                _depth1c2 += 1
            elif css[_j1c2] == "}":
                _depth1c2 -= 1
            _j1c2 += 1
        yield (_sel1c2, _brace1c2 + 1, _j1c2 - 1, _j1c2)
        i = _j1c2

try:
    _demo1c2 = json.loads(open("issues/content_2026_11_23.json",
                               encoding="utf-8").read())
    _demo1c2["take_approved"] = True
    _p1c2 = _os16.path.join(_tmp16, "content_029_part2.json")
    open(_p1c2, "w", encoding="utf-8").write(json.dumps(_demo1c2))
    _web1c2 = _os16.path.join(_tmp16, "newsletter_029_part2.html")
    _mail1c2 = _os16.path.join(_tmp16, "newsletter_029_part2_email.html")
    _bi17.build_issue(_p1c2, _web1c2, _mail1c2,
                      link_status_fn=lambda url: 200)
    _html1c2 = open(_web1c2, encoding="utf-8").read()
    _css1c2 = _html1c2.split("<style>")[1].split("</style>")[0]
    _rules1c2 = list(_css_top_rules_1c2(_css1c2))
    _mob1c2 = next((r for r in _rules1c2
                    if r[0].startswith("@media (max-width: 600px)")), None)
    _dark1c2 = next((r for r in _rules1c2
                     if r[0].startswith("@media (prefers-color-scheme: dark)")),
                    None)
    _mob_end1c2 = _mob1c2[3] if _mob1c2 else None
    _mob_sel1c2 = set()
    if _mob1c2 is not None:
        _inner1c2 = _css1c2[_mob1c2[1]:_mob1c2[2]]
        for _s1c2, _b1c2, _e1c2, _r1c2 in _css_top_rules_1c2(_inner1c2):
            for _part1c2 in _s1c2.split(","):
                _mob_sel1c2.add(_part1c2.strip())
    _late1c2 = []
    if _mob_end1c2 is not None:
        for _s1c2, _b1c2, _e1c2, _r1c2 in _rules1c2:
            if _r1c2 <= _mob_end1c2 or _s1c2.startswith("@media"):
                continue
            for _part1c2 in _s1c2.split(","):
                if _part1c2.strip() in _mob_sel1c2:
                    _late1c2.append(_part1c2.strip())
    _late1c2 = sorted(set(_late1c2))
except BaseException as _e1c2:
    print(f"    (Phase 1c part 2 CSS-order error: {_e1c2})")
    _late1c2 = None
    _dark1c2 = None
    _mob_end1c2 = None
check(_late1c2 is not None and not _late1c2,
      "Phase 1c part 2 no mobile-block selector has a base rule after the "
      f"mobile block (late base rules: {_late1c2})")
check(_dark1c2 is not None and _mob_end1c2 is not None
      and _dark1c2[3] > _mob_end1c2,
      "Phase 1c part 2 the dark-mode block comes after the mobile block "
      "(CSS order base, mobile, dark mode)")



banner("Phase 1d — Builder draft mode and publish gates")
# Gate (a): no FINAL build without take_approved. Gate (b): no noindex
# removal without a recorded /publish approval. Draft previews carry
# noindex; publish_issue() is the only path that removes it.
import build_issue as _bi1d
import build_index as _bidx1d

def _load1d(path):
    return json.loads(open(path, encoding="utf-8").read())

def _write1d(obj, path):
    open(path, "w", encoding="utf-8").write(json.dumps(obj))

# noindex helpers round-trip.
_h1d = '<html><head>\n<meta charset="UTF-8">\n<title>T</title></head></html>'
_hn1d = _bi1d.inject_noindex(_h1d)
check('content="noindex"' in _hn1d, "Phase 1d inject_noindex adds the robots meta")
check(_bi1d.inject_noindex(_hn1d) == _hn1d, "Phase 1d inject_noindex is idempotent")
check(_bi1d.remove_noindex(_hn1d) == _h1d, "Phase 1d remove_noindex strips the robots meta")

# Gate (a): the final build refuses when take_approved is false.
_tmp1d = tempfile.mkdtemp()
_c1d = _load1d("issues/content_2026_11_30.json")
_c1d["take_approved"] = False
_p1d = os.path.join(_tmp1d, "content.json")
_write1d(_c1d, _p1d)
try:
    _bi1d.build_issue(_p1d, os.path.join(_tmp1d, "w.html"),
                      os.path.join(_tmp1d, "e.html"))
    _refused1d = False
except SystemExit as _e1d:
    _refused1d = int(_e1d.code or 1) == 1
check(_refused1d, "Phase 1d gate (a): final build refuses without take_approved")

# Draft mode bypasses gate (a) but never writes into newsletters/.
try:
    _bi1d.build_issue(_p1d, os.path.join("newsletters", "newsletter_2026_11_30.html"),
                      os.path.join(_tmp1d, "e.html"), draft=True)
    _refused1d_b = False
except SystemExit as _e1d:
    _refused1d_b = int(_e1d.code or 1) == 1
check(_refused1d_b, "Phase 1d draft build refuses to write into newsletters/")

# Draft build succeeds (links stubbed to 200 so it needs no internet)
# and the preview carries noindex.
_w1d = os.path.join(_tmp1d, "draft.html")
_e1d = os.path.join(_tmp1d, "draft_email.html")
try:
    _bi1d.build_issue(_p1d, _w1d, _e1d, link_status_fn=lambda url: 200, draft=True)
    _draft_ok1d = os.path.exists(_w1d) and 'content="noindex"' in open(_w1d, encoding="utf-8").read()
except SystemExit:
    _draft_ok1d = False
check(_draft_ok1d, "Phase 1d draft build succeeds with take_approved false and carries noindex")

# Gate (b): publish refuses without a recorded /publish approval.
_c1d_ok = _load1d("issues/content_2026_11_30.json")
_c1d_ok["take_approved"] = True
_p1d_ok = os.path.join(_tmp1d, "content_ok.json")
_write1d(_c1d_ok, _p1d_ok)
_s1d = {"issue_number": "030", "preview_path": _w1d, "publish_approved": False}
_sp1d = os.path.join(_tmp1d, "state.json")
_write1d(_s1d, _sp1d)
try:
    _bi1d.publish_issue(_p1d_ok, _sp1d, os.path.join(_tmp1d, "pub.html"))
    _refused1d_c = False
except SystemExit as _e1d:
    _refused1d_c = int(_e1d.code or 1) == 1
check(_refused1d_c, "Phase 1d gate (b): publish refuses without publish_approved")

# Publish succeeds when approved, strips noindex, and rebuilds the archive
# (build_index is stubbed here so the test never touches index.html).
_s1d["publish_approved"] = True
_write1d(_s1d, _sp1d)
_orig_bidx1d = _bidx1d.build_index
_bidx_calls1d = []
_bidx1d.build_index = lambda: _bidx_calls1d.append(1)
try:
    _out1d = _bi1d.publish_issue(_p1d_ok, _sp1d, os.path.join(_tmp1d, "pub.html"))
    _pub_ok1d = (os.path.exists(_out1d)
                 and 'content="noindex"' not in open(_out1d, encoding="utf-8").read()
                 and len(_bidx_calls1d) == 1)
except SystemExit:
    _pub_ok1d = False
finally:
    _bidx1d.build_index = _orig_bidx1d
check(_pub_ok1d, "Phase 1d publish with /publish approval strips noindex and rebuilds the archive")


banner("Phase 1d — Distribution kit builder")
# Generalized kit builder (tools/build_kit.py): all channel copy from the
# approved content file only; every limit checked before writing; FAIL
# writes nothing. Kit is Hasan's only email — no other email channel.
import shutil as _shutil1d
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools"))
import build_kit as _bk1d

def _load1d_kit(path):
    return json.loads(open(path, encoding="utf-8").read())

_tmpkit1d = tempfile.mkdtemp(prefix="signal_kit_")
_pvkit1d = os.path.join(_tmpkit1d, "preview", "030")

# Valid content builds: kit written, no fails.
_kit_path1d, _kit_fails1d = _bk1d.build_kit("issues/content_2026_11_30.json", _pvkit1d)
check(_kit_fails1d == [] and _kit_path1d is not None
      and os.path.exists(_kit_path1d),
      "Phase 1d kit builder builds from a valid content JSON with no FAILs")

# Every channel text is within its limit, carries the take headline and a
# UTM link (subject uses the headline excerpt — full headline is 54 chars,
# "SIGNAL #030: " + it would break the 60-char subject limit).
_txt1d = _bk1d.build_texts(_load1d_kit("issues/content_2026_11_30.json"))
_head1d = _bk1d.take_headline(_txt1d["take"])
_subj1d = _bk1d.subject_headline(_head1d, "030")
check(_subj1d == "AI's limits are now set by governments"
      and len(f"SIGNAL #030: {_subj1d}") <= 60,
      "Phase 1d kit subject uses a headline excerpt that fits 60 chars")
_limits1d = [("Kit subject", f"SIGNAL #030: {_subj1d}", 60, len, _subj1d, False),
             ("Kit preview", _txt1d["preview"], 90, len, None, False),
             ("LinkedIn post", _txt1d["linkedin_post"], 1300, len, _head1d, True),
             ("X post", _txt1d["x_post"], 280, _bk1d.x_count, _head1d, True),
             ("Threads post", _txt1d["threads_post"], 500, len, _head1d, True),
             ("WhatsApp message", _txt1d["whatsapp_post"], 400, len, _head1d, True)]
_ok1d = True
for _name1d, _text1d, _lim1d, _cnt1d, _need1d, _utm1d in _limits1d:
    _ok1d = _ok1d and _cnt1d(_text1d) <= _lim1d
    if _need1d is not None:
        _ok1d = _ok1d and _need1d in _text1d
    if _utm1d:
        _ok1d = _ok1d and "utm_campaign=signal-030" in _text1d
check(_ok1d, "Phase 1d kit channel texts are within limits, carry the take "
             "headline and a UTM link")
check(all(_bk1d.x_count(p) <= 280 for p in _txt1d["x_thread"])
      and "utm_campaign=signal-030" in _txt1d["x_thread"][0],
      "Phase 1d kit X thread posts are within 280 X-counted chars, link on post 1")

# Kit HTML: private (noindex), no other email channel mentioned.
_kit_html1d = open(_kit_path1d, encoding="utf-8").read()
check('content="noindex"' in _kit_html1d,
      "Phase 1d kit HTML carries a noindex robots meta")
check("beehiiv" not in _kit_html1d.lower(),
      "Phase 1d kit HTML mentions no other email channel")
check("share-030.png" in _kit_html1d
      and "Share image" in _kit_html1d,
      "Phase 1d kit HTML notes the share image as a checklist item when absent")

# Share image present: the kit shows it.
_shutil1d.copy("preview/030/share-030.png",
               os.path.join(_pvkit1d, "share-030.png"))
_kit_path1d_b, _kit_fails1d_b = _bk1d.build_kit("issues/content_2026_11_30.json", _pvkit1d)
_kit_html1d_b = open(_kit_path1d_b, encoding="utf-8").read()
check(_kit_fails1d_b == [] and '<img src="share-030.png"' in _kit_html1d_b,
      "Phase 1d kit HTML embeds the share image when the file is present")

# Too-long take headline: builder reports FAIL and writes nothing.
_long1d = _load1d_kit("issues/content_2026_11_30.json")
_long1d["take"] = ("Governments everywhere are now setting hard limits on "
                   "artificial intelligence deployment across every sector "
                   "at once without waiting for engineers to catch up.")
_pvlong1d = os.path.join(_tmpkit1d, "preview", "031")
_plong1d = os.path.join(_tmpkit1d, "content_long.json")
open(_plong1d, "w", encoding="utf-8").write(json.dumps(_long1d))
_kit_path1d_c, _kit_fails1d_c = _bk1d.build_kit(_plong1d, _pvlong1d)
check(_kit_path1d_c is None and len(_kit_fails1d_c) > 0
      and not os.path.exists(os.path.join(_pvlong1d, "kit.html")),
      "Phase 1d kit builder FAILs on a too-long take headline and writes nothing")

# --subject-headline override: Hasan's approved short headline for the
# subject when the first sentence cannot be excerpted to fit (the #031
# case: first sentence 60 chars, no commas to drop). The fixture take
# mirrors #031's first sentence so every other channel text still fits.
_ovr1d = _load1d_kit("issues/content_2026_11_30.json")
_ovr1d["take"] = ("The labs that spent the year racing just asked to slow "
                  "down. Anthropic delayed its next model by six weeks and "
                  "OpenAI called for limits on superintelligence.")
_povr1d = os.path.join(_tmpkit1d, "content_override.json")
open(_povr1d, "w", encoding="utf-8").write(json.dumps(_ovr1d))
_pvovr1d = os.path.join(_tmpkit1d, "preview", "031-override")
_kit_path1d_d, _kit_fails1d_d = _bk1d.build_kit(
    _povr1d, _pvovr1d, "The builders hit the brakes")
_txt1d_d = _bk1d.build_texts(_load1d_kit(_povr1d),
                             "The builders hit the brakes")
check(_kit_fails1d_d == [] and _kit_path1d_d is not None
      and os.path.exists(_kit_path1d_d),
      "Phase 1d kit --subject-headline override builds when the take "
      "headline cannot be excerpted to fit")
check(_txt1d_d["subject"] == "SIGNAL #030: The builders hit the brakes"
      and len(_txt1d_d["subject"]) <= 60
      and _txt1d_d["subject_headline"] == "The builders hit the brakes",
      "Phase 1d kit --subject-headline override sets the subject to "
      "Hasan's approved short headline")
_headlong1d = _bk1d.take_headline(_ovr1d["take"])
check(_headlong1d in _txt1d_d["linkedin_post"]
      and _headlong1d in _txt1d_d["x_post"]
      and _headlong1d in _txt1d_d["threads_post"]
      and _headlong1d in _txt1d_d["whatsapp_post"],
      "Phase 1d kit --subject-headline override leaves other channel "
      "texts on the take's first sentence")
# Override that still does not fit: FAILs and writes nothing.
_pvovr2d = os.path.join(_tmpkit1d, "preview", "031-override-long")
_kit_path1d_e, _kit_fails1d_e = _bk1d.build_kit(
    _povr1d, _pvovr2d,
    "A far too long subject headline that will never fit in sixty chars")
check(_kit_path1d_e is None and len(_kit_fails1d_e) > 0
      and not os.path.exists(os.path.join(_pvovr2d, "kit.html")),
      "Phase 1d kit --subject-headline override that does not fit FAILs "
      "and writes nothing")

banner("Phase 1d — Review commands")
# Review commands on the "SIGNAL #NNN - ready for review" issue: only
# hjt-bit may command; /approve (approval 1), /swap, /change, /publish
# (approval 2). Tests call the Python functions directly and stub link
# checks (link_status_fn) and build_index, so nothing touches the network
# or the real index.html.
import signal_commands as _sc_cmd
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools"))

_STUB200_CMD = lambda url: 200

def _pair_cmd(tmp, name):
    """Fresh (content_path, state_path) for one handler test, built from
    issues/content_2026_11_30.json with take_approved False."""
    base = _load1d("issues/content_2026_11_30.json")
    base["take_approved"] = False
    cp = os.path.join(tmp, f"{name}_content.json")
    _write1d(base, cp)
    web = os.path.join(tmp, f"{name}_preview.html")
    email = os.path.join(tmp, f"{name}_email.html")
    _r_story = copy.deepcopy(base["consumer"][0])
    _r_story["headline"] = "Reserve headline: a new AI gadget ships"
    _r_story["link"] = "https://example.com/reserve-consumer"
    _r_story2 = copy.deepcopy(base["consumer"][1])
    _r_story2["headline"] = "Reserve headline: another AI gadget review"
    _r_story2["link"] = "https://example.com/reserve-consumer-2"
    _r_strat = copy.deepcopy(base["strategic"][1])
    _r_strat["headline"] = "Reserve strategic headline"
    _r_strat["link"] = "https://example.com/reserve-strategic"
    _r_lead = copy.deepcopy(base["lead"])
    _r_lead["headline"] = "Reserve lead headline"
    _r_lead["link"] = "https://example.com/reserve-lead"
    _r_ksa = copy.deepcopy(base["gulf_watch"]["ksa"][0])
    _r_ksa["title"] = "Reserve KSA item"
    _r_ksa["link"] = "https://example.com/reserve-ksa"
    _r_uae = copy.deepcopy(base["gulf_watch"]["uae"][0])
    _r_uae["title"] = "Reserve UAE item"
    _r_uae["link"] = "https://example.com/reserve-uae"
    _r_tip = copy.deepcopy(base["tip"])
    _r_tip["title"] = "Reserve tip title"
    state = {
        "issue_number": "030",
        "date": "2026-11-30",
        "content_path": cp,
        "preview_path": web,
        "email_path": email,
        "kit_path": os.path.join(tmp, f"{name}_kit.html"),
        "take_options": [
            {"option": 1, "label": "A",
             "text": "Take option one: governments set the limits.",
             "recommended": False},
            {"option": 2, "label": "B",
             "text": "Take option two: agents are the new customers.",
             "recommended": True},
            {"option": 3, "label": "C",
             "text": "Take option three: chips decide who builds.",
             "recommended": False},
        ],
        "approved_take": None,
        "take_approved": False,
        "publish_approved": False,
        "reserves": {
            "lead": _r_lead,
            "strategic": [_r_strat],
            "region": [copy.deepcopy(base["region"][0])],
            "gulf_watch": {"ksa": [_r_ksa], "uae": [_r_uae]},
            "consumer": [_r_story, _r_story2],
            "tip": _r_tip,
        },
        "flags": ["flag one"],
        "kit_draft_id": None,
        "preview_url": "https://example.com/preview/030",
        "kit_url": "https://example.com/kit/030",
        "review_issue_number": None,
    }
    # The region reserve must not duplicate the live region story's link.
    state["reserves"]["region"][0]["headline"] = "Reserve region headline"
    state["reserves"]["region"][0]["link"] = "https://example.com/reserve-region"
    sp = os.path.join(tmp, f"{name}_state.json")
    _write1d(state, sp)
    return cp, sp

# parse_command: all six commands, case-insensitive, prose tolerated.
check(_sc_cmd.parse_command("/approve") ==
      {"command": "approve", "option": None},
      "Phase 1d parse /approve (recommended)")
check(_sc_cmd.parse_command("/approve 2") ==
      {"command": "approve", "option": 2},
      "Phase 1d parse /approve 2")
check(_sc_cmd.parse_command("/approve 3") ==
      {"command": "approve", "option": 3},
      "Phase 1d parse /approve 3")
check(_sc_cmd.parse_command("/APPROVE 2") ==
      {"command": "approve", "option": 2},
      "Phase 1d parse /APPROVE 2 (case-insensitive)")
check(_sc_cmd.parse_command("/approve My take, word for word.") ==
      {"command": "approve", "option": None,
       "text": "My take, word for word."},
      "Phase 1d parse /approve <text> verbatim")
check(_sc_cmd.parse_command("Looks good!\n/approve 2") ==
      {"command": "approve", "option": 2},
      "Phase 1d parse command on its own line amid prose")
check(_sc_cmd.parse_command("/swap strategic1 2") ==
      {"command": "swap", "slot": "strategic1", "reserve": "2"},
      "Phase 1d parse /swap with a numeric reserve")
check(_sc_cmd.parse_command("/swap consumer1 Nothing earbuds") ==
      {"command": "swap", "slot": "consumer1",
       "reserve": "Nothing earbuds"},
      "Phase 1d parse /swap with a headline-substring reserve")
check(_sc_cmd.parse_command("/change Make the lead punchier") ==
      {"command": "change", "note": "Make the lead punchier"},
      "Phase 1d parse /change with the note verbatim")
check(_sc_cmd.parse_command("/publish") == {"command": "publish"},
      "Phase 1d parse /publish")
# parse_command: malformed input returns None.
for _bad_cmd in ("/approve 9", "/approve 4", "/swap", "/swap strategic1",
                 "/change", "/delete", "just prose, no command", "",
                 "/approval 2", "   "):
    check(_sc_cmd.parse_command(_bad_cmd) is None,
          f"Phase 1d parse returns None for malformed input {_bad_cmd!r}")

# handle_comment: a non-owner is ignored; prose with no command is ignored.
_tmp_cmd = tempfile.mkdtemp()
_cp_cmd, _sp_cmd = _pair_cmd(_tmp_cmd, "ignore")
check(_sc_cmd.handle_comment("someone-else", "/approve", _cp_cmd, _sp_cmd) ==
      {"ignored": True, "reason": "not the owner"},
      "Phase 1d non-owner comment is ignored")
check(_sc_cmd.handle_comment("hjt-bit", "Looks great, thanks!", _cp_cmd,
                            _sp_cmd) ==
      {"ignored": True, "reason": "no command"},
      "Phase 1d prose-only comment from the owner is ignored")

# apply_approve: option 2 sets the take word for word, records approval,
# and rebuilds the FINAL preview (links stubbed to 200).
_cp_cmd, _sp_cmd = _pair_cmd(_tmp_cmd, "approve2")
_comment_cmd = _sc_cmd.apply_approve(_cp_cmd, _sp_cmd, option=2,
                                      link_status_fn=_STUB200_CMD)
_c_cmd = _load1d(_cp_cmd)
_s_cmd = _load1d(_sp_cmd)
check(_c_cmd["take"] == "Take option two: agents are the new customers."
      and _c_cmd["take_approved"] is True
      and _s_cmd["approved_take"] == _c_cmd["take"]
      and _s_cmd["take_approved"] is True,
      "Phase 1d /approve 2 sets take_approved and the take word for word")
check(os.path.exists(_s_cmd["preview_path"])
      and "Take option two: agents are the new customers." in
      open(_s_cmd["preview_path"], encoding="utf-8").read()
      and "https://example.com/preview/030" in _comment_cmd
      and "https://example.com/kit/030" in _comment_cmd,
      "Phase 1d /approve rebuilds the final preview and returns its links")

# apply_approve: bare /approve picks the recommended option; /approve
# <text> uses the text word for word.
_cp_cmd, _sp_cmd = _pair_cmd(_tmp_cmd, "approve_rec")
_sc_cmd.apply_approve(_cp_cmd, _sp_cmd, link_status_fn=_STUB200_CMD)
check(_load1d(_cp_cmd)["take"] ==
      "Take option two: agents are the new customers.",
      "Phase 1d /approve with no argument picks the recommended take")
_cp_cmd, _sp_cmd = _pair_cmd(_tmp_cmd, "approve_text")
_sc_cmd.apply_approve(_cp_cmd, _sp_cmd, text="My exact take, word for word.",
                      link_status_fn=_STUB200_CMD)
check(_load1d(_cp_cmd)["take"] == "My exact take, word for word.",
      "Phase 1d /approve <text> uses the text word for word")

# apply_approve refuses an out-of-range option or empty text, changing nothing.
_cp_cmd, _sp_cmd = _pair_cmd(_tmp_cmd, "approve_bad")
_ref_cmd = _sc_cmd.apply_approve(_cp_cmd, _sp_cmd, option=9,
                                  link_status_fn=_STUB200_CMD)
check("out of range" in _ref_cmd
      and _load1d(_cp_cmd)["take_approved"] is False
      and _load1d(_sp_cmd)["take_approved"] is False,
      "Phase 1d /approve 9 refuses and changes nothing")
_ref_cmd = _sc_cmd.apply_approve(_cp_cmd, _sp_cmd, text="   ",
                                  link_status_fn=_STUB200_CMD)
check("empty take" in _ref_cmd
      and _load1d(_cp_cmd)["take_approved"] is False,
      "Phase 1d /approve with empty text refuses and changes nothing")

# apply_swap: by index and by headline substring; a bad slot, a bad
# reserve, and an ambiguous substring all refuse with nothing changed.
_cp_cmd, _sp_cmd = _pair_cmd(_tmp_cmd, "swap_idx")
_comment_cmd = _sc_cmd.apply_swap(_cp_cmd, _sp_cmd, "consumer1", "1",
                                   link_status_fn=_STUB200_CMD)
check(_load1d(_cp_cmd)["consumer"][0]["headline"] ==
      "Reserve headline: a new AI gadget ships"
      and "Updated preview" in _comment_cmd
      and os.path.exists(_load1d(_sp_cmd)["preview_path"]),
      "Phase 1d /swap consumer1 1 replaces the story and rebuilds the preview")
_cp_cmd, _sp_cmd = _pair_cmd(_tmp_cmd, "swap_sub")
_sc_cmd.apply_swap(_cp_cmd, _sp_cmd, "consumer1", "new AI gadget ships",
                   link_status_fn=_STUB200_CMD)
check(_load1d(_cp_cmd)["consumer"][0]["headline"] ==
      "Reserve headline: a new AI gadget ships",
      "Phase 1d /swap by headline substring replaces the story")
_cp_cmd, _sp_cmd = _pair_cmd(_tmp_cmd, "swap_bad")
_before_cmd = open(_cp_cmd, encoding="utf-8").read()
for _slot_cmd, _res_cmd, _needle_cmd in (
        ("bogus1", "1", "Unknown slot"),
        ("consumer1", "99", "out of range"),
        ("consumer1", "no such headline", "no reserve"),
        ("consumer1", "gadget", "more specific")):
    _ref_cmd = _sc_cmd.apply_swap(_cp_cmd, _sp_cmd, _slot_cmd, _res_cmd,
                                   link_status_fn=_STUB200_CMD)
    check(_needle_cmd in _ref_cmd
          and open(_cp_cmd, encoding="utf-8").read() == _before_cmd,
          f"Phase 1d /swap {_slot_cmd} {_res_cmd} refuses ({_needle_cmd})")

# apply_swap refuses a reserve that would break validation: swapping out
# strategic1 removes the link a 30-second bullet points at.
_cp_cmd, _sp_cmd = _pair_cmd(_tmp_cmd, "swap_val")
_ref_cmd = _sc_cmd.apply_swap(_cp_cmd, _sp_cmd, "strategic1", "1",
                               link_status_fn=_STUB200_CMD)
check("break validation" in _ref_cmd
      and _load1d(_cp_cmd)["strategic"][0]["headline"] ==
      "The BIS rule from #029 is already biting",
      "Phase 1d /swap refuses a reserve that would break validation")

# apply_change records the note and rebuilds the preview.
_cp_cmd, _sp_cmd = _pair_cmd(_tmp_cmd, "change")
_comment_cmd = _sc_cmd.apply_change(_cp_cmd, _sp_cmd,
                                     "Make the lead punchier",
                                     link_status_fn=_STUB200_CMD)
check(_load1d(_sp_cmd)["change_requests"] == ["Make the lead punchier"]
      and "Noted:" in _comment_cmd
      and "Make the lead punchier" in _comment_cmd
      and os.path.exists(_load1d(_sp_cmd)["preview_path"]),
      "Phase 1d /change records the note and rebuilds the preview")

# handle_comment dispatches an owner command end to end.
_cp_cmd, _sp_cmd = _pair_cmd(_tmp_cmd, "dispatch")
_res_cmd = _sc_cmd.handle_comment("hjt-bit", "/approve 2", _cp_cmd, _sp_cmd,
                                  link_status_fn=_STUB200_CMD)
check(_res_cmd.get("ignored") is False
      and "Take approved" in _res_cmd.get("comment", ""),
      "Phase 1d handle_comment dispatches /approve 2 for the owner")

# apply_publish refuses when the take has not been approved.
_cp_cmd, _sp_cmd = _pair_cmd(_tmp_cmd, "pub_no_take")
_pub_cmd = os.path.join(_tmp_cmd, "pub_no_take.html")
_ref_cmd = _sc_cmd.apply_publish(_cp_cmd, _sp_cmd,
                                  link_status_fn=_STUB200_CMD,
                                  web_out=_pub_cmd)
check("take has not been approved" in _ref_cmd
      and _load1d(_sp_cmd)["publish_approved"] is False
      and not os.path.exists(_pub_cmd),
      "Phase 1d /publish refuses when take_approved is false")

# build_issue.publish_issue refuses when publish_approved was never set.
_cp_cmd, _sp_cmd = _pair_cmd(_tmp_cmd, "pub_no_flag")
_c_ok_cmd = _load1d(_cp_cmd)
_c_ok_cmd["take_approved"] = True
_write1d(_c_ok_cmd, _cp_cmd)
try:
    _bi1d.publish_issue(_cp_cmd, _sp_cmd, os.path.join(_tmp_cmd, "pub2.html"))
    _refused_cmd = False
except SystemExit as _e_cmd:
    _refused_cmd = int(_e_cmd.code or 1) == 1
check(_refused_cmd,
      "Phase 1d publish_issue refuses without publish_approved")

# apply_publish succeeds when approved: strips noindex, rebuilds the
# archive (stubbed), and refreshes the Kit draft (fake kit CLI).
_cp_cmd, _sp_cmd = _pair_cmd(_tmp_cmd, "pub_ok")
_sc_cmd.apply_approve(_cp_cmd, _sp_cmd, option=2,
                      link_status_fn=_STUB200_CMD)
_s_cmd = _load1d(_sp_cmd)
_s_cmd["kit_draft_id"] = 111
_write1d(_s_cmd, _sp_cmd)
_kit_calls_cmd = []
def _fake_kit_cmd(args):
    _kit_calls_cmd.append(list(args))
    if args[:2] == ["broadcast", "delete"]:
        return 0, json.dumps({"status": 200, "body": {}}), ""
    return 0, json.dumps({"status": 201,
                          "body": {"broadcast": {"id": 424242}}}), ""
_pub_cmd = os.path.join(_tmp_cmd, "pub_ok.html")
_orig_bidx_cmd = _bidx1d.build_index
_bidx_calls_cmd = []
_bidx1d.build_index = lambda: _bidx_calls_cmd.append(1)
try:
    _comment_cmd = _sc_cmd.apply_publish(
        _cp_cmd, _sp_cmd, link_status_fn=_STUB200_CMD,
        kit_runner=_fake_kit_cmd, web_out=_pub_cmd)
    _pub_ok_cmd = (os.path.exists(_pub_cmd)
                   and 'content="noindex"' not in
                   open(_pub_cmd, encoding="utf-8").read()
                   and len(_bidx_calls_cmd) == 1)
finally:
    _bidx1d.build_index = _orig_bidx_cmd
_s_cmd = _load1d(_sp_cmd)
check(_pub_ok_cmd
      and _s_cmd["publish_approved"] is True
      and _s_cmd["kit_draft_id"] == 424242
      and "live in the archive" in _comment_cmd
      and "pub_ok.html" in _comment_cmd
      and "424242" in _comment_cmd,
      "Phase 1d /publish publishes, strips noindex, and refreshes the Kit draft")
check(_kit_calls_cmd and
      _kit_calls_cmd[0] == ["broadcast", "delete", "--id", "111"]
      and any(c[:2] == ["broadcast", "create-draft"] for c in _kit_calls_cmd),
      "Phase 1d /publish deletes the old Kit draft before creating a new one")

# Phase 1d: when KIT_API_KEY is set (GitHub Actions), _update_kit_draft
# calls the Kit API v4 directly and never shells out to the CLI.
import urllib.request as _urlreq_cmd
import urllib.error as _urlerr_cmd
_api_calls_cmd = []
class _Resp_cmd:
    status = 201
    def __init__(self, body):
        self._body = json.dumps(body).encode("utf-8")
    def read(self):
        return self._body
    def __enter__(self):
        return self
    def __exit__(self, *a):
        return False
def _fake_urlopen_cmd(req, timeout=120):
    _api_calls_cmd.append((req.get_method(), req.full_url))
    if req.get_method() == "DELETE":
        return _Resp_cmd({})
    return _Resp_cmd({"broadcast": {"id": 777001}})
_orig_urlopen_cmd = _urlreq_cmd.urlopen
_urlreq_cmd.urlopen = _fake_urlopen_cmd
_saved_key_cmd = os.environ.get("KIT_API_KEY")
os.environ["KIT_API_KEY"] = "test-kit-key"
_old_id_cmd = _s_cmd.get("kit_draft_id")
def _boom_kit_cmd(args):
    raise AssertionError("CLI runner must not be called when KIT_API_KEY is set")
try:
    _new_id_cmd, _note_cmd = _sc_cmd._update_kit_draft(_s_cmd, _load1d(_cp_cmd),
                                                       kit_runner=_boom_kit_cmd)
finally:
    _urlreq_cmd.urlopen = _orig_urlopen_cmd
    if _saved_key_cmd is None:
        os.environ.pop("KIT_API_KEY", None)
    else:
        os.environ["KIT_API_KEY"] = _saved_key_cmd
check(_new_id_cmd == 777001
      and ("DELETE", f"https://api.kit.com/v4/broadcasts/{_old_id_cmd}") in _api_calls_cmd
      and ("POST", "https://api.kit.com/v4/broadcasts") in _api_calls_cmd,
      "Phase 1d Kit draft refresh uses the Kit API directly when KIT_API_KEY is set")


# Kit draft-id parsing: broadcast.id, bare id, and garbage.
check(_sc_cmd._parse_kit_draft_id(
    json.dumps({"status": 201, "body": {"broadcast": {"id": 424242}}})) == 424242,
    "Phase 1d kit draft id parsed from body.broadcast.id")
check(_sc_cmd._parse_kit_draft_id(
    json.dumps({"status": 201, "body": {"id": 7}})) == 7,
    "Phase 1d kit draft id parsed from body.id")
check(_sc_cmd._parse_kit_draft_id("not json") is None,
      "Phase 1d kit draft id is None for unparseable output")

# Driver: exits 0 and writes the reply when handled, 2 when ignored.
_body_cmd = os.path.join(_tmp_cmd, "body.md")
_out_cmd = os.path.join(_tmp_cmd, "reply.md")
open(_body_cmd, "w", encoding="utf-8").write("/approve 2\n")
_cp_cmd, _sp_cmd = _pair_cmd(_tmp_cmd, "driver")
_orig_handle_cmd = _sc_cmd.handle_comment
_sc_cmd.handle_comment = lambda *a, **k: {"ignored": False,
                                          "comment": "stub reply"}
try:
    _rc_cmd = _sc_cmd.main(["--author", "hjt-bit", "--body-file", _body_cmd,
                            "--content", _cp_cmd, "--state", _sp_cmd,
                            "--comment-out", _out_cmd])
    _driver_ok_cmd = (_rc_cmd == 0
                      and open(_out_cmd, encoding="utf-8").read() == "stub reply")
    _sc_cmd.handle_comment = lambda *a, **k: {"ignored": True,
                                              "reason": "no command"}
    _rc_cmd = _sc_cmd.main(["--author", "hjt-bit", "--body-file", _body_cmd,
                            "--content", _cp_cmd, "--state", _sp_cmd,
                            "--comment-out", _out_cmd])
    _driver_ok_cmd = _driver_ok_cmd and _rc_cmd == 2
finally:
    _sc_cmd.handle_comment = _orig_handle_cmd
check(_driver_ok_cmd,
      "Phase 1d driver exits 0 with a reply when handled, 2 when ignored")


# Phase 1d: the review workflow persists its edits — without a
# commit-and-push step a handled command would have no durable effect
# (the runner checkout is discarded when the job ends).
_wf_cmd = open(".github/workflows/signal-review.yml", encoding="utf-8").read()
check("contents: write" in _wf_cmd
      and "git commit" in _wf_cmd and "git push" in _wf_cmd
      and "review-state.json" in _wf_cmd or "state_path" in _wf_cmd,
      "Phase 1d review workflow commits and pushes its changes back to main")
check("issue_comment" in _wf_cmd
      and "github.event.comment.user.login == 'hjt-bit'" in _wf_cmd
      and "ready for review" in _wf_cmd,
      "Phase 1d review workflow triggers only on hjt-bit comments on a review Issue")

# Phase 1d review fix 2: two commands back to back must compose — the
# second one sees the first one's committed state (no lost update).
# Simulate the serialized runs the concurrency group enforces: run 1
# applies /approve 2 and its files are re-read from disk before run 2
# applies /swap.
_cp2_cmd, _sp2_cmd = _pair_cmd(_tmp_cmd, "backtoback")
_r1_cmd = _sc_cmd.handle_comment("hjt-bit", "/approve 2", _cp2_cmd, _sp2_cmd,
                                 link_status_fn=_STUB200_CMD)
_c_after1_cmd = _load1d(_cp2_cmd)
_s_after1_cmd = _load1d(_sp2_cmd)
_r2_cmd = _sc_cmd.handle_comment("hjt-bit", "/swap consumer1 1", _cp2_cmd,
                                _sp2_cmd, link_status_fn=_STUB200_CMD)
_c_final_cmd = _load1d(_cp2_cmd)
_s_final_cmd = _load1d(_sp2_cmd)
check(_r1_cmd.get("ignored") is False
      and _r2_cmd.get("ignored") is False
      and _c_after1_cmd["take"] == "Take option two: agents are the new customers."
      and _c_final_cmd["take"] == "Take option two: agents are the new customers."
      and _c_final_cmd["consumer"][0]["headline"] ==
      "Reserve headline: a new AI gadget ships"
      and _s_final_cmd["take_approved"] is True,
      "Phase 1d back-to-back /approve 2 then /swap compose: no lost update")

# Phase 1d review fix 2: the review workflow must serialize with the
# weekly workflow (same concurrency group, no cancellation), and its
# commit step must pull --rebase before pushing so a run that follows
# another command's push does not fail on a non-fast-forward push.
_wf_weekly_cmd = open(".github/workflows/weekly-newsletter.yml",
                      encoding="utf-8").read()


def _conc_group_cmd(text):
    _m_cmd = re.search(r"concurrency:\s*\n\s*group:\s*(\S+)", text)
    return _m_cmd.group(1) if _m_cmd else None


check(_conc_group_cmd(_wf_cmd) == "signal-newsletter"
      and _conc_group_cmd(_wf_cmd) == _conc_group_cmd(_wf_weekly_cmd)
      and "cancel-in-progress: false" in _wf_cmd,
      "Phase 1d review workflow shares the weekly concurrency group (signal-newsletter, no cancel)")
_i_commit_cmd = _wf_cmd.find("git commit -m")
_i_pull_cmd = _wf_cmd.find("git pull --rebase")
_i_push_cmd = _wf_cmd.find("git push")
check(_i_pull_cmd != -1
      and _i_commit_cmd != -1 and _i_push_cmd != -1
      and _i_commit_cmd < _i_pull_cmd < _i_push_cmd,
      "Phase 1d review workflow pulls --rebase after commit, before push")

banner("Phase 1d — Weekly orchestrator")
# tools/signal_weekly.py: issue resolution, retry no-op, review-state
# contract, review-Issue body, and the failure-Issue path. No internet
# and no LLM calls: agent pipeline functions, build_issue, build_kit,
# the gh/git runner and the Kit draft are all stubbed with local fixtures.
import signal_weekly as _sw1d

# --- fixtures: one article per slot + spares for reserves ---------------------
def _mk_sw_article(title, link, source="TestSource"):
    art = mk_article(title, link, source=source)
    art["_fact_check"] = {"confidence": "HIGH", "claim_searched": "x",
                          "corroborating_sources": ["a", "b", "c"],
                          "contradicting_sources": []}
    return art

_sw_viral = _mk_sw_article("OpenAI launches new reasoning model",
                           "https://techcrunch.com/ai-model")
_sw_viral["_magnitude_score"] = 9.0
_sw_biz = [_mk_sw_article("Anthropic raises funding round",
                          "https://venturebeat.com/anthropic-funding"),
           _mk_sw_article("Chipmaker unveils AI accelerator",
                          "https://reuters.com/chip-accelerator")]
_sw_eve = [_mk_sw_article("New AI gadget for consumers",
                          "https://theverge.com/ai-gadget"),
           _mk_sw_article("Chatbot adds voice mode",
                          "https://theverge.com/chatbot-voice")]
_sw_me = [_mk_sw_article("Saudi fund backs AI datacenter",
                         "https://arabnews.com/saudi-ai", source="Arab News"),
          _mk_sw_article("UAE launches AI government agent",
                         "https://wam.ae/uae-ai-agent", source="WAM")]
_sw_gw = [_mk_sw_article("Saudi startup raises Series A",
                         "https://saasnews.com/saudi-series-a"),
          _mk_sw_article("UAE university funds AI scholars",
                         "https://aletihad.ae/uae-ai-scholars")]
_sw_gw[0]["_gulf_country"] = "KSA"
_sw_gw[1]["_gulf_country"] = "UAE"
_sw_spares = [_mk_sw_article("Spare business story one",
                             "https://example.com/spare-biz"),
              _mk_sw_article("Saudi spare regional story",
                             "https://example.com/spare-saudi"),
              _mk_sw_article("UAE spare regional story",
                             "https://example.com/spare-uae")]
_sw_scored = ([_sw_viral] + _sw_biz + _sw_eve + _sw_me + _sw_gw + _sw_spares)
_sw_tip = {"title": "Test tip title", "link_url": "https://example.com/tool",
           "link_label": "Open tool", "try_this": "Try this now",
           "what": "What it is and why it helps."}
_sw_picks = {"business": list(_sw_biz), "everyday": list(_sw_eve),
             "middle_east": list(_sw_me), "gulf_watch": list(_sw_gw)}
_sw_cull_report = {
    "exclusions": [{"title": "Unverified funding rumour",
                    "link": "https://example.com/rumour",
                    "section": "business", "section_label": "Strategic Briefing",
                    "confidence": "UNVERIFIED", "reason": "no corroboration found",
                    "evidence": ""}],
    "pre_cull_counts": {"business": 3, "everyday": 2, "middle_east": 2,
                        "gulf_watch": 2, "viral": 1},
    "total_before": 10, "lead_swapped": None}


def _sw_analysis(article, audience="business"):
    return {"headline": article["title"],
            "so_what": "Readers care because this changes the week.",
            "bullets": ["First verified fact here.",
                        "Second verified fact here."],
            "do_this_week": "Ask your team about this.",
            "tag": "Product", "sources": []}


def _sw_thirty():
    links = [a["link"] for a in
             [_sw_viral] + _sw_biz + _sw_eve[:1] + _sw_me[:1]]
    return ({"bullets": [{"text": f"Row {i + 1} short summary.",
                          "story_link": link}
                         for i, link in enumerate(links)],
             "number": {"figure": "$1B", "context": "raised this week",
                        "story_link": _sw_biz[0]["link"]}}, [])


def _sw_suggestions(viral_pair, biz_pairs, me_items):
    return {"suggestions": [
        {"story": "Story A", "angles": [
            {"angle": "Take angle one, short and sharp.",
             "why_it_matters_regionally": "r1", "provocation": "p1?"},
            {"angle": "Take angle two, a different stance.",
             "why_it_matters_regionally": "r2", "provocation": "p2?"}]},
        {"story": "Story B", "angles": [
            {"angle": "Take angle three, also short.",
             "why_it_matters_regionally": "r3", "provocation": "p3?"},
            {"angle": "Take angle four, a fourth option.",
             "why_it_matters_regionally": "r4", "provocation": "p4?"}]},
        {"story": "Story C", "angles": [
            {"angle": "Take angle five, the fifth option.",
             "why_it_matters_regionally": "r5", "provocation": "p5?"},
            {"angle": "Take angle six, the sixth option.",
             "why_it_matters_regionally": "r6", "provocation": "p6?"}]},
    ]}


# --- issue number / date resolution -------------------------------------------
_n1d, _d1d, _ds1d, _iso1d = _sw1d.resolve_issue(
    now=datetime(2026, 12, 6, 6, 0))  # Sunday Dec 6 -> Mon Dec 7
check((_n1d, _iso1d) == ("031", "2026-12-07"),
      "Phase 1d orchestrator: Sunday run resolves to Monday Dec 7, issue #031")
_n1d2, _d1d2, _ds1d2, _iso1d2 = _sw1d.resolve_issue("2026-12-07")
check((_n1d2, _iso1d2) == ("031", "2026-12-07"),
      "Phase 1d orchestrator: --issue-date pins Monday Dec 7, issue #031")
try:
    _sw1d.resolve_issue("2026-12-08")  # a Tuesday
    _bad_date1d = False
except ValueError:
    _bad_date1d = True
check(_bad_date1d,
      "Phase 1d orchestrator: --issue-date rejects a non-Monday")

# --- Kit subject / preview limits ----------------------------------------------
_subj1d = _sw1d.kit_subject("031", "Gulf governments are racing to ship "
                            "personal AI agents. Second sentence here.")
check(len(_subj1d) <= 60 and _subj1d.startswith("SIGNAL #031: "),
      "Phase 1d orchestrator: Kit subject fits 60 chars with the take headline")
_prev1d = _sw1d.kit_preview_text(
    {"bullets": [{"text": "x" * 120, "story_link": "https://example.com/a"}]})
check(len(_prev1d) <= 90,
      "Phase 1d orchestrator: Kit preview truncates the first 30-seconds row to 90 chars")

# --- stub the pipeline + external side effects for the build tests -------------
_orig_sw = {}
for _name1d in ("fetch_recent_news", "fetch_podcast_topics",
                "score_articles_v2", "filter_ai_relevance",
                "rank_story_magnitude", "detect_viral_story",
                "select_articles", "enforce_entity_dedup", "backfill_picks",
                "generate_tip_of_week", "fact_check_stories",
                "cull_unverifiable_stories", "analyze_article",
                "build_thirty_seconds", "generate_take_suggestions"):
    _orig_sw[_name1d] = getattr(agent, _name1d)
agent.fetch_recent_news = lambda: list(_sw_scored)
agent.fetch_podcast_topics = lambda: ([], {})
agent.score_articles_v2 = lambda articles, topics: list(articles)
agent.filter_ai_relevance = lambda scored: list(scored)
agent.rank_story_magnitude = lambda scored: list(scored)
agent.detect_viral_story = lambda scored, force_lead=None: (_sw_viral, None)
agent.select_articles = lambda scored, viral_article=None: {
    k: list(v) for k, v in _sw_picks.items()}
agent.enforce_entity_dedup = lambda viral, picks: (picks, [])
agent.backfill_picks = lambda picks, viral, scored, notes: picks
agent.generate_tip_of_week = lambda: dict(_sw_tip)
agent.fact_check_stories = lambda viral, picks: (viral, picks)
agent.cull_unverifiable_stories = lambda viral, picks: (
    viral, picks, _sw_cull_report)
agent.analyze_article = _sw_analysis
agent.build_thirty_seconds = lambda pairs: _sw_thirty()
agent.generate_take_suggestions = _sw_suggestions

_orig_bi_build1d = _sw1d.build_issue.build_issue


def _fake_build_issue1d(content_path, web_out=None, email_out=None,
                        link_status_fn=None, draft=False):
    for _p1d in (web_out, email_out):
        os.makedirs(os.path.dirname(os.path.abspath(_p1d)), exist_ok=True)
        open(_p1d, "w", encoding="utf-8").write("<html></html>")
    return web_out, email_out


_sw1d.build_issue.build_issue = _fake_build_issue1d

_fake_kit1d = types.ModuleType("build_kit")


def _fake_build_kit1d(content_path, preview_dir):
    _kp1d = os.path.join(preview_dir, "kit.html")
    os.makedirs(preview_dir, exist_ok=True)
    open(_kp1d, "w", encoding="utf-8").write("<html>kit</html>")
    return _kp1d, []


_fake_kit1d.build_kit = _fake_build_kit1d
sys.modules["build_kit"] = _fake_kit1d

_gh_calls1d = []
_kit_calls1d = []


def _fake_run1d(cmd, cwd=None, input_text=None):
    _gh_calls1d.append(list(cmd))
    joined = " ".join(cmd)
    if "issues?state=open" in joined:
        return "[]"
    if "issues" in joined and "-f" in cmd:
        return json.dumps({"number": 42})
    return ""


_orig_run1d = _sw1d._run
_sw1d._run = _fake_run1d
_orig_kit_draft1d = _sw1d.create_kit_draft
_sw1d.create_kit_draft = lambda subject, html_path, preview: (
    _kit_calls1d.append((subject, html_path, preview)) or 12345)

_tmp_sw = tempfile.mkdtemp()
_cwd_sw = os.getcwd()
try:
    os.chdir(_tmp_sw)
    # Dry run: builds content + preview + kit locally, no gh/kit/git calls.
    _state1d = _sw1d.run_full_build("031", "2026-12-07", "2026_12_07",
                                    dry_run=True)
    _sp1d = os.path.join(_tmp_sw, "preview", "031", "review-state.json")
    check(os.path.exists(_sp1d),
          "Phase 1d orchestrator: dry run writes preview/031/review-state.json")
    _loaded1d = json.load(open(_sp1d, encoding="utf-8"))
    check(_sw1d.validate_review_state(_loaded1d) == [],
          "Phase 1d orchestrator: review-state JSON has all required keys")
    check(len(_loaded1d["take_options"]) == 3
          and sum(1 for o in _loaded1d["take_options"]
                  if o.get("recommended")) == 1,
          "Phase 1d orchestrator: review state carries 3 take options, exactly one recommended")
    check(set(_loaded1d["reserves"].keys())
          == {"lead", "strategic", "region", "gulf_watch", "consumer", "tip"},
          "Phase 1d orchestrator: review state carries one reserve per section")
    check(any("Unverified funding rumour" in f for f in _loaded1d["flags"]),
          "Phase 1d orchestrator: FLAGS list the story the cull excluded")
    check(_loaded1d["kit_draft_id"] is None
          and _loaded1d["review_issue_number"] is None
          and _loaded1d["take_approved"] is False,
          "Phase 1d orchestrator: dry-run state leaves kit draft / review issue unset")
    check(_gh_calls1d == [] and _kit_calls1d == [],
          "Phase 1d orchestrator: dry run makes no gh, Kit or git calls")
    _content1d = json.load(open(
        os.path.join(_tmp_sw, "issues", "content_2026_12_07.json"),
        encoding="utf-8"))
    check(_content1d["take"]
          == _loaded1d["take_options"][0]["text"]
          and _content1d["take_approved"] is False,
          "Phase 1d orchestrator: content take is the recommended option, unapproved")

    # Review Issue body: preview + kit links, take options with the
    # recommended marker, reserves, FLAGS.
    _body1d = _sw1d.build_review_issue_body(_loaded1d)
    check("https://hjt-bit.github.io/ai-news-agent/preview/031/newsletter_2026_12_07.html"
          in _body1d
          and "https://hjt-bit.github.io/ai-news-agent/preview/031/kit.html"
          in _body1d,
          "Phase 1d orchestrator: review Issue body has the preview and kit links")
    check("### Option 1 ✅ RECOMMENDED" in _body1d
          and "### Option 2" in _body1d and "### Option 3" in _body1d,
          "Phase 1d orchestrator: review Issue body lists 3 take options, one recommended")
    check("## Reserves" in _body1d and "Spare business story" in _body1d,
          "Phase 1d orchestrator: review Issue body lists the reserves")
    check("## FLAGS" in _body1d and "Unverified funding rumour" in _body1d,
          "Phase 1d orchestrator: review Issue body lists FLAGS")

    # Full (non-dry) run: Kit draft + git commit/push + review Issue.
    _gh_calls1d.clear()
    _kit_calls1d.clear()
    _state2d = _sw1d.run_full_build("031", "2026-12-07", "2026_12_07",
                                    dry_run=False)
    check(_state2d["kit_draft_id"] == 12345
          and _state2d["review_issue_number"] == 42,
          "Phase 1d orchestrator: full run stores the Kit draft id and review issue number")
    check(len(_kit_calls1d) == 1
          and _kit_calls1d[0][0].startswith("SIGNAL #031: ")
          and len(_kit_calls1d[0][0]) <= 60,
          "Phase 1d orchestrator: full run creates one Kit draft with a <=60-char subject")
    check(any("commit" in c for c in _gh_calls1d)
          and any("push" in c for c in _gh_calls1d),
          "Phase 1d orchestrator: full run commits and pushes the preview")
finally:
    os.chdir(_cwd_sw)
    for _name1d, _fn1d in _orig_sw.items():
        setattr(agent, _name1d, _fn1d)
    _sw1d.build_issue.build_issue = _orig_bi_build1d
    _sw1d._run = _orig_run1d
    _sw1d.create_kit_draft = _orig_kit_draft1d
    sys.modules.pop("build_kit", None)

# --- retry no-op: an open review Issue means exit 0, build nothing ----------
_orig_exists1d = _sw1d.review_issue_exists
_orig_full1d = _sw1d.run_full_build
_full_calls1d = []
_sw1d.review_issue_exists = lambda nnn: (True, 42)
_sw1d.run_full_build = lambda *a, **k: _full_calls1d.append(1)
_cwd2_sw = os.getcwd()
try:
    _rc1d = _sw1d.main(["--retry", "--issue-date", "2026-12-07"])
finally:
    os.chdir(_cwd2_sw)
    _sw1d.review_issue_exists = _orig_exists1d
    _sw1d.run_full_build = _orig_full1d
check(_rc1d == 0 and _full_calls1d == [],
      "Phase 1d orchestrator: --retry no-ops (exit 0, builds nothing) when the review Issue exists")

# --- retry build failure: opens a failure Issue instead -----------------------
_orig_exists2d = _sw1d.review_issue_exists
_orig_full2d = _sw1d.run_full_build
_orig_gh_issue1d = _sw1d.gh_create_issue
_fail_titles1d = []
_sw1d.review_issue_exists = lambda nnn: (False, None)


def _raise_full1d(*a, **k):
    raise _sw1d.OrchestratorError("simulated pipeline failure")


_sw1d.run_full_build = _raise_full1d
_sw1d.gh_create_issue = lambda title, body: (
    _fail_titles1d.append(title) or 99)
_cwd3_sw = os.getcwd()
try:
    _rc2d = _sw1d.main(["--retry", "--issue-date", "2026-12-07"])
finally:
    os.chdir(_cwd3_sw)
    _sw1d.review_issue_exists = _orig_exists2d
    _sw1d.run_full_build = _orig_full2d
    _sw1d.gh_create_issue = _orig_gh_issue1d
check(_rc2d == 1
      and _fail_titles1d == ["SIGNAL #031 - weekly run failed"],
      "Phase 1d orchestrator: failed --retry opens a 'weekly run failed' Issue and exits non-zero")

# --- review fix 1a: retry detection must use the triggering schedule, ------
# not the wall-clock hour (GitHub delays scheduled runs; a retry starting
# at 05:xx would otherwise run a full build and open a duplicate Issue).
_wf_weekly1d = open(".github/workflows/weekly-newsletter.yml",
                    encoding="utf-8").read()
_retry_lines1d = [ln for ln in _wf_weekly1d.splitlines()
                 if "0 4 * * 0" in ln]
check(any("github.event.schedule" in ln for ln in _retry_lines1d)
      and "date -u" not in _wf_weekly1d,
      "Phase 1d retry detection uses github.event.schedule ('0 4 * * 0'), not date -u +%H")

# --- review fix 1b: the FULL build is idempotent too -------------------------
# A delayed 02:00 run that starts after the review Issue already exists
# must exit 0 without building anything — not just the --retry run.
_orig_exists3d = _sw1d.review_issue_exists
_orig_full3d = _sw1d.run_full_build
_full_calls3d = []
_sw1d.review_issue_exists = lambda nnn: (True, 42)
_sw1d.run_full_build = lambda *a, **k: _full_calls3d.append(1)
_cwd4_sw = os.getcwd()
try:
    _rc3d = _sw1d.main(["--issue-date", "2026-12-07"])
finally:
    os.chdir(_cwd4_sw)
    _sw1d.review_issue_exists = _orig_exists3d
    _sw1d.run_full_build = _orig_full3d
check(_rc3d == 0 and _full_calls3d == [],
      "Phase 1d orchestrator: full build no-ops (exit 0, builds nothing) when the review Issue exists")

# --- the idempotency guard must not block a normal first run ---------------
_orig_exists4d = _sw1d.review_issue_exists
_orig_full4d = _sw1d.run_full_build
_full_calls4d = []
_sw1d.review_issue_exists = lambda nnn: (False, None)
_sw1d.run_full_build = lambda *a, **k: _full_calls4d.append(1)
_cwd5_sw = os.getcwd()
try:
    _rc4d = _sw1d.main(["--issue-date", "2026-12-07"])
finally:
    os.chdir(_cwd5_sw)
    _sw1d.review_issue_exists = _orig_exists4d
    _sw1d.run_full_build = _orig_full4d
check(_rc4d == 0 and _full_calls4d == [1],
      "Phase 1d orchestrator: full build still builds when no review Issue exists")


# ─── SUMMARY ─────────────────────────────────────────────────────────────────
print("=" * 60)
print(f"  RESULT: {passed} passed, {failed} failed")
print("=" * 60)
if failed == 0:
    print("ALL v10 TESTS PASSED")
else:
    print(f"SOME TESTS FAILED ({failed})")
    sys.exit(1)


# ─── pytest bridge ───────────────────────────────────────────────────────────
# The module-level checks above ARE the suite (run by `python test_v10.py`,
# as the CI workflow does). This gives `python -m pytest` a real test to
# collect so it reports a genuine pass instead of "no tests ran".

def test_v11_custom_suite_passed():
    assert failed == 0, f"{failed} check(s) failed in the custom suite"
