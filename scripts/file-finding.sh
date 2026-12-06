#!/usr/bin/env bash
# File a safeguard finding as ONE GitHub issue and ONE email, and stay quiet while it is unchanged.
#
# usage: file-finding.sh <label> <color> <label-description> <issue-title> <body-file> <email-subject>
#
# WHY (Ryan 2026-10-05: "one email per finding"). check-content-fidelity.yml and
# check-verification-age.yml commented on their issue EVERY run and sent no email of their own,
# so they reached Ryan only through GitHub's "all jobs have failed" mail plus the issue mail.
# Their three older siblings (links, med-claims, freshness) already notify on CHANGE, not on
# STATE, keyed on a fingerprint in the issue body. This gives these two the same rule:
#   - same finding as the open issue  -> no comment, no email, green run
#   - new or different finding        -> create or update the issue (unassigned), send OUR email
# The issue is never assigned: assignment is what made GitHub send a second mail.
#
# THE FINGERPRINT is the body's FINDINGS section only: everything before the first "## " heading
# (Warnings / Approaching sections change without the finding changing), with lines about a
# source that "could not fetch" dropped (network flake is not a new finding) and every digit
# removed (timestamps and "52 days" counters move every week).
#
# OPT-IN: REOPEN_WITHIN_HOURS=N (only site-up.yml sets it, 2026-12-06). With no open issue, a bot issue
# with this label that CLOSED in the last N hours is reopened and treated as the open one. So a finding
# that clears and comes back within N hours (a flapping outage, checked twice an hour) reopens the same
# issue with a short comment and sends no second email when it is the same finding; a different finding
# still comments, updates the body and emails, exactly like an open issue. Unset = the old behaviour.
#
# OPT-IN: EMAIL_EVEN_IF_ISSUE_FAILS=1 (only site-up.yml sets it, 2026-12-06). A failed GitHub issue call no
# longer stops the email: the email goes out, then the run goes red. For a down-site alert that matters,
# because a GitHub incident can take the site and the issues API down together. The cost: if the issue
# really was not created, the next run files again and emails again. Unset = a failed issue call ends the
# run before the email (the old behaviour, and the other callers' "one email per finding").
#
# Email failure is recorded as mail_failed=true in $GITHUB_OUTPUT; the workflow's last step
# fails the run only on that (see send-alert-email.sh).

set -euo pipefail

LABEL="${1:?label}"; COLOR="${2:?color}"; LABEL_DESC="${3:?label description}"
TITLE="${4:?issue title}"; BODY_FILE="${5:?body file}"; SUBJECT="${6:?email subject}"

FP=$(awk '/^## /{exit} {print}' "$BODY_FILE" | grep -v 'could not fetch' | tr -d '0-9' \
     | shasum -a 256 | cut -c1-16)

OUT="$(mktemp)"
trap 'rm -f "$OUT"' EXIT
# 🚨 GITHUB REFUSES AN ISSUE BODY OVER 65,536 CHARACTERS (2026-10-28: the fidelity report hit it,
# createIssue failed, the run went red and GitHub mailed Ryan a "failed" email instead of our one
# finding email). Every body leads with its FINDINGS, so cut the tail and link the full run log.
# Bytes >= characters, so a byte cap is safe; iconv -c drops a character cut in half.
MAX=60000
RUN_URL="${GITHUB_SERVER_URL:-https://github.com}/${GITHUB_REPOSITORY:-}/actions/runs/${GITHUB_RUN_ID:-}"
{
  if [ "$(wc -c < "$BODY_FILE")" -gt "$MAX" ]; then
    head -c "$MAX" "$BODY_FILE" | iconv -f utf-8 -t utf-8 -c
    printf '\n\n... report cut here (GitHub caps an issue at 65,536 characters). Full report: %s\n' "$RUN_URL"
  else
    cat "$BODY_FILE"
  fi
  printf '\n\n<!-- fingerprint:%s -->\n' "$FP"
} > "$OUT"

