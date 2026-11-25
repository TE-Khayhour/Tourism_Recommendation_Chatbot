# Historical development notes

These records describe earlier workbook and model versions. Any replay commands use the current case directory.

The November 23, 2026 spot check used the 2026 v3 workbook
(`69052bdda4437133b570ee16c8ae63470edb65eacbba105c9448712960c2b95c` SHA-256)
with Sentence-BERT revision `1110a243` and Qwen2.5-0.5B-Instruct revision
`7ae55760`.

- Coverage checks returned results from the correct sheet and destination for
  all 30 combinations.
- The top three available results met the workbook criteria in seven example
  requests covering Phnom Penh history museums, Kampot waterfalls, Siem Reap
  budget hostels, Battambang hotels with a star and price constraint, Siem Reap
  vegan dinner, Kep seafood, and the mixed Siem Reap itinerary shown above.
  Two searches had only two eligible results.
- The nine featured results in those requests displayed evidence from their
  selected workbook record. Qwen selected three details and the app displayed
  six sole matching details directly. Qwen also selected grounded details for
  two broader prompts about places to stay in Kampot and food places in Kep,
  exercising model selection on all three sheets.

These checks use workbook criteria and a small set of example requests.
Participant-based relevance evaluation is pending.

The November 24, 2026 regression check verified that general sightseeing
requests prioritize main attractions in all 10 destinations. It included five
phrasings for Phnom Penh and a separate shopping request that still returned
the city's AEON malls.

After upgrading to Qwen2.5-3B-Instruct at revision `aa8e7253`, an offline
Streamlit check verified one model-selected workbook detail each for Phnom
Penh attractions, Kampot accommodations, and Kep food places.

### November 24, 2026 workbook pilot validation

The current 2026 v3 workbook has SHA-256
`693da0cf9b1959e7d450c3b63a87e84967ab3b2d4a62f1092f2fbaa292075c79`.
Its three sheets contain 146 attractions, 106 accommodations, and 72 food
places. All 30 destination-and-sheet checks returned results from the
requested destination and sheet. The workbook hash was identical before
and after the work.

- Ten attraction records lack each visitor category's admission price and
  seven lack a visit-duration estimate. Those gaps affect budgeted and
  scheduled eligibility, respectively. Opening days and time intervals
  parsed for all 146 attractions and 72 food places.
- All 106 stays and all attractions had coordinates. The food sheet has
  map links and district labels but no coordinate columns. Stay prices are
  listed per room for 94 properties and as mixed dorm-bed and private-room
  ranges for 12. Food is priced per dish at 45 places and per person at 27.
  All 324 rows have a checked date, and the attraction and food sheets
  preserve their source URLs and verification statuses.
- The six-stop Phnom Penh request asked for visitor type. After an
  international visitor reply, the app scheduled six of 21 eligible
  attractions between 09:00 and 17:45. Listed admission totalled $20.
  Shortening the same request to two hours yielded three stops and a
  shortfall message. The Siem Reap hotel cap change from under $30 to
  under $13 removed the only eligible hotel.
- Offline Qwen ran in BF16 on the RTX 4060 Laptop GPU using PyTorch
  2.15.0+cu132. Model parameters and token inputs were on `cuda:0`. Across
  ten calls, generation took a median of 0.192 s, with a range of 0.165 to
  0.839 s. PyTorch peak allocated and reserved GPU memory were 6,018 MiB and
  6,170 MiB. The checkpoint loaded in 5.783 s and fit in 8 GB in this run.
- A check against raw workbook rows found support for all 41 displayed
  explanation details. Qwen selected nine, the app displayed twelve sole
  matching details directly, and it used twenty other workbook details
  without a model call. The sample had no invalid generation selections.
  Independent relevance and explanation judgments remain pending.

Opening hours and prices reflect the workbook's verification date of
November 23, 2026. Relative days do not account for holidays or closures.
The planner searches a bounded number of routes, and its buffer does not
model traffic or travel time. Dining results cannot verify current dishes
or cross-contact practices. No workbook edits were needed for these changes.

### Manual-testing follow-up

The nine follow-up requests can be rerun on the same workbook and cached
models. The JSON preserves the eligible records, displayed price status,
selected rows, transfer buffers, lunch windows, explanation outcomes, and
timings.

```powershell
.\.venv\Scripts\python.exe scripts/evaluate_workbook.py --cases scripts/cases/workbook_pilot_followup_cases.json --qwen cuda --output data/workbook_pilot_followup_cuda.json
```

- The earlier must-visit ranking led with NagaWorld, then the National
  Museum and Sisowath Quay. The updated request returned Royal Palace and
  Silver Pagoda, Tuol Sleng Genocide Museum, and Wat Phnom. The historical
  Siem Reap search returned the same three items and order in both runs.
- Five Phnom Penh attractions totalled $16 in international admission
  against a $20 cap. The six-stop day totalled $16 after the visitor-type
  reply. It scheduled visits between 09:00 and 18:00 and reserved
  12:00–13:00 for lunch and rest. The four-hour Siem Reap temple route
  finished at 12:40 within the 09:00–13:00 window.
- CENTRAL BLANCHE Residence had one comparable private-room range at
  $13–$29 per room. The nightly rate still needs confirmation. Two
  Eleven One Kitchen branches fit a $10 per-person cap across their
  listed ranges. Friends the Restaurant had an overlapping $5–$12 range
  and was shown as a possible match.
