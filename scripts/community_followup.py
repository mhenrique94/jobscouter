#!/usr/bin/env python3
"""Rotina de acompanhamento de PRs e issues usando GitHub Actions."""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Literal

LABEL_WAITING_AUTHOR = "waiting-author"
LABEL_WAITING_MAINTAINER = "waiting-maintainer"
LABEL_WAITING_ASSIGNEE = "waiting-assignee"
LABEL_DO_NOT_CLOSE = "do-not-close"
REQUIRED_LABELS = frozenset(
    {
        LABEL_WAITING_AUTHOR,
        LABEL_WAITING_MAINTAINER,
        LABEL_WAITING_ASSIGNEE,
        LABEL_DO_NOT_CLOSE,
    }
)

REASON_REVIEW = "review"
REASON_RE_REVIEW = "re_review"
REASON_MERGE = "merge"
REASON_WORKFLOW_APPROVAL = "workflow_approval"

DEFAULT_MAINTAINERS = ("mhenrique94",)
BOOTSTRAP_MAINTAINER_ASSOCIATIONS = frozenset({"OWNER", "MEMBER", "COLLABORATOR"})
SUCCESSFUL_CHECK_CONCLUSIONS = frozenset({"SUCCESS", "NEUTRAL", "SKIPPED"})

LOGGER = logging.getLogger("community_followup")


class GitHubError(RuntimeError):
    """Erro seguro (sem token) ao falar com a API do GitHub."""


class ConfigError(RuntimeError):
    """Configuração ou pré-requisito inválido."""


class GraphQLError(GitHubError):
    """Resposta GraphQL com errors."""


class RateLimitError(GitHubError):
    """Rate limit sem condição viável de continuar."""


class ApiError(GitHubError):
    """Erro HTTP ou de transporte da API."""


class UnexpectedPayloadError(GitHubError):
    """Payload inesperado em uma leitura da API."""


ItemKind = Literal["pr", "issue"]
ActionKind = Literal["comment", "add_label", "remove_label", "close_pr", "unassign"]


@dataclass(frozen=True)
class Action:
    kind: ActionKind
    origin: str
    item: ItemKind
    number: int
    body: str | None = None
    label: str | None = None
    assignee: str | None = None


def _comment_action(origin: str, item: ItemKind, number: int, body: str) -> Action:
    return Action(kind="comment", origin=origin, item=item, number=number, body=body)


def _label_action(
    kind: Literal["add_label", "remove_label"],
    origin: str,
    item: ItemKind,
    number: int,
    label: str,
) -> Action:
    return Action(kind=kind, origin=origin, item=item, number=number, label=label)


def _unassign_action(origin: str, number: int, assignee: str) -> Action:
    return Action(
        kind="unassign",
        origin=origin,
        item="issue",
        number=number,
        assignee=assignee,
    )


def _close_pr_action(origin: str, number: int) -> Action:
    return Action(kind="close_pr", origin=origin, item="pr", number=number)


@dataclass(frozen=True)
class LabelEvent:
    label: str
    labeled_at: datetime
    actor: str


@dataclass(frozen=True)
class Review:
    id: int
    author: str
    author_association: str
    state: str
    submitted_at: datetime | None
    commit_id: str | None
    body: str


@dataclass(frozen=True)
class Comment:
    author: str
    author_association: str
    body: str
    created_at: datetime


@dataclass(frozen=True)
class WorkflowRun:
    id: int
    status: str
    created_at: datetime


@dataclass(frozen=True)
class LinkedIssue:
    number: int
    state: str
    assignees: tuple[str, ...]
    labels: tuple[str, ...]
    other_open_prs: tuple[int, ...]
    comments: tuple[Comment, ...] = ()


@dataclass(frozen=True)
class PullRequestSnapshot:
    number: int
    url: str
    author: str
    is_draft: bool
    head_sha: str
    base_ref: str
    created_at: datetime
    ready_for_review_at: datetime | None
    body: str
    review_decision: str | None
    merge_state_status: str
    labels: dict[str, LabelEvent | None]
    reviews: tuple[Review, ...]
    comments: tuple[Comment, ...]
    review_comments: tuple[Comment, ...]
    linked_issues: tuple[LinkedIssue, ...]
    workflow_runs: tuple[WorkflowRun, ...]
    last_force_push_at: datetime | None
    required_checks_green: bool | None
    required_checks_completed_at: datetime | None


@dataclass(frozen=True)
class AssignmentEvent:
    assignee: str
    assigned_at: datetime


@dataclass(frozen=True)
class LinkedPR:
    number: int
    author: str
    state: str
    is_draft: bool
    created_at: datetime


@dataclass(frozen=True)
class IssueSnapshot:
    number: int
    url: str
    labels: dict[str, LabelEvent | None]
    assignees: tuple[str, ...]
    assignment_events: tuple[AssignmentEvent, ...]
    comments: tuple[Comment, ...]
    linked_prs: tuple[LinkedPR, ...]


@dataclass
class RunSummary:
    dry_run: bool
    prs_scanned: int = 0
    issues_scanned: int = 0
    planned_actions: int = 0
    applied_actions: int = 0
    failures: list[str] = field(default_factory=list)

    def render_markdown(self) -> str:
        lines = [
            "## Community follow-up",
            "",
            f"- Modo: {'dry_run' if self.dry_run else 'real'}",
            f"- PRs analisados: {self.prs_scanned}",
            f"- Issues analisadas: {self.issues_scanned}",
            f"- Ações planejadas: {self.planned_actions}",
            f"- Ações aplicadas: {self.applied_actions}",
            f"- Falhas parciais: {len(self.failures)}",
        ]
        if self.failures:
            lines.append("")
            lines.append("### Falhas")
            lines.extend(f"- {failure}" for failure in self.failures)
        return "\n".join(lines) + "\n"


@dataclass(frozen=True)
class Config:
    token: str
    owner: str
    repo: str
    maintainers: tuple[str, ...]


@dataclass(frozen=True)
class Marker:
    kind: str
    key: str
    stage: str
    timestamp: datetime


MARKER_RE = re.compile(
    r"<!-- community-followup:"
    r"(?P<kind>[a-z0-9_-]+):"
    r"(?P<key>[^:\s]+):"
    r"(?P<stage>[a-z0-9_-]+):"
    r"(?P<timestamp>\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z) -->"
)
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
GITHUB_LOGIN_RE = re.compile(r"^[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*$")


def normalize_maintainers(value: str | None) -> tuple[str, ...]:
    if value is None:
        return DEFAULT_MAINTAINERS
    tokens = []
    for raw in re.split(r"[,\s]+", value.strip()):
        if not raw:
            continue
        token = raw[1:] if raw.startswith("@") else raw
        token = token.strip()
        if not token:
            continue
        if len(token) > 39 or GITHUB_LOGIN_RE.fullmatch(token) is None:
            raise ConfigError(f"MAINTAINERS contém login inválido: {token}")
        tokens.append(token)
    if not tokens:
        return DEFAULT_MAINTAINERS
    seen: set[str] = set()
    result: list[str] = []
    for token in tokens:
        key = token.casefold()
        if key not in seen:
            seen.add(key)
            result.append(token)
    return tuple(result)


def load_config(env: Mapping[str, str] | None = None) -> Config:
    values = os.environ if env is None else env
    token = (values.get("GITHUB_TOKEN") or "").strip()
    if not token:
        raise ConfigError("GITHUB_TOKEN ausente.")
    repository = (values.get("GITHUB_REPOSITORY") or "").strip()
    if not repository or not REPO_RE.match(repository):
        raise ConfigError("GITHUB_REPOSITORY ausente ou inválido (esperado owner/repo).")
    owner, repo = repository.split("/", 1)
    maintainers = normalize_maintainers(values.get("MAINTAINERS"))
    return Config(token=token, owner=owner, repo=repo, maintainers=maintainers)


def validate_required_labels(existing: set[str]) -> None:
    missing = sorted(REQUIRED_LABELS - set(existing))
    if missing:
        raise ConfigError(f"Labels obrigatórias ausentes: {', '.join(missing)}")


def is_bot(login: str | None) -> bool:
    if not login:
        return False
    normalized = login.casefold()
    return normalized.endswith("[bot]") or normalized == "github-actions[bot]"


def is_human_maintainer(
    login: str | None,
    author_association: str | None,
    maintainers: Sequence[str],
    excluded_login: str | None = None,
) -> bool:
    if not login or is_bot(login):
        return False
    if excluded_login and login.casefold() == excluded_login.casefold():
        return False
    if (author_association or "").upper() in BOOTSTRAP_MAINTAINER_ASSOCIATIONS:
        return True
    return login.casefold() in {item.casefold() for item in maintainers}


def to_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def format_iso(when: datetime) -> str:
    return to_utc(when).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return to_utc(parsed)


def format_marker(kind: str, key: str, stage: str, when: datetime) -> str:
    return f"<!-- community-followup:{kind}:{key}:{stage}:{format_iso(when)} -->"


def parse_markers(body: str) -> list[Marker]:
    markers: list[Marker] = []
    for match in MARKER_RE.finditer(body or ""):
        timestamp = parse_iso(match.group("timestamp"))
        if timestamp is None:
            continue
        markers.append(
            Marker(
                kind=match.group("kind"),
                key=match.group("key"),
                stage=match.group("stage"),
                timestamp=timestamp,
            )
        )
    return markers


