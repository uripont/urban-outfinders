"""Build the static, client-side demo of the web app into _site/.

The demo runs the real Flask app in the browser with Pyodide (Python on
WebAssembly), so it can be served by any static host such as GitHub Pages,
with no server and no API key. See site/boot.py for what is precomputed here.

Usage:
    uv run python scripts/build_site.py           # build _site/ and check it
    uv run python -m http.server -d _site 8000    # then open http://localhost:8000

The check compares, for a set of queries and every ranking method, the full
ranking of the original Searcher with the one rebuilt from the exported files.
"""

import gzip
import hashlib
import json
import pickle
import shutil
import sys
import urllib.request
import zipfile
from datetime import datetime
from importlib.metadata import version
from pathlib import Path

import nltk
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SITE_SRC = ROOT / "site"
OUT = ROOT / "_site"
PACKAGE = ROOT / "src" / "fashion_search"
sys.path.insert(0, str(SITE_SRC))

PYODIDE = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/"
# Packages loaded from the Pyodide CDN (with their dependencies).
PYODIDE_PACKAGES = ["numpy", "pandas", "nltk", "jinja2", "markupsafe", "click", "micropip"]
# The files Pyodide itself fetches when it starts.
PYODIDE_CORE = ["pyodide-lock.json", "pyodide.asm.wasm", "python_stdlib.zip"]
# Pure-Python wheels the app needs that Pyodide does not ship, installed with micropip.
WHEELS = ["flask", "werkzeug", "itsdangerous", "blinker", "python-dotenv",
          "user-agents", "ua-parser", "ua-parser-builtins"]
NLTK_FILES = ["corpora/stopwords/english", "tokenizers/punkt_tab/english"]
DEMO_VISITORS = 60
CHECK_QUERIES = [
    "women printed kurta cotton", "men polo tshirt regular fit", "blue jeans", "men track pants",
    "women denim jacket", "men slim jeans blue", "puma men tshirt", "men jogger slim fit",
    "blue jeens", "kurta palazzo set", "black running shoes", "xyzzy",
]


def plain(value):
    """A corpus value as plain Python (numpy arrays and scalars would tie the pickle to numpy)."""
    if isinstance(value, np.ndarray):
        return [plain(v) for v in value]
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    if isinstance(value, np.bool_):
        return bool(value)
    if isinstance(value, np.floating):
        return float(value)
    if isinstance(value, np.integer):
        return int(value)
    return value


def dump(obj, name: str) -> None:
    with gzip.open(OUT / "data" / name, "wb", compresslevel=9) as file:
        pickle.dump(obj, file, protocol=5)


def export_data():
    """Write the catalogue, index, word vectors and simulated analytics. Returns the searcher."""
    from fashion_search import bm25, word2vec
    from fashion_search.analytics import AnalyticsStore
    from fashion_search.search import Searcher
    from fashion_search.web import create_app
    from fashion_search.web.demo import simulate

    searcher = Searcher()
    engine = searcher.engine
    corpus = engine.corpus.reset_index(drop=True)
    dump({
        "data": {column: [plain(v) for v in corpus[column].tolist()] for column in corpus.columns},
        "dtypes": {column: str(dtype) for column, dtype in corpus.dtypes.items()},
    }, "corpus.pkl.gz")

    lengths, avg_length = bm25.corpus_statistics(engine)
    dump({"index": engine.index, "idf": engine.idf, "norms": engine.norms,
          "lengths": lengths, "avg_length": avg_length}, "engine.pkl.gz")

    model = word2vec.model_for(engine)
    dump({"keys": list(model.wv.index_to_key), "vectors": model.wv.vectors.astype(np.float32).tobytes(),
          "shape": model.wv.vectors.shape}, "word2vec.pkl.gz")

    store = AnalyticsStore()
    simulate(create_app(searcher=searcher, analytics=store), DEMO_VISITORS)
    dump({"sessions": store.sessions, "requests": store.requests, "queries": store.queries,
          "clicks": store.clicks, "_missions": store._missions, "_last_query": store._last_query,
          "built_at": datetime.now()}, "analytics.pkl.gz")
    return searcher


