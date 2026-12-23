#!/usr/bin/env bash
# The test and lint steps of this app's CI, in one command: run it before
# every push. The test job of .github/workflows/tests.yml calls it, so
# both run the same.
#
# Usage: scripts/check.sh [PYTEST-ARGUMENT...]
#
# Installs missing apt packages and fetches phosh-toolkit at the commit
# the Flatpak manifest pins into .phosh-toolkit/ (ignored by Git), so the
# tests run against the code the app ships, not the toolkit's main; the
# same for QuestArc's engine in .questarc/ (docs/journeys.md).
# Copied from phosh-toolkit's examples/check.sh; what differs per app is
# "packages" and the lines from "Checks" on.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

packages=(
  python3-pytest python3-gi python3-gi-cairo python3-cffi python3-pip
  gir1.2-gtk-4.0 gir1.2-adw-1 gir1.2-rsvg-2.0 gir1.2-soup-3.0
  glib-networking gjs curl
  xvfb xauth dbus appstream desktop-file-utils
)

toolkit=.phosh-toolkit
questarc=.questarc
manifest=$(echo de.nexumia.*.yml)
pin() { sed -n "/- name: phosh-toolkit/,/commit:/s/^ *$1: *//p" "$manifest"; }
url=$(pin url)
commit=$(pin commit)
if [[ ! $commit =~ ^[0-9a-f]{40}$ ]]; then
  echo "check: no phosh-toolkit commit in $manifest" >&2
  exit 1
fi
# A Git hook in a linked worktree inherits GIT_DIR, which wins over "git -C".
# shellcheck disable=SC2046  # a list of names
unset $(git rev-parse --local-env-vars)
# One run at a time prepares the checkout, under a lock on its folder.
mkdir -p "$toolkit"
exec 9<"$toolkit"
flock 9
# A repository of its own first: without a complete one, "git -C" would
# act on the app's.
git rev-parse --resolve-git-dir "$toolkit/.git" >/dev/null 2>&1 ||
  git init -q "$toolkit"
git -C "$toolkit" cat-file -e "$commit^{commit}" 2>/dev/null ||
  git -C "$toolkit" fetch -q --depth 1 "$url" "$commit"
# Only when needed: another run may be testing with these files.
if [[ $(git -C "$toolkit" rev-parse -q --verify HEAD) != "$commit" ||
      -n $(git -C "$toolkit" status --porcelain) ]]; then
  git -C "$toolkit" checkout -q --force --detach "$commit"
fi
exec 9<&-

"$toolkit/scripts/apt-install.sh" "${packages[@]}"
# PyGObject and pytest come from apt and belong to the distribution's
# Python; the cloud hosts point python3 at another one.
python=/usr/bin/$(sed -n 's/^default-version = //p' /usr/share/python3/debian_defaults)

# Argon2id for encrypted sync files (#29), pinned; not in Ubuntu.
"$python" -m pip install -q --user --break-system-packages --no-deps \
  --root-user-action=ignore -r tests/requirements.txt

# QuestArc's engine and journeys at the release the manifest pins; unpacked
# again only when the pin moved.
engine_pin() { sed -n "/- name: questarc-engine/,/sha256:/s/^ *$1: *//p" "$manifest"; }
engine_url=$(engine_pin url)
engine_sha=$(engine_pin sha256)
if [[ ! $engine_sha =~ ^[0-9a-f]{64}$ ]]; then
  echo "check: no questarc-engine checksum in $manifest" >&2
  exit 1
fi
if [[ $(cat "$questarc/.sha256" 2>/dev/null) != "$engine_sha" ]]; then
  curl -sSfL --retry 3 -o questarc.tar.gz "$engine_url"
  echo "$engine_sha  questarc.tar.gz" | sha256sum -c -
  rm -rf "$questarc"
  mkdir "$questarc"
  tar -xzf questarc.tar.gz -C "$questarc" --strip-components=1
  rm questarc.tar.gz
  echo "$engine_sha" >"$questarc/.sha256"
fi

# Checks
"$toolkit/scripts/precheck.sh"
# With PENSUM_REQUIRE_ENGINE a test that needs the engine fails without it
# instead of being skipped.
PYTHONPATH=$toolkit/lib PHOSH_TOOLKIT_TEST_KEYRING=memory \
  PENSUM_QUESTARC_DIR=$PWD/$questarc PENSUM_REQUIRE_ENGINE=1 \
  "$toolkit/scripts/test-session.sh" "$python" -m pytest -v "$@"
echo "check: passed."
