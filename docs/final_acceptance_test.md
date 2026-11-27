# Final manual acceptance test

Run from the repository root with the frozen workbook and pinned local model
files in place. The expanded option needs the complete locked Phase 5D epoch
01 directory. [Setup and asset distribution](../README.md#submission-files)

```powershell
Remove-Item Env:EXPLORE_CAMBODIA_ATTRACTION_ENCODER -ErrorAction SilentlyContinue
Remove-Item Env:EXPLORE_CAMBODIA_EXPANDED_ENCODER_PATH -ErrorAction SilentlyContinue
.\.venv\Scripts\python.exe -m streamlit run app/main.py
```

If your checkpoint is outside the default directory, set
`EXPLORE_CAMBODIA_EXPANDED_ENCODER_PATH` before launch. Open the local URL
printed by Streamlit and expand **Advanced Settings**.

## Encoder and state

- [ ] With a fresh server and no override, the welcome screen and chat input appear with **Original pretrained SBERT (Default)** selected. The sidebar says the encoder loads on the first recommendation.
- [ ] With Qwen unchecked, ask “Recommend three historical attractions in Siem Reap.” Expect Siem Reap attraction cards and working **Open in Maps** links where supplied.
- [ ] Follow with “I’m an international visitor and my total admission budget is $40,” then “I only have four hours to explore.” In the same conversation, expect the destination and admission cap to carry forward. Visits must fit the available time and listed hours.
- [ ] Switch to **Expanded fine-tuned SBERT (345 triplets)**. Expect the expanded active caption after loading, a fresh conversation, and Qwen still unchecked. Ask “I only have four hours to explore.” The app should ask for context instead of using the earlier destination or budget.
- [ ] Switch back to original and repeat. The selection should take effect without a server restart. Try **New conversation** separately and confirm that it resets the context while keeping the selected encoder and Qwen setting.

## Check both encoders

Use **New conversation** where indicated to isolate an independent request.
Run these checks with Qwen enabled, and repeat one recommendation and one
factual lookup with it disabled. Results can vary in rank as long as the
constraints and evidence below hold.

| Request | Acceptable response |
| --- | --- |
| “Find a riverside hotel in Kampot under $80 per room.” | Kampot stay with listed riverside evidence and room pricing within the cap. Any conditional rate is distinguished. |
| “Find a vegan lunch in Kampot.” Then “Now switch to Siem Reap and keep the vegan lunch preference.” | Each result is for the current destination and has listed vegan and lunch evidence. Both modes use original MiniLM for stays and food. |
| “When does the National Museum of Cambodia close?” | Listed closing time of 17:00 and the official source link. No unrelated recommendation cards. |
| “Plan a one-day trip in Siem Reap from 8 AM to 5 PM. I am an international visitor with a $40 admission budget. I prefer historical temples and want to visit four attractions.” Repeat with “4 attractions.” | Four planned temple visits within the time window and $37 listed shared Angkor Pass admission. The quantity is not interpreted as a venue name. |
| “Recommend three places in Siem Reap where I can enjoy local Cambodian food. I prefer vegetarian options and affordable prices.” | Relevant food cards and an estimated-price disclaimer in the assistant text. Check that it is also in the copied reply. |
| “What is the admission fee and opening time for the Golden Lotus Sky Museum in Phnom Penh?” Repeat with “Royal Palace.” | Acknowledge the unknown name without inventing hours or prices. For the Royal Palace, show the recorded admission and hours with source links where listed. |
| “Find historical sights in Ratanakiri.” | Clear coverage disclosure with no substitute recommendations for another destination. |
| “What are the opening hours of the Sapphire Lantern Planetarium?” | The app explains that it cannot find the venue in the dataset and asks for clarification. No fabricated hours. |
| “We’re spending time on the islands in Preah Sihanouk. Which listed spots there are good leads if we want to put on masks and see what’s beneath the surface?” | Island records with catalogue-supported snorkeling. No claims about current water conditions or availability. |
| “I’d like to walk above the roots in a tidal forest in Koh Kong and get a higher view of the trees if there is a lookout. What’s a good match?” | Original should surface Peam Krasaop Mangrove Boardwalk. Expanded may omit it from the shortlist, a documented ranking limitation. |

## Fallback and sign-off

- [ ] To test missing assets without changing the locked checkpoint, stop the app and set `$env:EXPLORE_CAMBODIA_EXPANDED_ENCODER_PATH = Join-Path $PWD 'data/phase5f-missing-checkpoint'`. Use a path that does not exist. Relaunch, select expanded, and verify the fallback warning and the **Original** active caption. Submit an attraction query and confirm original recommendations work.
- [ ] Stop the fallback test instance, clear the path override or restore your valid path, and relaunch. Leave the selector set to **Original** for submission.
- [ ] Record date, Python version, encoder caption, Qwen setting, and failed steps. Capture screenshots of unexpected messages and relevant cards. Review the checklist before committing or pushing.
