# What can I ask Explore Cambodia?

Ask in English. Start with a destination and what you want to find, then add your time, price limit or preferences. Informal wording such as “recommend me 3 temples” works. In the examples separated by arrows, send each quoted message as a separate turn in the same conversation.

The dataset covers **Battambang, Kampong Cham, Kampong Chhnang, Kampong Speu, Kampot, Kep, Koh Kong, Phnom Penh, Preah Sihanouk and Siem Reap**. Prices, hours and links come from the listings where available.

## 1. Fully supported requests

These examples produced the requested type of answer in both encoder replays. The number and order of suggestions can vary.

| What you want | Questions you can try |
| --- | --- |
| General sightseeing and destination ideas | “What are the must-visit places in Phnom Penh?” · “Which provinces are best for nature and hiking?” |
| Attractions by type | “recommend me 3 temples in siem reap” · “Which waterfalls can I visit in Koh Kong?” |
| Explicit exclusions | “Recommend historical attractions in Phnom Penh. Avoid Tuol Sleng Genocide Museum.” |
| Island snorkeling | “We’re spending time on the islands in Preah Sihanouk. Which listed spots there are good leads if we want to put on masks and see what’s beneath the surface?” |
| Named-place facts | “When does the National Museum of Cambodia close?” · “What is the admission fee and opening time for the Royal Palace in Phnom Penh?” · “Where is Angkor Wat?” |
| Exhibits and history | “At SOSORO Museum, what do the exhibits feature and how does the museum connect economics with Cambodian history?” |
| Counts and coverage | “how many beach attractions in preah sihanouk” · “List all beaches in Preah Sihanouk.” · “How many attractions in the Beach & Island category in Preah Sihanouk?” · “What destinations does your dataset cover?” |
| Admission and ticket category | “Find attractions in Phnom Penh with free admission.” · “I’m a Cambodian visitor. Find museums in Phnom Penh under $3 per attraction.” |
| Add an admission limit | “Recommend three historical attractions in Siem Reap.” → “I’m an international visitor and my total admission budget is $40.” |
| Hotel or private room | “Find a riverside hotel in Kampot under $80 per room.” · “Find a private room for two people in Phnom Penh under 60 dollars per room per night.” |
| Entire stay versus nightly room rate | “Recommend accommodations in Phnom Penh for two people for three nights with a total accommodation budget of $100 for the entire stay.” · “Recommend accommodations in Phnom Penh for two people for three nights with a budget of $100 per room per night.” |
| Solo dorm stay | “I’m travelling solo. Find hostel dorms in Siem Reap for two nights under USD 10 per bed per night.” |
| Food and dietary preferences | “Find seafood restaurants in Kep.” · “Recommend three places in Siem Reap where I can enjoy local Cambodian food. I prefer vegetarian options and affordable prices.” |
| Dish-price limit | “find me food places in phnom penh under 10$ per dish” |
| Keep a diet preference in a new city | “Find a vegan lunch in Kampot.” → “Now switch to Siem Reap and keep the vegan lunch preference.” |
| A day with an admission cap | “Plan a one-day trip in Siem Reap from 8 AM to 5 PM. I am an international visitor with a $40 admission budget. I prefer historical temples and want to visit four attractions.” |
| Multi-day or time-specific visits | “Plan three days in Battambang with six attractions.” · “Plan an itinerary in Phnom Penh on Monday from 09:00 to 13:00.” · “Plan one 30-minute visit in Phnom Penh from 11 p.m. to 1 a.m.” |
| Attractions, stays and food in one plan | “Plan 2 days in Siem Reap with 4 temples, a budget hostel, and vegan food.” |
| Price and schedule the places just shown | “Recommend three temples in Siem Reap.” → “how much would it spend for 1 day” → “Schedule those temples in one day.” |
| Adjust time or party size | “Recommend three museums in Phnom Penh.” → “Only two hours instead.” Or try “Plan a two-day trip to Kampot. I enjoy nature.” → “I'm travelling with another person.” → “Summarize my trip.” |
| Switch recommendation categories | “Recommend attractions in Kampot.” → “Find a riverside hotel under $80 per room.” → “Find a vegan lunch.” |

Preah Sihanouk has **9 Beach & Coastline listings** and **10 Beach & Island listings** in the frozen dataset. “List all beaches” gives the nine individual records. A recommendation request gives a shortlist. Counts reflect only the catalogue.

