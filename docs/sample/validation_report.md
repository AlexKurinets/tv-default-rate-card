# Validation report, rate card 2026-12.1

Status: **published**

## The short version

When this method prices a month it has not seen, half of the buys land within 15.1% of what was really paid. A pivot-table average misses by 20.0% on the same buys, and a cleaned median by 18.1%.

Plans add rates up, so totals matter more than any one buy. Added over the whole test, the card comes to +0.7% against the dollars paid. The plain average comes to +25.7% and the cleaned median to +7.9%.

Two buys on the same network, in the same daypart and month, are often struck at different prices. A perfect card would still miss the typical buy by about 14.4%, so that is the floor.

## Error by test

Error is the median distance between the card and the price paid. Dollar-weighted error counts big buys more. Total is the card's dollars added up against the dollars paid: plus means the card is too high.

| Test | Buys | Card error | Dollar-weighted | Total | Cleaned median error | Plain average error |
|---|---|---|---|---|---|---|
| Price the next month | 6,910 | 15.1% | 17.6% | +0.7% | 18.1% | 20.0% |
| Fill a missing month | 13,773 | 15.0% | 17.6% | -0.1% | 18.1% | 19.6% |
| New network, audience and four buys known | 13,415 | 20.6% | 25.8% | -6.1% | 31.3% | 30.2% |
| New network, audience known, no costs | 13,610 | 21.0% | 24.9% | +0.2% | 41.9% | 43.8% |
| New network, four buys known, no audience | 13,415 | 26.0% | 29.4% | -10.9% | 31.3% | 30.2% |
| New network, nothing known | 13,610 | 42.1% | 41.6% | -3.4% | 41.9% | 43.8% |
| Random rows (not used for decisions) | 10,194 | 14.7% | 22.1% | -5.9% | 14.2% | 16.3% |

The random-row test is in the table to show why it isn't used. Units from one buy share a price, so hiding random rows leaves the answer in the training data and flatters whichever card memorizes best.

## How much to trust each tier

| Tier | Where the rate comes from | Network-dayparts | Buys inside the 80% range |
|---|---|---|---|
| A | own history | 400 | 80.0% |
| B | own history blended with the network's level | 67 | 79.4% |
| C | network's other dayparts | 13 | 79.7% |
| D | peer CPM times the network's audience | 16 | 79.5% |
| E | peer median for the daypart | 16 | 78.3% |

The range is learned on half the networks and checked on the other half.

## What was set aside

2.9% of buys sat more than 6 times away from their network-daypart's normal price and were left out of the rates and the scores, and 0.5% were pulled back to the limit. Zero and $1 costs are treated as bonus units. None of these rows are changed in the source table.

## Next-month error by daypart

| Daypart | Buys | Card error | Dollar-weighted | Total | Cleaned median error |
|---|---|---|---|---|---|
| Daytime | 1,094 | 15.7% | 18.1% | +0.2% | 18.2% |
| Early Fringe | 857 | 15.4% | 18.6% | +0.7% | 17.5% |
| Early Morning | 747 | 13.9% | 17.6% | +2.7% | 19.1% |
| Late Fringe | 853 | 14.8% | 18.6% | +2.3% | 17.7% |
| Overnight | 666 | 16.0% | 19.3% | +1.2% | 19.3% |
| Prime | 1,169 | 14.9% | 17.3% | +0.6% | 17.7% |
| Prime Access | 628 | 14.8% | 16.9% | -1.1% | 19.3% |
| Weekend Day | 896 | 15.3% | 17.3% | +1.4% | 17.5% |

## Next-month error by network

Networks with no usable cost can't be scored here. Their expected error is the matching new-network row in the first table.

