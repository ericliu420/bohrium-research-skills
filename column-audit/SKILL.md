---
name: column-audit
description: Build and test a reproducible inverse fixed-bed separation problem using only original synthetic measurements. Use when preparing or revising the column competition case.
---
# Column audit
1. Specify cell inventories, flow units, finite-pulse boundaries and sensor location before simulating. Keep the hidden mechanism and generation parameters out of the student image.
2. Use a tagged synthetic calibration, single-solute runs and competitive displacement runs. Preserve their noise model and seed outside the public image. Provide a second mechanism worth testing. Never describe simulated samples as measured laboratory evidence.
3. Fit only public time histories. Compare independent numerical implementations and evaluate a new pulse, the unmeasured bed inventory and actual collected amount. Optimise a fixed policy across perturbations without observing the realised scenario.
4. Independently recompute the physical performance, including both solutes, and test the effect of using the detector in place of the bed outlet. Publish every target tolerance, weight, normalisation and infeasibility rule in the instructions.
5. Isolate the solver from the verifier. Check an empty submission, corrupt and non-finite inputs, several plausible partial solutions, a valid reference, material closure and an independent numerical refinement. Record inputs, versions, tool results and hashes. Do not transfer any local result to the cloud evidence field.
6. Require verified author details, an immutable custom image, a fresh cloud oracle and nop, and a single-version private dataset before external release.
