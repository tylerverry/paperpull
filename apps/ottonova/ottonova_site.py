"""ottonova's site: the URLs, the API calls and the guard for them.

When ottonova changes, repair this file only.

STATUS, mapped 2026-12-13 against the live web app, not yet run against a
signed-in session in this app's own browser profile. What is measured comes
from ottonova's own client, so the addresses and the field names are its
own, not guesses:

  ottonova's customer portal is an Angular app under /web-app/ on
  www.ottonova.de. Signing in happens in a separate app, /auth-app/, and
  leaves two cookies on .ottonova.de, ngc-access_token and
  ngc-refresh_token. The address bar keeps saying /web-app/... either way,
  so a page's address never says whether it is signed in; the API does (401).

  THE API, all GET, nothing clicked, nothing navigated:
    * profiles   /api/customer/customer/profiles
                 -> [ {profile_id, is_primary_profile, ...}, ... ]
    * documents  /api/customer/customer/profiles/<profile_id>/documents
                 -> [ {uuid, name, type, category, created, read,
                       marked_as_paid, labrDetails{invoice_amount,
                       disbursement_amount, ...}}, ... ]
    * a PDF      /api/customer/customer/profiles/<profile_id>/documents/
                   <uuid>/aggregate-pdf   -> application/pdf

  A settlement is the document the portal calls a Service settlement, in
  German a Leistungsabrechnung: the app types those "STATEMENT" and every
  other paper it files "UNKNOWN". labrDetails hangs off the settlements
  only, so the type is what this app reads and the name is a fallback.

  AUTH is the cookie alone. Every call runs INSIDE the page with
  page.evaluate(fetch(url, {credentials: 'include'})), on the app's own
  origin, so no token enters this process, is logged or touches disk.

  IDENTITY is the settlement's own date plus its uuid. The uuid is the
  API's handle and appears nowhere on the document, so it is a hint for
  the next lookup only, never a fact checked against the PDF.

SAFETY (a private health insurer's member portal, where a press can submit
a bill, open a claim, change a tariff, the bank details or the address,
cancel a contract, order a card, or start a chat):
  Strictly READ-ONLY. Nothing here clicks, types, selects, submits a form
  or confirms a dialog, and no control on the portal is pressed at all: the
  document list and the PDFs come from the API calls the page itself makes.
  Fetching a settlement is not known to mark anything as read or paid --
  neither call is one the portal makes on a document's behalf -- and this
  app never marks a document read or paid, never opens a claim and never
  sends a message.
  Every host but www.ottonova.de is refused. app.ottonova.de only 307s to
  it, and /auth-app/ belongs to the person signing in, not to this app.
"""
from __future__ import annotations

import logging
import re
from typing import List, Optional
from urllib.parse import quote, urlsplit

from paperpull_core import intake
from paperpull_core.controls import SETTINGS_CONTROL_RE, AUTH_CONTROL_RE
from paperpull_core.identity import Identity
from paperpull_core.redact import redact, set_private_words  # noqa: F401
from paperpull_core.urls import is_safe_url as _host_allows
from paperpull_core.dates import checked as _checked_date

log = logging.getLogger("ottonova_docs.site")

# Every host this app will read from. www.ottonova.de serves both the app
# and the API; app.ottonova.de is nothing but a redirect to it.
ALLOWED_HOSTS = ("www.ottonova.de",)

BASE = "https://www.ottonova.de"
API = f"{BASE}/api"
# What the document index writes down as a record's source: the documents
# area, whose own call the list comes from.
API_BASE = API
URLS = {
    "home": f"{BASE}/web-app/",
    # login.command opens this. Signing in is the person's own business.
    "login": f"{BASE}/web-app/",
    # The documents area. Any signed-in /web-app/ page can call the API, so
    # this is only navigated to when the tab is somewhere else entirely.
    "documents": f"{BASE}/web-app/document",
}

LOGIN_URL_MARKERS = ["/auth-app", "/login", "/anmelden", "/signin", "/sign-in"]

# The document kind the portal gives a settlement, and the kind everything
# else has. Nothing else in this app reads these two words.
SETTLEMENT_TYPE = "STATEMENT"


class SessionExpired(RuntimeError):
    """ottonova answered 401 instead of the thing asked for."""


def is_safe_url(url: str) -> bool:
    """True only for an https URL on this provider's own host."""
    return _host_allows(url, ALLOWED_HOSTS)