def extract_bot_markers(comments: Iterable[Comment]) -> list[Marker]:
    markers: list[Marker] = []
    for comment in comments:
        if not is_bot(comment.author):
            continue
        markers.extend(parse_markers(comment.body))
    return markers


def format_mentions(maintainers: Sequence[str], excluded_login: str | None) -> str:
    excluded = (excluded_login or "").casefold()
    mentions = [f"@{login}" for login in maintainers if login.casefold() != excluded]
    return " ".join(mentions)


def _bilingual(marker: str, portuguese: str, english: str) -> str:
    return f"{marker}\n\n🇧🇷 Português\n\n{portuguese}\n\n---\n\n🇺🇸 English\n\n{english}"


def build_author_reminder(pr: PullRequestSnapshot, marker: str) -> str:
    mention = f"@{pr.author}" if pr.author else ""
    pt = (
        f"Olá {mention}, as revisões deste PR pediram mudanças e ele está aguardando "
        "sua ação há 7 dias. Faça os ajustes e envie um novo push ou comente para "
        "nos avisar. Se não houver atividade em 7 dias após este aviso, o PR será "
        "fechado automaticamente."
    ).strip()
    en = (
        f"Hi {mention}, this PR has requested changes and has been waiting for your "
        "action for 7 days. Please address the feedback and push or comment to let us "
        "know. If there is no activity within 7 days of this reminder, the PR will be "
        "closed automatically."
    ).strip()
    return _bilingual(marker, pt, en)


def build_author_behind_reminder(pr: PullRequestSnapshot, marker: str) -> str:
    mention = f"@{pr.author}" if pr.author else ""
    pt = (
        f"Olá {mention}, este PR está aprovado, mas a branch está atrás da base "
        "(BEHIND). Atualize a branch com a base para permitir o merge. Este lembrete "
        "não fecha o PR automaticamente."
    ).strip()
    en = (
        f"Hi {mention}, this PR is approved but the branch is behind the base branch "
        "(BEHIND). Update the branch from the base so it can be merged. This reminder "
        "does not close the PR automatically."
    ).strip()
    return _bilingual(marker, pt, en)


def build_author_closing(pr: PullRequestSnapshot, marker: str) -> str:
    mention = f"@{pr.author}" if pr.author else ""
    pt = (
        f"Olá {mention}, fechamos este PR por inatividade após o aviso. Obrigado "
        "pela contribuição! Se quiser retomar, reabra o PR ou abra uma nova discussão."
    ).strip()
    en = (
        f"Hi {mention}, we closed this PR due to inactivity after the reminder. "
        "Thanks for your contribution! If you want to continue, reopen the PR or "
        "start a new discussion."
    ).strip()
    return _bilingual(marker, pt, en)


def build_maintainer_reminder(
    pr: PullRequestSnapshot,
    reasons: Sequence[str],
    mentions: Sequence[str],
    marker: str,
    run_ids: Sequence[int],
) -> str:
    mention_text = " ".join(mentions).strip()
    reason_labels = {
        REASON_REVIEW: ("revisão pendente", "pending review"),
        REASON_RE_REVIEW: ("re-revisão após novo push", "re-review after new push"),
        REASON_MERGE: ("pronto para merge", "ready to merge"),
        REASON_WORKFLOW_APPROVAL: (
            "workflow aguardando aprovação",
            "workflow awaiting approval",
        ),
    }
    ordered = sorted(reasons)
    pt_reasons = "; ".join(
        f"{reason} ({reason_labels.get(reason, (reason, reason))[0]})" for reason in ordered
    )
    en_reasons = "; ".join(
        f"{reason} ({reason_labels.get(reason, (reason, reason))[1]})" for reason in ordered
    )
    run_links = " ".join(
        f"{pr.url.rsplit('/pull/', 1)[0]}/actions/runs/{run_id}" for run_id in run_ids
    )
    pt_lines = [f"Este PR está aguardando ação de mantenedor(a): {pt_reasons}."]
    en_lines = [f"This PR is waiting for maintainer action: {en_reasons}."]
    if run_links:
        pt_lines.append(f"Workflow: {run_links}")
        en_lines.append(f"Workflow run: {run_links}")
    pt_lines.append(f"PR: {pr.url}")
    en_lines.append(f"PR: {pr.url}")
    pt = "\n\n".join(pt_lines)
    en = "\n\n".join(en_lines)
    if mention_text:
        pt = f"{mention_text}\n\n{pt}"
        en = f"{mention_text}\n\n{en}"
    return _bilingual(marker, pt, en)


def build_linked_issue_release(pr_number: int, marker: str) -> str:
    pt = (
        f"O PR #{pr_number} foi fechado por inatividade e a issue voltou a ficar "
        "livre. Ela permanece aberta para quem quiser assumir."
    )
    en = (
        f"PR #{pr_number} was closed due to inactivity and this issue is free again. "
        "It remains open for anyone to pick up."
    )
    return _bilingual(marker, pt, en)


def build_assignee_warning(issue: IssueSnapshot, assignee: str, marker: str) -> str:
    pt = (
        f"Olá @{assignee}, esta issue está atribuída a você sem progresso há 5 dias. "
        "Comente um andamento ou abra um PR vinculado. Sem progresso em 2 dias após "
        "este aviso, a atribuição será removida e a issue voltará a ficar livre."
    )
    en = (
        f"Hi @{assignee}, this issue has been assigned to you with no progress for "
        "5 days. Please comment an update or open a linked PR. Without progress "
        "within 2 days of this warning, the assignment will be removed and the issue "
        "will be free again."
    )
    return _bilingual(marker, pt, en)


def build_assignee_release(issue: IssueSnapshot, assignee: str, marker: str) -> str:
    pt = (
        f"Olá @{assignee}, removemos sua atribuição desta issue por inatividade. "
        "Ela continua aberta e voltou a ficar livre para outra pessoa."
    )
    en = (
        f"Hi @{assignee}, we removed your assignment from this issue due to "
        "inactivity. It remains open and is free for someone else to pick up."
    )
    return _bilingual(marker, pt, en)


# --- Decisão pura: PRs ---


@dataclass(frozen=True)
class _ActiveReviewState:
    active_changes: tuple[Review, ...]
    active_approvals: tuple[Review, ...]
    active_changes_review: Review | None
    review_decision: str


def _active_review_state(pr: PullRequestSnapshot) -> _ActiveReviewState:
    latest_by_reviewer: dict[str, Review] = {}
    for review in pr.reviews:
        if is_bot(review.author) or review.submitted_at is None:
            continue
        state = (review.state or "").upper()
        if state not in {"APPROVED", "CHANGES_REQUESTED"}:
            continue
        key = review.author.casefold()
        current = latest_by_reviewer.get(key)
        if current is None or (
            review.submitted_at,
            review.id,
        ) > (current.submitted_at, current.id):  # type: ignore[arg-type]
            latest_by_reviewer[key] = review

    active_changes = sorted(
        (
            review
            for review in latest_by_reviewer.values()
            if review.state.upper() == "CHANGES_REQUESTED"
        ),
        key=lambda review: (review.submitted_at, review.id),  # type: ignore[arg-type,return-value]
    )
    active_approvals = sorted(
        (review for review in latest_by_reviewer.values() if review.state.upper() == "APPROVED"),
        key=lambda review: (review.submitted_at, review.id),  # type: ignore[arg-type,return-value]
    )
    active_changes_review = active_changes[-1] if active_changes else None

    declared = (pr.review_decision or "").strip().upper()
    if declared:
        effective_decision = declared
    elif active_changes:
        effective_decision = "CHANGES_REQUESTED"
    elif active_approvals:
        effective_decision = "APPROVED"
    else:
        effective_decision = "REVIEW_REQUIRED"

    return _ActiveReviewState(
        active_changes=tuple(active_changes),
        active_approvals=tuple(active_approvals),
        active_changes_review=active_changes_review,
        review_decision=effective_decision,
    )


def _find_marker(
    comments: Iterable[Comment],
    kind: str,
    key: str | None = None,
    stage: str | None = None,
    after: datetime | None = None,
) -> datetime | None:
    timestamps = [
        marker.timestamp
        for marker in extract_bot_markers(comments)
        if marker.kind == kind
        and (key is None or marker.key.casefold() == key.casefold())
        and (stage is None or marker.stage == stage)
        and (after is None or marker.timestamp > after)
    ]
    return max(timestamps) if timestamps else None


def _author_activity_after(pr: PullRequestSnapshot, review: Review) -> bool:
    if review.commit_id is not None and pr.head_sha != review.commit_id:
        return True
    submitted_at = review.submitted_at
    if submitted_at is None:
        return False
    author = pr.author.casefold()
    for comment in (*pr.comments, *pr.review_comments):
        if is_bot(comment.author):
            continue
        if comment.author.casefold() == author and comment.created_at > submitted_at:
            return True
    return False


def _has_maintainer_comment_after(
    pr: PullRequestSnapshot,
    maintainers: Sequence[str],
    after: datetime,
) -> bool:
    for comment in (*pr.comments, *pr.review_comments):
        if comment.created_at > after and is_human_maintainer(
            comment.author,
            comment.author_association,
            maintainers,
            pr.author,
        ):
            return True
    for review in pr.reviews:
        if review.submitted_at is None or review.submitted_at <= after:
            continue
        if (review.state or "").upper() in {"PENDING", "DISMISSED"}:
            continue
        if not (review.body or "").strip():
            continue
        if is_human_maintainer(
            review.author,
            review.author_association,
            maintainers,
            pr.author,
        ):
            return True
    return False