def pack_python() -> None:
    """The fashion_search package (with its templates) and boot.py, as one zip."""
    with zipfile.ZipFile(OUT / "python.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(PACKAGE.rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                archive.write(path, Path("fashion_search") / path.relative_to(PACKAGE))
        archive.write(SITE_SRC / "boot.py", "boot.py")


def pack_nltk() -> None:
    """Only the NLTK files the text pipeline reads: English stop words and the Punkt tables."""
    with zipfile.ZipFile(OUT / "nltk_data.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        for resource in NLTK_FILES:
            found = Path(nltk.data.find(resource))
            files = [found] if found.is_file() else sorted(p for p in found.rglob("*") if p.is_file())
            base = found.parents[len(Path(resource).parts) - 1]
            for path in files:
                archive.write(path, path.relative_to(base))


def fetch_wheels() -> list[str]:
    """The exact versions installed in .venv, as py3-none-any wheels from PyPI (cached)."""
    folder = OUT / "wheels"
    folder.mkdir(exist_ok=True)
    names = []
    for package in WHEELS:
        pinned = version(package)
        with urllib.request.urlopen(f"https://pypi.org/pypi/{package}/{pinned}/json") as response:
            files = json.load(response)["urls"]
        wheel = next(f for f in files if f["filename"].endswith("-none-any.whl"))
        target = folder / wheel["filename"]
        if not target.exists():
            urllib.request.urlretrieve(wheel["url"], target)
        if hashlib.sha256(target.read_bytes()).hexdigest() != wheel["digests"]["sha256"]:
            sys.exit(f"Checksum mismatch for {target.name}")
        names.append(target.name)
    return names


def stamp(text: str, names: list[str]) -> str:
    """Add each file's content hash to its URL, so a new build is never hidden by the cache."""
    for name in names:
        digest = hashlib.sha256((OUT / name).read_bytes()).hexdigest()[:12]
        text = text.replace(f'"{name}"', f'"{name}?v={digest}"')
    return text


def copy_shell() -> None:
    shutil.copytree(PACKAGE / "web" / "static", OUT / "static", dirs_exist_ok=True)
    for name in ["shell.css", "worker.js"]:
        shutil.copy(SITE_SRC / name, OUT / name)
    (OUT / "shell.js").write_text(stamp((SITE_SRC / "shell.js").read_text(), ["worker.js"]))
    (OUT / "index.html").write_text(
        stamp((SITE_SRC / "index.html").read_text(), ["static/style.css", "shell.css", "shell.js"]))


def downloaded_size(url: str) -> int:
    """Bytes of a file once decompressed, which is what the browser's progress counts."""
    request = urllib.request.Request(url, headers={"Accept-Encoding": "identity"})
    size = 0
    with urllib.request.urlopen(request) as response:
        while chunk := response.read(1 << 20):
            size += len(chunk)
    return size


def pyodide_packages() -> tuple[int, int, list[str]]:
    """Bytes the runtime and the CDN packages (with their dependencies) download, and the
    packages' file names (the worker downloads them while the runtime starts)."""
    with urllib.request.urlopen(PYODIDE + "pyodide-lock.json") as response:
        packages = json.load(response)["packages"]
    needed, todo = set(), list(PYODIDE_PACKAGES)
    while todo:
        name = todo.pop()
        if name not in needed:
            needed.add(name)
            todo += packages[name]["depends"]
    files = [packages[name]["file_name"] for name in sorted(needed)]
    core = sum(downloaded_size(PYODIDE + name) for name in PYODIDE_CORE)
    return core, sum(downloaded_size(PYODIDE + name) for name in files), files


def write_manifest(wheels: list[str]) -> None:
    """File names, content hashes (so browsers re-download only what changed) and the
    bytes each start-up step downloads (for the progress bars)."""
    files, data_size = {}, 0
    for path in [OUT / "python.zip", OUT / "nltk_data.zip", *sorted((OUT / "data").iterdir())]:
        rel = path.relative_to(OUT).as_posix()
        files[rel] = hashlib.sha256(path.read_bytes()).hexdigest()[:12]
        data_size += path.stat().st_size
    core_size, packages_size, package_files = pyodide_packages()
    packages_size += sum((OUT / "wheels" / name).stat().st_size for name in wheels)
    (OUT / "manifest.json").write_text(json.dumps({
        "pyodide": PYODIDE, "packages": PYODIDE_PACKAGES, "package_files": package_files,
        "files": files, "wheels": wheels,
        "sizes": {"python": core_size, "packages": packages_size, "data": data_size},
    }, indent=2))


def check(original) -> None:
    """Every method must rank every check query exactly like the original Searcher."""
    import boot

    methods = ["custom", "bm25", "tfidf", "word2vec"]
    # The original rankings first: boot replaces module functions (word2vec.model_for...).
    expected = {(q, m): original._ranked(tuple(original.search(q).terms), m) for q in CHECK_QUERIES for m in methods}
    rebuilt = boot.create_app(OUT / "data").searcher
    for (query, method), ranking in expected.items():
        if rebuilt._ranked(tuple(rebuilt.search(query).terms), method) != ranking:
            sys.exit(f"Ranking differs for {query!r} ({method})")
    print(f"Check passed: {len(CHECK_QUERIES)} queries x 4 methods rank exactly like the original.")


def main() -> None:
    (OUT / "data").mkdir(parents=True, exist_ok=True)
    searcher = export_data()
    pack_python()
    pack_nltk()
    wheels = fetch_wheels()
    copy_shell()
    write_manifest(wheels)
    total = sum(p.stat().st_size for p in OUT.rglob("*") if p.is_file())
    print(f"Wrote {OUT.relative_to(ROOT)}/ ({total / 1e6:.1f} MB)")
    check(searcher)


if __name__ == "__main__":
    main()
