"""The portal's API, read with a stand-in page. Nothing here is ottonova's.

The browser is stood in for by a fake whose evaluate() answers whatever the
test says, so what these tests prove is this app's own reading: which
documents it keeps, what date and name a row gets, how a settlement is
fetched, and that a 401 stops the run instead of looking like an empty
account. Every profile id, uuid, name and date is invented.
"""
import base64
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import storage  # noqa: F401  binds this provider's AppSpec
import ottonova_site as site
from paperpull_core.testkit import sample_pdf

BASE = "https://www.ottonova.de/api"
PROFILES_URL = "%s/customer/customer/profiles" % BASE
DOCS_URL = "%s/customer/customer/profiles/p-1/documents" % BASE


class FakePage:
    """Answers like ottonova's API does, one dict per URL."""

    def __init__(self, answers):
        self.answers = answers
        self.seen = []

    def evaluate(self, js, arg=None):
        url = (arg or {}).get("url", "")
        self.seen.append((url, (arg or {}).get("want")))
        for key, value in self.answers.items():
            if url == key:
                return value
        raise AssertionError("unexpected call to %s" % url)


def _document(**kw):
    doc = {"uuid": "00000000-0000-0000-0000-000000000001",
           "name": "Service settlement", "type": "STATEMENT",
           "created": "2026-10-05", "read": True}
    doc.update(kw)
    return doc


def test_only_what_the_portal_types_as_a_settlement_is_kept():
    page = FakePage({
        PROFILES_URL: {"status": 200, "body": [
            {"profile_id": "p-1", "is_primary_profile": True}]},
        DOCS_URL: {"status": 200, "body": [
            _document(),
            _document(uuid="00000000-0000-0000-0000-000000000002",
                      name="Insurance policy", type="UNKNOWN",
                      created="2024-02-06"),
            _document(uuid="00000000-0000-0000-0000-000000000003",
                      name="Beitragsanpassung", type="UNKNOWN",
                      created="2025-11-19"),
        ]},
    })
    rows = site.collect_documents(page)
    assert [r["title"] for r in rows] == ["Service settlement"]
    assert rows[0]["date"] == "2026-10-05"


def test_a_document_the_portal_calls_unknown_is_a_settlement_when_it_has_labr_details():
    """labrDetails hangs off settlements only, so a rename of the type
    upstream does not silently empty the archive."""
    page = FakePage({
        PROFILES_URL: {"status": 200, "body": [{"profile_id": "p-1"}]},
        DOCS_URL: {"status": 200, "body": [
            _document(type="UNKNOWN",
                      labrDetails={"invoice_amount": 120.0,
                                   "disbursement_amount": 100.0})]},
    })
    assert len(site.collect_documents(page)) == 1


def test_the_newest_settlement_comes_first():
    page = FakePage({
        PROFILES_URL: {"status": 200, "body": [{"profile_id": "p-1"}]},
        DOCS_URL: {"status": 200, "body": [
            _document(created="2024-04-24", uuid="00000000-0000-0000-0000-00000000000a"),
            _document(created="2026-10-07", uuid="00000000-0000-0000-0000-00000000000b"),
            _document(created="2025-05-07", uuid="00000000-0000-0000-0000-00000000000c"),
        ]},
    })
    assert [r["date"] for r in site.collect_documents(page)] == [
        "2026-10-07", "2025-05-07", "2024-04-24"]


def test_the_primary_profile_is_the_one_documents_are_asked_for():
    page = FakePage({
        PROFILES_URL: {"status": 200, "body": [
            {"profile_id": "p-2", "is_primary_profile": False},
            {"profile_id": "p-1", "is_primary_profile": True}]},
        DOCS_URL: {"status": 200, "body": []},
    })
    assert site.primary_profile_id(page) == "p-1"


def test_a_401_stops_the_run_rather_than_listing_nothing():
    page = FakePage({PROFILES_URL: {"status": 401}})
    with pytest.raises(site.SessionExpired):
        site.collect_documents(page)


def test_a_settlement_is_fetched_through_the_portal_pdf_call():
    pdf = sample_pdf()
    url = "%s/customer/customer/profiles/p-1/documents/%s/aggregate-pdf" % (
        BASE, "00000000-0000-0000-0000-000000000001")
    page = FakePage({
        PROFILES_URL: {"status": 200, "body": [{"profile_id": "p-1"}]},
        DOCS_URL: {"status": 200, "body": [_document()]},
        url: {"status": 200, "mimetype": "application/pdf",
              "b64": base64.b64encode(pdf).decode()},
    })
    data = site.document_bytes(page, "Service settlement", "2026-10-05",
                               item_hint="00000000-0000-0000-0000-000000000001")
    assert data == pdf
    assert (url, "pdf") in page.seen


def test_a_uuid_that_is_not_one_is_refused_before_a_request():
    page = FakePage({PROFILES_URL: {"status": 200, "body": [{"profile_id": "p-1"}]}})
    with pytest.raises(ValueError):
        site.fetch_pdf(page, "p-1", "../../etc/passwd")


def test_a_settlement_without_a_date_is_not_downloaded_under_a_made_up_one():
    page = FakePage({
        PROFILES_URL: {"status": 200, "body": [{"profile_id": "p-1"}]},
        DOCS_URL: {"status": 200, "body": [_document(created="")]},
    })
    assert site.collect_documents(page) == []


def test_the_guard_refuses_what_a_member_portal_can_do_and_allows_a_document():
    for word in ("Leistungsabrechnung herunterladen", "Download", "Service settlement",
                 "Abrechnung anzeigen"):
        assert site.is_safe_control(word), word
    for word in ("Rechnung einreichen", "Vertrag kündigen", "Als gelesen markieren",
                 "Beitrag anpassen", "Chat starten", "Zahlung leisten",
                 "Als bezahlt markieren", "Adresse ändern", "Passwort ändern"):
        assert not site.is_safe_control(word), word
