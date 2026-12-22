"""이력서 매칭 모듈(matcher.py) 및 service 래퍼 단위 테스트 — 네트워크 無.

실행: pytest tests/test_matcher.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import matcher
from matcher import (
    MatchResult,
    extract_skills,
    match_job,
    parse_match_json,
    rank_jobs,
    score_job_rule_based,
)
from parsers.base import JobPost
import service


SAMPLE_RESUME = """
# 김레나 — AI Engineer / Data Analyst
- 핵심 기술: Python, SQL, LLM, RAG, Prompt Engineering, FastAPI, Streamlit, Docker, Git
- 주요 경험: Gemini API 기반 채용 공고 분석 및 업무 자동화(AX) 파이프라인 구축, 데이터 분석 및 대시보드 운영
"""

HIGH_FIT_JOB = {
    "company": "에이아이랩",
    "company_type": "AI SaaS",
    "position": "AI Engineer (LLM/RAG)",
    "responsibilities": "LLM 기반 검색 증강 생성(RAG) 서비스 설계 및 FastAPI 백엔드 개발",
    "requirements": "Python, SQL, LLM, RAG, Prompt Engineering 활용 경험",
    "preferred": "Docker, Kubernetes, AWS 운영 경험",
}

LOW_FIT_JOB = {
    "company": "모바일스튜디오",
    "company_type": "모바일 앱",
    "position": "iOS 개발자",
    "responsibilities": "Swift 기반 네이티브 iOS 앱 아키텍처 설계 및 운영",
    "requirements": "Swift, GraphQL, Kubernetes 실무 3년 이상",
    "preferred": "React, TypeScript 경험",
}


class _FakeGeminiClient:
    """google.genai.Client 인터페이스를 흉내내는 경량 테스트 더블."""

    def __init__(self, response_text: str | None = None, error: Exception | None = None):
        self._response_text = response_text
        self._error = error
        self.calls: list[dict] = []
        self.models = SimpleNamespace(generate_content=self._generate_content)

    def _generate_content(self, *, model: str, contents: str):
        self.calls.append({"model": model, "contents": contents})
        if self._error is not None:
            raise self._error
        return SimpleNamespace(text=self._response_text)


def test_extract_skills_korean_and_english():
    skills = extract_skills("파이썬과 SQL, 검색 증강 생성(RAG), 도커 및 쿠버네티스 경험")
    assert "Python" in skills
    assert "SQL" in skills
    assert "RAG" in skills
    assert "Docker" in skills
    assert "Kubernetes" in skills
    assert extract_skills("") == []
    assert extract_skills("   ") == []


def test_rule_based_scoring_high_vs_low_fit():
    high = score_job_rule_based(SAMPLE_RESUME, HIGH_FIT_JOB)
    low = score_job_rule_based(SAMPLE_RESUME, LOW_FIT_JOB)

    assert isinstance(high, MatchResult)
    assert high.source == "rule"
    assert 0 <= low.score < high.score <= 100
    assert high.score >= 70
    assert {"Python", "SQL", "LLM", "RAG", "Prompt Engineering", "FastAPI", "Docker"}.issubset(
        set(high.matched_skills)
    )
    assert "Kubernetes" in high.missing_skills
    assert "AWS" in high.missing_skills
    assert len(high.summary_3lines) == 3
    assert high.fit_reason


def test_rule_based_supports_korean_sheet_keys_and_jobpost():
    sheet_row = {
        "회사명": "데이터코",
        "포지션": "데이터 분석가",
        "주요업무": "SQL 기반 지표 분석 및 Streamlit 대시보드 운영",
        "자격요건": "Python, SQL, 데이터 분석 경험",
        "우대사항": "BigQuery 경험",
    }
    res_dict = score_job_rule_based(SAMPLE_RESUME, sheet_row)
    assert res_dict.score >= 60
    assert "Python" in res_dict.matched_skills
    assert "SQL" in res_dict.matched_skills
    assert "BigQuery" in res_dict.missing_skills

    post = JobPost(
        url="https://www.wanted.co.kr/wd/999999",
        company="데이터코",
        position="데이터 분석가",
        responsibilities="SQL 기반 지표 분석 및 Streamlit 대시보드 운영",
        requirements="Python, SQL, 데이터 분석 경험",
        preferred="BigQuery 경험",
    )
    res_post = score_job_rule_based(SAMPLE_RESUME, post)
    assert res_post.score == res_dict.score
    assert res_post.matched_skills == res_dict.matched_skills


def test_rule_based_non_tech_token_fallback():
    resume = "브랜드 전략 수립, 글로벌 파트너십 제휴 및 캠페인 기획 5년 경력"
    job = {
        "company": "브랜드랩",
        "position": "브랜드 전략 매니저",
        "responsibilities": "글로벌 파트너십 제휴 및 브랜드 캠페인 기획",
        "requirements": "브랜드 전략 수립 경력",
    }
    res = score_job_rule_based(resume, job)
    assert res.source == "rule"
    assert res.score > 0
    assert len(res.summary_3lines) == 3


def test_empty_and_edge_inputs():
    empty_resume = score_job_rule_based("", HIGH_FIT_JOB)
    assert empty_resume.score == 0
    assert empty_resume.matched_skills == []
    assert len(empty_resume.missing_skills) > 0
    assert empty_resume.source == "rule"

    empty_job = score_job_rule_based(SAMPLE_RESUME, {})
    assert empty_job.score == 0
    assert empty_job.matched_skills == []
    assert empty_job.missing_skills == []

    none_job = score_job_rule_based(SAMPLE_RESUME, None)
    assert none_job.score == 0
    assert len(none_job.summary_3lines) == 3


def test_gemini_mocked_json_parsing_and_clamping():
    fenced_json = """```json
    {
      "score": 115,
      "summary_3lines": [
        "AI/LLM 실무 역량이 공고 핵심 요건과 높게 일치합니다.",
        "Python, RAG, FastAPI 경험을 바로 투입할 수 있습니다.",
        "Kubernetes와 AWS 운영 경험은 보완 포인트입니다."
      ],
      "matched_skills": ["Python", "LLM", "RAG", "FastAPI"],
      "missing_skills": ["Kubernetes", "AWS"],
      "fit_reason": "핵심 LLM/RAG 및 백엔드 요구 역량을 대부분 충족합니다."
    }
    ```"""
    fake_client = _FakeGeminiClient(response_text=fenced_json)

    res = match_job(SAMPLE_RESUME, HIGH_FIT_JOB, use_gemini=True, client=fake_client)
    assert res.source == "gemini"
    assert res.score == 100  # 115 → 100으로 클램프
    assert len(res.summary_3lines) == 3
    assert res.matched_skills == ["Python", "LLM", "RAG", "FastAPI"]
    assert res.missing_skills == ["Kubernetes", "AWS"]
    assert "충족" in res.fit_reason
    assert len(fake_client.calls) == 1


def test_gemini_invalid_json_falls_back_to_rule_based():
    expected_rule = score_job_rule_based(SAMPLE_RESUME, HIGH_FIT_JOB)

    # 1) 완전히 깨진 텍스트
    bad_client = _FakeGeminiClient(response_text="죄송하지만 JSON을 생성하지 못했습니다.")
    res_bad = match_job(SAMPLE_RESUME, HIGH_FIT_JOB, use_gemini=True, client=bad_client)
    assert res_bad.source == "rule"
    assert res_bad.score == expected_rule.score
    assert res_bad.matched_skills == expected_rule.matched_skills

    # 2) score가 없거나 타입이 잘못된 JSON
    missing_score_client = _FakeGeminiClient(response_text='{"score": true, "fit_reason": "invalid"}')
    res_missing = match_job(SAMPLE_RESUME, HIGH_FIT_JOB, use_gemini=True, client=missing_score_client)
    assert res_missing.source == "rule"
    assert res_missing.score == expected_rule.score

    # 3) API 예외 발생
    err_client = _FakeGeminiClient(error=RuntimeError("429 RESOURCE_EXHAUSTED"))
    res_err = match_job(SAMPLE_RESUME, HIGH_FIT_JOB, use_gemini=True, client=err_client)
    assert res_err.source == "rule"
    assert res_err.score == expected_rule.score


def test_gemini_without_api_key_falls_back_cleanly(monkeypatch):
    monkeypatch.setattr(matcher.config, "GEMINI_API_KEY", "")
    res = match_job(SAMPLE_RESUME, HIGH_FIT_JOB, use_gemini=True)
    assert res.source == "rule"
    assert res.score >= 70


def test_parse_match_json_edge_cases():
    assert parse_match_json("") is None
    assert parse_match_json("[1, 2, 3]") is None
    assert parse_match_json('{"score": -10, "summary_3lines": ["a"], "fit_reason": "low"}')["score"] == 0


def test_rank_jobs_and_service_wiring():
    ranked = rank_jobs(SAMPLE_RESUME, [LOW_FIT_JOB, HIGH_FIT_JOB], top_k=2)
    assert len(ranked) == 2
    assert ranked[0][0]["company"] == "에이아이랩"
    assert ranked[0][1].score > ranked[1][1].score

    # service.py 래퍼 검증
    single = service.match_job_post(SAMPLE_RESUME, HIGH_FIT_JOB)
    assert single.source == "rule"
    assert single.score == ranked[0][1].score

    service_ranked = service.rank_jobs_for_resume(
        SAMPLE_RESUME,
        rows=[LOW_FIT_JOB, HIGH_FIT_JOB],
        top_k=1,
    )
    assert len(service_ranked) == 1
    assert service_ranked[0]["job"]["company"] == "에이아이랩"
    assert service_ranked[0]["match"]["score"] == single.score
