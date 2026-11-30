"""Usage data of the search engine, kept in memory, and the report the dashboard shows.

The web app (fashion_search.web) calls `touch` when a visitor opens a page and the
`log_*` methods for what they do there. The data follows a star schema:

Dimension tables
- sessions (`SessionDim`): one row per visitor, that is, per browser cookie. It holds
  the user context, parsed once from the User-Agent (browser, OS, device), the IP,
  when the visitor was first and last seen and how many visits they made.
- products: the catalogue itself, joined by `pid` (`Searcher.product`), not copied.
- time: date, hour and weekday, derived from each fact's timestamp in `table`.

Fact tables, each with `session_id` (-> sessions) and `visit`
- requests (`RequestFact`): one row per page view.
- queries (`QueryFact`): one row per results page shown, with the query's number of
  terms, its order in the visit and the mission it belongs to.
- clicks (`ClickFact`): one row per product page opened, with the query and the rank
  it was opened from (`query_id` -> queries, `pid` -> products) and the dwell time.

Sessions at three levels:
- visitor: the cookie, kept until the browser deletes it.
- visit (physical session): one sit-down. A new visit starts after `VISIT_GAP`
  without activity, so `visit` counts the sit-downs of a visitor (1, 2, ...).
- mission (logical session): searches of one visit with the same goal. A search
  continues the previous mission when it shares a (pre-processed) term with the
  previous search of the visit, for example "men jeans" -> "men slim jeans", and
  starts a new one otherwise.

Dwell time is measured in the browser: the product page counts the seconds it is
visible and sends them with `navigator.sendBeacon` when the user leaves it (going
back to the results, opening another page or closing the tab), see `log_dwell`.

`report` turns the tables into the indicators, charts and tables of /dashboard.
"""

import math
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime, timedelta

import pandas as pd
from user_agents import parse as parse_user_agent

VISIT_GAP = timedelta(minutes=30)  # the usual inactivity limit of a web session
MAX_DWELL_S = 30 * 60  # longer stays are capped: the tab was most likely forgotten


@dataclass
class SessionDim:
    session_id: str
    first_seen: datetime
    last_seen: datetime
    visits: int  # physical sessions so far (the current one is number `visits`)
    user_agent: str
    browser: str
    os: str
    device: str  # desktop, mobile, tablet, bot or other
    ip: str | None
    simulated: bool = False  # made by fashion_search.web.demo, not by a person


@dataclass
class RequestFact:
    id: int
    session_id: str
    visit: int
    timestamp: datetime
    method: str
    path: str
    page: str  # index, search, product or dashboard
    status: int
    referrer: str | None


@dataclass
class QueryFact:
    id: int
    session_id: str
    visit: int
    mission: int  # logical session, numbered over all visitors
    order: int  # 1 for the first results page of the visit, 2 for the next one, ...
    timestamp: datetime
    text: str
    terms: list[str]
    n_terms: int
    method: str
    page: int
    results: int  # products found, over all pages
    relaxed: bool  # True when no product had every query term
    elapsed_ms: float


@dataclass
class ClickFact:
    id: int
    session_id: str
    visit: int
    timestamp: datetime
    query_id: int | None  # None when the product was opened without a search
    pid: str
    rank: int | None
    dwell_s: float | None = None  # seconds on the product page, once the browser sends it


TABLES = {"sessions": SessionDim, "requests": RequestFact, "queries": QueryFact, "clicks": ClickFact}


def user_context(user_agent: str) -> tuple[str, str, str]:
    """Browser, operating system and device type of a User-Agent string."""
    ua = parse_user_agent(user_agent or "")
    if ua.is_bot:
        device = "bot"
    elif ua.is_tablet:
        device = "tablet"
    elif ua.is_mobile:
        device = "mobile"
    elif ua.is_pc:
        device = "desktop"
    else:
        device = "other"
    return ua.browser.family, ua.os.family, device