def _effective_label_fallback(event: LabelEvent | None, threshold: datetime) -> datetime | None:
    if event is None or not event.actor:
        return None
    if is_bot(event.actor):
        return None
    if event.labeled_at < threshold:
        return None
    return event.labeled_at


def _close_waiting_author_actions(
    pr: PullRequestSnapshot,
    origin: str,
    now: datetime,
    *,
    has_label: bool,
    comment_body: str | None,
) -> list[Action]:
    actions: list[Action] = []
    if comment_body is not None:
        actions.append(_comment_action(origin, "pr", pr.number, comment_body))
    actions.extend(_linked_issue_release_actions(pr, now))
    if has_label:
        actions.append(_label_action("remove_label", origin, "pr", pr.number, LABEL_WAITING_AUTHOR))
    actions.append(_close_pr_action(origin, pr.number))
    return actions


def _decide_waiting_author(
    pr: PullRequestSnapshot,
    state: _ActiveReviewState,
    maintainers: Sequence[str],
    now: datetime,
) -> list[Action]:
    actions: list[Action] = []
    origin = f"pr:{pr.number}"
    has_label = LABEL_WAITING_AUTHOR in pr.labels
    label_event = pr.labels.get(LABEL_WAITING_AUTHOR)

    review = state.active_changes_review
    if review is not None and review.commit_id is not None:
        cycle_key = str(review.id)
        start = review.submitted_at
        assert start is not None
        if _author_activity_after(pr, review):
            if has_label:
                actions.append(
                    _label_action("remove_label", origin, "pr", pr.number, LABEL_WAITING_AUTHOR)
                )
            return actions

        closed_marker = _find_marker(pr.comments, "pr-author", cycle_key, "closed")
        if closed_marker is not None:
            return _close_waiting_author_actions(
                pr, origin, now, has_label=has_label, comment_body=None
            )

        reminded_at = _find_marker(pr.comments, "pr-author", cycle_key, "reminded")
        if reminded_at is None:
            reminded_at = _effective_label_fallback(label_event, start + timedelta(days=7))

        if reminded_at is not None:
            if _has_maintainer_comment_after(pr, maintainers, reminded_at):
                if not has_label:
                    actions.append(
                        _label_action("add_label", origin, "pr", pr.number, LABEL_WAITING_AUTHOR)
                    )
                return actions
            if now >= reminded_at + timedelta(days=7):
                marker = format_marker("pr-author", cycle_key, "closed", now)
                return _close_waiting_author_actions(
                    pr,
                    origin,
                    now,
                    has_label=has_label,
                    comment_body=build_author_closing(pr, marker),
                )
            if not has_label:
                actions.append(
                    _label_action("add_label", origin, "pr", pr.number, LABEL_WAITING_AUTHOR)
                )
            return actions

        if now >= start + timedelta(days=7):
            marker = format_marker("pr-author", cycle_key, "reminded", now)
            actions.append(
                _comment_action(origin, "pr", pr.number, build_author_reminder(pr, marker))
            )
            if not has_label:
                actions.append(
                    _label_action("add_label", origin, "pr", pr.number, LABEL_WAITING_AUTHOR)
                )
        return actions

    if review is not None and review.commit_id is None:
        if has_label:
            actions.append(
                _label_action("remove_label", origin, "pr", pr.number, LABEL_WAITING_AUTHOR)
            )
        return actions

    if state.review_decision == "APPROVED" and pr.merge_state_status == "BEHIND":
        cycle_key = f"behind-{pr.head_sha}"
        approval_times = [
            review.submitted_at
            for review in state.active_approvals
            if review.submitted_at is not None
        ]
        if approval_times:
            start = max(approval_times)
        else:
            start = pr.ready_for_review_at or pr.created_at
        reminded_at = _find_marker(pr.comments, "pr-author", cycle_key, "reminded")
        if reminded_at is None:
            reminded_at = _effective_label_fallback(label_event, start + timedelta(days=7))
        if reminded_at is None and now >= start + timedelta(days=7):
            marker = format_marker("pr-author", cycle_key, "reminded", now)
            actions.append(
                _comment_action(origin, "pr", pr.number, build_author_behind_reminder(pr, marker))
            )
            if not has_label:
                actions.append(
                    _label_action("add_label", origin, "pr", pr.number, LABEL_WAITING_AUTHOR)
                )
        elif reminded_at is not None and not has_label:
            actions.append(
                _label_action("add_label", origin, "pr", pr.number, LABEL_WAITING_AUTHOR)
            )
        return actions

    if has_label:
        actions.append(_label_action("remove_label", origin, "pr", pr.number, LABEL_WAITING_AUTHOR))
    return actions


def _linked_issue_release_actions(pr: PullRequestSnapshot, now: datetime) -> list[Action]:
    actions: list[Action] = []
    origin = f"pr:{pr.number}"
    author = pr.author.casefold()
    for issue in pr.linked_issues:
        if (issue.state or "").upper() != "OPEN":
            continue
        if LABEL_DO_NOT_CLOSE in issue.labels:
            continue
        if issue.other_open_prs:
            continue
        if not any(login.casefold() == author for login in issue.assignees):
            continue
        released_at = _find_marker(
            issue.comments,
            "linked-issue-release",
            str(pr.number),
            "released",
        )
        if released_at is None:
            marker = format_marker("linked-issue-release", str(pr.number), "released", now)
            actions.append(
                _comment_action(
                    origin, "issue", issue.number, build_linked_issue_release(pr.number, marker)
                )
            )
        actions.append(_unassign_action(origin, issue.number, pr.author))
    return actions


def _latest_author_comment_time(pr: PullRequestSnapshot) -> datetime | None:
    author = pr.author.casefold()
    times = [
        comment.created_at
        for comment in (*pr.comments, *pr.review_comments)
        if not is_bot(comment.author) and comment.author.casefold() == author
    ]
    return max(times) if times else None


def _latest_submitted_review_time(pr: PullRequestSnapshot) -> datetime | None:
    times = [
        review.submitted_at
        for review in pr.reviews
        if review.submitted_at is not None and not is_bot(review.author)
    ]
    return max(times) if times else None


def _review_reason_anchor(pr: PullRequestSnapshot) -> datetime:
    candidates = [
        _latest_author_comment_time(pr),
        _latest_submitted_review_time(pr),
        pr.required_checks_completed_at,
        pr.last_force_push_at,
    ]
    present = [item for item in candidates if item is not None]
    if present:
        return max(present)
    return pr.ready_for_review_at or pr.created_at


def _re_review_anchor(pr: PullRequestSnapshot, review: Review) -> datetime:
    submitted = review.submitted_at or pr.created_at
    author = pr.author.casefold()
    timestamps = [
        comment.created_at
        for comment in (*pr.comments, *pr.review_comments)
        if not is_bot(comment.author)
        and comment.author.casefold() == author
        and comment.created_at > submitted
    ]
    if pr.last_force_push_at is not None and pr.last_force_push_at > submitted:
        timestamps.append(pr.last_force_push_at)
    if timestamps:
        return max(timestamps)
    return submitted


def _merge_reason_anchor(pr: PullRequestSnapshot, state: _ActiveReviewState) -> datetime:
    candidates = [
        review.submitted_at for review in state.active_approvals if review.submitted_at is not None
    ]
    if pr.required_checks_completed_at is not None:
        candidates.append(pr.required_checks_completed_at)
    if candidates:
        return max(candidates)
    return pr.ready_for_review_at or pr.created_at


def _action_required_runs(pr: PullRequestSnapshot) -> list[WorkflowRun]:
    return sorted(
        (run for run in pr.workflow_runs if run.status == "action_required"),
        key=lambda run: (run.created_at, run.id),
    )


