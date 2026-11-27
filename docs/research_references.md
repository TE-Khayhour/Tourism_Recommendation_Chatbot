# Research references

These sources provide literature context and metric definitions for the final report. Cite the repository reports for project-specific methods and findings. The chronology of the project does not establish that references added during handover informed earlier design decisions.

## Tourism and recommender systems

- Gavalas, D., Konstantopoulos, C., Mastakas, K., & Pantziou, G. (2014). Mobile recommender systems in tourism. *Journal of Network and Computer Applications, 39*, 319–333. Use for destination discovery, context and personalization in tourism. [Publisher record](https://doi.org/10.1016/j.jnca.2013.04.006)
- Cui, Y., Liang, S., & Zhang, Y. (2024). Multimodal representation learning for tourism recommendation with two-tower architecture. *PLOS ONE, 19*(2), e0299370. DOI `10.1371/journal.pone.0299370` verified. This study combines text and image features in a tourism recommender. Explore Cambodia uses catalogue text and explicit constraints. [PLOS article](https://doi.org/10.1371/journal.pone.0299370)
- Burke, R. (2002). Hybrid recommender systems: Survey and experiments. *User Modeling and User-Adapted Interaction, 12*, 331–370. Use for combining recommendation techniques. The project's hybrid combines content similarity with structured rules, evidence ordering, and diversification. [Springer article](https://link.springer.com/article/10.1023/A:1021240730564)
- Anand, V., & Maurya, A. K. A survey on recommender systems using graph neural network. *ACM Transactions on Information Systems, 43*(1), Article 9, 1–49. DOI `10.1145/3694784` verified. ACM records online publication on 26 November 2024. Cite as broader recommender-system context. The project uses neither graph modeling nor interaction-based collaborative filtering. [ACM article](https://doi.org/10.1145%2F3694784)

## Sentence embeddings, semantic retrieval and RAG

- Reimers, N., & Gurevych, I. (2019). Sentence-BERT: Sentence embeddings using Siamese BERT-networks. *EMNLP-IJCNLP*, 3982–3992. The original SBERT paper describes independently encoded sentences, cosine comparison, and Siamese and triplet training. DOI `10.18653/v1/D19-1410` verified. [ACL Anthology](https://aclanthology.org/D19-1410/)
- Karpukhin, V., Oguz, B., Min, S., Lewis, P., Wu, L., Edunov, S., Chen, D., & Yih, W.-T. (2020). Dense passage retrieval for open-domain question answering. *EMNLP*, 6769–6781. Use for dense retrieval as a related approach. [ACL Anthology](https://aclanthology.org/2020.emnlp-main.550/)
- Lewis, P., et al. (2020). Retrieval-augmented generation for knowledge-intensive NLP tasks. *Advances in Neural Information Processing Systems, 33*, 9459–9474. Use for the idea of conditioning generation on retrieved evidence. The chatbot retrieves catalogue records and gives Qwen selected excerpts for grounded explanations. [Authors’ paper](https://arxiv.org/abs/2005.11401)
- The actual runtime artifacts are documented by their model cards. The pinned revisions are recorded in the project reports. [MiniLM model card](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) · [Qwen2.5-3B-Instruct model card](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct)

## Ranking metrics

- Manning, C. D., Raghavan, P., & Schütze, H. (2008). *Introduction to Information Retrieval*. Cambridge University Press, Chapter 8. Supports precision and recall definitions, precision at a cutoff, and graded NDCG. The project fixes the precision denominator at K and computes recall against the relevant eligible pool. [Precision and recall](https://nlp.stanford.edu/IR-book/html/htmledition/evaluation-of-unranked-retrieval-sets-1.html) · [Ranked evaluation](https://nlp.stanford.edu/IR-book/html/htmledition/evaluation-of-ranked-retrieval-results-1.html)
- Järvelin, K., & Kekäläinen, J. (2002). Cumulated gain-based evaluation of IR techniques. *ACM Transactions on Information Systems, 20*(4), 422–446. DOI `10.1145/582415.582418`. Cite for the ranked, graded gain framework. Specify the project's exact gain and discount when reproducing the metric. [Institutional publication record](https://researchportal.tuni.fi/fi/publications/cumulated-gain-based-evaluation-of-ir-techniques/)
- He, X., Liao, L., Zhang, H., Nie, L., Hu, X., & Chua, T.-S. (2017). Neural collaborative filtering. *WWW*, 173–182. DOI `10.1145/3038912.3052569`. The paper's Hit Ratio checks whether the held-out item appears in a top-K list. The project extends the per-query hit to any candidate with grade 1 or 2, then averages over evaluable queries. [Authors’ paper](https://arxiv.org/abs/1708.05031)
