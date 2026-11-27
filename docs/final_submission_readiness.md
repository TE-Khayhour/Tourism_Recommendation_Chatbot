# Phase 5G final submission readiness

Verified on 27 November 2026. The submission candidate is ready for team approval on the verified Windows reference environment. The code checkout needs the private workbook to run and additional private artifacts to reproduce the notebook. A clean dependency installation and a second-device rehearsal remain unverified.

## Notebook

All 18 code cells in `sentence_bert_training_and_evaluation.ipynb` passed from a fresh `.venv` Jupyter kernel on Python 3.14.7, offline. The notebook loaded the pinned original MiniLM, Phase 4C epoch 03 and expanded Phase 5D epoch 01 for CPU inference. It loaded the saved 53- and 345-triplet studies, their training loss, cosine and margin diagnostics, and both validation selection tables. The five-arm Phase 4D and seven-arm Phase 5D held-out tables each showed Precision@3, Recall@3, NDCG@3, Hit Rate@3 and their evaluable query coverage. The three charts reproduced byte-for-byte, and all rendered plain-text tables matched the saved outputs. The notebook performed no training or held-out rescoring. [Notebook](../notebooks/sentence_bert_training_and_evaluation.ipynb) · [Execution evidence](../data/evaluation/phase5g/notebook_verification.json)

The Windows command-line kernel driver returned a nonzero exit after writing the successful cell results. A one-cell smoke test reproduced a native shutdown error after a successful kernel reply, so the remaining issue concerns terminating that local driver. The fresh kernel reported `ok` for every notebook cell.

The notebook in the Phase 5F.4 recovery ZIP has SHA-256 `af77f7a44a35420621084b8b4aec1aa6ffff2a3f222e4c18e43c448cb83ce630`. The current file has SHA-256 `eb547cc30a999dbc1b91f5c3f43d3b0b7947b60fdce1b4e1cdc24215e0a297f8`. Cell sources, execution counts, metadata, tables and images agree. The architecture and cosine cell saved two stdout records in the archive and one combined record in the current version. The joined text is identical. The current notebook and original ZIP member were both preserved. [Phase 5F.4 recovery inventory](../data/evaluation/phase5f/corrective_patch/recovery_manifest.json)

## Research integrity

- The tourism workbook matched `bff7949446f8b0d17fc9c36e0d080c7868302ea563b3c4f2423e73bd03382779`.
- The pinned original MiniLM and Qwen snapshots and all eight inventoried Phase 4C and Phase 5D checkpoint directories, including both smoke checkpoints, matched the approved hashes. Original and completed review workbooks, frozen training and evaluation splits, reviewed relevance judgments, historical rankings, scores, diagnostic logs and integrity records also matched.
- Of 557 paths checked, 553 matched byte-for-byte. The four differences were the expected welcome help edits in `app/chat_view.py`, `tests/test_app.py` and `README.md`, and this phase's handover documentation update. README also received the verification guidance below. All 232 members in three recovery ZIPs matched their archived inventories. [Per-file verification](../data/evaluation/phase5g/research_integrity.json)

Phase 4D and Phase 5D measured offline retrieval on different held-out query sets. Expanded epoch 01 led the Phase 5D hybrid arms, with held-out NDCG@3 of 0.6688. The original remains the production default because the actual chatbot regression covered 10/10 core cases with original and 9/10 with expanded. Phase 5H and the help work concern later software reliability and user guidance. Their results belong with application regression evidence. [Held-out results](final_results_tables.md) · [Production comparison](../data/evaluation/phase5d/production_integration/production_integration_report.md) · [Phase 5H](../data/evaluation/phase5h/completion_report.md)

## Application and manual acceptance

The complete automated suite passed **156/156**, `pip check` found no broken requirements, and installed versions satisfied every Windows constraint. The documented Streamlit module command served localhost from a temporary copy of the candidate source with the approved workbook and configured local snapshots in the existing environment. An independent Streamlit AppTest of the isolated copy confirmed the default encoder, lazy welcome, collapsed help, valid rankings from both encoders, real Qwen responses with Qwen on, zero generation calls with Qwen off, and a complete conversation reset when switching. It also confirmed the original encoder fallback with a missing expanded checkpoint and surviving ranked recommendations after an injected Qwen generation failure. Headless Chrome verification for the preceding help change covered opening the panel, changing categories, editing a drafted question and sending it. [Automated tests and environment](../data/evaluation/phase5g/environment_and_tests.json) · [Isolated launch](../data/evaluation/phase5g/isolated_streamlit_launch.json) · [Real-model smoke test](../data/evaluation/phase5g/isolated_submission_smoke.json)

The team’s recorded Phase 5F browser acceptance covered 11 scenarios per encoder, with nine passes and two partial passes for each. The corrective replay verified written and numeric attraction counts, food price disclaimers, named and unknown places, clean switches and fallback. Phase 5H recorded 11 scenarios and 22 turns for each of four encoder/Qwen combinations. The question bank and model comparison guide add separate runnable examples. The Phase 4E and Phase 4F review artifacts record 32 and 30 Agree decisions respectively. Reviewer independence is unestablished. This phase adds an automated configuration check and consolidates the existing manual evidence. A new human run of every final checklist row has not been recorded. [Final checklist](final_acceptance_test.md) · [Corrective replay](../data/evaluation/phase5f/corrective_patch/corrective_patch_report.md) · [Question bank](manual_testing_question_bank.md) · [Model demo](model_comparison_demo_guide.md)

