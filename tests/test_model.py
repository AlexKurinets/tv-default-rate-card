import numpy as np
import pandas as pd
import pytest

from ratecard import model, seed


def rows(net, dp, month, costs, adv0=0, group="G", length=30, imps=100.0):
    q = (int(month[-2:]) - 1) // 3 + 1
    return pd.DataFrame({"NETWORK_ID": net, "PEER_GROUP": group, "DAYPART": dp, "BROADCAST_MONTH": month, "QUARTER": q,
                         "ADVERTISER_ID": [f"A{adv0 + i}" for i in range(len(costs))], "LENGTH_SEC": length,
                         "COST_USD": np.array(costs, dtype=float), "IMPRESSIONS_000": imps})


def frame(parts):
    f = pd.concat(parts, ignore_index=True)
    f["AIRING_ID"] = range(len(f))
    return f


def test_length_factors_match_what_was_generated(card):
    f = card.factors.set_index("LENGTH_SEC").FACTOR
    assert f[30] == 1.0
    assert f[15] == pytest.approx(seed.LENGTH_FACTOR[15], abs=0.02)
    assert f[60] == pytest.approx(seed.LENGTH_FACTOR[60], abs=0.10)


def test_length_factor_falls_back_when_pairs_are_scarce(cfg):
    a = frame([rows("N", "Prime", "2026-01", [100, 100]), rows("N", "Prime", "2026-01", [90, 90], 5, length=15)])
    f = model.length_factors(a, cfg).set_index("LENGTH_SEC")
    assert f.FACTOR[15] == cfg["default_length_factors"][15] and f.PAIRS[15] == 1


def test_bonus_units_are_not_cheap_airtime():
    a = frame([rows("N", "Prime", "2026-01", [100, 0, 1, np.nan])])
    assert model.usable(a).COST_USD.tolist() == [100]


def test_one_buy_counts_once_however_many_units_it_ran(cfg):
    big = pd.concat([rows("N", "Prime", "2026-01", [200])] * 50)
    a = frame([big, rows("N", "Prime", "2026-01", [100, 100, 100], 1)])
    b = model.to_buys(a, model.length_factors(a, cfg))
    assert len(b) == 4 and b.AIRINGS.max() == 50
    assert np.exp(b.y.mean()) < 130          # an airing average would sit near 194


def test_outliers_are_labelled_and_kept(card, world, history):
    b = card.buys
    assert set(b.STATUS) == {"ok", "capped", "excluded"}
    planted = world.planted.merge(history[["AIRING_ID"] + model.BUY + ["COST_USD"]], on="AIRING_ID")
    planted = planted[planted.COST_USD > 1].groupby(model.BUY)[["remnant", "event"]].all().reset_index()
    m = b.merge(planted, on=model.BUY)
    assert (m.STATUS[m.remnant | m.event] != "ok").mean() > 0.85
    assert (m.STATUS[~(m.remnant | m.event)] == "excluded").mean() < 0.01


def test_seasonal_index_ignores_a_change_in_mix(cfg):
    """Prices never move, but the fourth quarter sells far more of the expensive daypart."""
    rng = np.random.default_rng(1)
    parts = []
    for n in range(12):
        for m in range(1, 13):
            prime = 10 if m >= 10 else 2
            for dp, price, k in [("Prime", 1000, prime), ("Overnight", 50, 6)]:
                parts.append(rows(f"N{n}", dp, f"2026-{m:02d}", price * np.exp(rng.normal(0, 0.05, k)), n * 100))
    a = frame(parts)
    b = model.flag_outliers(model.to_buys(a, model.length_factors(a, cfg)), cfg)
    s = model.seasonal_index(b, cfg).INDEX_VALUE
    raw = a.groupby("QUARTER").COST_USD.mean()
    assert raw[4] / raw[1] > 1.8
    assert s.between(0.97, 1.03).all()


def test_seasonal_index_recovers_the_generated_one(card):
    got = card.season.pivot(index="PEER_GROUP", columns="QUARTER", values="INDEX_VALUE")
    want = pd.DataFrame({g: v[3] for g, v in seed.GROUPS.items()}, index=model.QUARTERS).T
    assert (got - want).abs().to_numpy().max() < 0.10
    assert got.mean(axis=1).sub(1).abs().max() < 1e-9


def test_every_network_daypart_and_quarter_has_a_rate(card, world):
    r = card.rates
    assert len(r) == len(world.networks) * len(seed.DAYPARTS) * 4
    assert not r.duplicated(model.CELL + ["QUARTER"]).any()
    assert (r.UNIT_COST_30 > 0).all()
    assert set(r.TIER) == set(model.TIERS)


def test_tiers_follow_the_evidence(card, world, cfg):
    r = card.rates.merge(world.truth.drop_duplicates("NETWORK_ID")[["NETWORK_ID", "history", "has_impressions"]])
    none = r[r.history == "none"]
    assert set(none.TIER[none.has_impressions]) == {"D"} and set(none.TIER[~none.has_impressions]) == {"E"}
    assert (r.BUYS[r.TIER == "A"] >= cfg["tiers"]["own_min_buys"]).all()
    assert (r.BUYS[r.TIER == "C"] == 0).all()


def test_rates_are_close_to_the_generated_prices(card, world):
    r = card.rates.merge(world.truth.drop(columns="PEER_GROUP"), on=model.CELL + ["QUARTER"])
    err = (r.UNIT_COST_30 / r.TRUE_COST_30 - 1).abs().groupby(r.TIER).median()
    assert err["A"] < 0.08 and err["B"] < 0.18


def test_thin_cells_are_pulled_toward_the_network(cfg):
    """One odd buy in an otherwise well-known network shouldn't set that daypart's rate."""
    rng = np.random.default_rng(3)
    parts = []
    for n in range(6):
        for dp, price in [("Prime", 1000), ("Daytime", 300), ("Overnight", 100)]:
            for m in range(1, 13):
                k = 0 if (n == 0 and dp == "Overnight") else 3
                if k:
                    parts.append(rows(f"N{n}", dp, f"2026-{m:02d}", price * np.exp(rng.normal(0, 0.15, k)), n * 100))
    parts.append(rows("N0", "Overnight", "2026-05", [250], 999))
    nets = pd.DataFrame({"NETWORK_ID": [f"N{n}" for n in range(6)], "PEER_GROUP": "G"})
    r = model.fit(frame(parts), nets, cfg).rates.set_index(["NETWORK_ID", "DAYPART", "QUARTER"]).UNIT_COST_30
    assert 95 < r[("N0", "Overnight", 2)] < 200


def test_cpm_only_where_audience_data_supports_it(card, world, cfg):
    r = card.rates
    blind = world.truth.loc[~world.truth.has_impressions, "NETWORK_ID"].unique()
    assert r.CPM[r.NETWORK_ID.isin(blind)].isna().all()
    assert r.CPM.notna().mean() > 0.6
    known = r[r.CPM.notna()]
    assert np.allclose(known.CPP, known.CPM * cfg["universe_000"] / 100)


def test_totals_need_the_mean_correction(history, world, cfg, card):
    plain = model.fit(history, world.networks, cfg | {"mean_correction": False}).rates
    assert 1.01 < card.notes["lift"] < 1.05
    assert np.allclose(card.rates.UNIT_COST_30, plain.UNIT_COST_30 * card.notes["lift"])
