-- Gives every airing in one broadcast month a cost. Safe to rerun: the MERGE is keyed on the airing, so a second
-- run updates the same rows and never adds new ones.
--
-- An advertiser's own rate wins. Otherwise the airing takes the published card's :30 rate for its network,
-- daypart and quarter, scaled by the length factor. The version and tier are stamped on the row, so any plan
-- total can be traced back to the card it came from.
MERGE INTO AIRING_COSTS t
USING (
    SELECT a.AIRING_ID, a.BROADCAST_MONTH, a.NETWORK_ID, a.DAYPART, a.LENGTH_SEC,
           COALESCE(ar.UNIT_COST_30, rc.UNIT_COST_30) * COALESCE(lf.FACTOR, a.LENGTH_SEC / 30.0) AS ASSIGNED_COST,
           IFF(ar.UNIT_COST_30 IS NULL, rc.LOW_30 * COALESCE(lf.FACTOR, a.LENGTH_SEC / 30.0), NULL)  AS LOW_COST,
           IFF(ar.UNIT_COST_30 IS NULL, rc.HIGH_30 * COALESCE(lf.FACTOR, a.LENGTH_SEC / 30.0), NULL) AS HIGH_COST,
           IFF(ar.UNIT_COST_30 IS NULL, 'default', 'advertiser')                                 AS COST_SOURCE,
           IFF(ar.UNIT_COST_30 IS NULL, rc.TIER, 'advertiser')                                   AS TIER,
           rc.VERSION
    FROM AIRINGS_CLEAN a
    JOIN RATE_CARD rc
      ON rc.NETWORK_ID = a.NETWORK_ID AND rc.DAYPART = a.DAYPART AND rc.QUARTER = a.QUARTER
     AND rc.VERSION = '{version}'
    LEFT JOIN LENGTH_FACTORS lf
      ON lf.VERSION = rc.VERSION AND lf.LENGTH_SEC = a.LENGTH_SEC
    LEFT JOIN ADVERTISER_RATES ar
      ON ar.ADVERTISER_ID = a.ADVERTISER_ID AND ar.NETWORK_ID = a.NETWORK_ID AND ar.DAYPART = a.DAYPART
    WHERE a.BROADCAST_MONTH = '{month}'
) s
ON t.AIRING_ID = s.AIRING_ID
WHEN MATCHED THEN UPDATE SET
    BROADCAST_MONTH = s.BROADCAST_MONTH, NETWORK_ID = s.NETWORK_ID, DAYPART = s.DAYPART,
    LENGTH_SEC = s.LENGTH_SEC, ASSIGNED_COST = s.ASSIGNED_COST, LOW_COST = s.LOW_COST,
    HIGH_COST = s.HIGH_COST, COST_SOURCE = s.COST_SOURCE, TIER = s.TIER, VERSION = s.VERSION
WHEN NOT MATCHED THEN INSERT
    (AIRING_ID, BROADCAST_MONTH, NETWORK_ID, DAYPART, LENGTH_SEC, ASSIGNED_COST, LOW_COST, HIGH_COST,
     COST_SOURCE, TIER, VERSION)
VALUES
    (s.AIRING_ID, s.BROADCAST_MONTH, s.NETWORK_ID, s.DAYPART, s.LENGTH_SEC, s.ASSIGNED_COST, s.LOW_COST,
     s.HIGH_COST, s.COST_SOURCE, s.TIER, s.VERSION);
