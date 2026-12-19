from __future__ import annotations

import asyncio
import random
from abc import ABC, abstractmethod
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any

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

    async def _get_response(self, url: str) -> httpx.Response:
        max_retries = max(0, self.settings.request_max_retries)

        for attempt in range(max_retries + 1):
            try:
                response = await self.client.get(url)

                if response.status_code == 429 or 500 <= response.status_code <= 599:
                    if attempt < max_retries:
                        retry_after = self._get_retry_after(response)

                        delay = (
                            retry_after
                            if retry_after is not None
                            else random.uniform(
                                0.0,
                                min(30.0, 0.5 * (2**attempt)),
                            )
                        )

                        self.logger.warning(
                            "Retrying scraper request: source=%s attempt=%s/%s status=%s",
                            self.source_name,
                            attempt + 1,
                            max_retries + 1,
                            response.status_code,
                        )

                        await asyncio.sleep(delay)
                        continue
                    else:
                        self.logger.error(
                            "Scraper request failed after retries: source=%s attempts=%s status=%s",
                            self.source_name,
                            attempt + 1,
                            response.status_code,
                        )

                response.raise_for_status()
                return response

            except httpx.TransportError as exc:
                if attempt >= max_retries:
                    self.logger.error(
                        "Scraper request failed after retries: source=%s error=%s",
                        self.source_name,
                        type(exc).__name__,
                    )
                    raise

                delay = random.uniform(
                    0.0,
                    min(30.0, 0.5 * (2**attempt)),
                )

                self.logger.warning(
                    "Retrying scraper request: source=%s attempt=%s/%s error=%s",
                    self.source_name,
                    attempt + 1,
                    max_retries + 1,
                    type(exc).__name__,
                )

                await asyncio.sleep(delay)

        raise RuntimeError("Unexpected scraper retry state")

    async def _get_text(self, url: str) -> str:
        response = await self._get_response(url)
        return response.text

    async def _get_json(self, url: str) -> Any:
        response = await self._get_response(url)
        return response.json()
