#!/usr/bin/env python3
"""Single builder for hand-finished SIGNAL issues (Phase 1 / P1-17).

Usage:
    python tools/build_issue.py issues/content_YYYY_MM_DD.json
        [--web-out PATH] [--email-out PATH]

Reads a content file, validates it against issues/content.schema.json
(validation is hand-rolled here so the builder adds no new dependency),
renders the web page with the agent's HTML_TEMPLATE and render functions
and the email with build_email_html, runs tools/qa_issue.py on the web
output, and refuses to write anything if there is any FAIL.

Defaults: web -> review/newsletter_<date>.html,
          email -> review/newsletter_<date>_email.html.
A content file marked "demo": true is never written into newsletters/.
The builder never reads a previous issue's HTML and never copies CSS:
everything comes from the agent's shared template.
"""
import json
import os
import re
import sys
import tempfile
import types

# Same import pattern as tools/qa_issue.py: the builder only needs the
# agent's pure render functions, so it runs where the runtime deps are
# not installed (CI installs the real packages from requirements.txt).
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

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(_HERE))
sys.path.insert(0, _HERE)
import agent  # noqa: E402
import qa_issue  # noqa: E402

SCHEMA_PATH = os.path.join(os.path.dirname(_HERE), "issues", "content.schema.json")


class ContentError(ValueError):
    """A content file fails validation (schema or semantic rules)."""


def load_schema():
    with open(SCHEMA_PATH, encoding="utf-8") as f:
        return json.load(f)


def _check(condition, message, errors):
    if not condition:
        errors.append(message)


def _check_story(story, where, errors, kind="strategic"):
    if not isinstance(story, dict):
        errors.append(f"{where}: story must be an object")
        return
    for field in ("tag", "headline", "so_what", "bullets", "do_this_week",
                  "link", "source", "sources"):
        _check(field in story, f"{where}: missing field '{field}'", errors)
    if story.get("tag") not in agent.TOPIC_TAGS:
        errors.append(f"{where}: tag {story.get('tag')!r} is not a D10 tag")
    for field in ("headline", "so_what", "do_this_week", "link", "source"):
        if field in story:
            _check(isinstance(story[field], str),
                   f"{where}: '{field}' must be a string", errors)
    if "bullets" in story:
        _check(isinstance(story["bullets"], list),
               f"{where}: 'bullets' must be a list", errors)
        if isinstance(story.get("bullets"), list):
            _check(all(isinstance(b, str) for b in story["bullets"]),
                   f"{where}: every bullet must be a string", errors)
            _max = 4 if kind == "lead" else 3
            _check(2 <= len(story["bullets"]) <= _max,
                   f"{where}: bullets must be 2-{_max} items", errors)
    if story.get("link") and not str(story["link"]).startswith("http"):
        errors.append(f"{where}: link must start with http(s)")
    if "sources" in story:
        _check(isinstance(story["sources"], list),
               f"{where}: 'sources' must be a list", errors)
        for i, src in enumerate(story.get("sources") or []):
            _check(isinstance(src, dict) and src.get("name")
                   and str(src.get("url", "")).startswith("http"),
                   f"{where}: sources[{i}] needs a name and an http(s) url",
                   errors)