def _decide_waiting_maintainer(
    pr: PullRequestSnapshot,
    state: _ActiveReviewState,
    maintainers: Sequence[str],
    now: datetime,
) -> list[Action]:
    origin = f"pr:{pr.number}"
    has_label = LABEL_WAITING_MAINTAINER in pr.labels
    label_event = pr.labels.get(LABEL_WAITING_MAINTAINER)
    reasons: list[str] = []
    anchors: list[datetime] = []

    if (
        not pr.is_draft
        and state.review_decision == "REVIEW_REQUIRED"
        and pr.required_checks_green is True
    ):
        reasons.append(REASON_REVIEW)
        anchors.append(_review_reason_anchor(pr))

    active_changes = state.active_changes_review
    if active_changes is not None and _author_activity_after(pr, active_changes):
        reasons.append(REASON_RE_REVIEW)
        anchors.append(_re_review_anchor(pr, active_changes))

    if state.review_decision == "APPROVED" and pr.merge_state_status == "CLEAN":
        reasons.append(REASON_MERGE)
        anchors.append(_merge_reason_anchor(pr, state))

    action_required = _action_required_runs(pr)
    if action_required:
        reasons.append(REASON_WORKFLOW_APPROVAL)
        anchors.append(min(run.created_at for run in action_required))

    if not reasons:
        if has_label:
            return [
                _label_action("remove_label", origin, "pr", pr.number, LABEL_WAITING_MAINTAINER)
            ]
        return []

    clock_start = max(anchors)
    sorted_reasons = sorted(reasons)
    digest = hashlib.sha256(
        f"{pr.head_sha}|{','.join(sorted_reasons)}|{format_iso(clock_start)}".encode()
    ).hexdigest()[:12]

    first_at = _find_marker(pr.comments, "pr-maintainer", digest, "first")
    if first_at is None:
        first_at = _effective_label_fallback(label_event, clock_start + timedelta(days=2))
    second_at = _find_marker(pr.comments, "pr-maintainer", digest, "second")
    weekly_at = _find_marker(pr.comments, "pr-maintainer", digest, "weekly")

    stage: str | None = None
    if first_at is None:
        if now >= clock_start + timedelta(days=2):
            stage = "first"
    else:
        later = [item for item in (second_at, weekly_at) if item is not None]
        if not later:
            if now >= first_at + timedelta(days=3):
                stage = "second"
        else:
            last_reminder = max(later)
            if now >= last_reminder + timedelta(days=7):
                stage = "weekly"

    actions: list[Action] = []
    if stage is not None:
        marker = format_marker("pr-maintainer", digest, stage, now)
        mention_text = format_mentions(maintainers, pr.author)
        mentions = tuple(mention_text.split()) if mention_text else ()
        body = build_maintainer_reminder(
            pr,
            reasons=sorted_reasons,
            mentions=mentions,
            marker=marker,
            run_ids=tuple(run.id for run in action_required),
        )
        actions.append(_comment_action(origin, "pr", pr.number, body))
        if not has_label:
            actions.append(
                _label_action("add_label", origin, "pr", pr.number, LABEL_WAITING_MAINTAINER)
            )
    elif first_at is not None and not has_label:
        actions.append(
            _label_action("add_label", origin, "pr", pr.number, LABEL_WAITING_MAINTAINER)
        )
    return actions


_KIND_ORDER: dict[str, int] = {
    "comment": 0,
    "add_label": 1,
    "remove_label": 1,
    "unassign": 2,
    "close_pr": 3,
}


def _order_actions(actions: Sequence[Action]) -> list[Action]:
    return sorted(actions, key=lambda action: _KIND_ORDER[action.kind])


def decide_pr_actions(
    pr: PullRequestSnapshot,
    maintainers: Sequence[str],
    now: datetime,
) -> list[Action]:
    if LABEL_DO_NOT_CLOSE in pr.labels:
        return []
    state = _active_review_state(pr)
    actions = _decide_waiting_author(pr, state, maintainers, now)
    actions.extend(_decide_waiting_maintainer(pr, state, maintainers, now))
    return _order_actions(actions)


# --- Decisão pura: issues ---


def _assignment_anchor(issue: IssueSnapshot, assignee: str) -> datetime | None:
    key = assignee.casefold()
    assignment_times = [
        event.assigned_at for event in issue.assignment_events if event.assignee.casefold() == key
    ]
    if not assignment_times:
        return None
    assigned_at = max(assignment_times)
    progress_times = [
        comment.created_at
        for comment in issue.comments
        if not is_bot(comment.author)
        and comment.author.casefold() == key
        and comment.created_at > assigned_at
    ]
    if progress_times:
        return max(assigned_at, max(progress_times))
    return assigned_at


def _has_open_linked_pr(issue: IssueSnapshot, assignee: str) -> bool:
    key = assignee.casefold()
    return any(
        (linked.state or "").upper() == "OPEN" and linked.author.casefold() == key
        for linked in issue.linked_prs
    )


def _has_maintainer_issue_comment_after(
    issue: IssueSnapshot,
    assignee: str,
    maintainers: Sequence[str],
    after: datetime,
) -> bool:
    return any(
        comment.created_at > after
        and is_human_maintainer(
            comment.author,
            comment.author_association,
            maintainers,
            assignee,
        )
        for comment in issue.comments
    )


def decide_issue_actions(
    issue: IssueSnapshot,
    now: datetime,
    maintainers: Sequence[str] = (),
) -> list[Action]:
    if LABEL_DO_NOT_CLOSE in issue.labels:
        return []

    origin = f"issue:{issue.number}"
    has_label = LABEL_WAITING_ASSIGNEE in issue.labels
    label_event = issue.labels.get(LABEL_WAITING_ASSIGNEE)
    actions: list[Action] = []
    any_active = False

    seen_assignees: set[str] = set()
    for assignee in issue.assignees:
        key = assignee.casefold()
        if key in seen_assignees:
            continue
        seen_assignees.add(key)
        if is_bot(assignee):
            continue
        anchor = _assignment_anchor(issue, assignee)
        if anchor is None:
            continue
        if _has_open_linked_pr(issue, assignee):
            continue

        warned_at = _find_marker(
            issue.comments,
            "waiting-assignee",
            assignee,
            "warned",
            after=anchor,
        )
        if warned_at is None:
            fallback = _effective_label_fallback(label_event, anchor + timedelta(days=5))
            if fallback is not None:
                warned_at = fallback
        unassigned_at = _find_marker(
            issue.comments,
            "waiting-assignee",
            assignee,
            "unassigned",
            after=anchor,
        )

        if unassigned_at is not None:
            actions.append(_unassign_action(origin, issue.number, assignee))
            continue

        if warned_at is not None:
            if _has_maintainer_issue_comment_after(issue, assignee, maintainers, warned_at):
                any_active = True
                continue
            if now >= warned_at + timedelta(days=2):
                marker = format_marker("waiting-assignee", assignee, "unassigned", now)
                actions.append(
                    _comment_action(
                        origin,
                        "issue",
                        issue.number,
                        build_assignee_release(issue, assignee, marker),
                    )
                )
                actions.append(_unassign_action(origin, issue.number, assignee))
                continue
            any_active = True
            continue

        if now >= anchor + timedelta(days=5):
            marker = format_marker("waiting-assignee", assignee, "warned", now)
            actions.append(
                _comment_action(
                    origin,
                    "issue",
                    issue.number,
                    build_assignee_warning(issue, assignee, marker),
                )
            )
            any_active = True

    if any_active and not has_label:
        actions.append(
            _label_action("add_label", origin, "issue", issue.number, LABEL_WAITING_ASSIGNEE)
        )
    elif not any_active and has_label:
        actions.append(
            _label_action("remove_label", origin, "issue", issue.number, LABEL_WAITING_ASSIGNEE)
        )
    return _order_actions(actions)


# --- Cliente GitHub ---

MAX_RETRY_AFTER_SECONDS = 60
DEFAULT_TIMEOUT_SECONDS = 30


@dataclass(frozen=True)
class HttpResponse:
    status: int
    headers: Mapping[str, str]
    body: bytes


def _redact_text(text: str, token: str | None = None) -> str:
    sanitized = text
    if token:
        sanitized = sanitized.replace(token, "***")
    return re.sub(r"gh[pousr]_[A-Za-z0-9_]+", "***", sanitized)


def _format_graphql_errors(errors: object) -> str:
    if not isinstance(errors, list):
        return str(errors)
    return "; ".join(
        str(error.get("message", error)) if isinstance(error, dict) else str(error)
        for error in errors
    )


