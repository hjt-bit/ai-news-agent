# SIGNAL — Editor checklist

## Primary workflow (v12.19)

Hand-finished issues are built from a content file, not by editing HTML.
The builder renders the web page and the email from the agent's shared
template and runs the standalone QA before it writes anything.

1. Write `issues/content_YYYY_MM_DD.json` (see `issues/content.schema.json`).
2. Run `python tools/build_issue.py issues/content_YYYY_MM_DD.json`.
3. Fix every FAIL (the builder will not write the file until there are none).
4. Review every WARN.
5. Commit the content file and the generated issue.

For a finished issue that already exists, run the standalone QA directly:

    python tools/qa_issue.py newsletters/newsletter_YYYY_MM_DD.html

It prints PASS / WARN / FAIL per check and exits 1 on any FAIL.
A FAIL blocks publishing; a WARN is listed with the quote and the issue still
ships unless Hasan says otherwise.

Word budgets (WORD_BUDGETS, Phase 1b): Take 60 · Lead 130 · Strategic 80 ·
Region 80 · Consumer 60 · 30-seconds row 14 · Number context 15 · Gulf Watch
line 20 · Tip 70 · Reading-area total 1,100 (FAIL over 1,100, WARN over 950).
Every story has exactly five parts: tag + headline (10 words or fewer),
"So what" (one sentence, 30 words or fewer), 2–3 fact bullets (18 words or
fewer each; the Lead allows up to 4), "Do this week" (one action, 15 words or
fewer), one source line ("Source: <Publication> →"). No separate
"Read full story" link — the source line itself links to the article.

Casing (STYLE_CASING): NVIDIA → Nvidia · Open AI → OpenAI · Humain → HUMAIN ·
Sdaia → SDAIA · Mbzuai → MBZUAI. Applies everywhere outside URLs and
quotation marks (quoted text is exempt — never alter a direct quote).

Jargon (STYLE_JARGON, must be explained or removed): "Country Group D:5" ·
"interim final rule" · "GAAP" · "inference" · "frontier model".

Personal-life terms (STYLE_PERSONAL_TERMS; whole word only, WARN only, never
block or delete): "affair" · "infidelity" · "unfaithful" · "mistress" ·
"relationship with". Note: "government-affairs" is NOT a hit — only a
standalone "affair".

Max figures per story (MAX_FIGURES_PER_STORY): 3.
Max Do-this-week actions starting with the same word (MAX_SAME_ACTION_VERB): 2.

Block order (D7, design C): Header → Hasan's take → "This week in 30
seconds" → "Number of the week" → 01 The Lead → subscribe box → rest
unchanged → closing subscribe box, share buttons, footer.

How to count words: use `audit/wordcount.py` on the issue HTML. It prints the
reading-area total (from Hasan's take to the end of the Tip of the Week) and
the word count of every story block.

## Appendix — manual checks C1–C12 and L1–L4 (emergencies only)

Use these when the builder or `qa_issue.py` cannot run. They check the same
rules by hand. Each check is PASS / FAIL / WARN. Tick the box only when the
check passes. A FAIL blocks publishing; a WARN is listed with the quote and
the issue still ships unless Hasan says otherwise.

### C — Content rules

- [ ] C1. Repeat leads. The Lead subject is not in PREVIOUS_LEADS and is not a
      lead subject from a recent issue. (PREVIOUS_LEADS is currently stale —
      Fable/Mythos only. Check the last 6 issues' Lead headlines by hand.)
      FAIL if the subject led a recent issue.
- [ ] C2. Story counts. Lead 1 · Strategic 2 or fewer · Region 2 or fewer ·
      Consumer 2 or fewer · Gulf Watch 2 or fewer per country.
      FAIL if any count is over.
- [ ] C3. Length. Reading-area words (audit/wordcount.py) are 1,100 or fewer.
      Write the number here: ______ words. FAIL if over 1,100; WARN if over
      950.
- [ ] C4. Word budgets. Every block is within its WORD_BUDGETS entry (Take 60,
      Lead 130, Strategic 80, Region 80, Consumer 60, Tip 70).
      WARN for each block over budget, with its count.
- [ ] C5. "This week in 30 seconds". Exactly 5 bullets, each 14 words or
      fewer, and each bullet's story is in the issue.
      FAIL if the bullet count, a bullet length, or a link is wrong.
- [ ] C6. "Number of the week". The figure appears exactly as written in its
      story, the context is 15 words or fewer, and it links to the story.
      FAIL if any part is wrong.
- [ ] C7. Block order. The blocks appear in the design-C D7 order (Header →
      take → 30 seconds → Number of the week → 01 The Lead → subscribe box →
      rest → closing subscribe box, share buttons, footer).
      FAIL if out of order.
- [ ] C8. Gulf Watch. Every item has a summary of 20 words or fewer. There is
      at least 1 KSA and 1 UAE item from different outlets.
      If a country has no item, write the honest-empty note and WARN.
      FAIL if an item has no summary or is over 20 words.
- [ ] C9. Figures. No story has more than 3 figures. WARN for each story over
      3, listing the figures.
- [ ] C10. Personal-life terms. No term from STYLE_PERSONAL_TERMS appears.
      WARN with the quoted sentence for each hit. (WARN only — never block or
      delete the story.)
- [ ] C11. Do-this-week actions and casing. No more than 2 Do-this-week
      actions start with the same word (currently almost every action starts
      with "Ask" — vary them). Casing matches STYLE_CASING everywhere outside
      URLs and quotation marks. WARN for each violation, with the quote.
- [ ] C12. Editorial self-check (rules 1–11). Deal direction is stated
      precisely (talks ≠ closed, framework ≠ contract, MoUs non-binding,
      "up to" ≠ disbursed). Every story is inside the seven-day window.
      Every publication named in a story has a working link to its own
      article. FAIL if any of these is wrong.

### L — Links

- [ ] L1. Every outbound link in the issue resolves. List each link with its
      HTTP status (see audit/links_baseline.csv for the last baseline).
      HTTP 200–399 = pass. 401/403/429 = WARN "bot-gated: check in a
      browser". 404/410/5xx/no connection = FAIL.
- [ ] L2. Official-domain mirrors. No link uses a domain from OFFICIAL_DOMAINS
      (thefederalregister.org → use federalregister.gov instead). FAIL if one
      appears.
- [ ] L3. URL typos. No word from URL_TYPO_WORDS appears in any URL
      (novemebr → november · febuary → february · janurary → january ·
      goverment → government). WARN for each hit, with the suggested
      correction. If the URL returns 200, add "publisher's own URL, leave as
      is".
- [ ] L4. Known problems (issue #029). The link checker reports the "novemebr"
      typo in the Dubai Media Office link (WARN — the misspelled URL returns
      200 and is the publisher's own URL). The thefederalregister.org problem
      is already fixed in #029 — it links to federalregister.gov. If a future
      issue uses thefederalregister.org again, that is a FAIL under L2.

### Sign-off

- [ ] All C checks pass, or every WARN is listed above with its quote.
- [ ] All L checks pass, or every WARN is listed above with its quote.
- [ ] No FAIL remains.

Checked by: ______________________  Date: __________
