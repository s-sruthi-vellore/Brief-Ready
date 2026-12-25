# Round 2 / Round 3 proof matrix

This matrix distinguishes implemented code from evidence that still requires a real provider, participant, or screen recording. Do not mark pending items complete without the linked evidence.

| Plan item | Implementation / evidence | Current status | Remaining proof |
| --- | --- | --- | --- |
| Five earlier reliability fixes | Regression tests in `backend/tests/test_extraction.py`; corrected negation, bare launch-date reply, INR-suffix budget and first-person content ownership; `docs/user_testing_results.md` no longer claims an unrun study. | Code fixes are in the branch. Latest commit `e1609c6` passed all four CI jobs: 75 backend tests on each of Python 3.12 and 3.13, browser extractor regression, and mobile browser end-to-end smoke test. [Verified run](https://github.com/Mansi-rani/BriefReady/actions/runs/51384099323). | Latest branch CI is green. Manually try the five reported examples in the deployed build after deployment; the working branch is still not merged into main. |
| Real LLM extraction | Existing `ClaudeExtractor` uses the Anthropic SDK. Configure `EXTRACTION_MODE=claude`, `ANTHROPIC_API_KEY`, and `CLAUDE_MODEL`. | Integration code exists. A conservative 1,024-token output limit and 25-call per-process cap are now configurable. | Add the key only as a private deployment environment secret; verify one real provider request. Set a provider-side spend ceiling and platform rate limit. The in-process cap is not a global billing cap and resets when the process restarts. |
| 20 new messy messages | `backend/tests/exploratory_messages_20.json` and `backend/tests/exploratory_benchmark.py`; includes Hinglish, negations, uncertainty, fragments and casual replies. | Corpus and CI runner added. Latest CI executed all 20 cases on both Python versions; each run emitted 21 confirmed, 15 unclear, and 104 missing field classifications (140 total). This is an unlabelled exploratory smoke test, not a gold-labelled accuracy benchmark. [Run logs](https://github.com/Mansi-rani/BriefReady/actions/runs/51384099323). | Review the emitted per-case classifications, record misses, then create separately reviewed gold labels before reporting accuracy. |
| Five-user usability test | `docs/usability_test_protocol.md` contains scenario, tasks, consent guidance and session form. | Protocol ready; no sessions claimed. | Conduct five genuine sessions, obtain recording consent where applicable, fill five records, fix observed problems and rerun CI. |
| Screen recording and proof table | This file maps each plan item to its evidence. Existing `docs/briefready_walkthrough.mp4` is an illustrated walkthrough, not a live screen recording. | Proof matrix added; live recording pending. | Record the deployed workflow: enter request, inspect evidence/statuses, copy questions, reply, show change history, and demonstrate opt-in save/restore. Link the actual recording here. |
| Frontend and UI/UX accessibility | `frontend/index.html` adds a keyboard skip link, screen-reader announcements for the character count, analysis progress and generated questions; `frontend/styles.css` adds visible focus treatment for workflow panels; `frontend/test-accessibility.cjs` checks these contracts in CI. | Implemented on `improve/round2-95`; all four jobs passed at code commit `9296e0d`, including the new accessibility check. [Verified run](https://github.com/Mansi-rani/BriefReady/actions/runs/51385780530). | Sruthi should manually review the flow using keyboard navigation and available assistive technology, record any findings, and be ready to explain the UI decisions. These commits are under the repository owner's account and are not attributed to Sruthi. |

## Team contribution record

| Team member | Agreed area | Evidence to add |
| --- | --- | --- |
| C M Mansi Rani | Team lead; AI and backend | Link genuine commits for extraction, evidence audit, API/provider safety and tests; explain one backend flow. |
| S Sruthi | Frontend and UI/UX | Review and test the accessibility improvements in the shared branch; record genuine feedback or changes she personally makes, and explain one frontend flow. Do not attribute commits authored by the repository owner to her. |
| Both | Discovery, dataset annotation, integration testing and documentation | Link the shared review/annotation record and integration test evidence. |

## Current provider safety note

Never commit `ANTHROPIC_API_KEY`, place it in frontend JavaScript, or paste it into a public issue or chat. The process-local call cap is a secondary guard only. A production-grade global cap requires a shared rate-limit store or gateway plus provider-side spending controls.
