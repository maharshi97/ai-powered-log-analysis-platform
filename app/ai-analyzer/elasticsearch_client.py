"""Thin Elasticsearch/OpenSearch client wrapper.

Handles connection pooling, retries on transient failures, and provides
the queries the analyzer needs (recent logs, error aggregations, top patterns).
"""
from datetime import datetime, timedelta, timezone
from typing import Any
import structlog
from elasticsearch import AsyncElasticsearch, ConnectionError, TransportError
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from config import get_settings

log = structlog.get_logger()


class ElasticsearchClient:
    def __init__(self) -> None:
        s = get_settings()
        self._client = AsyncElasticsearch(
            hosts=[s.elasticsearch_url],
            basic_auth=(s.elasticsearch_username, s.elasticsearch_password),
            verify_certs=s.elasticsearch_verify_certs,
            request_timeout=15,
            max_retries=3,
            retry_on_timeout=True,
        )
        self._index_pattern = s.elasticsearch_index_pattern

    async def close(self) -> None:
        await self._client.close()

    async def ping(self) -> bool:
        try:
            return await self._client.ping()
        except (ConnectionError, TransportError) as exc:
            log.warning("elasticsearch_ping_failed", error=str(exc))
            return False

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=8),
        retry=retry_if_exception_type((ConnectionError, TransportError)),
    )
    async def fetch_recent_logs(
        self,
        lookback_minutes: int,
        service: str | None = None,
        size: int = 500,
    ) -> list[dict[str, Any]]:
        """Pull recent logs from the indexed log streams."""
        now = datetime.now(timezone.utc)
        start = now - timedelta(minutes=lookback_minutes)

        must_clauses: list[dict] = [
            {"range": {"@timestamp": {"gte": start.isoformat(), "lte": now.isoformat()}}}
        ]
        if service:
            must_clauses.append({"term": {"service.keyword": service}})

        body = {
            "size": size,
            "sort": [{"@timestamp": "desc"}],
            "query": {"bool": {"must": must_clauses}},
        }

        resp = await self._client.search(index=self._index_pattern, body=body)
        return [hit["_source"] for hit in resp["hits"]["hits"]]

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=8),
        retry=retry_if_exception_type((ConnectionError, TransportError)),
    )
    async def aggregate_error_rate(
        self, lookback_minutes: int, service: str | None = None
    ) -> tuple[int, int]:
        """Return (total_logs, error_logs) over the lookback window."""
        now = datetime.now(timezone.utc)
        start = now - timedelta(minutes=lookback_minutes)

        base_filter: list[dict] = [
            {"range": {"@timestamp": {"gte": start.isoformat(), "lte": now.isoformat()}}}
        ]
        if service:
            base_filter.append({"term": {"service.keyword": service}})

        body = {
            "size": 0,
            "query": {"bool": {"filter": base_filter}},
            "aggs": {
                "errors": {
                    "filter": {"terms": {"level.keyword": ["ERROR", "FATAL", "CRITICAL"]}}
                }
            },
        }
        resp = await self._client.search(index=self._index_pattern, body=body)
        total = resp["hits"]["total"]["value"]
        errors = resp["aggregations"]["errors"]["doc_count"]
        return total, errors

    async def top_error_patterns(
        self, lookback_minutes: int, service: str | None = None, top_n: int = 5
    ) -> list[dict[str, Any]]:
        """Group error logs by message fingerprint to surface the loudest patterns."""
        now = datetime.now(timezone.utc)
        start = now - timedelta(minutes=lookback_minutes)

        base_filter: list[dict] = [
            {"range": {"@timestamp": {"gte": start.isoformat(), "lte": now.isoformat()}}},
            {"terms": {"level.keyword": ["ERROR", "FATAL", "CRITICAL"]}},
        ]
        if service:
            base_filter.append({"term": {"service.keyword": service}})

        body = {
            "size": 0,
            "query": {"bool": {"filter": base_filter}},
            "aggs": {
                "patterns": {
                    "terms": {
                        "field": "message.keyword",
                        "size": top_n,
                        "order": {"_count": "desc"},
                    },
                    "aggs": {
                        "services": {"terms": {"field": "service.keyword", "size": 5}}
                    },
                }
            },
        }
        resp = await self._client.search(index=self._index_pattern, body=body)
        buckets = resp["aggregations"]["patterns"]["buckets"]
        return [
            {
                "pattern": b["key"],
                "count": b["doc_count"],
                "services": [s["key"] for s in b["services"]["buckets"]],
            }
            for b in buckets
        ]
