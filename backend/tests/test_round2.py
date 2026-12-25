"""Regression tests for the complete review and clarification workflow."""

import pytest
from fastapi.testclient import TestClient

from app import main
from app.schemas import Candidate
from app.services.ai_extractor import ClaudeExtractor, ExtractionError, LocalExtractor
from app.services.quote_checker import build_analysis, quote_span


def analyse(text, reply="", prior=(), reviewed=None, evidence=None, reviewed_at=None):
    extractor = LocalExtractor()
    return build_analysis(
        text, reply, "web", extractor.extract(text, "web"), extractor.extract(reply, "web"),
        reviewed or {}, [(source, extractor.extract(source, "web")) for source in prior],
        evidence or {}, reviewed_at or {},
    )


def find(analysis, field):
    for status in ("confirmed", "unclear", "missing"):
        for item in getattr(analysis, status):
            if item.field == field:
                return status, item
    raise AssertionError(f"Missing field {field}")


def test_grocery_reference_and_exclusion_do_not_contaminate_requested_brief():
    text = (
        "I need a grocery shopping website with product search, a shopping cart and online payments. "
        "We may add delivery tracking later. Launch date is not decided. "
        "The reference store has customer accounts, but we don't need accounts for our website."
    )
    result = analyse(text)

    status, deliverable = find(result, "deliverable")
    assert status == "confirmed", deliverable.reason
    assert "website" in deliverable.value.casefold()

    status, features = find(result, "core_features")
    assert status == "confirmed", features.reason
    values = features.value.casefold()
    assert "product search" in values
    assert "shopping cart" in values
    assert "online payments" in values
    assert "customer accounts" not in values

    assert find(result, "launch_date")[0] == "missing"
    assert find(result, "budget")[0] == "missing"
    assert find(result, "page_count")[0] == "missing"


def test_clear_missing_and_ambiguous_requirements():
    result = analyse("We need a website with online ordering. Maybe a modern design.")
    assert find(result, "deliverable")[0] == "confirmed"
    assert find(result, "core_features")[1].verification == "supported"
    assert find(result, "design_style")[0] == "unclear"
    assert find(result, "budget")[0] == "missing"
    assert result.readiness.confirmed == 2
    assert result.readiness.unclear == 1
    assert result.readiness.missing == 4
    assert result.readiness.percentage == 28.6


@pytest.mark.parametrize("field,text", [
    ("launch_date", "Launch in two weeks; launch in two months."),
    ("budget", "Budget $4,000; budget $8,000."),
    ("deliverable", "We need a website or a mobile app."),
    ("core_features", "We need online ordering. We do not need online ordering."),
    ("scope", "Scope includes online ordering. Scope excludes online ordering."),
])
def test_conflicts_preserve_both_statements(field, text):
    status, item = find(analyse(text), field)
    assert status == "unclear" and item.conflict
    assert len(item.evidence) >= 2
    assert all(entry.statement in text for entry in item.evidence)
    assert item.question


def test_quote_matching_and_semantic_support_are_separate():
    assert quote_span("We need a bakery, website.", "We need a bakery website").group() == "We need a bakery, website"
    assert quote_span("Budget $5.000.", "Budget $5,000.") is None
    text = "Our competitor's budget was $5,000. We need a website."
    candidates = [
        Candidate(field="budget", value="$5,000", quote="$5,000"),
        Candidate(field="launch_date", value="two weeks", quote="website"),
        Candidate(field="page_count", value="5 pages", quote="5 pages"),
    ]
    result = build_analysis(text, "", "web", candidates, [], {})
    assert not result.confirmed
    assert all(find(result, field)[0] == "unclear" for field in ("budget", "launch_date", "page_count"))
    assert all(item.verification != "supported" for item in result.unclear)


def test_existing_website_and_tentative_budget_are_not_confirmed():
    result = analyse("Our website with online ordering is outdated. Budget could be $5,000.")
    assert not result.confirmed
    assert find(result, "budget")[0] == "unclear"


@pytest.mark.parametrize(("text", "value"), [
    ("Online ordering is available on our current website.", "Online ordering"),
    ("Our competitor offers online ordering and customer accounts.", "online ordering"),
    ("The reference store includes a shopping cart.", "shopping cart"),
])
def test_descriptive_feature_mentions_are_not_confirmed_as_new_requirements(text, value):
    candidate = Candidate(field="core_features", value=value, quote=text)
    result = build_analysis(text, "", "web", [candidate], [], {})
    status, features = find(result, "core_features")
    assert status == "unclear"
    assert features.verification == "unsupported"


@pytest.mark.parametrize(("text", "value"), [
    ("We need a shopping cart for the new store.", "shopping cart"),
    ("Please include a shopping cart in the new store.", "shopping cart"),
    ("We need a shopping cart like the one in the reference store.", "shopping cart"),
])
def test_explicit_feature_requests_remain_confirmed(text, value):
    candidate = Candidate(field="core_features", value=value, quote=text)
    result = build_analysis(text, "", "web", [candidate], [], {})
    status, features = find(result, "core_features")
    assert status == "confirmed"
    assert features.verification == "supported"


