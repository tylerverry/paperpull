# ottonova settlements

Downloads every **Service settlement** (Leistungsabrechnung) ottonova has
issued, newest first, so the HSA tracker (tyler/money#83) can line each
settlement up with the invoice it answers.

The portal keeps far more than settlements — policies, premium-adjustment
letters, employer certificates, endorsements. **None of that is in scope
here.** ottonova's own app types a settlement `STATEMENT` and everything
else `UNKNOWN`; this app downloads only the settlements, and the other
papers are handled elsewhere.

## What it needs

- An ottonova account with at least one settlement in it.
- Chrome or Edge — whichever you are already signed in with. PaperPull opens
  it with a profile of its own, so your normal browsing is untouched.

## How to run it

1. `./login.command` (Windows: `login.bat`) opens the ottonova sign-in window.
   Sign in yourself, including the code ottonova sends. **Leave the window
   open.**
2. `./paperpull ottonova diagnose` — looks, downloads nothing, prints whether
   the portal answers and how many settlements it lists.
3. `./paperpull ottonova pilot` — the five newest.
4. `./paperpull ottonova all` — everything in scope (from 2023-08 unless
   `default_start_date` in `config.json` says otherwise).

`resume` continues an interrupted run, `verify` re-checks every saved PDF,
`dry-run` plans the filenames without saving anything.

## Where the files go

This app's folder, in `Leistungsabrechnungen/`, named
`YYYY-MM-DD <summary>.pdf` — the settlement's own date, so a settlement is
identifiable without opening it. A CSV index records what each one was
listed as.

## How it works (and why it is safe)

The portal is an Angular app on `www.ottonova.de/web-app/`; signing in happens
in `/auth-app/` and leaves a session cookie on `.ottonova.de`. PaperPull
attaches to the browser over CDP and reads the documents through **the same
API calls the page itself makes**, from inside the page, with the cookie the
person's own sign-in left there. No password, no code, no token ever reaches
this app.

There is one side effect to be plain about: it is not known whether
`aggregate-pdf` marks the document as read. The portal marks documents read
through a separate `PUT …/read`, which this app never calls, and nothing is
ever marked paid.

READ-ONLY. Nothing on ottonova's pages is pressed — not the claim form, the
chat, the tariff, the bank details, the address, the cancellation, the
premium, or any document's read or paid state.

## What is still unproven

The addresses, the field names and the settlement type were mapped
2026-12-13 from ottonova's own web app, not from a signed-in session in this
app's profile. The first `diagnose` and `pilot` after a sign-in are what
prove the list and the download; see the STATUS block in
`ottonova_site.py` for exactly what that covers.