# ---------------------------------------------------------------------------
# HARD SAFETY GUARD. Tuned for a German private health insurer. Never submit
# a bill, open or answer a claim, change a tariff or the bank details, add
# or remove a person, cancel or revoke a contract, order a card, start a
# chat or a call, change a setting, and never mark a document read or paid.
# ---------------------------------------------------------------------------
FORBIDDEN_CONTROL_RE = re.compile(
    # Submitting, sending and asking, German.
    r"einreich|(ue|ü)bermittel|\bhochladen\b|\beingereicht|\bsenden\b|\bschick|"
    r"\bbeantrag|\bantrag\b|\banfrag|\bnachricht\s+(schreiben|senden)|\bchat\b|"
    r"\br(ue|ü)ckruf|\bkontakt\b|\bbewert|\bfeedback\b|"
    # Claims and bills.
    r"\bleistung\s+(beantragen|melden)|\bschaden|\brechnung\s+(einreichen|melden)|"
    r"\berstatt(?!ung)|\bclaim\b|\breimburse|"
    # Contract, tariff and person.
    r"(k(ue|ü)ndig|\bwiderruf|\bstornier|\bstorno\b|\bruhend|\bpausier|"
    r"\bbeend|aufl(oe|ö)s|\bwechsel|\bumstell|\bwahltarif|"
    r"tarif\s+(wechseln|(ae|ä)ndern)|beitrag\s+(senken|(ae|ä)ndern)|"
    r"versicherung\s+(k(ue|ü)ndigen|(ae|ä)ndern)|"
    r"\bhinzuf(ue|ü)g|\bentfern|\bperson\b.*\b(anlegen|l(oe|ö)schen))|"
    # Money, and how it moves.
    r"\bzahl(en|e)\b|\bbezahl|\bauszahl|\bbankverbindung|\bbankdaten|\biban\b|"
    r"\bsepa\b|lastschrift|\bmandat|(ue|ü)berweis|\bkreditkarte\b|\bpay\b|payment|"
    r"\bpay\s+now|\bbank\s+account|\bdirect\s+debit|\btransfer\b|"
    # A document's own state, which belongs to the portal.
    r"als\s+(un)?gelesen|(un)?gelesen\s+(markier|kennzeichn)|\bgelesen\b|"
    r"\bmark\b.{0,40}?\b(un)?read\b|\bpaid\b|\bas\s+(un)?paid\b|"
    r"\bbezhahlt\b|gezahlt|\bpaid\b|\bmark\s+as\s+paid|"
    r"\bausblend|\bverberg|\bverschieb|\barchivier|\bl(oe|ö)schen|\bdelet|"
    # The person's own data and the app's settings.
    r"\b(ae|ä)nder|\bbearbeit|\bedit(s|ed|ing)?\b|\bchang(e|es|ed|ing)\b|"
    r"\bupdat(e|es|ed|ing)\b|\beinricht|\bprofil\b|\bpasswort|\bkennwort|"
    r"\badresse\b|\be-?mail\b|\btelefon|\bhandy|\bpersonenbezogen|\bdaten\b|"
    r"\beinstellung|\bbenachrichtigung|\bpapier|\bdruck|\bprint|"
    r"\bteilen\b|\bshare\b|\bexport|\bdownload\s+all|"
    # Signing in, out and everything around it.
    r"log\s*out|logout|sign\s*out|abmeld|\bregister|\bsign\s*up|account\s+erstellen|"
    r"\bbest(ae|ä)tig|\bconfirm|\bzustimm|\bakzeptier|\baccept|\babsenden|\bsubmit",
    re.I)

# What a document control may look like, where one is ever read. A control
# must match this AND not match the blocklist. This app presses nothing; the
# guard is here because Record marks what a person pressed against it.
SAFE_DOC_CONTROL_RE = re.compile(
    r"(herunterladen|download|\bpdf\b|^\s*anzeigen\s*$|^\s*(oe|ö)ffnen\s*$|"
    r"^\s*view\s*$|^\s*open\s*$|dokument|document|unterlagen|dokumente|"
    r"leistungsabrechnung|abrechnung|service\s+settlement|settlement|"
    r"bescheinigung|nachweis|police\b|polic(y|ies)\b|versicherungsschein|"
    r"rechnung|invoice|mitteilung|schreiben|letter|brief\b|statement|"
    r"mehr\s+(anzeigen|laden)|show\s+more|load\s+more)", re.I)


