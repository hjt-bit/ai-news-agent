#!/usr/bin/env python3
"""Build the SIGNAL distribution kit (preview/NNN/kit.html) from an
approved content file. Generalizes preview/030/build_kit.py.

Usage:
    python tools/build_kit.py issues/content_YYYY_MM_DD.json preview/NNN
    python tools/build_kit.py issues/content_YYYY_MM_DD.json preview/NNN \
        --subject-headline "Short headline for the email subject"

All copy uses only fields from the content file (no new facts). The take
headline is the take's first sentence, used word for word everywhere; the
Kit email subject uses a headline excerpt only when the full headline
would break the 60-char subject limit. --subject-headline supplies
Hasan's own approved short headline for the subject (e.g. the take's
angle label) when the first sentence cannot be excerpted to fit; it is
validated against the same 60-char limit and the kit is NOT written if
it does not fit. Every link carries UTM tags
(utm_source=<channel>&utm_medium=social|email&utm_campaign=signal-NNN).
Every character limit is checked before writing; any FAIL is reported
and the kit is NOT written (same fail-closed rule as the #030 builder).
Kit is Hasan's only email channel.
"""
import html as _html
import itertools
import json
import os
import re
import sys
from datetime import datetime

PAGES_BASE_URL = "https://hjt-bit.github.io/ai-news-agent"
KIT_SIGNUP_URL = "https://signal-6.kit.com/70ccec5969"

SUBJECT_LIMIT = 60
PREVIEW_LIMIT = 90
LINKEDIN_POST_LIMIT = 1300
X_LIMIT = 280
THREADS_LIMIT = 500
WHATSAPP_LIMIT = 400

_SENTENCE_END = re.compile(r"^(.*?[.!?])(?=\s|$)", re.DOTALL)


def take_headline(take):
    """The take headline is the take's first sentence, word for word."""
    take = (take or "").strip()
    m = _SENTENCE_END.match(take)
    return m.group(1).strip() if m else take


def subject_headline(headline, issue_number):
    """Headline for the Kit subject ('SIGNAL #NNN: <headline>', <=60).

    The full headline when it fits; otherwise the headline with trailing
    comma clauses dropped, one at a time (as #030 did). Returns None when
    no excerpt fits — the headline needs Hasan's edit, not silent
    truncation mid-word."""
    prefix = f"SIGNAL #{issue_number}: "
    if len(prefix + headline) <= SUBJECT_LIMIT:
        return headline
    excerpt = headline.rstrip(".!?").strip()
    while len(prefix + excerpt) > SUBJECT_LIMIT and ", " in excerpt:
        excerpt = excerpt.rsplit(", ", 1)[0].strip()
    if len(prefix + excerpt) <= SUBJECT_LIMIT:
        return excerpt
    return None


def utm(base, channel, medium, issue_number):
    return (f"{base}?utm_source={channel}&utm_medium={medium}"
            f"&utm_campaign=signal-{issue_number}")


def x_count(text):
    """X counts every URL as 23 chars (t.co)."""
    n = 0
    for m in re.finditer(r"https?://\S+", text):
        n += 23
        text = text.replace(m.group(0), "", 1)
    return len(text) + n


def pick_rows(rows, headline, link, limit, count=3):
    """Pick `count` '30 seconds' rows that fit with headline + link.

    Tries combinations in order (earliest rows first) so the earliest
    rows win whenever they fit; returns None when no combination fits."""
    for combo in itertools.combinations(range(len(rows)), count):
        text = (headline + " "
                + " ".join(rows[i] for i in combo) + " " + link)
        if len(text) <= limit:
            return [rows[i] for i in combo]
    return None


def _story_block(story):
    """One story in the LinkedIn newsletter five-part format."""
    lines = [f"**{story['headline']}**", "",
             f"**So what:** {story.get('so_what', '')}", ""]
    for bullet in story.get("bullets") or []:
        lines.append(f"- {bullet}")
    if story.get("do_this_week"):
        lines += ["", f"**Do this week:** {story['do_this_week']}"]
    sources = story.get("sources") or []
    if sources:
        label = "Sources" if len(sources) > 1 else "Source"
        links = " \u00b7 ".join(f"[{s['name']}]({s['url']})" for s in sources)
        lines += ["", f"{label}: {links}"]
    return "\n".join(lines)


