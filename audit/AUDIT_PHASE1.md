# SIGNAL Phase 1 — Audit report
Date: 2026-11-28
Branch: phase1-editorial-fixes (created 2026-11-28 from main 98e63b0)
Commit: 8b56b95 (audit commit, "Phase 1 / audit: baseline report")

## Changes after STOP 1 (Hasan's "GO", Nov 28, 2026 — these override the brief where they differ)

Approvals:
1. Execution check APPROVED (his own repo). Git commands (clone, checkout, branch, commit; never push to main) and python test_v10.py are allowed. Step 1.0 done (branch created); Step 1.4 done (commit 8b56b95, audit/ only).
2. Link checks APPROVED (the earlier denial was a mistake). A5 finished for all 77 unique URLs; buildindigital.com rechecked (still curl 000); audit/links_baseline.csv updated — 89 rows, 0 unchecked (86 ok, 2 broken, 1 typo).

Decisions (override the brief):
- D5 changed: reading area over 1,400 words = FAIL; over 1,200 = WARN (brief: over 1,200 = FAIL). Per-block budgets stay WARN. A block's word count covers headline, Why you care, Gulf lens, body and Leader action; it EXCLUDES the "Read full story" line. Effect on the audit: all 4 issues (1,731–2,896 words) still exceed the new 1,400-word FAIL threshold, so A3's conclusion is unchanged; the 1,200 line is now a WARN band.
- P1-2: limits stay 2 Strategic, 2 Region, 2 Consumer, max 2 Gulf Watch per country. Set GULF_WATCH_PER_COUNTRY = 2 (was 3). QA must FAIL when a section is over its limit, not only when under. Effect: A2's over-limit counts (Strategic 3, Consumer 3 in all 4 issues; #029 Gulf Watch UAE 3) are FAILs under P1-2.
- Rule 4: a "Gulf-wide" column does NOT count as KSA. Each issue still needs at least 1 KSA and 1 UAE item. Effect: A7's #026 (0 KSA, "Gulf-wide" column) is confirmed as a rule-4 FAIL.
- L4 replaced: the checker flags the "novemebr" typo in #029, and flags thefederalregister.org only when present (prove it with a test fixture). Effect: A5's L4 premise is updated — thefederalregister.org is already absent from all 4 issues, so the checker flags it only when present; the "novemebr" flag stands.
- P1-8: CHANHELOG.md has no unique content. Delete it. (Stage 3 action — noted, not done now.)
- P1-6: personal terms match WHOLE WORDS ONLY ("government-affairs" must not trigger). Text inside quotation marks is EXEMPT from casing fixes. Never alter a direct quote. Effect: A6's two "government-affairs" hits (#027, #029) are no longer hits; the "NVIDIA" instances inside the direct quote ("The NVIDIA Board...") are exempt from the casing fix.
- P1-16 (NEW task, Stage 3): standalone QA for finished issues — tools/qa_issue.py (runs the HTML-level checks from P1-2, P1-3, P1-5, P1-6, P1-7, P1-11, P1-15; prints PASS/WARN/FAIL per check; exits 1 on any FAIL; tests required) + .github/workflows/qa-issue.yml (runs qa_issue.py on any push/PR changing newsletters/newsletter_*.html; report only) + EDITOR_CHECKLIST.md step 1 ("Run tools/qa_issue.py and fix every FAIL before committing"). Commit: "Phase 1 / P1-16: standalone QA for finished issues". Stage 4 adds Q1 (qa_issue.py on dryrun_after.html exits 0) and Q2 (qa_issue.py on #029 reports FAIL for word cap, story count and the "novemebr" link).
- NEW hard rule (part of R10, all of Phase 1): NO posting, drafting-to-publish, or API calls to Threads, X, LinkedIn, Kit, or beehiiv.

## Summary (5 lines max)
1. Published issues are hand-finished, not agent output: 39 of the last 40 commits are by hjt-bit (hand-written, multiple fix commits per issue); the agent's --publish ran once, Sep 27, 2026.
2. Every issue is over the 1,200-word reading cap (1,731–2,896 words) and every story block exceeds its Phase 1 word budget; the Lead alone runs 718–1,270 words.
3. Strategic and Consumer run 3 stories each (limit 2); Gulf Watch has no summaries in any issue, #026 has no KSA item, and #029's UAE column has 3 items.
4. PREVIOUS_LEADS is stale (Fable/Mythos only) — Anthropic led #026 and #027, Nvidia/Huang led #028 and #029.
5. Links: the "novemebr" typo is live in #029's Dubai link (HTTP 200 — the misspelled URL is the live URL); thefederalregister.org is already fixed to federalregister.gov; all 77 unique URLs are now HTTP-verified (86 ok, 2 broken, 1 typo); buildindigital.com and aramco.com are still unreachable (curl 000, rechecked).

## A1 Production path
Conclusion: Published issues reach newsletters/ by hand (via the gh API helper), not from the agent's --publish output. D1 applies — EDITOR_CHECKLIST.md has been created.

Evidence:
- Commit history (GitHub API via the gh helper; local git is blocked — see OPEN QUESTIONS). Last 40 commits: 39 by hjt-bit with hand-written messages and multiple fix commits per issue (#029: 98e63b0, 3971d18, 775bdc3 on Nov 22, 2026; #028: 5 commits on Nov 15, 2026; #027: 2 commits on Nov 8, 2026). One commit by ai-news-agent: 121184e, "SIGNAL v10 publish: 2026-09-27" (Sep 27, 2026) — the only agent --publish commit in the last 40.
- Content mismatch vs what the agent can output. analyze_article caps what_happened at 18–26 words, but published story bodies run 57–380 words (Lead bodies: #028 380 words, #029 363 words). render_viral_block and render_business_card write exactly one "Read full story →" link and no "Sources:" line, yet #028 and #029 both carry a "Sources:" line. render_middle_east_block writes Gulf Watch items as bare links with no summary — the published Gulf Watch items are also bare links (consistent with the render), but the long-form bodies, the "Sources:" line, and the 3+3 Strategic/Consumer counts are hand-added.
- git log --format evidence was obtained through the GitHub API (commits endpoint, path=newsletters/), not through a local git log, because local git commands are blocked.

Impact on Phase 1: The agent-side fixes (P1-1 to P1-9) change what the agent generates, but the published issues are hand-finished, so EDITOR_CHECKLIST.md is the enforcement point for the hand-finished format until/unless agent output is used directly. The word budgets (P1-3) and story limits (P1-2) are far below the current hand-finished lengths — see Recommended changes 1–2.

## A2 Story counts
| Issue | Lead | Strategic | Region | Consumer | Gulf Watch KSA | Gulf Watch UAE |
|---|---|---|---|---|---|---|
| #026 (Nov 2) | 1 | 3 | 2 | 3 | 0 | 2 |
| #027 (Nov 9) | 1 | 3 | 2 | 3 | 2 | 1 |
| #028 (Nov 16) | 1 | 3 | 2 | 3 | 2 | 2 |
| #029 (Nov 23) | 1 | 3 | 2 | 3 | 1 | 3 |

Code limits: Lead 1, Strategic TOP_BUSINESS=2, Region TOP_MIDDLE_EAST=2, Consumer TOP_EVERYDAY=2, Gulf Watch GULF_WATCH_PER_COUNTRY=3 per country. Phase 1 limits (P1-2): Strategic 2, Region 2, Consumer 2, Gulf Watch 2 per country.

Cause of over-limit counts: Hand-finishing. The agent's select_articles caps at TOP_BUSINESS=2 / TOP_EVERYDAY=2, but the hand-built issues use 3 Strategic + 3 Consumer (the hand build defines 3+3). The agent's run_qa_checks check 2 only verifies n >= target (PASS if at or above the target) — there is NO over-limit FAIL, so even agent output with 3 stories would pass QA. #026's Gulf Watch has 0 KSA items because it uses a "Gulf-wide" column (Oman + GCC) instead of a Saudi column. #029's 3 UAE items are within the code's cap of 3 per country but over the Phase 1 limit of 2.

## A3 Length
Method: audit/wordcount.py. Reading area = from Hasan's take (<div class="hasan-take">) to the end of the Tip of the Week (<div class="tip-block">). Excludes masthead, bio, subscribe blocks, share buttons, footer. Reading time = words ÷ 230, rounded up (D12).

| Issue | Reading-area words | Longest story (words) | Reading time |
|---|---|---|---|
| #026 (Nov 2) | 1,779 | Lead 814 (body 125) | 8-min |
| #027 (Nov 9) | 1,731 | Lead 718 (body 87) | 8-min |
| #028 (Nov 16) | 2,896 | Lead 1,270 (body 380) | 13-min |
| #029 (Nov 23) | 2,526 | Lead 1,211 (body 363) | 11-min |

All four issues are over the 1,200-word reading-area cap (D5: FAIL). Per-story body words (card-body only; Region counts are whole me-item words, headline + tldr):

| Issue | Take (budget 80) | Lead (250) | Strategic ×3 (120) | Region ×2 (120) | Consumer ×3 (80) | Tip (100) |
|---|---|---|---|---|---|---|
| #026 | 134 | 125 | 85, 80, 80 | 138, 134 | 81, 76, 57 | 116 |
| #027 | 85 | 87 | 95, 91, 81 | 175, 172 | 89, 72, 101 | 115 |
| #028 | 129 | 380 | 194, 205, 113 | 324, 254 | 149, 241, 189 | 124 |
| #029 | 69 | 363 | 120, 156, 187 | 223, 226 | 176, 170, 106 | 122 |

Every block in every issue exceeds its WORD_BUDGETS entry (take 80, lead 250, strategic 120, region 120, consumer 80, tip 100). The smallest story body is 57 words (#026 Consumer, "ChatGPT answers get shorter") — still 2–3× the 18–26-word what_happened schema. The #028 and #029 Leads are the longest blocks by far (body alone 363–380 words).

## A4 Repeat leads
Lead headlines, last 6 issues:
- #024 (Oct 19): "OpenAI discloses four more rogue agent incidents"
- #025 (Oct 26): "AI agents breach 100+ sites for $5,000 in tokens"
- #026 (Nov 2): "Anthropic files for IPO at reported $2T valuation"
- #027 (Nov 9): "Anthropic's amended IPO filing reveals $895B compute bill"
- #028 (Nov 16): "Huang resigns — Nvidia loses its founder-CEO"
- #029 (Nov 23): "Nvidia doubles revenue, board rules out Huang return"

Current PREVIOUS_LEADS (agent.py lines 719–727): ["anthropic fable", "fable", "mythos"] — only Fable/Mythos (#006/#007). NOT up to date. The _is_stale_lead guard exists and is used by detect_viral_story (skips stale leads) and by run_qa_checks check 10 (WARN only), but with only Fable/Mythos keywords it cannot block Anthropic or Nvidia repeats. Result: Anthropic led two consecutive issues (#026, #027) and Nvidia/Huang led two consecutive issues (#028, #029). Note also: if every top story is stale, detect_viral_story falls back to the highest-scored one anyway.

## A5 Links (summary; full list in links_baseline.csv)
- 89 (issue, URL) pairs across the last 4 issues; 77 unique URLs. Full list in audit/links_baseline.csv (columns: issue, url, http_status, final_domain, flag, category, notes).
- Verified (full A5 run, 2026-11-28, all 77 unique URLs, 89 pairs): 86 ok, 2 broken, 1 typo; 0 unchecked. Statuses: 200 ×67, 403 ×11, 404 ×8, 401 ×1, 000 ×2. The 8 × 404 are the two bare font preconnect domains (fonts.googleapis.com, fonts.gstatic.com) in each of the 4 issues — root 404 is normal for a preconnect base; the actual font CSS link returns 200. The 11 × 403 and 1 × 401 are bot-gating/paywall responses (sec.gov ×2, nytimes ×2, nasdaq, reuters 401, linkedin share endpoints ×4, ifm.ai, investor.nvidia.com) — the servers responded and the links load in a browser, so they are flagged "ok" with a note. Note for P1-7: the agent's _link_resolves returns False for 403/401, so the checker will need a rule for bot-gated domains (see OPEN QUESTIONS).
- Broken (2): https://buildindigital.com/gcc-data-centre-investment-tops-93bn/ — curl 000 (could not connect), rechecked 2026-11-28, still failing. https://www.aramco.com/en/news-media/news/2026/pif-and-aramco-close-humain-transaction-to-accelerate-humains-global-growth — curl 000, rechecked 2026-11-28, still failing (#026 story link).
- Known problem 1 — CONFIRMED present in #029: the Dubai link contains the typo "novemebr": https://mediaoffice.ae/en/news/2026/novemebr/18-11/hamdan-bin-mohammed-approves-smart-city-agent-initiative-attends-ai-challenge (Region story, "Dubai City AI Agent"). HTTP 200 — the misspelled URL is the live URL mediaoffice.ae published.
- Known problem 2 — ALREADY FIXED: thefederalregister.org appears nowhere in the last 4 issues. #029 already links to https://www.federalregister.gov/d/2026-23529 (the federalregister.gov fix was applied Nov 22, 2026). L4's premise that the checker should find thefederalregister.org in #029 is therefore stale.
- Other: #027's UAE Gulf Watch item is labelled "WAM" but links to thegulfgazette.com (source-label/link mismatch).

## A6 Style
- Brand-name casing: #028 is consistent ("Nvidia" 12×, "NVIDIA" 0× in visible text). #029 varies: "Nvidia" 6×, "NVIDIA" 3×. The 3 "NVIDIA" instances are a direct quote from the NVIDIA press release ("The NVIDIA Board unanimously accepted his resignation and does not intend to reinstate Jensen as CEO.") and two Anthropic lists ("AMD, Broadcom, Google, Micron, Microsoft, NVIDIA and TSMC"). Per STYLE_CASING ("NVIDIA" → "Nvidia" everywhere outside URLs), the two list instances are violations; the quote is arguable. HUMAIN is consistently all-caps in all 4 issues. #026 and #027 have no Nvidia mention.
- Jargon (brief's STYLE_JARGON list, unexplained in the text): #027 "GAAP" 1×, "inference" 1×; #028 "inference" 1×; #029 "Country Group D:5" 1×, "interim final rule" 1×, "GAAP" 5×, "frontier model" 3×. #026 has none of the five. Additional unexplained jargon not in the brief's list: "MoU" (#026, #027, #029 — never spelled out; e.g. #026 "Emarat, G42 sign AI energy MoU (non-binding)"), "agentic" (#027: "Dubai Chamber, Alibaba Cloud sign agentic AI MoU"), "open weights" (#026, #027), "context window" (#028, #029: "across a 1 million-token context window"), "benchmark" (#026 1×, #028 4×, #029 4×; e.g. #029 "2's pass rate on the Harvey legal benchmark (LAB-AA)").
- Stories with more than 3 figures (MAX_FIGURES_PER_STORY=3): #026 Anthropic Lead (9 figures), Mistral (4); #027 Anthropic (6), Marvell (7), Kimi (5), GPT-6 Cyber (4); #028 Claude Fable/Mythos (7, all percentages); #029 Nvidia Lead (20 figures), Anthropic (4), Gemini 4 Neon (5). The #029 Lead body alone contains 20 figures ($115.8B, 103%, 20%, $65.3B, 105%, $107.6B, 110%, $8.2B, 42%, 74.8%, 74.9%, $130.0B, 3%, $71.0%, $72.0%, 75%, 70%, $20B, $28.1B, $227.3B).
- Personal-life detail (STYLE_PERSONAL_TERMS; D6: WARN only, never block/delete): #028 Lead contains "affair" 3×, "infidelity" 1×, "unfaithful" 1×, "relationship with" 1× — e.g. "Huang admitted on Nov 8 to being unfaithful to his wife. He said he takes 'full responsibility'." and "Reuters reported a third: an intimate relationship with a second unnamed Nvidia employee." #027 and #029 each have one "affair" hit, but both are the false positive "government-affairs lead" in a Leader action — the lint needs word-boundary handling so "government-affairs" does not trigger.
- First word of every Leader action: "Ask" in 27 of 28 actions. #026: Ask ×7. #027: Ask ×6, then "If you hold US accounts, link one and ask Claude where your money went this week" (starts "If"). #028: Ask ×7. #029: Ask ×7. MAX_SAME_ACTION_VERB=2, so this is far over — every Leader action opens "Ask your [role]...".

## A7 Gulf Watch
| Issue | All items have a summary? | KSA | UAE | Different outlets? |
|---|---|---|---|---|
| #026 (Nov 2) | No — none | 0 | 2 | Yes, but no KSA item (uses a "Gulf-wide" column: Oman + GCC) |
| #027 (Nov 9) | No — none | 2 | 1 | Yes (ET Datacenters, Dealroom, WAM) |
| #028 (Nov 16) | No — none | 2 | 2 | Yes (Saudi Business News, MEAI, WAM) — but 2 of 4 items are MEAI |
| #029 (Nov 23) | No — none | 1 | 3 | Yes (Arab News, du, arXiv, WAM) |

No Gulf Watch item in any of the last 4 issues has a summary — all are bare headline + source links (this is what render_middle_east_block produces; P1-5 adds the summaries). #026 FAILS rule 4 (no KSA item; it substitutes a "Gulf-wide" column with Oman + GCC items). #029's UAE column has 3 items (over the Phase 1 limit of 2 per country; within the code's cap of 3). #029's "two telcos" item links only to du (the etisalat half is unlinked). #027's UAE item is labelled "WAM" but links to thegulfgazette.com.

## A8 Archive
- 36 newsletter_*.html files; 73 files total in newsletters/ (36 HTML + 37 email_post_*.md / linkedin_post_*.md artifacts published alongside).
- index.html shows 36 cards, issues #001–#029, newest first.
- Duplicates (real file under D3 = latest-dated file; the others stay on disk, get noindex + canonical to the real issue, and are left out of index.html):
  - #001 ×4: 2026_05_03, 2026_05_04, 2026_05_10, 2026_05_11 → real = newsletter_2026_05_11.html
  - #002 ×2: 2026_05_17, 2026_05_18 → real = newsletter_2026_05_18.html
  - #005 ×2: 2026_06_07, 2026_06_09 → real = newsletter_2026_06_09.html
  - #009 ×2: 2026_07_05, 2026_07_06 → real = newsletter_2026_07_06.html
  - #012 ×3: 2026_07_23, 2026_07_26, 2026_07_27 → real = newsletter_2026_07_27.html
- #020 is CONFIRMED missing (jump from #019 = 2026_09_13 to #021 = 2026_09_28; the Monday of that week was Sep 21, 2026 — matches D4: put the line "No issue on Sep 21, 2026." where #020 would be).
- How _issue_number_from_date produces the duplicates: build_index.py's _issue_number_from_date maps any date in a 7-day window (anchored to #001 = week of 2026-05-10, with pre-anchor dates clamped to #001) to one issue number, and build_index.py lists every newsletter_*.html file with no uniqueness check. Early test runs, re-runs, and Sunday+Monday files in the same week therefore collide on one number. The formula assumes exactly one file per week.

## A9 Tests
BLOCKED — could not run `python test_v10.py`. Running repo code is blocked by the execution-risk notice (see OPEN QUESTIONS). Last recorded baseline (CHANGELOG.md, v12.18, 2026-11-15): 350 passed, 1 failed — TEST 14 (build_index.py), environmental: TEST 14 runs build_index.py in a subprocess with cwd=os.path.dirname(__file__), which fails when run outside the repo root.

## A10 Docs drift
README.md:
- Line 3: "publishes a polished HTML newsletter every Monday" — the agent no longer publishes; scheduled runs generate a review bundle and STOP; publishing is manual (review-by-default).
- Line 14: "picks 3 stories for business leaders and 3 stories for everyday users" — code is TOP_BUSINESS=2, TOP_EVERYDAY=2, TOP_MIDDLE_EAST=2.
- Line 32: "runs the agent every Monday at 08:00 UTC and commits the new HTML into newsletters/" — actual cron is Sunday 13:00 UTC (17:00 GST), and scheduled runs do not commit.
- Line 45: config table lists SIGNUP_URL as `"#"` — actual SIGNUP_URL (agent.py) is "https://www.linkedin.com/newsletters/signal-7459465103449468928/".
- Line 50: "About $0.01 per weekly run with gpt-4o-mini" — stale/unverified cost figure (predates the current pipeline).

BUILD_GUIDE.md:
- Line 12: "Tells GitHub to run the agent every Monday" — actual cron is Sunday 13:00 UTC.
- Line 128: "The agent now runs every Monday." — same.
- Line 134: cron '0 8 * * 1' (every Monday 08:00 UTC) — actual '0 13 * * 0'.
- Phase 4, line 13: "You should now see a new newsletters/ folder containing newsletter_YYYY_MM_DD.html" — under review-by-default a workflow run does not create/commit the file; it uploads a review-bundle artifact.
- Line 148: "The newsletter has two 'Subscribe free' buttons that currently link to `#`" — actual SIGNUP_URL is the LinkedIn newsletter URL; published issues link to the Kit form.
- Lines 182–183: "under $0.01" / "roughly $0.50" per year — same stale cost claim.

Workflow comments: the workflow's own comments (.github/workflows/weekly-newsletter.yml lines 3–7 and 10) are ACCURATE — review-by-default is correctly described and the cron comment is correct. No drift in the workflow comments.

CHANHELOG.md duplicates CHANGELOG.md: CHANHELOG.md (201 lines) is a strict subset of CHANGELOG.md (566 lines). diff shows 365 lines only in CHANGELOG.md and 0 lines only in CHANHELOG.md. CHANHELOG.md has NO unique content — the P1-8 "copy anything only in CHANHELOG" step has nothing to copy; just delete the file.

## Recommended changes to the Phase 1 tasks (if any, with reason)
1. P1-3 (word budgets): The budgets (take 80, lead 250, strategic 120, region 120, consumer 80, tip 100, total 1,200) are far below the current hand-finished lengths — every block in every issue exceeds its budget, and the Lead runs 718–1,270 words against a 250 budget. Before P1-3 is implemented, Hasan should confirm whether the hand-finished format is meant to shorten to these budgets, or whether the budgets should be re-baselined to match the hand-finished format. If the hand-finished long form is the intended product, P1-3's budgets need raising.
2. P1-2 (story limits): The published issues run 3 Strategic + 3 Consumer. P1-2's limit (2+2) would cut one story from each section. Confirm with Hasan whether the hand-finished 3+3 is the intended format (in which case TOP_BUSINESS/TOP_EVERYDAY should be raised to 3 rather than the issues cut to 2), or whether 2+2 is the target.
3. L4 (link checker): L4 expects the checker to report BOTH the "novemebr" typo and thefederalregister.org in #029. The federalregister.org problem is already fixed in the stored #029 (it links to federalregister.gov). Update L4 so the checker reports thefederalregister.org only if present, and treats its absence (with federalregister.gov present) as a pass.
4. P1-8 (archive): The "copy anything only in CHANHELOG" step has nothing to copy — CHANHELOG.md has no unique content. Just delete CHANHELOG.md.
5. A5 completion: The link baseline is partial (only 20 of 77 unique URLs HTTP-verified) because the verification run was declined by the user. Re-run the link check with Hasan's go-ahead before Stage 2, so L1 has a complete baseline. Also recheck buildindigital.com (curl 000, connection failed).
6. Style lint (P1-6): the personal-terms check needs word-boundary handling — "government-affairs" currently triggers the "affair" term (false positives in #027 and #029). The casing check should also decide whether a direct quote (e.g. "The NVIDIA Board...") is exempt from the "NVIDIA" → "Nvidia" rule.

## OPEN QUESTIONS
1. Execution-risk blocker: The git clone of the repo triggered a system execution-risk check. I could not run git commands (git pull / checkout / log / commit), run python test_v10.py, or run any repo code. The audit was done read-only (plain file viewing, my own scripts, the GitHub API via the gh helper for commit history, and curl for link checks). Step 1.0 (checkout branch phase1-editorial-fixes) and Step 1.4 (commit "Phase 1 / audit: baseline report", audit/ folder only) are BLOCKED. No commit hash can be provided until the user explicitly approves proceeding despite the check. Should I proceed with git operations and running tests once Hasan approves?
2. Link-check run declined: The user declined the follow-up link-verification run on 2026-11-28. A5 is therefore partial (only 20 of 77 unique URLs HTTP-verified; 59 pairs marked "unchecked" in links_baseline.csv). Should the remaining link checks be completed, and if so, when?
3. Word budgets vs hand-finished length: Do the P1-3 budgets apply to the hand-finished format (which would require major shortening), or should they be re-baselined? (See Recommended change 1.)
4. Story limits vs hand-finished 3+3: Is 2+2 or 3+3 the target for Strategic/Consumer? (See Recommended change 2.)
5. L4 stale premise: thefederalregister.org is already fixed in #029 — should L4 be updated as in Recommended change 3?
6. Enforcement point: The "Sources:" line and the long-form bodies are hand-added, and D1 applies (EDITOR_CHECKLIST.md created). Should the checklist be the enforcement point for the hand-finished format, or should the agent be changed to produce the hand-finished format directly?

## Stage 2 — Baseline (2026-11-28)

### Test counts
- `python test_v10.py` (run from the repo root): **351 passed, 0 failed. ALL v10 TESTS PASSED.**
- A9 recorded 350 passed, 1 failed (TEST 14, environmental). The counts differ only in the fail column: TEST 14 ("build_index.py builds archive index") now PASSES because it is run from the repo root. It fails only when run outside the repo root (it runs build_index.py in a subprocess with cwd=os.path.dirname(__file__)). Total test count is unchanged (351).
- Test side effects (found while running the suite): TEST 14 recreates `newsletters/newsletter_2026_09_14.html` (a 13-byte `<html></html>` placeholder; Hasan previously removed this exact file in d27ded9) and regenerates `index.html` (count 36 → 37, em-dash encoding change); the suite also overwrites the repo-root `qa_report.md`. After every test run, restore the tree (`git checkout -- index.html qa_report.md`; delete the stray placeholder) before committing, or test artifacts will leak into commits.

### Dry run (offline, review mode)
- A clean offline render IS possible. `audit/dryrun.py` drives the real `generate_newsletter(publish=False)` with every network/LLM boundary stubbed (fetch, podcast topics, AI-relevance filter, selection, analysis, fact-check, cull, tip, social derivatives, take suggestions, link resolution, Kit/Beehiiv draft creation), using the same fixture shapes as test_v10.py. No network calls, no publishing, no Kit/Beehiiv API calls.
- Output: `audit/dryrun_before.html` (26,398 bytes; copy of review/newsletter_2026_11_30.html). The review/ bundle was removed after copying; the dry-run QA report is saved as `audit/dryrun_qa_report.md`.
- Dry-run QA result: FAIL (1 fail, 3 warn, 24 pass) — expected for a fixture issue; review mode does not abort on QA FAIL, so the HTML rendered. The fixture issue has 1 viral lead, 2 business, 2 region, 2 consumer, 2 KSA + 2 UAE Gulf Watch items, and a tip.
- Wordcount on `audit/dryrun_before.html`: **402 reading-area words (2-min read)**. Lead card 209 words (body only 15); business cards 33/39; region 22/24; Gulf Watch 4 items, 24 headline words (no summaries); tip 33 words.

### ONE QUESTION — Does the hand-finished HTML start from the agent's rendered template?
**Answer: YES in origin, NO in effect — it is a forked copy, so P1-10 to P1-15 do NOT carry over automatically.**

Evidence it starts from the agent's template:
- The CSS `:root` block in #029 is byte-identical to the agent's `HTML_TEMPLATE` (all 18 custom properties, same values, same order: --bg #eef1f7, --paper #ffffff, --panel #f3f6fb, --ink #050d1f, --cyan #0e7490, etc.).
- The body shell uses the agent's classes and structure: masthead, byline, hasan-take, section-header, email-capture (×2), share-bar, card viral, card, me-item, gulf-watch, tip-block.
- The Lead card markup matches `render_viral_block` exactly (card-title → card-angle → card-body → card-action → source-link), and business cards match `render_business_card`.
- The `<title>` format matches the agent's template ("SIGNAL // AI Intelligence Briefing - Issue #029 - November 23, 2026").
- `build_029.py` (the hand-build script, ~/workspace/goals/top-ai-voice-30-day-launch/hidden_files/signal-029/build_029.py) reads the #028 draft HTML and regex-replaces ONLY the content blocks (Take, Lead card, Strategic cards, Consumer cards, Region block, Tip block), carrying the shell over unchanged. #029's `<style>` is byte-identical to #028's, confirming the shell is inherited issue-to-issue.

Evidence it has diverged (a fork, not the live template):
- #029's `<style>` (11,337 chars) is missing 13 selectors the agent's current template has (13,326 chars, byte-identical to the dry-run output): `.hasan-angle`, `.gulf-empty-note`, `.card:hover`, `.card .card-tldr`, `.card .meta-grid` (+ .label/.value), `.cta-section .button` (+ .alt/:hover), `.social-links` (+ a). These are agent-side additions the hand fork never picked up.
- #029 has one hand-added selector the agent lacks: `.me-block .me-action` (for the Region Leader-action line the hand build emits; the agent's `render_middle_east_block` does not emit it).
- #029 has no "hasan-angle" block and no "gulf-empty" honest-empty note (features the agent's template has; the hand format does not use them). Its Take label is "Hasan Jad's take" (the agent's placeholder says "Hasan's take").
- The hand build adds a "Sources:" line no agent render function writes, and writes long-form bodies (Lead body 363 words) versus the agent's 18–26-word `what_happened` schema.

Consequence for Stage 3: because `build_029.py` starts from the previous hand-finished HTML — not from the agent's `HTML_TEMPLATE` — changes to the agent's template (P1-10 to P1-15) will NOT reach the published issues. Stage 3 must do the work Hasan prescribed for the "No" case: add the hand builder to the repo as `tools/build_issue.py` (generalised from the build_028.py/build_029.py lineage) and apply the same template changes and limits (P1-10 to P1-15, plus the D5/P1-2/P1-6 decisions) to it. The email side is the same story: the email HTML is built from the previous issue's email file with the same colour tokens, so it needs the same treatment.

### OPEN QUESTIONS — resolved at STOP 1
- Q1 (execution-risk blocker): RESOLVED — Hasan approved git commands and test runs (Nov 28, 2026). Branch created; audit committed as 8b56b95; tests run (351 passed, 0 failed).
- Q2 (link-check run declined): RESOLVED — Hasan approved; A5 finished for all 77 URLs (89 rows, 0 unchecked). buildindigital.com and aramco.com still unreachable (curl 000, rechecked).
- Q3 (word budgets vs hand-finished length), Q4 (2+2 vs 3+3), Q5 (L4 stale premise), Q6 (enforcement point): answered in "Changes after STOP 1" above (D5 changed to 1,400 FAIL / 1,200 WARN; P1-2 limits stay 2+2 with GULF_WATCH_PER_COUNTRY = 2; L4 replaced; P1-16 added as the enforcement point for finished issues).

### OPEN QUESTIONS — new (Stage 2)
7. P1-7 bot-gated domains: A5 found 11 × HTTP 403 and 1 × HTTP 401 (sec.gov ×2, nytimes ×2, nasdaq, reuters, LinkedIn share endpoints ×4, ifm.ai, investor.nvidia.com). These are bot-gating/paywall responses — the servers responded and the links load in a browser — so the baseline flags them "ok" with a note. But the agent's `_link_resolves` returns False for 403/401, so a P1-7 checker built on it would FAIL on links that are actually fine. Should P1-7 treat 403/401 as alive (for known bot-gating domains), or keep them as FAIL?
8. TEST 14 side effects: running `test_v10.py` mutates the tree (regenerates index.html, overwrites qa_report.md, recreates the newsletter_2026_09_14.html placeholder). Stage 3 runs the suite before/after every fix (R4). Should the suite be left as-is (restore the tree after each run), or should TEST 14 be fixed to clean up after itself?
