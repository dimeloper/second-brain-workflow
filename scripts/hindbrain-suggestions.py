#!/usr/bin/env python3
"""Turn each vault project into a Hindbrain project suggestion.

Hindbrain (https://hindbrain.sh) keeps one confirmed brief per project that any
connected assistant reads. Its `propose_project` MCP tool takes a suggestion
the owner then adds or dismisses in the web app. This script is the vault side
of that: it reads `projects/<slug>/_project.md` and the recent daily notes and
prints, as JSON, one `propose_project` call per project. The agent running the
update-second-brain skill makes the calls through its Hindbrain connector; this
script never talks to the network.

What goes where:

  name            the H1, up to its em dash
  overview        the rest of the H1, then `## TL;DR`
  focus           the first item or paragraph of `## Direction`
  rules           `## Constraints`, one per bullet: the bold lead when the
                  bullet has one, otherwise its first sentence
  repository_url  a `owner/repo` or github.com link in the note whose repo is
                  one of the project's `repos:`
  next_items      open `## Follow-ups` items for the project's repos, newest
                  first, that say "done when"; the rest of the line is the done
                  criterion. Items without one are counted, not sent, because a
                  Hindbrain next item needs a done criterion.

Claim markers (`[verified]`, `[second-hand, …]`), wiki links and `#tags` are
stripped: they are vault conventions, not brief content. Nothing is sent from
`## Artifacts and links`, `## Credentials and keys` or `## Cast`. Hindbrain
refuses a suggestion that looks like it holds a secret; when it does, drop the
offending rule or next item and send the rest.

The idempotency key is the slug plus a hash of the suggestion, so re-running
after nothing changed repeats the same call (Hindbrain returns the existing
suggestion), and a changed note becomes a new suggestion rather than a conflict.

Usage:
  hindbrain-suggestions.py [--vault PATH] [--project SLUG ...] [--as-of DATE]

Read-only. Stdlib only.
"""

import argparse
import hashlib
import importlib.util
import json
import re
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from lib.config import load as load_config  # noqa: E402
from lib.followup_threads import build  # noqa: E402
from lib.followups import annotate, vault_repos  # noqa: E402
from lib.frontmatter import parse_frontmatter  # noqa: E402
from lib.projects import discover  # noqa: E402

# Statuses that mean the project is still something an assistant works on.
LIVE_STATUSES = {"active", "standing", "paused"}
MAX_RULES = 20
MAX_NEXT = 5
OVERVIEW_CAP = 4000
FOCUS_CAP = 1000
RULE_CAP = 400
NEXT_CAP = 1000
FOLLOWUP_WINDOW_DAYS = 90

MARKER_RE = re.compile(r"\s*\[(?:verified|second-hand|inferred|unverified)[^\]]*\]", re.I)
WIKILINK_RE = re.compile(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]")
TAG_RE = re.compile(r"\s*#(?:repo|outcome|flag|due)/\S+")
DONE_WHEN_RE = re.compile(r"[;,—–-]?\s*done when\s+", re.I)
BOLD_LEAD_RE = re.compile(r"^\*\*(.+?)\*\*")


