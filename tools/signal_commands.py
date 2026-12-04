#!/usr/bin/env python3
"""SIGNAL review commands (Phase 1d, Step 3).

Parses Hasan's review commands from GitHub Issue comments on the
"SIGNAL #NNN - ready for review" issue and applies them:

    /approve [2|3|<text>]   approval 1 — pick the take (recommended by
                            default, option N, or the given text word
                            for word) and rebuild the FINAL preview
    /swap <slot> <reserve>  replace the story at <slot> with a reserve
                            (1-based index, or a headline substring
                            matching exactly one reserve in that section)
    /change <note>          record a change note, rebuild the preview
    /publish                approval 2 — publish to the archive and
                            refresh the Kit draft

Only GitHub user "hjt-bit" may issue commands; everyone else is ignored.
Nothing here posts to LinkedIn/X/Threads, schedules Kit, or merges
anything. Kit is the only email; there is no beehiiv path.

Usage (called by .github/workflows/signal-review.yml):
    python tools/signal_commands.py --author <login> --body-file <file>
        --content <content.json> --state <state.json>
        [--comment-out <file>]
Exits 0 when a command was handled, 2 when the comment was ignored.
"""
import argparse
import copy
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import build_issue  # noqa: E402

OWNER = "hjt-bit"

# Kit API v4 (GitHub Actions path — the Kit CLI is not installed on
# runners, so the workflow calls the API directly with the KIT_API_KEY
# secret; locally the CLI is used instead).
KIT_API_BASE = "https://api.kit.com/v4"

# Slot names for /swap (see the FINAL PLAN, Step 3).
SLOTS = ("lead", "strategic1", "strategic2", "region1", "region2",
         "gulf-ksa1", "gulf-ksa2", "gulf-uae1", "gulf-uae2",
         "consumer1", "consumer2", "tip")

_COMMAND_RE = re.compile(r"/(approve|swap|change|publish)\b", re.IGNORECASE)


def parse_command(body):
    """Parse the FIRST command in a comment body.

    Returns a dict, or None when the body has no (well-formed) command.
    The command word is case-insensitive; take text / note / reserve
    substring are preserved verbatim. Leading/trailing whitespace and
    text around the command are tolerated (the command may be on its
    own line). Shapes:
        /approve          -> {"command": "approve", "option": None}
        /approve 2        -> {"command": "approve", "option": 2}
        /approve <text>   -> {"command": "approve", "option": None,
                              "text": "<verbatim>"}
        /swap s1 2        -> {"command": "swap", "slot": "s1",
                              "reserve": "2"}
        /change <note>    -> {"command": "change", "note": "<verbatim>"}
        /publish          -> {"command": "publish"}
    Malformed input returns None: /approve 9, /swap with a missing
    argument, /change with no note, an unknown command like /delete,
    or a comment that is only prose.
    """
    if not body or not isinstance(body, str):
        return None
    m = _COMMAND_RE.search(body)
    if not m:
        return None
    word = m.group(1).lower()
    # Arguments live on the same line as the command.
    rest = m.string[m.end():].splitlines()[0] if m.end() < len(m.string) else ""
    arg = rest.strip()
    if word == "approve":
        if not arg:
            return {"command": "approve", "option": None}
        if re.fullmatch(r"[0-9]+", arg):
            n = int(arg)
            if 1 <= n <= 3:
                return {"command": "approve", "option": n}
            return None
        return {"command": "approve", "option": None, "text": arg}
    if word == "swap":
        parts = arg.split(None, 1)
        if len(parts) < 2:
            return None
        return {"command": "swap", "slot": parts[0],
                "reserve": parts[1].strip()}
    if word == "change":
        if not arg:
            return None
        return {"command": "change", "note": arg}
    if word == "publish":
        return {"command": "publish"}
    return None


