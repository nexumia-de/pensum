---
type: Reference
title: Git Sync (sync folder in a GitHub repository)
description: Day Planner's side of Git Sync - the Super Productivity plugin in nexumia-de/tabularium keeps the desktop's sync folder in a GitHub repository; Day Planner reads it through the REST API and hands its sends over on the branch day-planner; pending, delivered and stale sends; setup, token, tests.
tags: [sync, git, github, super-productivity, tabularium]
sources:
  - id: protocol
    title: tabularium, docs/protocol.md
    url: https://github.com/nexumia-de/tabularium/blob/main/docs/protocol.md
  - id: prefill
    title: GitHub Docs (new repository query parameters) and Changelog 2025-08-26 (fine-grained token template URLs)
    url: https://github.blog/changelog/2025-08-26-template-urls-for-fine-grained-pats-and-updated-permissions-ui/
  - id: api
    title: GitHub REST API, Git database (refs, commits, trees, blobs) and compare
    url: https://docs.github.com/en/rest/git
generated: { by: claude-code/2.1.330, at: 2026-11-22 }
---

The owner asked for Git as the path between Super Productivity on the
desktop and Day Planner on the phone (2026-11-22,
[decision](decisions/git-sync.md)). The desktop side is the plugin Git
Sync in [nexumia-de/tabularium](https://github.com/nexumia-de/tabularium);
the shared protocol is in its `docs/protocol.md`[^protocol].

# How it fits

- Super Productivity syncs ("Local file", manual sync only) into a
  folder; the plugin runs prepare (bring the repository's and Day
  Planner's changes into the folder), Super Productivity's sync, finish
  (commit what it wrote), all through GitHub's REST API, no `git`
  command (since Git Sync 0.3.0: Super Productivity from Flathub cannot
  run one). Only the plugin moves `main`.
- Day Planner: Sync Folder → Kind **GitHub Repository**, the
  repository `owner/name` and a fine-grained token for that one
  repository with Contents: read and write (in the keyring under
  `github:<owner/name>`). `pensum/sync/github.py`, the form
  in `pensum/ui/sync_source.py`.
- The sync files are at the repository's top level, the only place the
  plugin looks[^protocol]. Up to 0.8.1 the page offered a folder in the
  repository, which could never work with the plugin (#150); an old
  `sync_github_folder` setting is ignored. A folder would be a change of
  the protocol in tabularium first. The source key stays
  `github:<owner/name>|` with the then empty folder's `|`: `sync-base.json`
  (what is not sent yet) and the encryption password in the keyring are
  found by it.
- Reading and Send Changes work as for WebDAV
  ([sync files](super-productivity-sync.md)); the files are the same,
  compression and encryption included.

# Guided setup

At the owner's request (2026-11-22, like domus and Git Sync's own page,
tabularium `docs/setup.md`), the GitHub rows of the sync page
(`pensum/ui/sync_github_setup.py`):

- **Create Repository** opens `github.com/new?name=sp-sync&visibility=private&description=…`;
  **Create Token** opens the fine-grained token form with name "Day
  Planner", one year (`expires_in=366`) and `contents=write`. Both are
  GitHub's documented query parameters[^prefill]; the repository
  selection has none, so the row says to choose "Only select
  repositories" and the sync repository.
- The search button on the repository row asks
  `GET /user/repos?per_page=100&affiliation=owner,collaborator&sort=pushed`
  with the token typed (`github.list_repositories`; up to three pages, a
  next page only on the API host) and fills in the one repository the
  token may write to, or offers a list, `…/sp-sync` first. A public
  repository is marked and warned about.
- Day Planner gets its own token; the desktop's stays on the desktop.

# Branches as Day Planner sees them

`GitHub.state()` reads `main`, `day-planner` and, when they differ,
`compare/main...day-planner`[^api] once per object and pins the commit,
so all files of one read come from one commit:

| `day-planner` | Meaning | Reads and sends from |
|---|---|---|
| missing, equal, behind | delivered | `main` |
| ahead | last send waits for the desktop | `day-planner` |
| diverged | stale: the desktop synced on top of an older `main` first | `main` |

A send is one commit (blob, tree on the read commit's tree, commit with
author "Day Planner") and a ref update: create `day-planner`, or
fast-forward it (`force: false`, so a branch that moved answers 422 →
"changed while sending"). Only after a stale send the branch is moved
with force, after checking it is still where it was read.

# Stale sends

The plugin keeps Super Productivity's upload and leaves the hand-over
alone. Day Planner then:

- shows on Read Folder: "Your last sent changes did not reach Super
  Productivity. Send Changes sends them again." (also in the status line,
  and Import warns that they are lost);
- on Send Changes takes the data at the merge base as its base
  (`sync_send._stale_base`), so the undelivered edits and the new ones go
  out together on top of `main`, with the usual checks (an edit of a task
  Super Productivity's ops since the base touch is dropped, with Undo);
- once it took `main`'s data (an import, or a send whose edits all
  conflicted; its base has `main`'s vector clock) treats the old send as
  superseded: no warning, and the next send starts from `main` (#158).

# Tests

- `tests/test_sync_github.py` against `tests/github_fake.py` (the API
  endpoints above on a real bare repository, git plumbing): read, send,
  chained sends, delivery, a send after delivery, a stale send sent
  again, concurrent writes, wrong token, sync files in a folder (not
  found), an empty repository, the sync page, the settings of an older
  version with and without a folder, the repository list (pages, a next
  page on another host not followed), the setup links, and finding and
  choosing the repository on the page.
- `tests/real_app/run_sync.sh`, scenario git (with `TABULARIUM` set to a
  tabularium checkout; CI pins one): each Super Productivity sync into
  the WebDAV folder runs between the plugin's prepare and finish
  (`git_cycle.mjs`: tabularium's engine in its stand-in for Super
  Productivity's plugin host, `scripts/host.mjs`), which keep the folder
  in the bare repository behind the stand-in; Pensum reads and sends
  through the same stand-in; round 3
  checks the hand-over was taken and Super Productivity shows Pensum's
  edits. Green against the live web app on 2026-11-22.
- Not tested against github.com itself: the cloud session has no GitHub
  API access for scripts; the endpoints and answers used are the
  documented ones.

[^protocol]: https://github.com/nexumia-de/tabularium/blob/main/docs/protocol.md
[^prefill]: https://docs.github.com/en/repositories/creating-and-managing-repositories/creating-a-new-repository and https://github.blog/changelog/2025-08-26-template-urls-for-fine-grained-pats-and-updated-permissions-ui/
[^api]: https://docs.github.com/en/rest/git and https://docs.github.com/en/rest/commits/commits#compare-two-commits
