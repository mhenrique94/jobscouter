from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from jobscouter.api.deps import get_session
from jobscouter.api.routes.jobs import router
from jobscouter.db.models import Job, JobStatus


def _build_app(engine: Engine) -> FastAPI:
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")

    def _override_get_session() -> Iterator[Session]:
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = _override_get_session
    return app


def _seed_jobs(engine: Engine, total: int = 55) -> None:
    now = datetime.now(UTC)
    with Session(engine) as session:
        for index in range(1, total + 1):
            created_at = now + timedelta(minutes=index)
            status = JobStatus.analyzed if index % 2 == 0 else JobStatus.pending
            ai_score = 8 if status is JobStatus.analyzed else None
            session.add(
                Job(
                    title=f"Job {index}",
                    company="Acme",
                    url=f"https://example.com/jobs/{index}",
                    source="remoteok",
                    description_raw="descricao",
                    status=status,
                    ai_score=ai_score,
                    created_at=created_at,
                    first_seen_at=created_at,
                    last_seen_at=created_at,
                    updated_at=created_at,
                )
            )
        session.commit()


def _seed_custom_jobs(engine: Engine) -> None:
    now = datetime.now(UTC)
    fixtures = [
        {
            "title": "Analyzed High Recent",
            "status": JobStatus.analyzed,
            "ai_score": 9,
            "source": "remoteok",
            "created_offset_minutes": 6,
        },
        {
            "title": "Analyzed High Older",
            "status": JobStatus.analyzed,
            "ai_score": 9,
            "source": "remotar",
            "created_offset_minutes": 4,
        },
        {
            "title": "Analyzed Low",
            "status": JobStatus.analyzed,
            "ai_score": 4,
            "source": "remoteok",
            "created_offset_minutes": 5,
        },
        {
            "title": "Ready For AI",
            "status": JobStatus.ready_for_ai,
            "ai_score": None,
            "source": "remotar",
            "created_offset_minutes": 7,
        },
        {
            "title": "Pending Review",
            "status": JobStatus.pending,
            "ai_score": None,
            "source": "remoteok",
            "created_offset_minutes": 8,
        },
        {
            "title": "Discarded Candidate",
            "status": JobStatus.discarded,
            "ai_score": 2,
            "source": "remotar",
            "created_offset_minutes": 9,
        },
    ]

    with Session(engine) as session:
        for index, fixture in enumerate(fixtures, start=1):
            created_at = now + timedelta(minutes=fixture["created_offset_minutes"])
            session.add(
                Job(
                    title=fixture["title"],
                    company="Acme",
                    url=f"https://example.com/custom/{index}",
                    source=fixture["source"],
                    description_raw="descricao",
                    status=fixture["status"],
                    ai_score=fixture["ai_score"],
                    created_at=created_at,
                    first_seen_at=created_at,
                    last_seen_at=created_at,
                    updated_at=created_at,
                )
            )
        session.commit()


@pytest.fixture
def engine() -> Iterator[Engine]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def client(engine: Engine) -> Iterator[TestClient]:
    with TestClient(_build_app(engine)) as client:
        yield client


@pytest.fixture
def custom_jobs_client(engine: Engine, client: TestClient) -> TestClient:
    _seed_custom_jobs(engine)
    return client


@pytest.fixture
def source_jobs_client(engine: Engine, custom_jobs_client: TestClient) -> TestClient:
    with Session(engine) as session:
        session.add(
            Job(
                title="Other Source Job",
                company="Acme",
                url="https://example.com/other/1",
                source="strasse",
                created_at=datetime(2000, 1, 1, tzinfo=UTC),
            )
        )
        session.commit()
    return custom_jobs_client


def test_list_jobs_returns_paginated_response(client: TestClient, engine: Engine) -> None:
    _seed_jobs(engine)

    response = client.get("/api/v1/jobs", params={"page": 2, "size": 20})

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 55
    assert payload["page"] == 2
    assert payload["size"] == 20
    assert len(payload["items"]) == 20
    assert payload["items"][0]["title"] == "Job 14"


