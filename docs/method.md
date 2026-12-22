# How the rates are made

Written for people who plan media. No formulas; the code for each step is named at the end of its section.

## What the card answers

What would a :30 cost on this network, in this daypart, in this quarter, for an advertiser who hasn't given us their
own rates? Every rate comes with a low and a high, a letter for how much evidence is behind it, and the number of
buys it rests on.

## 1. Put every airing on the broadcast calendar

The TV day runs from 6:00 am to 6:00 am Eastern, and broadcast months run Monday to Sunday and end on the last Sunday
of the month. December 28, 2026 is a January airing on this calendar. (`sql/020_airings.sql`)

## 2. Decide which costs are prices

A zero or $1 cost is a bonus unit or a make-good. It tells you what a network owed somebody, not what airtime costs,
so it is left out. Costs more than six times above or below a network-daypart's normal price are set aside too: at the
bottom those are remnant and direct-response units, at the top live events and keying errors. Milder oddities are
pulled back to a limit. All of them are listed in `outliers.csv` with their label, and no source row is changed.
(`flag_outliers` in `src/ratecard/model.py`)

## 3. Count buys, not airings

If one advertiser bought 40 units in a month, that was one negotiation. Counting 40 airings would let that deal outvote
ten other advertisers. Each buy counts once, at its middle price. (`to_buys`)

## 4. Put every length on a :30 footing

A :15 rarely costs half of a :30. The factor is measured where the same network sold both lengths in the same daypart
and month, so it isn't distorted by cheaper networks running more :15s. (`length_factors`)

## 5. Measure the season like a price index

Averaging costs by quarter mixes up two things: prices moving, and more expensive inventory being bought. So each
network-daypart is compared only with itself across quarters, and those changes are averaged. Peer groups with few
matched network-dayparts lean on the all-network pattern. (`seasonal_index`)

## 6. Lean on the evidence there is

| Tier | When | Where the rate comes from |
|---|---|---|
| A | 8 or more buys in the network-daypart | its own history, with a light pull toward the network's level |
| B | 1 to 7 buys | its own history blended with the network's level, by how many buys there are |
| C | none here, some in other dayparts | the network's level, adjusted by how its peer group prices this daypart |
| D | no costs anywhere, audience data available | peer CPM for the daypart times this network's audience |
| E | no costs and no audience | the middle of the peer group for the daypart |

The step from A to E is gradual. A network-daypart with six buys isn't thrown out for missing a cutoff; it just leans
harder on the network. (`fit`)

## 7. Make totals add up

The middle price and the average price aren't the same when a few buys run high. Plans add rates up, so the card
publishes the average. Leaving this step out made next-month totals 1.5% low on the synthetic year. (`fit`, "lift")

## 8. Fill missing months

A missing month needs no special rule. The network-daypart's yearly level comes from the months that are there, and the
quarter index supplies the season. `QUARTER_OBSERVED` on each rate says whether that quarter had any real cost behind
it. (`fit`)

## What one year of data can't tell you

One year holds one look at each quarter. The index can't separate "the fourth quarter is always expensive" from "last
year's fourth quarter was expensive". A year with an Olympics, a World Cup or an election carries those events in its
index, and there's no second year to subtract them with. Two things help: hold the index against an outside series if
one is licensed, and refit every month so the second year starts correcting the first.

Audience data has the same problem from another side. Nielsen moved to new universe estimates earlier in 2026 and
[changed several measurement inputs on August 31, 2026](https://www.nielsen.com/news-center/2026/nielsen-incorporates-new-enhancements-to-improve-its-data-measurement-leading-into-the-new-fall-tv-season/).
A CPM built on impressions from both sides of a change like that can move when no price did, so check unit cost first
and read CPM within one measurement period.

## Where it runs low

A network known from only a handful of buys comes out low in total, by about 6% with audience data and 11% without on
the synthetic year. With four prices to go on, a remnant buy among them can't be recognized as one, and it drags the
whole network down. Look at the actual buys behind any tier B or C rate that carries real money.
