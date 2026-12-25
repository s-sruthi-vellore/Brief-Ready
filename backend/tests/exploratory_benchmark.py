"""Exploratory, unlabelled stress run over 20 newly authored messy messages.

This is a qualitative smoke corpus, not a gold-labelled accuracy benchmark.
Run from backend: python -m tests.exploratory_benchmark
"""
import json
from collections import Counter
from pathlib import Path

from app.services.ai_extractor import LocalExtractor
from app.services.quote_checker import build_analysis

DATA = Path(__file__).with_name("exploratory_messages_20.json")


def run():
    cases = json.loads(DATA.read_text(encoding="utf-8"))
    extractor = LocalExtractor()
    rows = []
    counts = Counter()
    for case in cases:
        project = "mobile" if "android app" in case["text"].lower() else "web"
        candidates = extractor.extract(case["text"], project)
        result = build_analysis(case["text"], "", project, candidates, [], {})
        states = {}
        for status in ("confirmed", "unclear", "missing"):
            for item in getattr(result, status):
                states[item.field] = status
                counts[status] += 1
        rows.append({
            "id": case["id"],
            "project": project,
            "confirmed": [x.field + "=" + x.value for x in result.confirmed],
            "unclear": [x.field + "=" + x.value for x in result.unclear],
            "missing": [x.field for x in result.missing],
            "questions": [x.text for x in result.questions],
        })
    print(json.dumps({
        "classification": "exploratory_unlabelled_smoke_test_not_accuracy_evaluation",
        "cases": len(cases),
        "status_field_counts": dict(counts),
        "results": rows,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    run()
