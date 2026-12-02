# Explore Cambodia

A personalized Cambodia tourism recommendation chatbot for a university ML project.

## Architecture

Streamlit passes each request to the chatbot’s scope and preference engine.
The engine resolves direct workbook questions and applies destination,
activity, visitor, budget and time constraints. The production recommender
defaults to the original pinned Sentence-BERT MiniLM encoder to rank eligible
workbook records and schedules visits against listed hours when requested.
Optional local Qwen helps interpret some requests and selects excerpts from
the workbook records already chosen for display. The app also supports
deterministic workbook explanations. The initial fine-tuned epoch 03 is a locked
offline checkpoint. Expanded epoch 01 is available as an opt-in attraction model.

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
Open **What can I ask?** below the welcome cards to browse example questions,
budget units and coverage. Select a question there to put it in the chat input
for editing before you send it. [User question guide](docs/user_question_guide.md)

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
per-dish request compares dish prices directly. The app can also show
separately labeled per-dish alternatives with a qualifying individual
dish price, alongside per-person matches when available. Meal totals
need separate confirmation.

An unqualified attraction budget defaults to total admission for all selected
stops, per visitor. Say "per attraction" to set an individual limit. A change to
the amount keeps the scope and the strictness of the cap unless you specify a
different one. The app asks whether to use Cambodian or international
prices when that affects a budget. Unknown prices are excluded from budgeted
results. Scheduled totals use shared-ticket prices where supported by the
workbook, including same-day tickets and the listed Angkor Pass durations.
For attraction recommendations, say “on the same day” to apply eligible
shared tickets to the total admission filter without creating an itinerary.
When visit days are unspecified, the filter uses individual listed prices and
can show a conditional same-day estimate for the selected stops. An overall
budget for attractions, stays, and food is recorded separately. The app shows
component prices and says when it cannot verify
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

### Budget and itinerary follow-ups

- Use `$150`, `150$`, `USD 150`, or `150 dollars`. An explicit new category request
  takes over from an unanswered question for another category. Lodging and meal
  price searches do not require a visitor ticket category.
- Specify lodging nights separately from trip days. For a multi-night stay, say
  whether a cap covers the entire stay, a room per night, or a bed per night.
  Stay estimates use one suitable shared room or one dorm bed per guest when
  those assumptions can be applied. Confirm capacity, the specific room or beds,
  exact rates and availability. Property-wide ranges do not establish a group rate.
- For a meal budget, per-person matches and conditional per-dish options appear
  separately. Add `per dish` to filter by listed dish price. Dish prices alone
  cannot establish a full meal cost.
- Try “How much would that cost for one day?” after an attraction shortlist.
  “Schedule those temples in one day” tries to keep the same places and explains
  any omissions. “How many beach attractions in Preah Sihanouk?” counts workbook
  Beach & Coastline entries. Ask for the Beach & Island category to count that
  broader group, or use “list all” to see individual records.
- The overall trip budget stays separate from section caps. The app can show
  known group admission and conditional lodging estimates. Meal quantities,
  transport and other unknown costs can prevent an overall affordability estimate.
  Broad itineraries consider category variety, active visit and transfer minutes,
  listed hours and approximate dawn or dusk windows where supported. Confirm
  actual experience times. Explicit activity or venue preferences still apply.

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

The workbook verification tool runs keyword and semantic rankers through
shared application rules. The completed controlled retrieval experiments and
chatbot comparisons have separate reports and fixed evidence.
[Research handover and results](docs/final_research_handover.md)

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

## Phase 4A review and Phase 4B baselines

The local [preparation report](data/fine_tuning_preparation.md) records the
frozen workbook, reviewed triplets and labels, and their provenance. The
[baseline report](data/evaluation/baseline_report.md) covers the offline
keyword, original MiniLM, and adapted hybrid ranking comparison.

```powershell
.\.venv\Scripts\python.exe -B scripts/finalize_attraction_review.py
.\.venv\Scripts\python.exe -B scripts/evaluate_attraction_baselines.py validation
.\.venv\Scripts\python.exe -B scripts/evaluate_attraction_baselines.py freeze-test
```

These commands use the approved workbook path from the evaluation manifest.
Use `--workbook` if the exact file is stored at a different path. The
evaluator requires the local pinned MiniLM snapshot. Existing baseline
outputs are preserved, so reruns need a separate evaluation directory.
The final-test command freezes rankings and timings without scoring test
labels. The adapted offline hybrid uses common candidate pools. The
Streamlit app and the existing replay evaluator retain their own workflow.

## Phase 4C MiniLM pilot

The [fine-tuning report](data/evaluation/fine_tuning_report.md) records the
CUDA BF16 smoke test, three training epochs, and validation-only checkpoint
selection. The pilot uses the frozen Phase 4B inputs and results.

```powershell
.\.venv\Scripts\python.exe -B scripts/train_attraction_encoder.py
```

The script saves experiment records under `data/evaluation/phase4c/` and
model snapshots under `artifacts/models/phase4c_minilm_pilot/`. Existing
run directories are preserved. The pilot checkpoint is for offline
validation. The production chatbot continues to load the original model.

