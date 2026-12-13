"""Synthetic titles, and where each has to land. Nothing here is a record.

The names are the ones ottonova's portal uses for the papers a member sees:
the settlements in English and German, and the policies, premium letters and
certificates that are out of scope (#98). No account, person or amount is
real.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import storage  # noqa: F401  binds the AppSpec the rules loader needs
from paperpull_core import doc_types
import ottonova_site as site

RULES = doc_types.load_rules()


def test_a_settlement_is_a_statement_with_one_summary_name():
    """Both languages, and the older papers' shorter word, get one summary,
    so a settlement is filed the same way whatever language the portal was
    in when it arrived and the 2026 settlements keep their name."""
    for title in ("Service settlement", "Leistungsabrechnung",
                  "Abrechnung ambulanter Leistungen"):
        category, summary, confidence = doc_types.classify_document(title, RULES)
        assert category == doc_types.STATEMENT, title
        assert summary == "Service settlement", title
        assert confidence == doc_types.HIGH, title


def test_the_papers_that_are_out_of_scope_are_not_statements():
    for title in ("Versicherungspolice - Beitragsanpassung",
                  "Jahres-Arbeitgeberbescheinigung",
                  "Policy Endorsement - Premium Adjustment",
                  "Widerrufsbelehrung für Versicherungsvertrag"):
        category, _, _ = doc_types.classify_document(title, RULES)
        assert category != doc_types.STATEMENT, title


def test_the_guard_allows_downloading_a_settlement_and_refuses_the_rest():
    assert site.is_safe_control("Service settlement herunterladen")
    assert site.is_safe_control("Download")
    for word in ("Rechnung einreichen", "Vertrag kündigen", "Chat starten"):
        assert not site.is_safe_control(word), word


def test_only_the_portal_host_is_read_from():
    assert site.is_safe_url("https://www.ottonova.de/web-app/document")
    assert not site.is_safe_url("https://app.ottonova.de/customer/customer/profiles")
    assert not site.is_safe_url("http://www.ottonova.de/web-app/")
    assert not site.is_safe_url("https://www.ottonova.de.example/web-app/")
