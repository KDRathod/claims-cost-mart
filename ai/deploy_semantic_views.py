"""Deploy the semantic views used by the AI eval.

1. The governed views from snowflake/02_semantic_views.sql: business
   definitions, descriptions, metrics and instructions written by hand.

2. A "bare" view generated from the table structure alone: the same tables,
   keys and joins, every column exposed under its own name, but NO
   descriptions, NO predefined metrics and NO instructions. This is the
   control group. Same AI, same data, same questions: the only thing that
   differs is the business glossary.
"""
from pathlib import Path

from cortex_client import connect

TABLES = {  # table -> (alias, primary key)
    "FCT_CLAIMS": ("claims", "claim_id"),
    "DIM_PAYER": ("payers", "payer_id"),
    "DIM_MEMBER": ("members", "member_id"),
    "MART_PMPM_MONTHLY": ("pmpm", "pmpm_month_id"),
}
RELATIONSHIPS = [
    "claims_to_payers as claims (payer_id) references payers",
    "claims_to_members as claims (member_id) references members",
]
NUMERIC = ("NUMBER", "DECIMAL", "FLOAT", "DOUBLE", "INTEGER", "BIGINT")


def bare_view_sql(con) -> str:
    cur = con.cursor()
    cur.execute(
        "select table_name, column_name, data_type from CLAIMS.information_schema.columns "
        "where table_schema = 'MARTS' and table_name in ("
        + ", ".join(f"'{t}'" for t in TABLES) + ") order by table_name, ordinal_position")
    facts, dims = [], []
    for table, column, dtype in cur.fetchall():
        alias, col = TABLES[table][0], column.lower()
        is_key = col == TABLES[table][1] or col.endswith("_id")
        target = facts if dtype.upper() in NUMERIC and not is_key else dims
        target.append(f"{alias}.{col} as {col}")
    tables = ",\n    ".join(f"{a} as CLAIMS.MARTS.{t} primary key ({pk})" for t, (a, pk) in TABLES.items())
    return (
        "create or replace semantic view CLAIMS.MARTS.CLAIMS_BARE\n"
        f"  tables (\n    {tables}\n  )\n"
        f"  relationships (\n    " + ",\n    ".join(RELATIONSHIPS) + "\n  )\n"
        f"  facts (\n    " + ",\n    ".join(facts) + "\n  )\n"
        f"  dimensions (\n    " + ",\n    ".join(dims) + "\n  )"
    )


con = connect()
governed = Path(__file__).resolve().parents[1].joinpath("snowflake/02_semantic_views.sql").read_text()
for cur in con.execute_string(governed):
    row = cur.fetchone()
    print(row[0] if row else "ok")
sql = bare_view_sql(con)
print(sql)
con.cursor().execute(sql)
print("CLAIMS_BARE created")
con.close()
