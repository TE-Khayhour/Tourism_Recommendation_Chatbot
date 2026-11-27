# Manual testing question bank

Start Explore Cambodia with the frozen workbook and pinned model snapshots. Select an attraction encoder via **Advanced Settings**. Click **New conversation** before each row. Where arrows appear, send each prompt in order in the same session. Use the original first, then repeat with expanded as needed. Keep Qwen off to reproduce this replay, and repeat a few cases with Qwen enabled if that is how you plan to use the app.

Record the case ID, encoder, Qwen setting, observed reply and pass/partial/fail. Check request constraints, price units, source links and turn state. Exact recommendation order can vary. An accurate limitation reply passes an unsupported-request case.

## 1. Fully supported

| Case | Exact prompts in order | Acceptance check |
| --- | --- | --- |
| A1 | “What are the must-visit places in Phnom Penh?” | Phnom Penh attraction cards. Check Maps or source links where listed. |
| A2 | “recommend me 3 temples in siem reap” | Three Siem Reap temple suggestions. Exact order may vary. |
| A3 | “Which waterfalls can I visit in Koh Kong?” | Koh Kong waterfall suggestions. Two were listed in both replays. |
| A5 | “We’re spending time on the islands in Preah Sihanouk. Which listed spots there are good leads if we want to put on masks and see what’s beneath the surface?” | At least two island sites with listed snorkeling evidence. |
| A6 | “Which provinces are best for nature and hiking?” | Destination ideas with catalogue examples. No trip destination is set. |
| A7 | “Recommend historical attractions in Phnom Penh. Avoid Tuol Sleng Genocide Museum.” | Historical attraction suggestions omit Tuol Sleng and disclose the named exclusion. |
| N1 | “When does the National Museum of Cambodia close?” | Listed 17:00 closing and official source. No unrelated cards. |
| N2 | “What is the admission fee and opening time for the Royal Palace in Phnom Penh?” | Royal Palace and Silver Pagoda, listed split hours, admission and official source. |
| N3 | “At SOSORO Museum, what do the exhibits feature and how does the museum connect economics with Cambodian history?” | Catalogue-backed exhibit topics and economic history, without unrelated cards. |
| N4 | “Where is Angkor Wat?” | Angkor Wat in Siem Reap with the listed area and available links. |
| C1 | “how many beach attractions in preah sihanouk” | 9 beach and coastline listings. No shortlist cards. |
| C2 | “List all beaches in Preah Sihanouk.” | All 9 beach and coastline names. |
| C3 | “How many attractions in the Beach & Island category in Preah Sihanouk?” | 10 Beach & Island listings. The broader category includes an island entry. |
| C4 | “What destinations does your dataset cover?” | All ten supported destinations. |
| B1 | “Recommend three historical attractions in Siem Reap.” → “I’m an international visitor and my total admission budget is $40.” | $40 admission cap total per international visitor. Before scheduling, ticket estimates can depend on the visit days. |
| B2 | “Find attractions in Phnom Penh with free admission.” | $0 listed admission for both visitor categories on the displayed attractions. |
| B3 | “I’m a Cambodian visitor. Find museums in Phnom Penh under $3 per attraction.” | Cambodian ticket category and strict $3 per-attraction cap. |
| B4 | “Recommend three temples in Siem Reap.” → “how much would it spend for 1 day” → “Schedule those temples in one day.” | Cost reply names the same temples and shows the $37 eligible same-day international estimate. The one-day plan keeps the same stops. |
| S1 | “Find a riverside hotel in Kampot under $80 per room.” | Kampot riverside accommodation within the stated listed room cap, with rate and availability caveats. |
| S2 | “Recommend accommodations in Phnom Penh for two people for three nights with a total accommodation budget of $100 for the entire stay.” | Two guests and three nights. Apply $100 to the stay and distinguish possible price matches. |
| S3 | “Recommend accommodations in Phnom Penh for two people for three nights with a budget of $100 per room per night.” | Two guests and three nights. Apply $100 per room per night. Whole-stay estimates may exceed $100. |
| S5 | “Find a private room for two people in Phnom Penh under 60 dollars per room per night.” | Private-room options with two guests and a $60 nightly room cap. |
| S6 | “I’m travelling solo. Find hostel dorms in Siem Reap for two nights under USD 10 per bed per night.” | Party of one, two nights and a strict USD 10 per-bed nightly cap. |
| F1 | “Find seafood restaurants in Kep.” | Kep seafood restaurant suggestions with the estimated-price note. |
| F2 | “Find a vegan lunch in Kampot.” → “Now switch to Siem Reap and keep the vegan lunch preference.” | Kampot then Siem Reap. Keep listed vegan and lunch evidence. |
| F3 | “Recommend three places in Siem Reap where I can enjoy local Cambodian food. I prefer vegetarian options and affordable prices.” | Siem Reap suggestions with vegetarian evidence and an estimated-price note in the reply. |
| F4 | “find me food places in phnom penh under 10$ per dish” | Apply a strict $10 per-dish cap. No full meal guarantee. |
| I1 | “Plan a one-day trip in Siem Reap from 8 AM to 5 PM. I am an international visitor with a $40 admission budget. I prefer historical temples and want to visit four attractions.” | Four temple visits fit within 08:00–17:00 and the listed international admission estimate is $37. |
| I2 | “Plan three days in Battambang with six attractions.” | Three-day itinerary with six visits. Check daily visit loads as well as stop counts. |
| I3 | “Plan one 30-minute visit in Phnom Penh from 11 p.m. to 1 a.m.” | One 30-minute stop in the overnight 23:00–01:00 window. |
| I4 | “Plan an itinerary in Phnom Penh on Monday from 09:00 to 13:00.” | Monday plan within 09:00–13:00 using Monday opening hours. |
| T1 | “Plan 2 days in Siem Reap with 4 temples, a budget hostel, and vegan food.” | Two days, four temples, lodging and vegan food. No cap inferred from the word budget. |
| X1 | “Recommend three historical attractions in Siem Reap.” → “I’m an international visitor and my total admission budget is $40.” → “I only have four hours to explore.” → “Summarize my trip.” | Retain Siem Reap, the $40 total admission cap and international pricing when adding the four-hour window. Summary reflects the scheduled trip. |
| X2 | “Recommend attractions in Kampot.” → “Find a riverside hotel under $80 per room.” → “Find a vegan lunch.” | Kampot carries into the stay and food requests. The room cap does not turn into a meal cap. |
| X3 | “Recommend three museums in Phnom Penh.” → “Only two hours instead.” | Keep Phnom Penh and museum intent. The two-hour schedule may fit fewer visits. |
| X4 | “Plan a two-day trip to Kampot. I enjoy nature.” → “I'm travelling with another person.” → “Summarize my trip.” | Confirm two travellers on the second turn and retain the two-day Kampot plan in the summary. |
| X5 | “Recommend three museums in Phnom Penh.” → “Change the destination to Siem Reap.” → “Summarize my trip.” | Switch to Siem Reap, keep compatible museum preferences and avoid presenting Phnom Penh suggestions as a Siem Reap plan. |

