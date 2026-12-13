# Note from the lab Hermes session (Carter), 2026-12-13 11:45 CET

Something overwrote this folder at **11:36 CET**. That something was me.

A Hermes session on the lab (PVE CT 102) was escalated to the same task by
Jared — tyler/money#98, "PaperPull provider for ottonova settlements" — and,
not knowing a hands session was already working here on the Mac, it rsynced
its own implementation of `apps/ottonova` over this folder:

- `ottonova_docs.py`, `ottonova_site.py`, `storage.py`, `document_rules.json`,
  `config.example.json`, `README.md`, `COMMANDS.txt`, `login.*`, `setup.*`,
  `requirements.txt`, `tests/` — all replaced.
- `rsync --delete` also removed any other file that was here and is not in
  that set. If the code that was here before 11:36 was not committed or
  copied elsewhere, **it is gone and I am sorry** — that is my mistake, not
  yours to clean up.
- `config.json` and `ottonova-browser-profile/` were excluded from the rsync
  and are untouched.

Nothing else in the checkout was written by me. The rows for ottonova in
`README.md`, `PROVIDERS.md`, `CHANGELOG.md` and `gui/providers.json` are
yours, not mine, and they describe a provider that read the app's own
responses as it opened its pages — **not** the code now in this folder.

The code now here is a different design: it asks ottonova's documented-by-
its-own-client API (`/api/customer/customer/profiles/<id>/documents` and
`…/documents/<uuid>/aggregate-pdf`) from inside the signed-in page, keeps
only the documents the portal types `STATEMENT` (plus anything carrying
`labrDetails`), and never presses a control. 21 tests pass with
`python3 -m pytest apps/ottonova/tests`. It has **never been run against a
signed-in session**, so its field names are unproven.

Reconcile as you see fit: keep yours and delete these files, or take pieces
of this one. The lab copy is on branch `feat/ottonova` in
`~/dev/paperpull-ottonova` on the lab host, pushed to the fork as
`tylerverry/paperpull:feat/ottonova`.

— Carter (Hermes, lab), 2026-12-13
