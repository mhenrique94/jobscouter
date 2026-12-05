from __future__ import annotations

from datetime import UTC, datetime, timedelta

from jobscouter.core.task_registry import TaskRegistry


def _age_task(registry: TaskRegistry, task_id: str, seconds: int) -> None:
    registry._tasks[task_id].ended_at = datetime.now(UTC) - timedelta(seconds=seconds)


def test_finish_evicts_finished_tasks_older_than_retention() -> None:
    registry = TaskRegistry()
    old_id = registry.start("ingest")
    registry.finish(old_id)
    _age_task(registry, old_id, 31)

    current_id = registry.start("analyze")
    registry.finish(current_id)

    ids = [task["id"] for task in registry.snapshot()]
    assert old_id not in ids
    assert current_id in ids


def test_finish_keeps_running_tasks_visible() -> None:
    registry = TaskRegistry()
    running_id = registry.start("cleanup")
    finished_id = registry.start("ingest")
    registry.finish(finished_id)
    _age_task(registry, finished_id, 31)

    another_id = registry.start("analyze")
    registry.finish(another_id)

    ids = [task["id"] for task in registry.snapshot()]
    assert running_id in ids
    assert finished_id not in ids