def _default_transport(
    method: str,
    url: str,
    headers: Mapping[str, str],
    body: bytes | None,
    timeout: float,
) -> HttpResponse:
    request = urllib.request.Request(url, data=body, headers=dict(headers), method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return HttpResponse(
                status=response.status,
                headers=dict(response.headers.items()),
                body=response.read(),
            )
    except urllib.error.HTTPError as exc:
        payload = b""
        try:
            payload = exc.read()
        except Exception:  # pragma: no cover - resposta sem corpo
            payload = b""
        return HttpResponse(
            status=exc.code,
            headers=dict(exc.headers.items()) if exc.headers else {},
            body=payload,
        )


class GitHubClient:
    def __init__(
        self,
        token: str,
        owner: str,
        repo: str,
        *,
        transport=None,
        sleep_fn=None,
        max_attempts: int = 3,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        base_url: str = "https://api.github.com",
    ) -> None:
        self._token = token
        self.owner = owner
        self.repo = repo
        self._transport = transport or _default_transport
        self._sleep = sleep_fn or time.sleep
        self._max_attempts = max_attempts
        self._timeout = timeout
        self._base_url = base_url.rstrip("/")

    def __repr__(self) -> str:
        return f"GitHubClient(owner={self.owner!r}, repo={self.repo!r})"

    def _sanitize(self, text: str) -> str:
        return _redact_text(text, self._token)

    def _headers(self, *, has_body: bool) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self._token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "jobscouter-community-followup",
        }
        if has_body:
            headers["Content-Type"] = "application/json"
        return headers

    def _url(self, path: str, params: Mapping[str, object] | None = None) -> str:
        if not path.startswith("/"):
            path = "/" + path
        url = f"{self._base_url}{path}"
        if params:
            query = urllib.parse.urlencode(
                {key: value for key, value in params.items() if value is not None},
                doseq=True,
            )
            url = f"{url}?{query}"
        return url

    def _parse_body(self, body: bytes, method: str, path: str):
        if not body:
            return None
        try:
            return json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ApiError(self._sanitize(f"Resposta JSON inválida em {method} {path}.")) from None

    @staticmethod
    def _parse_retry_after(value: str | None) -> float | None:
        if value is None:
            return None
        try:
            return float(value)
        except ValueError:
            return None

    def _send(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, object] | None = None,
        json_body: object | None = None,
        retry_transient: bool = True,
        graphql: bool = False,
        allow_graphql_errors: bool = False,
    ):
        url = self._url(path, params)
        data = json.dumps(json_body).encode("utf-8") if json_body is not None else None
        headers = self._headers(has_body=data is not None)
        last_error: GitHubError | None = None

        for attempt in range(1, self._max_attempts + 1):
            try:
                result = self._transport(method, url, headers, data, self._timeout)
            except Exception as exc:
                last_error = ApiError(
                    self._sanitize(f"Falha de transporte em {method} {path}: {exc}")
                )
                if not retry_transient or attempt >= self._max_attempts:
                    raise last_error from None
                self._sleep(2 ** (attempt - 1))
                continue

            status = result.status
            response_headers = {key.lower(): value for key, value in result.headers.items()}
            if 200 <= status < 300:
                payload = self._parse_body(result.body, method, path)
                if graphql:
                    if not isinstance(payload, dict):
                        raise GraphQLError(self._sanitize(f"Resposta GraphQL inválida em {path}."))
                    errors = payload.get("errors")
                    if errors:
                        messages = _format_graphql_errors(errors)
                        if not allow_graphql_errors:
                            raise GraphQLError(
                                self._sanitize(f"GraphQL errors em {path}: {messages}")
                            )
                        return payload
                    if allow_graphql_errors:
                        return payload
                    return payload.get("data")
                return payload

            retry_after_raw = response_headers.get("retry-after")
            remaining = response_headers.get("x-ratelimit-remaining")
            rate_limited = status == 429 or (
                status == 403 and (retry_after_raw is not None or remaining == "0")
            )
            if rate_limited:
                retry_after = self._parse_retry_after(retry_after_raw)
                if (
                    retry_after is not None
                    and 0 <= retry_after <= MAX_RETRY_AFTER_SECONDS
                    and attempt < self._max_attempts
                ):
                    self._sleep(retry_after)
                    continue
                raise RateLimitError(
                    self._sanitize(f"Rate limit do GitHub em {method} {path} (HTTP {status}).")
                )

            error = ApiError(self._sanitize(f"GitHub API {method} {path} retornou HTTP {status}."))
            if 500 <= status < 600:
                last_error = error
                if not retry_transient or attempt >= self._max_attempts:
                    raise error
                self._sleep(2 ** (attempt - 1))
                continue
            raise error

        raise last_error or ApiError(self._sanitize(f"Falha ao chamar {method} {path}."))

    def _graphql(self, query: str, variables: Mapping[str, object] | None = None):
        return self._send(
            "POST",
            "/graphql",
            json_body={"query": query, "variables": dict(variables or {})},
            retry_transient=True,
            graphql=True,
        )

    def _graphql_partial(
        self, query: str, variables: Mapping[str, object] | None = None
    ) -> tuple[object, list]:
        payload = self._send(
            "POST",
            "/graphql",
            json_body={"query": query, "variables": dict(variables or {})},
            retry_transient=True,
            graphql=True,
            allow_graphql_errors=True,
        )
        if not isinstance(payload, dict):
            raise GraphQLError(self._sanitize("Resposta GraphQL inválida em /graphql."))
        errors = payload.get("errors") or []
        return payload.get("data"), errors if isinstance(errors, list) else [errors]

    def _paginate(
        self,
        path: str,
        params: Mapping[str, object] | None = None,
    ) -> list:
        results: list = []
        page = 1
        while True:
            query = dict(params or {})
            query["per_page"] = 100
            query["page"] = page
            data = self._send("GET", path, params=query)
            if not isinstance(data, list):
                raise UnexpectedPayloadError(
                    self._sanitize(f"Payload inesperado ao paginar {path}: esperado lista.")
                )
            results.extend(data)
            if len(data) < 100:
                break
            page += 1
        return results

    def repo_path(self, suffix: str) -> str:
        return f"/repos/{self.owner}/{self.repo}{suffix}"

    def list_repo_labels(self) -> set[str]:
        items = self._paginate(self.repo_path("/labels"))
        labels: set[str] = set()
        for item in items:
            if isinstance(item, dict) and isinstance(item.get("name"), str):
                labels.add(item["name"])
            else:
                raise UnexpectedPayloadError("Payload inesperado em list_repo_labels.")
        return labels

    def list_open_pr_numbers(self) -> list[int]:
        items = self._paginate(self.repo_path("/pulls"), params={"state": "open"})
        numbers: list[int] = []
        for item in items:
            if isinstance(item, dict) and isinstance(item.get("number"), int):
                numbers.append(item["number"])
            else:
                raise UnexpectedPayloadError("Payload inesperado em list_open_pr_numbers.")
        return numbers

    def list_assigned_open_issue_numbers(self) -> list[int]:
        items = self._paginate(
            self.repo_path("/issues"),
            params={"state": "open", "assignee": "*"},
        )
        numbers: list[int] = []
        for item in items:
            if not isinstance(item, dict):
                raise UnexpectedPayloadError(
                    "Payload inesperado em list_assigned_open_issue_numbers."
                )
            if "pull_request" in item:
                continue
            labels = item.get("labels", [])
            if not isinstance(labels, list):
                raise UnexpectedPayloadError(
                    "Payload inesperado em list_assigned_open_issue_numbers."
                )
            label_names = {label.get("name") for label in labels if isinstance(label, dict)}
            if LABEL_DO_NOT_CLOSE in label_names:
                continue
            number = item.get("number")
            if not isinstance(number, int):
                raise UnexpectedPayloadError(
                    "Payload inesperado em list_assigned_open_issue_numbers."
                )
            numbers.append(number)
        return numbers

    def apply(self, action: Action) -> None:
        if action.kind == "comment":
            if action.body is None:
                raise ValueError("Ação comment sem body.")
            self._send(
                "POST",
                self.repo_path(f"/issues/{action.number}/comments"),
                json_body={"body": action.body},
                retry_transient=False,
            )
            return
        if action.kind == "add_label":
            if action.label is None:
                raise ValueError("Ação add_label sem label.")
            self._send(
                "POST",
                self.repo_path(f"/issues/{action.number}/labels"),
                json_body={"labels": [action.label]},
            )
            return
        if action.kind == "remove_label":
            if action.label is None:
                raise ValueError("Ação remove_label sem label.")
            quoted = urllib.parse.quote(action.label, safe="")
            self._send(
                "DELETE",
                self.repo_path(f"/issues/{action.number}/labels/{quoted}"),
            )
            return
        if action.kind == "close_pr":
            self._send(
                "PATCH",
                self.repo_path(f"/pulls/{action.number}"),
                json_body={"state": "closed"},
            )
            return
        if action.kind == "unassign":
            if action.assignee is None:
                raise ValueError("Ação unassign sem assignee.")
            quoted = urllib.parse.quote(action.assignee, safe="")
            self._send(
                "DELETE",
                self.repo_path(f"/issues/{action.number}/assignees/{quoted}"),
            )
            return
        raise ValueError(f"Tipo de ação desconhecido: {action.kind}")

    def _merge_connection_pages(
        self,
        query: str,
        base_variables: dict[str, object],
        root_field: str,
        path: tuple[str | int, ...],
        cursor_variable: str,
        root_container: dict,
    ) -> None:
        container = _lookup_path(root_container, path)
        if container is None:
            return
        if not isinstance(container, dict):
            raise UnexpectedPayloadError(f"Conexão inválida em {path[-1]}.")
        next_cursor = _connection_next_cursor(container.get("pageInfo"))
        if next_cursor is None:
            return
        nodes = container.get("nodes")
        if not isinstance(nodes, list):
            raise UnexpectedPayloadError(f"Nós inválidos ao paginar {path[-1]}.")
        seen_cursors: set[str] = set()
        while next_cursor is not None:
            if next_cursor in seen_cursors:
                raise UnexpectedPayloadError(
                    self._sanitize(f"Cursor GraphQL repetido ao paginar {path[-1]}.")
                )
            seen_cursors.add(next_cursor)
            page_data, page_errors = self._graphql_partial(
                query, {**base_variables, cursor_variable: next_cursor}
            )
            if page_errors and not _graphql_errors_only_rollup(page_errors):
                raise GraphQLError(
                    self._sanitize(
                        f"GraphQL errors em /graphql: {_format_graphql_errors(page_errors)}"
                    )
                )
            page_root = _require_repository_node(page_data, root_field)
            page_container = _lookup_path(page_root, path)
            if not isinstance(page_container, dict):
                raise UnexpectedPayloadError(f"Conexão ausente ao paginar {path[-1]}.")
            page_nodes = page_container.get("nodes")
            if not isinstance(page_nodes, list):
                raise UnexpectedPayloadError(f"Nós inválidos ao paginar {path[-1]}.")
            nodes.extend(page_nodes)
            next_cursor = _connection_next_cursor(page_container.get("pageInfo"))

    def get_pull_request(self, number: int) -> PullRequestSnapshot:
        base_variables = {"owner": self.owner, "repo": self.repo, "number": number}
        data, errors = self._graphql_partial(PR_QUERY, base_variables)
        rollup_unreadable = False
        if errors:
            message = self._sanitize(
                f"GraphQL errors em /graphql: {_format_graphql_errors(errors)}"
            )
            if not isinstance(data, dict) or not _graphql_errors_only_rollup(errors):
                raise GraphQLError(message)
            try:
                pr_data = _require_repository_node(data, "pullRequest")
            except UnexpectedPayloadError:
                raise GraphQLError(message) from None
            rollup_unreadable = True
        else:
            pr_data = _require_repository_node(data, "pullRequest")

        self._merge_connection_pages(
            PR_QUERY,
            base_variables,
            "pullRequest",
            ("labels",),
            "labelsCursor",
            pr_data,
        )
        self._merge_connection_pages(
            PR_QUERY,
            base_variables,
            "pullRequest",
            ("closingIssuesReferences",),
            "closingCursor",
            pr_data,
        )
        if not rollup_unreadable:
            self._merge_connection_pages(
                PR_QUERY,
                base_variables,
                "pullRequest",
                (
                    "commits",
                    "nodes",
                    0,
                    "commit",
                    "statusCheckRollup",
                    "contexts",
                ),
                "checksCursor",
                pr_data,
            )

        pr_number = pr_data.get("number")
        if not isinstance(pr_number, int):
            raise UnexpectedPayloadError("PR sem number válido.")
        url = _require_string(pr_data, "url")
        author = _login_of(pr_data.get("author"))
        is_draft = bool(pr_data.get("isDraft", False))
        head_sha = _require_string(pr_data, "headRefOid")
        base_ref = _require_string(pr_data, "baseRefName")
        created_at = _require_datetime(pr_data.get("createdAt"), "createdAt")
        body = pr_data.get("body") or ""
        if not isinstance(body, str):
            raise UnexpectedPayloadError("PR com body inválido.")
        review_decision_raw = (pr_data.get("reviewDecision") or "").strip()
        review_decision = review_decision_raw.upper() if review_decision_raw else None
        merge_state_status = str(pr_data.get("mergeStateStatus") or "UNKNOWN").upper()

        label_names = _extract_label_names(pr_data)
        labels: dict[str, LabelEvent | None] = {name: None for name in label_names}

        closing_numbers: list[int] = []
        for node in _nodes_from_connection(pr_data, "closingIssuesReferences"):
            if not isinstance(node, dict):
                raise UnexpectedPayloadError("closingIssuesReferences com nó inválido.")
            issue_number = node.get("number")
            if isinstance(issue_number, int) and issue_number not in closing_numbers:
                closing_numbers.append(issue_number)
        for match in PR_BODY_CLOSING_RE.finditer(body):
            issue_number = int(match.group(1))
            if issue_number not in closing_numbers:
                closing_numbers.append(issue_number)

        reviews_raw = self._paginate(self.repo_path(f"/pulls/{number}/reviews"))
        reviews = tuple(_parse_review(item) for item in reviews_raw)

        comments_raw = self._paginate(self.repo_path(f"/issues/{number}/comments"))
        comments = tuple(_parse_comment(item) for item in comments_raw)

        review_comments_raw = self._paginate(self.repo_path(f"/pulls/{number}/comments"))
        review_comments = tuple(_parse_comment(item) for item in review_comments_raw)

        timeline_raw = self._paginate(self.repo_path(f"/issues/{number}/timeline"))
        timeline = _parse_timeline(timeline_raw, self.owner, self.repo)
        _merge_label_events(labels, timeline.label_events)

        workflow_runs = self._collect_workflow_runs(head_sha)
        required_contexts = self._required_status_check_contexts(base_ref)
        if rollup_unreadable:
            checks_green, checks_completed_at = None, None
        else:
            checks_green, checks_completed_at = _evaluate_checks(pr_data, required_contexts)

        linked_issues: list[LinkedIssue] = []
        for issue_number in closing_numbers:
            try:
                collected = self._collect_issue_data(issue_number)
            except UnexpectedPayloadError as exc:
                LOGGER.warning(
                    "Issue vinculada #%s ignorada: %s",
                    issue_number,
                    self._sanitize(str(exc)),
                )
                continue
            other_open_prs = tuple(
                sorted(
                    {
                        linked.number
                        for linked in collected.cross_ref_prs
                        if linked.state.upper() == "OPEN" and linked.number != pr_number
                    }
                )
            )
            linked_issues.append(
                LinkedIssue(
                    number=issue_number,
                    state=collected.state,
                    assignees=collected.snapshot.assignees,
                    labels=tuple(collected.snapshot.labels.keys()),
                    other_open_prs=other_open_prs,
                    comments=collected.snapshot.comments,
                )
            )

        return PullRequestSnapshot(
            number=pr_number,
            url=url,
            author=author,
            is_draft=is_draft,
            head_sha=head_sha,
            base_ref=base_ref,
            created_at=created_at,
            ready_for_review_at=timeline.ready_for_review_at,
            body=body,
            review_decision=review_decision,
            merge_state_status=merge_state_status,
            labels=labels,
            reviews=reviews,
            comments=comments,
            review_comments=review_comments,
            linked_issues=tuple(linked_issues),
            workflow_runs=workflow_runs,
            last_force_push_at=timeline.last_force_push_at,
            required_checks_green=checks_green,
            required_checks_completed_at=checks_completed_at,
        )

    def get_issue(self, number: int) -> IssueSnapshot:
        return self._collect_issue_data(number).snapshot

    def _collect_issue_data(self, number: int) -> _CollectedIssue:
        base_variables = {"owner": self.owner, "repo": self.repo, "number": number}
        data = self._graphql(ISSUE_QUERY, base_variables)
        issue_data = _require_repository_node(data, "issue")
        self._merge_connection_pages(
            ISSUE_QUERY,
            base_variables,
            "issue",
            ("labels",),
            "labelsCursor",
            issue_data,
        )
        self._merge_connection_pages(
            ISSUE_QUERY,
            base_variables,
            "issue",
            ("assignees",),
            "assigneesCursor",
            issue_data,
        )
        self._merge_connection_pages(
            ISSUE_QUERY,
            base_variables,
            "issue",
            ("closedByPullRequestsReferences",),
            "closedByCursor",
            issue_data,
        )

        issue_number = issue_data.get("number")
        if not isinstance(issue_number, int):
            raise UnexpectedPayloadError("Issue sem number válido.")
        url = _require_string(issue_data, "url")
        state_raw = issue_data.get("state")
        if not isinstance(state_raw, str):
            raise UnexpectedPayloadError("Issue sem state válido.")
        state = state_raw.upper()

        label_names = _extract_label_names(issue_data)
        labels: dict[str, LabelEvent | None] = {name: None for name in label_names}

        assignees = []
        for node in _nodes_from_connection(issue_data, "assignees"):
            if not isinstance(node, dict):
                raise UnexpectedPayloadError("assignees com nó inválido.")
            login = node.get("login")
            if isinstance(login, str) and login:
                assignees.append(login)

        timeline_raw = self._paginate(self.repo_path(f"/issues/{number}/timeline"))
        timeline = _parse_timeline(timeline_raw, self.owner, self.repo)
        _merge_label_events(labels, timeline.label_events)

        comments_raw = self._paginate(self.repo_path(f"/issues/{number}/comments"))
        comments = tuple(_parse_comment(item) for item in comments_raw)

        closed_prs = _parse_closed_by_prs(issue_data)
        linked_by_number: dict[int, LinkedPR] = {}
        for linked in (*closed_prs, *timeline.cross_ref_prs):
            if linked.number not in linked_by_number:
                linked_by_number[linked.number] = linked

        snapshot = IssueSnapshot(
            number=issue_number,
            url=url,
            labels=labels,
            assignees=tuple(assignees),
            assignment_events=tuple(timeline.assignment_events),
            comments=comments,
            linked_prs=tuple(linked_by_number.values()),
        )
        return _CollectedIssue(
            snapshot=snapshot,
            state=state,
            cross_ref_prs=tuple(timeline.cross_ref_prs),
        )

    def _collect_workflow_runs(self, head_sha: str) -> tuple[WorkflowRun, ...]:
        runs: list[WorkflowRun] = []
        page = 1
        while True:
            data = self._send(
                "GET",
                self.repo_path("/actions/runs"),
                params={
                    "head_sha": head_sha,
                    "per_page": 100,
                    "page": page,
                },
            )
            if not isinstance(data, dict):
                raise UnexpectedPayloadError("Payload inesperado em actions/runs.")
            items = data.get("workflow_runs")
            if not isinstance(items, list):
                raise UnexpectedPayloadError("Payload inesperado em actions/runs.")
            for item in items:
                runs.append(_parse_workflow_run(item))
            if len(items) < 100:
                break
            page += 1
        return tuple(runs)

    def _required_status_check_contexts(self, base_ref: str) -> set[str] | None:
        quoted = urllib.parse.quote(base_ref, safe="")
        try:
            rules = self._paginate(self.repo_path(f"/rules/branches/{quoted}"))
        except RateLimitError:
            raise
        except GitHubError:
            return None
        contexts: set[str] = set()
        for rule in rules:
            if not isinstance(rule, dict):
                return None
            if rule.get("type") != "required_status_checks":
                continue
            parameters = rule.get("parameters")
            if not isinstance(parameters, dict):
                continue
            required = parameters.get("required_status_checks")
            if not isinstance(required, list):
                continue
            for check in required:
                if isinstance(check, dict) and isinstance(check.get("context"), str):
                    contexts.add(check["context"])
        return contexts


