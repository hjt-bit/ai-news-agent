#!/bin/bash
# check_link.sh — check one URL, print: <url>\t<code>\t<final_url>
# Usage: check_link.sh "https://example.com"
url="$1"
res=$(curl -s -o /dev/null -w "%{http_code}|%{url_effective}" -L --max-time 10 \
  -A "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36" \
  "$url" 2>/dev/null)
code="${res%%|*}"; final="${res#*|}"
[ -z "$code" ] && code="TIMEOUT"
printf '%s\t%s\t%s\n' "$url" "$code" "$final"