| Network | Buys | Card error | Dollar-weighted | Total | Cleaned median error |
|---|---|---|---|---|---|
| Alder Broadcast (BR01) | 229 | 14.8% | 17.2% | +2.2% | 18.3% |
| Basin Broadcast (BR02) | 201 | 13.4% | 18.5% | +2.3% | 15.9% |
| Cobalt Broadcast (BR03) | 237 | 14.6% | 17.6% | -1.6% | 16.2% |
| Dunmore Broadcast (BR04) | 219 | 16.1% | 18.5% | +4.4% | 19.0% |
| Alder Entertainment (EN01) | 140 | 13.8% | 17.9% | +0.8% | 14.9% |
| Basin Entertainment (EN02) | 126 | 14.6% | 16.4% | +1.1% | 18.6% |
| Cobalt Entertainment (EN03) | 153 | 16.7% | 18.5% | +0.7% | 20.7% |
| Dunmore Entertainment (EN04) | 144 | 16.8% | 19.4% | +1.4% | 18.7% |
| Ember Entertainment (EN05) | 125 | 16.2% | 18.4% | +3.7% | 17.9% |
| Fallow Entertainment (EN06) | 112 | 14.9% | 15.0% | +1.7% | 18.1% |
| Hollis Entertainment (EN08) | 127 | 15.6% | 18.3% | +2.5% | 20.5% |
| Juniper Entertainment (EN10) | 138 | 16.8% | 16.5% | -1.8% | 17.5% |
| Kestrel Entertainment (EN11) | 10 | 21.0% | 17.5% | +5.7% | 24.3% |
| Larkfield Entertainment (EN12) | 123 | 14.5% | 15.7% | -1.1% | 16.7% |
| Marlow Entertainment (EN13) | 6 | 18.7% | 17.9% | +3.2% | 38.2% |
| Nimbus Entertainment (EN14) | 147 | 15.7% | 19.0% | +0.4% | 19.3% |
| Orchard Entertainment (EN15) | 12 | 18.9% | 24.6% | +18.5% | 21.6% |
| Alder Kids and Family (KaFI01) | 147 | 14.1% | 15.9% | -0.5% | 22.3% |
| Basin Kids and Family (KaFI02) | 138 | 15.4% | 19.1% | -3.5% | 19.4% |
| Cobalt Kids and Family (KaFI03) | 143 | 13.7% | 17.0% | +3.5% | 23.0% |
| Dunmore Kids and Family (KaFI04) | 133 | 13.9% | 18.5% | -1.1% | 15.6% |
| Ember Kids and Family (KaFI05) | 154 | 15.9% | 18.4% | -2.5% | 20.1% |
| Fallow Kids and Family (KaFI06) | 137 | 15.5% | 18.2% | -2.9% | 16.2% |
| Garnet Kids and Family (KaFI07) | 139 | 14.7% | 19.0% | -7.6% | 18.1% |
| Alder Lifestyle (LI01) | 95 | 15.5% | 16.1% | +0.7% | 15.8% |
| Basin Lifestyle (LI02) | 6 | 22.2% | 29.8% | +24.6% | 16.9% |
| Cobalt Lifestyle (LI03) | 7 | 21.4% | 25.5% | -11.8% | 28.8% |
| Dunmore Lifestyle (LI04) | 114 | 12.1% | 15.6% | -0.7% | 16.3% |
| Ember Lifestyle (LI05) | 11 | 23.7% | 20.8% | +13.9% | 45.3% |
| Fallow Lifestyle (LI06) | 122 | 15.4% | 15.2% | -0.0% | 17.1% |
| Garnet Lifestyle (LI07) | 107 | 15.3% | 18.7% | -4.2% | 17.3% |
| Inlet Lifestyle (LI09) | 8 | 16.2% | 18.0% | -1.7% | 54.3% |
| Juniper Lifestyle (LI10) | 113 | 15.5% | 17.4% | +1.1% | 19.3% |
| Alder Movies (MO01) | 8 | 19.4% | 20.3% | +15.4% | 30.1% |
| Basin Movies (MO02) | 97 | 15.2% | 18.9% | +0.1% | 18.2% |
| Cobalt Movies (MO03) | 152 | 16.3% | 19.2% | +3.4% | 18.3% |
| Dunmore Movies (MO04) | 135 | 15.1% | 18.5% | +3.4% | 21.1% |
| Ember Movies (MO05) | 8 | 18.2% | 27.2% | +9.9% | 22.6% |
| Fallow Movies (MO06) | 142 | 14.2% | 16.8% | +1.8% | 16.0% |
| Alder News (NE01) | 164 | 14.9% | 17.7% | -0.5% | 17.8% |
| Basin News (NE02) | 112 | 11.9% | 15.4% | +0.3% | 16.7% |
| Cobalt News (NE03) | 103 | 15.3% | 21.2% | -4.0% | 17.3% |
| Dunmore News (NE04) | 83 | 13.8% | 14.1% | -2.2% | 18.5% |
| Ember News (NE05) | 97 | 14.9% | 17.2% | -2.4% | 19.6% |
| Fallow News (NE06) | 152 | 13.4% | 13.5% | +1.5% | 16.1% |
| Garnet News (NE07) | 146 | 16.9% | 19.1% | +2.8% | 19.1% |
| Alder Spanish Language (SLP01) | 125 | 13.7% | 17.8% | +7.1% | 16.7% |
| Basin Spanish Language (SLP02) | 120 | 16.8% | 17.7% | +4.4% | 21.9% |
| Cobalt Spanish Language (SLP03) | 6 | 23.2% | 19.4% | +7.0% | 28.6% |
| Ember Spanish Language (SLP05) | 118 | 16.6% | 20.3% | +1.7% | 18.7% |
| Fallow Spanish Language (SLP06) | 141 | 16.3% | 16.0% | -1.3% | 16.6% |
| Garnet Spanish Language (SLP07) | 106 | 16.5% | 18.3% | +4.4% | 14.9% |
| Hollis Spanish Language (SLP08) | 153 | 15.9% | 17.8% | +3.1% | 16.4% |
| Alder Sports (SP01) | 142 | 14.2% | 16.6% | -1.3% | 19.4% |
| Basin Sports (SP02) | 140 | 13.0% | 14.7% | +0.5% | 15.7% |
| Cobalt Sports (SP03) | 139 | 15.2% | 17.7% | -2.7% | 22.2% |
| Dunmore Sports (SP04) | 136 | 15.5% | 18.2% | -1.6% | 20.6% |
| Ember Sports (SP05) | 131 | 11.6% | 14.2% | -1.3% | 13.9% |
| Fallow Sports (SP06) | 129 | 15.7% | 18.4% | -5.3% | 20.0% |
| Garnet Sports (SP07) | 102 | 20.1% | 18.7% | +3.7% | 21.0% |
