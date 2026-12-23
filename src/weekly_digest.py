"""주간 지원 현황 다이제스트 포매터 (Slack Block Kit / Markdown).

네트워크 호출 없는 순수 함수로 동작하며, 저장된 채용 공고 목록을 기반으로
활성 지원 건수, 상태별 분포, 마감 임박(D-3 이내) 공고, Slack Block Kit 페이로드 및
Markdown 요약 메시지를 생성한다.
"""

from __future__ import annotations

from datetime import date, datetime
import re
from typing import Any

STATUS_LABELS: dict[str, str] = {
    "interest": "관심공고",
    "applied": "지원완료",
    "document_pass": "서류합격",
    "document_fail": "서류탈락",
    "interview": "면접예정",
    "interview_fail": "면접탈락",
    "final_pass": "최종합격",
    "rejected": "불합격",
    "hold": "보류",
    "closed": "마감",
}

# 한글 상태 라벨 → 표준 코드 역매핑
_LABEL_TO_STATUS: dict[str, str] = {
    label: code for code, label in STATUS_LABELS.items()
}
_LABEL_TO_STATUS.update(
    {
        "관심": "interest",
        "지원": "applied",
        "서류": "document_pass",
        "면접": "interview",
        "최종": "final_pass",
    }
)

# 진행 종료/보류 상태 (활성 지원 집계 제외)
INACTIVE_STATUSES: frozenset[str] = frozenset(
    {
        "document_fail",
        "interview_fail",
        "final_pass",
        "rejected",
        "hold",
        "closed",
    }
)

_STATUS_ORDER: tuple[str, ...] = (
    "interest",
    "applied",
    "document_pass",
    "interview",
    "final_pass",
    "document_fail",
    "interview_fail",
    "rejected",
    "hold",
    "closed",
)

_DATE_RE = re.compile(r"(\d{4})[./-](\d{1,2})[./-](\d{1,2})")

# Slack section mrkdwn 블록은 3,000자 하드 제한이 있어 여유를 두고 2,900자로 상한 설정
SLACK_SECTION_TEXT_LIMIT = 2900


def _format_bounded_slack_section(
    header: str,
    lines: list[str],
    *,
    max_chars: int = SLACK_SECTION_TEXT_LIMIT,
) -> str:
    """Slack section mrkdwn 텍스트가 max_chars를 초과하지 않도록 안전하게 잘라낸다."""
    full_text = f"{header}\n" + "\n".join(lines)
    if len(full_text) <= max_chars:
        return full_text

    kept: list[str] = []
    current_len = len(header)
    total = len(lines)

    for idx, line in enumerate(lines):
        remaining_if_added = total - (idx + 1)
        suffix = f"\n... 외 {remaining_if_added}건" if remaining_if_added > 0 else ""
        candidate_len = current_len + 1 + len(line) + len(suffix)
        if candidate_len <= max_chars:
            kept.append(line)
            current_len += 1 + len(line)
        else:
            break

    if not kept and lines:
        # 첫 번째 줄 자체가 매우 긴 경우에도 max_chars 이내로 안전 절단
        remaining = total - 1
        suffix = f"\n... 외 {remaining}건" if remaining > 0 else ""
        avail = max(0, max_chars - len(header) - 1 - len(suffix) - 1)
        kept.append(lines[0][:avail] + "…")

    omitted = total - len(kept)
    body = f"{header}\n" + "\n".join(kept)
    if omitted > 0:
        body += f"\n... 외 {omitted}건"
    return body[:max_chars]


def _pick_field(job: dict[str, Any], *keys: str, default: str = "") -> str:
    for key in keys:
        val = job.get(key)
        if val is not None and str(val).strip():
            return str(val).strip()
    return default


def _normalize_status(raw_status: str) -> str:
    cleaned = (raw_status or "").strip()
    if not cleaned:
        return "interest"
    lowered = cleaned.lower()
    if lowered in STATUS_LABELS:
        return lowered
    if cleaned in _LABEL_TO_STATUS:
        return _LABEL_TO_STATUS[cleaned]
    return lowered


