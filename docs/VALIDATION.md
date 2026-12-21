# Scientific validation plan

The baseline runner uses a 120 s protocol. The original 30 s randomized-motion proposal below remains separate and unexecuted. The following values are proposed test fixtures and gates for synthetic research only. Freeze them before evaluation. Record changes as new protocol versions.

## Controlled experiment

1. In an evaluator-only directory sample initial east and north positions uniformly in ±500 m, altitude 900–1100 m, east velocity 60–80 m/s, north velocity ±10 m/s and vertical velocity −6 to −2 m/s. Use independent uniform draws. Generate a 30 s steady descent at 1 Hz including endpoints. Check positive altitude and constant velocity independently by finite differences.
2. Use an independent analytic generator and retain exact parameters and dense 0.25 s reference positions separately. Sample scalar channels, add independent zero-mean Gaussian errors with known standard deviations 2, 2 and 3 m respectively. Randomly drop each scalar with probability 0.2. Preserve a clean control.
3. Split development and held-out seed lists before tuning. Separate streams for motion, noise and masking. Store generator version, full seeds and truth only with the evaluator. Export allowlisted measurements under opaque IDs without filenames encoding the scenario.
4. Run in a restricted working directory with no access to evaluator data, generator or truth files. Verify the boundary with denied-read tests and schema checks. Changing hidden metadata with identical measurements must leave fit output unchanged.
5. Seal predictions, diagnostics, statuses and input digests before joining truth. Score all trials, including counts and reasons for refusals. Never tune against held-out results. A revised method needs fresh held-out draws.

## Proposed decisions

Reject invalid inputs before solving. Return insufficient evidence for deficient rank, no residual degrees of freedom or any velocity 95% half-width above 1 m/s. The latter is a synthetic precision target chosen to distinguish changes of several m/s. Sweep 0.5 and 2 m/s in development. Flag model mismatch for upper-tail chi-square probability below 0.01. Keep raw diagnostic estimates for evaluation where computable. Suppress accepted paths on failure. Distinguish numerical failure from scientific insufficiency.

| Test | Expected outcome |
|---|---|
| Exact well-spaced data, positive declared sigma | absolute error below 1e-8 m and 1e-8 m/s on the stated fixture |
| One altitude time or all north rows absent | rank deficiency, no complete path |
| Times compressed into 0.01 s with ordinary noise | precision gate fails despite possible full rank |
| Duplicate import, conflicting duplicate, negative sigma | unchanged weight, unresolved issue, invalid row respectively |
| Shared sensor bias or drifting clock | baseline rejects declared dependence, stress test hidden errors for undercoverage |
| Sustained 1 m/s² east acceleration over 30 s | test residual mismatch detection against steady controls |
| Contiguous central gap or missing extreme readings | score gap separately and report selection bias |
| Later posterior and information gain | compare to analytic small discrete cases, including identical likelihoods and zero gain |

## Metrics and gates

For error vectors at K common grid times calculate spatial RMSE as sqrt(sum of squared Euclidean norms / K) and mean Euclidean distance separately. Per axis report MAE as mean absolute error, signed bias and RMSE. Score within the joint observed time range and label any extrapolation separately. Report each parameter error in its own units and compare against a constant-position baseline on identical time grids.

Run 2,000 independent nominal trials. For each parameter count intervals containing truth divided by computable full-rank trials before residual filtering. Report Wilson intervals, mean width, accepted-only coverage and abstention rates separately. Proposed regression gates are 93–97% marginal coverage per parameter, at least 95% nominal acceptance, lower aggregate spatial RMSE than the stationary baseline and 100% abstention on structurally deficient fixtures. For 200 accelerated trials target at least 95% mismatch flags. Investigate failures and Monte Carlo variability before changing gates. These thresholds establish no operational guarantees.

Measure wall time by stage, peak memory, cold launch and median and p95 over 30 warm repetitions. Record CPU, RAM, OS build, package versions, BLAS threads and case size. No speed target until baseline measurement.

## Continuous testing

Unit-test conversions, rank, analytic limits and interval propagation. Test row permutation, time-origin shifts with transformed intercepts and consistent unit changes. Integration tests cover rollback, migration, review history, graph cycles, plot-to-source navigation and report replay. Use small deterministic fixtures per change and the held-out suite at milestones. Later track text precision and recall against annotated spans, chronology violations, posterior calibration, rendering alignment and offline packaging on clean Windows machines.

