import hashlib
import json
import logging
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import pytest

from community_followup import (
    LABEL_DO_NOT_CLOSE,
    LABEL_WAITING_ASSIGNEE,
    LABEL_WAITING_AUTHOR,
    LABEL_WAITING_MAINTAINER,
    REQUIRED_LABELS,
    Action,
    ApiError,
    AssignmentEvent,
    Comment,
    Config,
    ConfigError,
    GitHubClient,
    GraphQLError,
    HttpResponse,
    IssueSnapshot,
    LabelEvent,
    LinkedIssue,
    LinkedPR,
    Marker,
    PullRequestSnapshot,
    RateLimitError,
    Review,
    RunSummary,
    UnexpectedPayloadError,
    WorkflowRun,
    build_assignee_release,
    build_assignee_warning,
    build_author_closing,
    build_author_reminder,
    build_linked_issue_release,
    build_maintainer_reminder,
    decide_issue_actions,
    decide_pr_actions,
    execute_actions,
    extract_bot_markers,
    format_marker,
    format_mentions,
    load_config,
    main,
    normalize_maintainers,
    parse_markers,
    validate_required_labels,
)

NOW = datetime(2026, 1, 15, 12, 0, 0, tzinfo=UTC)


def make_pr(**overrides) -> PullRequestSnapshot:
    defaults = dict(
        number=42,
        url="https://github.com/acme/repo/pull/42",
        author="author",
        is_draft=False,
        head_sha="sha-head",
        base_ref="main",
        created_at=NOW - timedelta(days=30),
        ready_for_review_at=None,
        body="",
        review_decision="CHANGES_REQUESTED",
        merge_state_status="BLOCKED",
        labels={},
        reviews=(),
        comments=(),
        review_comments=(),
        linked_issues=(),
        workflow_runs=(),
        last_force_push_at=None,
        required_checks_green=True,
        required_checks_completed_at=None,
    )
    defaults.update(overrides)
    return PullRequestSnapshot(**defaults)


def make_issue(**overrides) -> IssueSnapshot:
    defaults = dict(
        number=7,
        url="https://github.com/acme/repo/issues/7",
        labels={},
        assignees=("dev",),
        assignment_events=(),
        comments=(),
        linked_prs=(),
    )
    defaults.update(overrides)
    return IssueSnapshot(**defaults)


# --- Configuração e pré-requisitos ---


def test_normalize_maintainers_default_and_parsing():
    assert normalize_maintainers(None) == ("mhenrique94",)
    assert normalize_maintainers("   ") == ("mhenrique94",)
    assert normalize_maintainers("@Alice, bob @ALICE  charlie") == (
        "Alice",
        "bob",
        "charlie",
    )


def test_load_config_requires_token_and_repo():
    config = load_config({"GITHUB_TOKEN": "test-token", "GITHUB_REPOSITORY": "acme/repo"})
    assert config == Config(
        token="test-token",
        owner="acme",
        repo="repo",
        maintainers=("mhenrique94",),
    )

    with pytest.raises(ConfigError, match="GITHUB_TOKEN"):
        load_config({"GITHUB_REPOSITORY": "acme/repo"})

    with pytest.raises(ConfigError, match="GITHUB_REPOSITORY"):
        load_config({"GITHUB_TOKEN": "test-token"})

    with pytest.raises(ConfigError, match="GITHUB_REPOSITORY"):
        load_config({"GITHUB_TOKEN": "test-token", "GITHUB_REPOSITORY": "invalid"})

    with pytest.raises(ConfigError) as excinfo:
        load_config({"GITHUB_TOKEN": "super-secret-token", "GITHUB_REPOSITORY": "bad"})
    assert "super-secret-token" not in str(excinfo.value)


def test_validate_required_labels_lists_missing_and_accepts_complete_set():
    validate_required_labels(set(REQUIRED_LABELS))

    with pytest.raises(ConfigError) as excinfo:
        validate_required_labels({LABEL_WAITING_AUTHOR, "other"})
    message = str(excinfo.value)
    assert LABEL_WAITING_MAINTAINER in message
    assert LABEL_WAITING_ASSIGNEE in message
    assert LABEL_DO_NOT_CLOSE in message
    assert LABEL_WAITING_AUTHOR not in message


# --- Marcadores e mensagens ---


def test_format_and_parse_marker():
    marker = format_marker("pr-author", "123", "reminded", NOW)
    assert marker == ("<!-- community-followup:pr-author:123:reminded:2026-01-15T12:00:00Z -->")
    parsed = parse_markers(f"texto\n{marker}\nmais texto")
    assert parsed == [
        Marker(
            kind="pr-author",
            key="123",
            stage="reminded",
            timestamp=NOW,
        )
    ]


def test_parse_markers_ignores_malformed():
    malformed = [
        "<!-- community-followup:pr-author:123:reminded -->",
        "<!-- community-followup:pr-author:123:reminded:not-a-date -->",
        "<!-- community-followup:pr-author:123:reminded:2026-01-15t12:00:00Z -->",
        "community-followup:pr-author:123:reminded:2026-01-15T12:00:00Z",
    ]
    assert all(parse_markers(body) == [] for body in malformed)


def test_extract_bot_markers_ignores_non_bot_comments():
    marker = format_marker("pr-author", "123", "reminded", NOW)
    comments = (
        Comment(
            author="human",
            author_association="MEMBER",
            body=marker,
            created_at=NOW,
        ),
        Comment(
            author="github-actions[bot]",
            author_association="NONE",
            body=f"hello {marker}",
            created_at=NOW,
        ),
    )
    assert extract_bot_markers(comments) == [
        Marker(kind="pr-author", key="123", stage="reminded", timestamp=NOW)
    ]


def test_format_mentions_excludes_author_case_insensitively():
    assert format_mentions(("Alice", "bob"), "ALICE") == "@bob"
    assert format_mentions(("Alice",), "alice") == ""
    assert format_mentions(("Alice", "bob"), None) == "@Alice @bob"


def test_bilingual_message_builders_include_markers_and_both_languages():
    pr = make_pr()
    issue = make_issue()

    marker_reminded = format_marker("pr-author", "1", "reminded", NOW)
    body = build_author_reminder(pr, marker_reminded)
    assert marker_reminded in body
    assert "@author" in body
    assert "Português" in body and "English" in body
    assert "7 dias" in body and "7 days" in body

    marker_closed = format_marker("pr-author", "1", "closed", NOW)
    body = build_author_closing(pr, marker_closed)
    assert marker_closed in body
    assert "Português" in body and "English" in body
    assert "inatividade" in body and "inactivity" in body

    marker_maintainer = format_marker("pr-maintainer", "abcdef123456", "first", NOW)
    body = build_maintainer_reminder(
        pr,
        reasons=("merge", "review"),
        mentions=("@alice", "@bob"),
        marker=marker_maintainer,
        run_ids=(),
    )
    assert marker_maintainer in body
    assert "@alice @bob" in body
    assert "review" in body and "merge" in body
    assert pr.url in body
    assert "Português" in body and "English" in body

    body_no_mentions = build_maintainer_reminder(
        pr,
        reasons=("review",),
        mentions=(),
        marker=marker_maintainer,
        run_ids=(),
    )
    assert "@" not in body_no_mentions.split("http")[0]

    marker_run = format_marker("pr-maintainer", "abcdef123456", "first", NOW)
    body_with_run = build_maintainer_reminder(
        pr,
        reasons=("workflow_approval",),
        mentions=(),
        marker=marker_run,
        run_ids=(555,),
    )
    assert "/actions/runs/555" in body_with_run

    marker_release = format_marker("linked-issue-release", "42", "released", NOW)
    body = build_linked_issue_release(42, marker_release)
    assert marker_release in body
    assert "#42" in body
    assert "Português" in body and "English" in body
    assert "livre" in body and "free" in body

    marker_warn = format_marker("waiting-assignee", "dev", "warned", NOW)
    body = build_assignee_warning(issue, "dev", marker_warn)
    assert marker_warn in body
    assert "@dev" in body
    assert "Português" in body and "English" in body
    assert "5 dias" in body and "5 days" in body

    marker_unassign = format_marker("waiting-assignee", "dev", "unassigned", NOW)
    body = build_assignee_release(issue, "dev", marker_unassign)
    assert marker_unassign in body
    assert "@dev" in body
    assert "Português" in body and "English" in body
    assert "livre" in body and "free" in body


# --- Helpers de teste para decisões ---


def make_review(
    review_id: int = 10,
    author: str = "reviewer",
    state: str = "CHANGES_REQUESTED",
    submitted_at: datetime | None = None,
    commit_id: str | None = "sha-head",
    body: str = "",
    author_association: str = "MEMBER",
) -> Review:
    return Review(
        id=review_id,
        author=author,
        author_association=author_association,
        state=state,
        submitted_at=submitted_at,
        commit_id=commit_id,
        body=body,
    )


def bot_comment(body: str, created_at: datetime = NOW) -> Comment:
    return Comment(
        author="github-actions[bot]",
        author_association="NONE",
        body=body,
        created_at=created_at,
    )


def marker_comment(
    kind: str,
    key: str,
    stage: str,
    when: datetime,
) -> Comment:
    return bot_comment(format_marker(kind, key, stage, when), when)


def kinds(actions):
    return [action.kind for action in actions]


# --- decide_pr_actions: waiting-author ---


def test_waiting_author_reminder_at_seven_days_and_label():
    submitted = NOW - timedelta(days=7)
    pr = make_pr(
        reviews=(make_review(submitted_at=submitted),),
    )
    actions = decide_pr_actions(pr, ["mhenrique94"], NOW)

    assert kinds(actions) == ["comment", "add_label"]
    comment_action = actions[0]
    assert comment_action.origin == "pr:42"
    assert comment_action.item == "pr"
    assert comment_action.number == 42
    expected_marker = format_marker("pr-author", "10", "reminded", NOW)
    assert expected_marker in (comment_action.body or "")
    assert "7 dias" in (comment_action.body or "")
    assert "7 days" in (comment_action.body or "")
    assert actions[1].label == LABEL_WAITING_AUTHOR


def test_waiting_author_no_duplicate_when_marker_and_label_exist():
    submitted = NOW - timedelta(days=7)
    pr = make_pr(
        reviews=(make_review(submitted_at=submitted),),
        labels={LABEL_WAITING_AUTHOR: None},
        comments=(marker_comment("pr-author", "10", "reminded", NOW),),
    )
    assert decide_pr_actions(pr, ["mhenrique94"], NOW) == []


def test_waiting_author_reconciles_missing_label_when_reminder_marker_exists():
    submitted = NOW - timedelta(days=8)
    pr = make_pr(
        reviews=(make_review(submitted_at=submitted),),
        comments=(marker_comment("pr-author", "10", "reminded", NOW - timedelta(days=1)),),
    )
    actions = decide_pr_actions(pr, ["mhenrique94"], NOW)
    assert kinds(actions) == ["add_label"]
    assert actions[0].label == LABEL_WAITING_AUTHOR


def test_waiting_author_closes_at_fourteen_days_after_effective_reminder():
    submitted = NOW - timedelta(days=14)
    pr = make_pr(
        reviews=(make_review(submitted_at=submitted),),
        labels={LABEL_WAITING_AUTHOR: None},
        comments=(marker_comment("pr-author", "10", "reminded", NOW - timedelta(days=7)),),
    )
    actions = decide_pr_actions(pr, ["mhenrique94"], NOW)

    assert kinds(actions) == ["comment", "remove_label", "close_pr"]
    assert format_marker("pr-author", "10", "closed", NOW) in (actions[0].body or "")
    assert actions[1].label == LABEL_WAITING_AUTHOR


def test_waiting_author_does_not_close_before_fourteen_days():
    submitted = NOW - timedelta(days=13)
    pr = make_pr(
        reviews=(make_review(submitted_at=submitted),),
        labels={LABEL_WAITING_AUTHOR: None},
        comments=(marker_comment("pr-author", "10", "reminded", NOW - timedelta(days=6)),),
    )
    assert decide_pr_actions(pr, ["mhenrique94"], NOW) == []


def test_waiting_author_without_prior_reminder_only_reminds_never_closes():
    submitted = NOW - timedelta(days=20)
    pr = make_pr(reviews=(make_review(submitted_at=submitted),))
    actions = decide_pr_actions(pr, ["mhenrique94"], NOW)
    assert "close_pr" not in kinds(actions)
    assert any(
        action.kind == "comment"
        and format_marker("pr-author", "10", "reminded", NOW) in (action.body or "")
        for action in actions
    )


def test_waiting_author_resets_on_new_push_and_removes_label():
    pr = make_pr(
        reviews=(make_review(submitted_at=NOW - timedelta(days=10)),),
        head_sha="new-sha",
        last_force_push_at=NOW - timedelta(days=1),
        labels={LABEL_WAITING_AUTHOR: None},
    )
    actions = decide_pr_actions(pr, ["mhenrique94"], NOW)
    assert actions == decide_pr_actions(pr, ["mhenrique94"], NOW)
    assert "remove_label" in kinds(actions)
    assert any(
        action.kind == "remove_label" and action.label == LABEL_WAITING_AUTHOR for action in actions
    )
    assert not any("pr-author" in (action.body or "") for action in actions)


def test_waiting_author_resets_on_author_comment_and_removes_label():
    pr = make_pr(
        reviews=(make_review(submitted_at=NOW - timedelta(days=10)),),
        comments=(
            Comment(
                author="author",
                author_association="NONE",
                body="Pushing updates soon",
                created_at=NOW - timedelta(days=1),
            ),
        ),
        labels={LABEL_WAITING_AUTHOR: None},
    )
    actions = decide_pr_actions(pr, ["mhenrique94"], NOW)
    assert any(
        action.kind == "remove_label" and action.label == LABEL_WAITING_AUTHOR for action in actions
    )
    assert not any("pr-author" in (action.body or "") for action in actions)