def test_work_duration_is_not_a_launch_deadline():
    result = analyse("Testing takes two weeks before launch.")
    assert find(result, "launch_date")[0] == "unclear"


def test_named_features_and_their_exclusions_are_checked():
    result = analyse("We need a website. Features include loyalty points and gift cards.")
    status, features = find(result, "core_features")
    assert status == "confirmed" and "loyalty points" in features.value and "gift cards" in features.value
    conflict = analyse("Features include loyalty points. We do not need loyalty points.")
    assert find(conflict, "core_features")[1].conflict


def test_malformed_model_response_is_reported_as_invalid():
    from types import SimpleNamespace

    extractor = ClaudeExtractor.__new__(ClaudeExtractor)
    extractor.model, extractor.max_tokens = "test", 100
    extractor.client = SimpleNamespace(messages=SimpleNamespace(
        create=lambda **_: SimpleNamespace(content=[SimpleNamespace(type="text", text='{"candidates": "invalid"}')])
    ))
    with pytest.raises(ExtractionError) as error:
        extractor.extract("We need a website.", "web")
    assert error.value.status_code == 502


def test_reply_fills_gap_and_retains_original_evidence():
    result = analyse("We need a website.", "Budget $5,000.")
    status, budget = find(result, "budget")
    assert status == "confirmed"
    assert budget.evidence[0].source == "reply" and budget.evidence[0].reply_index == 0
    assert find(result, "deliverable")[1].evidence[0].source == "client"
    assert any(change.field == "budget" and change.previous_status == "missing" for change in result.history)


def test_reply_resolves_conflict_without_erasing_it():
    result = analyse("Launch in two weeks; launch in two months.", "The final launch is in three weeks.")
    status, date = find(result, "launch_date")
    assert status == "confirmed" and date.value == "three weeks"
    assert any(not entry.active and entry.source == "client" for entry in date.evidence)
    assert any(entry.active and entry.source == "reply" for entry in date.evidence)
    assert result.history[-1].previous_status == "unclear"


def test_new_contradiction_stays_unclear_until_resolved():
    result = analyse("Launch in two weeks.", "Launch in three weeks.")
    assert find(result, "launch_date")[1].conflict
    result = analyse("Launch in two weeks.", "Maybe launch in four weeks.", prior=["Launch in three weeks."])
    status, date = find(result, "launch_date")
    assert status == "unclear" and date.conflict
    assert len(result.history) >= 1


def test_changed_fields_accumulate_across_multiple_replies():
    original = "We need a website."
    first_reply = "Budget $5,000."
    second_reply = "Launch in two weeks."
    final_reply = "Launch in three weeks."
    extractor = LocalExtractor()
    result = build_analysis(
        original, final_reply, "web",
        extractor.extract(original, "web"),
        extractor.extract(final_reply, "web"),
        {},
        [
            (first_reply, extractor.extract(first_reply, "web")),
            (second_reply, extractor.extract(second_reply, "web")),
        ],
    )
    assert set(result.changed_fields) == {"budget", "launch_date"}
    assert {change.field for change in result.history} >= {"budget", "launch_date"}


def test_review_requires_matching_support_and_does_not_count_optional_fields():
    from app.schemas import Evidence

    text = "We need a website. Budget $5,000. Scope includes online ordering."
    invalid = analyse(text, reviewed={"budget": "$9,000"},
                      evidence={"budget": Evidence(source="client", quote="Budget $5,000.")})
    assert find(invalid, "budget")[0] == "unclear"
    valid = analyse(text, reviewed={"budget": "$5,000"},
                    evidence={"budget": Evidence(source="client", quote="Budget $5,000.")})
    assert find(valid, "budget")[0] == "confirmed"
    assert find(valid, "scope")[1].required is False
    assert valid.readiness.total == 7


def test_new_reply_can_supersede_an_unsupported_review_draft():
    result = analyse("We need a website.", "Budget $5,000.", reviewed={"budget": "$9,000"},
                     reviewed_at={"budget": 0})
    assert find(result, "budget")[1].value == "$5,000"
    assert find(result, "budget")[0] == "confirmed"


def test_review_endpoint_validates_edits_without_provider_calls(monkeypatch):
    monkeypatch.setattr(main, "create_extractor", lambda _: pytest.fail("Provider should not be called"))
    client = TestClient(main.app)
    response = client.post("/review", json={"field": "budget", "request": {
        "client_text": "We need a website. Budget $5,000.",
        "reviewed_fields": {"budget": "$5,000"},
        "reviewed_evidence": {"budget": {"source": "client", "quote": "Budget $5,000."}},
    }})
    assert response.status_code == 200
    assert response.json()["status"] == "confirmed"


@pytest.mark.parametrize("status", [502, 503])
def test_provider_failure_is_not_reported_as_success(monkeypatch, status):
    class FailingExtractor:
        def extract(self, *_):
            raise ExtractionError("Analysis unavailable.", status)

    monkeypatch.setattr(main, "create_extractor", lambda _: FailingExtractor())
    response = TestClient(main.app).post("/analyse", json={"client_text": "We need a website."})
    assert response.status_code == status
    assert "analysis" not in response.json()

