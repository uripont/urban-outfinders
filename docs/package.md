# Using the package

[Back to the README](../README.md)

Everything the notebooks and the web app use lives in `src/fashion_search/`:

| Part | Modules |
|---|---|
| 1. Text processing and analysis | `text.py` (pre-processing), `corpus.py` (product records) |
| 2. Indexing and evaluation | `index.py` (inverted index, AND matching), `ranking.py` (TF-IDF), `evaluation.py` (metrics) |
| 3. Ranking and filtering | `ranking.py` (TF-IDF baseline), `bm25.py`, `custom_score.py`, `word2vec.py` |
| 4. RAG, user interface and web analytics | `search.py` (search function), `rag.py` (LLM summaries), `analytics.py` (usage data), `web/` (Flask app) |

It can also be used directly, for example to search and evaluate one query
(after the [setup](setup.md)):

```python
from fashion_search import corpus, evaluation
from fashion_search.ranking import SearchEngine

engine = SearchEngine(corpus.load_corpus())        # builds the inverted index
print(engine.results("men slim jeans blue", k=5))  # top 5 with title, brand and TF-IDF score

labels = evaluation.load_labels("data/validation_labels.csv")[2]
ranked = [pid for pid in engine.search("men slim jeans blue") if pid in labels]
print(evaluation.evaluate({2: (ranked, labels)}))  # P@K, R@K, AP@K, F1@K, NDCG@K
```

`evaluation.py` also has `mean_average_precision` and `mean_reciprocal_rank`
for several queries at once. The test queries' relevance labels are in
`data/test_labels.csv` (`part_2.ipynb` only writes a draft of that file when
it does not exist, so re-running it keeps the hand judgements).