def test_waiting_author_removes_label_when_blocking_review_is_gone():
    pr = make_pr(
        review_decision="APPROVED",
        merge_state_status="BLOCKED",
        reviews=(
            make_review(
                state="APPROVED",
                submitted_at=NOW - timedelta(days=1),
            ),
        ),
        labels={LABEL_WAITING_AUTHOR: None},
    )
    actions = decide_pr_actions(pr, ["mhenrique94"], NOW)
    assert kinds(actions) == ["remove_label"]
    assert actions[0].label == LABEL_WAITING_AUTHOR


def test_waiting_author_without_commit_id_does_not_start_cycle():
    pr = make_pr(
        reviews=(
            make_review(
                submitted_at=NOW - timedelta(days=10),
                commit_id=None,
            ),
        ),
        labels={LABEL_WAITING_AUTHOR: None},
    )
    actions = decide_pr_actions(pr, ["mhenrique94"], NOW)
    assert kinds(actions) == ["remove_label"]
    assert actions[0].label == LABEL_WAITING_AUTHOR


def test_waiting_author_new_changes_requested_review_starts_new_cycle():
    pr = make_pr(
        reviews=(
            make_review(
                review_id=99,
                submitted_at=NOW - timedelta(days=7),
            ),
        ),
        labels={LABEL_WAITING_AUTHOR: None},
        comments=(marker_comment("pr-author", "10", "reminded", NOW - timedelta(days=20)),),
    )
    actions = decide_pr_actions(pr, ["mhenrique94"], NOW)
    comments = [a for a in actions if a.kind == "comment"]
    assert len(comments) == 1
    assert format_marker("pr-author", "99", "reminded", NOW) in (comments[0].body or "")


def test_waiting_author_maintainer_comment_suspends_closing():
    pr = make_pr(
        reviews=(make_review(submitted_at=NOW - timedelta(days=20)),),
        labels={LABEL_WAITING_AUTHOR: None},
        comments=(
            marker_comment("pr-author", "10", "reminded", NOW - timedelta(days=13)),
            Comment(
                author="maintainer",
                author_association="MEMBER",
                body="Working with the author on this",
                created_at=NOW - timedelta(days=10),
            ),
        ),
    )
    assert decide_pr_actions(pr, ["mhenrique94"], NOW) == []


def test_waiting_author_maintainer_commented_review_body_suspends_closing():
    pr = make_pr(
        reviews=(
            make_review(submitted_at=NOW - timedelta(days=20)),
            make_review(
                review_id=11,
                author="other-maintainer",
                state="COMMENTED",
                submitted_at=NOW - timedelta(days=10),
                commit_id="sha-head",
                body="I am looking into this with the author",
            ),
        ),
        labels={LABEL_WAITING_AUTHOR: None},
        comments=(marker_comment("pr-author", "10", "reminded", NOW - timedelta(days=13)),),
    )
    assert decide_pr_actions(pr, ["mhenrique94"], NOW) == []


def test_waiting_author_do_not_close_ignores_everything():
    submitted = NOW - timedelta(days=30)
    pr = make_pr(
        reviews=(make_review(submitted_at=submitted),),
        labels={LABEL_DO_NOT_CLOSE: None, LABEL_WAITING_AUTHOR: None},
        comments=(marker_comment("pr-author", "10", "reminded", NOW - timedelta(days=20)),),
    )
    assert decide_pr_actions(pr, ["mhenrique94"], NOW) == []


def test_waiting_author_human_label_fallback_after_threshold_uses_label_time():
    submitted = NOW - timedelta(days=14)
    pr = make_pr(
        reviews=(make_review(submitted_at=submitted),),
        labels={
            LABEL_WAITING_AUTHOR: LabelEvent(
                label=LABEL_WAITING_AUTHOR,
                labeled_at=NOW - timedelta(days=7),
                actor="human-maintainer",
            )
        },
    )
    actions = decide_pr_actions(pr, ["mhenrique94"], NOW)
    assert "close_pr" in kinds(actions)


def test_waiting_author_human_label_before_threshold_is_ignored_for_deadlines():
    submitted = NOW - timedelta(days=14)
    pr = make_pr(
        reviews=(make_review(submitted_at=submitted),),
        labels={
            LABEL_WAITING_AUTHOR: LabelEvent(
                label=LABEL_WAITING_AUTHOR,
                labeled_at=NOW - timedelta(days=10),
                actor="human-maintainer",
            )
        },
    )
    actions = decide_pr_actions(pr, ["mhenrique94"], NOW)
    assert "close_pr" not in kinds(actions)
    assert any(
        format_marker("pr-author", "10", "reminded", NOW) in (a.body or "")
        for a in actions
        if a.kind == "comment"
    )


def test_waiting_author_bot_label_is_ignored_for_deadlines():
    submitted = NOW - timedelta(days=14)
    pr = make_pr(
        reviews=(make_review(submitted_at=submitted),),
        labels={
            LABEL_WAITING_AUTHOR: LabelEvent(
                label=LABEL_WAITING_AUTHOR,
                labeled_at=NOW - timedelta(days=7),
                actor="github-actions[bot]",
            )
        },
    )
    actions = decide_pr_actions(pr, ["mhenrique94"], NOW)
    assert "close_pr" not in kinds(actions)
    assert any(
        format_marker("pr-author", "10", "reminded", NOW) in (a.body or "")
        for a in actions
        if a.kind == "comment"
    )


def test_waiting_author_closed_marker_partial_recovery():
    pr = make_pr(
        reviews=(make_review(submitted_at=NOW - timedelta(days=20)),),
        labels={LABEL_WAITING_AUTHOR: None},
        comments=(marker_comment("pr-author", "10", "closed", NOW - timedelta(days=1)),),
    )
    actions = decide_pr_actions(pr, ["mhenrique94"], NOW)
    assert kinds(actions) == ["remove_label", "close_pr"]
    assert actions[0].label == LABEL_WAITING_AUTHOR


def test_waiting_author_behind_approved_reminds_at_seven_days_without_closing():
    submitted = NOW - timedelta(days=7)
    pr = make_pr(
        review_decision="APPROVED",
        merge_state_status="BEHIND",
        reviews=(
            make_review(
                state="APPROVED",
                submitted_at=submitted,
                commit_id="sha-head",
            ),
        ),
    )
    actions = decide_pr_actions(pr, ["mhenrique94"], NOW)
    assert kinds(actions) == ["comment", "add_label"]
    assert format_marker("pr-author", "behind-sha-head", "reminded", NOW) in (actions[0].body or "")

    pr_old = make_pr(
        review_decision="APPROVED",
        merge_state_status="BEHIND",
        reviews=(
            make_review(
                state="APPROVED",
                submitted_at=NOW - timedelta(days=20),
            ),
        ),
        labels={LABEL_WAITING_AUTHOR: None},
        comments=(
            marker_comment(
                "pr-author",
                "behind-sha-head",
                "reminded",
                NOW - timedelta(days=10),
            ),
        ),
    )
    assert "close_pr" not in kinds(decide_pr_actions(pr_old, ["mhenrique94"], NOW))


def test_review_normalization_ignores_bots_dismissed_commented_and_pending():
    pr = make_pr(
        review_decision=None,
        merge_state_status="BLOCKED",
        created_at=NOW,
        reviews=(
            make_review(
                review_id=1,
                author="bot[bot]",
                state="CHANGES_REQUESTED",
                submitted_at=NOW - timedelta(days=20),
            ),
            make_review(
                review_id=2,
                author="reviewer",
                state="DISMISSED",
                submitted_at=NOW - timedelta(days=15),
            ),
            make_review(
                review_id=3,
                author="reviewer",
                state="COMMENTED",
                submitted_at=NOW - timedelta(hours=1),
            ),
            make_review(
                review_id=4,
                author="reviewer",
                state="PENDING",
                submitted_at=None,
            ),
        ),
    )
    assert decide_pr_actions(pr, ["mhenrique94"], NOW) == []


def test_review_normalization_latest_blocking_review_per_reviewer_wins():
    pr = make_pr(
        review_decision=None,
        merge_state_status="BLOCKED",
        reviews=(
            make_review(
                review_id=1,
                author="reviewer",
                state="CHANGES_REQUESTED",
                submitted_at=NOW - timedelta(days=20),
            ),
            make_review(
                review_id=2,
                author="REVIEWER",
                state="APPROVED",
                submitted_at=NOW - timedelta(days=1),
            ),
        ),
    )
    assert decide_pr_actions(pr, ["mhenrique94"], NOW) == []


def test_review_normalization_derives_changes_requested_when_decision_null():
    submitted = NOW - timedelta(days=7)
    pr = make_pr(
        review_decision=None,
        reviews=(make_review(submitted_at=submitted),),
    )
    actions = decide_pr_actions(pr, ["mhenrique94"], NOW)
    assert any(a.kind == "add_label" and a.label == LABEL_WAITING_AUTHOR for a in actions)


# --- decide_pr_actions: waiting-maintainer ---


def digest_for(head_sha: str, reasons, clock_start: datetime) -> str:
    payload = f"{head_sha}|{','.join(sorted(reasons))}|{clock_start.strftime('%Y-%m-%dT%H:%M:%SZ')}"
    return hashlib.sha256(payload.encode()).hexdigest()[:12]


def test_waiting_maintainer_review_reminder_at_two_days_mentions_excluding_author():
    clock_start = NOW - timedelta(days=2)
    pr = make_pr(
        author="alice",
        review_decision="REVIEW_REQUIRED",
        created_at=clock_start,
        required_checks_green=True,
    )
    actions = decide_pr_actions(pr, ["Alice", "bob"], NOW)

    assert kinds(actions) == ["comment", "add_label"]
    body = actions[0].body or ""
    digest = digest_for("sha-head", ["review"], clock_start)
    assert format_marker("pr-maintainer", digest, "first", NOW) in body
    assert "@bob" in body
    assert "@Alice" not in body
    assert "review" in body
    assert actions[1].label == LABEL_WAITING_MAINTAINER
    assert "close_pr" not in kinds(actions)


def test_waiting_maintainer_no_reminder_before_two_days():
    pr = make_pr(
        review_decision="REVIEW_REQUIRED",
        created_at=NOW - timedelta(days=1),
        required_checks_green=True,
    )
    assert decide_pr_actions(pr, ["mhenrique94"], NOW) == []


def test_waiting_maintainer_publishes_without_mentions_when_list_becomes_empty():
    pr = make_pr(
        author="alice",
        review_decision="REVIEW_REQUIRED",
        created_at=NOW - timedelta(days=2),
        required_checks_green=True,
    )
    actions = decide_pr_actions(pr, ["ALICE"], NOW)
    body = actions[0].body or ""
    assert "@ALICE" not in body
    assert "@alice" not in body
    assert "Português" in body and "English" in body


def test_waiting_maintainer_second_reminder_at_five_days():
    clock_start = NOW - timedelta(days=5)
    digest = digest_for("sha-head", ["review"], clock_start)
    pr = make_pr(
        review_decision="REVIEW_REQUIRED",
        created_at=clock_start,
        required_checks_green=True,
        labels={LABEL_WAITING_MAINTAINER: None},
        comments=(marker_comment("pr-maintainer", digest, "first", NOW - timedelta(days=3)),),
    )
    actions = decide_pr_actions(pr, ["mhenrique94"], NOW)
    assert kinds(actions) == ["comment"]
    assert format_marker("pr-maintainer", digest, "second", NOW) in (actions[0].body or "")


def test_waiting_maintainer_weekly_reminder_after_second():
    clock_start = NOW - timedelta(days=12)
    digest = digest_for("sha-head", ["review"], clock_start)
    pr = make_pr(
        review_decision="REVIEW_REQUIRED",
        created_at=clock_start,
        required_checks_green=True,
        labels={LABEL_WAITING_MAINTAINER: None},
        comments=(
            marker_comment("pr-maintainer", digest, "first", NOW - timedelta(days=10)),
            marker_comment("pr-maintainer", digest, "second", NOW - timedelta(days=7)),
        ),
    )
    actions = decide_pr_actions(pr, ["mhenrique94"], NOW)
    assert kinds(actions) == ["comment"]
    assert format_marker("pr-maintainer", digest, "weekly", NOW) in (actions[0].body or "")

    pr_weekly = make_pr(
        review_decision="REVIEW_REQUIRED",
        created_at=clock_start,
        required_checks_green=True,
        labels={LABEL_WAITING_MAINTAINER: None},
        comments=(
            marker_comment("pr-maintainer", digest, "first", NOW - timedelta(days=17)),
            marker_comment("pr-maintainer", digest, "second", NOW - timedelta(days=14)),
            marker_comment("pr-maintainer", digest, "weekly", NOW - timedelta(days=7)),
        ),
    )
    actions = decide_pr_actions(pr_weekly, ["mhenrique94"], NOW)
    assert kinds(actions) == ["comment"]
    assert format_marker("pr-maintainer", digest, "weekly", NOW) in (actions[0].body or "")


def test_waiting_maintainer_digest_change_resets_cycle():
    clock_start = NOW - timedelta(days=2)
    old_digest = digest_for("old-sha", ["review"], clock_start)
    pr = make_pr(
        review_decision="REVIEW_REQUIRED",
        created_at=clock_start,
        required_checks_green=True,
        labels={LABEL_WAITING_MAINTAINER: None},
        comments=(marker_comment("pr-maintainer", old_digest, "first", NOW - timedelta(days=10)),),
    )
    actions = decide_pr_actions(pr, ["mhenrique94"], NOW)
    new_digest = digest_for("sha-head", ["review"], clock_start)
    assert any(
        format_marker("pr-maintainer", new_digest, "first", NOW) in (action.body or "")
        for action in actions
        if action.kind == "comment"
    )


