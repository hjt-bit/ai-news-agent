#!/usr/bin/env python3
"""Build the SIGNAL #030 distribution kit (preview/030/kit.html).
All copy uses only fields from the approved content file.
Checks every character limit; reports FAIL before writing.
Rebuilt after Hasan's Nov 29 audit: full take headline everywhere except
the email subject (which keeps the 39-char excerpt, 60-char limit).
Launch note (#030 only): Kit preview = launch text; email gets a
launch line above the forward line (already in email-030.html); LinkedIn
post gets a launch second line + the take's closing question. X/Threads/
WhatsApp: no launch note. Kit is Hasan's only email — no beehiiv in this kit.
"""
import html as _html
import json
import sys

BASE = "https://hjt-bit.github.io/ai-news-agent/newsletters/newsletter_2026_11_30.html"
# Full take headline (54 chars) — used in LinkedIn post hook, X, Threads,
# WhatsApp, share image and LinkedIn newsletter title (per the audit).
HEADLINE = "AI's limits are now set by governments, not engineers."
# Excerpt (39 chars) — email subject only (60-char limit).
HEADLINE_SUBJECT = "AI's limits are now set by governments"
NUMBER = "80,000"
NUMBER_LINE = "Number of the week: 80,000 UAE federal staff in AI training"
ROWS = [
    "Two governments unveiled a personal AI agent two days apart.",
    "The chip rule reportedly halted Nvidia AI server shipments to four countries.",
    "OpenAI countersued Apple over trade secrets in the hardware race.",
    "The UAE is training federal staff to run agentic AI.",
    "Saudi Arabia is wiring itself to more subsea cables.",
]
LAUNCH_PREVIEW = "New look, half the length. This week: governments now set AI's limits."
LAUNCH_LI_LINE = "New format this week: a 4-minute read, built for your phone."
CLOSING_Q = "The question for Gulf leaders: is your service ready for customers who send an agent instead of calling?"
SUBJECT = f"SIGNAL #030: {HEADLINE_SUBJECT}"
KIT_FORM = "https://signal-6.kit.com/70ccec5969"

def utm(channel, medium="social"):
    return f"{BASE}?utm_source={channel}&utm_medium={medium}&utm_campaign=signal-030"

def x_count(text):
    """X counts every URL as 23 chars (t.co)."""
    import re
    n = 0
    for m in re.finditer(r"https?://\S+", text):
        n += 23
        text = text.replace(m.group(0), "", 1)
    return len(text) + n

fails = []
def check(name, text, limit, counter=len, need_headline=True, need_link=True, headline=None):
    n = counter(text)
    ok = n <= limit
    if need_headline:
        ok = ok and (headline or HEADLINE) in text
    if need_link:
        ok = ok and ("http" in text)
    status = "PASS" if ok else "FAIL"
    print(f"{status} {name}: {n}/{limit} chars")
    if not ok:
        fails.append(f"{name}: {n}/{limit}")
    return n

# --- Kit email ---
check("Kit subject", SUBJECT, 60, need_link=False, headline=HEADLINE_SUBJECT)
check("Kit preview (launch)", LAUNCH_PREVIEW, 90, counter=lambda t: len(t), need_headline=False, need_link=False)
print("NOTE Kit preview is the launch note (no exact headline, no link) — per Hasan's #030 launch note.")

# --- LinkedIn post: hook, launch line, closing question, 5 rows, link, sign-off, hashtags ---
li_link = utm("linkedin")
li_post = (
    f"{HEADLINE}\n"
    f"{LAUNCH_LI_LINE}\n"
    f"{CLOSING_Q}\n"
    + "\n".join(ROWS)
    + f"\n{li_link}\n"
    f"Get SIGNAL every Monday: {KIT_FORM}\n"
    f"\u2014 Hasan\n"
    f"Views are my own.\n"
    f"#AI #AIAgents #MENA"
)
check("LinkedIn post", li_post, 1300)