PR_QUERY = """
query(
  $owner: String!
  $repo: String!
  $number: Int!
  $labelsCursor: String
  $closingCursor: String
  $checksCursor: String
) {
  repository(owner: $owner, name: $repo) {
    pullRequest(number: $number) {
      number
      url
      author { login }
      isDraft
      headRefOid
      baseRefName
      createdAt
      body
      reviewDecision
      mergeStateStatus
      labels(first: 100, after: $labelsCursor) {
        nodes { name }
        pageInfo { hasNextPage endCursor }
      }
      closingIssuesReferences(first: 100, after: $closingCursor) {
        nodes { number }
        pageInfo { hasNextPage endCursor }
      }
      commits(last: 1) {
        nodes {
          commit {
            statusCheckRollup {
              contexts(first: 100, after: $checksCursor) {
                nodes {
                  __typename
                  ... on CheckRun { name status conclusion completedAt }
                  ... on StatusContext { context state createdAt }
                }
                pageInfo { hasNextPage endCursor }
              }
            }
          }
        }
      }
    }
  }
}
"""

ISSUE_QUERY = """
query(
  $owner: String!
  $repo: String!
  $number: Int!
  $labelsCursor: String
  $assigneesCursor: String
  $closedByCursor: String
) {
  repository(owner: $owner, name: $repo) {
    issue(number: $number) {
      number
      url
      state
      labels(first: 100, after: $labelsCursor) {
        nodes { name }
        pageInfo { hasNextPage endCursor }
      }
      assignees(first: 100, after: $assigneesCursor) {
        nodes { login }
        pageInfo { hasNextPage endCursor }
      }
      closedByPullRequestsReferences(first: 100, after: $closedByCursor) {
        nodes { number state author { login } isDraft createdAt }
        pageInfo { hasNextPage endCursor }
      }
    }
  }
}
"""