def test_waiting_maintainer_unknown_or_failed_checks_do_not_generate_review_reason():
    base = dict(
        review_decision="REVIEW_REQUIRED",
        created_at=NOW - timedelta(days=20),
    )
    assert (
        decide_pr_actions(
            make_pr(**base, required_checks_green=None),
            ["mhenrique94"],
            NOW,
        )
        == []
    )
    assert (
        decide_pr_actions(
            make_pr(**base, required_checks_green=False),
            ["mhenrique94"],
            NOW,
        )
        == []
    )
    actions = decide_pr_actions(
        make_pr(
            **base,
            required_checks_green=False,
            labels={LABEL_WAITING_MAINTAINER: None},
        ),
        ["mhenrique94"],
        NOW,
    )
    assert kinds(actions) == ["remove_label"]
    assert actions[0].label == LABEL_WAITING_MAINTAINER


def test_waiting_maintainer_ignores_bot_reviews_as_anchor():
    clock_start = NOW - timedelta(days=2)
    pr = make_pr(
        review_decision=None,
        created_at=clock_start,
        required_checks_green=True,
        reviews=(
            make_review(
                author="dependabot[bot]",
                state="COMMENTED",
                submitted_at=NOW - timedelta(hours=1),
            ),
        ),
    )
    actions = decide_pr_actions(pr, ["mhenrique94"], NOW)
    assert any(
        action.kind == "comment"
        and format_marker(
            "pr-maintainer",
            digest_for("sha-head", ["review"], clock_start),
            "first",
            NOW,
        )
        in (action.body or "")
        for action in actions
    )


def test_waiting_maintainer_re_review_reason_uses_last_author_activity():
    clock_start = NOW - timedelta(days=2)
    pr = make_pr(
        review_decision="CHANGES_REQUESTED",
        reviews=(
            make_review(
                submitted_at=NOW - timedelta(days=10),
                commit_id="old-sha",
            ),
        ),
        head_sha="new-sha",
        last_force_push_at=clock_start,
    )
    actions = decide_pr_actions(pr, ["mhenrique94"], NOW)
    assert any(
        action.kind == "comment"
        and format_marker(
            "pr-maintainer",
            digest_for("new-sha", ["re_review"], clock_start),
            "first",
            NOW,
        )
        in (action.body or "")
        for action in actions
    )
    assert any(
        action.kind == "add_label" and action.label == LABEL_WAITING_MAINTAINER
        for action in actions
    )


def test_waiting_maintainer_re_review_anchor_falls_back_to_review_time_without_push_timestamp():
    submitted = NOW - timedelta(days=2)
    pr = make_pr(
        review_decision="CHANGES_REQUESTED",
        reviews=(make_review(submitted_at=submitted, commit_id="old-sha"),),
        head_sha="new-sha",
        last_force_push_at=None,
    )
    actions = decide_pr_actions(pr, ["mhenrique94"], NOW)
    assert any(
        format_marker(
            "pr-maintainer",
            digest_for("new-sha", ["re_review"], submitted),
            "first",
            NOW,
        )
        in (action.body or "")
        for action in actions
        if action.kind == "comment"
    )


def test_waiting_maintainer_merge_reason():
    submitted = NOW - timedelta(days=2)
    pr = make_pr(
        review_decision="APPROVED",
        merge_state_status="CLEAN",
        required_checks_green=True,
        reviews=(
            make_review(
                state="APPROVED",
                submitted_at=submitted,
            ),
        ),
    )
    actions = decide_pr_actions(pr, ["mhenrique94"], NOW)
    assert any(
        action.kind == "comment"
        and format_marker(
            "pr-maintainer",
            digest_for("sha-head", ["merge"], submitted),
            "first",
            NOW,
        )
        in (action.body or "")
        for action in actions
    )
    assert "close_pr" not in kinds(actions)


def test_waiting_maintainer_workflow_approval_reason_links_run():
    created = NOW - timedelta(days=2)
    pr = make_pr(
        is_draft=True,
        review_decision=None,
        required_checks_green=None,
        created_at=created,
        workflow_runs=(WorkflowRun(id=555, status="action_required", created_at=created),),
    )
    actions = decide_pr_actions(pr, ["mhenrique94"], NOW)
    comments = [action for action in actions if action.kind == "comment"]
    assert len(comments) == 1
    body = comments[0].body or ""
    assert "/actions/runs/555" in body
    assert (
        format_marker(
            "pr-maintainer",
            digest_for("sha-head", ["workflow_approval"], created),
            "first",
            NOW,
        )
        in body
    )


def test_waiting_maintainer_multiple_reasons_consolidated_in_single_comment():
    created = NOW - timedelta(days=2)
    pr = make_pr(
        review_decision="REVIEW_REQUIRED",
        created_at=created,
        required_checks_green=True,
        workflow_runs=(WorkflowRun(id=555, status="action_required", created_at=created),),
    )
    actions = decide_pr_actions(pr, ["mhenrique94"], NOW)
    comments = [action for action in actions if action.kind == "comment"]
    assert len(comments) == 1
    body = comments[0].body or ""
    assert "review" in body and "workflow_approval" in body
    assert (
        format_marker(
            "pr-maintainer",
            digest_for("sha-head", ["review", "workflow_approval"], created),
            "first",
            NOW,
        )
        in body
    )


def test_waiting_maintainer_removes_label_when_action_completed():
    pr = make_pr(
        review_decision="APPROVED",
        merge_state_status="BLOCKED",
        reviews=(
            make_review(
                state="APPROVED",
                submitted_at=NOW - timedelta(days=1),
            ),
        ),
        labels={LABEL_WAITING_MAINTAINER: None},
    )
    actions = decide_pr_actions(pr, ["mhenrique94"], NOW)
    assert kinds(actions) == ["remove_label"]
    assert actions[0].label == LABEL_WAITING_MAINTAINER


def test_waiting_maintainer_human_label_fallback_avoids_duplicate_first_reminder():
    clock_start = NOW - timedelta(days=5)
    label_time = NOW - timedelta(days=3)
    pr = make_pr(
        review_decision="REVIEW_REQUIRED",
        created_at=clock_start,
        required_checks_green=True,
        labels={
            LABEL_WAITING_MAINTAINER: LabelEvent(
                label=LABEL_WAITING_MAINTAINER,
                labeled_at=label_time,
                actor="human-maintainer",
            )
        },
    )
    assert decide_pr_actions(pr, ["mhenrique94"], NOW - timedelta(days=2)) == []
    actions = decide_pr_actions(pr, ["mhenrique94"], NOW)
    digest = digest_for("sha-head", ["review"], clock_start)
    assert any(
        format_marker("pr-maintainer", digest, "second", NOW) in (action.body or "")
        for action in actions
        if action.kind == "comment"
    )


def test_waiting_maintainer_bot_or_early_label_ignored_for_deadlines():
    clock_start = NOW - timedelta(days=5)
    for event in (
        LabelEvent(
            label=LABEL_WAITING_MAINTAINER,
            labeled_at=NOW - timedelta(days=3),
            actor="github-actions[bot]",
        ),
        LabelEvent(
            label=LABEL_WAITING_MAINTAINER,
            labeled_at=NOW - timedelta(days=4),
            actor="human-maintainer",
        ),
    ):
        pr = make_pr(
            review_decision="REVIEW_REQUIRED",
            created_at=clock_start,
            required_checks_green=True,
            labels={LABEL_WAITING_MAINTAINER: event},
        )
        actions = decide_pr_actions(pr, ["mhenrique94"], NOW - timedelta(days=2))
        assert any(
            action.kind == "comment"
            and format_marker(
                "pr-maintainer",
                digest_for("sha-head", ["review"], clock_start),
                "first",
                NOW - timedelta(days=2),
            )
            in (action.body or "")
            for action in actions
        )


def test_waiting_maintainer_review_anchor_uses_checks_completion_and_force_push():
    pr_checks = make_pr(
        review_decision="REVIEW_REQUIRED",
        created_at=NOW - timedelta(days=10),
        required_checks_green=True,
        required_checks_completed_at=NOW - timedelta(days=2),
    )
    actions = decide_pr_actions(pr_checks, ["mhenrique94"], NOW)
    assert any(
        format_marker(
            "pr-maintainer",
            digest_for("sha-head", ["review"], NOW - timedelta(days=2)),
            "first",
            NOW,
        )
        in (action.body or "")
        for action in actions
        if action.kind == "comment"
    )

    pr_push = make_pr(
        review_decision="REVIEW_REQUIRED",
        created_at=NOW - timedelta(days=10),
        required_checks_green=True,
        last_force_push_at=NOW - timedelta(days=1),
    )
    assert decide_pr_actions(pr_push, ["mhenrique94"], NOW) == []


def test_waiting_maintainer_never_closes_even_when_very_old():
    clock_start = NOW - timedelta(days=100)
    digest = digest_for("sha-head", ["review"], clock_start)
    pr = make_pr(
        review_decision="REVIEW_REQUIRED",
        created_at=clock_start,
        required_checks_green=True,
        labels={LABEL_WAITING_MAINTAINER: None},
        comments=(marker_comment("pr-maintainer", digest, "weekly", NOW - timedelta(days=7)),),
    )
    actions = decide_pr_actions(pr, ["mhenrique94"], NOW)
    assert "close_pr" not in kinds(actions)
    assert all(action.label != LABEL_WAITING_AUTHOR for action in actions)


# --- decide_pr_actions: liberação de issues vinculadas ---


def closing_pr_with_linked_issues(linked_issues):
    return make_pr(
        reviews=(make_review(submitted_at=NOW - timedelta(days=14)),),
        labels={LABEL_WAITING_AUTHOR: None},
        comments=(marker_comment("pr-author", "10", "reminded", NOW - timedelta(days=7)),),
        linked_issues=tuple(linked_issues),
    )


def make_linked_issue(**overrides) -> LinkedIssue:
    defaults = dict(
        number=77,
        state="OPEN",
        assignees=("author",),
        labels=(),
        other_open_prs=(),
        comments=(),
    )
    defaults.update(overrides)
    return LinkedIssue(**defaults)


def test_closing_pr_releases_linked_issue_of_author():
    pr = closing_pr_with_linked_issues([make_linked_issue(number=77)])
    actions = decide_pr_actions(pr, ["mhenrique94"], NOW)

    comments = [a for a in actions if a.kind == "comment"]
    assert len(comments) == 2
    issue_comment = next(a for a in comments if a.item == "issue")
    assert issue_comment.number == 77
    assert issue_comment.origin == "pr:42"
    expected_marker = format_marker("linked-issue-release", "42", "released", NOW)
    assert expected_marker in (issue_comment.body or "")
    assert "livre" in (issue_comment.body or "")
    assert "free" in (issue_comment.body or "")

    unassign = next(a for a in actions if a.kind == "unassign")
    assert unassign.number == 77
    assert unassign.assignee == "author"
    assert unassign.origin == "pr:42"
    assert kinds(actions).index("comment") < kinds(actions).index("unassign")
    assert kinds(actions)[-1] == "close_pr"


def test_closing_pr_skips_linked_issue_with_do_not_close_or_other_open_pr_or_closed():
    pr = closing_pr_with_linked_issues(
        [
            make_linked_issue(number=71, labels=(LABEL_DO_NOT_CLOSE,)),
            make_linked_issue(number=72, other_open_prs=(99,)),
            make_linked_issue(number=73, state="CLOSED"),
            make_linked_issue(number=74, assignees=("someone-else",)),
            make_linked_issue(number=75),
        ]
    )
    actions = decide_pr_actions(pr, ["mhenrique94"], NOW)
    issue_actions = [a for a in actions if a.item == "issue"]
    assert {a.number for a in issue_actions} == {75}
    assert any(a.kind == "comment" and a.number == 75 and a.item == "issue" for a in issue_actions)
    assert any(
        a.kind == "unassign" and a.number == 75 and a.assignee == "author" for a in issue_actions
    )


def test_closing_pr_release_marker_resumes_only_unassign():
    pr = closing_pr_with_linked_issues(
        [
            make_linked_issue(
                number=77,
                comments=(
                    marker_comment(
                        "linked-issue-release", "42", "released", NOW - timedelta(days=1)
                    ),
                ),
            )
        ]
    )
    actions = decide_pr_actions(pr, ["mhenrique94"], NOW)
    issue_actions = [a for a in actions if a.item == "issue"]
    assert kinds(issue_actions) == ["unassign"]
    assert issue_actions[0].assignee == "author"


def test_closed_marker_partial_recovery_releases_pending_linked_issues_before_close():
    pr = make_pr(
        reviews=(make_review(submitted_at=NOW - timedelta(days=20)),),
        labels={LABEL_WAITING_AUTHOR: None},
        comments=(marker_comment("pr-author", "10", "closed", NOW - timedelta(days=1)),),
        linked_issues=(
            make_linked_issue(number=77),
            make_linked_issue(
                number=78,
                comments=(
                    marker_comment(
                        "linked-issue-release", "42", "released", NOW - timedelta(days=1)
                    ),
                ),
            ),
        ),
    )
    actions = decide_pr_actions(pr, ["mhenrique94"], NOW)
    assert kinds(actions) == [
        "comment",
        "remove_label",
        "unassign",
        "unassign",
        "close_pr",
    ]
    assert actions[0].item == "issue" and actions[0].number == 77
    assert {a.number for a in actions if a.kind == "unassign"} == {77, 78}


def test_closing_pr_skip_linked_issue_if_do_not_close_appears_on_recovery():
    pr = make_pr(
        reviews=(make_review(submitted_at=NOW - timedelta(days=20)),),
        labels={LABEL_WAITING_AUTHOR: None},
        comments=(marker_comment("pr-author", "10", "closed", NOW - timedelta(days=1)),),
        linked_issues=(
            make_linked_issue(
                number=77,
                labels=(LABEL_DO_NOT_CLOSE,),
                comments=(
                    marker_comment(
                        "linked-issue-release", "42", "released", NOW - timedelta(days=1)
                    ),
                ),
            ),
        ),
    )
    actions = decide_pr_actions(pr, ["mhenrique94"], NOW)
    assert kinds(actions) == ["remove_label", "close_pr"]
    assert all(a.item == "pr" for a in actions)


# --- decide_issue_actions: waiting-assignee ---