def _slot_target(slot):
    """(section, key, index) for a slot name, or None for an unknown slot."""
    if slot == "lead":
        return ("lead", None, None)
    if slot == "tip":
        return ("tip", None, None)
    m = re.fullmatch(r"(strategic|region|consumer)([12])", slot)
    if m:
        return (m.group(1), None, int(m.group(2)) - 1)
    m = re.fullmatch(r"gulf-(ksa|uae)([12])", slot)
    if m:
        return ("gulf_watch", m.group(1), int(m.group(2)) - 1)
    return None


def _slot_value(content, slot):
    """The story/tip dict currently at a slot (raises KeyError/IndexError
    when the slot has no story in this issue)."""
    section, key, index = _slot_target(slot)
    if section in ("lead", "tip"):
        return content[section]
    if section == "gulf_watch":
        return content["gulf_watch"][key][index]
    return content[section][index]


def _set_slot(content, slot, value):
    section, key, index = _slot_target(slot)
    if section in ("lead", "tip"):
        content[section] = value
    elif section == "gulf_watch":
        content["gulf_watch"][key][index] = value
    else:
        content[section][index] = value


def _reserve_list(state, slot):
    """The reserve list a slot draws from (lead/tip hold a single dict,
    treated as a one-item list). Returns None for an unknown slot."""
    target = _slot_target(slot)
    if target is None:
        return None
    section, key, _index = target
    reserves = state.get("reserves") or {}
    if section in ("lead", "tip"):
        item = reserves.get(section)
        return [item] if isinstance(item, dict) else []
    if section == "gulf_watch":
        return list((reserves.get("gulf_watch") or {}).get(key) or [])
    return list(reserves.get(section) or [])


def _reserve_title(item):
    """Headline/title a reserve is matched against (stories, Gulf items,
    and the tip all carry one)."""
    if not isinstance(item, dict):
        return ""
    return item.get("headline") or item.get("title") or ""


def _resolve_reserve(reserves, reserve):
    """Resolve a reserve argument: a 1-based index into the slot's reserve
    list, or a headline substring (case-insensitive) matching exactly one
    reserve in that section. Returns (item, error); error is None on success."""
    arg = reserve.strip()
    if re.fullmatch(r"[0-9]+", arg):
        i = int(arg) - 1
        if 0 <= i < len(reserves):
            return reserves[i], None
        return None, (f"reserve {arg} is out of range — this slot has "
                      f"{len(reserves)} reserve(s)")
    needle = arg.lower()
    matches = [r for r in reserves if needle in _reserve_title(r).lower()]
    if len(matches) == 1:
        return matches[0], None
    if not matches:
        return None, f"no reserve in this slot matches '{reserve}'"
    return None, (f"{len(matches)} reserves match '{reserve}' — be more "
                  "specific: use a longer headline substring or a reserve "
                  "number")


def _load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _save_json(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)
        f.write("\n")


def _preview_link(state):
    return state.get("preview_url") or state.get("preview_path") or ""


def _kit_link(state):
    return state.get("kit_url") or ""


def _rebuild(content_path, state, link_status_fn=None):
    """Rebuild the preview after a command: a draft build while the take
    is unapproved, a final build once it is approved. Raises SystemExit
    when the builder refuses (QA FAIL)."""
    content = _load_json(content_path)
    draft = not content.get("take_approved")
    build_issue.build_issue(content_path, state.get("preview_path"),
                            state.get("email_path"),
                            link_status_fn=link_status_fn, draft=draft)


# ─── Handlers ────────────────────────────────────────────────────────────────