def test_clarification_question_cannot_become_confirmed_evidence():
    text = "Can you share brand guidelines or a design reference?"
    candidate = Candidate(field="design_style", value="brand guidelines", quote=text)
    result = build_analysis(text, "", "web", [candidate], [], {})
    status, style = find(result, "design_style")
    assert status == "unclear"
    assert style.verification == "unsupported"
    assert "question" in style.reason.lower()


def test_overlapping_deliverable_candidates_are_not_a_conflict_or_duplicate():
    text = "I need a modern bakery website."
    candidates = [
        Candidate(field="deliverable", value="modern bakery website", quote=text),
        Candidate(field="deliverable", value="website", quote=text),
    ]
    result = build_analysis(text, "", "web", candidates, [], {})
    status, deliverable = find(result, "deliverable")
    assert status == "confirmed"
    assert not deliverable.conflict
    assert deliverable.value == "modern bakery website"

def test_bakery_reply_preserves_original_requirements_and_resolves_deadline():
    original = (
        "I need a modern bakery website with online ordering. "
        "Launch in two weeks; we can launch after two months."
    )
    reply = (
        "We prefer the two-week launch timeline. Our budget is ₹50,000. "
        "We will provide the images and written content. "
        "The website should have five pages."
    )
    extractor = LocalExtractor()
    result = build_analysis(
        original, reply, "web",
        extractor.extract(original, "web"),
        extractor.extract(reply, "web"),
        {},
    )

    status, deliverable = find(result, "deliverable")
    assert status == "confirmed"
    assert deliverable.value == "modern bakery website"
    assert any(entry.source == "client" and entry.active for entry in deliverable.evidence)

    status, features = find(result, "core_features")
    assert status == "confirmed" and "online ordering" in features.value

    status, launch = find(result, "launch_date")
    assert status == "confirmed"
    assert "two-week" in launch.value
    assert any(entry.source == "reply" and entry.active for entry in launch.evidence)
    assert any(entry.source == "client" and not entry.active for entry in launch.evidence)

    assert find(result, "budget")[0] == "confirmed"
    assert find(result, "content_owner")[0] == "confirmed"
    assert find(result, "page_count")[0] == "confirmed"


def test_reply_replaces_deliverable_instead_of_creating_conflict():
    original = "We need a website."
    reply = "Actually, we want a mobile app instead of a website."
    result = analyse(original, reply)
    status, deliverable = find(result, "deliverable")
    assert status == "confirmed"
    assert deliverable.value == "mobile app"
    assert not deliverable.conflict
    assert deliverable.verification == "supported"
    assert any(entry.source == "client" and not entry.active for entry in deliverable.evidence)
    assert any(entry.source == "reply" and entry.active for entry in deliverable.evidence)


def test_day_first_calendar_dates_are_extracted_and_updated():
    original = "We need a website with a launch date of 1 March 2027."
    reply = "Actually, the launch date is 1 April 2027."
    result = analyse(original, reply)
    status, launch = find(result, "launch_date")
    assert status == "confirmed"
    assert launch.value == "1 April 2027"
    assert any(e.source == "client" and e.value == "1 March 2027" and not e.active for e in launch.evidence)
    assert any(e.source == "reply" and e.value == "1 April 2027" and e.active for e in launch.evidence)
    assert not any(question.field == "launch_date" for question in result.questions)


def test_project_specific_clarification_questions_and_labels():
    from app.services.field_rules import rule_for
    assert rule_for("platform", "mobile").question == "Should the app support iOS, Android, or both?"
    assert rule_for("core_features", "branding").label == "Brand assets"
    assert "brand personality" in rule_for("design_style", "branding").question.lower()
    assert "brand materials" in rule_for("content_owner", "branding").question.lower()
    assert "packaging" in rule_for("usage", "branding").question.lower()



def test_unresolved_deliverable_suppresses_dependent_questions_until_resolved():
    unresolved = analyse("We need both a website and a mobile app.")
    assert [question.field for question in unresolved.questions] == ["deliverable"]

    resolved = analyse(
        "We need both a website and a mobile app.",
        "Correction: we only need a website.",
    )
    assert find(resolved, "deliverable")[0] == "confirmed"
    assert find(resolved, "deliverable")[1].value == "website"
    assert any(question.field == "page_count" for question in resolved.questions)


def test_project_type_follows_clear_deliverable_replacement():
    assert main.infer_project_type(
        ["We need a website.", "Actually, we want a mobile app instead of a website."], "web"
    ) == "mobile"
    assert main.infer_project_type(
        ["We need a mobile app.", "Correction: we need a website instead of a mobile app."], "mobile"
    ) == "web"
    assert main.infer_project_type(
        ["We need a website.", "Correction: we need a brand identity instead of a website."], "web"
    ) == "branding"
    assert main.infer_project_type(["We need both a website and a mobile app."], "web") == "web"


