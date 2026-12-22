"""A synthetic year of national TV ad occurrences, plus one new month to price.

Every network, advertiser and dollar here is invented. The generator plants the problems real cost data has, so
the method can be scored against a known answer: airings priced as one buy, zero-cost bonus units, remnant rates,
keying errors, event pricing, whole missing months, thin networks and networks with no cost at all.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

import numpy as np
import pandas as pd

DAYPARTS = ["Early Morning", "Daytime", "Early Fringe", "Prime Access", "Prime", "Late Fringe", "Overnight",
            "Weekend Day"]
# Start minute (Eastern) and length in minutes of the window each daypart's airings are drawn from.
WINDOWS = {"Early Morning": (360, 180), "Daytime": (540, 420), "Early Fringe": (960, 180),
           "Prime Access": (1140, 60), "Prime": (1200, 180), "Late Fringe": (1380, 180),
           "Overnight": (1560, 240), "Weekend Day": (360, 780)}

# peer group: (networks, median audience in thousands, median CPM in dollars, Q1..Q4 price index)
GROUPS = {
    "Broadcast": (4, 2400, 19.0, (0.95, 1.04, 0.86, 1.15)),
    "Entertainment": (15, 330, 9.0, (0.94, 1.02, 0.93, 1.11)),
    "News": (7, 520, 9.5, (0.97, 0.98, 0.99, 1.06)),
    "Sports": (7, 420, 17.0, (0.98, 0.93, 0.90, 1.19)),
    "Kids and Family": (7, 240, 7.0, (0.86, 0.96, 0.95, 1.23)),
    "Lifestyle": (10, 270, 10.0, (0.96, 1.07, 0.92, 1.05)),
    "Movies": (6, 250, 7.5, (0.95, 1.00, 0.96, 1.09)),
    "Spanish Language": (8, 360, 8.5, (0.93, 1.05, 0.98, 1.04)),
}
AUDIENCE = {"Early Morning": 0.45, "Daytime": 0.55, "Early Fringe": 0.75, "Prime Access": 0.95, "Prime": 1.50,
            "Late Fringe": 0.65, "Overnight": 0.25, "Weekend Day": 0.70}
CPM_FACTOR = {"Early Morning": 0.85, "Daytime": 0.75, "Early Fringe": 0.90, "Prime Access": 1.05, "Prime": 1.55,
              "Late Fringe": 0.95, "Overnight": 0.45, "Weekend Day": 0.90}
VOLUME = {"Early Morning": 0.8, "Daytime": 1.3, "Early Fringe": 1.0, "Prime Access": 0.7, "Prime": 1.3,
          "Late Fringe": 0.9, "Overnight": 0.8, "Weekend Day": 1.0}
NAMES = ["Alder", "Basin", "Cobalt", "Dunmore", "Ember", "Fallow", "Garnet", "Hollis", "Inlet", "Juniper",
         "Kestrel", "Larkfield", "Marlow", "Nimbus", "Orchard"]

BUY_SD = 0.20          # spread between buys in the same network, daypart and month
AIRING_SD = 0.03       # spread between airings inside one buy
LENGTH_FACTOR = {15: 0.58, 30: 1.0, 60: 1.88}
SCALES = {"full": 3.0, "small": 1.4}


@dataclass
class World:
    networks: pd.DataFrame
    occurrences: pd.DataFrame
    advertiser_rates: pd.DataFrame
    truth: pd.DataFrame          # the :30 price each network, daypart and quarter was generated around
    planted: pd.DataFrame        # which airings carry which planted problem


def broadcast_weeks(first_monday: dt.date, last_sunday: dt.date) -> pd.DataFrame:
    """Mondays of the broadcast year, with the month and quarter each week belongs to."""
    mondays = pd.date_range(first_monday, last_sunday, freq="7D")
    sundays = mondays + pd.Timedelta(days=6)
    return pd.DataFrame({"monday": mondays, "month": sundays.strftime("%Y-%m"), "quarter": sundays.quarter})


def _networks(rng: np.random.Generator) -> pd.DataFrame:
    rows = []
    for g, (count, audience, cpm, _) in GROUPS.items():
        for i in range(count):
            rows.append({"NETWORK_ID": f"{''.join(w[0] for w in g.split())}{g.split()[0][1].upper()}{i + 1:02d}",
                         "NETWORK_NAME": f"{NAMES[i]} {g}", "PEER_GROUP": g,
                         "audience": audience * np.exp(rng.normal(0, 0.45)),
                         "cpm": cpm * np.exp(rng.normal(0, 0.14)),
                         "history": "rich"})
    n = pd.DataFrame(rows)
    # Ten thin networks and four with no usable cost, taken from the cable groups.
    cable = n.index[n.PEER_GROUP != "Broadcast"].to_numpy()
    picked = rng.choice(cable, size=14, replace=False)
    n.loc[picked[:10], "history"] = "thin"
    n.loc[picked[10:], "history"] = "none"
    n["has_impressions"] = True
    n.loc[picked[12:], "has_impressions"] = False
    return n


def generate(scale: str = "full", seed: int = 20260105) -> World:
    rng = np.random.default_rng(seed)
    nets = _networks(rng)
    weeks = broadcast_weeks(dt.date(2025, 12, 29), dt.date(2027, 1, 31))
    months = weeks.groupby("month", sort=True).agg(quarter=("quarter", "first"), mondays=("monday", list))

    truth_rows, buys = [], []
    month_noise = {(g, m): rng.normal(0, 0.03) for g in GROUPS for m in months.index}
    advertisers = np.array([f"ADV{i:03d}" for i in range(1, 181)])
    adv_level = dict(zip(advertisers, rng.normal(0, 0.06, len(advertisers))))
    for net in nets.itertuples():
        idx = GROUPS[net.PEER_GROUP][3]
        for dp in DAYPARTS:
            fit = rng.normal(0, 0.16)              # this network is stronger or weaker here than its peers
            aud = net.audience * AUDIENCE[dp] * np.exp(rng.normal(0, 0.12))
            base = np.log(aud * net.cpm * CPM_FACTOR[dp]) + fit
            for q in range(1, 5):
                truth_rows.append((net.NETWORK_ID, dp, q, float(np.exp(base) * idx[q - 1])))
            for m, info in months.iterrows():
                lam = SCALES[scale] * VOLUME[dp] * (1.6 if net.PEER_GROUP == "Broadcast" else 1.0)
                if net.history == "thin":
                    lam *= 0.06
                for _ in range(rng.poisson(lam)):
                    adv = rng.choice(advertisers)
                    price = base + np.log(idx[info.quarter - 1]) + month_noise[(net.PEER_GROUP, m)] \
                        + adv_level[adv] + rng.normal(0, BUY_SD)
                    buys.append((net.NETWORK_ID, net.PEER_GROUP, dp, m, adv, price, aud, net.history,
                                 net.has_impressions, 1 + rng.poisson(6.0)))
    b = pd.DataFrame(buys, columns=["NETWORK_ID", "PEER_GROUP", "DAYPART", "MONTH", "ADVERTISER_ID", "log_price",
                                    "aud", "history", "has_impressions", "units"])
    b["buy"] = np.arange(len(b))
    b["LENGTH_SEC"] = rng.choice([15, 30, 60], size=len(b), p=[0.42, 0.52, 0.06])
    b["remnant"] = rng.random(len(b)) < np.where(b.DAYPART.isin(["Overnight", "Daytime"]), 0.07, 0.015)
    event_ok = (b.PEER_GROUP.isin(["Sports", "Broadcast"])) & b.DAYPART.isin(["Prime", "Weekend Day"])
    b["event"] = event_ok & (rng.random(len(b)) < 0.03)
    b.loc[b.remnant, "log_price"] += np.log(rng.uniform(0.06, 0.15, b.remnant.sum()))
    b.loc[b.event, "log_price"] += np.log(rng.uniform(7, 16, b.event.sum()))

    o = b.loc[b.index.repeat(b.units)].reset_index(drop=True)
    n = len(o)
    o["LENGTH_FACTOR"] = o.LENGTH_SEC.map(LENGTH_FACTOR)
    cost = np.exp(o.log_price + rng.normal(0, AIRING_SD, n)) * o.LENGTH_FACTOR
    bonus = rng.random(n) < 0.035
    typo = ~bonus & (rng.random(n) < 0.004)
    cost = np.where(typo, cost * rng.choice([0.1, 10.0, 100.0], n), cost)
    cost = np.where(bonus, 0.0, np.round(cost, 0))
    o["COST_USD"] = cost
    o["IMPRESSIONS_000"] = np.where(o.has_impressions & (rng.random(n) < 0.86),
                                    np.round(o.aud * np.exp(rng.normal(0, 0.18, n)), 1), np.nan)

    # Air times: a day in the broadcast month that fits the daypart, then a minute inside the window.
    mondays = {m: info.mondays for m, info in months.iterrows()}
    monday = np.array([mondays[m][k % len(mondays[m])] for m, k in zip(o.MONTH, rng.integers(0, 60, n))])
    weekend = (o.DAYPART == "Weekend Day").to_numpy()
    day = np.where(weekend, rng.integers(5, 7, n), rng.integers(0, 5, n))
    start = o.DAYPART.map(lambda d: WINDOWS[d][0]).to_numpy()
    span = o.DAYPART.map(lambda d: WINDOWS[d][1]).to_numpy()
    minute = start + np.floor(rng.random(n) * span)
    o["AIRED_AT_ET"] = pd.to_datetime(monday) + pd.to_timedelta(day, unit="D") + pd.to_timedelta(minute, unit="m")

    # Missing cost: networks with none at all, single networks dark for two months, one whole group for August.
    missing = (o.history == "none").to_numpy().copy()
    rich = nets.loc[nets.history == "rich", "NETWORK_ID"].to_numpy()
    for net_id in rng.choice(rich, size=12, replace=False):
        first = int(rng.integers(1, 11))
        gone = {f"2026-{first:02d}", f"2026-{first + 1:02d}"}
        missing |= ((o.NETWORK_ID == net_id) & o.MONTH.isin(gone)).to_numpy()
    missing |= ((o.PEER_GROUP == "Lifestyle") & (o.MONTH == "2026-08")).to_numpy()
    missing |= (rng.random(n) < 0.02)
    missing |= (o.MONTH == "2027-01").to_numpy()          # the new month arrives without costs
    o.loc[missing, "COST_USD"] = np.nan

    o["PROGRAM_TYPE"] = np.where(o.event, "Live Event", "Regular")
    o = o.sort_values(["AIRED_AT_ET", "buy"], kind="stable").reset_index(drop=True)
    o["AIRING_ID"] = np.arange(1, n + 1)
    planted = pd.DataFrame({"AIRING_ID": o.AIRING_ID, "buy": o.buy, "remnant": o.remnant, "event": o.event})
    planted["bonus"] = o.COST_USD.eq(0)

    big = b[(b.MONTH == "2027-01") & (b.history == "rich")].drop_duplicates("ADVERTISER_ID").head(12)
    rates = pd.DataFrame({"ADVERTISER_ID": big.ADVERTISER_ID, "NETWORK_ID": big.NETWORK_ID, "DAYPART": big.DAYPART,
                          "UNIT_COST_30": np.round(np.exp(big.log_price) * 0.9, 0)}).reset_index(drop=True)
    cols = ["AIRING_ID", "AIRED_AT_ET", "NETWORK_ID", "ADVERTISER_ID", "PROGRAM_TYPE", "LENGTH_SEC", "COST_USD",
            "IMPRESSIONS_000"]
    truth = pd.DataFrame(truth_rows, columns=["NETWORK_ID", "DAYPART", "QUARTER", "TRUE_COST_30"])
    truth = truth.merge(nets[["NETWORK_ID", "PEER_GROUP", "history", "has_impressions"]], on="NETWORK_ID")
    return World(nets[["NETWORK_ID", "NETWORK_NAME", "PEER_GROUP"]], o[cols], rates, truth, planted)
