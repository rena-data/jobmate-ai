"""이력서 A/B 비교, 주간 지원 다이제스트, 면접 진행률/긴급 배지 단위 테스트 — 네트워크 無.

실행: pytest tests/test_ab_and_digest.py -q
"""

from __future__ import annotations

from datetime import date
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import matcher
import matching_ui
import service
import weekly_digest


SAMPLE_AI_JOB = {
    "회사명": "에이아이랩",
    "업종": "AI SaaS",
    "포지션": "AI Engineer (LLM/RAG)",
    "주요업무": "LLM 기반 RAG 서비스 설계 및 FastAPI 백엔드 구축",
    "자격요건": "Python, SQL, LLM, RAG, FastAPI, Docker 실무 경험",
    "우대사항": "Kubernetes, Gemini API, Streamlit 활용 경험",
    "URL": "https://www.wanted.co.kr/wd/ab-test-job",
}


# ---------------------------------------------------------------------------
# 1. A/B Resume Version Comparison
# ---------------------------------------------------------------------------
def test_compare_resumes_a_wins_with_unique_skills():
    resume_a = (
        "AI Engineer 경력. Python, SQL, LLM, RAG, FastAPI, Docker, Kubernetes, Gemini API 활용 "
        "RAG 파이프라인 및 백엔드 구축."
    )
    resume_b = "데이터 분석가 경력. Python, SQL, Pandas 기반 리포팅."

    result = matcher.compare_resumes_for_job(
        SAMPLE_AI_JOB,
        resume_a,
        resume_b,
        label_a="AI 특화본",
        label_b="데이터 일반본",
    )

    assert result["company"] == "에이아이랩"
    assert result["position"] == "AI Engineer (LLM/RAG)"
    assert result["label_a"] == "AI 특화본"
    assert result["label_b"] == "데이터 일반본"
    assert result["score_a"] > result["score_b"]
    assert result["delta"] == result["score_b"] - result["score_a"]
    assert result["delta"] < 0
    assert result["abs_delta"] == abs(result["delta"])
    assert result["winner"] == "A"
    assert result["winner_label"] == "AI 특화본"
    assert "Python" in result["shared_matched_skills"]
    assert "SQL" in result["shared_matched_skills"]
    assert "LLM" in result["unique_matched_a"]
    assert "RAG" in result["unique_matched_a"]
    assert result["unique_matched_b"] == []
    assert "AI 특화본" in result["recommendation"]
    assert result["a"]["score"] == result["score_a"]
    assert result["b"]["score"] == result["score_b"]


def test_compare_resumes_b_wins_and_suggests_merging_unique_a_skills():
    resume_a = "Python, Streamlit 기반 사내 대시보드 프로토타입 개발"
    resume_b = "AI Engineer. Python, SQL, LLM, RAG, FastAPI, Docker 기반 서비스 설계 및 운영"

    result = matcher.compare_resumes_for_job(SAMPLE_AI_JOB, resume_a, resume_b)

    assert result["winner"] == "B"
    assert result["winner_label"] == "이력서 B"
    assert result["delta"] > 0
    assert "Streamlit" in result["unique_matched_a"]
    assert "LLM" in result["unique_matched_b"]
    assert "Streamlit" in result["recommendation"]
    assert "이력서 B" in result["recommendation"]


def test_compare_resumes_tie_case_and_blank_labels():
    resume_same = "Python, SQL, Docker 기반 데이터 파이프라인 개발"
    result = matcher.compare_resumes_for_job(
        SAMPLE_AI_JOB,
        resume_same,
        resume_same,
        label_a="   ",
        label_b="",
    )

    assert result["label_a"] == "이력서 A"
    assert result["label_b"] == "이력서 B"
    assert result["score_a"] == result["score_b"]
    assert result["delta"] == 0
    assert result["abs_delta"] == 0
    assert result["winner"] == "tie"
    assert result["winner_label"] == "동점"
    assert result["unique_matched_a"] == []
    assert result["unique_matched_b"] == []
    assert "동일한 적합도" in result["recommendation"]


