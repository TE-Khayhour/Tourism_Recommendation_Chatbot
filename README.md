# Explore Cambodia

A personalized Cambodia tourism recommendation chatbot for a university ML project.

## Install and run

The verified reference is Windows x64 with Python 3.14.7 and Streamlit 1.66.1.
The package metadata for the recorded versions admits Python 3.12, 3.13, and
3.14. Wheel availability and complete installations on other Python versions
are unverified. Python 3.11 is outside this pinned profile because of its
NumPy, SciPy, and NetworkX versions.

### Windows PowerShell

From the repository root, create a fresh virtual environment for a new install:

```powershell
py -3.14 -m venv .venv
```

Install the PyTorch build for the computer before installing the remaining
project dependencies. Choose **one** of these wheel commands. The reference
NVIDIA build uses a compatible driver and the CUDA 13.2 wheel. For another
supported driver or platform, consult the [PyTorch installation selector](https://pytorch.org/get-started/locally/).
CPU-wheel installation from scratch is pending verification.

```powershell
# CUDA reference
.\.venv\Scripts\python.exe -m pip install "torch==2.15.0+cu132" --index-url https://download.pytorch.org/whl/cu132
# CPU alternative
.\.venv\Scripts\python.exe -m pip install "torch==2.15.0" --index-url https://download.pytorch.org/whl/cpu
```

Install and check the recorded Windows versions, then launch:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -c constraints-windows-py314.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m streamlit run app/main.py
```

Open the localhost address printed in the terminal. Press Ctrl+C to stop the
server.

### macOS and Linux — untested setup

Use a Python version with wheels for your platform and choose PyTorch for your
operating system in the [official selector](https://pytorch.org/get-started/locally/).
Start with CPU on macOS. On Linux, choose CPU or compatible NVIDIA CUDA.
Run the selector's PyTorch install command using `.venv/bin/python -m pip`
after creating the environment. The Windows constraints are for the reference
profile, so use the project requirements for the initial macOS/Linux trial.

```sh
python3 -m venv .venv
# Install the selected PyTorch wheel in this environment first.
./.venv/bin/python -m pip install -r requirements.txt
./.venv/bin/python -m pip check
./.venv/bin/python -m streamlit run app/main.py
```

## Dataset

Place the team's final workbook at
`data/Cambodia_Tourism_Dataset_Updated_Final.xlsx`. The loader reads
`Attractions`, `Accommodations`, and `Food_Places` and derives destination
coverage from their `province` columns. The workbook and generated models are
ignored by Git. Review data permissions before sharing the workbook or local
evaluation outputs.

## Application usage

After you save the workbook, the next chat request uses the updated records.
Food cards show the listed price level, USD range, and price unit when available.
Use an example question card or type into the chat. The sidebar shows the
destinations covered by the dataset, with the Qwen setting under **Advanced Settings**.

Try these requests in separate conversations:

- `Plan 2 days in Siem Reap with 4 temples, a budget hostel, and vegan food.`
- `Find 4-star or higher hotels in Battambang under $60 per room.`
- `Find seafood restaurants in Kep.`

The pilot accepts English requests for one destination at a time and remembers
the search details. The destination, visitor type, and party size carry
across categories. Attraction, lodging, and dining preferences are stored
with their respective searches. Returning to a category restores its
compatible preferences, including its budget and opening-time filters. A
budget-only follow-up updates the active search. A lodging request for a
different property type and destination starts without the old cap unless
the wording signals that it may still apply. A switch from a solo dorm to a
group search clears the solo lodging filters. When an earlier price limit
could still apply, the chatbot asks whether to keep it or asks for a room
limit if the earlier price was per bed. A new lodging search that changes
both destination and party size clears the previous property's type and
setting unless the new request specifies them. Use **New conversation**
or send "Reset conversation" to clear the trip and chat.

Say “I’m travelling with another person” to set the party to two without
rerunning the itinerary. After planning a trip, an explicitly named
destination for one category stays with that category. “Change the
destination to Battambang” moves the whole trip and retains compatible
preferences. “Summarize my trip” recaps the current preferences and valid
recommendations already shown. The summary identifies sections that still
need planning for the current destination.

The pilot distinguishes a named place question from a recommendation request.
It can answer from listed admission, opening hours, ticket conditions, and
prices, and provide workbook links. It explains unavailable live services
before changing trip preferences. A request for an uncovered destination
keeps the last search on hold until you choose a covered destination.
Province aliases come from the official naming reference and are used for
recognition. Coverage and destination suggestions come from the workbook.
Ask which provinces suit an interest to compare up to three destinations
with matching attraction examples. This comparison leaves the active trip
in place. [Cambodia Gazetteer](https://db.ncdd.gov.kh/gazetteer/view/index.castle)
For large attraction requests, it shows up to 14 results and explains how
many records met your filters.

The **Personalize your trip** panel below the recommendations may ask one question
about attraction interests or visit time, nightly lodging budget, cuisine,
or trip length. Each question is offered once per conversation. Reply with a
preference, say "skip", or move on to another request. For example, reply
with "4 hours", "90" for a nightly budget in USD, or "2" when asked for trip
days. A trip request without a duration shows a shortlist first. Giving the
number of days lets the chatbot schedule the visits. A required clarification
takes priority over these questions.
Cards show prices and visit details in regular-size text, with links grouped
together and ticket conditions in a **Before you visit** box.
The message input stays at the bottom. Sending a message moves the page to
the new reply once, and scrolling through earlier turns stays under your control.
Try "avoid museums or shopping malls" or "skip [place name]". These exclusions
apply before ranking and carry through follow-up searches. Use "clear my
exclusions", "clear my excluded cuisines", "clear my interests", "clear my
visit time", "clear my attraction count", "clear my admission budget",
"clear my nightly budget", "clear my meal budget", "clear my visitor type", "clear my
destination", or "clear my walking limit" to clear an individual preference.
Shortlists return up to three matches per requested category by default. Ask for
a specific count with a number or a number word, such as "three historical
attractions" or "two restaurants and one hotel". An unspecified weekend
uses Saturday and Sunday. An explicitly new trip starts with fresh preferences.
A destination change phrased as a follow-up keeps the active preferences.
Common phrasing such as “PP”, “half a day”, or “a few hours” supplies a
destination or visit window. Half a day uses about four hours and a few hours
uses about three. A named part of the day uses a stated local time window.
Timed shortlists check listed opening days and hours, including the
early-morning portion of overnight listings.
Day plans aim for about 3–5 stops at the balanced pace, 2–3 at a relaxed
pace, and 5–7 at an active pace. These are planning guides. Time windows,
listed hours, visit lengths, relevance, and admission constraints determine
the stops. An explicit stop count takes priority over the pace target.
When a multi-day plan has interchangeable day routes, the planner puts
highly ranked main attractions earlier using the workbook's popularity,
rating, and review counts. It keeps the scheduled times and transfer
buffers and checks opening hours and the admission budget after a swap.
For broad and highlight itineraries, the planner can keep one highly ranked
main landmark when adding another stop would otherwise drop it. This works
for single-day and total-admission-budget plans when the landmark is
eligible and affordable. Explicit activity, count, and time constraints
keep priority. The landmark's visit duration follows the listed estimate.
Try "I have only four hours in Phnom Penh" or "on Monday from 09:00 to 13:00".
The planner uses listed opening days, split opening hours, and estimated visit
durations. It uses 09:00–18:00 for a full day without specified hours, and starts
a duration-only request at 09:00. Without a weekday, it schedules only places
with daily hours. A full day that spans noon reserves 12:00–13:00 for lunch
and rest. There is 30 minutes of spare time at the end of a full day and
15 minutes for windows of at least four hours that are shorter than seven
hours. The planner starts transfer buffers at 20 minutes and adds five
minutes for each started 3 km beyond 4 km of straight-line distance. Those
buffers are planning estimates. Check actual road travel times. Workbook visit
durations are approximate. Use "45 minutes per attraction" to set a planning
duration, or ask for "shorter visits" or "longer visits" to adjust the workbook
estimates by 25%. Setting a pace leaves visit durations as requested or listed.
If it cannot fit the requested count, it returns the feasible stops and
explains the shortfall. You can also ask to keep the last day light.
General sightseeing and highlight requests put eligible main attractions
first. Within those groups, the app blends workbook popularity, rating, and
log review count with a smaller contribution from the semantic order. It
penalizes repeating a category and gives shopping and entertainment a
modest penalty on broad sightseeing requests. Specific interests use
Sentence-BERT similarity among eligible attractions. If a request names
an attraction type and an explicit topic, such as "museums about monetary
history", the topic drives the semantic ranking after filtering by type.
For requests about difficult history or architecture, the app can prioritize
records that explicitly identify a relevant site or architectural feature in
the workbook. Sentence-BERT orders the results within those groups.
Specific activities such as sunrise, sunset, hiking, swimming, and nightlife
need direct listing evidence. Broader interests such as scenic photography,
recreation, and relaxation also use contextual evidence, such as views,
waterfalls, cinemas, or promenades. Sentence-BERT ranks eligible records.
Photo suggestions describe opportunities based on scenery and listed features.
General evening searches check hours and week schedules, and may suggest a
mix of shopping, leisure, waterfront sightseeing, or nightlife. Dedicated
nightlife keeps its own evidence requirement. Shortlists can contain fewer
places when the dataset has limited matching evidence.
Listed hours describe the venue. Confirm show, tour, cinema, kitchen, and
facility schedules separately. A requested performance in a dated or
multi-day plan is listed as a conditional option outside the timed route.
Night dining uses dining listings and their recorded hours, with 22:00
as the starting point for an unspecified late-night request.
Recommendations for quiet places use descriptions of their settings.
Current crowd levels are unverified.
For limited walking or step-free access requests, the pilot omits listings
labelled as walking streets, hikes, treks, or trails. Access, stairs, seating,
and walking distances remain unverified for the other suggestions. An activity
exclusion such as "no swimming" checks the attraction's listed labels and
description for that activity.
Food suggestions use the recorded cuisine, dietary flags, dining style, and
meal types. An exclusion such as "no Western restaurants" also excludes
mixed menus tagged Western. An international cuisine preference uses
specific workbook labels such as Western, French, or Japanese. Street-food
requests use the workbook's street-food listings, including markets. Food suggestions prioritize matching
districts when available and can fall back to the province. A vegetarian
request uses positive dietary evidence, including the workbook's vegan flag.
For "near [attraction]", the app can prioritize records with coordinates and
uses districts for food records.

An unspecified food budget uses a stated per-person meal assumption. A
per-dish request compares dish prices directly. If there is no matching
per-person price, the app can list separately labeled per-dish alternatives
with a qualifying individual dish price. Meal totals need separate
confirmation.

An unqualified attraction budget defaults to total admission for all selected
stops, per visitor. Say "per attraction" to set an individual limit. A change to
the amount keeps the scope and the strictness of the cap unless you specify a
different one. The app asks whether to use Cambodian or international
prices when that affects a budget. Unknown prices are excluded from budgeted
results. Scheduled totals use shared-ticket prices where supported by the
workbook, including same-day tickets and the listed Angkor Pass durations.
For unscheduled shared-ticket results, the app shows an eligible same-day
estimate. An unscheduled admission-budget filter uses the individual listed
prices until visit days are known. An overall budget for attractions, stays,
and food is recorded
separately. The app shows component prices and says when it cannot verify
a combined estimate. A total needs ticket categories and visitor counts,
confirmed nightly rates and room or bed nights, and meal orders or dish
quantities. Transport, taxes, and extras also need separate estimates.
A new attractions-only request returns attraction
results even after a stay search. Follow up with "Only two hours instead" or
"Under $13 instead" to change one constraint.
Accommodation tier supports requests such as "budget" when no dollar cap is
given. Star class, room type, party size, room capacity, and listed environment
tags can narrow stay results.
Qualitative affordability uses listed price levels and ranges within each
price unit. Solo backpacker requests favor hostels and guesthouses when
compatible with the other stay preferences. An explicitly free attraction
search with unspecified visitor type uses records that list free admission
for both Cambodian and international visitors.
Mixed hostel rows have a dorm-bed minimum and a private-room maximum. The app
compares each endpoint only with its corresponding unit. It lists confirmed
matches when the listed upper price fits and possible matches when the available
minimum fits but the whole range may exceed the cap. Above-limit and unknown
prices are excluded and counted separately. "Per night" describes the time
period. A hostel search for a solo traveller with an unspecified room type
can compare the dorm-bed rate on a mixed listing. A private-room request uses
the room rate. A party search checks capacity for one room unless dorm beds
are requested. A party with both a budget and a capacity requirement receives
possible matches because the workbook records rates and capacity separately.
Confirm the available room and nightly rate. An unqualified meal budget uses
per-person prices. Ask for "per dish" to compare dish prices instead.
The cards link to sources and maps where available. Staying and dining notes direct
travellers to check current rates, room availability, and menus. The app gives
suggestions using listed prices and hours. Check current prices, hours, ticket
terms, and availability before travelling.

## Models

Sentence-BERT always runs on CPU. Qwen defaults to `auto`, which prefers
CUDA when available and uses CPU when CUDA is unavailable or the model runs
out of CUDA memory during load. Explicit `cpu` keeps both models on CPU.
Explicit `cuda` requires working CUDA. Qwen uses BF16 on supporting hardware
and FP16 on CUDA devices without BF16 support.

For **lightweight mode**, open **Advanced Settings** and uncheck **Use local
Qwen for interpretation and top explanations** before sending a request.
Sentence-BERT still ranks results, and the app uses the existing grounded
workbook explanations. It only needs the embedding snapshot in this mode.

```powershell
# Optional CPU launch for this PowerShell session.
$env:EXPLORE_CAMBODIA_QWEN_DEVICE = 'cpu'
.\.venv\Scripts\python.exe -m streamlit run app/main.py
```

On macOS/Linux, the equivalent is:

```sh
EXPLORE_CAMBODIA_QWEN_DEVICE=cpu ./.venv/bin/python -m streamlit run app/main.py
```

Remove the PowerShell override with
`Remove-Item Env:EXPLORE_CAMBODIA_QWEN_DEVICE` or open a new terminal to
restore the automatic choice. Restart Streamlit after changing settings.

On first use the app downloads about 90 MB for Sentence-BERT and about
6.2 GB for Qwen when it is needed. The default snapshot directory is
`artifacts/models/huggingface` inside the checkout. For an offline setup,
provision the complete pinned folders `all-MiniLM-L6-v2-1110a243` and,
if using Qwen, `Qwen2.5-3B-Instruct-aa8e7253` there. Set the optional
`EXPLORE_CAMBODIA_MODEL_CACHE` variable to the parent of those folders
to reuse snapshots stored elsewhere. Set `HF_HUB_OFFLINE=1` only after
provisioning the required files. First-time downloads need internet,
disk space, and permission to write the cache directory. No API key is required.

- [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2)
  ranks eligible workbook records with cosine similarity. An accommodation
  popularity score adds up to 0.035 to a stay's score. Broad attraction searches
  apply the workbook-based reranking described above.
- [Qwen2.5-3B-Instruct](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct)
  can classify implicit categories, suggest short topic phrases, identify
  user-quoted mobility limits, and select a workbook detail for the top result
  in each requested category. Exact budgets, time, counts, and exclusions use
  structured rules. Topic hints apply only when they add terms to the request.
  When only one detail matches, the app uses that detail directly. The
  explanation displays a workbook sentence or excerpt. Attraction cards show
  that detail once, in place of the overlapping description. Other cards use workbook
  details directly. Cards and day plans also render with Qwen disabled.
  The [Qwen Research License](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct/blob/aa8e72537993ba99e69dfaafa59ed015b17504d1/LICENSE)
  covers non-commercial research and evaluation.

### Troubleshooting

- If the workbook is missing, check its exact filename and path under `data/`,
  and run Streamlit from the repository root to pick up the project theme.
- If CUDA is unavailable, check the driver with `nvidia-smi` and confirm
  `torch.cuda.is_available()` in the same virtual environment. A CPU wheel
  runs CPU inference even on a computer with an NVIDIA GPU.
- If Qwen fails to load, check that both pinned weight shards and the
  tokenizer files are present. If RAM or VRAM is tight, release memory or
  disable Qwen in Advanced Settings. Restart the app to release a cached
  model instance. Automatic CPU fallback covers CUDA load OOM. For an
  inference OOM, use a CPU launch or lightweight mode.
- If pip cannot find a wheel, confirm the Python version, OS, architecture,
  and selected PyTorch index. Use a fresh environment instead of changing
  a working environment in place.

## Evaluation and formal ML work

The current evaluator is a workbook verification and ranker-comparison tool.
It runs keyword and semantic rankers through shared application rules.
A separate three-arm formal evaluation is planned.

Run the requests from the project brief, follow-ups, and a no-match itinerary
offline with the same workbook search and scheduling functions as Streamlit.
The JSON includes eligible candidates by workbook ID, the chosen results,
parsed constraints, validation checks, missing values, timings, and the
explanation outcome for each result. Use `--qwen cuda` to require GPU execution,
`--qwen auto` for CPU fallback, or omit it to compare retrieval alone.

```powershell
.\.venv\Scripts\python.exe scripts/evaluate_workbook.py --qwen cuda --output data/workbook_pilot_validation_cuda.json
```

For the ML comparison, prepare a JSON file that maps independent attraction
query IDs to lists of chat turns. Run it without labels first to get the eligible
workbook IDs. Ask reviewers to judge the candidate records against the needs in
the request with ranking method and position hidden. Save adjudicated
relevance and grounding judgments in the format below. The IDs are placeholders.
Use `null` or omit an ID for an unjudged record.

```json
{
  "relevance": {"query-id/1": {"attraction-id": null}},
  "grounding": {"query-id/1": {"attraction-id": null}}
}
```

```powershell
.\.venv\Scripts\python.exe scripts/evaluate_workbook.py --cases data/attraction_queries.json --labels data/independent_labels.json --qwen auto --output data/attraction_evaluation.json
```

- The baseline orders eligible rows by the count of unique overlapping
  lowercase words in the query and the record's search text, ignoring common
  stop words. Record ID breaks ties. Both methods use the app's eligibility,
  broad-attraction reranking, and planner. The semantic method uses
  normalized cosine similarity for the initial ranking.
- For Precision@3 use attraction ranking requests with at least three eligible
  records. Divide relevant top-three records by three. Report the mean over
  turns with all three positions judged, the number of such turns, and judgment
  coverage in the top three and eligible pools. Use unscheduled requests for
  the primary ranking evaluation so scheduling does not reorder the comparison.
- Constraint satisfaction uses the logged checks for nonempty attraction
  turns. Review empty and partial results against the original prompt
  separately, including cases where meeting all constraints was impossible.
- For groundedness, judge whether the displayed detail belongs to the selected
  record and addresses the requested interest. The report records how many
  explanations were displayed or skipped and yields a rate only when you supply
  judgments. Review response times separately from cold model loads, and
  use follow-up Jaccard distance with the parsed constraint checks to see whether
  changed results follow the requested edit.

Check destination and sheet coverage separately from model quality. Judge
whether each of the top three results satisfies the interests in labelled
requests, after applying the same eligibility rules as the app. Report the
judgement criteria and coverage with any ranking metric. For each displayed
RAG explanation, check both whether its detail appears in the selected workbook
record and whether that detail explains the match. Track skipped explanations
as well. Record the workbook version and model revisions with the results.

## Regression testing

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

For the full Streamlit conversation replay, provision the pinned model
snapshots and run:

```powershell
.\.venv\Scripts\python.exe scripts/check_workbook_scope.py --cases scripts/cases/workbook_pilot_scope_cases.json scripts/cases/workbook_pilot_generalization_cases.json --output data/workbook_scope_replay.json
```

## Project structure

| Directory | Purpose |
| --- | --- |
| `app/` | Streamlit entry point, chat view, shared UI components, and styles |
| `src/tourism_chatbot/` | Workbook catalogue, chatbot engine, local model integration, and recommendation logic |
| `tests/` | Regression tests for the live app and retained baseline |
| `scripts/` and `scripts/cases/` | Workbook evaluator, Streamlit replay, and case definitions |
| `archive/` | Historical Guided fixture and renderer, unused prompt templates, and development notes |
| `data/` and `artifacts/models/` | Local workbook, reports, and ignored model snapshots |

## Historical development material

[Development notes](archive/development_notes.md) preserve previous validation
runs and the original demo contract. The archived Guided UI is loaded only by
its regression tests. Its synthetic catalogue, schemas, filtering, and
category-matching baseline remain in the source tree to preserve dependent
tests and support academic evaluation.
