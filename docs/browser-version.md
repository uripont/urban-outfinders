# Browser version

[Back to the README](../README.md)

The [live version](https://uripont.github.io/urban-outfinders/) runs the web
app entirely in the visitor's browser, so it can be served by any static host
(no server, no API key and nothing to keep running).

## How it works

The same Flask app, templates and rankers run on WebAssembly with
[Pyodide](https://pyodide.org/), in a web worker (`site/worker.js`). A small
JavaScript shell (`site/shell.js`) passes the page views, the "Our pick"
request and the dwell times to it, and `site/boot.py` adapts the app to the
browser.

What would be slow or impossible in the browser is done in advance by
`scripts/build_site.py`: the inverted index, the word vectors (gensim does not
run on WebAssembly) and 60 simulated visitors, so the dashboard has data from
the start. The script also checks that every ranker gives exactly the same
ranking as the original code. The "Our pick" box works with the visitor's own
Groq key, which stays in their browser.

The first visit downloads about 30 MB (the Python runtime, the packages and
the catalogue, all at the same time) and takes around ten seconds to start.
Then each search takes a fraction of a second.

## Building it

After the [setup](setup.md):

```bash
uv run python scripts/build_site.py      # writes _site/ and checks the rankings
python3 -m http.server -d _site 8000     # then open http://localhost:8000
```

## Publishing it

The live version is attached to the latest release as `site.zip`, and
`.github/workflows/pages.yml` deploys it to GitHub Pages when a release is
published. To update it, zip the contents of `_site/` as `site.zip`, upload it
to a release and run the workflow.
