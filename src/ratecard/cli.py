"""ratecard seed | profile | build --through 2026-12 | assign --month 2027-01 | show NETWORK_ID"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from . import config, db, pipeline, report, seed


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="ratecard", description="Default national TV rate card")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("seed", help="load the synthetic year (local emulator only)")
    s.add_argument("--scale", choices=list(seed.SCALES), default="full")
    s.add_argument("--if-empty", action="store_true")
    sub.add_parser("profile", help="coverage by network, before any modelling")
    b = sub.add_parser("build", help="fit, test and publish a version")
    b.add_argument("--through", required=True, help="last broadcast month to use, YYYY-MM")
    b.add_argument("--out", type=Path, default=config.ROOT / "reports")
    a = sub.add_parser("assign", help="price one broadcast month's airings")
    a.add_argument("--month", required=True, help="YYYY-MM")
    a.add_argument("--version", help="a specific version instead of the live one")
    w = sub.add_parser("show", help="print one network's live rates")
    w.add_argument("network")
    args = p.parse_args(argv)
    pd.set_option("display.width", 160, "display.max_columns", 30, "display.max_rows", 200)

    with db.session() as con:
        if args.cmd == "seed":
            if not db.is_local():
                raise SystemExit("seed writes invented data, so it only runs against the local emulator.")
            db.init(con)
            if len(db.query(con, "SELECT NETWORK_ID FROM NETWORKS LIMIT 1")):
                if args.if_empty:
                    print("already seeded")
                    return
                raise SystemExit("Already seeded. Delete the local warehouse folder to start again.")
            world = seed.generate(args.scale)
            db.append(con, world.networks, "NETWORKS")
            db.append(con, world.occurrences, "AD_OCCURRENCES")
            db.append(con, world.advertiser_rates, "ADVERTISER_RATES")
            print(f"{len(world.networks)} networks, {len(world.occurrences):,} airings")
        elif args.cmd == "profile":
            cur = db.run_file(con, "030_profile.sql")
            print(pd.DataFrame(cur.fetchall(), columns=[c[0] for c in cur.description]).to_string(index=False))
        elif args.cmd == "build":
            r = pipeline.build(con, args.through)
            path = report.write(r, config.load(), args.out)
            print(f"{r['version']}: {r['status']}" + "".join(f"\n  {x}" for x in r["reasons"]))
            if r["review"] is not None:
                print(f"{len(r['review'])} rates moved more than the review threshold")
            print(f"report: {path}")
        elif args.cmd == "assign":
            t = pipeline.assign(con, args.month, args.version)
            print(t.assign(TOTAL_COST=t.TOTAL_COST.map("{:,.0f}".format)).to_string(index=False))
            left = pipeline.unpriced(con, args.month)
            if len(left):
                print("NOT PRICED. Add these networks to NETWORKS with a peer group, then build again:")
                print(left.to_string(index=False))
            print(f"{int(t.AIRINGS.sum()):,} airings priced, {int(left.AIRINGS.sum()):,} not priced")
        elif args.cmd == "show":
            v = pipeline.live_version(con)
            r = db.query(con, f"""SELECT DAYPART, QUARTER, ROUND(UNIT_COST_30) AS RATE_30, ROUND(LOW_30) AS LOW,
                                  ROUND(HIGH_30) AS HIGH, TIER, BUYS, ROUND(CPM, 2) AS CPM, ROUND(CPP) AS CPP
                                  FROM RATE_CARD WHERE VERSION = '{v}' AND NETWORK_ID = '{args.network.upper()}'
                                  ORDER BY DAYPART, QUARTER""")
            print(f"version {v}")
            print(r.to_string(index=False))


if __name__ == "__main__":
    main()