def test_compare_resumes_empty_inputs_and_english_job_keys():
    en_job = {
        "company": "Acme AI",
        "position": "Backend Engineer",
        "requirements": "Python, FastAPI, Docker",
    }
    res = service.compare_resumes_for_job(en_job, "", "Python, FastAPI 경험")
    assert res["company"] == "Acme AI"
    assert res["position"] == "Backend Engineer"
    assert res["score_a"] == 0
    assert res["score_b"] > 0
    assert res["winner"] == "B"


# ---------------------------------------------------------------------------
# 2. Weekly Application Digest Formatter
# ---------------------------------------------------------------------------
def test_weekly_digest_counts_active_status_and_d3_deadlines():
    ref = date(2026, 12, 23)
    jobs = [
        {
            "회사명": "긴급AI",
            "포지션": "AI Engineer",
            "상태": "interest",
            "마감유형": "fixed",
            "마감일(파싱)": "2026-12-23",  # D-Day (critical)
            "URL": "https://example.com/1",
        },
        {
            "회사명": "내일마감랩",
            "포지션": "ML Engineer",
            "상태": "applied",
            "마감유형": "fixed",
            "마감일(파싱)": "2026-12-24",  # D-1 (critical)
            "URL": "https://example.com/2",
        },
        {
            "회사명": "삼일남음코",
            "포지션": "Data Analyst",
            "상태": "서류합격",  # Korean label normalization -> document_pass
            "마감유형": "fixed",
            "마감일(파싱)": "2026-12-26",  # D-3 (warning)
            "URL": "https://example.com/3",
        },
        {
            "회사명": "여유테크",
            "포지션": "Backend",
            "상태": "interview",
            "마감유형": "fixed",
            "마감일(파싱)": "2026-12-28",  # D-5 -> excluded from D-3
        },
        {
            "회사명": "상시채용사",
            "포지션": "AX Manager",
            "상태": "interest",
            "마감유형": "rolling",
            "마감일(파싱)": "2026-12-24",  # rolling -> excluded from deadlines
        },
        {
            "회사명": "탈락한곳",
            "포지션": "Engineer",
            "상태": "rejected",
            "마감유형": "fixed",
            "마감일(파싱)": "2026-12-24",  # inactive -> excluded from active & deadlines
        },
        {
            "회사명": "최종합격사",
            "포지션": "AI Lead",
            "상태": "final_pass",
            "마감유형": "fixed",
            "마감일(파싱)": "2026-12-22",  # past & terminal
        },
    ]

    digest = weekly_digest.build_weekly_digest(jobs, today=ref)

    assert digest["generated_date"] == "2026-12-23"
    assert digest["total_jobs"] == 7
    # active: interest(2) + applied(1) + document_pass(1) + interview(1) = 5
    assert digest["total_active"] == 5
    assert digest["status_breakdown"] == {
        "interest": 2,
        "applied": 1,
        "document_pass": 1,
        "interview": 1,
        "final_pass": 1,
        "rejected": 1,
    }
    assert digest["status_breakdown_labeled"]["서류합격"] == 1
    assert digest["status_breakdown_labeled"]["관심공고"] == 2

    upcoming = digest["upcoming_deadlines"]
    assert [u["company"] for u in upcoming] == ["긴급AI", "내일마감랩", "삼일남음코"]
    assert upcoming[0]["dday_label"] == "D-Day"
    assert upcoming[0]["urgency"] == "critical"
    assert upcoming[1]["dday_label"] == "D-1"
    assert upcoming[1]["urgency"] == "critical"
    assert upcoming[2]["dday_label"] == "D-3"
    assert upcoming[2]["urgency"] == "warning"

    # Slack Block Kit payload validation
    payload = digest["slack_payload"]
    assert "주간 지원 다이제스트" in payload["text"]
    assert payload["blocks"] == digest["slack_blocks"]
    block_types = [b["type"] for b in digest["slack_blocks"]]
    assert block_types[0] == "header"
    assert "section" in block_types
    assert "divider" in block_types
    assert block_types[-1] == "context"

    all_slack_text = " ".join(
        b.get("text", {}).get("text", "") for b in digest["slack_blocks"] if "text" in b
    )
    assert "긴급AI" in all_slack_text
    assert "🔴" in all_slack_text
    assert "🟠" in all_slack_text
    assert "https://example.com/1" in all_slack_text
    assert "탈락한곳" not in all_slack_text

    # Markdown digest validation
    md = digest["markdown"]
    assert "# 📬 주간 지원 현황 다이제스트 (2026-12-23)" in md
    assert "**활성 지원 건수:** 5건" in md
    assert "**D-3 마감 임박:** 3건" in md
    assert "[긴급AI · AI Engineer](https://example.com/1)" in md
    assert "🔴 **D-Day**" in md
    assert "🟠 **D-3**" in md


