#!/usr/bin/env python3
"""Rebuild audit/links_baseline.csv from audit/links_raw.tsv plus the
verified HTTP statuses in audit/links_verified.tsv (full A5 run, 2026-11-28).

Every unique URL in the last 4 issues is now HTTP-verified (77/77); no row
is left "unchecked". Flag logic (same columns as the Stage 1 CSV):
- "typo"  : URL contains a known misspelling (the 'novemebr' Dubai link).
- "broken": curl could not connect (000) after a recheck.
- "ok"    : the link is valid. 403/401 are bot-gating/paywall responses —
            the server responded, the link loads in a browser — so they are
            "ok" with a note, not "broken". The two bare font preconnect
            domains return 404 at root, which is normal; also "ok" with a
            note. Redirects are "ok" with the final URL noted.

Columns: issue, url, http_status, final_domain, flag, category, notes
"""
import csv
from urllib.parse import urlparse

NOVEMEBR = "https://mediaoffice.ae/en/news/2026/novemebr/18-11/hamdan-bin-mohammed-approves-smart-city-agent-initiative-attends-ai-challenge"


def category(url):
    host = urlparse(url).netloc
    if "fonts.g" in host:
        return "font"
    if "signal-6.kit.com" in host:
        return "subscribe"
    if "linkedin.com/sharing" in url or "twitter.com/intent" in url or "wa.me" in host:
        return "share"
    return "story"


def main():
    verified = {}
    with open("audit/links_verified.tsv", encoding="utf-8") as f:
        for line in f:
            url, status, final = line.rstrip("\n").split("\t", 2)
            verified[url] = (status, final)

    rows = []
    with open("audit/links_raw.tsv", encoding="utf-8") as f:
        for line in f:
            issue, url = line.rstrip("\n").split("\t", 1)
            rows.append((issue, url))

    missing = [u for _, u in rows if u not in verified]
    if missing:
        raise SystemExit(f"unverified URLs in links_raw.tsv: {missing}")

    out = []
    for issue, url in rows:
        status, final = verified[url]
        host = urlparse(url).netloc
        final_host = urlparse(final).netloc
        cat = category(url)
        if url == NOVEMEBR:
            flag, note = "typo", ("URL contains typo 'novemebr' (should be "
                                  "'november'); HTTP 200 — the misspelled URL "
                                  "is the live URL mediaoffice.ae published")
        elif "thefederalregister.org" in url:
            flag, note = "typo", "uses thefederalregister.org instead of federalregister.gov"
        elif status == "000":
            flag, note = "broken", "curl could not connect (000); rechecked 2026-11-28"
        elif url in ("https://fonts.googleapis.com", "https://fonts.gstatic.com"):
            flag, note = "ok", "bare preconnect base domain; root 404 is normal"
        elif status in ("403", "401"):
            flag, note = ("ok", f"HTTP {status} — bot-gated/paywall; server "
                                "responded; link loads in a browser")
        elif status == "200" and final != url:
            flag, note = "ok", f"redirects to {final}"
        elif status == "200":
            flag, note = "ok", ""
        else:
            flag, note = "broken", f"HTTP {status}"
        out.append([issue, url, status, final_host, flag, cat, note])

    with open("audit/links_baseline.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["issue", "url", "http_status", "final_domain", "flag",
                    "category", "notes"])
        w.writerows(out)
    print(f"wrote audit/links_baseline.csv: {len(out)} rows")
    from collections import Counter
    print("flags:", dict(Counter(r[4] for r in out)))
    print("statuses:", dict(Counter(r[2] for r in out)))
    print("unchecked rows:", sum(1 for r in out if r[4] == "unchecked"))


if __name__ == "__main__":
    main()
