"""이력서 매칭 UI(app.py)용 순수 헬퍼 함수 모음.

Streamlit 런타임에 의존하지 않아 단위 테스트에서 단독으로 검증할 수 있다.
"""

from __future__ import annotations

from datetime import date, datetime
import hashlib
from html import escape
import re
from typing import Any

# 오프라인 테스트/데모용 샘플 채용 공고 (Google Sheets 미연결 시에도 즉시 실행 가능)
SAMPLE_JOBS: list[dict[str, str]] = [
    {
        "회사명": "에이아이랩",
        "업종": "AI SaaS",
        "포지션": "AI Engineer (LLM/RAG)",
        "주요업무": "LLM 기반 검색 증강 생성(RAG) 서비스 설계, 프롬프트 엔지니어링 및 FastAPI 백엔드 개발",
        "자격요건": "Python, SQL, LLM, RAG, Prompt Engineering, FastAPI 실무 경험",
        "우대사항": "Streamlit, Docker, Kubernetes, Gemini API 활용 경험",
        "URL": "https://www.wanted.co.kr/wd/sample-ai-engineer",
    },
    {
        "회사명": "데이터브릿지",
        "업종": "데이터 플랫폼",
        "포지션": "Data Analyst / AX 자동화",
        "주요업무": "SQL/Python 기반 비즈니스 데이터 분석, 대시보드 운영 및 업무 자동화(AX) 파이프라인 구축",
        "자격요건": "Python, SQL, Data Analysis, Pandas, Tableau 또는 Looker 활용 능력",
        "우대사항": "Airflow, BigQuery, A/B Testing, AX/Automation 경험",
        "URL": "https://www.wanted.co.kr/wd/sample-data-analyst",
    },
    {
        "회사명": "모바일스튜디오",
        "업종": "모바일 앱",
        "포지션": "iOS 개발자",
        "주요업무": "Swift 기반 네이티브 iOS 앱 아키텍처 설계, 성능 최적화 및 배포",
        "자격요건": "Swift, REST API, Git 실무 3년 이상",
        "우대사항": "GraphQL, Kubernetes, CI/CD 경험",
        "URL": "https://www.wanted.co.kr/wd/sample-ios-dev",
    },
]

SAMPLE_RESUME_TEXT = """# 지원자 프로필 (샘플)
- 희망 직무: AI Engineer / AX 자동화 / Data Analyst
- 핵심 기술: Python, SQL, LLM, RAG, Prompt Engineering, FastAPI, Streamlit, Pandas, Docker, Git, Gemini API
- 주요 경험:
  - Gemini API 및 RAG 기반 사내 문서 검색·요약 파이프라인 설계 및 운영
  - Python/FastAPI/Streamlit으로 채용 공고 분석 및 업무 자동화(AX) 도구 구축
  - SQL과 Pandas를 활용한 지표 분석 및 대시보드 리포팅 자동화
"""


def decode_uploaded_resume(raw_bytes: bytes | None) -> str:
    """업로드된 .md/.txt 바이트를 안전하게 문자열로 디코딩한다."""
    if not raw_bytes:
        return ""
    for encoding in ("utf-8-sig", "utf-8", "cp949"):
        try:
            return raw_bytes.decode(encoding).strip()
        except UnicodeDecodeError:
            continue
    return raw_bytes.decode("utf-8", errors="replace").strip()


def score_tier(score: int | float) -> tuple[str, str]:
    """적합도 점수(0~100)에 따른 (라벨, 배경색 hex) 튜플을 반환한다."""
    clamped = max(0, min(100, int(round(score))))
    if clamped >= 75:
        return ("높은 적합도", "#15803D")
    if clamped >= 50:
        return ("보통 적합도", "#B45309")
    return ("낮은 적합도", "#B91C1C")