def make_issue_with_assignment(assigned_at, **overrides) -> IssueSnapshot:
    defaults = dict(
        assignees=("dev",),
        assignment_events=(AssignmentEvent(assignee="dev", assigned_at=assigned_at),),
    )
    defaults.update(overrides)
    return make_issue(**defaults)


def test_waiting_assignee_warning_at_five_days():
    issue = make_issue_with_assignment(NOW - timedelta(days=5))
    actions = decide_issue_actions(issue, NOW)
    assert kinds(actions) == ["comment", "add_label"]
    comment = actions[0]
    assert comment.origin == "issue:7"
    assert comment.item == "issue"
    assert comment.number == 7
    body = comment.body or ""
    assert format_marker("waiting-assignee", "dev", "warned", NOW) in body
    assert "@dev" in body
    assert "5 dias" in body and "5 days" in body
    assert "Português" in body and "English" in body
    assert actions[1].label == LABEL_WAITING_ASSIGNEE


def test_waiting_assignee_no_warning_before_five_days():
    issue = make_issue_with_assignment(NOW - timedelta(days=4))
    assert decide_issue_actions(issue, NOW) == []


def test_waiting_assignee_warning_does_not_duplicate_when_label_exists():
    issue = make_issue_with_assignment(
        NOW - timedelta(days=5),
        labels={LABEL_WAITING_ASSIGNEE: None},
    )
    actions = decide_issue_actions(issue, NOW)
    assert kinds(actions) == ["comment"]


def test_waiting_assignee_release_at_seven_days_after_effective_warning():
    issue = make_issue_with_assignment(
        NOW - timedelta(days=7),
        labels={LABEL_WAITING_ASSIGNEE: None},
        comments=(marker_comment("waiting-assignee", "dev", "warned", NOW - timedelta(days=2)),),
    )
    actions = decide_issue_actions(issue, NOW)
    assert kinds(actions) == ["comment", "remove_label", "unassign"]
    body = actions[0].body or ""
    assert format_marker("waiting-assignee", "dev", "unassigned", NOW) in body
    assert "@dev" in body
    assert "livre" in body and "free" in body
    unassign = next(a for a in actions if a.kind == "unassign")
    assert unassign.assignee == "dev"
    assert unassign.number == 7
    assert unassign.origin == "issue:7"


def test_waiting_assignee_without_prior_warning_only_warns_never_releases():
    issue = make_issue_with_assignment(NOW - timedelta(days=20))
    actions = decide_issue_actions(issue, NOW)
    assert "unassign" not in kinds(actions)
    assert any(
        action.kind == "comment"
        and format_marker("waiting-assignee", "dev", "warned", NOW) in (action.body or "")
        for action in actions
    )


def test_waiting_assignee_progress_comment_resets_clock_and_removes_stale_label():
    issue = make_issue_with_assignment(
        NOW - timedelta(days=10),
        labels={LABEL_WAITING_ASSIGNEE: None},
        comments=(
            marker_comment("waiting-assignee", "dev", "warned", NOW - timedelta(days=8)),
            Comment(
                author="dev",
                author_association="NONE",
                body="Working on it",
                created_at=NOW - timedelta(days=3),
            ),
        ),
    )
    actions = decide_issue_actions(issue, NOW)
    assert kinds(actions) == ["remove_label"]
    assert actions[0].label == LABEL_WAITING_ASSIGNEE


def test_waiting_assignee_bot_comment_does_not_reset_clock():
    issue = make_issue_with_assignment(
        NOW - timedelta(days=10),
        labels={LABEL_WAITING_ASSIGNEE: None},
        comments=(
            marker_comment("waiting-assignee", "dev", "warned", NOW - timedelta(days=5)),
            Comment(
                author="github-actions[bot]",
                author_association="NONE",
                body="onboarding",
                created_at=NOW - timedelta(days=1),
            ),
        ),
    )
    actions = decide_issue_actions(issue, NOW)
    assert "unassign" in kinds(actions)
    assert kinds(actions) == ["comment", "remove_label", "unassign"]


def test_waiting_assignee_open_linked_pr_exempts_assignee_even_if_before_assignment():
    issue = make_issue_with_assignment(
        NOW - timedelta(days=20),
        labels={LABEL_WAITING_ASSIGNEE: None},
        linked_prs=(
            LinkedPR(
                number=88,
                author="DEV",
                state="OPEN",
                is_draft=True,
                created_at=NOW - timedelta(days=40),
            ),
        ),
    )
    actions = decide_issue_actions(issue, NOW)
    assert kinds(actions) == ["remove_label"]
    assert all(a.kind not in {"comment", "unassign"} for a in actions)


def test_waiting_assignee_closed_or_other_author_pr_does_not_exempt():
    issue = make_issue_with_assignment(
        NOW - timedelta(days=5),
        linked_prs=(
            LinkedPR(
                number=88,
                author="dev",
                state="CLOSED",
                is_draft=False,
                created_at=NOW - timedelta(days=40),
            ),
            LinkedPR(
                number=89,
                author="someone-else",
                state="OPEN",
                is_draft=False,
                created_at=NOW - timedelta(days=40),
            ),
        ),
    )
    actions = decide_issue_actions(issue, NOW)
    assert any(a.kind == "comment" for a in actions)


def test_waiting_assignee_closed_linked_pr_returns_to_assignment_anchor():
    issue = make_issue_with_assignment(
        NOW - timedelta(days=10),
        comments=(
            Comment(
                author="dev",
                author_association="NONE",
                body="progress",
                created_at=NOW - timedelta(days=6),
            ),
        ),
        linked_prs=(
            LinkedPR(
                number=88,
                author="dev",
                state="CLOSED",
                is_draft=False,
                created_at=NOW - timedelta(days=8),
            ),
        ),
    )
    actions = decide_issue_actions(issue, NOW)
    assert any(a.kind == "comment" for a in actions)
    assert format_marker("waiting-assignee", "dev", "warned", NOW) in (actions[0].body or "")


def test_waiting_assignee_multiple_assignees_evaluated_individually():
    issue = make_issue(
        assignees=("active", "inactive"),
        assignment_events=(
            AssignmentEvent("active", NOW - timedelta(days=6)),
            AssignmentEvent("inactive", NOW - timedelta(days=6)),
        ),
        comments=(
            Comment(
                author="active",
                author_association="NONE",
                body="progress",
                created_at=NOW - timedelta(days=1),
            ),
        ),
    )
    actions = decide_issue_actions(issue, NOW)
    comments = [a for a in actions if a.kind == "comment"]
    assert len(comments) == 1
    assert "@inactive" in (comments[0].body or "")
    assert "@active" not in (comments[0].body or "")
    assert any(a.kind == "add_label" and a.label == LABEL_WAITING_ASSIGNEE for a in actions)


def test_waiting_assignee_release_one_assignee_keeps_label_for_warned_other():
    issue = make_issue(
        assignees=("warned", "releasing"),
        labels={LABEL_WAITING_ASSIGNEE: None},
        assignment_events=(
            AssignmentEvent("warned", NOW - timedelta(days=10)),
            AssignmentEvent("releasing", NOW - timedelta(days=10)),
        ),
        comments=(
            marker_comment("waiting-assignee", "warned", "warned", NOW - timedelta(days=1)),
            marker_comment("waiting-assignee", "releasing", "warned", NOW - timedelta(days=3)),
        ),
    )
    actions = decide_issue_actions(issue, NOW)
    assert any(
        a.kind == "comment"
        and format_marker("waiting-assignee", "releasing", "unassigned", NOW) in (a.body or "")
        for a in actions
    )
    assert any(a.kind == "unassign" and a.assignee == "releasing" for a in actions)
    assert not any(a.kind == "unassign" and a.assignee == "warned" for a in actions)
    assert not any(a.kind == "remove_label" and a.label == LABEL_WAITING_ASSIGNEE for a in actions)
    assert any(a.kind == "comment" and "@warned" not in (a.body or "") for a in actions)


def test_waiting_assignee_label_removed_when_no_assignee_warned():
    issue = make_issue_with_assignment(
        NOW - timedelta(days=1),
        labels={LABEL_WAITING_ASSIGNEE: None},
    )
    actions = decide_issue_actions(issue, NOW)
    assert kinds(actions) == ["remove_label"]
    assert actions[0].label == LABEL_WAITING_ASSIGNEE


def test_waiting_assignee_maintainer_comment_suspends_release():
    issue = make_issue_with_assignment(
        NOW - timedelta(days=10),
        labels={LABEL_WAITING_ASSIGNEE: None},
        comments=(
            marker_comment("waiting-assignee", "dev", "warned", NOW - timedelta(days=3)),
            Comment(
                author="maintainer",
                author_association="MEMBER",
                body="Let us give this another day",
                created_at=NOW - timedelta(days=1),
            ),
        ),
    )
    assert decide_issue_actions(issue, NOW) == []


def test_waiting_assignee_maintainer_comment_by_configured_login_suspends_release():
    issue = make_issue_with_assignment(
        NOW - timedelta(days=10),
        labels={LABEL_WAITING_ASSIGNEE: None},
        comments=(
            marker_comment("waiting-assignee", "dev", "warned", NOW - timedelta(days=3)),
            Comment(
                author="configured-mod",
                author_association="NONE",
                body="Handling with contributor",
                created_at=NOW - timedelta(days=1),
            ),
        ),
    )
    assert decide_issue_actions(issue, NOW, maintainers=("configured-mod",)) == []


def test_waiting_assignee_non_maintainer_comment_does_not_suspend():
    issue = make_issue_with_assignment(
        NOW - timedelta(days=10),
        labels={LABEL_WAITING_ASSIGNEE: None},
        comments=(
            marker_comment("waiting-assignee", "dev", "warned", NOW - timedelta(days=3)),
            Comment(
                author="random",
                author_association="NONE",
                body="just watching",
                created_at=NOW - timedelta(days=1),
            ),
        ),
    )
    actions = decide_issue_actions(issue, NOW)
    assert "unassign" in kinds(actions)


def test_waiting_assignee_maintainer_comment_before_warning_does_not_suspend():
    issue = make_issue_with_assignment(
        NOW - timedelta(days=10),
        labels={LABEL_WAITING_ASSIGNEE: None},
        comments=(
            Comment(
                author="maintainer",
                author_association="MEMBER",
                body="old note",
                created_at=NOW - timedelta(days=4),
            ),
            marker_comment("waiting-assignee", "dev", "warned", NOW - timedelta(days=3)),
        ),
    )
    actions = decide_issue_actions(issue, NOW)
    assert "unassign" in kinds(actions)


def test_waiting_assignee_unassigned_marker_resumes_only_unassign():
    issue = make_issue_with_assignment(
        NOW - timedelta(days=10),
        comments=(
            marker_comment("waiting-assignee", "dev", "unassigned", NOW - timedelta(days=1)),
        ),
    )
    actions = decide_issue_actions(issue, NOW)
    assert kinds(actions) == ["unassign"]
    assert actions[0].assignee == "dev"


def test_waiting_assignee_without_assigned_event_or_bot_assignee_is_ignored():
    assert decide_issue_actions(make_issue(assignment_events=()), NOW) == []
    assert (
        decide_issue_actions(
            make_issue(
                assignees=("dependabot[bot]",),
                assignment_events=(AssignmentEvent("dependabot[bot]", NOW - timedelta(days=30)),),
            ),
            NOW,
        )
        == []
    )


def test_waiting_assignee_do_not_close_ignores_everything():
    issue = make_issue_with_assignment(
        NOW - timedelta(days=30),
        labels={LABEL_DO_NOT_CLOSE: None, LABEL_WAITING_ASSIGNEE: None},
        comments=(marker_comment("waiting-assignee", "dev", "warned", NOW - timedelta(days=20)),),
    )
    assert decide_issue_actions(issue, NOW) == []


def test_waiting_assignee_human_label_fallback_after_threshold_uses_label_time():
    anchor = NOW - timedelta(days=8)
    label_time = NOW - timedelta(days=3)
    issue = make_issue_with_assignment(
        anchor,
        labels={
            LABEL_WAITING_ASSIGNEE: LabelEvent(
                label=LABEL_WAITING_ASSIGNEE,
                labeled_at=label_time,
                actor="human-maintainer",
            )
        },
    )
    assert decide_issue_actions(issue, NOW - timedelta(days=2)) == []
    actions = decide_issue_actions(issue, NOW)
    assert any(
        a.kind == "comment"
        and format_marker("waiting-assignee", "dev", "unassigned", NOW) in (a.body or "")
        for a in actions
    )
    assert any(a.kind == "unassign" and a.assignee == "dev" for a in actions)


def test_waiting_assignee_bot_or_early_label_ignored_for_deadlines():
    anchor = NOW - timedelta(days=8)
    for event in (
        LabelEvent(
            label=LABEL_WAITING_ASSIGNEE,
            labeled_at=NOW - timedelta(days=3),
            actor="github-actions[bot]",
        ),
        LabelEvent(
            label=LABEL_WAITING_ASSIGNEE,
            labeled_at=NOW - timedelta(days=5),
            actor="human-maintainer",
        ),
    ):
        issue = make_issue_with_assignment(
            anchor,
            labels={LABEL_WAITING_ASSIGNEE: event},
        )
        actions = decide_issue_actions(issue, NOW)
        assert any(
            a.kind == "comment"
            and format_marker("waiting-assignee", "dev", "warned", NOW) in (a.body or "")
            for a in actions
        )
        assert "unassign" not in kinds(actions)


# --- GitHubClient: transporte, retry, rate limit e paginação ---


def response(status, body=None, headers=None) -> HttpResponse:
    if isinstance(body, (dict, list)):
        payload = json.dumps(body).encode()
    elif isinstance(body, str):
        payload = body.encode()
    else:
        payload = body or b""
    return HttpResponse(
        status=status,
        headers=headers or {},
        body=payload,
    )


def make_client(transport, token="test-token"):
    sleeps = []
    client = GitHubClient(
        token=token,
        owner="acme",
        repo="repo",
        transport=transport,
        sleep_fn=sleeps.append,
    )
    return client, sleeps


