# Explore Cambodia — Final research handover

## 1. Introduction and literature review

Travellers need recommendations they can act on within a destination, admission budget, and visit window. Explore Cambodia turns a natural-language request into a shortlist of attractions, accommodations, or food places, and can schedule visits and explain its suggestions using catalogue evidence. The research question was whether attraction-specific fine-tuning improves raw semantic ranking and whether those gains carry over to hybrid retrieval and the actual chatbot.

The project contributes a custom Cambodia tourism catalogue, two reviewed attraction training datasets, reproducible ranking comparisons on separately frozen query sets, and a working conversational system with grounding and constraint checks. Tourism research supplies context on personalized discovery and context-aware planning. SBERT and dense retrieval explain independently encoded queries and items, hybrid recommendation motivates combining signals, and RAG provides a framework for conditioning answers on retrieved evidence. These references contextualize the work. The saved project reports establish what the team implemented and measured. [Verified literature and metric references](research_references.md)

## 2. Dataset and preprocessing

The team assembled a workbook of **324 records** covering ten destinations. The three data sheets hold **146 attractions, 106 accommodations, and 72 food places**. The following counts describe the frozen workbook. [Saved catalogue statistics](../data/evaluation/dataset_statistics.json)

| Destination | Attractions | Accommodations | Food |
| --- | ---: | ---: | ---: |
| Battambang | 16 | 10 | 8 |
| Kampong Cham | 10 | 4 | 5 |
| Kampong Chhnang | 10 | 3 | 4 |
| Kampong Speu | 9 | 5 | 3 |
| Kampot | 16 | 12 | 8 |
| Kep | 10 | 8 | 5 |
| Koh Kong | 11 | 6 | 3 |
| Phnom Penh | 26 | 21 | 15 |
| Preah Sihanouk | 18 | 16 | 7 |
| Siem Reap | 20 | 21 | 14 |
| **Total** | **146** | **106** | **72** |

Workbook records organize venue descriptions, place types and locations. Attraction categories are Beach & Island, Entertainment & Recreation, Historical & Cultural, Landmark & Monument, Market & Shopping, Museum & Memorial, Nature & Ecotourism, and Religious & Pagoda. Attraction fields include stable IDs, district, coordinates, opening days and hours, estimated visit duration, admission by visitor type, ticket conditions, visitor signals, source and map URLs, verification status, and dates checked. Accommodation includes property type, setting, and room or bed price units. Food includes cuisine, meal service, dietary flags and listed price ranges and units. Source and verification fields document record-level provenance where supplied. The retained evidence does not establish a complete collection protocol or prove that every field was independently verified. [Workbook](../data/Cambodia_Tourism_Dataset_Updated_Final.xlsx) · [Catalogue loader](../src/tourism_chatbot/catalogue.py)

The loader maps workbook columns to typed records, trims text, validates web links, and preserves missing prices and other unknown values. Attraction embedding text is name, category, subcategory and description. Structured values support eligibility and scheduling. The full catalogue remains available to the relevant retrieval paths. Training, validation and test splits separate **requests and judgments**, with common eligible candidates per request. The catalogue was never partitioned into item-level train and test subsets.

Phase 4 used AI-assisted, workbook-derived training requests and relevance annotations, followed by manual review against catalogue evidence and predefined grades. The expanded phase preserved the initial 53 triplets and added 292. Its completed review workbook records decisions, notes, and reviewed overlap comparisons. The judged sets use grades 0, 1 and 2, with uncertain judgments stored as null. These judgments are workbook-based. No independent reviewer agreement or formal adjudication was established. Phase 4E and 4F also have completed manual checks of their saved assessments. Phase 5D.6 used a fresh rubric-based replay without a new human review. [Phase 4 preparation and review](../data/fine_tuning_preparation.md) · [Expanded dataset finalization](../data/evaluation/phase5d/finalized/finalization_report.md)

## 3. System architecture

