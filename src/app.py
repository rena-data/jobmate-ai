"""JobMate AI — Streamlit 웹 UI.

CLI(main.py)와 동일한 로직(service.py)을 웹에서 제공한다.
service만 import한다 (asyncio/playwright/parser 직접 import 금지).
실행: streamlit run app.py
"""

from __future__ import annotations

from dataclasses import asdict
from datetime import date, datetime
import hashlib
from html import escape

import pandas as pd
import streamlit as st

import config
import matching_ui
import service

st.set_page_config(page_title="JobMate AI", page_icon="💼", layout="wide")

# Modern Executive Career OS 테마 (Fancy SaaS — Indigo/Slate Elevated Cards)
st.markdown(
    """
    <style>
    @import url('https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css');

    /* Streamlit 기본 Deploy 버튼 숨김 & 투명 헤더 */
    header[data-testid="stHeader"] {
        background: transparent !important;
    }
    .stDeployButton, [data-testid="stAppDeployButton"] {
        display: none !important;
    }

    /* 1) 전역 타이포그래피 & 소프트 캔버스 */
    .stApp {
        background: radial-gradient(1200px 520px at 82% -10%, rgba(79, 70, 229, 0.06), transparent 60%),
                    radial-gradient(900px 420px at 10% -5%, rgba(14, 165, 233, 0.045), transparent 55%),
                    #F6F7FB !important;
        color: #0F172A;
        font-family: "Pretendard Variable", "Pretendard", "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    }
    .stApp .main .block-container {
        padding-top: 2rem !important;
        padding-bottom: 3rem !important;
        max-width: 1280px !important;
    }
    .stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp h5 {
        color: #0F172A;
        letter-spacing: -0.025em;
        font-weight: 700;
    }
    .stApp hr {
        border-color: rgba(226, 232, 240, 0.9) !important;
        margin: 1.25rem 0 !important;
    }
    .stApp [data-testid="stCaptionContainer"] {
        color: #64748B;
    }

    /* 2) 사이드바: 겹침 완전 차단 + 프리미엄 워크스페이스 크롬 */
    section[data-testid="stSidebar"] {
        background: linear-gradient(180deg, #FFFFFF 0%, #FAFBFD 100%) !important;
        border-right: 1px solid #E2E8F0 !important;
        box-shadow: 2px 0 16px -8px rgba(15, 23, 42, 0.06);
    }
    section[data-testid="stSidebar"] [data-testid="stSidebarContent"] {
        padding-top: 0.75rem !important;
        padding-bottom: 1.25rem !important;
    }
    /* 모든 사이드바 블록 요소에 flex-shrink: 0 명시 → 텍스트-배경 겹침 원천 차단 */
    section[data-testid="stSidebar"] [data-testid="stVerticalBlock"] {
        gap: 0.35rem !important;
    }
    section[data-testid="stSidebar"] [data-testid="stElementContainer"] {
        flex: 0 0 auto !important;
        position: relative !important;
        margin: 0 !important;
    }
    section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] {
        position: relative !important;
        z-index: 1;
    }
    section[data-testid="stSidebar"] p,
    section[data-testid="stSidebar"] label {
        font-size: 0.9rem;
        color: #334155;
    }
    /* 사이드바 브랜드 카드 */
    .jm-sidebar-brand-card {
        display: flex;
        align-items: center;
        gap: 11px;
        padding: 12px 12px;
        border-radius: 12px;
        background: linear-gradient(135deg, #EEF2FF 0%, #F8FAFC 100%);
        border: 1px solid #E0E7FF;
        margin-bottom: 12px;
    }
    .jm-sidebar-logo {
        width: 36px;
        height: 36px;
        border-radius: 10px;
        background: linear-gradient(135deg, #4F46E5 0%, #7C3AED 100%);
        color: #FFFFFF;
        display: flex;
        align-items: center;
        justify-content: center;
        font-weight: 800;
        font-size: 0.85rem;
        letter-spacing: -0.03em;
        flex-shrink: 0;
        box-shadow: 0 4px 12px -2px rgba(79, 70, 229, 0.45);
    }
    .jm-sidebar-brand {
        font-size: 1.02rem;
        font-weight: 800;
        color: #0F172A;
        letter-spacing: -0.025em;
        line-height: 1.25;
        margin: 0;
    }
    .jm-sidebar-sub {
        font-size: 0.74rem;
        color: #64748B;
        line-height: 1.3;
        margin: 2px 0 0 0;
    }
    /* 섹션 라벨: 충분한 상하 여백 + 구분선으로 아래 링크와 물리적 겹침 불가 */
    .jm-sidebar-section {
        display: block !important;
        position: relative !important;
        font-size: 0.70rem !important;
        font-weight: 700 !important;
        color: #64748B !important;
        letter-spacing: 0.06em !important;
        text-transform: uppercase;
        line-height: 1.5 !important;
        padding: 14px 10px 8px 10px !important;
        margin: 8px 0 4px 0 !important;
        border-top: 1px solid #EEF2F7;
    }
    /* 사이드바 네비게이션 링크 & 인디고 활성 필 */
    section[data-testid="stSidebar"] [data-testid="stPageLink"] {
        margin: 0 !important;
        padding: 0 !important;
        position: relative !important;
        z-index: 2;
    }
    section[data-testid="stSidebar"] [data-testid="stPageLink"] a {
        display: flex !important;
        align-items: center !important;
        gap: 0.5rem !important;
        min-height: 38px !important;
        height: auto !important;
        line-height: 1.35 !important;
        border-radius: 10px !important;
        padding: 0.5rem 0.75rem !important;
        border: 1px solid transparent !important;
        box-sizing: border-box !important;
        transition: all 0.16s ease;
    }
    section[data-testid="stSidebar"] [data-testid="stPageLink"] a > div,
    section[data-testid="stSidebar"] [data-testid="stPageLink"] a p,
    section[data-testid="stSidebar"] [data-testid="stPageLink"] a span {
        margin: 0 !important;
        padding: 0 !important;
        line-height: 1.35 !important;
        display: inline-flex !important;
        align-items: center !important;
    }
    section[data-testid="stSidebar"] [data-testid="stPageLink"] a:hover {
        background-color: #F1F5F9 !important;
        color: #0F172A !important;
        transform: translateX(2px);
    }
    section[data-testid="stSidebar"] [data-testid="stPageLink"] a[aria-current="page"] {
        background: linear-gradient(90deg, rgba(79, 70, 229, 0.12) 0%, rgba(99, 102, 241, 0.05) 100%) !important;
        border-color: rgba(79, 70, 229, 0.22) !important;
        box-shadow: inset 3px 0 0 #4F46E5;
        color: #3730A3 !important;
    }
    section[data-testid="stSidebar"] [data-testid="stPageLink"] * {
        font-size: 0.9rem !important;
        font-weight: 500 !important;
        color: #334155 !important;
    }
    section[data-testid="stSidebar"] [data-testid="stPageLink"] a[aria-current="page"] * {
        font-weight: 700 !important;
        color: #3730A3 !important;
    }
    .st-key-sidebar_health {
        margin-top: 1rem !important;
        padding: 12px 12px !important;
        background: #F8FAFC;
        border: 1px solid #E2E8F0;
        border-radius: 12px;
    }
    .jm-health-title {
        font-size: 0.70rem;
        font-weight: 700;
        color: #64748B;
        letter-spacing: 0.06em;
        text-transform: uppercase;
        margin-bottom: 0.45rem;
    }
    .jm-health-row {
        display: flex;
        align-items: center;
        gap: 8px;
        font-size: 0.80rem;
        color: #334155;
        padding: 3px 0;
    }
    .jm-health-dot {
        width: 7px;
        height: 7px;
        border-radius: 50%;
        display: inline-block;
        flex-shrink: 0;
    }

    /* 3) 대시보드 Fancy 히어로 배너 */
    .jm-hero-banner {
        background: linear-gradient(135deg, #FFFFFF 0%, #F8FAFF 58%, #EEF2FF 100%);
        border: 1px solid #E2E8F0;
        border-radius: 16px;
        padding: 22px 26px;
        margin-bottom: 18px;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04), 0 12px 28px -16px rgba(79, 70, 229, 0.18);
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 16px;
        flex-wrap: wrap;
    }
    .jm-hero-eyebrow {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        font-size: 0.72rem;
        font-weight: 700;
        letter-spacing: 0.06em;
        text-transform: uppercase;
        color: #4F46E5;
        background: rgba(79, 70, 229, 0.09);
        border: 1px solid rgba(79, 70, 229, 0.18);
        padding: 3px 10px;
        border-radius: 999px;
        margin-bottom: 8px;
    }
    .jm-hero-title {
        font-size: 1.55rem;
        font-weight: 800;
        color: #0F172A;
        letter-spacing: -0.03em;
        margin: 0;
        line-height: 1.25;
    }
    .jm-hero-desc {
        font-size: 0.88rem;
        color: #64748B;
        margin: 5px 0 0 0;
    }
    .jm-hero-pills {
        display: flex;
        gap: 8px;
        flex-wrap: wrap;
    }
    .jm-hero-pill {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 10px;
        padding: 8px 14px;
        font-size: 0.80rem;
        color: #334155;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
    }
    .jm-hero-pill strong {
        color: #0F172A;
        font-weight: 700;
    }

    /* 4) KPI 메트릭 카드: 상단 인디고 액센트 + 입체 화이트 카드 */
    [data-testid="stMetric"] {
        background: #FFFFFF !important;
        border: 1px solid #E2E8F0 !important;
        border-top: 3px solid #4F46E5 !important;
        border-radius: 14px !important;
        padding: 16px 18px !important;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04), 0 8px 20px -14px rgba(15, 23, 42, 0.12);
        transition: transform 0.16s ease, box-shadow 0.16s ease, border-color 0.16s ease;
    }
    [data-testid="stMetric"]:hover {
        transform: translateY(-2px);
        border-color: #CBD5E1 !important;
        border-top-color: #4F46E5 !important;
        box-shadow: 0 4px 12px rgba(15, 23, 42, 0.06), 0 14px 28px -14px rgba(79, 70, 229, 0.18);
    }
    [data-testid="stMetricLabel"] p {
        color: #64748B !important;
        font-size: 0.80rem !important;
        font-weight: 600 !important;
    }
    [data-testid="stMetricValue"] {
        color: #0F172A !important;
        font-size: 1.75rem !important;
        font-weight: 800 !important;
        font-variant-numeric: tabular-nums !important;
        letter-spacing: -0.03em;
    }
    [data-testid="stMetricDelta"] {
        font-variant-numeric: tabular-nums !important;
        font-weight: 600 !important;
    }

    /* 5) 버튼: 프리미엄 인디고 그라데이션 프라이머리 & 화이트 세컨더리 */
    button[kind="primary"],
    button[data-testid="stBaseButton-primary"],
    button[data-testid="stBaseButton-primaryFormSubmit"] {
        background: linear-gradient(135deg, #4F46E5 0%, #6366F1 100%) !important;
        color: #FFFFFF !important;
        border: 1px solid #4F46E5 !important;
        border-radius: 10px !important;
        font-weight: 600 !important;
        box-shadow: 0 2px 8px -2px rgba(79, 70, 229, 0.45);
        transition: all 0.16s ease;
    }
    button[kind="primary"]:hover,
    button[data-testid="stBaseButton-primary"]:hover,
    button[data-testid="stBaseButton-primaryFormSubmit"]:hover {
        background: linear-gradient(135deg, #4338CA 0%, #4F46E5 100%) !important;
        border-color: #4338CA !important;
        box-shadow: 0 6px 16px -4px rgba(79, 70, 229, 0.55);
        transform: translateY(-1px);
    }
    button[kind="secondary"],
    button[data-testid="stBaseButton-secondary"],
    a[data-testid="stBaseLinkButton-secondary"] {
        background-color: #FFFFFF !important;
        color: #1E293B !important;
        border: 1px solid #E2E8F0 !important;
        border-radius: 10px !important;
        font-weight: 600 !important;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
        transition: all 0.15s ease;
    }
    button[kind="secondary"]:hover,
    button[data-testid="stBaseButton-secondary"]:hover,
    a[data-testid="stBaseLinkButton-secondary"]:hover {
        background-color: #F8FAFC !important;
        border-color: #CBD5E1 !important;
        color: #4F46E5 !important;
    }

    /* 6) 모던 필 탭바 (stTabs) */
    .stTabs [data-baseweb="tab-list"] {
        gap: 6px !important;
        background: #EDF0F7 !important;
        padding: 5px !important;
        border-radius: 12px !important;
        border: 1px solid #E2E8F0;
    }
    .stTabs [data-baseweb="tab"] {
        border-radius: 9px !important;
        padding: 8px 16px !important;
        font-weight: 600 !important;
        font-size: 0.88rem !important;
        color: #475569 !important;
        background: transparent !important;
        border: none !important;
        transition: all 0.15s ease;
    }
    .stTabs [aria-selected="true"] {
        background: #FFFFFF !important;
        color: #4338CA !important;
        box-shadow: 0 1px 4px rgba(15, 23, 42, 0.08) !important;
    }
    .stTabs [data-baseweb="tab-highlight"] {
        display: none !important;
    }

    /* 7) 카드 컨테이너 (칸반 / 매칭 / STAR 카드 등) */
    [data-testid="stVerticalBlockBorderWrapper"] {
        background-color: #FFFFFF !important;
        border: 1px solid #E2E8F0 !important;
        border-radius: 14px !important;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04), 0 6px 18px -12px rgba(15, 23, 42, 0.08);
        transition: border-color 0.15s ease, box-shadow 0.15s ease, transform 0.15s ease;
    }
    [data-testid="stVerticalBlockBorderWrapper"]:hover {
        border-color: #CBD5E1 !important;
        box-shadow: 0 4px 12px rgba(15, 23, 42, 0.06), 0 10px 24px -12px rgba(79, 70, 229, 0.12);
    }

    /* 8) 입력창·익스팬더·데이터프레임 정돈 */
    [data-testid="stTextInput"] input,
    [data-testid="stTextArea"] textarea,
    [data-baseweb="select"] > div {
        background-color: #FFFFFF !important;
        border-color: #E2E8F0 !important;
        border-radius: 10px !important;
    }
    [data-testid="stExpander"] {
        background-color: #FFFFFF !important;
        border: 1px solid #E2E8F0 !important;
        border-radius: 12px !important;
    }
    [data-testid="stDataFrame"] {
        border: 1px solid #E2E8F0;
        border-radius: 12px;
        overflow: hidden;
        background: #FFFFFF;
    }

    /* 9) 칸반 보드 컬럼 헤더 & 카드 타이포그래피 */
    .jm-kanban-col-header {
        display: flex;
        align-items: center;
        justify-content: space-between;
        padding: 8px 12px;
        margin-bottom: 10px;
        background: linear-gradient(135deg, #F8FAFC 0%, #EEF2FF 100%);
        border: 1px solid #E2E8F0;
        border-radius: 10px;
        font-size: 0.86rem;
        font-weight: 700;
        color: #0F172A;
    }
    .jm-kanban-count {
        font-size: 0.74rem;
        font-weight: 700;
        color: #4F46E5;
        background-color: #FFFFFF;
        border: 1px solid #E0E7FF;
        border-radius: 999px;
        padding: 1px 9px;
        font-variant-numeric: tabular-nums;
    }
    .jm-kanban-company {
        font-size: 0.94rem;
        font-weight: 700;
        color: #0F172A;
        line-height: 1.35;
        margin: 0;
        word-break: keep-all;
    }
    .jm-kanban-position {
        font-size: 0.81rem;
        color: #64748B;
        line-height: 1.35;
        margin: 2px 0 0 0;
        word-break: keep-all;
    }
    .jm-kanban-meta {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        gap: 6px;
        margin-top: 8px;
        padding-top: 8px;
        border-top: 1px solid #F1F5F9;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# ---------------------------------------------------------------------------
# 세션 상태 초기화
# ---------------------------------------------------------------------------
DEFAULTS = {
    "pending_post": None,      # 방금 수집한 JobPost(dict). 수집→저장/취소 사이 유지
    "pending_meta": None,      # parser_name / used_fallback / robots_msg / warnings
    "last_saved": None,        # 저장 완료 토스트 메시지
    "upcoming_jobs": None,     # 마감 조회 결과 (발송 버튼 재실행 대비)
    "notify_sent": False,      # 중복 발송 가드
    "stale_jobs": None,        # 지원 후속(지원 후 N일) 조회 결과
    "stale_sent": False,       # 후속 리마인더 중복 발송 가드
    "jobs_cache": None,        # 목록 탭 캐시
    "jobs_cache_online": None, # 목록 탭 캐시 소스 (True=온라인)
    "status_records": None,    # 상태 변경 탭 공고 목록 캐시
    "dash_rows": None,         # 대시보드 탭 데이터 캐시
    "detail_opened_url": None, # 상세 모달 재오픈 가드 (목록 행 선택)
    "autocollect_kw_text": None,  # 키워드 자동 수집 입력 텍스트(세션 유지)
    "autocollect_result": None,   # 직전 자동 수집 결과(AutoCollectResult)
    "cache_clear_confirm": False, # 로컬 캐시 비우기 확인 토글
    "shared_resume_text": "",     # 페이지 간 공유되는 비위젯 이력서 텍스트
    "match_uploaded_sig": None,   # 업로드 파일 중복 반영 방지 시그니처
    "match_sheet_rows": None,     # 이력서 매칭용 Google Sheets 공고 캐시
    "match_sheet_error": None,    # 이력서 매칭용 Google Sheets 오류 메시지
    "match_results": None,        # 직전 이력서 매칭 결과 리스트
    "match_results_resume_text": None,  # 직전 매칭 실행 시 사용된 이력서 텍스트
    "match_results_online": False,  # 직전 매칭 결과가 Google Sheets 소스인지 여부
    "match_status_overrides": {},   # 매칭 카드 원클릭 상태 변경 반영(세션 표시용)
    "interview_prep_result": None,  # 직전 면접 준비 가이드 생성 결과
    "ab_compare_result": None,      # 직전 이력서 A/B 비교 결과
    "coach_tailor_result": None,    # 직전 맞춤 이력서 리라이트 결과
    "coach_ab_records": None,       # 이력서 버전 A/B 합격률 트래커 이력(세션 편집용)
    "coach_ab_is_demo": False,      # A/B 트래커에 표시 중인 데이터가 데모 샘플인지 여부
    "coach_star_result": None,      # 직전 STAR 모의면접 채점 결과
}
for _k, _v in DEFAULTS.items():
    st.session_state.setdefault(_k, _v)

# 미리보기에서 편집 가능한 텍스트 필드 (deadline_type은 selectbox로 별도 처리)
EDIT_FIELDS = [
    "company", "company_type", "employee_count", "company_description",
    "position", "responsibilities", "requirements", "preferred",
    "deadline_raw", "deadline_parsed", "memo",
]
DEADLINE_TYPES = ["fixed", "rolling", "unknown"]


def _clear_preview_state() -> None:
    """미리보기/편집 위젯 상태를 모두 정리 (이전 공고 값 누수 방지)."""
    st.session_state.pending_post = None
    st.session_state.pending_meta = None
    for f in EDIT_FIELDS + ["deadline_type"]:
        st.session_state.pop(f"edit_{f}", None)


# ---------------------------------------------------------------------------
# 상태 배지 / D-day / 공고 상세 모달 (목록 행 선택 시 오픈)
# ---------------------------------------------------------------------------
# 상태별 (RGB 튜플, 6px 도트 색, 고대비 다크 텍스트 색) — Linear 스타일 소프트 틴트 필
_STATUS_STYLES: dict[str, tuple[tuple[int, int, int], str, str]] = {
    "interest": ((71, 85, 105), "#475569", "#1E293B"),
    "applied": ((37, 99, 235), "#2563EB", "#1E3A8A"),
    "document_pass": ((13, 148, 136), "#0D9488", "#115E59"),
    "interview": ((217, 119, 6), "#D97706", "#92400E"),
    "final_pass": ((22, 163, 74), "#16A34A", "#166534"),
    "rejected": ((220, 38, 38), "#DC2626", "#991B1B"),
    "hold": ((107, 114, 128), "#6B7280", "#374151"),
    "closed": ((156, 163, 175), "#9CA3AF", "#4B5563"),
}


def _status_badge(status: str) -> str:
    """상태 코드 → Linear 스타일 소프트 틴트 + 6px 도트 배지 HTML."""
    label = escape(str(service.STATUS_LABELS.get(status, status or "—")))
    (r, g, b), dot, fg = _STATUS_STYLES.get(
        status, ((107, 114, 128), "#6B7280", "#374151")
    )
    return (
        f"<span style='display:inline-flex;align-items:center;gap:6px;"
        f"background:rgba({r},{g},{b},0.10);color:{fg};"
        f"border:1px solid rgba({r},{g},{b},0.24);"
        f"padding:2px 9px;border-radius:999px;font-size:0.78rem;"
        f"font-weight:600;line-height:1.4;white-space:nowrap;'>"
        f"<span style='width:6px;height:6px;border-radius:50%;"
        f"background:{dot};display:inline-block;flex-shrink:0;'></span>"
        f"{label}</span>"
    )


def _dday_text(parsed: str, dtype: str) -> str:
    """확정(fixed) 마감의 D-day 텍스트. 그 외/파싱불가면 빈 문자열."""
    if dtype != "fixed" or not parsed:
        return ""
    try:
        d = datetime.strptime(parsed, "%Y-%m-%d").date()
    except ValueError:
        return ""
    diff = (d - date.today()).days
    if diff < 0:
        return "마감"
    return "오늘!" if diff == 0 else f"D-{diff}"


@st.dialog("공고 상세", width="large")
def _render_job_detail_dialog(record: dict) -> None:
    """온라인(시트) 공고 한 건의 상세 + 상태/메모 편집 모달."""
    url = record.get("URL", "")
    company = record.get("회사명", "")
    position = record.get("포지션", "")
    cur_status = str(record.get("상태", "") or "interest")
    role = service.classify_role(position, record.get("주요업무", ""))

    st.markdown(f"### {company or '(회사 미상)'}")
    st.markdown(f"**{position or '(포지션 미상)'}**")
    meta = " · ".join(
        x for x in [role, record.get("업종", ""), record.get("직원수", "")] if x
    )
    if meta:
        st.caption(meta)
    if record.get("회사설명"):
        st.write(record["회사설명"])

    # 수집 정보 (자동/수동 구분 — 신규 자동 수집 메타데이터)
    collected_via = record.get("수집방식", "") or "수동"
    src_plat = record.get("수집플랫폼", "") or service.platform_of(url)
    keyword = record.get("검색키워드", "")
    collect_meta = f"📥 수집 {collected_via} · {src_plat}"
    if keyword:
        collect_meta += f" · 키워드 '{keyword}'"
    st.caption(collect_meta)

    deadline = record.get("마감일(파싱)", "") or record.get("마감일(원본)", "")
    dday = _dday_text(record.get("마감일(파싱)", ""), record.get("마감유형", ""))
    c1, c2 = st.columns(2)
    c1.markdown(f"**마감** {deadline or '미정'}" + (f"  ({dday})" if dday else ""))
    with c2:
        st.markdown("**현재 상태**")
        st.markdown(_status_badge(cur_status), unsafe_allow_html=True)

    st.divider()
    for label in ("주요업무", "자격요건", "우대사항"):
        val = record.get(label, "")
        if val:
            with st.expander(label, expanded=(label == "주요업무")):
                st.write(val)
    if url:
        st.link_button("🔗 원문 보기", url)

    st.divider()
    st.markdown("##### 지원 관리")
    options = list(service.VALID_STATUSES)
    if cur_status and cur_status not in options:  # legacy(closed) 보존
        options = [cur_status] + options
    new_status = st.selectbox(
        "상태",
        options,
        index=options.index(cur_status) if cur_status in options else 0,
        format_func=lambda s: service.STATUS_LABELS.get(s, s),
        key=f"detail_status_{url}",
    )
    cur_memo = record.get("비고", "") or ""
    new_memo = st.text_area("메모", value=cur_memo, height=120, key=f"detail_memo_{url}")

    if st.button("💾 저장", type="primary", key=f"detail_save_{url}"):
        if not url:
            st.error("URL이 없어 저장할 수 없습니다.")
            return
        try:
            with st.spinner("Google Sheets에 저장 중…"):
                if new_status != cur_status:
                    service.change_status(url, new_status)
                if new_memo != cur_memo:
                    service.update_memo(url, new_memo)
        except Exception as e:
            st.error(f"저장 실패: {e}")
            return
        st.session_state.jobs_cache = None
        st.session_state.status_records = None
        st.session_state.dash_rows = None
        st.success("저장되었습니다.")
        st.rerun()


# ---------------------------------------------------------------------------
# 사이드바: 환경 상태 (읽기 전용)
# ---------------------------------------------------------------------------
def _render_health_content() -> None:
    """환경 상태 — Clean Workspace 풋터 스타일 (6px 상태 도트)."""
    h = service.health()
    items = [
        ("AI 분석 (Gemini)", bool(h.get("gemini"))),
        ("데이터 (Google Sheets)", bool(h.get("sheets_id") and h.get("credentials_file"))),
        ("알림 (Slack)", bool(h.get("slack"))),
    ]
    rows_html = "".join(
        f"<div class='jm-health-row'>"
        f"<span class='jm-health-dot' style='background:{'#16A34A' if ok else '#DC2626'};'></span>"
        f"<span>{escape(label)}</span></div>"
        for label, ok in items
    )
    st.markdown(
        f"<div class='jm-health-title'>환경 상태</div>{rows_html}",
        unsafe_allow_html=True,
    )
    st.caption("값은 `.env` / `credentials.json`에서 관리")


# ---------------------------------------------------------------------------
# 탭 1: 수집
# ---------------------------------------------------------------------------
def _render_collect_tab() -> None:
    st.subheader("채용 공고 수집")

    if st.session_state.last_saved:
        st.success(st.session_state.last_saved)
        st.session_state.last_saved = None

    tab_url, tab_paste = st.tabs(
        [
            "🔗 URL 자동 수집",
            "📋 텍스트 붙여넣기 수집 (로켓펀치·WAF 사이트)",
        ]
    )

    with tab_url:
        with st.form("collect_form"):
            url = st.text_input(
                "채용 공고 URL",
                placeholder="https://www.wanted.co.kr/wd/...",
            )
            submitted = st.form_submit_button("수집", type="primary")
        st.caption(
            "ⓘ 수집 시 Playwright 브라우저 창이 잠깐 열립니다 (로컬 전용). 10~30초 소요될 수 있습니다."
        )

        if submitted:
            _handle_collect(url)

    with tab_paste:
        st.caption(
            "ⓘ 로켓펀치·점핏 등 봇 차단(WAF)이나 로그인이 필요한 사이트의 공고 본문을 복사해 "
            "붙여넣으면 오프라인 규칙 파서로 즉시 구조화해 아래 미리보기·저장 파이프라인에 불러옵니다."
        )
        with st.form("paste_collect_form"):
            raw_text = st.text_area(
                "채용 공고 본문 텍스트 *",
                height=240,
                placeholder=(
                    "예시:\n"
                    "[주식회사 에이아이랩] 백엔드 엔지니어 (Python)\n\n"
                    "주요업무\n"
                    "- FastAPI 기반 API 서버 설계 및 운영\n\n"
                    "자격요건\n"
                    "- Python 실무 경력 2년 이상\n\n"
                    "우대사항\n"
                    "- AWS, Docker 운영 경험\n\n"
                    "마감일: 2026-06-30"
                ),
            )
            c1, c2, c3 = st.columns([2, 1.5, 1.5])
            with c1:
                paste_url = st.text_input(
                    "원본 공고 URL (선택)",
                    placeholder="https://www.rocketpunch.com/jobs/...",
                )
            with c2:
                company_hint = st.text_input(
                    "회사명 (선택 · 비우면 자동 추출)",
                    placeholder="예: 에이아이랩",
                )
            with c3:
                position_hint = st.text_input(
                    "포지션명 (선택 · 비우면 자동 추출)",
                    placeholder="예: 백엔드 엔지니어",
                )
            paste_submitted = st.form_submit_button("📋 텍스트 파싱 후 미리보기", type="primary")

        if paste_submitted:
            _handle_paste_collect(
                raw_text=raw_text,
                source_url=paste_url,
                company_hint=company_hint,
                position_hint=position_hint,
            )

    if st.session_state.pending_post is not None:
        _render_preview_and_save()

    st.divider()
    _render_keyword_autocollect()


def _parse_keywords(text: str) -> list[str]:
    """줄바꿈/쉼표 구분 텍스트 → 순서 보존 + 중복 제거 키워드 리스트."""
    seen: set[str] = set()
    out: list[str] = []
    for chunk in (text or "").replace(",", "\n").splitlines():
        k = chunk.strip()
        if k and k not in seen:
            seen.add(k)
            out.append(k)
    return out


def _render_keyword_autocollect() -> None:
    """키워드로 플랫폼을 검색해 신규 공고를 자동 수집하는 섹션 (실행 + 키워드 저장)."""
    st.markdown("### 🔍 키워드 자동 수집")
    st.caption("키워드로 채용 플랫폼을 검색해 신규 공고를 자동 수집합니다 (원티드·사람인·잡코리아). "
               "저장한 키워드는 cron/CLI 자동 수집에도 사용됩니다.")

    # 최초 1회: '키워드 관리' 시트(없으면 config 기본값)에서 키워드를 불러와 입력란을 채움
    if st.session_state.autocollect_kw_text is None:
        try:
            kws = service.resolve_keywords()
        except Exception:
            kws = list(config.AUTOCOLLECT_KEYWORDS)
        st.session_state.autocollect_kw_text = "\n".join(kws)

    st.text_area(
        "검색 키워드 (한 줄에 하나 또는 쉼표로 구분 — 단일·다중 모두 가능)",
        key="autocollect_kw_text",
        height=120,
        placeholder="AX\n바이브코딩\nAI Engineer",
    )
    keywords = _parse_keywords(st.session_state.autocollect_kw_text)

    c1, c2 = st.columns([3, 2])
    with c1:
        platforms = st.multiselect(
            "대상 플랫폼",
            options=list(config.AUTOCOLLECT_PLATFORMS),
            default=list(config.AUTOCOLLECT_PLATFORMS),
            key="autocollect_platforms",
        )
    with c2:
        limit = int(st.number_input(
            "키워드×플랫폼 당 최대 수집",
            min_value=1, max_value=50,
            value=config.AUTOCOLLECT_LIMIT_PER, step=1,
            key="autocollect_limit",
        ))

    st.caption(f"입력 키워드 {len(keywords)}개 · 예상 최대 "
               f"{len(keywords) * len(platforms) * limit}건 수집")

    b1, b2, _ = st.columns([1.6, 1.2, 4])
    run = b1.button("🚀 자동 수집 실행", type="primary", key="autocollect_run",
                    disabled=not keywords or not platforms)
    save_only = b2.button("💾 키워드만 저장", key="autocollect_save",
                          disabled=not keywords)

    if save_only:
        try:
            service.save_keywords(keywords)
            st.success(f"키워드 {len(keywords)}개를 '키워드 관리' 시트에 저장했습니다.")
        except Exception as e:
            st.error(f"키워드 저장 실패: {e}")

    if run:
        # 사용자 결정: 실행 + 저장 둘 다
        try:
            service.save_keywords(keywords)
        except Exception as e:
            st.warning(f"키워드 저장은 실패했지만 수집은 진행합니다: {e}")

        result = None
        with st.status("키워드 검색 + 수집 중… (사람인은 브라우저 창이 잠깐 열립니다)",
                       expanded=True) as box:
            try:
                result = service.auto_collect(keywords, platforms, limit)
                box.update(
                    label=f"완료 — 신규 {result.new} / 중복 {result.duplicate} / 실패 {result.failed}",
                    state="complete",
                )
            except Exception as e:  # 백스톱: 트레이스백 노출 금지
                box.update(label="자동 수집 실패", state="error")
                st.error(f"예기치 못한 오류: {e}")

        if result is not None:
            st.session_state.autocollect_result = result
            # 신규 수집분이 목록/대시보드에 반영되도록 캐시 무효화
            st.session_state.jobs_cache = None
            st.session_state.dash_rows = None
            st.session_state.status_records = None

    if st.session_state.autocollect_result is not None:
        _render_autocollect_result(st.session_state.autocollect_result)


def _render_autocollect_result(res) -> None:
    st.markdown("##### 자동 수집 결과")
    stat_view = [
        {"키워드": s.keyword, "플랫폼": s.platform, "발견": s.discovered,
         "신규": s.new, "중복": s.duplicate, "실패": s.failed}
        for s in res.stats
    ]
    if stat_view:
        st.dataframe(stat_view, width="stretch", hide_index=True)
    new_items = [it for it in res.items if it.outcome == "new"]
    if new_items:
        st.markdown(f"**신규 수집 공고 ({len(new_items)}건)**")
        st.dataframe(
            [{"플랫폼": it.platform, "회사": it.company, "포지션": it.position}
             for it in new_items],
            width="stretch", hide_index=True,
        )
    for err in res.errors:
        st.warning(f"⚠ {err}")
    st.info(f"발견 {res.discovered} / 신규 {res.new} / "
            f"중복 {res.duplicate} / 실패 {res.failed}")


def _seed_pending_post(post_dict: dict, meta: dict) -> None:
    """수집/파싱된 공고 dict와 메타 정보를 미리보기/편집 위젯 세션 상태에 시드한다."""
    st.session_state.pending_post = post_dict
    st.session_state.pending_meta = meta
    # 편집 위젯 시드 (value= 대신 session_state로 초기화하여 경고 방지)
    for f in EDIT_FIELDS:
        st.session_state[f"edit_{f}"] = post_dict.get(f) or ""
    st.session_state["edit_deadline_type"] = post_dict.get("deadline_type") or "unknown"


def _handle_paste_collect(
    *,
    raw_text: str,
    source_url: str = "",
    company_hint: str = "",
    position_hint: str = "",
) -> None:
    _clear_preview_state()
    try:
        parsed = service.collect_from_pasted_text(
            raw_text,
            source_url=source_url,
            company_hint=company_hint,
            position_hint=position_hint,
        )
    except ValueError as e:
        st.warning(str(e))
        return
    except Exception as e:  # 백스톱: 트레이스백 노출 금지
        st.error(f"텍스트 파싱 실패: {e}")
        return

    warnings: list[str] = []
    if parsed.get("url") and service.is_cached(parsed["url"]):
        warnings.append(f"⚠ 이미 로컬 캐시에 등록된 URL입니다: {parsed['url']}")
    if not parsed.get("company") or not parsed.get("position"):
        warnings.append("회사명 또는 포지션이 비어 있습니다. 아래 미리보기에서 보완 후 저장하세요.")

    platform = parsed.get("source_platform") or "텍스트 붙여넣기"
    _seed_pending_post(
        parsed,
        {
            "parser_name": f"TextPasteParser ({platform})",
            "used_fallback": False,
            "robots_msg": "",
            "warnings": warnings,
        },
    )


def _handle_collect(url: str) -> None:
    if not url or not url.strip().startswith("http"):
        st.warning("올바른 URL을 입력해주세요. (http로 시작)")
        return

    _clear_preview_state()
    result = None
    with st.status("수집 중… 브라우저 창이 잠깐 열립니다.", expanded=True) as box:
        try:
            result = service.collect(url.strip())
            box.update(label="수집 완료", state="complete")
        except Exception as e:  # 백스톱: 트레이스백 노출 금지
            box.update(label="수집 실패", state="error")
            st.error(f"예기치 못한 오류: {e}")

    if result is None:
        return

    if result.already_cached:
        st.warning(f"이미 등록된 URL입니다: {result.canonical_url}")
    elif not result.robots_ok:
        st.warning(f"robots.txt에서 접근이 제한된 URL입니다. ({result.robots_msg})")
    elif result.post is None:
        st.error(result.error or "수집에 실패했습니다.")
    else:
        d = asdict(result.post)
        d["deadline_type"] = result.post.deadline_type.value
        _seed_pending_post(
            d,
            {
                "parser_name": result.parser_name,
                "used_fallback": result.used_fallback,
                "robots_msg": result.robots_msg,
                "warnings": result.warnings,
            },
        )


def _render_preview_and_save() -> None:
    meta = st.session_state.pending_meta or {}
    st.divider()
    st.markdown(f"**✔ 수집 완료 · 파서: {meta.get('parser_name', '')}**")
    if meta.get("robots_msg"):
        st.caption(f"robots.txt: {meta['robots_msg']}")
    if meta.get("used_fallback"):
        st.warning("전용 파서 실패 → Gemini 폴백으로 추출했습니다. 내용을 꼭 확인하세요.")
    for w in meta.get("warnings", []):
        st.caption(w)

    st.markdown("##### 미리보기 (저장 전 수정 가능)")
    c1, c2 = st.columns(2)
    with c1:
        st.text_input("회사명", key="edit_company")
        st.text_input("업종", key="edit_company_type")
        st.text_input("직원수", key="edit_employee_count")
        st.text_input("포지션", key="edit_position")
    with c2:
        st.text_input("마감일(원본)", key="edit_deadline_raw")
        st.text_input("마감일(파싱) — YYYY-MM-DD", key="edit_deadline_parsed")
        st.selectbox("마감유형", DEADLINE_TYPES, key="edit_deadline_type")
        st.text_input("회사설명", key="edit_company_description")

    st.text_area("주요업무", key="edit_responsibilities", height=120)
    st.text_area("자격요건", key="edit_requirements", height=120)
    st.text_area("우대사항", key="edit_preferred", height=120)
    st.text_area("비고(메모)", key="edit_memo", height=80)
    st.caption(f"URL: {st.session_state.pending_post.get('url', '')}")

    b1, b2, _ = st.columns([1, 1, 5])
    with b1:
        if st.button("💾 저장", type="primary", key="save_btn"):
            _handle_save()
    with b2:
        if st.button("취소", key="cancel_btn"):
            _clear_preview_state()
            st.rerun()


def _handle_save() -> None:
    pending = st.session_state.pending_post or {}
    edited = {f: st.session_state.get(f"edit_{f}", "") for f in EDIT_FIELDS}
    edited["deadline_type"] = st.session_state.get("edit_deadline_type", "unknown")
    edited["url"] = pending.get("url", "")
    edited["created_at"] = pending.get("created_at", "")
    edited["status"] = pending.get("status", "interest")

    try:
        post = service.build_post(edited)
        with st.spinner("Google Sheets에 저장 중…"):
            service.save(post)
    except PermissionError:
        st.error("Google Sheets 권한 오류. 서비스 계정 이메일에 편집자 권한을 부여했는지 확인해주세요.")
        return
    except Exception as e:
        msg = str(e)
        if "quota" in msg.lower():
            st.error("Google Sheets API 한도 초과. 잠시 후 다시 시도해주세요.")
        else:
            st.error(f"저장 실패: {msg}")
        return

    st.session_state.jobs_cache = None
    st.session_state.status_records = None
    st.session_state.dash_rows = None
    st.session_state.last_saved = f"저장 완료: {post.company} · {post.position}"
    _clear_preview_state()
    st.rerun()


# ---------------------------------------------------------------------------
# 탭 2: 목록 (테이블 / 칸반 보드)
# ---------------------------------------------------------------------------
def _record_deadline_for_badge(record: dict) -> str:
    """온라인/오프라인 공고 dict에서 D-Day 배지 계산용 마감일 문자열 추출."""
    dtype = str(record.get("마감유형", "") or "").strip().lower()
    if dtype == "rolling":
        return "상시"
    return str(
        record.get("마감일(파싱)")
        or record.get("마감일(원본)")
        or record.get("deadline_parsed")
        or record.get("deadline_raw")
        or ""
    )


def _render_kanban_board(records: list[dict], *, online: bool) -> None:
    """저장된 공고를 5단계 칸반 컬럼(관심·지원·서류·면접·최종)으로 렌더링한다."""
    grouped = matching_ui.group_jobs_for_kanban(records)
    if not online:
        st.caption(
            "ⓘ 로컬 캐시 항목은 상태·마감일 정보가 없어 '관심' 컬럼에 기본 배치됩니다. "
            "전체 파이프라인과 D-Day 배지는 'Google Sheets (온라인)'에서 확인할 수 있습니다."
        )
    else:
        st.caption(
            "ⓘ 긴급도 배지: 🔴 D-1 이내 (긴급) · 🟠 D-3 이내 (임박) · 🟡 D-7 이내 · 🟢 여유 · ⚪ 상시/마감"
        )

    cols = st.columns(len(matching_ui.KANBAN_COLUMNS))
    for col_idx, col_name in enumerate(matching_ui.KANBAN_COLUMNS):
        items = grouped.get(col_name, [])
        with cols[col_idx]:
            st.markdown(
                f"<div class='jm-kanban-col-header'>"
                f"<span>{escape(col_name)}</span>"
                f"<span class='jm-kanban-count'>{len(items)}</span>"
                f"</div>",
                unsafe_allow_html=True,
            )
            if not items:
                st.caption("공고 없음")
                continue
            for item_idx, rec in enumerate(items):
                info = matching_ui.extract_job_display_fields(rec)
                deadline_str = _record_deadline_for_badge(rec)
                dday_info = matching_ui.format_urgent_dday_badge(deadline_str)
                cur_status = str(rec.get("상태", "") or rec.get("status", "") or "")
                badge_parts = [dday_info["html"]]
                if cur_status and cur_status not in {"interest", "applied"}:
                    badge_parts.append(_status_badge(cur_status))
                with st.container(border=True):
                    st.markdown(
                        f"<div class='jm-kanban-company'>{escape(info['company'])}</div>"
                        f"<div class='jm-kanban-position'>{escape(info['position'])}</div>"
                        f"<div class='jm-kanban-meta'>{''.join(badge_parts)}</div>",
                        unsafe_allow_html=True,
                    )
                    if online:
                        if st.button(
                            "상세 보기",
                            key=f"kanban_det_{col_idx}_{item_idx}",
                            width="stretch",
                        ):
                            _render_job_detail_dialog(rec)


def _render_list_tab() -> None:
    st.subheader("저장된 공고 목록")
    c1, c2, c3 = st.columns([3, 2.5, 1])
    with c1:
        source = st.radio(
            "데이터 소스",
            ["로컬 캐시", "Google Sheets (온라인)"],
            horizontal=True,
            key="list_source",
        )
    with c2:
        view_mode = st.radio(
            "보기 방식",
            ["테이블 보기", "칸반 보드 보기"],
            horizontal=True,
            key="list_view_mode",
        )
    with c3:
        st.write("")
        if st.button("새로고침", key="list_refresh"):
            st.session_state.jobs_cache = None

    online = source.startswith("Google")

    if st.session_state.jobs_cache is None or st.session_state.jobs_cache_online != online:
        try:
            with st.spinner("불러오는 중…"):
                st.session_state.jobs_cache = service.list_jobs(online=online)
                st.session_state.jobs_cache_online = online
        except Exception as e:
            st.error(f"목록 조회 실패: {e}")
            st.session_state.jobs_cache = []
            st.session_state.jobs_cache_online = online

    records = st.session_state.jobs_cache or []
    st.caption(f"{len(records)}건")
    if not records:
        st.info("저장된 공고가 없습니다.")
        return

    if view_mode == "칸반 보드 보기":
        _render_kanban_board(records, online=online)
    elif online:
        st.caption("ⓘ 행을 클릭하면 상세 보기 + 상태/메모 편집 창이 열립니다.")
        view = [
            {
                "회사": r.get("회사명", ""),
                "포지션": r.get("포지션", ""),
                "마감일": r.get("마감일(파싱)", "") or r.get("마감일(원본)", ""),
                "D-Day": matching_ui.format_urgent_dday_badge(_record_deadline_for_badge(r))["label"],
                "상태": service.STATUS_LABELS.get(str(r.get("상태", "")), r.get("상태", "")),
                "등록일": r.get("등록일", ""),
                "수집방식": r.get("수집방식", "") or "수동",
                "검색키워드": r.get("검색키워드", ""),
            }
            for r in records
        ]
        styled_view = pd.DataFrame(view).style.map(_dday_cell_color, subset=["D-Day"])
        event = st.dataframe(
            styled_view,
            width="stretch",
            hide_index=True,
            on_select="rerun",
            selection_mode="single-row",
            key="list_df",
        )
        sel = event.selection.rows if event and event.selection else []
        if sel:
            rec = records[sel[0]]
            # 같은 행을 다시 선택하기 전까지는 (모달 닫기/저장 후) 재오픈 방지
            if st.session_state.detail_opened_url != rec.get("URL", ""):
                st.session_state.detail_opened_url = rec.get("URL", "")
                _render_job_detail_dialog(rec)
        else:
            st.session_state.detail_opened_url = None
    else:
        view = [
            {
                "회사": r.get("company", ""),
                "포지션": r.get("position", ""),
                "등록일": r.get("last_seen", ""),
            }
            for r in records
        ]
        st.dataframe(view, width="stretch", hide_index=True)
        st.caption("ⓘ 상세 보기는 'Google Sheets (온라인)' 소스에서 지원됩니다.")

    if not online:
        st.divider()
        confirm = st.checkbox(
            "로컬 캐시를 비우면 되돌릴 수 없습니다 (Google Sheets 데이터는 유지).",
            key="cache_clear_confirm",
        )
        if st.button("🗑️ 로컬 캐시 비우기", disabled=not confirm, key="cache_clear_btn"):
            try:
                service.clear_cache()
            except Exception as e:
                st.error(f"캐시 비우기 실패: {e}")
            else:
                st.session_state.jobs_cache = None
                st.success("로컬 캐시를 비웠습니다.")
                st.rerun()


# ---------------------------------------------------------------------------
# 탭 3: 마감 알림
# ---------------------------------------------------------------------------
def _render_notify_tab() -> None:
    _render_deadline_section()
    st.divider()
    _render_stale_section()


def _render_deadline_section() -> None:
    st.subheader("마감 임박 알림")
    st.caption(f"마감 D-{config.NOTIFY_DAYS_BEFORE} 이내의 공고를 확인하고 Slack으로 알립니다.")

    if st.button("마감 임박 조회", key="notify_query"):
        try:
            with st.spinner("시트 조회 중…"):
                st.session_state.upcoming_jobs = service.find_upcoming(config.NOTIFY_DAYS_BEFORE)
        except Exception as e:
            st.error(f"시트 조회 실패: {e}")
            st.session_state.upcoming_jobs = None

    jobs = st.session_state.upcoming_jobs
    if jobs is None:
        return
    if not jobs:
        st.info("마감 임박 공고가 없습니다.")
        return

    critical_cnt = sum(1 for j in jobs if isinstance(j.get("days_left"), int) and j["days_left"] <= 1)
    warning_cnt = sum(1 for j in jobs if isinstance(j.get("days_left"), int) and 2 <= j["days_left"] <= 3)
    if critical_cnt or warning_cnt:
        chips = []
        if critical_cnt:
            chips.append(
                f"<span style='background:#B91C1C;color:#fff;padding:2px 10px;"
                f"border-radius:999px;font-size:0.82rem;font-weight:700;'>🔴 D-1 이내 긴급 {critical_cnt}건</span>"
            )
        if warning_cnt:
            chips.append(
                f"<span style='background:#EA580C;color:#fff;padding:2px 10px;"
                f"border-radius:999px;font-size:0.82rem;font-weight:700;'>🟠 D-3 이내 임박 {warning_cnt}건</span>"
            )
        st.markdown(" ".join(chips), unsafe_allow_html=True)

    view = []
    for j in jobs:
        dl = j.get("days_left")
        if dl == 0:
            dday_display = "🔴 D-Day 긴급"
        elif dl == 1:
            dday_display = "🔴 D-1 긴급"
        elif isinstance(dl, int) and dl <= 3:
            dday_display = f"🟠 D-{dl} 임박"
        else:
            dday_display = f"D-{dl}"
        view.append(
            {
                "회사": j.get("company", ""),
                "포지션": j.get("position", ""),
                "마감일": j.get("deadline", ""),
                "D-day": dday_display,
                "마지막 발송": j.get("notified") or "—",
            }
        )
    styled_upcoming = pd.DataFrame(view).style.map(_dday_cell_color, subset=["D-day"])
    st.dataframe(styled_upcoming, width="stretch", hide_index=True)

    # 발송 이력과 무관하게 항상 다시 보낼 수 있다 (사용자가 직접 제어)
    if st.button(f"📨 Slack으로 발송 ({len(jobs)}건)", type="primary", key="notify_send"):
        try:
            ok = service.send_notifications(jobs)
        except Exception as e:
            st.error(f"발송 실패: {e}")
            return
        if ok:
            service.mark_all_notified(jobs)
            st.success(f"Slack 알림 발송 완료! ({len(jobs)}건) — 필요하면 다시 발송할 수 있습니다.")
            # '마지막 발송' 컬럼 갱신
            st.session_state.upcoming_jobs = service.find_upcoming(config.NOTIFY_DAYS_BEFORE)
        else:
            st.error("Slack Webhook URL이 설정되지 않았거나 발송에 실패했습니다.")


def _render_stale_section() -> None:
    st.subheader(f"지원 후 {config.STALE_APPLY_DAYS}일+ 후속 체크")
    st.caption("지원완료 후 진행이 없는 공고를 확인하고 Slack 리마인더를 보냅니다.")

    if st.button("후속 체크 조회", key="stale_query"):
        try:
            with st.spinner("시트 조회 중…"):
                st.session_state.stale_jobs = service.find_stale_applications(config.STALE_APPLY_DAYS)
            st.session_state.stale_sent = False
        except Exception as e:
            st.error(f"시트 조회 실패: {e}")
            st.session_state.stale_jobs = None

    jobs = st.session_state.stale_jobs
    if jobs is None:
        return
    if not jobs:
        st.info("후속 체크 대상 공고가 없습니다.")
        return

    view = [
        {
            "회사": j.get("company", ""),
            "포지션": j.get("position", ""),
            "지원일": j.get("applied_date", ""),
            "경과": f"{j.get('elapsed')}일",
        }
        for j in jobs
    ]
    st.dataframe(view, width="stretch", hide_index=True)

    if st.session_state.stale_sent:
        st.success("이미 발송했습니다.")
        return

    if st.button("📨 후속 리마인더 발송", type="primary", key="stale_send"):
        try:
            ok = service.send_application_reminders(jobs)
        except Exception as e:
            st.error(f"발송 실패: {e}")
            return
        if ok:
            service.mark_all_reminded(jobs)
            st.session_state.stale_sent = True
            st.success(f"후속 리마인더 발송 완료! ({len(jobs)}건)")
        else:
            st.error("Slack Webhook URL이 설정되지 않았거나 발송에 실패했습니다.")


# ---------------------------------------------------------------------------
# 탭 4: 상태 변경
# ---------------------------------------------------------------------------
def _render_status_tab() -> None:
    st.subheader("지원 상태 변경")
    c1, c2 = st.columns([4, 1])
    with c2:
        st.write("")
        if st.button("목록 새로고침", key="status_refresh"):
            st.session_state.status_records = None

    if st.session_state.status_records is None:
        try:
            with st.spinner("공고 목록 불러오는 중…"):
                st.session_state.status_records = service.list_jobs(online=True)
        except Exception as e:
            st.error(f"공고 목록 조회 실패: {e}")
            st.session_state.status_records = []

    records = st.session_state.status_records or []
    options = {}
    for r in records:
        url = r.get("URL", "")
        if not url:
            continue
        options[f"{r.get('회사명', '')} — {r.get('포지션', '')}"] = url

    if not options:
        st.info("상태를 변경할 공고가 없습니다. (Google Sheets에 저장된 공고가 필요합니다)")
        return

    label = st.selectbox("공고 선택", list(options.keys()), key="status_job")
    new_status = st.selectbox(
        "변경할 상태",
        service.VALID_STATUSES,
        format_func=lambda s: service.STATUS_LABELS.get(s, s),
        key="status_value",
    )

    if st.button("상태 적용", type="primary", key="status_apply"):
        url = options[label]
        try:
            with st.spinner("적용 중…"):
                updated = service.change_status(url, new_status)
        except Exception as e:
            st.error(f"상태 변경 실패: {e}")
            return
        if updated:
            st.session_state.jobs_cache = None
            st.session_state.status_records = None
            st.session_state.dash_rows = None
            st.success(f"상태 변경 완료: {service.STATUS_LABELS.get(new_status, new_status)}")
        else:
            st.warning("해당 공고를 찾을 수 없습니다.")


# ---------------------------------------------------------------------------
# 대시보드 렌더 헬퍼 (플랫폼 현황 / 최근 공고 / D-day 색상 / 인사이트)
# ---------------------------------------------------------------------------
def _lookup_row(rows: list[dict], url: str) -> dict | None:
    for r in rows:
        if str(r.get("URL", "")) == url:
            return r
    return None


def _new_badge() -> str:
    return (
        "<span style='display:inline-flex;align-items:center;gap:6px;"
        "background:rgba(37,99,235,0.10);color:#1D4ED8;"
        "border:1px solid rgba(37,99,235,0.24);"
        "padding:2px 9px;border-radius:999px;font-size:0.78rem;"
        "font-weight:600;line-height:1.4;white-space:nowrap;'>"
        "<span style='width:6px;height:6px;border-radius:50%;"
        "background:#2563EB;display:inline-block;flex-shrink:0;'></span>"
        "신규</span>"
    )


def _render_platform_status(platform_counts: list[dict]) -> None:
    if not platform_counts:
        st.caption("데이터 없음")
        return
    view = [
        {"플랫폼": p["platform"], "수집": p["collected"], "신규(주)": p["new_week"],
         "마감": p["closed"], "최근 수집": p["last_collected"] or "—"}
        for p in platform_counts
    ]
    st.dataframe(view, width="stretch", hide_index=True)


def _render_recent_jobs(recent: list[dict], rows: list[dict]) -> None:
    if not recent:
        st.caption("최근 수집한 공고가 없습니다.")
        return
    for i, j in enumerate(recent):
        c1, c2, c3, c4 = st.columns([5, 2, 1.3, 1.3])
        c1.markdown(f"**{j['company']}** · {j['position']}")
        badge = _new_badge() if j["is_new"] else _status_badge(j["status"])
        c2.markdown(badge, unsafe_allow_html=True)
        if c3.button("⭐ 관심", key=f"recent_int_{i}"):
            try:
                service.change_status(j["url"], "interest")
            except Exception as e:
                st.error(f"실패: {e}")
            else:
                st.session_state.dash_rows = None
                st.session_state.jobs_cache = None
                st.session_state.status_records = None
                st.rerun()
        if c4.button("📋 상세", key=f"recent_det_{i}"):
            rec = _lookup_row(rows, j["url"])
            if rec:
                _render_job_detail_dialog(rec)


def _dday_cell_color(v: str) -> str:
    s = str(v).strip()
    if "오늘!" in s or "D-Day" in s:
        n = 0
    elif "D-" in s:
        tail = s.split("D-", 1)[1].split()[0]
        try:
            n = int(tail)
        except ValueError:
            return ""
    else:
        return ""
    if n <= 1:
        return "background-color:#B91C1C;color:white;font-weight:700"
    if n <= 3:
        return "background-color:#EA580C;color:white;font-weight:700"
    if n <= 5:
        return "background-color:#CA8A04;color:white;font-weight:700"
    return ""


def _render_insights(ins: dict) -> None:
    parts = [f"이번 주 신규 {ins['new_total']}건"]
    if ins["new_top_roles"]:
        roles = " · ".join(f"{r} {c}" for r, c in ins["new_top_roles"])
        parts.append(f"주요 직군 {roles}")
    parts.append(f"마감 임박 {ins['upcoming_count']}건")
    parts.append(f"관심 등록 미지원 {ins['interest_not_applied']}건")
    st.info("🤖 AI 채용 인사이트 — " + " / ".join(parts))
    st.caption("※ 추세 %가 아닌 실제 집계 기준")


# ---------------------------------------------------------------------------
# 탭 0: 대시보드
# ---------------------------------------------------------------------------
def _render_dashboard_tab() -> None:
    if st.session_state.dash_rows is None:
        st.session_state["dash_fallback_notice"] = None
        try:
            with st.spinner("불러오는 중…"):
                st.session_state.dash_rows = service.list_jobs(online=True)
        except Exception:
            local_rows = service.list_jobs(online=False)
            if local_rows:
                st.session_state.dash_rows = local_rows
                st.session_state["dash_fallback_notice"] = (
                    "Google Sheets 미연동(로컬 환경)으로 **로컬 캐시 데이터**를 표시하고 있습니다."
                )
            else:
                st.session_state.dash_rows = list(matching_ui.SAMPLE_JOBS)
                st.session_state["dash_fallback_notice"] = (
                    "로컬 데모 모드 · Google Sheets 미연동으로 **샘플 공고 데이터**를 표시 중입니다."
                )

    rows = st.session_state.dash_rows or []
    s = service.dashboard_summary(rows) if rows else {"total": 0, "new_this_week": 0, "upcoming": [], "rolling": 0}
    mode_label = "데모 워크스페이스" if st.session_state.get("dash_fallback_notice") else "Google Sheets 실시간 연동"

    hero_l, hero_r = st.columns([5, 1])
    with hero_l:
        st.markdown(
            f"<div class='jm-hero-banner'>"
            f"<div>"
            f"<div class='jm-hero-eyebrow'>✨ CAREER COMMAND CENTER · {escape(mode_label)}</div>"
            f"<div class='jm-hero-title'>JobMate AI 취업 대시보드</div>"
            f"<div class='jm-hero-desc'>채용 공고 수집부터 이력서 매칭, 리라이트, STAR 모의면접까지 한눈에 관리합니다.</div>"
            f"</div>"
            f"<div class='jm-hero-pills'>"
            f"<div class='jm-hero-pill'>전체 공고 <strong>{s['total']}건</strong></div>"
            f"<div class='jm-hero-pill'>마감 임박 <strong>{len(s['upcoming'])}건</strong></div>"
            f"</div>"
            f"</div>",
            unsafe_allow_html=True,
        )
    with hero_r:
        st.write("")
        st.write("")
        if st.button("🔄 새로고침", key="dash_refresh", use_container_width=True):
            st.session_state.dash_rows = None
            st.rerun()

    if st.session_state.get("dash_fallback_notice"):
        st.info(st.session_state["dash_fallback_notice"])

    if not rows:
        st.info("저장된 공고가 없습니다. '수집' 탭에서 공고를 추가해 보세요.")
        return

    labelmap = service.STATUS_LABELS

    # 상단 KPI 4개 (고정)
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("총 수집 공고", f"{s['total']}건", help="시트에 저장된 전체 공고 수")
    k2.metric("신규 공고", f"{s['new_this_week']}건", help="최근 7일 내 등록")
    k3.metric("마감 임박", f"{len(s['upcoming'])}건", help="확정 마감 D-7 이내")
    k4.metric("상시 채용", f"{s['rolling']}건", help="마감유형이 상시(rolling)")

    # 플랫폼별 수집 현황
    st.divider()
    st.markdown("##### 플랫폼별 수집 현황")
    _render_platform_status(s["platform_counts"])

    # 직군별 / 상태별(지원) 분포
    st.divider()
    cA, cB = st.columns(2)
    with cA:
        st.markdown("##### 직군별 분포")
        if s["role_counts"]:
            df = pd.DataFrame(
                {"직군": list(s["role_counts"].keys()), "건수": list(s["role_counts"].values())}
            ).set_index("직군")
            st.bar_chart(df, horizontal=True)
        else:
            st.caption("데이터 없음")
    with cB:
        st.markdown("##### 상태별(지원) 분포")
        sc_labeled = {labelmap.get(k, k): v for k, v in s["status_counts"].items()}
        df2 = pd.DataFrame(
            {"상태": list(sc_labeled.keys()), "건수": list(sc_labeled.values())}
        ).set_index("상태")
        st.bar_chart(df2, horizontal=True)

    # 최근 수집 공고
    st.divider()
    st.markdown("##### 최근 수집 공고")
    _render_recent_jobs(s["recent"], rows)

    # 마감 임박 (D-day 색상)
    st.divider()
    st.markdown("##### 마감 임박 (D-7)")
    if s["upcoming"]:
        view = [
            {
                "회사": u["company"],
                "직무": u["position"],
                "마감일": u["deadline"],
                "D-day": "오늘!" if u["days_left"] == 0 else f"D-{u['days_left']}",
                "상태": labelmap.get(u["status"], u["status"]),
            }
            for u in s["upcoming"]
        ]
        sty = pd.DataFrame(view).style.map(_dday_cell_color, subset=["D-day"])
        st.dataframe(sty, width="stretch", hide_index=True)
    else:
        st.caption("마감 임박(D-7) 공고가 없습니다.")

    # AI 인사이트
    st.divider()
    _render_insights(s["insights"])


# ---------------------------------------------------------------------------
# 탭 5: 이력서 매칭
# ---------------------------------------------------------------------------
def _apply_match_card_status(
    *,
    card_key: str,
    url: str,
    company: str,
    target_status: str,
    online_sheets: bool,
) -> None:
    """매칭 카드 원클릭 상태 변경 (Sheets 연결 시 반영, 오프라인 시 토스트 피드백)."""
    label = service.STATUS_LABELS.get(target_status, target_status)
    health_info = service.health()
    sheets_connected = bool(
        health_info.get("sheets_id") and health_info.get("credentials_file")
    )

    st.session_state.match_status_overrides[card_key] = target_status

    if not online_sheets or not sheets_connected or not url:
        st.toast(
            f"오프라인 모드: '{company}' 공고를 '{label}' 상태로 표시했습니다. "
            "(Google Sheets 연결 시 자동 저장)",
            icon="ℹ️",
        )
        return

    try:
        updated = service.change_status(url, target_status)
    except Exception as e:
        st.toast(
            f"Google Sheets 연결 실패로 화면에만 '{label}' 표시했습니다: {e}",
            icon="⚠️",
        )
        return

    if updated:
        st.session_state.jobs_cache = None
        st.session_state.status_records = None
        st.session_state.dash_rows = None
        st.session_state.match_sheet_rows = None
        st.toast(f"'{company}' 상태를 '{label}'(으)로 저장했습니다.", icon="✅")
    else:
        st.toast(
            f"시트에서 '{company}' 공고를 찾을 수 없어 화면에만 '{label}' 표시했습니다.",
            icon="⚠️",
        )


def _render_match_result_card(rank: int, item: dict, *, online_sheets: bool = False) -> None:
    """랭킹된 단일 공고 매칭 결과를 카드 형태로 렌더링한다."""
    job = item.get("job") or {}
    match = item.get("match") or {}
    info = matching_ui.extract_job_display_fields(job)

    score = match.get("score", 0)
    summary_lines = match.get("summary_3lines") or []
    matched_skills = match.get("matched_skills") or []
    missing_skills = match.get("missing_skills") or []
    fit_reason = match.get("fit_reason") or ""
    source = match.get("source") or "rule"

    card_key = matching_ui.match_card_key(job, rank)
    cur_status = (
        st.session_state.match_status_overrides.get(card_key)
        or str(job.get("상태", "") or job.get("status", "") or "")
    )
    deadline_str = _record_deadline_for_badge(job)
    dday_html = (
        matching_ui.format_urgent_dday_badge(deadline_str)["html"] if deadline_str else ""
    )

    with st.container(border=True):
        c_title, c_badge = st.columns([4, 2.5])
        with c_title:
            title_text = f"#### #{rank}. {info['company']} · {info['position']}"
            st.markdown(title_text)
            if info["company_type"]:
                st.caption(info["company_type"])
        with c_badge:
            badge_items = [
                matching_ui.render_score_badge_html(score),
                matching_ui.render_source_badge_html(source),
            ]
            if dday_html:
                badge_items.append(dday_html)
            if cur_status:
                badge_items.append(_status_badge(cur_status))
            badges_html = (
                f"<div style='text-align:right;line-height:2;'>"
                f"{' '.join(badge_items)}"
                f"</div>"
            )
            st.markdown(badges_html, unsafe_allow_html=True)

        if summary_lines:
            st.markdown("**3줄 핵심 요약**")
            st.markdown("\n".join(f"- {line}" for line in summary_lines[:3]))

        sc1, sc2 = st.columns(2)
        with sc1:
            st.markdown("**일치 스킬**")
            st.markdown(
                matching_ui.render_skill_badges_html(
                    matched_skills, kind="matched", empty_text="직접 일치 스킬 없음"
                ),
                unsafe_allow_html=True,
            )
        with sc2:
            st.markdown("**부족 / 확인 필요 스킬**")
            st.markdown(
                matching_ui.render_skill_badges_html(
                    missing_skills, kind="missing", empty_text="핵심 누락 스킬 없음"
                ),
                unsafe_allow_html=True,
            )

        if fit_reason:
            st.markdown(f"**적합도 근거:** {fit_reason}")

        act1, act2, act3, _ = st.columns([1.2, 1.4, 1.4, 3])
        with act1:
            if st.button("⭐ 관심", key=f"match_interest_{rank}"):
                _apply_match_card_status(
                    card_key=card_key,
                    url=info["url"],
                    company=info["company"],
                    target_status="interest",
                    online_sheets=online_sheets,
                )
        with act2:
            if st.button("📨 지원완료", key=f"match_applied_{rank}"):
                _apply_match_card_status(
                    card_key=card_key,
                    url=info["url"],
                    company=info["company"],
                    target_status="applied",
                    online_sheets=online_sheets,
                )
        with act3:
            if info["url"]:
                st.link_button("🔗 원문 보기", info["url"])


def _render_matching_tab() -> None:
    st.subheader("🎯 이력서 매칭")
    st.caption(
        "이력서/프로필을 기준으로 채용 공고의 적합도(0~100점)와 매칭/부족 스킬을 분석합니다."
    )

    # 1) 이력서 입력: 파일 업로드(.md/.txt) 또는 직접 붙여넣기 (비위젯 공유 키와 동기화)
    matching_ui.init_widget_from_shared_text(
        st.session_state,
        shared_key="shared_resume_text",
        widget_key="match_resume_input",
    )

    c_up, c_sample = st.columns([4, 1.5])
    with c_up:
        uploaded = st.file_uploader(
            "이력서 파일 업로드 (.md / .txt)",
            type=["md", "txt"],
            key="match_resume_uploader",
        )
    with c_sample:
        st.write("")
        st.write("")
        if st.button("📝 샘플 이력서 채우기", key="match_fill_sample_resume"):
            st.session_state.shared_resume_text = matching_ui.SAMPLE_RESUME_TEXT
            st.session_state.match_resume_input = matching_ui.SAMPLE_RESUME_TEXT
            st.rerun()

    if uploaded is not None:
        raw_bytes = uploaded.getvalue()
        sig = (uploaded.name, hashlib.sha256(raw_bytes).hexdigest())
        if st.session_state.match_uploaded_sig != sig:
            decoded = matching_ui.decode_uploaded_resume(raw_bytes)
            st.session_state.shared_resume_text = decoded
            st.session_state.match_resume_input = decoded
            st.session_state.match_uploaded_sig = sig
            st.toast(f"'{uploaded.name}' 내용을 불러왔습니다.")

    resume_text = st.text_area(
        "이력서 / 프로필 텍스트 (직접 붙여넣기 또는 업로드 후 편집 가능)",
        key="match_resume_input",
        on_change=matching_ui.sync_shared_text_from_widget,
        kwargs={
            "state": st.session_state,
            "shared_key": "shared_resume_text",
            "widget_key": "match_resume_input",
        },
        height=200,
        placeholder="보유 기술(Python, SQL, LLM, RAG 등), 주요 프로젝트 경험, 희망 직무를 입력하세요.",
    )
    st.session_state.shared_resume_text = resume_text

    # 2) 분석 모드 토글 (기본 오프라인 규칙 기반 $0)
    use_gemini = st.toggle(
        "Gemini AI 심층 분석 사용 (체크 해제 시 오프라인 규칙 기반 $0)",
        value=False,
        key="match_use_gemini",
    )
    if use_gemini and not service.health().get("gemini"):
        st.caption(
            "⚠️ `GEMINI_API_KEY`가 설정되지 않아 실행 시 오프라인 규칙 기반 분석으로 자동 폴백됩니다."
        )

    st.divider()

    # 3) 분석 대상 공고 소스 선택 (Sheets 오프라인/빈 상태에서도 테스트 가능)
    source_mode = st.radio(
        "분석 대상 공고 소스",
        [
            "Google Sheets 공고",
            "샘플 공고 (오프라인 테스트)",
            "공고 직접 붙여넣기 (오프라인)",
        ],
        horizontal=True,
        key="match_job_source",
    )

    target_rows: list[dict] = []

    if source_mode == "Google Sheets 공고":
        c_info, c_ref = st.columns([4, 1])
        with c_ref:
            if st.button("시트 새로고침", key="match_sheet_refresh"):
                st.session_state.match_sheet_rows = None
                st.session_state.match_sheet_error = None

        if (
            st.session_state.match_sheet_rows is None
            and st.session_state.match_sheet_error is None
        ):
            try:
                with st.spinner("Google Sheets 공고 불러오는 중…"):
                    st.session_state.match_sheet_rows = service.list_jobs(online=True)
            except Exception as e:
                st.session_state.match_sheet_rows = []
                st.session_state.match_sheet_error = str(e)

        with c_info:
            if st.session_state.match_sheet_error:
                st.warning(
                    f"Google Sheets 연결에 실패했습니다: {st.session_state.match_sheet_error}\n\n"
                    "오프라인 환경이라면 위의 **'샘플 공고 (오프라인 테스트)'** 또는 "
                    "**'공고 직접 붙여넣기 (오프라인)'**를 선택해 바로 테스트할 수 있습니다."
                )
            else:
                rows = st.session_state.match_sheet_rows or []
                if rows:
                    st.caption(f"Google Sheets에서 {len(rows)}건의 공고를 불러왔습니다.")
                else:
                    st.info(
                        "Google Sheets에 저장된 공고가 없습니다. "
                        "'샘플 공고 (오프라인 테스트)' 또는 '공고 직접 붙여넣기'로 매칭을 체험해 보세요."
                    )
        target_rows = st.session_state.match_sheet_rows or []

    elif source_mode == "샘플 공고 (오프라인 테스트)":
        target_rows = list(matching_ui.SAMPLE_JOBS)
        st.caption(
            f"오프라인 데모용 샘플 공고 {len(target_rows)}건 "
            "(AI Engineer · Data Analyst · iOS 개발자)을 대상으로 매칭합니다."
        )

    else:
        mc1, mc2 = st.columns(2)
        manual_company = mc1.text_input(
            "회사명 (선택)", key="match_manual_company", placeholder="예: 에이아이랩"
        )
        manual_position = mc2.text_input(
            "포지션 (선택)", key="match_manual_position", placeholder="예: AI Engineer"
        )
        manual_jd = st.text_area(
            "공고 본문 (주요업무 / 자격요건 붙여넣기)",
            key="match_manual_jd",
            height=140,
            placeholder="채용 공고의 주요업무와 자격요건을 붙여넣으세요.",
        )
        manual_pref = st.text_area(
            "우대사항 (선택)",
            key="match_manual_pref",
            height=80,
            placeholder="우대 스킬이나 경험이 있다면 입력하세요.",
        )
        manual_row = matching_ui.build_manual_job_row(
            company=manual_company,
            position=manual_position,
            jd_text=manual_jd,
            preferred=manual_pref,
        )
        if manual_row is not None:
            target_rows = [manual_row]

    # 4) 실행 버튼
    run_match = st.button(
        "🎯 적합도 분석 실행",
        type="primary",
        key="match_run_btn",
    )

    if run_match:
        if not (resume_text or "").strip():
            st.warning("이력서/프로필 텍스트를 입력하거나 파일을 업로드해주세요.")
        elif not target_rows:
            st.warning("분석할 공고가 없습니다. 공고 소스를 확인하거나 샘플/직접 입력 모드를 사용해주세요.")
        else:
            spinner_msg = (
                "Gemini AI로 심층 매칭 분석 중…"
                if use_gemini
                else "오프라인 규칙 기반 매칭 분석 중…"
            )
            try:
                with st.spinner(spinner_msg):
                    st.session_state.match_results = service.rank_jobs_for_resume(
                        resume_text,
                        rows=target_rows,
                        use_gemini=use_gemini,
                    )
                    st.session_state.match_results_resume_text = (resume_text or "").strip()
                    st.session_state.match_results_online = (
                        source_mode == "Google Sheets 공고"
                    )
            except Exception as e:
                st.error(f"매칭 분석 실패: {e}")

    # 4.5) 이력서 A/B 비교 expander
    _render_ab_resume_compare(target_rows, resume_text, use_gemini=use_gemini)

    # 5) 결과 요약(부족 스킬 TOP 5) + 결과 카드 렌더링
    results = st.session_state.match_results
    if results is None:
        return
    if not results:
        st.info("표시할 매칭 결과가 없습니다.")
        return

    st.divider()
    top_score = results[0].get("match", {}).get("score", 0)
    st.markdown(f"### 매칭 결과 ({len(results)}건 · 최고 적합도 {top_score}점)")

    top_missing = matching_ui.aggregate_missing_skills(results, top_n=5)
    st.markdown("#### 📊 부족 스킬 TOP 5")
    if top_missing:
        st.caption("분석된 공고들에서 가장 자주 부족 스킬로 지적된 기술입니다.")
        missing_df = pd.DataFrame(
            {
                "스킬": [skill for skill, _ in top_missing],
                "공고 수": [count for _, count in top_missing],
            }
        ).set_index("스킬")
        st.bar_chart(missing_df, horizontal=True)
    else:
        st.caption("공통으로 부족한 스킬이 발견되지 않았습니다.")

    online_sheets = bool(st.session_state.match_results_online)
    for idx, item in enumerate(results, start=1):
        _render_match_result_card(idx, item, online_sheets=online_sheets)


def _render_ab_resume_compare(
    target_rows: list[dict],
    base_resume: str,
    *,
    use_gemini: bool = False,
) -> None:
    """동일 공고에 대해 두 이력서 초안(A/B)의 적합도와 고유 강점 스킬을 비교한다."""
    with st.expander("⚖️ 이력서 A/B 비교", expanded=False):
        st.caption(
            "선택한 공고 1건에 대해 두 이력서 버전의 적합도 점수, 점수 차이, 고유 강점 스킬을 나란히 비교합니다."
        )
        compare_jobs = list(target_rows) if target_rows else list(matching_ui.SAMPLE_JOBS)
        if not target_rows:
            st.caption("ⓘ 현재 소스에 공고가 없어 오프라인 샘플 공고로 A/B 비교를 제공합니다.")

        job_labels = [
            f"{matching_ui.extract_job_display_fields(j)['company']} · "
            f"{matching_ui.extract_job_display_fields(j)['position']}"
            for j in compare_jobs
        ]
        sel_idx = st.selectbox(
            "비교 대상 공고",
            options=list(range(len(compare_jobs))),
            format_func=lambda i: job_labels[i],
            key="ab_compare_job_idx",
        )

        if "ab_resume_a_input" not in st.session_state:
            st.session_state.ab_resume_a_input = (base_resume or "").strip()
        if "ab_resume_b_input" not in st.session_state:
            st.session_state.ab_resume_b_input = ""

        ca, cb = st.columns(2)
        with ca:
            label_a = st.text_input("버전 A 라벨", value="이력서 A", key="ab_label_a")
            resume_a = st.text_area(
                "이력서 A 초안",
                key="ab_resume_a_input",
                height=160,
                placeholder="첫 번째 이력서 초안을 입력하세요.",
            )
        with cb:
            label_b = st.text_input("버전 B 라벨", value="이력서 B", key="ab_label_b")
            resume_b = st.text_area(
                "이력서 B 초안",
                key="ab_resume_b_input",
                height=160,
                placeholder="두 번째 이력서 초안을 입력하세요.",
            )

        if st.button("⚖️ A/B 비교 실행", key="ab_compare_run_btn"):
            if not (resume_a or "").strip() or not (resume_b or "").strip():
                st.warning("이력서 A와 이력서 B 내용을 모두 입력해주세요.")
            else:
                try:
                    with st.spinner("이력서 A/B 비교 분석 중…"):
                        st.session_state.ab_compare_result = service.compare_resumes_for_job(
                            compare_jobs[sel_idx],
                            resume_a,
                            resume_b,
                            label_a=label_a,
                            label_b=label_b,
                            use_gemini=use_gemini,
                        )
                except Exception as e:
                    st.error(f"A/B 비교 실패: {e}")

        comp = st.session_state.ab_compare_result
        if not comp:
            return

        st.divider()
        st.markdown(f"**비교 결과: {comp['company']} · {comp['position']}**")
        m1, m2, m3 = st.columns(3)
        m1.metric(comp["label_a"], f"{comp['score_a']}점")
        delta_str = f"{comp['delta']:+d}점" if comp["delta"] != 0 else "0점 (동점)"
        m2.metric(comp["label_b"], f"{comp['score_b']}점", delta=delta_str)
        m3.metric("우세 버전", comp["winner_label"])

        st.info(comp["recommendation"])

        ra, rb = st.columns(2)
        with ra:
            st.markdown(f"##### {comp['label_a']}")
            st.markdown(
                matching_ui.render_score_badge_html(comp["score_a"]),
                unsafe_allow_html=True,
            )
            st.markdown("**고유 일치 스킬 (A만 보유)**")
            st.markdown(
                matching_ui.render_skill_badges_html(
                    comp["unique_matched_a"], kind="matched", empty_text="고유 스킬 없음"
                ),
                unsafe_allow_html=True,
            )
            st.markdown("**부족 스킬**")
            st.markdown(
                matching_ui.render_skill_badges_html(
                    comp["a"]["missing_skills"], kind="missing", empty_text="핵심 누락 스킬 없음"
                ),
                unsafe_allow_html=True,
            )
        with rb:
            st.markdown(f"##### {comp['label_b']}")
            st.markdown(
                matching_ui.render_score_badge_html(comp["score_b"]),
                unsafe_allow_html=True,
            )
            st.markdown("**고유 일치 스킬 (B만 보유)**")
            st.markdown(
                matching_ui.render_skill_badges_html(
                    comp["unique_matched_b"], kind="matched", empty_text="고유 스킬 없음"
                ),
                unsafe_allow_html=True,
            )
            st.markdown("**부족 스킬**")
            st.markdown(
                matching_ui.render_skill_badges_html(
                    comp["b"]["missing_skills"], kind="missing", empty_text="핵심 누락 스킬 없음"
                ),
                unsafe_allow_html=True,
            )


# ---------------------------------------------------------------------------
# 탭 7: 면접 준비 & 지원 현황 내보내기
# ---------------------------------------------------------------------------
def _safe_filename_part(value: str, fallback: str = "job") -> str:
    cleaned = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in (value or "").strip())
    cleaned = "_".join(part for part in cleaned.split("_") if part)
    return cleaned[:40] or fallback


def _render_interview_prep_tab() -> None:
    st.subheader("🎤 면접 준비")
    st.caption(
        "저장된 공고와 이력서 매칭 결과를 바탕으로 맞춤형 면접 질문, 어필 포인트, "
        "학습 체크리스트 및 지원 현황 리포트를 생성합니다."
    )

    # 1) 이력서 입력 (비위젯 공유 키를 통해 이력서 매칭 탭과 안전하게 공유)
    matching_ui.init_widget_from_shared_text(
        st.session_state,
        shared_key="shared_resume_text",
        widget_key="prep_resume_input",
    )

    c_resume_hdr, c_resume_btn = st.columns([4, 1.5])
    with c_resume_hdr:
        st.markdown("##### 1. 이력서 / 프로필")
    with c_resume_btn:
        if st.button("📝 샘플 이력서 채우기", key="prep_fill_sample_resume"):
            st.session_state.shared_resume_text = matching_ui.SAMPLE_RESUME_TEXT
            st.session_state.prep_resume_input = matching_ui.SAMPLE_RESUME_TEXT
            st.rerun()

    resume_text = st.text_area(
        "이력서 텍스트 (이력서 매칭 탭의 내용이 자동으로 공유됩니다)",
        key="prep_resume_input",
        on_change=matching_ui.sync_shared_text_from_widget,
        kwargs={
            "state": st.session_state,
            "shared_key": "shared_resume_text",
            "widget_key": "prep_resume_input",
        },
        height=160,
        placeholder="보유 기술(Python, SQL, LLM, RAG 등), 주요 프로젝트 경험, 희망 직무를 입력하세요.",
    )
    st.session_state.shared_resume_text = resume_text

    st.divider()

    # 2) 대상 공고 소스 선택
    st.markdown("##### 2. 면접 준비 대상 공고 선택")
    source_options = ["샘플 공고 (오프라인 테스트)", "Google Sheets 저장 공고"]
    if st.session_state.match_results:
        source_options.insert(0, "직전 매칭 결과 공고")

    prep_source = st.radio(
        "공고 소스",
        source_options,
        horizontal=True,
        key="prep_job_source",
    )

    candidate_jobs: list[dict] = []
    match_by_idx: dict[int, dict] = {}

    if prep_source == "직전 매칭 결과 공고":
        raw_matched_jobs = []
        for idx, item in enumerate(st.session_state.match_results or []):
            raw_matched_jobs.append(item.get("job") or {})
            if isinstance(item.get("match"), dict):
                match_by_idx[idx] = item["match"]
        candidate_jobs = matching_ui.apply_status_overrides_to_jobs(
            raw_matched_jobs,
            st.session_state.match_status_overrides,
        )
        st.caption(f"직전 매칭 결과에서 {len(candidate_jobs)}건의 공고를 불러왔습니다.")
    elif prep_source == "Google Sheets 저장 공고":
        c_info, c_ref = st.columns([4, 1])
        with c_ref:
            if st.button("시트 새로고침", key="prep_sheet_refresh"):
                st.session_state.match_sheet_rows = None
                st.session_state.match_sheet_error = None

        if (
            st.session_state.match_sheet_rows is None
            and st.session_state.match_sheet_error is None
        ):
            try:
                with st.spinner("Google Sheets 공고 불러오는 중…"):
                    st.session_state.match_sheet_rows = service.list_jobs(online=True)
            except Exception as e:
                st.session_state.match_sheet_rows = []
                st.session_state.match_sheet_error = str(e)

        with c_info:
            if st.session_state.match_sheet_error:
                st.warning(
                    f"Google Sheets 연결 실패: {st.session_state.match_sheet_error}\n\n"
                    "**'샘플 공고 (오프라인 테스트)'**로 오프라인에서 바로 면접 준비를 실행할 수 있습니다."
                )
            else:
                rows = st.session_state.match_sheet_rows or []
                if rows:
                    st.caption(f"Google Sheets에서 {len(rows)}건의 공고를 불러왔습니다.")
                else:
                    st.info("Google Sheets에 저장된 공고가 없습니다. 샘플 공고 모드를 사용해보세요.")
        candidate_jobs = st.session_state.match_sheet_rows or []
    else:
        candidate_jobs = list(matching_ui.SAMPLE_JOBS)
        st.caption(f"오프라인 샘플 공고 {len(candidate_jobs)}건을 불러왔습니다.")

    selected_idx: int | None = None
    if candidate_jobs:
        labels = []
        for i, job in enumerate(candidate_jobs):
            info = matching_ui.extract_job_display_fields(job)
            fresh_match = matching_ui.resolve_cached_match_result(
                match_by_idx.get(i),
                cached_resume_text=st.session_state.match_results_resume_text,
                current_resume_text=resume_text,
            )
            score_hint = (
                f" ({fresh_match['score']}점)" if fresh_match and "score" in fresh_match else ""
            )
            labels.append(f"{info['company']} · {info['position']}{score_hint}")

        selected_idx = st.selectbox(
            "대상 공고",
            options=list(range(len(candidate_jobs))),
            format_func=lambda i: labels[i],
            key="prep_selected_job_idx",
        )

    use_ai = st.toggle(
        "Gemini AI 심층 면접 질문 보강 (체크 해제 시 오프라인 규칙 기반 $0)",
        value=False,
        key="prep_use_ai",
    )
    if use_ai and not service.health().get("gemini"):
        st.caption("⚠️ `GEMINI_API_KEY`가 없어 오프라인 결정적 생성($0)으로 자동 폴백됩니다.")

    if st.button("🎤 면접 준비 가이드 생성", type="primary", key="prep_generate_btn"):
        if selected_idx is None:
            st.warning("면접을 준비할 공고를 선택해주세요.")
        elif not (resume_text or "").strip():
            st.warning("이력서 텍스트를 입력하거나 '샘플 이력서 채우기'를 눌러주세요.")
        else:
            selected_job = candidate_jobs[selected_idx]
            existing_match = matching_ui.resolve_cached_match_result(
                match_by_idx.get(selected_idx),
                cached_resume_text=st.session_state.match_results_resume_text,
                current_resume_text=resume_text,
            )
            spinner_msg = "Gemini AI로 면접 가이드 생성 중…" if use_ai else "오프라인 면접 가이드 생성 중…"
            try:
                with st.spinner(spinner_msg):
                    st.session_state.interview_prep_result = service.build_interview_prep(
                        selected_job,
                        resume_text,
                        match_result=existing_match,
                        use_ai=use_ai,
                    )
            except Exception as e:
                st.error(f"면접 가이드 생성 실패: {e}")

    # 3) 생성 결과 렌더링 + Markdown 체크리스트 다운로드
    prep = st.session_state.interview_prep_result
    if prep:
        st.divider()
        c_title, c_badge = st.columns([4, 2])
        with c_title:
            st.markdown(f"### 🎤 {prep['company']} · {prep['position']}")
        with c_badge:
            badges = " ".join(
                [
                    matching_ui.render_score_badge_html(prep.get("score", 0)),
                    matching_ui.render_source_badge_html(prep.get("source", "rule")),
                ]
            )
            st.markdown(f"<div style='text-align:right;'>{badges}</div>", unsafe_allow_html=True)

        sc1, sc2 = st.columns(2)
        with sc1:
            st.markdown("**강점 (일치 스킬)**")
            st.markdown(
                matching_ui.render_skill_badges_html(
                    prep.get("matched_skills", []), kind="matched", empty_text="직접 일치 스킬 없음"
                ),
                unsafe_allow_html=True,
            )
        with sc2:
            st.markdown("**보완 포인트 (부족 스킬)**")
            st.markdown(
                matching_ui.render_skill_badges_html(
                    prep.get("missing_skills", []), kind="missing", empty_text="핵심 누락 스킬 없음"
                ),
                unsafe_allow_html=True,
            )

        st.markdown("#### 💡 핵심 어필 포인트")
        for point in prep.get("appeal_points", []):
            st.markdown(f"- {point}")

        questions = prep.get("questions", [])
        st.markdown(f"#### ❓ 예상 면접 질문 ({len(questions)}개)")

        prep_sig = matching_ui.build_prep_progress_signature(prep)
        checked_flags = [
            bool(st.session_state.get(f"prep_q_done_{prep_sig}_{i}", False))
            for i in range(len(questions))
        ]
        progress = matching_ui.compute_prep_progress(checked_flags)
        st.progress(
            progress["ratio"],
            text=f"준비 진행률: {progress['done']}/{progress['total']} ({progress['percent']}%)",
        )
        if progress["total"] > 0 and progress["done"] == progress["total"]:
            st.success("🎉 모든 예상 면접 질문 연습을 완료했습니다!")

        for idx, q in enumerate(questions, start=1):
            cat = q.get("category", "면접 질문")
            cb_key = f"prep_q_done_{prep_sig}_{idx - 1}"
            is_done = bool(st.session_state.get(cb_key, False))
            prefix = "✅" if is_done else "⬜"
            with st.expander(f"{prefix} Q{idx}. [{cat}] {q.get('question', '')}", expanded=(idx <= 3)):
                st.checkbox("연습 완료", key=cb_key)
                if q.get("tip"):
                    st.info(f"💡 답변 팁: {q['tip']}")

        md_checklist = prep.get("markdown_checklist", "")
        fname = f"interview_prep_{_safe_filename_part(prep.get('company', ''))}.md"
        st.download_button(
            "📥 면접 체크리스트 다운로드 (.md)",
            data=md_checklist.encode("utf-8"),
            file_name=fname,
            mime="text/markdown",
            key="prep_download_md",
        )

    # 4) 지원 현황 리포트 원클릭 내보내기 (Markdown / CSV)
    st.divider()
    st.markdown("##### 3. 📤 지원 현황 리포트 내보내기")
    if not candidate_jobs:
        st.caption("내보낼 공고 목록이 없습니다. 위에서 공고 소스를 선택해주세요.")
    else:
        export_jobs = matching_ui.apply_status_overrides_to_jobs(
            candidate_jobs,
            st.session_state.match_status_overrides,
        )
        st.caption(f"현재 선택된 소스의 공고 {len(export_jobs)}건을 Markdown 또는 CSV로 내려받습니다.")
        md_report = service.export_applications_markdown(export_jobs)
        csv_report = service.export_applications_csv(export_jobs)
        today_tag = date.today().strftime("%Y%m%d")

        ec1, ec2, _ = st.columns([1.8, 1.8, 3])
        with ec1:
            st.download_button(
                "📄 지원 현황 리포트 (.md)",
                data=md_report.encode("utf-8"),
                file_name=f"jobmate_applications_{today_tag}.md",
                mime="text/markdown",
                key="export_apps_md_btn",
            )
        with ec2:
            st.download_button(
                "📊 지원 현황 표 (.csv)",
                data=csv_report.encode("utf-8-sig"),
                file_name=f"jobmate_applications_{today_tag}.csv",
                mime="text/csv",
                key="export_apps_csv_btn",
            )
        with st.expander("리포트 미리보기 (Markdown)", expanded=False):
            st.markdown(md_report)


# ---------------------------------------------------------------------------
# 탭 8: 맞춤 이력서 코치 & STAR 모의면접
# ---------------------------------------------------------------------------
def _resolve_coach_jobs(source_key: str) -> list[dict]:
    """코치/모의면접 탭에서 사용할 공고 목록을 오프라인/온라인 환경에 맞춰 로드한다."""
    source_options = ["샘플 공고 (오프라인 데모)", "Google Sheets 저장 공고"]
    if st.session_state.match_results:
        source_options.insert(0, "직전 매칭 결과 공고")

    selected_source = st.radio(
        "대상 공고 소스",
        source_options,
        horizontal=True,
        key=source_key,
    )

    if selected_source == "직전 매칭 결과 공고":
        jobs = [item.get("job") or {} for item in (st.session_state.match_results or [])]
        st.caption(f"직전 매칭 결과 공고 {len(jobs)}건을 불러왔습니다.")
        return jobs

    if selected_source == "Google Sheets 저장 공고":
        if (
            st.session_state.match_sheet_rows is None
            and st.session_state.match_sheet_error is None
        ):
            try:
                with st.spinner("Google Sheets 공고 불러오는 중…"):
                    st.session_state.match_sheet_rows = service.list_jobs(online=True)
            except Exception as e:
                st.session_state.match_sheet_rows = []
                st.session_state.match_sheet_error = str(e)
        if st.session_state.match_sheet_error:
            st.warning(
                f"Google Sheets 연결 실패로 오프라인 샘플 공고를 대신 사용합니다: "
                f"{st.session_state.match_sheet_error}"
            )
            return list(matching_ui.SAMPLE_JOBS)
        rows = st.session_state.match_sheet_rows or []
        if rows:
            st.caption(f"Google Sheets에서 {len(rows)}건의 공고를 불러왔습니다.")
            return rows
        st.info("Google Sheets에 공고가 없어 오프라인 샘플 공고를 표시합니다.")
        return list(matching_ui.SAMPLE_JOBS)

    st.caption(f"오프라인 데모용 샘플 공고 {len(matching_ui.SAMPLE_JOBS)}건을 불러왔습니다.")
    return list(matching_ui.SAMPLE_JOBS)


def _render_resume_rewriter_section() -> None:
    """맞춤 이력서 리라이터 서브탭."""
    st.markdown("#### 📝 JD 맞춤 이력서 불릿 리라이터 & 커버레터 코치")
    st.caption(
        "대상 공고(JD)와 이력서를 비교해 일치 스킬·누락 핵심 키워드를 추출하고, "
        "한국어 경력기술서 불릿 리라이트와 커버레터 초안을 생성합니다."
    )

    matching_ui.init_widget_from_shared_text(
        st.session_state,
        shared_key="shared_resume_text",
        widget_key="coach_resume_input",
    )

    c_hdr, c_btn = st.columns([4, 1.6])
    with c_hdr:
        st.markdown("##### 1. 내 이력서 / 경력기술서")
    with c_btn:
        if st.button("📝 샘플 이력서 채우기", key="coach_fill_sample_resume", width="stretch"):
            st.session_state.shared_resume_text = matching_ui.SAMPLE_RESUME_TEXT
            st.session_state.coach_resume_input = matching_ui.SAMPLE_RESUME_TEXT
            st.rerun()

    resume_text = st.text_area(
        "이력서 텍스트 (이력서 매칭·면접 준비 탭과 자동 동기화)",
        key="coach_resume_input",
        on_change=matching_ui.sync_shared_text_from_widget,
        kwargs={
            "state": st.session_state,
            "shared_key": "shared_resume_text",
            "widget_key": "coach_resume_input",
        },
        height=170,
        placeholder="보유 기술, 프로젝트 경험, 정량 성과를 입력하세요.",
    )
    st.session_state.shared_resume_text = resume_text

    st.markdown("##### 2. 타겟 공고 선택")
    jobs = _resolve_coach_jobs("coach_rewriter_source")
    labels = [
        f"{matching_ui.extract_job_display_fields(j)['company']} · "
        f"{matching_ui.extract_job_display_fields(j)['position']}"
        for j in jobs
    ]
    sel_idx = st.selectbox(
        "리라이트 대상 공고",
        options=list(range(len(jobs))),
        format_func=lambda i: labels[i],
        key="coach_rewriter_job_idx",
    )

    use_gemini = st.toggle(
        "Gemini AI 리라이트 보강 사용 (체크 해제 시 오프라인 결정적 생성 $0)",
        value=False,
        key="coach_rewriter_use_gemini",
    )
    if use_gemini and not service.health().get("gemini"):
        st.caption("⚠️ `GEMINI_API_KEY`가 없어 오프라인 결정적 생성($0)으로 자동 폴백됩니다.")

    if st.button("✨ 맞춤 불릿 & 커버레터 생성", type="primary", key="coach_tailor_run"):
        if not (resume_text or "").strip():
            st.warning("이력서 텍스트를 입력하거나 '샘플 이력서 채우기'를 눌러주세요.")
        else:
            try:
                with st.spinner("JD 맞춤 이력서 리라이트 생성 중…"):
                    st.session_state.coach_tailor_result = service.tailor_resume_for_job(
                        resume_text,
                        jobs[sel_idx],
                        use_gemini=use_gemini,
                    )
            except Exception as e:
                st.error(f"리라이트 생성 실패: {e}")

    res = st.session_state.coach_tailor_result
    if not res:
        return

    st.divider()
    c_t, c_b = st.columns([4, 2])
    with c_t:
        st.markdown(f"#### {res['company']} · {res['position']}")
        st.caption(f"직군 분류: {res['role']}")
    with c_b:
        badges = " ".join(
            [
                matching_ui.render_score_badge_html(res["match_score"]),
                matching_ui.render_source_badge_html(res["source"]),
            ]
        )
        st.markdown(f"<div style='text-align:right;'>{badges}</div>", unsafe_allow_html=True)

    sc1, sc2 = st.columns(2)
    with sc1:
        st.markdown("**일치 핵심 스킬**")
        st.markdown(
            matching_ui.render_skill_badges_html(
                res["matched_skills"], kind="matched", empty_text="직접 일치 스킬 없음"
            ),
            unsafe_allow_html=True,
        )
    with sc2:
        st.markdown("**누락 고우선순위 키워드 (필수 · 우대)**")
        st.markdown(
            matching_ui.render_skill_badges_html(
                res["missing_high_priority_keywords"],
                kind="missing",
                empty_text="핵심 누락 키워드 없음",
            ),
            unsafe_allow_html=True,
        )

    st.markdown("##### ✍️ 경력기술서 맞춤 불릿 리라이트")
    for item in res["rewritten_bullets"]:
        with st.container(border=True):
            st.markdown(f"**[{item['focus']}]**")
            st.write(item["rewritten"])
            if item.get("original_hint"):
                st.caption(f"근거: {item['original_hint']}")

    st.markdown("##### 💌 맞춤 커버레터 초안")
    with st.container(border=True):
        st.write(res["cover_letter_draft"])

    if res.get("keyword_integration_tips"):
        st.markdown("##### 💡 키워드 반영 전략")
        for tip in res["keyword_integration_tips"]:
            st.markdown(f"- {tip}")

    fname = f"tailored_resume_{_safe_filename_part(res.get('company', ''))}.md"
    st.download_button(
        "📥 맞춤 리라이트 리포트 다운로드 (.md)",
        data=res["markdown_output"].encode("utf-8"),
        file_name=fname,
        mime="text/markdown",
        key="coach_tailor_download_md",
    )


def _render_ab_pass_rate_section() -> None:
    """이력서 버전별 A/B 합격률 트래커 서브탭."""
    st.markdown("#### 📊 이력서 버전 A/B 합격률 트래커")
    st.caption(
        "이력서 버전(`v1`, `v2` 등)별 지원 결과(`서류합격`, `면접`, `최종합격`, `불합격`)를 "
        "누적 퍼널 기준으로 집계해 어떤 버전이 서류·면접 통과에 유리한지 추적합니다."
    )

    if st.session_state.coach_ab_records is None:
        st.session_state.coach_ab_records = []
        st.session_state.coach_ab_is_demo = False

    c_load1, c_load2, c_load3, _ = st.columns([1.8, 1.9, 1.1, 2.2])
    with c_load1:
        if st.button("🧪 데모 샘플 불러오기", key="ab_load_sample"):
            st.session_state.coach_ab_records = [dict(r) for r in service.SAMPLE_AB_APPLICATIONS]
            st.session_state.coach_ab_is_demo = True
            st.rerun()
    with c_load2:
        if st.button("🔄 Google Sheets 이력 동기화", key="ab_load_sheets"):
            try:
                rows = service.list_jobs(online=True)
                if rows:
                    st.session_state.coach_ab_records = [
                        {
                            "company": r.get("회사명", ""),
                            "position": r.get("포지션", ""),
                            "resume_version": r.get("이력서버전") or r.get("버전") or "v1",
                            "status": r.get("상태", ""),
                        }
                        for r in rows
                    ]
                    st.session_state.coach_ab_is_demo = False
                    st.toast(f"Google Sheets에서 {len(rows)}건을 불러왔습니다.", icon="✅")
                    st.rerun()
                else:
                    st.info("Google Sheets에 저장된 공고가 없어 현재 데이터를 유지합니다.")
            except Exception as e:
                st.warning(f"Google Sheets 미연동(오프라인 모드): {e}")
    with c_load3:
        if st.button("🗑️ 초기화", key="ab_clear_records"):
            st.session_state.coach_ab_records = []
            st.session_state.coach_ab_is_demo = False
            st.rerun()

    if st.session_state.coach_ab_is_demo:
        st.caption(
            "ⓘ 현재 **오프라인 데모 샘플**을 표시 중입니다. 실제 지원 결과를 추가하면 데모 샘플은 자동으로 비워집니다."
        )

    with st.expander("➕ 지원 결과 1건 추가", expanded=False):
        with st.form("ab_add_record_form"):
            ac1, ac2, ac3, ac4 = st.columns([2, 2, 1.2, 1.5])
            new_comp = ac1.text_input("회사명", placeholder="예: 에이아이랩")
            new_pos = ac2.text_input("포지션", placeholder="예: AI Engineer")
            new_ver = ac3.text_input("이력서 버전", value="v2")
            new_st = ac4.selectbox(
                "진행 상태",
                ["서류합격", "면접", "최종합격", "불합격", "지원완료"],
            )
            if st.form_submit_button("이력 추가", type="primary"):
                if st.session_state.coach_ab_is_demo:
                    st.session_state.coach_ab_records = []
                    st.session_state.coach_ab_is_demo = False
                st.session_state.coach_ab_records.append(
                    {
                        "company": new_comp.strip() or "(회사 미상)",
                        "position": new_pos.strip() or "(포지션 미상)",
                        "resume_version": new_ver.strip() or "v1",
                        "status": new_st,
                    }
                )
                st.rerun()

    records = st.session_state.coach_ab_records or []
    analytics = service.compute_resume_ab_pass_rates(records)

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("집계 지원 건수", f"{analytics['total_applications']}건")
    k2.metric("전체 서류 통과율", f"{analytics['overall_document_pass_rate']}%")
    k3.metric("전체 면접 진입률", f"{analytics['overall_interview_rate']}%")
    k4.metric("우세 이력서 버전", analytics["best_version"] or "—")

    st.info(f"📈 A/B 분석 인사이트 — {analytics['insight']}")

    versions = analytics["versions"]
    if versions:
        table_rows = [
            {
                "이력서 버전": v["version"],
                "지원 수": v["total_applied"],
                "서류 통과": f"{v['document_pass_count']}건 ({v['document_pass_rate']}%)",
                "면접 진입": f"{v['interview_count']}건 ({v['interview_rate']}%)",
                "최종 합격": f"{v['final_pass_count']}건 ({v['final_pass_rate']}%)",
                "불합격": f"{v['rejected_count']}건 ({v['rejection_rate']}%)",
            }
            for v in versions
        ]
        st.dataframe(table_rows, width="stretch", hide_index=True)

        chart_df = pd.DataFrame(
            {
                "버전": [v["version"] for v in versions],
                "서류 통과율(%)": [v["document_pass_rate"] for v in versions],
                "면접 진입률(%)": [v["interview_rate"] for v in versions],
                "최종 합격률(%)": [v["final_pass_rate"] for v in versions],
            }
        ).set_index("버전")
        st.bar_chart(chart_df)

    with st.expander(f"원본 지원 이력 보기 ({len(records)}건)", expanded=False):
        st.dataframe(records, width="stretch", hide_index=True)


def _render_star_mock_interview_section() -> None:
    """STAR 모의면접 채점 및 꼬리질문 코치 서브탭."""
    st.markdown("#### 🎯 STAR 모의면접 평가 & 꼬리질문 코치")
    st.caption(
        "면접 답변 초안을 STAR 프레임워크(Situation · Task · Action · Result, 각 25점 / 총 100점)로 "
        "채점하고, 누락 요소를 겨냥한 면접관 꼬리질문과 개선 가이드를 제공합니다."
    )

    jobs = _resolve_coach_jobs("coach_star_source")
    labels = [
        f"{matching_ui.extract_job_display_fields(j)['company']} · "
        f"{matching_ui.extract_job_display_fields(j)['position']}"
        for j in jobs
    ]
    sel_idx = st.selectbox(
        "모의면접 대상 공고",
        options=list(range(len(jobs))),
        format_func=lambda i: labels[i],
        key="coach_star_job_idx",
    )

    q_preset = st.selectbox(
        "예상 면접 질문 선택",
        options=list(service.SAMPLE_MOCK_QUESTIONS) + ["직접 입력"],
        key="coach_star_q_preset",
    )
    if q_preset == "직접 입력":
        question_text = st.text_input(
            "면접 질문 직접 입력",
            key="coach_star_q_custom",
            placeholder="예: 가장 도전적이었던 기술 문제와 해결 과정을 설명해주세요.",
        )
    else:
        question_text = q_preset

    if "coach_star_answer_input" not in st.session_state:
        st.session_state.coach_star_answer_input = ""

    sb1, sb2, _ = st.columns([1.6, 1.8, 3])
    with sb1:
        if st.button("✅ 강한 답변 예시 채우기", key="star_fill_strong"):
            st.session_state.coach_star_answer_input = service.SAMPLE_STRONG_STAR_ANSWER
            st.rerun()
    with sb2:
        if st.button("⚠️ 보완 필요 예시 채우기", key="star_fill_weak"):
            st.session_state.coach_star_answer_input = service.SAMPLE_WEAK_STAR_ANSWER
            st.rerun()

    answer_text = st.text_area(
        "내 답변 초안",
        key="coach_star_answer_input",
        height=180,
        placeholder="상황(S) → 과제(T) → 행동(A) → 정량 결과(R) 흐름으로 답변 초안을 작성해보세요.",
    )

    use_gemini = st.toggle(
        "Gemini AI 심층 STAR 평가 사용 (체크 해제 시 오프라인 루브릭 채점 $0)",
        value=False,
        key="coach_star_use_gemini",
    )
    if use_gemini and not service.health().get("gemini"):
        st.caption("⚠️ `GEMINI_API_KEY`가 없어 오프라인 루브릭 채점($0)으로 자동 폴백됩니다.")

    if st.button("🎯 STAR 채점 & 꼬리질문 생성", type="primary", key="coach_star_run"):
        if not (answer_text or "").strip():
            st.warning("답변 초안을 입력하거나 상단의 예시 채우기 버튼을 눌러주세요.")
        else:
            try:
                with st.spinner("STAR 프레임워크 평가 및 꼬리질문 생성 중…"):
                    st.session_state.coach_star_result = service.evaluate_star_answer(
                        jobs[sel_idx],
                        question_text,
                        answer_text,
                        use_gemini=use_gemini,
                    )
            except Exception as e:
                st.error(f"STAR 평가 실패: {e}")

    ev = st.session_state.coach_star_result
    if not ev:
        return

    st.divider()
    h1, h2 = st.columns([4, 2])
    with h1:
        st.markdown(f"#### 평가 결과 · {ev['company']} ({ev['position']})")
        st.caption(f"Q. {ev['question']}")
    with h2:
        badges = " ".join(
            [
                matching_ui.render_score_badge_html(ev["total_score"]),
                matching_ui.render_source_badge_html(ev["source"]),
            ]
        )
        st.markdown(f"<div style='text-align:right;'>{badges}</div>", unsafe_allow_html=True)

    # 4컬럼 STAR 점수 카드
    cols = st.columns(4)
    for col, comp in zip(cols, ("Situation", "Task", "Action", "Result")):
        info = ev["component_feedback"][comp]
        with col:
            with st.container(border=True):
                st.metric(info["label"], f"{info['score']} / 25", delta=info["status"])
                st.progress(info["score"] / 25.0)
                st.caption(info["feedback"])

    if ev["missing_components"]:
        missing_str = ", ".join(ev["missing_components"])
        st.warning(f"보완이 시급한 STAR 요소가 감지되었습니다: **{missing_str}**")
    else:
        st.success(f"STAR 4요소가 균형 있게 포함되었습니다! (종합 등급: {ev['grade']})")

    st.markdown("##### 💬 예상 꼬리질문 (면접관 심층 검증)")
    for idx, fup in enumerate(ev["follow_up_questions"], start=1):
        with st.container(border=True):
            st.markdown(f"**Q{idx}. [{fup['target_area']}]** {fup['question']}")
            st.caption(f"면접관 의도: {fup['intent']}")

    st.markdown("##### 💡 구체적 개선 팁")
    for tip in ev["improvement_tips"]:
        st.markdown(f"- {tip}")

    with st.expander("📋 STAR 답변 리라이트 템플릿", expanded=False):
        st.code(ev["star_rewrite_guide"], language="text")


def _render_career_coach_tab() -> None:
    st.subheader("✨ 맞춤 이력서 코치 & STAR 모의면접")
    st.caption(
        "JD 맞춤 경력기술서 리라이트, 이력서 버전 A/B 서류·면접 합격률 추적, "
        "STAR 모의면접 채점과 꼬리질문 훈련을 한 워크스페이스에서 수행합니다."
    )

    tab_rewrite, tab_ab, tab_star = st.tabs(
        [
            "📝 맞춤 이력서 리라이터",
            "📊 이력서 A/B 합격률 트래커",
            "🎯 STAR 모의면접 코치",
        ]
    )
    with tab_rewrite:
        _render_resume_rewriter_section()
    with tab_ab:
        _render_ab_pass_rate_section()
    with tab_star:
        _render_star_mock_interview_section()


# ---------------------------------------------------------------------------
# 메인 — 좌측 사이드바: 브랜드(상단) → 메뉴(일반 링크) → 환경 상태(최하단)
# ---------------------------------------------------------------------------
_pages = [
    st.Page(_render_dashboard_tab, title="대시보드", icon="📊", url_path="dashboard", default=True),
    st.Page(_render_collect_tab, title="수집", icon="➕", url_path="collect"),
    st.Page(_render_list_tab, title="목록", icon="📋", url_path="list"),
    st.Page(_render_notify_tab, title="마감 알림", icon="🔔", url_path="notify"),
    st.Page(_render_status_tab, title="지원상태 변경", icon="✏️", url_path="status"),
    st.Page(_render_matching_tab, title="이력서 매칭", icon="🎯", url_path="matching"),
    st.Page(_render_interview_prep_tab, title="면접 준비", icon="🎤", url_path="interview-prep"),
    st.Page(_render_career_coach_tab, title="이력서 코치 · 모의면접", icon="✨", url_path="career-coach"),
]
_nav = st.navigation(_pages, position="hidden")  # 기본 메뉴 숨김 → 아래 page_link로 직접 배치

with st.sidebar:
    # 상단 브랜드 카드
    st.markdown(
        "<div class='jm-sidebar-brand-card'>"
        "<div class='jm-sidebar-logo'>JM</div>"
        "<div>"
        "<div class='jm-sidebar-brand'>JobMate AI</div>"
        "<div class='jm-sidebar-sub'>Career OS · AI Job Copilot</div>"
        "</div>"
        "</div>",
        unsafe_allow_html=True,
    )
    st.page_link(_pages[0])           # 대시보드
    st.markdown("<div class='jm-sidebar-section'>채용공고</div>", unsafe_allow_html=True)
    st.page_link(_pages[1])           # 수집
    st.page_link(_pages[2])           # 목록
    st.page_link(_pages[5])           # 이력서 매칭
    st.page_link(_pages[6])           # 면접 준비
    st.page_link(_pages[7])           # 이력서 코치 · 모의면접
    st.markdown("<div class='jm-sidebar-section'>알림 · 관리</div>", unsafe_allow_html=True)
    st.page_link(_pages[3])           # 마감 알림
    st.page_link(_pages[4])           # 지원상태 변경
    # 하단 환경 상태 카드
    with st.container(key="sidebar_health"):
        _render_health_content()

# 선택된 페이지를 메인 영역에 렌더
_nav.run()