@dataclass
class AnalyticsStore:
    sessions: dict[str, SessionDim] = field(default_factory=dict)
    requests: list[RequestFact] = field(default_factory=list)
    queries: list[QueryFact] = field(default_factory=list)
    clicks: list[ClickFact] = field(default_factory=list)
    clock: Callable[[], datetime] = field(default_factory=lambda: datetime.now)  # the demo replaces it
    simulating: bool = False  # set while the demo traffic runs, so its visitors are flagged
    _missions: int = field(default=0, repr=False)
    _last_query: dict[str, QueryFact] = field(default_factory=dict, repr=False)

    def touch(self, session_id: str, user_agent: str = "", ip: str | None = None) -> SessionDim:
        """Record that a visitor is active now and return their row.

        Creates the row (with the user context) on the visitor's first request, and
        starts a new visit after VISIT_GAP without activity.
        """
        now = self.clock()
        visitor = self.sessions.get(session_id)
        if visitor is None:
            browser, os_, device = user_context(user_agent)
            visitor = SessionDim(session_id, now, now, 1, user_agent, browser, os_, device, ip, self.simulating)
            self.sessions[session_id] = visitor
        elif now - visitor.last_seen > VISIT_GAP:
            visitor.visits += 1
        visitor.last_seen = now
        return visitor

    def log_request(self, session_id: str, method: str, path: str, page: str, status: int,
                    referrer: str | None) -> int:
        visit = self.touch(session_id).visits
        row = RequestFact(len(self.requests) + 1, session_id, visit, self.clock(), method, path, page,
                          status, referrer)
        self.requests.append(row)
        return row.id

    def log_query(self, session_id: str, text: str, terms: list[str], method: str, page: int,
                  results: int, relaxed: bool, elapsed_ms: float) -> int:
        visit = self.touch(session_id).visits
        previous = self._last_query.get(session_id)
        if previous is not None and previous.visit != visit:
            previous = None  # missions do not span visits
        same_goal = previous is not None and (previous.text.lower() == text.lower()
                                              or bool(set(previous.terms) & set(terms)))
        if not same_goal:
            self._missions += 1
        row = QueryFact(
            id=len(self.queries) + 1, session_id=session_id, visit=visit,
            mission=previous.mission if same_goal else self._missions,
            order=previous.order + 1 if previous else 1,
            timestamp=self.clock(), text=text, terms=list(terms), n_terms=len(terms), method=method,
            page=page, results=results, relaxed=relaxed, elapsed_ms=elapsed_ms,
        )
        self.queries.append(row)
        self._last_query[session_id] = row
        return row.id

    def log_click(self, session_id: str, pid: str, query_id: int | None, rank: int | None) -> int:
        visit = self.touch(session_id).visits
        if query_id is not None and not 1 <= query_id <= len(self.queries):
            query_id = None  # an edited or stale link
        row = ClickFact(len(self.clicks) + 1, session_id, visit, self.clock(), query_id, pid, rank)
        self.clicks.append(row)
        return row.id

    def log_dwell(self, session_id: str, click_id: int, seconds: float) -> bool:
        """Store the time spent on a product page. Only its own visitor can set it, once."""
        if not 1 <= click_id <= len(self.clicks) or not math.isfinite(seconds) or seconds < 0:
            return False
        click = self.clicks[click_id - 1]
        if click.session_id != session_id or click.dwell_s is not None:
            return False
        click.dwell_s = round(min(seconds, MAX_DWELL_S), 1)
        return True

    def table(self, name: str) -> pd.DataFrame:
        """One table ("sessions", "requests", "queries", "clicks") as a DataFrame.

        Fact tables get the time dimension as extra columns: date, hour and weekday.
        """
        rows = self.sessions.values() if name == "sessions" else getattr(self, name)
        df = pd.DataFrame([asdict(row) for row in rows], columns=[f.name for f in fields(TABLES[name])])
        if name != "sessions":
            stamps = pd.to_datetime(df["timestamp"])
            df["date"] = stamps.dt.date
            df["hour"] = stamps.dt.hour
            df["weekday"] = stamps.dt.day_name()
        return df

    def summary(self) -> dict[str, int]:
        """Headline counts."""
        return {
            "visitors": len(self.sessions),
            "requests": len(self.requests),
            "queries": len(self.queries),
            "clicks": len(self.clicks),
        }


# The dashboard's report

PAGE_NAMES = {"index": "Search page", "search": "Results page", "product": "Product page",
              "dashboard": "Dashboard"}
DWELL_BUCKETS = [(0, 10, "under 10 s"), (10, 30, "10–30 s"), (30, 60, "30–60 s"),
                 (60, 180, "1–3 min"), (180, math.inf, "over 3 min")]


@dataclass
class Bar:
    label: str
    value: float
    text: str  # the value as shown next to the bar
    share: float = 0.0  # length relative to the longest bar, 0 to 1


