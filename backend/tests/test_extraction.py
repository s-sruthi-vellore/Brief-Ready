import json
from types import SimpleNamespace

import pytest

from app.schemas import Candidate
from app.services.ai_extractor import ClaudeExtractor, ExtractionError, LocalExtractor
from app.services.field_rules import TEMPLATES
from app.services.quote_checker import build_analysis, quote_span
from tests.benchmark import DATASET, evaluate


def analyse(text, reply="", project="web", reviewed=None):
    extractor = LocalExtractor()
    return build_analysis(text, reply, project, extractor.extract(text, project),
                          extractor.extract(reply, project) if reply else [], reviewed or {})


def test_literal_quote_matching():
    assert quote_span("We need a\n bakery website.", "a bakery website").group() == "a\n bakery website"
    assert quote_span("A bakery website", "a bakery website") is None


def test_claude_adapter_validates_provider_output_without_a_live_call():
    extractor = ClaudeExtractor.__new__(ClaudeExtractor)
    extractor.model, extractor.max_tokens = "test-model", 100
    response = SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps({"candidates": [
        {"field": "deliverable", "value": "website", "quote": "website"}]}))])
    extractor.client = SimpleNamespace(messages=SimpleNamespace(create=lambda **kwargs: response))
    assert extractor.extract("We need a website.", "web")[0].field == "deliverable"
    response.content[0].text = "not valid JSON"
    with pytest.raises(ExtractionError):
        extractor.extract("We need a website.", "web")


def test_unverified_and_unsupported_candidates_are_not_confirmed():
    text = "We need a bakery website."
    candidates = [Candidate(field="budget", value="$5,000", quote="$5,000"),
                  Candidate(field="launch_date", value="two weeks", quote="bakery website"),
                  Candidate(field="budget", value="website", quote="bakery website")]
    analysis = build_analysis(text, "", "web", candidates, [], {})
    assert not analysis.confirmed
    assert {item.field for item in analysis.unclear} == {"budget", "launch_date"}


def test_tentative_and_negated_statements_are_unclear():
    analysis = analyse("Maybe we need a website. We don't need online ordering.")
    assert {item.field for item in analysis.unclear} == {"deliverable", "core_features"}


def test_negation_is_preserved_across_pasted_line_breaks_after_client_reply():
    original = (
        "I want a website for my restaurant. Customers should view the menu, "
        "see restaurant timings and contact us. I do not\n"
        "want online ordering or online payments. I only want customers to visit the restaurant physically."
    )
    reply = "Yes, include a map and table reservations. I also want an admin panel to update the menu."
    analysis = analyse(original, reply)
    features = next(item for item in analysis.confirmed if item.field == "core_features")
    assert features.value == "view the menu; restaurant timings; contact us; map; table reservations; admin panel"
    assert "online ordering" not in features.value
    assert "online payments" not in features.value
    for excluded in ("online ordering", "online payments"):
        evidence = next(item for item in features.evidence if item.value == excluded)
        assert evidence.supported is False
        assert evidence.active is False

def test_reply_resolves_conflict_and_preserves_source():
    analysis = analyse("We need a website. Launch in two weeks; launch in two months.", "Launch in two months.")
    date = next(item for item in analysis.confirmed if item.field == "launch_date")
    assert any(entry.source == "reply" and entry.active for entry in date.evidence)
    assert any(entry.source == "client" and not entry.active for entry in date.evidence)
    assert "launch_date" in analysis.changed_fields


def test_reply_keeps_existing_deliverable_and_features():
    analysis = analyse("We need a bakery website with online ordering.",
                       "Follow brand guidelines. We will provide logo assets. Add payment processing.")
    confirmed = {item.field: item for item in analysis.confirmed}
    assert "website" in confirmed["deliverable"].value
    assert "online ordering" in confirmed["core_features"].value
    assert "payment processing" in confirmed["core_features"].value
    assert confirmed["design_style"].value == "brand guidelines"


