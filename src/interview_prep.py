"""면접 준비 가이드 생성 및 지원 현황 리포트 내보내기 모듈.

두 가지 핵심 기능을 제공한다:
1. 면접 준비 생성 (`generate_interview_prep`):
   - 기본값(`use_ai=False`): 오프라인 결정적 생성($0, API 키 불필요)
   - 선택적 Gemini 보강(`use_ai=True`): API 키 누락·호출 실패·JSON 오류 시
     오프라인 결과로 안전하게 폴백한다.
2. 지원 현황 내보내기 (`export_applications_markdown`, `export_applications_csv`):
   - 저장된 공고 목록을 Markdown 리포트 또는 CSV(수식 인젝션 방어 적용)로 변환한다.
"""

from __future__ import annotations

import csv
import io
import json
import re
from typing import Any

import config
from classify import classify_role
from matcher import MatchResult, _normalize_job_post, score_job_rule_based

STATUS_LABELS: dict[str, str] = {
    "interest": "관심",
    "applied": "지원완료",
    "document_pass": "서류합격",
    "document_fail": "서류탈락",
    "interview": "면접예정",
    "interview_fail": "면접탈락",
    "final_pass": "최종합격",
    "rejected": "불합격",
    "hold": "보류",
    "closed": "마감",
}

_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

# 주요 스킬별 맞춤 심층 질문 & 답변 팁 템플릿
_SKILL_QUESTION_BANK: dict[str, tuple[str, str]] = {
    "Python": (
        "Python으로 프로덕션 코드나 자동화 파이프라인을 작성할 때 성능·유지보수성(타입 힌트, 테스트, 예외 처리)을 어떻게 확보했는지 구체적 사례를 설명해주세요.",
        "실제 프로젝트에서 병목이나 버그를 해결한 전/후 비교(코드 구조 개선, 실행 시간 단축 등)를 수치와 함께 제시하세요.",
    ),
    "SQL": (
        "대용량 테이블에서 복잡한 집계·조인 쿼리를 작성하고 성능을 개선(인덱스, CTE, 윈도우 함수 등)했던 경험을 말씀해주세요.",
        "비즈니스 질문 → 쿼리 설계 → 실행 계획/성능 개선 → 의사결정 반영 순으로 설명하면 효과적입니다.",
    ),
    "LLM": (
        "LLM 기반 기능을 서비스에 적용하면서 환각(Hallucination), 지연시간, 비용 문제를 어떻게 측정하고 완화했는지 설명해주세요.",
        "정성적 인상보다 평가 기준(정확도·응답 시간·토큰 비용)과 프롬프트/폴백 설계 전략을 중심으로 답하세요.",
    ),
    "RAG": (
        "RAG 파이프라인에서 청킹 전략, 검색 품질(Recall/Precision), 리랭킹 또는 폴백 처리를 어떻게 설계하고 검증했나요?",
        "문서 특성 → 청킹/임베딩 선택 이유 → 검색 실패 케이스 개선 경험을 구체적으로 언급하세요.",
    ),
    "Prompt Engineering": (
        "구조화된 출력(JSON 등)과 일관된 품질을 얻기 위해 프롬프트를 어떻게 설계·버전 관리·테스트했는지 설명해주세요.",
        "Few-shot, 출력 스키마 검증, 실패 시 규칙 기반 폴백 등 재현 가능한 엔지니어링 접근을 강조하세요.",
    ),
    "FastAPI": (
        "FastAPI로 API 서버를 설계할 때 비동기 처리, Pydantic 스키마 검증, 에러 핸들링 구조를 어떻게 구성했나요?",
        "엔드포인트 설계 원칙과 외부 API 장애 시 타임아웃·재시도·응답 규격 처리 경험을 함께 설명하세요.",
    ),
    "Docker": (
        "Docker 컨테이너로 애플리케이션을 패키징하고 배포할 때 이미지 최적화나 환경 변수·시크릿 관리를 어떻게 처리했나요?",
        "로컬과 운영 환경의 차이를 줄인 사례(멀티스테이지 빌드, compose 구성 등)를 언급하면 좋습니다.",
    ),
    "Kubernetes": (
        "Kubernetes 환경에서 서비스 배포, 오토스케일링, 장애 복구(Liveness/Readiness Probe 등)를 다뤄본 경험이나 설계 기준을 설명해주세요.",
        "직접 운영 경험이 있다면 장애 대응 사례를, 학습 단계라면 Docker 기반 배포와의 차이점 이해를 명확히 설명하세요.",
    ),
    "AWS": (
        "AWS 환경에서 서비스 아키텍처를 구성하거나 비용·보안(IAM, VPC, 로그 모니터링)을 관리해본 경험을 말씀해주세요.",
        "사용한 핵심 서비스(EC2/ECS/Lambda/S3/RDS 등)를 선정한 이유와 트레이드오프를 짚어주세요.",
    ),
    "Streamlit": (
        "Streamlit으로 데이터·AI 프로토타입이나 내부 도구를 만들 때 상태 관리(`session_state`)와 캐싱, UX 개선을 어떻게 해결했나요?",
        "단순 데모를 넘어 실제 사용자 피드백을 반영해 워크플로우를 단축한 사례를 강조하세요.",
    ),
    "Pandas": (
        "Pandas로 지저분한 원본 데이터를 정제·집계하면서 메모리나 처리 속도 이슈를 해결했던 경험을 설명해주세요.",
        "결측치·이상치 처리 기준과 벡터화 연산으로 성능을 개선한 구체적 사례를 준비하세요.",
    ),
    "Data Analysis": (
        "데이터 분석 결과가 실제 제품·비즈니스 액션으로 이어졌던 대표 프로젝트 하나를 지표 중심으로 설명해주세요.",
        "문제 정의 → 핵심 지표(KPI) 선정 → 분석 인사이트 → 실행 결과의 흐름(STAR)으로 답변하세요.",
    ),
    "AX/Automation": (
        "반복적인 수작업을 자동화(AX)하면서 가장 큰 병목이 무엇이었고, 도입 후 시간·비용을 얼마나 절감했는지 말씀해주세요.",
        "자동화 전/후 소요 시간 비교와 예외 상황(알림·재시도·수동 개입 지점) 설계를 함께 어필하세요.",
    ),
    "Git": (
        "협업 환경에서 브랜치 전략, 코드 리뷰, 충돌 해결을 통해 코드 품질을 유지했던 경험을 설명해주세요.",
        "작은 PR 단위 유지, 자동화 테스트(CI) 연동, 리뷰 피드백 수용 사례를 구체적으로 제시하세요.",
    ),
    "React": (
        "React 컴포넌트 구조 설계와 상태 관리, 불필요한 리렌더링 최적화를 수행했던 사례를 설명해주세요.",
        "사용자 체감 성능이나 유지보수성이 개선된 구체적 화면/기능 예시를 들어주세요.",
    ),
    "TypeScript": (
        "TypeScript의 타입 시스템을 활용해 런타임 버그를 사전에 차단하거나 API 계약 안정성을 높인 경험을 말씀해주세요.",
        "유니온 타입, 제네릭, 스키마 검증 등 실무에서 효과를 본 구체적 패턴을 언급하세요.",
    ),
}


