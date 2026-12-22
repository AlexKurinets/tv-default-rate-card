-- First look at the data, one row per network. Run it before trusting anything downstream.
SELECT NETWORK_ID,
       PEER_GROUP,
       COUNT(*)                                                    AS AIRINGS,
       COUNT(DISTINCT BROADCAST_MONTH)                             AS MONTHS_PRESENT,
       COUNT(DISTINCT DAYPART)                                     AS DAYPARTS_PRESENT,
       SUM(IFF(COST_USD IS NULL, 1, 0))                            AS COST_MISSING,
       SUM(IFF(COST_USD <= 1, 1, 0))                               AS COST_ZERO,
       SUM(IFF(IMPRESSIONS_000 IS NULL, 1, 0))                     AS IMPRESSIONS_MISSING
FROM AIRINGS_CLEAN
GROUP BY NETWORK_ID, PEER_GROUP
ORDER BY NETWORK_ID;