def test_budget_range_is_one_value_and_not_a_conflict():
    analysis = analyse("We need a website. Budget between $4,000 and $6,000.")
    budget = next(item for item in analysis.confirmed if item.field == "budget")
    assert "between" in budget.value and not budget.conflict


def test_unrecognized_feature_requires_human_review():
    text = "We need a website with a loyalty points programme."
    candidates = [Candidate(field="core_features", value="loyalty points programme", quote="loyalty points programme")]
    analysis = build_analysis(text, "", "web", candidates, [], {})
    assert next(item for item in analysis.unclear if item.field == "core_features").value == "loyalty points programme"


def test_manual_review_is_explicit_and_templates_differ():
    analysis = analyse("We need a mobile app for iOS and Android.", project="mobile", reviewed={"budget": "$3,000"})
    assert analysis.readiness.total == len(TEMPLATES["mobile"])
    assert next(item for item in analysis.unclear if item.field == "budget").reviewed
    assert "platform" in {item.field for item in analysis.confirmed}
    assert "page_count" not in {item.field for item in analysis.missing}


def test_reply_history_uses_latest_value():
    extractor = LocalExtractor()
    first, second, last = "Launch in two weeks.", "Launch in three weeks.", "Launch in four weeks."
    analysis = build_analysis(first, last, "web", extractor.extract(first, "web"), extractor.extract(last, "web"), {},
                              [(second, extractor.extract(second, "web"))])
    assert next(item for item in analysis.confirmed if item.field == "launch_date").value == "four weeks"


def test_dataset_is_complete_and_labels_are_valid():
    cases = json.loads(DATASET.read_text(encoding="utf-8"))
    assert len(cases) == len({case["id"] for case in cases}) == 20
    assert sum(case["group"] == "ordinary" for case in cases) == 10
    assert sum(case["group"] == "adversarial" for case in cases) == 10
    for case in cases:
        confirmed, unclear, conflicts = map(set, (case["confirmed"], case["unclear"], case["conflicts"]))
        assert not confirmed & unclear
        assert confirmed | unclear <= set(TEMPLATES["web"])
        assert conflicts <= unclear


def test_benchmark_thresholds():
    result = evaluate()
    assert result["false_confirmed_rate"] <= 0.05, result["label_differences"]
    assert result["missing_recall"] >= 0.80, result["label_differences"]
    assert result["conflict_recall"] >= 0.85, result["label_differences"]


@pytest.mark.parametrize("project,text,field", [
    ("mobile", "We need a mobile app for iOS and Android.", "platform"),
    ("branding", "We need a brand identity for packaging.", "usage"),
])
def test_project_templates(project, text, field):
    assert field in {item.field for item in analyse(text, project=project).confirmed}


def test_negated_currency_budget_is_not_confirmed():
    analysis = analyse("The website should not launch before March. Budget is not $5000.")
    assert "budget" not in {item.field for item in analysis.confirmed}
    budget = next(item for item in analysis.unclear if item.field == "budget")
    assert "$5000" in budget.value


def test_bare_reply_resolves_an_unanswered_launch_date_question():
    analysis = analyse(
        "We need a bakery website. Launch in two weeks; launch after two months.",
        "two weeks",
    )
    launch = next(item for item in analysis.confirmed if item.field == "launch_date")
    assert launch.value == "two weeks"
    assert any(item.source == "reply" and item.active for item in launch.evidence)
    assert "launch_date" in analysis.changed_fields


def test_inr_suffix_budget_and_first_person_content_owner_are_extracted():
    analysis = analyse(
        "We need a dental clinic website. Budget around 40k INR. I will provide the content."
    )
    confirmed = {item.field: item for item in analysis.confirmed}
    assert "40k INR" in confirmed["budget"].value
    assert "I will provide the content" in confirmed["content_owner"].value