def test_list_jobs_applies_filters_with_pagination(client: TestClient, engine: Engine) -> None:
    _seed_jobs(engine)

    response = client.get(
        "/api/v1/jobs",
        params={"status": "analyzed", "min_score": 8, "page": 1, "size": 10},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 27
    assert payload["page"] == 1
    assert payload["size"] == 10
    assert len(payload["items"]) == 10
    assert all(item["status"] == "analyzed" for item in payload["items"])
    assert all(item["ai_score"] >= 8 for item in payload["items"])


def test_list_jobs_supports_multiple_status_filters(custom_jobs_client: TestClient) -> None:
    response = custom_jobs_client.get(
        "/api/v1/jobs?status=analyzed&status=ready_for_ai&page=1&size=10"
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 4
    assert [item["title"] for item in payload["items"]] == [
        "Analyzed High Recent",
        "Analyzed High Older",
        "Analyzed Low",
        "Ready For AI",
    ]


def test_list_jobs_supports_score_range_and_excluded_status(custom_jobs_client: TestClient) -> None:
    response = custom_jobs_client.get(
        "/api/v1/jobs",
        params={
            "min_score": 0,
            "max_score": 6,
            "exclude_status": "discarded",
            "page": 1,
            "size": 10,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 1
    assert [item["title"] for item in payload["items"]] == ["Analyzed Low"]


def test_list_jobs_orders_by_score_then_created_at_desc(custom_jobs_client: TestClient) -> None:
    response = custom_jobs_client.get("/api/v1/jobs", params={"page": 1, "size": 10})

    assert response.status_code == 200
    payload = response.json()
    assert [item["title"] for item in payload["items"]] == [
        "Analyzed High Recent",
        "Analyzed High Older",
        "Analyzed Low",
        "Discarded Candidate",
        "Pending Review",
        "Ready For AI",
    ]


def test_list_jobs_rejects_invalid_status(client: TestClient) -> None:

    response = client.get("/api/v1/jobs", params=[("status", "invalid")])

    assert response.status_code == 422
    assert "Invalid status 'invalid'" in response.json()["detail"]


def test_list_jobs_rejects_invalid_excluded_status(client: TestClient) -> None:

    response = client.get("/api/v1/jobs", params=[("exclude_status", "invalid")])

    assert response.status_code == 422
    assert "Invalid exclude_status 'invalid'" in response.json()["detail"]


def test_list_jobs_rejects_invalid_score_range(client: TestClient) -> None:

    response = client.get("/api/v1/jobs", params={"min_score": 8, "max_score": 6})

    assert response.status_code == 422
    assert "min_score cannot be greater than max_score" in response.json()["detail"]


def test_list_jobs_validates_page_and_size(client: TestClient) -> None:

    page_response = client.get("/api/v1/jobs", params={"page": 0})
    assert page_response.status_code == 422

    size_low_response = client.get("/api/v1/jobs", params={"size": 0})
    assert size_low_response.status_code == 422

    size_high_response = client.get("/api/v1/jobs", params={"size": 101})
    assert size_high_response.status_code == 422


REMOTEOK_JOBS = [
    ("Analyzed High Recent", "remoteok"),
    ("Analyzed Low", "remoteok"),
    ("Pending Review", "remoteok"),
]
REMOTEOK_AND_REMOTAR_JOBS = [
    ("Analyzed High Recent", "remoteok"),
    ("Analyzed High Older", "remotar"),
    ("Analyzed Low", "remoteok"),
    ("Discarded Candidate", "remotar"),
    ("Pending Review", "remoteok"),
    ("Ready For AI", "remotar"),
]
OTHER_SOURCE_JOB = ("Other Source Job", "strasse")
ALL_SOURCE_JOBS = [*REMOTEOK_AND_REMOTAR_JOBS, OTHER_SOURCE_JOB]


@pytest.mark.parametrize(
    ("params", "expected_total", "expected_jobs"),
    [
        pytest.param({"source": "remoteok"}, 3, REMOTEOK_JOBS, id="single-source"),
        pytest.param({"source": "REMOTEOK"}, 3, REMOTEOK_JOBS, id="uppercase-source"),
        pytest.param({"source": " RemoteOK "}, 3, REMOTEOK_JOBS, id="surrounding-whitespace"),
        pytest.param({"source": "STRAẞE"}, 1, [OTHER_SOURCE_JOB], id="unicode-casefold"),
        pytest.param({"source": "unknown"}, 0, [], id="unknown-source"),
        pytest.param(
            {"source": "remoteok", "status": "analyzed"},
            2,
            [("Analyzed High Recent", "remoteok"), ("Analyzed Low", "remoteok")],
            id="with-status",
        ),
        pytest.param(
            {"source": "remoteok", "min_score": 8},
            1,
            [("Analyzed High Recent", "remoteok")],
            id="with-min-score",
        ),
        pytest.param(
            {"source": ["remoteok", "remotar"]},
            6,
            REMOTEOK_AND_REMOTAR_JOBS,
            id="multiple-sources",
        ),
        pytest.param(
            {"source": "remoteok", "page": 2, "size": 2},
            3,
            [("Pending Review", "remoteok")],
            id="filtered-pagination",
        ),
        pytest.param({"source": ""}, 7, ALL_SOURCE_JOBS, id="empty-source"),
        pytest.param({"source": "   "}, 7, ALL_SOURCE_JOBS, id="whitespace-only-source"),
        pytest.param(
            {"source": ["", "remoteok", "   "]}, 3, REMOTEOK_JOBS, id="blank-and-valid-sources"
        ),
    ],
)
def test_list_jobs_filters_by_source(
    source_jobs_client: TestClient,
    params: dict[str, str | int | list[str]],
    expected_total: int,
    expected_jobs: list[tuple[str, str]],
) -> None:
    response = source_jobs_client.get("/api/v1/jobs", params=params)

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == expected_total
    assert payload["page"] == params.get("page", 1)
    assert payload["size"] == params.get("size", 50)
    assert [(item["title"], item["source"]) for item in payload["items"]] == expected_jobs
