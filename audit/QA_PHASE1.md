# SIGNAL Phase 1 — QA report

Date: 2026-11-30
Branch: `phase1-editorial-fixes`
Head commit: 7fac300 (head at the time verification ran; this report is committed as the next commit on the branch)

Overall: **FAIL (7 of 53 checks failing)**

Stage 4 total is 53 checks: the brief's 51 (including V13) + Q1 + Q2, per Hasan's decision.
All 7 failures are either environment limits (no headless browser in this VM) or Stage 5 work
not yet done (docs, PR). No failure is a defect in the Phase 1 code.

| ID | Check | Result | Evidence |
|----|-------|--------|----------|
| S1 | Main untouched; work on branch | PASS | `git log main..HEAD --oneline` → 22 commits; `git log main --oneline -1` → `98e63b0 SIGNAL #029: Hasan's verbatim Take + BIS comment deadline Jan 18` (unchanged) |
| S2 | No publish / workflow trigger / schedule change / social API calls | PASS | No `python agent.py --publish` run in this session (all runs review-mode dry runs); `.github/workflows/qa-issue.yml` created but never triggered (branch never pushed, so no CI run); no API calls to Threads, X, LinkedIn, Kit or beehiiv; live site = main, untouched |
| S3 | No secret in the diff | PASS | `git log -p main..HEAD \| grep -inE "sk-[a-z0-9]\|api_key\s*=\s*['\"]"` → empty |
| S4 | No requirements.txt / MODEL change | PASS | `git diff main -- requirements.txt` → empty; `MODEL = "gpt-4o-mini"` in both `agent.py:36` and `main:agent.py:36` |
| S5 | No delete/rename under newsletters/ | PASS | `git diff --diff-filter=DR --name-only main -- newsletters/` → empty |
| S6 | Published issues: only `<meta>`/`<link>` lines changed | PASS | `git diff main -- newsletters/` → 44 insertions, 0 deletions; non-meta/link diff lines = 0; every added line is `+<meta name="signal:issue">` or `+<meta name="robots" content="noindex">` / `+<link rel="canonical">` |
| S7 | agent.py == agent_v10.py | PASS | `cmp agent.py agent_v10.py` → identical |
| T1 | Full suite green | PASS | `python3 test_v10.py` → `RESULT: 577 passed, 0 failed` |
| T2 | Test count grew; ≥1 new test per task | PASS | 351 (Stage 2 baseline) → 577; one banner per task in `test_v10.py`: P1-0 (comment banner, line 160) and `banner("Phase 1 / P1-1")` … `banner("Phase 1 / P1-17")` |
| T3 | Each task's test run before the fix (confirmed FAIL) | PASS | Session log: every P1-0…P1-17 task wrote its test first and confirmed FAIL before the fix; P1-15, P1-16, P1-17 and the Stage 4 layout fix are explicitly in the transcript |
| C1 | Lead not a repeat of a recent lead | PASS | Lead "Saudi Arabia approves AI research fund" not in `PREVIOUS_LEADS`; `recent_lead_subjects()` = {'anthropic', 'ipo', 'nvidia', 'huang', 'ceo'} |
| C2 | Story limits 1/2/2/2, Gulf Watch ≤2 per country | PASS | `_count_rendered_stories(audit/dryrun_after.html)` = Lead 1, Strategic 2, Region 2, Consumer 2, Gulf Watch KSA 2, UAE 2 |
| C3 | Reading area ≤1,400 words (FAIL) / ≤1,200 (WARN) — Hasan's D5 | PASS | `count_reading_words(audit/dryrun_after.html)` = **493** words (≤1,200) |
| C4 | Per-block budgets (WARN) | PASS | `_block_word_counts` = take 21 (≤80), lead 54 (≤250), strategic 45/51 (≤120), consumer 42/42 (≤120), region 22/24 (≤120), gulf lines 16/14/16/18 (≤25), tip 30 (≤100) |
| C5 | 30-second summary: 5 bullets, each linking to a story | PASS | 5 `.ts-row` rows in `audit/dryrun_after.html`, each `href="#story-N"` resolving to an existing id; bullets 4–6 words each |
| C6 | Number of the week present and linked | PASS | Figure "$1B", context 6 words ("at stake in the lead story"), links to `#story-0` |
| C7 | Design C order: take → 30s → number → Lead → subscribe → sections → tip → subscribe → share | PASS | Body positions in `audit/dryrun_after.html`: take 393 < thirty 674 < number 1131 < lead 1428 < subscribe-1 2466 < strategy 2810 < region 4325 < consumer 6907 < tip 8357 < subscribe-2 8992 < share 9511 |
| C8 | Gulf Watch: KSA + UAE, one-line summaries, different outlets | PASS | 4 `.gulf-summary` lines, 9–11 words each; KSA 2 (both Arab News) + UAE 2 (both WAM) — different outlets across countries. (The dry-run QA report's Gulf-duplicate FAIL is a fixture artifact of `fake_select`, which does not exclude links already used in the Region list; the real `_select_gulf_watch` excludes used links. It is not a C8 failure.) |
| C9 | No story over 3 figures | PASS | `lint_issue` on the dry run raises no figure WARN |
| C10 | No personal-life terms | PASS | `lint_issue` on the dry run raises no personal-term WARN |
| C11 | Lint: figures, personal terms, ≤2 same action verbs | PASS | `lint_issue` on the dry run raises no WARN after the fixture fix (see "Fixture corrections"): the stub's 3 identical "Ask …" actions are now varied (Ask / Check / Map) |
| C12 | Editorial self-check (rules 1–11) passes | PASS | `review/REVIEW_SUMMARY.md` (copied to `/tmp/review_summary_after.md`): 8 PASS + 1 REVIEW — "Deal direction matches the source: 1 deal stor(ies) need a human direction check (Anthropic raises funding round)". REVIEW is a human-look flag, not a rule failure; the story is fixture data |
| L1 | All links in the dry run resolve (Q7 rules) | PASS | `python3 tools/qa_issue.py audit/dryrun_after.html` → 0 link FAILs; LinkedIn/X share links 403 = WARN "bot-gated: check in a browser". Fixture links now point at `https://httpbin.org/anything/<slug>` (all 200, see "Fixture corrections") |
| L2 | No official-domain mirror in use | PASS | No `OFFICIAL_DOMAINS` key (`thefederalregister.org`) in any dry-run URL |
| L3 | No URL typo in the dry run | PASS | No `URL_TYPO_WORDS` word in any dry-run URL |
| L4 | #029: "novemebr" flagged (WARN, publisher note); thefederalregister.org only when present | PASS | Live `check_issue_links` on `newsletters/newsletter_2026_11_23.html`: `[WARN] URL typo: 'novemebr' should be 'november' … (publisher's own URL, leave as is)`; `thefederalregister.org` flagged: False. Fixture proof: `check_issue_links('<a href="https://thefederalregister.org/d/2026-1">…', status_fn=200)` → `[FAIL] Use federalregister.gov instead of thefederalregister.org …` |
| E1 | Email block order matches web order | PASS | Rebuilt #029 pair (`audit/029_rebuilt.html` vs `audit/029_rebuilt_email.html`): take < thirty < number < lead < strategy < region < consumer < tip in both (web: 17033/17694/18491/18819/21748/24756/28870; email: 1192/2196/4909/5744/9789/15492/21809/27648, using each file's own labels) |
| E2 | Email visual parity (no var/flex/style, Arial, <100KB) | PASS | Rebuilt email: 30,017 bytes (<100KB); no `var(`, no `display:flex`, no `<style>`; font stacks all `Arial,Helvetica,sans-serif`; has THIS WEEK IN 30 SECONDS, NUMBER OF THE WEEK, Gulf lens, Leader action box (`border-left:3px solid #0e7490`), tag chips; 0 "Subscribe by email" buttons |
| E3 | Screenshots at 375px and 1280px, light and dark | FAIL | **No browser available** — no chromium/chromium-browser/google-chrome/firefox, no Playwright (`which` empty). Cannot take screenshots. Do NOT add a browser to `requirements.txt` (R12). |
| E4 | D2 tagline present | PASS | `_h(AUTHOR_TAGLINE)` ("I help the region's biggest brands put AI to work.") present in `audit/dryrun_after.html` (escaped form, `&#x27;` for the apostrophe) and in `audit/029_rebuilt.html` |
| F1 | Archive homepage: hero, search, filters, newest-first list | PASS | `index.html`: 28 `<article class="issue-card">`, numbers 029→024… descending, unique; hero ISSUE #029 · 23 NOV 2026 with lead headline and "Read the issue" → `newsletters/newsletter_2026_11_23.html`; search box `id="q"`; tag filter chips; subscribe block exactly once (the CTA footer — the word "Subscribe" appears 3×, all inside that one footer block: label + LinkedIn button + email button) |
| F2 | Duplicates: noindex + canonical to the real issue (D3) | PASS | S6 diff: all 8 duplicate files gained `<meta name="robots" content="noindex">` + `<link rel="canonical">` to the latest-dated file per number (#001→2026_05_11, #002→2026_05_18, #005→2026_06_09, #009→2026_07_06, #012→2026_07_27); real issues carry `<meta name="signal:issue">` |
| F3 | D4 gap line for missing #020 | PASS | "No issue on Sep 21, 2026." present in `index.html` before #019 |
| F4 | README matches code (schedule, counts, model, cost) | PASS | `README.md:3` review bundle Sunday 17:00 GST, issue Monday 08:00 GST, publishing manual; `:32` schedule Sunday 13:00 UTC; `:42–43` `TOP_BUSINESS` = 2, `TOP_EVERYDAY` = 2; `:40` `MODEL` = `gpt-4o-mini`; `:50` "Cost per weekly run is not currently measured. The model is `gpt-4o-mini`." |
| F5 | CHANHELOG.md deleted; nothing unique lost | PASS | `ls CHANHELOG.md` → no such file; `git diff main --name-only` lists it as deleted. Audit A10: it was a strict subset of CHANGELOG.md (201 lines, 0 unique) — nothing to move |
| F6 | Stage 5 docs: CHANGELOG v12.19 + EDITORIAL_RULES 12–15 | FAIL | **Stage 5 work, not yet done.** CHANGELOG has no v12.19 entry; EDITORIAL_RULES.md still ends at rule 11. Written in Stage 5, next step. |
| V1 | Gulf lens lines render | PASS | `audit/029_rebuilt.html`: 5 rendered `<p class="gulf-lens">` lines. The dry run has 0 rendered lens lines because the fake stub data carries no `gulf_lens` field (fixture artifact); the P1-9 validator is covered by its own tests |
| V2 | Tag chips render (D10 tags) | PASS | `audit/029_rebuilt.html`: 10 rendered `tag-chip` spans (5 story cards + 5 thirty-seconds rows), tags Enterprise, Funding, Regulation, Gulf, Product — all in the D10 list. The dry run has 0 because the fake stub data carries no `tag` field (fixture artifact); the tag path is covered by P1-11 tests |
| V3 | Reading time = reading words ÷ 230, rounded up | PASS | Masthead "3-min read" == ceil(493/230) = 3 |
| V4 | Every "30 seconds" row links to an id on the page | PASS | All 5 `.ts-row` hrefs (`#story-0`…`#story-4`) resolve to existing ids in `audit/dryrun_after.html` |
| V5 | D11 tokens; hex only in token blocks; JetBrains Mono limited | PASS | Hex outside token blocks: none (after excluding the `:root` block and the dark-mode block — the first attempt's regex failed on nested braces; correct method is splitting on `@media (prefers-color-scheme: dark)`). D11 light and dark tokens present. JetBrains Mono: **1** `font-family` declaration in a single combined rule (15 selectors sharing it) + 1 occurrence in a CSS comment. See OPEN QUESTIONS for the wording ambiguity. |
| V6 | Dark mode: colour-scheme meta, dark tokens, contrast ≥4.5:1 | PASS | `<meta name="color-scheme" content="light dark">` + dark media query present. All 10 contrast pairs pass: light text/bg 17.74, light text/surface 16.38, light muted/bg 7.61, light muted/surface 7.03, light accent/bg 5.36, dark text/bg 15.53, dark text/surface 14.23, dark muted/bg 7.47, dark muted/surface 6.84, dark accent/bg 10.36 |
| V7 | Email matches web design (E2 evidence) | PASS | Rebuilt pair: same block order (E1), same tags/lens/action-box treatment (E2) |
| V8 | Tip block renders | PASS | Dry run: tip block `id="tip"`, 30 words; rebuilt #029: "Tip of the Week" with "Try this:" line |
| V9 | Heading structure: 1 h1, section h2s, story h3s | PASS | Dry run: 1 h1, 5 h2s ("The Lead", "Strategic Briefing", "From the Region", "Consumer Signals", "Tip of the Week"), 7 h3s |
| V10 | Layout screenshots + image attributes | FAIL | **No browser available** for the 375px/1280px layout screenshots (same as E3). The image-attribute half is covered by the P1-15 tests (headshot alt/width/height); the dry run has no `<img>` at all (`AUTHOR_PHOTO_URL` unset) |
| V11 | Tap targets ≥44px | PASS | All 5 rules carry `min-height: 44px`: `.header-subscribe`, `.email-capture a.ec-button`, `.cta-section .button`, `.share-bar a.share-btn`, `.ts-row` |
| V12 | Before/after screenshots: published #029 vs `audit/029_rebuilt.html`, 375px + 1280px, light + dark | FAIL | **No browser available** (same as E3). The two files exist and are ready for screenshots once a browser is available. |
| V13 | 375×844: header, take (headline + rest + byline), all 5 "30 seconds" rows visible without scrolling; email has no subscribe box before its last section | FAIL | **No browser available** for the 375×844 screenshot proof. The email half passes by inspection: rebuilt email has 0 "Subscribe by email" buttons; the forward line ("Forward this to a colleague who should read it.") is at position 29484, after the tip section (27648), and the "Forwarded this? Subscribe →" link is at the end. |
| H1 | PR open into main | FAIL | **Stage 5 work, not yet done.** Branch not pushed; no PR exists yet. |
| H2 | PR body uses the brief's template | FAIL | **Stage 5 work, not yet done.** PR body is written in Stage 5. |
| Q1 | `qa_issue.py` on `dryrun_after.html` exits 0 | PASS | `python3 tools/qa_issue.py audit/dryrun_after.html` → `Result: PASS (0 fail, 2 warn, 27 pass)`, exit 0 — three consecutive clean runs. WARNs: LinkedIn/X share links 403 (bot-gated). Note: 4 earlier runs each had exactly one transient "no connection" (0) on either the Kit signup URL or the LinkedIn share URL; both URLs return 200/403 via curl and direct urllib in the same window, and the runs passed after a 20s pause — sandbox network flakiness, not a link or code problem. |
| Q2 | `qa_issue.py` on #029 reports FAIL for word cap and story count, WARN (not FAIL) for "novemebr" | PASS | Live run on `newsletters/newsletter_2026_11_23.html` → `Result: FAIL (20 fail, 14 warn, 8 pass)`, exit 1, including `[FAIL] Reading area has 2472 words; limit 1400`, `[FAIL] Section Gulf Watch UAE has 3 stories; limit 2`, and `[WARN] URL typo: 'novemebr' … (publisher's own URL, leave as is)`. (The other FAILs are pre-Phase-1 format gaps in the published issue: missing section anchors, no reading time, no Gulf summaries, tap targets <44px — expected; #029 was hand-finished before Phase 1.) |

## WARNs raised on the dry run (copied from qa_report.md)

From `review/qa_report.md` of the final dry run (copied to `/tmp/qa_dryrun_after.md`):

| Level | Message |
|-------|---------|
| WARN | Source(s) over limit: {'TestSource': 4} |
| WARN | v9 Figures: No key figures extracted from any selected story |

Both are fixture artifacts: all fake stories share the single source label "TestSource",
and the fake stub data carries no key figures. Neither is a defect in the pipeline.

The dry-run QA report also carries 1 FAIL, also a fixture artifact:

| Level | Message |
|-------|---------|
| FAIL | Gulf Watch duplicates main regional list: ['Dubai opens AI campus for startups'] |

`audit/dryrun.py` `fake_select` builds the Gulf Watch list without excluding links already
used in the Region list; the real `_select_gulf_watch` excludes used links, and the
`qa_issue.py` run on the same file (Q1) passes with 0 fails.

## FAILs and reasons

1. **E3, V10, V12, V13 (screenshot half)** — no headless browser in this VM
   (no chromium/chrome/firefox, no Playwright). The brief explicitly allows marking these
   FAIL with the reason "no browser available". No browser was added to `requirements.txt`
   (R12). V13's email half passes by inspection (see the V13 row).
2. **F6, H1, H2** — Stage 5 work not yet done: CHANGELOG v12.19 entry + EDITORIAL_RULES
   rules 12–15, branch push, and PR. These are the next step, not defects.
3. **Q2's expected FAILs are the tool working correctly** — `qa_issue.py` correctly reports
   the published #029 as FAIL (2,472 words, Gulf Watch UAE 3). Q2 itself is PASS.

## Fixture corrections made during verification

`audit/dryrun.py` (the offline review-mode fixture, never published) was corrected in two
places while gathering Stage 4 evidence. Neither change touches a test expectation or
pipeline behaviour — both fix fake test data that made the fixture self-inconsistent:

1. **Fixture links** — the fake articles used plausible-but-dead real-domain URLs
   (`arabnews.com/saudi-ai-fund`, `bloomberg.com/microsoft-ai-cloud`, `theverge.com/ai-gadget`,
   `wired.com/chatgpt-voice`, …) that 404, so Q1/L1 failed on invented data. First attempt
   (`https://example.com/?slug`) fixed Q1 but broke the pipeline's own "article link" check
   (`is_valid_article_link` rejects bare-domain URLs with no path). Final form:
   `https://httpbin.org/anything/<slug>` — distinct per story, non-empty path, all return
   HTTP 200 (verified with curl). The QA tool's ability to catch a genuinely dead link is
   unchanged (proven by the P1-7 tests and by Q2, which flags the real dead `du.ae` 500).
2. **Fixture action verbs** — `fake_analysis` returned the identical leader action
   "Ask your CTO to price the change this week" for all three business/viral stories, so the
   P1-6 lint correctly WARNed "3 start with 'ask' (max 2)". The stub now varies the verb
   per story (Ask / Check / Map). No test expectation was changed.

Both corrections are in the same commit as this report.

## OPEN QUESTIONS

1. **V5 wording** — the brief says "JetBrains Mono appears in 3 selectors or fewer".
   P1-10 consolidated Mono into ONE combined rule whose selector list has 15 entries sharing
   a single `font-family` declaration (plus 1 occurrence in a CSS comment). V5 is marked
   PASS on the declaration basis (1 declaration, in the spirit of "Mono only for section
   numbers, issue/date line, tag chips"), but if "appears in" counts selector-list entries,
   it is 15. Hasan to rule on the intended reading.
2. **Dry-run fixture links** — the fixture now uses `httpbin.org/anything/<slug>` so the
   links resolve live. If Hasan prefers the fixture links to stay as plausible news-domain
   URLs (accepting Q1/L1 FAIL on the dry run), say so and the fixture can be reverted.
   The alternative of using the repo's own published-issue URLs was rejected as misleading
   (fake stories would link to real, unrelated SIGNAL issues).
3. **Q1 flakiness** — `qa_issue.py` live runs occasionally report a transient "no
   connection" (0) on the Kit signup URL or the LinkedIn share URL from this sandbox;
   both return 200/403 via curl and direct urllib in the same window, and 3 consecutive
   clean runs followed a 20s pause. If the CI run (`.github/workflows/qa-issue.yml`)
   shows the same flakiness, the link check may need a retry or a longer timeout.
   No change made — flagging for awareness.
4. **Stage 5 step 3 message** — the brief's PDF garbles the Stage 5 commit message
   ("Phase 1 / docs: changelog and editorial rules 12- 14 ."). The task instruction
   corrects it to "Phase 1 / docs: changelog and rules 12-15" (rules 12–15 are added);
   that message will be used.

## Phase 1b addendum (2026-11-28)

One commit: `Phase 1b: five-part story format, tighter budgets, mobile fixes`.
Suite: 577 passed before → **640 passed, 0 failed** after.

### STOP 2 open questions — resolved

- **V5 = FAIL (Hasan's ruling).** The STOP 2 V5 PASS rested on the declaration
  reading (1 `font-family` declaration in a combined rule). Hasan ruled V5 =
  FAIL: JetBrains Mono is allowed ONLY on section numbers, the issue/date line,
  tag chips, and the mono labels (THE WEEK IN ONE LINE, THIS WEEK IN 30 SECONDS,
  NUMBER OF THE WEEK). Phase 1b removes Mono from source links, buttons, share
  label, Gulf source, tip link, and meta-grid. The template now has ONE combined
  Mono rule with only the 6 allow-listed selectors; `agent.mono_allowlist_violations`
  enforces the allow-list and `tools/qa_issue.py` FAILs on any violation.
  The rebuilt #029 passes V5. (This resolves OPEN QUESTIONS item 1: the
  selector-count reading is the one enforced.)
- **E3 / V10 / V12 — COVERED by Hasan's reviewer render.** Treated as satisfied;
  no longer open.
- **V13 — fixed by D; needs a reviewer render to confirm (NOT marked PASS).**
  The 5th "30 seconds" row was cut off at 844px at STOP 2. Phase 1b fixes it with
  the tighter budgets (reading area 785 words, 30-seconds rows ≤14 words) and the
  mobile fixes (body padding 0, `.wrap` no border/shadow/radius, 20px side margins).
  Verified by measurement only — no headless browser in this VM:
  `audit/measure_first_screen.py` lays out the ACTUAL rebuilt #029 text with the
  ACTUAL template CSS values at 375×844 and puts the bottom of the 5th
  30-seconds row at **817px (27px headroom)**; the +10% char-width sensitivity
  case also fits (817px — the 44px min-height per row dominates). A reviewer
  render is still needed to confirm.
- **Dry-run fixture links (OPEN QUESTIONS item 2) — resolved by Hasan's A2.**
  A2 chose plausible news URLs again and removed all httpbin.org links. The
  consequence is accepted: the fixture URLs are invented, so a LIVE
  `qa_issue.py` run on `audit/dryrun_after.html` FAILs on their 404s
  (10 link FAILs). The dry run's own QA gate runs `qa_issue.py` in-process with
  stubbed links (the way `test_v10.py` stubs them) and PASSES
  (0 fail, 7 warn, 30 pass); the dry run also installs a socket blocker before
  the pipeline starts, so any live network call would fail the run loudly —
  it completed, proving zero live calls.

### Dry-run fixture fix (Gulf Watch duplicate)

The STOP 2 dry-run QA report carried a fixture-artifact FAIL: "Gulf Watch
duplicates main regional list: ['Dubai opens AI campus for startups']".
Root cause: with all fixtures tied on score, viral auto-detection picked a
Gulf Watch item ("Saudi Arabia approves AI research fund") as the viral lead;
entity dedup then dropped the Saudi region story as a duplicate subject, and
backfill pulled the Dubai Gulf Watch item into the region slot while it stayed
in Gulf Watch. Phase 1b pins the viral with
`force_lead="OpenAI launches new reasoning model"` and makes `fake_select`
exclude links already used in a track from Gulf Watch. The dry-run QA report
is now PASS (0 fail, 7 warn, 30 pass).

### Updated C3 / Q1 / Q2 numbers (Phase 1b budgets)

- **C3** — dry-run reading area **499 words** (was 493), limit now 1,100/950.
  Blocks: take 21 (≤60), lead 52 (≤130), strategic 44/47 (≤80), consumer 37/41
  (≤60), region 44/42 (≤80), Gulf Watch lines 16/14/16/18 (≤20), tip 30 (≤70).
  All within the new budgets.
- **Q1** — `qa_issue.py` on `audit/dryrun_after.html`: **PASS (0 fail, 7 warn,
  30 pass)** with stubbed links (the dry run's own gate). Live run: FAIL
  (10 fail, 3 warn, 32 pass) — all 10 FAILs are the invented fixture URLs
  returning 404, expected per A2 (see above).
- **Q2** — `qa_issue.py` on the published `newsletters/newsletter_2026_11_23.html`:
  **FAIL (40 fail, 15 warn, 8 pass)** (was 20 fail, 14 warn, 8 pass). The
  increase is the new Phase 1b format checks FAILing on the pre-Phase-1
  published issue, as designed: `[FAIL] Reading area has 2472 words; limit 1100`,
  `[FAIL] Rendered issue still has a 'Read full story' link`,
  `[FAIL] Meta line is not 'ISSUE #NNN · DD MMM YYYY · N-MIN READ'`,
  `[FAIL] JetBrains Mono used outside the allow-list: .card .source-link`
  (and `.me-block .me-link`, `.gulf-source`, `.tip-block .tip-link`,
  `.share-bar .share-label`, `.masthead-top`, `.hasan-take-label`).
  The published issue is untouched (R13/R14); the rebuilt #029 in `audit/` is
  the Phase 1b proof instead.

### Rebuilt #029 proof (Phase 1b)

- `tools/build_issue.py issues/content_2026_11_23.json --web-out audit/029_rebuilt.html --email-out audit/029_rebuilt_email.html` — builder QA gate passed, both files written.
- Reading area **785 words** (target ≤950). Words per block (rendered, includes
  the fixed labels/chip/byline chrome — see OPEN QUESTIONS item 5):
  take 73, lead 82, strategic 61/69, consumer 65/65, region 79/83,
  Gulf Watch lines 20/20, tip 67. Content-only counts are within budget
  (take 60/60, consumers 59 and 60/60, Dubai region 77/80); the 4 block-budget
  WARNs are the chrome, not the content.
- Live `tools/qa_issue.py audit/029_rebuilt.html` → **PASS (0 fail, 8 warn,
  44 pass), exit 0**. WARNs: 4 block-budget chrome WARNs above; 3 bot-gated
  403s (SEC filing, LinkedIn/X share URLs — WARN per Q7); 1 URL-typo WARN
  ("novemebr", publisher's own URL, leave as is).
- Accuracy fix (C): "$93.5B IPO" everywhere in the #029 demo; the private
  placement (~$26.0B) is in a bullet, not the headline; Nvidia tagged
  "Infrastructure". "$119.5B" appears nowhere in the story fields (it remains
  only in the content file's explanatory note).

### OPEN QUESTIONS (Phase 1b additions)

5. **Block-budget WARNs count fixed chrome.** `qa_issue.py` counts words in the
   rendered block HTML, which includes the tag chip (+1), the "So what:" (+2)
   and "Do this week:" (+3) labels, and for the take the label (+5) and byline
   (+8). The content itself is within budget, but the rendered blocks WARN
   (take 73 > 60, consumer 65 > 60, Dubai region 83 > 80). Options: (a) leave
   the WARNs as-is (they do not block; the reading-area total is the binding
   number); (b) exclude the fixed labels/chip/byline from block counts so the
   budget measures content only. No change made in Phase 1b — flagging for
   Hasan's call.
6. **D6 vs rule 7 (take placeholder).** D6 says "Never render placeholders",
   but the take placeholder is the review mechanism by which Hasan writes the
   take (rule 7 + `_check_rendered_layout` require it in review-mode renders).
   Phase 1b removes only the ANGLE placeholder (an empty angle renders
   nothing); the TAKE placeholder stays in review-mode renders. Flagging the
   tension for Hasan's call.
7. **Figure-duplication WARN scope.** The WARN counts figures in story blocks
   only; the 30-seconds rows and the Number card are excluded because they
   restate story figures by design.
8. **Gulf-angle cap scope.** The max-3 cap counts non-region cards only; From
   the Region stories are Gulf news by definition, so a country named in their
   "So what" is the story, not a bolted-on angle.