def render_score_badge_html(score: int | float) -> str:
    """0~100 적합도 점수 배지 HTML."""
    clamped = max(0, min(100, int(round(score))))
    tier_label, bg_color = score_tier(clamped)
    return (
        f"<span style='display:inline-block;background:{bg_color};color:#ffffff;"
        f"padding:3px 12px;border-radius:999px;font-size:0.9rem;font-weight:700;'>"
        f"{clamped}점 · {escape(tier_label)}</span>"
    )


def render_skill_badges_html(
    skills: list[str],
    *,
    kind: str = "matched",
    empty_text: str = "없음",
) -> str:
    """매칭 스킬(초록) 또는 부족 스킬(주황) 배지 목록 HTML을 생성한다."""
    cleaned = [str(s).strip() for s in (skills or []) if str(s).strip()]
    if not cleaned:
        return (
            f"<span style='color:#6B7280;font-size:0.85rem;'>"
            f"{escape(empty_text)}</span>"
        )

    if kind == "missing":
        bg, fg, border = "#FFF7ED", "#C2410C", "#FDBA74"
    else:
        bg, fg, border = "#ECFDF5", "#047857", "#6EE7B7"

    pills = [
        (
            f"<span style='display:inline-block;background:{bg};color:{fg};"
            f"border:1px solid {border};padding:2px 9px;margin:2px 4px 2px 0;"
            f"border-radius:999px;font-size:0.82rem;font-weight:600;'>"
            f"{escape(skill)}</span>"
        )
        for skill in cleaned
    ]
    return "".join(pills)


def render_source_badge_html(source: str) -> str:
    """분석 소스(rule/gemini) 표시 배지 HTML."""
    if source == "gemini":
        label, bg, fg = "Gemini AI", "#EFF6FF", "#1D4ED8"
    else:
        label, bg, fg = "규칙 기반 $0", "#F3F4F6", "#374151"
    return (
        f"<span style='display:inline-block;background:{bg};color:{fg};"
        f"padding:2px 8px;border-radius:6px;font-size:0.78rem;font-weight:600;'>"
        f"{label}</span>"
    )


def extract_job_display_fields(job: dict[str, Any]) -> dict[str, str]:
    """한글 시트 키와 영문 키 공고 dict 모두에서 표시용 핵심 필드를 추출한다."""
    def _pick(*keys: str, default: str = "") -> str:
        for k in keys:
            val = job.get(k)
            if val is not None and str(val).strip():
                return str(val).strip()
        return default

    return {
        "company": _pick("회사명", "company", default="(회사 미상)"),
        "position": _pick("포지션", "position", default="(포지션 미상)"),
        "company_type": _pick("업종", "company_type"),
        "url": _pick("URL", "url"),
    }


def build_manual_job_row(
    *,
    company: str = "",
    position: str = "",
    jd_text: str = "",
    preferred: str = "",
) -> dict[str, str] | None:
    """사용자가 직접 붙여넣은 공고 텍스트를 매칭용 표준 공고 dict로 변환한다."""
    c = (company or "").strip()
    p = (position or "").strip()
    jd = (jd_text or "").strip()
    pref = (preferred or "").strip()

    if not any((c, p, jd, pref)):
        return None

    return {
        "회사명": c or "직접 입력 공고",
        "포지션": p or "채용 포지션",
        "주요업무": jd,
        "자격요건": jd,
        "우대사항": pref,
        "URL": "",
    }


# ---------------------------------------------------------------------------
# 부족 스킬 집계 / D-Day 긴급도 배지 / 칸반 상태 그룹핑
# ---------------------------------------------------------------------------
KANBAN_COLUMNS: tuple[str, ...] = ("관심", "지원", "서류", "면접", "최종")

_KANBAN_STATUS_MAP: dict[str, str] = {
    "interest": "관심",
    "hold": "관심",
    "관심": "관심",
    "관심공고": "관심",
    "보류": "관심",
    "applied": "지원",
    "지원": "지원",
    "지원완료": "지원",
    "document_pass": "서류",
    "document_fail": "서류",
    "서류": "서류",
    "서류합격": "서류",
    "서류탈락": "서류",
    "interview": "면접",
    "interview_fail": "면접",
    "면접": "면접",
    "면접예정": "면접",
    "면접탈락": "면접",
    "final_pass": "최종",
    "rejected": "최종",
    "closed": "최종",
    "최종": "최종",
    "최종합격": "최종",
    "불합격": "최종",
    "마감": "최종",
}

