-- Tables the rate card reads and writes. Snowflake dialect.
CREATE TABLE IF NOT EXISTS NETWORKS (
    NETWORK_ID      VARCHAR     NOT NULL,
    NETWORK_NAME    VARCHAR     NOT NULL,
    PEER_GROUP      VARCHAR     NOT NULL
);

-- One row per airing, as delivered. Nothing in this repo updates or deletes a row here.
CREATE TABLE IF NOT EXISTS AD_OCCURRENCES (
    AIRING_ID       NUMBER      NOT NULL,
    AIRED_AT_ET     TIMESTAMP_NTZ NOT NULL,
    NETWORK_ID      VARCHAR     NOT NULL,
    ADVERTISER_ID   VARCHAR     NOT NULL,
    PROGRAM_TYPE    VARCHAR,
    LENGTH_SEC      NUMBER      NOT NULL,
    COST_USD        FLOAT,
    IMPRESSIONS_000 FLOAT
);

-- Rates an advertiser has given us. These always win over the default card.
CREATE TABLE IF NOT EXISTS ADVERTISER_RATES (
    ADVERTISER_ID   VARCHAR     NOT NULL,
    NETWORK_ID      VARCHAR     NOT NULL,
    DAYPART         VARCHAR     NOT NULL,
    UNIT_COST_30    FLOAT       NOT NULL
);

CREATE TABLE IF NOT EXISTS RATE_CARD (
    VERSION         VARCHAR     NOT NULL,
    NETWORK_ID      VARCHAR     NOT NULL,
    DAYPART         VARCHAR     NOT NULL,
    QUARTER         NUMBER      NOT NULL,
    UNIT_COST_30    FLOAT       NOT NULL,
    LOW_30          FLOAT       NOT NULL,
    HIGH_30         FLOAT       NOT NULL,
    TIER            VARCHAR     NOT NULL,
    BASIS           VARCHAR     NOT NULL,
    BUYS            NUMBER      NOT NULL,
    AIRINGS         NUMBER      NOT NULL,
    QUARTER_OBSERVED BOOLEAN    NOT NULL,
    CPM             FLOAT,
    CPP             FLOAT
);

CREATE TABLE IF NOT EXISTS LENGTH_FACTORS (
    VERSION         VARCHAR     NOT NULL,
    LENGTH_SEC      NUMBER      NOT NULL,
    FACTOR          FLOAT       NOT NULL,
    PAIRS           NUMBER      NOT NULL
);

CREATE TABLE IF NOT EXISTS SEASONAL_INDEX (
    VERSION         VARCHAR     NOT NULL,
    PEER_GROUP      VARCHAR     NOT NULL,
    QUARTER         NUMBER      NOT NULL,
    INDEX_VALUE     FLOAT       NOT NULL,
    CELLS           NUMBER      NOT NULL
);

CREATE TABLE IF NOT EXISTS RATE_CARD_VERSIONS (
    VERSION         VARCHAR     NOT NULL,
    DATA_THROUGH    VARCHAR     NOT NULL,
    BUILT_AT        TIMESTAMP_NTZ NOT NULL,
    STATUS          VARCHAR     NOT NULL,   -- published or held
    REASONS         VARCHAR,
    CONFIG_HASH     VARCHAR     NOT NULL
);

CREATE TABLE IF NOT EXISTS AIRING_COSTS (
    AIRING_ID       NUMBER      NOT NULL,
    BROADCAST_MONTH VARCHAR     NOT NULL,
    NETWORK_ID      VARCHAR     NOT NULL,
    DAYPART         VARCHAR     NOT NULL,
    LENGTH_SEC      NUMBER      NOT NULL,
    ASSIGNED_COST   FLOAT       NOT NULL,
    LOW_COST        FLOAT,
    HIGH_COST       FLOAT,
    COST_SOURCE     VARCHAR     NOT NULL,   -- advertiser or default
    TIER            VARCHAR     NOT NULL,
    VERSION         VARCHAR     NOT NULL
);
