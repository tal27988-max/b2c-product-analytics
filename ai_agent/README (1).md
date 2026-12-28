# B2C Analytics AI Agent

**From natural-language business questions to governed Snowflake metrics.**

This component extends the [B2C Product Analytics data platform](../README.md) with a Python AI agent and a dbt-managed Snowflake Semantic Layer. A business user can ask for the trial-to-paid conversion rate without knowing SQL or the warehouse schema. The agent retrieves the centrally defined metric through a controlled function rather than generating arbitrary SQL.

[Hebrew documentation](README_HE.md)

## 1. Business problem and objective

A warehouse may contain reliable facts and dimensions, yet business users still depend on analysts to translate questions into SQL. Different implementations of the same KPI can also produce inconsistent answers. Connecting an LLM directly to warehouse tables introduces additional risks: incorrect joins, invented numbers and excessive access privileges.

The objective is to demonstrate an alternative: an AI-ready data platform where metric definitions are owned by the data layer, the LLM interprets intent, and Python executes a restricted, auditable query path. The MVP focuses on one KPI, globally or for one country, to validate the complete integration before expanding its scope.

### What the user can do today

| Natural-language question | Observed answer |
|---|---|
| What is our trial-to-paid conversion rate? | 58.76% (initial agent) |
| What is our trial-to-paid conversion rate in Israel? | 59.31% (parameterized agent) |
| What is our total revenue? | Metric unavailable; no database tool executed (initial agent) |

These are results from the project dataset, not commercial production figures. The current interface is a local CLI; Streamlit is planned.

## 2. Solution architecture

```mermaid
flowchart TD
    R[Raw product data] --> B[Bronze: raw Snowflake tables]
    B --> S[Silver: dbt cleaning and deduplication]
    S --> I[Intermediate: reusable business logic]
    I --> G[Gold: conversion fact and user dimension]
    G --> V[Snowflake Semantic View]
    U[Business user] --> P[Python CLI agent]
    P -->|Question and tool schema| L[OpenAI Responses API]
    L -->|Function name and JSON arguments| P
    P -->|Restricted role and parameterized SQL| V
    V -->|Aggregated metric| P
    P -->|Structured tool result| L
    L -->|Grounded answer| P
    P --> U
```

The data pipeline and the AI request path serve different purposes. dbt builds reusable data models and the semantic view; the agent queries that existing view at runtime. The LLM never needs to know the physical join logic or database credentials.

| Component | Responsibility |
|---|---|
| Snowflake | Warehouse, semantic view, compute and access control |
| dbt | Transformation, modeling, tests and semantic view deployment |
| Python | Tool orchestration, parameter binding and database connection |
| OpenAI Responses API | Intent recognition, argument extraction and answer generation |
| Git / GitHub | Version control and documentation |
| Streamlit | Planned local chat interface |

## 3. Implementation: from data to AI

### 3.1 Prepare the data foundation

The existing Medallion pipeline preserves raw source data in Bronze, cleans and deduplicates it in Silver, centralizes reusable business logic in Intermediate models, and publishes facts and dimensions in Gold. The agent reuses two Gold models rather than implementing its own business logic:

| Model | Grain | Purpose |
|---|---|---|
| `fct_trial_conversion` | One row per user | Trial, eligible trial and converted counts |
| `dim_users` | One row per user | Country, platform, acquisition channel and signup cohort |

The models are related through `user_id`. The existing dbt data-quality suite is part of the main project; no fresh full-suite run was performed during this AI extension.

### 3.2 Define the business metric once

A Gold table supplies data; the Semantic Layer defines how that data should be interpreted consistently. We created `FACETUNE_DB.SEMANTIC.SV_TRIAL_CONVERSION` using the `Snowflake-Labs/dbt_semantic_view` package (1.0.3), with dbt running in Snowflake Workspaces (1.9.4). Package installation required an external access integration allowing the dbt package endpoints.