def test_client_paginates_with_per_page_100_and_auth_header():
    calls = []

    def transport(method, url, headers, body, timeout):
        calls.append((method, url, headers, body))
        query = parse_qs(urlparse(url).query)
        assert query["per_page"] == ["100"]
        page = int(query["page"][0])
        if page == 1:
            return response(200, [{"name": f"label-{index}"} for index in range(100)])
        return response(200, [{"name": "last"}])

    client, _ = make_client(transport)
    labels = client.list_repo_labels()
    assert len(labels) == 101
    assert "last" in labels
    assert calls[0][0] == "GET"
    assert calls[0][2]["Authorization"] == "Bearer test-token"
    assert "per_page=100" in calls[0][1]


def test_client_graphql_http_200_with_errors_raises():
    def transport(method, url, headers, body, timeout):
        assert url.endswith("/graphql")
        return response(
            200,
            {"errors": [{"message": "boom"}], "data": {"repository": None}},
        )

    client, _ = make_client(transport)
    with pytest.raises(GraphQLError, match="boom"):
        client._graphql("query { viewer { login } }", {})


def test_client_retries_reads_on_5xx_with_backoff():
    calls = 0

    def transport(method, url, headers, body, timeout):
        nonlocal calls
        calls += 1
        if calls < 3:
            return response(500, {"message": "server error"})
        return response(200, [{"name": "ok"}])

    client, sleeps = make_client(transport)
    assert client.list_repo_labels() == {"ok"}
    assert calls == 3
    assert sleeps == [1, 2]


def test_client_retries_reads_on_timeout_and_gives_up_after_three_attempts():
    attempts = 0

    def transport_timeout_then_ok(method, url, headers, body, timeout):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise TimeoutError("timed out")
        return response(200, [{"name": "ok"}])

    client, sleeps = make_client(transport_timeout_then_ok)
    assert client.list_repo_labels() == {"ok"}
    assert attempts == 2
    assert sleeps == [1]

    def always_timeout(method, url, headers, body, timeout):
        raise TimeoutError("timed out")

    client2, sleeps2 = make_client(always_timeout)
    with pytest.raises(ApiError):
        client2.list_repo_labels()
    assert sleeps2 == [1, 2]


def test_client_does_not_retry_comment_on_timeout_or_5xx():
    calls = []

    def timeout_transport(method, url, headers, body, timeout):
        calls.append((method, url, body))
        raise TimeoutError("ambiguous")

    client, sleeps = make_client(timeout_transport)
    action = Action(
        kind="comment",
        origin="pr:1",
        item="pr",
        number=1,
        body="hello",
    )
    with pytest.raises(ApiError):
        client.apply(action)
    assert len(calls) == 1
    assert sleeps == []

    calls.clear()

    def error_transport(method, url, headers, body, timeout):
        calls.append((method, url, body))
        return response(502, {"message": "bad gateway"})

    client2, sleeps2 = make_client(error_transport)
    with pytest.raises(ApiError):
        client2.apply(action)
    assert len(calls) == 1
    assert sleeps2 == []


def test_client_retries_idempotent_mutations():
    calls = 0

    def transport(method, url, headers, body, timeout):
        nonlocal calls
        calls += 1
        if calls == 1:
            return response(500, {"message": "oops"})
        return response(200, {"ok": True})

    client, sleeps = make_client(transport)
    client.apply(
        Action(
            kind="add_label",
            origin="pr:1",
            item="pr",
            number=1,
            label=LABEL_WAITING_AUTHOR,
        )
    )
    assert calls == 2
    assert sleeps == [1]

    calls = 0
    sleeps.clear()

    def transport_unassign(method, url, headers, body, timeout):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise TimeoutError("retry me")
        return response(204)

    client2, sleeps2 = make_client(transport_unassign)
    client2.apply(
        Action(
            kind="unassign",
            origin="issue:7",
            item="issue",
            number=7,
            assignee="dev",
        )
    )
    assert calls == 2
    assert sleeps2 == [1]


def test_client_rate_limit_small_retry_after_retries_then_succeeds():
    calls = 0

    def transport(method, url, headers, body, timeout):
        nonlocal calls
        calls += 1
        if calls == 1:
            return response(
                429,
                {"message": "rate limited"},
                headers={"Retry-After": "1"},
            )
        return response(200, [{"name": "ok"}])

    client, sleeps = make_client(transport)
    assert client.list_repo_labels() == {"ok"}
    assert calls == 2
    assert sleeps == [1]


def test_client_rate_limit_without_viable_wait_aborts_immediately():
    calls = []

    def transport_no_headers(method, url, headers, body, timeout):
        calls.append(1)
        return response(
            403,
            {"message": "API rate limit exceeded"},
            headers={"X-RateLimit-Remaining": "0"},
        )

    client, sleeps = make_client(transport_no_headers)
    with pytest.raises(RateLimitError):
        client.list_repo_labels()
    assert len(calls) == 1
    assert sleeps == []

    def transport_large_retry(method, url, headers, body, timeout):
        calls.append(1)
        return response(
            429,
            {"message": "rate limited"},
            headers={"Retry-After": "3600"},
        )

    calls.clear()
    client2, sleeps2 = make_client(transport_large_retry)
    with pytest.raises(RateLimitError):
        client2.list_repo_labels()
    assert len(calls) == 1
    assert sleeps2 == []

    def transport_persistent_small(method, url, headers, body, timeout):
        calls.append(1)
        return response(
            429,
            {"message": "rate limited"},
            headers={"Retry-After": "1"},
        )

    calls.clear()
    client3, sleeps3 = make_client(transport_persistent_small)
    with pytest.raises(RateLimitError):
        client3.list_repo_labels()
    assert len(calls) == 3
    assert sleeps3 == [1, 1]


def test_client_non_rate_limit_403_is_not_retried():
    calls = 0

    def transport(method, url, headers, body, timeout):
        nonlocal calls
        calls += 1
        return response(403, {"message": "forbidden"})

    client, sleeps = make_client(transport)
    with pytest.raises(ApiError):
        client.list_repo_labels()
    assert calls == 1
    assert sleeps == []


def test_client_never_logs_or_leaks_token(caplog):
    token = "ghs_superSecretToken123456"

    def transport(method, url, headers, body, timeout):
        raise RuntimeError(f"failed with {token}")

    client, _ = make_client(transport, token=token)
    with caplog.at_level("DEBUG"):
        with pytest.raises(ApiError) as excinfo:
            client.list_repo_labels()
    assert token not in str(excinfo.value)
    assert token not in caplog.text
    assert "***" in str(excinfo.value)


def test_client_apply_comment_sends_expected_request_and_does_not_use_commits_endpoint():
    calls = []

    def transport(method, url, headers, body, timeout):
        calls.append((method, url, headers, json.loads(body) if body else None))
        return response(201, {"id": 1})

    client, _ = make_client(transport)
    client.apply(
        Action(
            kind="comment",
            origin="pr:4",
            item="pr",
            number=4,
            body="hello",
        )
    )
    method, url, headers, payload = calls[0]
    assert method == "POST"
    assert url.endswith("/repos/acme/repo/issues/4/comments")
    assert payload == {"body": "hello"}
    assert headers["Content-Type"] == "application/json"
    assert "/commits" not in url


# --- Coletores de snapshot ---


def iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def pr_graphql_payload(node: dict):
    return {"data": {"repository": {"pullRequest": node}}}


def issue_graphql_payload(node: dict):
    return {"data": {"repository": {"issue": node}}}


def default_pr_node(**overrides):
    node = {
        "number": 42,
        "url": "https://github.com/acme/repo/pull/42",
        "author": {"login": "author"},
        "isDraft": False,
        "headRefOid": "sha-head",
        "baseRefName": "main",
        "createdAt": iso(NOW - timedelta(days=30)),
        "body": "",
        "reviewDecision": "REVIEW_REQUIRED",
        "mergeStateStatus": "BLOCKED",
        "labels": {"nodes": []},
        "closingIssuesReferences": {"nodes": []},
        "commits": {"nodes": [{"commit": {"statusCheckRollup": {"contexts": {"nodes": []}}}}]},
    }
    node.update(overrides)
    return node


def default_issue_node(number=77, **overrides):
    node = {
        "number": number,
        "url": f"https://github.com/acme/repo/issues/{number}",
        "state": "OPEN",
        "labels": {"nodes": []},
        "assignees": {"nodes": []},
        "closedByPullRequestsReferences": {"nodes": []},
    }
    node.update(overrides)
    return node


def base_pr_rest_routes(number=42, head_sha="sha-head", base="main"):
    return {
        ("GET", f"/repos/acme/repo/pulls/{number}/reviews"): [],
        ("GET", f"/repos/acme/repo/issues/{number}/comments"): [],
        ("GET", f"/repos/acme/repo/pulls/{number}/comments"): [],
        ("GET", f"/repos/acme/repo/issues/{number}/timeline"): [],
        (
            "GET",
            "/repos/acme/repo/actions/runs",
        ): {"total_count": 0, "workflow_runs": []},
        ("GET", f"/repos/acme/repo/rules/branches/{base}"): [],
    }


def client_with_fixtures(graphql_handler, rest_routes):
    calls = []

    def transport(method, url, headers, body, timeout):
        parsed = urlparse(url)
        path = parsed.path
        query = parse_qs(parsed.query)
        calls.append((method, url, headers, body, query))
        if path == "/graphql":
            payload = json.loads(body)
            result = graphql_handler(payload)
            if isinstance(result, HttpResponse):
                return result
            return response(200, result)
        value = rest_routes.get((method, path))
        if value is None:
            raise AssertionError(f"Unexpected request {method} {url}")
        if callable(value):
            value = value(query)
        if isinstance(value, HttpResponse):
            return value
        return response(200, value)

    client, sleeps = make_client(transport)
    return client, calls, sleeps


def test_get_pull_request_collects_snapshot_linked_issues_and_checks():
    pr_node = default_pr_node(
        labels={"nodes": [{"name": "waiting-author"}]},
        body="Closes #77",
        closingIssuesReferences={"nodes": [{"number": 77}]},
        reviewDecision="CHANGES_REQUESTED",
        commits={
            "nodes": [
                {
                    "commit": {
                        "statusCheckRollup": {
                            "contexts": {
                                "nodes": [
                                    {
                                        "__typename": "CheckRun",
                                        "name": "ci",
                                        "status": "COMPLETED",
                                        "conclusion": "SUCCESS",
                                        "completedAt": iso(
                                            datetime(
                                                2026,
                                                1,
                                                14,
                                                10,
                                                0,
                                                tzinfo=UTC,
                                            )
                                        ),
                                    },
                                    {
                                        "__typename": "StatusContext",
                                        "context": "deploy",
                                        "state": "SUCCESS",
                                        "createdAt": iso(
                                            datetime(
                                                2026,
                                                1,
                                                14,
                                                11,
                                                0,
                                                tzinfo=UTC,
                                            )
                                        ),
                                    },
                                ]
                            }
                        }
                    }
                }
            ]
        },
    )

    def graphql_handler(payload):
        variables = payload["variables"]
        if variables["number"] == 42:
            return {"data": {"repository": {"pullRequest": pr_node}}}
        if variables["number"] == 77:
            return issue_graphql_payload(
                default_issue_node(
                    number=77,
                    labels={"nodes": [{"name": "bug"}]},
                    assignees={"nodes": [{"login": "author"}]},
                )
            )
        raise AssertionError(f"unexpected graphql number {variables}")

    routes = base_pr_rest_routes()
    routes[("GET", "/repos/acme/repo/pulls/42/reviews")] = [
        {
            "id": 10,
            "user": {"login": "reviewer"},
            "state": "CHANGES_REQUESTED",
            "submitted_at": iso(NOW - timedelta(days=3)),
            "commit_id": "sha-head",
            "author_association": "MEMBER",
            "body": "please fix",
        }
    ]
    routes[("GET", "/repos/acme/repo/issues/42/comments")] = [
        {
            "user": {"login": "author"},
            "author_association": "NONE",
            "body": "comment",
            "created_at": iso(NOW - timedelta(days=2)),
        }
    ]
    routes[("GET", "/repos/acme/repo/pulls/42/comments")] = [
        {
            "user": {"login": "reviewer"},
            "author_association": "MEMBER",
            "body": "inline",
            "created_at": iso(NOW - timedelta(days=1)),
        }
    ]
    routes[("GET", "/repos/acme/repo/issues/42/timeline")] = [
        {
            "event": "labeled",
            "label": {"name": "waiting-author"},
            "actor": {"login": "human"},
            "created_at": iso(NOW - timedelta(days=5)),
        },
        {
            "event": "head_ref_force_pushed",
            "created_at": iso(NOW - timedelta(days=4)),
        },
        {
            "event": "ready_for_review",
            "created_at": iso(NOW - timedelta(days=6)),
        },
    ]
    routes[("GET", "/repos/acme/repo/actions/runs")] = {
        "total_count": 1,
        "workflow_runs": [
            {
                "id": 555,
                "status": "action_required",
                "created_at": iso(NOW - timedelta(days=1)),
            }
        ],
    }
    routes[("GET", "/repos/acme/repo/rules/branches/main")] = [
        {
            "type": "required_status_checks",
            "parameters": {"required_status_checks": [{"context": "ci"}]},
        }
    ]
    routes[("GET", "/repos/acme/repo/issues/77/timeline")] = [
        {
            "event": "cross-referenced",
            "source": {
                "issue": {
                    "number": 42,
                    "state": "open",
                    "user": {"login": "author"},
                    "draft": False,
                    "created_at": iso(NOW - timedelta(days=2)),
                    "pull_request": {"merged_at": None},
                }
            },
        },
        {
            "event": "cross-referenced",
            "source": {
                "issue": {
                    "number": 99,
                    "state": "open",
                    "user": {"login": "other"},
                    "draft": True,
                    "created_at": iso(NOW - timedelta(days=1)),
                    "pull_request": {"merged_at": None},
                }
            },
        },
        {
            "event": "cross-referenced",
            "source": {
                "issue": {
                    "number": 100,
                    "state": "closed",
                    "user": {"login": "other"},
                    "draft": False,
                    "created_at": iso(NOW - timedelta(days=2)),
                    "pull_request": {"merged_at": None},
                }
            },
        },
    ]
    routes[("GET", "/repos/acme/repo/issues/77/comments")] = [
        {
            "user": {"login": "github-actions[bot]"},
            "author_association": "NONE",
            "body": format_marker(
                "linked-issue-release", "42", "released", NOW - timedelta(days=1)
            ),
            "created_at": iso(NOW - timedelta(days=1)),
        }
    ]

    client, calls, _ = client_with_fixtures(graphql_handler, routes)
    snapshot = client.get_pull_request(42)

    assert snapshot.number == 42
    assert snapshot.url == "https://github.com/acme/repo/pull/42"
    assert snapshot.author == "author"
    assert snapshot.is_draft is False
    assert snapshot.head_sha == "sha-head"
    assert snapshot.base_ref == "main"
    assert snapshot.body == "Closes #77"
    assert snapshot.review_decision == "CHANGES_REQUESTED"
    assert snapshot.merge_state_status == "BLOCKED"
    assert snapshot.ready_for_review_at == NOW - timedelta(days=6)
    assert snapshot.last_force_push_at == NOW - timedelta(days=4)
    label_event = snapshot.labels["waiting-author"]
    assert label_event is not None
    assert label_event.actor == "human"
    assert label_event.labeled_at == NOW - timedelta(days=5)
    assert len(snapshot.reviews) == 1
    assert snapshot.reviews[0].id == 10
    assert snapshot.reviews[0].author == "reviewer"
    assert snapshot.reviews[0].state == "CHANGES_REQUESTED"
    assert snapshot.reviews[0].commit_id == "sha-head"
    assert snapshot.comments[0].author == "author"
    assert snapshot.review_comments[0].body == "inline"
    assert len(snapshot.workflow_runs) == 1
    assert snapshot.workflow_runs[0].id == 555
    assert snapshot.workflow_runs[0].status == "action_required"
    assert snapshot.required_checks_green is True
    assert snapshot.required_checks_completed_at == datetime(2026, 1, 14, 10, 0, tzinfo=UTC)
    assert len(snapshot.linked_issues) == 1
    linked = snapshot.linked_issues[0]
    assert linked.number == 77
    assert linked.state == "OPEN"
    assert linked.assignees == ("author",)
    assert linked.labels == ("bug",)
    assert linked.other_open_prs == (99,)
    assert any("linked-issue-release" in comment.body for comment in linked.comments)
    rest_calls = [url for method, url, *_ in calls if not url.endswith("/graphql")]
    assert not any("/commits" in url for url in rest_calls)


