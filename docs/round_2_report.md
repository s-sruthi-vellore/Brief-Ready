# BriefReady Round 2 Report

## Product and workflow

BriefReady helps a project manager turn a client message into an editable brief before estimating or committing to work. The workspace preserves the original message and displays evidence alongside each extracted requirement.

1. Paste the original message and select Web, Mobile, or Branding.
2. Review the source and the extracted candidates side by side.
3. Inspect confirmed, unclear, and missing fields. Conflicting dates, budgets, deliverables, features, and scope are flagged for clarification.
4. Review or edit the draft and its required-field readiness count. An edit needs supporting client evidence to be confirmed.
5. Copy prioritized questions for the client.
6. Paste a reply to update the brief. Changed values are highlighted, earlier evidence remains available, and the change history records status and value changes.

The example bakery request begins with two of seven fields confirmed. The launch windows conflict, the style needs a reference, and budget, content ownership, and page count are missing.

## Technical architecture

![System architecture](architecture.png)

The browser uses static HTML, CSS, and JavaScript. FastAPI handles the analysis route and serves the frontend locally. Pydantic validates requests and candidate responses. The extraction adapter supports a deterministic local mode and an optional Claude mode.

The evidence pipeline checks that a cited quote occurs in the source, allowing minor punctuation and whitespace differences, checks field-specific support, and applies project templates. The audit flags competing values and missing fields. Optional scope does not affect readiness. The field checks are limited heuristics, so the project manager remains responsible for reviewing the brief.

The service is stateless and has no database. The browser stores no client text by default. A user may explicitly opt in with **Save on this device**; the active workspace (source text, selected template, analysis, reviewed evidence, replies, and change history) is then stored in local storage and restored on the same browser profile and device. **Stop saving** clears the local copy without erasing the active tab. This is not account sync or server-side storage. Browser storage is not encrypted by this application. Claude mode transmits the supplied message to the configured provider. Hosting and provider retention depend on their settings and policies.

| Component | Selection | Role |
| --- | --- | --- |
| Frontend | HTML, CSS, JavaScript | Capture, review, editing, copying, and replies |
| API | Python, FastAPI, Uvicorn | Request handling and local hosting |
| Validation | Pydantic, field rules | Structured output and evidence checks |
| Extraction | Local rules or Claude API | Candidate requirements and quotes |
| Tests | pytest, HTTPX | Route, extraction, and benchmark checks |
| Hosting | Render and Vercel examples | Optional deployment topology |

## Validation

At code commit `9296e0dd36e43416834b2b7cb82a9fcdc5a22f66`, GitHub Actions passed 75 backend tests on both Python 3.12 and Python 3.13, the browser extractor regression test, the mobile browser end-to-end smoke test, and the frontend accessibility contract test. The retained labelled benchmark also ran in CI. A separate 20-message exploratory corpus was executed in the same run; its output was 21 confirmed, 15 unclear, and 104 missing field classifications (140 total). These are status counts, not accuracy or correct-message counts. The exploratory run is unlabelled and must not be presented as a score. The older labelled benchmark results below belong to commit `0540e75d`, not this latest exploratory run:

| Metric | Result |
| --- | ---: |
| False-confirmed benchmark cases | 0/20 |
| Missing-field recall | 58/58 |
| Conflict recall | 10/10 |
| Benchmark label disagreements | 0 |

The same run reported zero false-positive conflicts. Mean local processing time was 0.94 ms on Python 3.12 and 1.43 ms on Python 3.13. These results cover a small curated dataset and the deterministic local extraction path; they are not production-wide accuracy claims and exclude HTTP, rendering, and live Claude calls. See [validation notes](user_testing_results.md) for definitions and limitations.

The latest validated code commit is `9296e0dd36e43416834b2b7cb82a9fcdc5a22f66`. Its GitHub Actions run completed successfully: all four jobs passed (75 backend tests on Python 3.12, 75 on Python 3.13, browser extractor regression plus accessibility contract checks, and mobile browser end-to-end smoke test). The 20-message exploratory runner also executed in both backend jobs. See [the exact successful workflow run](https://github.com/Mansi-rani/BriefReady/actions/runs/51385780530). This verifies the tested branch commit only; the branch remains an open draft pull request and is not merged into `main`. The live deployment must be checked separately.

## Frontend and accessibility improvements

The workspace now includes a keyboard skip link to the first workflow step, a visible focus outline when a workflow panel receives keyboard focus, and polite screen-reader announcements for the client-message character count, analysis progress label, and generated clarification questions. The new source-level accessibility contract test is part of CI (`frontend/test-accessibility.cjs`). The existing responsive layouts remain in place. These checks validate markup and CSS contracts; they do not replace a manual screen-reader or keyboard-only usability session.

## Usability testing status

A repeatable [usability test protocol](usability_test_protocol.md) is included for 3–5 first-time users. It provides a fictional client scenario, task-based observations, consent guidance, and a per-session record. **These sessions have not yet been conducted for this build.** The protocol is a plan, not evidence of completed participant testing. No participant count, time-saving figure, or usability outcome is claimed.

## Demonstration and deployment

The [illustrated walkthrough](briefready_walkthrough.mp4) shows the core workflow using local analysis results; it is not a live screen recording. The workspace code includes an optional **Save on this device** control. The frontend is available at [BriefReady on Vercel](https://briefready-puce-one.vercel.app), and the offline API is available at [the Render API](https://briefready-jrqq.onrender.com/docs). The deployed API's `/example` and `/analyse` endpoints were manually verified with HTTP 200 in local extraction mode. A live screen recording remains to be supplied by the project team. The Claude adapter was tested with simulated responses; a live provider call requires credentials and separate verification.

## Team responsibilities

The supplied Round 1 submission assigns AI and backend work to C M Mansi Rani and frontend and UI/UX work to S Sruthi. It describes shared responsibility for discovery, dataset annotation, integration testing, and documentation. The accessibility-focused frontend changes listed above are included in the shared working branch with coding assistance. The GitHub commits are recorded under the repository owner's account and are not presented as commits authored by Sruthi; she should review, test, and be prepared to explain the frontend behavior.

## Reproduction

Follow the [local setup guide](../README.md) to start the workspace and run the test suite. The benchmark can be rerun with `python -m tests.benchmark` from the `backend` directory.