def _linkedin_body(content, headline, base, issue_number):
    """LinkedIn newsletter body: take + five-part sections + tip."""
    parts = [f"**{headline}**", "", content["take"], ""]
    sections = [("The Lead", [content["lead"]]),
                ("Strategy", content.get("strategic") or []),
                ("The Gulf", content.get("region") or []),
                ("Consumer", content.get("consumer") or [])]
    for name, stories in sections:
        if not stories:
            continue
        parts += [f"## {name}", ""]
        for story in stories:
            parts += [_story_block(story), ""]
        if name == "The Gulf":
            gw = []
            for country in ("ksa", "uae"):
                gw += (content.get("gulf_watch") or {}).get(country) or []
            if gw:
                parts += ["**Also this week in the Gulf**", ""]
                for item in gw:
                    parts.append(
                        f"- **{item['title']}** \u2014 {item['summary']} "
                        f"([{item['source']}]({item['link']}))")
                parts.append("")
    tip = content.get("tip") or {}
    if tip.get("title"):
        parts += ["## Tip of the week", "", f"**{tip['title']}**", ""]
        if tip.get("what"):
            parts += [tip["what"], ""]
        if tip.get("try_this"):
            parts += [f"**Try this:** {tip['try_this']}", ""]
        if tip.get("link_url"):
            parts += [f"[{tip.get('link_label') or 'Link'}]({tip['link_url']})", ""]
    parts.append(
        f"Read the full issue: {utm(base, 'linkedin', 'social', issue_number)}")
    return "\n".join(parts).strip()


def build_texts(content, subject_headline_override=None):
    """Build every channel text from a content dict. Pure (no I/O).

    Returns a dict with the texts plus the pieces the checks and the
    HTML renderer need (headline, rows, chosen row subsets).
    subject_headline_override, when given, is Hasan's approved short
    headline for the Kit email subject (used only there); every other
    channel text still uses the take's first sentence word for word.
    The override is validated by check_texts against the same 60-char
    subject limit — it is NOT silently truncated."""
    nnn = content["issue_number"]
    date = content["date"]
    take = content["take"]
    headline = take_headline(take)
    if subject_headline_override is not None:
        subj = subject_headline_override.strip()
    else:
        subj = subject_headline(headline, nnn)
    base = (f"{PAGES_BASE_URL}/newsletters/"
            f"newsletter_{date.replace('-', '_')}.html")
    rows = [b["text"] for b in content["thirty_seconds"]["bullets"]]
    number = content.get("number_of_week") or {}
    figure = number.get("figure", "")
    context = number.get("context", "")
    number_line = f"Number of the week: {figure} {context}".strip()
    number_sentence = (number_line if number_line[-1:] in ".!?"
                       else number_line + ".")

    subject = f"SIGNAL #{nnn}: {subj}" if subj is not None \
        else f"SIGNAL #{nnn}: {headline}"
    preview = rows[0] if rows else ""

    li_link = utm(base, "linkedin", "social", nnn)
    li_post = (
        f"{headline}\n"
        + "\n".join(rows)
        + f"\n{li_link}\n"
        f"Get SIGNAL every Monday: {KIT_SIGNUP_URL}\n"
        f"\u2014 Hasan\n"
        f"Views are my own.\n"
        f"#AI #AIAgents #MENA"
    )

    x_link = utm(base, "x", "social", nnn)
    x_post = f"{headline} {number_sentence} {x_link}"
    x_thread = [f"{rows[0]} {x_link}"] + rows[1:] if rows else []

    th_link = utm(base, "threads", "social", nnn)
    th_rows = pick_rows(rows, headline, th_link, THREADS_LIMIT, 3)
    th_post = (f"{headline} " + " ".join(th_rows or rows[:3])
               + f" {th_link}")

    wa_link = utm(base, "whatsapp", "social", nnn)
    wa_rows = pick_rows(rows, headline, wa_link, WHATSAPP_LIMIT, 3)
    wa_post = (f"{headline} " + " ".join(wa_rows or rows[:3])
               + f" {wa_link}")

    return {
        "issue_number": nnn, "date": date, "take": take,
        "headline": headline, "subject_headline": subj,
        "subject": subject, "preview": preview,
        "linkedin_title": f"SIGNAL #{nnn} \u2014 {headline}",
        "linkedin_body": _linkedin_body(content, headline, base, nnn),
        "linkedin_post": li_post,
        "x_post": x_post, "x_thread": x_thread,
        "threads_post": th_post, "threads_rows": th_rows,
        "whatsapp_post": wa_post, "whatsapp_rows": wa_rows,
        "rows": rows, "number_figure": figure, "number_line": number_line,
        "base_url": base,
    }