## Phase 4D held-out attraction evaluation

The [final recommendation evaluation](data/evaluation/final_recommendation_evaluation.md)
compares A–E on the locked ten-query test set. The workbook, epoch-03
checkpoint, and prior results are verified by checksum. Run the ranking
freeze before opening annotations through the scoring command:

```powershell
.\.venv\Scripts\python.exe -B scripts/evaluate_final_attractions.py freeze
.\.venv\Scripts\python.exe -B scripts/evaluate_final_attractions.py score
```

The commands preserve existing outputs under `data/evaluation/phase4d/`.
The report covers offline retrieval performance. The production chatbot
continues to use the original encoder.

## Phase 4E chatbot and RAG evaluation

The [RAG evaluation report](data/evaluation/rag_evaluation_report.md)
compares the production chatbot with an attraction-only epoch-03
configuration using a local, isolated replay. It records the frozen rubric,
full replies and Qwen traces, initial assessments, service timings, and
the original and completed manual review CSVs under
`data/evaluation/phase4e/`. The production encoder remains unchanged.
The report includes reproduction commands.

## Phase 4F chatbot reliability

The chatbot resolves named workbook places for admission, opening hours,
and description questions. It asks for clarification when it cannot
identify a venue or distinguish the requested place type. Live performance
times and ticket availability require confirmation from the venue.

The itinerary parser accepts times such as `7:30 p.m.`, `noon`, and
`11 p.m. to 1 a.m.`. It checks whether explicit stop counts and per-stop
durations can fit before building a schedule. Focused workbook questions
can show multiple supported facts without adding unrelated places.

For explicit snorkeling requests, the shortlist requires workbook evidence
of the activity. Island-only requests also require catalogue location or
attraction-type evidence for an island. Live water conditions and service
availability require local confirmation.

The [Phase 4F report](data/evaluation/reliability_improvement_report.md)
and [evaluation addendum](data/evaluation/phase4f/evaluation_addendum.md)
record the initial evaluation and follow-up separately. RF02 was excluded
because its coverage premise was incorrect. On the 14 valid supplementary
cases, the baseline passed 6 and Phase 4F passed 14. The final known-case
replay passed the ten core assessments and six edge assessments under the
original rubric. These known-case and developer-designed evaluations are
limited to workbook-backed behavior. The completed manual review records
30 Agree decisions and 30 reviewer notes. The numerical results are
unchanged.
[Completed Phase 4F manual review](data/evaluation/phase4f/final_review/phase4f_manual_review_completed.xlsx)

The offline attraction comparison and the end-to-end chatbot checks
measure different outcomes. Offline metrics depend on judgment coverage
and the eligible pool. The chatbot checks also cover interpretation,
constraints and visible answers. They do not measure participant
satisfaction or verify current prices, opening hours or availability.

## Attraction encoder configuration

The original pretrained MiniLM remains the recommended production default.
Expanded epoch 01 led the adapted-hybrid ranking on the fresh Phase 5D held-out
set (NDCG@3 0.6688 versus 0.5901 for the original hybrid), then passed 9/10 core
chatbot cases versus 10/10 for the original. It missed the requested elevated
mangrove walk and lookout in Koh Kong. Both configurations passed all six edge
cases and 14 valid supplementary cases.
[Phase 5D.6 integration and decision](data/evaluation/phase5d/production_integration/production_integration_report.md)

In the sidebar, open **Advanced Settings**. Below the Qwen checkbox, choose
**Original pretrained SBERT (Default)** or **Expanded fine-tuned SBERT
(345 triplets)**. The caption reports which encoder actually loaded. Changes
take effect in the current session without restarting Streamlit. Changing
the selection starts a fresh conversation and clears previous trip
preferences, budgets and pending questions. **New conversation** does the
same while preserving the selected encoder and Qwen setting.

On startup, the welcome screen and chat input load before model
initialization. The sidebar shows that the selected encoder is waiting to
load. First use of ranked recommendations or an explicit encoder switch
initializes the relevant index. The sidebar then displays the active
encoder. The first ranked request can take longer, and a missing local
pretrained snapshot may require a download.

Install the full locked expanded checkpoint directory at
`data/evaluation/phase5d/training_run/checkpoints/epoch-01`. If it lives
elsewhere, set `EXPLORE_CAMBODIA_EXPANDED_ENCODER_PATH` to its directory
before launch. The loader checks the locked files and displays a warning
and **Original pretrained SBERT** as active when expanded cannot load.
Check the entire folder, including tokenizer and pooling files. The app
can retry when an updated checkpoint file is detected on a later rerun.
Accommodation and food always use original MiniLM. The app caches the
original index and at most one expanded attraction index per process.

For scripted runs, `EXPLORE_CAMBODIA_ATTRACTION_ENCODER=expanded-epoch-01`
sets the initial selection. Without that override, new sessions start on
the original. The optional expanded checkpoint is supplied separately.

