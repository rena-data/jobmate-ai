"""인터랙티브 모의면접 STAR 프레임워크 평가 및 꼬리질문 생성 모듈.

기능:
- 채용 공고(JD)와 지원자의 면접 답변 초안을 분석해 STAR 4요소
  (`Situation`, `Task`, `Action`, `Result`)를 각 0~25점(총점 0~100점)으로 채점한다.
- 누락/보완이 필요한 STAR 요소를 감지하고, 면접관 관점의 맞춤형 한국어 꼬리질문과
  구체적 답변 개선 팁을 생성한다.
- 기본값(`use_gemini=False`): 오프라인 결정적 루브릭 평가($0, API 키 불필요).
- 선택적 Gemini 보강(`use_gemini=True`): API 키 누락·호출 실패·JSON 오류 시
  오프라인 평가 결과로 안전하게 폴백한다.
"""

from __future__ import annotations

import json
import re
from typing import Any

import config
from matcher import _normalize_job_post, extract_skills

STAR_ORDER: tuple[str, ...] = ("Situation", "Task", "Action", "Result")
STAR_LABELS_KO: dict[str, str] = {
    "Situation": "상황 (Situation)",
    "Task": "과제 (Task)",
    "Action": "행동 (Action)",
    "Result": "결과 (Result)",
}

# 오프라인 데모용 샘플 면접 질문 & 예시 답변
SAMPLE_MOCK_QUESTIONS: list[str] = [
    "LLM/RAG 또는 데이터 자동화 파이프라인을 구축하면서 가장 어려웠던 기술적 병목과 해결 과정을 설명해주세요.",
    "제한된 일정 속에서 반복적인 수작업을 자동화(AX)하거나 시스템 성능을 개선해 실질적 성과를 낸 경험을 말씀해주세요.",
    "팀 내 의견 충돌이나 불명확한 요구사항 속에서 주도적으로 문제를 정의하고 해결했던 프로젝트 사례가 있나요?",
]

SAMPLE_STRONG_STAR_ANSWER = (
    "당시 사내 고객 문의가 하루 1,200건 이상 급증하면서 운영팀이 매뉴얼 문서를 수작업으로 검색해 "
    "응답하는 병목 상황이 발생했습니다. 저는 AI Engineer로서 3주 안에 답변 검색 정확도를 85% 이상으로 "
    "높이고 평균 응답 시간을 절반 이하로 단축하는 과제를 담당했습니다. "
    "이를 해결하기 위해 Python과 FastAPI 기반으로 RAG 파이프라인을 직접 설계하고, 문서 구조에 맞춘 "
    "시맨틱 청킹과 하이브리드 검색을 적용했으며, LLM 환각을 줄이기 위해 JSON 스키마 검증과 규칙 기반 "
    "폴백 로직을 구현했습니다. 또한 Docker 환경으로 배포하고 200건의 평가 데이터셋으로 정밀도를 검증했습니다. "
    "그 결과 평균 응답 시간이 12분에서 4분으로 67% 단축되었고 검색 정확도 91%를 달성했으며, "
    "운영팀 업무 시간을 주당 25시간 절감했습니다. 이 경험을 통해 모델 성능뿐 아니라 평가 파이프라인과 "
    "폴백 설계가 프로덕션 안정성의 핵심임을 배웠습니다."
)

SAMPLE_WEAK_STAR_ANSWER = (
    "이전 프로젝트에서 LLM 관련 개발을 맡았습니다. 팀원들과 열심히 소통하며 기능을 잘 구현했고 "
    "전체적으로 좋은 평가를 받았습니다."
)

# STAR 각 요소별 신호어(한국어/영어 패턴)
_SITUATION_PATTERNS: list[tuple[str, str]] = [
    (r"당시|이전\s*프로젝트|기존에는|운영\s*중|서비스\s*초기|배경", "맥락/시점 제시"),
    (r"상황|환경|팀에서|회사에서|사내|고객|사용자", "조직/사용자 맥락"),
    (r"문제|이슈|병목|장애|지연|급증|불편|수작업|오류|부족|한계", "문제 상황 묘사"),
    (r"규모|트래픽|데이터\s*양|하루\s*\d+|월\s*\d+|팀원\s*\d+", "규모/배경 구체화"),
]

