---
name: evaluate-discovery
description: Evaluate Obo discovery quality, speed and repeatability when deciding whether to change a model, prompt or local filter.
---

# Evaluate a discovery change

State the decision and baseline. Record the provider, model, prompt version,
sample size and time window. Set the acceptable loss of useful discoveries
before comparing speed or cost. Flag any threshold the user hasn't set.

1. Check **Metrics → Performance** for throughput, median and p95 duration,
   estimated backlog time, quota failures and reported tokens per exchange.
   Report the coverage of token data. A MiniLM threshold is a reason to run
   a comparison, never evidence that a switch will help.
2. Compare both versions on the same labelled exchanges. Include cases with
   no expected finding, related requests in one conversation and similar
   requests that should stay separate. Keep the answer key out of the prompt.
   Use existing results first. Obtain approval before spending model credits
   or sharing additional conversation excerpts.
3. Count a match only when the category and supporting exchanges agree.
   Report precision (matches / predictions) and recall (matches / expected)
   with counts. Flag missed cases, false merges and duplicate drafts. Review
   proposed skills for a usable trigger, steps and a way to check the result.
4. Repeat the same input, reverse the order and vary batch boundaries.
   Compare the groups of citations across runs. Report missing comparisons
   as unknown. A consistently empty result can still miss every useful case.

Return a baseline and candidate table, the evidence for keeping, testing or
switching, and one representative regression. Verify the recommendation on
held-out cases. For a filter, include discoveries lost on exchanges it skipped.
