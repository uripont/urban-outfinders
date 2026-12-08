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

## Getting started

You need [uv](https://docs.astral.sh/uv/getting-started/installation/).

```bash
git clone https://github.com/uripont/urban-outfinders
cd urban-outfinders
uv sync                              # installs Python 3.12 and all dependencies into .venv
uv run python scripts/fetch_data.py  # downloads the catalogue and NLTK resources
JUPYTER_PREFER_ENV_PATH=1 uv run jupyter lab   # opens the notebooks
```

`JUPYTER_PREFER_ENV_PATH=1` makes Jupyter use the project's Python kernel even
if you have a global `python3` kernel pointing at another Python (on Windows
PowerShell, run `$env:JUPYTER_PREFER_ENV_PATH=1` first). In VS Code, pick the
`.venv` interpreter as the notebook kernel instead.

`uv sync` uses the exact versions in `uv.lock`, so everyone gets the same
environment. Add dependencies with `uv add <package>` (or
`uv add --dev <package>` for tools only used in development) and commit
the updated `pyproject.toml` and `uv.lock`.

For the LLM summaries, copy `.env.example` to `.env` and add a
[Groq API key](https://console.groq.com/keys) (free). Without one, the
results page simply has no summary and everything else still works.

## Running the search engine

Build the product records first, and again whenever `corpus.py` changes,
since every part reads them from `data/processed/products.parquet`:

```bash
uv run python -m fashion_search.corpus
```

To use the search engine in the browser, start the web app and open
<http://127.0.0.1:8088>:

```bash
uv run python -m fashion_search.web            # add --debug to reload on code changes
```

It has a search page, a results page (with the LLM summary), a page per
product and an analytics dashboard at `/dashboard`, all in the same look
(pictures first, black type on white, and a layout that also works on a
phone). The Part 4 report's appendix shows every page. Usage data is kept in
memory, so it starts empty every time the app starts. To see the dashboard
with data straight away, add simulated visitors at start-up (they go through
the real pages, with made-up browsers, times and clicks, and the dashboard
says how many visitors are simulated):

```bash
uv run python -m fashion_search.web --demo 60  # 60 simulated visitors over the last 7 days
```

The app records every page view, search and product opened, with the
visitor's browser, OS and device, their visits (a new one after 30 minutes
without activity), missions (consecutive searches sharing a word) and the
time spent on each product page. `analytics.py` documents the data model.

Then run a part's notebook top to bottom (`notebooks/part_N.ipynb`). Each
notebook produces the numbers and figures of its report.

| Part | Notebook | Code |
|---|---|---|
| 1. Text processing and analysis | `part_1.ipynb` | `text.py` (pre-processing), `corpus.py` (product records) |
| 2. Indexing and evaluation | `part_2.ipynb` | `index.py` (inverted index, AND matching), `ranking.py` (TF-IDF), `evaluation.py` (metrics) |
| 3. Ranking and filtering | `part_3.ipynb` | `ranking.py` (TF-IDF baseline), `bm25.py`, `custom_score.py`, `word2vec.py` |
| 4. RAG, user interface and web analytics | `part_4.ipynb` | `search.py` (search function), `rag.py` (LLM summaries), `analytics.py` (usage data), `web/` (Flask app) |

## Running it in the browser, without a server

`site/` holds a client-side version of the web app, so it can be served by any
static host (no server, no API key and nothing to keep running). The same
Flask app, templates and rankers run in the browser on WebAssembly with
[Pyodide](https://pyodide.org/), and a small JavaScript shell passes the page
views, the "Our pick" request and the dwell times to it.

What would be slow or impossible in the browser is done in advance by
`scripts/build_site.py`: the inverted index, the word vectors (gensim does not
run on WebAssembly) and 60 simulated visitors, so the dashboard has data from
the start. The script also checks that every ranker gives exactly the same
ranking as the original code. The "Our pick" box works with the visitor's own
Groq key, which stays in their browser.

```bash
uv run python scripts/build_site.py      # writes _site/ (needs the data and product records, see above)
python3 -m http.server -d _site 8000     # then open http://localhost:8000
```

The first visit downloads about 30 MB (Python, pandas and the catalogue) and
takes around ten seconds to start, then each search takes a fraction of a
second.

The [live version](https://uripont.github.io/urban-outfinders/) is this build:
it is attached to the latest release as `site.zip`, and
`.github/workflows/pages.yml` deploys it to GitHub Pages when a release is
published.

## Package usage

The package can also be used directly, for example to search and evaluate
one query:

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

**Windows, path with accents:** if the project path contains a character such
as `é`, Python 3.12 cannot read the path that `uv sync` installs and reports
`No module named 'fashion_search'`. Run commands from the repository root with
`src` on the path (the notebooks already add it):

```powershell
$env:PYTHONPATH="src"; uv run python -m fashion_search.corpus
```

## Reports

Each part of the project has a LaTeX report in `reports/part-N/`, built
with [Tectonic](https://tectonic-typesetting.github.io/en-US/install.html)
(one binary that downloads the LaTeX packages it needs on the first build):

```bash
brew install tectonic                  # macOS (see the link above for Windows and Linux)
tectonic reports/part-1/main.tex       # writes reports/part-1/main.pdf
```

Notebooks save their figures into `reports/part-N/figures/`, so the report
always shows what the code produced. Built PDFs (`main.pdf`) are git-ignored,
and the delivered version of each report is kept next to its source as
`part-N.pdf`.

## Data

`fashion_products_dataset.json` holds 28,080 products (title, description,
brand, category, product details, seller, prices, discount, rating, stock).
It is published as an asset of the `data-v1` release and is not tracked
in git. `data/validation_labels.csv` holds relevance judgements for two
reference queries, and `data/test_labels.csv` our own judgements for the
test queries.

## Project layout

```
src/fashion_search/   search engine package
scripts/              setup scripts and the build of the browser version
site/                 browser version of the web app (Pyodide), see above
notebooks/            one notebook per part, read alongside its report
reports/              LaTeX reports, one folder per part
presentations/        talks given on the topic, with their figures' source
data/                 downloaded data (git-ignored, except the labels)
docs/assets/          logo and demo GIF for this README
.github/workflows/     deploys the browser version to GitHub Pages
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
