# Final results tables

## Metric definitions

For a query, let H be the number of top-K results with grade 1 or 2, and R the number of relevant candidates in the eligible pool. Grade 2 denotes direct relevance, grade 1 partial relevance, and grade 0 irrelevance. Null denotes unjudged.

| Metric | Formula |
| --- | --- |
| Precision@K | `H / K` |
| Recall@K | `H / R` |
| Hit Rate@K | Mean of `1 if H > 0 else 0` across evaluable queries |
| NDCG@K | `DCG@K / IDCG@K`, where `DCG@K = sum((2^grade_i - 1) / log2(i + 1))` for ranks 1 through K and IDCG sorts the eligible pool by grade |
| Maximum Precision@K | `min(K, R) / K`, or a bound if R is uncertain |
| Judgment coverage | `judged eligible candidates / all eligible candidates` |

Precision keeps K fixed for short lists. An unjudged top-K result excludes the query from Precision and Hit Rate. Recall and NDCG require full pool judgments and at least one relevant candidate. Macro means use the common evaluable queries across arms for each metric. All studies here use K = 3. [Academic metric sources](research_references.md#ranking-metrics)

## Phase 4D held-out retrieval

10 queries, with 9 common evaluable queries for each metric. Candidate judgments covered 131/135 (97.04%). TE09 was excluded for all metrics.

| Arm | Configuration | Precision@3 | Recall@3 | NDCG@3 | Hit Rate@3 | Warm median, ms | Warm p95, ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A | Keyword overlap | 0.3333 | 0.7407 | 0.7116 | 0.8889 | 0.21 | 0.50 |
| B | Original raw | 0.3333 | 0.8148 | 0.7755 | 1.0000 | 16.51 | 21.96 |
| C | Initial epoch 03 raw | 0.4074 | 0.9074 | 0.9213 | 1.0000 | 14.61 | 19.80 |
| D | Original adapted hybrid | 0.4074 | 0.9074 | 0.9534 | 1.0000 | 14.19 | 23.71 |
| E | Initial epoch 03 adapted hybrid | 0.3704 | 0.7963 | 0.8333 | 0.8889 | 13.56 | 18.27 |

[Saved results and timing](../data/evaluation/phase4d/summary.csv)

## Phase 5D held-out retrieval

20 fresh queries. Precision and Hit Rate used all 20. Recall and NDCG used 19. Candidate judgments covered 289/292 (98.97%) and every top-three result had a judgment.

| Arm | Configuration | Precision@3 | Recall@3 | NDCG@3 | Hit Rate@3 | Warm median, ms | Warm p95, ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A | Keyword overlap | 0.4333 | 0.5614 | 0.5156 | 0.8000 | 0.26 | 0.53 |
| B | Original raw | 0.4167 | 0.5614 | 0.5166 | 0.8000 | 11.10 | 12.73 |
| C | Initial epoch 03 raw | 0.5333 | 0.6974 | 0.6783 | 0.8500 | 11.10 | 14.30 |
| D | Original adapted hybrid | 0.4500 | 0.6009 | 0.5901 | 0.8500 | 10.30 | 12.05 |
| E | Initial epoch 03 adapted hybrid | 0.4500 | 0.6009 | 0.6013 | 0.8000 | 10.36 | 12.89 |
| F | Expanded epoch 01 raw | 0.5167 | 0.6754 | 0.6771 | 0.9000 | 10.97 | 12.38 |
| G | Expanded epoch 01 adapted hybrid | 0.4833 | 0.6316 | 0.6688 | 0.8500 | 10.32 | 12.06 |

[Saved results and timing](../data/evaluation/phase5d/heldout_evaluation/summary.csv)

On Phase 5D held-out queries, hybrid NDCG@3 was **0.5901 (original), 0.6013 (initial), and 0.6688 (expanded)**. The expanded hybrid led the hybrid arms. Initial raw had the highest overall NDCG@3 (0.6783). Warm timings are offline rank-call measurements, with 100 samples per arm in Phase 4D and 200 in Phase 5D. Interpret both benchmarks within their respective query sets.

For query-level ranked IDs, relevant candidate counts, precision ceilings and missing-judgment decisions, use the saved evaluations. [Phase 4D per-query results](../data/evaluation/phase4d/final_test_evaluation.json) · [Phase 5D per-query results](../data/evaluation/phase5d/heldout_evaluation/heldout_evaluation.json)

## Initial Phase 4C validation

Ten validation queries. Precision and Hit Rate used eight common queries. Recall and NDCG used six. Selected epoch 03 by raw NDCG@3.

| Arm | Precision@3 | Recall@3 | NDCG@3 | Hit Rate@3 |
| --- | --- | --- | --- | --- |
| A | 0.4583 | 1.0000 | 0.8358 | 1.0000 |
| B | 0.3750 | 0.9167 | 0.8975 | 0.8750 |
| D | 0.4167 | 0.9167 | 0.9035 | 1.0000 |
| C1 | 0.3750 | 0.9167 | 0.9035 | 0.8750 |
| E1 | 0.4167 | 0.9167 | 0.9095 | 1.0000 |
| C2 | 0.4583 | 1.0000 | 0.8926 | 1.0000 |
| E2 | 0.4583 | 1.0000 | 0.8986 | 1.0000 |
| C3 | 0.4583 | 1.0000 | 0.9601 | 1.0000 |
| E3 | 0.4583 | 1.0000 | 0.9046 | 1.0000 |

[Saved validation metrics](../data/evaluation/phase4c/validation_comparison.json)

## Expanded Phase 5D.3 validation

Twenty fresh validation queries. All four metrics used 18 common queries. F and G suffixes denote expanded epochs. Selected epoch 01 by hybrid NDCG@3.

| Arm | Precision@3 | Recall@3 | NDCG@3 | Hit Rate@3 |
| --- | --- | --- | --- | --- |
| A | 0.3519 | 0.5000 | 0.4858 | 0.7222 |
| B | 0.4259 | 0.6204 | 0.6104 | 0.8333 |
| C | 0.6296 | 0.8611 | 0.8216 | 1.0000 |
| D | 0.4444 | 0.6204 | 0.5877 | 0.8333 |
| E | 0.5370 | 0.7407 | 0.7420 | 0.9444 |
| F1 | 0.5556 | 0.7870 | 0.8132 | 1.0000 |
| G1 | 0.5556 | 0.7639 | 0.7624 | 0.9444 |
| F2 | 0.5370 | 0.7593 | 0.8016 | 1.0000 |
| G2 | 0.5370 | 0.7454 | 0.7454 | 0.9444 |
| F3 | 0.5370 | 0.7593 | 0.8016 | 1.0000 |
| G3 | 0.5370 | 0.7454 | 0.7357 | 0.9444 |

[Saved validation metrics](../data/evaluation/phase5d/training_run/validation_comparison.json)

The stored expanded epoch 01 hybrid validation NDCG@3 is 0.7624498569. Direct rounding to four decimal places gives 0.7624. Checkpoint selection used the saved full-precision value.

## Training diagnostics

Online loss was recorded during optimization. Cosines and margin satisfaction are post-epoch FP32 measurements on the approved training triplets. The gap is mean positive cosine minus mean negative cosine.

| Run | Epoch | Online loss | Positive cosine | Negative cosine | Cosine gap | Margin satisfied |
| --- | --- | --- | --- | --- | --- | --- |
| Pilot | 1 | 0.05727 | 0.5296 | 0.2772 | 0.2525 | 77.36% |
| Pilot | 2 | 0.01622 | 0.5520 | 0.2238 | 0.3282 | 92.45% |
| Pilot | 3 | 0.00448 | 0.5582 | 0.1832 | 0.3750 | 100.00% |
| Expanded | 1 | 0.04320 | 0.5613 | 0.1971 | 0.3642 | 87.25% |
| Expanded | 2 | 0.01006 | 0.5611 | 0.1592 | 0.4019 | 96.52% |
| Expanded | 3 | 0.00202 | 0.5654 | 0.1470 | 0.4185 | 99.71% |

| Run | Optimizer time, s | Formal run incl. validation and saves, s | Total updates |
| --- | --- | --- | --- |
| Pilot | 6.50 | 25.01 | 21 |
| Expanded | 30.93 | 59.02 | 132 |

[Pilot history](../data/evaluation/phase4c/training_history.json) · [Expanded history](../data/evaluation/phase5d/training_run/training_history.json)

## Chatbot and grounding checks

Phase 4E original versus initial epoch 03 scored 5/10 versus 4/10 complete and accurate core answers, 1/6 edge cases each, and 3/3 supported Qwen-selected claims per arm. Backend service median was 22.89 versus 22.35 ms and p95 was 2,122.00 versus 2,077.70 ms. Phase 4F software improvements raised the original to 10/10 core and 6/6 edge cases. Valid supplementary passes rose from 6/14 to 14/14 after excluding invalid RF02. Phase 4F's human confirmation covers the historical replay. [Phase 4E report](../data/evaluation/rag_evaluation_report.md) · [Phase 4F report](../data/evaluation/reliability_improvement_report.md) · [RF02 addendum](../data/evaluation/phase4f/evaluation_addendum.md)

Phase 5D.6 was a separate paired replay through the application. Backend timing includes renderer capture and excludes browser, network and user time. Retrieval timing covers 16 active turns per mode. Both modes have 31 backend timings and one cold readiness measurement.

| Mode | Core complete and accurate | Edges | Supplementary | Supported core claims | Exact Qwen excerpts | Retrieval median / p95, ms | Backend median / p95, ms | Cold readiness, s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| original | 10/10 | 6/6 | 14/14 | 372/372 | 2/2 | 15.52 / 20.58 | 18.20 / 1961.13 | 10.13 |
| expanded-epoch-01 | 9/10 | 6/6 | 14/14 | 359/359 | 3/3 | 15.30 / 21.02 | 20.20 / 1959.45 | 11.03 |

[Saved chatbot comparison](../data/evaluation/phase5d/production_integration/chatbot_comparison.json)
