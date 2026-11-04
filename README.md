# Tourism_Recommendation_Chatbot

A personalized tourism recommendation chatbot for Cambodia.

## Project structure

- `app/`: chat interface.
- `src/`: data preparation, recommendation models, chatbot logic, and evaluation.
- `data/`: local attraction catalogue and survey datasets.
- `artifacts/models/`: generated trained models and preprocessing artifacts.

The first prototype collects destination, interests, admission budget in USD,
and available visit time through a guided Streamlit chat. It validates answers,
supports edits and restart, and displays a preference summary. It does not yet
use a language-model API, real attraction data, or a trained ranking model.
After completing preferences, results are computed from a fictional development
catalogue using destination, admission budget, and visit-duration filters, then
ranked by the number of unique matching interests. Editing answers recomputes
results. These invented places and prices are not real travel advice or research data.
Empty folders contain `.gitkeep` placeholders so Git can track them. Remove a
placeholder when real tracked files are added to its folder.

## What to commit

Commit source code, this README, `.gitignore`, and folder placeholders.
The contents of `data/` and `artifacts/models/` are ignored by default, except
their `.gitkeep` files. Review data permissions before deliberately publishing
a dataset. Add instructions for obtaining data and generating models when those
steps are implemented.

Keep real API keys, `.env` files, virtual environments, and generated model
files out of Git.

## Run locally (Windows PowerShell)

Requires Python 3.10 or newer. Run these commands from the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app/main.py
```

Open the localhost address printed in the terminal. Leave the terminal running;
press Ctrl+C to stop the server. No API key or dataset is needed for this preview.

Send these messages separately: `Siem Reap`, `history, culture`, `20`, `2 hours`.
Use `edit destination`, `edit interests`, `edit budget`, or `edit time` to change
an answer. Use the new-conversation button to clear the chat. This is a guided
English prototype with fixed choices, not general free-form language understanding.
The destination/category lists and USD convention are provisional team decisions.
Preferences are held in browser-session memory and are not saved to disk.

## Draft interface contract for team review

`src/tourism_chatbot/schemas.py` defines `UserPreferences`, `Recommendation`,
and `RecommendationResult`. The interface receives results in ranked order;
the future provider should return zero to three items. Each card includes an
attraction ID, name, destination, admission amount and currency, ticket category,
estimated duration, explanation, and optional matching interests/source link.
Missing facts remain `None`, and zero admission cost is displayed as free.
Admission notes preserve shared-pass or other ticket conditions.

`method` and `score_kind` describe internal ranking scores. The UI does not
display scores as confidence percentages. `is_demo=True` labels fictional
results. `src/tourism_chatbot/demo.py` loads fresh fictional catalogue records
for the four supported destinations. The same invented templates are repeated
in each area for testing; they do not establish real geographic coverage.

The baseline in `recommendation/baseline.py` returns up to three eligible
attractions, sorting by descending unique interest overlap and ascending
attraction ID for ties. Zero-overlap results are allowed and explicitly labelled.
The filter excludes unknown/invalid costs and durations, non-USD records, and
records whose ticket category differs from the requested category. The demo
service explicitly selects demo general admission. Real visitor categories,
currency conversion, and shared-pass eligibility must be resolved before using
real data. Constraints apply to each attraction, not the combined result list.

Try `Phnom Penh`, `history, culture`, `5`, `60 minutes` as separate messages.
The Demo History Museum ranks first. Change budget to `0` for the free garden;
then change time to `10 minutes` for an empty result. Filters never silently
relax constraints. No training or model-quality evaluation is performed here.

Review with the ML/data teammates: destination/category vocabulary, visitor
category input, admission currency conversion, shared passes, and handling
unknown facts. Visitor category has not been added to the questions yet.
This is a draft integration format, not a finalized catalogue/training schema.

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```