# --- X post: full headline + one fact with context + link ---
x_link = utm("x")
x_post = f"{HEADLINE} The UAE is training 80,000 federal staff to run agentic AI. {x_link}"
check("X post", x_post, 280, counter=x_count)
x_thread = [f"{ROWS[0]} {x_link}"] + ROWS[1:]
for i, p in enumerate(x_thread, 1):
    if i == 1:
        check(f"X thread post {i}", p, 280, counter=x_count, need_headline=False, need_link=True)
    else:
        check(f"X thread post {i}", p, 280, counter=x_count, need_headline=False, need_link=False)

# --- Threads ---
th_link = utm("threads")
th_post = f"{HEADLINE} " + " ".join(ROWS[:3]) + f" {th_link}"
check("Threads post", th_post, 500)

# --- WhatsApp ---
# Full headline + first 3 rows + link = 409 chars (over the 400 limit), so
# WhatsApp uses rows 1, 2 and 4 (Lead, Nvidia halt, UAE training) = 396.
# The full headline and the UTM link are kept; OpenAI v Apple (row 3) is
# covered in the LinkedIn post, X thread and Threads.
wa_link = utm("whatsapp")
wa_post = f"{HEADLINE} " + " ".join([ROWS[0], ROWS[1], ROWS[3]]) + f" {wa_link}"
check("WhatsApp message", wa_post, 400)

if fails:
    print("\nFAILURES — not writing kit:")
    for f in fails:
        print(" -", f)
    sys.exit(1)

print("\nAll channel limits PASS. Writing kit.")

# --- LinkedIn newsletter body (five-part format; headings, bold, bullets, links only) ---
# TAKE C verbatim (approved by Hasan, Nov 29 final command).
TAKE = ("AI's limits are now set by governments, not engineers. "
        "Washington's chip rule has reportedly halted Nvidia AI server shipments to four countries. "
        "Two days apart, the UAE and Saudi Arabia unveiled personal AI agents for government services, both due in early 2027. "
        "The question for Gulf leaders: is your service ready for customers who send an agent instead of calling?")
