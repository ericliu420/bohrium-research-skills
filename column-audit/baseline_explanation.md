# Reference, limits and controls

The oracle is a runnable public-input reference, not a claim that the unseen experiments can be reconstructed exactly. It predicts all external runs before seeing any deployed assay and binds repeated settings to one common action. The model and policy were written separately with access restricted to public calibration data. Their code contains neither stored test outputs nor the paper's calculated breakthrough times. The authors of this benchmark used holdout records for evaluation design and controls. This is not a claim of a preregistered study.

At a matched VOC, temperature and pressure, model.py finds the response integral and width. A Dubinin–Radushkevich filling model eliminates the apparent saturation scale via the measured reference moment. With a=(RT/E)^2, n=2 sqrt(−a ln(W/W0)), d=ln(F/F0), adsorption time is scaled by exp((n−1)d−a d²). This is an assumption about concentration scaling and uptake. The solver fits a lumped transfer number and evolves a discretized normalized column in retarded time. It transfers changes in predicted quantiles onto the measured reference. Three hold-up and expansion scenarios represent structural uncertainty. The calibration feed alone cannot identify the curvature of the true isotherm or exclude other rate laws.

policy.py perturbs front position, width and shape by low-discrepancy sampling. It screens trees by separate action gains, then searches coupled integer decisions. In its monotone surrogate the smallest sensor reading occurs at the longest reporting lag and lowest calibration corner. The largest occurs with no reporting lag and at the highest corner. Surrogate pooled means increase and utility is unimodal, so evaluating the extreme stops suffices during design. This approximation ignores irregular sampling, noise and missing observations between queries. Settlement in the verifier uses the original irregular time grid and checks every reachable branch with shared calibration. There is no guarantee of optimality or coverage.

## Measured ablations on the same revised verifier

| Inputs and policy | Reward |
| --- | ---: |
| Public transport model, two assays, stale-reading design | 0.869429 |
| Same forecasts, two assays, previous zero-lag design | 0.830542 |
| Same forecasts, fixed timer from predicted pool | 0.642103 |
| Published correlation curves, plug-in timer | 0.682330 |
| Independent similarity transfer, plug-in timer | 0.640440 |
| Inverse feed time scaling, plug-in timer | 0.083345 |
| Linear ramp, plug-in timer | 0.009322 |
| No answer | 0 |

The timer uses the last compliant tick of the predicted pool, with minimum tick nine for feasibility. Published correlations serve only as a separate scientific comparator. The study did not propose these timers. Under the 5% limit, worst-five utility rose from 0.7132 to 0.8752 with the latency-aware search. At 1% the mean fell slightly from 0.9077 to 0.9041. This is a retrospective comparison on a small sample. The assumptions and grader were developed with knowledge of this split. Only the public-input reference is executed as oracle.

The full-reward conditions are the nine Full targets and feasibility of all 52 trees in instruction.md. In a separate feasibility test we used within-setting means of withheld curves and hindsight admissible stops. For repeats, the first draw can separate two histories when their possible readings are disjoint even under lag. Otherwise the earlier timer is used for both. This admissible construction scored 1.0. It proves attainability under the contract but requires information unavailable in deployment. The public model cannot identify the exact feed dependence or run-to-run drift and misses several targets.
