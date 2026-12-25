"""Regenerate the labelled, offline example with the local extractor."""

import json
from pathlib import Path

from backend.app.main import EXAMPLE_TEXT, analyse_request
from backend.app.schemas import AnalyseRequest
from backend.app.services.ai_extractor import LocalExtractor

ROOT = Path(__file__).resolve().parents[1]

if __name__ == "__main__":
    sample = analyse_request(AnalyseRequest(client_text=EXAMPLE_TEXT), LocalExtractor(), "local")
    data = sample.model_dump(mode="json")
    data["request_id"] = "cached-example"
    target = ROOT / "frontend" / "cached-example.js"
    target.write_text("globalThis.BriefReadySample = " + json.dumps(data, ensure_ascii=True) + ";\n", encoding="utf-8")
    print(target)