- The two-day Kampot request retained $150 as the trip budget. The
  selected Bokor Hill Station record lacks an admission price, and
  the lodging and food rows cannot supply a verified combined
  amount without confirmed rates and quantities.
- An audit matched all 37 explanation details emitted by the follow-up
  runner against their selected workbook rows. Seven used Qwen selection.
  These checks measure recorded constraints and source support. Independent
  relevance judgments are still pending.

### Intent and conversation regression

Run the seven-turn conversation and four independent requests with the
cached models. The report includes the saved preferences, candidate IDs,
applied exclusions, selected recommendations, and timings for each turn.

```powershell
.\.venv\Scripts\python.exe scripts/evaluate_workbook.py --cases scripts/cases/workbook_pilot_intent_cases.json --qwen cuda --output data/workbook_pilot_intent_cuda.json
```

In the seven-turn run, the final state kept historical and cultural interests,
international visitor prices, $50 total admission per visitor, four hours,
three attractions, and the museum exclusion when the destination changed to
Siem Reap. Ta Prohm, Banteay Kdei, and Pre Rup fit 09:00–12:40, with $37 in
listed admission through the shared Angkor Pass. The independent mall and
museum request excluded both types before ranking. The limited-walking
request removed walking-oriented listings and reported the missing access
information.

Tuol Sleng and Choeung Ek ranked first and second for the difficult-past
request. Angkor Wat, Preah Khan, and Bayon led the ancient-architecture
request. Qwen returned restatements for those two prompts during inspection,
so the observed ordering improvements came from query expansion and the
workbook's labels. These runs check application behavior. Independent
relevance judgments are still pending.

### Accommodation, food, and cross-category regression

The report contains fresh lodging and food searches, a continuous conversation
that switches categories, a separate attraction-versus-food opening-time case,
and shared-pass examples. The workbook is read directly and the model
snapshots remain pinned.

```powershell
.\.venv\Scripts\python.exe scripts/evaluate_workbook.py --cases scripts/cases/workbook_pilot_cross_category_cases.json --qwen cuda --output data/workbook_pilot_cross_category_cuda.json
```

The offline run covered 20 case groups and 30 turns. The Streamlit
checks covered those groups and 14 groups from the previous regression
suites. All 38 unit tests passed.

- Three Siem Reap hostels listed dorm beds starting between $7 and $7.75,
  and three Kep properties were shown as possible matches for four
  travellers under $80. The latter requires checking a rate for the
  specific room that fits the party.
- The Battambang street-food request returned two markets, and the
  Siem Reap Khmer meal request showed three overlapping per-person
  price ranges under a $10 cap.
- The continuous conversation retained budgets of $45 for admission, $10
  for lodging, and $8 per person for food. A food request for Friday at
  19:00 preserved the separate Monday attraction window. The reset
  cleared both search state and chat history.
- The three Angkor sites showed a conditional same-day admission of $37.
  The saved admission check retained the individual entries for budget
  filtering when visit days are unknown.

### Conversation intent switches

Re-run the six switch cases and the six-turn conversation that covers
Siem Reap hostels, Kampot resorts, family lodging in Kep, dining, and a
return to dining after an architecture request.

```powershell
.\.venv\Scripts\python.exe scripts/evaluate_workbook.py --cases scripts/cases/workbook_pilot_switch_cases.json --qwen cuda --output data/workbook_pilot_conversation_final_cuda.json
```

The offline replay ran 22 turns with the pinned Sentence-BERT and Qwen models.
In the six-turn conversation the family request used capacity for four and
returned three possible matches. The architecture request returned three
Siem Reap temples and a later dining follow-up restored the meal cap.
All 47 automated tests passed.

### Trip planner replay

The replay covers six fresh trip requests and an eight-turn personalization
conversation. The report includes eligible and selected attraction counts,
scheduled visit minutes, transfer buffers, reserved lunch and rest, unused
minutes, and workbook and model revisions.

```powershell
.\.venv\Scripts\python.exe scripts/evaluate_workbook.py --cases scripts/cases/workbook_pilot_planner_cases.json --qwen cuda --output data/workbook_pilot_planner_cuda.json
```

### Scope and conversation recovery

The fixture covers 22 fresh conversations and an eight-turn recovery. The
offline evaluator records parsed state, workbook facts, and selected recommendations.
The Streamlit replay checks the displayed replies, links, and retained preferences.

```powershell
.\.venv\Scripts\python.exe scripts/evaluate_workbook.py --cases scripts/cases/workbook_pilot_scope_cases.json --qwen cuda --output data/workbook_pilot_scope_cuda.json
.\.venv\Scripts\python.exe scripts/check_workbook_scope.py --output data/workbook_pilot_scope_streamlit.json
```

The generalization replay covers booking requests, destination discovery,
live information and mixed requests, and a shared-pass budget update.

```powershell
.\.venv\Scripts\python.exe scripts/evaluate_workbook.py --cases scripts/cases/workbook_pilot_generalization_cases.json --qwen cuda --output data/workbook_pilot_generalization_cuda.json
.\.venv\Scripts\python.exe scripts/check_workbook_scope.py --cases scripts/cases/workbook_pilot_scope_cases.json scripts/cases/workbook_pilot_generalization_cases.json --output data/workbook_pilot_generalization_streamlit.json
```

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
