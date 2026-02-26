# Financial Document Analyzer 📊

AI-powered financial document analysis using **CrewAI** agents with structured JSON output, evidence-based citations, and quality verification.

**Stack:** Python · FastAPI · CrewAI · OpenAI · SQLAlchemy · Celery (optional)

---

## Bugs Found & Fixes

This codebase was rebuilt from a deliberately buggy debug assignment. Here is every bug found and how it was fixed:

### `agents.py` — 4 bugs

| # | Line | Bug | Fix |
|---|------|-----|-----|
| 1 | 7 | `from crewai.agents import Agent` — wrong import path | Changed to `from crewai import Agent` |
| 2 | 12 | `llm = llm` — self-referencing undefined variable | Replaced with `ChatOpenAI` factory in `app/config.py` using env var |
| 3 | 28 | `tool=[...]` (singular keyword) — CrewAI expects `tools=` | Fixed to `tools=[...]` |
| 4 | 15-95 | All agent prompts encourage hallucination, fake URLs, and making up data | Rewrote with grounded, professional roles (Extractor, Analyst, Verifier) |

### `tools.py` — 5 bugs

| # | Line | Bug | Fix |
|---|------|-----|-----|
| 5 | 6 | `from crewai_tools import tools` — no such export | Removed; tool defined with `@tool` decorator |
| 6 | 10 | `SerperDevTool()` crashes without `SERPER_API_KEY` | Removed (not needed for core analysis) |
| 7 | 14 | `async def read_data_tool` — CrewAI tools must be sync | Made synchronous |
| 8 | 24 | `Pdf(file_path=path).load()` — `Pdf` is undefined | Replaced with `pypdf.PdfReader` in `app/pdf.py` |
| 9 | 14 | Default path `data/sample.pdf` doesn't match actual file | Tool now accepts dynamic `file_path` parameter |

### `task.py` — 1 systemic bug

| # | Lines | Bug | Fix |
|---|-------|-----|-----|
| 10 | 8-82 | All 4 task prompts encourage hallucination, fake URLs, contradictions, and made-up financial data | Complete rewrite with structured prompts requiring document-grounded JSON output with evidence |

### `main.py` — 3 bugs

| # | Line | Bug | Fix |
|---|------|-----|-----|
| 11 | 29 | Endpoint function `analyze_financial_document` name-clashes with imported task | Renamed to `analyze_document` |
| 12 | 52 | `file_path` passed to `run_crew()` but never forwarded to PDF tool | Path now wired through CrewAI task descriptions |
| 13 | 74 | `uvicorn.run(reload=True)` inside `__main__` — reload requires string import | Changed to `uvicorn.run("app.main:app", ...)` |

### `requirements.txt` — 2 bugs