1. **Scope and state.** Streamlit routes direct place and factual requests, identifies supported destinations, and carries compatible session preferences such as visitor type, destination, party size and section-specific interests across turns. Deterministic parsing and validation handle explicit constraints. Optional local Qwen can help interpret ambiguous intent.
2. **Retrieval and hybrid ranking.** The pinned Sentence Transformers `all-MiniLM-L6-v2` produces 384-dimensional vectors. The CPU index stores normalized catalogue embeddings. The query is embedded with the same encoder, so cosine similarity is the normalized dot product. Deterministic destination, activity, visitor, price, time and other rules govern eligibility where applicable. Evidence prioritization, prominence and category diversity help order some requests. The offline adapted hybrid shares underlying ranking components and uses frozen query-specific pools. Live response generation, state and planning have their own evaluations.
3. **Planning, links and explanations.** The itinerary planner uses listed opening intervals, admission rules and estimated visit durations. It separates known admission from other trip costs and schedules feasible stops within the requested window. It estimates transfer buffers using straight-line distance, starting at 20 minutes and adding five minutes per started 3 km beyond 4 km. Google Maps links lead to mapping services, and official source links support direct checking where available. The planner has no live traffic measurement. Optional local Qwen selects supported excerpts for already-ranked records, with deterministic workbook explanations available. The explanation step leaves ranking intact. [Architecture and setup](../README.md) · [Planner](../src/tourism_chatbot/recommendation/itinerary.py) · [Grounding implementation](../src/tourism_chatbot/chatbot/explanations.py)

## 4. Fine-tuning methodology

