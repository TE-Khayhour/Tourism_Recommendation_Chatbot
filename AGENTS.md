# Project instructions

## Purpose and scope

Build a personalized tourism recommendation chatbot for Cambodia for an ML
course. Use pretrained Sentence-BERT to rank workbook records and local RAG to
explain selected results using workbook facts. Cover attractions,
accommodations, and food places across the workbook's 10 destinations.
Prioritize dataset quality, reproducible relevance and grounding checks, and a
usable conversational interface.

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
- Keep evaluation and application ranking rules consistent.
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
- Evaluate ranking relevance against labelled requests or anonymous participant
  feedback. Treat missing or unsure ratings as unjudged.
- If reporting Precision@3, keep the denominator fixed at three, define
  eligibility, and report coverage. Record the workbook version, queries,
  candidate rules, ranking settings, and model revisions.
- Check that displayed explanation claims are supported by the workbook record
  selected for that result. Record skipped generations as well as grounding
  failures. The explanation model must not change the ranking.
- Distinguish integration tests and small model spot checks from participant
  evaluation, and report the limitations of each.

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
