"""The validation report, written for someone who plans media rather than someone who writes models."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from . import model, pipeline, validate

TEST_NAMES = {
    "next_month": "Price the next month",
    "missing_block": "Fill a missing month",
    "cold_start: four buys": "New network, audience and four buys known",
    "cold_start: audience only": "New network, audience known, no costs",
    "cold_start: four buys, no audience": "New network, four buys known, no audience",
    "cold_start: nothing": "New network, nothing known",
    "random_airings": "Random rows (not used for decisions)",
}


def pct(x: float, sign: bool = False) -> str:
    return "" if pd.isna(x) else (f"{x:+.1%}" if sign else f"{x:.1%}")


def table(head: list[str], rows: list[list]) -> str:
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    return "\n".join(out + ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]) + "\n"


def write(result: dict, cfg: dict, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    v, card = result["tests"], result["card"]
    nets = result["networks"].set_index("NETWORK_ID")
    s = validate.summarize(v, ["test"]).set_index("test")
    nm = s.loc["next_month"]
    cov = validate.coverage(v, cfg)
    tiers = card.rates.drop_duplicates(model.CELL).TIER.value_counts()
    status = card.buys.STATUS.value_counts(normalize=True)
    lines = [
        f"# Validation report, rate card {result['version']}", "",
        f"Status: **{result['status']}**" + (f" ({'; '.join(result['reasons'])})" if result["reasons"] else ""), "",
        "## The short version", "",
        f"When this method prices a month it has not seen, half of the buys land within {pct(nm.card_error)} of what "
        f"was really paid. A pivot-table average misses by {pct(nm.average_error)} on the same buys, and a cleaned "
        f"median by {pct(nm.median_error)}.", "",
        f"Plans add rates up, so totals matter more than any one buy. Added over the whole test, the card comes to "
        f"{pct(nm.card_total, True)} against the dollars paid. The plain average comes to "
        f"{pct(nm.average_total, True)} and the cleaned median to {pct(nm.median_total, True)}.", "",
        f"Two buys on the same network, in the same daypart and month, are often struck at different prices. A perfect "
        f"card would still miss the typical buy by about {pct(pipeline.noise_floor(card))}, so that is the floor.", "",
        "## Error by test", "",
        "Error is the median distance between the card and the price paid. Dollar-weighted error counts big buys "
        "more. Total is the card's dollars added up against the dollars paid: plus means the card is too high.", "",
        table(["Test", "Buys", "Card error", "Dollar-weighted", "Total", "Cleaned median error", "Plain average error"],
              [[TEST_NAMES[t], f"{int(s.loc[t].buys):,}", pct(s.loc[t].card_error), pct(s.loc[t].card_spend_error),
                pct(s.loc[t].card_total, True), pct(s.loc[t].median_error), pct(s.loc[t].average_error)]
               for t in TEST_NAMES if t in s.index]),
        "The random-row test is in the table to show why it isn't used. Units from one buy share a price, so "
        "hiding random rows leaves the answer in the training data and flatters whichever card memorizes best.", "",
        "## How much to trust each tier", "",
        table(["Tier", "Where the rate comes from", "Network-dayparts", "Buys inside the 80% range"],
              [[t, model.TIERS[t], int(tiers.get(t, 0)),
                pct(cov.set_index("TIER").coverage.get(t, float("nan")))] for t in model.TIERS]),
        "The range is learned on half the networks and checked on the other half.", "",
        "## What was set aside", "",
        f"{pct(status.get('excluded', 0))} of buys sat more than {cfg['outliers']['exclude_ratio']:.0f} times away "
        f"from their network-daypart's normal price and were left out of the rates and the scores, and "
        f"{pct(status.get('capped', 0))} were pulled back to the limit. Zero and $1 costs are treated as bonus units. "
        "None of these rows are changed in the source table.", "",
        "## Next-month error by daypart", "",
    ]
    x = v[v.test == "next_month"]
    head = ["Buys", "Card error", "Dollar-weighted", "Total", "Cleaned median error"]

    def rows(by, label):
        return [[label(r[by])] + [f"{int(r.buys):,}", pct(r.card_error), pct(r.card_spend_error),
                                  pct(r.card_total, True), pct(r.median_error)]
                for _, r in validate.summarize(x, [by]).iterrows()]

    lines += [table(["Daypart"] + head, rows("DAYPART", str)), "## Next-month error by network", "",
              "Networks with no usable cost can't be scored here. Their expected error is the matching new-network row "
              "in the first table.", "",
              table(["Network"] + head, rows("NETWORK_ID", lambda n: f"{nets.NETWORK_NAME[n]} ({n})"))]
    path = out_dir / "validation_report.md"
    path.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    r = card.rates.copy()
    r[["UNIT_COST_30", "LOW_30", "HIGH_30"]] = r[["UNIT_COST_30", "LOW_30", "HIGH_30"]].round(0)
    r[["CPM", "CPP"]] = r[["CPM", "CPP"]].round(2)
    r.to_csv(out_dir / "rate_card.csv", index=False, lineterminator="\n")
    card.buys.loc[card.buys.STATUS != "ok", model.BUY + ["COST30", "AIRINGS", "STATUS"]].to_csv(
        out_dir / "outliers.csv", index=False, lineterminator="\n")
    if result["review"] is not None:
        result["review"].to_csv(out_dir / "review_list.csv", index=False, lineterminator="\n")
    return path
