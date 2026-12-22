# TV default rate card

Estimates what a national linear TV unit costs when an advertiser hasn't supplied their own rates. It reads a year of ad-occurrence costs from Snowflake, including the gaps and the bad rows, and produces a rate for every network, daypart and quarter with a low, a high, a letter for how much evidence is behind it, and a CPM and CPP where audience data supports them. Each month it refits, tests itself on data it hasn't seen, publishes or holds the new version, and prices the new airings.

This is a reference implementation of the architecture behind a default rate card I built for a mid-sized independent media buying agency. The production build is under NDA, so a few integrations are abstracted behind adapters, and it runs on synthetic data: every network, advertiser and dollar in it is made up. The figures below show how the method behaves on data with planted problems. They are not TV prices, and real data will score differently.

[![CI](https://github.com/AlexKurinets/tv-default-rate-card/actions/workflows/ci.yml/badge.svg)](https://github.com/AlexKurinets/tv-default-rate-card/actions/workflows/ci.yml)

## How it fits together

```mermaid
flowchart LR
  O[(AD_OCCURRENCES<br/>cost, length, impressions)] --> V[AIRINGS_CLEAN view<br/>broadcast calendar, dayparts]
  V --> B[Buys at :30 cost<br/>bonus units out, outliers labeled]
  B --> S[Quarter index<br/>matched network-dayparts]
  B --> L[Levels with fallbacks<br/>tiers A to E]
  S --> C[Candidate card]
  L --> C
  C --> T{Holdout tests<br/>and gate}
  T -- pass --> P[(RATE_CARD<br/>published version)]
  T -- fail --> H[(held, with reasons<br/>old card stays live)]
  P --> A[MERGE into AIRING_COSTS<br/>advertiser rate wins]
  V --> A
```

## Results on the synthetic year

122,281 airings on 64 networks, of which 112,514 fall in 2026. Ten networks have only a trickle of buys and four have no cost at all. Error is the median gap between the rate and the price paid, on buys the model never saw.

| Test | Card | Cleaned median | Plain average | Card total vs paid |
|---|---|---|---|---|
| Price the next month | 15.1% | 18.1% | 20.0% | +0.7% |
| Fill a missing month | 15.0% | 18.1% | 19.6% | -0.1% |
| New network, audience and four buys known | 20.6% | 31.3% | 30.2% | -6.1% |
| New network, audience known, no costs | 21.0% | 41.9% | 43.8% | +0.2% |
| New network, four buys known, no audience | 26.0% | 31.3% | 30.2% | -10.9% |
| New network, nothing known | 42.1% | 41.9% | 43.8% | -3.4% |

Buys in the same network, daypart and month differ by enough that a perfect card would still miss the typical one by about 14.4%. The plain average overstates next-month dollars by 25.7%, because a handful of live events and keying errors sit in the mean.

[docs/sample/validation_report.md](docs/sample/validation_report.md) has the full report from this run, with error by daypart and by network, and [docs/sample/rate_card.csv](docs/sample/rate_card.csv) has the card.

The last row is the limit of the method. With no costs and no audience data, the fallback is no better than a peer average, and the card says so with a tier E and a range that runs from about 60% below the rate to about double it.

## Design decisions

**The buy is the unit of evidence, not the airing.** Units in one buy share one negotiated price. Counting airings lets a 40-unit deal outvote ten advertisers, and it breaks validation too: a random row split leaves the answer in the training data. On random rows the cleaned median looks better than this method (14.2% against 14.7%). On the next month it is clearly worse (18.1% against 15.1%). Tests here hide whole months, whole network-daypart-months or whole networks (`src/ratecard/validate.py`).

**The seasonal index compares each network-daypart with itself.** A quarterly average moves when more prime is bought, even if no price changed. `tests/test_model.py` has a case where the raw average rises more than 80% in the fourth quarter on constant prices and the index stays flat.

**Fallbacks are a blend, not a switch.** Each network-daypart leans on its network's level in proportion to how few buys it has. The weight comes from the data: the spread between buys against the spread between network-dayparts (`fit` in `src/ratecard/model.py`).

**Totals matter more than single units.** A model fitted on logs gives a middle price, and plans add prices up. The card corrects for that. Without the correction, next-month totals were 1.5% low.

**Bad rows are labeled, never deleted.** Every capped or excluded buy is in `outliers.csv` with its reason, so a planner can disagree with one.

**A version has to earn its place.** The build publishes only if next-month totals, error against the simple cards and range coverage all pass the limits in `config/rate_card.yaml`. A held version is stored with its reasons and the live card doesn't move.

**An advertiser's own rate always wins.** `sql/040_assign_costs.sql` is a MERGE keyed on the airing, so rerunning a month changes nothing, and every priced airing carries its source, tier and card version.

[docs/method.md](docs/method.md) explains all of this for media planners, [docs/runbook.md](docs/runbook.md) covers the monthly run, and [docs/ctv.md](docs/ctv.md) sketches a CTV extension.

## Running it

```bash
docker compose up -d --build --wait
```

This seeds the synthetic year, builds and tests a card through December 2026, publishes it and prices January 2027, in about a minute after the image is built. The report and the card land in `reports/`. Then:

```bash
docker compose exec ratecard ratecard profile
docker compose exec ratecard ratecard show BR01
docker compose exec ratecard ratecard build --through 2026-11 --out reports/nov
docker compose exec ratecard ratecard build --through 2026-12 --out reports/dec
docker compose exec ratecard ratecard assign --month 2027-01
```

Without an account, Snowflake is played by [fakesnow](https://github.com/tekumara/fakesnow), which runs Snowflake SQL on DuckDB behind the standard Python connector. With `SNOWFLAKE_ACCOUNT` set, the same code opens a real session. I have run this repo on the emulator only, so expect to check the view and the MERGE on a real account first.

## Tests

```bash
pip install -r requirements.txt
python -m pytest -q
```

51 tests: the calendar in SQL against the calendar in Python, length factors and the seasonal index against the values the data was generated from, no training on held-out rows, range coverage on networks the ranges weren't learned from, a held version leaving the live card alone, and rerunning a month without changing a row. CI also brings up the Compose stack and runs every command above through `scripts/smoke.sh`.

## Layout

```
config/rate_card.yaml   every threshold
sql/                    schema, broadcast-calendar view, profile, monthly MERGE
src/ratecard/model.py   cleaning, length factors, seasonal index, levels and tiers
src/ratecard/validate.py  holdout tests, ranges, publishing gate
src/ratecard/pipeline.py  build, review list, assign
src/ratecard/seed.py    the synthetic year and its planted problems
docs/                   method, runbook, CTV note, sample report and card
```

## What is left out

- Live sports and other tentpoles. Their prices are set aside as events; they need a list of their own.
- Local spot, syndication, and separate upfront and scatter cards. If the source data labels the market, it becomes one more column in the view.
- A trend between years. One year has one look at each quarter (see the end of [docs/method.md](docs/method.md)).
- A real audience universe. `universe_000` in the config is a round placeholder, so CPP here is only an example.

MIT, Alex Kurinets
