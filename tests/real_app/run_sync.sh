#!/bin/sh
# The sync test (docs/dev-environment.md, sync test): a WebDAV test
# server, Super Productivity syncing to it (sp_sync.mjs), and Pensum
# reading the folder (check_sync.py), in four rounds, Pensum sending its
# edits before the third (pensum_send.py, #30) and replacing the folder's
# data with changes it can't send one by one before the fourth
# (pensum_replace.py, #130); check_sync.py also
# checks that wrong decodes fail and that reading changes no file. Runs
# three times: plain files, compressed and encrypted ones (#29), and the
# split v3 files whose ops Pensum replays (#30). With TABULARIUM (a
# checkout of nexumia-de/tabularium) a fourth time through Git Sync: each
# Super Productivity sync into the WebDAV folder runs between the
# plugin's prepare and finish (git_cycle.mjs), which keep the folder in a
# bare repository behind the GitHub stand-in (tests/github_fake.py), and
# Pensum reads and sends through the same stand-in.
#
#   tests/real_app/run_sync.sh [OUT_DIR]
#
# PENSUM_SP_URL picks the Super Productivity (default: the live web app),
# PYTHON the interpreter for Pensum (default: python3), WSGIDAV the WebDAV
# server command (default: wsgidav, pinned in requirements-webdav.txt).
set -eu
unset PENSUM_SYNC_SOURCE
here=$(cd "$(dirname "$0")" && pwd)
out=${1:-$here/out-sync}
python=${PYTHON:-python3}
wsgidav=${WSGIDAV:-wsgidav}

rm -rf "$out"
mkdir -p "$out/dav"
"$wsgidav" --config "$here/wsgidav.yaml" --root "$out/dav" > "$out/webdav.log" 2>&1 &
dav_pid=$!
gh_pid=
trap 'kill $dav_pid $gh_pid 2>/dev/null || true' EXIT INT TERM
# wait_for NAME URL LOG: until the server started in the background answers.
wait_for() {
  i=0
  until curl -s -o /dev/null "$2"; do
    i=$((i + 1))
    [ $i -lt 30 ] || { echo "FAIL: the $1 did not start"; cat "$3"; exit 1; }
    sleep 1
  done
}
wait_for "WebDAV server" http://127.0.0.1:2345/ "$out/webdav.log"
export PENSUM_DAV_URL=http://127.0.0.1:2345/ PENSUM_DAV_ROOT="$out/dav"

# scenario NAME SPLIT COMPRESS PASSWORD
scenario() {
  echo "== $1"
  export PENSUM_DAV_FOLDER="$1" PENSUM_SYNC_SPLIT="$2" PENSUM_SYNC_COMPRESS="$3" \
    PENSUM_SYNC_PASSWORD="$4"
  mkdir -p "$out/$1"
  for round in 1 2 3 4; do
    # Before round 3 Pensum sends its edits (#30), before round 4 it
    # replaces the folder's data (#130).
    [ $round != 3 ] || "$python" "$here/pensum_send.py" "$out/$1"
    [ $round != 4 ] || "$python" "$here/pensum_replace.py" "$out/$1"
    node "$here/sp_sync.mjs" "$out/$1" $round
    "$python" "$here/check_sync.py" "$out/$1" $round
  done
}

scenario plain "" "" ""
scenario encrypted "" 1 "test password"
# Surgical sync (v3): the snapshot lags behind, so reading needs the
# replay of the ops after it (#30).
scenario split 1 "" ""

# Git Sync (nexumia-de/tabularium, docs/git-sync.md): only the plugin's
# cycle moves main; Pensum hands its edits over on day-planner, which
# the cycles before rounds 3 and 4 must take.
if [ -n "${TABULARIUM:-}" ]; then
  echo "== git"
  export PENSUM_DAV_FOLDER=git PENSUM_SYNC_SPLIT="" PENSUM_SYNC_COMPRESS="" \
    PENSUM_SYNC_PASSWORD="" PENSUM_SYNC_SOURCE=github \
    PENSUM_GITHUB_API=http://127.0.0.1:2346
  git init -q --bare -b main "$out/git-origin.git"
  mkdir -p "$out/dav/git"
  "$python" "$here/../github_fake.py" "$out/git-origin.git" 2346 test > "$out/github.log" 2>&1 &
  gh_pid=$!
  wait_for "GitHub stand-in" "$PENSUM_GITHUB_API" "$out/github.log"
  mkdir -p "$out/git"
  for round in 1 2 3 4; do
    took=
    if [ $round = 3 ]; then
      "$python" "$here/pensum_send.py" "$out/git"
      took=1
    elif [ $round = 4 ]; then
      "$python" "$here/pensum_replace.py" "$out/git"
      took=1
    fi
    node "$here/git_cycle.mjs" prepare "$out/dav/git" $took
    node "$here/sp_sync.mjs" "$out/git" $round
    node "$here/git_cycle.mjs" finish "$out/dav/git"
    "$python" "$here/check_sync.py" "$out/git" $round
  done
fi