_ISO_DATE_RE = re.compile(r"(\d{4})[./-](\d{1,2})[./-](\d{1,2})")


def aggregate_missing_skills(
    results: list[dict[str, Any]],
    *,
    top_n: int = 5,
) -> list[tuple[str, int]]:
    """매칭 결과 리스트에서 가장 자주 등장한 부족 스킬 TOP N을 집계한다.

    각 항목은 ``{"job": ..., "match": {"missing_skills": [...]}}`` 또는
    ``{"missing_skills": [...]}`` 형식을 모두 지원한다.
    한 공고 내 중복 스킬은 1회로 계산하며, 동률이면 스킬명 오름차순으로 정렬한다.
    """
    if not results or top_n <= 0:
        return []

    counts: dict[str, int] = {}
    display_names: dict[str, str] = {}

    for item in results:
        if not isinstance(item, dict):
            continue
        match_obj = item.get("match") if isinstance(item.get("match"), dict) else item
        raw_skills = match_obj.get("missing_skills") or []
        seen_in_item: set[str] = set()
        for raw in raw_skills:
            skill = str(raw).strip()
            if not skill:
                continue
            key = skill.casefold()
            if key in seen_in_item:
                continue
            seen_in_item.add(key)
            display_names.setdefault(key, skill)
            counts[key] = counts.get(key, 0) + 1

    ranked = sorted(
        counts.items(),
        key=lambda kv: (-kv[1], display_names[kv[0]].casefold()),
    )
    return [(display_names[k], cnt) for k, cnt in ranked[:top_n]]


def _build_dday_badge(
    *,
    label: str,
    urgency: str,
    color: str,
    days_left: int | None,
) -> dict[str, Any]:
    html = (
        f"<span style='display:inline-block;background:{color};color:#ffffff;"
        f"padding:2px 8px;border-radius:999px;font-size:0.78rem;font-weight:700;'>"
        f"{escape(label)}</span>"
    )
    return {
        "label": label,
        "urgency": urgency,
        "color": color,
        "days_left": days_left,
        "html": html,
    }


def format_dday_badge(
    deadline_str: str | None,
    today: date | None = None,
) -> dict[str, Any]:
    """마감일 문자열을 긴급도별 색상 배지 정보로 변환한다.

    긴급도 기준:
      - D-2 이내 (0 <= diff <= 2): 빨강 (`#B91C1C`, urgency=`urgent`)
      - D-7 이내 (3 <= diff <= 7): 주황 (`#D97706`, urgency=`soon`)
      - 여유 (diff > 7): 초록 (`#15803D`, urgency=`safe`)
      - 마감 (diff < 0 또는 '마감'/'closed'): 회색 (`#6B7280`, urgency=`closed`)
      - 상시/미정/파싱불가: 회색 (`#6B7280`, urgency=`rolling`)
    """
    raw = str(deadline_str or "").strip()
    if not raw:
        return _build_dday_badge(
            label="상시", urgency="rolling", color="#6B7280", days_left=None
        )

    lowered = raw.lower()
    if lowered in {"마감", "closed", "접수마감", "채용마감"}:
        return _build_dday_badge(
            label="마감", urgency="closed", color="#6B7280", days_left=None
        )
    if any(token in lowered for token in ("상시", "rolling", "채용시", "채용 시", "unknown", "미정")):
        return _build_dday_badge(
            label="상시", urgency="rolling", color="#6B7280", days_left=None
        )

    parsed_date: date | None = None
    match = _ISO_DATE_RE.search(raw)
    if match:
        y, m, d = (int(match.group(1)), int(match.group(2)), int(match.group(3)))
        try:
            parsed_date = date(y, m, d)
        except ValueError:
            parsed_date = None
    else:
        try:
            parsed_date = datetime.strptime(raw, "%Y-%m-%d").date()
        except ValueError:
            parsed_date = None

    if parsed_date is None:
        return _build_dday_badge(
            label="상시", urgency="rolling", color="#6B7280", days_left=None
        )

    ref_today = today or date.today()
    diff = (parsed_date - ref_today).days
    if diff < 0:
        return _build_dday_badge(
            label="마감", urgency="closed", color="#6B7280", days_left=diff
        )
    if diff == 0:
        return _build_dday_badge(
            label="D-Day", urgency="urgent", color="#B91C1C", days_left=0
        )
    if diff <= 2:
        return _build_dday_badge(
            label=f"D-{diff}", urgency="urgent", color="#B91C1C", days_left=diff
        )
    if diff <= 7:
        return _build_dday_badge(
            label=f"D-{diff}", urgency="soon", color="#D97706", days_left=diff
        )
    return _build_dday_badge(
        label=f"D-{diff}", urgency="safe", color="#15803D", days_left=diff
    )


