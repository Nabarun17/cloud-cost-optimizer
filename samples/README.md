# AI-Powered Cloud Cost Optimizer

An LLM-driven Python application that analyzes cloud infrastructure requirements, generates synthetic cloud billing data, evaluates monthly spending against a defined budget, and provides actionable multi-cloud cost optimization recommendations.

The application uses a menu-driven command-line interface (CLI) and supports structured JSON reports along with HTML and Markdown exports.

---

## Table of Contents

- [Overview](#overview)
- [Key Features](#key-features)
- [System Architecture](#system-architecture)
- [Technology Stack](#technology-stack)
- [Project Structure](#project-structure)
- [Prerequisites](#prerequisites)
- [Installation and Setup](#installation-and-setup)
- [Environment Configuration](#environment-configuration)
- [Usage](#usage)
- [CLI Menu](#cli-menu)
- [Sample Artifacts](#sample-artifacts)
- [How the Samples Were Generated](#how-the-samples-were-generated)
- [Output Reports](#output-reports)
- [Validation and Testing](#validation-and-testing)
- [Limitations](#limitations)
- [Tools Used](#tools-used)

---

## Overview

The **AI-Powered Cloud Cost Optimizer** is designed to help developers and teams understand and optimize their estimated cloud infrastructure expenses.

Users provide a plain-English description of their application, including its technology stack, expected workload, monthly budget, and non-functional requirements.

The system processes this description through an LLM-driven pipeline and performs the following operations:

1. Extracts a structured project profile.
2. Generates realistic synthetic cloud billing records.
3. Calculates monthly infrastructure costs and compares them against the specified budget.
4. Identifies expensive services and potential optimization opportunities.
5. Generates actionable recommendations with estimated savings, implementation effort, risks, and alternative cloud providers.
6. Exports the results into structured JSON, HTML, and Markdown reports.

The application is designed to demonstrate LLM integration, structured data generation, validation, cost analysis, and multi-cloud optimization.

---

## Key Features

### 1. LLM-Based Project Profile Extraction

- Accepts free-form project descriptions.
- Extracts structured information such as:
  - Project name
  - Monthly budget in INR
  - Project description
  - Technology stack
  - Non-functional requirements
  - Expected monthly users, where available
- Saves the extracted information as `project_profile.json`.
- Uses LLM-generated structured output rather than relying on keyword-based profile extraction.

### 2. Synthetic Cloud Billing Generation

- Generates synthetic billing records based on the extracted project profile.
- Produces 12–20 billing records.
- Includes information such as:
  - Billing month
  - Cloud service
  - Resource ID
  - Region
  - Usage type
  - Usage quantity
  - Unit
  - Cost in INR
  - Resource description
- Supports cloud-specific billing formats.
- Considers the project's requirements and monthly budget when generating estimated usage and costs.

### 3. Cost Analysis

The Python cost analysis module processes the generated billing records and calculates:

- Total monthly cloud expenditure
- Cost breakdown by service
- Cost distribution by category
- Cost distribution by region
- Budget utilization percentage
- Budget variance
- High-cost services
- Estimated potential savings

Budget variance is calculated as:

`Budget Variance = Total Monthly Cost - Monthly Budget`

A positive variance indicates that the project is over budget, while a negative variance indicates that it is within budget.

### 4. Multi-Cloud Optimization Recommendations

The LLM generates 6–10 actionable recommendations covering alternatives across:

- Amazon Web Services (AWS)
- Microsoft Azure
- Google Cloud Platform (GCP)
- Open-source and self-hosted alternatives

Each recommendation includes relevant information such as:

- Recommendation title
- Affected service
- Current cost
- Potential savings
- Recommendation type
- Description
- Implementation effort
- Risk level
- Implementation steps
- Alternative cloud providers

### 5. Interactive CLI

The application provides a menu-driven interface for:

- Entering a new project description
- Running the complete cost analysis
- Viewing optimization recommendations
- Exporting reports
- Viewing project profiles and cost summaries
- Managing runtime settings

### 6. Report Export

Supports exporting the optimization report in:

- JSON
- HTML
- Markdown

---

## System Architecture

The application follows a modular, three-stage processing pipeline.

```text
             Project Description
                      |
                      v
          +------------------------+
          |  Stage 1: Profile      |
          |      Extraction        |
          |                        |
          |     LLM Integration    |
          +------------------------+
                      |
                      v
              project_profile.json
                      |
                      v
          +------------------------+
          |  Stage 2: Synthetic    |
          |   Billing Generation   |
          |                        |
          |     LLM Integration    |
          +------------------------+
                      |
                      v
               mock_billing.json
                      |
                      v
          +------------------------+
          |  Stage 3: Cost Analysis|
          |    and Recommendations|
          |                        |
          |  Python Cost Analyzer  |
          |     + LLM              |
          +------------------------+
                      |
                      v
          cost_optimization_report.json
                      |
                      v
          +------------------------+
          |     Report Exporter    |
          +------------------------+
                      |
             +--------+--------+
             |        |        |
             v        v        v
           JSON     HTML    Markdown
```

### Processing Workflow

**Stage 1 – Profile Extraction**

The user provides a project description. The application sends the description to the configured LLM, which extracts the project requirements and returns structured JSON.

**Stage 2 – Billing Generation**

The extracted profile is passed to the LLM to generate synthetic cloud billing records. The returned data is parsed and validated before being saved.

**Stage 3 – Cost Analysis and Recommendations**

The billing records are processed by the Python cost analyzer. It calculates the total cost, service-level expenditure, budget variance, and other financial metrics.

The LLM then generates recommendations based on the project profile and cost analysis.

**Report Generation**

The final report is assembled and saved as JSON. Users can additionally export HTML and Markdown versions.

---

## Technology Stack

| Component | Technology |
|---|---|
| Programming Language | Python 3.10+ |
| LLM Integration | Hugging Face Inference API or compatible LLM API |
| Environment Configuration | python-dotenv |
| Data Validation | JSON Schema and semantic validation |
| CLI | Python argparse and console interface |
| Data Processing | Python |
| Testing | pytest |
| Report Generation | JSON, HTML, Markdown |
| Version Control | Git and GitHub |

---

## Project Structure

```text
cloud-cost-optimizer/
│
├── optimizer/
│   ├── __init__.py
│   ├── cli.py
│   ├── config.py
│   ├── llm_client.py
│   ├── llm_json.py
│   ├── prompts.py
│   ├── schemas.py
│   ├── normalize.py
│   ├── storage.py
│   ├── profile_extractor.py
│   ├── billing_generator.py
│   ├── cost_analyzer.py
│   ├── pipeline.py
│   └── report_exporter.py
│
├── samples/
│   ├── food_delivery_aws/
│   │   ├── project_description.txt
│   │   ├── project_profile.json
│   │   ├── mock_billing.json
│   │   ├── cost_optimization_report.json
│   │   ├── cost_optimization_report.html
│   │   └── cost_optimization_report.md
│   │
│   └── hr_portal_azure/
│       ├── project_description.txt
│       ├── project_profile.json
│       ├── mock_billing.json
│       ├── cost_optimization_report.json
│       ├── cost_optimization_report.html
│       └── cost_optimization_report.md
│
├── tests/
│   ├── conftest.py
│   ├── test_stages.py
│   ├── test_llm_json.py
│   └── test_cli_pipeline.py
│
├── output/
│   ├── project_description.txt
│   ├── project_profile.json
│   ├── mock_billing.json
│   ├── cost_optimization_report.json
│   └── exports/
│
├── cost_optimizer.py
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

*The `output/` directory is generated at runtime. The sample folders contain example artifacts.*

---

## Prerequisites

Before running the application, ensure that you have:

- Python 3.10 or later
- pip (Python package manager)
- Git (optional, for cloning the repository)
- An API key for the configured LLM provider
- Internet connectivity for API-based LLM requests

---

## Installation and Setup

### 1. Clone the Repository

```bash
git clone https://github.com/YOUR_USERNAME/cloud-cost-optimizer.git
```

Navigate to the project directory:

```bash
cd cloud-cost-optimizer
```

### 2. Create a Virtual Environment

**Windows (PowerShell):**

```powershell
python -m venv venv
```

Activate it:

```powershell
.\venv\Scripts\Activate.ps1
```

**Linux/macOS:**

```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure Environment Variables

Copy the example environment file:

**Windows:**

```powershell
Copy-Item .env.example .env
```

**Linux/macOS:**

```bash
cp .env.example .env
```

Open `.env` and configure your LLM API credentials and settings.

Refer to the Environment Configuration section below.

---

## Environment Configuration

The application uses environment variables to configure the LLM client, model, retry behavior, and output location.

Example configuration:

```env
HF_TOKEN=YOUR_API_KEY
LLM_BASE_URL=YOUR_LLM_API_BASE_URL
LLM_MODEL=YOUR_MODEL_NAME

LLM_TEMPERATURE=0.3
LLM_TIMEOUT_SECONDS=120
LLM_MAX_ATTEMPTS=3
LLM_MAX_HTTP_RETRIES=3
LLM_JSON_MODE=true

CLOUD_PROVIDER=auto
OUTPUT_DIR=output
```

| Variable | Description |
|---|---|
| `HF_TOKEN` | API token expected by the application's configuration |
| `LLM_BASE_URL` | Base URL of the configured LLM API |
| `LLM_MODEL` | Model identifier |
| `LLM_TEMPERATURE` | Controls response randomness |
| `LLM_TIMEOUT_SECONDS` | Maximum request timeout |
| `LLM_MAX_ATTEMPTS` | Maximum LLM generation attempts |
| `LLM_MAX_HTTP_RETRIES` | Maximum HTTP retry attempts |
| `LLM_JSON_MODE` | Enables JSON-oriented response mode |
| `CLOUD_PROVIDER` | Default cloud billing provider |
| `OUTPUT_DIR` | Directory used to store generated artifacts |

**Security Note:** Never commit your `.env` file or expose API keys in source code, screenshots, logs, or public repositories.

---

## Usage

The application supports both interactive and non-interactive execution.

### 1. Check Configuration

To display the current configuration:

```bash
python cost_optimizer.py check
```

To test the LLM connection:

```bash
python cost_optimizer.py check --ping
```

A successful connection should display:

```text
LLM connection OK
```

### 2. Run the Interactive CLI

Start the application:

```bash
python cost_optimizer.py
```

The menu-driven interface will appear.

### 3. Run the Complete Pipeline Directly

You can execute the complete pipeline using an existing project description.

**AWS example:**

```bash
python cost_optimizer.py run --input samples/food_delivery_aws/project_description.txt --provider aws --export html markdown
```

**Azure example:**

```bash
python cost_optimizer.py run --input samples/hr_portal_azure/project_description.txt --provider azure --export html markdown
```

To specify a custom output directory:

```bash
python cost_optimizer.py --output-dir my_output run --input samples/food_delivery_aws/project_description.txt --provider aws --export html markdown
```

To provide a monthly budget through the command line when the description does not contain one:

```bash
python cost_optimizer.py run --input project_description.txt --budget 50000
```

### 4. Export an Existing Report

To export the most recently generated report:

```bash
python cost_optimizer.py export --format html markdown
```

You can also specify a destination directory:

```bash
python cost_optimizer.py export --format html --dest reports
```

---

## CLI Menu

The interactive CLI provides the following options:

| Option | Function |
|---|---|
| 1 | Enter a new project description |
| 2 | Run Complete Cost Analysis |
| 3 | View Recommendations |
| 4 | Export Report |
| 5 | View Project Profile and Cost Summary |
| 6 | Settings |
| 0 | Exit |

The CLI also displays the availability of generated artifacts and provides feedback during pipeline execution.

---

## Sample Artifacts

The repository includes two end-to-end sample scenarios demonstrating AWS cost optimization and Azure billing support.

### Sample Results

| Folder | Scenario | Billing Format | Result |
|---|---|---|---|
| `food_delivery_aws/` | Food delivery app from the assignment appendix; ₹50,000/month budget | AWS | ₹48,780/month, within budget; 9 recommendations, ₹21,300 potential savings |
| `hr_portal_azure/` | HR onboarding portal; ₹15,000/month budget | Azure (bonus) | ₹19,915/month, over budget by ₹4,915; 7 recommendations, ₹10,250 potential savings |

### Artifacts Included in Each Sample

Each sample folder contains:

| File | Description |
|---|---|
| `project_description.txt` | Original project description saved by the CLI |
| `project_profile.json` | Stage 1 output containing the structured project profile |
| `mock_billing.json` | Stage 2 output containing synthetic billing records |
| `cost_optimization_report.json` | Stage 3 output containing cost analysis and recommendations |
| `cost_optimization_report.html` | HTML version of the optimization report |
| `cost_optimization_report.md` | Markdown version of the optimization report |

The HTML and Markdown reports are bonus exports generated using menu option **4 – Export Report**.

The file `cli_session_view_and_export.txt` is a captured CLI session demonstrating menu options **5 → 3 → 4** on the food-delivery sample.

---

## How the Samples Were Generated

The build environment used to prepare these sample artifacts did not have network access to Hugging Face.

To exercise the actual end-to-end application pipeline, the LLM responses for the two sample scenarios were generated using **Claude (Anthropic, `claude-opus-5-5`)**.

Claude acted as the language model and answered the exact prompts generated by the application's pipeline.

The samples exercise the following components:

- Prompt construction
- JSON extraction and parsing
- Schema and semantic validation
- Cost analysis
- Budget comparison
- Recommendation generation and report assembly
- JSON, HTML, and Markdown export

**Calculation provenance:** The LLM-generated responses supplied the structured inputs and recommendations. Every numerical value in the `analysis` and `summary` sections, including total cost, budget variance, and cost breakdowns, was calculated by the project's own Python implementation.

The model used for each sample is recorded in `metadata.llm_model` in its corresponding report.

### Regenerating the Samples

Regenerating the samples using the LLM configured in your `.env` file is recommended before submission.

**1. AWS – Food Delivery Application**

```bat
python cost_optimizer.py --output-dir samples\food_delivery_aws run -i samples\food_delivery_aws\project_description.txt --export html markdown
```

**2. Azure – HR Onboarding Portal**

```bat
python cost_optimizer.py --output-dir samples\hr_portal_azure run -i samples\hr_portal_azure\project_description.txt --provider azure --export html markdown
```

Exports are saved in:

```text
<output-dir>/
    project_description.txt
    project_profile.json
    mock_billing.json
    cost_optimization_report.json
    exports/
        cost_optimization_report.html
        cost_optimization_report.md
```

Regenerating the samples may produce different billing amounts and recommendations because LLM responses can vary between runs.

---

## Output Reports

The application generates the following primary artifacts:

### `project_description.txt`

Contains the original free-form description supplied by the user.

### `project_profile.json`

Contains the structured project profile, including the project name, monthly budget, technology stack, and non-functional requirements.

### `mock_billing.json`

Contains the synthetic billing records generated from the extracted project profile.

### `cost_optimization_report.json`

Contains the consolidated analysis, including:

- Total monthly cost
- Monthly budget
- Budget variance
- Budget utilization
- Cost breakdown by service
- High-cost services
- Cost distribution by category and region
- Optimization recommendations
- Potential savings
- Overall assessment
- Metadata

### HTML and Markdown Reports

The exported reports provide readable versions of the cost analysis and recommendations, making it easier to review and share the results.

---

## Validation and Testing

The project includes automated tests covering the core pipeline and its supporting modules.

Run the complete test suite:

```bash
python -m pytest -v
```

The tests cover areas including:

- Pipeline stages
- LLM JSON extraction
- Data validation
- CLI execution
- Artifact generation
- Error handling

It is also recommended to test the LLM connection before running the pipeline:

```bash
python cost_optimizer.py check --ping
```

---

## Limitations

- **Synthetic billing:** The application generates estimated billing records. It does not directly connect to AWS, Azure, or GCP billing accounts or retrieve actual cloud invoices.
- **Estimated savings:** Potential savings are estimates based on generated billing data and recommendations. They are not guaranteed savings.
- **LLM variability:** Different LLM models or generation runs may produce different profiles, billing records, and recommendations.
- **Provider pricing:** The generated cost estimates should not be treated as official cloud-provider quotations. Actual costs depend on region, usage, pricing tiers, discounts, and deployment configuration.
- **Recommendation review:** Recommendations should be evaluated for technical feasibility, migration effort, security, and operational impact before implementation.

---

## Tools Used

The following tools assisted in the development and documentation of this project:

- **Python:** Core application development.
- **LLM APIs:** Project profile extraction, synthetic billing generation, and optimization recommendation generation.
- **Claude (Anthropic):** Used to generate the LLM responses for the included sample artifacts in an environment without Hugging Face network access.
- **ChatGPT:** Assisted with code understanding, debugging, documentation, and development guidance.
- **pytest:** Automated testing.
- **Git and GitHub:** Version control and source-code hosting.
- **Visual Studio Code:** Development environment.

AI tools were used as development assistance. The implementation, generated artifacts, validation logic, and cost calculations should be reviewed and understood by the project author.

---

## License

This project was developed as part of the OpenText pre-boarding assignment.

