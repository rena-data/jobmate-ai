"""맞춤 이력서 리라이터, 이력서 A/B 합격률 트래커, STAR 모의면접 코치 단위 테스트 — 네트워크 無.

실행: .venv/bin/pytest tests/test_strategic_career_coach.py -q
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import mock_interview
import resume_coach
import service


SAMPLE_JD = {
    "회사명": "에이아이랩",
    "업종": "AI SaaS",
    "포지션": "AI Engineer (LLM/RAG)",
    "주요업무": "LLM 기반 검색 증강 생성(RAG) 파이프라인 설계 및 FastAPI 백엔드 구축",
    "자격요건": "Python, SQL, LLM, RAG, FastAPI, Docker 실무 경험",
    "우대사항": "Kubernetes, AWS, Gemini API, Airflow 활용 경험",
    "URL": "https://www.wanted.co.kr/wd/strategic-coach-test",
}

SAMPLE_RESUME = """# 지원자 이력서
- 희망 직무: AI Engineer / AX 자동화
- 핵심 기술: Python, SQL, LLM, RAG, FastAPI, Streamlit
- 주요 경험:
  - Python과 FastAPI 기반으로 사내 문서 검색 RAG 파이프라인을 설계하고 운영함
  - SQL과 Pandas로 주간 운영 리포팅 업무를 자동화하여 수작업 시간을 단축함
  - Gemini API 프롬프트 검증 및 규칙 기반 폴백 아키텍처를 구축함
