"""The rate card itself: clean, index, shrink, and fall back.

Everything works on the log of the :30-equivalent cost, so errors are proportional (a $500 miss matters more on a
$2,000 unit than on a $60,000 one) and one expensive unit can't drag a whole cell.

The unit of evidence is the buy, not the airing. One advertiser's 40 units on one network, in one daypart and one
month, were priced once. Counting them as 40 observations would let one deal outvote ten others.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

CELL = ["NETWORK_ID", "DAYPART"]
BUY = ["NETWORK_ID", "PEER_GROUP", "DAYPART", "BROADCAST_MONTH", "QUARTER", "ADVERTISER_ID"]
QUARTERS = [1, 2, 3, 4]
TIERS = {
    "A": "own history",
    "B": "own history blended with the network's level",
    "C": "network's other dayparts",
    "D": "peer CPM times the network's audience",
    "E": "peer median for the daypart",
}


# ------------------------------------------------------------------------------------------------ cleaning
def usable(airings: pd.DataFrame) -> pd.DataFrame:
    """Airings with a price. Zero and $1 costs are bonus units and make-goods, not cheap airtime."""
    return airings[airings.COST_USD.notna() & (airings.COST_USD > 1)].copy()


def length_factors(priced: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """What a :15 or :60 costs next to a :30, from places that sold both.

    The ratio is taken inside one network, daypart and month, so it isn't distorted by cheap networks selling
    more :15s. The median across those places is the factor.
    """
    base = cfg["base_length_sec"]
    med = priced.groupby(CELL + ["BROADCAST_MONTH", "LENGTH_SEC"]).COST_USD.median().unstack("LENGTH_SEC")
    rows = [(base, 1.0, 0)]
    for length in [c for c in med.columns if c != base]:
        ratio = (med[length] / med[base]).dropna() if base in med else pd.Series(dtype=float)
        if len(ratio) >= cfg["min_length_pairs"]:
            rows.append((int(length), float(ratio.median()), len(ratio)))
        else:
            rows.append((int(length), float(cfg["default_length_factors"].get(int(length), length / base)),
                         len(ratio)))
    return pd.DataFrame(rows, columns=["LENGTH_SEC", "FACTOR", "PAIRS"])


def to_buys(priced: pd.DataFrame, factors: pd.DataFrame) -> pd.DataFrame:
    """One row per buy: the median :30-equivalent cost of its airings."""
    f = factors.set_index("LENGTH_SEC").FACTOR
    p = priced.assign(COST30=priced.COST_USD / priced.LENGTH_SEC.map(f))
    b = p.groupby(BUY, observed=True).agg(COST30=("COST30", "median"), AIRINGS=("AIRING_ID", "size"),
                                          IMPRESSIONS_000=("IMPRESSIONS_000", "mean"),
                                          IMP_AIRINGS=("IMPRESSIONS_000", "count")).reset_index()
    b["y"] = np.log(b.COST30)
    return b


def flag_outliers(buys: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """Label each buy ok, capped or excluded. Nothing is deleted; the label and limit are kept for review.

    A buy is compared with the median of its own network and daypart. Where that cell has too few buys to have a
    trustworthy median, it is compared with what its network and its peers' daypart pattern imply.
    """
    o = cfg["outliers"]
    b = buys.copy()
    cell = b.groupby(CELL).y
    count = cell.transform("size")
    net_med = b.groupby("NETWORK_ID").y.transform("median")
    pattern = (b.y - net_med).groupby([b.PEER_GROUP, b.DAYPART]).transform("median")
    center = np.where(count >= o["min_buys"], cell.transform("median"), net_med + pattern)
    dev = b.y - center
    mad = dev.abs().groupby([b.NETWORK_ID, b.DAYPART]).transform("median")
    pooled = dev.abs().groupby(b.PEER_GROUP).transform("median")
    sigma = 1.4826 * np.where(count >= o["min_buys"], mad, pooled)
    limit = o["cap_mads"] * np.maximum(sigma, o["mad_floor"])
    out = dev.abs() > np.log(o["exclude_ratio"])
    b["STATUS"] = np.where(out, "excluded", np.where(dev.abs() > limit, "capped", "ok"))
    b["y_used"] = center + np.clip(dev, -limit, limit)
    b.loc[out, "y_used"] = np.nan
    return b


# ------------------------------------------------------------------------------------------ seasonal index
def _wavg(v: np.ndarray, w: np.ndarray, code: np.ndarray, size: int) -> np.ndarray:
    """Weighted average of v within each code; NaN where a code has no rows."""
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.bincount(code, v * w, size) / np.bincount(code, w, size)


def seasonal_index(buys: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """Price by quarter relative to the year, from cells matched with themselves.

    Averaging all costs by quarter mixes price with sales mix: a quarter with more prime units looks expensive
    even if no price moved. Here each network-daypart is compared only with itself across quarters, then the
    changes are averaged. Peer groups with few matched cells are pulled toward the all-network index.
    """
    b = buys[buys.y_used.notna()]
    cq = b.groupby(["PEER_GROUP"] + CELL + ["QUARTER"]).agg(y=("y_used", "mean"), n=("y_used", "size")).reset_index()
    cq["w"] = cq.n / (cq.n + 2.0)
    seen = cq.groupby(CELL).QUARTER.transform("nunique")
    cq = cq[seen >= 2]

    def fit(d: pd.DataFrame) -> pd.Series:
        cell = d.groupby(CELL).ngroup().to_numpy()
        q = d.QUARTER.to_numpy(dtype=int) - 1
        y, w = d.y.to_numpy(), d.w.to_numpy()
        s = np.zeros(4)
        for _ in range(200):
            level = _wavg(y - s[q], w, cell, cell.max() + 1)
            new = np.nan_to_num(_wavg(y - level[cell], w, q, 4))
            new -= np.log(np.exp(new).mean())
            done = np.abs(new - s).max() < 1e-7
            s = new
            if done:
                break
        return pd.Series(s, index=QUARTERS)

    overall = fit(cq)
    rows = []
    for g in sorted(buys.PEER_GROUP.unique()):
        d = cq[cq.PEER_GROUP == g]
        own = fit(d) if len(d) else overall
        cells = d.groupby("QUARTER").size().reindex(QUARTERS).fillna(0)
        w = cells / (cells + cfg["season"]["shrink_cells"])
        s = w * own + (1 - w) * overall
        s -= np.log(np.exp(s).mean())
        rows += [(g, q, float(np.exp(s[q])), int(cells[q])) for q in QUARTERS]
    return pd.DataFrame(rows, columns=["PEER_GROUP", "QUARTER", "INDEX_VALUE", "CELLS"])


# ------------------------------------------------------------------------------------------ levels and tiers
@dataclass
class RateCard:
    rates: pd.DataFrame
    factors: pd.DataFrame
    season: pd.DataFrame
    buys: pd.DataFrame
    notes: dict = field(default_factory=dict)


def fit(airings: pd.DataFrame, networks: pd.DataFrame, cfg: dict, ranges: dict | None = None) -> RateCard:
    """Build the card for every network and daypart, whether or not it has any cost history."""
    priced = usable(airings)
    factors = length_factors(priced, cfg)
    buys = flag_outliers(to_buys(priced, factors), cfg)
    season = seasonal_index(buys, cfg)
    s = season.set_index(["PEER_GROUP", "QUARTER"]).INDEX_VALUE
    b = buys[buys.y_used.notna()].copy()
    b["z"] = b.y_used - np.log(s.reindex(pd.MultiIndex.from_frame(b[["PEER_GROUP", "QUARTER"]])).to_numpy())

    grid = networks[["NETWORK_ID", "PEER_GROUP"]].merge(pd.DataFrame({"DAYPART": sorted(airings.DAYPART.unique())}),
                                                        how="cross")
    cell = b.groupby(CELL).agg(own=("z", "mean"), BUYS=("z", "size"), AIRINGS=("AIRINGS", "sum")).reset_index()
    grid = grid.merge(cell, on=CELL, how="left").fillna({"BUYS": 0, "AIRINGS": 0})

    # Daypart pattern by peer group and level by network, fitted together so a network that only sells prime
    # isn't mistaken for an expensive one.
    seen = grid[grid.BUYS > 0].copy()
    seen["w"] = seen.BUYS / (seen.BUYS + 3.0)
    slots = grid[["PEER_GROUP", "DAYPART"]].drop_duplicates().reset_index(drop=True)
    slot_id = pd.MultiIndex.from_frame(slots)
    slot = slot_id.get_indexer(pd.MultiIndex.from_frame(seen[["PEER_GROUP", "DAYPART"]]))
    net, net_names = pd.factorize(seen.NETWORK_ID)
    own, sw = seen.own.to_numpy(), seen.w.to_numpy()
    pat = np.zeros(len(slots))
    for _ in range(200):
        lev = _wavg(own - pat[slot], sw, net, len(net_names))
        new = pd.Series(_wavg(own - lev[net], sw, slot, len(slots)))
        new = new.fillna(new.groupby(slots.DAYPART).transform("mean")).fillna(0.0)
        new = (new - new.groupby(slots.PEER_GROUP).transform("mean")).to_numpy()
        done = np.abs(new - pat).max() < 1e-7
        pat = new
        if done:
            break
    pattern = pd.Series(pat, index=slot_id)
    level = pd.Series(lev, index=net_names)
    grid["pattern"] = pattern.reindex(pd.MultiIndex.from_frame(grid[["PEER_GROUP", "DAYPART"]])).to_numpy()

    # What peers say about a network before its own costs are looked at: CPM times audience where there is
    # audience data, the peer group's middle network where there isn't.
    aud = airings.groupby(CELL).IMPRESSIONS_000.mean().rename("aud").reset_index()
    grid = grid.merge(aud, on=CELL, how="left")
    seen = seen.merge(aud, on=CELL, how="left")
    seen["log_cpm"] = seen.own - np.log(seen.aud)
    peer_cpm = seen.groupby(["PEER_GROUP", "DAYPART"]).log_cpm.median()
    net_group = networks.set_index("NETWORK_ID").PEER_GROUP
    level_group = level.groupby(level.index.map(net_group)).median()
    grid["cpm_route"] = peer_cpm.reindex(pd.MultiIndex.from_frame(grid[["PEER_GROUP", "DAYPART"]])).to_numpy() \
        + np.log(grid.aud)
    grid["peer_route"] = grid.PEER_GROUP.map(level_group).fillna(level.median()) + grid.pattern
    grid["outside"] = grid.cpm_route.fillna(grid.peer_route)

    # The network's own level, blended with the outside view according to how much history it has.
    k_net = cfg["tiers"]["peer_network_buys"]
    net_buys = grid.groupby("NETWORK_ID").BUYS.transform("sum")
    own_level = grid.NETWORK_ID.map(level)
    outside_level = (grid.outside - grid.pattern).groupby(grid.NETWORK_ID).transform("mean")
    w_net = net_buys / (net_buys + k_net)
    network_view = np.where(own_level.notna(), w_net * own_level.fillna(0) + (1 - w_net) * outside_level,
                            np.nan) + grid.pattern

    # How far a cell's own average should be trusted: noise between buys against real spread between cells.
    within = float((b.z - b.groupby(CELL).z.transform("mean")).pow(2).sum() / max(len(b) - len(cell), 1))
    gap = grid.own - network_view
    n = grid.BUYS.replace(0, np.nan)
    solid = n >= cfg["tiers"]["own_min_buys"]
    between = max(float((gap[solid] ** 2 - within / n[solid]).mean()), 0.005) if solid.any() else 0.03
    k = within / between
    w = (grid.BUYS / (grid.BUYS + k)).to_numpy()
    blended = np.where(grid.BUYS > 0, w * grid.own.fillna(0) + (1 - w) * network_view, network_view)
    grid["mu"] = np.where(np.isnan(blended), grid.outside, blended)
    grid["TIER"] = np.select(
        [grid.BUYS >= cfg["tiers"]["own_min_buys"], grid.BUYS > 0, own_level.notna(), grid.cpm_route.notna()],
        ["A", "B", "C", "D"], "E")

    # CPM only where enough of the cell's airings carry impressions.
    cov = b.groupby(CELL).agg(imp=("IMP_AIRINGS", "sum"), air=("AIRINGS", "sum"), nb=("z", "size"))
    ok = (cov.imp / cov.air >= cfg["tiers"]["cpm_min_coverage"]) & (cov.nb >= cfg["tiers"]["cpm_min_buys"])
    has_cpm = pd.MultiIndex.from_frame(grid[CELL]).map(ok.to_dict())
    grid["cpm_ok"] = pd.Series(has_cpm, index=grid.index).fillna(False).astype(bool)

    # Plans add rates up, and the exponential of an average log is a middle price, not an average one. Without this
    # step every total comes out a little low.
    spread = b.z - b.groupby(CELL).z.transform("mean")
    lift = float(np.exp(spread).mean()) if cfg.get("mean_correction", True) else 1.0

    quarters = buys.groupby(CELL).QUARTER.agg(lambda q: set(q)).to_dict()
    r = grid.merge(season[["PEER_GROUP", "QUARTER", "INDEX_VALUE"]], on="PEER_GROUP")
    r["UNIT_COST_30"] = np.exp(r.mu) * r.INDEX_VALUE * lift
    r["QUARTER_OBSERVED"] = [q in quarters.get((a, d), ()) for a, d, q in zip(r.NETWORK_ID, r.DAYPART, r.QUARTER)]
    r["CPM"] = np.where(r.cpm_ok, r.UNIT_COST_30 / r.aud, np.nan)
    r["CPP"] = r.CPM * cfg["universe_000"] / 100.0
    r["BASIS"] = r.TIER.map(TIERS)
    for t in TIERS:
        lo, hi = (ranges or {}).get(t, (np.nan, np.nan))
        m = r.TIER == t
        r.loc[m, "LOW_30"] = r.UNIT_COST_30[m] * np.exp(lo)
        r.loc[m, "HIGH_30"] = r.UNIT_COST_30[m] * np.exp(hi)
    r["BUYS"] = r.BUYS.astype(int)
    r["AIRINGS"] = r.AIRINGS.astype(int)
    cols = CELL + ["PEER_GROUP", "QUARTER", "UNIT_COST_30", "LOW_30", "HIGH_30", "TIER", "BASIS", "BUYS", "AIRINGS",
                   "QUARTER_OBSERVED", "CPM", "CPP"]
    r = r[cols].sort_values(CELL + ["QUARTER"]).reset_index(drop=True)
    return RateCard(r, factors, season, buys, {"within_var": within, "between_var": between, "k": k, "lift": lift})


def baselines(airings: pd.DataFrame, networks: pd.DataFrame) -> pd.DataFrame:
    """Two simple cards to beat, both by network, daypart and quarter, falling back to the network-daypart and then
    the peer group.

    AVERAGE is the pivot table: mean cost per 30 seconds of every row with a cost, bonus zeros included.
    MEDIAN is the careful version: bonus units dropped and the median taken, so a few bad rows can't move it.
    """
    p = airings[airings.COST_USD.notna()].copy()
    p["c30"] = p.COST_USD / p.LENGTH_SEC * 30
    grid = networks[["NETWORK_ID", "PEER_GROUP"]].merge(pd.DataFrame({"DAYPART": sorted(airings.DAYPART.unique())}),
                                                        how="cross").merge(pd.DataFrame({"QUARTER": QUARTERS}),
                                                                           how="cross")
    for label, rows, how in [("AVERAGE", p, "mean"), ("MEDIAN", p[p.COST_USD > 1], "median")]:
        out = grid
        for name, keys in [("q", CELL + ["QUARTER"]), ("c", CELL), ("g", ["PEER_GROUP", "DAYPART"])]:
            out = out.merge(rows.groupby(keys).c30.agg(how).rename(name).reset_index(), on=keys, how="left")
        grid = grid.assign(**{label: out.q.fillna(out.c).fillna(out.g).to_numpy()})
    return grid[CELL + ["QUARTER", "AVERAGE", "MEDIAN"]]