def test_collector_checks_ruleset_unavailable_uses_conservative_fallback():
    pr_node = default_pr_node(
        commits={
            "nodes": [
                {
                    "commit": {
                        "statusCheckRollup": {
                            "contexts": {
                                "nodes": [
                                    {
                                        "__typename": "CheckRun",
                                        "name": "ci",
                                        "status": "COMPLETED",
                                        "conclusion": "SUCCESS",
                                        "completedAt": iso(NOW - timedelta(hours=2)),
                                    },
                                    {
                                        "__typename": "StatusContext",
                                        "context": "deploy",
                                        "state": "PENDING",
                                        "createdAt": iso(NOW - timedelta(hours=1)),
                                    },
                                ]
                            }
                        }
                    }
                }
            ]
        }
    )
    routes = base_pr_rest_routes()
    routes[("GET", "/repos/acme/repo/rules/branches/main")] = HttpResponse(
        status=404, headers={}, body=b'{"message":"Not Found"}'
    )
    client, _, _ = client_with_fixtures(lambda payload: pr_graphql_payload(pr_node), routes)
    snapshot = client.get_pull_request(42)
    assert snapshot.required_checks_green is False

    pr_node_success = default_pr_node(
        commits={
            "nodes": [
                {
                    "commit": {
                        "statusCheckRollup": {
                            "contexts": {
                                "nodes": [
                                    {
                                        "__typename": "CheckRun",
                                        "name": "ci",
                                        "status": "COMPLETED",
                                        "conclusion": "NEUTRAL",
                                        "completedAt": iso(NOW),
                                    },
                                    {
                                        "__typename": "CheckRun",
                                        "name": "lint",
                                        "status": "COMPLETED",
                                        "conclusion": "SKIPPED",
                                        "completedAt": iso(NOW),
                                    },
                                ]
                            }
                        }
                    }
                }
            ]
        }
    )
    client2, _, _ = client_with_fixtures(
        lambda payload: pr_graphql_payload(pr_node_success), routes
    )
    snapshot2 = client2.get_pull_request(42)
    assert snapshot2.required_checks_green is True


def test_collector_checks_known_contexts_ignore_non_required_failures():
    completed_required = datetime(2026, 1, 14, 10, 0, tzinfo=UTC)
    pr_node = default_pr_node(
        commits={
            "nodes": [
                {
                    "commit": {
                        "statusCheckRollup": {
                            "contexts": {
                                "nodes": [
                                    {
                                        "__typename": "CheckRun",
                                        "name": "ci",
                                        "status": "COMPLETED",
                                        "conclusion": "SUCCESS",
                                        "completedAt": iso(completed_required),
                                    },
                                    {
                                        "__typename": "CheckRun",
                                        "name": "lint",
                                        "status": "COMPLETED",
                                        "conclusion": "FAILURE",
                                        "completedAt": iso(NOW),
                                    },
                                ]
                            }
                        }
                    }
                }
            ]
        }
    )
    routes = base_pr_rest_routes()
    routes[("GET", "/repos/acme/repo/rules/branches/main")] = [
        {
            "type": "required_status_checks",
            "parameters": {"required_status_checks": [{"context": "ci"}]},
        }
    ]
    client, _, _ = client_with_fixtures(lambda payload: pr_graphql_payload(pr_node), routes)
    snapshot = client.get_pull_request(42)
    assert snapshot.required_checks_green is True
    assert snapshot.required_checks_completed_at == completed_required


def test_collector_checks_unknown_when_rollup_unreadable_and_absent_checks_green():
    pr_node = default_pr_node()
    pr_node.pop("commits")
    routes = base_pr_rest_routes()
    client, _, _ = client_with_fixtures(lambda payload: pr_graphql_payload(pr_node), routes)
    snapshot = client.get_pull_request(42)
    assert snapshot.required_checks_green is None
    assert snapshot.required_checks_completed_at is None

    empty_node = default_pr_node()
    routes2 = base_pr_rest_routes()
    routes2[("GET", "/repos/acme/repo/rules/branches/main")] = [
        {
            "type": "required_status_checks",
            "parameters": {"required_status_checks": [{"context": "ci"}]},
        }
    ]
    client2, _, _ = client_with_fixtures(lambda payload: pr_graphql_payload(empty_node), routes2)
    snapshot2 = client2.get_pull_request(42)
    assert snapshot2.required_checks_green is True
    assert snapshot2.required_checks_completed_at is None


def test_get_pull_request_unions_closing_references_and_body_regex_same_repo():
    pr_node = default_pr_node(
        body=(
            "Fixes #78\n"
            "closes #77\n"
            "Resolves #79\n"
            "Closes other/repo#80\n"
            "Some text without references"
        ),
        closingIssuesReferences={"nodes": [{"number": 77}]},
    )
    requested_issue_numbers = []

    def graphql_handler(payload):
        variables = payload["variables"]
        if variables["number"] == 42:
            return pr_graphql_payload(pr_node)
        requested_issue_numbers.append(variables["number"])
        return issue_graphql_payload(default_issue_node(variables["number"]))

    routes = base_pr_rest_routes()
    for number in (77, 78, 79):
        routes[("GET", f"/repos/acme/repo/issues/{number}/timeline")] = []
        routes[("GET", f"/repos/acme/repo/issues/{number}/comments")] = []

    client, _, _ = client_with_fixtures(graphql_handler, routes)
    snapshot = client.get_pull_request(42)
    assert [linked.number for linked in snapshot.linked_issues] == [77, 78, 79]
    assert 80 not in requested_issue_numbers


def test_get_issue_collects_assignments_labels_linked_prs_and_comments():
    issue_node = default_issue_node(
        number=7,
        labels={"nodes": [{"name": "waiting-assignee"}, {"name": "do-not-close"}]},
        assignees={"nodes": [{"login": "dev"}]},
        closedByPullRequestsReferences={
            "nodes": [
                {
                    "number": 88,
                    "state": "OPEN",
                    "author": {"login": "dev"},
                    "isDraft": True,
                    "createdAt": iso(NOW - timedelta(days=2)),
                }
            ]
        },
    )
    routes = {
        ("GET", "/repos/acme/repo/issues/7/timeline"): [
            {
                "event": "labeled",
                "label": {"name": "waiting-assignee"},
                "actor": {"login": "human"},
                "created_at": iso(NOW - timedelta(days=4)),
            },
            {
                "event": "labeled",
                "label": {"name": "removed-label"},
                "actor": {"login": "human"},
                "created_at": iso(NOW - timedelta(days=4)),
            },
            {
                "event": "assigned",
                "assignee": {"login": "dev"},
                "created_at": iso(NOW - timedelta(days=3)),
            },
            {
                "event": "cross-referenced",
                "source": {
                    "issue": {
                        "number": 89,
                        "state": "open",
                        "user": {"login": "other"},
                        "draft": False,
                        "created_at": iso(NOW - timedelta(days=1)),
                        "pull_request": {"merged_at": None},
                    }
                },
            },
            {
                "event": "cross-referenced",
                "source": {
                    "issue": {
                        "number": 88,
                        "state": "open",
                        "user": {"login": "dev"},
                        "draft": True,
                        "created_at": iso(NOW - timedelta(days=2)),
                        "pull_request": {"merged_at": None},
                    }
                },
            },
            {
                "event": "cross-referenced",
                "source": {
                    "issue": {
                        "number": 90,
                        "state": "closed",
                        "user": {"login": "dev"},
                        "draft": False,
                        "created_at": iso(NOW - timedelta(days=5)),
                        "pull_request": {"merged_at": None},
                    }
                },
            },
        ],
        ("GET", "/repos/acme/repo/issues/7/comments"): [
            {
                "user": {"login": "dev"},
                "author_association": "NONE",
                "body": "progress",
                "created_at": iso(NOW - timedelta(days=1)),
            }
        ],
    }
    client, _, _ = client_with_fixtures(lambda payload: issue_graphql_payload(issue_node), routes)
    snapshot = client.get_issue(7)
    assert snapshot.number == 7
    assert snapshot.assignees == ("dev",)
    assert snapshot.labels.keys() == {"waiting-assignee", "do-not-close"}
    assert snapshot.labels["waiting-assignee"].actor == "human"
    assert len(snapshot.assignment_events) == 1
    assert snapshot.assignment_events[0].assignee == "dev"
    assert snapshot.assignment_events[0].assigned_at == NOW - timedelta(days=3)
    assert snapshot.comments[0].body == "progress"
    linked_by_number = {pr.number: pr for pr in snapshot.linked_prs}
    assert set(linked_by_number) == {88, 89, 90}
    assert linked_by_number[88].author == "dev"
    assert linked_by_number[88].is_draft is True
    assert linked_by_number[88].state == "OPEN"
    assert linked_by_number[90].state == "CLOSED"


def test_collector_raises_safe_errors_on_unexpected_payload_and_graphql_errors():
    client, _, _ = client_with_fixtures(
        lambda payload: {"data": {"repository": {"pullRequest": None}}},
        base_pr_rest_routes(),
    )
    with pytest.raises(UnexpectedPayloadError):
        client.get_pull_request(42)

    issue_node = default_issue_node(number=7)
    routes = {
        ("GET", "/repos/acme/repo/issues/7/timeline"): {"unexpected": "dict"},
        ("GET", "/repos/acme/repo/issues/7/comments"): [],
    }
    client2, _, _ = client_with_fixtures(lambda payload: issue_graphql_payload(issue_node), routes)
    with pytest.raises(UnexpectedPayloadError):
        client2.get_issue(7)

    client3, _, _ = client_with_fixtures(
        lambda payload: {
            "errors": [{"message": "nope"}],
            "data": {"repository": None},
        },
        base_pr_rest_routes(),
    )
    with pytest.raises(GraphQLError):
        client3.get_pull_request(42)


# --- Executor, idempotência e retomada ---


class FakePRStateClient:
    def __init__(self, pr: PullRequestSnapshot):
        self.pr = pr
        self.pr_comments = list(pr.comments)
        self.pr_labels = set(pr.labels)
        self.linked_comments = {item.number: list(item.comments) for item in pr.linked_issues}
        self.linked_assignees = {item.number: set(item.assignees) for item in pr.linked_issues}
        self.linked_labels = {item.number: set(item.labels) for item in pr.linked_issues}
        self.closed = False
        self.calls: list[Action] = []
        self.fail_on_call: int | None = None
        self.fail_after_apply = False

    def apply(self, action: Action) -> None:
        index = len(self.calls)
        if self.fail_on_call == index and not self.fail_after_apply:
            self.calls.append(action)
            raise ApiError("falha simulada")
        if action.kind == "comment":
            comment = Comment(
                author="github-actions[bot]",
                author_association="NONE",
                body=action.body or "",
                created_at=NOW,
            )
            if action.item == "pr":
                self.pr_comments.append(comment)
            else:
                self.linked_comments[action.number].append(comment)
        elif action.kind == "add_label":
            if action.item == "pr":
                self.pr_labels.add(action.label)
            else:
                self.linked_labels[action.number].add(action.label)
        elif action.kind == "remove_label":
            if action.item == "pr":
                self.pr_labels.discard(action.label)
            else:
                self.linked_labels[action.number].discard(action.label)
        elif action.kind == "unassign":
            self.linked_assignees[action.number].discard(action.assignee)
        elif action.kind == "close_pr":
            self.closed = True
        self.calls.append(action)
        if self.fail_on_call == index and self.fail_after_apply:
            raise ApiError("timeout ambíguo simulado")

    def snapshot(self) -> PullRequestSnapshot:
        linked = tuple(
            replace(
                item,
                assignees=tuple(sorted(self.linked_assignees[item.number])),
                labels=tuple(sorted(self.linked_labels[item.number])),
                comments=tuple(self.linked_comments[item.number]),
            )
            for item in self.pr.linked_issues
        )
        return replace(
            self.pr,
            labels={label: None for label in sorted(self.pr_labels)},
            comments=tuple(self.pr_comments),
            linked_issues=linked,
        )