LI_BODY = f"""**{HEADLINE}**

{TAKE}

## The Lead

**Two Gulf governments unveil personal AI agents**

**So what:** The race is now about whose government actually works for its citizens, by voice.

- Mira, the UAE's AI concierge, was unveiled November 23; first services open March 2027.
- Tawakkalna's AI assistant was announced November 25, launching in the first quarter of 2027.
- Mira guides users by voice through government services in their own words.
- SDAIA is trialling it with 500 users, expanding to thousands before launch.

**Do this week:** Ask your team what a personal AI agent would do for your customers.

Sources: [UAE Government](https://www.moca.gov.ae/en/media/news/mohammed-bin-rashid-witnesses-launch-of-new-uae-government-services-model--ai-concierge-agent--mira) · [Saudi Press Agency](https://www.spa.gov.sa/en/N2736029)

## Strategy

**The BIS rule from #029 is already biting**

**So what:** The FT reports export controls now reach finished servers, not just chips.

- The BIS rule took effect November 19 and requires a licence for advanced chips.
- Dell and Supermicro told buyers Nvidia would not allow their orders to ship.
- Nvidia, Dell and Supermicro did not comment on the halt.

**Do this week:** Check whether your AI suppliers ship through the four affected countries.

Source: [Financial Times](https://www.ft.com/content/7838a715-07d4-4605-aa60-21f5af2b2370)

**OpenAI countersues Apple over trade secrets**

**So what:** The AI hardware race is now a court fight, and the winner may be decided by who controls suppliers and engineers.

- OpenAI filed the countersuit November 27, alleging Apple stole hardware secrets.
- Apple calls it a distraction from its own July suit.
- Trial is set for July 19, 2027.

**Do this week:** Brief your legal team on trade-secret risk in your AI supply chain.

Source: [Reuters](https://www.reuters.com/technology/openai-countersues-apple-stealing-trade-secrets-ft-reports-2026-11-27/)

## The Gulf

**UAE trains 80,000 federal staff for agentic AI**

**So what:** A staffing plan for the target of moving half of federal operations onto agentic AI within two years.

- The programme launched November 27, with 17 partners building the FedAI platform.
- Federal entities get one shared platform instead of separate procurements.
- Sovereign hosting keeps government data inside the UAE.

**Do this week:** Find out which federal services your UAE customers use most.

Sources: [WAM](https://www.wam.ae/en/article/c3gt65y-presence-mansour-bin-zayed-uae-government-launches) · [Dubai Media Office](https://mediaoffice.ae/en/news/2026/novemebr/27-11/hamdan-bin-mohammed-witnessed-the-uae-governments-announcement)

**Saudi Arabia wires itself to more subsea cables**

**So what:** Connectivity is the quiet half of the AI build-out.

- Saudi Arabia plans over 20 subsea cables.
- The digital economy is nearing $133 billion.
- The cables will connect eastern and western markets and north-south routes.

**Do this week:** Map which of your Gulf customers depend on subsea cable routes.

Source: [The Middle East Observer](https://meobserver.news/technology/2026/11/26/saudi-arabia-plans-over-20-subsea-cables-as-digital-economy-nears-133bn/)

**Also this week in the Gulf**

- **Mawj raises Series A for Saudi-dialect voice agents** — Arabic voice AI is now a fundable Saudi category, handling over 70% of interactions without a human. ([The SaaS News](https://www.thesaasnews.com/news/saudi-ai-startup-mawj-raises-series-a/))
- **MBZUAI funds 42 future AI leaders** — Abu Dhabi is backing teenagers with Olympiad medals. ([Aletihad](https://en.aletihad.ae/news/uae/4708524/mbzuai-awards-tahnoon-bin-zayed-scholarship-in-ai-excellence))

## Consumer

**Nothing's first AI device is earbuds that take notes**

**So what:** The screenless AI race found its most wearable form: earbuds that record what you'd forget.

- Nothing announced Ear (note) November 25, its first AI device.
- The earbuds record, transcribe and summarise conversations.
- No pricing yet; recording raises consent questions.

**Do this week:** Poll your team on earbuds that take meeting notes.

Source: [Engadget](https://www.engadget.com/2328122/nothings-ear-note-is-a-pair-of-earbuds-with-built-in-ai-notetaking/)

**Claude now installs the apps it builds for you**

**So what:** The chatbot becomes software you keep, with its own icon and dock place.

- Anthropic launched desktop artifacts November 24 for Mac and Windows.
- Artifacts install as apps with their own icon.
- Full access is powerful; Anthropic does not review apps before install.

**Do this week:** Install one Claude artifact you trust as a desktop app.

Source: [Notebookcheck](https://www.notebookcheck.net/Claude-artifacts-become-desktop-apps-What-full-access-lets-them-do.1459673.0.html)

## Tip of the week

**Let Gemini compare prices before you pay**

Gemini can now compare prices inside supported shopping apps. Open a product page, ask Gemini to check the price elsewhere, and it will compare before you buy.

**Try this:** Open a product page in a supported shopping app, ask Gemini to compare the price, and check the retailer's own site before you pay.

[Gemini](https://mobile.androidauthority.com/google-gemini-overlay-shopping-context-suggestions-3739210/)

Read the full issue: {utm("linkedin")}"""

def esc(t):
    return _html.escape(t)

def copybox(title, meta, text):
    return (f"<section style=\"margin:0 0 28px 0;\">"
            f"<h2 style=\"font-family:Arial,sans-serif;font-size:18px;margin:0 0 4px 0;\">{esc(title)}</h2>"
            f"<p style=\"font-family:Arial,sans-serif;font-size:12px;color:#4a5468;margin:0 0 8px 0;\">{esc(meta)}</p>"
            f"<textarea readonly rows=\"{max(4, min(22, text.count(chr(10)) + 3))}\" "
            f"style=\"width:100%;box-sizing:border-box;font-family:Arial,sans-serif;font-size:13px;line-height:1.5;padding:10px;border:1px solid #d9dfe9;border-radius:6px;\">{esc(text)}</textarea>"
            f"</section>")

