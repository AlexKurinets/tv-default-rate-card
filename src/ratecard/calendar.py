"""The broadcast calendar in Python. sql/020_airings.sql holds the same rules, and a test compares the two."""
from __future__ import annotations

import pandas as pd


def daypart(minute: int, dow: int) -> str:
    """minute: minutes after midnight Eastern. dow: 1 Monday to 7 Sunday, of the broadcast day."""
    if minute < 120:
        return "Late Fringe"
    if minute < 360:
        return "Overnight"
    if dow == 7 and 1140 <= minute < 1380:
        return "Prime"
    if dow >= 6 and minute < 1140:
        return "Weekend Day"
    for end, name in [(540, "Early Morning"), (960, "Daytime"), (1140, "Early Fringe"), (1200, "Prime Access"),
                      (1380, "Prime")]:
        if minute < end:
            return name
    return "Late Fringe"


def clean(occurrences: pd.DataFrame, networks: pd.DataFrame) -> pd.DataFrame:
    """What the AIRINGS_CLEAN view returns, for use without a warehouse."""
    o = occurrences.merge(networks[["NETWORK_ID", "PEER_GROUP"]], on="NETWORK_ID", how="left")
    o["PEER_GROUP"] = o.PEER_GROUP.fillna("Unassigned")
    day = (o.AIRED_AT_ET - pd.Timedelta(hours=6)).dt.normalize()
    dow = day.dt.dayofweek + 1
    sunday = day + pd.to_timedelta(7 - dow, unit="D")
    minute = o.AIRED_AT_ET.dt.hour * 60 + o.AIRED_AT_ET.dt.minute
    o["BROADCAST_DATE"] = day
    o["BROADCAST_MONTH"] = sunday.dt.strftime("%Y-%m")
    o["QUARTER"] = sunday.dt.quarter.astype(int)
    o["DAYPART"] = [daypart(m, d) for m, d in zip(minute, dow)]
    return o.drop(columns="AIRED_AT_ET")
