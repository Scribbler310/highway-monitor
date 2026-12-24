#!/usr/bin/env bash
# Creates .env with a random database password. Never overwrites an existing one.
set -euo pipefail
cd "$(dirname "$0")/.."
[ -f .env ] && { echo ".env already exists"; exit 0; }
pw=$(python -c "import secrets; print(secrets.token_urlsafe(24))")
printf 'DB_PASSWORD=%s\nDATABASE_URL=postgresql://highway:%s@127.0.0.1:5440/highway\n' "$pw" "$pw" > .env
echo "created .env"
