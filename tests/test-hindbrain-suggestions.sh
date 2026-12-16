#!/usr/bin/env bash
# hindbrain-suggestions.py: vault projects -> Hindbrain propose_project calls.
#
# Fixtures only, so the assertions name specific projects and items.
# shellcheck source=tests/lib.sh
. "$(cd "$(dirname "$0")" && pwd)/lib.sh"
setup_sandbox

HS="${ENGINE}/scripts/hindbrain-suggestions.py"
echo "hindbrain-suggestions.py"

V="${SANDBOX}/vault"
mkdir -p "${V}/projects/alpha" "${V}/projects/old"
cat > "${V}/projects/alpha/_project.md" <<'EOF'
---
kind: project
status: active
repos: ["alpha-api", "alpha-web"]
---

# Alpha — invoices for small studios

## TL;DR

Alpha sends invoices and chases them. [verified]
It runs on Railway.

## Cast

| Who | Role |
|---|---|
| Someone Private | owner |

## Constraints

- **Never email a client twice in one day, whatever the dunning step.** Learned the hard way [verified].
- **Stripe live vs test.** Railway holds live keys [second-hand].
- Legal pages name Example GmbH, Lange Str. Berlin. The rest is history.

## Direction

- Ship the reminder emails before the web redesign. See [[web-redesign]].

## Artifacts and links

- Repo `example/alpha-api` (private). Key file AuthKey_SHOULD_NOT_LEAK.p8.
EOF
cat > "${V}/projects/old/_project.md" <<'EOF'
---
kind: project
status: archived
repos: ["old-repo"]
---

# Old — gone
EOF
cat > "${V}/2026-08-01.md" <<'EOF'
## Built (alpha-api: reminders)

- Reminder job.

## Follow-ups

- [ ] Add a retry to the reminder job; done when a failed send is retried once #repo/alpha-api
- [ ] Look into the font issue #repo/alpha-web
- [ ] Rotate the staging key; done when staging uses the new key #repo/alpha-api
- [ ] Something for another project; done when it ships #repo/beta
EOF
cat > "${V}/2026-08-02.md" <<'EOF'
## Follow-ups

- [x] Rotate the staging key; done when staging uses the new key #repo/alpha-api
- [ ] Write the payment-failed email; done when it sends on a failed charge #repo/alpha-web
EOF

out="${SANDBOX}/out.json"
"${HS}" --vault "${V}" --as-of 2026-08-03 > "${out}"
assert_exit 0 $? "converts a fixture vault"

field() { python3 -c "import json,sys; d=json.load(open('${out}')); print(eval(sys.argv[1]))" "$1"; }

assert_str "alpha" "$(field "','.join(s['slug'] for s in d)")" "an archived project is left out; a live one is converted"
assert_str "Alpha" "$(field "d[0]['project']['name']")" "the name is the H1 up to the em dash"
assert_str "Invoices for small studios." "$(field "d[0]['project']['overview'].split(chr(10))[0]")" "the overview starts with the rest of the H1, capitalised"
assert_str "Alpha sends invoices and chases them. It runs on Railway." "$(field "d[0]['project']['overview'].split(chr(10)*2)[1]")" "TL;DR follows, markers stripped and hard wraps joined"
assert_str "Ship the reminder emails before the web redesign. See web-redesign." "$(field "d[0]['project']['focus']")" "focus is the first Direction item, wiki links unwrapped"
assert_str "https://github.com/example/alpha-api" "$(field "d[0]['project']['repository_url']")" "the repository is a GitHub owner/repo for one of the project's repos"

assert_str "Never email a client twice in one day, whatever the dunning step." "$(field "d[0]['project']['rules'][0]")" "a long bold lead is the rule on its own"
assert_str "Stripe live vs test: Railway holds live keys." "$(field "d[0]['project']['rules'][1]")" "a short bold lead keeps the sentence after it"
assert_str "Legal pages name Example GmbH, Lange Str. Berlin." "$(field "d[0]['project']['rules'][2]")" "an abbreviation does not end the sentence"

assert_str "Write the payment-failed email|Add a retry to the reminder job" "$(field "'|'.join(n['text'] for n in d[0]['project']['next_items'])")" "next items are this project's open follow-ups with a done criterion, newest first"
assert_str "it sends on a failed charge" "$(field "d[0]['project']['next_items'][0]['done_criterion']")" "the done criterion is what follows 'done when', tags stripped"
assert_str "1" "$(field "d[0]['not_sent']['followups_without_done_when_or_over_limit']")" "a follow-up without a done criterion is counted, not sent"

TESTS_RUN=$((TESTS_RUN + 1))
if grep -q -e "Someone Private" -e "AuthKey_SHOULD_NOT_LEAK" -e "verified" "${out}"; then
  fail "Cast, Artifacts and claim markers never reach the suggestion" "$(cat "${out}")"
else
  pass "Cast, Artifacts and claim markers never reach the suggestion"
fi

again="$("${HS}" --vault "${V}" --as-of 2026-08-03 | python3 -c "import json,sys; print(json.load(sys.stdin)[0]['idempotency_key'])")"
assert_str "$(field "d[0]['idempotency_key']")" "${again}" "an unchanged note gives the same idempotency key"
sed -i.bak 's/It runs on Railway./It runs on Fly./' "${V}/projects/alpha/_project.md"
changed="$("${HS}" --vault "${V}" --as-of 2026-08-03 | python3 -c "import json,sys; print(json.load(sys.stdin)[0]['idempotency_key'])")"
TESTS_RUN=$((TESTS_RUN + 1))
if [ "${changed}" != "${again}" ]; then pass "a changed note gets a new key, so it is a new suggestion, not a conflict"; else fail "a changed note gets a new key" "${changed}"; fi

"${HS}" --vault "${V}" --project nope > /dev/null 2> "${SANDBOX}/err"
assert_exit 2 $? "an unknown --project is refused"
assert_contains "${SANDBOX}/err" "no such project: nope" "and the refusal names it"

finish