def is_safe_control(name: str) -> bool:
    name = (name or "").replace("_", " ").strip()
    if not name:
        return False
    if (FORBIDDEN_CONTROL_RE.search(name) or SETTINGS_CONTROL_RE.search(name)
            or AUTH_CONTROL_RE.search(name)):
        return False
    return bool(SAFE_DOC_CONTROL_RE.search(name))


# Followed by Diagnose without a person choosing each one.
SURVEY_LINK_RE = re.compile(
    r"^(documents?|dokumente?|unterlagen|leistungsabrechnungen?|"
    r"abrechnungen?|service\s+settlements?|statements?|timeline|"
    r"meine\s+dokumente|my\s+documents)$", re.I)

# Phrases of a prompt, never a bare product name.
SECURITY_CHALLENGE_MARKERS = [
    # German
    "code eingeben", "geben sie den code ein", "bestätigungscode", "sicherheitscode",
    "einmalcode", "zu viele versuche", "sitzung ist abgelaufen", "sitzung abgelaufen",
    "sie wurden abgemeldet", "aus sicherheitsgründen abgemeldet",
    "bitte bestätigen sie, dass sie kein roboter sind",
    # English
    "one-time code", "one time code", "enter the code", "verification code",
    "we sent a code", "are you a robot", "captcha", "access denied",
    "your session has expired", "session timed out",
]

RATE_LIMIT_MARKERS = ["zu viele anfragen", "später erneut", "too many requests",
                      "rate limit", "try again later", "temporarily unavailable",
                      "unusual traffic", "http error 429"]


def _address(page) -> str:
    try:
        return (page.url or "").lower()
    except Exception:
        return ""


def looks_signed_out(page) -> bool:
    """True on the sign-in app, on any sign-in address, or where a password
    field is drawn. The app's own pages keep their address either way, so
    only the API can say a session is alive; this only ever answers "no"."""
    url = _address(page)
    if not url or any(m in url for m in LOGIN_URL_MARKERS):
        return True
    try:
        if page.locator("input[type='password']").count() > 0:
            return True
    except Exception:
        return True
    return False


def detect_security_challenge(page) -> Optional[str]:
    """Names the code, CAPTCHA or throttling prompt on screen, or None.
    Visible text only, and never a reason to think a session is signed in."""
    try:
        title = (page.title() or "").lower()
    except Exception:
        title = ""
    try:
        body = page.locator("body").inner_text(timeout=5000).lower()
    except Exception:
        body = ""
    hay = title + "\n" + body[:2000]
    for m in SECURITY_CHALLENGE_MARKERS:
        if m in hay:
            return f"Security challenge detected: '{m}'"
    for m in RATE_LIMIT_MARKERS:
        if m in hay:
            return f"Possible rate limiting detected: '{m}'"
    return None


def on_documents_page(page) -> bool:
    """Any signed-in /web-app/ page: the API answers from all of them."""
    try:
        url = page.url or ""
        return (is_safe_url(url) and urlsplit(url).hostname == "www.ottonova.de"
                and urlsplit(url).path.startswith("/web-app")
                and not looks_signed_out(page))
    except Exception:
        return False


def goto_documents(page) -> bool:
    if on_documents_page(page):
        return True
    if is_safe_url(URLS["documents"]):
        try:
            page.goto(URLS["documents"], wait_until="domcontentloaded", timeout=30000)
        except Exception as e:
            log.info("documents URL failed (%s)", type(e).__name__)
    return on_documents_page(page)


def ensure_statements(page) -> bool:
    return goto_documents(page)


# -- the portal's own API ------------------------------------------------------

DOCUMENT_TYPES = {"application/pdf": "PDF"}

# Runs inside the page. One GET on the app's own origin, with the session
# cookie the person's sign-in left there, and nothing else on the request.
_FETCH_JS = """async ({url, want}) => {
  const target = new URL(url, location.href);
  if (target.protocol !== 'https:' || target.hostname !== 'www.ottonova.de') {
    throw new Error('Refusing an off-host request');
  }
  const r = await fetch(target.toString(),
    {credentials: 'include', headers: {'Accept': 'application/json, application/pdf'},
     redirect: 'error'});
  if (want === 'pdf') {
    if (!r.ok) { return {status: r.status}; }
    const buf = await ppRead(r);
    const bytes = new Uint8Array(buf);
    let bin = '';
    const chunk = 0x8000;
    for (let i = 0; i < bytes.length; i += chunk) {
      bin += String.fromCharCode.apply(null, bytes.subarray(i, i + chunk));
    }
    return {status: r.status, mimetype: r.headers.get('content-type'), b64: btoa(bin)};
  }
  const raw = await ppRead(r);
  let j = null;
  try { j = JSON.parse(new TextDecoder().decode(raw)); } catch (e) {}
  return {status: r.status, body: j};
}"""