class FakeIssueStateClient:
    def __init__(self, issue: IssueSnapshot):
        self.issue = issue
        self.labels = set(issue.labels)
        self.assignees = set(issue.assignees)
        self.comments = list(issue.comments)
        self.calls: list[Action] = []
        self.fail_on_call: int | None = None

    def apply(self, action: Action) -> None:
        index = len(self.calls)
        if self.fail_on_call == index:
            self.calls.append(action)
            raise ApiError("falha simulada")
        if action.kind == "comment":
            self.comments.append(
                Comment(
                    author="github-actions[bot]",
                    author_association="NONE",
                    body=action.body or "",
                    created_at=NOW,
                )
            )
        elif action.kind == "add_label":
            self.labels.add(action.label)
        elif action.kind == "remove_label":
            self.labels.discard(action.label)
        elif action.kind == "unassign":
            self.assignees.discard(action.assignee)
        self.calls.append(action)

    def snapshot(self) -> IssueSnapshot:
        return replace(
            self.issue,
            labels={label: None for label in sorted(self.labels)},
            assignees=tuple(sorted(self.assignees)),
            comments=tuple(self.comments),
        )


def test_execute_actions_dry_run_does_not_mutate():
    calls = []

    class Client:
        def apply(self, action):
            calls.append(action)

    actions = [
        Action(
            kind="comment",
            origin="pr:1",
            item="pr",
            number=1,
            body="hi",
        ),
        Action(
            kind="add_label",
            origin="pr:1",
            item="pr",
            number=1,
            label=LABEL_WAITING_AUTHOR,
        ),
    ]
    summary = RunSummary(dry_run=True)
    execute_actions(Client(), actions, dry_run=True, summary=summary)
    assert calls == []
    assert summary.planned_actions == 2
    assert summary.applied_actions == 0


def test_execute_actions_groups_origin_and_isolates_failure():
    applied = []

    class Client:
        def apply(self, action):
            if action.kind == "add_label" and action.origin == "pr:1":
                raise ApiError("failed with ghs_secretToken123")
            applied.append((action.origin, action.kind, action.number))

    actions = [
        Action(kind="comment", origin="pr:1", item="pr", number=1, body="a"),
        Action(
            kind="add_label",
            origin="pr:1",
            item="pr",
            number=1,
            label=LABEL_WAITING_AUTHOR,
        ),
        Action(
            kind="remove_label",
            origin="pr:1",
            item="pr",
            number=1,
            label=LABEL_WAITING_AUTHOR,
        ),
        Action(kind="comment", origin="pr:2", item="pr", number=2, body="b"),
        Action(
            kind="add_label",
            origin="pr:2",
            item="pr",
            number=2,
            label=LABEL_WAITING_AUTHOR,
        ),
    ]
    summary = RunSummary(dry_run=False)
    execute_actions(Client(), actions, dry_run=False, summary=summary)
    assert applied == [
        ("pr:1", "comment", 1),
        ("pr:2", "comment", 2),
        ("pr:2", "add_label", 2),
    ]
    assert summary.planned_actions == 5
    assert summary.applied_actions == 3
    assert len(summary.failures) == 1
    assert "ghs_secretToken123" not in summary.failures[0]
    assert "ghs_" not in summary.failures[0]


def test_waiting_author_reminder_is_idempotent_across_runs():
    pr = make_pr(
        reviews=(make_review(submitted_at=NOW - timedelta(days=7)),),
    )
    fake = FakePRStateClient(pr)
    for _ in range(2):
        actions = decide_pr_actions(fake.snapshot(), ["mhenrique94"], NOW)
        execute_actions(fake, actions, dry_run=False, summary=RunSummary(dry_run=False))
    assert len(fake.pr_comments) == 1
    assert LABEL_WAITING_AUTHOR in fake.pr_labels


def test_closing_pr_recovers_from_failure_at_each_action_without_duplicates():
    base_pr = closing_pr_with_linked_issues([make_linked_issue(number=77)])
    initial_actions = decide_pr_actions(base_pr, ["mhenrique94"], NOW)
    assert len(initial_actions) == 5

    for fail_at in range(len(initial_actions)):
        fake = FakePRStateClient(base_pr)
        fake.fail_on_call = fail_at
        execute_actions(
            fake,
            initial_actions,
            dry_run=False,
            summary=RunSummary(dry_run=False),
        )
        for _ in range(4):
            if fake.closed:
                break
            actions = decide_pr_actions(fake.snapshot(), ["mhenrique94"], NOW)
            execute_actions(
                fake,
                actions,
                dry_run=False,
                summary=RunSummary(dry_run=False),
            )
        assert fake.closed is True, f"PR não fechou após falha em {fail_at}"
        closing_comments = [
            comment for comment in fake.pr_comments if "pr-author:10:closed" in comment.body
        ]
        assert len(closing_comments) == 1
        release_comments = [
            comment
            for comment in fake.linked_comments[77]
            if "linked-issue-release:42:released" in comment.body
        ]
        assert len(release_comments) == 1
        assert fake.linked_assignees[77] == set()
        assert LABEL_WAITING_AUTHOR not in fake.pr_labels


def test_ambiguous_comment_timeout_does_not_duplicate_and_next_run_recovers():
    base_pr = closing_pr_with_linked_issues([make_linked_issue(number=77)])
    actions = decide_pr_actions(base_pr, ["mhenrique94"], NOW)
    fake = FakePRStateClient(base_pr)
    fake.fail_on_call = 0
    fake.fail_after_apply = True
    summary = RunSummary(dry_run=False)
    execute_actions(fake, actions, dry_run=False, summary=summary)
    assert len(summary.failures) == 1
    assert fake.closed is False
    assert len([c for c in fake.pr_comments if "pr-author:10:closed" in c.body]) == 1

    for _ in range(3):
        if fake.closed:
            break
        next_actions = decide_pr_actions(fake.snapshot(), ["mhenrique94"], NOW)
        execute_actions(
            fake,
            next_actions,
            dry_run=False,
            summary=RunSummary(dry_run=False),
        )
    assert fake.closed is True
    assert len([c for c in fake.pr_comments if "pr-author:10:closed" in c.body]) == 1


def test_waiting_assignee_release_recovers_from_failure_at_each_action():
    base_issue = make_issue_with_assignment(
        NOW - timedelta(days=7),
        labels={LABEL_WAITING_ASSIGNEE: None},
        comments=(marker_comment("waiting-assignee", "dev", "warned", NOW - timedelta(days=2)),),
    )
    initial_actions = decide_issue_actions(base_issue, NOW)
    assert kinds(initial_actions) == ["comment", "remove_label", "unassign"]

    for fail_at in range(len(initial_actions)):
        fake = FakeIssueStateClient(base_issue)
        fake.fail_on_call = fail_at
        execute_actions(
            fake,
            initial_actions,
            dry_run=False,
            summary=RunSummary(dry_run=False),
        )
        for _ in range(4):
            actions = decide_issue_actions(fake.snapshot(), NOW)
            if not actions:
                break
            execute_actions(
                fake,
                actions,
                dry_run=False,
                summary=RunSummary(dry_run=False),
            )
        assert "dev" not in fake.assignees
        assert LABEL_WAITING_ASSIGNEE not in fake.labels
        release_comments = [
            comment
            for comment in fake.comments
            if "waiting-assignee:dev:unassigned" in comment.body
        ]
        assert len(release_comments) == 1


# --- CLI / orquestração ---


def test_main_requires_config_and_never_leaks_token(caplog):
    assert main(["--dry-run"], environ={}) == 1
    assert "GITHUB_TOKEN" in caplog.text

    caplog.clear()
    token = "ghs_cliSecretToken999"
    with caplog.at_level(logging.INFO, logger="community_followup"):
        code = main(
            ["--dry-run"],
            environ={
                "GITHUB_TOKEN": token,
                "GITHUB_REPOSITORY": "invalid",
            },
        )
    assert code == 1
    assert "GITHUB_REPOSITORY" in caplog.text
    assert token not in caplog.text


def test_main_validates_required_labels_before_scanning_or_mutating(caplog):
    events = []

    class FakeClient:
        def list_repo_labels(self):
            events.append("labels")
            return {LABEL_WAITING_AUTHOR}

        def list_open_pr_numbers(self):
            events.append("prs")
            return [1]

        def apply(self, action):
            events.append(("apply", action.kind))

    def factory(config):
        return FakeClient()

    environ = {
        "GITHUB_TOKEN": "test-token",
        "GITHUB_REPOSITORY": "acme/repo",
    }
    with caplog.at_level(logging.INFO, logger="community_followup"):
        code = main(
            ["--dry-run"],
            client_factory=factory,
            environ=environ,
            now=NOW,
        )
    assert code == 1
    assert events == ["labels"]
    assert LABEL_WAITING_MAINTAINER in caplog.text
    assert LABEL_WAITING_ASSIGNEE in caplog.text
    assert LABEL_DO_NOT_CLOSE in caplog.text
    assert "test-token" not in caplog.text


def test_main_processes_prs_before_issues_isolates_errors_and_writes_summary(tmp_path, caplog):
    events = []
    summary_path = tmp_path / "summary.md"
    token = "test-token"

    pr_ok = make_pr(
        number=2,
        reviews=(make_review(submitted_at=NOW - timedelta(days=7)),),
    )
    issue = make_issue(
        number=7,
        assignees=("dev",),
        assignment_events=(AssignmentEvent("dev", NOW - timedelta(days=5)),),
    )

    class FakeClient:
        def list_repo_labels(self):
            events.append("labels")
            return set(REQUIRED_LABELS)

        def list_open_pr_numbers(self):
            events.append("pr_numbers")
            return [1, 2]

        def get_pull_request(self, number):
            events.append(("get_pr", number))
            if number == 1:
                raise GraphQLError("isolated graphql failure")
            return pr_ok

        def list_assigned_open_issue_numbers(self):
            events.append("issue_numbers")
            return [7]

        def get_issue(self, number):
            events.append(("get_issue", number))
            return issue

        def apply(self, action):
            events.append(("apply", action.origin, action.kind))

    def factory(config):
        assert config.maintainers == ("mhenrique94",)
        return FakeClient()

    environ = {
        "GITHUB_TOKEN": token,
        "GITHUB_REPOSITORY": "acme/repo",
        "GITHUB_STEP_SUMMARY": str(summary_path),
    }
    with caplog.at_level(logging.INFO, logger="community_followup"):
        code = main(
            [],
            client_factory=factory,
            environ=environ,
            now=NOW,
        )
    assert code == 0
    assert events.index("issue_numbers") > events.index(("apply", "pr:2", "add_label"))
    assert events.index(("get_issue", 7)) > events.index("issue_numbers")
    assert ("apply", "issue:7", "comment") in events
    assert ("apply", "issue:7", "add_label") in events
    summary_text = summary_path.read_text()
    assert "PRs analisados: 2" in summary_text
    assert "Issues analisadas: 1" in summary_text
    assert "Falhas parciais: 1" in summary_text
    assert "pr:1" in summary_text
    assert token not in summary_text
    assert token not in caplog.text


def test_main_dry_run_logs_planned_actions_without_mutations(tmp_path, caplog):
    summary_path = tmp_path / "summary.md"
    applied = []

    pr = make_pr(
        number=2,
        reviews=(make_review(submitted_at=NOW - timedelta(days=7)),),
    )
    issue = make_issue(
        number=7,
        assignees=("dev",),
        assignment_events=(AssignmentEvent("dev", NOW - timedelta(days=5)),),
    )

    class FakeClient:
        def list_repo_labels(self):
            return set(REQUIRED_LABELS)

        def list_open_pr_numbers(self):
            return [2]

        def get_pull_request(self, number):
            return pr

        def list_assigned_open_issue_numbers(self):
            return [7]

        def get_issue(self, number):
            return issue

        def apply(self, action):
            applied.append(action)

    def factory(config):
        return FakeClient()

    with caplog.at_level(logging.INFO, logger="community_followup"):
        code = main(
            ["--dry-run"],
            client_factory=factory,
            environ={
                "GITHUB_TOKEN": "test-token",
                "GITHUB_REPOSITORY": "acme/repo",
                "GITHUB_STEP_SUMMARY": str(summary_path),
            },
            now=NOW,
        )
    assert code == 0
    assert applied == []
    assert "DRY-RUN" in caplog.text
    summary_text = summary_path.read_text()
    assert "Modo: dry_run" in summary_text
    assert "Ações planejadas: 4" in summary_text
    assert "Ações aplicadas: 0" in summary_text


def test_main_global_rate_limit_and_unexpected_errors_return_nonzero(tmp_path, caplog):
    token = "ghs_globalSecret123"

    class RateLimitedClient:
        def list_repo_labels(self):
            raise RateLimitError(f"rate limited {token}")

    with caplog.at_level(logging.INFO, logger="community_followup"):
        code = main(
            [],
            client_factory=lambda config: RateLimitedClient(),
            environ={
                "GITHUB_TOKEN": token,
                "GITHUB_REPOSITORY": "acme/repo",
            },
            now=NOW,
        )
    assert code == 1
    assert "rate limit" in caplog.text.lower()
    assert token not in caplog.text
    assert "***" in caplog.text

    class BoomClient:
        def list_repo_labels(self):
            return set(REQUIRED_LABELS)

        def list_open_pr_numbers(self):
            raise RuntimeError("global boom")

    caplog.clear()
    with caplog.at_level(logging.INFO, logger="community_followup"):
        code = main(
            [],
            client_factory=lambda config: BoomClient(),
            environ={
                "GITHUB_TOKEN": "test-token",
                "GITHUB_REPOSITORY": "acme/repo",
            },
            now=NOW,
        )
    assert code == 1
    assert "global boom" in caplog.text