def test_analyse_endpoint_uses_inferred_template_after_reply(monkeypatch):
    monkeypatch.setattr(main, "create_extractor", lambda _: LocalExtractor())
    response = TestClient(main.app).post("/analyse", json={
        "client_text": "We need a website for our business.",
        "project_type": "web",
        "reply_text": "Actually, we want a mobile app instead of a website.",
        "reviewed_fields": {"page_count": "5"},
    })
    assert response.status_code == 200
    result = response.json()
    assert result["project_type"] == "mobile"
    assert any(item["field"] == "platform" for item in result["analysis"]["missing"])
    assert not any(item["field"] == "page_count" for group in ("confirmed", "unclear", "missing")
                   for item in result["analysis"][group])
    assert any(question["field"] == "platform" for question in result["analysis"]["questions"])
    assert not any(question["field"] == "page_count" for question in result["analysis"]["questions"])


@pytest.mark.parametrize(("project_type", "message", "expected_missing", "excluded"), [
    ("web", "We need a website.", "page_count", {"platform", "usage"}),
    ("mobile", "We need a mobile app.", "platform", {"page_count", "usage"}),
    ("branding", "We need a brand identity.", "usage", {"page_count", "platform"}),
])
def test_each_project_template_returns_only_its_own_required_fields(
    monkeypatch, project_type, message, expected_missing, excluded
):
    monkeypatch.setattr(main, "create_extractor", lambda _: LocalExtractor())
    response = TestClient(main.app).post("/analyse", json={
        "client_text": message, "project_type": project_type,
    })
    assert response.status_code == 200
    payload = response.json()
    assert payload["project_type"] == project_type
    fields = {
        item["field"]
        for group in ("confirmed", "unclear", "missing")
        for item in payload["analysis"][group]
    }
    assert expected_missing in fields
    assert fields.isdisjoint(excluded)
    assert payload["analysis"]["readiness"]["total"] == 7


def test_reverse_and_branding_project_type_switches_use_new_template(monkeypatch):
    monkeypatch.setattr(main, "create_extractor", lambda _: LocalExtractor())
    client = TestClient(main.app)
    cases = [
        ("We need a mobile app.", "mobile",
         "Correction: we need a website instead of a mobile app.", "web", "page_count", "platform"),
        ("We need a website.", "web",
         "Correction: we need a brand identity instead of a website.", "branding", "usage", "page_count"),
    ]
    for original, selected, reply, expected, required, excluded in cases:
        response = client.post("/analyse", json={
            "client_text": original, "project_type": selected, "reply_text": reply,
        })
        assert response.status_code == 200
        payload = response.json()
        assert payload["project_type"] == expected
        all_fields = {
            item["field"]
            for group in ("confirmed", "unclear", "missing")
            for item in payload["analysis"][group]
        }
        assert required in all_fields
        assert excluded not in all_fields


def test_claude_extract_many_splits_provider_groups_and_preserves_literal_requirements():
    original = (
        "I want a website for my coaching institute. Students should be able to view available courses, "
        "read about teachers and contact us. I want a professional-looking website."
    )
    reply = (
        "My budget is ₹25,000. I need it within 30 days. "
        "Students should be able to register online, but payments will be handled at the institute."
    )
    extractor = ClaudeExtractor.__new__(ClaudeExtractor)
    provider_candidates = [
        Candidate(
            field="core_features",
            value="view available courses; read about teachers; contact us",
            quote="Students should be able to view available courses, read about teachers and contact us.",
        ),
        Candidate(
            field="core_features",
            value="register online; payments",
            quote="Students should be able to register online, but payments will be handled at the institute.",
        ),
        Candidate(field="budget", value="₹25,000", quote="My budget is ₹25,000."),
        Candidate(field="launch_date", value="30 days", quote="I need it within 30 days."),
    ]
    extractor.extract = lambda _source, _project: provider_candidates
    client_candidates, reply_candidates = extractor.extract_many([original, reply], "web")

    assert not any(";" in item.value for item in client_candidates + reply_candidates)
    result = build_analysis(
        original, reply, "web", client_candidates, reply_candidates, {},
    )
    status, features = next(
        (status, item)
        for status in ("confirmed", "unclear", "missing")
        for item in result.__getattribute__(status)
        if item.field == "core_features"
    )
    assert status == "confirmed", features.reason
    for expected in ("view available courses", "read about teachers", "contact us", "register online"):
        assert expected in features.value.casefold()
    assert "payments" not in features.value.casefold()
    assert "Explicitly excluded by the client: payments." in features.reason
    assert next(item for item in result.confirmed if item.field == "budget").value == "₹25,000"
    assert next(item for item in result.confirmed if item.field == "launch_date").value == "30 days"


def test_claude_extractor_rejects_empty_provider_content():
    from types import SimpleNamespace

    extractor = ClaudeExtractor.__new__(ClaudeExtractor)
    extractor.model, extractor.max_tokens = "test", 100
    extractor.client = SimpleNamespace(messages=SimpleNamespace(
        create=lambda **_: SimpleNamespace(content=[])
    ))
    with pytest.raises(ExtractionError) as error:
        extractor.extract("We need a website.", "web")
    assert error.value.status_code == 502


