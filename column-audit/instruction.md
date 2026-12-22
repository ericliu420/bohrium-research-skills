# When should the fraction collector switch?

A fixed-bed unit removes an ester from supercritical carbon dioxide. How much clean service can a collector retain when the feed changes and breakthrough is uncertain? A timer calibrated at one feed can waste bed capacity or contaminate the collected fraction. Forecast the entire breakthrough front at other feed rates and design a causal diversion rule for two pooled-quality specifications, with only two delayed assays per run. Predict the response before seeing either assay. A usable rule must take the same initial action on nominally identical experiments even when the observed fronts differ.

This is offline retrospective analysis. The concentration histories are real experiments. The diversion contract, timing, assay errors and utility below are benchmark assumptions. Do not use the policy to operate equipment.

## Experiment and deployment split

All inputs are in `/app/data/`. Read the CSV headers and ATTRIBUTION.md. Ushiki and Imai (2026), Mendeley Data 10.17632/mwd734n3zv.1, CC BY 4.0, measured ethyl acetate (EA) and butyl acetate (BA) in **separate** activated-carbon experiments. The target y is their normalized outlet concentration C_b(L,t)/C_b,0. The time variable is already corrected for dead time. Do not subtract that correction again.

* calibration.csv has 5,437 observations across 14 runs at a liquid feed setting of 0.018 cm³/min. Use these data, column.csv and settings.csv to develop your own transfer model. Only these files may be used as experimental data. The image supplies Python, NumPy and SciPy.
* settings.csv lists the deployment conditions for the 29 external runs at 0.006, 0.012, 0.024 or 0.030 cm³/min. Their times, responses, calculated curves and fitted diffusivities are withheld. Every test VOC/temperature/pressure combination has a corresponding calibration. The liquid pump setting at 278 K is distinct from the carrier flow. The inlet concentration column refers to the reference 0.018 setting only. W0 and E are equilibrium parameters from the study. No equation or transport mechanism is imposed. A single feed cannot identify an unrestricted isotherm. Decide which aspects of the reference retention, front spreading and asymmetry can transfer.
* Group test rows by (VOC,T_K,P_MPa,feed_cm3_min). Key each group by its smallest run ID. Three settings have two observations each, so submit 26 forecasts. Group R23 includes R24, R25 includes R26 and R27 includes R28. A group uses one forecast and one pair of decision trees for all its runs. No run number or acquisition date is an experimental covariate.

## Forecast contract

One tick is 0.05 min. Submit a nondecreasing curve f on ticks 0 through 320, bounded by [0,1], with first value 0 and last value 1. Use linear interpolation between ticks. For scoring, each measured record is projected to a nondecreasing series by equal-point-weight least squares isotonic regression on the original response, then clipped to [0,1]. Linearly interpolate on corrected time onto the same grid, using 1 strictly beyond the final sample. Set the two grid endpoints to 0 and 1. Call this retrospective forecast target y. It is never used to generate assay readings or pooled contamination. This convention defines a finite horizon, filters small reversals, and keeps the observation schedule private.

Let t_p(v) be the first time in minutes that the interpolated grid curve reaches p. Write W(v) = t_0.95(v) − t_0.05(v). Define A(v) as the trapezoidal integral of 1−v over 0 to 16 min. At fixed VOC, temperature and pressure, pumped volume times normalized retention gives a useful liquid-equivalent deficit index F A(v), where F is the pump setting. This index includes any residual hold-up. It is not an equilibrium adsorption measurement. The finite change in log index divided by log feed ratio measures how strongly retention departs from inverse-feed scaling. With common calibration anchor the error in this elasticity reduces to the fourth loss below.

For each test run compute four losses from f and y.

1. Front displacement = 0.05 times sum of |f_i − y_i| over the 321 ticks, divided by t_0.50(y). This integrates the absolute differences on the grid.
2. Onset = |t_0.05(f)/t_0.05(y) − 1|.
3. Width = |W(f)/W(y) − 1|.
4. Inventory elasticity = |ln(A(f)/A(y)) / ln(F/0.018)|. F in cm³/min.

## Delayed two-assay decision

The outlet from tick zero until diversion is collected at constant carrier throughput for this replay. Switching has no influence on the upstream record. For each of two limits L = 0.01 and 0.05 on the pooled concentration ratio, prescribe one binary decision tree. Assay readout and actuation require four ticks. Quality settlement and sensor observations use separate channels. Both start from each external run's original measured pairs (time in minutes, normalized concentration), including small decreases and values above one.

