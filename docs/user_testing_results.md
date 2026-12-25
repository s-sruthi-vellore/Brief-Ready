# Validation notes

## Reproducible local benchmark

The repository includes a separately authored set of 20 labelled cases, with 10 ordinary and 10 adversarial or ambiguous requests. Run `python -m tests.benchmark` from `backend` to obtain current results. Labels list confirmed, unclear, and conflicting fields. Fields absent from the first two lists are considered missing.

False-confirmed rate is the proportion of cases with at least one confirmed field outside the expected confirmed set. Missing recall is the number of correctly predicted missing fields divided by labelled missing fields. Conflict recall is the number of correctly flagged conflicting fields divided by labelled conflicts. The script also reports false-positive conflicts and mean local processing time.

The benchmark covers the deterministic local extractor only. Its latency excludes HTTP, browser rendering, and provider calls. The small, curated dataset is useful for regression testing and does not establish production accuracy. Claude-mode performance and end-to-end latency require separate measurement with a configured provider.

## Verified CI results

At working-branch commit `e1609c6859c462e1e57a847a94cadce00d8dd68e`, GitHub Actions passed **75 backend tests on both Python 3.12 and Python 3.13**, plus the browser extractor regression test and mobile browser end-to-end smoke test. The exact successful run is [here](https://github.com/Mansi-rani/BriefReady/actions/runs/51384099323). The 20-message exploratory corpus also ran in both backend jobs and emitted 21 confirmed, 15 unclear, and 104 missing field classifications across 140 required-field slots. Those are output counts, not correctness scores; the corpus has no independent gold labels. On both runtimes, the 20-case benchmark reported 0 false-confirmed cases, 58/58 missing-field recall, 10/10 conflict recall, zero false-positive conflicts, and no confirmed/unclear/conflict label differences. Mean local processing time in that run was 0.94 ms on Python 3.12 and 1.43 ms on Python 3.13. The browser extractor regression test and mobile browser end-to-end smoke test also passed.

These results validate the deterministic local path and the simulated Claude adapter. They do not establish live Claude-provider accuracy, production-wide accuracy, or production-scale performance. Timing varies between runs. The benchmark is small and curated; new realistic and adversarial cases may expose gaps.

## Usability testing status

A repeatable usability test protocol is provided separately. **No participant usability sessions or measured time-saving study are claimed for this implementation.** Do not interpret the protocol as completed testing. If sessions are conducted later, record tasks, timings, errors, and feedback with consent before reporting aggregate results.

## Production and provider limitations

The default deployed configuration uses the deterministic local extractor. A live Claude provider call has not been independently verified with production credentials. Local processing time is not end-to-end latency: HTTP, browser rendering, and provider calls require separate measurements.

