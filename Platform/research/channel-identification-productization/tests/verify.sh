#!/usr/bin/env bash
# Run from Platform with an empty, isolated candidate. Never targets the primary.
set -eu -o pipefail
r=research/channel-identification-productization
: "${G6_HOME:?isolated candidate directory required}" "${SHOTS:?fresh evidence folder required}" "${G6_CHROME:?Chromium path required}"
test -f "$G6_HOME/.channel-rc"
test ! -e "$SHOTS/pages.ndjson"
test ! -e "$G6_HOME/scene"
mkdir -p "$SHOTS"
curl --fail --silent http://127.0.0.1:18673/system/info > "$SHOTS/system.json"
"${PY:-python3}" -c 'import json,sys; assert json.load(open(sys.argv[1]))["release_id"]=="channel-rc-isolated"' "$SHOTS/system.json"
node "$r/tests/resources.cjs"
"${PY:-python3}" "$r/tests/ui_setup.py"
node "$r/tests/assembly.cjs"
for task in matrix duplex negative history audit_rc; do
  "${PY:-python3}" "$r/tests/$task.py"
done
