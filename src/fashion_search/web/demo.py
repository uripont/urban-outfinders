"""Simulated visitors, so the dashboard has something to show in a freshly started app.

Usage data is kept in memory, so the dashboard is empty every time the app starts.
`simulate(app, visitors)` drives the real app with Flask's test client: every page
goes through the same routes and logging as a browser would. Only the user agents,
the clock and the visitors' choices are made up:

- each visitor uses one browser and makes one to three visits over the last `days`
  days, mostly in the evening;
- in a visit they pursue one or two goals (missions), refining the query step by
  step ("women kurta" -> "women printed kurta cotton");
- they mostly keep the default ranking, open products near the top more often than
  further down, and stay on them for a log-normal number of seconds (sent to /dwell
  like the product page's beacon).

Simulated visitors are flagged in the sessions table and the dashboard says how many
of its visitors are simulated. Start the app with `--demo 60` to add 60 of them.
"""

import math
import random
from datetime import datetime, time, timedelta
from urllib.parse import urlencode

from flask import Flask

USER_AGENTS = [  # (weight, User-Agent)
    (30, "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
         "Chrome/131.0.0.0 Safari/537.36"),
    (8, "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0"),
    (6, "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0"),
    (10, "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) "
         "Version/18.1 Safari/605.1.15"),
    (5, "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"),
    (22, "Mozilla/5.0 (Linux; Android 14; SM-S918B) AppleWebKit/537.36 (KHTML, like Gecko) "
         "Chrome/131.0.0.0 Mobile Safari/537.36"),
    (6, "Mozilla/5.0 (Linux; Android 14; SM-A546B) AppleWebKit/537.36 (KHTML, like Gecko) "
        "SamsungBrowser/26.0 Chrome/122.0.0.0 Mobile Safari/537.36"),
    (15, "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) "
         "Version/18.1 Mobile/15E148 Safari/604.1"),
    (4, "Mozilla/5.0 (iPad; CPU OS 17_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) "
        "Version/17.6 Mobile/15E148 Safari/604.1"),
]

# Goals, each as the queries a person would try one after the other.
MISSIONS = [
    ["women kurta", "women printed kurta cotton"],
    ["polo tshirt", "men polo tshirt regular fit"],
    ["joggers", "slim fit jogger men"],
    ["puma tshirt", "puma men tshirt"],
    ["women jacket", "women denim jacket"],
    ["men jeans", "men slim jeans", "men slim jeans blue"],
    ["running shoes", "nike running shoes men"],
    ["leather jacket", "men leather jacket puma"],
    ["blue jeens", "blue jeans"],
    ["women leggings", "women leggings ankle length"],
    ["sweatshirt", "round neck sweatshirt men"],
    ["formal shirt", "men formal shirt white slim fit"],
    ["track pants", "men track pants cotton"],
    ["kids tshirt"],
    ["women shorts", "women cotton shorts"],
]
HOUR_WEIGHTS = [1, 1, 0.5, 0.3, 0.3, 0.5, 1, 2, 3, 4, 4, 4, 5, 5, 4, 4, 4, 5, 6, 8, 9, 9, 7, 3]
METHOD_WEIGHTS = {"custom": 0.75, "bm25": 0.12, "tfidf": 0.07, "word2vec": 0.06}


def simulate(app: Flask, visitors: int = 60, days: int = 7, seed: int = 0) -> None:
    """Add `visitors` simulated visitors to the app's analytics store."""
    rng = random.Random(seed)
    store = app.analytics
    now = [datetime.now()]
    end = now[0]

    def wait(low: float, high: float) -> None:
        now[0] += timedelta(seconds=rng.uniform(low, high))

    store.clock, store.simulating = (lambda: now[0]), True
    try:
        for _ in range(visitors):
            user_agent = rng.choices([ua for _, ua in USER_AGENTS], [w for w, _ in USER_AGENTS])[0]
            headers = {"User-Agent": user_agent}
            client = app.test_client()  # its own cookie jar, so its own visitor
            starts = sorted(_visit_start(rng, end, days) for _ in range(rng.choices([1, 2, 3], [70, 22, 8])[0]))
            last = None
            for start in starts:
                # Keep the visits apart, so each one is a new sit-down.
                now[0] = start if last is None else max(start, last + timedelta(hours=1))
                if now[0] > end:
                    break
                if rng.random() < 0.8:
                    client.get("/", headers=headers)
                for mission in rng.sample(MISSIONS, rng.choices([1, 2], [75, 25])[0]):
                    steps = mission[:rng.randint(1, len(mission))]
                    for step, text in enumerate(steps, 1):
                        _search(app, client, headers, rng, wait, text, last_step=step == len(steps))
                last = now[0]
    finally:
        store.clock, store.simulating = datetime.now, False


def _visit_start(rng: random.Random, end: datetime, days: int) -> datetime:
    day = end.date() - timedelta(days=rng.randrange(days))
    hour = rng.choices(range(24), HOUR_WEIGHTS)[0]
    start = datetime.combine(day, time(hour, rng.randrange(60), rng.randrange(60)))
    return start if start < end else start - timedelta(days=1)


def _search(app, client, headers, rng, wait, text, last_step):
    """One results page, then maybe a few product pages and the next results page."""
    method = rng.choices(list(METHOD_WEIGHTS), list(METHOD_WEIGHTS.values()))[0]
    wait(4, 20)
    client.get("/search?" + urlencode({"q": text, "method": method}), headers=headers)
    query = app.analytics.queries[-1]
    found = app.searcher.search(text, method=method)  # cached by the request above
    # People refine a query when it does not show what they want, and open more on the last step.
    if not found.results or rng.random() > (0.75 if last_step else 0.35):
        return
    for _ in range(rng.choices([1, 2, 3], [60, 28, 12])[0]):
        weights = [1 / r ** 1.2 for r in range(1, len(found.results) + 1)]
        rank = rng.choices(range(1, len(found.results) + 1), weights)[0]
        wait(3, 15)
        client.get(f"/product/{found.results[rank - 1].pid}?" + urlencode({"qid": query.id, "rank": rank}),
                   headers=headers)
        click_id = app.analytics.clicks[-1].id
        seconds = rng.lognormvariate(math.log(25), 0.9)
        wait(seconds, seconds)
        client.post("/dwell", json={"click": click_id, "seconds": seconds}, headers=headers)
    if found.pages > 1 and rng.random() < 0.12:
        wait(5, 15)
        client.get("/search?" + urlencode({"q": text, "method": method, "page": 2}), headers=headers)