def _dedup_preserve_order(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for raw in items:
        s = str(raw or "").strip()
        if not s:
            continue
        key = s.casefold()
        if key in seen:
            continue
        seen.add(key)
        out.append(s)
    return out


def _resolve_match_dict(
    job: Any,
    resume_text: str,
    match_result: dict[str, Any] | MatchResult | None,
) -> dict[str, Any]:
    """match_result가 없으면 오프라인 규칙 기반 매칭을 실행해 표준 dict로 반환."""
    if match_result is None:
        return score_job_rule_based(resume_text, job).to_dict()

    if isinstance(match_result, MatchResult):
        return match_result.to_dict()

    if isinstance(match_result, dict):
        fallback = score_job_rule_based(resume_text, job).to_dict()
        raw_score = match_result.get("score")
        score = (
            max(0, min(100, int(round(raw_score))))
            if isinstance(raw_score, (int, float)) and not isinstance(raw_score, bool)
            else fallback["score"]
        )
        matched = (
            _dedup_preserve_order(match_result["matched_skills"])
            if isinstance(match_result.get("matched_skills"), list)
            else fallback["matched_skills"]
        )
        missing = (
            _dedup_preserve_order(match_result["missing_skills"])
            if isinstance(match_result.get("missing_skills"), list)
            else fallback["missing_skills"]
        )
        summary = (
            [str(x).strip() for x in match_result["summary_3lines"] if str(x).strip()]
            if isinstance(match_result.get("summary_3lines"), list)
            else fallback["summary_3lines"]
        )
        return {
            "score": score,
            "matched_skills": matched,
            "missing_skills": missing,
            "summary_3lines": summary,
            "fit_reason": str(match_result.get("fit_reason") or fallback["fit_reason"]).strip(),
            "source": str(match_result.get("source") or "rule").strip(),
        }

    return score_job_rule_based(resume_text, job).to_dict()


def _build_offline_questions(
    job_norm: dict[str, str],
    role: str,
    matched_skills: list[str],
    missing_skills: list[str],
) -> list[dict[str, str]]:
    """5~8개의 맞춤형 면접 질문을 결정적으로 생성한다."""
    company = job_norm["company"] or "지원 기업"
    position = job_norm["position"] or "해당 포지션"
    company_type = job_norm["company_type"]
    responsibilities = job_norm["responsibilities"]

    questions: list[dict[str, str]] = []

    # 1) 일치 스킬 기반 기술 심층 질문 (최대 3개)
    for skill in matched_skills[:3]:
        if skill in _SKILL_QUESTION_BANK:
            q_text, tip_text = _SKILL_QUESTION_BANK[skill]
        else:
            q_text = (
                f"{skill} 역량을 활용해 실제 문제를 해결하거나 성과를 냈던 대표 프로젝트의 "
                f"아키텍처와 의사결정 과정을 설명해주세요."
            )
            tip_text = (
                f"{skill}을(를) 단순히 '사용했다'가 아니라 왜 선택했고 어떤 정량적 결과를 얻었는지 "
                f"STAR(상황-과제-행동-결과) 구조로 정리하세요."
            )
        questions.append(
            {
                "category": "기술 심층",
                "question": q_text,
                "tip": tip_text,
            }
        )

    # 2) 부족/확인 필요 스킬 기반 역량 보완 질문 (최대 2개)
    for skill in missing_skills[:2]:
        questions.append(
            {
                "category": "역량 보완",
                "question": (
                    f"공고에서 요구하는 {skill} 경험이 이력서상 두드러지지 않는데, "
                    f"유사 기술 경험이나 입사 후 빠르게 학습·적용할 수 있는 전략이 있나요?"
                ),
                "tip": (
                    f"부족함을 솔직히 인정하되, 보유 중인 유사 기술과의 공통점과 "
                    f"{skill}을(를) 실무에 빠르게 적용하기 위한 구체적 학습·검증 계획을 함께 제시하세요."
                ),
            }
        )

    # 3) 직무·기업 적합도 질문 (기본 2개)
    domain_hint = f"({company_type}) " if company_type else ""
    questions.append(
        {
            "category": "직무·기업 적합도",
            "question": (
                f"{company}{domain_hint}의 {position} 포지션에 지원한 이유와, "
                f"입사 후 첫 90일 동안 가장 먼저 기여하고 싶은 영역은 무엇인가요?"
            ),
            "tip": (
                f"{company}의 서비스·비즈니스 모델과 본인의 강점을 연결하고, "
                f"30/60/90일 단위의 현실적인 온보딩·기여 계획을 제시하세요."
            ),
        }
    )

    if responsibilities:
        resp_snippet = responsibilities.replace("\n", " ").strip()
        if len(resp_snippet) > 70:
            resp_snippet = resp_snippet[:70].rstrip() + "…"
        questions.append(
            {
                "category": "직무·기업 적합도",
                "question": (
                    f"주요 업무인 '{resp_snippet}'를 수행할 때 가장 중요하다고 생각하는 "
                    f"핵심 지표나 품질 기준은 무엇이며, 과거 유사 업무에서 어떻게 관리했나요?"
                ),
                "tip": (
                    "공고의 주요 업무 문구를 그대로 받아 구체적인 지표·프로세스·협업 방식과 연결해 답변하세요."
                ),
            }
        )
    else:
        questions.append(
            {
                "category": "직무·기업 적합도",
                "question": (
                    f"{role} 직군에서 요구사항이 모호하거나 우선순위가 충돌할 때 "
                    f"이해관계자와 합의하고 문제를 해결했던 경험을 말씀해주세요."
                ),
                "tip": (
                    "기술적 완성도와 비즈니스 일정 사이의 균형을 맞춘 의사결정 근거를 강조하세요."
                ),
            }
        )

    # 4) 최소 5개 보장 보충 질문 (스킬 추출이 적은 비기술/간략 공고 대응)
    supplemental = [
        {
            "category": "문제 해결",
            "question": (
                f"{position} 업무와 관련해 가장 도전적이었던 기술적·업무적 장애나 실패 사례와 "
                f"그로부터 얻은 재발 방지 원칙을 설명해주세요."
            ),
            "tip": "실패 자체보다 원인 분석 과정과 이후 팀/시스템에 남긴 개선 장치를 강조하세요.",
        },
        {
            "category": "협업·커뮤니케이션",
            "question": (
                "비개발 직군이나 타 팀과 협업하며 요구사항을 구체화하고 "
                "예상보다 빠른 결과를 만들어냈던 경험을 공유해주세요."
            ),
            "tip": "상대방의 언어로 문제를 재정의하고 문서화·프로토타입으로 합의를 이끌어낸 사례가 좋습니다.",
        },
        {
            "category": "성장·학습",
            "question": (
                f"최근 {role} 분야에서 새롭게 학습해 실무나 개인 프로젝트에 적용해본 "
                f"도구·방법론이 있다면 어떤 효과가 있었나요?"
            ),
            "tip": "단순 관심사가 아니라 실제 적용 결과와 한계점까지 정리해두면 신뢰도가 높아집니다.",
        },
    ]
    for extra in supplemental:
        if len(questions) >= 5:
            break
        questions.append(extra)

    return questions[:8]


def _build_offline_appeal_points(
    job_norm: dict[str, str],
    role: str,
    score: int,
    matched_skills: list[str],
    missing_skills: list[str],
) -> list[str]:
    """3~5개의 구체적인 포지셔닝/어필 전략을 생성한다."""
    company = job_norm["company"] or "해당 기업"
    position = job_norm["position"] or "해당 포지션"
    points: list[str] = []

    if matched_skills:
        top_matched = ", ".join(matched_skills[:4])
        points.append(
            f"핵심 요구 역량 직결 어필: 보유 중인 {top_matched} 역량을 중심으로 "
            f"{company}의 {position} 업무에 즉시 투입 가능함을 프로젝트 수치와 함께 강조하세요."
        )
    else:
        points.append(
            f"직무 본질 중심 어필: 공고의 기술 키워드 나열보다 {role} 직군에서 "
            f"문제를 정의하고 끝까지 해결한 도메인·성과 사례를 전면에 배치하세요."
        )

    if missing_skills:
        top_missing = ", ".join(missing_skills[:3])
        points.append(
            f"부족 역량 선제 대응: {top_missing} 항목은 회피하지 말고 유사 기술 전이 가능성과 "
            f"입사 전/초기 2~4주 내 실무 수준으로 끌어올릴 구체적 학습 계획을 준비하세요."
        )
    else:
        points.append(
            "전반적 요건 충족 강점화: 공고의 핵심 기술 요건을 고르게 충족하므로, "
            "단순 구현을 넘어 아키텍처 개선·자동화·협업 리딩 등 확장 기여 포인트를 강조하세요."
        )

    if score >= 75:
        points.append(
            f"높은 적합도({score}점) 기반 주도적 포지셔닝: '배우는 지원자'보다 "
            f"{company} 팀의 병목을 함께 해결할 실무 파트너 관점으로 역질문과 개선 아이디어를 제시하세요."
        )
    elif score >= 50:
        points.append(
            f"성장·적응력 중심 포지셔닝(적합도 {score}점): 핵심 강점은 확실히 증명하고, "
            f"미경험 영역은 빠른 프로토타이핑과 학습 속도로 메운 과거 사례를 강조하세요."
        )
    else:
        points.append(
            f"전이 가능 역량 중심 재구성(적합도 {score}점): 직접 매칭 키워드가 적은 만큼 "
            f"문제 해결력·도메인 이해·빠른 습득 사례를 {position}의 주요 업무와 연결해 설득력을 높이세요."
        )

    if job_norm["responsibilities"]:
        points.append(
            "주요 업무 맞춤형 스토리텔링: 자기소개와 포트폴리오 설명 순서를 "
            "공고의 주요 업무 우선순위에 맞춰 재배치하면 면접관의 몰입도를 크게 높일 수 있습니다."
        )

    return points[:5]


def _render_markdown_checklist(
    *,
    company: str,
    position: str,
    score: int,
    source: str,
    matched_skills: list[str],
    missing_skills: list[str],
    appeal_points: list[str],
    questions: list[dict[str, str]],
) -> str:
    """다운로드 가능한 깔끔한 Markdown 면접 준비 체크리스트를 생성한다."""
    mode_label = "Gemini AI" if source == "gemini" else "오프라인 규칙 기반 ($0)"
    matched_str = ", ".join(matched_skills) if matched_skills else "직접 일치 스킬 없음"
    missing_str = ", ".join(missing_skills) if missing_skills else "핵심 누락 스킬 없음"

    lines: list[str] = [
        f"# 🎤 면접 준비 체크리스트 — {company} · {position}",
        "",
        "## 매칭 요약",
        f"- **적합도 점수:** {score}점 ({mode_label})",
        f"- **강점(일치 스킬):** {matched_str}",
        f"- **보완/확인 필요 스킬:** {missing_str}",
        "",
        "## 핵심 어필 포인트",
    ]
    for point in appeal_points:
        lines.append(f"- [ ] {point}")

    lines.extend(["", "## 예상 면접 질문 & 답변 포인트"])
    for idx, q in enumerate(questions, start=1):
        cat = q.get("category", "면접 질문")
        question = q.get("question", "")
        tip = q.get("tip", "")
        lines.append(f"- [ ] **Q{idx}. [{cat}]** {question}")
        if tip:
            lines.append(f"  - 💡 답변 팁: {tip}")

    lines.extend(
        [
            "",
            "## 면접 전 최종 점검",
            f"- [ ] {company}의 최근 제품·서비스·기술 블로그 및 채용 팀 맥락 리서치",
            "- [ ] 이력서/포트폴리오 핵심 프로젝트 2~3건의 정량적 성과 수치 정리",
            f"- [ ] {position} 팀에 물어볼 역질문 2~3개 준비 (팀 목표, 기술 부채, 온보딩 기대치)",
            "",
        ]
    )
    return "\n".join(lines)


def _parse_ai_prep_json(raw_text: str) -> dict[str, Any] | None:
    """Gemini 면접 준비 응답 JSON을 안전하게 파싱/검증한다."""
    if not raw_text or not isinstance(raw_text, str):
        return None

    cleaned = re.sub(r"```json\s*", "", raw_text, flags=re.IGNORECASE)
    cleaned = re.sub(r"```\s*", "", cleaned).strip()

    data: Any = None
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{[\s\S]*\}", cleaned)
        if match:
            try:
                data = json.loads(match.group())
            except json.JSONDecodeError:
                return None

    if not isinstance(data, dict):
        return None

    raw_questions = data.get("questions")
    raw_appeals = data.get("appeal_points")
    if not isinstance(raw_questions, list) or not isinstance(raw_appeals, list):
        return None

    questions: list[dict[str, str]] = []
    for item in raw_questions:
        if not isinstance(item, dict):
            continue
        question = str(item.get("question") or "").strip()
        if not question:
            continue
        category = str(item.get("category") or "면접 질문").strip()
        tip = str(item.get("tip") or "").strip()
        questions.append({"category": category, "question": question, "tip": tip})

    appeal_points = [str(p).strip() for p in raw_appeals if str(p).strip()]
    if not questions or not appeal_points:
        return None

    return {
        "questions": questions[:8],
        "appeal_points": appeal_points[:5],
    }


def _build_ai_prep_prompt(
    job_norm: dict[str, str],
    resume_text: str,
    match_dict: dict[str, Any],
) -> str:
    return f"""아래 지원자 이력서, 채용 공고, 매칭 결과를 바탕으로 맞춤형 면접 준비 가이드를 JSON으로만 출력하세요.
설명이나 코드블록 마크업 없이 순수 JSON 객체 하나만 반환하세요.

필수 JSON 스키마:
{{
  "questions": [
    {{
      "category": "기술 심층 | 역량 보완 | 직무·기업 적합도 중 하나",
      "question": "구체적인 한국어 면접 질문",
      "tip": "지원자가 답변할 때 강조해야 할 핵심 포인트"
    }}
  ],
  "appeal_points": ["구체적인 어필 전략 3~5개"]
}}

조건:
- questions는 5~8개 생성 (일치 스킬 심층, 부족 스킬 보완, 직무/기업 적합도 균형 구성)
- appeal_points는 3~5개 생성

[매칭 요약]
점수: {match_dict['score']}점
일치 스킬: {', '.join(match_dict['matched_skills']) or '없음'}
부족 스킬: {', '.join(match_dict['missing_skills']) or '없음'}

[채용 공고]
회사명: {job_norm['company']}
업종: {job_norm['company_type']}
포지션: {job_norm['position']}
주요업무: {job_norm['responsibilities'][:1500]}
자격요건: {job_norm['requirements'][:1500]}
우대사항: {job_norm['preferred'][:1000]}

[지원자 이력서]
{resume_text[:3000]}"""


def generate_interview_prep(
    job: dict[str, Any] | None,
    resume_text: str,
    match_result: dict[str, Any] | MatchResult | None = None,
    *,
    use_ai: bool = False,
    api_key: str | None = None,
    model: str = "gemini-2.0-flash",
    client: Any = None,
) -> dict[str, Any]:
    """채용 공고와 이력서(및 매칭 결과)를 기반으로 면접 준비 가이드를 생성한다.

    기본값(`use_ai=False`)은 $0 오프라인 결정적 생성을 수행한다.
    `use_ai=True`일 때 API 키(또는 주입된 client)가 있으면 Gemini 보강을 시도하고,
    API 키 누락·예외·잘못된 JSON 응답 시 오프라인 결과로 안전하게 폴백한다.
    """
    job_norm = _normalize_job_post(job)
    resume = (resume_text or "").strip()
    match_dict = _resolve_match_dict(job, resume, match_result)

    company = job_norm["company"] or "(회사 미상)"
    position = job_norm["position"] or "(포지션 미상)"
    role = classify_role(job_norm["position"], job_norm["responsibilities"])

    matched_skills: list[str] = match_dict["matched_skills"]
    missing_skills: list[str] = match_dict["missing_skills"]
    score: int = match_dict["score"]

    offline_questions = _build_offline_questions(job_norm, role, matched_skills, missing_skills)
    offline_appeals = _build_offline_appeal_points(
        job_norm, role, score, matched_skills, missing_skills
    )
    offline_md = _render_markdown_checklist(
        company=company,
        position=position,
        score=score,
        source="rule",
        matched_skills=matched_skills,
        missing_skills=missing_skills,
        appeal_points=offline_appeals,
        questions=offline_questions,
    )

    offline_result: dict[str, Any] = {
        "company": company,
        "position": position,
        "role": role,
        "score": score,
        "matched_skills": list(matched_skills),
        "missing_skills": list(missing_skills),
        "questions": offline_questions,
        "appeal_points": offline_appeals,
        "markdown_checklist": offline_md,
        "source": "rule",
    }

    if not use_ai:
        return offline_result

    if not resume or not any(job_norm.values()):
        return offline_result

    resolved_key = api_key if api_key is not None else config.GEMINI_API_KEY
    if client is None and not resolved_key:
        return offline_result

    try:
        if client is None:
            from google import genai  # 지연 임포트: 오프라인 환경 호환

            client = genai.Client(api_key=resolved_key)

        prompt = _build_ai_prep_prompt(job_norm, resume, match_dict)
        response = client.models.generate_content(model=model, contents=prompt)
        parsed = _parse_ai_prep_json(getattr(response, "text", ""))
        if parsed is None:
            return offline_result

        ai_questions = parsed["questions"]
        if len(ai_questions) < 5:
            for fallback_q in offline_questions:
                if len(ai_questions) >= 5:
                    break
                ai_questions.append(fallback_q)
        ai_questions = ai_questions[:8]

        ai_appeals = parsed["appeal_points"]
        if len(ai_appeals) < 3:
            for fallback_a in offline_appeals:
                if len(ai_appeals) >= 3:
                    break
                ai_appeals.append(fallback_a)
        ai_appeals = ai_appeals[:5]

        ai_md = _render_markdown_checklist(
            company=company,
            position=position,
            score=score,
            source="gemini",
            matched_skills=matched_skills,
            missing_skills=missing_skills,
            appeal_points=ai_appeals,
            questions=ai_questions,
        )
        return {
            "company": company,
            "position": position,
            "role": role,
            "score": score,
            "matched_skills": list(matched_skills),
            "missing_skills": list(missing_skills),
            "questions": ai_questions,
            "appeal_points": ai_appeals,
            "markdown_checklist": ai_md,
            "source": "gemini",
        }
    except Exception:
        return offline_result


# ---------------------------------------------------------------------------
# 지원 현황 리포트 내보내기 (Markdown / CSV)
# ---------------------------------------------------------------------------
def _pick_field(job: dict[str, Any], *keys: str, default: str = "") -> str:
    for key in keys:
        val = job.get(key)
        if val is not None and str(val).strip():
            return str(val).strip()
    return default


def _normalize_export_row(job: dict[str, Any]) -> dict[str, str]:
    company = _pick_field(job, "회사명", "company", default="(회사 미상)")
    position = _pick_field(job, "포지션", "position", default="(포지션 미상)")
    company_type = _pick_field(job, "업종", "company_type")
    responsibilities = _pick_field(job, "주요업무", "responsibilities")
    role = classify_role(position, responsibilities)
    raw_status = _pick_field(job, "상태", "status", default="interest")
    status_label = STATUS_LABELS.get(raw_status.lower(), STATUS_LABELS.get(raw_status, raw_status))
    deadline = _pick_field(
        job, "마감일(파싱)", "deadline_parsed", "마감일(원본)", "deadline_raw", default="상시/미정"
    )
    url = _pick_field(job, "URL", "url")
    memo = _pick_field(job, "비고", "memo")
    return {
        "회사명": company,
        "포지션": position,
        "업종": company_type,
        "직군": role,
        "상태": status_label,
        "마감일": deadline,
        "URL": url,
        "비고": memo,
    }


def _sanitize_csv_cell(value: Any) -> str:
    """CSV 수식 인젝션 방어: 선행 =, +, -, @ (또는 공백/탭/CR 뒤 수식 문자)에 작은따옴표(') 접두."""
    text = "" if value is None else str(value)
    if not text:
        return ""
    stripped = text.lstrip(" \t\r")
    if text[0] in _CSV_FORMULA_PREFIXES or (stripped and stripped[0] in ("=", "+", "-", "@")):
        return f"'{text}"
    return text


def _escape_md_cell(value: str) -> str:
    """Markdown 표 셀 안전 이스케이프 (파이프·줄바꿈 치환)."""
    return value.replace("\r\n", " ").replace("\n", " ").replace("|", "\\|").strip()


def export_applications_csv(jobs: list[dict[str, Any]]) -> str:
    """지원 공고 목록을 수식 인젝션이 방어된 CSV 문자열로 변환한다."""
    headers = ["회사명", "포지션", "업종", "직군", "상태", "마감일", "URL", "비고"]
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(headers)

    for job in jobs or []:
        if not isinstance(job, dict):
            continue
        row = _normalize_export_row(job)
        writer.writerow([_sanitize_csv_cell(row[col]) for col in headers])

    return buf.getvalue()


def export_applications_markdown(jobs: list[dict[str, Any]]) -> str:
    """지원 공고 목록을 상태 요약이 포함된 Markdown 리포트로 변환한다."""
    valid_rows = [_normalize_export_row(job) for job in (jobs or []) if isinstance(job, dict)]

    lines: list[str] = ["# 📋 지원 현황 리포트", ""]
    if not valid_rows:
        lines.append("등록된 채용 공고가 없습니다.")
        return "\n".join(lines) + "\n"

    status_counts: dict[str, int] = {}
    for row in valid_rows:
        st = row["상태"]
        status_counts[st] = status_counts.get(st, 0) + 1

    summary_parts = [f"{status} {cnt}건" for status, cnt in status_counts.items()]
    lines.append(f"- **총 공고 수:** {len(valid_rows)}건")
    lines.append(f"- **상태별 분포:** {' · '.join(summary_parts)}")
    lines.extend(
        [
            "",
            "| 회사명 | 포지션 | 직군 | 상태 | 마감일 | 비고 |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
    )

    for row in valid_rows:
        company_cell = _escape_md_cell(row["회사명"])
        pos_cell = _escape_md_cell(row["포지션"])
        if row["URL"]:
            pos_cell = f"[{pos_cell}]({row['URL']})"
        lines.append(
            f"| {company_cell} "
            f"| {pos_cell} "
            f"| {_escape_md_cell(row['직군'])} "
            f"| {_escape_md_cell(row['상태'])} "
            f"| {_escape_md_cell(row['마감일'])} "
            f"| {_escape_md_cell(row['비고'])} |"
        )

    return "\n".join(lines) + "\n"
