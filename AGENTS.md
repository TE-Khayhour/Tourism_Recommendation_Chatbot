# Project instructions

## Purpose and scope

Build a personalized tourism recommendation chatbot for Cambodia for an ML
course. Prioritize dataset quality, reproducible model comparison, and fair
evaluation alongside a usable conversational interface.

The initial research plan compares category matching, Logistic Regression, and
Random Forest for attraction ranking. Nationwide coverage, itinerary planning,
transport guidance, and total trip costs are proposed extensions; do not treat
them as confirmed requirements unless the team explicitly adopts them.

All team members may contribute across the project. Read README.md and the
relevant implementation before making changes. Keep progress and implemented
feature descriptions in README.md rather than duplicating them here.

## Structure

- app/: Streamlit interface.
- src/tourism_chatbot/: reusable application logic and integration.
- notebooks/: data exploration and ML experiments.
- data/: local attraction catalogue and survey datasets.
- artifacts/models/: generated models and preprocessing artifacts.
- tests/: automated checks for application behavior.

## Development guidelines

- Keep interface code separate from conversation, validation, and ranking logic.
- Prefer readable Python, clear names, and small changes appropriate to the task.
- Reuse existing functions and avoid unnecessary dependencies or abstractions.
- Validate missing, invalid, and unsupported inputs with useful user messages.
- Keep training and inference feature preparation consistent.
- Move reusable notebook logic into src/ when the application needs it.
- Record new dependencies in requirements.txt.
- Run relevant tests after behavior changes and report any checks not completed.
- Update README.md when setup, usage, or supported behavior changes.
- Preserve unrelated work from teammates.

## Data and ML guidelines

- Record attraction sources and verification dates; identify duration estimates.
- Treat unknown admission costs as missing, not zero or free.
- Preserve currencies, visitor/ticket categories, and shared-pass distinctions.
- Keep admission budget separate from total trip budget and visit time separate
  from travel time. Make units explicit at data and application boundaries.
- Clearly label sample and synthetic data as development data. Never present
  synthetic ratings as real participant responses or evidence of model quality.
- Use anonymous participant IDs for joining and splitting, not predictive inputs.
- Keep all records from one participant in a single dataset split.
- Fit preprocessing on training data, select settings on validation data, and
  reserve test data for final evaluation.
- Compare ranking methods with identical inputs, eligibility filters, and
  candidate pools. Do not treat unrated attractions as negative labels.
- For the initial protocol, ratings 4-5 are relevant, ratings 1-3 are not rated
  relevant, and missing/unsure ratings are excluded from training labels.
- Report Precision@3 with its eligibility definition and evaluation coverage;
  do not silently score participants with fewer than three eligible rated items
  using a different denominator.
- Preserve dataset versions, participant splits, random seeds, model settings,
  and preprocessing artifacts so experiments can be reproduced.
- The language model may interpret requests and explain results using verified
  facts. Ranking scores must come from the selected recommendation method.
- Report actual findings, including when the baseline outperforms learned models.

## Secrets and generated files

- Never commit API keys, real .env files, or private participant data.
- Keep virtual environments and generated models out of Git according to
  .gitignore. Review permissions before deliberately publishing datasets.
- Use sanitized configuration examples and document how to obtain excluded
  data or generate model artifacts when those workflows are implemented.

## Local commands

Run from the repository root in Windows PowerShell. See README.md for setup.

Start the application:

```powershell
.\.venv\Scripts\python.exe -m streamlit run app/main.py
```

Run tests:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Update this file when stable scope decisions, conventions, or commands change;
routine progress and small fixes do not require an update here.
