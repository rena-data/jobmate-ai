"""맞춤 이력서 리라이터 및 이력서 버전별 A/B 서류·면접 합격률 분석 모듈.

두 가지 핵심 기능을 제공한다:
1. 맞춤 이력서 리라이터 (`tailor_resume_for_job`):
   - 대상 공고(JD)와 사용자 이력서를 비교해 일치 스킬·누락 핵심 키워드(필수/우대)를 추출하고,
     한국어 경력기술서 불릿 리라이트와 커버레터 핵심 초안을 생성한다.
   - 기본값(`use_gemini=False`): 오프라인 결정적 구조화 생성($0, API 키 불필요).
   - 선택적 Gemini 보강(`use_gemini=True`): API 키 누락·호출 실패·JSON 파싱 오류 시
     오프라인 결과로 안전하게 폴백한다.
2. 이력서 버전 A/B 합격률 트래커 (`compute_resume_ab_pass_rates`):
   - 지원 이력의 이력서 버전(`v1`, `v2` 등)과 진행 상태(`서류합격`, `면접`, `최종합격`, `불합격` 등)를
     집계해 버전별 서류 통과율·면접 진입률·최종 합격률과 데이터 기반 인사이트를 산출한다.
"""

from __future__ import annotations

import json
import re
from typing import Any

import config
from classify import classify_role
from matcher import _normalize_job_post, extract_skills, score_job_rule_based

# 오프라인 데모용 A/B 지원 이력 샘플
SAMPLE_AB_APPLICATIONS: list[dict[str, str]] = [
    {"company": "에이아이랩", "position": "AI Engineer", "resume_version": "v1", "status": "불합격"},
    {"company": "클라우드원", "position": "Backend Engineer", "resume_version": "v1", "status": "불합격"},
    {"company": "데이터브릿지", "position": "Data Analyst", "resume_version": "v1", "status": "서류합격"},
    {"company": "핀테크코어", "position": "ML Engineer", "resume_version": "v1", "status": "불합격"},
    {"company": "넥스트커머스", "position": "AX 자동화", "resume_version": "v1", "status": "면접"},
    {"company": "하이퍼에이아이", "position": "AI Engineer (LLM/RAG)", "resume_version": "v2", "status": "최종합격"},
    {"company": "인사이트랩", "position": "Data Analyst / AX", "resume_version": "v2", "status": "면접"},
    {"company": "오토플로우", "position": "AI Application Engineer", "resume_version": "v2", "status": "서류합격"},
    {"company": "스마트워크", "position": "LLM Engineer", "resume_version": "v2", "status": "면접"},
    {"company": "비전테크", "position": "AI Engineer", "resume_version": "v2", "status": "불합격"},
]

