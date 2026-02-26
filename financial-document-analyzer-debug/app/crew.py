"""
CrewAI orchestration — Agents, Tasks, and the analysis pipeline.

Fixes from original agents.py / task.py:
- `from crewai import Agent` (not `crewai.agents`)
- `tools=` (plural list, not `tool=`)
- Real LLM from config factory (not `llm = llm`)
- Professional, grounded prompts replacing hallucination-inducing ones
- Strict JSON output schema with evidence citations
"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, Optional

from crewai import Agent, Crew, Process, Task
from crewai.tools import tool

from app.config import get_llm
from app.pdf import extract_text, chunk_text

logger = logging.getLogger(__name__)

# ════════════════════════════════════════════════════════════════════════════
# Tool — PDF reader (sync, decorated with @tool for CrewAI)
# ════════════════════════════════════════════════════════════════════════════

@tool("read_financial_document")
def read_financial_document(file_path: str) -> str:
    """Read and extract text from a financial PDF document.

    Args:
        file_path: Path to the PDF file to read.

    Returns:
        The full extracted text of the financial document.
    """
    text = extract_text(file_path)
    if not text.strip():
        return "ERROR: No text could be extracted from the PDF."
    # Truncate if extremely long to fit context window
    max_chars = 60_000
    if len(text) > max_chars:
        text = text[:max_chars] + "\n\n[...document truncated for context limit...]"
    return text


# ════════════════════════════════════════════════════════════════════════════
# JSON output schema (shared across tasks)
# ════════════════════════════════════════════════════════════════════════════

OUTPUT_SCHEMA = """\
{
  "company": "<company name>",
  "period": "<reporting period, e.g. Q2 2025>",
  "summary": "<2-3 sentence executive summary>",
  "key_metrics": {
    "revenue": "<value or 'Not found in document'>",
    "gross_margin": "<value or 'Not found in document'>",
    "operating_income": "<value or 'Not found in document'>",
    "net_income": "<value or 'Not found in document'>",
    "free_cash_flow": "<value or 'Not found in document'>",
    "eps": "<value or 'Not found in document'>",
    "guidance": "<forward guidance or 'Not found in document'>"
  },
  "risks": ["<risk 1>", "..."],
  "opportunities": ["<opportunity 1>", "..."],
  "recommendations": ["<recommendation 1>", "..."],
  "confidence": <0.0 to 1.0>,
  "evidence": [
    {"claim": "<claim text>", "snippet": "<≤25 word quote from document>", "page": <N>}
  ],
  "unsupported_claims": ["<claim without evidence>"]
}"""


# ════════════════════════════════════════════════════════════════════════════
# Agent & Task factories (created per-request so file_path can vary)
# ════════════════════════════════════════════════════════════════════════════

def build_crew(file_path: str, query: str) -> Crew:
    """Build and return a Crew configured for the given PDF and query."""
    llm = get_llm()

    # ── Agent 1: Financial Extractor ───────────────────────────────────────
    extractor = Agent(
        role="Financial Data Extractor",
        goal=(
            "Extract structured financial KPIs from the uploaded document. "
            "Report ONLY data explicitly stated in the document. "
            "For any metric not found, write 'Not found in document'."
        ),
        verbose=True,
        memory=True,
        backstory=(
            "You are a meticulous financial data analyst with 10 years of experience "
            "reading SEC filings, earnings reports, and investor updates. "
            "You never speculate — you only report numbers and statements that appear "
            "verbatim or can be directly computed from the document. "
            "You always cite the page number where you found each data point."
        ),
        tools=[read_financial_document],
        llm=llm,
        max_iter=3,
        allow_delegation=False,
    )

    # ── Agent 2: Financial Analyst ─────────────────────────────────────────
    analyst = Agent(
        role="Senior Financial Analyst",
        goal=(
            "Answer the user's query based on the extracted financial data. "
            "Ground every claim in evidence from the document. "
            "Provide risks, opportunities, and actionable recommendations. "
            "If information is missing, state so explicitly — never fabricate data."
        ),
        verbose=True,
        memory=True,
        backstory=(
            "You are a CFA charterholder with 15 years at a top-tier investment bank. "
            "You provide clear, balanced analysis grounded in data. "
            "You distinguish between facts from the document and your professional interpretation. "
            "You never make up financial figures, URLs, or research citations."
        ),
        tools=[read_financial_document],
        llm=llm,
        max_iter=3,
        allow_delegation=False,
    )

    # ── Agent 3: Quality Verifier ──────────────────────────────────────────
    verifier = Agent(
        role="Quality Assurance Verifier",
        goal=(
            "Review the analyst's output and verify that every claim has supporting "
            "evidence from the document. Flag any unsupported claims. "
            "Ensure the output follows the required JSON schema exactly."
        ),
        verbose=True,
        memory=True,
        backstory=(
            "You are a compliance and quality assurance specialist. "
            "You cross-reference every claim against the source document. "
            "You reject speculation and require evidence for each statement. "
            "You ensure output is valid JSON matching the required schema."
        ),
        tools=[read_financial_document],
        llm=llm,
        max_iter=3,
        allow_delegation=False,
    )

    # ── Task 1: Extract KPIs ──────────────────────────────────────────────
    task_extract = Task(
        description=(
            f"Read the financial document at: {file_path}\n\n"
            "Extract the following KPIs (use 'Not found in document' if absent):\n"
            "- Revenue / Total Sales\n"
            "- Gross Margin (% and absolute)\n"
            "- Operating Income / EBIT\n"
            "- Net Income\n"
            "- Free Cash Flow\n"
            "- Earnings Per Share (EPS)\n"
            "- Forward Guidance or Outlook\n\n"
            "Also extract:\n"
            "- Key risks mentioned\n"
            "- Growth opportunities mentioned\n"
            "- Company name and reporting period\n\n"
            "For each data point, note the page number where it was found.\n"
            "Output your findings as structured text with clear labels."
        ),
        expected_output=(
            "A structured extraction of all financial KPIs with page references. "
            "No opinions, no speculation — only data from the document."
        ),
        agent=extractor,
        tools=[read_financial_document],
    )

    # ── Task 2: Analyze & Answer Query ────────────────────────────────────
    task_analyze = Task(
        description=(
            f"User query: {query}\n\n"
            "Using the extracted financial data from the previous task, "
            "provide a comprehensive analysis that answers the user's query.\n\n"
            "Rules:\n"
            "1. Ground every claim in evidence from the document.\n"
            "2. For each claim, include a short evidence snippet (≤25 words) "
            "   quoted from the document.\n"
            "3. If the document does not contain information to answer part of "
            "   the query, explicitly state: 'Not found in document.'\n"
            "4. Provide actionable recommendations based on the data.\n"
            "5. Rate your overall confidence (0.0-1.0) based on data availability.\n"
            "6. Do NOT fabricate URLs, research papers, or financial data.\n\n"
            f"Format your response as valid JSON matching this schema:\n{OUTPUT_SCHEMA}"
        ),
        expected_output=(
            "A valid JSON object matching the schema above, with all fields populated "
            "based on document evidence. Every claim must have a corresponding entry "
            "in the evidence array."
        ),
        agent=analyst,
        tools=[read_financial_document],
    )

    # ── Task 3: Verify Quality ────────────────────────────────────────────
    task_verify = Task(
        description=(
            "Review the JSON analysis from the previous task.\n\n"
            "Verification checklist:\n"
            "1. Is the output valid JSON matching the required schema?\n"
            "2. Does every claim in 'summary', 'risks', 'opportunities', and "
            "   'recommendations' have a corresponding entry in 'evidence'?\n"
            "3. Are evidence snippets actual quotes from the document (≤25 words)?\n"
            "4. Are there any fabricated URLs, figures, or citations?\n"
            "5. Is 'Not found in document' used where data is genuinely absent?\n\n"
            "If you find unsupported claims, list them in the "
            "'unsupported_claims' array.\n"
            "Fix any schema violations and return the corrected final JSON.\n\n"
            f"Required output schema:\n{OUTPUT_SCHEMA}"
        ),
        expected_output=(
            "The final, verified JSON object matching the required schema. "
            "All unsupported claims moved to 'unsupported_claims'. "
            "Output ONLY the JSON — no markdown fences, no extra text."
        ),
        agent=verifier,
        tools=[read_financial_document],
    )

    # ── Crew Assembly ─────────────────────────────────────────────────────
    crew = Crew(
        agents=[extractor, analyst, verifier],
        tasks=[task_extract, task_analyze, task_verify],
        process=Process.sequential,
        verbose=True,
    )

    return crew


def run_analysis(file_path: str, query: str) -> Dict[str, Any]:
    """Run the full analysis pipeline and return parsed JSON result.

    Args:
        file_path: Path to the uploaded PDF.
        query: User's analysis query.

    Returns:
        Dict with the structured analysis result.
    """
    crew = build_crew(file_path, query)
    result = crew.kickoff()

    # Try to parse the crew output as JSON
    raw = str(result)

    # Strip markdown code fences if present
    if "```json" in raw:
        raw = raw.split("```json", 1)[1]
        raw = raw.split("```", 1)[0]
    elif "```" in raw:
        raw = raw.split("```", 1)[1]
        raw = raw.split("```", 1)[0]

    try:
        parsed = json.loads(raw.strip())
    except json.JSONDecodeError:
        logger.warning("Crew output was not valid JSON; wrapping raw output.")
        parsed = {
            "company": "Unknown",
            "period": "Unknown",
            "summary": raw.strip()[:500],
            "key_metrics": {},
            "risks": [],
            "opportunities": [],
            "recommendations": [],
            "confidence": 0.0,
            "evidence": [],
            "unsupported_claims": ["Output was not valid JSON — raw text returned."],
            "_raw_output": raw.strip(),
        }

    return parsed
