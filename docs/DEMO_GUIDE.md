# REVERSE · Five-minute presentation

Use REVERSE Demo.exe. Confirm the DEMO MODE banner and five fictional cases. Start with the question “When several histories fit incomplete evidence, which can we rule out, and what should we measure next?”

## 0:00–1:55 · Flight recorder gap

1. Double-click RV-003. In Reconstruction select East to see the missing observations, fitted line and pointwise interval. With all three inputs selected, click Run reconstruction.
2. Clear Radar B and run again. Open History. In Compare two runs choose the all-source and reduced runs as A and B. Click Compare. Point to the 251 removed readings and compare intervals. Close the comparison.
3. In Hypotheses → Compare, point to the equal posteriors near 43.24%. The two mechanisms receive the same prior and likelihood. The remaining 13.51% belongs to Other. These synthetic probabilities come from the saved hypothesis model. Changing the trajectory inputs does not recalibrate it.
4. Open Evidence Gaps. The power log has the greatest expected entropy reduction. Switch to Rank per cost. The transfer record moves ahead because it is cheaper.

## 1:55–3:05 · Compressor shutdown

Return to Investigations and double-click RV-005. Open Reconstruction. Keep ambient at 22 °C and click Fit thermal model. Scroll to the residuals. The model estimates the initial temperature, effective heating and cooling rates and a time constant near 83.24 seconds. The simulated value was 83.33 seconds.

Point to the local 95% interval. A residual is observed minus fitted temperature. A systematic pattern would challenge the model. The independent heater continues across the motor trip. One temperature curve cannot separate heat input, capacity and heat transfer.

## 3:05–4:40 · Warehouse entry

Open RV-004. Select Evidence Graph and inspect the contradiction. Open Timeline and compare the camera interval with the witness account. A coverage gap leaves the event unknown.

Go to Hypotheses → Travel feasibility. Keep the badge and camera events, 12 m route and common-clock assumption. Replace the maximum speed with 2, then 2.5, then 3 m/s. The possible 4–5 seconds are respectively disjoint from, partly inside and fully inside the allowed interval. At 3 m/s click Check and save constraints. In Reports click Refresh preview, Export PDF and select a new location. Show the saved 3 m/s assumption. Compatibility establishes no identity.

## 4:40–5:00 · Close

“We used inverse estimation, probability and interval reasoning to compare plausible past events. Each result depends on explicit assumptions.” Close the demo to reset it. Exported files remain on disk.

## Questions to expect

- **Why weight measurements?** Independent Gaussian errors justify inverse-variance weighting. Correlated readings require a dependence model.
- **Is 95% a probability that this history is true?** No. It describes interval coverage under repeated sampling and model assumptions. A pointwise band cannot certify a whole path.
- **Why can the result be indeterminate?** Only some allowed elapsed times support the trip. An independent timestamp could narrow the interval.
- **Can the system prove a cause?** No. Alternative mechanisms can generate the same observations. Review assumptions, missing evidence and model mismatch.
- **What could improve between 2026 and 2031?** Possible research includes independent replication and clock calibration in 2026–27, correlated measurement models in 2028–29 and prospective domain-specific validation in 2030–31. These are research possibilities, not delivery commitments.