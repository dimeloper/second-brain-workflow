#!/usr/bin/env python3
"""Turn one repo's work in a daily note into a Hindbrain session log.

Hindbrain (https://hindbrain.sh) keeps a ledger per project. Its `log_session`
MCP tool records what a working session did; the entry shows on the ledger at
once and never changes the project's brief. This script is the vault side: it
reads one daily note and prints, as JSON, the `log_session` call for one repo.
The agent running the update-second-brain skill makes the call through its
Hindbrain connector; this script never talks to the network.

What goes where:

  summary   the titles of that day's `## Built (<repo>: <title>)` blocks,
            including `## Built (<repo> + <other>: …)`
  done      their bullets, without "Started in" / "Continues" lines
  next      that note's open `## Follow-ups` items tagged `#repo/<repo>`
  links     the http(s) links in those bullets

Claim markers, wiki links, `#tags` and bold are stripped, as in
hindbrain-suggestions.py. The project id and `closed_next_ids` are not here:
which Hindbrain project a repo is, and which of its next items the session
finished, are read from the connector by the agent, not guessed from the vault.

The idempotency key is the repo, the date and a hash of the log, so running the
wrap-up twice with nothing new repeats the same call (Hindbrain returns the
existing entry), and a block that grew later in the day becomes a new entry.

Usage:
  hindbrain-session-log.py --repo NAME [--vault PATH] [--date YYYY-MM-DD]

Exit 0 with the call on stdout; exit 3 when the note has no Built block for the
repo, so there is nothing to log. Read-only. Stdlib only.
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


def _load(name, filename):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# The same text cleaning the project import uses, so both read the vault alike.
_sugg = _load("hindbrain_suggestions", "hindbrain-suggestions.py")
clean, cap, bullets = _sugg.clean, _sugg.cap, _sugg.bullets

SUMMARY_CAP = 2000
LINE_CAP = 500
MAX_DONE = 20
MAX_NEXT = 10
MAX_LINKS = 10
BUILT_RE = re.compile(r"^Built \((?P<repos>[^:)]+)(?::\s*(?P<title>.*))?\)\s*$")
MDLINK_RE = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
CONTEXT_RE = re.compile(r"^(Started in|Continues)\b", re.I)
URL_RE = re.compile(r"https?://[^\s)\]>`'\"]+")
OPEN_RE = re.compile(r"^- \[ \] (?P<text>.+)$")


def blocks(body):
    """[(heading, text)] for every `## ` section, keeping repeated headings."""
    out, current, lines = [], None, []
    for line in body.splitlines():
        if line.startswith("## "):
            if current is not None:
                out.append((current, "\n".join(lines).strip()))
            current, lines = line[3:].strip(), []
        elif current is not None:
            lines.append(line)
    if current is not None:
        out.append((current, "\n".join(lines).strip()))
    return out


def session_log(body, repo):
    titles, done, links = [], [], []
    for heading, text in blocks(body):
        m = BUILT_RE.match(heading)
        # One block can cover several repos: `## Built (api + web: …)`.
        if not m or repo not in {r.strip() for r in m.group("repos").split("+")}:
            continue
        if m.group("title"):
            titles.append(clean(m.group("title")))
        for item in bullets(text):
            for url in URL_RE.findall(item):
                url = url.rstrip(".,;:")
                if url not in links:
                    links.append(url)
            line = clean(MDLINK_RE.sub(r"\1", item))
            if line and not CONTEXT_RE.match(line):
                done.append(cap(line, LINE_CAP))
    if not titles and not done:
        return None

    tag = f"#repo/{repo}"
    follow = dict(blocks(body)).get("Follow-ups", "")
    nxt = []
    for line in follow.splitlines():
        m = OPEN_RE.match(line.strip())
        if m and tag in m.group("text").split():
            nxt.append(cap(clean(m.group("text")), LINE_CAP))

    summary = "; ".join(titles) or done[0]
    session = {"summary": cap(f"{repo}: {summary}", SUMMARY_CAP), "done": done[:MAX_DONE],
               "next": nxt[:MAX_NEXT], "links": links[:MAX_LINKS]}
    return {k: v for k, v in session.items() if v}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    ap.add_argument("--repo", required=True, help="repo name, as in `## Built (<repo>: …)`")
    ap.add_argument("--vault", help="vault path (default: $SBW_VAULT)")
    ap.add_argument("--date", help="the daily note's ISO date (default: today)")
    args = ap.parse_args(argv)

    vault = Path(args.vault).expanduser() if args.vault else Path(load_config()["SBW_VAULT"]).expanduser()
    day = date.fromisoformat(args.date) if args.date else date.today()
    note = vault / f"{day.isoformat()}.md"
    if not note.is_file():
        print(f"no daily note for {day.isoformat()}", file=sys.stderr)
        return 3
    session = session_log(note.read_text(encoding="utf-8"), args.repo)
    if session is None:
        print(f"nothing built for {args.repo} on {day.isoformat()}", file=sys.stderr)
        return 3
    digest = hashlib.sha256(json.dumps(session, sort_keys=True).encode()).hexdigest()[:12]
    safe = re.sub(r"[^A-Za-z0-9_.-]", "-", args.repo)
    out = {"repo": args.repo, "date": day.isoformat(),
           "idempotency_key": f"session-{safe}-{day.isoformat()}-{digest}", "session": session}
    json.dump(out, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