PR_BODY_CLOSING_RE = re.compile(r"(?i)\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s+#(\d+)\b")


@dataclass(frozen=True)
class _CollectedIssue:
    snapshot: IssueSnapshot
    state: str
    cross_ref_prs: tuple[LinkedPR, ...]


@dataclass
class _TimelineData:
    label_events: list[LabelEvent] = field(default_factory=list)
    assignment_events: list[AssignmentEvent] = field(default_factory=list)
    cross_ref_prs: list[LinkedPR] = field(default_factory=list)
    last_force_push_at: datetime | None = None
    ready_for_review_at: datetime | None = None


def _merge_label_events(labels: dict[str, LabelEvent | None], events: Sequence[LabelEvent]) -> None:
    for event in events:
        if event.label not in labels:
            continue
        existing = labels[event.label]
        if existing is None or event.labeled_at > existing.labeled_at:
            labels[event.label] = event


def _require_repository_node(data, field: str) -> dict:
    if not isinstance(data, dict):
        raise UnexpectedPayloadError("Resposta GraphQL sem data.")
    repository = data.get("repository")
    if not isinstance(repository, dict):
        raise UnexpectedPayloadError("Resposta GraphQL sem repository.")
    node = repository.get(field)
    if not isinstance(node, dict):
        raise UnexpectedPayloadError(f"Resposta GraphQL sem {field}.")
    return node


def _require_string(container: dict, field_name: str) -> str:
    value = container.get(field_name)
    if not isinstance(value, str) or not value:
        raise UnexpectedPayloadError(f"Campo ausente/inválido: {field_name}.")
    return value


def _require_datetime(value, field_name: str) -> datetime:
    parsed = parse_iso(value) if isinstance(value, str) else None
    if parsed is None:
        raise UnexpectedPayloadError(f"Timestamp ausente/inválido: {field_name}.")
    return parsed


def _login_of(value) -> str:
    if isinstance(value, dict):
        login = value.get("login")
        if isinstance(login, str):
            return login
    return ""


def _nodes_from_connection(container, field_name: str) -> list:
    if not isinstance(container, dict):
        return []
    connection = container.get(field_name)
    if connection is None:
        return []
    if not isinstance(connection, dict):
        raise UnexpectedPayloadError(f"Conexão inválida em {field_name}.")
    nodes = connection.get("nodes")
    if nodes is None:
        return []
    if not isinstance(nodes, list):
        raise UnexpectedPayloadError(f"Nós inválidos em {field_name}.")
    return nodes


def _lookup_path(container, path: tuple[str | int, ...]):
    current = container
    for part in path:
        if isinstance(part, int):
            if not isinstance(current, list) or part >= len(current):
                return None
            current = current[part]
        else:
            if not isinstance(current, dict):
                return None
            current = current.get(part)
    return current


def _connection_next_cursor(page_info) -> str | None:
    if page_info is None:
        return None
    if not isinstance(page_info, dict):
        raise UnexpectedPayloadError("pageInfo inválido.")
    if not page_info.get("hasNextPage"):
        return None
    cursor = page_info.get("endCursor")
    if not isinstance(cursor, str) or not cursor:
        raise UnexpectedPayloadError("Paginação GraphQL sem endCursor.")
    return cursor


def _graphql_errors_only_rollup(errors: object) -> bool:
    if not isinstance(errors, list) or not errors:
        return False
    for error in errors:
        if not isinstance(error, dict):
            return False
        path = error.get("path")
        if not isinstance(path, list):
            return False
        parts = {str(part) for part in path}
        if not parts & {"statusCheckRollup", "contexts"}:
            return False
    return True


def _extract_label_names(container: dict) -> list[str]:
    names: list[str] = []
    for node in _nodes_from_connection(container, "labels"):
        if not isinstance(node, dict):
            raise UnexpectedPayloadError("Label com nó inválido.")
        name = node.get("name")
        if isinstance(name, str):
            names.append(name)
    return names


def _parse_author_association(item: dict) -> str:
    association = item.get("author_association") or ""
    return association if isinstance(association, str) else ""


def _parse_review(item) -> Review:
    if not isinstance(item, dict):
        raise UnexpectedPayloadError("Review inválida.")
    review_id = item.get("id")
    if not isinstance(review_id, int):
        raise UnexpectedPayloadError("Review sem id válido.")
    user = item.get("user")
    author = _login_of(user)
    state = item.get("state")
    if not isinstance(state, str):
        raise UnexpectedPayloadError("Review sem state válido.")
    submitted_at = parse_iso(item.get("submitted_at"))
    commit_id = item.get("commit_id")
    if commit_id is not None and not isinstance(commit_id, str):
        raise UnexpectedPayloadError("Review com commit_id inválido.")
    body = item.get("body") or ""
    if not isinstance(body, str):
        raise UnexpectedPayloadError("Review com body inválido.")
    return Review(
        id=review_id,
        author=author,
        author_association=_parse_author_association(item),
        state=state.upper(),
        submitted_at=submitted_at,
        commit_id=commit_id,
        body=body,
    )


def _parse_comment(item) -> Comment:
    if not isinstance(item, dict):
        raise UnexpectedPayloadError("Comentário inválido.")
    author = _login_of(item.get("user"))
    created_at = _require_datetime(item.get("created_at"), "created_at")
    body = item.get("body") or ""
    if not isinstance(body, str):
        raise UnexpectedPayloadError("Comentário com body inválido.")
    return Comment(
        author=author,
        author_association=_parse_author_association(item),
        body=body,
        created_at=created_at,
    )


def _parse_workflow_run(item) -> WorkflowRun:
    if not isinstance(item, dict):
        raise UnexpectedPayloadError("Workflow run inválido.")
    run_id = item.get("id")
    if not isinstance(run_id, int):
        raise UnexpectedPayloadError("Workflow run sem id válido.")
    status = item.get("status")
    if not isinstance(status, str):
        raise UnexpectedPayloadError("Workflow run sem status válido.")
    created_at = _require_datetime(item.get("created_at"), "created_at")
    return WorkflowRun(id=run_id, status=status, created_at=created_at)


def _parse_cross_referenced_pr(
    event: dict, owner: str | None = None, repo: str | None = None
) -> LinkedPR | None:
    source = event.get("source")
    if not isinstance(source, dict):
        return None
    issue = source.get("issue")
    if not isinstance(issue, dict):
        return None
    pull_request = issue.get("pull_request")
    if pull_request is None:
        return None
    repository_url = issue.get("repository_url")
    if owner and repo and isinstance(repository_url, str) and repository_url:
        match = re.search(r"/repos/([^/]+/[^/]+)/?$", repository_url)
        if match is None or match.group(1).casefold() != f"{owner}/{repo}".casefold():
            return None
    number = issue.get("number")
    if not isinstance(number, int):
        raise UnexpectedPayloadError("Cross-referenced sem número de PR válido.")
    state_raw = str(issue.get("state") or "").upper()
    if state_raw == "OPEN":
        state = "OPEN"
    elif isinstance(pull_request, dict) and pull_request.get("merged_at"):
        state = "MERGED"
    else:
        state = "CLOSED"
    is_draft = bool(issue.get("draft")) or (
        isinstance(pull_request, dict) and bool(pull_request.get("draft"))
    )
    created_at = _require_datetime(issue.get("created_at"), "created_at")
    return LinkedPR(
        number=number,
        author=_login_of(issue.get("user")),
        state=state,
        is_draft=is_draft,
        created_at=created_at,
    )


