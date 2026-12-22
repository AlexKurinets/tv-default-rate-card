"""Holdout tests that copy the three jobs the card is used for.

next_month    Fit on everything up to a month, price the next one. This is what the monthly process does.
missing_block Hide whole network-daypart-months, then fill them. This is imputation.
cold_start    Hide a network's costs entirely, or all but a handful of buys, and price it from the fallbacks.

A random split of airings would mean less: airings from one buy carry the same price, so a random split puts part of
the answer in the training set. It is run only to show how much that flatters each card, and nothing is decided on it.
"""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from . import model

KEYS = model.CELL + ["QUARTER"]


def _score(test: str, held: pd.DataFrame, card: model.RateCard, base: pd.DataFrame, skip: set) -> pd.DataFrame:
    b = model.to_buys(model.usable(held), card.factors)
    b = b[[k not in skip for k in zip(b.NETWORK_ID, b.DAYPART, b.BROADCAST_MONTH, b.ADVERTISER_ID)]]
    r = b.merge(card.rates[KEYS + ["UNIT_COST_30", "TIER"]], on=KEYS)
    r = r.merge(base, on=KEYS)
    r["test"] = test
    r["err"] = np.log(r.COST30 / r.UNIT_COST_30)          # positive: the real price was above the card
    return r[["test"] + KEYS + ["PEER_GROUP", "BROADCAST_MONTH", "TIER", "AIRINGS", "COST30", "UNIT_COST_30",
                                "AVERAGE", "MEDIAN", "err"]]


_shared: tuple = ()


def _init(*args) -> None:
    global _shared
    _shared = args


def _one(job: tuple) -> pd.DataFrame | None:
    """Fit without the held rows and score them."""
    a, networks, cfg, skip = _shared
    test, held, hide = job
    if not len(model.usable(a[held])):
        return None
    if isinstance(hide, str):
        train = a.assign(COST_USD=a.COST_USD.mask(held))
    else:
        train = a[~held if hide is None else hide & ~held]
        if test.endswith("no audience"):
            known = train.NETWORK_ID.isin(a.NETWORK_ID[held].unique())
            train = train.assign(IMPRESSIONS_000=train.IMPRESSIONS_000.mask(known))
    return _score(test, a[held], model.fit(train, networks, cfg), model.baselines(train, networks), skip)


def _jobs(a: pd.DataFrame, buys: pd.DataFrame, rng: np.random.Generator) -> list[tuple]:
    """(test name, rows held out, how they are hidden).

    The last field is None to drop the held rows, "cost" to blank only their cost, or a mask of the rows that exist at
    that point in time.
    """
    jobs = []
    # Next month. A quarter can only be priced once some of it has been seen, so the first month of each quarter is
    # left out: one year of data holds one look at each quarter.
    month = a.BROADCAST_MONTH.to_numpy()
    months = sorted(a.loc[a.COST_USD.notna(), "BROADCAST_MONTH"].unique())
    quarter = a.drop_duplicates("BROADCAST_MONTH").set_index("BROADCAST_MONTH").QUARTER
    for i, m in enumerate(months):
        if i >= 4 and quarter[m] == quarter[months[i - 1]]:
            jobs.append(("next_month", month == m, month <= m))

    blocks = a[["NETWORK_ID", "DAYPART", "BROADCAST_MONTH"]].drop_duplicates()
    blocks["fold"] = rng.integers(0, 5, len(blocks))
    fold = a.merge(blocks, on=["NETWORK_ID", "DAYPART", "BROADCAST_MONTH"], how="left").fold.to_numpy()
    jobs += [("missing_block", fold == f, None) for f in range(5)]

    per_net = buys.groupby("NETWORK_ID").size()
    rich = rng.permutation(per_net.index[per_net >= 60].to_numpy())
    one_buy = ["NETWORK_ID", "DAYPART", "BROADCAST_MONTH", "ADVERTISER_ID"]
    for part in np.array_split(rich, 6):
        inside = a.NETWORK_ID.isin(part).to_numpy()
        jobs.append(("cold_start: audience only", inside, "cost"))
        jobs.append(("cold_start: nothing", inside, None))
        few = a[inside & a.COST_USD.gt(1).to_numpy()].drop_duplicates(one_buy)
        few = few.sample(frac=1.0, random_state=int(rng.integers(1 << 30))).groupby("NETWORK_ID").head(4)
        kept = a.merge(few[one_buy].assign(keep=True), on=one_buy, how="left").keep.notna().to_numpy()
        jobs.append(("cold_start: four buys", inside & ~kept, "cost"))
        jobs.append(("cold_start: four buys, no audience", inside & ~kept, None))
    jobs.append(("random_airings", rng.random(len(a)) < 0.2, None))
    return jobs