"""


class _FakeGeminiModels:
    def __init__(self, payload: str | Exception):
        self._payload = payload

    def generate_content(self, *, model: str, contents: str):
        if isinstance(self._payload, Exception):
            raise self._payload
        return SimpleNamespace(text=self._payload)


class _FakeGeminiClient:
    def __init__(self, payload: str | Exception):
        self.models = _FakeGeminiModels(payload)


# ---------------------------------------------------------------------------
# 1. Tailored Resume Rewriter
# ---------------------------------------------------------------------------
def test_tailor_resume_extracts_matched_and_missing_priority_keywords():
    res = resume_coach.tailor_resume_for_job(SAMPLE_RESUME, SAMPLE_JD, use_gemini=False)

    assert res["company"] == "에이아이랩"
    assert res["position"] == "AI Engineer (LLM/RAG)"
    assert res["source"] == "rule"
    assert 0 <= res["match_score"] <= 100

    assert "Python" in res["matched_skills"]
    assert "RAG" in res["matched_skills"]
    assert "FastAPI" in res["matched_skills"]

    # Docker는 자격요건 누락, Kubernetes/AWS/Airflow는 우대사항 누락
    assert "Docker" in res["missing_required_keywords"]
    assert "Kubernetes" in res["missing_preferred_keywords"]
    assert "Docker" in res["missing_high_priority_keywords"]
    assert res["missing_high_priority_keywords"].index("Docker") < res[
        "missing_high_priority_keywords"
    ].index("Kubernetes")

    assert len(res["rewritten_bullets"]) >= 3
    assert len(res["tailored_bullets"]) == len(res["rewritten_bullets"])
    assert "에이아이랩" in res["cover_letter_draft"]
    assert len(res["keyword_integration_tips"]) >= 1
    assert "# 맞춤 이력서 코칭 리포트" in res["markdown_output"]


def test_tailor_resume_optional_gemini_and_safe_fallback():
    valid_json = json.dumps(
        {
            "rewritten_bullets": [
                {
                    "focus": "RAG 최적화",
                    "original_hint": "사내 문서 검색 RAG",
                    "rewritten": "Python/FastAPI 기반 RAG 검색 파이프라인 구축으로 응답 정확도 92% 달성",
                }
            ],
            "cover_letter_draft": "에이아이랩 AI Engineer 포지션에 지원하는 맞춤형 커버레터입니다.",
            "keyword_integration_tips": ["Docker 컨테이너 배포 경험을 상단에 보강하세요."],
        },
        ensure_ascii=False,
    )
    ok_res = resume_coach.tailor_resume_for_job(
        SAMPLE_RESUME,
        SAMPLE_JD,
        use_gemini=True,
        client=_FakeGeminiClient(valid_json),
    )
    assert ok_res["source"] == "gemini"
    assert ok_res["rewritten_bullets"][0]["focus"] == "RAG 최적화"
    assert "맞춤형 커버레터" in ok_res["cover_letter_draft"]

    # API 오류 시 오프라인 규칙 기반 결과로 안전하게 폴백
    fb_res = resume_coach.tailor_resume_for_job(
        SAMPLE_RESUME,
        SAMPLE_JD,
        use_gemini=True,
        client=_FakeGeminiClient(RuntimeError("network down")),
    )
    assert fb_res["source"] == "rule"
    assert len(fb_res["rewritten_bullets"]) >= 3


# ---------------------------------------------------------------------------
# 2. Application Pass-Rate A/B Tracker
# ---------------------------------------------------------------------------
def test_compute_resume_ab_pass_rates_cumulative_funnel_and_ranking():
    apps = [
        {"company": "A사", "resume_version": "v1", "status": "불합격"},
        {"company": "B사", "resume_version": "v1", "status": "불합격"},
        {"company": "C사", "resume_version": "v1", "status": "서류합격"},
        {"company": "D사", "resume_version": "v1", "status": "관심"},  # 미지원 -> 제외
        {"company": "E사", "resume_version": "v2", "status": "최종합격"},
        {"company": "F사", "resume_version": "v2", "status": "면접"},
        {"company": "G사", "resume_version": "v2", "status": "서류합격"},
        {"company": "H사", "resume_version": "v2", "status": "불합격"},
    ]

    report = resume_coach.compute_resume_ab_pass_rates(apps)

    assert report["total_applications"] == 7
    assert report["best_version"] == "v2"

    by_ver = {v["version"]: v for v in report["versions"]}
    assert by_ver["v2"]["total_applied"] == 4
    assert by_ver["v2"]["document_pass_count"] == 3  # 최종합격 + 면접 + 서류합격
    assert by_ver["v2"]["interview_count"] == 2      # 최종합격 + 면접
    assert by_ver["v2"]["final_pass_count"] == 1
    assert by_ver["v2"]["document_pass_rate"] == 75.0
    assert by_ver["v2"]["interview_rate"] == 50.0
    assert by_ver["v2"]["final_pass_rate"] == 25.0

    assert by_ver["v1"]["total_applied"] == 3
    assert by_ver["v1"]["document_pass_count"] == 1
    assert by_ver["v1"]["document_pass_rate"] == 33.3
    assert by_ver["v1"]["rejection_rate"] == 66.7
    assert "v2" in report["insight"]


def test_compute_resume_ab_pass_rates_supports_english_codes_and_empty():
    empty = resume_coach.compute_resume_ab_pass_rates([])
    assert empty["total_applications"] == 0
    assert empty["best_version"] is None
    assert empty["versions"] == []

    eng_apps = [
        {"이력서버전": "v1", "상태": "document_pass"},
        {"이력서버전": "v1", "상태": "rejected"},
        {"이력서버전": "v2", "상태": "final_pass"},
        {"이력서버전": "v2", "상태": "interview"},
    ]
    res = resume_coach.compute_resume_ab_pass_rates(eng_apps)
    assert res["best_version"] == "v2"
    assert res["versions"][0]["document_pass_rate"] == 100.0
    assert res["versions"][0]["interview_rate"] == 100.0
    assert res["versions"][0]["final_pass_rate"] == 50.0


# ---------------------------------------------------------------------------
# 3. Interactive Follow-Up Mock Interview & STAR Evaluator
# ---------------------------------------------------------------------------
def test_star_evaluator_strong_vs_weak_answers():
    question = mock_interview.SAMPLE_MOCK_QUESTIONS[0]

    strong = mock_interview.evaluate_star_answer(
        SAMPLE_JD,
        question,
        mock_interview.SAMPLE_STRONG_STAR_ANSWER,
        use_gemini=False,
    )
    weak = mock_interview.evaluate_star_answer(
        SAMPLE_JD,
        question,
        mock_interview.SAMPLE_WEAK_STAR_ANSWER,
        use_gemini=False,
    )

    assert strong["source"] == "rule"
    assert strong["total_score"] >= 75
    assert strong["grade"] in ("S", "A")
    assert strong["missing_components"] == []
    assert all(0 <= strong["scores"][k] <= 25 for k in mock_interview.STAR_ORDER)
    assert strong["total_score"] == sum(strong["scores"].values())

    assert weak["total_score"] < 45
    assert weak["total_score"] < strong["total_score"]
    assert len(weak["missing_components"]) >= 2
    assert len(weak["follow_up_questions"]) >= 3
    assert len(weak["improvement_tips"]) >= 2


def test_star_evaluator_detects_missing_result_and_generates_targeted_followup():
    no_result_answer = (
        "당시 사내 고객 문의가 급증하는 상황에서 운영팀 검색 병목 문제가 발생했습니다. "
        "저는 담당 엔지니어로서 2주 기한 내에 RAG 검색 시스템을 구축하는 과제를 맡았습니다. "
        "이를 위해 Python과 FastAPI로 파이프라인을 직접 설계하고 청킹과 프롬프트 검증 로직을 구현해 배포했습니다."
    )
    ev = mock_interview.evaluate_star_answer(
        SAMPLE_JD,
        mock_interview.SAMPLE_MOCK_QUESTIONS[0],
        no_result_answer,
        use_gemini=False,
    )

    assert "Result" in ev["missing_components"]
    assert ev["scores"]["Result"] < 12
    assert ev["scores"]["Action"] >= 15

    target_areas = [f["target_area"] for f in ev["follow_up_questions"]]
    assert "Result" in target_areas
    assert "직무 심화" in target_areas
    assert any("수치" in tip or "정량" in tip for tip in ev["improvement_tips"])


def test_star_evaluator_optional_gemini_and_fallback():
    mock_payload = json.dumps(
        {
            "scores": {"Situation": 22, "Task": 20, "Action": 24, "Result": 23},
            "follow_up_questions": [
                {
                    "target_area": "Action",
                    "question": "하이브리드 검색 가중치는 어떤 실험 기준으로 튜닝하셨나요?",
                    "intent": "검색 품질 튜닝 정교함 검증",
                }
            ],
            "improvement_tips": ["실험 A/B 비교 수치를 한 줄 덧붙이세요."],
        },
        ensure_ascii=False,
    )
    ok = mock_interview.evaluate_star_answer(
        SAMPLE_JD,
        mock_interview.SAMPLE_MOCK_QUESTIONS[0],
        mock_interview.SAMPLE_STRONG_STAR_ANSWER,
        use_gemini=True,
        client=_FakeGeminiClient(mock_payload),
    )
    assert ok["source"] == "gemini"
    assert ok["total_score"] == 89
    assert ok["follow_up_questions"][0]["target_area"] == "Action"

    fb = mock_interview.evaluate_star_answer(
        SAMPLE_JD,
        mock_interview.SAMPLE_MOCK_QUESTIONS[0],
        mock_interview.SAMPLE_STRONG_STAR_ANSWER,
        use_gemini=True,
        client=_FakeGeminiClient("not-json"),
    )
    assert fb["source"] == "rule"
    assert fb["total_score"] >= 75


# ---------------------------------------------------------------------------
# 4. Service Wrapper Integration
# ---------------------------------------------------------------------------
def test_service_wrappers_work_offline():
    tailored = service.tailor_resume_for_job(SAMPLE_RESUME, SAMPLE_JD)
    assert tailored["company"] == "에이아이랩"
    assert len(tailored["rewritten_bullets"]) >= 3

    ab = service.compute_resume_ab_pass_rates(service.SAMPLE_AB_APPLICATIONS)
    assert ab["total_applications"] == len(service.SAMPLE_AB_APPLICATIONS)
    assert ab["best_version"] == "v2"

    star = service.evaluate_star_answer(
        SAMPLE_JD,
        service.SAMPLE_MOCK_QUESTIONS[0],
        service.SAMPLE_STRONG_STAR_ANSWER,
    )
    assert star["total_score"] >= 75
    assert len(star["follow_up_questions"]) >= 3


# ---------------------------------------------------------------------------
# 5. Regression Tests for P2 Review Fixes
# ---------------------------------------------------------------------------
def test_tailor_resume_does_not_invent_experience_for_short_or_empty_resume():
    # 하이라이트가 1개뿐인 이력서: 없는 2/3번 경험을 지어내지 않아야 함
    short_resume = (
        "핵심 기술: Python, FastAPI, RAG\n"
        "- Python과 FastAPI로 내부 검색 API를 개발함"
    )
    res_short = resume_coach.tailor_resume_for_job(short_resume, SAMPLE_JD, use_gemini=False)
    experience_bullets = [
        b for b in res_short["rewritten_bullets"] if "작성 가이드" not in b["focus"]
    ]
    assert len(experience_bullets) == 1
    assert "내부 검색 API" in experience_bullets[0]["rewritten"]
    assert all("이해관계자 리포팅" not in b["rewritten"] for b in res_short["rewritten_bullets"])

    # 하이라이트가 전혀 없는 이력서: 플레이스홀더 가이드로만 표시
    skills_only_resume = "보유 기술: Python, SQL"
    res_empty = resume_coach.tailor_resume_for_job(skills_only_resume, SAMPLE_JD, use_gemini=False)
    assert all("작성 가이드" in b["focus"] for b in res_empty["rewritten_bullets"])
    assert "[작성 가이드 / 플레이스홀더]" in res_empty["cover_letter_draft"]


def test_ab_pass_rates_classifies_negative_outcomes_before_positive_stages():
    apps = [
        # 최종불합격: 서류 통과 O, 면접 진입 O, 최종합격 X, 불합격 O
        {"resume_version": "v1", "status": "최종불합격"},
        # 최종탈락: 서류 통과 O, 면접 진입 O, 최종합격 X, 불합격 O
        {"resume_version": "v1", "status": "최종탈락"},
        # 면접불합격: 서류 통과 O, 면접 진입 O, 최종합격 X, 불합격 O
        {"resume_version": "v1", "status": "면접불합격"},
        # 서류불합격: 서류 통과 X, 면접 진입 X, 최종합격 X, 불합격 O
        {"resume_version": "v1", "status": "서류불합격"},
        # 최종합격: 서류 통과 O, 면접 진입 O, 최종합격 O, 불합격 X
        {"resume_version": "v2", "status": "최종합격"},
    ]

    report = resume_coach.compute_resume_ab_pass_rates(apps)
    by_ver = {v["version"]: v for v in report["versions"]}

    v1 = by_ver["v1"]
    assert v1["total_applied"] == 4
    assert v1["document_pass_count"] == 3  # 최종불합격, 최종탈락, 면접불합격
    assert v1["interview_count"] == 3      # 최종불합격, 최종탈락, 면접불합격
    assert v1["final_pass_count"] == 0     # 어느 것도 최종합격으로 오분류되면 안 됨
    assert v1["rejected_count"] == 4
    assert v1["final_pass_rate"] == 0.0

    v2 = by_ver["v2"]
    assert v2["final_pass_count"] == 1
    assert v2["final_pass_rate"] == 100.0


def test_star_evaluator_rebuilds_fallback_coaching_from_gemini_scores():
    # 오프라인 규칙 채점에서는 높은 점수를 받는 강한 답변이지만,
    # Gemini가 Result=4점(누락)으로 채점하고 follow_up/tips를 생략한 경우:
    # 폴백 꼬리질문과 개선 팁이 새로운 Gemini 점수(Result 누락) 기준으로 재계산되어야 함.
    gemini_scores_only = json.dumps(
        {
            "scores": {"Situation": 22, "Task": 21, "Action": 20, "Result": 4},
            "follow_up_questions": [],
            "improvement_tips": [],
        },
        ensure_ascii=False,
    )
    ev = mock_interview.evaluate_star_answer(
        SAMPLE_JD,
        mock_interview.SAMPLE_MOCK_QUESTIONS[0],
        mock_interview.SAMPLE_STRONG_STAR_ANSWER,
        use_gemini=True,
        client=_FakeGeminiClient(gemini_scores_only),
    )

    assert ev["source"] == "gemini"
    assert ev["total_score"] == 67
    assert ev["missing_components"] == ["Result"]
    assert ev["follow_up_questions"][0]["target_area"] == "Result"
    assert any("수치" in tip or "정량" in tip or "Result" in tip for tip in ev["improvement_tips"])


def test_app_ab_tracker_starts_empty_and_clears_demo_before_real_entry():
    app_source = (
        Path(__file__).resolve().parent.parent / "src" / "app.py"
    ).read_text(encoding="utf-8")
    # 초기화 시 데모 샘플을 자동 주입하지 않고 빈 리스트로 시작
    assert "st.session_state.coach_ab_records = []" in app_source
    assert "coach_ab_is_demo" in app_source
    assert "if st.session_state.coach_ab_is_demo:" in app_source