def _parse_deadline_date(job: dict[str, Any]) -> date | None:
    """공고 dict에서 확정 마감일을 date 객체로 파싱한다. 상시/미정/파싱불가 시 None."""
    dtype = _pick_field(job, "마감유형", "deadline_type").lower()
    if dtype == "rolling":
        return None

    raw = _pick_field(
        job,
        "마감일(파싱)",
        "deadline_parsed",
        "마감일(원본)",
        "deadline_raw",
        "deadline",
    )
    if not raw:
        return None

    lowered = raw.lower()
    if any(tok in lowered for tok in ("상시", "rolling", "채용시", "채용 시", "unknown", "미정")):
        return None

    match = _DATE_RE.search(raw)
    if match:
        y, m, d = int(match.group(1)), int(match.group(2)), int(match.group(3))
        try:
            return date(y, m, d)
        except ValueError:
            return None

    try:
        return datetime.strptime(raw, "%Y-%m-%d").date()
    except ValueError:
        return None


def _dday_label(days_left: int) -> str:
    return "D-Day" if days_left == 0 else f"D-{days_left}"


def _urgency_emoji(days_left: int) -> str:
    return "🔴" if days_left <= 1 else "🟠"


def _build_slack_blocks(
    *,
    ref_today: date,
    total_jobs: int,
    active_applications: int,
    status_breakdown: dict[str, int],
    upcoming_deadlines: list[dict[str, Any]],
    urgent_days: int,
) -> list[dict[str, Any]]:
    """Slack Block Kit 메시지 블록 리스트 생성."""
    blocks: list[dict[str, Any]] = [
        {
            "type": "header",
            "text": {
                "type": "plain_text",
                "text": f"📬 주간 지원 현황 다이제스트 ({ref_today.isoformat()})",
            },
        },
        {
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": (
                    f"• *활성 지원 건수:* {active_applications}건 (전체 {total_jobs}건)\n"
                    f"• *D-{urgent_days} 마감 임박:* {len(upcoming_deadlines)}건"
                ),
            },
        },
        {"type": "divider"},
    ]

    if status_breakdown:
        status_lines = [
            f"• {STATUS_LABELS.get(code, code)}: *{count}건*"
            for code, count in status_breakdown.items()
        ]
        blocks.append(
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": "*📊 상태별 현황*\n" + "\n".join(status_lines),
                },
            }
        )
    else:
        blocks.append(
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": "*📊 상태별 현황*\n등록된 채용 공고가 없습니다.",
                },
            }
        )

    blocks.append({"type": "divider"})

    if upcoming_deadlines:
        deadline_lines: list[str] = []
        for item in upcoming_deadlines:
            emoji = _urgency_emoji(item["days_left"])
            title = f"*{item['company']}* · {item['position']}"
            if item["url"]:
                title = f"<{item['url']}|{item['company']} · {item['position']}>"
            deadline_lines.append(
                f"{emoji} `{item['dday_label']}` {title} — {item['deadline']} ({item['status_label']})"
            )
        section_text = _format_bounded_slack_section(
            f"*⏰ 마감 임박 공고 (D-{urgent_days} 이내)*",
            deadline_lines,
        )
        blocks.append(
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": section_text,
                },
            }
        )
    else:
        blocks.append(
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*⏰ 마감 임박 공고 (D-{urgent_days} 이내)*\n마감 임박 공고가 없습니다.",
                },
            }
        )

    blocks.append(
        {
            "type": "context",
            "elements": [
                {
                    "type": "mrkdwn",
                    "text": "JobMate AI 주간 다이제스트 · 🔴 D-1 이내 긴급 · 🟠 D-3 이내 임박",
                }
            ],
        }
    )
    return blocks


def _build_markdown_digest(
    *,
    ref_today: date,
    total_jobs: int,
    active_applications: int,
    status_breakdown: dict[str, int],
    upcoming_deadlines: list[dict[str, Any]],
    urgent_days: int,
) -> str:
    """Markdown 형식의 주간 지원 현황 다이제스트 문자열 생성."""
    lines: list[str] = [
        f"# 📬 주간 지원 현황 다이제스트 ({ref_today.isoformat()})",
        "",
        "## 핵심 요약",
        f"- **활성 지원 건수:** {active_applications}건 (전체 등록 {total_jobs}건)",
        f"- **D-{urgent_days} 마감 임박:** {len(upcoming_deadlines)}건",
        "",
        "## 📊 상태별 현황",
    ]
    if status_breakdown:
        for code, count in status_breakdown.items():
            lines.append(f"- {STATUS_LABELS.get(code, code)}: **{count}건**")
    else:
        lines.append("- 등록된 채용 공고가 없습니다.")

    lines.extend(["", f"## ⏰ 마감 임박 공고 (D-{urgent_days} 이내)"])
    if upcoming_deadlines:
        for item in upcoming_deadlines:
            emoji = _urgency_emoji(item["days_left"])
            label = f"{item['company']} · {item['position']}"
            if item["url"]:
                label = f"[{label}]({item['url']})"
            lines.append(
                f"- {emoji} **{item['dday_label']}** {label} — {item['deadline']} ({item['status_label']})"
            )
    else:
        lines.append("- 마감 임박 공고가 없습니다.")

    return "\n".join(lines) + "\n"


