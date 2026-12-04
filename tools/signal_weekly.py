#!/usr/bin/env python3
"""SIGNAL weekly orchestrator (Phase 1d, Step 3).

Runs the Sunday-morning pipeline and stops at the human review gate:

  1. Run the agent.py research/selection pipeline (fetch -> score ->
     select -> dedup -> backfill -> tip -> fact-check -> cull).
  2. Analyse the survivors, build issues/content_YYYY_MM_DD.json
     (take = the RECOMMENDED take option, take_approved: false) and
     preview/NNN/review-state.json (3 take options, 1 reserve per
     section, FLAGS for every story the cull left out).
  3. Build the draft preview with tools/build_issue.py (draft=True;
     QA must PASS or the run fails loudly).
  4. Build the distribution kit with tools/build_kit.py (pinned
     interface: build_kit(content_path, preview_dir) -> (kit_path,
     fails); a non-empty fails list fails the run).
  5. Create a Kit DRAFT (never schedule, never send) from the email
     HTML; store the draft id in the review state.
  6. Commit the preview files + content JSON + state file and push
     to main.
  7. Open the GitHub review Issue "SIGNAL #NNN - ready for review"
     with the preview link, kit link, take options, reserves and
     FLAGS; record the issue number in the state and push again.

Usage:
    python tools/signal_weekly.py [--issue-date YYYY-MM-DD] [--retry] [--dry-run]

  --issue-date YYYY-MM-DD  Pin the issue to a Monday (testing / reruns).
                           Must be a Monday; defaults to the upcoming
                           Monday via agent._issue_date().
  --retry                  The 04:00 UTC retry run. Idempotency is checked
                           for EVERY non-dry-run (see main()): if an open
                           "SIGNAL #NNN - ready for review" Issue already
                           exists, print "review issue already exists,
                           nothing to do" and exit 0 without building
                           anything. If the build then fails, open a
                           "SIGNAL #NNN - weekly run failed" Issue
                           instead of the review Issue (both runs failed).
  --dry-run                Stop after step 4 (kit build) and print what
                           would happen next. No git push, no Kit draft,
                           no GitHub Issue.

GitHub API goes through the `gh` CLI (preinstalled in Actions;
GITHUB_TOKEN is automatic):
    gh api repos/hjt-bit/ai-news-agent/issues -f title="..." -f body="..."
    gh api repos/hjt-bit/ai-news-agent/issues?state=open --paginate
For local testing against the helper at
/home/hatch/workspace/skills/github/bin/gh (whose `gh api` takes
`METHOD PATH --data-json '{...}'`), set
SIGNAL_WEEKLY_GH_STYLE=helper and GH_CLI to the helper path.

Kit draft: when KIT_API_KEY is set (GitHub Actions secret), the Kit
API v4 is called directly (POST /broadcasts, X-Kit-Api-Key header).
Otherwise the local kit CLI helper is used
(KIT_CLI, default /home/hatch/workspace/skills/kit/bin/kit):
    kit broadcast create-draft --subject S --html-file F [--preview P]

Nothing here posts to LinkedIn/X/Threads, schedules Kit, merges, or
publishes. Publishing happens only via /publish in the review Issue
(a later step), gated on the review state.
"""
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(_HERE)
sys.path.insert(0, _REPO)
sys.path.insert(0, _HERE)

# Same import pattern as tools/build_issue.py: the orchestrator only needs
# agent's pipeline functions, so it runs where the runtime deps are not
# installed (CI installs the real packages from requirements.txt).
import types as _types
try:
    import feedparser  # noqa: F401
except ImportError:
    _fp = _types.ModuleType("feedparser")
    _fp.parse = lambda *a, **k: _types.SimpleNamespace(entries=[], feed={})
    sys.modules["feedparser"] = _fp
try:
    import openai  # noqa: F401
except ImportError:
    _oa = _types.ModuleType("openai")
    _oa.OpenAI = lambda **kwargs: _types.SimpleNamespace(
        chat=_types.SimpleNamespace(
            completions=_types.SimpleNamespace(create=lambda **kw: None)))
    sys.modules["openai"] = _oa

import agent  # noqa: E402
import build_issue  # noqa: E402