def apply_approve(content_path, state_path, option=None, text=None,
                  link_status_fn=None):
    """APPROVAL 1: pick the take (recommended if option and text are both
    None; option N picks take_options[N-1]; text is used word for word),
    record it, and rebuild the FINAL preview. Returns the comment text to
    post. Refuses (clear message, no changes) when the option is out of
    range or the text is empty."""
    content = _load_json(content_path)
    state = _load_json(state_path)
    options = state.get("take_options") or []
    take = None
    if text is not None:
        take = text.strip()
        if not take:
            return ("Cannot approve an empty take — send /approve, "
                    "/approve 2, /approve 3, or /approve <your take text>. "
                    "Nothing changed.")
    elif option is not None:
        if not 1 <= option <= len(options):
            return (f"Take option {option} is out of range — this issue "
                    f"has {len(options)} take option(s). Send /approve, "
                    "/approve 2, /approve 3, or /approve <your take text>. "
                    "Nothing changed.")
        take = (options[option - 1].get("text") or "").strip()
        if not take:
            return (f"Take option {option} has no text recorded — send "
                    "/approve <your take text> instead. Nothing changed.")
    else:
        recommended = [o for o in options if o.get("recommended")]
        if not recommended:
            return ("No recommended take is recorded for this issue — send "
                    "/approve 2, /approve 3, or /approve <your take text>. "
                    "Nothing changed.")
        take = (recommended[0].get("text") or "").strip()
        if not take:
            return ("The recommended take has no text recorded — send "
                    "/approve <your take text> instead. Nothing changed.")
    content["take"] = take
    content["take_approved"] = True
    _save_json(content_path, content)
    state["approved_take"] = take
    state["take_approved"] = True
    _save_json(state_path, state)
    try:
        _rebuild(content_path, state, link_status_fn=link_status_fn)
    except SystemExit as e:
        return (f"Take approved: \"{take}\"\n\n"
                f"The final preview rebuild failed (exit {e.code}) — the "
                "take is recorded, but the preview link below may be stale. "
                "Check the workflow run before publishing.\n\n"
                f"Final preview: {_preview_link(state)}")
    lines = [f"Take approved: \"{take}\"", "",
             f"Final preview: {_preview_link(state)}"]
    if _kit_link(state):
        lines += ["", f"Distribution kit: {_kit_link(state)}"]
    return "\n".join(lines)


def apply_swap(content_path, state_path, slot, reserve, link_status_fn=None):
    """Replace the story at <slot> with the named reserve (from
    state["reserves"]) and rebuild the preview (draft build if the take
    is not yet approved, final build if it is). Returns the comment text
    to post. Refuses (clear message, no changes) on a bad slot, a bad
    reserve, or a reserve that would break validation."""
    content = _load_json(content_path)
    state = _load_json(state_path)
    if _slot_target(slot) is None:
        return (f"Unknown slot \"{slot}\". Valid slots: "
                f"{', '.join(SLOTS)}. Nothing changed.")
    try:
        current = _slot_value(content, slot)
    except (KeyError, IndexError, TypeError):
        return f"Slot {slot} has no story in this issue — nothing to swap."
    reserves = _reserve_list(state, slot)
    if not reserves:
        return (f"No reserves are recorded for slot {slot} — nothing to "
                "swap in.")
    item, err = _resolve_reserve(reserves, reserve)
    if err:
        return f"Cannot swap {slot}: {err}. Nothing changed."
    new_content = copy.deepcopy(content)
    _set_slot(new_content, slot, copy.deepcopy(item))
    try:
        build_issue.validate_content(new_content)
    except build_issue.ContentError as e:
        return (f"Cannot swap {slot}: that reserve would break validation "
                f"({e}). Nothing changed.")
    _save_json(content_path, new_content)
    try:
        _rebuild(content_path, state, link_status_fn=link_status_fn)
    except SystemExit as e:
        return (f"Swapped {slot}: \"{_reserve_title(current)}\" → "
                f"\"{_reserve_title(item)}\"\n\n"
                f"The preview rebuild failed (exit {e.code}) — the swap is "
                "saved, but the preview link below may be stale. Check the "
                "workflow run before publishing.\n\n"
                f"Updated preview: {_preview_link(state)}")
    return (f"Swapped {slot}: \"{_reserve_title(current)}\" → "
            f"\"{_reserve_title(item)}\"\n\n"
            f"Updated preview: {_preview_link(state)}")


