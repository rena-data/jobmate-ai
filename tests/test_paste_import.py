"""붙여넣기 채용 공고 텍스트 파서 및 service 래퍼 단위 테스트 — 네트워크 無.

실행: .venv/bin/pytest tests/test_paste_import.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from parsers.base import DeadlineType, JobPost
from parsers.text_paste import (
    detect_source_platform,
    normalize_source_url,
    parse_pasted_job_text,
)
import service


ROCKETPUNCH_FIXED_JD = """
[주식회사 에이아이랩] 시니어 백엔드 엔지니어 (Python / FastAPI)
업종: AI SaaS
직원수: 50~100명

## 주요업무
- FastAPI 기반 대규모 데이터 수집·매칭 API 설계 및 운영
- PostgreSQL 쿼리 최적화 및 비동기 워커 파이프라인 구축

## 자격요건
- Python 실무 경력 3년 이상
- REST API 설계 및 RDBMS 운영 경험

## 우대사항
- AWS ECS/EKS, Docker 기반 배포 자동화 경험
- LLM/RAG 서비스 프로덕션 운영 경험

## 혜택 및 복지
- 자율 출퇴근 및 주 2회 재택근무

마감일: 2026.06.30(화)
"""

JUMPIT_ROLLING_JD = """
AI 데이터 엔지니어 (신입/경력)
(주)데이터브릿지

[담당업무]
• 사내 데이터 웨어하우스 파이프라인 구축 및 유지보수
• Airflow 기반 배치 ETL 자동화

[지원자격]
• Python, SQL 활용 능력
• 데이터 모델링 및 분석 경험

[우대조건]
• Spark 또는 dbt 실무 경험

채용 시 마감
"""

ENGLISH_JD = """
Acme Labs - Machine Learning Engineer

Responsibilities:
- Build and deploy LLM evaluation pipelines
- Optimize inference latency in production

Requirements:
- 3+ years of Python engineering experience
- Solid understanding of PyTorch and distributed training

Nice to have:
- Experience with Kubernetes and GPU clusters

Benefits:
- Competitive equity and remote stipend