gh label create "$LABEL" --color "$COLOR" --description "$LABEL_DESC" 2>/dev/null || true
EXISTING=$(gh issue list --state open --label "$LABEL" --author 'github-actions[bot]' \
           --json number --jq '.[0].number' || true)

# Runs one GitHub issue write. With EMAIL_EVEN_IF_ISSUE_FAILS set, a failure is remembered (the run goes red
# after the email); without it, set -e ends the script here, as before.
ISSUE_FAILED=""
issue_write() {
  if [ -n "${EMAIL_EVEN_IF_ISSUE_FAILS:-}" ]; then
    "$@" || { ISSUE_FAILED=1; echo "::warning::GitHub issue call failed ($2 $3); emailing anyway."; }
  else
    "$@"
  fi
}

REOPENED=""
HOURS="${REOPEN_WITHIN_HOURS:-}"
if [ -z "$EXISTING" ] && [ -n "$HOURS" ]; then
  # A mistyped value must never cost the alert: warn and file the old way.
  case "$HOURS" in *[!0-9]*) echo "::warning::REOPEN_WITHIN_HOURS='$HOURS' is not a whole number of hours; filing as usual."; HOURS="" ;; esac
fi
if [ -z "$EXISTING" ] && [ -n "$HOURS" ]; then
  # The most recently closed one, if it closed within the window. A failed lookup just files as before.
  RECENT=$(gh issue list --state closed --label "$LABEL" --author 'github-actions[bot]' \
           --json number,closedAt \
           --jq "[.[] | select(.closedAt != null) | select((.closedAt | fromdateiso8601) >= (now - $HOURS * 3600))] | sort_by(.closedAt) | last | .number // empty" \
           || true)
  if [ -n "$RECENT" ] && gh issue reopen "$RECENT"; then
    EXISTING="$RECENT"; REOPENED=1
  fi
fi

if [ -n "$EXISTING" ]; then
  PREV=$(gh issue view "$EXISTING" --json body --jq '.body' | grep -o 'fingerprint:[a-f0-9]*' \
         | head -1 | cut -d: -f2 || true)
  if [ "$PREV" = "$FP" ]; then
    if [ -n "$REOPENED" ]; then
      # Best effort: the reopen is the signal; a failed note or body refresh must not turn the run red.
      gh issue comment "$EXISTING" --body "Down as of $(date -u +%Y-%m-%dT%H:%MZ), the same finding. This issue closed less than $HOURS hours ago, so it is reopened without a second email. Run: $RUN_URL" \
        || echo "::warning::Reopened #$EXISTING but could not add the comment."
      # The body's details (which target, when) are this run's now; the fingerprint is unchanged.
      gh issue edit "$EXISTING" --body-file "$OUT" || echo "::warning::Reopened #$EXISTING but could not refresh its body."
      echo "Same finding as issue #$EXISTING, which closed less than $HOURS hours ago. Reopened it; no second email."
    else
      echo "Same finding as issue #$EXISTING already reports. Staying quiet."
    fi
    exit 0
  fi
  issue_write gh issue comment "$EXISTING" --body-file "$OUT"
  issue_write gh issue edit "$EXISTING" --body-file "$OUT"
else
  issue_write gh issue create --title "$TITLE" --label "$LABEL" --body-file "$OUT"
fi

MAIL_FAILED=""
./scripts/send-alert-email.sh "$SUBJECT" "$OUT" || { MAIL_FAILED=1; echo "mail_failed=true" >> "${GITHUB_OUTPUT:-/dev/null}"; }
if [ -n "$ISSUE_FAILED" ]; then
  if [ -n "$MAIL_FAILED" ]; then
    echo "::error::A GitHub issue call failed AND the email did not go out (see the warnings above)."
  else
    echo "::error::The email went out, but a GitHub issue call failed (see the warning above)."
  fi
  exit 1
fi