# 상태 정규화 매핑 (한글 라벨 / 영문 상태 코드 모두 지원)
_STATUS_NORMALIZE_MAP: dict[str, str] = {
    # 지원 완료 (결과 대기)
    "applied": "applied",
    "지원": "applied",
    "지원완료": "applied",
    # 서류 합격
    "document_pass": "document_pass",
    "서류합격": "document_pass",
    "서류통과": "document_pass",
    "서류": "document_pass",
    # 면접 진행 / 면접 불합격 (서류 통과 및 면접 진입 포함)
    "interview": "interview",
    "면접": "interview",
    "면접예정": "interview",
    "면접진행": "interview",
    "면접중": "interview",
    "면접탈락": "interview_fail",
    "면접불합격": "interview_fail",
    "interview_fail": "interview_fail",
    # 최종 합격 / 최종 불합격
    "final_pass": "final_pass",
    "최종합격": "final_pass",
    "합격": "final_pass",
    "final_fail": "final_fail",
    "최종탈락": "final_fail",
    "최종불합격": "final_fail",
    # 불합격 / 서류 탈락
    "rejected": "rejected",
    "불합격": "rejected",
    "탈락": "rejected",
    "서류탈락": "rejected",
    "서류불합격": "rejected",
    "document_fail": "rejected",
    # 미지원 (합격률 분모에서 제외)
    "interest": "unapplied",
    "관심": "unapplied",
    "관심공고": "unapplied",
    "hold": "unapplied",
    "보류": "unapplied",
    "closed": "unapplied",
    "마감": "unapplied",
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


def _extract_resume_highlights(resume_text: str, max_items: int = 4) -> list[str]:
    """이력서 원문에서 실제 경력/프로젝트 불릿 또는 핵심 문장을 추출한다."""
    highlights: list[str] = []
    for raw_line in (resume_text or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("#"):
            continue
        cleaned = re.sub(r"^[-*•▪◦·\d.)\]]+\s*", "", line).strip()
        # 메타 헤더(희망 직무/핵심 기술 단순 나열)보다 실제 행동·경험 문장을 우선
        if len(cleaned) < 12:
            continue
        if re.match(r"^(희망\s*직무|핵심\s*기술|보유\s*기술|기술\s*스택|주요\s*경험)\s*[:：]\s*$", cleaned):
            continue
        if re.match(r"^(희망\s*직무|핵심\s*기술|보유\s*기술|기술\s*스택)\s*[:：]", cleaned):
            continue
        highlights.append(cleaned)
        if len(highlights) >= max_items:
            break
    return highlights


def _extract_jd_focus_phrase(job_norm: dict[str, str]) -> str:
    """JD 주요업무에서 첫 번째 핵심 업무 구절을 간결하게 추출한다."""
    resp = (job_norm.get("responsibilities") or "").strip()
    if not resp:
        return job_norm.get("position") or "핵심 직무 과제"
    first_chunk = re.split(r"[\n.;]|(?:\s+및\s+)", resp)[0].strip()
    first_chunk = re.sub(r"^[-*•]\s*", "", first_chunk).strip()
    if len(first_chunk) > 60:
        first_chunk = first_chunk[:57].rstrip() + "…"
    return first_chunk or (job_norm.get("position") or "핵심 직무 과제")


def _build_offline_tailored_bullets(
    job_norm: dict[str, str],
    resume_highlights: list[str],
    matched_skills: list[str],
    missing_required: list[str],
    missing_preferred: list[str],
) -> list[dict[str, str]]:
    """오프라인 결정적 방식으로 이력서 원문 근거에 기반한 JD 맞춤 불릿을 생성한다.

    원문 이력서에 없는 경험을 임의로 지어내지 않으며, 하이라이트가 부족할 경우
    작성 가이드 플레이스홀더로 명확히 구분한다.
    """
    company = job_norm["company"] or "지원 기업"
    position = job_norm["position"] or "해당 포지션"
    jd_focus = _extract_jd_focus_phrase(job_norm)

    bullets: list[dict[str, str]] = []
    primary_skills = ", ".join(matched_skills[:3]) if matched_skills else "보유 핵심 역량"
    secondary_skills = (
        ", ".join(matched_skills[2:5])
        if len(matched_skills) > 2
        else primary_skills
    )

    if not resume_highlights:
        bullets.append(
            {
                "focus": "작성 가이드 / 플레이스홀더",
                "original_hint": "이력서 본문에서 프로젝트/경력 항목이 감지되지 않음",
                "rewritten": (
                    f"[작성 가이드 / 플레이스홀더] {company} {position}의 '{jd_focus}' 업무와 연결되는 "
                    f"실제 프로젝트 1~3건을 '{primary_skills} 활용 → 문제 해결 과정 → 정량 성과(%·시간·비용)' "
                    f"형식으로 입력해 주세요."
                ),
            }
        )
    else:
        # 1) 핵심 직무 정렬 불릿 (원문 1번 하이라이트 기반)
        base_exp_1 = resume_highlights[0]
        bullets.append(
            {
                "focus": "핵심 직무 정렬",
                "original_hint": base_exp_1,
                "rewritten": (
                    f"[{jd_focus} 역량] {primary_skills} 기반으로 '{base_exp_1}' 과제를 주도적으로 설계·구현하여 "
                    f"업무 처리 효율과 산출물 품질을 개선 (정량 지표: 처리 시간 단축률/정확도 % 보강 권장)."
                ),
            }
        )

        # 2) 문제 해결 & 엔지니어링 임팩트 불릿 (원문 2번 하이라이트가 있을 때만 생성)
        if len(resume_highlights) >= 2:
            base_exp_2 = resume_highlights[1]
            bullets.append(
                {
                    "focus": "문제 해결 · 정량 성과",
                    "original_hint": base_exp_2,
                    "rewritten": (
                        f"[문제 해결 · 자동화] {secondary_skills}을(를) 활용해 '{base_exp_2}'의 반복 병목을 해소하고, "
                        f"예외 처리·검증 체계를 구축해 {company} {position} 직무에 즉시 기여 가능한 운영 안정성 확보."
                    ),
                }
            )

        # 3) 협업/비즈니스 임팩트 불릿 (원문 3번 하이라이트가 있을 때만 생성)
        if len(resume_highlights) >= 3:
            base_exp_3 = resume_highlights[2]
            bullets.append(
                {
                    "focus": "비즈니스 임팩트 · 협업",
                    "original_hint": base_exp_3,
                    "rewritten": (
                        f"[의사결정 기여] '{base_exp_3}' 경험을 바탕으로 요구사항을 핵심 KPI로 구조화하고 "
                        f"실무자 피드백을 반영해 반복 개선 사이클을 정착."
                    ),
                }
            )

    # 4) 누락 고우선순위 키워드 보완 가이드 (허위 기재 금지, 작성 가이드로 명시)
    priority_missing = (missing_required + missing_preferred)[:3]
    if priority_missing:
        missing_str = ", ".join(priority_missing)
        bullets.append(
            {
                "focus": "작성 가이드 / 핵심 키워드 보완",
                "original_hint": f"JD 요구 키워드: {missing_str}",
                "rewritten": (
                    f"[작성 가이드 / 키워드 보완] 기존 {primary_skills} 경험을 바탕으로 "
                    f"공고 핵심 요구 기술인 {missing_str} 관련 유사 경험·학습 내용 또는 PoC 계획을 "
                    f"사실에 근거해 보강하세요."
                ),
            }
        )

    return bullets


def _build_offline_cover_letter(
    job_norm: dict[str, str],
    role: str,
    matched_skills: list[str],
    missing_high_priority: list[str],
    resume_highlights: list[str],
) -> str:
    """JD 맞춤 한국어 커버레터 핵심 초안(3문단)을 생성한다."""
    company = job_norm["company"] or "귀사"
    position = job_norm["position"] or f"{role} 포지션"
    jd_focus = _extract_jd_focus_phrase(job_norm)

    matched_text = ", ".join(matched_skills[:4]) if matched_skills else "문제 해결 및 실행 역량"
    p1 = (
        f"안녕하세요. {company}의 {position} 포지션에 지원하는 지원자입니다. "
        f"공고에서 강조한 '{jd_focus}' 과제에 깊은 공감을 느꼈으며, "
        f"그동안 {matched_text} 역량을 실무에 적용해 문제를 구조적으로 해결해 온 경험을 바탕으로 "
        f"팀의 핵심 목표 달성에 기여하고자 지원했습니다."
    )
    if resume_highlights:
        p2 = (
            f"대표적으로 '{resume_highlights[0]}' 프로젝트를 수행하며 요구사항 정의부터 구현·검증까지 "
            f"엔드투엔드로 책임진 경험이 있습니다. 단순히 기능을 구현하는 데 그치지 않고 "
            f"재현 가능한 품질 기준과 자동화 흐름을 정립해 협업 효율을 높여 왔습니다."
        )
    else:
        p2 = (
            "[작성 가이드 / 플레이스홀더] 본인의 대표 프로젝트 1건과 "
            f"{matched_text} 활용 과정, 그리고 전/후 정량 성과(%·시간·비용)를 2~3문장으로 보강하세요."
        )
    if missing_high_priority:
        gap_text = ", ".join(missing_high_priority[:3])
        p3 = (
            f"입사 후에는 보유한 {matched_text} 강점을 빠르게 현업에 접목하는 한편, "
            f"공고에서 요구하는 {gap_text} 영역 역시 기존 유사 기술 경험을 기반으로 "
            f"집중적으로 보완해 초기 온보딩 기간을 최소화하고 실질적인 성과로 보답하겠습니다."
        )
    else:
        p3 = (
            f"공고의 핵심 요구 역량과 높은 정렬도를 바탕으로 입사 초기부터 빠르게 온보딩하여 "
            f"{company}의 제품 경쟁력과 팀 생산성 향상에 실질적으로 기여하겠습니다."
        )

    return "\n\n".join([p1, p2, p3])


def _build_keyword_tips(
    missing_required: list[str],
    missing_preferred: list[str],
    matched_skills: list[str],
) -> list[str]:
    tips: list[str] = []
    if missing_required:
        tips.append(
            f"필수/주요업무 누락 키워드({', '.join(missing_required[:4])})는 경력기술서 상단 요약이나 "
            f"관련 프로젝트의 기술 스택/학습 기록에 구체적 맥락과 함께 반영하세요."
        )
    if missing_preferred:
        tips.append(
            f"우대 키워드({', '.join(missing_preferred[:4])}) 중 유사 도구나 개념 경험이 있다면 "
            f"비교·확장 가능성 관점으로 한 줄씩 보강하면 서류 통과율을 높일 수 있습니다."
        )
    if matched_skills:
        tips.append(
            f"이미 일치하는 핵심 강점({', '.join(matched_skills[:4])})은 '사용함' 대신 "
            f"'전/후 수치 변화(%, 시간, 비용)'를 붙여 첫 두 불릿에 전면 배치하세요."
        )
    if not tips:
        tips.append("이력서 각 프로젝트 불릿을 [상황 → 행동 → 정량 성과] 구조로 다듬고 직무 핵심 키워드를 자연스럽게 포함하세요.")
    return tips


def _format_tailored_markdown(result: dict[str, Any]) -> str:
    lines: list[str] = [
        f"# 맞춤 이력서 코칭 리포트 — {result['company']} · {result['position']}",
        "",
        f"- **직군 분류:** {result['role']}",
        f"- **현재 적합도:** {result['match_score']}점",
        f"- **분석 엔진:** {'Gemini AI' if result['source'] == 'gemini' else '오프라인 규칙 기반 ($0)'}",
        f"- **일치 핵심 스킬:** {', '.join(result['matched_skills']) or '없음'}",
        f"- **누락 고우선순위 키워드:** {', '.join(result['missing_high_priority_keywords']) or '없음'}",
        "",
        "## 1. 맞춤 경력기술서 불릿 리라이트",
    ]
    for item in result["rewritten_bullets"]:
        lines.append(f"- **[{item['focus']}]** {item['rewritten']}")
    lines.extend(
        [
            "",
            "## 2. 맞춤 커버레터 초안",
            result["cover_letter_draft"],
            "",
            "## 3. 키워드 반영 전략",
        ]
    )
    for tip in result["keyword_integration_tips"]:
        lines.append(f"- {tip}")
    lines.append("")
    return "\n".join(lines)


def _parse_gemini_tailor_json(raw_text: str) -> dict[str, Any] | None:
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

    raw_bullets = data.get("rewritten_bullets")
    bullets: list[dict[str, str]] = []
    if isinstance(raw_bullets, list):
        for item in raw_bullets:
            if isinstance(item, dict) and str(item.get("rewritten") or "").strip():
                bullets.append(
                    {
                        "focus": str(item.get("focus") or "핵심 경력").strip(),
                        "original_hint": str(item.get("original_hint") or "").strip(),
                        "rewritten": str(item["rewritten"]).strip(),
                    }
                )
            elif isinstance(item, str) and item.strip():
                bullets.append(
                    {"focus": "맞춤 불릿", "original_hint": "", "rewritten": item.strip()}
                )

    cover_letter = str(data.get("cover_letter_draft") or "").strip()
    raw_tips = data.get("keyword_integration_tips")
    tips = (
        [str(t).strip() for t in raw_tips if str(t).strip()]
        if isinstance(raw_tips, list)
        else []
    )
    if not bullets and not cover_letter:
        return None

    return {
        "rewritten_bullets": bullets[:5],
        "cover_letter_draft": cover_letter,
        "keyword_integration_tips": tips[:5],
    }


def _build_tailor_gemini_prompt(
    resume_text: str,
    job_norm: dict[str, str],
    matched_skills: list[str],
    missing_high_priority: list[str],
) -> str:
    return f"""아래 지원자 이력서와 채용 공고(JD)를 비교해 한국어 경력기술서 불릿 리라이트와 커버레터 초안을 JSON으로만 반환하세요.
허위 경력을 지어내지 말고, 누락된 키워드는 유사 경험 연계나 학습 계획으로 정직하게 프레이밍하세요.
설명이나 코드블록 없이 순수 JSON 객체 하나만 출력하세요.

필수 JSON 스키마:
{{
  "rewritten_bullets": [
    {{"focus": "핵심 초점(예: 직무 정렬)", "original_hint": "원문 근거", "rewritten": "STAR·성과 중심 리라이트 불릿"}}
  ],
  "cover_letter_draft": "3문단 이내 한국어 커버레터 초안",
  "keyword_integration_tips": ["키워드 반영 팁 1", "키워드 반영 팁 2"]
}}

[일치 스킬] {", ".join(matched_skills) or "없음"}
[누락 고우선순위 키워드] {", ".join(missing_high_priority) or "없음"}

[지원자 이력서]
{resume_text[:3500]}

[채용 공고]
회사명: {job_norm['company']}
포지션: {job_norm['position']}
주요업무: {job_norm['responsibilities'][:1200]}
자격요건: {job_norm['requirements'][:1200]}
우대사항: {job_norm['preferred'][:800]}"""


def tailor_resume_for_job(
    resume_text: str,
    job_post: dict[str, Any] | Any,
    *,
    use_gemini: bool = False,
    api_key: str | None = None,
    model: str = "gemini-2.0-flash",
    client: Any = None,
) -> dict[str, Any]:
    """대상 JD와 이력서를 비교해 맞춤 불릿 리라이트 및 커버레터 초안을 생성한다."""
    resume = (resume_text or "").strip()
    job_norm = _normalize_job_post(job_post)
    company = job_norm["company"] or "(회사 미상)"
    position = job_norm["position"] or "(포지션 미상)"
    role = classify_role(position, job_norm["responsibilities"])

    match_res = score_job_rule_based(resume, job_norm)
    resume_skills = extract_skills(resume)
    resume_skill_keys = {s.casefold() for s in resume_skills}

    required_text = " ".join(
        [job_norm["position"], job_norm["responsibilities"], job_norm["requirements"]]
    )
    preferred_text = job_norm["preferred"]

    req_skills = extract_skills(required_text)
    pref_skills = extract_skills(preferred_text)

    missing_required = _dedup_preserve_order(
        [s for s in req_skills if s.casefold() not in resume_skill_keys]
    )
    missing_preferred = _dedup_preserve_order(
        [
            s
            for s in pref_skills
            if s.casefold() not in resume_skill_keys
            and s.casefold() not in {m.casefold() for m in missing_required}
        ]
    )
    missing_high_priority = _dedup_preserve_order(
        missing_required + missing_preferred + list(match_res.missing_skills)
    )
    matched_skills = _dedup_preserve_order(list(match_res.matched_skills))

    resume_highlights = _extract_resume_highlights(resume)
    rewritten_bullets = _build_offline_tailored_bullets(
        job_norm,
        resume_highlights,
        matched_skills,
        missing_required,
        missing_preferred,
    )
    cover_letter_draft = _build_offline_cover_letter(
        job_norm,
        role,
        matched_skills,
        missing_high_priority,
        resume_highlights,
    )
    keyword_tips = _build_keyword_tips(missing_required, missing_preferred, matched_skills)
    source = "rule"

    if use_gemini and resume and any(job_norm.values()):
        resolved_key = api_key if api_key is not None else config.GEMINI_API_KEY
        if client is not None or resolved_key:
            try:
                active_client = client
                if active_client is None:
                    from google import genai  # 지연 임포트

                    active_client = genai.Client(api_key=resolved_key)
                prompt = _build_tailor_gemini_prompt(
                    resume, job_norm, matched_skills, missing_high_priority
                )
                response = active_client.models.generate_content(model=model, contents=prompt)
                parsed = _parse_gemini_tailor_json(getattr(response, "text", ""))
                if parsed:
                    if parsed["rewritten_bullets"]:
                        rewritten_bullets = parsed["rewritten_bullets"]
                    if parsed["cover_letter_draft"]:
                        cover_letter_draft = parsed["cover_letter_draft"]
                    if parsed["keyword_integration_tips"]:
                        keyword_tips = parsed["keyword_integration_tips"]
                    source = "gemini"
            except Exception:
                pass

    result: dict[str, Any] = {
        "company": company,
        "position": position,
        "role": role,
        "match_score": match_res.score,
        "matched_skills": matched_skills,
        "missing_required_keywords": missing_required,
        "missing_preferred_keywords": missing_preferred,
        "missing_high_priority_keywords": missing_high_priority,
        "rewritten_bullets": rewritten_bullets,
        "tailored_bullets": [b["rewritten"] for b in rewritten_bullets],
        "cover_letter_draft": cover_letter_draft,
        "keyword_integration_tips": keyword_tips,
        "source": source,
    }
    result["markdown_output"] = _format_tailored_markdown(result)
    return result


# ---------------------------------------------------------------------------
# 이력서 버전 A/B 합격률 트래커
# ---------------------------------------------------------------------------
def _normalize_application_status(raw_status: Any) -> str:
    cleaned = re.sub(r"\s+", "", str(raw_status or "").strip()).casefold()
    if not cleaned:
        return "unapplied"
    if cleaned in _STATUS_NORMALIZE_MAP:
        return _STATUS_NORMALIZE_MAP[cleaned]

    # 부정(탈락/불합격) 판정을 긍정(합격/최종) 부분 문자열 매칭보다 먼저 수행
    is_negative = any(tok in cleaned for tok in ("불합격", "탈락", "fail", "reject"))
    if is_negative:
        if "최종" in cleaned or "final" in cleaned:
            return "final_fail"
        if "면접" in cleaned or "interview" in cleaned:
            return "interview_fail"
        return "rejected"

    if "최종" in cleaned:
        return "final_pass"
    if "면접" in cleaned:
        return "interview"
    if "서류" in cleaned and ("합격" in cleaned or "통과" in cleaned):
        return "document_pass"
    if "합격" in cleaned:
        return "final_pass"
    if "지원" in cleaned:
        return "applied"
    return "unapplied"


def _extract_resume_version(record: dict[str, Any]) -> str:
    for key in ("resume_version", "이력서버전", "이력서 버전", "version", "버전"):
        val = record.get(key)
        if val is not None and str(val).strip():
            return str(val).strip()
    return "미지정"


def _pct(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    return round((numerator / denominator) * 100.0, 1)


def compute_resume_ab_pass_rates(
    applications: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    """이력서 버전(`v1`, `v2` 등)별 서류 통과율·면접 진입률·최종 합격률을 집계한다.

    누적 퍼널 규칙:
    - `최종합격` -> 서류 통과 + 면접 진입 + 최종 합격
    - `면접` / `면접탈락` -> 서류 통과 + 면접 진입
    - `서류합격` -> 서류 통과
    - `불합격` / `서류탈락` -> 탈락 (분모 포함)
    - `지원완료` -> 지원 완료 (분모 포함, 결과 대기)
    - `관심` / `보류` / `마감` -> 미지원으로 분모에서 제외
    """
    records = applications or []
    buckets: dict[str, dict[str, Any]] = {}

    for rec in records:
        if not isinstance(rec, dict):
            continue
        raw_status = rec.get("status")
        if raw_status is None:
            raw_status = rec.get("상태")
        norm_status = _normalize_application_status(raw_status)
        if norm_status == "unapplied":
            continue

        version = _extract_resume_version(rec)
        bucket = buckets.setdefault(
            version,
            {
                "version": version,
                "total_applied": 0,
                "document_pass_count": 0,
                "interview_count": 0,
                "final_pass_count": 0,
                "rejected_count": 0,
                "pending_count": 0,
                "status_breakdown": {
                    "지원완료": 0,
                    "서류합격": 0,
                    "면접": 0,
                    "최종합격": 0,
                    "불합격": 0,
                },
            },
        )
        bucket["total_applied"] += 1

        if norm_status == "final_pass":
            bucket["document_pass_count"] += 1
            bucket["interview_count"] += 1
            bucket["final_pass_count"] += 1
            bucket["status_breakdown"]["최종합격"] += 1
        elif norm_status == "final_fail":
            bucket["document_pass_count"] += 1
            bucket["interview_count"] += 1
            bucket["rejected_count"] += 1
            bucket["status_breakdown"]["불합격"] += 1
        elif norm_status == "interview":
            bucket["document_pass_count"] += 1
            bucket["interview_count"] += 1
            bucket["status_breakdown"]["면접"] += 1
        elif norm_status == "interview_fail":
            bucket["document_pass_count"] += 1
            bucket["interview_count"] += 1
            bucket["rejected_count"] += 1
            bucket["status_breakdown"]["불합격"] += 1
        elif norm_status == "document_pass":
            bucket["document_pass_count"] += 1
            bucket["status_breakdown"]["서류합격"] += 1
        elif norm_status == "rejected":
            bucket["rejected_count"] += 1
            bucket["status_breakdown"]["불합격"] += 1
        else:  # applied (결과 대기)
            bucket["pending_count"] += 1
            bucket["status_breakdown"]["지원완료"] += 1

    version_stats: list[dict[str, Any]] = []
    for bucket in buckets.values():
        total = bucket["total_applied"]
        version_stats.append(
            {
                **bucket,
                "document_pass_rate": _pct(bucket["document_pass_count"], total),
                "interview_rate": _pct(bucket["interview_count"], total),
                "final_pass_rate": _pct(bucket["final_pass_count"], total),
                "rejection_rate": _pct(bucket["rejected_count"], total),
            }
        )

    version_stats.sort(
        key=lambda x: (
            -x["document_pass_rate"],
            -x["final_pass_rate"],
            -x["total_applied"],
            x["version"],
        )
    )

    total_apps = sum(v["total_applied"] for v in version_stats)
    total_doc_pass = sum(v["document_pass_count"] for v in version_stats)
    total_interview = sum(v["interview_count"] for v in version_stats)
    total_final = sum(v["final_pass_count"] for v in version_stats)

    best_version = version_stats[0]["version"] if version_stats else None

    if not version_stats:
        insight = "집계할 지원 이력이 없습니다. 이력서 버전과 진행 상태를 입력해 A/B 성과를 추적해보세요."
    elif len(version_stats) == 1:
        only = version_stats[0]
        insight = (
            f"현재 '{only['version']}' 단일 버전({only['total_applied']}건)의 서류 통과율은 "
            f"{only['document_pass_rate']}%입니다. 두 번째 버전을 추가하면 A/B 성과 비교가 가능합니다."
        )
    else:
        top = version_stats[0]
        runner = version_stats[1]
        gap = round(top["document_pass_rate"] - runner["document_pass_rate"], 1)
        if gap > 0:
            insight = (
                f"'{top['version']}' 버전의 서류 통과율({top['document_pass_rate']}%, {top['total_applied']}건)이 "
                f"'{runner['version']}'({runner['document_pass_rate']}%, {runner['total_applied']}건) 대비 "
                f"+{gap}%p 높습니다."
            )
        else:
            insight = (
                f"'{top['version']}'과 '{runner['version']}'의 서류 통과율이 "
                f"{top['document_pass_rate']}%로 동일합니다. 면접 진입률({top['interview_rate']}% vs "
                f"{runner['interview_rate']}%)을 함께 비교해보세요."
            )
        if min(top["total_applied"], runner["total_applied"]) < 5:
            insight += " (표본이 5건 미만인 버전이 있어 추가 지원 데이터 누적 시 신뢰도가 높아집니다.)"

    return {
        "versions": version_stats,
        "best_version": best_version,
        "total_applications": total_apps,
        "overall_document_pass_rate": _pct(total_doc_pass, total_apps),
        "overall_interview_rate": _pct(total_interview, total_apps),
        "overall_final_pass_rate": _pct(total_final, total_apps),
        "insight": insight,
    }
