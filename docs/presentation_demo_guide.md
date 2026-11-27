# Presentation and live demonstration guide

## Suggested presentation sequence

| Slide | Main point | Figure or evidence |
| --- | --- | --- |
| 1. Problem and objective | Recommend places that fit a traveller's interests and practical constraints. Test whether fine-tuning helps standalone retrieval, hybrid ranking and the chatbot. | One screenshot of a recommendation with a practical constraint. |
| 2. Catalogue and supervision | Show 324 records across ten destinations, then show how 53 and 345 triplets supervise attraction ranking. | Use the catalogue table and a real anchor/positive/negative row in notebook section 2. |
| 3. Architecture | Separate MiniLM and optional Qwen inference from deterministic eligibility, session state and itinerary logic. | Draw request and state → eligible catalogue candidates → hybrid ranking → planner and evidence-backed cards. Include Qwen at intent interpretation and excerpt selection. |
| 4. Training and checkpoint choice | Explain the cosine margin and show why the expanded run locked epoch 01 even though training loss continued to fall. | Notebook sections 5 and 6 have the diagnostics and validation tables. Use one panel per selection rule. |
| 5. Held-out results | Show the initial raw gain, initial hybrid loss, and expanded hybrid gain on its own set. | Use two panels with separate query counts. Notebook sections 7 and 8 provide the five- and seven-arm charts. |
| 6. Production decision | Explain the Koh Kong ranking regression and why the original remains the default. | Show the verified paired ranking or excerpts and the 10/10 versus 9/10 chatbot result. |
| 7. Limitations | Small workbook-derived evaluations, static venue data, estimated travel and limited destination coverage. | Mention which questions a traveller study and a controlled training comparison would answer. |

[Research handover](final_research_handover.md) · [Results and formulas](final_results_tables.md) · [Notebook](../notebooks/sentence_bert_training_and_evaluation.ipynb)

## Run the app and notebook

Use the existing Windows project environment from the repository root. Ensure the frozen workbook is present at `data/Cambodia_Tourism_Dataset_Updated_Final.xlsx`. Provision the pinned original model cache and the local Qwen snapshot if using Qwen. The app supports deterministic explanations with Qwen disabled in Advanced Settings. [Project setup and offline cache instructions](../README.md)

```powershell
$env:EXPLORE_CAMBODIA_ATTRACTION_ENCODER = 'original'
.\.venv\Scripts\python.exe -m streamlit run app/main.py
```

For an optional comparison, stop Streamlit and restart with the expanded encoder. The optional path must contain an exact copy of the locked epoch 01 files.

```powershell
$env:EXPLORE_CAMBODIA_ATTRACTION_ENCODER = 'expanded-epoch-01'
# Optional override when the locked checkpoint was moved
# $env:EXPLORE_CAMBODIA_EXPANDED_ENCODER_PATH = 'E:\models\phase5d\epoch-01'
.\.venv\Scripts\python.exe -m streamlit run app/main.py
```

The default expanded checkpoint path is `data/evaluation/phase5d/training_run/checkpoints/epoch-01`. The app uses original MiniLM for accommodation and food in both modes. Set the variable back to `original` and restart after the comparison. A missing or invalid expanded checkpoint falls back to the original, with a warning in the logs.

Open the notebook in an existing Jupyter-capable editor from the repository root or `notebooks/`. Select the project `.venv` kernel and use **Run All**. The verified Windows setup can reuse Matplotlib from its same-version base Python installation. A same-version system Jupyter kernel can load project model libraries from `.venv`. Keep the pinned original, Phase 4C epoch 03 under `artifacts/models/phase4c_minilm_pilot/`, the Phase 5D epoch 01 and saved evaluation files available. Run All loads recorded results and performs CPU inference. [Executable notebook](../notebooks/sentence_bert_training_and_evaluation.ipynb)

## Live demo sequence

1. Open the original production mode and start a new conversation. Ask “Recommend three historical attractions in Siem Reap.”
2. Follow with “I’m an international visitor and my total admission budget is $40.” Then ask “I only have four hours to explore.” Point to retained state, admission pricing, scheduled times and the estimated transfer allowance.
3. Ask “Find a riverside hotel in Kampot under $80 per room,” then “Find a vegan lunch in Kampot.” Point out workbook price units and dietary evidence. These categories use the original model in both modes.
4. Ask “When does the National Museum of Cambodia close?” Show the listed closing time and source link. Explain that the source can be used to check current information.
5. Switch to notebook section 9. Change `DEMO_QUERY` and `DEMO_DESTINATION` and rerun the input cell. For example, try “Old city architecture with towers and carved stone” in Siem Reap. Compare the three ranked lists and cosine scores. Use the saved held-out charts for performance claims.
6. End with the saved TE07 pair. Show the original's first-ranked Peam Krasaop boardwalk and the expanded model's rank-four result. Use the recorded JSON if time or hardware makes a second model launch impractical. [Original and expanded comparison](../data/evaluation/phase5d/production_integration/chatbot_comparison.json) · [Verified Streamlit workflow](../data/evaluation/phase5d/production_integration/original_streamlit_workflows.json)

## Suggested screenshot captions

- **Itinerary** — “A four-hour Siem Reap plan retains the international admission budget and schedules visits within listed hours. Transfer buffers are estimates.”
- **Grounded venue response** — “The chatbot reports the National Museum’s listed closing time and provides the workbook source for checking changes.”
- **Training curves** — “Recorded online triplet loss and post-epoch FP32 cosine gap and margin satisfaction for both runs. Checkpoint selection uses validation ranking.”
- **Held-out charts** — “Five-arm Phase 4D and seven-arm Phase 5D offline results on separate query sets. Evaluable query counts vary with judgment coverage.”
- **Production comparison** — “Under the same Koh Kong ranking inputs, the original ranked the only rubric-supported boardwalk and lookout first. Expanded ranked it fourth.”