def apply_change(content_path, state_path, note, link_status_fn=None):
    """Record a change note in state["change_requests"] and rebuild the
    preview (draft or final, as above). Complex edits are NOT interpreted
    here — recording + rebuilding is the contract. Returns the comment
    text to post."""
    state = _load_json(state_path)
    requests = state.get("change_requests") or []
    requests.append(note)
    state["change_requests"] = requests
    _save_json(state_path, state)
    try:
        _rebuild(content_path, state, link_status_fn=link_status_fn)
    except SystemExit as e:
        return (f"Noted: \"{note}\"\n\n"
                f"The preview rebuild failed (exit {e.code}) — the note is "
                "recorded, but the preview link below may be stale. Check "
                "the workflow run.\n\n"
                f"Updated preview: {_preview_link(state)}")
    return (f"Noted: \"{note}\"\n\n"
            f"Updated preview: {_preview_link(state)}")


# ─── Kit ─────────────────────────────────────────────────────────────────────

def _kit_executable():
    """The Kit CLI: $KIT_CLI, else the pinned path, else `kit` on PATH."""
    override = os.environ.get("KIT_CLI")
    if override:
        return override
    pinned = "/home/hatch/workspace/skills/kit/bin/kit"
    return pinned if os.path.exists(pinned) else "kit"


def _run_kit(args):
    """Run the Kit CLI. Returns (returncode, stdout, stderr)."""
    try:
        proc = subprocess.run([_kit_executable()] + args,
                              capture_output=True, text=True, timeout=120)
        return proc.returncode, proc.stdout, proc.stderr
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, "", str(e)


def _parse_kit_draft_id(output):
    """Extract the draft id from `kit broadcast create-draft` output.

    The CLI prints {"status": <http>, "body": <Kit API JSON>}; the id may
    sit at body.broadcast.id, body.data.id, or body.id."""
    try:
        payload = json.loads(output)
    except (ValueError, TypeError):
        return None
    body = payload.get("body") if isinstance(payload, dict) else None
    if isinstance(body, str):
        try:
            body = json.loads(body)
        except ValueError:
            return None
    if not isinstance(body, dict):
        return None
    for candidate in (body.get("broadcast"), body.get("data"), body):
        if isinstance(candidate, dict) and candidate.get("id") is not None:
            try:
                return int(candidate["id"])
            except (TypeError, ValueError):
                return None
    return None