def resolve_kanban_column(status: str | None) -> str:
    """지원 상태 코드/라벨을 칸반 5개 컬럼('관심', '지원', '서류', '면접', '최종') 중 하나로 매핑."""
    key = str(status or "").strip().lower()
    if key in _KANBAN_STATUS_MAP:
        return _KANBAN_STATUS_MAP[key]
    raw = str(status or "").strip()
    return _KANBAN_STATUS_MAP.get(raw, "관심")


def group_jobs_for_kanban(
    records: list[dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    """공고 목록을 칸반 보드 5개 컬럼('관심', '지원', '서류', '면접', '최종')으로 그룹핑한다."""
    grouped: dict[str, list[dict[str, Any]]] = {col: [] for col in KANBAN_COLUMNS}
    for rec in records or []:
        if not isinstance(rec, dict):
            continue
        raw_status = rec.get("상태") if "상태" in rec else rec.get("status", "")
        col = resolve_kanban_column(str(raw_status or ""))
        grouped[col].append(rec)
    return grouped


# ---------------------------------------------------------------------------
# 면접 준비 / 멀티페이지 공유 이력서 / 매칭 상태 오버라이드 헬퍼
# ---------------------------------------------------------------------------
def match_card_key(job: dict[str, Any], rank: int) -> str:
    """매칭 결과 카드의 상태 오버라이드 키를 일관되게 생성한다."""
    info = extract_job_display_fields(job)
    return info["url"] or f"{rank}:{info['company']}:{info['position']}"


def resolve_cached_match_result(
    cached_match: dict[str, Any] | None,
    *,
    cached_resume_text: str | None,
    current_resume_text: str | None,
) -> dict[str, Any] | None:
    """직전 매칭에 사용한 이력서와 현재 이력서가 일치할 때만 캐시된 매칭 결과를 반환한다."""
    if not isinstance(cached_match, dict):
        return None
    if (cached_resume_text or "").strip() != (current_resume_text or "").strip():
        return None
    return cached_match


def apply_status_overrides_to_jobs(
    jobs: list[dict[str, Any]],
    status_overrides: dict[str, str] | None,
) -> list[dict[str, Any]]:
    """세션의 원클릭 상태 변경(`match_status_overrides`)을 공고 dict 사본에 반영한다."""
    overrides = status_overrides or {}
    refreshed: list[dict[str, Any]] = []
    for rank, job in enumerate(jobs or [], start=1):
        if not isinstance(job, dict):
            continue
        copy_job = dict(job)
        key = match_card_key(copy_job, rank)
        override = overrides.get(key)
        if override:
            if "상태" in copy_job or "status" not in copy_job:
                copy_job["상태"] = override
            if "status" in copy_job:
                copy_job["status"] = override
        refreshed.append(copy_job)
    return refreshed


def init_widget_from_shared_text(
    state: dict[str, Any],
    *,
    shared_key: str,
    widget_key: str,
) -> str:
    """페이지 전환으로 위젯 키가 정리된 경우 비위젯 공유 키에서 텍스트를 복원한다."""
    shared_val = str(state.get(shared_key, "") or "")
    if widget_key not in state:
        state[widget_key] = shared_val
    return str(state[widget_key] or "")


def sync_shared_text_from_widget(
    state: dict[str, Any],
    *,
    shared_key: str,
    widget_key: str,
) -> str:
    """페이지 로컬 위젯 입력값을 비위젯 공유 키로 동기화한다."""
    val = str(state.get(widget_key, "") or "")
    state[shared_key] = val
    return val


def compute_prep_progress(checked_flags: list[bool]) -> dict[str, Any]:
    """면접 준비 질문 체크리스트의 완료 진행률을 계산한다."""
    flags = [bool(x) for x in (checked_flags or [])]
    total = len(flags)
    done = sum(1 for x in flags if x)
    ratio = (done / total) if total > 0 else 0.0
    percent = int(round(ratio * 100))
    return {
        "done": done,
        "total": total,
        "ratio": ratio,
        "percent": percent,
    }


def build_prep_progress_signature(prep: dict[str, Any]) -> str:
    """면접 준비 체크리스트 상태 키용 시그니처 (회사·포지션·소스·질문 본문 해시 포함)."""
    questions = prep.get("questions") or []
    question_texts = [
        str(q.get("question", "") if isinstance(q, dict) else q).strip()
        for q in questions
    ]
    payload = "\n".join(
        [
            str(prep.get("company", "") or ""),
            str(prep.get("position", "") or ""),
            str(prep.get("source", "") or ""),
            str(len(questions)),
            *question_texts,
        ]
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]


def format_urgent_dday_badge(
    deadline_str: str | None,
    today: date | None = None,
) -> dict[str, Any]:
    """칸반/마감 뷰용 긴급도 강조 D-Day 배지.

    - D-0 / D-1: 빨강 강조 (`#B91C1C`, `🔴 D-Day` / `🔴 D-1 긴급`, urgency=`critical`)
    - D-2 / D-3: 주황 강조 (`#EA580C`, `🟠 D-2 임박` / `🟠 D-3 임박`, urgency=`warning`)
    - D-4 ~ D-7: 노랑 (`#CA8A04`, urgency=`soon`)
    - D-8+: 초록 (`#15803D`, urgency=`safe`)
    - 마감 / 상시: 회색 (`#6B7280`)
    """
    base = format_dday_badge(deadline_str, today=today)
    diff = base["days_left"]
    if diff is None or base["urgency"] in {"closed", "rolling"}:
        return base

    if diff <= 1:
        label = "🔴 D-Day 긴급" if diff == 0 else "🔴 D-1 긴급"
        color = "#B91C1C"
        html = (
            f"<span style='display:inline-block;background:{color};color:#ffffff;"
            f"border:1px solid #FCA5A5;box-shadow:0 0 0 2px rgba(185,28,28,0.18);"
            f"padding:2px 9px;border-radius:999px;font-size:0.78rem;font-weight:800;'>"
            f"{escape(label)}</span>"
        )
        return {
            "label": label,
            "urgency": "critical",
            "color": color,
            "days_left": diff,
            "html": html,
        }

    if diff <= 3:
        label = f"🟠 D-{diff} 임박"
        color = "#EA580C"
        html = (
            f"<span style='display:inline-block;background:{color};color:#ffffff;"
            f"border:1px solid #FDBA74;"
            f"padding:2px 9px;border-radius:999px;font-size:0.78rem;font-weight:700;'>"
            f"{escape(label)}</span>"
        )
        return {
            "label": label,
            "urgency": "warning",
            "color": color,
            "days_left": diff,
            "html": html,
        }

    if diff <= 7:
        return _build_dday_badge(
            label=f"D-{diff}", urgency="soon", color="#CA8A04", days_left=diff
        )

    return base
