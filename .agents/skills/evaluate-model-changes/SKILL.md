---
name: evaluate-model-changes
description: Use when deciding whether to replace or augment a model based on measurable performance, quality and repeatability.
---
1. Identify the current approach, candidate and decision criteria. Check for existing benchmarks and agreed thresholds.
2. Measure baseline latency, throughput, backlog and resource consumption. Distinguish measured costs from estimates and unavailable data.
3. Define thresholds that trigger evaluation and separate acceptance criteria for adoption.
4. Prepare a human-reviewed dataset containing representative positive and negative cases with expected outcomes.
5. Run both approaches repeatedly on identical inputs under comparable conditions. Record model versions, settings and run counts.
6. Compare precision, recall, classification accuracy, repeatability, regressions and resource use. Explain uncertainty and trade-offs.
7. Recommend retaining the baseline, collecting more evidence or adopting the candidate according to the acceptance criteria.

Expected output: A comparison table, threshold results, limitations and a justified recommendation.

Verification: Confirm that both approaches used the same reviewed cases, repeated runs support the consistency assessment and every adoption criterion has evidence. Flag missing measurements before recommending a switch.