# --- Workflow ---


def test_workflow_contract():
    from pathlib import Path

    import yaml

    path = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "community-followup.yml"
    assert path.exists()
    data = yaml.safe_load(path.read_text())
    triggers = data.get("on") or data.get(True)
    assert triggers["schedule"] == [{"cron": "0 12 * * *"}]
    dispatch = triggers["workflow_dispatch"]
    dry_run = dispatch["inputs"]["dry_run"]
    assert dry_run["type"] == "boolean"
    assert dry_run["default"] is True
    assert dry_run.get("required") is False
    assert data["permissions"] == {
        "contents": "read",
        "issues": "write",
        "pull-requests": "write",
        "actions": "read",
        "checks": "read",
        "statuses": "read",
    }
    assert data["concurrency"] == {
        "group": "community-followup",
        "cancel-in-progress": False,
    }
    job = next(iter(data["jobs"].values()))
    assert job["timeout-minutes"] == 15
    condition = str(job["if"])
    assert "github.event_name == 'workflow_dispatch'" in condition
    assert "vars.COMMUNITY_FOLLOWUP_ENABLED == 'true'" in condition
    steps = job["steps"]
    checkout = next(
        step for step in steps if str(step.get("uses", "")).startswith("actions/checkout@v4")
    )
    assert checkout["with"]["ref"] == "${{ github.event.repository.default_branch }}"
    assert checkout["with"]["persist-credentials"] is False
    setup = next(
        step for step in steps if str(step.get("uses", "")).startswith("actions/setup-python@v5")
    )
    assert str(setup["with"]["python-version"]) == "3.11"
    run_step = next(
        step for step in steps if "scripts/community_followup.py" in str(step.get("run", ""))
    )
    env = run_step["env"]
    assert env["GITHUB_TOKEN"] == "${{ secrets.GITHUB_TOKEN }}"
    assert env["GITHUB_REPOSITORY"] == "${{ github.repository }}"
    assert env["MAINTAINERS"] == "${{ vars.MAINTAINERS }}"
    run = run_step["run"]
    assert "--dry-run" in run
    assert "inputs.dry_run" in run
    assert "workflow_dispatch" in run


# --- Ajustes de revisão: bordas adicionais ---


def test_collector_checks_null_rollup_means_no_checks_green():
    pr_node = default_pr_node(commits={"nodes": [{"commit": {"statusCheckRollup": None}}]})
    routes = base_pr_rest_routes()
    client, _, _ = client_with_fixtures(lambda payload: pr_graphql_payload(pr_node), routes)
    snapshot = client.get_pull_request(42)
    assert snapshot.required_checks_green is True
    assert snapshot.required_checks_completed_at is None


def test_collector_ignores_cross_referenced_pr_from_other_repository():
    pr_node = default_pr_node(
        body="Closes #77",
        closingIssuesReferences={"nodes": [{"number": 77}]},
    )

    def graphql_handler(payload):
        variables = payload["variables"]
        if variables["number"] == 42:
            return pr_graphql_payload(pr_node)
        if variables["number"] == 77:
            return issue_graphql_payload(default_issue_node(number=77))
        raise AssertionError(f"unexpected graphql number {variables}")

    routes = base_pr_rest_routes()
    routes[("GET", "/repos/acme/repo/issues/77/timeline")] = [
        {
            "event": "cross-referenced",
            "source": {
                "issue": {
                    "number": 99,
                    "state": "open",
                    "user": {"login": "other"},
                    "draft": False,
                    "created_at": iso(NOW - timedelta(days=1)),
                    "repository_url": "https://api.github.com/repos/acme/repo",
                    "pull_request": {"merged_at": None},
                }
            },
        },
        {
            "event": "cross-referenced",
            "source": {
                "issue": {
                    "number": 101,
                    "state": "open",
                    "user": {"login": "other"},
                    "draft": False,
                    "created_at": iso(NOW - timedelta(days=1)),
                    "repository_url": "https://api.github.com/repos/other/repo",
                    "pull_request": {"merged_at": None},
                }
            },
        },
    ]
    routes[("GET", "/repos/acme/repo/issues/77/comments")] = []
    client, _, _ = client_with_fixtures(graphql_handler, routes)
    snapshot = client.get_pull_request(42)
    assert snapshot.linked_issues[0].other_open_prs == (99,)

    issue_node = default_issue_node(number=7)
    issue_routes = {
        ("GET", "/repos/acme/repo/issues/7/timeline"): [
            {
                "event": "cross-referenced",
                "source": {
                    "issue": {
                        "number": 91,
                        "state": "open",
                        "user": {"login": "dev"},
                        "draft": False,
                        "created_at": iso(NOW - timedelta(days=1)),
                        "repository_url": "https://api.github.com/repos/other/repo",
                        "pull_request": {"merged_at": None},
                    }
                },
            }
        ],
        ("GET", "/repos/acme/repo/issues/7/comments"): [],
    }
    client2, _, _ = client_with_fixtures(
        lambda payload: issue_graphql_payload(issue_node), issue_routes
    )
    issue_snapshot = client2.get_issue(7)
    assert issue_snapshot.linked_prs == ()


def test_collector_skips_invalid_linked_issue_reference_with_warning(caplog):
    pr_node = default_pr_node(
        body="Closes #999",
        closingIssuesReferences={"nodes": []},
    )

    def graphql_handler(payload):
        variables = payload["variables"]
        if variables["number"] == 42:
            return pr_graphql_payload(pr_node)
        return {"data": {"repository": {"issue": None}}}

    routes = base_pr_rest_routes()
    client, _, _ = client_with_fixtures(graphql_handler, routes)
    with caplog.at_level(logging.WARNING, logger="community_followup"):
        snapshot = client.get_pull_request(42)
    assert snapshot.linked_issues == ()
    assert "999" in caplog.text


def test_waiting_author_behind_reminder_does_not_mention_closing():
    submitted = NOW - timedelta(days=7)
    pr = make_pr(
        review_decision="APPROVED",
        merge_state_status="BEHIND",
        reviews=(
            make_review(
                state="APPROVED",
                submitted_at=submitted,
                commit_id="sha-head",
            ),
        ),
    )
    actions = decide_pr_actions(pr, ["mhenrique94"], NOW)
    body = actions[0].body or ""
    assert "BEHIND" in body
    assert "atualize" in body.lower()
    assert "update" in body.lower()
    assert "fechado automaticamente" not in body.lower()
    assert "closed automatically" not in body.lower()


def test_waiting_author_closed_marker_respects_new_author_activity():
    pr = make_pr(
        reviews=(make_review(submitted_at=NOW - timedelta(days=20)),),
        labels={LABEL_WAITING_AUTHOR: None},
        comments=(
            marker_comment("pr-author", "10", "closed", NOW - timedelta(days=1)),
            Comment(
                author="author",
                author_association="NONE",
                body="Pushed a fix",
                created_at=NOW - timedelta(hours=2),
            ),
        ),
    )
    actions = decide_pr_actions(pr, ["mhenrique94"], NOW)
    assert kinds(actions) == ["remove_label"]
    assert actions[0].label == LABEL_WAITING_AUTHOR


# --- Ajustes de revisão: validação, fallback, checks parciais e paginação GraphQL ---


def test_normalize_maintainers_rejects_invalid_login():
    assert normalize_maintainers("valid-user, other") == ("valid-user", "other")

    with pytest.raises(ConfigError, match="MAINTAINERS"):
        normalize_maintainers("valid, bad@login")

    with pytest.raises(ConfigError, match="MAINTAINERS"):
        load_config(
            {
                "GITHUB_TOKEN": "test-token",
                "GITHUB_REPOSITORY": "acme/repo",
                "MAINTAINERS": "-invalid",
            }
        )


def test_waiting_author_missing_label_actor_is_not_human_fallback():
    submitted = NOW - timedelta(days=14)
    pr = make_pr(
        reviews=(make_review(submitted_at=submitted),),
        labels={
            LABEL_WAITING_AUTHOR: LabelEvent(
                label=LABEL_WAITING_AUTHOR,
                labeled_at=NOW - timedelta(days=7),
                actor="",
            )
        },
    )
    actions = decide_pr_actions(pr, ["mhenrique94"], NOW)
    assert "close_pr" not in kinds(actions)
    assert any(
        a.kind == "comment" and format_marker("pr-author", "10", "reminded", NOW) in (a.body or "")
        for a in actions
    )


def test_collector_marks_checks_unknown_when_rollup_errors_and_rejects_other_errors():
    pr_node = default_pr_node()
    routes = base_pr_rest_routes()

    def rollup_error_handler(payload):
        return {
            "data": {"repository": {"pullRequest": pr_node}},
            "errors": [
                {
                    "message": "Could not resolve to a CheckRun",
                    "path": [
                        "repository",
                        "pullRequest",
                        "commits",
                        "nodes",
                        0,
                        "commit",
                        "statusCheckRollup",
                    ],
                }
            ],
        }

    client, _, _ = client_with_fixtures(rollup_error_handler, routes)
    snapshot = client.get_pull_request(42)
    assert snapshot.required_checks_green is None
    assert snapshot.required_checks_completed_at is None

    def labels_error_handler(payload):
        return {
            "data": {"repository": {"pullRequest": pr_node}},
            "errors": [
                {
                    "message": "labels unavailable",
                    "path": ["repository", "pullRequest", "labels"],
                }
            ],
        }

    client2, _, _ = client_with_fixtures(labels_error_handler, routes)
    with pytest.raises(GraphQLError, match="labels unavailable"):
        client2.get_pull_request(42)


def test_collector_paginates_pr_graphql_connections():
    def graphql_handler(payload):
        variables = payload["variables"]
        assert variables["number"] == 42
        labels_cursor = variables.get("labelsCursor")
        checks_cursor = variables.get("checksCursor")
        label_nodes = (
            [{"name": "waiting-author"}] if labels_cursor is None else [{"name": "do-not-close"}]
        )
        label_info = {
            "hasNextPage": labels_cursor is None,
            "endCursor": "labels-2" if labels_cursor is None else None,
        }
        if checks_cursor is None:
            check_nodes = [
                {
                    "__typename": "CheckRun",
                    "name": "ci",
                    "status": "COMPLETED",
                    "conclusion": "SUCCESS",
                    "completedAt": iso(NOW - timedelta(hours=2)),
                }
            ]
            checks_info = {"hasNextPage": True, "endCursor": "checks-2"}
        else:
            check_nodes = [
                {
                    "__typename": "CheckRun",
                    "name": "lint",
                    "status": "COMPLETED",
                    "conclusion": "FAILURE",
                    "completedAt": iso(NOW - timedelta(hours=1)),
                }
            ]
            checks_info = {"hasNextPage": False, "endCursor": None}
        node = default_pr_node(
            labels={"nodes": label_nodes, "pageInfo": label_info},
            commits={
                "nodes": [
                    {
                        "commit": {
                            "statusCheckRollup": {
                                "contexts": {
                                    "nodes": check_nodes,
                                    "pageInfo": checks_info,
                                }
                            }
                        }
                    }
                ]
            },
        )
        return pr_graphql_payload(node)

    routes = base_pr_rest_routes()
    routes[("GET", "/repos/acme/repo/rules/branches/main")] = [
        {
            "type": "required_status_checks",
            "parameters": {"required_status_checks": [{"context": "ci"}, {"context": "lint"}]},
        }
    ]
    client, calls, _ = client_with_fixtures(graphql_handler, routes)
    snapshot = client.get_pull_request(42)
    assert set(snapshot.labels) == {"waiting-author", "do-not-close"}
    assert snapshot.required_checks_green is False
    graphql_calls = [json.loads(body) for _, _, _, body, _ in calls if body]
    assert any(call["variables"].get("labelsCursor") == "labels-2" for call in graphql_calls)
    assert any(call["variables"].get("checksCursor") == "checks-2" for call in graphql_calls)


def test_collector_paginates_issue_assignees_connection():
    def graphql_handler(payload):
        variables = payload["variables"]
        assert variables["number"] == 7
        cursor = variables.get("assigneesCursor")
        nodes = [{"login": "dev"}] if cursor is None else [{"login": "alice"}]
        info = {
            "hasNextPage": cursor is None,
            "endCursor": "assignees-2" if cursor is None else None,
        }
        return issue_graphql_payload(
            default_issue_node(
                number=7,
                assignees={"nodes": nodes, "pageInfo": info},
                labels={"nodes": [], "pageInfo": {"hasNextPage": False, "endCursor": None}},
                closedByPullRequestsReferences={
                    "nodes": [],
                    "pageInfo": {"hasNextPage": False, "endCursor": None},
                },
            )
        )

    routes = {
        ("GET", "/repos/acme/repo/issues/7/timeline"): [],
        ("GET", "/repos/acme/repo/issues/7/comments"): [],
    }
    client, _, _ = client_with_fixtures(graphql_handler, routes)
    snapshot = client.get_issue(7)
    assert snapshot.assignees == ("dev", "alice")


def test_list_assigned_open_issue_numbers_excludes_do_not_close_and_prs():
    def transport(method, url, headers, body, timeout):
        query = parse_qs(urlparse(url).query)
        assert query["per_page"] == ["100"]
        return response(
            200,
            [
                {"number": 7, "labels": [{"name": LABEL_DO_NOT_CLOSE}]},
                {"number": 8, "labels": [{"name": "bug"}]},
                {"number": 9, "labels": [], "pull_request": {"url": "x"}},
                {"number": 10},
            ],
        )

    client, _ = make_client(transport)
    assert client.list_assigned_open_issue_numbers() == [8, 10]
