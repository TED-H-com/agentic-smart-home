#!/bin/bash
# Fail if a file that Git tracks, or would add, looks like a credential.
# Public keys, placeholders and *.example files are allowed. Ignored local
# files are not scanned: they cannot be committed without --force, and a
# forced one becomes tracked and is caught here.
set -euo pipefail
# Byte-wise matching: the same answer in every locale, also inside binary files.
export LC_ALL=C
root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"

labels=(
  "private key material"
  "Google OAuth token"
  "Google API key"
  "GitHub token"
  "signed web token (a Home Assistant long-lived token looks like this)"
  "model provider API key"
  "Slack token"
  "AWS access key"
)
patterns=(
  '-----BEGIN [A-Z ]*PRIVATE KEY'
  '(ya29\.[A-Za-z0-9_-]{20,}|1//0[A-Za-z0-9_-]{30,})'
  'AIza[0-9A-Za-z_-]{35}'
  '(gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{40,})'
  'eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{20,}'
  'sk-(ant-|proj-|or-)?[A-Za-z0-9_-]{40,}'
  'xox[abposr]-[A-Za-z0-9-]{20,}'
  '(AKIA|ASIA)[0-9A-Z]{16}'
)
any=$(IFS='|'; echo "${patterns[*]}")

failed=0
scanned=0
while IFS= read -r -d '' f; do
  base="${f##*/}"
  case "$base" in
    *.pub | *.example) ;;
    id_rsa | id_rsa_* | id_dsa | id_ecdsa | id_ecdsa_* | id_ed25519 | id_ed25519_* | \
    *.pem | *.key | *.p12 | *.pfx | *.keystore | .env | .env.* | auth.json | \
    credentials.json | secrets.yaml | secrets.yml | *oauth-token*)
      echo "forbidden filename: $f" >&2
      failed=1
      ;;
  esac
  # Listed but gone from disk (deleted and not yet staged) or not a regular file.
  # The ./ keeps a file called - or --help a file name: grep would read
  # the rest of this list from standard input, or take it for an option.
  [ -f "./$f" ] || continue
  scanned=$((scanned + 1))
  # One pass per file; name the kind only when something matched. -a also
  # looks inside files that contain NUL bytes.
  if grep -a -q -E -e "$any" -- "./$f"; then
    for i in "${!patterns[@]}"; do
      if grep -a -q -E -e "${patterns[$i]}" -- "./$f"; then
        echo "${labels[$i]}: $f" >&2
      fi
    done
    failed=1
  else
    status=$?
    if [ "$status" -ne 1 ]; then
      echo "cannot scan: $f" >&2
      failed=1
    fi
  fi
done < <(git ls-files -z --cached --others --exclude-standard)

if [ "$scanned" -eq 0 ]; then
  echo "no files were scanned" >&2
  exit 1
fi
if [ "$failed" -ne 0 ]; then
  exit 1
fi
echo "no-secrets: ok ($scanned files)"
