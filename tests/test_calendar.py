import pandas as pd
import pytest

from ratecard import calendar

NETS = pd.DataFrame({"NETWORK_ID": ["N"], "PEER_GROUP": ["G"]})


def clean(ts):
    o = pd.DataFrame({"AIRING_ID": [1], "AIRED_AT_ET": [pd.Timestamp(ts)], "NETWORK_ID": ["N"]})
    return calendar.clean(o, NETS).iloc[0]


@pytest.mark.parametrize("ts, month, quarter", [
    ("2025-12-29 10:00", "2026-01", 1),      # Monday of the week whose Sunday is January 4
    ("2026-12-27 10:00", "2026-12", 4),      # last Sunday of December closes the broadcast year
    ("2026-12-28 10:00", "2027-01", 1),      # the next morning already belongs to January
    ("2026-12-28 02:30", "2026-12", 4),      # but its small hours are still Sunday's TV day
    ("2026-03-30 10:00", "2026-04", 2),
])
def test_broadcast_month(ts, month, quarter):
    r = clean(ts)
    assert (r.BROADCAST_MONTH, r.QUARTER) == (month, quarter)


@pytest.mark.parametrize("ts, daypart", [
    ("2026-05-05 06:00", "Early Morning"), ("2026-05-05 09:00", "Daytime"), ("2026-05-05 16:00", "Early Fringe"),
    ("2026-05-05 19:59", "Prime Access"), ("2026-05-05 20:00", "Prime"), ("2026-05-05 23:00", "Late Fringe"),
    ("2026-05-06 01:59", "Late Fringe"), ("2026-05-06 02:00", "Overnight"),
    ("2026-05-09 14:00", "Weekend Day"),     # Saturday afternoon
    ("2026-05-09 19:30", "Prime Access"),    # Saturday prime starts at 8
    ("2026-05-10 19:30", "Prime"),           # Sunday prime starts at 7
    ("2026-05-11 03:00", "Overnight"),
])
def test_daypart(ts, daypart):
    assert clean(ts).DAYPART == daypart