_TASK_PATTERNS: list[tuple[str, str]] = [
    (r"목표|과제|미션|KPI|지표|기준", "목표/과제 명시"),
    (r"역할|담당|책임|맡아|리드|주도해야", "본인 역할 정의"),
    (r"해결해야|개선해야|줄이는\s*것|높이는\s*것|단축하는\s*것|달성하는\s*것|구축하는\s*것", "해결 대상 명확화"),
    (r"기한|일정|제약|안에|이내|예산|조건|요구사항", "제약 조건 제시"),
]

_ACTION_PATTERNS: list[tuple[str, str]] = [
    (r"직접|제가|본인은|스스로|주도적으로", "본인 기여도 명시"),
    (r"설계|구현|구축|개발|작성|도입|적용|리팩토링|최적화|자동화", "구체적 실행 동사"),
    (r"분석|비교|검토|선택|결정|트레이드오프|검증|테스트|배포|모니터링", "엔지니어링 의사결정"),
    (r"파이프라인|아키텍처|알고리즘|쿼리|인덱스|캐싱|프롬프트|폴백|청킹|스키마|API|모델", "기술적 구체성"),
]

_RESULT_PATTERNS: list[tuple[str, str]] = [
    (r"결과|성과|효과|달성|개선되었|단축되었|절감|향상|증가|감소|줄였|높였", "결과/성과 서술"),
    (r"\d+(?:\.\d+)?\s*(?:%|퍼센트|배|초|ms|분|시간|일|주|건|명|원|만원|억원|점)", "정량 지표 포함"),
    (r"에서\s*\d+.*(?:으로|로)\s*\d+|전\s*대비|기존\s*대비|이전\s*대비", "전/후 비교 제시"),
    (r"배웠|깨달|회고|인사이트|교훈|이후에는|표준화|정착", "회고/학습 정리"),
]

_MISSING_THRESHOLD = 12  # 25점 만점 중 12점 미만이면 누락/취약 요소로 판정


def _score_component(
    text: str,
    patterns: list[tuple[str, str]],
    *,
    bonus_hits: int = 0,
) -> tuple[int, list[str]]:
    """단일 STAR 구성요소를 0~25점으로 채점하고 감지된 신호를 반환한다."""
    if not text:
        return 0, []

    matched_labels: list[str] = []
    for pat, label in patterns:
        if re.search(pat, text, re.IGNORECASE):
            matched_labels.append(label)

    # 패턴 4개 중 매칭 개수 기반 기본 점수 (0, 8, 15, 20, 23) + 보너스 최대 25
    base_scale = [0, 8, 15, 20, 23]
    idx = min(len(matched_labels), len(base_scale) - 1)
    score = base_scale[idx]

    if bonus_hits >= 2 and score > 0:
        score += 2
    elif bonus_hits == 1 and score > 0:
        score += 1

    # 지나치게 짧은 답변은 상한 제한
    char_len = len(re.sub(r"\s+", "", text))
    if char_len < 30:
        score = min(score, 8)
    elif char_len < 70:
        score = min(score, 15)

    return max(0, min(25, score)), matched_labels


def _grade_from_score(total_score: int) -> str:
    if total_score >= 90:
        return "S"
    if total_score >= 75:
        return "A"
    if total_score >= 60:
        return "B"
    if total_score >= 40:
        return "C"
    return "D"


def _component_status(score: int) -> str:
    if score >= 18:
        return "충분"
    if score >= _MISSING_THRESHOLD:
        return "보완 필요"
    return "누락"