| # | Issue | Fix |
|---|-------|-----|
| 14 | `pydantic==1.10.13` + `pydantic_core==2.8.0` — incompatible (v1 doesn't use pydantic_core) | Removed both pins; let crewai resolve |
| 15 | Missing `pypdf`, `python-dotenv`, `uvicorn`, `python-multipart` | Added all missing dependencies |

### `README.md` — 1 bug

| # | Line | Bug | Fix |
|---|------|-----|-----|
| 16 | 10 | `pip install -r requirement.txt` (singular) — file is `requirements.txt` | Fixed typo |

---

## Setup

### Prerequisites
- Python 3.10+
- An OpenAI API key

### Installation

```bash
# Clone / navigate to the repo
cd financial-document-analyzer-debug

# Create virtual environment
python -m venv .venv

# Activate (Windows)
.venv\Scripts\activate
# Activate (macOS/Linux)
# source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### Configuration

```bash
# Copy the example env file
cp .env.example .env

# Edit .env and add your OpenAI key
# OPENAI_API_KEY=sk-your-key-here
```

Required variables:
| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `OPENAI_API_KEY` | ✅ | — | OpenAI API key |
| `OPENAI_MODEL` | ❌ | `gpt-4o-mini` | Model name |
| `DATABASE_URL` | ❌ | `sqlite:///./analyzer.db` | DB connection string |
| `REDIS_URL` | ❌ | `redis://localhost:6379/0` | Redis for async worker |
| `SERPER_API_KEY` | ❌ | — | Serper API key (unused by default) |

---

## Run

```bash
# Start the FastAPI server
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

The server will be available at `http://localhost:8000`. Swagger docs at `http://localhost:8000/docs`.

---

## API

### `GET /health`

```bash
curl http://localhost:8000/health
```

```json
{
  "status": "healthy",
  "service": "financial-document-analyzer",
  "version": "1.0.0"
}
```

### `POST /v1/analyze`

Upload a PDF and get structured analysis.

**Parameters (multipart/form-data):**
| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `file` | File | ✅ | PDF document to analyze |
| `query` | string | ❌ | Analysis question (default: general analysis) |
| `mode` | string | ❌ | `sync` (default) or `async` |

**Sync example:**

```bash
curl -X POST http://localhost:8000/v1/analyze \
  -F "file=@data/TSLA-Q2-2025-Update.pdf" \
  -F "query=What are Tesla's key financial metrics and risks for Q2 2025?"
```

**Response (sync):**

```json
{
  "status": "completed",
  "job_id": "abc-123",
  "query": "What are Tesla's key financial metrics and risks for Q2 2025?",
  "file_processed": "TSLA-Q2-2025-Update.pdf",
  "processing_time_seconds": 45.2,
  "analysis": {
    "company": "Tesla, Inc.",
    "period": "Q2 2025",
    "summary": "Tesla reported revenue of $25.5B with improving margins...",
    "key_metrics": {
      "revenue": "$25.5B",
      "gross_margin": "18.2%",
      "operating_income": "$1.6B",
      "net_income": "$1.5B",
      "free_cash_flow": "$1.3B",
      "eps": "$0.42",
      "guidance": "Management expects continued growth in energy storage..."
    },
    "risks": [
      "Increasing competition in EV market",
      "Regulatory uncertainty"
    ],
    "opportunities": [
      "Energy storage revenue growth",
      "FSD software licensing potential"
    ],
    "recommendations": [
      "Monitor margin trajectory over next 2 quarters",
      "Evaluate energy segment as standalone value driver"
    ],
    "confidence": 0.85,
    "evidence": [
      {
        "claim": "Revenue was $25.5B",
        "snippet": "Total revenue of $25.5 billion for Q2 2025",
        "page": 1
      }
    ],
    "unsupported_claims": []
  }
}
```

**Async example:**

```bash
curl -X POST http://localhost:8000/v1/analyze \
  -F "file=@data/TSLA-Q2-2025-Update.pdf" \
  -F "query=Analyze risks" \
  -F "mode=async"
```

```json
{
  "status": "accepted",
  "job_id": "abc-123",
  "message": "Analysis job enqueued. Poll /v1/jobs/{job_id} for results."
}
```

### `GET /v1/jobs/{job_id}`

Poll async job status.

```bash
curl http://localhost:8000/v1/jobs/abc-123
```

```json
{
  "job_id": "abc-123",
  "status": "completed",
  "query": "Analyze risks",
  "filename": "TSLA-Q2-2025-Update.pdf",
  "created_at": "2025-02-25T12:00:00",
  "completed_at": "2025-02-25T12:00:45",
  "processing_time_seconds": 45.2,
  "analysis": { "..." }
}
```

---

## Async Worker (Optional)

For production workloads, use Celery + Redis for background processing.

### Setup

```bash
# Install Redis (or use Docker)
docker run -d -p 6379:6379 redis:latest

# Set REDIS_URL in .env
# REDIS_URL=redis://localhost:6379/0
```

### Start worker

```bash
celery -A app.worker worker --loglevel=info
```

Then use `mode=async` in API requests to enqueue jobs.

---

## Database (Optional)

Analysis jobs and results are stored in SQLite by default (`analyzer.db`). For Postgres:

```env
DATABASE_URL=postgresql://user:pass@localhost:5432/analyzer
```

Tables are auto-created on startup:
- `analysis_jobs` — request metadata, doc hash, status, timestamps
- `analysis_results` — JSON output, processing time

---

## Testing

```bash
# Run all tests
python -m pytest tests/ -v

# Run only PDF tests (no API key needed)
python -m pytest tests/test_pdf.py -v

# Run only API tests (mocked, no API key needed)
python -m pytest tests/test_api.py -v
```

---

## Prompting Approach

The system uses a 3-agent pipeline designed to minimize hallucination and maximize grounded analysis:

### 1. Financial Extractor
- **Goal:** Extract structured KPIs only — no opinions
- **Constraint:** Must cite page numbers; uses "Not found in document" for missing data
- **Why:** Separating extraction from interpretation prevents the analyst from inventing numbers

### 2. Financial Analyst
- **Goal:** Answer the user query using extracted data
- **Constraints:**
  - Every claim needs an evidence snippet (≤25 words, quoted from document)
  - Cannot fabricate URLs, citations, or financial data
  - Must state when information is absent
- **Why:** Evidence-anchored analysis prevents speculation while still providing actionable insights

### 3. Quality Verifier
- **Goal:** Cross-reference claims against evidence
- **Constraints:**
  - Flags unsupported claims into a separate array
  - Validates JSON schema compliance
  - Rejects fabricated content
- **Why:** Acts as a compliance layer ensuring output quality and consistency

### Output Schema
All responses follow a strict JSON schema with stable keys:
- `company`, `period`, `summary` — identification
- `key_metrics{}` — structured KPIs
- `risks[]`, `opportunities[]`, `recommendations[]` — actionable lists
- `confidence` — self-assessed data coverage (0.0–1.0)
- `evidence[]` — claim→snippet→page mappings
- `unsupported_claims[]` — transparency about gaps

---

## Project Structure

```
financial-document-analyzer-debug/
├── app/
│   ├── __init__.py          # Package init
│   ├── config.py            # Environment config + LLM factory
│   ├── pdf.py               # PDF extraction + chunking
│   ├── crew.py              # CrewAI agents, tasks, pipeline
│   ├── main.py              # FastAPI server
│   ├── db.py                # SQLAlchemy engine + sessions
│   ├── models.py            # ORM models
│   └── worker.py            # Celery async worker
├── tests/
│   ├── test_pdf.py          # PDF extraction tests
│   └── test_api.py          # API endpoint tests
├── data/
│   └── TSLA-Q2-2025-Update.pdf
├── .env.example             # Configuration template
├── requirements.txt         # Python dependencies
└── README.md                # This file
```

---

## License

MIT