## Proposed Git submission

Include the pending chat view and package changes under `app/` and `src/`, evaluation scripts under `scripts/`, relevant `tests/`, the demonstration notebook, `docs/`, `README.md`, and `.gitignore`. Retain the tracked dependency constraints, Streamlit theme, empty directory placeholders and archived synthetic regression fixtures. Use the explicit changed/untracked path list for staging after approval. No candidate file exceeds 10 MiB. A pattern scan of candidate text and notebook outputs found no recognized secret formats, assigned credentials, email addresses or local user-home paths. [Git and link audit](../data/evaluation/phase5g/submission_inventory.json)

Exclude virtual environments, `.env` and local secrets files, caches, logs, temporary outputs, recovery archives, weights, workbooks, reviewed labels and survey data from GitHub. `.gitignore` covers the tested examples and allows the application theme, docs and directory placeholders. All 99 checked local documentation links resolve in the complete workspace. The 61 links into private evidence require the accompanying files in a code-only checkout.

**Recommended commit message**

```text
Finalize Explore Cambodia chatbot and research submission
```

## Private delivery

Use a course-approved restricted share. Preserve repository-relative paths and provide the approved SHA-256 records alongside the files. Check sharing permissions before including any workbook or checkpoint. Base model snapshots can be obtained at the pinned revisions instead of being redistributed. Exclude raw participant material, credentials and recovery bundles from the handover package. Keep the recovery archive available to the project team for provenance.

| Use | Private assets and repository-relative placement |
| --- | --- |
| Run the default app | `data/Cambodia_Tourism_Dataset_Updated_Final.xlsx` plus `artifacts/models/huggingface/all-MiniLM-L6-v2-1110a243/` for offline original MiniLM. |
| Enable Qwen or expanded attractions | Pinned `Qwen2.5-3B-Instruct-aa8e7253/` beside the original snapshot for offline Qwen. Place the complete expanded `epoch-01/` at `data/evaluation/phase5d/training_run/checkpoints/epoch-01/`. Keep tokenizer, configuration, pooling and weight files together. |
| Run the notebook | Add `artifacts/models/phase4c_minilm_pilot/epoch-03/` and the original and expanded snapshot folders above. Preserve `data/evaluation/` frozen Phase 4A exports at their original paths, the `phase4c/` and `phase4d/` training and held-out files, Phase 4E comparative summary and Phase 4F review results, and the Phase 5D `finalized/`, `training_run/`, `heldout_evaluation/` and `production_integration/` saved results and manifests. Qwen is optional for the app and unused by the notebook. |
| Audit the research | Include review workbooks and exported grades, evaluation configurations, locked rankings, latency and aggregate reports, training histories, all approved checkpoints, published project reports and their integrity records in the restricted research transfer. Include linked Phase 5H and demo evidence if recipients need to verify the handover. |

## Install, launch and reproduce

Follow the Windows PowerShell setup in README from the repository root. Create a Python 3.14 virtual environment, install the appropriate PyTorch build, install `requirements.txt` with `constraints-windows-py314.txt`, and run `pip check`. Place the workbook and provision the pinned snapshots as above. Launch with the following commands. [Installation and offline models](../README.md#install-and-run)

```powershell
.\.venv\Scripts\python.exe -m streamlit run app/main.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Open the printed localhost address. Original MiniLM is selected by default. Use **Advanced Settings** to disable Qwen or choose expanded. For the notebook, open it from the checkout or `notebooks/` in a Jupyter-capable editor, select the project kernel with `ipykernel` and Matplotlib available, and use **Run All**. The reference kernel reused Matplotlib from its same-version base Python. The existing Windows x64 environment was verified with Python 3.14.7, Streamlit 1.66.1 and an RTX 4060 Laptop GPU. Fresh package downloads and installation, a CPU-only installation, macOS and Linux, other drivers, and cross-device compatibility are still unverified.

## Remaining limitations

- The app can report known admission subtotals and conditional stay or food estimates. Complete trip cost remains unknown when room or bed availability, meal quantities, transport, taxes or other prices are missing.
- A named period or explicit clock window can guide scheduling. Requests that assign different activities to morning and afternoon are outside the verified planning contract. Confirm actual hours, travel time and service availability.
- The phrase “for one person” did not set party size in the verified dorm example. “I’m travelling solo” is supported.
- Broad category exclusions are bounded by recognized terms and catalogue labels. A named venue or a more explicit exclusion is easier to verify.
- Semantic retrieval can miss precise or implicit combinations of features. The expanded Peam Krasaop boardwalk and lookout miss is documented. Coverage is limited to ten destinations, and static listings cannot confirm current prices, showtimes or inventory.
- Historical relevance grades came from a limited manual review of catalogue-based assessments. The study lacks measured independent reviewer agreement, representative participant outcomes and a statistical significance analysis.

## Phase 5G modifications

Updated `README.md` and `final_research_handover.md`, added this report, and saved verification records under `data/evaluation/phase5g/`. Production source, dependencies, notebook versions, checkpoints, the frozen workbook and prior evaluation evidence were preserved. Git staging and publication await approval.