def check_texts(texts):
    """Check every channel text against its limit, headline and link.

    Returns the list of FAILs (empty means every check passed). Prints
    one PASS/FAIL line per check, mirroring preview/030/build_kit.py."""
    fails = []

    def check(name, text, limit, counter=len, need_headline=True,
              need_link=True, headline=None):
        n = counter(text)
        ok = limit is None or n <= limit
        if need_headline:
            ok = ok and (headline or texts["headline"]) in text
        if need_link:
            ok = ok and "http" in text
        status = "PASS" if ok else "FAIL"
        shown = f"{n}/{limit}" if limit is not None else f"{n} chars"
        print(f"{status} {name}: {shown}")
        if not ok:
            fails.append(f"{name}: {shown}")
        return n

    headline = texts["headline"]
    subj = texts["subject_headline"]
    if subj is None:
        msg = ("Kit subject: take headline does not fit 60 chars even "
               "as an excerpt")
        print(f"FAIL {msg}")
        fails.append(msg)
    check("Kit subject", texts["subject"], SUBJECT_LIMIT,
          need_link=False, headline=subj or headline)
    check("Kit preview", texts["preview"], PREVIEW_LIMIT,
          need_headline=False, need_link=False)
    check("LinkedIn post", texts["linkedin_post"], LINKEDIN_POST_LIMIT)
    check("X post", texts["x_post"], X_LIMIT, counter=x_count)
    if texts["number_figure"] \
            and texts["number_figure"] not in texts["x_post"]:
        fails.append("X post: missing the Number of the week figure")
        print("FAIL X post: missing the Number of the week figure")
    for i, post in enumerate(texts["x_thread"], 1):
        check(f"X thread post {i}", post, X_LIMIT, counter=x_count,
              need_headline=False, need_link=(i == 1))
    check("Threads post", texts["threads_post"], THREADS_LIMIT)
    if texts.get("threads_rows") is None:
        fails.append("Threads post: 3 rows do not fit in 500 chars")
        print("FAIL Threads post: 3 rows do not fit in 500 chars")
    check("WhatsApp message", texts["whatsapp_post"], WHATSAPP_LIMIT)
    if texts.get("whatsapp_rows") is None:
        fails.append("WhatsApp message: 3 rows do not fit in 400 chars")
        print("FAIL WhatsApp message: 3 rows do not fit in 400 chars")
    # LinkedIn newsletter body: no length limit; must carry the headline
    # and a link (the read-full-issue UTM link).
    check("LinkedIn newsletter body", texts["linkedin_body"], None)
    if len(texts["rows"]) != 5:
        fails.append(
            f"thirty_seconds: expected 5 rows, got {len(texts['rows'])}")
        print(f"FAIL thirty_seconds: expected 5 rows, "
              f"got {len(texts['rows'])}")
    return fails


def _esc(t):
    return _html.escape(t)


