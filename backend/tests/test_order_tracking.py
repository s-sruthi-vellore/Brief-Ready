"""Regression coverage for order-tracking wording in client replies."""

from app.schemas import Candidate
from app.services.field_rules import field_matches
from app.services.quote_checker import audit_source


def test_track_their_orders_is_a_confirmed_core_feature():
    reply = "Customers should also be able to track their orders."
    candidates = [
        Candidate(field="core_features", value=match.group(), quote=reply)
        for match in field_matches("core_features", reply)
    ]

    result = audit_source(
        candidates,
        reply,
        "reply",
        ("core_features",),
        reply_index=1,
    )

    status, brief_field = result["core_features"]
    assert status == "confirmed"
    assert brief_field.value == "track their orders"
    assert any(
        evidence.source == "reply"
        and evidence.reply_index == 1
        and evidence.value == "track their orders"
        and evidence.supported
        for evidence in brief_field.evidence
    )