Both experiments started anew from the same original MiniLM revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`. Each approved triplet contains a query anchor, a supported positive and an unsuitable negative. Training minimizes `max(0, 0.20 - (cos(anchor, positive) - cos(anchor, negative)))`. The margin diagnostic checks whether the positive exceeds the negative by at least 0.20. Cosine is `(u · v) / (||u|| ||v||)`.

| Setting | Initial Phase 4C | Expanded Phase 5D.3 |
| --- | ---: | ---: |
| Approved triplets | 53 | 345 |
| Unique training queries | 40 | 332 |
| Distinct positive attractions | 53 | 146 |
| Epochs | 3 | 3 |
| Optimizer updates per epoch | 7 | 44 |
| Optimizer training time | 6.50 s | 30.93 s |
| Formal run including validation and saves | 25.01 s | 59.02 s |
| Selected epoch | 03 | 01 |

Both used AdamW at fixed learning rate 2e-5, weight decay 0.01, betas 0.9 and 0.999, epsilon 1e-8, four triplets per microbatch, two-step accumulation for up to eight triplets per update, and a 256-token limit. They used seed 20261125, deterministic PyTorch settings and an RTX 4060 Laptop GPU, with BF16 encoder autocast and FP32 loss, weights and optimizer moments. Example-count weighting handled the smaller final update. The original training script and expanded adapter preserve the exact histories and checkpoints. [Initial fine-tuning report](../data/evaluation/fine_tuning_report.md) · [Expanded training and validation report](../data/evaluation/phase5d/training_run/training_validation_report.md)

The pilot selected epoch 03 by raw validation NDCG@3 of 0.9601 on six common queries. The expanded study used hybrid validation NDCG@3 as its primary criterion, then Recall@3 and earlier epoch as tie-breakers. Epoch 01 scored approximately 0.76245, ahead of 0.74544 and 0.73575 for epochs 02 and 03 on the same validation set. Epoch 01 also had the best raw validation NDCG@3 among the expanded epochs. Training loss continued falling after epoch 01. Selection followed validation ranking. Held-out rankings were fixed before relevance scoring and held-out results played no part in checkpoint selection. [Initial and expanded tables](final_results_tables.md)

## 5. Experiments and results

Phase 4D evaluated keyword matching, original and initial fine-tuned raw similarity, and the corresponding two adapted hybrid arms. Phase 5D reused those configurations on a fresh query set and added expanded epoch 01 raw and hybrid. Precision@3, Recall@3, NDCG@3 and Hit Rate@3 use the common evaluable queries for each metric. Tables report coverage, training loss and margins, offline retrieval timing and backend service timing. [Report-ready results and formulas](final_results_tables.md)

On Phase 4D held-out queries, raw NDCG@3 rose from **0.7755 to 0.9213** with initial fine-tuning. The corresponding hybrid fell from **0.9534 to 0.8333**. Phase 5D fresh held-out hybrid NDCG@3 was **0.5901 original, 0.6013 initial, and 0.6688 expanded**. Expanded also led the hybrid arms on fresh validation. The query sets and evaluable subsets differ between phases. Report within-phase comparisons. [Phase 4D held-out report](../data/evaluation/final_recommendation_evaluation.md) · [Phase 5D held-out report](../data/evaluation/phase5d/heldout_evaluation/final_heldout_report.md)

Phase 4E audited relevance, completeness, grounding, edge cases and latency through the chatbot. Original and initial fine-tuned arms each had three supported Qwen-selected claims out of three audited. This denominator is small. Phase 4F improved direct venue lookup, ambiguous or unsupported scope handling, overnight schedules and island-snorkeling evidence checks. The final reviewed replay passed 10/10 core, 6/6 edge and 14/14 valid supplementary cases. RF02 relied on an incorrect assumption about Takeo coverage and was excluded via an addendum. Phase 5D.6 used these cases for a separate production integration replay. [Phase 4E report](../data/evaluation/rag_evaluation_report.md) · [Phase 4F report](../data/evaluation/reliability_improvement_report.md) · [Production replay](../data/evaluation/phase5d/production_integration/production_integration_report.md)

## 6. Discussion and production model selection

Initial raw fine-tuning improved ranking for requests such as worship across eras, where Nokor Bachey displaced an irrelevant riverside park. Triplet supervision plausibly sharpened distinctions between thematically similar records. That mechanism was not isolated experimentally. The initial hybrid still lost held-out ground, including the Koh Kong boardwalk case. Checkpoint selection prioritized raw validation, and changing semantic order also changes what the hybrid reranking receives. These are plausible contributors. The results do not establish the separate effect of each.

The expansion tested broader supervision and hybrid-primary checkpoint selection. It improved hybrid validation and held-out NDCG on Phase 5D, but initial raw still slightly outscored expanded raw on the fresh held-out set (0.6783 versus 0.6771). Training coverage, wording diversity, optimizer exposure and checkpoint selection changed together. The study cannot attribute the gains to training-set size alone.

**Production retains the original MiniLM.** In the actual chatbot, expanded passed 9/10 core cases versus 10/10 for original, with both passing 6/6 edges and 14/14 valid supplementary cases. On TE07, the same interpreted request and candidate pool reached both models. Original ranked Peam Krasaop Mangrove Boardwalk first. Expanded ranked it fourth and omitted both the elevated mangrove walk and lookout from its three displayed suggestions. Cold workload readiness also increased from 10.13 s to 11.03 s in the observed runs. Expanded epoch 01 remains available as an opt-in attraction encoder with a separate CPU index and original fallback. Accommodation and food use the original encoder because supervision and evaluation of the fine-tuned model concerned attractions. [Production evidence](../data/evaluation/phase5d/production_integration/production_integration_report.md) · [Demo and configuration](presentation_demo_guide.md)

## 7. Conclusion, limitations and future work

The project assembled a custom tourism catalogue and demonstrated that domain-specific fine-tuning can improve attraction ranking for the studied requests. Broader supervision and hybrid checkpoint selection coincided with better offline hybrid results. Actual chatbot regression identified a case that justified keeping the original production encoder.

The studies use small, English-language, workbook-derived query sets, AI-assisted preparation and limited manual-review evidence. They establish neither statistical significance nor participant satisfaction or generalization to unseen destinations. Static prices, hours and availability need confirmation. Coverage extends only to ten destinations, and transfer times are estimates. Future work can add larger independently graded samples, traveller studies, multilingual prompts, multiple seeds and controlled optimizer-update comparisons, and harder contrasts for fine-grained activity requests. Licensed attraction photos and external APIs for current hours, routes or availability would require separate data sourcing and evaluation.

## 8. Handover and reproducibility

Use the results tables for numerical transcription, the demo guide for figures and run instructions, and the references for literature and metric attribution. The locked workbook and model files remain local. The notebook loads saved results and performs CPU inference for the live examples. [Results tables](final_results_tables.md) · [Demo guide](presentation_demo_guide.md) · [References](research_references.md) · [Phase 5D.6 integrity manifest](../data/evaluation/phase5d/production_integration/integrity_manifest.json)

The handover checked 458 historical and Phase 5D.6 files against the saved SHA-256 inventories with zero discrepancies. Tables were transcribed from saved evidence. No experiment was rerun.

## 9. Application changes after the model experiments

The production default is original MiniLM. Expanded epoch 01 remains an optional attraction-only encoder. The app can fall back to original MiniLM if that checkpoint fails to load. The welcome screen loads before the models. Changing encoders clears the conversation and all trip context while preserving the Qwen setting. Optional Qwen assists interpretation and selects grounded workbook excerpts. The deterministic path remains available through the sidebar setting.

Phase 5H added total-stay and nightly budget clarification, separate nights and trip days, per-dish food alternatives, admission follow-ups that reuse the displayed attractions, and itinerary refinements for variety and daily workload. Overall budgets use known subtotals and conditional estimates. The welcome screen's **What can I ask?** panel offers editable examples and explains supported budget units and coverage. These application changes and their regression checks are separate from the frozen Phase 4D and Phase 5D held-out retrieval studies. [Phase 5H report](../data/evaluation/phase5h/completion_report.md) · [User question guide](user_question_guide.md) · [Final submission verification](final_submission_readiness.md)