def _kit_api_request(method, path, payload=None):
    """Call the Kit API v4 with KIT_API_KEY (GitHub Actions path).
    Returns (status, body dict). Raises ValueError on a transport or
    JSON failure, RuntimeError on an HTTP error."""
    api_key = os.environ.get("KIT_API_KEY", "").strip()
    if not api_key:
        raise ValueError("KIT_API_KEY is not set")
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        KIT_API_BASE + path, data=data, method=method,
        headers={"Content-Type": "application/json",
                 "X-Kit-Api-Key": api_key,
                 "User-Agent": "signal-review-commands/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="ignore")[:300]
        raise RuntimeError(f"Kit API {method} {path} failed (HTTP {e.code}): {detail}")
    except (OSError, ValueError) as e:
        raise ValueError(f"Kit API {method} {path} failed: {e}")


def _kit_create_draft_via_api(subject, html_path, preview):
    """POST /broadcasts (draft-only: public false, send_at null).
    Returns the new draft id."""
    with open(html_path, encoding="utf-8") as f:
        html = f.read()
    _status, body = _kit_api_request("POST", "/broadcasts", {
        "subject": subject, "content": html, "preview_text": preview or "",
        "public": False,   # DRAFT-ONLY: never publish to the archive
        "send_at": None,   # DRAFT-ONLY: never schedule, never send
    })
    for candidate in (body.get("broadcast"), body.get("data"), body):
        if isinstance(candidate, dict) and candidate.get("id") is not None:
            return int(candidate["id"])
    raise ValueError(f"Kit API did not return a broadcast id: {json.dumps(body)[:300]}")


def _kit_delete_via_api(draft_id):
    """DELETE /broadcasts/{id}. Best-effort: returns True on success."""
    try:
        _status, _body = _kit_api_request("DELETE", f"/broadcasts/{draft_id}")
        return True
    except Exception:
        return False


def _kit_subject_and_preview(content, state):
    """Kit email subject ('SIGNAL #NNN: <take>', 60 chars) and preview
    (first '30 seconds' row, 90 chars). Returns (subject, preview,
    subject_was_truncated)."""
    nnn = state.get("issue_number") or content.get("issue_number") or "???"
    take = (content.get("take") or "").strip()
    subject = f"SIGNAL #{nnn}: {take}"
    truncated = False
    if len(subject) > 60:
        # The take headline must be <=46 chars for the 60-char subject;
        # cut at a word boundary where possible. This is a draft, so a
        # truncated subject is flagged in the /publish reply.
        head = f"SIGNAL #{nnn}: "
        keep = 60 - len(head)
        take_part = take[:keep]
        if " " in take_part:
            take_part = take_part.rsplit(" ", 1)[0]
        subject = head + take_part.rstrip()
        truncated = True
    bullets = (content.get("thirty_seconds") or {}).get("bullets") or []
    preview = (bullets[0].get("text") or "").strip() if bullets else ""
    if len(preview) > 90:
        preview = preview[:90]
        if " " in preview:
            preview = preview.rsplit(" ", 1)[0].rstrip()
    return subject, preview, truncated


def _update_kit_draft(state, content, kit_runner=None):
    """Delete the old Kit draft (if kit_draft_id is set) and create a new
    one from the final email HTML, with the same subject/preview.
    Returns (new_id or None, note or None). A Kit failure is reported,
    never silent — the publish itself is not rolled back for it.
    GitHub Actions path: when KIT_API_KEY is set, the Kit API v4 is
    called directly (the Kit CLI is not installed on runners). Local
    path: the Kit CLI (kit_runner, or _run_kit)."""
    email_path = state.get("email_path")
    if not email_path or not os.path.exists(email_path):
        return None, "the final email HTML was not found, so no Kit draft was created"
    subject, preview, truncated = _kit_subject_and_preview(content, state)
    old_id = state.get("kit_draft_id")
    if os.environ.get("KIT_API_KEY", "").strip():
        if old_id is not None:
            _kit_delete_via_api(old_id)
        try:
            new_id = _kit_create_draft_via_api(subject, email_path, preview)
        except Exception as e:
            return None, (f"Kit draft creation failed ({e}) — the "
                          "issue is published, but the Kit draft was not "
                          "updated; create it manually from the final email HTML")
        if truncated:
            return new_id, "the Kit subject was truncated to 60 chars"
        return new_id, None
    runner = kit_runner or _run_kit
    if old_id is not None:
        runner(["broadcast", "delete", "--id", str(old_id)])
    args = ["broadcast", "create-draft", "--subject", subject,
            "--html-file", email_path]
    if preview:
        args += ["--preview", preview]
    rc, out, _err = runner(args)
    new_id = _parse_kit_draft_id(out) if rc == 0 else None
    if new_id is None:
        return None, (f"Kit draft creation failed (kit exit {rc}) — the "
                      "issue is published, but the Kit draft was not "
                      "updated; create it manually from the final email HTML")
    if truncated:
        return new_id, "the Kit subject was truncated to 60 chars"
    return new_id, None


def apply_publish(content_path, state_path, link_status_fn=None,
                  kit_runner=None, web_out=None):
    """APPROVAL 2: refuse unless the take is already approved. Otherwise
    record publish_approved, call build_issue.publish_issue() (removes
    noindex, writes to newsletters/, rebuilds index.html), then update
    the Kit draft (delete the old one, create a new one from the final
    email HTML, store the new id in the state). Returns the comment text
    to post."""
    content = _load_json(content_path)
    state = _load_json(state_path)
    if not content.get("take_approved"):
        return ("Cannot publish: the take has not been approved yet. "
                "Approve it first with /approve (or /approve 2 / 3). "
                "Nothing changed.")
    state["publish_approved"] = True
    _save_json(state_path, state)
    try:
        published = build_issue.publish_issue(content_path, state_path,
                                              web_out)
    except SystemExit as e:
        state["publish_approved"] = False
        _save_json(state_path, state)
        return (f"Publish failed (exit {e.code}) — nothing was published. "
                "Check the workflow run and try /publish again.")
    except OSError as e:
        state["publish_approved"] = False
        _save_json(state_path, state)
        return (f"Publish failed ({e}) — nothing was published. Check the "
                "workflow run and try /publish again.")
    new_id, kit_note = _update_kit_draft(state, content,
                                         kit_runner=kit_runner)
    if new_id is not None:
        state["kit_draft_id"] = new_id
    if kit_note is not None:
        state["kit_error"] = kit_note
    else:
        state.pop("kit_error", None)
    _save_json(state_path, state)
    nnn = state.get("issue_number") or content.get("issue_number") or "???"
    archive_url = (f"{build_issue.agent.PAGES_BASE_URL}/newsletters/"
                   f"{os.path.basename(published)}")
    lines = [f"Published — SIGNAL #{nnn} is live in the archive:",
             archive_url]
    if new_id is not None:
        lines += ["", f"Kit draft updated (draft #{new_id}) — not scheduled, "
                      "not sent."]
    if kit_note is not None:
        lines += ["", f"Kit note: {kit_note}."]
    return "\n".join(lines)


def handle_comment(author, body, content_path, state_path,
                   link_status_fn=None, kit_runner=None):
    """Entry point: ignore non-owners and comments with no command,
    otherwise dispatch to the handler and return the reply to post."""
    if author != OWNER:
        return {"ignored": True, "reason": "not the owner"}
    parsed = parse_command(body)
    if parsed is None:
        return {"ignored": True, "reason": "no command"}
    cmd = parsed["command"]
    if cmd == "approve":
        comment = apply_approve(content_path, state_path,
                                option=parsed.get("option"),
                                text=parsed.get("text"),
                                link_status_fn=link_status_fn)
    elif cmd == "swap":
        comment = apply_swap(content_path, state_path, parsed["slot"],
                             parsed["reserve"],
                             link_status_fn=link_status_fn)
    elif cmd == "change":
        comment = apply_change(content_path, state_path, parsed["note"],
                               link_status_fn=link_status_fn)
    elif cmd == "publish":
        comment = apply_publish(content_path, state_path,
                                link_status_fn=link_status_fn,
                                kit_runner=kit_runner)
    else:  # pragma: no cover — parse_command only returns known commands
        return {"ignored": True, "reason": "no command"}
    return {"ignored": False, "comment": comment}


def main(argv):
    parser = argparse.ArgumentParser(prog="signal_commands")
    parser.add_argument("--author", required=True)
    parser.add_argument("--body-file", required=True)
    parser.add_argument("--content", required=True, dest="content_path")
    parser.add_argument("--state", required=True, dest="state_path")
    parser.add_argument("--comment-out", default=None)
    args = parser.parse_args(argv)
    with open(args.body_file, encoding="utf-8") as f:
        body = f.read()
    try:
        result = handle_comment(args.author, body, args.content_path,
                                args.state_path)
    except SystemExit:
        raise
    except Exception as e:  # noqa: BLE001 — the workflow must see a nonzero exit
        print(f"signal_commands: {e}", file=sys.stderr)
        return 1
    if result.get("ignored"):
        print(f"signal_commands: ignored ({result.get('reason')})")
        return 2
    comment = result["comment"]
    if args.comment_out:
        with open(args.comment_out, "w", encoding="utf-8") as f:
            f.write(comment)
    else:
        print(comment)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
