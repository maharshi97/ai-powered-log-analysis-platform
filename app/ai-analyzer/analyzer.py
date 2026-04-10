"""LLM-driven root-cause analyzer.

Pulls error patterns from Elasticsearch, prompts an LLM with structured
context, and returns a typed RootCauseHypothesis. Designed to be safe to
call from a hot path: bounded token usage, retries, and a strict JSON
output contract enforced via LangChain's structured output.
"""
import json
from datetime import datetime, timezone
import structlog
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import JsonOutputParser
from tenacity import retry, stop_after_attempt, wait_exponential

from config import get_settings
from elasticsearch_client import ElasticsearchClient
from models import (
    AnomalyDetectionRequest,
    AnomalyDetectionResponse,
    RootCauseHypothesis,
)

log = structlog.get_logger()

SYSTEM_PROMPT = """You are an expert SRE assistant specializing in root cause analysis of distributed systems.
You will be given recent log error patterns from a production microservices platform.
Your job: produce a JSON object with the following exact schema and nothing else:

{{
  "summary": "<one-sentence root cause hypothesis>",
  "confidence": <float between 0.0 and 1.0>,
  "evidence": ["<bullet of supporting evidence>", ...],
  "suggested_actions": ["<actionable remediation>", ...],
  "related_services": ["<service name>", ...]
}}

Rules:
- Be specific. Cite actual error patterns, services, or metrics from the input.
- Prefer high confidence (>=0.7) only when evidence is strong; otherwise stay conservative.
- Suggested actions must be safe (no destructive ops without verification step first).
- Output strictly valid JSON. No prose, no markdown fences.
"""

USER_PROMPT = """Service scope: {service}
Lookback window: last {lookback} minutes
Total log volume: {total_logs}
Error count: {error_count}
Error rate: {error_rate:.2%}

Top error patterns (most frequent first):
{patterns_json}

Analyze the above and produce the JSON hypothesis."""


class LogAnalyzer:
    def __init__(self, es_client: ElasticsearchClient) -> None:
        self._es = es_client
        s = get_settings()
        self._llm = ChatOpenAI(
            model=s.openai_model,
            api_key=s.openai_api_key,
            temperature=s.openai_temperature,
            max_tokens=s.openai_max_tokens,
            timeout=30,
            max_retries=2,
        )
        self._parser = JsonOutputParser()
        self._prompt = ChatPromptTemplate.from_messages(
            [("system", SYSTEM_PROMPT), ("user", USER_PROMPT)]
        )
        self._chain = self._prompt | self._llm | self._parser
        self._error_threshold = s.anomaly_error_rate_threshold
        self._min_logs = s.anomaly_min_log_count

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=1, min=2, max=8))
    async def _ask_llm(
        self,
        service: str | None,
        lookback: int,
        total: int,
        errors: int,
        error_rate: float,
        patterns: list[dict],
    ) -> RootCauseHypothesis:
        raw = await self._chain.ainvoke(
            {
                "service": service or "all services",
                "lookback": lookback,
                "total_logs": total,
                "error_count": errors,
                "error_rate": error_rate,
                "patterns_json": json.dumps(patterns, indent=2),
            }
        )
        return RootCauseHypothesis(**raw)

    async def analyze(self, req: AnomalyDetectionRequest) -> AnomalyDetectionResponse:
        log.info(
            "analyze_start",
            service=req.service,
            lookback=req.lookback_minutes,
        )

        total, errors = await self._es.aggregate_error_rate(
            req.lookback_minutes, req.service
        )
        error_rate = (errors / total) if total > 0 else 0.0

        patterns: list[dict] = []
        is_anomalous = False
        hypothesis: RootCauseHypothesis | None = None

        if total >= self._min_logs and error_rate >= self._error_threshold:
            is_anomalous = True
            patterns = await self._es.top_error_patterns(
                req.lookback_minutes, req.service, top_n=5
            )
            try:
                hypothesis = await self._ask_llm(
                    req.service, req.lookback_minutes, total, errors, error_rate, patterns
                )
            except Exception as exc:  # noqa: BLE001
                log.error("llm_analysis_failed", error=str(exc))
                hypothesis = RootCauseHypothesis(
                    summary="LLM analysis unavailable; falling back to raw error pattern report.",
                    confidence=0.3,
                    evidence=[f"Top pattern: {patterns[0]['pattern']}" if patterns else "No patterns"],
                    suggested_actions=["Inspect Grafana dashboards", "Check upstream dependencies"],
                    related_services=[],
                )

        return AnomalyDetectionResponse(
            detected_at=datetime.now(timezone.utc),
            service=req.service,
            lookback_minutes=req.lookback_minutes,
            log_count=total,
            error_count=errors,
            error_rate=error_rate,
            is_anomalous=is_anomalous,
            top_error_patterns=patterns,
            hypothesis=hypothesis,
        )