The semantic model defines four dimensions (`country`, `platform`, `acquisition_channel`, `signup_cohort`) and four metrics (`total_trials`, `eligible_trials`, `converted_users`, `trial_to_paid_conversion_rate`). Only the conversion rate and country dimension are exposed by the current agent.

```sql
SUM(converted_count) * 100.0 / NULLIF(SUM(eligible_trial_count), 0)
```

The denominator is eligible trials, not all trials. The ratio uses aggregated counts, not an average of country percentages; `NULLIF` prevents division by zero. This keeps the KPI definition outside the LLM and Python application.

Deployment: `dbt run --select sv_trial_conversion` completed successfully.

### 3.3 Connect Python to the two services

The OpenAI API and Snowflake connector were tested independently before combining them. Development used PyCharm, a local Python virtual environment and configuration loaded from a root `.env` file. Snowflake connectivity was first proven with a personal account and MFA, then migrated to a dedicated service identity for the agent.

### 3.4 Implement controlled Tool Calling

The Python application registers a single function, `get_trial_conversion_rate(country=None)`, using a strict JSON tool schema. The model chooses whether to call it; Python executes only the predefined SQL. This is not text-to-SQL.

Initially the function supported only the global rate. A test asking for Israel revealed that the model called the global tool and returned an irrelevant number with a caveat. We extended the function to accept a nullable country argument, added a parameterized query and made the geographic scope explicit in the tool result.

```mermaid
sequenceDiagram
    actor User
    participant Agent as Python agent
    participant LLM as OpenAI API
    participant SF as Snowflake semantic view
    User->>Agent: What is our conversion rate in Israel?
    Agent->>LLM: Question + tool definition
    LLM-->>Agent: get_trial_conversion_rate(country=IL)
    Agent->>SF: Predefined SQL with bound IL parameter
    SF-->>Agent: 59.307359
    Agent->>LLM: JSON metric result and scope
    LLM-->>Agent: Israel conversion rate is 59.31%
    Agent-->>User: Final answer
```

The country-specific SQL uses the semantic view's dimension and a bound parameter:

```sql
SELECT trial_to_paid_conversion_rate
FROM SEMANTIC_VIEW(
    FACETUNE_DB.SEMANTIC.SV_TRIAL_CONVERSION
    DIMENSIONS users.country
    METRICS trials.trial_to_paid_conversion_rate
)
WHERE country = %s
```

Python supplies `(country,)` separately. A null argument uses a separate global query. The result contains the metric name, numeric value (or null), unit, country, scope and source. The LLM receives that structured result and formats the answer; it does not calculate the KPI itself.

## 4. Engineering decisions and security

| Decision | Rationale |
|---|---|
| Semantic view instead of KPI logic in prompts | Consistent definitions, reusable by other consumers |
| Fixed tools instead of arbitrary generated SQL | Predictable query surface and restricted execution |
| Bound country parameter | Prevent SQL injection through the parameter value |
| Dedicated service user and role | Separate application access from personal administration |
| Encrypted RSA private key | Service authentication without interactive account MFA |
| One metric MVP | Validate end-to-end behavior before adding complexity |

The service user `B2C_AI_SERVICE` has role `B2C_AI_READER`, granted USAGE on `COMPUTE_WH`, `FACETUNE_DB` and its `SEMANTIC` schema, and SELECT on the semantic view. The application disables secondary roles. The tested role was denied direct access to Gold. The private key is encrypted and its passphrase is entered manually. `.env`, virtual environment and key files are excluded from Git.

The OpenAI key is restricted to the required API capabilities. Snowflake uses a resource monitor and warehouse auto-suspend; OpenAI has a separate configured spending control. These controls reduce cost exposure but are not a guarantee against every overrun.

