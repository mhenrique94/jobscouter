from __future__ import annotations

import asyncio
import random
from abc import ABC, abstractmethod
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import httpx

from jobscouter.core.config import Settings
from jobscouter.core.logging import get_logger
from jobscouter.schemas.job import JobPayload


class BaseScraper(ABC):
    source_name: str

    def __init__(self, client: httpx.AsyncClient, settings: Settings) -> None:
        self.client = client
        self.settings = settings
        self.logger = get_logger(f"jobscouter.scrapers.{self.source_name}")

    @abstractmethod
    async def fetch_jobs(
        self,
        limit: int | None = None,
        max_pages: int | None = None,
        keyword: str | None = None,
        checkpoint_date: datetime | None = None,
    ) -> list[JobPayload]:
        raise NotImplementedError

    @staticmethod
    def _safe_url(url: str) -> str:
        """Remove credentials, query parameters, and fragments before logging."""
        parsed = urlsplit(url)
        hostname = parsed.hostname or ""

        if ":" in hostname and not hostname.startswith("["):
            hostname = f"[{hostname}]"

        try:
            port = parsed.port
        except ValueError:
            port = None

        netloc = f"{hostname}:{port}" if port else hostname

        return urlunsplit((parsed.scheme, netloc, parsed.path, "", ""))

    def _get_retry_after(self, response: httpx.Response) -> float | None:
        retry_after = response.headers.get("Retry-After")

        if not retry_after:
            return None

        try:
            return max(0.0, float(retry_after))
        except ValueError:
            try:
                retry_date = parsedate_to_datetime(retry_after)

                if retry_date.tzinfo is None:
                    retry_date = retry_date.replace(tzinfo=UTC)

                delay = (retry_date - datetime.now(UTC)).total_seconds()

                return max(0.0, delay)
            except (TypeError, ValueError, OverflowError):
                return None

    @staticmethod
    def _backoff_delay(
        attempt: int,
        retry_after: float | None = None,
    ) -> float:
        if retry_after is not None:
            return retry_after

        return random.uniform(0.0, min(30.0, 0.5 * (2**attempt)))

    async def _get_response(self, url: str) -> httpx.Response:
        max_retries = max(0, self.settings.request_max_retries)
        total_attempts = max_retries + 1
        safe_url = self._safe_url(url)

        for attempt in range(total_attempts):
            try:
                response = await self.client.get(url)

                is_retryable = response.status_code == 429 or 500 <= response.status_code <= 599

                if is_retryable and attempt < max_retries:
                    retry_after = self._get_retry_after(response)
                    delay = self._backoff_delay(attempt, retry_after)

                    self.logger.warning(
                        "Retrying scraper request: source=%s url=%s "
                        "attempt/total_attempts=%s/%s status=%s delay=%.2fs",
                        self.source_name,
                        safe_url,
                        attempt + 1,
                        total_attempts,
                        response.status_code,
                        delay,
                    )

                    await asyncio.sleep(delay)
                    continue

                response.raise_for_status()
                return response

            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code

                if status == 429 or 500 <= status <= 599:
                    self.logger.error(
                        "Scraper request exhausted retries: source=%s url=%s "
                        "attempt/total_attempts=%s/%s status=%s",
                        self.source_name,
                        safe_url,
                        attempt + 1,
                        total_attempts,
                        status,
                    )
                else:
                    self.logger.warning(
                        "Scraper HTTP request failed: source=%s url=%s "
                        "attempt/total_attempts=%s/%s status=%s",
                        self.source_name,
                        safe_url,
                        attempt + 1,
                        total_attempts,
                        status,
                    )

                raise

            except httpx.TransportError as exc:
                request = getattr(exc, "request", None)
                detail = str(exc)

                if request is not None:
                    detail = detail.replace(
                        str(request.url),
                        self._safe_url(str(request.url)),
                    )

                if attempt >= max_retries:
                    self.logger.error(
                        "Scraper transport request exhausted retries: "
                        "source=%s url=%s attempt/total_attempts=%s/%s "
                        "error=%s detail=%s",
                        self.source_name,
                        safe_url,
                        attempt + 1,
                        total_attempts,
                        type(exc).__name__,
                        detail,
                    )
                    raise

                delay = self._backoff_delay(attempt)

                self.logger.warning(
                    "Retrying scraper request: source=%s url=%s "
                    "attempt/total_attempts=%s/%s error=%s detail=%s delay=%.2fs",
                    self.source_name,
                    safe_url,
                    attempt + 1,
                    total_attempts,
                    type(exc).__name__,
                    detail,
                    delay,
                )

                await asyncio.sleep(delay)

        raise RuntimeError("Unexpected scraper retry state")

    async def _get_text(self, url: str) -> str:
        response = await self._get_response(url)
        return response.text

    async def _get_json(self, url: str) -> Any:
        response = await self._get_response(url)
        return response.json()
