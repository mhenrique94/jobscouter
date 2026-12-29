from __future__ import annotations

import logging
from datetime import datetime

import httpx
import pytest

from jobscouter.core.config import Settings
from jobscouter.schemas.job import JobPayload
from jobscouter.scrapers.base import BaseScraper


class DummyScraper(BaseScraper):
    source_name = "test"

    async def fetch_jobs(
        self,
        limit: int | None = None,
        max_pages: int | None = None,
        keyword: str | None = None,
        checkpoint_date: datetime | None = None,
    ) -> list[JobPayload]:
        return []


def make_settings(retries: int = 3) -> Settings:
    return Settings(
        database_url="sqlite://",
        log_level="INFO",
        request_timeout=20,
        remoteok_api_url="https://remoteok.com/api",
        remotar_base_url="https://remotar.com.br",
        remotar_api_url="https://api.remotar.com.br",
        user_agent="test-agent",
        gemini_api_key="",
        gemini_model="gemini-1.5-flash-latest",
        gemini_retry_delay_seconds=1.5,
        request_max_retries=retries,
    )


@pytest.mark.asyncio
async def test_retries_after_server_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    attempts = 0

    async def fake_sleep(delay: float) -> None:
        pass

    monkeypatch.setattr("jobscouter.scrapers.base.asyncio.sleep", fake_sleep)

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1

        if attempts == 1:
            return httpx.Response(500)

        return httpx.Response(200, text="Success")

    transport = httpx.MockTransport(handler)

    async with httpx.AsyncClient(transport=transport) as client:
        scraper = DummyScraper(client, make_settings())
        result = await scraper._get_text("https://example.com")

    assert result == "Success"
    assert attempts == 2


@pytest.mark.asyncio
async def test_retries_after_429_and_respects_retry_after(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    attempts = 0
    delays: list[float] = []

    async def fake_sleep(delay: float) -> None:
        delays.append(delay)

    monkeypatch.setattr("jobscouter.scrapers.base.asyncio.sleep", fake_sleep)

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1

        if attempts == 1:
            return httpx.Response(429, headers={"Retry-After": "2"})

        return httpx.Response(200, json={"message": "Success"})

    transport = httpx.MockTransport(handler)

    async with httpx.AsyncClient(transport=transport) as client:
        scraper = DummyScraper(client, make_settings())
        result = await scraper._get_json("https://example.com")

    assert result == {"message": "Success"}
    assert attempts == 2
    assert delays == [2.0]


@pytest.mark.asyncio
async def test_retries_after_network_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    attempts = 0

    async def fake_sleep(delay: float) -> None:
        pass

    monkeypatch.setattr("jobscouter.scrapers.base.asyncio.sleep", fake_sleep)

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1

        if attempts == 1:
            raise httpx.ConnectError("Connection failed", request=request)

        return httpx.Response(200, text="Connected")

    transport = httpx.MockTransport(handler)

    async with httpx.AsyncClient(transport=transport) as client:
        scraper = DummyScraper(client, make_settings())
        result = await scraper._get_text("https://example.com")

    assert result == "Connected"
    assert attempts == 2


@pytest.mark.asyncio
async def test_raises_after_all_retries_are_exhausted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    attempts = 0

    async def fake_sleep(delay: float) -> None:
        pass

    monkeypatch.setattr("jobscouter.scrapers.base.asyncio.sleep", fake_sleep)

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(503)

    transport = httpx.MockTransport(handler)

    async with httpx.AsyncClient(transport=transport) as client:
        scraper = DummyScraper(client, make_settings(retries=2))

        with pytest.raises(httpx.HTTPStatusError):
            await scraper._get_text("https://example.com")

    assert attempts == 3


@pytest.mark.asyncio
async def test_does_not_retry_permanent_404() -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)

    async with httpx.AsyncClient(transport=transport) as client:
        scraper = DummyScraper(client, make_settings())

        with pytest.raises(httpx.HTTPStatusError):
            await scraper._get_text("https://example.com")

    assert attempts == 1


@pytest.mark.asyncio
async def test_logs_permanent_http_error_without_query_parameters(
    caplog: pytest.LogCaptureFixture,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    url = "https://example.com/jobs?api_key=super-secret"

    async with httpx.AsyncClient(transport=transport) as client:
        scraper = DummyScraper(client, make_settings())

        with caplog.at_level(logging.WARNING):
            with pytest.raises(httpx.HTTPStatusError):
                await scraper._get_text(url)

    assert "source=test" in caplog.text
    assert "url=https://example.com/jobs" in caplog.text
    assert "status=404" in caplog.text
    assert "super-secret" not in caplog.text


@pytest.mark.asyncio
async def test_logs_exhausted_transport_error_without_query_parameters(
    caplog: pytest.LogCaptureFixture,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection failed", request=request)

    transport = httpx.MockTransport(handler)
    url = "https://example.com/jobs?api_key=super-secret"

    async with httpx.AsyncClient(transport=transport) as client:
        scraper = DummyScraper(client, make_settings(retries=0))

        with caplog.at_level(logging.ERROR):
            with pytest.raises(httpx.ConnectError):
                await scraper._get_text(url)

    assert "source=test" in caplog.text
    assert "url=https://example.com/jobs" in caplog.text
    assert "ConnectError" in caplog.text
    assert "Connection failed" in caplog.text
    assert "super-secret" not in caplog.text