def _load_followups():
    """check-followups.py, imported rather than re-implemented.

    Its collect() is what decides which items are open, and a second parser
    would be a second answer to that question.
    """
    spec = importlib.util.spec_from_file_location("check_followups", HERE / "check-followups.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def clean(text):
    text = MARKER_RE.sub("", text).replace("**", "")
    text = WIKILINK_RE.sub(lambda m: m.group(2) or m.group(1), text)
    text = TAG_RE.sub("", text)
    return re.sub(r"[ \t]+", " ", text).strip()


def cap(text, limit):
    if len(text) <= limit:
        return text
    cut = text[:limit - 1].rsplit(" ", 1)[0]
    return cut + "…"


def sections(body):
    """{heading: text} for every `## ` section of a note body."""
    out, current, lines = {}, None, []
    for line in body.splitlines():
        if line.startswith("## "):
            if current is not None:
                out[current] = "\n".join(lines).strip()
            current, lines = line[3:].strip(), []
        elif current is not None:
            lines.append(line)
    if current is not None:
        out[current] = "\n".join(lines).strip()
    return out


def reflow(text):
    """Join hard-wrapped lines; keep paragraph breaks and list items apart."""
    out = []
    for line in text.splitlines():
        stripped = line.strip()
        if out and stripped and out[-1] and not stripped.startswith("- ") and not out[-1].startswith("- "):
            out[-1] += " " + stripped
        elif out and stripped and stripped[:2] != "- " and out[-1].startswith("- ") and line.startswith("  "):
            out[-1] += " " + stripped
        else:
            out.append(stripped)
    return "\n".join(out).strip()


def bullets(text):
    """Top-level `- ` items, continuation lines joined."""
    items = []
    for line in text.splitlines():
        if line.startswith("- "):
            items.append(line[2:].strip())
        elif items and line.startswith("  ") and line.strip():
            items[-1] += " " + line.strip()
    return items


def first_block(text):
    """The first bullet, or failing that the first paragraph."""
    found = bullets(text)
    if found:
        return found[0]
    return text.split("\n\n", 1)[0].replace("\n", " ").strip() if text else ""


def first_sentence(text):
    """Up to the first sentence end that is not an abbreviation such as `Str.`."""
    for m in re.finditer(r"[.!?](?=\s+[A-Z`*(])", text):
        word = re.search(r"([\w-]+)$", text[:m.start()])
        if m.group() == "." and word and len(word.group(1).split("-")[-1]) <= 3 and word.group(1)[:1].isupper():
            continue
        return text[:m.end()].strip()
    return text.strip()


def rule_from(bullet):
    """The bold lead of a constraint, or its first sentence.

    A short lead ("Stripe live vs test.") is a headline, not a rule, so it keeps
    the sentence after it.
    """
    m = BOLD_LEAD_RE.match(bullet)
    if m:
        lead = clean(m.group(1)).rstrip(".:")
        if len(lead) >= 50:
            return lead + "."
        rest = first_sentence(clean(bullet[m.end():]).lstrip(".: "))
        if not rest:
            return lead + "."
        return f"{lead} {rest}" if rest[:1].islower() else f"{lead}: {rest}"
    return first_sentence(clean(bullet))


def repository_url(text, repos):
    for repo in repos:
        name = re.escape(repo)
        m = re.search(rf"github\.com/([\w.-]+)/{name}\b", text) or \
            re.search(rf"`([\w.-]+)/{name}`", text)
        if m:
            return f"https://github.com/{m.group(1)}/{repo}"
    return ""


def split_heading(body):
    m = re.search(r"^# (.+)$", body, re.M)
    if not m:
        return "", ""
    title = m.group(1).strip()
    for sep in (" — ", " – ", " - "):
        if sep in title:
            name, rest = title.split(sep, 1)
            return name.strip(), rest.strip()
    return title, ""


def open_followups(vault, as_of):
    """Open follow-up threads from recent notes, each stamped with its repo."""
    cf = _load_followups()
    known = vault_repos(vault)
    notes = [(d, p) for d, p in cf.daily_notes(vault)
             if 0 <= (as_of - d).days <= FOLLOWUP_WINDOW_DAYS]
    records, done, _ = cf.collect(notes, as_of, known)
    annotate(records, known, text=lambda r: r["item"], context=lambda r: r["context"])
    annotate(done, known, text=lambda r: r["item"], context=lambda r: r["context"])
    threads, _ = build([r for r in records if not r.get("outcome")], as_of, done=done)
    return threads


def next_items(threads, repos):
    mine = [t for t in threads if t.get("repo") in repos]
    mine.sort(key=lambda t: max(t.get("dates") or [t["date"]]), reverse=True)
    items, skipped = [], 0
    for thread in mine:
        parts = DONE_WHEN_RE.split(thread["item"], maxsplit=1)
        if len(parts) != 2 or not clean(parts[1]):
            skipped += 1
            continue
        if len(items) == MAX_NEXT:
            skipped += 1
            continue
        items.append({"text": cap(clean(parts[0]).rstrip(";,—– "), NEXT_CAP),
                      "done_criterion": cap(clean(parts[1]), NEXT_CAP)})
    return items, skipped


def suggestion(entry, threads):
    text = entry["overview"].read_text(encoding="utf-8")
    meta, _ = parse_frontmatter(text)
    meta = meta or {}
    status = str(meta.get("status", "")).strip()
    if status and status not in LIVE_STATUSES:
        return None
    repos = meta.get("repos") or []
    repos = [repos] if isinstance(repos, str) else list(repos)
    repos = list(dict.fromkeys([*repos, entry["slug"]]))
    body = text.split("\n---", 1)[1] if text.startswith("---\n") and "\n---" in text[4:] else text

    name, subtitle = split_heading(body)
    parts = sections(body)
    subtitle = subtitle[:1].upper() + subtitle[1:] if subtitle else ""
    overview = "\n\n".join(x for x in (subtitle.rstrip(".") + "." if subtitle else "",
                                       clean(reflow(parts.get("TL;DR", "")))) if x)
    rules = [r for r in (rule_from(b) for b in bullets(parts.get("Constraints", ""))) if len(r) > 1]
    items, skipped = next_items(threads, set(repos))

    project = {
        "name": cap(name or entry["slug"], 120),
        "overview": cap(overview or name or entry["slug"], OVERVIEW_CAP),
        "focus": cap(clean(first_block(parts.get("Direction", ""))), FOCUS_CAP),
        "repository_url": repository_url(body, repos),
        "rules": [cap(r, RULE_CAP) for r in rules[:MAX_RULES]],
        "next_items": items,
    }
    project = {k: v for k, v in project.items() if v}
    digest = hashlib.sha256(json.dumps(project, sort_keys=True).encode()).hexdigest()[:12]
    return {
        "slug": entry["slug"],
        "idempotency_key": f"vault-{entry['slug']}-{digest}",
        "project": project,
        "not_sent": {"rules_over_limit": max(0, len(rules) - MAX_RULES),
                     "followups_without_done_when_or_over_limit": skipped},
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    ap.add_argument("--vault", help="vault path (default: $SBW_VAULT)")
    ap.add_argument("--project", action="append", help="only this project slug (repeatable)")
    ap.add_argument("--as-of", help="treat this ISO date as today")
    args = ap.parse_args(argv)

    vault = Path(args.vault).expanduser() if args.vault else Path(load_config()["SBW_VAULT"]).expanduser()
    as_of = date.fromisoformat(args.as_of) if args.as_of else date.today()
    entries = [e for e in discover(vault) if e["overview"] is not None]
    if args.project:
        wanted = set(args.project)
        missing = wanted - {e["slug"] for e in entries}
        if missing:
            print(f"no such project: {', '.join(sorted(missing))}", file=sys.stderr)
            return 2
        entries = [e for e in entries if e["slug"] in wanted]

    threads = open_followups(vault, as_of)
    out = [s for s in (suggestion(e, threads) for e in entries) if s]
    json.dump(out, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
