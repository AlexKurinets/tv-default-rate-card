"""The whole monthly run through the Snowflake connector and the files in sql/."""
import copy

import pandas as pd
import pytest

from ratecard import calendar, db, pipeline, report

pytestmark = pytest.mark.skipif(not db.is_local(), reason="these tests write invented data")


@pytest.fixture(scope="module")
def con(world, tmp_path_factory):
    with db.session(tmp_path_factory.mktemp("warehouse")) as c:
        db.init(c)
        db.append(c, world.networks, "NETWORKS")
        db.append(c, world.occurrences, "AD_OCCURRENCES")
        db.append(c, world.advertiser_rates, "ADVERTISER_RATES")
        yield c


@pytest.fixture(scope="module")
def runs(con, cfg):
    first = pipeline.build(con, "2026-11", cfg)
    strict = copy.deepcopy(cfg)
    strict["gate"]["max_total_miss"] = 0.0
    held = pipeline.build(con, "2026-12", strict)
    live_after_hold = pipeline.live_version(con)
    second = pipeline.build(con, "2026-12", cfg, tests=held["tests"])
    return first, held, live_after_hold, second


def test_sql_and_python_calendars_agree(con, world):
    q = db.query(con, "SELECT AIRING_ID, BROADCAST_MONTH, QUARTER, DAYPART FROM AIRINGS_CLEAN ORDER BY AIRING_ID")
    p = calendar.clean(world.occurrences, world.networks).sort_values("AIRING_ID").reset_index(drop=True)
    for col in ["BROADCAST_MONTH", "QUARTER", "DAYPART"]:
        assert (q[col].astype(str) == p[col].astype(str)).all(), col


def test_a_held_version_does_not_replace_the_live_one(runs, con):
    first, held, live_after_hold, second = runs
    assert first["status"] == "published" and held["status"] == "held" and held["reasons"]
    assert live_after_hold == first["version"]
    assert pipeline.live_version(con) == second["version"]
    stored = db.query(con, f"SELECT STATUS, REASONS FROM RATE_CARD_VERSIONS WHERE VERSION = '{held['version']}'")
    assert stored.STATUS[0] == "held" and "total" in stored.REASONS[0]


@pytest.fixture(autouse=True)
def _priced(runs, con):
    pipeline.assign(con, "2027-01")


def test_assigning_twice_changes_nothing(runs, con, world):
    once = db.query(con, "SELECT * FROM AIRING_COSTS ORDER BY AIRING_ID")
    pipeline.assign(con, "2027-01")
    twice = db.query(con, "SELECT * FROM AIRING_COSTS ORDER BY AIRING_ID")
    a = calendar.clean(world.occurrences, world.networks)
    assert len(once) == (a.BROADCAST_MONTH == "2027-01").sum()
    pd.testing.assert_frame_equal(once, twice)


def test_assigned_cost_is_rate_times_length_factor(runs, con):
    d = db.query(con, """
        SELECT c.ASSIGNED_COST, c.LOW_COST, c.HIGH_COST, r.UNIT_COST_30, f.FACTOR
        FROM AIRING_COSTS c
        JOIN RATE_CARD r ON r.VERSION = c.VERSION AND r.NETWORK_ID = c.NETWORK_ID AND r.DAYPART = c.DAYPART
                        AND r.QUARTER = 1
        JOIN LENGTH_FACTORS f ON f.VERSION = c.VERSION AND f.LENGTH_SEC = c.LENGTH_SEC
        WHERE c.COST_SOURCE = 'default'""").astype(float)
    assert len(d) > 1000
    assert (d.ASSIGNED_COST / (d.UNIT_COST_30 * d.FACTOR) - 1).abs().max() < 1e-9
    assert (d.LOW_COST < d.ASSIGNED_COST).all() and (d.ASSIGNED_COST < d.HIGH_COST).all()


def test_an_advertisers_own_rate_wins(runs, con, world):
    d = db.query(con, """
        SELECT o.ADVERTISER_ID, c.NETWORK_ID, c.DAYPART, c.LENGTH_SEC, c.ASSIGNED_COST, c.LOW_COST
        FROM AIRING_COSTS c JOIN AD_OCCURRENCES o ON o.AIRING_ID = c.AIRING_ID
        WHERE c.COST_SOURCE = 'advertiser' AND c.LENGTH_SEC = 30""")
    m = d.merge(world.advertiser_rates, on=["ADVERTISER_ID", "NETWORK_ID", "DAYPART"])
    assert len(m) == len(d) > 0
    assert (m.ASSIGNED_COST == m.UNIT_COST_30).all() and m.LOW_COST.isna().all()


def test_review_list_holds_only_large_moves(runs, cfg):
    r = runs[3]["review"]
    assert (r.CHANGE.abs() > cfg["review"]["move_threshold"]).all()


def test_an_unknown_network_is_reported_not_dropped(runs, con, world):
    assert pipeline.unpriced(con, "2027-01").empty
    new = world.occurrences[world.occurrences.AIRED_AT_ET >= "2027-01-05"].head(3).assign(NETWORK_ID="NEWNET")
    new["AIRING_ID"] = [9_000_001, 9_000_002, 9_000_003]
    db.append(con, new, "AD_OCCURRENCES")
    try:
        pipeline.assign(con, "2027-01")
        left = pipeline.unpriced(con, "2027-01")
        assert left.NETWORK_ID.tolist() == ["NEWNET"] and int(left.AIRINGS[0]) == 3
    finally:
        con.cursor().execute("DELETE FROM AD_OCCURRENCES WHERE NETWORK_ID = 'NEWNET'")


def test_source_rows_are_never_changed(runs, con, world):
    d = db.query(con, "SELECT COUNT(*) AS N, SUM(COST_USD) AS C FROM AD_OCCURRENCES")
    assert int(d.N[0]) == len(world.occurrences) and float(d.C[0]) == pytest.approx(world.occurrences.COST_USD.sum())


def test_report_files(runs, cfg, tmp_path):
    path = report.write(runs[3], cfg, tmp_path)
    text = path.read_text(encoding="utf-8")
    assert "Price the next month" in text and "Next-month error by network" in text and "nan" not in text
    assert {p.name for p in tmp_path.iterdir()} == {"validation_report.md", "rate_card.csv", "outliers.csv",
                                                   "review_list.csv"}


def test_month_argument_is_checked(con):
    with pytest.raises(ValueError):
        pipeline.assign(con, "2027-01' OR 1=1 --", version="x")
