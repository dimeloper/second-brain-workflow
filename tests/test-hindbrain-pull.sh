#!/usr/bin/env bash
# hindbrain-pull.py: Hindbrain session logs from other tools -> daily-note blocks.
# shellcheck source=tests/lib.sh
. "$(cd "$(dirname "$0")" && pwd)/lib.sh"
setup_sandbox

HP="${ENGINE}/scripts/hindbrain-pull.py"
echo "hindbrain-pull.py"

V="${SANDBOX}/vault"
mkdir -p "${V}/projects/alpha"
cat > "${V}/projects/alpha/_project.md" <<'EOF'
---
kind: project
status: active
repos: ["alpha-api", "alpha-web"]
---
# Alpha — invoices
EOF
cat > "${V}/2026-08-02.md" <<'EOF'
## Built (alpha-api: older)
<!-- hindbrain:aaaaaaaa-0000-0000-0000-000000000000 -->
- Already pulled [second-hand, Codex via Hindbrain] #repo/alpha-api
EOF

A="${SANDBOX}/activity.json"
cat > "${A}" <<'EOF'
[{"entries": [
  {"kind": "revision", "project_id": "alpha", "revision": 3, "confirmed_at": "2026-08-03T08:00:00Z"},
  {"kind": "session", "project_id": "alpha", "id": "aaaaaaaa-0000-0000-0000-000000000000", "created_at": "2026-08-02T09:00:00Z",
   "actor": "Codex", "summary": "older", "done": ["Already pulled"], "next": [], "closed": [], "links": []},
  {"kind": "session", "project_id": "alpha", "id": "bbbbbbbb-0000-0000-0000-000000000000", "created_at": "2026-08-03T10:00:00Z",
   "actor": "Claude", "summary": "Reminder\nemails", "done": ["Reminder job sends at 09:00"], "next": ["Write the failed-payment email"],
   "closed": [], "links": ["https://github.com/example/alpha-web/pull/7"]}],
  "next_since": "2026-08-03T10:00:00Z"},
 {"entries": [
  {"kind": "session", "project_id": "beta", "id": "cccccccc-0000-0000-0000-000000000000", "created_at": "2026-08-04T10:00:00Z",
   "actor": "Grok", "summary": "Footer fixed", "done": [], "next": [], "closed": [], "links": []}],
  "next_since": null}]
EOF

out="${SANDBOX}/out.json"
"${HP}" --vault "${V}" --activity "${A}" --map beta=beta-site > "${out}"
assert_exit 0 $? "converts two pages of activity"
field() { python3 -c "import json,sys; d=json.load(open('${out}')); print(eval(sys.argv[1]))" "$1"; }

assert_str "2026-08-03|2026-08-04" "$(field "'|'.join(x['date'] for x in d['days'])")" "one block per day of the log, across pages; the one already in the vault is skipped"
assert_str "1" "$(field "d['already_in_vault']")" "an id already in a note is counted as already there"
assert_str "1" "$(field "d['revisions_confirmed']")" "confirmed revisions are counted, not written"
assert_str "## Built (alpha-web: Reminder emails)" "$(field "d['days'][0]['block'].splitlines()[0]")" "the repo is the one a PR link names among the project's repos; the summary is one line"
assert_str "<!-- hindbrain:bbbbbbbb-0000-0000-0000-000000000000 -->" "$(field "d['days'][0]['block'].splitlines()[1]")" "the log id is kept so a second pull skips it"
assert_str "- Reminder job sends at 09:00 [second-hand, Claude via Hindbrain] #repo/alpha-web" "$(field "d['days'][0]['block'].splitlines()[2]")" "done lines are marked second-hand with the assistant, and tagged"
assert_str "- [ ] Write the failed-payment email #repo/alpha-web" "$(field "d['days'][0]['block'].strip().splitlines()[-1]")" "next lines become open follow-ups"
assert_str "## Built (beta-site: Footer fixed)" "$(field "d['days'][1]['block'].splitlines()[0]")" "--map names the repo for a project the vault does not have"
assert_str "- Footer fixed [second-hand, Grok via Hindbrain] #repo/beta-site" "$(field "d['days'][1]['block'].splitlines()[2]")" "a log with no done lines keeps its summary as the one line"

"${HP}" --vault "${V}" --activity "${A}" --map broken > /dev/null 2> "${SANDBOX}/err"
assert_exit 2 $? "a --map without = is refused"

finish