def validate_content(content):
    """Validate a content dict against issues/content.schema.json.

    Hand-rolled (no new dependency): checks required fields, types, the
    D10 tag list, story counts, link shapes, and the semantic rules the
    schema cannot express (30-second bullets, number of the week, Gulf
    Watch summaries). Raises ContentError listing every problem."""
    errors = []
    if not isinstance(content, dict):
        raise ContentError("content file must be a JSON object")
    for field in ("issue_number", "date", "take", "take_approved",
                  "thirty_seconds", "number_of_week", "lead", "strategic",
                  "region", "gulf_watch", "consumer", "tip"):
        _check(field in content, f"missing field '{field}'", errors)
    if "take_approved" in content:
        _check(isinstance(content["take_approved"], bool),
               "take_approved must be a boolean", errors)
    if content.get("issue_number") is not None:
        _check(re.match(r"^[0-9]{3}$", str(content["issue_number"])) is not None,
               "issue_number must be three digits", errors)
    if content.get("date") is not None:
        _check(re.match(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$", str(content["date"]))
               is not None, "date must be YYYY-MM-DD", errors)
    if "take" in content:
        _check(isinstance(content["take"], str) and content["take"].strip(),
               "take must be a non-empty string", errors)
    if "lead" in content:
        _check_story(content["lead"], "lead", errors, kind="lead")
    for section in ("strategic", "region", "consumer"):
        items = content.get(section)
        if items is not None:
            _check(isinstance(items, list), f"{section} must be a list", errors)
            _check(len(items) <= 2,
                   f"{section} has {len(items)} stories; limit 2", errors)
            for i, story in enumerate(items or []):
                _check_story(story, f"{section}[{i}]", errors)
    gw = content.get("gulf_watch")
    if gw is not None:
        _check(isinstance(gw, dict), "gulf_watch must be an object", errors)
        for country in ("ksa", "uae"):
            items = gw.get(country) if isinstance(gw, dict) else None
            if items is not None:
                _check(isinstance(items, list),
                       f"gulf_watch.{country} must be a list", errors)
                _check(len(items) <= 2,
                       f"gulf_watch.{country} has {len(items)} items; limit 2",
                       errors)
                for i, item in enumerate(items or []):
                    for field in ("title", "link", "source", "summary"):
                        _check(field in item,
                               f"gulf_watch.{country}[{i}]: missing '{field}'",
                               errors)
    if "tip" in content:
        _check(isinstance(content["tip"], dict), "tip must be an object", errors)
        if isinstance(content["tip"], dict):
            _check(bool(content["tip"].get("title")),
                   "tip: missing 'title'", errors)
    if errors:
        raise ContentError("; ".join(errors))

    # Semantic rules the schema cannot express.
    pairs = content_to_pairs(content)
    story_fields = {a["link"]: d for a, d in pairs["reading_pairs"]}
    thirty = {"bullets": (content.get("thirty_seconds") or {}).get("bullets"),
              "number": content.get("number_of_week")}
    for status, msg in agent.validate_thirty_seconds(thirty, story_fields):
        if status == "FAIL":
            errors.append(msg)
    for country in ("ksa", "uae"):
        for item in (content.get("gulf_watch") or {}).get(country) or []:
            art = {"title": item.get("title"), "link": item.get("link"),
                   "source": item.get("source"), "summary": item.get("summary")}
            if agent.gulf_watch_summary(art) is None:
                errors.append(
                    f"gulf_watch.{country}: summary for "
                    f"'{item.get('title', '')[:40]}' is missing or over "
                    f"{agent.WORD_BUDGETS['gulf_watch_line']} words")
    if errors:
        raise ContentError("; ".join(errors))


def _story_pair(story, kind):
    """(article, data) for one content story. kind: lead/strategic/region/consumer.

    Phase 1b: the content file carries the canonical five-part fields
    (so_what, bullets, do_this_week). Legacy aliases (why_you_care,
    what_happened, tldr, leader_action, what_to_do) are filled from them
    so downstream consumers of the pair dict keep working."""
    bullets = story.get("bullets") or []
    article = {"title": story["headline"], "link": story["link"],
               "source": story["source"], "summary": " ".join(bullets)}
    data = {"tag": story.get("tag", ""), "headline": story["headline"],
            "so_what": story.get("so_what", ""),
            "bullets": bullets,
            "do_this_week": story.get("do_this_week", ""),
            "link": story["link"], "source": story["source"],
            "sources": story.get("sources") or [],
            "why_you_care": story.get("so_what", ""),
            "what_happened": " ".join(bullets),
            "in_plain_english": " ".join(bullets),
            "tldr": story.get("so_what", ""),
            "leader_action": story.get("do_this_week", ""),
            "what_to_do": story.get("do_this_week", ""),
            "gulf_lens": ""}
    return article, data


def content_to_pairs(content):
    """Split a validated content dict into the pairs the renderers take."""
    lead_art, lead_data = _story_pair(content["lead"], "lead")
    biz_pairs = [_story_pair(s, "strategic") for s in content["strategic"]]
    me_items = [_story_pair(s, "region") for s in content["region"]]
    eve_pairs = [_story_pair(s, "consumer") for s in content["consumer"]]
    gulf_watch = []
    for country in ("ksa", "uae"):
        for item in (content.get("gulf_watch") or {}).get(country) or []:
            gulf_watch.append({"title": item["title"], "link": item["link"],
                               "source": item["source"],
                               "summary": item["summary"],
                               "_gulf_country": country.upper()})
    reading_pairs = ([(lead_art, lead_data)] + biz_pairs + me_items + eve_pairs)
    anchors = {}
    for i, (art, _d) in enumerate(reading_pairs):
        anchors[art["link"]] = f"story-{i}"
    return {"lead": (lead_art, lead_data), "biz_pairs": biz_pairs,
            "me_items": me_items, "eve_pairs": eve_pairs,
            "gulf_watch": gulf_watch, "reading_pairs": reading_pairs,
            "anchors": anchors}


def render_web(content, pairs):
    """Render the web issue from content + pairs, via the shared template."""
    date = content["date"]
    issue_number = content["issue_number"]
    lead_art, lead_data = pairs["lead"]
    issue_url = f"{agent.PAGES_BASE_URL}/newsletters/newsletter_{date.replace('-', '_')}.html"
    og_image_url = f"{agent.PAGES_BASE_URL}/assets/signal_og_card.png"
    stories = [{"link": a["link"], "tag": (d or {}).get("tag"),
                "anchor": pairs["anchors"][a["link"]]}
               for a, d in pairs["reading_pairs"]]
    thirty = {"bullets": content["thirty_seconds"]["bullets"]}
    number = content.get("number_of_week") or {}
    number_anchor = pairs["anchors"].get(number.get("story_link", ""), "")
    _tags, _lead = agent._issue_meta_values(
        pairs["reading_pairs"], lead_art, lead_data)
    html = agent.HTML_TEMPLATE.format(
        date=date,
        issue_number=issue_number,
        business_cards="".join(
            agent.render_business_card(a, d, anchor=pairs["anchors"][a["link"]])
            for a, d in pairs["biz_pairs"]),
        everyday_cards="".join(
            agent.render_everyday_card(a, d, anchor=pairs["anchors"][a["link"]])
            for a, d in pairs["eve_pairs"]),
        middle_east_block=agent.render_middle_east_block(
            pairs["me_items"], pairs["gulf_watch"], anchors=pairs["anchors"]),
        viral_block=agent.render_viral_block(
            lead_art, lead_data, anchor=pairs["anchors"][lead_art["link"]]),
        tip_block=agent.render_tip_block(content["tip"]),
        hasan_angle=agent._hasan_angle_html(content.get("hasan_angle", "")),
        **agent._author_context(),
        take_block=agent.render_take_block(
            content["take"], agent._author_context()["author_photo_html"]),
        signup_url=agent.KIT_SIGNUP_URL,
        date_short=agent._date_short_display(date),
        issue_url=issue_url,
        og_image_url=og_image_url,
        email_capture_top=agent._email_capture_html(),
        email_capture_bottom=agent._email_capture_html(),
        share_bar=agent._share_bar_html(issue_url, issue_number),
        thirty_seconds_block=agent.render_thirty_seconds(thirty, stories),
        number_block=agent.render_number_block(number, anchor=number_anchor),
        reading_time="__READING_TIME__",
        issue_tags=_tags,
        issue_lead=agent._h(_lead, quote=True),
    )
    reading_time = agent.reading_time_text(agent.count_reading_words(html))
    return html.replace("__READING_TIME__", reading_time), reading_time


def render_email(content, pairs, reading_time):
    """Render the email issue from content + pairs."""
    lead_art, lead_data = pairs["lead"]
    story_tags = {a["link"]: (d or {}).get("tag")
                  for a, d in pairs["reading_pairs"]}
    return agent.build_email_html(
        content["issue_number"], content["date"], viral=lead_art,
        viral_data=lead_data, biz_pairs=pairs["biz_pairs"],
        eve_pairs=pairs["eve_pairs"], me_items=pairs["me_items"],
        gulf_watch=pairs["gulf_watch"], tip=content["tip"],
        thirty_seconds={"bullets": content["thirty_seconds"]["bullets"]},
        number_of_week=content.get("number_of_week"),
        story_tags=story_tags, take_text=content["take"],
        reading_time=reading_time,
        hasan_angle=content.get("hasan_angle", ""))


def build_issue(content_path, web_out=None, email_out=None, link_status_fn=None):
    """Build one issue from a content file. Returns (web_path, email_path).

    Runs tools/qa_issue.py on the rendered web HTML first and refuses to
    write anything when any check FAILs (raises SystemExit)."""
    with open(content_path, encoding="utf-8") as f:
        content = json.load(f)
    validate_content(content)
    if not content.get("take_approved"):
        print("  take_approved is false — the take has not been approved "
              "by Hasan; refusing to build")
        raise SystemExit(1)
    date = content["date"]
    web_out = web_out or os.path.join("review", f"newsletter_{date.replace('-', '_')}.html")
    email_out = email_out or os.path.join(
        "review", f"newsletter_{date.replace('-', '_')}_email.html")
    if content.get("demo"):
        for out in (web_out, email_out):
            if os.path.normpath(out).split(os.sep)[0] == "newsletters":
                raise SystemExit(
                    f"refusing to write demo content into newsletters/: {out}")
    pairs = content_to_pairs(content)
    html, reading_time = render_web(content, pairs)
    email_html = render_email(content, pairs, reading_time)

    # QA gate: run qa_issue.py on the rendered web HTML before writing.
    with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False,
                                     encoding="utf-8") as tmp:
        tmp.write(html)
        tmp_path = tmp.name
    try:
        passed, checks = qa_issue.check_issue(tmp_path, link_status_fn=link_status_fn)
    finally:
        os.unlink(tmp_path)
    for status, msg in checks:
        mark = {"PASS": "\u2713", "WARN": "\u26a0", "FAIL": "\u2717"}[status]
        print(f"  {mark} [{status}] {msg}")
    if not passed:
        print("  Builder refuses to write: qa_issue.py reported FAIL(s).")
        raise SystemExit(1)
    for out, text in ((web_out, html), (email_out, email_html)):
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        with open(out, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"  Wrote {out} ({len(text)} bytes)")
    return web_out, email_out


def main(argv):
    if len(argv) < 2 or argv[1] in ("-h", "--help"):
        print("usage: python tools/build_issue.py issues/content_YYYY_MM_DD.json "
              "[--web-out PATH] [--email-out PATH]", file=sys.stderr)
        return 2
    content_path = argv[1]
    web_out = email_out = None
    i = 2
    while i < len(argv):
        if argv[i] == "--web-out" and i + 1 < len(argv):
            web_out = argv[i + 1]
            i += 2
        elif argv[i] == "--email-out" and i + 1 < len(argv):
            email_out = argv[i + 1]
            i += 2
        else:
            print(f"build_issue.py: unknown argument: {argv[i]}", file=sys.stderr)
            return 2
    try:
        build_issue(content_path, web_out, email_out)
    except (ContentError, json.JSONDecodeError) as e:
        print(f"build_issue.py: {e}", file=sys.stderr)
        return 1
    except SystemExit as e:
        return int(e.code or 1)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
