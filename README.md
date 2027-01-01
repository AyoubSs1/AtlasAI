<div align="center">

# AtlasAI

### Multi-Agent AI Platform for E-Commerce Intelligence

An AI-powered conversational platform that combines specialized agents, structured business data, and document retrieval to answer e-commerce questions in natural language.

Python
FastAPI
LangChain
LangGraph
PostgreSQL
Docker

Agentic AI • Multi-Agent Systems • LLM Tool Calling • RAG • Business Intelligence

Overview (#project-overview) ·
Architecture (#system-architecture) ·
Agents (#agents-and-responsibilities) ·
Installation (#installation-and-setup) ·
Usage (#usage-examples) ·
Testing (#testing)
</div>

———

## Table of Contents

- Project Overview (#project-overview)
- Business Problem (#business-problem)
- Key Features (#key-features)
- System Architecture (#system-architecture)
- Multi-Agent Architecture (#multi-agent-architecture)
- Agents and Responsibilities (#agents-and-responsibilities)
- Execution Workflow (#execution-workflow)
- Technology Stack (#technology-stack)
- Project Structure (#project-structure)
- Installation and Setup (#installation-and-setup)
- Environment Variables (#environment-variables)
- Usage Examples (#usage-examples)
- Testing (#testing)
- Limitations and Future Improvements (#limitations-and-future-improvements)
- Author and Contributors (#author-and-contributors)

———

## Project Overview

AtlasAI is a multi-agent artificial intelligence platform designed to help e-commerce teams explore business data and retrieve information through a conversational interface.

Built with LangGraph, LangChain, FastAPI, and PostgreSQL, the platform uses a supervisor-based architecture to coordinate specialized AI agents responsible for customer information, sales analytics, financial analysis, and document intelligence.

Users can interact with the platform in French, ask business questions, and receive answers grounded in structured database records or indexed documents.

AtlasAI demonstrates the practical implementation of several modern AI engineering concepts:

- Agentic AI and autonomous task routing
- Multi-agent orchestration with LangGraph
- Supervisor-based agent coordination
- LLM tool calling and structured outputs
- Retrieval-Augmented Generation (RAG)
- Database-backed business intelligence
- REST API development with FastAPI
- Containerized deployment with Docker Compose

### Example

A user asks:

> En mars 2018, combien de commandes et quel est le montant total des paiements ?

AtlasAI can decompose this request into two independent tasks:

1. The Sales Agent calculates the number of orders.
2. The Finance Agent calculates the total recorded payments.

The Supervisor Agent coordinates both tasks and combines their results into a single response.

———

## Business Problem

E-commerce businesses generate large amounts of information across multiple sources, including customer databases, order records, payment transactions, and internal business documents.

Accessing this information often requires technical expertise, SQL queries, manual reporting, or searching through documentation.

Common business challenges include:

- Retrieving customer information efficiently.
- Monitoring order volumes and fulfillment statuses.
- Comparing financial performance across different periods.
- Accessing information contained in internal policies.
- Combining information from multiple business domains.
- Reducing repetitive analytical tasks.

AtlasAI addresses these challenges by providing a unified conversational interface backed by specialized AI agents and controlled access to business data.

### Business Objectives

| Objective | AtlasAI Approach |
|---|---|
| Simplify data access | Natural language business queries |
| Support operational analysis | Dedicated Sales and Finance agents |
| Improve customer information retrieval | Customer lookup tools |
| Facilitate knowledge discovery | Document retrieval with source citations |
| Coordinate complex requests | Supervisor-driven multi-agent orchestration |
| Improve numerical reliability | Database queries and deterministic calculations |

———

## Key Features

### Multi-Agent Orchestration

- Centralized Supervisor Agent.
- Four specialized business agents.
- Intent-based request routing.
- Structured routing decisions.
- Parallel execution of independent tasks.
- Multi-agent response aggregation.
- Partial failure handling.

### LLM Tool Calling

- Domain-specific tools for each business agent.
- Structured tool arguments.
- Validation of requested operations.
- Controlled access to database services.
- Deterministic business calculations.
- Validation of customer identifiers and date ranges.

### Customer Intelligence

- Customer lookup using an exact customer identifier.
- Customer profile retrieval.
- Geographic information retrieval.
- Context-aware follow-up questions.

### Sales Analytics

- Order counting by purchase period.
- Order distribution by status.
- Comparison of order volumes between periods.
- Absolute and percentage changes.

### Financial Analysis

- Total recorded payment amounts.
- Payment method distribution.
- Average payment amount per order.
- Financial comparison between periods.
- Absolute and percentage variations.

### Document Intelligence

- Retrieval-Augmented Generation (RAG).
- PDF, Markdown, and text document ingestion.
- Document chunking with overlapping passages.
- Local embedding generation using Ollama.
- Semantic retrieval using cosine similarity.
- Source citations and quotation validation.

### Web Interface and API

- French-language conversational interface.
- Multiple conversations within the current browser session.
- Agent identification in responses.
- Expandable document citations.
- Bearer token authentication.
- Request validation.
- Structured JSON logging.
- Health and readiness endpoints.
- Interactive OpenAPI documentation.

———

## System Architecture

AtlasAI follows a modular architecture that separates the user interface, API layer, AI orchestration, business logic, data access, and document retrieval.

This Mermaid diagram uses features the terminal renderer doesn't support.
flowchart TD

    User["User"]
    UI["Web Interface"]
    API["FastAPI Backend"]
    Auth["Authentication and Validation"]

    Supervisor["Supervisor Agent<br/>LangGraph"]

    Customer["Customer Agent"]
    Sales["Sales Agent"]
    Finance["Finance Agent"]
    Document["Document Agent"]

    Groq["Groq LLM<br/>GPT-OSS 120B"]

    Tools["Business Tools"]
    Services["Business Services"]
    Repositories["SQLAlchemy Repositories"]

    RAG["Document Retrieval Service"]
    Ollama["Ollama<br/>EmbeddingGemma"]
    CLI["Document Ingestion CLI"]

    DB[("PostgreSQL")]

    User --> UI
    UI --> API
    API --> Auth
    Auth --> Supervisor

    Supervisor --> Customer
    Supervisor --> Sales
    Supervisor --> Finance
    Supervisor --> Document

    Supervisor -.-> Groq
    Customer -.-> Groq
    Sales -.-> Groq
    Finance -.-> Groq
    Document -.-> Groq

    Customer --> Tools
    Sales --> Tools
    Finance --> Tools

    Tools --> Services
    Services --> Repositories
    Repositories --> DB

    Document --> RAG
    CLI --> RAG
    RAG --> Ollama
    RAG --> Repositories

    style Supervisor fill:#164e63,color:#ffffff
    style Customer fill:#047857,color:#ffffff
    style Sales fill:#047857,color:#ffffff
    style Finance fill:#047857,color:#ffffff
    style Document fill:#047857,color:#ffffff
    style DB fill:#1e40af,color:#ffffff
    style Groq fill:#7c3aed,color:#ffffff
    style Ollama fill:#7c3aed,color:#ffffff

### Architectural Layers

| Layer | Responsibility |
|---|---|
| Presentation Layer | User interaction and conversation management |
| API Layer | Authentication, validation and HTTP endpoints |
| Orchestration Layer | Request planning, routing and agent coordination |
| Agent Layer | Domain-specific reasoning and tool selection |
| Tool Layer | Controlled business operations |
| Service Layer | Business rules, calculations and document processing |
| Repository Layer | Database queries and persistence |
| Data Layer | Relational business data and document embeddings |

This separation allows each component to evolve independently and makes the system easier to test and maintain.

———

## Multi-Agent Architecture

AtlasAI implements a Supervisor Architecture using LangGraph.

The Supervisor Agent acts as the central coordinator. It interprets incoming requests, determines which agents are required, validates the execution plan, and assembles the final response.

Each specialist operates through its own LangGraph workflow with domain-specific responsibilities.

This Mermaid diagram uses features the terminal renderer doesn't support.
flowchart TB

    Input["Natural Language Request"]
    Supervisor["Supervisor Agent"]

    Planning["Structured Route Planning"]
    Validation{"Routing Decision"}

    Customer["Customer Agent"]
    Sales["Sales Agent"]
    Finance["Finance Agent"]
    Document["Document Agent"]

    Clarification["Request Clarification"]
    Unsupported["Unsupported Request"]

    Aggregation["Response Aggregation"]
    Output["Final Response"]

    Input --> Supervisor
    Supervisor --> Planning
    Planning --> Validation

    Validation -->|Customer| Customer
    Validation -->|Sales| Sales
    Validation -->|Finance| Finance
    Validation -->|Documents| Document

    Validation -->|Ambiguous| Clarification
    Validation -->|Out of scope| Unsupported

    Customer --> Aggregation
    Sales --> Aggregation
    Finance --> Aggregation
    Document --> Aggregation

    Aggregation --> Output
    Clarification --> Output
    Unsupported --> Output

    style Supervisor fill:#164e63,color:#ffffff
    style Planning fill:#1e40af,color:#ffffff
    style Aggregation fill:#1e40af,color:#ffffff
    style Output fill:#047857,color:#ffffff

### LangGraph Orchestration

The orchestration layer uses LangGraph to manage:

- Typed agent states.
- Conditional routing.
- Structured execution plans.
- Dynamic task dispatch using Send.
- Independent specialist execution.
- Result aggregation.
- Explicit workflow termination.

### Multi-Agent Collaboration

A single request may require information from several business domains.

For example, a question involving both order volume and payment totals can be assigned to the Sales and Finance agents using a shared purchase period.

The Supervisor Agent collects both responses, preserves their original order, and returns a consolidated result.

### Context Management

AtlasAI supports conversational context through previous user messages.

The client can provide up to six previous user questions from successful interactions. The supervisor uses this context for routing and forwards relevant history to the Customer Agent.

Conversations remain in browser memory during the current session.

### Reliability and Guardrails

The platform includes several controls to improve execution reliability:

- Validation of structured routing plans.
- Validation of LLM-generated tool arguments.
- Verification of user-provided customer identifiers.
- Deterministic date-range parsing.
- Restricted domain-specific tool access.
- Validation of document quotations against retrieved passages.
- Explicit handling of unsupported requests.
- Partial results when one specialist fails.

The language model does not generate arbitrary SQL queries. Database operations are implemented through predefined tools, services, and repositories.

———

## Agents and Responsibilities

AtlasAI consists of one Supervisor Agent and four specialized agents.

| Agent | Primary Responsibility | Available Tools or Mechanisms |
|---|---|---|
| Supervisor Agent | Request planning, routing and response aggregation | Structured routing, LangGraph Send |
| Customer Agent | Customer information retrieval | get_customer |
| Sales Agent | Order volume and status analysis | count_orders, count_orders_by_status, compare_order_counts |
| Finance Agent | Payment analysis and period comparisons | get_payment_summary, compare_payment_totals |
| Document Agent | Semantic document search and evidence retrieval | search_documents, structured excerpt selection |

### 1. Supervisor Agent

The Supervisor Agent coordinates the execution of the platform.

Responsibilities include:

- Understanding the user's request.
- Identifying relevant business domains.
- Generating a structured routing plan.
- Validating independent tasks.
- Dispatching tasks to specialized agents.
- Combining successful responses.
- Handling ambiguous and unsupported requests.

Implementation: supervisor_agent.py

### 2. Customer Agent

The Customer Agent retrieves customer information from PostgreSQL.

Available information includes:

- Customer identifier.
- Unique customer identifier.
- City.
- State.
- Postal code prefix.

It validates that the requested customer identifier was explicitly provided by the user.

Implementation: customer_agent.py

### 3. Sales Agent

The Sales Agent provides order analytics based on purchase timestamps.

Supported operations include:

- Counting orders within a period.
- Grouping orders by fulfillment status.
- Comparing order volumes between two periods.
- Calculating absolute and percentage changes.

Implementation: sales_agent.py

### 4. Finance Agent

The Finance Agent analyzes recorded payments associated with customer orders.

Supported operations include:

- Calculating total payment amounts.
- Counting payment records.
- Grouping payments by payment method.
- Calculating average amounts per order.
- Comparing payment totals between periods.

Financial calculations use decimal arithmetic to preserve monetary precision.

Implementation: finance_agent.py

### 5. Document Agent

The Document Agent retrieves information from indexed business documents using a RAG pipeline.

It searches for relevant passages, requests supporting excerpts from the language model, and verifies the selected quotations against the retrieved content.

Responses can include source names, document locations, and supporting quotations.

Implementation: document_agent.py

———

## Execution Workflow

### Multi-Agent Request Processing

The following sequence illustrates how AtlasAI processes a request involving both sales and financial information.

This Mermaid diagram exceeds the terminal renderer's size limits.
sequenceDiagram

    actor User
    participant UI as Web Interface
    participant API as FastAPI
    participant S as Supervisor
    participant LLM as Groq LLM
    participant Sales as Sales Agent
    participant Finance as Finance Agent
    participant DB as PostgreSQL

    User->>UI: Ask about orders and payments
    UI->>API: POST /api/v1/chat
    API->>API: Authenticate and validate
    API->>S: Submit user request

    S->>LLM: Generate structured routing plan
    LLM-->>S: Sales and Finance tasks

    S->>S: Validate tasks and shared period

    par Sales Analysis
        S->>Sales: Analyze order volume
        Sales->>LLM: Select appropriate tool
        LLM-->>Sales: count_orders
        Sales->>DB: Execute order query
        DB-->>Sales: Order count
        Sales-->>S: Sales result
    and Financial Analysis
        S->>Finance: Analyze payment amounts
        Finance->>LLM: Select appropriate tool
        LLM-->>Finance: get_payment_summary
        Finance->>DB: Execute payment query
        DB-->>Finance: Payment summary
        Finance-->>S: Finance result
    end

    S->>S: Aggregate specialist responses
    S-->>API: Answer, routes, status and sources
    API-->>UI: JSON response
    UI-->>User: Display consolidated answer

### Retrieval-Augmented Generation Pipeline

AtlasAI implements a document retrieval pipeline that combines local embeddings, PostgreSQL storage, semantic search, and LLM-assisted excerpt selection.

This Mermaid diagram uses features the terminal renderer doesn't support.
flowchart LR

    subgraph Ingestion["Document Ingestion"]
        Documents["PDF / Markdown / TXT"]
        Extraction["Text Extraction"]
        Chunking["Text Chunking"]
        Embeddings["EmbeddingGemma"]
        Storage[("PostgreSQL")]

        Documents --> Extraction
        Extraction --> Chunking
        Chunking --> Embeddings
        Embeddings --> Storage
    end

    subgraph Retrieval["Document Retrieval"]
        Question["User Question"]
        QueryEmbedding["Query Embedding"]
        Similarity["Cosine Similarity"]
        Passages["Relevant Passages"]
        Selection["LLM Excerpt Selection"]
        Verification["Quotation Validation"]
        Answer["Answer with Citations"]

        Question --> QueryEmbedding
        QueryEmbedding --> Similarity
        Similarity --> Passages
        Passages --> Selection
        Selection --> Verification
        Verification --> Answer
    end

    Storage --> Similarity

    style Storage fill:#1e40af,color:#ffffff
    style Embeddings fill:#7c3aed,color:#ffffff
    style QueryEmbedding fill:#7c3aed,color:#ffffff
    style Answer fill:#047857,color:#ffffff

### Retrieval Configuration

| Parameter | Value |
|---|---|
| Embedding model | EmbeddingGemma |
| Embedding provider | Ollama |
| Maximum chunk size | 1,000 characters |
| Chunk overlap | 150 characters |
| Similarity metric | Cosine similarity |
| Maximum retrieved passages | 5 |
| Minimum similarity threshold | 0.30 |
| Maximum citations | 3 |
| Supported formats | PDF, Markdown, TXT |
| Vector storage | PostgreSQL arrays |

The retrieval system performs exact cosine similarity search over compatible embeddings.

The Document Agent validates each selected quotation before returning it to the user. If sufficient evidence cannot be established, the agent can report that the available documents do not support an answer.

———

## Technology Stack

| Category | Technologies |
|---|---|
| Programming Language | Python 3.12 |
| AI Orchestration | LangGraph |
| LLM Framework | LangChain |
| LLM Provider | Groq |
| Language Model | openai/gpt-oss-120b |
| Embedding Model | EmbeddingGemma |
| Local Model Serving | Ollama |
| Backend Framework | FastAPI |
| ASGI Server | Uvicorn |
| Data Validation | Pydantic |
| Database | PostgreSQL 16 |
| ORM | SQLAlchemy |
| Database Driver | Psycopg |
| HTTP Client | HTTPX |
| Document Processing | Poppler / pdftotext |
| Frontend | HTML5, CSS3, JavaScript |
| Containerization | Docker, Docker Compose |
| Testing | Pytest, FastAPI TestClient |
| Version Control | Git, GitHub |

### Database Design

AtlasAI uses a relational database schema based on the Brazilian E-Commerce Public Dataset by Olist.

The main business entities used by the current agents are:

┌─────────────────────────────────────────┐
│ CUSTOMERS                               │
│ ─────────                               │
│ varchar customer_id PK                  │
│ varchar customer_unique_id              │
│ int customer_zip_code_prefix            │
│ varchar customer_city                   │
│ varchar customer_state                  │
│                                         ├──(1) places─────┐
└─────────────────────────────────────────┘                 │
                                                            │
                                                            │
┌─────────────────────────────────────────┐                 │
│ ORDERS                                  │                 │
│ ──────                                  │                 │
│ varchar order_id PK                     │                 │
│ varchar customer_id FK                  │                 │
│ varchar order_status                    │                 │
│ timestamp order_purchase_timestamp      │                 │
│ timestamp order_approved_at             │                 │
│ timestamp order_delivered_customer_date │                 │
│                                         ├──(0..many)──────┘
│                                         ├──(1) contains─────┐
└─────────────────────────────────────────┘                   │
                                                              │
                                                              │
┌─────────────────────────────────────────┐                   │
│ ORDER_PAYMENTS                          │                   │
│ ──────────────                          │                   │
│ varchar order_id PK,FK                  │                   │
│ int payment_sequential PK               │                   │
│ varchar payment_type                    │                   │
│ int payment_installments                │                   │
│ decimal payment_value                   │                   │
│                                         ├──(0..many)────────┘
└─────────────────────────────────────────┘


┌─────────────────────────────────────────┐
│ DOCUMENT_SOURCES                        │
│ ────────────────                        │
│ varchar source_id PK                    │
│ text source_name                        │
│ text embedding_profile                  │
│                                         ├──(1) contains───────┐
└─────────────────────────────────────────┘                     │
                                                                │
                                                                │
┌─────────────────────────────────────────┐                     │
│ DOCUMENT_CHUNKS                         │                     │
│ ───────────────                         │                     │
│ varchar source_id PK,FK                 │                     │
│ int position PK                         │                     │
│ text locator                            │                     │
│ text content                            │                     │
│ float_array embedding                   │                     │
│                                         ├──(0..many)──────────┘
└─────────────────────────────────────────┘

The complete business database schema is available in schema.sql.

Document tables are managed separately through the document indexing workflow.

———

## Project Structure

AtlasAI/
│
├── backend/
│   ├── app/
│   │   ├── agents/
│   │   │   ├── supervisor_agent.py
│   │   │   ├── customer_agent.py
│   │   │   ├── sales_agent.py
│   │   │   ├── finance_agent.py
│   │   │   └── document_agent.py
│   │   │
│   │   ├── config/
│   │   │   └── settings.py
│   │   │
│   │   ├── database/
│   │   │   ├── models/
│   │   │   ├── base.py
│   │   │   ├── connection.py
│   │   │   ├── session.py
│   │   │   └── schema.sql
│   │   │
│   │   ├── repositories/
│   │   │   ├── customer_repository.py
│   │   │   ├── order_repository.py
│   │   │   ├── payment_repository.py
│   │   │   └── document_repository.py
│   │   │
│   │   ├── services/
│   │   │   ├── customer_service.py
│   │   │   ├── sales_service.py
│   │   │   ├── finance_service.py
│   │   │   ├── document_service.py
│   │   │   ├── document_embeddings.py
│   │   │   └── document_text.py
│   │   │
│   │   ├── tools/
│   │   │   ├── customer_tools.py
│   │   │   ├── sales_tools.py
│   │   │   ├── finance_tools.py
│   │   │   └── document_tools.py
│   │   │
│   │   ├── web/
│   │   │   ├── assets/
│   │   │   └── index.html
│   │   │
│   │   ├── contracts.py
│   │   ├── document_cli.py
│   │   ├── periods.py
│   │   └── main.py
│   │
│   ├── tests/
│   │   ├── unit/
│   │   └── integration/
│   │
│   ├── requirements.txt
│   ├── pytest.ini
│   └── Dockerfile
│
├── data/
│   ├── raw/
│   └── AtlasAI_customer_service_policy.pdf
│
├── deploy/
│   ├── atlasai.env.example
│   └── init-postgres.sh
│
├── compose.yaml
├── .gitignore
└── README.md

———

## Installation and Setup

### Prerequisites

Before running AtlasAI, ensure the following tools are available:

- Git
- Docker Engine
- Docker Compose v2
- Python 3.12 for native development
- A Groq API key
- Ollama for optional document retrieval

### 1. Clone the Repository

git clone https://github.com/AyoubSs1/AtlasAI.git
cd AtlasAI

### 2. Prepare the Dataset

AtlasAI uses the Brazilian E-Commerce Public Dataset by Olist.

Download the dataset from:

Brazilian E-Commerce Public Dataset by Olist — Kaggle

Extract the following three files into the data/raw/ directory:

data/raw/
├── olist_customers_dataset.csv
├── olist_orders_dataset.csv
└── olist_order_payments_dataset.csv

Keep the original CSV filenames, headers, and column order.

These files must be available before the first PostgreSQL initialization.

### 3. Configure Environment Variables

Create a local configuration file from the existing template.

cp deploy/atlasai.env.example deploy/atlasai.env
chmod 600 deploy/atlasai.env

Generate strong random secrets using Python:

python3 -c "import secrets; print(secrets.token_urlsafe(32))"

Generate a separate value for each local secret.

Edit the configuration file:

nano deploy/atlasai.env

Configure the required variables as described in the Environment Variables (#environment-variables) section.

### 4. Start PostgreSQL

docker compose --env-file deploy/atlasai.env up -d --wait db

During the first initialization, PostgreSQL automatically:

- Creates the business database schema.
- Imports the customer dataset.
- Imports the order dataset.
- Imports the payment dataset.
- Creates the application database role.
- Configures database access permissions.

The initialization script runs against an empty PostgreSQL volume. Changing CSV files does not automatically reload an existing database.

### 5. Start the FastAPI Backend

docker compose --env-file deploy/atlasai.env up -d --build api

Check the running services:

docker compose --env-file deploy/atlasai.env ps

Inspect application logs:

docker compose --env-file deploy/atlasai.env logs -f api

### 6. Verify the Application

Check API availability:

curl http://localhost:8000/health

Expected response:

{
  "status": "ok"
}

Check application readiness:

curl http://localhost:8000/ready

Expected response when the application is configured and the required database tables are accessible:

{
  "status": "ready"
}

The readiness endpoint checks local configuration and database availability. External model connectivity and document retrieval must be verified separately.

### 7. Access the Application

| Service | URL |
|---|---|
| Web Interface | http://localhost:8000 |
| Swagger UI | http://localhost:8000/docs |
| ReDoc | http://localhost:8000/redoc |
| OpenAPI Schema | http://localhost:8000/openapi.json |
| Health Check | http://localhost:8000/health |
| Readiness Check | http://localhost:8000/ready |

Open the web interface and select Clé API.

Enter the value of ATLASAI_API_KEY configured in your environment file.

The Groq API key must remain on the backend.

### 8. Enable Document Intelligence

Document retrieval requires Ollama and the embedding model.

Start the optional Ollama service:

docker compose --env-file deploy/atlasai.env \
  --profile documents up -d ollama

Download EmbeddingGemma:

docker compose --env-file deploy/atlasai.env \
  --profile documents exec ollama ollama pull embeddinggemma

Index the bundled customer service policy:

docker compose --env-file deploy/atlasai.env \
  --profile documents run --rm \
  -v "$PWD/data/AtlasAI_customer_service_policy.pdf:/tmp/AtlasAI_customer_service_policy.pdf:ro" \
  api python -m app.document_cli ingest \
  /tmp/AtlasAI_customer_service_policy.pdf

Once indexing is complete, document-related questions can be submitted through the conversational interface.

### 9. Stop the Application

docker compose --env-file deploy/atlasai.env \
  --profile documents down

This preserves the persistent Docker volumes.

———

## Environment Variables

The Docker Compose configuration uses the following environment variables.

ATLASAI_API_KEY=your_generated_application_key
GROQ_API_KEY=your_groq_api_key

ATLASAI_DB_ADMIN_PASSWORD=your_database_admin_password
ATLASAI_DB_PASSWORD=your_application_database_password

ATLASAI_PORT=8000

OLLAMA_BASE_URL=http://ollama:11434
OLLAMA_EMBEDDING_MODEL=embeddinggemma

| Variable | Description | Required |
|---|---|---|
| ATLASAI_API_KEY | Bearer token used to authenticate chat requests | Yes |
| GROQ_API_KEY | API key for Groq language model inference | Yes |
| ATLASAI_DB_ADMIN_PASSWORD | PostgreSQL administrator password | Yes, Docker |
| ATLASAI_DB_PASSWORD | Application database role password | Yes, Docker |
| ATLASAI_PORT | Local application port | Optional |
| DATABASE_URL | SQLAlchemy PostgreSQL connection URL | Native development |
| OLLAMA_BASE_URL | Ollama service endpoint | Optional |
| OLLAMA_EMBEDDING_MODEL | Embedding model name | Optional |

### Security Considerations

- Never commit API keys or database passwords.
- Keep local environment files outside version control.
- Use independent, randomly generated credentials.
- Use at least 32 URL-safe characters for ATLASAI_API_KEY.
- Keep the Groq API key exclusively on the server.
- Use appropriate access controls when handling business information.

Groq processes user requests for routing, tool selection, and document excerpt selection. Retrieved document passages may be transmitted to Groq during document-related requests.

Only use data suitable for the configured model providers.

———

## Usage Examples

AtlasAI currently supports French-language interactions.

### Customer Intelligence

Retrieve customer information using a customer identifier available in the imported dataset.

> Affiche la fiche du client dont le customer_id est <customer_id>.

Target Agent: Customer Agent

The response can include the customer's unique identifier, city, state, and postal code prefix.

### Sales Analytics

> Quel est le total et la répartition des commandes par statut en mars 2018 ?

Target Agent: Sales Agent

The agent can retrieve the total number of orders and their distribution across order statuses.

### Multi-Agent Collaboration

> En mars 2018, combien de commandes et quel est le montant total des paiements ?

Target Agents: Sales Agent and Finance Agent

The supervisor can coordinate both agents using the same purchase period and combine their results.

### Financial Analysis

> Compare les montants des paiements de mars 2018 et avril 2018.

Target Agent: Finance Agent

The response can include:

- Total payments for each period.
- Absolute difference.
- Percentage variation when the baseline is nonzero.

### Document Intelligence

> Selon la politique de DemoCommerce, quel est le délai commercial pour une demande d’échange volontaire ?

Target Agent: Document Agent

After indexing the bundled policy, the agent can retrieve supporting passages and provide citations that users can inspect through the interface.

### Out-of-Scope Request

> Quelle sera la météo demain ?

Target Agent: Supervisor Agent

The supervisor can identify unsupported requests and explain the available business capabilities.

———

## REST API

### Available Endpoints

| Method | Endpoint | Description | Authentication |
|---|---|---|---|
| GET | / | Web application | No |
| GET | /health | API liveness | No |
| GET | /ready | Application readiness | No |
| POST | /api/v1/chat | Multi-agent conversational endpoint | Bearer Token |
| GET | /docs | Interactive API documentation | No |
| GET | /openapi.json | OpenAPI specification | No |

### Chat Request

POST /api/v1/chat
Authorization: Bearer <ATLASAI_API_KEY>
Content-Type: application/json

{
  "question": "Combien de commandes en mars 2018 ?",
  "history": []
}

### Example Using cURL

With ATLASAI_API_KEY available in your shell environment:

curl -X POST "http://localhost:8000/api/v1/chat" \
  -H "Authorization: Bearer ${ATLASAI_API_KEY}" \
  -H "Content-Type: application/json" \
  -d '{
    "question": "Combien de commandes en mars 2018 ?",
    "history": []
  }'

### Response Structure

| Field | Type | Description |
|---|---|---|
| answer | String | Final response returned by the system |
| status | String | Execution outcome |
| routes | Array | Specialized agents involved in the request |
| sources | Array | Supporting document citations |

Each document citation contains:

- source_id
- source_name
- locator
- quote

### Execution Statuses

| Status | Meaning |
|---|---|
| completed | The request was processed successfully |
| partial | Some specialist tasks succeeded while others failed |
| clarification | Additional user information is required |
| unsupported | The request is outside the supported business scope |
| error | The system could not complete the request |

### HTTP Status Codes

| Code | Description |
|---|---|
| 200 | Request processed |
| 401 | Missing or invalid authentication |
| 422 | Invalid request payload |
| 500 | Unexpected internal error |
| 503 | Service or dependency unavailable |

Each HTTP response includes an X-Request-ID header that can be correlated with structured application logs.

———

## Testing

AtlasAI includes unit and integration tests covering the AI workflows, business services, database repositories, and API layer.

### Test Structure

backend/tests/
├── unit/
│   ├── services/
│   ├── tools/
│   ├── test_api.py
│   ├── test_customer_agent.py
│   ├── test_document_agent.py
│   ├── test_finance_agent.py
│   ├── test_sales_agent.py
│   └── test_supervisor_agent.py
│
└── integration/
    ├── test_customer_agent_postgresql.py
    ├── test_customer_repository.py
    ├── test_document_agent_postgresql.py
    ├── test_finance_agent_postgresql.py
    ├── test_sales_agent_postgresql.py
    └── test_supervisor_agent_postgresql.py

### Create a Development Environment

From the repository root:

python3.12 -m venv .venv
source .venv/bin/activate

python -m pip install -r backend/requirements.txt

Configure DATABASE_URL with a valid PostgreSQL connection string.

For a local PostgreSQL installation using socket authentication:

export DATABASE_URL="postgresql+psycopg:///atlasai_test"

### Run Unit Tests

cd backend
python -m pytest tests/unit -v

### Run Integration Tests

Integration tests require a dedicated PostgreSQL test database with the necessary schema, permissions, and customer records.

python -m pytest tests/integration -v

### Run the Complete Test Suite

python -m pytest -v

### Testing Coverage

The test suite includes checks for:

- Supervisor routing and task validation.
- Agent tool selection and argument validation.
- Customer identifier validation.
- Date parsing and period boundaries.
- Order aggregation.
- Financial calculations.
- Document extraction and retrieval.
- Citation verification.
- PostgreSQL repository operations.
- API authentication and request validation.
- Error handling and partial failures.

Automated agent tests use controlled model responses to isolate application behavior. Live model execution should be evaluated separately using the configured providers.

———

## Limitations and Future Improvements

### Current Limitations

- The conversational interface is designed primarily for French-language requests.
- Customer retrieval requires an exact customer identifier.
- The supervisor supports independent tasks with one invocation per specialist per request.
- Financial analysis is limited to recorded payment information.
- Document retrieval requires a working Ollama service and indexed documents.
- PDF ingestion requires an extractable text layer.
- Exact vector similarity search may become expensive as the document collection grows.
- Conversational history is maintained in browser memory.
- Authentication relies on a shared application API key.

### Future Improvements

The following enhancements could extend AtlasAI's capabilities.

#### AI and Multi-Agent Systems

- [ ] Support dependent multi-step agent workflows.
- [ ] Introduce specialized product and inventory agents.
- [ ] Implement agent execution evaluation metrics.
- [ ] Add multilingual conversational support.
- [ ] Introduce persistent conversational memory.

#### Retrieval-Augmented Generation

- [ ] Evaluate PostgreSQL vector indexing with pgvector.
- [ ] Implement hybrid semantic and keyword retrieval.
- [ ] Introduce document reranking.
- [ ] Support OCR for scanned documents.
- [ ] Evaluate retrieval accuracy and citation relevance.

#### Backend and Infrastructure

- [ ] Implement user-based authentication and authorization.
- [ ] Introduce role-based access control.
- [ ] Add response streaming.
- [ ] Integrate observability and agent tracing.
- [ ] Establish automated CI/CD pipelines.
- [ ] Evaluate cloud deployment and horizontal scaling.

#### Business Intelligence

- [ ] Introduce interactive analytical dashboards.
- [ ] Support additional business KPIs.
- [ ] Extend product and seller analytics.
- [ ] Generate downloadable analytical reports.

———

## Author and Contributors

### Ayoub Soussi

Artificial Intelligence & Software Engineering

Areas of interest:

- Artificial Intelligence
- Agentic AI
- Multi-Agent Systems
- Large Language Models
- Retrieval-Augmented Generation
- Backend Engineering
- Data Engineering

GitHub

### Contributors

Contributions and project history are available in the GitHub contributors section.

———

## Acknowledgements

This project builds on the following technologies and resources:

- LangGraph
- LangChain
- Groq
- FastAPI
- PostgreSQL
- SQLAlchemy
- Ollama
- EmbeddingGemma
- Docker
- Brazilian E-Commerce Public Dataset by Olist

The bundled DemoCommerce customer service policy is a fictional document used for document retrieval and knowledge extraction.

———
<div align="center">

### AtlasAI

Multi-Agent AI for E-Commerce Intelligence

Developed by Ayoub Soussi
</div>
