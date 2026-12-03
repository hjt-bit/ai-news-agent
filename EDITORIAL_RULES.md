# EDITORIAL RULES FOR SIGNAL — apply to every issue

Noted 2026-09-28 from Hasan. Rules 1–9 ENCODED IN CODE as v12.14 (2026-09-30).
Rule 10 (Threads-native format, decided Sep 28 2026) ENCODED as v12.15 (2026-09-30).
Rule 11 (seven-day window + a link for every named source, decided Nov 15 2026) ENCODED as v12.18 (2026-11-15).
Rules 12–15 (word budgets, style sheet, link domains, visual system, decided Nov 28 2026) ENCODED as v12.19 (2026-11-28).
Rules 12 and 15 updated Nov 28 2026 by Phase 1b (five-part story format, tighter budgets, mobile fixes).
Packaging rule: every v12.x change updates BOTH agent.py and agent_v10.py.

## AUDIENCE
Senior leaders in the GCC, especially Saudi Arabia and the UAE: executives,
founders, and heads of marketing, sales, and operations. Most are not engineers.
They read on mobile, on Monday morning, in under five minutes.

## 1. ACCURACY COMES FIRST
- Read the full source article before summarizing it, not just the headline or meta description.
- Get the direction of every deal right: who pays whom, who invests in whom, who gets equity.
  Bad example (#021): "Anthropic's $11.6B investment in Akamai." This was wrong.
  Anthropic is a customer committing to spend $11.6B on Akamai's cloud, and Akamai
  gave Anthropic a warrant for up to ~5% of its stock.
- Do not state any number, name, or claim that isn't in the source.
- Every link must point to the exact page described. Do not construct URLs.
- If you are unsure about a fact, leave it out.

## 2. "SO WHAT" MUST ADD INSIGHT
- Never restate the headline in different words.
  Bad: "Training 30,000 partners means increased capabilities."
- Answer one of these: What does this signal about where AI is heading? What
  changes for a business in the Gulf? What is the non-obvious angle?
  Good (#021 lead): "This is a bet on CPUs, not GPUs: agents running tasks need
  general-purpose compute. It also flips the usual 'supplier invests in AI lab'
  deal. Here the supplier gives the customer equity."
- Keep it to ONE sentence, 30 words or fewer. It replaces both the old
  "Why you care" line and the "Gulf lens" line: a Gulf angle goes inside
  "So what" only when it is specific (it names a KSA or UAE sector, regulator,
  or buyer type the source supports). At most 3 stories per issue carry one.
  Never start a sentence with "For Gulf buyers".

## 3. "DO THIS WEEK" MUST BE REALISTIC FOR THE READER
- The action must be something a non-technical executive could do this week.
  One action, 15 words or fewer. Vary the verbs across stories.
- Never tell readers to negotiate with the companies in the story, or to
  "implement" a model, API, or technical tool.
- Good actions: ask your team a specific question, review a specific budget line
  or vendor contract, run a small pilot, brief the board, or watch for a
  specific signal.
- If no realistic action exists, write "Watch:" plus what to monitor instead.

## 4. REGIONAL SECTION (GULF WATCH) — EXPANDED (Sep 28 2026 addendum)
- Bigger Middle East section than today; more Saudi sources.
- Saudi source list (also in GitHub issue #2): official/primary — SDAIA
  (sdaia.gov.sa), CST (cst.gov.sa), SAMA (sama.gov.sa), PIF (pif.gov.sa), MISA
  (misa.gov.sa), Monsha'at (monshaat.gov.sa), NCA (nca.gov.sa), RDIA, Saudi
  Exchange/Tadawul announcements (saudiexchange.sa), SPA English (spa.gov.sa);
  English press — Arab News (arabnews.com), Saudi Gazette (saudigazette.com.sa),
  Asharq Al-Awsat English (english.aawsat.com), Al Arabiya English
  (english.alarabiya.net); MENA funding/enterprise — MAGNiTT, Wamda.
- Include at least one Saudi Arabia item and one UAE item every issue. If none
  qualify, say so honestly rather than padding.
- Use at least two different outlets.
- Exclude vendor-written features, sponsored content, and press releases dressed
  up as news. Prefer government announcements, major deals, regulation, funding,
  and enterprise adoption stories.
- Every item needs a title, a one-line summary, and a correctly formatted
  source link.

## 5. FEWER, BETTER STORIES
- Maximum: 1 lead + 2 strategic stories + 2 regional + 2 consumer. Cut weaker
  stories rather than filling slots.
- Rank stories by their relevance to Gulf leaders, not by how viral they are globally.

## 6. TIP OF THE WEEK
- The tip must involve a feature launched or significantly updated in the last
  30 days, or a technique most leaders would not already know.
- Do not repeat well-known basics (e.g. "create a Custom GPT").
- The link must go to the actual product page or official help article for that feature.

## 7. LEAVE ROOM FOR HASAN'S VOICE
- Add a placeholder at the top: [HASAN'S TAKE: 2–3 sentences on the week's theme].
- Under the lead story, Hasan may add his angle (1 line). An empty angle
  renders nothing — never render the [HASAN'S ANGLE] placeholder text.
- Do not write these yourself. Hasan fills them in before publishing.

## 8. LAYOUT AND CTAs
- Web: a text link in the header, one subscribe box after the Lead, one at the end.
- Email: forward line and subscribe link at the end only.
- Share buttons once, at the end.
- Verify that the author bio text matches what Hasan has approved. Do not change it.

## 9. SELF-CHECK BEFORE OUTPUT
Before finalizing, confirm each of these and list any failures at the top of the draft:
- Every deal's direction (buyer/seller/investor) matches the source.
- No "So what" line restates its headline.
- Every "Do this week" action passes the "could an executive do this this week?" test.
- Gulf Watch has both a KSA and a UAE item from different outlets.
- All links resolve to the described page.
- The tip is recent and not basic.
- The draft is marked DRAFT, pending Hasan's review.

## 10. THREADS-NATIVE FORMAT (Sep 28 2026 decision — ENCODED as v12.15)
After the #021 Threads post flopped (~0 reach on a long promo post with a link
preview), SIGNAL posts on Threads in a Threads-native format, generated
deterministically from the verified story analysis every run:
- Hook-first: lead with the most surprising story as a take — NEVER
  "this week's issue is out".
- Thread 3–4 replies, one story each (headline + why-you-care + leader action).
- The newsletter link appears ONLY in the final reply.
- 2 standalone, linkless drip posts for midweek (suggested Wed/Thu).
- Every post body stays within the Threads character limit; URLs are
  URL-sanitized out of every linkless post (fail-closed: the run aborts if a
  URL leaks outside the final reply).
- Posting itself stays manual: Hasan approves each post via threads-cli.
  The generated thread is copy for review in threads_post_YYYY_MM_DD.md.

## 11. SEVEN-DAY WINDOW + A LINK FOR EVERY NAMED SOURCE (Nov 15 2026 — ENCODED as v12.18)
- Every story's source must have been published inside the issue's seven-day window: the seven days ending the day before publication (for a Monday issue, the previous Monday through Sunday). Reject any story whose source publication date falls outside that window.
- The publication date must be taken from the source page itself, or from an explicitly dated citation that states the year. Never infer the year from a bare month and day ("Nov 12" with no year is not a date). A story whose source page carries no date and has no explicitly dated corroboration is rejected.
- A story whose publication date cannot be established is rejected — never stamp it with today's date to make it look fresh.
- Every publication named in a story's text must have a working link to that publication's own article, recorded alongside the story. If the original article cannot be found and opened, remove the claim that named it.
- The self-check enforces this: a story with no recorded publication date, a date outside the window, or a named publication with no working link FAILS and blocks publishing.

## 12. WORD BUDGETS (Nov 28 2026 — ENCODED as v12.19; Phase 1b budgets)
- Every story has EXACTLY five parts, in order: (1) tag chip + headline, 10 words or fewer; (2) "So what:", ONE sentence, 30 words or fewer; (3) 2–3 fact bullets, 18 words or fewer each (the Lead allows up to 4), at most 3 figures in the whole story; (4) "Do this week:", ONE action, 15 words or fewer; (5) one source line, "Source: <Publication> →" (two sources: "Sources: A · B"). No separate "Read full story" link — the source line itself links to the article.
- `WORD_BUDGETS`: take 60, thirty-seconds row 14, number context 15, lead 130, strategic 80, region 80, consumer 60, Gulf Watch line 20, tip 70.
- Reading area over 1,100 words FAILs; over 950 words WARNs (Phase 1b — replaces the old 1,400/1,200).
- A single story block over its budget WARNs.
- A block's word count covers headline, So what, bullets, and Do this week. It EXCLUDES the source line.
- Duplication (WARN): a figure may appear at most twice in the issue.
- Number of the week must NOT be the figure already in the Lead's 30-second row (WARN if it is).

## 13. STYLE SHEET (Nov 28 2026 — ENCODED as v12.19)
- Casing: NVIDIA → Nvidia, Open AI → OpenAI, Humain → HUMAIN, Sdaia → SDAIA, Mbzuai → MBZUAI.
- Explain jargon on first use (e.g. "Country Group D:5", "interim final rule", "GAAP", "inference", "frontier model").
- Max 3 figures per story.
- No personal-life detail about named people. Personal terms match WHOLE WORDS ONLY ("government-affairs" does not trigger).
- Vary Do-this-week verbs: no more than 2 actions in an issue may start with the same verb.
- Text inside quotation marks is EXEMPT from casing fixes. Never alter a direct quote.

## 14. LINK DOMAINS (Nov 28 2026 — ENCODED as v12.19)
- Use official domains only: `thefederalregister.org` → `federalregister.gov`.
- Check every URL for typos (`novemebr` → `november`, `janurary` → `january`, `febuary` → `february`, `goverment` → `government`). A typo match is a WARN only.
- HTTP status (Q7): 200–399 = PASS; 401, 403, 429 = WARN "bot-gated: check in a browser", never FAIL; 404, 410, 5xx, 000 (no connection) = FAIL.
- If a typo'd URL returns 200, add the note "publisher's own URL, leave as is" — the misspelling may be the publisher's own live URL.

## 15. VISUAL SYSTEM (Nov 28 2026 — ENCODED as v12.19)
- D11 colours. Light: bg #FFFFFF, surface #F3F6FB, text #111827, muted #4A5468, link/accent #0E7490, decorative #00D4FF (lines/dots/borders only, never text on white). Dark: bg #0B1220, surface #131B2E, text #E6EAF2, muted #9AA4B8, link/accent #22D3EE. All text/background pairs pass 4.5:1.
- D13 typography. Headlines Space Grotesk, plain text, no background boxes: Lead 20px, other stories 17px; body Inter 17px mobile / 18px desktop, 1.6 line height; JetBrains Mono ONLY on section numbers (01 //), the issue/date line, tag chips, and the mono labels (THE WEEK IN ONE LINE, THIS WEEK IN 30 SECONDS, NUMBER OF THE WEEK); content max width 640px.
- Card order (every story, including Consumer): tag chip, headline, So what, fact bullets, Do this week (callout box), source line (12px, muted, link in accent, no underline).
- Design C (thesis-first). Web order: dark header → Hasan's take → This week in 30 seconds → Number of the week → the Lead → subscribe box → Strategic Briefing → From the Region → Consumer Signals → Tip of the Week → closing subscribe box → share buttons → footer. No section navigation row — the "30 seconds" rows are the navigation. Email follows the same order, with the forward line and subscribe link at the end only.
- Meta line: "ISSUE #029 · 23 NOV 2026 · N-MIN READ" (real number/date; N-MIN READ from the reading-time calculation).
- Byline: 32px round headshot, alt "Hasan Jad".
- Mobile (600px or less): body padding 0; .wrap has no border, shadow, or radius; take-block, thirty-seconds, and number-card side margins 20px. No radial background gradients anywhere.
- Subscribe boxes: heading "Get SIGNAL every Monday", button "Subscribe", no sub-line.
- Footer: tagline "The AI stories that matter, in five minutes flat." and "Curated for leaders & curious minds · Every Monday · Dubai 08:00 GST".
- Dark mode follows the reader's system setting (`prefers-color-scheme`); the tip block uses dark tokens too.
- The finished email must stay under 100KB.