def _api(page, url: str, want: str = "json") -> dict:
    if not is_safe_url(url):
        raise ValueError("refusing an off-host request")
    res = intake.evaluate(page, _FETCH_JS, {"url": url, "want": want})
    if res.get("status") in (401, 403):
        raise SessionExpired("ottonova answered %s" % res["status"])
    return res


def profiles(page) -> List[dict]:
    """Every profile the sign-in can see. ottonova keeps one per insured
    person; the app marks the first one primary."""
    res = _api(page, f"{API}/customer/customer/profiles")
    body = res.get("body")
    if isinstance(body, dict):
        for key in ("profiles", "items", "data"):
            if isinstance(body.get(key), list):
                body = body[key]
                break
    return [p for p in (body or []) if isinstance(p, dict)]


def primary_profile_id(page) -> str:
    """The id the document calls need: the primary profile, else the first."""
    found = profiles(page)
    if not found:
        raise SessionExpired("no profile came back, so the session is not signed in")
    for p in found:
        if p.get("is_primary_profile"):
            return str(p.get("profile_id") or p.get("id") or "")
    p = found[0]
    return str(p.get("profile_id") or p.get("id") or "")


# -- dates and names -----------------------------------------------------------

_ISO_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})")
_DE_RE = re.compile(r"^(\d{1,2})\.(\d{1,2})\.(\d{4})$")


def parse_date(text) -> str:
    """A settlement's date as YYYY-MM-DD, from what the API sends or the
    German form on the document. Anything else -> '' (a reference number is
    shaped like a date often enough to be refused rather than read)."""
    value = str(text or "").strip()
    m = _ISO_RE.match(value)
    if m:
        return _checked_date("%s-%s-%s" % m.groups(), "")
    m = _DE_RE.match(value)
    if m:
        day, month, year = m.groups()
        return _checked_date("%s-%02d-%02d" % (year, int(month), int(day)), "")
    return ""


# The keys a settlement's date and name have been seen under, in the order
# this app trusts them. The app itself reads `created` and `name`; the
# alternatives are there so a rename upstream is a one-line repair rather
# than a rewrite, and so a run says which key it used.
_DATE_KEYS = ("created", "document_date", "documentDate", "date", "created_at")
_NAME_KEYS = ("name", "title", "document_name", "documentName")


def _first(doc: dict, keys) -> str:
    for k in keys:
        v = doc.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ""


def _row(doc: dict) -> Optional[dict]:
    uuid = str(doc.get("uuid") or "").strip()
    title = re.sub(r"\s+", " ", _first(doc, _NAME_KEYS))
    raw_date = _first(doc, _DATE_KEYS)
    date = parse_date(raw_date)
    if not uuid or not title or not date:
        log.info("a %r document has no usable uuid, name or date (%r)",
                 doc.get("type"), raw_date[:40])
        return None
    return {"title": title, "date": date, "item_id": uuid,
            "category": str(doc.get("type") or "").strip(),
            "read": bool(doc.get("read")),
            "source": "api"}


def is_settlement(doc: dict) -> bool:
    """A Service settlement / Leistungsabrechnung. The portal types the
    settlements STATEMENT and every other paper UNKNOWN, and labrDetails
    hangs off the settlements only, so one of the two always says it."""
    if str(doc.get("type") or "").strip().upper() == SETTLEMENT_TYPE:
        return True
    return bool(doc.get("labrDetails"))


def list_documents(page) -> List[dict]:
    """Every document the profile holds, as the API sends it."""
    pid = quote(primary_profile_id(page), safe="")
    res = _api(page, f"{API}/customer/customer/profiles/{pid}/documents")
    body = res.get("body")
    if isinstance(body, dict):
        for key in ("documents", "items", "data"):
            if isinstance(body.get(key), list):
                body = body[key]
                break
    return [d for d in (body or []) if isinstance(d, dict)]


def collect_documents(page) -> List[dict]:
    """The settlements, newest first. Nothing else is in scope: the portal's
    policies, premium letters and certificates are handled elsewhere."""
    documents = list_documents(page)
    rows = [r for r in (_row(d) for d in documents if is_settlement(d)) if r]
    rows.sort(key=lambda r: r["date"], reverse=True)
    log.info("ottonova documents: %d listed, %d settlement(s)",
             len(documents), len(rows))
    return rows