def _parse_timeline(events, owner: str | None = None, repo: str | None = None) -> _TimelineData:
    if not isinstance(events, list):
        raise UnexpectedPayloadError("Timeline inválida.")
    parsed = _TimelineData()
    for event in events:
        if not isinstance(event, dict):
            raise UnexpectedPayloadError("Evento de timeline inválido.")
        event_type = event.get("event")
        if event_type == "labeled":
            label = event.get("label")
            if not isinstance(label, dict):
                continue
            name = label.get("name")
            created_at = parse_iso(event.get("created_at"))
            if isinstance(name, str) and created_at is not None:
                parsed.label_events.append(
                    LabelEvent(
                        label=name,
                        labeled_at=created_at,
                        actor=_login_of(event.get("actor")),
                    )
                )
        elif event_type == "assigned":
            assignee = event.get("assignee")
            created_at = parse_iso(event.get("created_at"))
            if isinstance(assignee, dict) and created_at is not None:
                login = assignee.get("login")
                if isinstance(login, str) and login:
                    parsed.assignment_events.append(
                        AssignmentEvent(assignee=login, assigned_at=created_at)
                    )
        elif event_type == "cross-referenced":
            linked = _parse_cross_referenced_pr(event, owner, repo)
            if linked is not None:
                parsed.cross_ref_prs.append(linked)
        elif event_type == "head_ref_force_pushed":
            created_at = parse_iso(event.get("created_at"))
            if created_at is not None and (
                parsed.last_force_push_at is None or created_at > parsed.last_force_push_at
            ):
                parsed.last_force_push_at = created_at
        elif event_type == "ready_for_review":
            created_at = parse_iso(event.get("created_at"))
            if created_at is not None and (
                parsed.ready_for_review_at is None or created_at > parsed.ready_for_review_at
            ):
                parsed.ready_for_review_at = created_at
    return parsed


def _parse_closed_by_prs(issue_data: dict) -> list[LinkedPR]:
    result: list[LinkedPR] = []
    for node in _nodes_from_connection(issue_data, "closedByPullRequestsReferences"):
        if not isinstance(node, dict):
            raise UnexpectedPayloadError("closedByPullRequestsReferences com nó inválido.")
        number = node.get("number")
        if not isinstance(number, int):
            raise UnexpectedPayloadError("PR vinculado sem número válido.")
        state = str(node.get("state") or "").upper() or "OPEN"
        created_at = _require_datetime(node.get("createdAt"), "createdAt")
        result.append(
            LinkedPR(
                number=number,
                author=_login_of(node.get("author")),
                state=state,
                is_draft=bool(node.get("isDraft", False)),
                created_at=created_at,
            )
        )
    return result


def _extract_rollup_checks(
    pr_data: dict,
) -> list[tuple[str, bool, datetime | None]] | None:
    commits = pr_data.get("commits")
    if not isinstance(commits, dict):
        return None
    nodes = commits.get("nodes")
    if not isinstance(nodes, list) or not nodes:
        return None
    first = nodes[0]
    if not isinstance(first, dict):
        return None
    commit = first.get("commit")
    if not isinstance(commit, dict):
        return None
    if "statusCheckRollup" not in commit:
        return None
    rollup = commit.get("statusCheckRollup")
    if rollup is None:
        return []
    if not isinstance(rollup, dict):
        return None
    contexts = rollup.get("contexts")
    if not isinstance(contexts, dict):
        return None
    context_nodes = contexts.get("nodes")
    if not isinstance(context_nodes, list):
        return None

    checks: list[tuple[str, bool, datetime | None]] = []
    for node in context_nodes:
        if not isinstance(node, dict):
            continue
        typename = node.get("__typename")
        if typename == "CheckRun" or ("name" in node and "status" in node):
            name = node.get("name") or ""
            status = str(node.get("status") or "").upper()
            conclusion = str(node.get("conclusion") or "").upper()
            passed = status == "COMPLETED" and conclusion in SUCCESSFUL_CHECK_CONCLUSIONS
            completed_at = parse_iso(node.get("completedAt"))
        elif typename == "StatusContext" or ("context" in node and "state" in node):
            name = node.get("context") or ""
            state = str(node.get("state") or "").upper()
            passed = state == "SUCCESS"
            completed_at = parse_iso(node.get("updatedAt") or node.get("createdAt"))
        else:
            continue
        checks.append((str(name), passed, completed_at))
    return checks


def _evaluate_checks(
    pr_data: dict, required_contexts: set[str] | None
) -> tuple[bool | None, datetime | None]:
    checks = _extract_rollup_checks(pr_data)
    if checks is None:
        return None, None
    if required_contexts is not None:
        considered = [check for check in checks if check[0] in required_contexts]
    else:
        considered = checks
    if not considered:
        return True, None
    green = all(passed for _, passed, _ in considered)
    timestamps = [completed_at for _, _, completed_at in considered if completed_at is not None]
    completed_at = max(timestamps) if timestamps else None
    return green, completed_at


# --- Executor ---


def _sanitize_error_text(exc: BaseException) -> str:
    text = f"{type(exc).__name__}: {exc}"
    return _redact_text(text, os.environ.get("GITHUB_TOKEN"))


def execute_actions(
    client,
    actions: Sequence[Action],
    *,
    dry_run: bool,
    summary: RunSummary,
) -> None:
    action_list = list(actions)
    summary.planned_actions += len(action_list)
    if dry_run:
        for action in action_list:
            LOGGER.info(
                "DRY-RUN: %s %s #%s (origem %s)",
                action.kind,
                action.item,
                action.number,
                action.origin,
            )
        return

    grouped: dict[str, list[Action]] = {}
    order: list[str] = []
    for action in action_list:
        if action.origin not in grouped:
            grouped[action.origin] = []
            order.append(action.origin)
        grouped[action.origin].append(action)

    for origin in order:
        for action in grouped[origin]:
            try:
                client.apply(action)
            except RateLimitError:
                raise
            except Exception as exc:
                message = (
                    f"{origin}: falha em {action.kind} "
                    f"({action.item} #{action.number}): "
                    f"{_sanitize_error_text(exc)}"
                )
                summary.failures.append(message)
                LOGGER.warning("%s", message)
                break
            summary.applied_actions += 1


# --- CLI ---


def _write_step_summary(path: str | None, summary: RunSummary) -> None:
    if not path:
        return
    try:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(summary.render_markdown())
    except OSError as exc:
        LOGGER.warning(
            "Não foi possível escrever GITHUB_STEP_SUMMARY: %s",
            _sanitize_error_text(exc),
        )


def _log_summary(summary: RunSummary) -> None:
    LOGGER.info(
        "Resumo: modo=%s prs=%d issues=%d planejadas=%d aplicadas=%d falhas=%d",
        "dry_run" if summary.dry_run else "real",
        summary.prs_scanned,
        summary.issues_scanned,
        summary.planned_actions,
        summary.applied_actions,
        len(summary.failures),
    )


def main(
    argv: Sequence[str] | None = None,
    *,
    client_factory=None,
    environ: Mapping[str, str] | None = None,
    now: datetime | None = None,
) -> int:
    parser = argparse.ArgumentParser(description="Rotina de acompanhamento de PRs e issues.")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Apenas registra as ações planejadas, sem mutações.",
    )
    args = parser.parse_args(argv)

    env = dict(os.environ) if environ is None else dict(environ)
    try:
        config = load_config(env)
    except ConfigError as exc:
        LOGGER.error("Configuração inválida: %s", exc)
        return 1

    current_time = now or datetime.now(UTC)
    summary = RunSummary(dry_run=args.dry_run)

    try:
        try:
            client = (
                client_factory(config)
                if client_factory is not None
                else GitHubClient(config.token, config.owner, config.repo)
            )
        except Exception as exc:
            LOGGER.error(
                "Falha ao inicializar cliente GitHub: %s",
                _sanitize_error_text(exc),
            )
            return 1

        try:
            existing_labels = client.list_repo_labels()
            validate_required_labels(existing_labels)
        except ConfigError as exc:
            LOGGER.error("%s", exc)
            return 1

        pr_numbers = client.list_open_pr_numbers()
        for number in pr_numbers:
            summary.prs_scanned += 1
            try:
                pr = client.get_pull_request(number)
                actions = decide_pr_actions(pr, config.maintainers, current_time)
                execute_actions(
                    client,
                    actions,
                    dry_run=args.dry_run,
                    summary=summary,
                )
            except RateLimitError:
                raise
            except Exception as exc:
                message = f"pr:{number}: {_sanitize_error_text(exc)}"
                summary.failures.append(message)
                LOGGER.warning("Falha ao processar %s", message)

        issue_numbers = client.list_assigned_open_issue_numbers()
        for number in issue_numbers:
            summary.issues_scanned += 1
            try:
                issue = client.get_issue(number)
                actions = decide_issue_actions(issue, current_time, maintainers=config.maintainers)
                execute_actions(
                    client,
                    actions,
                    dry_run=args.dry_run,
                    summary=summary,
                )
            except RateLimitError:
                raise
            except Exception as exc:
                message = f"issue:{number}: {_sanitize_error_text(exc)}"
                summary.failures.append(message)
                LOGGER.warning("Falha ao processar %s", message)
    except RateLimitError as exc:
        safe = _sanitize_error_text(exc)
        summary.failures.append(f"global: {safe}")
        LOGGER.error("Execução abortada por rate limit: %s", safe)
        _write_step_summary(env.get("GITHUB_STEP_SUMMARY"), summary)
        return 1
    except Exception as exc:
        safe = _sanitize_error_text(exc)
        summary.failures.append(f"global: {safe}")
        LOGGER.error("Falha global na execução: %s", safe)
        _write_step_summary(env.get("GITHUB_STEP_SUMMARY"), summary)
        return 1

    _log_summary(summary)
    _write_step_summary(env.get("GITHUB_STEP_SUMMARY"), summary)
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    sys.exit(main())