def test_weekly_digest_empty_jobs_and_service_wrapper():
    ref = date(2026, 12, 23)
    digest = service.build_weekly_digest([], today=ref)

    assert digest["total_jobs"] == 0
    assert digest["total_active"] == 0
    assert digest["status_breakdown"] == {}
    assert digest["upcoming_deadlines"] == []
    assert "등록된 채용 공고가 없습니다." in digest["markdown"]
    assert "마감 임박 공고가 없습니다." in digest["markdown"]
    assert digest["slack_payload"]["blocks"]


# ---------------------------------------------------------------------------
# 3. UI Helpers: Interview Prep Progress & Urgent D-1/D-3 Badges
# ---------------------------------------------------------------------------
def test_compute_prep_progress():
    assert matching_ui.compute_prep_progress([]) == {
        "done": 0,
        "total": 0,
        "ratio": 0.0,
        "percent": 0,
    }
    assert matching_ui.compute_prep_progress([False, False, False, False]) == {
        "done": 0,
        "total": 4,
        "ratio": 0.0,
        "percent": 0,
    }
    assert matching_ui.compute_prep_progress([True, False, True, False]) == {
        "done": 2,
        "total": 4,
        "ratio": 0.5,
        "percent": 50,
    }
    assert matching_ui.compute_prep_progress([True, True, True]) == {
        "done": 3,
        "total": 3,
        "ratio": 1.0,
        "percent": 100,
    }


def test_format_urgent_dday_badge_d1_red_and_d3_orange():
    ref = date(2026, 12, 23)

    d0 = matching_ui.format_urgent_dday_badge("2026-12-23", today=ref)
    assert d0["urgency"] == "critical"
    assert d0["color"] == "#B91C1C"
    assert "🔴" in d0["label"] and "D-Day" in d0["label"]

    d1 = matching_ui.format_urgent_dday_badge("2026-12-24", today=ref)
    assert d1["urgency"] == "critical"
    assert d1["color"] == "#B91C1C"
    assert "🔴" in d1["label"] and "D-1" in d1["label"]
    assert "#B91C1C" in d1["html"]

    d2 = matching_ui.format_urgent_dday_badge("2026-12-25", today=ref)
    assert d2["urgency"] == "warning"
    assert d2["color"] == "#EA580C"
    assert "🟠" in d2["label"] and "D-2" in d2["label"]

    d3 = matching_ui.format_urgent_dday_badge("2026-12-26", today=ref)
    assert d3["urgency"] == "warning"
    assert d3["color"] == "#EA580C"
    assert "🟠" in d3["label"] and "D-3" in d3["label"]
    assert "#EA580C" in d3["html"]

    d5 = matching_ui.format_urgent_dday_badge("2026-12-28", today=ref)
    assert d5["urgency"] == "soon"
    assert d5["color"] == "#CA8A04"

    d10 = matching_ui.format_urgent_dday_badge("2027-01-02", today=ref)
    assert d10["urgency"] == "safe"
    assert d10["color"] == "#15803D"

    rolling = matching_ui.format_urgent_dday_badge("상시", today=ref)
    assert rolling["urgency"] == "rolling"
    assert rolling["label"] == "상시"