def _copybox(title, meta, text):
    return (f"<section style=\"margin:0 0 28px 0;\">"
            f"<h2 style=\"font-family:Arial,sans-serif;font-size:18px;margin:0 0 4px 0;\">{_esc(title)}</h2>"
            f"<p style=\"font-family:Arial,sans-serif;font-size:12px;color:#4a5468;margin:0 0 8px 0;\">{_esc(meta)}</p>"
            f"<textarea readonly rows=\"{max(4, min(22, text.count(chr(10)) + 3))}\" "
            f"style=\"width:100%;box-sizing:border-box;font-family:Arial,sans-serif;font-size:13px;line-height:1.5;padding:10px;border:1px solid #d9dfe9;border-radius:6px;\">{_esc(text)}</textarea>"
            f"</section>")


def render_kit_html(content, texts, preview_dir):
    """Render preview_dir/kit.html. Call only after check_texts passes."""
    nnn = texts["issue_number"]
    date = texts["date"]
    headline = texts["headline"]
    subj = texts["subject_headline"]
    d = datetime.strptime(date, "%Y-%m-%d")
    date_long = f"{d.strftime('%A')} {d.day} {d.strftime('%b %Y')}"
    date_us = date.replace("-", "_")
    share_name = f"share-{nnn}.png"
    cover_name = f"linkedin-cover-{nnn}.png"
    share_exists = os.path.exists(os.path.join(preview_dir, share_name))
    cover_exists = os.path.exists(os.path.join(preview_dir, cover_name))
    if subj == headline:
        subj_note = f"({len(headline)} chars, full)"
    else:
        subj_note = (f"({len(headline)} chars; email subject uses a "
                     f"{len(subj)}-char excerpt)")

    if share_exists:
        share_block = (
            f"<img src=\"{share_name}\" alt=\"SIGNAL #{nnn} share image\" "
            f"width=\"1200\" height=\"630\" style=\"width:100%;height:auto;"
            f"border-radius:8px;display:block;margin:0 0 8px 0;\">"
            f"<p style=\"font-size:12px;color:#4a5468;margin:0 0 20px 0;\">"
            f"Share image 1200&times;630 &middot; "
            f"<a href=\"{share_name}\">{share_name}</a>"
            + (f" &middot; LinkedIn cover 1920&times;1080 &middot; "
               f"<a href=\"{cover_name}\">{cover_name}</a>"
               if cover_exists else "")
            + "</p>")
    else:
        share_block = (
            f"<p style=\"font-size:12px;color:#4a5468;margin:0 0 20px 0;\">"
            f"Share image not yet created: {share_name} (1200&times;630) "
            f"&mdash; see checklist below.</p>")

    checklist = [
        f"\u2610 Web issue previewed: "
        f"<a href=\"../newsletters/newsletter_{date_us}.html\">"
        f"newsletter_{date_us}.html</a> (noindex until confirmed)",
    ]
    if not share_exists:
        checklist.append(f"\u2610 Share image created: {share_name} "
                         f"(1200&times;630)")
    if not cover_exists:
        checklist.append(f"\u2610 LinkedIn cover created: {cover_name} "
                         f"(1920&times;1080)")
    checklist += [
        "\u2610 Kit email draft created (subject + preview below) "
        "\u2014 do NOT send/schedule yet",
        "\u2610 LinkedIn newsletter published (title + body + cover below)",
        "\u2610 LinkedIn post published (below)",
        "\u2610 X post published (below) \u2014 thread optional",
        "\u2610 Threads post published (below)",
        "\u2610 WhatsApp message sent (below)",
    ]
    checklist_html = "\n".join(f"<li>{item}</li>" for item in checklist)

    cover_meta = (f"Cover: {cover_name} (1920&times;1080)"
                  if cover_exists else
                  f"Cover: {cover_name} (1920&times;1080) \u2014 not yet created")
    kit = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>SIGNAL #{nnn} — Distribution Kit (private)</title>
