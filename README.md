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

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```