Use USD. Put **per attraction**, **entire stay**, **per room per night**, **per bed per night**, **per person** or **per dish** next to the amount as applicable. Admission budgets apply per visitor. Prices, opening hours, visit lengths and transfer buffers are planning information. Confirm current conditions with the venue. The replay of the four-temple day showed **$37 listed shared-pass admission per international visitor**.

The destination and compatible preferences can carry forward. A room cap stays with lodging, and dietary preferences stay with food. **New conversation** or an attraction encoder switch clears the trip context. The Qwen setting is independent.

## 2. Requests that require clarification

| Ask this | How to continue |
| --- | --- |
| “Recommend three temples.” | Reply “Siem Reap.” when asked to choose a destination. |
| “Find three temples in Siem Reap under $40.” | Reply “International.” to choose the ticket category. The shortlist may contain fewer than three affordable stops. |
| “i have $100 budget, recommend me a 3 night accommodations with 2 people in phnom penh” | Reply “the entire stay” if $100 covers all three nights. |
| “Recommend accommodations in Phnom Penh for two people for three nights. My budget is $100.” | Reply “per room per night” if you mean a nightly room cap. |
| “Recommend three temples in Siem Reap under $45 admission.” → “find me 150$ accommodation with 2 people for 3 days” | The lodging request takes over and keeps Siem Reap. Reply “The entire stay, two nights.” to supply the budget basis and nights. |
| “When does the museum open?” | Name it explicitly, for example “When does the National Museum of Cambodia open?” |
| “Plan a visit to Siem Reap and Kampot.” | Choose one destination first, then plan the other separately. |
| “Plan 4 stops in Siem Reap, spending 40 minutes at each stop, from noon to 1 p.m.” | Four visits alone need 160 minutes. Reduce stops or duration, or allow more time. |

## 3. Partially supported requests

| Ask this | What you can get |
| --- | --- |
| “Plan a three-day, two-night trip in Phnom Penh for two international visitors with a total budget of $250, including attractions, accommodations and food.” | A plan with stays, food and a known-cost breakdown. The replay showed $52 in known group admission and at most $198 before missing admission and other costs. Overall trip affordability remains unverified. |
| “Plan a two-day, one-night trip in Kampot for two Cambodian visitors with a total trip budget of USD 180, including attractions, accommodations and food.” | A trip plan and budget caveats. Provide separate section caps if you want tighter filtering. |
| “find me some food places in Phnom Penh” → “my budget around $10” | A per-person budget with separately labelled conditional dish options when applicable. The replay found dish options without a confirmed full meal under the cap. |
| “Is the National Museum of Cambodia open right now?” · “Is Battambang Circus sold out tonight? Is there a show at 7:15 p.m.?” | Listed details or a source link. Opening status, live showtimes and ticket availability need confirmation. |
| “I’d like to walk above the roots in a tidal forest in Koh Kong and get a higher view of the trees if there is a lookout. What’s a good match?” | Original MiniLM surfaced Peam Krasaop Mangrove Boardwalk. The optional expanded encoder omitted it from its shortlist. |
| “Find hostel dorms in Siem Reap for one person for two nights under USD 10 per bed per night.” | The hostel, nightly basis and nights worked, but “for one person” did not set the party count in the replay. Use the verified “I’m travelling solo” wording above. |

## 4. Unsupported requests

| Ask this | What to expect |
| --- | --- |
| “Find historical sights in Ratanakiri.” · “find me some places in china” · “what about beijing” | A coverage reply and a prompt to choose from the covered destinations. |
| “What is the admission fee and opening time for the Golden Lotus Sky Museum in Phnom Penh?” | A named missing-venue reply and a request to check the name. |
| “Can you give me the weather forecast for Siem Reap tomorrow?” · “What is the current exchange rate from USD to riel?” | A referral to a weather or exchange-rate service. |
| “Can you book a hotel room for me in Kampot?” · “How much does a tuk-tuk ride cost in Phnom Penh?” | A booking or fare limitation with directions to an appropriate provider. |
| “Are hotel rooms available tonight in Kampot?” | The app cannot check live room inventory. Contact the property directly. |
| “Find hotels in Phnom Penh under 200000 riel.” | A prompt to enter the budget in USD. |
| “Can you write Python code for my homework?” | A redirect to Cambodia tourism help. |

## Verification

The wording was replayed through the production Streamlit entry point with the frozen workbook, using both attraction encoders with Qwen disabled. [Manual testing question bank and replay evidence](manual_testing_question_bank.md)