@dataclass
class Chart:
    title: str
    explanation: str
    bars: list[Bar]
    columns: bool = False  # vertical columns (an ordered axis such as hours) instead of horizontal bars
    unit: str = ""

    def __post_init__(self):
        top = max((bar.value for bar in self.bars), default=0)
        for bar in self.bars:
            bar.share = bar.value / top if top else 0


@dataclass
class Kpi:
    label: str
    value: str
    explanation: str


def _bars(counts: pd.Series, labels: dict | None = None, total: float | None = None) -> list[Bar]:
    """Bars from counts, labelled with the count and, given a total, its share."""
    bars = []
    for key, value in counts.items():
        text = f"{value:,.0f}" + (f" · {value / total:.0%}" if total else "")
        bars.append(Bar(str((labels or {}).get(key, key)), float(value), text))
    return bars


def _pct(part: float, whole: float) -> str:
    return f"{part / whole:.0%}" if whole else "–"


def _seconds(value: float) -> str:
    if value is None or pd.isna(value):
        return "–"
    return f"{value:.0f} s" if value < 90 else f"{value / 60:.1f} min"


def report(store: AnalyticsStore, method_labels: dict[str, str] | None = None,
           product_title: Callable[[str], str | None] = lambda pid: None,
           recent_visits: int = 8) -> dict:
    """Indicators, charts and tables for the dashboard, computed from the store's tables."""
    sessions, requests = store.table("sessions"), store.table("requests")
    queries, clicks = store.table("queries"), store.table("clicks")
    if requests.empty:
        return {"empty": True}

    searches = queries[queries["page"] == 1]  # a new search, not the next page of one
    visits = requests.groupby(["session_id", "visit"])
    clicked = clicks["query_id"].dropna().astype(int)
    pages_with_click = queries["id"].isin(clicked)
    dwell = clicks["dwell_s"].dropna()
    from_search = clicks.dropna(subset=["rank"])
    missions = searches.groupby("mission").size()

    kpis = [
        Kpi("Visitors", f"{len(sessions):,}", "Different browsers (one cookie each)."),
        Kpi("Visits", f"{visits.ngroups:,}",
            f"Sit-downs: a visit ends after {VISIT_GAP.seconds // 60} minutes without activity."),
        Kpi("Pages per visit", f"{len(requests) / visits.ngroups:.1f}", "Page views in an average visit."),
        Kpi("Searches", f"{len(searches):,}", "Queries submitted (the next pages of a query are not counted)."),
        Kpi("Click-through rate", _pct(pages_with_click.sum(), len(queries)),
            "Results pages from which at least one product was opened."),
        Kpi("Clicks in the top 3", _pct((from_search["rank"] <= 3).sum(), len(from_search)),
            "Opened products that were ranked 1st to 3rd. High means the ranking puts the right products first."),
        Kpi("Median dwell time", _seconds(dwell.median() if len(dwell) else None),
            "Time on a product page before going back or leaving."),
        Kpi("Searches per mission", f"{missions.mean():.1f}" if len(missions) else "–",
            "How many searches people need for one goal. More means they had to rephrase."),
        Kpi("Relaxed searches", _pct(searches["relaxed"].sum(), len(searches)),
            "Searches where no product had every word, answered with the closest matches."),
        Kpi("Median search time", f"{queries['elapsed_ms'].median():.0f} ms" if len(queries) else "–",
            "Time the engine needed to rank a results page."),
    ]

    charts = {}
    by_hour = requests.groupby("hour").size().reindex(range(24), fill_value=0)
    charts["hours"] = Chart(
        "Page views by hour of the day",
        "When people use the site, over all days. Peaks show the best time for campaigns, and quiet hours the "
        "best time for maintenance.",
        [Bar(f"{h:02d}", float(v), f"{v:,} at {h:02d}:00–{h:02d}:59") for h, v in by_hour.items()],
        columns=True,
    )
    days = pd.date_range(requests["date"].min(), requests["date"].max()).date[-31:]
    by_day = requests.groupby("date").size().reindex(days, fill_value=0)
    charts["days"] = Chart(
        "Page views per day",
        "Traffic over the last days (up to 31), to see whether the site is used more or less over time.",
        [Bar(d.strftime("%d/%m"), float(v), f"{v:,} on {d:%a %d %b}") for d, v in by_day.items()],
        columns=True,
    )
    charts["pages"] = Chart(
        "Pages opened",
        "Page views by type of page. Many results pages and few product pages means people search a lot but "
        "rarely find something worth opening.",
        _bars(requests["page"].value_counts(), PAGE_NAMES, len(requests)),
    )
    charts["methods"] = Chart(
        "Ranking method of each search",
        "The custom score is the default, so the other methods show people who changed the ranking on purpose.",
        _bars(searches["method"].value_counts(), method_labels, len(searches)),
    )
    n_terms = searches["n_terms"].clip(upper=6).value_counts().reindex(range(0, 7), fill_value=0)
    charts["terms"] = Chart(
        "Words per search",
        "Number of words after pre-processing (stop words removed). Short queries are vague, long ones risk "
        "matching nothing and needing relaxed matching.",
        [Bar("6+" if k == 6 else str(k), float(v), f"{v:,} · {_pct(v, len(searches))}")
         for k, v in n_terms.items() if k > 0 or v],
    )
    ranks = from_search["rank"].astype(int)
    by_rank = ranks.clip(upper=21).value_counts().reindex(range(1, 22), fill_value=0)
    charts["ranks"] = Chart(
        "Rank of the opened products",
        "Position in the results of every product opened from a search (21+ means a later page). Most clicks "
        "should be at the top; clicks far down suggest the best products are ranked too low.",
        [Bar("21+" if r == 21 else str(r), float(v), f"{v:,} clicks at rank {'21 or later' if r == 21 else r}")
         for r, v in by_rank.items()],
        columns=True,
    )
    charts["dwell"] = Chart(
        "Dwell time on product pages",
        "How long people stayed on a product they opened. Very short stays (under 10 s) usually mean the "
        "product was not what the result promised; long ones, that it was interesting.",
        [Bar(label, float(n), f"{n:,} · {_pct(n, len(dwell))}")
         for low, high, label in DWELL_BUCKETS
         for n in [int(((dwell >= low) & (dwell < high)).sum())]],
    )
    charts["devices"] = Chart("Devices", "Visitors by type of device, from the User-Agent.",
                              _bars(sessions["device"].value_counts(), total=len(sessions)))
    charts["browsers"] = Chart("Browsers", "Visitors by browser.",
                               _bars(sessions["browser"].value_counts().head(6), total=len(sessions)))
    charts["systems"] = Chart("Operating systems", "Visitors by operating system.",
                              _bars(sessions["os"].value_counts().head(6), total=len(sessions)))

    # Tables
    query_text = searches.assign(key=searches["text"].str.lower().str.strip())
    clicks_by_text = (clicks.dropna(subset=["query_id"])
                      .assign(key=lambda c: c["query_id"].astype(int).map(
                          queries.set_index("id")["text"].str.lower().str.strip())))
    top_queries = (query_text.groupby("key")
                   .agg(text=("text", "first"), searches=("id", "size"), results=("results", "median"),
                        relaxed=("relaxed", "any"))
                   .join(clicks_by_text.groupby("key").size().rename("clicks"))
                   .fillna({"clicks": 0})
                   .sort_values(["searches", "clicks"], ascending=False))
    top_queries["clicks"] = top_queries["clicks"].astype(int)
    unanswered = top_queries[top_queries["relaxed"] | (top_queries["results"] == 0)].head(8)

    products = (clicks.groupby("pid")
                .agg(opens=("id", "size"), rank=("rank", "median"), dwell=("dwell_s", "median"))
                .sort_values("opens", ascending=False).head(10))
    products["title"] = [product_title(pid) or pid for pid in products.index]

    visit_rows = []
    last_visits = (requests.groupby(["session_id", "visit"])["timestamp"].min()
                   .sort_values(ascending=False).head(recent_visits))
    for (sid, visit), start in last_visits.items():
        visitor = store.sessions[sid]
        own = searches[(searches["session_id"] == sid) & (searches["visit"] == visit)]
        visit_rows.append({
            "visitor": sid[:6],
            "start": start,
            "context": f"{visitor.browser} · {visitor.os} · {visitor.device}",
            "pages": int(((requests["session_id"] == sid) & (requests["visit"] == visit)).sum()),
            "missions": [list(group["text"]) for _, group in own.groupby("mission", sort=False)],
        })

    return {
        "empty": False,
        "simulated": int(sessions["simulated"].sum()),
        "visitors": len(sessions),
        "since": requests["timestamp"].min(),
        "kpis": kpis,
        "charts": charts,
        "top_queries": top_queries.head(10).to_dict("records"),
        "unanswered": unanswered.to_dict("records"),
        "products": products.reset_index().to_dict("records"),
        "visits": visit_rows,
    }
