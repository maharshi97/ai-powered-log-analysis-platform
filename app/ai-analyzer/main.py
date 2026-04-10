"""FastAPI entrypoint for the AI log analyzer service.

Exposes:
  - GET  /healthz       — liveness + dependency check
  - GET  /readyz        — readiness probe
  - POST /analyze       — on-demand anomaly+root-cause analysis
  - GET  /metrics       — Prometheus scrape endpoint

Wires up OpenTelemetry instrumentation and structured JSON logging.
"""
import asyncio
import logging
from contextlib import asynccontextmanager
import structlog
from fastapi import FastAPI, HTTPException, Response
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from config import get_settings
from elasticsearch_client import ElasticsearchClient
from analyzer import LogAnalyzer
from models import (
    AnomalyDetectionRequest,
    AnomalyDetectionResponse,
    HealthResponse,
)

# Structured logging
structlog.configure(
    processors=[
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.JSONRenderer(),
    ],
    wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
)
log = structlog.get_logger()

# Prometheus metrics
ANALYSIS_REQUESTS = Counter(
    "ai_analyzer_requests_total", "Total analysis requests", ["service", "result"]
)
ANALYSIS_LATENCY = Histogram(
    "ai_analyzer_latency_seconds", "Analysis latency in seconds"
)
ANOMALIES_DETECTED = Counter(
    "ai_analyzer_anomalies_total", "Total anomalies detected", ["service"]
)
LLM_TOKENS = Counter("ai_analyzer_llm_tokens_total", "Approximate LLM tokens consumed")


def _setup_tracing() -> None:
    s = get_settings()
    resource = Resource.create({"service.name": s.service_name, "service.version": s.service_version})
    provider = TracerProvider(resource=resource)
    exporter = OTLPSpanExporter(endpoint=s.otlp_endpoint, insecure=s.otlp_insecure)
    provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)


@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info("startup", service=get_settings().service_name)
    app.state.es = ElasticsearchClient()
    app.state.analyzer = LogAnalyzer(app.state.es)
    yield
    log.info("shutdown")
    await app.state.es.close()


_setup_tracing()
app = FastAPI(
    title="AI Log Analyzer",
    version=get_settings().service_version,
    lifespan=lifespan,
)
FastAPIInstrumentor.instrument_app(app)


@app.get("/healthz", response_model=HealthResponse)
async def healthz() -> HealthResponse:
    es_ok = await app.state.es.ping()
    openai_ok = bool(get_settings().openai_api_key)
    status = "healthy" if es_ok and openai_ok else "degraded"
    return HealthResponse(
        status=status,
        elasticsearch=es_ok,
        openai=openai_ok,
        version=get_settings().service_version,
    )


@app.get("/readyz")
async def readyz() -> dict:
    es_ok = await app.state.es.ping()
    if not es_ok:
        raise HTTPException(status_code=503, detail="elasticsearch unreachable")
    return {"ready": True}


@app.post("/analyze", response_model=AnomalyDetectionResponse)
async def analyze(req: AnomalyDetectionRequest) -> AnomalyDetectionResponse:
    label = req.service or "all"
    with ANALYSIS_LATENCY.time():
        try:
            result = await app.state.analyzer.analyze(req)
        except Exception as exc:  # noqa: BLE001
            ANALYSIS_REQUESTS.labels(service=label, result="error").inc()
            log.error("analyze_failed", error=str(exc))
            raise HTTPException(status_code=500, detail=str(exc))

    ANALYSIS_REQUESTS.labels(service=label, result="ok").inc()
    if result.is_anomalous:
        ANOMALIES_DETECTED.labels(service=label).inc()
    if result.hypothesis:
        # Rough token accounting: 1 token ~= 4 chars of evidence + actions
        approx = sum(len(s) for s in result.hypothesis.evidence + result.hypothesis.suggested_actions) // 4
        LLM_TOKENS.inc(approx)

    return result


@app.get("/metrics")
async def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/")
async def root() -> dict:
    return {
        "service": get_settings().service_name,
        "version": get_settings().service_version,
        "endpoints": ["/healthz", "/readyz", "/analyze", "/metrics"],
    }
