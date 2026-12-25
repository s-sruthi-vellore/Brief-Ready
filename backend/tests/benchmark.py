"""Evaluate the labelled offline benchmark. Run with python -m tests.benchmark."""

import json
import time
from pathlib import Path

from app.services.ai_extractor import LocalExtractor
from app.services.field_rules import TEMPLATES
from app.services.quote_checker import build_analysis

DATASET = Path(__file__).with_name("dataset_20_cases.json")


def evaluate():
    cases = json.loads(DATASET.read_text(encoding="utf-8"))
    extractor = LocalExtractor()
    false_cases = missing_hits = missing_total = conflict_hits = conflict_total = 0
    conflict_false_positives = 0
    details = []
    start = time.perf_counter()
    for case in cases:
        text = case["text"]
        analysis = build_analysis(text, "", "web", extractor.extract(text, "web"), [], {})
        confirmed = {item.field for item in analysis.confirmed}
        missing = {item.field for item in analysis.missing}
        conflicts = {item.field for item in analysis.unclear if item.conflict}
        expected_confirmed = set(case["confirmed"])
        expected_unclear = set(case["unclear"])
        expected_missing = set(TEMPLATES["web"]) - expected_confirmed - expected_unclear
        expected_conflicts = set(case["conflicts"])
        false_fields = confirmed - expected_confirmed
        false_cases += bool(false_fields)
        missing_hits += len(missing & expected_missing)
        missing_total += len(expected_missing)
        conflict_hits += len(conflicts & expected_conflicts)
        conflict_total += len(expected_conflicts)
        conflict_false_positives += len(conflicts - expected_conflicts)
        actual_unclear = {item.field for item in analysis.unclear}
        if confirmed != expected_confirmed or actual_unclear != expected_unclear or conflicts != expected_conflicts:
            details.append({"id": case["id"], "false_confirmed": sorted(false_fields),
                            "confirmed_expected": sorted(expected_confirmed), "confirmed_actual": sorted(confirmed),
                            "unclear_expected": sorted(expected_unclear), "unclear_actual": sorted(actual_unclear),
                            "conflicts_expected": sorted(expected_conflicts), "conflicts_actual": sorted(conflicts)})
    elapsed = time.perf_counter() - start
    return {"cases": len(cases), "false_confirmed_cases": false_cases,
            "false_confirmed_rate": false_cases / len(cases), "missing_hits": missing_hits,
            "missing_total": missing_total, "missing_recall": missing_hits / missing_total,
            "conflict_hits": conflict_hits, "conflict_total": conflict_total,
            "conflict_recall": conflict_hits / conflict_total,
            "conflict_false_positives": conflict_false_positives,
            "mean_local_ms": elapsed * 1000 / len(cases), "label_differences": details}


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2))