def test_claude_extract_many_keeps_evidence_attached_to_each_source():
    from types import SimpleNamespace

    response_text = (
        '{"candidates": ['
        '{"field": "budget", "value": "$5,000", "quote": "Budget $5,000."},'
        '{"field": "launch_date", "value": "two weeks", "quote": "Launch in two weeks."}'
        ']}'
    )
    extractor = ClaudeExtractor.__new__(ClaudeExtractor)
    extractor.model, extractor.max_tokens = "test", 100
    extractor.client = SimpleNamespace(messages=SimpleNamespace(
        create=lambda **_: SimpleNamespace(content=[SimpleNamespace(type="text", text=response_text)])
    ))
    results = extractor.extract_many(
        ["Budget $5,000.", "Launch in two weeks."], "web"
    )
    assert any(item.field == "budget" and item.quote == "Budget $5,000." for item in results[0])
    assert not any(item.field == "launch_date" for item in results[0])
    assert any(item.field == "launch_date" and item.quote == "Launch in two weeks." for item in results[1])
    assert not any(item.field == "budget" for item in results[1])


def test_grocery_multi_reply_preserves_requirements_and_additive_deliverables():
    original = (
        "We want to develop a mobile application for our online grocery business. "
        "Customers should be able to browse products, add items to their cart, place orders, "
        "and track deliveries. We want payment options, but we haven't decided whether to "
        "support UPI, cards, or cash on delivery. The app should work on Android and iOS. "
        "Our estimated budget is ₹2 lakh. We want to launch as soon as possible. "
        "We will provide product photos, but we are not sure who will write the product descriptions. "
        "We also want an admin dashboard to manage orders and inventory."
    )
    first = (
        "We have decided to launch the app on Android first. iOS support can be added in a later phase. "
        "For payments, we want UPI and cash on delivery; card payments are not necessary for now. "
        "We need the first version launched within 3 months. Our team will provide product photos, "
        "but we expect your team to write the product descriptions. The admin dashboard should be "
        "a separate web application so our staff can manage products, orders, and inventory. "
        "We also want customers to receive order status notifications."
    )
    second = (
        "After discussing with our management, we have changed our mind. We now want both Android "
        "and iOS apps in the first release instead of Android only. The budget remains ₹2 lakh, "
        "but we can extend the deadline to 5 months. We also want card payments along with UPI "
        "and cash on delivery. Everything else remains unchanged."
    )
    extractor = LocalExtractor()
    result = build_analysis(
        original, second, "mobile",
        extractor.extract(original, "mobile"),
        extractor.extract(second, "mobile"),
        {},
        [(first, extractor.extract(first, "mobile"))],
    )

    status, budget = find(result, "budget")
    assert status == "confirmed"
    assert "₹2 lakh" in budget.value.casefold() or "₹2 lakh" in budget.value

    status, platform = find(result, "platform")
    assert status == "confirmed"
    assert "Android and iOS" in platform.value

    status, deliverable = find(result, "deliverable")
    assert status == "confirmed" and not deliverable.conflict
    assert "mobile application" in deliverable.value.casefold()
    assert "web application" in deliverable.value.casefold() or "admin dashboard" in deliverable.value.casefold()

    status, features = find(result, "core_features")
    assert status == "confirmed", features.reason
    for expected in ("browse products", "add items to their cart", "place orders",
                     "track deliveries", "upi", "cash on delivery", "card payments",
                     "order status notifications", "manage products", "inventory"):
        assert expected in features.value.casefold(), expected

    status, content = find(result, "content_owner")
    assert status == "confirmed"
    assert "product photos" in content.value.casefold()
    assert "product descriptions" in content.value.casefold()

    status, launch = find(result, "launch_date")
    assert status == "confirmed" and "5 months" in launch.value
    assert any(e.source == "reply" and e.value == "3 months" and not e.active for e in launch.evidence)
    assert any(e.source == "reply" and e.value == "5 months" and e.active for e in launch.evidence)


def test_deliverable_alternatives_remain_a_conflict_but_separate_dashboard_is_additive():
    alternatives = analyse("We need a website or a mobile app.")
    assert find(alternatives, "deliverable")[0] == "unclear"
    assert find(alternatives, "deliverable")[1].conflict

    bundled = analyse(
        "We need a mobile application and a separate web application for the admin dashboard."
    )
    status, deliverable = find(bundled, "deliverable")
    assert status == "confirmed"
    assert not deliverable.conflict


