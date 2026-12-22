"""이력서 매칭 UI 헬퍼(matching_ui.py) 및 오프라인 랭킹 연동 단위 테스트 — 네트워크 無.

실행: pytest tests/test_app_helpers.py -q
"""

from __future__ import annotations

from datetime import date
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import matching_ui
import service


def test_score_tier_boundaries_and_clamping():
    assert matching_ui.score_tier(100) == ("높은 적합도", "#15803D")
    assert matching_ui.score_tier(75) == ("높은 적합도", "#15803D")
    assert matching_ui.score_tier(74) == ("보통 적합도", "#B45309")
    assert matching_ui.score_tier(50) == ("보통 적합도", "#B45309")
    assert matching_ui.score_tier(49) == ("낮은 적합도", "#B91C1C")
    assert matching_ui.score_tier(0) == ("낮은 적합도", "#B91C1C")
    assert matching_ui.score_tier(150) == ("높은 적합도", "#15803D")
    assert matching_ui.score_tier(-10) == ("낮은 적합도", "#B91C1C")


def test_render_score_badge_html_contains_clamped_score_and_label():
    html_high = matching_ui.render_score_badge_html(88)
    assert "88점 · 높은 적합도" in html_high
    assert "#15803D" in html_high

    html_clamped = matching_ui.render_score_badge_html(120)
    assert "100점 · 높은 적합도" in html_clamped


def test_render_skill_badges_html_colors_and_escaping():
    matched_html = matching_ui.render_skill_badges_html(
        ["Python", "C++", "<script>alert(1)</script>"],
        kind="matched",
    )
    assert "#ECFDF5" in matched_html
    assert "#047857" in matched_html
    assert "Python" in matched_html
    assert "C++" in matched_html
    assert "<script>" not in matched_html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in matched_html

    missing_html = matching_ui.render_skill_badges_html(["Kubernetes", "AWS"], kind="missing")
    assert "#FFF7ED" in missing_html
    assert "#C2410C" in missing_html
    assert "Kubernetes" in missing_html

    empty_html = matching_ui.render_skill_badges_html([], kind="missing", empty_text="누락 없음")
    assert "누락 없음" in empty_html


def test_render_source_badge_html():
    assert "Gemini AI" in matching_ui.render_source_badge_html("gemini")
    assert "규칙 기반 $0" in matching_ui.render_source_badge_html("rule")


def test_decode_uploaded_resume_encodings():
    utf8_bom = "\ufeff# 이력서\nPython, SQL".encode("utf-8")
    assert matching_ui.decode_uploaded_resume(utf8_bom) == "# 이력서\nPython, SQL"

    cp949_bytes = "한글 이력서 테스트".encode("cp949")
    assert matching_ui.decode_uploaded_resume(cp949_bytes) == "한글 이력서 테스트"

    assert matching_ui.decode_uploaded_resume(b"") == ""
    assert matching_ui.decode_uploaded_resume(None) == ""


def test_build_manual_job_row_and_display_fields():
    assert matching_ui.build_manual_job_row() is None
    assert matching_ui.build_manual_job_row(company="  ", jd_text="   ") is None

    row = matching_ui.build_manual_job_row(
        company="테스트코",
        position="AI Engineer",
        jd_text="Python, LLM, RAG 기반 서비스 개발",
        preferred="Docker 경험",
    )
    assert row is not None
    assert row["회사명"] == "테스트코"
    assert row["포지션"] == "AI Engineer"
    assert "RAG" in row["자격요건"]
    assert row["우대사항"] == "Docker 경험"

    display = matching_ui.extract_job_display_fields(row)
    assert display["company"] == "테스트코"
    assert display["position"] == "AI Engineer"

    en_display = matching_ui.extract_job_display_fields(
        {"company": "Acme", "position": "Backend", "url": "https://example.com"}
    )
    assert en_display == {
        "company": "Acme",
        "position": "Backend",
        "company_type": "",
        "url": "https://example.com",
    }


def test_sample_jobs_rank_offline_via_service():
    ranked = service.rank_jobs_for_resume(
        matching_ui.SAMPLE_RESUME_TEXT,
        rows=matching_ui.SAMPLE_JOBS,
        use_gemini=False,
    )
    assert len(ranked) == len(matching_ui.SAMPLE_JOBS)
    scores = [item["match"]["score"] for item in ranked]
    assert scores == sorted(scores, reverse=True)
    # AI Engineer 샘플 공고가 최상위, iOS 개발자가 최하위
    assert ranked[0]["job"]["회사명"] == "에이아이랩"
    assert ranked[-1]["job"]["회사명"] == "모바일스튜디오"
    assert ranked[0]["match"]["source"] == "rule"
    assert len(ranked[0]["match"]["summary_3lines"]) == 3
    assert "Python" in ranked[0]["match"]["matched_skills"]
    assert ranked[0]["match"]["fit_reason"]


