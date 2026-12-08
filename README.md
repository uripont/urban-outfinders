<a href="https://www.upf.edu/"><img src="docs/assets/upf-logo.png" height="60" alt="Universitat Pompeu Fabra"></a>

---

# Urban Outfinders

#### A search engine for fashion products, built for the **Universitat Pompeu Fabra Information Retrieval and Web Analytics** course (2026)

<img src="docs/assets/demo.gif" alt="Searching for a men polo t-shirt: the results with the LLM pick, hovering the first product to see its other pictures, and opening its page">

**[Try it in your browser](https://uripont.github.io/urban-outfinders/)**, with nothing to install: the whole app runs client side.

How do you find the right kurta among 28,080 products of an Indian fashion
store? Over four parts, this project builds a search engine for that catalogue
from scratch and turns it into a web app that people can actually use:

- **Text processing** of titles, descriptions and product details (brands
  completed from the product URLs, so brand search works).
- **An inverted index** with conjunctive matching, evaluated with P@K, R@K,
  AP, F1, NDCG, MAP and MRR on relevance labels we judged by hand.
- **Four rankers:** TF-IDF, BM25, a custom score that blends BM25 with rating,
  discount and stock, and word2vec embeddings.
- **A Flask web app** with a search page, results with an "Our pick" written by
  an LLM from the retrieved products (RAG through Groq), a page per product and
  an analytics dashboard fed by a star schema of page views, searches, clicks,
  dwell times, visits and missions.

## Results

Average over our five test queries (Part 3):

| Ranker | P@20 | AP | NDCG@20 |
| --- | ---: | ---: | ---: |
| TF-IDF | 0.88 | 0.964 | 0.973 |
| BM25 | 0.90 | **0.990** | **0.998** |
| Custom score (default in the app) | 0.90 | 0.988 | **0.998** |
| Word2Vec | 0.86 | 0.909 | 0.940 |

BM25 stops TF-IDF from favouring short products (on the broadest query it
pushes two wrong-fit polos from 3rd and 11th down to 57th and 97th). The
custom score keeps the quality of BM25 while almost removing out-of-stock
products from the top 20 (0.2 per query against 1.6) and raising their average
rating from 3.72 to 4.00, which is why the web app uses it by default. The
first result was relevant for every evaluated query (MRR 1.000).

In the web app, the change that improved the LLM summaries most was giving
the model the products' data (price, discount, rating and stock), so it
compares real information instead of guessing from titles.

## What it adds, and what limited it

- **What it adds.** A complete and reproducible path from a raw JSON
  catalogue to a working shop search, with every number in the reports
  produced by the notebooks in this repository. The web app can also run
  entirely in the browser (Python on WebAssembly), so it can be tried
  without a server.
- **What limited it.** The labels come from the TF-IDF top 40, so for the
  broad queries most products the other rankers bring up were never judged.
  The AND matching means no ranker can bring back a product missing one query
  word, and relaxed matching does not correct typos. The LLM comparison uses
  a few queries on a free, rate-limited API.
- **Not done.** Usage data lives in memory (lost when the app stops) and the
  dashboard in the report shows simulated visitors, so the clicks and dwell
  times were never used to tune the custom score's weights.
- **Status.** Finished as a course deliverable and archived (read only). Not
  under active development.

## Read more

Each part has a report and a notebook that produces its numbers and figures.
The tag is the code as delivered for that part (later parts kept improving the
shared package, so `main` has the final code).

| Part | Report | Notebook | Tag |
| --- | --- | --- | --- |
| 1. Text processing and exploratory analysis | [PDF](reports/part-1/part-1.pdf) | [`part_1.ipynb`](notebooks/part_1.ipynb) | `IRWA-2026-part-1` |
| 2. Indexing and evaluation | [PDF](reports/part-2/part-2.pdf) | [`part_2.ipynb`](notebooks/part_2.ipynb) | `IRWA-2026-part-2` |
| 3. Ranking and filtering | [PDF](reports/part-3/part-3.pdf) | [`part_3.ipynb`](notebooks/part_3.ipynb) | `IRWA-2026-part-3` |
| 4. RAG, user interface and web analytics | [PDF](reports/part-4/part-4.pdf) | [`part_4.ipynb`](notebooks/part_4.ipynb) | `IRWA-2026-part-4` |

The appendix of the Part 4 report shows the visual overhaul of the web app,
page by page. We also gave a talk on
[distributed search engines](presentations/distributed-search-engines/) during
the course.

## Quick start

You need [uv](https://docs.astral.sh/uv/getting-started/installation/).

```bash
git clone https://github.com/uripont/urban-outfinders
cd urban-outfinders
uv sync                                  # Python 3.12 and all dependencies
uv run python scripts/fetch_data.py      # the catalogue and NLTK resources
uv run python -m fashion_search.corpus   # the product records
uv run python -m fashion_search.web      # then open http://127.0.0.1:8088
```

## Documentation

| Guide | What it covers |
| --- | --- |
| [Setup](docs/setup.md) | Installing, the data, the notebooks, the Groq key for the LLM summaries |
| [Web app](docs/web-app.md) | Running the app, what it records, simulated visitors for the dashboard |
| [Browser version](docs/browser-version.md) | How the app runs on WebAssembly, building and publishing it |
| [Using the package](docs/package.md) | Which module does what, searching and evaluating from Python |
| [Reports](docs/reports.md) | Building the LaTeX reports |

## Project layout

```
src/fashion_search/   search engine package
scripts/              setup scripts and the build of the browser version
site/                 browser version of the web app (Pyodide)
notebooks/            one notebook per part, read alongside its report
reports/              LaTeX reports, one folder per part
presentations/        talks given on the topic, with their figures' source
data/                 downloaded data (git-ignored, except the labels)
docs/                 guides, plus the logo and demo GIF for this README
.github/workflows/    deploys the browser version to GitHub Pages
```

## License

[MIT](LICENSE). The product catalogue in the `data-v1` release was provided
by the course and is not covered by this license.

## Team

- Marc Mallol ([@SrMallol](https://github.com/SrMallol))
- Èric Dürr ([@Ericd71](https://github.com/Ericd71))
- Oriol Pont ([@uripont](https://github.com/uripont))

---

Built for the Information Retrieval and Web Analytics course at Universitat Pompeu Fabra, 2026.
