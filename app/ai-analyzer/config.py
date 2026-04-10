"""Configuration loaded from env vars (12-factor app)."""
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Service
    service_name: str = "ai-log-analyzer"
    service_version: str = "1.0.0"
    log_level: str = "INFO"
    environment: str = "dev"

    # Elasticsearch / OpenSearch
    elasticsearch_url: str = "http://elasticsearch:9200"
    elasticsearch_username: str = "elastic"
    elasticsearch_password: str = "changeme"
    elasticsearch_index_pattern: str = "logs-*"
    elasticsearch_verify_certs: bool = False

    # OpenAI / LLM
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_temperature: float = 0.1
    openai_max_tokens: int = 1500

    # Anomaly detection
    anomaly_lookback_minutes: int = 15
    anomaly_error_rate_threshold: float = 0.05
    anomaly_min_log_count: int = 50
    analysis_interval_seconds: int = 60

    # OpenTelemetry
    otlp_endpoint: str = "http://otel-collector:4317"
    otlp_insecure: bool = True

    # Prometheus
    metrics_port: int = 9090


@lru_cache
def get_settings() -> Settings:
    return Settings()