def build_weekly_digest(
    jobs: list[dict[str, Any]],
    today: date | None = None,
    *,
    urgent_days: int = 3,
) -> dict[str, Any]:
    """채용 공고 목록을 주간 다이제스트 요약(Slack Block Kit + Markdown)으로 포매팅한다.

    Args:
        jobs: Google Sheets 행 또는 영문 키 공고 dict 리스트.
        today: 기준 날짜 (기본값: ``date.today()``).
        urgent_days: 마감 임박 기준 일수 (기본값: 3, 즉 D-0 ~ D-3).

    Returns:
        ``generated_date``, ``total_jobs``, ``total_active``, ``status_breakdown``,
        ``status_breakdown_labeled``, ``upcoming_deadlines``, ``slack_blocks``,
        ``slack_payload``, ``markdown`` 키를 포함하는 dict.
    """
    ref_today = today or date.today()
    valid_jobs = [job for job in (jobs or []) if isinstance(job, dict)]

    raw_counts: dict[str, int] = {}
    active_count = 0
    upcoming: list[dict[str, Any]] = []

    for job in valid_jobs:
        status_code = _normalize_status(_pick_field(job, "상태", "status", default="interest"))
        raw_counts[status_code] = raw_counts.get(status_code, 0) + 1

        is_active = status_code not in INACTIVE_STATUSES
        if is_active:
            active_count += 1

        deadline_date = _parse_deadline_date(job)
        if is_active and deadline_date is not None:
            diff = (deadline_date - ref_today).days
            if 0 <= diff <= urgent_days:
                upcoming.append(
                    {
                        "company": _pick_field(job, "회사명", "company", default="(회사 미상)"),
                        "position": _pick_field(job, "포지션", "position", default="(포지션 미상)"),
                        "deadline": deadline_date.isoformat(),
                        "days_left": diff,
                        "dday_label": _dday_label(diff),
                        "urgency": "critical" if diff <= 1 else "warning",
                        "status": status_code,
                        "status_label": STATUS_LABELS.get(status_code, status_code),
                        "url": _pick_field(job, "URL", "url"),
                    }
                )

    upcoming.sort(key=lambda item: (item["days_left"], item["company"], item["position"]))

    # 표준 순서 유지 + 커스텀 상태는 뒤에 정렬 배치
    ordered_codes = [c for c in _STATUS_ORDER if c in raw_counts]
    extra_codes = sorted(c for c in raw_counts if c not in _STATUS_ORDER)
    status_breakdown = {c: raw_counts[c] for c in ordered_codes + extra_codes}
    status_breakdown_labeled = {
        STATUS_LABELS.get(c, c): cnt for c, cnt in status_breakdown.items()
    }

    slack_blocks = _build_slack_blocks(
        ref_today=ref_today,
        total_jobs=len(valid_jobs),
        active_applications=active_count,
        status_breakdown=status_breakdown,
        upcoming_deadlines=upcoming,
        urgent_days=urgent_days,
    )
    fallback_text = (
        f"[주간 지원 다이제스트 {ref_today.isoformat()}] "
        f"활성 {active_count}건 / D-{urgent_days} 마감 임박 {len(upcoming)}건"
    )
    slack_payload = {
        "text": fallback_text,
        "blocks": slack_blocks,
    }
    markdown = _build_markdown_digest(
        ref_today=ref_today,
        total_jobs=len(valid_jobs),
        active_applications=active_count,
        status_breakdown=status_breakdown,
        upcoming_deadlines=upcoming,
        urgent_days=urgent_days,
    )

    return {
        "generated_date": ref_today.isoformat(),
        "total_jobs": len(valid_jobs),
        "total_active": active_count,
        "status_breakdown": status_breakdown,
        "status_breakdown_labeled": status_breakdown_labeled,
        "upcoming_deadlines": upcoming,
        "slack_blocks": slack_blocks,
        "slack_payload": slack_payload,
        "markdown": markdown,
    }
