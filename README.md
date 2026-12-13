# Meridian | Multi-Agent Financial Operations

A cash operations team needs to explain why the bank and ledger disagree, prioritize the investigation and preserve a second reviewer's decision. Meridian turns two CSVs into a reviewable report. Every exception retains its source rows and the rule that assigned its priority.

**[Instrukcja po polsku](START_PL.md)** · [Sample bank](samples/bank.csv) · [Sample ledger](samples/ledger.csv) · [Investigation playbooks](ops/playbooks.json)

## Run

On Windows extract the archive and double-click **start_windows.bat**. It installs dependencies into a virtual environment and starts SQLite mode. Open http://127.0.0.1:8005 after Uvicorn starts. The first run seeds a synthetic report. No API credentials are required.

For Linux or macOS with Python 3.11–3.14, run these commands from the repository root.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -v
python -m uvicorn ops.main:app --host 127.0.0.1 --port 8005
```

For PostgreSQL and Redis, stop the local server and run `docker compose up --build`. Use the same URL. Stop with `docker compose down`. The named database volume persists between starts. The two modes have independent data. Compose credentials are deliberately local demo values.

## Three-minute customer demo

1. Start on the sample report. Twelve case keys yield seven matches and five exceptions. Two are P1, two P2 and one P3.
2. Open **TR-115**. Two equal bank entries and one ledger entry give a EUR 500 gap. Repeated keys require evidence of allocation. A repeated key alone cannot prove a duplicate.
3. Compare **TR-116**, an outstanding EUR 2,250 ledger item. Together they explain the EUR −1,750 control difference. USD −43.50 is tracked separately. TR-113 has a date break even with a zero amount gap.
4. As Maya, return the report with a question. Switch to Anna, add a revision note and resubmit. Switch to Leon and approve. Export JSON to inspect all four events. Approval records a report decision only. No journal entry, email or payment is created.
5. In a separate tab attempt a decision on an older version. The API rejects it with HTTP 409. Refresh before deciding again.

## Who does what

| LangGraph node | Responsibility | Decision boundary |
| --- | --- | --- |
| Supervisor | Dispatch workers based on completed state | Skips investigation for a clean run |
| Reconciliation | Match account, reference and currency and compare dates and exact cents | Never allocates ambiguous rows |
| Risk | Assign P1 for repeated keys or an absolute gap of at least 2,000 currency units, P3 for date-only differences and P2 for remaining breaks | Illustrative thresholds only |
| Investigation | Fetch two candidate checks per category via MCP | Optional model can select only index 0 or 1 |
| Reporting | Produce counts and a review summary | Optional model adds a separate unverified narrative |

The five nodes form a supervised workflow. Local mode uses deterministic rules. Only Investigation and Reporting can call an LLM. Human review happens in a persisted SQL state machine after the graph finishes. Pending reports may be approved or returned by a different simulated identity. Only the maker can add a revision note and resubmit. A corrected input requires a new run. Every transition compares the expected version and commits its audit event in the same transaction. Approved reports are final.

## Integration choices

- **MCP** uses a local stdio subprocess with two read-only tools. Run `python -m ops.tools` as an MCP server from this directory. The workflow sends only category labels to investigation_checks. Responses are checked against the versioned local playbook. A transport failure is visible in the trace and triggers a local lookup.
- **Redis** caches verified playbook responses for ten minutes. The key hashes both the category list and playbook content. A cache miss invokes MCP. SQL remains authoritative for reports and reviews.
- **Optional OpenAI integration** requires OPENAI_API_KEY and OPENAI_MODEL in the server environment and explicit consent on each run. Use a Responses API model supporting JSON object output. Up to two billable calls receive only aggregate counts, fixed instructions and standard checks. No source rows, reviewer notes or identifiers are sent. Malformed choices, timeouts and missing configuration preserve deterministic findings. Review narrative drafts manually.
- **Storage** uses SQLite by default or PostgreSQL via DATABASE_URL. Set REDIS_URL only with requirements-stack.txt installed. The UI lists the newest 50 runs. Source rows, actor names and notes are stored unencrypted. Use only fictional data locally. Persona switching demonstrates segregation of duties but provides no identity assurance.

## Input and API

Supply two UTF-8 CSVs with identical reporting windows and sign conventions. Each file accepts 1–1,000 data rows and at most 1 MB. Header order is fixed. Supported currencies are EUR, USD, GBP, CHF and PLN. Amounts have at most two decimal places. Positive values are inflows.

```csv
account,reference,currency,date,amount
OPS01,WIRE-311,USD,2026-12-10,-4025.00
```

| Endpoint | Use |
| --- | --- |
| GET /api/runs | Recent reports and capabilities |
| GET /api/runs/demo | Seeded report with case evidence, trace and history |
| POST /api/runs | JSON actor, optional bank and ledger CSV strings, optional cloud boolean |
| POST /api/runs/{id}/review | JSON actor, integer version, action (Approve, Return, Resubmit) and required note |

## Verification and limitations

Run `python -m unittest discover -v`. The Redis integration test skips without TEST_REDIS_URL. For the full suite install requirements-stack.txt and set TEST_DATABASE_URL and TEST_REDIS_URL to disposable services. Tests create and remove an isolated PostgreSQL schema. A concurrency test submits competing reviews. Provider calls are mocked. CI includes Windows, Ubuntu, PostgreSQL, Redis and a Compose smoke test.

This AI-assisted portfolio prototype builds on the matching logic and fixtures in [Cash Reconciliation Agent](https://github.com/piotr9912/cash-reconciliation-agent). It adds supervisor routing, tool lookup, two bounded model roles and persisted human review. Before a pilot, validate thresholds per currency, integrate authenticated identities and measure false matches, reviewer overrides and time to decision on labelled cases.