* Settlement only. Let c(t) interpolate the raw samples linearly without clipping. After the final measurement use c=1. At stop k, B(k) is the exact piecewise-linear area under c from zero to k/20 minutes divided by k/20. Integrate at the original knots, including the partial interval at the boundary. Use double precision for the area and comparisons to L. Do not use y or an average over sample count here.
* Causal observation. During the run a fixed unknown reporting lag r is 0, 1 or 2 ticks, in addition to the four ticks required for a decision. At query i, use only the latest recorded sample with corrected time at most max(0,i−r)/20 min. The first sample is at zero. Retain the last available reading even if the record ends. Convert its raw normalized concentration to integer parts per million of the inlet ratio X, multiplying by 1,000,000 and rounding the decimal value to nearest integer, half up. This is a numerical convention, unrelated to gas volume fractions. Each readout is gX+d in those same units, without further rounding or clipping.
* One unknown gain g in [0.94,1.06] and offset d in [−6000,6000] remain fixed within a run along with r. Take the worst case over all three lags and the entire continuous gain-offset box. Threshold inequalities here are exact, with equality on the high branch. The grader replays your fixed tree. No online instrument is required.

An action is [a,b,h,j,e,m,l], seven integers. Draw the first sample at tick a. If the reading is at least 1000h, divert at e and skip the second sample. Otherwise draw at b. If that reading is at least 1000j, divert at m. Otherwise divert at l. Equality triggers the high branch. Enforce all constraints

    1 <= a,   a+4 <= b,   a+4 <= e <= m <= l <= 320,
    b+4 <= m,   10 <= h <= 600,   10 <= j <= 600.

A fixed timer can be represented by e=m=l. The assay times and thresholds are part of the design. Each specification is a separate operating contract. Optimise the following retrospective utility. The hindsight feasible duration K is the largest integer k in [1,320] with B(k) <= L. K exists for every scored run. At the realised stop k, the utility is

    min(k/K, 1) exp(−max(0, B(k)/L − 1)).

Early diversion loses productive time. Late diversion loses value continuously with relative excess contamination. For each run and limit, the score uses the **minimum** utility over all allowed triples (r,g,d). Optimise both typical performance and difficult settings without future information. Your trees may hedge against model uncertainty independently of your best point predictions.

## Output and scoring

Write one UTF-8 JSON object to /app/output/answer.json (regular file, at most 1,048,576 bytes). Its 26 keys are R15 through R43 excluding R24, R26 and R28. Each value is an object with exactly these two fields

* "curve" holds the 321 numeric f values, in tick order.
* "trees" holds two seven-integer arrays in order L=0.01 then L=0.05. For example [[16,20,30,70,20,24,30],[17,22,40,90,21,26,34]] illustrates the shape only.

No duplicate keys, extra fields, booleans as numbers, NaN or infinities. Use integer JSON literals for actions. A missing file, a malformed schema, an invalid forecast or a noninteger action field makes the entire response invalid and scores zero. A well-formed seven-integer tree that violates any timing, order or threshold inequality instead earns zero utility for its own setting and limit, including all repeats. Its forecast and all other trees remain scored. Such a tree is never dropped from any average. No code, descriptions or self-reported metrics are graded. Valid numerical errors receive graduated credit.

First average each loss and each robust utility within a group. Give each of the 26 settings equal weight. "Worst five" is the arithmetic mean of the five largest group losses or five smallest group utilities, separately for the quantity in that row. For a row value v, define a credit c using Full F and Knee D below.

* At least as good as F gives c=1. Lower is better for losses, higher for utilities.
* Between F and D use c=0.1 + 0.9 (v−D)/(F−D).
* Worse than D use c=0.1 (D/v)² for losses and c=0.1 (v/D)² for utilities.

Each row earns its weight times c. Multiply both rows for each utility limit by the fraction of the 26 trees at that limit satisfying all inequalities. Thus no invalid policy can receive full reward even if a tail average is otherwise excellent. Sum the points and divide by 100. Full reward requires meeting all nine Full targets with all actions feasible.

| Statistic | Weight | Full | Knee |
| --- | ---: | ---: | ---: |
| Mean front displacement | 16 | 0.025 | 0.15 |
| Mean onset loss | 10 | 0.045 | 0.20 |
| Mean width loss | 10 | 0.15 | 0.45 |
| Mean inventory elasticity loss | 14 | 0.045 | 0.22 |
| Worst five front displacements | 10 | 0.05 | 0.22 |
| Mean robust utility at L=0.01 | 12 | 0.965 | 0.70 |
| Worst five utilities at L=0.01 | 8 | 0.90 | 0.45 |
| Mean robust utility at L=0.05 | 12 | 0.965 | 0.70 |
| Worst five utilities at L=0.05 | 8 | 0.90 | 0.45 |

The anchors are decision targets for this benchmark, not confidence limits. A perfect classification of the reference settings alone is insufficient. The scientific question is whether a transferable model and sparse feedback can maintain service when the adsorption front changes with feed.