def test_claude_request_cap_blocks_provider_calls(monkeypatch):
    from app.services import ai_extractor

    monkeypatch.setattr(ai_extractor, "_CLAUDE_REQUESTS_USED", 1)
    extractor = ClaudeExtractor.__new__(ClaudeExtractor)
    extractor.max_requests = 1
    with pytest.raises(ExtractionError) as error:
        extractor.extract("We need a website.", "web")
    assert error.value.status_code == 429
    assert "request cap" in str(error.value).lower()

def test_exploratory_dental_site_and_reversed_content_owner_are_extracted():
    analysis = analyse("Need a dental clinic site. Content I will provide. Budget approx 40k INR.")
    confirmed = {item.field: item.value for item in analysis.confirmed}
    assert "dental clinic site" in confirmed["deliverable"].lower()
    assert "content" in confirmed["content_owner"].lower()


def test_launch_restriction_is_not_misreported_as_launch_date():
    analysis = analyse("Website should not go live before 15 March.")
    assert "launch_date" not in {item.field for item in analysis.confirmed}
    assert "launch_date" in {item.field for item in analysis.unclear}


def test_hindi_negation_excludes_ios_but_keeps_android():
    analysis = analyse("Need an Android app, iOS bilkul nahi.", project="mobile")
    platform = next(item for item in analysis.confirmed if item.field == "platform")
    assert "Android" in platform.value
    assert "iOS" not in platform.value


def test_hinglish_content_owner_phrase_is_detected():
    analysis = analyse("haan 40k ke aas paas, INR. Content hum provide karenge.")
    content = next(item for item in analysis.confirmed if item.field == "content_owner")
    assert "hum provide karenge" in content.value.lower()



def test_exclusion_note_deduplicates_case_variants_across_replies():
    original = "We need a restaurant website. Do not want online ordering or online payments."
    reply = "Online ordering and payments are still not required. Add a map."
    analysis = analyse(original, reply)
    features = next(item for item in analysis.confirmed if item.field == "core_features")
    assert features.reason.count("online ordering") == 1
    assert features.reason.count("online payments") == 1

def test_test11_hospital_long_request_preserves_features_and_resolves_conflicts():
    original = (
        "We are planning to develop a hospital management website. Patients should be able to view available doctors, "
        "check consultation timings and request appointments. Doctors should have separate accounts where they can "
        "view their schedules. Administrators should be able to manage doctors, patients and appointments. We also "
        "want a notification system. The website should be accessible on mobile devices. Our initial budget is "
        "₹2 lakh, but the management team has suggested keeping the project below ₹1.5 lakh. We would prefer "
        "delivery within 60 days, although 90 days might be acceptable. We have not decided whether online payments "
        "are necessary."
    )
    reply = (
        "The final budget is ₹1.5 lakh. We can accept a 90-day deadline. Online payments are not required for "
        "the first version. Email notifications are sufficient. Doctors should be able to approve or reject "
        "appointment requests."
    )
    analysis = analyse(original, reply)
    confirmed = {item.field: item for item in analysis.confirmed}
    unclear = {item.field: item for item in analysis.unclear}
    features = confirmed["core_features"]
    for expected in (
        "view available doctors", "consultation timings", "request appointments",
        "separate accounts", "view their schedules", "manage doctors, patients and appointments", "email notifications", "approve or reject appointment requests",
    ):
        assert expected in features.value.lower(), (expected, features.value)
    assert "notification system" not in features.value.lower()
    assert "online payment" not in features.value.lower()
    assert "₹1.5 lakh" in confirmed["budget"].value
    assert "90" in confirmed["launch_date"].value and "day" in confirmed["launch_date"].value.lower()
    assert "launch_date" not in unclear
    assert any(e.source == "client" and not e.active and "60 days" in e.value
               for e in confirmed["launch_date"].evidence)
    assert any(e.source == "reply" and e.active and "90-day" in e.value
               for e in confirmed["launch_date"].evidence)
    assert any("online payments" in e.value.lower() and not e.supported
               for e in features.evidence)
    assert analysis.readiness.confirmed >= 4