</head>
<body style="margin:0;padding:24px 16px;background:#eef1f7;font-family:Arial,Helvetica,sans-serif;color:#111827;">
<div style="max-width:680px;margin:0 auto;background:#ffffff;padding:24px;border-radius:12px;">
<h1 style="font-size:24px;margin:0 0 4px 0;">SIGNAL #{nnn} — Distribution Kit</h1>
<p style="font-size:13px;color:#4a5468;margin:0 0 16px 0;">Private page (noindex). Issue date {date_long}. All copy uses only the approved content file. Take headline (for hooks/posts): &ldquo;{_esc(headline)}&rdquo; {subj_note}.</p>
{share_block}
<h2 style="font-size:18px;margin:0 0 8px 0;">Sunday evening checklist</h2>
<ul style="font-size:13px;line-height:1.8;margin:0 0 24px 0;padding-left:20px;">
{checklist_html}
</ul>
{_copybox("Kit email", f"Subject ({len(texts['subject'])}/60 chars) · Preview ({len(texts['preview'])}/90 chars) · HTML: email-{nnn}.html", f"Subject: {texts['subject']}\nPreview: {texts['preview']}\nHTML file: email-{nnn}.html")}
{_copybox("LinkedIn newsletter", f"Title (full headline) · Body in five-part format (headings, bold, bullets, links only) · {cover_meta}", f"Title: {texts['linkedin_title']}\n\n{texts['linkedin_body']}")}
{_copybox("LinkedIn post", f"{len(texts['linkedin_post'])}/1300 chars · ≤3 hashtags", texts["linkedin_post"])}
{_copybox("X post", f"{x_count(texts['x_post'])}/280 X-counted chars", texts["x_post"])}
{_copybox("X thread (optional, 5 posts)", "One “30 seconds” row per post; link on post 1.", chr(10).join(f"Post {i}: {p}" for i, p in enumerate(texts["x_thread"], 1)))}
{_copybox("Threads post", f"{len(texts['threads_post'])}/500 chars", texts["threads_post"])}
{_copybox("WhatsApp message", f"{len(texts['whatsapp_post'])}/400 chars", texts["whatsapp_post"])}
<p style="font-size:12px;color:#4a5468;">UTM: every archive link carries utm_source=&lt;channel&gt;&amp;utm_medium=social|email&amp;utm_campaign=signal-{nnn}. Web issue: <a href="../newsletters/newsletter_{date_us}.html">newsletter_{date_us}.html</a>.</p>
</div>
</body>
</html>
"""
    return kit


def build_kit(content_path, preview_dir, subject_headline_override=None):
    """Build the distribution kit from a content file.

    Returns (kit_path, fails): on success the path of the written
    preview_dir/kit.html and an empty fails list; on any FAIL returns
    (None, fails) and writes nothing."""
    with open(content_path, encoding="utf-8") as f:
        content = json.load(f)
    for field in ("issue_number", "date", "take", "thirty_seconds",
                  "number_of_week", "lead", "strategic", "region",
                  "gulf_watch", "consumer", "tip"):
        if field not in content:
            raise ValueError(f"build_kit: content file is missing '{field}'")
    texts = build_texts(content, subject_headline_override)
    fails = check_texts(texts)
    if fails:
        print("\nFAILURES — not writing kit:")
        for f in fails:
            print(" -", f)
        return None, fails
    print("\nAll channel limits PASS. Writing kit.")
    os.makedirs(preview_dir, exist_ok=True)
    kit_path = os.path.join(preview_dir, "kit.html")
    with open(kit_path, "w", encoding="utf-8") as f:
        f.write(render_kit_html(content, texts, preview_dir))
    print(f"Wrote {kit_path}")
    return kit_path, []


def main(argv):
    if len(argv) < 3 or argv[1] in ("-h", "--help"):
        print("usage: python tools/build_kit.py "
              "issues/content_YYYY_MM_DD.json preview/NNN "
              "[--subject-headline TEXT]", file=sys.stderr)
        return 2
    subject_headline_override = None
    i = 3
    while i < len(argv):
        if argv[i] == "--subject-headline" and i + 1 < len(argv):
            subject_headline_override = argv[i + 1]
            i += 2
        else:
            print(f"build_kit.py: unknown argument: {argv[i]}",
                  file=sys.stderr)
            return 2
    try:
        _kit_path, fails = build_kit(argv[1], argv[2],
                                     subject_headline_override)
    except (ValueError, json.JSONDecodeError, OSError) as e:
        print(f"build_kit.py: {e}", file=sys.stderr)
        return 1
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
