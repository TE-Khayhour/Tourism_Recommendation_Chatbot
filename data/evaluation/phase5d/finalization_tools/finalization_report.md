# Phase 5D.2 — Expanded Sentence-BERT dataset freeze

**26 November 2026 (Asia/Bangkok)**

The reviewed dataset is frozen and ready for the Phase 5D.3 data and
validation adapter. No training or held-out test scoring occurred.

## Workbook verification

The supplied completed review workbook matched the Phase 5D.1 draft on
all eight sheets and {{cells}} non-review cells, including IDs, evidence,
and draft grades. Record order and reviewer column alignment matched.
All 345 training rows and 40 evaluation queries had an Approve decision
and a note. Each training note names the positive and negative on its
row. Candidate notes were checked against the row grade, and quoted
international admission and visit estimates were checked where recorded.
All 39 overlap rows had Distinct decisions and explanatory notes.
There were no unresolved revisions, rejections, or alignment errors.

The supplied workbook records a manual review against the catalogue
and review criteria. Decisions and notes are preserved. Reviewer count,
reviewer independence, and inter-reviewer agreement are unestablished.

[Original draft](../phase5d1_manual_review_draft.xlsx) ·
[Completed review](../phase5d1_manual_review_draft_completed.xlsx)

## Frozen training and evaluation files

The 345 approved triplets represent 332 distinct requests. All 53
earlier triplets preserve their inputs and approval provenance, alongside
292 newly approved triplets. There are 146 unique positives and 102
unique negatives across 10 destinations and eight main categories.
Every negative is a distinct attraction in the positive's destination.
Each positive and negative text matches the production catalogue exactly.

| Split | Queries | Candidate rows | Grade 2 | Grade 1 | Grade 0 | Unjudged | Fully judged pools |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Validation | 20 | 292 | 40 | 6 | 244 | 2 | 18/20 |
| Held-out test | 20 | 292 | 37 | 11 | 241 | 3 | 19/20 |

All 584 candidate decisions were reviewed. The 579 numeric grades
match the drafts. The five Unjudged decisions remain JSON null. These
are annotation counts. All 146 attractions remain available for
retrieval. The split applies to requests and intent families, with
each evaluation query retaining its full destination pool.

[Approved triplets](train/approved_train_triplets.jsonl) ·
[Prepared rows](train/train_pairs.jsonl) ·
[Validation requests](validation/validation_queries.json) ·
[Validation grades](validation/reviewed_validation_labels.json) ·
[Coverage](dataset_statistics.json)

The test exports are in the heldout directory. Keep them, the completed
review workbook and cross-split notes outside training and optimization.
Isolation is procedural. Freeze the checkpoint, hybrid settings, and
rankings before scoring the held-out judgments.

## Repeated overlap screening

The finalized texts reproduced the Phase 5D.1 exact, lexical, and
pinned MiniLM similarity screen. It found no exact duplicates or
above-threshold cross-split matches. Nine within-training flags and
30 watch-list comparisons received Distinct decisions. Some topics
and candidates overlap. For example, the two Kampong Cham food-market
queries have different time limits and relevant sets. This remains
a limitation when interpreting validation and test results.
[Repeated overlap screen](overlap_screen_finalized.json)

## Proposed Phase 5D.3 experiment

Initialize a fresh original all-MiniLM-L6-v2 at revision
1110a243fdf4706b3f48f1d95db1a4f5529b4d41 with a fresh AdamW state.
Keep Phase 4C's cosine triplet loss, margin 0.20, fixed learning rate
2e-5, weight decay 0.01, microbatches of four, accumulation of two,
256-token limit, three epochs, seed 20261125, and CUDA BF16 encoder
with FP32 loss.

| Exposure | Phase 4C | Proposed Phase 5D.3 |
| --- | ---: | ---: |
| Examples per epoch | 53 | 345 |
| Microbatches per epoch | 14 | 87 |
| Optimizer updates per epoch | 7 | 44 |
| Updates over three epochs | 21 | 132 |

There are 43 full eight-example updates and one single-example update
per epoch. The larger run increases optimization exposure, so any
gain cannot be attributed to coverage alone.

Report original baselines and raw and adapted-hybrid validation
results for every epoch with identical eligible pools. Select by
highest **adapted-hybrid validation NDCG@3**, then adapted-hybrid
validation Recall@3, then earlier epoch. This changes Phase 4C's
raw-primary selection to match the new hybrid objective. Use common
evaluable queries for each metric. Log training loss, positive and
negative cosine, margin satisfaction, elapsed time, GPU memory, and
validation metrics and judgment coverage.

The export uses the historical triplet and judgment schemas. The
Phase 4C trainer still enforces its 53-example configuration.
Phase 5D.3 needs a dedicated adapter and new output and checkpoint
directories. Production retains the original encoder.
[Proposed configuration](training_configuration_proposed.json)

## Integrity

The verifier rechecked 313 protected files and every Phase 5D.1
manifest entry. The frozen workbook, previous checkpoints, production
source, and prior evaluation artifacts remain intact. The manifest
records both review workbook checksums and all finalized export hashes.
All work stayed local.
[SHA-256 integrity manifest](integrity_manifest.json)
