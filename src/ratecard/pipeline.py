"""The monthly run: build a version, test it, publish or hold it, then price the new airings."""
from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd

from . import config, db, model, validate

CARD_COLS = ["VERSION", "NETWORK_ID", "DAYPART", "QUARTER", "UNIT_COST_30", "LOW_30", "HIGH_30", "TIER", "BASIS",
             "BUYS", "AIRINGS", "QUARTER_OBSERVED", "CPM", "CPP"]


def read_airings(con, through: str) -> pd.DataFrame:
    a = db.query(con, f"SELECT * FROM AIRINGS_CLEAN WHERE BROADCAST_MONTH <= '{_month(through)}' "
                      "AND PEER_GROUP <> 'Unassigned' ORDER BY AIRING_ID")
    a["COST_USD"] = a.COST_USD.astype(float)
    a["IMPRESSIONS_000"] = a.IMPRESSIONS_000.astype(float)
    return a


def _month(text: str) -> str:
    return dt.datetime.strptime(text, "%Y-%m").strftime("%Y-%m")


def live_version(con) -> str | None:
    v = db.query(con, "SELECT VERSION FROM RATE_CARD_VERSIONS WHERE STATUS = 'published' "
                      "ORDER BY DATA_THROUGH DESC, BUILT_AT DESC LIMIT 1")
    return None if v.empty else v.VERSION[0]


def build(con, through: str, cfg: dict | None = None, tests: pd.DataFrame | None = None) -> dict:
    """Fit a version on data through one broadcast month, run the holdout tests, and publish it if they pass.

    A held version is stored with its reasons, so it can be looked at, and the card already live stays live. Pass the
    holdout results of an earlier build on the same data to apply new thresholds without refitting.
    """
    cfg = cfg or config.load()
    networks = db.query(con, "SELECT NETWORK_ID, NETWORK_NAME, PEER_GROUP FROM NETWORKS ORDER BY NETWORK_ID")
    airings = read_airings(con, through)
    if tests is None:
        tests = validate.run(airings, networks, cfg)
    reasons = validate.gate(tests, cfg)
    card = model.fit(airings, networks, cfg, validate.ranges(tests, cfg))
    previous = live_version(con)

    built = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None, microsecond=0)
    version = f"{through}.{len(db.query(con, 'SELECT VERSION FROM RATE_CARD_VERSIONS')) + 1}"
    status = "held" if reasons else "published"
    db.append(con, card.rates.assign(VERSION=version)[CARD_COLS], "RATE_CARD")
    db.append(con, card.factors.assign(VERSION=version)[["VERSION", "LENGTH_SEC", "FACTOR", "PAIRS"]],
              "LENGTH_FACTORS")
    db.append(con, card.season.assign(VERSION=version)[["VERSION", "PEER_GROUP", "QUARTER", "INDEX_VALUE", "CELLS"]],
              "SEASONAL_INDEX")
    con.cursor().execute(
        "INSERT INTO RATE_CARD_VERSIONS (VERSION, DATA_THROUGH, BUILT_AT, STATUS, REASONS, CONFIG_HASH) "
        f"VALUES ('{version}', '{through}', '{built}', '{status}', '{'; '.join(reasons)}', "
        f"'{config.config_hash()}')")
    return {"version": version, "status": status, "reasons": reasons, "card": card, "tests": tests,
            "networks": networks, "review": review(con, previous, version, cfg) if previous else None}


def review(con, old: str, new: str, cfg: dict) -> pd.DataFrame:
    """Rates that moved more than the threshold between two versions, largest move first."""
    r = db.query(con, f"""
        SELECT n.NETWORK_ID, n.DAYPART, n.QUARTER, o.UNIT_COST_30 AS OLD_RATE, n.UNIT_COST_30 AS NEW_RATE,
               o.TIER AS OLD_TIER, n.TIER AS NEW_TIER, n.BUYS
        FROM RATE_CARD n
        JOIN RATE_CARD o ON o.NETWORK_ID = n.NETWORK_ID AND o.DAYPART = n.DAYPART AND o.QUARTER = n.QUARTER
        WHERE n.VERSION = '{new}' AND o.VERSION = '{old}'""")
    r["CHANGE"] = r.NEW_RATE / r.OLD_RATE - 1
    r = r[r.CHANGE.abs() > cfg["review"]["move_threshold"]]
    return r.reindex(r.CHANGE.abs().sort_values(ascending=False).index).reset_index(drop=True)


def assign(con, month: str, version: str | None = None) -> pd.DataFrame:
    """Price one broadcast month from the live card. Returns the month's totals by cost source and tier."""
    version = version or live_version(con)
    if version is None:
        raise SystemExit("No published rate card. Run `ratecard build` first.")
    db.run_file(con, "040_assign_costs.sql", version=version, month=_month(month))
    out = db.query(con, f"""
        SELECT COST_SOURCE, TIER, COUNT(*) AS AIRINGS, SUM(ASSIGNED_COST) AS TOTAL_COST
        FROM AIRING_COSTS WHERE BROADCAST_MONTH = '{_month(month)}'
        GROUP BY COST_SOURCE, TIER ORDER BY COST_SOURCE, TIER""")
    out["TOTAL_COST"] = out.TOTAL_COST.astype(float)
    return out


def unpriced(con, month: str) -> pd.DataFrame:
    """Networks whose airings got no cost: new to the data, or added to NETWORKS after the live card was built."""
    return db.query(con, f"""
        SELECT a.NETWORK_ID, a.PEER_GROUP, COUNT(*) AS AIRINGS
        FROM AIRINGS_CLEAN a LEFT JOIN AIRING_COSTS c ON c.AIRING_ID = a.AIRING_ID
        WHERE a.BROADCAST_MONTH = '{_month(month)}' AND c.AIRING_ID IS NULL
        GROUP BY a.NETWORK_ID, a.PEER_GROUP ORDER BY a.NETWORK_ID""")


def noise_floor(card: model.RateCard) -> float:
    """The median error a perfect card would still make, because buys in the same network, daypart and month were
    struck at different prices. Measured from pairs of such buys: the gap between two is sqrt(2) times as wide as
    the gap between one and its true price."""
    b = card.buys[card.buys.STATUS == "ok"].sort_values(model.CELL + ["BROADCAST_MONTH", "ADVERTISER_ID"])
    gap = b.groupby(model.CELL + ["BROADCAST_MONTH"]).y.diff().dropna() / np.sqrt(2)
    return float(np.median(np.abs(np.expm1(np.concatenate([gap, -gap])))))