The [demonstration notebook](notebooks/sentence_bert_training_and_evaluation.ipynb)
loads the saved 53- and 345-triplet experiments, their separate held-out
results, and the production replay. It compares all three encoders locally
on a new query. Running the notebook performs inference only. Use the project
Jupyter kernel with access to the pinned pretrained model, Phase 4C epoch 03
and Phase 5D epoch 01. The notebook needs IPython and Matplotlib in addition
to the application libraries. The app requirements cover the chatbot. For the
notebook, use an existing Jupyter setup and a project kernel with `ipykernel`
and access to Matplotlib. The verified Windows project kernel reused Matplotlib
from the same-version base Python installation.

## Regression testing

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

For the full Streamlit conversation replay, provision the pinned model
snapshots and run:

```powershell
.\.venv\Scripts\python.exe scripts/check_workbook_scope.py --cases scripts/cases/workbook_pilot_scope_cases.json --output data/workbook_scope_submission_replay.json
```

Use a new output path for every run. The [manual acceptance checklist](docs/final_acceptance_test.md)
covers both encoders and fallback. Reproduce the formal runs in a separate
workspace with approved inputs. See the Phase 4C trainer and Phase 4D
freeze/score commands above.

### Expanded 345-triplet experiment

| Stage | Source |
| --- | --- |
| Prepare the inherited Phase 4A data | [`build_dataset.py`](data/evaluation/preparation/build_dataset.py) |
| Prepare and verify expanded review inputs | [`prepare.py`](data/evaluation/phase5d/review_tools/prepare.py), [`build_review.mjs`](data/evaluation/phase5d/review_tools/build_review.mjs), and [`verify.py`](data/evaluation/phase5d/review_tools/verify.py) |
| Freeze the reviewed splits | [`freeze.py`](data/evaluation/phase5d/finalization_tools/freeze.py) |
| Fine-tune and select the checkpoint on validation | [`train_expanded.py`](data/evaluation/phase5d/training_tools/train_expanded.py) |
| Configure, freeze rankings, and score the held-out split | [`evaluate_heldout.py`](data/evaluation/phase5d/evaluation_tools/evaluate_heldout.py) |

The training and evaluation scripts require the approved private workbook,
frozen inputs, prior experiment manifests, pinned model snapshots, and
checkpoints at their documented paths. To rerun the historical evaluation
against its saved lock, use a separate workspace. The private Phase 5D
archive contains the original source in
`data/evaluation/phase5d/production_integration/recovery_checkpoint.zip`.
Restore the historical files, including empty placeholders listed in
`protected_inputs_before.json`, and check them against that inventory and the
`ranking_sources_sha256` entries in `heldout_evaluation/experimental_configuration.json`.
The [handover tables](docs/final_results_tables.md) link to the saved results,
which the demonstration notebook can load without retraining.

With the approved private inputs installed, run the adapter tests with:

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s data/evaluation/phase5d/training_tools -v
.\.venv\Scripts\python.exe -B -m unittest discover -s data/evaluation/phase5d/evaluation_tools -v
```

## Project structure

| Directory | Purpose |
| --- | --- |
| `app/` | Streamlit entry point, chat view, shared UI components, and styles |
| `src/tourism_chatbot/` | Workbook preprocessing in `catalogue.py`, chatbot engine, and recommendation logic. Runtime feature extraction is in `recommendation/embeddings.py` and semantic ranking in `recommendation/semantic.py`. |
| `tests/` | Regression tests for the live app and retained baseline |
| `scripts/` and `scripts/cases/` | Workbook evaluator, Streamlit replay, and case definitions |
| `archive/` | Historical Guided fixture, renderer, and development notes |
| `data/evaluation/` | Expanded experiment source and local, separately shared evaluation inputs and results |
| `data/` and `artifacts/models/` | Local workbook, reports, and ignored model snapshots |

## Submission files

Submit application source, configuration, requirements, tests, evaluation
scripts, the notebook and the documentation. Distribute the frozen workbook
and locked checkpoint directories separately through a course-approved
private share, subject to dataset and model permissions. Put the workbook
under `data/` using its documented filename. Place Phase 4C epoch 03 under
`artifacts/models/phase4c_minilm_pilot/epoch-03` for the demonstration notebook
and Phase 5D epoch 01 at the expanded path above. Share the complete
checkpoint folders and original SHA-256 manifests. Verify the workbook with
`Get-FileHash -Algorithm SHA256 data/Cambodia_Tourism_Dataset_Updated_Final.xlsx`.
The approved hash is
`bff7949446f8b0d17fc9c36e0d080c7868302ea563b3c4f2423e73bd03382779`.
Obtain base models by the pinned download or offline-cache instructions.

Keep historical evaluation evidence and completed reviews in the private
research archive. The notebook also needs the saved results at their
original paths. Keep virtual environments, caches, recovery archives,
credentials and participant data outside the code submission.
[Handover](docs/final_research_handover.md) · [Acceptance test](docs/final_acceptance_test.md) · [Submission verification](docs/final_submission_readiness.md)

## Historical development material

[Development notes](archive/development_notes.md) preserve previous validation
runs and the original demo contract. The archived Guided UI is loaded only by
its regression tests. Its synthetic catalogue, schemas, filtering, and
category-matching baseline remain in the source tree to preserve dependent
tests and support academic evaluation.
