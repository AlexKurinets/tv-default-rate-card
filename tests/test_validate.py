import numpy as np
import pandas as pd

from ratecard import pipeline, validate


def test_every_job_is_covered(results):
    assert set(results.test) == {"next_month", "missing_block", "cold_start: audience only", "cold_start: nothing",
                                 "cold_start: four buys", "cold_start: four buys, no audience", "random_airings"}


def test_next_month_never_trains_on_the_month_or_later(history):
    jobs = [j for j in validate._jobs(history, _buys(history), np.random.default_rng(1)) if j[0] == "next_month"]
    assert len(jobs) == 6
    for _, held, known in jobs:
        train = history[known & ~held]
        assert train.BROADCAST_MONTH.max() < history[held].BROADCAST_MONTH.min()


def test_missing_blocks_hide_whole_buys(history):
    key = ["NETWORK_ID", "DAYPART", "BROADCAST_MONTH", "ADVERTISER_ID"]
    for name, held, _ in validate._jobs(history, _buys(history), np.random.default_rng(1)):
        if name == "missing_block":
            assert not set(map(tuple, history[held][key].values)) & set(map(tuple, history[~held][key].values))


def _buys(history):
    return history[history.COST_USD > 1].drop_duplicates(["NETWORK_ID", "DAYPART", "BROADCAST_MONTH", "ADVERTISER_ID"])


def test_the_card_beats_both_simple_cards_where_it_matters(results):
    s = validate.summarize(results, ["test"]).set_index("test")
    for t in ["next_month", "missing_block", "cold_start: audience only", "cold_start: four buys",
              "cold_start: four buys, no audience"]:
        assert s.card_error[t] < min(s.median_error[t], s.average_error[t]), t


def test_nothing_known_is_no_better_than_a_peer_average(results):
    """Kept as a test so nobody quotes tier E as if it were an estimate of the network itself."""
    s = validate.summarize(results, ["test"]).set_index("test").loc["cold_start: nothing"]
    assert s.card_error > 0.30 and abs(s.card_error - s.median_error) < 0.05


def test_totals_are_close(results):
    s = validate.summarize(results, ["test"]).set_index("test")
    assert abs(s.card_total["next_month"]) < 0.05 and abs(s.card_total["missing_block"]) < 0.05
    assert s.average_total["next_month"] > 0.10


def test_error_is_near_the_floor(results, card):
    floor = pipeline.noise_floor(card)
    s = validate.summarize(results, ["test"]).set_index("test")
    assert 0.12 < floor < 0.17
    assert floor - 0.01 < s.card_error["next_month"] < floor + 0.04


def test_ranges_hold_on_networks_they_were_not_learned_from(results, cfg):
    c = validate.coverage(results, cfg).set_index("TIER").coverage
    assert c.between(0.70, 0.90).all()


def test_ranges_widen_as_evidence_thins(results, cfg):
    w = {t: hi - lo for t, (lo, hi) in validate.ranges(results, cfg).items()}
    assert w["A"] < w["B"] < w["E"] and w["D"] < w["E"]


def test_gate_passes_and_says_why_when_it_does_not(results, cfg):
    assert validate.gate(results, cfg) == []
    worse = results.assign(UNIT_COST_30=results.UNIT_COST_30 * 1.4)
    reasons = validate.gate(worse, cfg)
    assert len(reasons) == 2 and "total" in reasons[0] and "simple card" in reasons[1]


def test_same_seed_same_answer(history, world, cfg, card, results):
    """Refit three of the jobs in this process and compare with what the worker processes returned."""
    x = card.buys[card.buys.STATUS == "excluded"]
    skip = set(zip(x.NETWORK_ID, x.DAYPART, x.BROADCAST_MONTH, x.ADVERTISER_ID))
    jobs = validate._jobs(history, card.buys, np.random.default_rng(7))
    validate._init(history, world.networks, cfg, skip)
    again = pd.concat([validate._one(j) for j in jobs[:3]], ignore_index=True)
    assert set(again.test) == {"next_month"}
    pd.testing.assert_frame_equal(again, results.head(len(again)))
