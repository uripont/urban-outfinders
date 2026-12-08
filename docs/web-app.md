# Web app

[Back to the README](../README.md)

After the [setup](setup.md), start the web app and open <http://127.0.0.1:8088>:

```bash
uv run python -m fashion_search.web            # add --debug to reload on code changes
```

It has a search page, a results page (with the LLM summary), a page per
product and an analytics dashboard at `/dashboard`, all in the same look
(pictures first, black type on white, and a layout that also works on a
phone). The Part 4 report's appendix shows every page.

## Analytics

The app records every page view, search and product opened, with the
visitor's browser, OS and device, their visits (a new one after 30 minutes
without activity), missions (consecutive searches sharing a word) and the
time spent on each product page. `analytics.py` documents the data model.

Usage data is kept in memory, so it starts empty every time the app starts.
To see the dashboard with data straight away, add simulated visitors at
start-up. They go through the real pages, with made-up browsers, times and
clicks, and the dashboard says how many visitors are simulated:

```bash
uv run python -m fashion_search.web --demo 60  # 60 simulated visitors over the last 7 days
```

For a version that runs without a server, see [the browser version](browser-version.md).
