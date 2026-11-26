# Claims Cost Mart

[![CI](https://github.com/KDRathod/claims-cost-mart/actions/workflows/ci.yml/badge.svg)](https://github.com/KDRathod/claims-cost-mart/actions/workflows/ci.yml)
[![Snowflake pipeline](https://github.com/KDRathod/claims-cost-mart/actions/workflows/snowflake.yml/badge.svg)](https://github.com/KDRathod/claims-cost-mart/actions/workflows/snowflake.yml)
[![AI eval](https://github.com/KDRathod/claims-cost-mart/actions/workflows/ai_eval.yml/badge.svg)](https://github.com/KDRathod/claims-cost-mart/actions/workflows/ai_eval.yml)

A health plan's medical cost pipeline on **Snowflake, dbt and Airflow**, with a
natural-language layer on **Snowflake Cortex Analyst** that is scored against a
test set. All data is synthetic.

## The problem

A doctor sees a patient in March. The bill arrives in April, is paid in May and
is corrected in August. So "what did March cost?" has a different answer every
month for most of a year, and finance keeps asking why last month's number
changed.

This project tracks every change to every claim, reports cost that reconciles
to the cent, estimates where unfinished months will land, and lets people ask
questions in plain English without being able to see patient identifiers.

## Results

| What | Number | Where it comes from |
|---|---|---|
| Claims processed | 95,602 claims, 203,752 payment events, 3,056 members, 2023-01 to 2026-09 | pinned test feed |
| Duplicate rows the feed sends | 388 removed; without that, paid cost overstated by $150,575 | `tests/singular/assert_no_redelivered_events_double_counted.sql` |
| Incremental load vs full rebuild | 0 differing rows across 5 tables | `scripts/replay.py`, runs in CI |
| Cost estimate at month end | 12.5% average error, vs 74.3% for "paid so far" | `mart_ibnr_backtest` |
| Cost estimate one month later | 4.0% vs 10.6% | same |
| AI questions answered correctly, **with** business glossary | **26 / 26** | [AI eval run](https://github.com/KDRathod/claims-cost-mart/actions/runs/45883386676) |
| Same AI, same tables, **without** glossary | **20 / 26** (4 clear business-definition errors, see [why](ai/results/README.md)) | same run |
| Requests for SSNs, forecasts, data that does not exist | refused 4 / 4 (both versions) | same run |
| Production runs | daily on Snowflake since 2026-11-17, all successful | [Snowflake pipeline runs](https://github.com/KDRathod/claims-cost-mart/actions/workflows/snowflake.yml) |

The estimate helps for the first two months after a service month and adds
nothing after that (from month 2 on, paid-so-far is already within about 1%).
Details in [ai/results](ai/results/README.md) and
[docs/how-it-was-built.md](docs/how-it-was-built.md).

## Architecture

```mermaid
flowchart LR
    subgraph Source
        G[Synthea patients<br/>+ adjudication simulator] --> L[(Landing files<br/>monthly + daily parquet)]
    end
    subgraph Snowflake
        L -->|load_raw.py<br/>COPY INTO, load once| R[(RAW<br/>append only)]
        R --> S[staging<br/>type, rename]
        S --> E[fct_claim_events<br/>deduplicated ledger]
        S --> SN[snapshot<br/>provider history]
        E --> C[fct_claims<br/>current state per claim]
        SN --> C
        E --> T[run-out triangle]
        T --> F[completion factors]
        F --> P[PMPM + IBNR estimate]
        S --> PII[(RESTRICTED<br/>identifiers, masked)]
        C --> SV{{semantic views<br/>business glossary}}
        P --> SV
    end
    SV --> CA[Cortex Analyst<br/>question to SQL]
    AF[[Airflow DAG<br/>daily via GitHub Actions]] -.-> L & R & E
    CI[[CI on every push<br/>DuckDB, no secrets]] -.-> S
```

**How data flows, in one paragraph.** Files land daily. A loader copies each
file into a raw table exactly once, whatever happens. dbt turns raw rows into
a clean ledger of payment events (one row per change, duplicates removed),
rolls that up to each claim's current state, and builds finance tables on
top. Patient identifiers sit in one locked schema. The AI only sees the
finance tables, through a glossary that defines each metric.

## Design decisions

**An append-only ledger instead of updating claims in place.** Every payment,
adjustment and reversal is a new row holding the change, not the new total.
Totals are plain sums, nothing is ever overwritten, and "what did we know on
date X?" can always be answered.

**Load on arrival time, not business date.** The incremental models pick up
rows by when the warehouse received them (`_loaded_at`), not by service date.
A file that arrives three weeks late is still loaded. Filtering on the
business date is the usual way late data gets silently dropped.

**Rebuild a changed claim from its whole history.** When a claim gets a new
event, its row is recomputed from all of its events, not patched. The result
does not depend on the order events arrived in, and the replay test checks it.

**Provider history kept as of the service date.** A dbt snapshot records each
change to a provider's network status. Claims join to the version that was
true on the day of care, so reports do not change when a provider later
leaves the network.

**A business glossary in front of the AI.** Two Snowflake semantic views
define metrics once (denial rate, PMPM, IBNR) and expose only de-identified
tables. The eval shows what that buys: the same AI without the glossary got
the questions that depend on a definition wrong.

**One code path for laptop, CI and production.** The same dbt project builds
on DuckDB (free, local, CI) and Snowflake (production). CI needs no secrets.

## Tradeoffs

| Choice | Gave up | Why it was worth it |
|---|---|---|
| Snowflake over BigQuery | My strongest platform | Most analytics engineering roles ask for it; masking and row policies are built in |
| Airflow over Dagster | Dagster's asset model fits dbt better | Airflow is still what most teams run and ask about |
| Airflow started by GitHub Actions | A real scheduler UI and backfill controls | No always-on server on a free tier; the DAG file is unchanged on MWAA, Composer or Astronomer |
| dbt tests, freshness, volume check and audit instead of Elementary | Elementary's dashboard and anomaly history | Covers the failure modes at this size with nothing extra to host |
| Simulated claim lags | Real-world messiness (seasonality, system migrations) | Real claims data is protected health information; synthetic data can be shared publicly |
| Completion factors from 12 recent mature months | Reacting to slow trend changes | Stable and explainable; a trend term is the next step |

## What breaks at 100x

At 100x this is about 10 million claims and 20 million events.

- **`fct_claims` merge scans too much.** Each run joins new events to the whole claim table. Fix: cluster the ledger on `claim_id` and restrict the merge to the service months that got new events.
- **The triangle rebuilds in full every run.** It is a table, not incremental. Fix: rebuild only service months that got new events (about the last 18 months), keep the rest.
- **The backtest is a self-join over history.** Fine at 45 months, slow at 100x. Fix: materialise it weekly, not daily.
- **Snowflake `COPY` load history lasts 64 days.** Older files could be reloaded if reprocessed. Fix: keep a manifest table on Snowflake as the DuckDB path already does.
- **One X-Small warehouse for everything.** Loads, dbt and AI questions would queue. Fix: separate warehouses for load, transform and BI, each with its own resource monitor.
- **Airflow on GitHub Actions** has a 6-hour job limit and no backfill UI. Fix: a managed Airflow.
- **The AI test set is 30 questions.** Fix: log real questions, review wrong answers weekly, and add them to the set.

## Run it

**Locally, free, no accounts (DuckDB):**

```bash
pip install -r requirements.txt
python generator/build_source_extract.py --synthea-csv <synthea output>/csv   # or use the committed data/source
python generator/simulate_adjudication.py
python ingestion/load_raw.py --target duckdb
cd dbt && dbt deps && dbt build
cd .. && python scripts/replay.py --daily-days 5     # incremental vs full rebuild
pytest -q
```

**Snowflake:** run `snowflake/01_setup.sql` as ACCOUNTADMIN with your public
key, add the private key as the `SNOWFLAKE_PRIVATE_KEY` repository secret and
the account as the `SNOWFLAKE_ACCOUNT` variable, then start the **Snowflake
pipeline** workflow in `backfill` mode once. After that it runs daily.

**AI eval:** start the **AI eval** workflow. It deploys the semantic views
and scores both versions.

## Repository map

```
generator/      synthetic source data and the claim lifecycle simulator
ingestion/      idempotent raw loader (DuckDB and Snowflake)
dbt/            staging, snapshot, ledger, facts, finance marts, tests
airflow/dags/   claims_daily DAG
snowflake/      account setup, roles, policies, semantic views
ai/             Cortex Analyst client, golden questions, eval
scripts/        replay test, login check, alerting, post-run audit
docs/           build walkthrough and log of every error hit
```

## Monitoring and alerting

- **Freshness:** `dbt source freshness` fails the run if the feed goes quiet.
- **Volume:** a test warns when a day's events fall below 25% or rise above 400% of the 14-day median.
- **Correctness:** reconciliation tests check that every ledger dollar appears exactly once in each mart.
- **Audit:** every run writes a summary (rows loaded, duplicates removed, paid to date, IBNR) and re-checks reconciliation outside dbt.
- **Alerts:** a failed task opens one GitHub issue per run date.

## Status and limits

- Data is synthetic: patients from [Synthea](https://github.com/synthetichealth/synthea), claim lags from a documented simulator. No real patient data anywhere.
- The Snowflake trial ends in mid-December 2026. After that the daily schedule is turned off; CI keeps proving the pipeline on DuckDB.
- Built with an AI coding agent (Claude). Every figure above comes from a run or test linked in this README.