def _build_component_feedback(
    scores: dict[str, int],
    signals: dict[str, list[str]],
    matched_jd_skills: list[str],
) -> dict[str, dict[str, Any]]:
    advice_map = {
        "Situation": {
            "충분": "문제 배경과 프로젝트 맥락이 명확하게 드러납니다.",
            "보완 필요": "프로젝트 배경은 있으나 문제의 심각도(트래픽, 지연, 비용 등)를 한 문장 더 구체화하면 좋습니다.",
            "누락": "프로젝트 시점, 팀 규모, 해결하려던 핵심 문제 배경(Situation)을 도입부에 1~2문장으로 추가하세요.",
        },
        "Task": {
            "충분": "본인의 역할과 구체적인 해결 목표가 잘 정의되어 있습니다.",
            "보완 필요": "역할은 보이나 성공 기준(목표 KPI, 기한, 제약 조건)을 더 명확히 제시하세요.",
            "누락": "팀 전체가 아닌 '본인이 맡은 구체적 과제와 목표 지표(Task)'를 명시해야 설득력이 높아집니다.",
        },
        "Action": {
            "충분": (
                "구체적인 실행과 기술적 선택이 돋보입니다"
                + (f" (JD 연계 스킬: {', '.join(matched_jd_skills[:3])})." if matched_jd_skills else ".")
            ),
            "보완 필요": "어떤 기술/방법을 선택했는지와 대안 대비 선택 이유(트레이드오프)를 한 단계 더 풀어주세요.",
            "누락": "추상적 표현('잘 구현했다') 대신 본인이 직접 설계·구현·검증한 기술적 행동(Action)을 단계별로 서술하세요.",
        },
        "Result": {
            "충분": "정량적 성과와 회고가 포함되어 면접관에게 강한 인상을 줍니다.",
            "보완 필요": "결과는 언급되었으나 전/후 수치 비교(%, 시간, 비용)와 배운 점을 보강하면 완성도가 올라갑니다.",
            "누락": "구체적인 수치 결과(예: 응답 시간 50% 단축, 오류율 0.5%p 개선)와 회고(Result)가 빠져 있습니다.",
        },
    }

    details: dict[str, dict[str, Any]] = {}
    for comp in STAR_ORDER:
        sc = scores[comp]
        st_label = _component_status(sc)
        details[comp] = {
            "label": STAR_LABELS_KO[comp],
            "score": sc,
            "max_score": 25,
            "status": st_label,
            "matched_signals": signals[comp],
            "feedback": advice_map[comp][st_label],
        }
    return details


def _build_follow_up_questions(
    job_norm: dict[str, str],
    missing_components: list[str],
    scores: dict[str, int],
    jd_skills: list[str],
    answer_skills: list[str],
) -> list[dict[str, str]]:
    """누락/취약 STAR 요소와 JD 맥락을 겨냥한 한국어 꼬리질문 3~4개를 생성한다."""
    company = job_norm["company"] or "지원 기업"
    position = job_norm["position"] or "해당 포지션"
    follow_ups: list[dict[str, str]] = []

    probe_bank: dict[str, dict[str, str]] = {
        "Situation": {
            "target_area": "Situation",
            "question": "당시 팀 규모와 서비스/데이터 환경은 어느 정도였고, 그 문제가 비즈니스에 어떤 영향을 미치고 있었나요?",
            "intent": "지원자가 문제의 우선순위와 실제 운영 맥락을 정확히 이해하고 있었는지 확인",
        },
        "Task": {
            "target_area": "Task",
            "question": "그 프로젝트에서 본인이 단독으로 책임진 범위는 어디까지였고, 성공 여부를 판단한 핵심 목표 지표(KPI)는 무엇이었나요?",
            "intent": "팀 성과와 개인 기여도를 구분하고 목표 설정 역량을 검증",
        },
        "Action": {
            "target_area": "Action",
            "question": "선택한 접근 방식 외에 고려했던 대안은 무엇이었고, 현재 방식을 선택한 기술적 트레이드오프 근거를 설명해주시겠어요?",
            "intent": "단순 구현 경험이 아닌 의사결정 깊이와 엔지니어링 사고력 평가",
        },
        "Result": {
            "target_area": "Result",
            "question": "해당 작업 전후를 비교했을 때 수치로 확인할 수 있는 변화(속도·정확도·비용 등)는 무엇이었고, 지금 다시 한다면 어떤 점을 개선하겠나요?",
            "intent": "정량적 임팩트 검증 및 자기 객관화·회고 역량 확인",
        },
    }

    # 1) 누락 요소 우선 꼬리질문
    for comp in missing_components:
        follow_ups.append(probe_bank[comp])

    # 2) 점수가 낮은 순으로 보완 꼬리질문 추가 (최소 3개 확보)
    weak_sorted = sorted(STAR_ORDER, key=lambda c: scores[c])
    existing_areas = {f["target_area"] for f in follow_ups}
    for comp in weak_sorted:
        if len(follow_ups) >= 3:
            break
        if comp not in existing_areas:
            follow_ups.append(probe_bank[comp])
            existing_areas.add(comp)

    # 3) JD 특화 심화 꼬리질문 1개 추가
    answer_skill_keys = {s.casefold() for s in answer_skills}
    uncovered_jd_skills = [s for s in jd_skills if s.casefold() not in answer_skill_keys]
    if uncovered_jd_skills:
        target_skill = uncovered_jd_skills[0]
        follow_ups.append(
            {
                "target_area": "직무 심화",
                "question": (
                    f"{company} {position} 직무에서는 {target_skill} 역량이 중요한데, "
                    f"방금 설명하신 경험을 {target_skill} 환경으로 확장한다면 어떤 설계 변경이 필요할까요?"
                ),
                "intent": f"JD 핵심 기술({target_skill})로의 응용력 및 아키텍처 확장 사고 검증",
            }
        )
    else:
        focus_skill = answer_skills[0] if answer_skills else position
        follow_ups.append(
            {
                "target_area": "직무 심화",
                "question": (
                    f"방금 말씀하신 {focus_skill} 사례에서 트래픽이나 데이터 규모가 10배 늘어난다면 "
                    f"가장 먼저 발생할 병목과 대응 전략은 무엇인가요?"
                ),
                "intent": "확장성(Scalability)과 프로덕션 장애 대응 시야 검증",
            }
        )

    return follow_ups[:5]


