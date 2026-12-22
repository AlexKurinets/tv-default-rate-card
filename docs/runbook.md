# Running it yourself

## Every month

1. Load the new airings into `AD_OCCURRENCES`. Leave `COST_USD` empty where there is no cost.
2. `ratecard build --through 2026-12` fits a new version on everything through that broadcast month, runs the holdout
   tests, and publishes the version if it passes. Read `reports/validation_report.md`.
3. Look at `reports/review_list.csv`: rates that moved more than 25% since the live version. Each row shows both rates,
   both tiers and the number of buys.
4. `ratecard assign --month 2027-01` prices the new month. Run it again whenever you like; it updates the same rows.
   Anything it couldn't price is printed by network.

## When a version is held

The run says why, and the reason is stored in `RATE_CARD_VERSIONS`. The previous card stays live, so step 4 still works.

| Reason | Usual cause | What to do |
|---|---|---|
| Next-month total is off | a real price move, or a cost feed that changed meaning | compare the last month's report by network |
| Does not beat a simple card | too little history, or a load with duplicate rows | run `ratecard profile` and look at row counts |
| Range coverage is outside limits | prices got noisier or calmer than the ranges expect | check `outliers.csv` for a new pattern |

## When a network isn't priced

Add it to `NETWORKS` with a peer group and build again. It will start in tier D or E and climb as costs arrive.

## Pointing it at your Snowflake account

1. Fill in `.env` from `.env.example` and export it. Key-pair sign-in is supported for scheduled runs.
2. Run `sql/010_schema.sql` in a schema of its own, then edit `sql/020_airings.sql` so it reads your occurrence table.
   That view is the only place that knows your column names and your daypart definitions.
3. `ratecard profile` first. If the counts look wrong there, nothing after it will be right.

The Python runs wherever you run it, and reads the airings into memory. To keep rows inside Snowflake, run it as a
Snowflake notebook or in Snowpark Container Services.

## Tables

| Table | One row is | Written by |
|---|---|---|
| `AD_OCCURRENCES` | an airing as delivered | your load; never changed here |
| `NETWORKS` | a network and its peer group | you |
| `ADVERTISER_RATES` | a rate an advertiser gave you; always wins | you |
| `RATE_CARD` | version, network, daypart, quarter | `build` |
| `SEASONAL_INDEX`, `LENGTH_FACTORS` | the index and factors behind a version | `build` |
| `RATE_CARD_VERSIONS` | a version, its status and reasons | `build` |
| `AIRING_COSTS` | a priced airing with its source, tier and version | `assign` |
