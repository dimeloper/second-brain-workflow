#!/usr/bin/env python3
"""Turn Hindbrain session logs from other tools into daily-note blocks.

Work done in a cloud Claude, Codex or Grok session never passes through this
machine, so the vault would miss it. Those tools record what they did with
Hindbrain's `log_session`; the update-second-brain skill fetches them with
`list_activity` and pipes the result here. This script prints, as JSON, one
block per day to hand to append-daily-block.py:

  ## Built (<repo>: <summary>)
  - <done line> [second-hand, <assistant> via Hindbrain] #repo/<repo>
  ## Follow-ups
  - [ ] <next line> #repo/<repo>

Each entry carries `<!-- hindbrain:<log id> -->`, and an entry whose id already
appears in a note under the vault is skipped, so pulling the same window twice
adds nothing. Revisions the owner confirmed are counted, not written: the brief
is Hindbrain's record, not the daily note's.

The repo for a Hindbrain project is, in order: a `--map project_id=repo`
argument; the `repos:` of the vault project whose slug is that project id,
choosing the one a GitHub link in the entry names, else the first; the project
id itself.

Usage:
  hindbrain-pull.py --activity FILE [--vault PATH] [--map ID=REPO ...]

FILE holds one list_activity result, or a JSON list of them (one per page).
Read-only: it never writes the vault and never talks to the network. Stdlib only.
"""

import argparse
import importlib.util
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from lib.config import load as load_config  # noqa: E402
from lib.frontmatter import parse_frontmatter  # noqa: E402
from lib.projects import discover  # noqa: E402

TAG_SAFE = re.compile(r"[^A-Za-z0-9_.-]")
SEEN_RE = re.compile(r"<!-- hindbrain:([0-9a-f-]{36}) -->")
GITHUB_RE = re.compile(r"https://github\.com/[^/]+/([^/#?]+)")
NOTE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}\.md$")


def _one_line(text):
    return re.sub(r"\s+", " ", str(text)).strip()


def repos_by_project(vault, overrides):
    found = {}
    for entry in discover(vault):
        if entry["overview"] is None:
            continue
        meta, _ = parse_frontmatter(entry["overview"].read_text(encoding="utf-8"))
        repos = meta.get("repos") or []
        if isinstance(repos, list) and repos:
            found[entry["slug"]] = list(repos)
    found.update({key: [value] for key, value in overrides.items()})
    return found


def pick_repo(candidates, links):
    """The candidate a GitHub link names, else the first: a PR link is the best evidence of where the work was."""
    for link in links:
        m = GITHUB_RE.match(link)
        if m and m.group(1) in candidates:
            return m.group(1)
    return candidates[0]


def seen_ids(vault):
    ids = set()
    for note in vault.glob("*.md"):
        if NOTE_RE.match(note.name):
            ids.update(SEEN_RE.findall(note.read_text(encoding="utf-8")))
    return ids


def pages(data):
    return data if isinstance(data, list) else [data]


def blocks(activity, repos, seen):
    by_day, confirmed, skipped = {}, 0, 0
    for page in pages(activity):
        for entry in page.get("entries", []):
            if entry.get("kind") == "revision":
                confirmed += 1
                continue
            if entry.get("kind") != "session":
                continue
            if entry["id"] in seen:
                skipped += 1
                continue
            seen.add(entry["id"])
            repo = TAG_SAFE.sub("-", pick_repo(repos.get(entry["project_id"]) or [entry["project_id"]], entry.get("links", [])))
            actor = _one_line(entry.get("actor") or "An assistant")
            tag = f"#repo/{repo}"
            lines = [f"## Built ({repo}: {_one_line(entry['summary'])})", f"<!-- hindbrain:{entry['id']} -->"]
            done = entry.get("done") or [entry["summary"]]
            lines += [f"- {_one_line(item)} [second-hand, {actor} via Hindbrain] {tag}" for item in done]
            lines += [f"- {link} {tag}" for link in entry.get("links", []) if link not in " ".join(done)]
            nxt = [f"- [ ] {_one_line(item)} {tag}" for item in entry.get("next", [])]
            day = entry["created_at"][:10]
            by_day.setdefault(day, {"built": [], "follow": []})
            by_day[day]["built"].append("\n".join(lines))
            by_day[day]["follow"] += nxt
    out = []
    for day in sorted(by_day):
        text = "\n\n".join(by_day[day]["built"])
        if by_day[day]["follow"]:
            text += "\n\n## Follow-ups\n" + "\n".join(by_day[day]["follow"])
        out.append({"date": day, "block": text + "\n"})
    return {"days": out, "already_in_vault": skipped, "revisions_confirmed": confirmed}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    ap.add_argument("--activity", required=True, help="list_activity result(s), JSON, or - for stdin")
    ap.add_argument("--vault", help="vault path (default: $SBW_VAULT)")
    ap.add_argument("--map", action="append", default=[], metavar="ID=REPO", help="Hindbrain project id to repo name")
    args = ap.parse_args(argv)

    overrides = {}
    for pair in args.map:
        if "=" not in pair:
            print(f"--map needs ID=REPO, got {pair!r}", file=sys.stderr)
            return 2
        key, value = pair.split("=", 1)
        overrides[key] = value
    vault = Path(args.vault).expanduser() if args.vault else Path(load_config()["SBW_VAULT"]).expanduser()
    raw = sys.stdin.read() if args.activity == "-" else Path(args.activity).read_text(encoding="utf-8")
    result = blocks(json.loads(raw), repos_by_project(vault, overrides), seen_ids(vault))
    json.dump(result, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