def test_mobile_grocery_request_and_reply_handles_tentative_payments_and_exclusions():
    original = (
        "I need a grocery shopping mobile app for my business. "
        "Customers should be able to browse products, search for items, add products to their cart, "
        "place orders and track deliveries. I also need an admin dashboard to manage products, "
        "inventory and customer orders. The app should work on both Android and iOS. "
        "Our total budget is ₹2 lakh. We will provide product photos and product descriptions. "
        "We want a clean, modern design that is easy for everyone to use. "
        "We are planning to launch in June 2027. "
        "We may include UPI, debit cards and cash on delivery as payment methods, "
        "but we have not decided yet."
    )
    reply = (
        "We have discussed the payment options with our team. We have now confirmed that "
        "UPI and cash on delivery must be included. Debit and credit card payments are not required. "
        "We also want customers to receive order confirmation notifications. The admin should be able "
        "to update order status and manage delivery information. The budget remains ₹2 lakh, "
        "and the June 2027 launch target is unchanged. We will continue providing all product photos "
        "and descriptions."
    )
    extractor = LocalExtractor()
    result = build_analysis(
        original, reply, "mobile",
        extractor.extract(original, "mobile"),
        extractor.extract(reply, "mobile"),
        {},
    )

    def field_status(name):
        return find(result, name)

    status, launch = field_status("launch_date")
    assert status == "confirmed"
    assert "June 2027" in launch.value

    status, features = field_status("core_features")
    assert status == "confirmed", features.reason
    expected = (
        "browse products", "search for items", "add products to their cart",
        "place orders", "track deliveries", "upi", "cash on delivery",
        "order confirmation notifications", "update order status",
        "manage delivery information",
    )
    for value in expected:
        assert value in features.value.casefold(), value

    assert "debit card" not in features.value.casefold()
    assert "credit card" not in features.value.casefold()

    status, budget = field_status("budget")
    assert status == "confirmed" and "₹2 lakh" in budget.value

    status, platform = field_status("platform")
    assert status == "confirmed"

    status, deliverable = field_status("deliverable")
    assert status == "confirmed"
    assert "mobile app" in deliverable.value.casefold()
    assert "admin dashboard" in deliverable.value.casefold()

    status, design = field_status("design_style")
    assert status == "unclear"


def test_portfolio_page_count_survives_a_later_design_reply():
    original = "I need a portfolio website with a contact form and gallery."
    first_reply = "It should have five pages: Home, About, Portfolio, Services, and Contact."
    second_reply = "The website should have a clean, minimalist design with a white background and blue accents."

    first = analyse(original, first_reply)
    assert find(first, "deliverable")[0] == "confirmed"
    assert find(first, "page_count")[0] == "confirmed"
    assert find(first, "page_count")[1].value == "five pages"

    second = analyse(original, second_reply, prior=(first_reply,))
    status, deliverable = find(second, "deliverable")
    assert status == "confirmed"
    assert "portfolio website" in deliverable.value.casefold()
    assert any(item.source == "client" for item in deliverable.evidence)

    status, page_count = find(second, "page_count")
    assert status == "confirmed"
    assert page_count.value == "five pages"
    assert any(item.source == "reply" and item.reply_index == 0 for item in page_count.evidence)

    status, design = find(second, "design_style")
    assert status == "unclear"
    assert "clean" in design.value.casefold() or "minimalist" in design.value.casefold()


def test_month_and_year_is_extracted_as_launch_date():
    result = analyse("We are planning to launch in June 2027.")
    status, launch = find(result, "launch_date")
    assert status == "confirmed"
    assert launch.value == "June 2027"


def test_tentative_payment_does_not_downgrade_separate_confirmed_features():
    text = (
        "We need a mobile app. Customers must be able to browse products. "
        "We may include UPI later."
    )
    extractor = LocalExtractor()
    result = build_analysis(
        text, "", "mobile",
        extractor.extract(text, "mobile"), [], {},
    )
    status, features = find(result, "core_features")
    assert status == "unclear"
    assert any(
        evidence.value == "browse products" and evidence.supported
        for evidence in features.evidence
    )
    assert any(
        evidence.value == "UPI" and not evidence.supported
        for evidence in features.evidence
    )


def test_test01_bakery_request_and_reply_extracts_and_merges_requirements():
    original = (
        "I own a bakery called Sweet Treats. I want a website where customers can view cakes, "
        "check prices and order online. I also need online payment and home delivery. "
        "The website should work on mobile phones. My budget is ₹30,000 and I want it "
        "completed within 20 days."
    )
    reply = (
        "Yes, I need an admin panel to manage cakes and prices. Customers should also be able "
        "to track orders. Use a pink and white theme with a simple design."
    )
    extractor = LocalExtractor()
    result = build_analysis(
        original, reply, "web",
        extractor.extract(original, "web"),
        extractor.extract(reply, "web"),
        {},
    )

    status, deliverable = find(result, "deliverable")
    assert status == "confirmed" and "website" in deliverable.value.casefold()

    status, features = find(result, "core_features")
    assert status == "confirmed", features.reason
    feature_text = features.value.casefold()
    for expected in (
        "view cakes", "check prices", "order online", "online payment",
        "home delivery", "admin panel",
        "manage cakes and prices", "track orders",
    ):
        assert expected in feature_text, expected

    status, launch = find(result, "launch_date")
    assert status == "confirmed", launch.reason
    assert "20 days" in launch.value.casefold()
    assert any(item.source == "client" and item.active for item in launch.evidence)

    status, budget = find(result, "budget")
    assert status == "confirmed" and "30,000" in budget.value

    status, design = find(result, "design_style")
    assert status == "confirmed", design.reason
    assert "pink and white theme" in design.value.casefold()
    assert "simple design" in design.value.casefold()
    assert any(item.source == "reply" and item.active for item in design.evidence)

    # The reply adds features; it must not replace original client requirements.
    assert any(item.source == "client" and item.active and "home delivery" in item.statement.casefold()
               for item in features.evidence)
    assert any(item.source == "reply" and item.active and "track orders" in item.statement.casefold()
               for item in features.evidence)
    assert "core_features" in result.changed_fields
    assert "design_style" in result.changed_fields
    assert any(change.field == "design_style" and change.previous_status == "missing"
               and change.status == "confirmed" for change in result.history)