def _build_improvement_tips(
    missing_components: list[str],
    scores: dict[str, int],
    answer_text: str,
    jd_skills: list[str],
    answer_skills: list[str],
) -> list[str]:
    tips: list[str] = []
    if "Situation" in missing_components:
        tips.append("도입부 1~2문장에 '언제, 어떤 규모/상황에서, 무슨 병목이 있었는지(Situation)'를 먼저 제시하세요.")
    if "Task" in missing_components:
        tips.append("'본인이 맡은 역할과 달성해야 했던 목표 지표/제약 조건(Task)'을 한 문장으로 분명히 못 박으세요.")
    if "Action" in missing_components:
        tips.append("구체적인 기술 스택, 설계 선택 이유, 본인이 직접 수행한 단계별 액션(Action)을 중심으로 보강하세요.")
    if "Result" in missing_components:
        tips.append("정량적 전/후 수치(예: 처리 시간 40% 단축, 정확도 12%p 상승)와 프로젝트에서 얻은 회고(Result)를 마무리로 추가하세요.")

    if len(re.sub(r"\s+", "", answer_text)) < 120:
        tips.append("답변 분량이 다소 짧습니다. 1분~1분 30초 분량(한국어 약 250~400자)으로 구체 사례를 확장해보세요.")

    answer_skill_keys = {s.casefold() for s in answer_skills}
    missing_jd = [s for s in jd_skills if s.casefold() not in answer_skill_keys]
    if missing_jd:
        tips.append(
            f"공고의 핵심 키워드({', '.join(missing_jd[:3])})와 연결할 수 있는 실무 맥락을 답변에 자연스럽게 녹여보세요."
        )

    if not tips:
        tips.append(
            "STAR 구조가 탄탄합니다. 실제 면접에서는 핵심 결론(Result)을 1문장으로 먼저 말한 뒤 S→T→A→R 순으로 풀어내는 두괄식 전달을 연습해보세요."
        )
    return tips


