"""Verify the public BriefReady page and analysis route without an account session."""

import json
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

base = sys.argv[1].rstrip("/")
host = urlparse(base).netloc


def fetch(path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    headers = {"Content-Type": "application/json"} if data else {}
    started = time.perf_counter()
    with urlopen(Request(base + path, data=data, headers=headers), timeout=50) as response:
        if urlparse(response.url).netloc != host:
            raise RuntimeError(f"{path} redirected away from the application")
        body = response.read()
        elapsed = (time.perf_counter() - started) * 1000
        print(f"{path} {response.status} {len(body)} bytes {elapsed:.1f} ms")
        return body


try:
    assert b"BriefReady" in fetch("/"), "The workspace page was not returned."
    fetch("/app.js")
    fetch("/cached-example.js")
    print("Health:", json.loads(fetch("/health")))
    result = json.loads(fetch("/analyse", {"client_text": "We need a bakery website with online ordering. Launch in two weeks; launch in two months.", "project_type": "web"}))
    print("Readiness:", result["analysis"]["readiness"])
    assert "percentage" in result["analysis"]["readiness"]
    updated = json.loads(fetch("/analyse", {
        "client_text": result["client_text"], "project_type": "web",
        "reply_text": "Launch in two months. Budget $5,000.",
    }))
    assert any(field["field"] == "budget" for field in updated["analysis"]["confirmed"])
    assert updated["analysis"]["history"]
    reviewed = json.loads(fetch("/review", {"field": "budget", "request": {
        "client_text": "Budget $5,000.", "reviewed_fields": {"budget": "$5,000"},
        "reviewed_evidence": {"budget": {"source": "client", "quote": "Budget $5,000."}},
    }}))
    assert reviewed["status"] == "confirmed"
except (HTTPError, URLError, RuntimeError, AssertionError, ValueError) as error:
    print("Verification failed:", error)
    sys.exit(1)