def resolve_item(page, title: str, date: str, occurrence: int = 0) -> Optional[dict]:
    """Find the settlement by name and date in a fresh listing."""
    n = 0
    for row in collect_documents(page):
        if row["title"] == title and row["date"] == date:
            if n == occurrence:
                return row
            n += 1
    return None


def fetch_pdf(page, profile_id: str, uuid: str) -> bytes:
    if not re.fullmatch(r"[0-9a-zA-Z-]{4,64}", uuid or ""):
        raise ValueError("uuid does not look like one")
    url = "%s/customer/customer/profiles/%s/documents/%s/aggregate-pdf" % (
        API, quote(profile_id, safe=""), quote(uuid, safe=""))
    res = _api(page, url, "pdf")
    if res.get("status") != 200 or not res.get("b64"):
        log.info("the settlement answered %s with %d characters",
                 res.get("status"), len(res.get("b64") or ""))
        return b""
    return intake.decode(res["b64"])


def identity_for(doc) -> Identity:
    """What would prove a saved file is this document and not another. The
    uuid is the API's own handle and is printed nowhere on the settlement,
    so the date is the only fact the file and the list share."""
    return Identity(date=str(getattr(doc, "date", "") or "")[:10])


def document_bytes(page, title: str, date: str, item_hint: str = "",
                   client_hint: str = "", occurrence: int = 0) -> bytes:
    """The settlement itself, asked for through the signed-in page.

    Nothing is clicked and nothing opens: the portal's own aggregate-pdf
    call, made from inside the page, hands the PDF over. Empty when the
    settlement cannot be resolved or the API does not answer with one.
    """
    row = resolve_item(page, title, date, occurrence)
    pid = primary_profile_id(page)
    if row is None and item_hint:
        log.info("%r (%s) not in the fresh list, trying the stored uuid", title, date)
        row = {"item_id": item_hint}
    if row is None:
        log.info("%r (%s) could not be resolved", title, date)
        return b""
    return fetch_pdf(page, pid, row["item_id"])


# ---------------------------------------------------------------------------
# Diagnose survey. Read-only and on the page the person left open. Nothing
# is followed, pressed or downloaded, and every word goes through the
# redactor before it is written down.
# ---------------------------------------------------------------------------
def _page_summary(page) -> dict:
    out = {"url": "", "title": ""}
    try:
        url = page.url or ""
        out["on_site"] = is_safe_url(url)
        out["url"] = (redact(re.split(r"[?#]", url, maxsplit=1)[0]) if out["on_site"]
                      else "(not on www.ottonova.de)")
    except Exception:
        out["on_site"] = False
    if not out["on_site"]:
        return out
    try:
        out["title"] = redact(page.title() or "")
    except Exception:
        pass
    try:
        heads = page.locator("h1, h2, h3").all_inner_texts()
        out["headings"] = [redact(h.strip())[:80] for h in heads if h.strip()][:30]
    except Exception:
        out["headings"] = []
    controls = []
    for role in ("link", "button", "tab", "menuitem"):
        try:
            loc = page.get_by_role(role)
            for i in range(min(loc.count(), 80)):
                el = loc.nth(i)
                try:
                    text = (el.inner_text(timeout=300) or "").strip()
                except Exception:
                    text = ""
                if not text:
                    try:
                        text = (el.get_attribute("aria-label") or "").strip()
                    except Exception:
                        text = ""
                if not text:
                    continue
                controls.append({"role": role, "text": redact(text)[:60],
                                 "safe": is_safe_control(text)})
        except Exception:
            pass
    out["controls"] = controls
    try:
        out["password_fields"] = page.locator("input[type='password']").count()
    except Exception:
        pass
    return out


def survey(page, dwell_ms: int = 2000) -> dict:
    """What the page the person left open looks like, plus whether the API
    answers. Nothing is followed, pressed or downloaded."""
    report = {"pages": [], "responses": [], "mapped": False}
    try:
        page.wait_for_timeout(dwell_ms)
    except Exception:
        pass
    report["pages"].append(_page_summary(page))
    try:
        found = profiles(page)
        report["profiles"] = len(found)
        report["mapped"] = bool(found)
        if found:
            report["documents"] = len(list_documents(page))
            report["settlements"] = len(collect_documents(page))
    except SessionExpired as e:
        report["api"] = "signed out (%s)" % e
    except Exception as e:
        report["api"] = "did not answer (%s)" % type(e).__name__
    return report