REPO_SLUG = "hjt-bit/ai-news-agent"
PAGES_BASE_URL = agent.PAGES_BASE_URL
REVIEW_ISSUE_TITLE = "SIGNAL #{nnn} - ready for review"
FAILURE_ISSUE_TITLE = "SIGNAL #{nnn} - weekly run failed"
GIT_USER_NAME = "ai-news-agent"
GIT_USER_EMAIL = "actions@users.noreply.github.com"
KIT_API_BASE = "https://api.kit.com/v4"
KIT_CLI_DEFAULT = "/home/hatch/workspace/skills/kit/bin/kit"

# The review-state contract (pinned): every key must be present.
REVIEW_STATE_KEYS = (
    "issue_number", "date", "content_path", "preview_path", "email_path",
    "kit_path", "take_options", "approved_take", "take_approved",
    "publish_approved", "reserves", "flags", "kit_draft_id",
    "preview_url", "kit_url", "review_issue_number",
)
RESERVE_SECTIONS = ("lead", "strategic", "region", "gulf_watch", "consumer", "tip")

# Kit subject 'SIGNAL #NNN: <take headline>' must fit in 60 chars;
# the email preview (first 30-seconds row) in 90 chars.
KIT_SUBJECT_MAX = 60
KIT_PREVIEW_MAX = 90
# The content schema caps the take at 60 words.
TAKE_MAX_WORDS = 60


class OrchestratorError(Exception):
    """A step failed; the run must stop loudly (no review Issue)."""


class CullFailsafeTripped(OrchestratorError):
    """The cull removed more than a third of the issue — no skeleton issue."""


# ── small helpers ────────────────────────────────────────────────────────────

def _run(cmd, cwd=None, input_text=None):
    """Run a command, return its stdout. Raises OrchestratorError on failure."""
    try:
        proc = subprocess.run(
            cmd, cwd=cwd or _REPO, input=input_text, capture_output=True,
            text=True, timeout=300)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise OrchestratorError(f"command failed ({' '.join(cmd)}): {e}")
    if proc.returncode != 0:
        raise OrchestratorError(
            f"command failed ({' '.join(cmd)}): exit {proc.returncode}: "
            f"{(proc.stderr or proc.stdout or '').strip()[:500]}")
    return proc.stdout


def _word_count(text):
    return len(str(text or "").split())


def _truncate_words(text, max_chars):
    """Shorten text to fit max_chars at a word boundary, adding an ellipsis."""
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(text) <= max_chars:
        return text
    cut = text[:max_chars - 1].rsplit(" ", 1)[0].strip()
    return cut + "…" if cut else text[:max_chars - 1] + "…"


# ── issue resolution ─────────────────────────────────────────────────────────

def resolve_issue(issue_date=None, now=None):
    """Resolve (issue_number, date, datestr, iso) for the upcoming Monday.

    issue_date pins a Monday (validated by agent._parse_explicit_date);
    otherwise agent._issue_date() resolves it (Sun -> upcoming Monday,
    Mon -> same Monday, Tue-Sat -> most recent Monday; PUBLICATION_DATE
    env var pins it the same way)."""
    if issue_date:
        d = agent._parse_explicit_date(issue_date)
    else:
        agent._ISSUE_DATE = None  # fresh resolution every run
        d = agent._issue_date(now)
    datestr = d.strftime("%Y_%m_%d")
    n = agent._issue_number_from_datestr(datestr)
    if n is None:
        raise OrchestratorError(f"could not derive an issue number for {d}")
    return f"{n:03d}", d, datestr, d.isoformat()


# ── GitHub API via the gh CLI ────────────────────────────────────────────────

def _gh_style():
    return os.environ.get("SIGNAL_WEEKLY_GH_STYLE", "gh").strip().lower()


def _gh_exe():
    return os.environ.get("GH_CLI", "gh")


def _parse_gh_json_list(text):
    """Parse gh api output that may be one JSON array or several
    concatenated arrays (--paginate). Returns a flat list."""
    decoder = json.JSONDecoder()
    out = []
    idx = 0
    text = (text or "").strip()
    while idx < len(text):
        while idx < len(text) and text[idx] in " \t\r\n":
            idx += 1
        if idx >= len(text):
            break
        value, end = decoder.raw_decode(text, idx)
        idx = end
        if isinstance(value, list):
            out.extend(value)
        else:
            out.append(value)
    return out


