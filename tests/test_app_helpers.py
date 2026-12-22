"""이력서 매칭 UI 헬퍼(matching_ui.py) 및 오프라인 랭킹 연동 단위 테스트 — 네트워크 無.

실행: pytest tests/test_app_helpers.py -q
"""

from __future__ import annotations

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
