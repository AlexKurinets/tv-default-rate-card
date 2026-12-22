-- Puts every airing on the broadcast calendar and into a daypart.
--
-- The TV day starts at 6:00 am Eastern, so a 1:30 am airing on Tuesday belongs to Monday's schedule. The
-- broadcast month runs Monday to Sunday and takes the name of the month its last Sunday falls in, which is how
-- national TV is bought and billed. A calendar-month grouping would put the last days of December in the wrong
-- quarter.
--
-- An airing on a network that isn't in NETWORKS yet stays in the view as Unassigned. An inner join would drop it
-- without a word, and the month's total would come out low.
CREATE OR REPLACE VIEW AIRINGS_CLEAN AS
WITH tv_day AS (
    SELECT o.*,
           CAST(DATEADD(hour, -6, o.AIRED_AT_ET) AS DATE)                                   AS BROADCAST_DATE,
           EXTRACT(hour FROM o.AIRED_AT_ET) * 60 + EXTRACT(minute FROM o.AIRED_AT_ET)       AS MINUTE_OF_DAY
    FROM AD_OCCURRENCES o
),
week_end AS (
    SELECT t.*,
           DAYOFWEEKISO(t.BROADCAST_DATE)                                                   AS DOW,
           DATEADD(day, 7 - DAYOFWEEKISO(t.BROADCAST_DATE), t.BROADCAST_DATE)               AS WEEK_SUNDAY
    FROM tv_day t
)
SELECT w.AIRING_ID, w.NETWORK_ID, COALESCE(n.PEER_GROUP, 'Unassigned') AS PEER_GROUP, w.ADVERTISER_ID, w.PROGRAM_TYPE, w.LENGTH_SEC,
       w.COST_USD, w.IMPRESSIONS_000, w.BROADCAST_DATE,
       TO_VARCHAR(YEAR(w.WEEK_SUNDAY)) || '-' || LPAD(TO_VARCHAR(MONTH(w.WEEK_SUNDAY)), 2, '0') AS BROADCAST_MONTH,
       QUARTER(w.WEEK_SUNDAY)                                                               AS QUARTER,
       CASE
           WHEN MINUTE_OF_DAY < 120                                   THEN 'Late Fringe'
           WHEN MINUTE_OF_DAY < 360                                   THEN 'Overnight'
           WHEN DOW = 7 AND MINUTE_OF_DAY BETWEEN 1140 AND 1379       THEN 'Prime'
           WHEN DOW >= 6 AND MINUTE_OF_DAY < 1140                     THEN 'Weekend Day'
           WHEN MINUTE_OF_DAY < 540                                   THEN 'Early Morning'
           WHEN MINUTE_OF_DAY < 960                                   THEN 'Daytime'
           WHEN MINUTE_OF_DAY < 1140                                  THEN 'Early Fringe'
           WHEN MINUTE_OF_DAY < 1200                                  THEN 'Prime Access'
           WHEN MINUTE_OF_DAY < 1380                                  THEN 'Prime'
           ELSE 'Late Fringe'
       END                                                                                  AS DAYPART
FROM week_end w
LEFT JOIN NETWORKS n ON n.NETWORK_ID = w.NETWORK_ID;