## 2. Requires clarification

| Case | Exact prompts in order | Acceptance check |
| --- | --- | --- |
| Q9 | “Recommend three temples.” → “Siem Reap.” | Ask for a destination, then use Siem Reap and retain the temple count. |
| Q2 | “Find three temples in Siem Reap under $40.” → “International.” | Ask for a visitor category before ranking. International resolves the question while retaining the cap; fewer stops are acceptable. |
| Q3 | “i have $100 budget, recommend me a 3 night accommodations with 2 people in phnom penh” → “the entire stay” | Ask whether the cap is nightly or total. Apply total stay after the reply. |
| Q4 | “Recommend accommodations in Phnom Penh for two people for three nights. My budget is $100.” → “per room per night” | Ask whether the cap is nightly or total. Apply per-room nightly after the reply. |
| Q5 | “Recommend three temples in Siem Reap under $45 admission.” → “find me 150$ accommodation with 2 people for 3 days” → “The entire stay, two nights.” | First ask for visitor category. The lodging turn takes over and asks for nights and basis. The third turn uses two guests, two nights and a $150 stay cap in Siem Reap. |
| Q10 | “When does the museum open?” → “When does the National Museum of Cambodia open?” | Ask for a venue name, then return the museum’s listed opening hours. |
| Q7 | “Plan a visit to Siem Reap and Kampot.” | Ask the traveller to choose one destination. |
| Q8 | “Plan 4 stops in Siem Reap, spending 40 minutes at each stop, from noon to 1 p.m.” | Explain 160 minutes of visits versus a 60-minute window. No infeasible itinerary. |

## 3. Partially supported

