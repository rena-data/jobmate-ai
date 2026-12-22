"""이력서 매칭 UI(app.py)용 순수 헬퍼 함수 모음.

Streamlit 런타임에 의존하지 않아 단위 테스트에서 단독으로 검증할 수 있다.
"""

from __future__ import annotations

from html import escape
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