Deadline: 2026-08-15
"""


def test_rocketpunch_korean_jd_full_parsing():
    result = parse_pasted_job_text(
        ROCKETPUNCH_FIXED_JD,
        source_url="https://www.rocketpunch.com/jobs/123456?utm_source=share&ref=copy#top",
    )

    assert result["url"] == "https://www.rocketpunch.com/jobs/123456"
    assert result["source_platform"] == "로켓펀치"
    assert result["company"] == "주식회사 에이아이랩"
    assert result["position"] == "시니어 백엔드 엔지니어 (Python / FastAPI)"
    assert result["company_type"] == "AI SaaS"
    assert result["employee_count"] == "50~100명"
    assert "FastAPI 기반 대규모 데이터 수집" in result["responsibilities"]
    assert "Python 실무 경력 3년 이상" in result["requirements"]
    assert "AWS ECS/EKS" in result["preferred"]
    # 복지 섹션이 우대사항에 섞이지 않아야 한다
    assert "자율 출퇴근" not in result["preferred"]
    assert result["deadline_raw"] == "2026.06.30(화)"
    assert result["deadline_parsed"] == "2026-06-30"
    assert result["deadline_type"] == "fixed"
    assert result["status"] == "interest"


def test_jumpit_two_line_header_and_rolling_deadline():
    result = parse_pasted_job_text(
        JUMPIT_ROLLING_JD,
        source_url="https://www.jumpit.co.kr/position/98765?utm_medium=social",
    )

    assert result["url"] == "https://www.jumpit.co.kr/position/98765"
    assert result["source_platform"] == "점핏"
    assert result["company"] == "(주)데이터브릿지"
    assert result["position"] == "AI 데이터 엔지니어 (신입/경력)"
    assert "Airflow 기반 배치 ETL 자동화" in result["responsibilities"]
    assert "Python, SQL 활용 능력" in result["requirements"]
    assert "Spark 또는 dbt 실무 경험" in result["preferred"]
    assert result["deadline_parsed"] is None
    assert result["deadline_type"] == "rolling"
    assert "채용 시 마감" in result["deadline_raw"]


def test_date_range_deadline_picks_closing_date():
    text = """
    회사명: 클라우드코
    포지션: 백엔드 개발자
    주요업무: 마이크로서비스 개발 및 운영
    채용기간: 2026.05.01 ~ 2026.05.31 (일)
    """
    result = parse_pasted_job_text(text)
    assert result["company"] == "클라우드코"
    assert result["position"] == "백엔드 개발자"
    assert result["deadline_parsed"] == "2026-05-31"
    assert result["deadline_type"] == "fixed"


def test_english_jd_and_stop_section():
    result = parse_pasted_job_text(
        ENGLISH_JD,
        source_url="https://www.linkedin.com/jobs/view/42/",
    )

    assert result["source_platform"] == "링크드인"
    assert result["company"] == "Acme Labs"
    assert result["position"] == "Machine Learning Engineer"
    assert "LLM evaluation pipelines" in result["responsibilities"]
    assert "PyTorch" in result["requirements"]
    assert "Kubernetes" in result["preferred"]
    assert "Competitive equity" not in result["preferred"]
    assert result["deadline_parsed"] == "2026-08-15"
    assert result["deadline_type"] == "fixed"


def test_hints_override_extracted_values_and_unstructured_fallback():
    raw = "Python과 FastAPI로 사내 자동화 플랫폼을 함께 만들 동료를 찾습니다."
    result = parse_pasted_job_text(
        raw,
        company_hint="레나테크",
        position_hint="풀스택 개발자",
    )

    assert result["company"] == "레나테크"
    assert result["position"] == "풀스택 개발자"
    assert "FastAPI" in result["responsibilities"]
    assert result["source_platform"] == "텍스트 붙여넣기"
    assert result["deadline_type"] == "unknown"


def test_safe_url_normalization_and_platform_detection():
    assert normalize_source_url("javascript:alert(1)") == ""
    assert normalize_source_url("file:///etc/passwd") == ""
    assert normalize_source_url("not a url at all") == ""
    assert (
        normalize_source_url("rocketpunch.com/jobs/999?utm_campaign=test&fbclid=123")
        == "https://rocketpunch.com/jobs/999"
    )
    assert detect_source_platform("https://www.rocketpunch.com/jobs/999") == "로켓펀치"
    assert detect_source_platform("https://jumpit.saramin.co.kr/position/1") == "점핏"
    assert detect_source_platform("") == "텍스트 붙여넣기"
    assert detect_source_platform("https://careers.example.io/roles/1") == "기타"


@pytest.mark.parametrize("bad_input", ["", "   \n\t  ", "짧음", "AI 개발자"])
def test_empty_or_minimal_text_raises_value_error(bad_input: str):
    with pytest.raises(ValueError):
        parse_pasted_job_text(bad_input)


def test_service_collect_from_pasted_text_and_build_post_roundtrip():
    parsed = service.collect_from_pasted_text(
        ROCKETPUNCH_FIXED_JD,
        source_url="https://www.rocketpunch.com/jobs/123456?utm_source=app",
        company_hint="에이아이랩",
    )

    assert parsed["company"] == "에이아이랩"
    assert parsed["url"] == "https://www.rocketpunch.com/jobs/123456"
    assert parsed["source_platform"] == "로켓펀치"
    assert service.platform_of(parsed["url"]) == "로켓펀치"
    assert service.platform_of("https://www.jumpit.co.kr/position/12") == "점핏"

    post = service.build_post(parsed)
    assert isinstance(post, JobPost)
    assert post.company == "에이아이랩"
    assert post.position == "시니어 백엔드 엔지니어 (Python / FastAPI)"
    assert post.deadline_parsed == "2026-06-30"
    assert post.deadline_type == DeadlineType.FIXED
    assert len(post.to_sheet_row()) == len(JobPost.sheet_headers())