kit = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>SIGNAL #030 — Distribution Kit (private)</title>
</head>
<body style="margin:0;padding:24px 16px;background:#eef1f7;font-family:Arial,Helvetica,sans-serif;color:#111827;">
<div style="max-width:680px;margin:0 auto;background:#ffffff;padding:24px;border-radius:12px;">
<h1 style="font-size:24px;margin:0 0 4px 0;">SIGNAL #030 — Distribution Kit</h1>
<p style="font-size:13px;color:#4a5468;margin:0 0 16px 0;">Private page (noindex). Issue date Monday 30 Nov 2026. Launch Monday 08:00 GST. All copy uses only the approved content file. Take headline (for hooks/posts): &ldquo;{esc(HEADLINE)}&rdquo; (54 chars, full). Email subject keeps the 39-char excerpt.</p>
<img src="share-030.png" alt="SIGNAL #030 share image" width="1200" height="630" style="width:100%;height:auto;border-radius:8px;display:block;margin:0 0 8px 0;">
<p style="font-size:12px;color:#4a5468;margin:0 0 20px 0;">Share image 1200&times;630 &middot; <a href="share-030.png">share-030.png</a> &middot; LinkedIn cover 1920&times;1080 &middot; <a href="linkedin-cover-030.png">linkedin-cover-030.png</a></p>
<h2 style="font-size:18px;margin:0 0 8px 0;">Sunday evening checklist</h2>
<ul style="font-size:13px;line-height:1.8;margin:0 0 24px 0;padding-left:20px;">
<li>☐ Web issue previewed: <a href="../newsletters/newsletter_2026_11_30.html">newsletter_2026_11_30.html</a> (noindex until confirmed)</li>
<li>☐ Kit email draft created (subject + launch preview below) — do NOT send/schedule yet</li>
<li>☐ LinkedIn newsletter published (title + body + cover below)</li>
<li>☐ LinkedIn post published (below)</li>
<li>☐ X post published (below) — thread optional</li>
<li>☐ Threads post published (below)</li>
<li>☐ WhatsApp message sent (below)</li>
</ul>
{copybox("Kit email", f"Subject ({len(SUBJECT)}/60 chars) · Preview ({len(LAUNCH_PREVIEW)}/90 chars, launch note this week) · HTML: email-030.html (launch line above the forward line)", f"Subject: {SUBJECT}\nPreview: {LAUNCH_PREVIEW}\nHTML file: email-030.html")}
{copybox("LinkedIn newsletter", "Title (full headline) · Body in five-part format (headings, bold, bullets, links only) · Cover: linkedin-cover-030.png (1920×1080)", f"Title: SIGNAL #030 — {HEADLINE}\n\n{LI_BODY}")}
{copybox("LinkedIn post", f"{len(li_post)}/1300 chars · ≤3 hashtags · Launch note is the 2nd line, closing question 3rd", li_post)}
{copybox("X post", f"{x_count(x_post)}/280 X-counted chars", x_post)}
{copybox("X thread (optional, 5 posts)", "One “30 seconds” row per post; link on post 1.", chr(10).join(f"Post {i}: {p}" for i, p in enumerate(x_thread, 1)))}
{copybox("Threads post", f"{len(th_post)}/500 chars", th_post)}
{copybox("WhatsApp message", f"{len(wa_post)}/400 chars", wa_post)}
<p style="font-size:12px;color:#4a5468;">UTM: every archive link carries utm_source=&lt;channel&gt;&amp;utm_medium=social|email&amp;utm_campaign=signal-030. Web issue: <a href="../newsletters/newsletter_2026_11_30.html">newsletter_2026_11_30.html</a>.</p>
</div>
</body>
</html>
"""
open("preview/030/kit.html", "w").write(kit)
print("Wrote preview/030/kit.html")