def _parse_gemini_star_json(raw_text: str) -> dict[str, Any] | None:
    if not raw_text or not isinstance(raw_text, str):
        return None
    cleaned = re.sub(r"```json\s*", "", raw_text, flags=re.IGNORECASE)
    cleaned = re.sub(r"```\s*", "", cleaned).strip()

    data: Any = None
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        m = re.search(r"\{[\s\S]*\}", cleaned)
        if not m:
            return None
        try:
            data = json.loads(m.group())
        except json.JSONDecodeError:
            return None

    if not isinstance(data, dict):
        return None

    raw_scores = data.get("scores")
    if not isinstance(raw_scores, dict):
        return None

    parsed_scores: dict[str, int] = {}
    for comp in STAR_ORDER:
        val = raw_scores.get(comp)
        if isinstance(val, bool) or not isinstance(val, (int, float)):
            return None
        parsed_scores[comp] = max(0, min(25, int(round(val))))

    raw_fups = data.get("follow_up_questions")
    follow_ups: list[dict[str, str]] = []
    if isinstance(raw_fups, list):
        for item in raw_fups:
            if isinstance(item, dict) and str(item.get("question") or "").strip():
                follow_ups.append(
                    {
                        "target_area": str(item.get("target_area") or "심화").strip(),
                        "question": str(item["question"]).strip(),
                        "intent": str(item.get("intent") or "면접관 심층 검증").strip(),
                    }
                )
            elif isinstance(item, str) and item.strip():
                follow_ups.append(
                    {"target_area": "심화", "question": item.strip(), "intent": "답변 구체화 검증"}
                )

    raw_tips = data.get("improvement_tips")
    tips = (
        [str(t).strip() for t in raw_tips if str(t).strip()]
        if isinstance(raw_tips, list)
        else []
    )
    return {
        "scores": parsed_scores,
        "follow_up_questions": follow_ups[:5],
        "improvement_tips": tips[:5],
    }


def _build_star_gemini_prompt(
    job_norm: dict[str, str],
    question: str,
    answer_text: str,
) -> str:
    return f"""아래 채용 공고, 면접 질문, 지원자 답변 초안을 STAR 프레임워크(Situation, Task, Action, Result 각 0~25점)로 평가하고 한국어 꼬리질문을 JSON으로만 반환하세요.
설명이나 코드블록 없이 순수 JSON 객체 하나만 출력하세요.

필수 JSON 스키마:
{{
  "scores": {{"Situation": 0~25, "Task": 0~25, "Action": 0~25, "Result": 0~25}},
  "follow_up_questions": [
    {{"target_area": "Situation|Task|Action|Result|직무 심화", "question": "꼬리질문", "intent": "면접관 의도"}}
  ],
  "improvement_tips": ["구체적 개선 팁 1", "구체적 개선 팁 2"]
}}

[채용 공고]
회사명: {job_norm['company']}
포지션: {job_norm['position']}
주요업무: {job_norm['responsibilities'][:1000]}
자격요건: {job_norm['requirements'][:1000]}

[면접 질문]
{question[:500]}

[지원자 답변 초안]
{answer_text[:3000]}"""