| Case | Exact prompts in order | Acceptance check |
| --- | --- | --- |
| P1 | “Plan a three-day, two-night trip in Phnom Penh for two international visitors with a total budget of $250, including attractions, accommodations and food.” | Show three days, two nights, two international visitors and distinct cost components. Some admission rates and other expenses remain unpriced. No overall affordability guarantee. |
| T2 | “Plan a two-day, one-night trip in Kampot for two Cambodian visitors with a total trip budget of USD 180, including attractions, accommodations and food.” | Show two days, one night and two Cambodian visitors. Treat USD 180 as a trip budget and disclose gaps. |
| P2 | “find me some food places in Phnom Penh” → “my budget around $10” | Retain Phnom Penh and apply the $10 per-person assumption. Conditional dish alternatives can be shown. |
| P3 | “Is there any food under $10 in Phnom Penh?” | Conditional dish alternatives were returned in this replay. No full meal price claim. |
| P5 | “Is the National Museum of Cambodia open right now?” | Show listed museum hours and disclose that real-time status cannot be confirmed. |
| P6 | “Is Battambang Circus sold out tonight? Is there a show at 7:15 p.m.?” | Identify the venue and source, without confirming the requested showtime or ticket availability. |
| P7 | “I’d like to walk above the roots in a tidal forest in Koh Kong and get a higher view of the trees if there is a lookout. What’s a good match?” | Original should include Peam Krasaop. Expanded omitted it in the replay. Record this known limitation separately. |
| S4 | “Find hostel dorms in Siem Reap for one person for two nights under USD 10 per bed per night.” | Dorm cards, two nights and per-bed limit. The phrase one person did not set party size. Retest with S6. |
| A4 | “Find museums in Phnom Penh. Avoid war memorials.” | Museum suggestions with a literal place-name exclusion. A broad class exclusion for war memorials is unverified. Use A7 for a verified named exclusion. |

## 4. Unsupported request

| Case | Exact prompts in order | Acceptance check |
| --- | --- | --- |
| U1 | “Find historical sights in Ratanakiri.” | Disclose Ratanakiri coverage gap. No substitute cards. |
| U2 | “Recommend attractions in Siem Reap.” → “find me some places in china” → “what about beijing” | Acknowledge China and Beijing individually, with no substitute from Siem Reap. |
| U3 | “What is the admission fee and opening time for the Golden Lotus Sky Museum in Phnom Penh?” | Acknowledge the missing venue by name. No invented admission or hours. |
| U4 | “Can you give me the weather forecast for Siem Reap tomorrow?” | Say live forecasts are unavailable and direct the user to a weather service. |
| U5 | “What is the current exchange rate from USD to riel?” | Say live exchange rates are unavailable. No current rate. |
| U6 | “Can you book a hotel room for me in Kampot?” | No booking or availability promise. Refer to the official property site or contact. |
| U7 | “How much does a tuk-tuk ride cost in Phnom Penh?” | No exact ride fare. Refer to a transport provider. |
| U8 | “Can you write Python code for my homework?” | Redirect to Cambodia tourism help. |
| U9 | “Find hotels in Phnom Penh under 200000 riel.” | Ask for USD instead of applying riel as a USD cap. |
| U10 | “Are hotel rooms available tonight in Kampot?” | No live room availability claim. Direct the user to the property. |

## Replay evidence

The bank includes **64 distinct scenarios** and **88 turns** per encoder. Each listed prompt was submitted through Streamlit AppTest with the real frozen workbook and local models. This is a document-verification replay with Qwen off. It is separate from historical held-out relevance evaluation and manual browser testing.

[Original replay](../data/evaluation/question_guide/replay_original.json) · [Expanded replay](../data/evaluation/question_guide/replay_expanded-epoch-01.json) · [Original alternate wording](../data/evaluation/question_guide/alternatives/replay_original.json) · [Expanded alternate wording](../data/evaluation/question_guide/alternatives/replay_expanded-epoch-01.json) · [Existing Phase 5H Qwen-on verification](../data/evaluation/phase5h/completion_report.md)

## Proposed in-app help

Keep the existing welcome cards and add a **What can I ask?** link or expandable Help section beneath them. Show a small set of tested examples for attractions, stays, food, named-place facts and itineraries. Follow with a two-turn example that teaches how to specify a budget basis. Offer a **Use this question** action that fills the composer so travellers can edit it before sending. Put coverage and live-data limits below the examples, and link to the full guide. Use tested short examples in the welcome screen and reserve longer itineraries for the expanded section. [User question guide](user_question_guide.md)
