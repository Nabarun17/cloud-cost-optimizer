# AI-Powered Cloud Cost Optimizer (LLM-Driven)

A Python command-line tool that turns a plain-English project description into a cloud
cost optimisation report:

1. **Profile extraction (LLM)**: `project_description.txt` → `project_profile.json`
2. **Synthetic billing (LLM)**: realistic, budget-aware line items → `mock_billing.json`
   (AWS, Azure or GCP format)
3. **Cost analysis + recommendations**: totals, per-service costs and budget variance
   computed in Python, plus 6–10 multi-cloud recommendations from the LLM →
   `cost_optimization_report.json`
4. **Menu-driven CLI** to enter descriptions, run the pipeline, view recommendations
   and export reports (JSON / HTML / Markdown)

The tool talks to the **Hugging Face Inference API** (OpenAI-compatible router) and uses
`meta-llama/Meta-Llama-3-8B-Instruct` by default. Any OpenAI-compatible endpoint works.

---

## Contents

- [Features and requirement coverage](#features-and-requirement-coverage)
- [Project structure](#project-structure)
- [Installation (Windows, macOS, Linux)](#installation)
- [Configuration (.env)](#configuration)
- [Usage](#usage)
- [Output formats](#output-formats)
- [How it works](#how-it-works)
- [Testing](#testing)
- [Troubleshooting](#troubleshooting)
- [Tools Used](#tools-used)
- [Limitations](#limitations)

---

## Features and requirement coverage

| Requirement (assignment §2.3 / §2.5) | Where / how |
|---|---|
| Profile extraction **only via LLM** (no rule-based parsing) | `optimizer/profile_extractor.py`: one LLM call; output is only format-normalised (e.g. `"50,000"` → `50000`) and schema-validated |
| Description entered in CLI and saved to `project_description.txt` | Menu option 1 (type/paste, or load a `.txt` file) |
| Fail clearly if the LLM response is invalid | `LLMResponseError` names the stage, the validation errors and the path of the saved raw response |
| `mock_billing.json` with 12–20 records, LLM-generated, budget-aware | `optimizer/billing_generator.py`: the schema enforces 12–20 records; the total must fall within 60–135% of the budget, otherwise the LLM is re-prompted with the actual total |
| Spread across compute, DB, storage, networking, monitoring | Each record has a `category`; all five categories are required, otherwise the LLM is re-prompted |
| Report with total cost, cost by service, budget variance, 6–10 recommendations | `optimizer/cost_analyzer.py` |
| Multi-cloud recommendations (AWS / Azure / GCP / open-source / free tier) | Semantic validation requires at least one `open_source` recommendation, at least one `free_tier` or `alternative_provider` recommendation, and at least two of AWS/Azure/GCP across all recommendations |
| Savings, risk, effort, steps for each recommendation | Required by the JSON Schema; `potential_savings` can't exceed `current_cost` |
| Menu: 1 Enter description · 2 Run analysis · 3 View recommendations · 4 Export | `optimizer/cli.py` (plus 5 = profile/cost summary, 6 = settings, 0 = exit) |
| `.env` for API keys | `python-dotenv`; template in `.env.example` |
| Strict JSON-only outputs from the LLM | JSON mode when the provider supports it, a JSON-only system prompt, strict parsing (malformed JSON is never "repaired"; the model is re-prompted instead) |
| **Bonus**: prompt retry with stricter instructions | `optimizer/llm_json.py`: each retry sends the exact validation errors, stricter rules and a lower temperature |
| **Bonus**: JSON Schema validation | `optimizer/schemas.py` (Draft 2020-12) for the profile, billing, recommendations and final report |
| **Bonus**: Azure/GCP billing support | Provider-specific service names, regions and resource-ID styles; detected from the tech stack or set with `CLOUD_PROVIDER` / `--provider` / menu option 6 |
| **Bonus**: HTML report export | Self-contained HTML (no external assets), plus a Markdown export |

---

## Project structure

```
cloud-cost-optimizer/
├── cost_optimizer.py            # entry point: python cost_optimizer.py
├── optimizer/
│   ├── __init__.py
│   ├── config.py                # .env / environment settings
│   ├── llm_client.py            # OpenAI-compatible HTTP client (HF router), transport retries
│   ├── llm_json.py              # JSON extraction, schema + semantic validation, stricter retries
│   ├── normalize.py             # formatting-only canonicalisation of LLM output
│   ├── schemas.py               # JSON Schemas for every artifact
│   ├── prompts.py               # prompt templates (+ AWS/Azure/GCP billing hints)
│   ├── profile_extractor.py     # stage 1
│   ├── billing_generator.py     # stage 2
│   ├── cost_analyzer.py         # stage 3 (analysis + recommendations + summary)
│   ├── report_exporter.py       # HTML / Markdown / JSON export
│   ├── pipeline.py              # orchestration and persistence
│   ├── storage.py               # atomic UTF-8 file I/O, artifact paths
│   └── cli.py                   # menu-driven CLI and run/export/check commands
├── tests/                       # pytest suite (53 tests, offline)
├── samples/                     # example input/output artifacts (see samples/README.md)
├── .env.example
├── requirements.txt
├── requirements-dev.txt
└── README.md
```

Runtime artifacts are written to `output/` (git-ignored). Raw LLM replies and a debug
log go to `output/logs/`.

---

## Installation

Requirements: **Python 3.10 or newer** and a Hugging Face account.

### Windows (PowerShell or Command Prompt)

```bat
git clone <your-repo-url> cloud-cost-optimizer
cd cloud-cost-optimizer
py -3 -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
copy .env.example .env
notepad .env
```

> If PowerShell blocks `activate`, run
> `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, or use Command Prompt.

### macOS / Linux

```bash
git clone <your-repo-url> cloud-cost-optimizer
cd cloud-cost-optimizer
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then edit .env
```

---

## Configuration

1. Create a token at <https://huggingface.co/settings/tokens>. A **fine-grained** token
   needs the *"Make calls to Inference Providers"* permission.
2. Put it in `.env`:

```ini
HF_TOKEN=hf_xxxxxxxxxxxxxxxxx
LLM_MODEL=meta-llama/Meta-Llama-3-8B-Instruct
```

3. Check the setup and do a live round-trip:

```bat
python cost_optimizer.py check --ping
```

All settings (with defaults) are listed in `.env.example`:

| Variable | Default | Purpose |
|---|---|---|
| `HF_TOKEN` | *(required)* | API token (`LLM_API_KEY` is also accepted) |
| `LLM_BASE_URL` | `https://router.huggingface.co/v1` | Any OpenAI-compatible endpoint |
| `LLM_MODEL` | `meta-llama/Meta-Llama-3-8B-Instruct` | Model ID |
| `LLM_TEMPERATURE` | `0.3` | Base temperature (retries use 0.1) |
| `LLM_MAX_ATTEMPTS` | `3` | Prompt-level attempts per stage |
| `LLM_MAX_HTTP_RETRIES` | `3` | Retries for HTTP 429/5xx/timeouts (exponential backoff) |
| `LLM_TIMEOUT_SECONDS` | `120` | Per-request timeout |
| `LLM_JSON_MODE` | `true` | Sends `response_format=json_object`; switched off automatically if the provider rejects it |
| `CLOUD_PROVIDER` | `auto` | `auto` \| `aws` \| `azure` \| `gcp` billing format |
| `OUTPUT_DIR` | `output` | Where artifacts are written |

---

## Usage

### Interactive menu (main workflow)

```bat
python cost_optimizer.py
```

```
==============================================================================
 AI-Powered Cloud Cost Optimizer v1.0.0   (model: meta-llama/Meta-Llama-3-8B-Instruct)
==============================================================================
 Artifacts in C:\...\cloud-cost-optimizer\output:
  [ ] description  [ ] profile  [ ] billing  [ ] report
------------------------------------------------------------------------------
  1. Enter a new project description
  2. Run Complete Cost Analysis
  3. View Recommendations
  4. Export Report
  5. View project profile & cost summary
  6. Settings (LLM / billing cloud provider)
  0. Exit
```

1. **Option 1**: type or paste the description (finish with a line containing only
   `END`), or choose `b` to load a `.txt` file. Saved to `output\project_description.txt`.
   Older profile, billing and report files are cleared so results never mix projects.
2. **Option 2**: runs all three LLM stages with progress messages and prints a cost
   summary. If the description has no budget, you're asked for one.
3. **Option 3**: prints every recommendation (service, type, effort, risk, current
   cost, savings, providers, steps) and the total savings.
4. **Option 4**: exports JSON artifacts, an HTML report, a Markdown report, or all of
   them to a folder you choose (default `output\exports`).

Example description (from the assignment appendix):

```
We are building a food delivery app for 10,000 users per month.
Budget: ₹50,000 per month.
Tech stack: Node.js backend, PostgreSQL database, object storage for images, monitoring, and basic analytics.
Non-functional requirements: scalability, cost efficiency, uptime monitoring.
END
```

### Non-interactive commands

```bat
:: full pipeline from a file, plus HTML + Markdown export
python cost_optimizer.py run --input my_project.txt --export html markdown

:: force Azure-style billing, and set a budget if the text has none
python cost_optimizer.py run -i my_project.txt --provider azure --budget 25000

:: re-export the last report
python cost_optimizer.py export --format html markdown json --dest reports

:: show configuration / test the LLM connection
python cost_optimizer.py check --ping

:: global options
python cost_optimizer.py --output-dir runs\project1 -v run -i my_project.txt
```

Exit codes: `0` success, `1` handled error (message on stderr), `130` cancelled.

---

## Output formats

### `project_profile.json`

```json
{
  "name": "Food Delivery App",
  "budget_inr_per_month": 50000,
  "description": "A scalable food delivery platform serving about 10,000 users per month, ...",
  "tech_stack": {"backend": "nodejs", "database": "postgresql", "storage": "object storage (images)", "hosting": "aws"},
  "non_functional_requirements": ["Scalability", "Cost efficiency", "Uptime monitoring"],
  "expected_monthly_users": 10000
}
```

### `mock_billing.json` (12–20 records)

```json
{"month": "2026-11", "service": "EC2", "resource_id": "i-food-api-01", "region": "ap-south-1",
 "usage_type": "Linux on-demand t3.large", "usage_quantity": 730, "unit": "hours",
 "cost_inr": 5430, "desc": "Node.js API server (primary)", "category": "compute", "cloud_provider": "AWS"}
```

### `cost_optimization_report.json`

Same structure as the assignment example (`project_name`, `analysis`, `recommendations`,
`summary`), with these additions:

- `analysis`: `budget_utilization_pct`, `costs_by_category`, `costs_by_region`, `billing_period`
- `summary`: `projected_monthly_cost`, `projected_within_budget`, `gross_potential_savings`
- `overall_assessment`: a short LLM-written summary
- `metadata`: model used, billing provider, number of attempts

Full examples are in [`samples/`](samples/).

---

## How it works

```
 CLI (menu / run)
      │
      ▼
 Pipeline ── save → project_description.txt
      │
      ├─ Stage 1  profile_extractor ──► LLM ──► normalise ► JSON Schema ► semantic checks ─► project_profile.json
      ├─ Stage 2  billing_generator ──► LLM ──► normalise ► JSON Schema ► 12–20 rows, 5 categories, budget band ─► mock_billing.json
      └─ Stage 3  cost_analyzer:  Python aggregation (totals, variance, high-cost services)
                                  └► LLM recommendations ► schema ► savings ≤ cost, multi-cloud rules ─► cost_optimization_report.json
                                                     │
            any validation failure ◄─────────────────┘  re-prompt with the exact errors + stricter rules (up to LLM_MAX_ATTEMPTS)
```

Design decisions:

- **The LLM does the generation; Python does the arithmetic.** Small models are unreliable
  at adding up 15+ numbers, so totals, per-service costs, variance and the savings summary
  are computed from `mock_billing.json`. That keeps the report consistent with the bill.
  The profile, billing rows and recommendations all come from the LLM.
- **Validation in two layers.** JSON Schema checks the structure. Semantic checks cover
  the domain rules: required categories, budget band, single billing month, known services,
  savings ≤ cost, and multi-cloud coverage. Each failure is sent back to the model word for word.
- **Normalisation only fixes formatting** (enum casing, `"1,200"` → `1200`, `network` →
  `networking`). It never fills in missing content; missing content gets a retry.
- **Overlapping savings are capped**: two recommendations on the same service can't
  save more than the service costs (`total_potential_savings`). The uncapped sum is
  `gross_potential_savings`.
- **Two kinds of retry**: transport errors (429/5xx/timeouts, exponential backoff) are
  handled in the client, and content errors (stricter prompt) in `llm_json`.
- **Windows-friendly**: plain-text console, UTF-8 file I/O (BOM-tolerant for Notepad
  files), `pathlib` paths, atomic file writes, and console output that can't crash on
  legacy code pages (`₹` appears as `INR` in the console).

---

## Testing

```bat
pip install -r requirements-dev.txt
python -m pytest -q
```

The 53 tests run offline. They use a scripted fake chat client (`tests/conftest.py`, test
code only) to cover:

- JSON extraction (fences, chatter, nested strings) and rejection of malformed JSON
- stricter-prompt retries, including the error text sent back to the model, and clear
  failure after the last attempt
- profile normalisation, missing budget, description validation
- billing: record count, missing categories, budget band, bare-array replies,
  Azure/GCP prompts, provider detection
- analysis arithmetic (single- and multi-month), savings capping, high-impact count
- recommendation validation: savings > cost, unknown service, missing open-source
  option, enum synonyms
- the full pipeline writing schema-valid artifacts, stale-artifact cleanup, budget prompt
- the interactive menu end to end (enter → run → view → summary → export, invalid
  options, friendly errors, loading a file with a BOM) and the `run` command
- the HTTP client: 429/503 backoff, JSON-mode fallback, auth errors, missing token
- HTML escaping of LLM text

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| `No API token configured` | Create `.env` from `.env.example` and set `HF_TOKEN` |
| `Authentication failed (HTTP 401/403)` | Token is wrong or lacks the *Inference Providers* permission; some Llama models also need you to accept the licence on the model page |
| `Model or endpoint not found (HTTP 404)` / model not supported | Set `LLM_MODEL` to a model your providers serve, e.g. `meta-llama/Llama-3.1-8B-Instruct`, `Qwen/Qwen2.5-7B-Instruct`, or `meta-llama/Llama-3.3-70B-Instruct` (best JSON quality) |
| `LLM response invalid after all retries` | Open the raw reply file named in the error (`output\logs\llm_<stage>_*.txt`). Raise `LLM_MAX_ATTEMPTS` or use a stronger model |
| Billing keeps failing the budget band | Very small budgets are hard for 8B models; retry, or use a larger model |
| `₹` shows as `?` in an old console | Cosmetic only; files are always UTF-8. Use Windows Terminal or run `chcp 65001` |

---

## Tools Used

- **Python 3.10+** with `requests`, `python-dotenv`, `jsonschema`, `pytest`
- **Hugging Face Inference API** (`meta-llama/Meta-Llama-3-8B-Instruct`) as the runtime LLM
- **AI assistance:** Claude (Anthropic, `claude-opus-5-5`) helped design the architecture,
  write the code, tests and this README. It also wrote the LLM replies for the files in
  `samples/` because the development environment couldn't reach Hugging Face (see
  `samples/README.md`).
  <!-- Edit this section to describe accurately how you used and reviewed the AI output. -->

---

## Limitations

- Billing data is synthetic. Prices are realistic estimates, not live cloud price-list
  lookups.
- Quality depends on the model. 8B models sometimes need two or three attempts on the
  billing and recommendation stages; larger models usually pass first time.
- Savings estimates come from the LLM (bounded by validation) and are not guaranteed.
- Exchange rates used in prompts are fixed approximations (1 USD = 83 INR).
