#!/usr/bin/env bash
# hindbrain-session-log.py: one repo's work in a daily note -> a Hindbrain log_session call.
#
# Fixtures only, so the assertions name specific lines.
# shellcheck source=tests/lib.sh
. "$(cd "$(dirname "$0")" && pwd)/lib.sh"
setup_sandbox

HL="${ENGINE}/scripts/hindbrain-session-log.py"
echo "hindbrain-session-log.py"

V="${SANDBOX}/vault"
mkdir -p "${V}"
cat > "${V}/2026-08-03.md" <<'EOF'
---
date: 2026-08-03
---
## Built (alpha-api: reminder emails, PR #12)
- Continues [[2026-08-02]].
- Reminder job sends at 09:00 local; [#12](https://github.com/example/alpha-api/pull/12) merged [verified] #repo/alpha-api
- **Dunning** waits a day between steps, see https://github.com/example/alpha-api/pull/12.

## Built (beta-web: footer)
- Footer links fixed #repo/beta-web

## Built (alpha-api + alpha-web: shared login)
- Login moved to the API; the web app calls it

## Follow-ups
- [ ] Write the payment-failed email; done when it sends on a failed charge #repo/alpha-api
- [x] Rotate the staging key #repo/alpha-api #outcome/done
- [ ] Fix the footer on mobile #repo/beta-web
EOF

out="${SANDBOX}/out.json"
"${HL}" --vault "${V}" --repo alpha-api --date 2026-08-03 > "${out}"
assert_exit 0 $? "converts a repo's blocks"
field() { python3 -c "import json,sys; d=json.load(open('${out}')); print(eval(sys.argv[1]))" "$1"; }

assert_str "alpha-api: reminder emails, PR #12; shared login" "$(field "d['session']['summary']")" "the summary is the repo and every block title for it, a multi-repo block included"
assert_str "3" "$(field "len(d['session']['done'])")" "done takes the bullets of every block for the repo, without the 'Continues' line"
assert_str "Reminder job sends at 09:00 local; #12 merged" "$(field "d['session']['done'][0]")" "markdown links keep their text; markers and tags are stripped"
assert_str "Dunning waits a day between steps, see https://github.com/example/alpha-api/pull/12." "$(field "d['session']['done'][1]")" "bold is stripped"
assert_str "Write the payment-failed email; done when it sends on a failed charge" "$(field "'|'.join(d['session']['next'])")" "next is the note's open follow-ups for the repo only"
assert_str "https://github.com/example/alpha-api/pull/12" "$(field "'|'.join(d['session']['links'])")" "links are collected once each, trailing punctuation dropped"
assert_str "True" "$(field "d['idempotency_key'].startswith('session-alpha-api-2026-08-03-')")" "the key names the repo and the day"

first="$(field "d['idempotency_key']")"
"${HL}" --vault "${V}" --repo alpha-api --date 2026-08-03 > "${out}"
assert_str "${first}" "$(field "d['idempotency_key']")" "an unchanged note gives the same key, so a repeat is safe"
python3 - "${V}/2026-08-03.md" <<'EOF'
import sys; p = sys.argv[1]; s = open(p).read()
open(p, "w").write(s.replace("- Login moved to the API; the web app calls it", "- Login moved to the API; the web app calls it\n- Retries added"))
EOF
"${HL}" --vault "${V}" --repo alpha-api --date 2026-08-03 > "${out}"
if [ "$(field "d['idempotency_key']")" != "${first}" ]; then pass "a block that grew gets a new key"; else fail "a block that grew gets a new key"; fi

"${HL}" --vault "${V}" --repo gamma --date 2026-08-03 > /dev/null 2> "${SANDBOX}/err"
assert_exit 3 $? "a repo with nothing built that day exits 3"
assert_contains "${SANDBOX}/err" "nothing built for gamma on 2026-08-03" "and says so"
"${HL}" --vault "${V}" --repo alpha-api --date 2026-08-04 > /dev/null 2> "${SANDBOX}/err"
assert_exit 3 $? "a day with no note exits 3"

finish
