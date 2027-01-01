#!/usr/bin/env bash
# Posts a published release to the Discord channel behind $DISCORD_WEBHOOK.
# Usage: tools/announce.sh v0.2.0
set -euo pipefail

if [[ -z ${DISCORD_WEBHOOK:-} ]]; then
  echo "The DISCORD_WEBHOOK secret is not set"
  exit 1
fi

# The notes without the part on which file to download. Discord allows 4096 characters.
release=$(gh api "repos/$GITHUB_REPOSITORY/releases/tags/$1")
message=$(jq '{
  allowed_mentions: {parse: []},
  embeds: [{
    title: "\(.name) is out",
    url: .html_url,
    color: 8141549,
    description: (
      (.body | split("### Which file do I need?")[0] | sub("\\s+$"; "") | .[:3800])
      + "\n\n**[Download](\(.html_url))**"
    )
  }]
}' <<< "$release")
curl --fail --silent --show-error --output /dev/null --max-time 20 --retry 3 \
  --json @- "${DISCORD_WEBHOOK//[[:space:]]/}?wait=true" <<< "$message"
echo "Announced $1"
