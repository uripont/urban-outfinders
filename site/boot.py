"""Start the real web app from the files that scripts/build_site.py exports.

The browser demo runs `fashion_search.web` unchanged inside Pyodide (Python on
WebAssembly). What would be slow or impossible there is done in advance by the
build script and loaded here instead:

- the inverted index, IDF, vector norms and BM25 lengths (building them takes
  seconds of CPU at start-up),
- the catalogue as plain Python columns (so pyarrow, 10 MB, is not needed),
- the word vectors of the Word2Vec model (gensim does not run on WebAssembly),
- the analytics of 60 simulated visitors (simulating them would take about 20 s).

The LLM call is the only part left out: there is no server to keep an API key.
`rag.complete` raises LLMNeeded with the prompt instead, and the page sends that
prompt to Groq itself with the visitor's own key.

The same functions run in CPython, which is how build_site.py checks that the
exported index ranks exactly like the original one.
"""

import dataclasses
import gzip
import json
import os
import pickle
import sys
import types
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd


class LLMNeeded(BaseException):  # not an Exception, so the app's error handlers let it through
    """Raised instead of calling Groq. Carries the prompt the app would have sent."""

    def __init__(self, prompt: str, model: str):
        super().__init__(prompt, model)
        self.prompt, self.model = prompt, model


class _Vectors:
    """The part of gensim's KeyedVectors that word2vec.py uses: `term in wv` and `wv[term]`."""

    def __init__(self, keys: list[str], matrix: np.ndarray):
        self._rows = {key: row for row, key in enumerate(keys)}
        self._matrix = matrix

    def __contains__(self, key: str) -> bool:
        return key in self._rows

    def __getitem__(self, key: str) -> np.ndarray:
        return self._matrix[self._rows[key]]


class _Word2Vec:
    def __init__(self, keys: list[str], matrix: np.ndarray):
        self.wv = _Vectors(keys, matrix)
        self.vector_size = matrix.shape[1]


def load(path: Path):
    with gzip.open(path, "rb") as file:
        return pickle.load(file)


def _without_gensim() -> None:
    """word2vec.py imports gensim at the top. Give it an empty module where gensim is missing."""
    try:
        import gensim.models  # noqa: F401
    except ImportError:
        gensim, models = types.ModuleType("gensim"), types.ModuleType("gensim.models")
        models.Word2Vec = _Word2Vec
        gensim.models = models
        sys.modules.update({"gensim": gensim, "gensim.models": models})


def corpus_frame(columns: dict) -> pd.DataFrame:
    """The catalogue DataFrame, with the same column types as products.parquet."""
    frame = pd.DataFrame(columns["data"])
    for column, dtype in columns["dtypes"].items():
        if dtype in ("str", "bool", "Float64"):
            frame[column] = frame[column].astype(dtype)
    return frame


def analytics_store(state: dict):
    """The simulated visitors' analytics, moved in time so their week ends now."""
    from fashion_search.analytics import AnalyticsStore

    shift = datetime.now() - state.pop("built_at")
    rows = [*state["sessions"].values(), *state["requests"], *state["queries"], *state["clicks"]]
    for row in rows:
        for field in dataclasses.fields(row):
            value = getattr(row, field.name)
            if isinstance(value, datetime):
                setattr(row, field.name, value + shift)
    return AnalyticsStore(**state)


def create_app(data_dir: Path):
    """The Flask app of fashion_search.web, started from the exported files."""
    _without_gensim()
    from fashion_search import bm25, rag, ranking, search, word2vec
    from fashion_search.web import create_app as create_web_app

    engine = load(data_dir / "engine.pkl.gz")

    def from_export(self, corpus: pd.DataFrame) -> None:
        self.corpus = corpus.set_index("pid", drop=False)
        self.index, self.idf, self.norms = engine["index"], engine["idf"], engine["norms"]

    ranking.SearchEngine.__init__ = from_export
    statistics = (engine["lengths"], engine["avg_length"])
    bm25.corpus_statistics = lambda _engine: statistics

    vectors = load(data_dir / "word2vec.pkl.gz")
    matrix = np.frombuffer(vectors["vectors"], dtype=np.float32).reshape(vectors["shape"])
    model = _Word2Vec(vectors["keys"], matrix)
    word2vec.model_for = lambda _engine: model

    def complete(prompt: str, model: str = rag.DEFAULT_MODEL) -> str:
        raise LLMNeeded(prompt, model)

    rag.complete = complete

    searcher = search.Searcher(corpus_frame(load(data_dir / "corpus.pkl.gz")))
    analytics = analytics_store(load(data_dir / "analytics.pkl.gz"))
    return create_web_app(searcher=searcher, analytics=analytics)


class Browser:
    """What the page's JavaScript calls: one HTTP request in, one response out (as JSON)."""

    def __init__(self, data_dir: str):
        self.app = create_app(Path(data_dir))
        self.client = self.app.test_client()  # keeps the session cookie, like a browser

    def request(self, message: str) -> str:
        r = json.loads(message)
        # The summary box is only shown when rag.available() sees a key. The real key
        # stays in the page: Python only needs to know that there is one.
        if r.get("llm"):
            os.environ["GROQ_API_KEY"] = "kept-in-the-browser"
        else:
            os.environ.pop("GROQ_API_KEY", None)
        try:
            response = self.client.open(r["path"], method=r.get("method", "GET"),
                                        headers=r.get("headers") or {}, data=r.get("body"))
        except LLMNeeded as needed:
            return json.dumps({"llm": {"prompt": needed.prompt, "model": needed.model}})
        return json.dumps({
            "status": response.status_code,
            "location": response.headers.get("Location"),
            "type": response.mimetype,
            "body": response.get_data(as_text=True),
        })
