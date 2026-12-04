#!/usr/bin/env python3
"""Verify every unique outbound URL from the last 4 issues (A5 completion).

Reads audit/unique_urls.txt, HTTP-checks each URL with curl (same UA and
flags as audit/check_link.sh), and writes audit/links_verified.tsv with
columns: url, http_code, final_url.

Run from the repository root: python3 audit/verify_links.py
"""
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")


def check(url):
    try:
        res = subprocess.run(
            ["curl", "-s", "-o", "/dev/null", "-w", "%{http_code}|%{url_effective}",
             "-L", "--max-time", "10", "-A", UA, url],
            capture_output=True, text=True, timeout=20)
        out = res.stdout.strip()
        if not out or "|" not in out:
            return (url, "000", url)
        code, final = out.split("|", 1)
        return (url, code or "000", final or url)
    except Exception:
        return (url, "000", url)


def main():
    with open("audit/unique_urls.txt", encoding="utf-8") as f:
        urls = [line.strip() for line in f if line.strip()]
    print(f"checking {len(urls)} unique URLs ...", flush=True)
    results = []
    with ThreadPoolExecutor(max_workers=8) as ex:
        for r in ex.map(check, urls):
            results.append(r)
            print(f"{r[1]}\t{r[0]}", flush=True)
    with open("audit/links_verified.tsv", "w", encoding="utf-8") as f:
        for url, code, final in results:
            f.write(f"{url}\t{code}\t{final}\n")
    ok = sum(1 for _, c, _ in results if c == "200")
    print(f"wrote audit/links_verified.tsv: {len(results)} rows, {ok} x 200")


if __name__ == "__main__":
    sys.exit(main())
