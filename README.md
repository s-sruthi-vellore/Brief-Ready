# BriefReady

**Live workspace:** [https://briefready-puce-one.vercel.app](https://briefready-puce-one.vercel.app)

BriefReady turns unstructured client messages into editable, evidence-linked project briefs. The workspace preserves the original message, groups requirements as confirmed, unclear, or missing, and supports a clarification reply loop.

## Run locally

Opening `frontend/index.html` directly shows the labelled cached example. Analysis, edits, and reply processing require the API. A failed request leaves the current draft intact and offers a retry or the cached example.

To run the full API, use Python 3.12 or newer. From the repository root in PowerShell, run

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
Set-Location backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Open [the workspace](http://127.0.0.1:8000) or [the API documentation](http://127.0.0.1:8000/docs). On macOS or Linux, use `.venv/bin/python` in place of the Windows interpreter path. The server serves the static frontend from the same origin.

Open the workspace on port 8000 to use the API. The frontend calls its own origin by default. If hosting the frontend separately, rewrite `/analyse`, `/review`, `/example`, and `/health` to the backend as shown in `docs/vercel.example.json`.

The default **local** extractor is deterministic and works without credentials. Select **Load example**, edit the message, and choose **Analyse request**. Select a source quote to locate its original wording. Use **Edit** to supply a value and supporting client quote. Edits without valid evidence remain unclear. Copy questions or paste a reply to update the brief and view its change history. BriefReady does not store client text by default. Users may explicitly choose **Save on this device** to store and restore a workspace in the current browser profile; it is not synced to an account or uploaded to the server. Choosing **Stop saving** clears the local copy. Browser storage is not encrypted by this application, so do not opt in on a shared device or with sensitive client data.

## Optional Claude extraction

Copy `backend/.env.example` to `backend/.env` and set `EXTRACTION_MODE=claude`, `ANTHROPIC_API_KEY`, and `CLAUDE_MODEL` to an available model ID. Set `CLAUDE_MAX_TOKENS=1024` and `CLAUDE_MAX_REQUESTS=25` for the conservative defaults, then restart the server. Claude mode sends client messages and replies to Anthropic and can incur API charges. The request counter is process-local and resets when the backend process restarts; it is not a global or daily billing ceiling and can be bypassed by multiple server instances. Configure a provider-side spend limit and platform-level rate limiting before exposing Claude mode publicly. Never commit the API key or paste it into chat; store it as a private environment secret in the deployment platform. Review your data-handling requirements before enabling it.

Set a model ID available to your Anthropic account. The cached example and local mode make no provider calls.

## API

`POST /analyse` accepts a message and project type, with optional reply history and reviewed fields. Reviewed values require matching `reviewed_evidence` to be confirmed. `POST /review` validates a single edit without calling the provider.

```json
{
  "client_text": "We need a bakery website with online ordering. Launch in two weeks; launch in two months.",
  "project_type": "web",
  "reply_text": "Launch in two months. Budget $5,000.",
  "prior_replies": [],
  "reviewed_fields": {}
}
```

The response includes the original text, required-field readiness counts and percentage, three requirement groups, verification results, prioritized questions, and change history. Evidence identifies the original message or indexed reply and preserves earlier statements after resolution. Optional scope information does not affect readiness. Supported project types are `web`, `mobile`, and `branding`. `GET /health` reports the configured extraction mode and `GET /example` returns a local example.

## Tests and benchmark

From `backend` with the virtual environment’s Python, run

```powershell
..\.venv\Scripts\python.exe -m pytest tests/ -v
..\.venv\Scripts\python.exe -m tests.benchmark
```

The retained standalone browser extractor has a separate regression test, `node frontend/test-local-extractor.cjs`. Browser workspace persistence is checked with `node frontend/test-workspace-store.cjs`. The workspace uses the API and a fixed cached example. Regenerate the example after changing extraction rules with `python -m deploy.generate_cached_example` from the repository root.

The benchmark evaluates 20 labelled web requests using the local extractor. The latest working-branch CI run (commit `e1609c6`) passed 75 backend tests on Python 3.12 and 75 on Python 3.13, plus browser extractor regression and mobile browser end-to-end smoke tests. It also ran the 20-message exploratory corpus on both Python versions: 21 confirmed, 15 unclear, and 104 missing field classifications (140 total). These counts are not accuracy scores because the exploratory corpus has no independent gold labels. The older labelled benchmark results are documented separately in [validation notes](docs/user_testing_results.md). See the [latest successful CI run](https://github.com/Mansi-rani/BriefReady/actions/runs/51384099323).

## Demonstration and report

The [illustrated MP4 walkthrough](docs/briefready_walkthrough.mp4) shows the capture, review, question-copy, and reply stages using actual local analysis results. It is a rendered illustration of the workflow. The [Round 2 report](docs/round_2_report.md) records the implementation and validation status. A [task-based usability test protocol](docs/usability_test_protocol.md) is provided; participant sessions must be completed and honestly recorded before claiming usability-study results.

To regenerate the video, install `docs/demo-requirements.txt` into the virtual environment and run `python docs/render_demo.py` from the repository root.

## Architecture

![BriefReady architecture](docs/architecture.png)

The browser posts the message to FastAPI. The configured extractor returns candidate values and source quotes. Pydantic validates the candidate structure, then literal quote matching and field-specific rules classify candidates. Project templates identify missing fields and rank questions. Later replies update relevant fields. A human can explicitly review a value in the interface.

The field checks are conservative heuristics. Exact quote matching alone does not establish semantic correctness, and the local pattern set covers a limited vocabulary. Human review remains necessary. The application has no database and does not intentionally persist request bodies. Hosting infrastructure and the optional provider may have their own logging or retention practices.

## Deployment

The complete workspace is deployed on Vercel at the live link above. Its API uses local extraction by default. To prepare an updated deployment bundle, run `python deploy/prepare_vercel.py`, then deploy from `.deploy/briefready` with the Vercel CLI. The bundle includes a 60-second function duration setting and serves the frontend and API from the same origin.

The included `render.yaml` defines a backend service using the local extractor by default. Deploy the repository to Render and use the resulting service URL. To host the static frontend on Vercel, use `frontend` as the project directory and copy `docs/vercel.example.json` to `frontend/vercel.json`, replacing the example origin with the actual backend origin. The rewrites keep browser API calls on the frontend origin. Deploy the frontend after updating the URL.

Claude extraction requires a configured provider key and model. The included MP4 is an illustrated walkthrough. A live screen recording can be produced during deployment review.

## Repository layout

```text
backend/app/              FastAPI routes, schemas, extraction and evidence rules
backend/tests/            API tests, extraction tests, 20 labelled cases and benchmark
frontend/                 Static HTML, CSS and JavaScript workspace
docs/                     Architecture diagram and validation notes
render.yaml               Example Render service definition
```

MIT licensed. See [LICENSE](LICENSE).