def test_test01_mobile_compatibility_is_separate_and_optional():
    original = (
        "I own a bakery called Sweet Treats. I want a website where customers can view cakes, "
        "check prices and order online. I also need online payment and home delivery. "
        "The website should work on mobile phones. My budget is ₹30,000 and I want it "
        "completed within 20 days."
    )
    result = analyse(original)
    status, features = find(result, "core_features")
    assert status == "confirmed"
    assert "mobile phones" not in features.value.casefold()
    status, compatibility = find(result, "compatibility")
    assert status == "confirmed"
    assert "mobile phones" in compatibility.value.casefold()
    assert compatibility.required is False
    assert result.readiness.total == 7
    assert find(result, "launch_date")[1].label == "Completion timeline"


def test_test01_deliverable_evidence_excludes_mobile_compatibility_clause():
    original = (
        "I own a bakery called Sweet Treats. I want a website where customers can view cakes, "
        "check prices and order online. I also need online payment and home delivery. "
        "The website should work on mobile phones. My budget is ₹30,000 and I want it "
        "completed within 20 days."
    )
    result = analyse(original)
    status, deliverable = find(result, "deliverable")
    assert status == "confirmed"
    assert deliverable.value == "website"
    assert all("mobile phones" not in item.statement.casefold() for item in deliverable.evidence)
    assert any("want a website" in item.statement.casefold() for item in deliverable.evidence)


def test_pdf_test02_coaching_institute_extracts_features_and_reply_decisions():
    original = (
        "I want a website for my coaching institute. Students should be able to view available courses, "
        "read about teachers and contact us. I want a professional-looking website."
    )
    reply = (
        "My budget is ₹25,000. I need it within 30 days. "
        "Students should be able to register online, but payments will be handled at the institute."
    )
    initial = analyse(original)
    initial_questions = [question.text for question in initial.questions]
    assert "Should students be able to register online?" in initial_questions
    assert "Do you need online course payments?" in initial_questions

    result = analyse(original, reply)
    status, features = find(result, "core_features")
    assert status == "confirmed", features.reason
    for expected in ("view available courses", "read about teachers", "contact us", "register online"):
        assert expected in features.value.casefold()
    assert "Explicitly excluded by the client: payments." in features.reason
    assert any(
        entry.source == "reply"
        and "payments will be handled at the institute" in entry.statement.casefold()
        for entry in features.evidence
    )

    assert find(result, "budget")[0] == "confirmed"
    assert "25,000" in find(result, "budget")[1].value
    assert find(result, "launch_date")[0] == "confirmed"
    assert "30 days" in find(result, "launch_date")[1].value
    assert find(result, "design_style")[0] == "unclear"
    assert find(result, "content_owner")[0] == "missing"
    assert find(result, "page_count")[0] == "missing"



def test_coaching_institute_test_02_local_api_keeps_registration_and_excludes_offline_payments(monkeypatch):
    """Test 2: preserve requested institute features and honour the offline-payment decision."""
    monkeypatch.setattr(main, "create_extractor", lambda _: LocalExtractor())
    original = (
        "I want a website for my coaching institute. Students should be able to view available courses, "
        "read about teachers and contact us. I want a professional-looking website."
    )
    reply = (
        "My budget is ₹25,000. I need it within 30 days. "
        "Students should be able to register online, but payments will be handled at the institute."
    )
    response = TestClient(main.app).post("/analyse", json={
        "client_text": original, "project_type": "web", "reply_text": reply,
    })
    assert response.status_code == 200
    payload = response.json()
    analysis = payload["analysis"]

    def item_for(field):
        for status in ("confirmed", "unclear", "missing"):
            for item in analysis[status]:
                if item["field"] == field:
                    return status, item
        raise AssertionError(f"Missing field {field}")

    status, features = item_for("core_features")
    assert status == "confirmed", features["reason"]
    for expected in ("view available courses", "read about teachers", "contact us", "register online"):
        assert expected in features["value"].casefold()
    assert "payments" not in features["value"].casefold()
    assert "Explicitly excluded by the client: payments." in features["reason"]

    assert item_for("budget")[0] == "confirmed"
    assert item_for("launch_date")[0] == "confirmed"
    assert item_for("design_style")[0] == "unclear"
    assert item_for("content_owner")[0] == "missing"
    assert item_for("page_count")[0] == "missing"
    assert analysis["readiness"] == {
        "confirmed": 4, "total": 7, "unclear": 1, "missing": 2, "percentage": 57.1,
    }
    questions = [question["text"].casefold() for question in analysis["questions"]]
    assert not any("payment" in question or "register" in question for question in questions)
    assert any("design reference" in question for question in questions)
    assert any("how many pages" in question for question in questions)