def evaluate_star_answer(
    job_post: dict[str, Any] | Any,
    question: str,
    answer_text: str,
    *,
    use_gemini: bool = False,
    api_key: str | None = None,
    model: str = "gemini-2.0-flash",
    client: Any = None,
) -> dict[str, Any]:
    """지원자 면접 답변을 STAR(0~25 x 4 = 0~100)로 평가하고 꼬리질문과 개선 팁을 반환한다."""
    job_norm = _normalize_job_post(job_post)
    company = job_norm["company"] or "(회사 미상)"
    position = job_norm["position"] or "(포지션 미상)"
    q_clean = (question or "").strip() or SAMPLE_MOCK_QUESTIONS[0]
    ans_clean = (answer_text or "").strip()

    jd_text = " ".join(
        [
            job_norm["position"],
            job_norm["responsibilities"],
            job_norm["requirements"],
            job_norm["preferred"],
        ]
    )
    jd_skills = extract_skills(jd_text)
    answer_skills = extract_skills(ans_clean)
    jd_skill_keys = {s.casefold() for s in jd_skills}
    matched_jd_skills = [s for s in answer_skills if s.casefold() in jd_skill_keys]

    s_score, s_sig = _score_component(ans_clean, _SITUATION_PATTERNS)
    t_score, t_sig = _score_component(ans_clean, _TASK_PATTERNS)
    a_score, a_sig = _score_component(
        ans_clean, _ACTION_PATTERNS, bonus_hits=len(answer_skills)
    )
    # 정량 수치(숫자 + 단위) 존재 시 Result 보너스
    metric_hits = len(
        re.findall(
            r"\d+(?:\.\d+)?\s*(?:%|퍼센트|배|초|ms|분|시간|일|주|건|명|원|만원|억원|점)",
            ans_clean,
            re.IGNORECASE,
        )
    )
    r_score, r_sig = _score_component(
        ans_clean, _RESULT_PATTERNS, bonus_hits=metric_hits
    )

    scores: dict[str, int] = {
        "Situation": s_score,
        "Task": t_score,
        "Action": a_score,
        "Result": r_score,
    }
    signals: dict[str, list[str]] = {
        "Situation": s_sig,
        "Task": t_sig,
        "Action": a_sig,
        "Result": r_sig,
    }

    missing_components = [c for c in STAR_ORDER if scores[c] < _MISSING_THRESHOLD]
    follow_up_questions = _build_follow_up_questions(
        job_norm, missing_components, scores, jd_skills, answer_skills
    )
    improvement_tips = _build_improvement_tips(
        missing_components, scores, ans_clean, jd_skills, answer_skills
    )
    source = "rule"

    if use_gemini and ans_clean:
        resolved_key = api_key if api_key is not None else config.GEMINI_API_KEY
        if client is not None or resolved_key:
            try:
                active_client = client
                if active_client is None:
                    from google import genai  # 지연 임포트

                    active_client = genai.Client(api_key=resolved_key)
                prompt = _build_star_gemini_prompt(job_norm, q_clean, ans_clean)
                response = active_client.models.generate_content(model=model, contents=prompt)
                parsed = _parse_gemini_star_json(getattr(response, "text", ""))
                if parsed:
                    scores = parsed["scores"]
                    missing_components = [
                        c for c in STAR_ORDER if scores[c] < _MISSING_THRESHOLD
                    ]
                    if parsed["follow_up_questions"]:
                        follow_up_questions = parsed["follow_up_questions"]
                    else:
                        follow_up_questions = _build_follow_up_questions(
                            job_norm,
                            missing_components,
                            scores,
                            jd_skills,
                            answer_skills,
                        )
                    if parsed["improvement_tips"]:
                        improvement_tips = parsed["improvement_tips"]
                    else:
                        improvement_tips = _build_improvement_tips(
                            missing_components,
                            scores,
                            ans_clean,
                            jd_skills,
                            answer_skills,
                        )
                    source = "gemini"
            except Exception:
                pass

    total_score = sum(scores[c] for c in STAR_ORDER)
    component_feedback = _build_component_feedback(scores, signals, matched_jd_skills)
    grade = _grade_from_score(total_score)

    star_rewrite_guide = (
        f"[S - 상황] {company} {position} 직무와 맞닿은 프로젝트의 배경과 핵심 병목을 1~2문장으로 제시하세요.\n"
        "[T - 과제] 본인이 맡은 역할과 달성 목표(KPI·기한·제약 조건)를 명확히 정의하세요.\n"
        "[A - 행동] 직접 설계·구현한 기술 스택과 대안 대비 선택 근거를 단계별로 설명하세요.\n"
        "[R - 결과] 전/후 수치 비교(%, 시간, 비용)와 이 경험에서 얻은 실무 인사이트로 마무리하세요."
    )

    return {
        "company": company,
        "position": position,
        "question": q_clean,
        "scores": scores,
        "total_score": total_score,
        "grade": grade,
        "missing_components": missing_components,
        "component_feedback": component_feedback,
        "matched_jd_skills": matched_jd_skills,
        "follow_up_questions": follow_up_questions,
        "improvement_tips": improvement_tips,
        "star_rewrite_guide": star_rewrite_guide,
        "source": source,
    }