def test_aggregate_missing_skills_top5_dedup_and_ties():
    results = [
        {"match": {"missing_skills": ["Kubernetes", "AWS", "kubernetes"]}},
        {"match": {"missing_skills": ["Kubernetes", "Docker", "Airflow"]}},
        {"match": {"missing_skills": ["AWS", "Tableau", "Swift", "GraphQL"]}},
        {"match": {"missing_skills": ["Kubernetes", "Docker"]}},
    ]
    top5 = matching_ui.aggregate_missing_skills(results, top_n=5)
    assert top5 == [
        ("Kubernetes", 3),
        ("AWS", 2),
        ("Docker", 2),
        ("Airflow", 1),
        ("GraphQL", 1),
    ]
    assert matching_ui.aggregate_missing_skills([], top_n=5) == []
    assert matching_ui.aggregate_missing_skills(results, top_n=0) == []


def test_aggregate_missing_skills_from_offline_sample_ranking():
    ranked = service.rank_jobs_for_resume(
        matching_ui.SAMPLE_RESUME_TEXT,
        rows=matching_ui.SAMPLE_JOBS,
        use_gemini=False,
    )
    top_missing = matching_ui.aggregate_missing_skills(ranked, top_n=5)
    assert top_missing
    assert len(top_missing) <= 5
    # Kubernetes appears in both AI Engineer and iOS Developer sample jobs
    top_map = dict(top_missing)
    assert top_map.get("Kubernetes", 0) >= 2


def test_format_dday_badge_urgency_levels_and_formats():
    ref = date(2026, 12, 22)

    # D-2 이내 빨강
    b0 = matching_ui.format_dday_badge("2026-12-22", today=ref)
    assert b0["label"] == "D-Day"
    assert b0["urgency"] == "urgent"
    assert b0["color"] == "#B91C1C"
    assert b0["days_left"] == 0
    assert "#B91C1C" in b0["html"] and "D-Day" in b0["html"]

    b2 = matching_ui.format_dday_badge("2026.12.24", today=ref)
    assert b2["label"] == "D-2"
    assert b2["urgency"] == "urgent"
    assert b2["color"] == "#B91C1C"

    # D-7 이내 주황
    b3 = matching_ui.format_dday_badge("2026/12/25", today=ref)
    assert b3["label"] == "D-3"
    assert b3["urgency"] == "soon"
    assert b3["color"] == "#D97706"

    b7 = matching_ui.format_dday_badge("2026-12-29", today=ref)
    assert b7["label"] == "D-7"
    assert b7["urgency"] == "soon"
    assert b7["color"] == "#D97706"

    # 여유 초록
    b8 = matching_ui.format_dday_badge("2026-12-30", today=ref)
    assert b8["label"] == "D-8"
    assert b8["urgency"] == "safe"
    assert b8["color"] == "#15803D"

    # 마감 / 상시
    past = matching_ui.format_dday_badge("2026-12-21", today=ref)
    assert past["label"] == "마감"
    assert past["urgency"] == "closed"
    assert past["color"] == "#6B7280"

    rolling = matching_ui.format_dday_badge("상시채용", today=ref)
    assert rolling["label"] == "상시"
    assert rolling["urgency"] == "rolling"
    assert rolling["days_left"] is None

    empty = matching_ui.format_dday_badge("", today=ref)
    assert empty["label"] == "상시"
    assert empty["urgency"] == "rolling"

    closed_text = matching_ui.format_dday_badge("마감", today=ref)
    assert closed_text["label"] == "마감"
    assert closed_text["urgency"] == "closed"


def test_group_jobs_for_kanban_columns_and_status_mapping():
    records = [
        {"회사명": "A사", "상태": "interest"},
        {"회사명": "B사", "상태": "applied"},
        {"회사명": "C사", "상태": "document_pass"},
        {"회사명": "D사", "상태": "document_fail"},
        {"회사명": "E사", "상태": "interview"},
        {"회사명": "F사", "상태": "final_pass"},
        {"회사명": "G사", "상태": "rejected"},
        {"company": "로컬캐시사"},  # 상태 없음 -> 관심 기본 배치
    ]
    grouped = matching_ui.group_jobs_for_kanban(records)
    assert tuple(grouped.keys()) == ("관심", "지원", "서류", "면접", "최종")
    assert [r.get("회사명") or r.get("company") for r in grouped["관심"]] == ["A사", "로컬캐시사"]
    assert [r["회사명"] for r in grouped["지원"]] == ["B사"]
    assert [r["회사명"] for r in grouped["서류"]] == ["C사", "D사"]
    assert [r["회사명"] for r in grouped["면접"]] == ["E사"]
    assert [r["회사명"] for r in grouped["최종"]] == ["F사", "G사"]
