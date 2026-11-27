# Explore Cambodia model comparison demo

Compare the original pretrained MiniLM with expanded MiniLM epoch 01, trained on 345 triplets, through the Phase 5H chatbot. These examples illustrate when changing the attraction encoder helps, when it hurts, and when a shared app rule determines the outcome.

## How to run the live demo

Use the frozen workbook and both pinned encoder snapshots. Launch from the repository root with `.\.venv\Scripts\python.exe -m streamlit run app/main.py`. In **Advanced Settings**, leave Qwen on and choose an attraction encoder. Start a fresh conversation before every question. After sending it, verify the **Active attraction encoder** caption. A fallback warning means the expanded comparison did not run. Repeat the exact question in a fresh conversation for the other encoder. [Model setup and checkpoint paths](../README.md#attraction-encoder-configuration)

| Live order | Question | Talking point |
| --- | --- | --- |
| 1. Better top rank with expanded | D10, traditional buildings in Battambang | The same eligible records reached both encoders. Expanded moved the workbook’s heritage house from second to first and showed two architectural alternatives. |
| 2. Comparable | D08, snorkeling described without naming it | Both modes found the same three islands or island sites with listed snorkeling evidence. Their order differed. |
| 3. Original wins | D09, raised mangrove walk and lookout | Original found elevated walkways and an observation tower at rank one. Expanded omitted that record from its three displayed recommendations, although it was eligible. |
| 4. Shared limitation, if time allows | D11, salt harvest, cycling and a salt-worker encounter | The shared pipeline passed only one candidate to either encoder. Its listing supports cycling. Neither encoder could use its scores to add excluded records or establish the other requested experiences. |

D06 is a backup demonstration. Expanded surfaced a modern pagoda inside its ancient sanctuary, a more literal answer to the co-location request. The original still found a relevant historic monastery.

## Verified side-by-side results

These are the recommendations displayed by the app with **Qwen enabled**, in order. Evidence below paraphrases the frozen catalogue. Where fewer than three cards appeared, the list shows the actual count.

### D01 · History and culture in Phnom Penh

> Recommend three historical and cultural attractions in Phnom Penh.

**Intent** covers several kinds of cultural and historical learning.

- **Original** ① SOSORO Museum — currency, trade and economic history. ② Bophana Audiovisual Resource Center — historical film, sound and photography. ③ National Museum of Cambodia — Khmer art and archaeology.
- **Expanded** ① Bophana Audiovisual Resource Center — historical media archives. ② SOSORO Museum — monetary history. ③ Chaktomuk Walking Street — riverside stalls, food and occasional performances.

**Original has the stronger third result** for historical learning. Both find the two specialized institutions. Walking Street offers a setting for contemporary local life, with weaker evidence for history.

### D02 · Khmer architecture and royal history

> I want to experience traditional Khmer architecture and learn about Cambodia's royal history in Phnom Penh. Recommend three places.

**Intent** combines architectural examples with a royal-history connection.

- **Original** ① Royal Palace and Silver Pagoda — Khmer spires, a Throne Hall and royal ceremonial grounds. ② Cambodia-Vietnam Friendship Monument — a sculpture commemorating relations between the countries. ③ King Father Norodom Sihanouk Statue — a memorial to the king and his role in modern history.
- **Expanded** ① Wat Botum — temple architecture and links to royal and Buddhist traditions. ② Wat Ounalom — Buddhist history and religious architecture. ③ Royal Palace and Silver Pagoda — Khmer spires and royal ceremonial grounds.

**Both are useful with different emphasis.** Expanded gives more architectural breadth. Original leads with the palace and adds a named royal figure. The friendship monument addresses general history more directly than the two requested themes.

### D03 · Rural family life implied

> I want to experience how Cambodian families lived in the countryside a long time ago. Where should I go in Battambang?

**Intent** implies rural domestic heritage and a place where visitors can see how people lived.

- **Original** ① Mrs. Bun Roeung’s Ancient House — century-old wooden Khmer home with antique interiors and family history. ② Wat Samrong Knong and Well of Shadows — historic pagoda and memorial. ③ Phnom Sampeau and Bat Caves — countryside views, hilltop pagodas and caves.
- **Expanded** ① Mrs. Bun Roeung’s Ancient House — historic home with interior tours. ② Romcheik 5 Artspace — contemporary Cambodian art. ③ Original Bamboo Train (O’Dambang) — a rail-cart ride through paddies and villages.

**Comparable on the main need.** The house is the direct answer in both. The train conveys a rural setting. The other suggestions cover adjacent themes, with little evidence of historic family life.

### D04 · Quiet coastal nature

> Recommend three peaceful nature attractions in Kep.

**Intent** favors quiet natural settings.

- **Original** ① Koh Tonsay (Rabbit Island) — a tranquil car-free island and coastal trail. ② Angkol Beach — a quiet sandy beach with trees and mangroves. No third card.
- **Expanded** ① Koh Tonsay (Rabbit Island) — calm beaches and a walking trail. ② Angkol Beach — a quiet wooded coastline. No third card.

**Comparable.** The rank-call trace contained two eligible records. Their catalogue descriptions support a quiet setting, while actual crowd levels can vary.

### D05 · General highlights

> What are the must-visit places in Phnom Penh?

**Intent** is broad sightseeing across different kinds of landmarks.

- **Original** ① Royal Palace and Silver Pagoda — ceremonial complex and Khmer architecture. ② Tuol Sleng Genocide Museum — preserved S-21 buildings and historical archives. ③ Wat Phnom — the city’s namesake pagoda and gardens.
- **Expanded** ① Royal Palace and Silver Pagoda — royal complex. ② Wat Phnom — landmark pagoda and park. ③ Tuol Sleng Genocide Museum — memorial and historical museum.

**Comparable.** Both displayed the same three places and led with the palace. The shared highlights policy combines semantic order with catalogue signals and variety.

### D06 · An active religious compound with a much older sanctuary

> I'd like to see several eras of worship in one place in Kampong Cham. Where could I stand in a working religious compound and still recognize a much older sanctuary?

**Intent** asks for present-day worship and ancient structures in one compound.

- **Original** ① Wat Hanchey and Phnom Hanchey — Buddhist monastery with pre-Angkorian brick shrines and modern sculptures. No further cards.
- **Expanded** ① Nokor Bachey Temple (Wat Nokor) — an active Buddhist pagoda inside an 11th-century Angkorian sanctuary. No further cards.

**Expanded is the more literal match.** Its record explicitly places an active pagoda inside the ancient sanctuary. The original’s monastery also shows different eras in one compound. Actual ceremony times are outside the evidence.

### D07 · Mine detection and community impact

> In Siem Reap, I want to understand how unexploded mines are detected and how they still affect Cambodian communities. Which places would help me learn both?

**Intent** asks for detection methods and the continuing effects of mines.

- **Original and expanded** ① Cambodia Landmine Museum — exhibits describe the continuing impact on communities. ② APOPO Visitor Center — guided demonstrations explain trained rats’ role in detecting mines and unexploded ordnance. ③ Angkor National Museum — Khmer history and archaeology, with no catalogue evidence for either requested mine-related topic.

**Comparable in the main replay.** With Qwen off, original placed Angkor National Museum second and APOPO third. Expanded kept APOPO second. The Qwen-on trace added the same topic hint for both encoders and kept the same candidate pool. This example illustrates an effect of query assistance on displayed order.

### D08 · Snorkeling implied by the activity

> We're spending time on the islands in Preah Sihanouk. Which listed spots there are good leads if we want to put on masks and see what's beneath the surface?

**Intent** is snorkeling on islands, expressed without the word “snorkeling.”

- **Original** ① M’Pai Bay — snorkeling at a fishing bay on Koh Rong Sanloem. ② Koh Ta Kiev — snorkeling reefs off a forested island. ③ Lonely Beach (Koh Rong) — coral snorkeling off a secluded bay.
- **Expanded** ① Koh Ta Kiev — island reefs. ② Lonely Beach (Koh Rong) — listed coral snorkeling. ③ M’Pai Bay — island bay with snorkeling.

**Comparable.** Shared activity rules passed exactly these three records to both encoders. The encoder changed the order. Current water conditions and equipment availability remain unverified.

### D09 · Raised walk and lookout in the mangroves

> I'd like to walk above the roots in a tidal forest in Koh Kong and get a higher view of the trees if there is a lookout. What's a good match?

**Intent** requires a raised mangrove walk and a lookout.

- **Original** ① Peam Krasaop Mangrove Boardwalk (Boeng Kayak) — raised wooden boardwalks and an observation tower. ② Tatai Waterfall — two-stage waterfall reached by a boat ride. ③ Steung Areng Community-Based Ecotourism — valley trekking, kayaking and wildlife spotting.
- **Expanded** ① Botum Sakor National Park — mangrove waterways, evergreen forest and wildlife. ② Koh Por Waterfall (Kbal Chhay, Koh Kong) — a forest waterfall and swimming pools. ③ Koh Smach — a forested island and secluded beaches.

**Original is clearly stronger.** Peam Krasaop was eligible in both runs and its description supports both features. None of the expanded top three provides evidence for a raised walk or lookout.

### D10 · Traditional buildings and the countryside

> Find attractions in Battambang to see traditional buildings near the countryside.

**Intent** favors historic or traditional architecture with a rural setting.

- **Original** ① Phnom Sampeau and Bat Caves — hilltop pagodas and countryside views. ② Mrs. Bun Roeung’s Ancient House — traditional wooden Khmer home in Wat Kor village. ③ Romcheik 5 Artspace — a contemporary art gallery.
- **Expanded** ① Mrs. Bun Roeung’s Ancient House — village home with original heritage features. ② Wat Damrey Sor (White Elephant Pagoda) — historic ornate Buddhist architecture in the town centre. ③ Battambang Provincial Hall — colonial-era architecture and heritage exhibits.

**Expanded leads with the best direct match** and uses the remaining positions for architecture. Original’s first result has stronger countryside evidence than expanded’s last two. The village house is the only result in either list whose description clearly supports both parts.

### D11 · Salt harvest, cycling and a worker encounter

> Find three places in Kampot where I can see salt being harvested, cycle through the fields, and learn from a salt worker.

**Intent** combines a working salt landscape, cycling through it and an encounter with a worker.

- **Original and expanded** ① Secret Lake (Brateak Krola) — countryside reservoir and scenic cycling by pepper farms. No second or third card.

**Both miss two requested elements.** The record supports cycling, with no evidence for salt harvesting or a worker encounter. The shared app pipeline sent one candidate to both encoders, so this result shows a shared interpretation or candidate-eligibility limitation.

## Evidence and interpretation

All 11 prompts ran in fresh Streamlit AppTest conversations with the same frozen workbook and matched Qwen settings. Actual active encoder captions were checked in all 44 turns. No fallback occurred. The rank-call traces show that the processed query, eligible candidate IDs and ranking options matched across encoders for each question under the same Qwen setting. Observed differences can therefore be discussed as encoder effects within the same app rules. Qwen may still influence query preparation or choose the explanatory excerpt. Toggling Qwen changed the displayed order only for original on D07 in this replay.

Some demonstration prompts reuse or paraphrase known regression questions. The examples are qualitative post-development checks, and the comparisons are descriptive readings of catalogue evidence. They carry no new relevance judgments or aggregate test scores. [Original with Qwen](../data/evaluation/model_comparison_demo/original_qwen_true.json) · [Expanded with Qwen](../data/evaluation/model_comparison_demo/expanded-epoch-01_qwen_true.json) · [Original without Qwen](../data/evaluation/model_comparison_demo/original_qwen_false.json) · [Expanded without Qwen](../data/evaluation/model_comparison_demo/expanded-epoch-01_qwen_false.json)

## Frozen Phase 5D held-out results

This separate offline study used the frozen **20-query Phase 5D attraction evaluation set**. Precision and Hit Rate used 20 common queries. Recall and NDCG used 19 because of incomplete judgments. The judged candidate coverage was 289/292. The raw arms score query and catalogue text with encoder cosine similarity. The adapted hybrid arms use the frozen offline hybrid pipeline. [Frozen results CSV](../data/evaluation/phase5d/heldout_evaluation/summary.csv) · [Evaluation report](../data/evaluation/phase5d/heldout_evaluation/final_heldout_report.md)

| Arm | Encoder | Precision@3 | Recall@3 | NDCG@3 | Hit Rate@3 |
| --- | --- | ---: | ---: | ---: | ---: |
| Raw B | Original pretrained | 0.4167 | 0.5614 | 0.5166 | 0.8000 |
| Raw C | Initial fine-tuned, epoch 03 | 0.5333 | 0.6974 | 0.6783 | 0.8500 |
| Raw F | Expanded fine-tuned, epoch 01 | 0.5167 | 0.6754 | 0.6771 | 0.9000 |
| Hybrid D | Original pretrained | 0.4500 | 0.6009 | 0.5901 | 0.8500 |
| Hybrid E | Initial fine-tuned, epoch 03 | 0.4500 | 0.6009 | 0.6013 | 0.8000 |
| Hybrid G | Expanded fine-tuned, epoch 01 | 0.4833 | 0.6316 | 0.6688 | 0.8500 |

Expanded led the offline **hybrid** arms in NDCG@3, while initial fine-tuning had the highest raw NDCG@3. Original remains the chatbot default because it covered all 10 core cases in the production regression and expanded covered 9, with the specific Peam Krasaop miss reproduced here. The production deployment decision considers those application results alongside the offline comparison. [Production decision](../data/evaluation/phase5d/production_integration/production_integration_report.md) · [Phase 5H regression](../data/evaluation/phase5h/completion_report.md) · [Demo integrity record](../data/evaluation/model_comparison_demo/integrity_after.json)
