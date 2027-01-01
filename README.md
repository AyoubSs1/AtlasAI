# AtlasAI

AtlasAI is a French-language assistant for e-commerce teams. A LangGraph supervisor routes each question to the Customer, Sales, Finance or Document agent and combines their answers in one conversation.

![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB)
![FastAPI](https://img.shields.io/badge/API-FastAPI-009688)
![LangGraph](https://img.shields.io/badge/Orchestration-LangGraph-174C4F)
![PostgreSQL 16](https://img.shields.io/badge/PostgreSQL-16-4169E1)

[Architecture](#system-architecture) · [Agents](#agents-and-responsibilities) · [Run locally](#installation-and-setup) · [Examples](#usage-examples) · [Tests](#testing)

## Project Overview

AtlasAI applies **agentic AI** to two kinds of operational questions. Business agents use **LLM tool calling** to query structured PostgreSQL data. The Document agent uses **retrieval-augmented generation (RAG)** to select verifiable quotations from indexed policies. A FastAPI service exposes both workflows through a browser interface and a REST API.

## Business Problem

An operations analyst wants to know how many orders customers placed in March and how much they paid. One order can have several payments, so counting rows in a joined report can overstate demand.

AtlasAI splits that question into two independent tasks. The Sales agent counts orders. The Finance agent sums payment records for the same purchase dates. The supervisor presents both results together and identifies the agents involved.

Customer support staff can use the same interface to look up a customer by ID or check the wording of a returns policy. The document workflow links quotations to a page or line range so the reader can verify the answer.

## Key Features

| Capability | What the user can do |
| --- | --- |
| Customer lookup | Retrieve a unique ID, city, state and postal prefix using an exact `customer_id`. Refer back to an ID from an earlier question. |
| Order analysis | Count orders, group them by status or compare two purchase periods. |
| Payment analysis | Review totals, payment methods, the average per order and changes across two periods. |
| Document search | Ask about indexed PDF, Markdown or text files and inspect the supporting quotations. |
| Combined questions | Request independent metrics in one turn and see which agents replied, including partial results if one fails. |

## System Architecture

```mermaid
flowchart TD
    U["Analyst or support agent"] --> UI["French web interface"]
    UI -->|POST /api/v1/chat| API["FastAPI · Bearer auth and validation"]
    API --> S["LangGraph supervisor"]
    S -->|Independent tasks| B["Customer · Sales · Finance"]
    S --> D["Document agent"]
    S -.->|Route plan| G["Groq · GPT-OSS 120B"]
    B -.->|Tool selection| G
    D -.->|Excerpt selection| G
    B --> T["Validated tools and business services"]
    D --> R["Document search and indexing services"]
    C["Document CLI"] -->|Ingest| R
    R -->|Embeddings| O["Ollama · EmbeddingGemma"]
    T --> Q["SQLAlchemy repositories"]
    R --> Q
    Q --> P[("PostgreSQL · business and document tables")]
```

- **Web and API** — [FastAPI](backend/app/main.py) serves the [browser client](backend/app/web/), validates chat requests and returns typed responses. A request ID connects each response to its JSON access log.
- **Orchestration** — A [supervisor graph](backend/app/agents/supervisor_agent.py) asks Groq for a structured plan. Each specialist has a separate graph and a small set of permitted actions.
- **Business data** — [Tools](backend/app/tools/) call [services](backend/app/services/) and [repositories](backend/app/repositories/). PostgreSQL does the aggregation. Python validates periods, computes differences and formats the French answers. The model never writes SQL.
- **Document retrieval** — The [CLI](backend/app/document_cli.py) extracts text, splits it into passages of up to 1,000 characters with a 150-character overlap and requests embeddings from Ollama. PostgreSQL stores normalized vectors as arrays. Reindexing the same resolved path replaces its passages in one transaction.

At query time, [exact cosine search](backend/app/repositories/document_repository.py) ranks passages with the active embedding profile and matching dimensions. Up to five passages scoring at least 0.30 go to Groq for excerpt selection. The [Document agent](backend/app/agents/document_agent.py) checks the passage IDs and quote boundaries against whitespace-normalized text. It returns up to three distinct source/quote pairs or reports insufficient evidence.

## Multi-Agent Architecture

AtlasAI uses a **supervisor architecture** for multi-agent orchestration. The supervisor owns the plan and the final response. Specialists have separate LangGraph states and access only to the tools for their domain. For example, Sales can count orders but has no payment tool. A question about both metrics requires two branches.

## Agents and Responsibilities

| Agent | Responsibility | Tools | Inputs | Outputs |
| --- | --- | --- | --- | --- |
| [Supervisor](backend/app/agents/supervisor_agent.py) | Plan, dispatch and assemble | Structured `RoutePlan`, LangGraph `Send` | Current question and user history | Answer, routes, status, sources |
| [Customer](backend/app/agents/customer_agent.py) | Validate user-supplied IDs | `get_customer` | Question and prior user messages | Customer fields, missing record or guidance |
| [Sales](backend/app/agents/sales_agent.py) | Measure order volume | `count_orders`, `count_orders_by_status`, `compare_order_counts` | One or two periods | Counts, status groups or change |
| [Finance](backend/app/agents/finance_agent.py) | Analyze recorded payments | `get_payment_summary`, `compare_payment_totals` | One or two periods | Amounts, method breakdown or change |
| [Document](backend/app/agents/document_agent.py) | Find evidence and validate quotes | `search_documents`, structured `ExcerptSelection` | Document question | Quotations with locations or no evidence |

### LangGraph Orchestration

**Routing and state.** The supervisor can assign one task per specialist. For multiple tasks it locates non-overlapping excerpts in the current question and can propagate one explicit period to Sales and Finance. Ambiguous or dependent tasks prompt clarification. Unsupported requests can end at the router.

**Context.** The client keeps conversations and the AtlasAI key in tab memory. Reloading clears them. It sends up to six earlier user questions from successful turns. The router sees that history and forwards it only to Customer. The other specialists receive the current task. There is no persistent conversation store.

**Execution and termination.** Independent branches can run in parallel. Customer checks IDs against user text. Sales and Finance accept exactly one allowed tool call with arguments matching the dates parsed in Python. Each graph ends after presenting the result or returning guidance. Specialists do not call each other.

**Failure handling.** The supervisor accumulates replies, sorts them by request position and keeps citations. It returns `partial` for mixed success and `error` if every branch fails. A specialist asking for missing input can still yield `completed`. The final assembly uses Python formatting without another model call.

## Execution Workflow

> En mars 2018, combien de commandes et quel est le montant total des paiements ?

The supervisor identifies two independent requests and shares the March date range across both. The following sequence shows how LangGraph runs the branches and combines their results.

```mermaid
sequenceDiagram
    participant UI as Browser
    participant API as FastAPI
    participant S as Supervisor
    participant G as Groq
    participant A as Sales
    participant F as Finance
    participant DB as PostgreSQL
    UI->>API: Question and user history
    API->>API: Validate body and Bearer key
    API->>S: Invoke with user messages
    S->>G: Request a structured route plan
    G-->>S: Sales and Finance, shared period
    S->>S: Validate excerpts and March dates
    par Order volume
        S->>A: Order question for March
        A->>G: Select a tool with validated dates
        G-->>A: count_orders
        A->>DB: Count orders via the Sales tool
        DB-->>A: Order count
        A-->>S: Formatted count
    and Recorded payments
        S->>F: Payment question for March
        F->>G: Request a payment summary
        G-->>F: get_payment_summary
        F->>DB: Aggregate payments by purchase date
        DB-->>F: Totals and method groups
        F-->>S: Formatted summary
    end
    S->>S: Sort replies by original position
    S-->>API: Final message, routes, status, sources
    API-->>UI: JSON and X-Request-ID
```

Both tools use the inclusive purchase dates from `orders.order_purchase_timestamp`. The Finance query joins payment rows to orders. It sums known amounts and divides by the distinct orders with a known amount for the average. Missing amounts are reported separately. Amounts retain the dataset's monetary unit.

## Technology Stack

| Category | Technology | Purpose |
| --- | --- | --- |
| Application | Python 3.12, FastAPI, Pydantic, Uvicorn | Request validation, typed contracts and HTTP serving |
| Frontend | HTML, CSS, JavaScript | Responsive chat, conversation history and expandable citations |
| Agents | LangGraph, LangChain, LangChain Groq | State graphs, typed routing, tool binding and execution |
| Language model | Groq-hosted `openai/gpt-oss-120b` | Intent routing, tool calls and excerpt selection at temperature zero |
| Retrieval | Ollama, EmbeddingGemma, HTTPX, Poppler | Embeddings through `/api/embed` and PDF text extraction |
| Storage | PostgreSQL 16, SQLAlchemy, psycopg | Relational queries, decimal amounts and vector storage |
| Delivery and testing | Docker Compose, pytest, FastAPI TestClient | Local services, unit tests and PostgreSQL integration tests |

## Project Structure

```text
AtlasAI/
├── backend/
│   ├── app/
│   │   ├── main.py             FastAPI routes and access logging
│   │   ├── contracts.py        Shared names, statuses and limits
│   │   ├── periods.py          French month and ISO date parsing
│   │   ├── agents/             Supervisor and four specialist graphs
│   │   ├── tools/              Callable operations
│   │   ├── services/           Business calculations and document processing
│   │   ├── repositories/       SQL queries and document transactions
│   │   ├── database/           Engine, sessions, models and schema.sql
│   │   ├── config/             Environment loading
│   │   ├── document_cli.py     Index management and direct questions
│   │   └── web/                Browser interface and static assets
│   ├── tests/                  Unit and integration suites
│   ├── requirements.txt        Pinned Python dependencies
│   └── Dockerfile              Non-root API image
├── data/                       Customer service policy and local CSV inputs
├── deploy/                     Compose settings and PostgreSQL import
└── compose.yaml                Database, API and optional Ollama
```

## Installation and Setup

Use a fresh checkout with Bash, Git and curl. Choose **one** of the two setups below. Both serve the UI and API from the same process. No Node.js build is required. Chat needs network access and a Groq key with access to `openai/gpt-oss-120b`.

```bash
git clone https://github.com/AyoubSs1/AtlasAI.git
cd AtlasAI
```

### Prepare the data

Download and extract the [Olist e-commerce dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) as described in [data/raw](data/raw/README.md). Place these three CSVs with their original headers and column order in `data/raw/` **before the first database start**. The files are ignored by Git.

| File | Used by |
| --- | --- |
| `olist_customers_dataset.csv` | Customer lookups by `customer_id` |
| `olist_orders_dataset.csv` | Order volume, statuses and purchase dates |
| `olist_order_payments_dataset.csv` | Payment amounts and methods by order |

Run this check from the repository root. Each file must be present and nonempty.

```bash
for file in data/raw/olist_{customers,orders,order_payments}_dataset.csv; do
  if [ ! -s "$file" ]; then printf 'Missing or empty file %s\n' "$file"; fi
done
```

### Option A · Docker Compose

Use Docker Engine with Compose v2 and Python 3 for generating local secrets. The [Compose file](compose.yaml) runs PostgreSQL 16, the Python 3.12 API and an optional Ollama service. Start with the database and API on a memory-constrained machine.

Create a private configuration file from the existing [Compose template](deploy/atlasai.env.example). This command generates three independent secrets and stops if the file already exists.

```bash
python3 - <<'PYTHON'
import os
import secrets
from pathlib import Path

os.umask(0o077)
template = Path("deploy/atlasai.env.example").read_text()
for name in ("ATLASAI_API_KEY", "ATLASAI_DB_ADMIN_PASSWORD", "ATLASAI_DB_PASSWORD"):
    template = template.replace(name + "=", name + "=" + secrets.token_urlsafe(32))
with open("deploy/atlasai.env", "x") as config:
    config.write(template)
PYTHON
```

Set `GROQ_API_KEY` in `deploy/atlasai.env` with a local editor. Compose checks required variables even when starting the database alone. Start the services in order.

```bash
docker compose -p atlasai --env-file deploy/atlasai.env up -d --wait db
docker compose -p atlasai --env-file deploy/atlasai.env up -d --build api
docker compose -p atlasai --env-file deploy/atlasai.env ps
```

On an empty volume, [the initializer](deploy/init-postgres.sh) creates the nine-table [Olist schema](backend/app/database/schema.sql) and imports customers, orders and payments. The application role can read business tables and owns the document schema. The API waits for PostgreSQL, initializes the document tables and starts Uvicorn.

Changing a CSV does not reload an existing volume. Use a separate project name and free port for a new dataset. For startup failures, inspect `docker compose -p atlasai --env-file deploy/atlasai.env logs --tail=40 db api` locally.

**Optional document search.** Once the API is ready, start Ollama, pull the default embedding model and mount only the bundled PDF for ingestion.

```bash
docker compose -p atlasai --env-file deploy/atlasai.env --profile documents up -d
docker compose -p atlasai --env-file deploy/atlasai.env --profile documents exec ollama ollama pull embeddinggemma
docker compose -p atlasai --env-file deploy/atlasai.env --profile documents run --rm \
  -v "$PWD/data/AtlasAI_customer_service_policy.pdf:/tmp/AtlasAI_customer_service_policy.pdf:ro" \
  api python -m app.document_cli ingest /tmp/AtlasAI_customer_service_policy.pdf
```

### Option B · Python virtual environment

Use Python 3.12 with `venv`, PostgreSQL 16 with `psql` and `createdb`, and a running local cluster. The commands assume a local PostgreSQL role matching your OS username, socket access and permission to create a dedicated database. On Ubuntu with these package versions available, the relevant packages are `python3.12-venv`, `postgresql-16`, `postgresql-client-16` and `poppler-utils` for PDF extraction.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
python - <<'PYTHON'
import os
import secrets

os.umask(0o077)
with open(".env", "x") as config:
    config.write("DATABASE_URL=postgresql+psycopg:///atlasai_local\n")
    config.write("ATLASAI_API_KEY=" + secrets.token_urlsafe(32) + "\n")
    config.write("GROQ_API_KEY=\n")
PYTHON
```

Enter your Groq key in the root `.env` with a local editor. If the file already exists, check its values against [Environment Variables](#environment-variables). Initialize an **empty** local database once from the repository root.

```bash
createdb atlasai_local && psql -X -v ON_ERROR_STOP=1 -1 -d atlasai_local \
  -f backend/app/database/schema.sql -f - <<'SQL'
\copy customers FROM 'data/raw/olist_customers_dataset.csv' WITH (FORMAT csv, HEADER true)
\copy orders FROM 'data/raw/olist_orders_dataset.csv' WITH (FORMAT csv, HEADER true)
\copy order_payments FROM 'data/raw/olist_order_payments_dataset.csv' WITH (FORMAT csv, HEADER true)
SQL
```

For document search, start a local Ollama server (the Compose image uses 0.21.0), then run the following from the project root with the virtual environment active.

```bash
ollama pull embeddinggemma
(
  cd backend || exit 1
  python -m app.document_cli init &&
  python -m app.document_cli ingest ../data/AtlasAI_customer_service_policy.pdf
)
```

Start or restart the application from the repository root.

```bash
cd backend
../.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

### Verify the application

After startup, run the checks from a second terminal. Adjust the port if you changed `ATLASAI_PORT`.

```bash
curl --fail-with-body http://127.0.0.1:8000/health
curl --fail-with-body http://127.0.0.1:8000/ready
```

`/health` checks HTTP liveness. `/ready` checks local configuration, PostgreSQL connectivity and visibility of the three business tables. It does not test Groq credentials, row counts, Ollama or the document index.

Open [AtlasAI](http://127.0.0.1:8000/), select **Clé API** and enter the **AtlasAI** key. Ask a sales question and a document question to exercise the two model paths. [Interactive API docs](http://127.0.0.1:8000/docs) are available on the same server.

## Environment Variables

Use `deploy/atlasai.env` for Compose or the repository-root `.env` for native Python. Keep both files private.

| Variable | Description | Required |
| --- | --- | --- |
| `ATLASAI_API_KEY` | Shared Bearer key for chat. Use at least 32 random characters from letters, digits, underscores and hyphens. | Both |
| `GROQ_API_KEY` | Server-side Groq credential for routing and model calls. Never enter it in the UI. | Both for chat |
| `DATABASE_URL` | SQLAlchemy connection URL using the `postgresql+psycopg` driver. Compose supplies it. | Native |
| `ATLASAI_DB_ADMIN_PASSWORD` | Initial PostgreSQL administrator password. | Compose |
| `ATLASAI_DB_PASSWORD` | Password for `atlasai_app`. Compose passes it to the API as `PGPASSWORD`. | Compose |
| `ATLASAI_PORT` | Compose host port, default `8000` on loopback. | Optional |
| `OLLAMA_BASE_URL` | Defaults to `http://ollama:11434` in Compose or `http://127.0.0.1:11434` locally. | Optional |
| `OLLAMA_EMBEDDING_MODEL` | Defaults to `embeddinggemma`. Reindex documents after changing models. | Optional |

**Data flow to models.** Groq receives user text for routing and tool selection, including any identifiers typed into the question. Business tool results are formatted locally. For document requests, Groq can receive retrieved text. Ollama processes document passages and search queries. Use only material suitable for these services.

## Usage Examples

Use a new conversation for each example. Replace `<customer_id>` with a value from the first column of the customers CSV. The order and payment figures depend on the imported records.

| Business need | Question in French | What to check |
| --- | --- | --- |
| Locate a customer | Affiche la fiche du client dont le customer_id est `<customer_id>`. | Match the city, state, postal prefix and unique ID to the customer row. |
| Check fulfillment | Quel est le total et la répartition des commandes par statut en mars 2018 ? | Check the total against the sum of the status groups. |
| Reconcile volume and payments | En mars 2018, combien de commandes et quel est le montant total des paiements ? | Look for both Sales and Finance in `routes`. Verify each metric independently. |
| Compare months | Compare les montants des paiements de mars 2018 et avril 2018. | Check the absolute difference and percentage change against the March baseline. |
| Verify policy wording | Selon la politique de DemoCommerce, quel est le délai commercial pour une demande d’échange volontaire ? | After indexing the [policy](data/AtlasAI_customer_service_policy.pdf), expand the source and verify the 30-day window on page 2 or 5. |
| Check scope | Quelle sera la météo demain ? | Expect `unsupported` and an empty route list. |

For date-based requests, use a French month and year or two inclusive `YYYY-MM-DD` dates per period. Comparisons subtract the first period from the second. Overlapping dates count in both periods. A zero baseline leaves percentage change undefined.

### HTTP contract

Send `POST /api/v1/chat` with a Bearer key and JSON. Each text field accepts 1–2,000 characters after trimming. Optional `history` contains up to six previous user questions, oldest first.

```json
{
  "question": "Combien de commandes en mars 2018 ?",
  "history": []
}
```

The response includes `answer`, `status`, `routes` and `sources`. A citation contains `source_id`, `source_name`, `locator` and `quote`.

| HTTP | Meaning |
| --- | --- |
| 200 | Inspect `completed`, `partial`, `clarification` or `unsupported`. |
| 401 | Missing or invalid Bearer credential. |
| 422 | Invalid JSON or request fields. |
| 503 | Invalid service configuration, unavailable dependency or supervisor error. |
| 500 | Unexpected internal failure. |

## Testing

Run the [unit suite](backend/tests/unit/) with the native virtual environment. Database modules require a valid SQLAlchemy URL at import time. For integration tests, use a dedicated local test database with permission to create schemas. The following commands assume the native database has already been initialized and can be copied while idle. Stop the local server first.

```bash
(cd backend && ../.venv/bin/python -m pytest -q tests/unit)
createdb -T atlasai_local atlasai_test && (
  cd backend || exit 1
  DATABASE_URL=postgresql+psycopg:///atlasai_test ../.venv/bin/python -m pytest -q tests/integration
)
```

For subsequent full runs with that test database, use the following from the root.

```bash
(cd backend && DATABASE_URL=postgresql+psycopg:///atlasai_test ../.venv/bin/python -m pytest -q)
```

- Unit tests cover routing constraints, tool arguments, date boundaries, decimal arithmetic, citation checks, authentication and API errors.
- [Integration tests](backend/tests/integration/) exercise PostgreSQL reads, temporary order and payment tables, document transactions and a supervisor request through FastAPI. Customer tests need a populated `customers` table.
- The agent tests inject model doubles. Run the [usage examples](#usage-examples) separately to evaluate live model calls. Match the response header `X-Request-ID` with the API log to inspect the duration and status.

### Verify a combined answer

Run this query in PostgreSQL to cross-check the monthly totals. Use `docker compose -p atlasai --env-file deploy/atlasai.env exec db psql -U postgres -d atlasai` for Compose or `psql -d atlasai_local` for the native setup.

```sql
SELECT date_trunc('month', o.order_purchase_timestamp) AS purchase_month,
       count(DISTINCT o.order_id) AS orders,
       count(p.payment_sequential) AS payment_rows,
       sum(p.payment_value) AS payments
FROM orders AS o
LEFT JOIN order_payments AS p ON p.order_id = o.order_id
WHERE o.order_purchase_timestamp >= DATE '2018-03-01'
  AND o.order_purchase_timestamp < DATE '2018-05-01'
GROUP BY 1
ORDER BY 1;
```

The left join keeps orders with no payment record. Counting distinct order IDs prevents split payments from inflating order volume.

## Limitations and Future Improvements

| Current boundary | Potential improvement |
| --- | --- |
| The instance shares one API key. Conversations live in browser memory. | Add per-user access controls and opt-in conversation storage. |
| The router accepts independent tasks with one invocation per specialist. | Evaluate dependent workflows with explicit intermediate contracts. |
| Payment reports cover recorded amounts by purchase date. Profit, refunds and settlement tracking are outside the scope. | Add separately defined metrics when the corresponding data is available. |
| Exact vector search scans matching passages. PDFs need a text layer. | Benchmark retrieval quality and latency before introducing an index or OCR. |
| Quote matching verifies text presence. Relevance still depends on retrieval and selection. | Evaluate evidence quality and abstention on a labeled question set. |

## Author and Contributors

**Author** · [Ayoub Soussi](https://github.com/AyoubSs1)

**Contributors** · [Project contribution history](https://github.com/AyoubSs1/AtlasAI/graphs/contributors)

The business schema follows the [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce). The bundled DemoCommerce policy is fictional and separate from Olist. No project license file is present in this revision.