def gh_list_open_issues():
    """All open issues for the repo (paginated in the real gh CLI)."""
    if _gh_style() == "helper":
        raw = _run([_gh_exe(), "api", "GET",
                    f"/repos/{REPO_SLUG}/issues?state=open"])
    else:
        raw = _run([_gh_exe(), "api",
                    f"repos/{REPO_SLUG}/issues?state=open", "--paginate"])
    parsed = _parse_gh_json_list(raw)
    if not all(isinstance(item, dict) for item in parsed):
        raise OrchestratorError(
            f"unexpected GitHub issues response: {raw[:300]!r}")
    return parsed


def gh_create_issue(title, body):
    """Create an issue; returns its number."""
    if _gh_style() == "helper":
        payload = json.dumps({"title": title, "body": body})
        raw = _run([_gh_exe(), "api", "POST",
                    f"/repos/{REPO_SLUG}/issues", "--data-json", payload])
    else:
        raw = _run([_gh_exe(), "api", f"repos/{REPO_SLUG}/issues",
                    "-f", f"title={title}", "-f", f"body={body}"])
    try:
        created = json.loads(raw)
    except json.JSONDecodeError:
        raise OrchestratorError(
            f"could not parse GitHub issue response: {raw[:300]!r}")
    number = created.get("number")
    if not isinstance(number, int):
        raise OrchestratorError(
            f"GitHub did not return an issue number: {raw[:300]!r}")
    return number


def review_issue_exists(issue_number):
    """(exists, issue_number_or_None) for the open review Issue."""
    title = REVIEW_ISSUE_TITLE.format(nnn=issue_number)
    for issue in gh_list_open_issues():
        if issue.get("title") == title and issue.get("state") in (None, "open"):
            return True, issue.get("number")
    return False, None


# ── Kit draft ────────────────────────────────────────────────────────────────

def _extract_kit_draft_id(obj):
    """Find a broadcast id in a Kit API/CLI response payload."""
    if isinstance(obj, dict):
        for key in ("broadcast", "data"):
            sub = obj.get(key)
            if isinstance(sub, dict) and isinstance(sub.get("id"), int):
                return sub["id"]
        if isinstance(obj.get("id"), int):
            return obj["id"]
        body = obj.get("body")
        if body is not None:
            return _extract_kit_draft_id(body)
    return None