The implemented tool sends aggregate results, not raw user rows or credentials, to the LLM. Prompt instructions and strict schema reduce hallucination and unsupported tool calls, but do not guarantee correct intent recognition. Production deployment would require additional secret management, monitoring, data-handling review and automated evaluations.

## 5. Testing and validation

Validation was incremental: prove each dependency, test the integration, test access boundaries, then test business behavior and improve the implementation based on failures.

| Test | Actual observation | Status |
|---|---|---|
| dbt semantic view deployment | Selected model built successfully | PASS |
| Direct semantic SQL | 2,829 trials; 2,493 eligible; 1,465 converted; 58.76% | PASS |
| Direct country breakdown | Israel 59.31%; other countries returned | PASS |
| OpenAI connectivity | Returned metric definition | PASS |
| Python / Snowflake connectivity | Retrieved conversion metric | PASS |
| RSA service login | Correct user and reader role | PASS |
| Negative authorization test | Gold schema access rejected, error 002003 (02000) | PASS for tested query |
| Global question, initial agent | Tool called; 58.76% | PASS |
| Unsupported revenue, initial agent | No tool call; limitation explained | PASS |
| Israel question, initial agent | Global rate returned with caveat | PARTIAL; design gap identified |
| Israel question, updated agent | Argument IL; 59.31% | PASS |
| Regression after parameter support | Global, unsupported metrics/filters, no-data country | PENDING |

The authorization test originally expected a different SQLSTATE and printed a verification message; Snowflake explicitly reported missing Gold schema privileges. These are manual observed tests, not an automated test suite. A non-blocking connector FutureWarning appeared during successful runs.

### Evidence from the parameterized agent

```text
Ask a business question: What is our trial-to-paid conversion rate in Israel?
Executing tool: get_trial_conversion_rate
Tool arguments: {'country': 'IL'}
Private key passphrase:
AI Answer:
The trial-to-paid conversion rate in Israel is **59.31%**.
```

## 6. Repository and local execution

```text
b2c-product-analytics/
├── b2c_product_analytics/  # dbt project and semantic model
├── ai_agent/
│   ├── app.py              # CLI and metric tool
│   ├── requirements.txt
│   ├── README.md
│   └── README_HE.md
├── .gitignore
└── README.md              # Main data platform documentation
```

Prerequisites: configured semantic view, service user and role, encrypted RSA private key, and an OpenAI API key with access to the configured model. This is a local run guide for an already provisioned environment, not a complete infrastructure provisioning script.

From the repository root in Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r ai_agent/requirements.txt
```

Create a local `.env` at the repository root:

```dotenv
OPENAI_API_KEY=your_api_key
SNOWFLAKE_ACCOUNT=your_account_identifier
SNOWFLAKE_USER=B2C_AI_SERVICE
SNOWFLAKE_WAREHOUSE=COMPUTE_WH
SNOWFLAKE_DATABASE=FACETUNE_DB
SNOWFLAKE_SCHEMA=SEMANTIC
SNOWFLAKE_ROLE=B2C_AI_READER
SNOWFLAKE_AUTHENTICATOR=SNOWFLAKE_JWT
SNOWFLAKE_PRIVATE_KEY_PATH=rsa_key.p8
```

Place the encrypted private key at the configured local path. Never commit secrets. Run `python ai_agent/app.py`, enter a question, and enter the key passphrase when prompted. Successful development runs used `gpt-6.1-terra`; access depends on the API account.

## 7. Current limitations and next steps

The working CLI supports one metric, globally or for one country per question. It does not support arbitrary SQL, multiple metrics, comparisons, time filters, persistent conversation memory or unattended operation. Other semantic dimensions exist but are not exposed through the tool.

Next: implement a Streamlit chat interface, run regression and no-data tests, update documentation with verified results, review secrets and commit the changes. Automated evaluations and production deployment are outside the current MVP.

## Author

Tal Cohen — Data / BI / Analytics Engineering

[Project repository](https://github.com/tal27988-max/b2c-product-analytics)
