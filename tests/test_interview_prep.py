"""면접 준비 생성 및 지원 현황 내보내기(interview_prep.py) 단위 테스트 — 네트워크 無.

실행: pytest tests/test_interview_prep.py -q
"""

from __future__ import annotations

import csv
import io
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import interview_prep
from interview_prep import (
    export_applications_csv,
    export_applications_markdown,
    generate_interview_prep,
)
from matcher import MatchResult, score_job_rule_based
import matching_ui
import service


SAMPLE_RESUME = """
# 김레나 — AI Engineer / Data Analyst
- 핵심 기술: Python, SQL, LLM, RAG, Prompt Engineering, FastAPI, Streamlit, Docker, Git
- 주요 경험: Gemini API 기반 채용 공고 분석 및 업무 자동화(AX) 파이프라인 구축, 데이터 분석 및 대시보드 운영
"""

SAMPLE_JOB_KR = {
    "회사명": "에이아이랩",
    "업종": "AI SaaS",
    "포지션": "AI Engineer (LLM/RAG)",
    "주요업무": "LLM 기반 검색 증강 생성(RAG) 서비스 설계, 프롬프트 엔지니어링 및 FastAPI 백엔드 개발",
    "자격요건": "Python, SQL, LLM, RAG, Prompt Engineering, FastAPI 실무 경험",
    "우대사항": "Kubernetes, AWS 운영 경험",
    "상태": "applied",
    "마감일(파싱)": "2026-12-31",
    "URL": "https://www.wanted.co.kr/wd/12345",
    "비고": "서류 제출 완료",
}

