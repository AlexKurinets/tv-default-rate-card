"""One connection helper for both a real Snowflake account and the local emulator.

With SNOWFLAKE_ACCOUNT set, this opens a normal Snowflake session. Without it, the same connector calls are answered
by fakesnow, which runs Snowflake SQL on a DuckDB file, so the SQL in sql/ is the same text in both places.
"""
from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path

import pandas as pd
import snowflake.connector
import snowflake.connector.pandas_tools as pandas_tools

from .config import ROOT, SQL

DATABASE = os.environ.get("SNOWFLAKE_DATABASE", "MEDIA")
SCHEMA = os.environ.get("SNOWFLAKE_SCHEMA", "RATE_CARD")


def is_local() -> bool:
    return not os.environ.get("SNOWFLAKE_ACCOUNT")


@contextmanager
def session(local_path: str | Path | None = None):
    """Yields an open connection to the rate card schema and closes it afterwards."""
    if is_local():
        import fakesnow

        path = Path(local_path or os.environ.get("RATECARD_LOCAL_DB", ROOT / "data" / "warehouse"))
        path.mkdir(parents=True, exist_ok=True)
        with fakesnow.patch(db_path=str(path)):
            with snowflake.connector.connect(database=DATABASE, schema=SCHEMA) as con:
                yield con
        return
    env = os.environ
    args = {"account": env["SNOWFLAKE_ACCOUNT"], "user": env["SNOWFLAKE_USER"], "database": DATABASE,
            "schema": SCHEMA, "warehouse": env["SNOWFLAKE_WAREHOUSE"], "role": env.get("SNOWFLAKE_ROLE")}
    if env.get("SNOWFLAKE_PRIVATE_KEY_FILE"):
        args["private_key_file"] = env["SNOWFLAKE_PRIVATE_KEY_FILE"]
    else:
        args["authenticator"] = "externalbrowser"
    with snowflake.connector.connect(**args) as con:
        yield con


def statements(sql: str) -> list[str]:
    """Split a file on semicolons that end a line, after dropping comment lines."""
    body = "\n".join(line for line in sql.splitlines() if not line.lstrip().startswith("--"))
    parts = [p.strip().rstrip(";") for p in body.replace(";\n", ";\0").split("\0")]
    return [p for p in parts if p]


def run_file(con, name: str, **params):
    """Run every statement in one file from sql/ and return the cursor of the last one."""
    cur = con.cursor()
    text = (SQL / name).read_text(encoding="utf-8")
    for key, value in params.items():
        text = text.replace("{" + key + "}", str(value).replace("'", "''"))
    for s in statements(text):
        cur.execute(s)
    return cur


def query(con, sql: str) -> pd.DataFrame:
    cur = con.cursor()
    cur.execute(sql)
    names = [c[0].upper() for c in cur.description]
    return pd.DataFrame(cur.fetchall(), columns=names)


def append(con, frame: pd.DataFrame, table: str) -> None:
    pandas_tools.write_pandas(con, frame.reset_index(drop=True), table, quote_identifiers=False)


def init(con) -> None:
    run_file(con, "010_schema.sql")
    run_file(con, "020_airings.sql")
