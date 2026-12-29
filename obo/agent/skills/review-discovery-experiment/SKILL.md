---
name: review-discovery-experiment
description: Review a Self-Improvement experiment in Evolution before recommending adoption, continued observation or restoration of a Discovery setting.
---

# Review a Discovery experiment

1. Read the active mandate and identify the study, affected operation and
   exact setting change. Explain which observed problem motivated it and
   which part of the problem the synthetic cases can measure.
2. Compare the two sets of scores. Count lost measurements, additional false
   positives and regressions. Treat unchanged inputs, ties and missing
   comparisons as insufficient support. A larger input alone proves only
   that more context fits. For an audit study, verify that the targeted
   case changed from Fail to Pass and that the candidate passed the control.
   The synthetic case tests a decision associated with the defect type.
   It cannot verify the original conversation or every claim in the reply.
3. For a discussion change, check the separate held-out results. Require
   higher accuracy and ten correct answers across both rounds. Check time
   and reported tokens per request. Flag a token increase over 50%.
   Flag a time increase only if it exceeds both 50% and 0.1 seconds.
   Missing token data leaves the comparison inconclusive. Retain the
   existing limit if validation is incomplete.
   For an approved eight to twelve turn trial, compare only requests where
   more history fit. Recommend reviewing adoption only after the trial ends
   with at least three fully rated requests per side, at least one earlier
   miss, all longer requests meeting their goals, complete time and token
   data and no regression. Explain that workloads can differ.
4. For a batch trial, inspect all four replays in Evolution → Experiments. Check exact
   grouping, requests saved and elapsed time. Check whether scheduled scans
   met their goals and whether a later rating reversed the rollout.
5. Open **Evolution → Progress → Live changes**. Match the trial number or
   setting and adoption time. Compare goals, corrections, recurrences, time
   and token use with the baseline. Check the workload and sample sizes.
   Keep unrated requests and missing usage unknown. Use **History → Live
   changes** to see the evidence when the status changed. For an adopted
   audit study, check its number and the later flagged requests. Follow a
   reopened investigation in Direction. Without later audits, recurrence
   remains unknown.

Report the strongest evidence for and against the change, the remaining
uncertainty and one next action. Preserve the current mandate and approvals.