def test_coaching_institute_test_02_reply_history_preserves_budget_and_feature_decisions(monkeypatch):
    """The frontend moves a submitted reply into prior_replies on the next turn."""
    monkeypatch.setattr(main, "create_extractor", lambda _: LocalExtractor())
    original = (
        "I want a website for my coaching institute. Students should be able to view available courses, "
        "read about teachers and contact us. I want a professional-looking website."
    )
    reply = (
        "My budget is ₹25,000. I need it within 30 days. "
        "Students should be able to register online, but payments will be handled at the institute."
    )
    response = TestClient(main.app).post("/analyse", json={
        "client_text": original, "project_type": "web", "prior_replies": [reply],
    })
    assert response.status_code == 200
    analysis = response.json()["analysis"]
    assert analysis["readiness"] == {
        "confirmed": 4, "total": 7, "unclear": 1, "missing": 2, "percentage": 57.1,
    }
    for field in ("budget", "launch_date", "core_features"):
        assert any(item["field"] == field for item in analysis["confirmed"])
    features = next(item for item in analysis["confirmed"] if item["field"] == "core_features")
    assert "register online" in features["value"].casefold()
    assert "payments" not in features["value"].casefold()
    assert "Explicitly excluded by the client: payments." in features["reason"]


def test_offline_handled_payment_is_recognised_as_an_exclusion():
    from app.services.quote_checker import value_is_negated

    assert value_is_negated("payments will be handled at the institute", "payments")
    assert value_is_negated("payments will be handled offline", "payments")
    assert value_is_negated("payments handled at the office", "payments")



def test_pdf_test03_conflicting_deadlines_resolve_to_explicit_final_reply():
    original = (
        "I need an e-commerce website for my clothing store. It should have product listings, "
        "customer login and online payments. I want it launched within 10 days. "
        "However, our marketing team says the launch should happen after 45 days."
    )
    reply = (
        "The final deadline is 45 days. We initially wanted 10 days, "
        "but we have decided to allow more development time."
    )

    initial = analyse(original)
    status, timeline = find(initial, "launch_date")
    assert status == "unclear"
    assert "10 days" in timeline.value and "45 days" in timeline.value

    result = analyse(original, reply)
    status, timeline = find(result, "launch_date")
    assert status == "confirmed", timeline.reason
    assert timeline.value == "45 days"
    assert not timeline.conflict

    # Preserve both original alternatives and the complete latest client reply.
    assert any(
        item.source == "client" and "10 days" in item.statement and not item.active
        for item in timeline.evidence
    )
    assert any(
        item.source == "client" and "45 days" in item.statement and not item.active
        for item in timeline.evidence
    )
    assert any(
        item.source == "reply" and item.supported and item.active
        and "final deadline is 45 days" in item.statement.casefold()
        for item in timeline.evidence
    )
    assert any(
        item.source == "reply" and "initially wanted 10 days" in item.statement.casefold()
        for item in timeline.evidence
    )
    assert "launch_date" in result.changed_fields
    assert any(
        change.field == "launch_date"
        and change.previous_status == "unclear"
        and change.status == "confirmed"
        and change.value == "45 days"
        for change in result.history
    )



def test_pdf_test03_ecommerce_extracts_product_listings_and_customer_login():
    original = (
        "I need an e-commerce website for my clothing store. It should have product listings, "
        "customer login and online payments. I want it launched within 10 days. "
        "However, our marketing team says the launch should happen after 45 days."
    )
    reply = (
        "The final deadline is 45 days. We initially wanted 10 days, "
        "but we have decided to allow more development time."
    )

    result = analyse(original, reply)
    status, features = find(result, "core_features")
    assert status == "confirmed", features.reason
    feature_text = features.value.casefold()
    assert "product listings" in feature_text
    assert "customer login" in feature_text
    assert "online payment" in feature_text

    status, timeline = find(result, "launch_date")
    assert status == "confirmed"
    assert timeline.value == "45 days"
    assert result.readiness.confirmed == 3


def test_hospital_budget_without_rendered_currency_symbol_and_final_reply_resolves_conflict():
    original = (
        "We are planning to develop a hospital management website. "
        "Our initial budget is ■2 lakh, but the management team has suggested "
        "keeping the project below ■1.5 lakh. We would prefer delivery within 60 days, "
        "although 90 days might be acceptable."
    )
    reply = "The final budget is ■1.5 lakh. We can accept a 90-day deadline."
    result = analyse(original, reply)

    status, budget = find(result, "budget")
    assert status == "confirmed", budget.reason
    assert "1.5 lakh" in budget.value.casefold()
    assert any(item.source == "client" and not item.active for item in budget.evidence)
    assert any(item.source == "reply" and item.active for item in budget.evidence)

    status, timeline = find(result, "launch_date")
    assert status == "confirmed", timeline.reason
    assert timeline.value.casefold().replace("-", " ") in {"90 days", "90 day"}