def _create_kit_draft_via_api(subject, html_path, preview):
    """POST /broadcasts with KIT_API_KEY (GitHub Actions path)."""
    api_key = os.environ.get("KIT_API_KEY", "").strip()
    if not api_key:
        raise OrchestratorError("KIT_API_KEY is not set")
    with open(html_path, encoding="utf-8") as f:
        html = f.read()
    payload = json.dumps({
        "subject": subject, "content": html, "preview_text": preview,
        "public": False,   # DRAFT-ONLY: never publish to the archive
        "send_at": None,   # DRAFT-ONLY: never schedule, never send
    }).encode("utf-8")
    req = urllib.request.Request(
        KIT_API_BASE + "/broadcasts", data=payload, method="POST",
        headers={"Content-Type": "application/json",
                 "X-Kit-Api-Key": api_key,
                 "User-Agent": "signal-weekly-orchestrator/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="ignore")[:500]
        raise OrchestratorError(
            f"Kit API create-draft failed (HTTP {e.code}): {detail}")
    except (OSError, ValueError) as e:
        raise OrchestratorError(f"Kit API create-draft failed: {e}")
    draft_id = _extract_kit_draft_id(body)
    if draft_id is None:
        raise OrchestratorError(
            f"Kit API did not return a broadcast id: {json.dumps(body)[:300]}")
    return draft_id


def _create_kit_draft_via_cli(subject, html_path, preview):
    """The local kit CLI helper (uses the stored credential)."""
    cli = os.environ.get("KIT_CLI", KIT_CLI_DEFAULT)
    raw = _run([cli, "broadcast", "create-draft",
                "--subject", subject, "--html-file", html_path,
                "--preview", preview])
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        raise OrchestratorError(
            f"kit CLI printed unparsable output: {raw[:300]!r}")
    draft_id = _extract_kit_draft_id(parsed)
    if draft_id is None:
        raise OrchestratorError(
            f"kit CLI did not return a broadcast id: {raw[:300]!r}")
    return draft_id


def create_kit_draft(subject, html_path, preview):
    """Create a Kit DRAFT (never schedule, never send). Returns the draft id."""
    if os.environ.get("KIT_API_KEY", "").strip():
        return _create_kit_draft_via_api(subject, html_path, preview)
    return _create_kit_draft_via_cli(subject, html_path, preview)


def kit_subject(issue_number, take):
    """'SIGNAL #NNN: <take headline>' — the take's first sentence, cut to
    fit the 60-char subject limit at a word boundary."""
    prefix = f"SIGNAL #{issue_number}: "
    first, _rest = agent._split_first_sentence(take or "")
    return prefix + _truncate_words(first, KIT_SUBJECT_MAX - len(prefix))


def kit_preview_text(thirty_seconds):
    """The first '30 seconds' row, cut to the 90-char preview limit."""
    bullets = (thirty_seconds or {}).get("bullets") or []
    if not bullets:
        return ""
    return _truncate_words(bullets[0].get("text", ""), KIT_PREVIEW_MAX)


# ── content mapping ──────────────────────────────────────────────────────────

def story_to_content(art, data, audience):
    """Map one (article, analysis) pair onto the content-JSON story shape."""
    five = agent._five_part(data, art, audience)
    return {
        "tag": five["tag"],
        "headline": five["headline"],
        "so_what": five["so_what"],
        "bullets": five["bullets"],
        "do_this_week": five["do_this_week"],
        "link": art["link"],
        "source": art.get("source", ""),
        "sources": five["sources"] or [
            {"name": art.get("source", "Source"), "url": art["link"]}],
    }


def gulf_item_to_content(art, summary):
    """Map one Gulf Watch article onto the content-JSON gulf-item shape."""
    return {"title": art["title"], "link": art["link"],
            "source": art.get("source", ""), "summary": summary}


def tip_to_content(tip):
    """Map a generate_tip_of_week() dict onto the content-JSON tip shape."""
    tip = tip or {}
    return {"title": tip.get("title", ""),
            "link_url": tip.get("link_url", ""),
            "link_label": tip.get("link_label", ""),
            "try_this": tip.get("try_this", ""),
            "what": tip.get("what", "")}


# ── the agent.py pipeline ────────────────────────────────────────────────────

def run_pipeline():
    """Run the agent.py pipeline in generate_newsletter() order.

    Returns a dict with viral, picks, analyses (link -> analysis),
    viral_pair, biz_pairs, me_items, eve_pairs, reading_pairs, tip,
    cull_report, thirty_seconds and scored (rank-ordered pool for
    reserves). Raises OrchestratorError / CullFailsafeTripped on failure.
    """
    print("=" * 60)
    print("  SIGNAL weekly orchestrator — pipeline")
    print("=" * 60)
    articles = agent.fetch_recent_news()
    if not articles:
        raise OrchestratorError("fetch_recent_news() returned no articles")
    podcast_topics, _podcast_report = agent.fetch_podcast_topics()
    scored = agent.score_articles_v2(articles, podcast_topics)
    scored = agent.filter_ai_relevance(scored)
    scored = agent.rank_story_magnitude(scored)
    viral, _ = agent.detect_viral_story(scored)
    picks = agent.select_articles(scored, viral_article=viral)
    picks, dedup_notes = agent.enforce_entity_dedup(viral, picks)
    picks = agent.backfill_picks(picks, viral, scored, dedup_notes)
    tip = agent.generate_tip_of_week()
    viral, picks = agent.fact_check_stories(viral, picks)
    viral, picks, cull_report = agent.cull_unverifiable_stories(viral, picks)
    if agent.cull_failsafe_tripped(cull_report):
        n = len(cull_report.get("exclusions", []))
        total = cull_report.get("total_before", 0)
        raise CullFailsafeTripped(
            f"cull failsafe tripped: {n} of {total} stories excluded "
            f"(>1/3) — refusing to build a skeleton issue")
    if not viral:
        raise OrchestratorError("no viral lead survived the cull")
    if not tip:
        raise OrchestratorError("generate_tip_of_week() returned nothing")

    analyses = {}

    def _analyze_once(art, audience):
        if art["link"] not in analyses:
            analyses[art["link"]] = agent.analyze_article(art, audience)
        return analyses[art["link"]]

    viral_data = agent._sharpen_pair(
        viral, _analyze_once(viral, "viral"), "viral")
    biz_pairs = [(art, agent._sharpen_pair(
        art, _analyze_once(art, "business"), "business"))
        for art in picks.get("business", [])]
    me_items = [(art, _analyze_once(art, "middle_east"))
                for art in picks.get("middle_east", [])]
    eve_pairs = [(art, _analyze_once(art, "everyday"))
                 for art in picks.get("everyday", [])]
    failed = [art["title"][:50] for art, data in
              ([(viral, viral_data)] + biz_pairs + me_items + eve_pairs)
              if not data or data.get("_analysis_failed")]
    if failed:
        raise OrchestratorError(
            "analysis failed for: " + "; ".join(failed))
    reading_pairs = ([(viral, viral_data)] if viral else []) + \
        biz_pairs + me_items + eve_pairs
    thirty_seconds, thirty_warns = agent.build_thirty_seconds(reading_pairs[:5])
    if not thirty_seconds:
        raise OrchestratorError(
            "build_thirty_seconds() produced nothing: "
            + "; ".join(thirty_warns))
    return {"viral": viral, "picks": picks, "analyses": analyses,
            "viral_pair": (viral, viral_data), "biz_pairs": biz_pairs,
            "me_items": me_items, "eve_pairs": eve_pairs,
            "reading_pairs": reading_pairs, "tip": tip,
            "cull_report": cull_report, "thirty_seconds": thirty_seconds,
            "scored": scored}


# ── take options, reserves, FLAGS ────────────────────────────────────────────

def build_take_options(suggestions):
    """3 take options from generate_take_suggestions() output.

    Flattens the per-story angles in order; the first angle (<=60 words)
    is the recommended one and becomes the content take. Returns a list
    of {option, label, text, recommended}."""
    angles = []
    for entry in (suggestions or {}).get("suggestions", []) or []:
        label = entry.get("story", "")
        for angle in entry.get("angles", []) or []:
            text = re.sub(r"\s+", " ", str(angle.get("angle", ""))).strip()
            if text and text not in [a[1] for a in angles]:
                angles.append((label, text))
    if len(angles) < 3:
        raise OrchestratorError(
            f"generate_take_suggestions() returned only {len(angles)} "
            f"take angle(s); need 3 take options")
    recommended_idx = next(
        (i for i, (_label, text) in enumerate(angles[:3])
         if _word_count(text) <= TAKE_MAX_WORDS), 0)
    options = []
    for i, (label, text) in enumerate(angles[:3]):
        options.append({"option": i + 1, "label": label, "text": text,
                        "recommended": i == recommended_idx})
    return options


def build_flags(cull_report):
    """FLAGS: every story the cull left out, with its reason."""
    flags = []
    for ex in cull_report.get("exclusions", []) or []:
        flags.append(
            f"EXCLUDED [{ex.get('confidence', 'UNKNOWN')}] "
            f"{ex.get('section_label', ex.get('section', ''))}: "
            f"{ex.get('title', '')} — {ex.get('reason', '')}")
    swap = cull_report.get("lead_swapped")
    if swap:
        flags.append(
            f"Viral lead swapped after cull: '{swap.get('from', '')[:50]}' "
            f"-> '{swap.get('to', '')[:50]}'")
    return flags


def pick_reserves(scored, used_links, picks, tip):
    """1 reserve story per section, from the next-best scored stories.

    Each reserve is analysed too, and mapped onto the same shape as the
    content stories (gulf_watch reserves are gulf-item dicts, the tip
    reserve is a second generate_tip_of_week() call, falling back to the
    main tip). A section with no unused candidate gets None."""
    used = set(used_links)
    reserves = {}

    def _next(predicate):
        for art in scored or []:
            if art.get("link") in used:
                continue
            if predicate and not predicate(art):
                continue
            used.add(art.get("link"))
            return art
        return None

    def _reserve_story(art, audience):
        if art is None:
            return None
        return story_to_content(art, agent.analyze_article(art, audience),
                                audience)

    reserves["lead"] = _reserve_story(_next(None), "viral")
    reserves["strategic"] = [_reserve_story(_next(None), "business")]
    reserves["region"] = [_reserve_story(
        _next(agent.is_regional_story), "middle_east")]
    reserves["consumer"] = [_reserve_story(_next(None), "everyday")]
    gw = {"ksa": [], "uae": []}
    for country in ("KSA", "UAE"):
        art = _next(lambda a, c=country: (
            agent.classify_gulf_country(a) == c
            and agent.gulf_watch_summary(a) is not None))
        if art is not None:
            gw[country.lower()].append(gulf_item_to_content(
                art, agent.gulf_watch_summary(art)))
    reserves["gulf_watch"] = gw
    reserve_tip = agent.generate_tip_of_week()
    reserves["tip"] = tip_to_content(
        reserve_tip if reserve_tip and reserve_tip.get("title")
        else tip)
    return reserves


def build_content(issue_number, iso_date, pipeline, take_options):
    """Assemble the content JSON (take = recommended option, unapproved)."""
    viral = pipeline["viral"]
    picks = pipeline["picks"]
    thirty = pipeline["thirty_seconds"]
    recommended = next(o for o in take_options if o["recommended"])
    gw = {"ksa": [], "uae": []}
    for art, summary in agent.gulf_watch_items(picks.get("gulf_watch", [])):
        country = (art.get("_gulf_country") or "").lower()
        if country in gw:
            gw[country].append(gulf_item_to_content(art, summary))
    return {
        "issue_number": issue_number,
        "date": iso_date,
        "take": recommended["text"],
        "take_approved": False,
        "thirty_seconds": {"bullets": thirty["bullets"]},
        "number_of_week": thirty["number"],
        "lead": story_to_content(viral, pipeline["viral_pair"][1], "viral"),
        "strategic": [story_to_content(a, d, "business")
                      for a, d in pipeline["biz_pairs"]],
        "region": [story_to_content(a, d, "middle_east")
                   for a, d in pipeline["me_items"]],
        "gulf_watch": gw,
        "consumer": [story_to_content(a, d, "everyday")
                     for a, d in pipeline["eve_pairs"]],
        "tip": tip_to_content(pipeline["tip"]),
    }


# ── review state ─────────────────────────────────────────────────────────────

def validate_review_state(state):
    """Missing keys in a review-state dict (empty list = valid)."""
    missing = [k for k in REVIEW_STATE_KEYS if k not in state]
    if "reserves" in state and isinstance(state["reserves"], dict):
        for section in RESERVE_SECTIONS:
            if section not in state["reserves"]:
                missing.append(f"reserves.{section}")
    return missing


def write_review_state(path, state):
    missing = validate_review_state(state)
    if missing:
        raise OrchestratorError(
            f"review state is missing keys: {', '.join(missing)}")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)
        f.write("\n")
    print(f"  Wrote {path}")


# ── review Issue body ────────────────────────────────────────────────────────

def _story_line(story):
    if not story:
        return "  - (none available)"
    return (f"  - {story.get('headline', '')} "
            f"({story.get('source', '')}) — {story.get('link', '')}")


def build_review_issue_body(state):
    """The review Issue body: preview + kit links, 3 take options
    (recommended marked), 1 reserve per section, FLAGS."""
    nnn = state["issue_number"]
    lines = [
        f"# SIGNAL #{nnn} — draft ready for review",
        "",
        f"Draft preview: {state['preview_url']}",
        f"Distribution kit: {state['kit_url']}",
        "",
        "## Take options",
        "",
        "Reply with the option number (or your own edited take, word for word).",
        "",
    ]
    for opt in state["take_options"]:
        mark = " ✅ RECOMMENDED" if opt.get("recommended") else ""
        lines.append(f"### Option {opt['option']}{mark}")
        lines.append("")
        lines.append(opt["text"])
        lines.append("")
    lines += ["## Reserves (one per section)", ""]
    reserves = state["reserves"]
    lines.append(f"Lead: {_story_line(reserves.get('lead'))}")
    for section in ("strategic", "region", "consumer"):
        items = reserves.get(section) or []
        lines.append(
            f"{section.capitalize()}: "
            + (_story_line(items[0]) if items else "  - (none available)"))
    gw = reserves.get("gulf_watch") or {}
    for country in ("ksa", "uae"):
        items = gw.get(country) or []
        lines.append(
            f"Gulf Watch {country.upper()}: "
            + (_story_line(items[0]) if items else "  - (none available)"))
    tip = reserves.get("tip") or {}
    lines.append(f"Tip: {tip.get('title', '(none available)')}")
    lines += ["", "## FLAGS", ""]
    flags = state.get("flags") or []
    if flags:
        lines += [f"- {flag}" for flag in flags]
    else:
        lines.append("None — every selected story passed verification.")
    lines += ["",
              "Approvals needed: (1) the take, (2) the final newsletter. "
              "Nothing goes live without both."]
    return "\n".join(lines)


def build_failure_issue_body(issue_number, reason):
    return "\n".join([
        f"# SIGNAL #{issue_number} — weekly run failed",
        "",
        "Both scheduled runs (02:00 and 04:00 UTC) failed before a review "
        "Issue could be opened, so there is no draft preview for this week yet.",
        "",
        "## Why",
        "",
        reason,
        "",
        "## What to do",
        "",
        "- Check the Actions run logs for the failing step (pipeline, QA, "
        "kit, Kit draft, or git push).",
        "- Re-run the workflow manually (workflow_dispatch) once the cause "
        "is fixed; it runs in --dry-run and commits nothing.",
    ])


# ── git ──────────────────────────────────────────────────────────────────────

def git_commit_and_push(paths, message):
    """Commit the given repo-relative paths and push to the current branch."""
    _run(["git", "add"] + paths)
    _run(["git", "-c", f"user.name={GIT_USER_NAME}",
          "-c", f"user.email={GIT_USER_EMAIL}",
          "commit", "-m", message])
    _run(["git", "push"])
    print(f"  Committed + pushed: {message}")


# ── the run ──────────────────────────────────────────────────────────────────

def run_full_build(issue_number, iso_date, datestr, dry_run=False):
    """Steps 1-5 of the build. Returns the review-state dict (files written,
    kit_path set, kit_draft_id still None). Raises OrchestratorError."""
    pipeline = run_pipeline()
    suggestions = agent.generate_take_suggestions(
        pipeline["viral_pair"], pipeline["biz_pairs"], pipeline["me_items"])
    take_options = build_take_options(suggestions)
    content = build_content(issue_number, iso_date, pipeline, take_options)

    content_path = os.path.join("issues", f"content_{datestr}.json")
    preview_dir = os.path.join("preview", issue_number)
    web_path = os.path.join(
        preview_dir, f"newsletter_{datestr}.html")
    email_path = os.path.join(
        preview_dir, f"newsletter_{datestr}_email.html")
    os.makedirs(preview_dir, exist_ok=True)
    os.makedirs(os.path.dirname(content_path) or ".", exist_ok=True)
    with open(content_path, "w", encoding="utf-8") as f:
        json.dump(content, f, indent=2)
        f.write("\n")
    print(f"  Wrote {content_path}")

    used_links = {a["link"] for a, _ in pipeline["reading_pairs"]}
    used_links |= {a["link"] for a in pipeline["picks"].get("gulf_watch", [])}
    # Reserves must not resurrect stories the cull excluded.
    used_links |= {ex.get("link") for ex in
                   pipeline["cull_report"].get("exclusions", [])}
    reserves = pick_reserves(pipeline["scored"], used_links,
                             pipeline["picks"], pipeline["tip"])
    state_path = os.path.join(preview_dir, "review-state.json")
    state = {
        "issue_number": issue_number,
        "date": iso_date,
        "content_path": content_path,
        "preview_path": web_path,
        "email_path": email_path,
        "kit_path": None,
        "take_options": take_options,
        "approved_take": None,
        "take_approved": False,
        "publish_approved": False,
        "reserves": reserves,
        "flags": build_flags(pipeline["cull_report"]),
        "kit_draft_id": None,
        "preview_url": f"{PAGES_BASE_URL}/preview/{issue_number}/"
                       f"newsletter_{datestr}.html",
        "kit_url": f"{PAGES_BASE_URL}/preview/{issue_number}/kit.html",
        "review_issue_number": None,
    }
    write_review_state(state_path, state)

    # Step 4: draft preview (QA must PASS or build_issue exits non-zero).
    try:
        build_issue.build_issue(content_path, web_path, email_path, draft=True)
    except SystemExit as e:
        raise OrchestratorError(
            f"draft build failed (QA or validation): exit {e.code}")

    # Step 5: distribution kit (pinned interface; fails list fails the run).
    try:
        import build_kit  # noqa: E402  (parallel workstream; must exist)
    except ImportError:
        raise OrchestratorError(
            "tools/build_kit.py is missing — the parallel workstream has "
            "not landed it yet; cannot build the distribution kit")
    kit_path, kit_fails = build_kit.build_kit(content_path, preview_dir)
    if kit_fails:
        raise OrchestratorError(
            "kit build failed: " + "; ".join(str(x) for x in kit_fails))
    state["kit_path"] = kit_path
    write_review_state(state_path, state)

    if dry_run:
        subject = kit_subject(issue_number, content["take"])
        preview = kit_preview_text(content["thirty_seconds"])
        print("  --dry-run: stopping after the kit build.")
        print(f"  Would create Kit draft: subject={subject!r} "
              f"(preview={preview!r})")
        print(f"  Would commit + push: {content_path}, {web_path}, "
              f"{email_path}, {kit_path}, {state_path}")
        print(f"  Would open Issue: "
              f"{REVIEW_ISSUE_TITLE.format(nnn=issue_number)!r}")
        return state

    # Step 6: Kit DRAFT (never schedule, never send).
    subject = kit_subject(issue_number, content["take"])
    preview = kit_preview_text(content["thirty_seconds"])
    draft_id = create_kit_draft(subject, email_path, preview)
    state["kit_draft_id"] = draft_id
    write_review_state(state_path, state)
    print(f"  Kit draft created: id={draft_id}")

    # Step 7: commit the preview files + content + state, push to main.
    git_commit_and_push(
        [content_path, web_path, email_path, kit_path, state_path],
        f"SIGNAL #{issue_number}: draft preview for review")

    # Step 8: open the review Issue, record its number, push the state.
    body = build_review_issue_body(state)
    issue_no = gh_create_issue(
        REVIEW_ISSUE_TITLE.format(nnn=issue_number), body)
    state["review_issue_number"] = issue_no
    write_review_state(state_path, state)
    git_commit_and_push(
        [state_path],
        f"SIGNAL #{issue_number}: record review issue #{issue_no}")
    print(f"  Review Issue opened: #{issue_no}")
    return state


def main(argv):
    issue_date = None
    retry = False
    dry_run = False
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--issue-date" and i + 1 < len(argv):
            issue_date = argv[i + 1]
            i += 2
        elif arg == "--retry":
            retry = True
            i += 1
        elif arg == "--dry-run":
            dry_run = True
            i += 1
        elif arg in ("-h", "--help"):
            print(__doc__)
            return 0
        else:
            print(f"signal_weekly.py: unknown argument: {arg}",
                  file=sys.stderr)
            return 2

    os.chdir(_REPO)
    try:
        issue_number, _date, datestr, iso_date = resolve_issue(issue_date)
    except ValueError as e:
        print(f"signal_weekly.py: {e}", file=sys.stderr)
        return 2
    print(f"SIGNAL #{issue_number} — issue date {iso_date} "
          f"({'retry' if retry else 'scheduled'} run"
          f"{', dry-run' if dry_run else ''})")

    # Idempotency guard (review fix 1b): if the open review Issue already
    # exists, exit 0 without building anything. This applies to the FULL
    # build too, not just --retry — GitHub often delays scheduled runs, so
    # a 02:00 run starting late (after the Issue already exists, e.g. from
    # an earlier attempt) must not build a second time and open a
    # duplicate Issue. A --dry-run never opens an Issue, so it skips the
    # guard and always builds locally.
    if not dry_run:
        try:
            exists, existing_no = review_issue_exists(issue_number)
        except OrchestratorError as e:
            print(f"signal_weekly.py: could not check for the review "
                  f"Issue: {e}", file=sys.stderr)
            return 1
        if exists:
            print("review issue already exists, nothing to do")
            return 0

    try:
        run_full_build(issue_number, iso_date, datestr, dry_run=dry_run)
    except OrchestratorError as e:
        print(f"\n  ✗✗ SIGNAL weekly run FAILED: {e}", file=sys.stderr)
        if retry and not dry_run:
            # Both runs failed: open a failure Issue instead of the review one.
            try:
                gh_create_issue(
                    FAILURE_ISSUE_TITLE.format(nnn=issue_number),
                    build_failure_issue_body(issue_number, str(e)))
                print(f"  Opened failure Issue for #{issue_number}")
            except OrchestratorError as gh_err:
                print(f"  Could not open the failure Issue: {gh_err}",
                      file=sys.stderr)
        return 1
    print(f"\n  ✓ SIGNAL #{issue_number} draft ready for review.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