SAMPLE_JOB_EN = {
    "company": "DataBridge",
    "company_type": "데이터 플랫폼",
    "position": "Data Analyst",
    "responsibilities": "SQL 기반 비즈니스 지표 분석 및 대시보드 운영",
    "requirements": "Python, SQL, Pandas, Tableau 경험",
    "preferred": "BigQuery, Airflow 경험",
    "status": "interview",
    "deadline_parsed": "2027-01-15",
    "url": "https://www.wanted.co.kr/wd/67890",
    "memo": "1차 면접 예정",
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


def test_generate_interview_prep_offline_deterministic_structure():
    res1 = generate_interview_prep(SAMPLE_JOB_KR, SAMPLE_RESUME)
    res2 = generate_interview_prep(SAMPLE_JOB_KR, SAMPLE_RESUME)

    # 완전 결정적 결과 보장
    assert res1 == res2
    assert res1["source"] == "rule"
    assert res1["company"] == "에이아이랩"
    assert res1["position"] == "AI Engineer (LLM/RAG)"
    assert 0 <= res1["score"] <= 100

    # 질문 5~8개 및 필수 필드 검증
    questions = res1["questions"]
    assert 5 <= len(questions) <= 8
    categories = {q["category"] for q in questions}
    assert "기술 심층" in categories
    assert "역량 보완" in categories
    assert "직무·기업 적합도" in categories
    for q in questions:
        assert set(q.keys()) == {"category", "question", "tip"}
        assert q["category"].strip()
        assert q["question"].strip()
        assert q["tip"].strip()

    # 어필 포인트 3~5개 검증
    appeals = res1["appeal_points"]
    assert 3 <= len(appeals) <= 5
    assert all(isinstance(p, str) and p.strip() for p in appeals)
    assert any("Kubernetes" in p or "AWS" in p for p in appeals)

    # Markdown 체크리스트 검증
    md = res1["markdown_checklist"]
    assert "# 🎤 면접 준비 체크리스트 — 에이아이랩 · AI Engineer (LLM/RAG)" in md
    assert "## 핵심 어필 포인트" in md
    assert "## 예상 면접 질문 & 답변 포인트" in md
    assert "- [ ] **Q1." in md
    assert "💡 답변 팁:" in md


def test_generate_interview_prep_accepts_precomputed_match_result_and_en_keys():
    match_obj = score_job_rule_based(SAMPLE_RESUME, SAMPLE_JOB_EN)
    assert isinstance(match_obj, MatchResult)

    from_obj = generate_interview_prep(SAMPLE_JOB_EN, SAMPLE_RESUME, match_result=match_obj)
    from_dict = generate_interview_prep(
        SAMPLE_JOB_EN,
        SAMPLE_RESUME,
        match_result={
            "score": 82,
            "matched_skills": ["Python", "SQL"],
            "missing_skills": ["Tableau", "BigQuery"],
            "fit_reason": "핵심 데이터 분석 역량 보유",
        },
    )

    assert from_obj["company"] == "DataBridge"
    assert from_obj["score"] == match_obj.score
    assert from_dict["score"] == 82
    assert from_dict["matched_skills"] == ["Python", "SQL"]
    assert from_dict["missing_skills"] == ["Tableau", "BigQuery"]
    assert any("Tableau" in q["question"] for q in from_dict["questions"])


def test_generate_interview_prep_edge_and_non_tech_inputs():
    # 비기술 공고(추출 스킬 0개)에서도 5~8개 질문과 3~5개 어필 포인트 보장
    non_tech_job = {
        "company": "브랜드랩",
        "position": "브랜드 전략 매니저",
        "responsibilities": "글로벌 파트너십 제휴 및 브랜드 캠페인 기획",
        "requirements": "브랜드 전략 수립 경력 3년 이상",
    }
    res_nontech = generate_interview_prep(non_tech_job, "글로벌 마케팅 및 파트너십 제휴 4년")
    assert 5 <= len(res_nontech["questions"]) <= 8
    assert 3 <= len(res_nontech["appeal_points"]) <= 5
    assert res_nontech["markdown_checklist"]

    # 빈 입력 / None 공고에서도 크래시 없이 안전한 구조 반환
    res_empty = generate_interview_prep(None, "")
    assert res_empty["source"] == "rule"
    assert res_empty["score"] == 0
    assert 5 <= len(res_empty["questions"]) <= 8
    assert 3 <= len(res_empty["appeal_points"]) <= 5


def test_generate_interview_prep_gemini_enhancement_and_padding():
    fenced_json = """```json
    {
      "questions": [
        {
          "category": "기술 심층",
          "question": "RAG 파이프라인의 검색 정확도를 어떻게 정량 평가했나요?",
          "tip": "Precision@K와 실제 오답 분석 사례를 수치로 설명하세요."
        },
        {
          "category": "역량 보완",
          "question": "Kubernetes 운영 경험 부족을 어떻게 보완할 계획인가요?",
          "tip": "Docker 컨테이너 운영 경험과 로컬 클러스터 실습 계획을 연결하세요."
        }
      ],
      "appeal_points": [
        "Gemini API와 RAG 실무 경험을 에이아이랩 제품에 즉시 적용할 수 있음을 강조하세요."
      ]
    }
    ```"""
    fake_client = _FakeGeminiClient(response_text=fenced_json)

    res = generate_interview_prep(
        SAMPLE_JOB_KR,
        SAMPLE_RESUME,
        use_ai=True,
        client=fake_client,
    )
    assert res["source"] == "gemini"
    assert len(fake_client.calls) == 1
    # 짧은 AI 응답도 오프라인 항목으로 보충해 5~8 / 3~5 범위 보장
    assert 5 <= len(res["questions"]) <= 8
    assert 3 <= len(res["appeal_points"]) <= 5
    assert res["questions"][0]["question"].startswith("RAG 파이프라인")
    assert "Gemini AI" in res["markdown_checklist"]


def test_generate_interview_prep_gemini_fallbacks(monkeypatch):
    expected_offline = generate_interview_prep(SAMPLE_JOB_KR, SAMPLE_RESUME, use_ai=False)

    # 1) API 키 누락 시 오프라인 폴백
    monkeypatch.setattr(interview_prep.config, "GEMINI_API_KEY", "")
    res_no_key = generate_interview_prep(SAMPLE_JOB_KR, SAMPLE_RESUME, use_ai=True)
    assert res_no_key == expected_offline

    # 2) 잘못된 JSON 응답 시 오프라인 폴백
    bad_client = _FakeGeminiClient(response_text="JSON 생성 실패")
    res_bad_json = generate_interview_prep(
        SAMPLE_JOB_KR, SAMPLE_RESUME, use_ai=True, client=bad_client
    )
    assert res_bad_json == expected_offline

    # 3) API 예외 발생 시 오프라인 폴백
    err_client = _FakeGeminiClient(error=RuntimeError("429 RESOURCE_EXHAUSTED"))
    res_err = generate_interview_prep(
        SAMPLE_JOB_KR, SAMPLE_RESUME, use_ai=True, client=err_client
    )
    assert res_err == expected_offline


def test_export_applications_csv_and_formula_injection_protection():
    malicious_jobs = [
        SAMPLE_JOB_KR,
        {
            "회사명": "=HYPERLINK(\"http://evil.example\",\"Click\")",
            "포지션": "+SUM(A1:A2)",
            "업종": "-1+1",
            "상태": "applied",
            "마감일(파싱)": "2026-12-30",
            "URL": "https://example.com/job/1",
            "비고": "@IMPORTXML('http://evil.example')",
        },
        {
            "company": " =CMD|' /C calc'!A0",
            "position": "\t+2+3",
            "status": "final_pass",
            "memo": "정상 메모",
        },
    ]

    csv_text = export_applications_csv(malicious_jobs)
    rows = list(csv.DictReader(io.StringIO(csv_text)))
    assert len(rows) == 3

    # 정상 행 검증
    assert rows[0]["회사명"] == "에이아이랩"
    assert rows[0]["상태"] == "지원완료"
    assert rows[0]["마감일"] == "2026-12-31"

    # 수식 인젝션 방어 검증 (=, +, -, @, 공백/탭 뒤 수식 모두 작은따옴표 접두)
    assert rows[1]["회사명"].startswith("'=")
    assert rows[1]["포지션"].startswith("'+")
    assert rows[1]["업종"].startswith("'-")
    assert rows[1]["비고"].startswith("'@")
    assert rows[2]["회사명"].startswith("'=")
    assert rows[2]["포지션"].startswith("'+")
    assert rows[2]["상태"] == "최종합격"
    assert rows[2]["비고"] == "정상 메모"

    # _sanitize_csv_cell 직접 검증 (strip 전 선행 공백/탭/CR 포함)
    assert interview_prep._sanitize_csv_cell(" =CMD|'/C calc'!A0") == "' =CMD|'/C calc'!A0"
    assert interview_prep._sanitize_csv_cell("\t+2+3") == "'\t+2+3"
    assert interview_prep._sanitize_csv_cell("안전한 텍스트") == "안전한 텍스트"

    # 빈 목록: 헤더만 존재
    empty_csv = export_applications_csv([])
    assert list(csv.DictReader(io.StringIO(empty_csv))) == []
    assert "회사명,포지션" in empty_csv


def test_export_applications_markdown_formatting_and_escaping():
    jobs = [
        SAMPLE_JOB_KR,
        {
            "company": "파이프|테스트사",
            "position": "백엔드\n엔지니어",
            "status": "interview",
            "deadline_parsed": "2027-01-05",
            "url": "https://example.com/be",
            "memo": "1차|면접\n준비",
        },
    ]
    md = export_applications_markdown(jobs)
    assert "# 📋 지원 현황 리포트" in md
    assert "**총 공고 수:** 2건" in md
    assert "지원완료 1건" in md
    assert "면접예정 1건" in md
    assert "[AI Engineer (LLM/RAG)](https://www.wanted.co.kr/wd/12345)" in md
    assert "파이프\\|테스트사" in md
    assert "백엔드 엔지니어" in md
    assert "1차\\|면접 준비" in md

    empty_md = export_applications_markdown([])
    assert "# 📋 지원 현황 리포트" in empty_md
    assert "등록된 채용 공고가 없습니다." in empty_md


def test_service_wrappers_wire_interview_prep_and_exports():
    prep = service.build_interview_prep(SAMPLE_JOB_KR, SAMPLE_RESUME, use_ai=False)
    assert prep["source"] == "rule"
    assert 5 <= len(prep["questions"]) <= 8
    assert 3 <= len(prep["appeal_points"]) <= 5

    md = service.export_applications_markdown([SAMPLE_JOB_KR, SAMPLE_JOB_EN])
    assert "에이아이랩" in md and "DataBridge" in md

    csv_text = service.export_applications_csv([SAMPLE_JOB_KR, SAMPLE_JOB_EN])
    rows = list(csv.DictReader(io.StringIO(csv_text)))
    assert len(rows) == 2


def test_resolve_cached_match_result_recomputes_when_resume_changes():
    initial_match = score_job_rule_based(SAMPLE_RESUME, SAMPLE_JOB_KR).to_dict()

    # 동일 이력서(앞뒤 공백 차이만 존재) → 캐시 재사용
    reused = matching_ui.resolve_cached_match_result(
        initial_match,
        cached_resume_text=SAMPLE_RESUME.strip(),
        current_resume_text=f"\n  {SAMPLE_RESUME}  \n",
    )
    assert reused == initial_match

    # 이력서에 Kubernetes, AWS를 추가 편집 → 캐시 무효화(None) 후 재계산
    edited_resume = SAMPLE_RESUME + "\n- 추가 인프라 경험: Kubernetes, AWS EKS 프로덕션 운영"
    stale = matching_ui.resolve_cached_match_result(
        initial_match,
        cached_resume_text=SAMPLE_RESUME.strip(),
        current_resume_text=edited_resume,
    )
    assert stale is None

    recomputed = generate_interview_prep(SAMPLE_JOB_KR, edited_resume, match_result=stale)
    assert "Kubernetes" in recomputed["matched_skills"]
    assert "AWS" in recomputed["matched_skills"]
    assert "Kubernetes" not in recomputed["missing_skills"]
    assert recomputed["score"] > initial_match["score"]


def test_apply_status_overrides_refreshes_exported_md_and_csv():
    job_with_url = {
        "회사명": "에이아이랩",
        "포지션": "AI Engineer",
        "상태": "interest",
        "URL": "https://www.wanted.co.kr/wd/12345",
    }
    job_without_url = {
        "company": "수동입력사",
        "position": "Data Analyst",
        "status": "interest",
        "url": "",
    }
    overrides = {
        matching_ui.match_card_key(job_with_url, 1): "applied",
        matching_ui.match_card_key(job_without_url, 2): "interview",
    }

    refreshed = matching_ui.apply_status_overrides_to_jobs(
        [job_with_url, job_without_url], overrides
    )
    # 원본 dict는 변경되지 않아야 함
    assert job_with_url["상태"] == "interest"
    assert job_without_url["status"] == "interest"

    # 내보내기 MD / CSV 모두 최신 상태 반영
    md = export_applications_markdown(refreshed)
    assert "지원완료 1건" in md
    assert "면접예정 1건" in md

    csv_rows = list(csv.DictReader(io.StringIO(export_applications_csv(refreshed))))
    assert csv_rows[0]["상태"] == "지원완료"
    assert csv_rows[1]["상태"] == "면접예정"


def test_shared_resume_text_survives_page_widget_cleanup():
    state: dict[str, object] = {"shared_resume_text": ""}

    # 1) 이력서 매칭 페이지 진입 및 입력
    matching_ui.init_widget_from_shared_text(
        state, shared_key="shared_resume_text", widget_key="match_resume_input"
    )
    state["match_resume_input"] = "Python, SQL, LLM 실무 3년"
    matching_ui.sync_shared_text_from_widget(
        state, shared_key="shared_resume_text", widget_key="match_resume_input"
    )
    assert state["shared_resume_text"] == "Python, SQL, LLM 실무 3년"

    # 2) 면접 준비 페이지로 이동 (Streamlit이 이전 페이지 위젯 키를 정리하는 동작 모사)
    state.pop("match_resume_input")
    restored = matching_ui.init_widget_from_shared_text(
        state, shared_key="shared_resume_text", widget_key="prep_resume_input"
    )
    assert restored == "Python, SQL, LLM 실무 3년"

    # 3) 면접 준비 페이지에서 수정 후 다시 이력서 매칭 페이지로 복귀
    state["prep_resume_input"] = "Python, SQL, LLM, Kubernetes 실무 4년"
    matching_ui.sync_shared_text_from_widget(
        state, shared_key="shared_resume_text", widget_key="prep_resume_input"
    )
    state.pop("prep_resume_input")
    restored_back = matching_ui.init_widget_from_shared_text(
        state, shared_key="shared_resume_text", widget_key="match_resume_input"
    )
    assert restored_back == "Python, SQL, LLM, Kubernetes 실무 4년"
