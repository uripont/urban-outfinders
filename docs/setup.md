# Setup

[Back to the README](../README.md)

You need [uv](https://docs.astral.sh/uv/getting-started/installation/).

```bash
git clone https://github.com/uripont/urban-outfinders
cd urban-outfinders
uv sync                                  # installs Python 3.12 and all dependencies into .venv
uv run python scripts/fetch_data.py      # downloads the catalogue and NLTK resources
uv run python -m fashion_search.corpus   # builds the product records
```

The last command writes `data/processed/products.parquet`, which every part
and the web app read. Run it again whenever `corpus.py` changes.

## Data

`fashion_products_dataset.json` holds 28,080 products (title, description,
brand, category, product details, seller, prices, discount, rating, stock).
It is published as an asset of the `data-v1` release and is not tracked in
git. `data/validation_labels.csv` holds relevance judgements for two
reference queries, and `data/test_labels.csv` our own judgements for the test
queries.

## Notebooks

```bash
JUPYTER_PREFER_ENV_PATH=1 uv run jupyter lab
```

`JUPYTER_PREFER_ENV_PATH=1` makes Jupyter use the project's Python kernel
even if you have a global `python3` kernel pointing at another Python (on
Windows PowerShell, run `$env:JUPYTER_PREFER_ENV_PATH=1` first). In VS Code,
pick the `.venv` interpreter as the notebook kernel instead.

Each notebook (`notebooks/part_N.ipynb`) runs top to bottom and produces the
numbers and figures of its report.

## LLM summaries

For the "Our pick" box, copy `.env.example` to `.env` and add a
[Groq API key](https://console.groq.com/keys) (free). Without one, the
results page simply has no summary and everything else still works.

## Dependencies

`uv sync` uses the exact versions in `uv.lock`, so everyone gets the same
environment. Add dependencies with `uv add <package>` (or
`uv add --dev <package>` for tools only used in development) and commit the
updated `pyproject.toml` and `uv.lock`.

## Windows, path with accents

If the project path contains a character such as `é`, Python 3.12 cannot read
the path that `uv sync` installs and reports `No module named 'fashion_search'`.
Run commands from the repository root with `src` on the path (the notebooks
already add it):

```powershell
$env:PYTHONPATH="src"; uv run python -m fashion_search.corpus
```