def run(airings: pd.DataFrame, networks: pd.DataFrame, cfg: dict, seed: int = 7, workers: int = 4) -> pd.DataFrame:
    """Every test, each fitted from scratch without the rows it is scored on. Same seed, same result."""
    a = airings.reset_index(drop=True)
    full = model.fit(a, networks, cfg)
    x = full.buys[full.buys.STATUS == "excluded"]
    skip = set(zip(x.NETWORK_ID, x.DAYPART, x.BROADCAST_MONTH, x.ADVERTISER_ID))
    jobs = _jobs(a, full.buys, np.random.default_rng(seed))
    shared = (a, networks, cfg, skip)
    if workers <= 1:
        _init(*shared)
        parts = [_one(j) for j in jobs]
    else:
        with ProcessPoolExecutor(workers, initializer=_init, initargs=shared) as pool:
            parts = list(pool.map(_one, jobs))
    return pd.concat([p for p in parts if p is not None], ignore_index=True)


def summarize(v: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    """Median absolute error, spend-weighted error, typical signed miss and the miss on total dollars, for the
    card and for the two simple cards."""
    d = v.assign(spend=v.COST30 * v.AIRINGS)
    cards = {"card": "UNIT_COST_30", "median": "MEDIAN", "average": "AVERAGE"}
    for name, col in cards.items():
        d[f"{name}_bias"] = v[col] / v.COST30 - 1
        d[f"{name}_error"] = d[f"{name}_bias"].abs()
        d[f"{name}_dollars"] = v[col] * v.AIRINGS
        d[f"{name}_miss"] = (v[col] - v.COST30).abs() * v.AIRINGS
    g = d.groupby(by, sort=True)
    out = {"buys": g.size()}
    for name in cards:
        out[f"{name}_error"] = g[f"{name}_error"].median()
        out[f"{name}_spend_error"] = g[f"{name}_miss"].sum() / g.spend.sum()
        out[f"{name}_bias"] = g[f"{name}_bias"].median()
        out[f"{name}_total"] = g[f"{name}_dollars"].sum() / g.spend.sum() - 1
    return pd.DataFrame(out).reset_index()


RANGE_TESTS = {"A": ["next_month", "missing_block"], "B": ["next_month", "missing_block", "cold_start: four buys"],
               "C": ["cold_start: four buys", "cold_start: four buys, no audience"], "D": ["cold_start: audience only"], "E": ["cold_start: nothing"]}


def ranges(v: pd.DataFrame, cfg: dict) -> dict:
    """Low and high for each tier, in log terms, from the errors that tier made on buys it had not seen."""
    tail = (1 - cfg["interval"]) / 2
    out = {}
    for tier, tests in RANGE_TESTS.items():
        e = v[(v.TIER == tier) & v.test.isin(tests)].err
        if len(e) >= 50:
            out[tier] = (float(e.quantile(tail)), float(e.quantile(1 - tail)))
    widest = max(out.values(), key=lambda r: r[1] - r[0]) if out else (-0.7, 0.7)
    return {t: out.get(t, widest) for t in RANGE_TESTS}


def coverage(v: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """Share of buys inside the range when the range is learned from half the networks and checked on the rest."""
    nets = np.array(sorted(v.NETWORK_ID.unique()))
    half = pd.Series(np.arange(len(nets)) % 2, index=nets)
    side = v.NETWORK_ID.map(half)
    rows = []
    for s in (0, 1):
        r = ranges(v[side != s], cfg)
        for tier, tests in RANGE_TESTS.items():
            e = v[(side == s) & (v.TIER == tier) & v.test.isin(tests)].err
            rows.append((tier, len(e), int(((e >= r[tier][0]) & (e <= r[tier][1])).sum())))
    c = pd.DataFrame(rows, columns=["TIER", "buys", "inside"]).groupby("TIER").sum()
    c["coverage"] = c.inside / c.buys
    return c.reset_index()


def gate(v: pd.DataFrame, cfg: dict) -> list[str]:
    """Reasons not to publish. An empty list means the version can go live."""
    g = cfg["gate"]
    s = summarize(v[v.test == "next_month"], ["test"]).iloc[0]
    c = coverage(v, cfg)
    cov = c.inside.sum() / c.buys.sum()
    reasons = []
    if abs(s.card_total) > g["max_total_miss"]:
        reasons.append(f"next-month total is off by {s.card_total:+.1%}, outside +/-{g['max_total_miss']:.0%}")
    if g["must_beat_baseline"] and s.card_error >= min(s.median_error, s.average_error):
        reasons.append(f"next-month error {s.card_error:.1%} does not beat a simple card "
                       f"({min(s.median_error, s.average_error):.1%})")
    if not g["coverage"][0] <= cov <= g["coverage"][1]:
        reasons.append(f"range coverage {cov:.0%} is outside {g['coverage'][0]:.0%} to {g['coverage'][1]:.0%}")
    return reasons
