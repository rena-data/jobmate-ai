"""이력서/프로필 기반 채용 공고 매칭 및 적합도 평가 모듈.

두 가지 모드를 제공한다:
1. 오프라인 규칙 기반 스코어링 (기본값, $0, API 키 불필요, 결정적 결과)
2. 선택적 Gemini 구조화 분석 (`use_gemini=True`) — JSON 파싱 실패나 API 오류 시
   규칙 기반 결과로 안전하게 폴백한다.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

import config
from classify import classify_role

_EN_LEFT = r"(?<![A-Za-z0-9_])"
_EN_RIGHT = r"(?![A-Za-z0-9_])"


def _en(pattern: str) -> str:
    """영문 스킬 패턴에 ASCII 식별자 경계 lookaround 적용 (한국어 조사 결합 허용)."""
    return rf"{_EN_LEFT}{pattern}{_EN_RIGHT}"


# (정규화 스킬명, 매칭 정규식 리스트) — 카탈로그 순서 유지
SKILL_PATTERNS: list[tuple[str, list[str]]] = [
    # 프로그래밍 언어
    ("Python", [_en(r"python"), r"파이썬"]),
    ("SQL", [_en(r"sql"), _en(r"postgresql"), _en(r"mysql"), _en(r"sqlite")]),
    ("TypeScript", [_en(r"typescript"), _en(r"ts")]),
    ("JavaScript", [_en(r"javascript"), _en(r"js")]),
    ("Java", [_en(r"java")]),
    ("Kotlin", [_en(r"kotlin")]),
    ("Go", [_en(r"golang"), _en(r"go\s+언어")]),
    ("C++", [r"c\+\+"]),
    ("R", [_en(r"r\s*언어"), _en(r"rstudio")]),
    ("Swift", [_en(r"swift")]),
    # AI / ML / LLM
    ("LLM", [_en(r"llm"), _en(r"llms"), r"거대\s*언어\s*모델", r"생성형\s*ai", r"generative\s*ai"]),
    ("RAG", [_en(r"rag"), r"검색\s*증강\s*생성"]),
    ("Prompt Engineering", [r"prompt\s*engineer", r"프롬프트\s*엔지니어", r"프롬프트\s*설계", r"프롬프트"]),
    ("LangChain", [_en(r"langchain"), _en(r"langgraph")]),
    ("PyTorch", [_en(r"pytorch")]),
    ("TensorFlow", [_en(r"tensorflow")]),
    ("Scikit-learn", [r"scikit[\s-]?learn", _en(r"sklearn")]),
    ("Machine Learning", [r"machine\s*learning", r"머신\s*러닝", _en(r"ml")]),
    ("Deep Learning", [r"deep\s*learning", r"딥\s*러닝"]),
    ("NLP", [_en(r"nlp"), r"자연어\s*처리"]),
    ("Computer Vision", [r"computer\s*vision", r"컴퓨터\s*비전", _en(r"cv")]),
    ("MLOps", [_en(r"mlops")]),
    ("OpenAI API", [_en(r"openai"), rf"{_EN_LEFT}gpt[\s-]?\d"]),
    ("Gemini API", [_en(r"gemini")]),
    ("Hugging Face", [r"hugging\s*face", _en(r"transformers")]),
    # 데이터 / 분석
    ("Pandas", [_en(r"pandas")]),
    ("Spark", [_en(r"spark"), _en(r"pyspark")]),
    ("Airflow", [_en(r"airflow")]),
    ("dbt", [_en(r"dbt")]),
    ("BigQuery", [_en(r"bigquery"), r"빅쿼리"]),
    ("Snowflake", [_en(r"snowflake")]),
    ("Tableau", [_en(r"tableau"), r"태블로"]),
    ("Power BI", [r"power\s*bi"]),
    ("Looker", [_en(r"looker")]),
    ("Data Analysis", [r"data\s*analy", r"데이터\s*분석"]),
    ("A/B Testing", [r"a/b\s*test", r"ab\s*test", r"a/b\s*테스트"]),
    ("ETL", [_en(r"etl"), _en(r"elt"), r"데이터\s*파이프라인"]),
    ("Kafka", [_en(r"kafka")]),
    # 백엔드 / 프론트엔드 / 앱
    ("FastAPI", [_en(r"fastapi")]),
    ("Django", [_en(r"django")]),
    ("Flask", [_en(r"flask")]),
    ("Spring", [_en(r"spring"), r"spring\s*boot"]),
    ("Node.js", [r"node\.?js"]),
    ("React", [_en(r"react")]),
    ("Next.js", [r"next\.?js"]),
    ("Vue", [_en(r"vue\.?js"), _en(r"vue")]),
    ("REST API", [r"rest\s*api", _en(r"restful")]),
    ("GraphQL", [_en(r"graphql")]),
    ("PostgreSQL", [_en(r"postgresql"), _en(r"postgres")]),
    ("MySQL", [_en(r"mysql")]),
    ("Redis", [_en(r"redis")]),
    ("MongoDB", [_en(r"mongodb")]),
    ("Streamlit", [_en(r"streamlit")]),
    # 인프라 / DevOps
    ("Docker", [_en(r"docker"), r"도커"]),
    ("Kubernetes", [_en(r"kubernetes"), _en(r"k8s"), r"쿠버네티스"]),
    ("AWS", [_en(r"aws"), r"amazon\s*web\s*services"]),
    ("GCP", [_en(r"gcp"), r"google\s*cloud"]),
    ("Azure", [_en(r"azure")]),
    ("Terraform", [_en(r"terraform")]),
    ("CI/CD", [r"ci/cd", r"github\s*actions", _en(r"jenkins")]),
    ("Git", [_en(r"git"), _en(r"github")]),
    ("Linux", [_en(r"linux"), r"리눅스"]),
    # 기획 / 협업 / 자동화
    ("Product Management", [r"product\s*manage", r"프로덕트\s*매니", r"서비스\s*기획", _en(r"prd")]),
    ("AX/Automation", [_en(r"ax"), r"업무\s*자동화", r"워크플로우\s*자동화", _en(r"n8n"), _en(r"zapier")]),
    ("Figma", [_en(r"figma"), r"피그마"]),
    ("Jira", [_en(r"jira")]),
    ("Notion", [_en(r"notion")]),
    ("Agile", [_en(r"agile"), r"애자일", _en(r"scrum"), r"스크럼"]),
]

_STOPWORDS = {
    "the", "and", "for", "with", "from", "that", "this", "have", "will", "are", "you",
    "our", "your", "work", "team", "experience", "using", "based", "including",
    "및", "등", "대한", "통해", "기반", "관련", "경험", "업무", "우대", "자격", "요건",
    "필수", "이상", "보유", "활용", "가능", "이해", "능력", "협업", "개발", "운영",
}


@dataclass
class MatchResult:
    """이력서 ↔ 채용 공고 매칭 결과."""

    score: int
    summary_3lines: list[str] = field(default_factory=list)
    matched_skills: list[str] = field(default_factory=list)
    missing_skills: list[str] = field(default_factory=list)
    fit_reason: str = ""
    source: str = "rule"  # "rule" | "gemini"

    def to_dict(self) -> dict[str, Any]:
        return {
            "score": self.score,
            "summary_3lines": list(self.summary_3lines),
            "matched_skills": list(self.matched_skills),
            "missing_skills": list(self.missing_skills),
            "fit_reason": self.fit_reason,
            "source": self.source,
        }


def _normalize_job_post(job_post: Any) -> dict[str, str]:
    """dict(영문/한글 시트 키) 또는 JobPost 객체를 표준 영문 키 dict로 정규화."""
    if job_post is None:
        return {
            "company": "",
            "company_type": "",
            "company_description": "",
            "position": "",
            "responsibilities": "",
            "requirements": "",
            "preferred": "",
        }

    if isinstance(job_post, dict):
        def _pick(*keys: str) -> str:
            for k in keys:
                val = job_post.get(k)
                if val is not None and str(val).strip():
                    return str(val).strip()
            return ""

        return {
            "company": _pick("company", "회사명"),
            "company_type": _pick("company_type", "업종"),
            "company_description": _pick("company_description", "회사설명"),
            "position": _pick("position", "포지션"),
            "responsibilities": _pick("responsibilities", "주요업무"),
            "requirements": _pick("requirements", "자격요건"),
            "preferred": _pick("preferred", "우대사항"),
        }

    # JobPost dataclass 또는 유사 객체
    return {
        "company": str(getattr(job_post, "company", "") or "").strip(),
        "company_type": str(getattr(job_post, "company_type", "") or "").strip(),
        "company_description": str(getattr(job_post, "company_description", "") or "").strip(),
        "position": str(getattr(job_post, "position", "") or "").strip(),
        "responsibilities": str(getattr(job_post, "responsibilities", "") or "").strip(),
        "requirements": str(getattr(job_post, "requirements", "") or "").strip(),
        "preferred": str(getattr(job_post, "preferred", "") or "").strip(),
    }


def extract_skills(text: str) -> list[str]:
    """텍스트에서 정규화된 스킬 키워드 목록을 추출 (중복 제거, 카탈로그 순)."""
    if not text or not text.strip():
        return []

    found: list[str] = []
    for canonical, patterns in SKILL_PATTERNS:
        for pat in patterns:
            if re.search(pat, text, re.IGNORECASE):
                found.append(canonical)
                break
    return found


def _tokenize_fallback(text: str) -> set[str]:
    """스킬 카탈로그 매칭이 없는 일반 공고용 토큰 추출."""
    tokens = re.findall(r"[a-zA-Z0-9+#/]{2,}|[가-힣]{2,}", (text or "").lower())
    return {t for t in tokens if t not in _STOPWORDS}


def _clamp_score(value: int | float) -> int:
    return max(0, min(100, int(round(value))))


def score_job_rule_based(resume_text: str, job_post: Any) -> MatchResult:
    """오프라인 규칙 기반 이력서 ↔ 공고 매칭 점수 계산 (0..100)."""
    resume = (resume_text or "").strip()
    job = _normalize_job_post(job_post)

    core_text = "\n".join(
        part for part in (job["position"], job["responsibilities"], job["requirements"]) if part
    )
    preferred_text = job["preferred"]
    full_job_text = "\n".join(
        part for part in (
            job["company"], job["company_type"], job["company_description"],
            core_text, preferred_text,
        )
        if part
    )

    if not resume or not full_job_text:
        missing = extract_skills(full_job_text) if full_job_text else []
        reason = "이력서 또는 채용 공고 내용이 비어 있어 적합도를 산출할 수 없습니다."
        return MatchResult(
            score=0,
            summary_3lines=[
                f"대상 공고: {job['company'] or '미상'} - {job['position'] or '포지션 미상'}",
                "입력 데이터(이력서 또는 공고 본문)가 부족해 키워드 매칭을 수행하지 못했습니다.",
                "이력서와 공고 내용을 입력한 뒤 다시 평가해주세요.",
            ],
            matched_skills=[],
            missing_skills=missing,
            fit_reason=reason,
            source="rule",
        )

    resume_skills = set(extract_skills(resume))
    core_skills = extract_skills(core_text)
    pref_skills = [s for s in extract_skills(preferred_text) if s not in core_skills]
    all_job_skills = core_skills + pref_skills

    matched = [s for s in all_job_skills if s in resume_skills]
    missing = [s for s in all_job_skills if s not in resume_skills]

    # 직군 일치 보너스 (최대 10점)
    job_role = classify_role(job["position"], job["responsibilities"])
    resume_role = classify_role(resume)
    role_aligned = job_role != "기타" and job_role == resume_role
    role_bonus = 10.0 if role_aligned else 0.0

    if all_job_skills:
        # 필수/주요업무 스킬 가중치 1.0, 우대 스킬 가중치 0.5
        total_weight = len(core_skills) * 1.0 + len(pref_skills) * 0.5
        matched_weight = (
            sum(1.0 for s in core_skills if s in resume_skills)
            + sum(0.5 for s in pref_skills if s in resume_skills)
        )
        ratio = matched_weight / total_weight if total_weight > 0 else 0.0
        # 스킬 매칭만으로 최대 90점 + 직군 일치 시 최대 100점
        score = _clamp_score(ratio * 90.0 + role_bonus)
    else:
        # 기술 키워드가 없는 일반 공고: 토큰 겹침 폴백
        r_tokens = _tokenize_fallback(resume)
        j_tokens = _tokenize_fallback(core_text or full_job_text)
        overlap = len(r_tokens & j_tokens)
        ratio = overlap / len(j_tokens) if j_tokens else 0.0
        score = _clamp_score(min(1.0, ratio * 2.5) * 85.0 + role_bonus)

    company_label = job["company"] or "해당 기업"
    position_label = job["position"] or "채용 포지션"
    line1 = f"{company_label}의 {position_label} 포지션 (추정 직군: {job_role})."

    if all_job_skills:
        matched_preview = ", ".join(matched[:5]) if matched else "직접 일치 스킬 없음"
        missing_preview = ", ".join(missing[:5]) if missing else "핵심 누락 스킬 없음"
        line2 = f"보유 역량 일치({len(matched)}/{len(all_job_skills)}): {matched_preview}."
        line3 = (
            f"보완/확인 필요 역량: {missing_preview}."
            if missing
            else "공고에 명시된 주요 요구 역량을 전반적으로 충족합니다."
        )
        fit_reason = (
            f"공고 핵심/우대 스킬 {len(all_job_skills)}개 중 {len(matched)}개가 이력서와 일치합니다"
            f"({'직군 일치 보너스 반영' if role_aligned else '키워드 가중치 기반'})."
        )
    else:
        line2 = f"표준 기술 스킬이 감지되지 않아 공고 본문 토큰 겹침으로 평가했습니다(적합도 {score}점)."
        if score >= 60:
            line3 = "공고 본문과 이력서 간 공통 키워드 겹침이 비교적 높습니다(세부 요건 직접 확인 권장)."
        elif score >= 30:
            line3 = "공고 본문과 이력서 간 일부 공통 키워드가 확인됩니다(세부 요건 직접 확인 권장)."
        else:
            line3 = "공고 본문과 이력서 간 공통 키워드 겹침이 낮습니다(세부 요건 직접 확인 권장)."
        fit_reason = f"인식된 기술 스킬이 없어 공고 본문 토큰 겹침 기반으로 적합도({score}점)를 산출했습니다."

    return MatchResult(
        score=score,
        summary_3lines=[line1, line2, line3],
        matched_skills=matched,
        missing_skills=missing,
        fit_reason=fit_reason,
        source="rule",
    )


def parse_match_json(raw_text: str) -> dict[str, Any] | None:
    """Gemini 응답 텍스트에서 구조화된 매칭 JSON을 안전하게 파싱/검증."""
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

    raw_score = data.get("score")
    if isinstance(raw_score, bool) or not isinstance(raw_score, (int, float)):
        return None

    def _as_str_list(val: Any) -> list[str]:
        if not isinstance(val, list):
            return []
        return [str(item).strip() for item in val if str(item).strip()]

    fit_reason = data.get("fit_reason", "")
    if not isinstance(fit_reason, str):
        fit_reason = str(fit_reason)

    raw_matched = data.get("matched_skills")
    matched_skills = _as_str_list(raw_matched) if isinstance(raw_matched, list) else None

    return {
        "score": _clamp_score(raw_score),
        "summary_3lines": _as_str_list(data.get("summary_3lines"))[:3],
        "matched_skills": matched_skills,
        "missing_skills": _as_str_list(data.get("missing_skills")),
        "fit_reason": fit_reason.strip(),
    }


def _build_gemini_prompt(resume_text: str, job: dict[str, str]) -> str:
    return f"""아래 지원자 이력서와 채용 공고를 비교해 적합도를 JSON으로만 출력하세요.
설명이나 코드블록 마크업 없이 순수 JSON 객체 하나만 반환하세요.

필수 JSON 스키마:
{{
  "score": 0에서 100 사이의 정수,
  "summary_3lines": ["핵심 요약 1줄", "핵심 요약 2줄", "핵심 요약 3줄"],
  "matched_skills": ["이력서와 공고 모두에 있는 핵심 역량/스킬"],
  "missing_skills": ["공고에서 요구하지만 이력서에 부족한 역량/스킬"],
  "fit_reason": "점수 산정 근거를 한국어 1~2문장으로 설명"
}}

[지원자 이력서]
{resume_text[:4000]}

[채용 공고]
회사명: {job['company']}
업종: {job['company_type']}
포지션: {job['position']}
주요업무: {job['responsibilities'][:1500]}
자격요건: {job['requirements'][:1500]}
우대사항: {job['preferred'][:1000]}"""


def match_job(
    resume_text: str,
    job_post: Any,
    *,
    use_gemini: bool = False,
    api_key: str | None = None,
    model: str = "gemini-2.0-flash",
    client: Any = None,
) -> MatchResult:
    """이력서와 채용 공고의 적합도를 분석한다.

    기본값(`use_gemini=False`)은 오프라인 규칙 기반 스코어링을 즉시 반환한다.
    `use_gemini=True`일 때 API 키(또는 주입된 client)가 있으면 Gemini 구조화 분석을 시도하고,
    오류나 잘못된 JSON 응답 시 규칙 기반 결과로 안전하게 폴백한다.
    """
    rule_result = score_job_rule_based(resume_text, job_post)

    if not use_gemini:
        return rule_result

    resume = (resume_text or "").strip()
    job = _normalize_job_post(job_post)
    if not resume or not any(job.values()):
        return rule_result

    resolved_key = api_key if api_key is not None else config.GEMINI_API_KEY
    if client is None and not resolved_key:
        return rule_result

    try:
        if client is None:
            from google import genai  # 지연 임포트: 오프라인/경량 환경 호환

            client = genai.Client(api_key=resolved_key)

        prompt = _build_gemini_prompt(resume, job)
        response = client.models.generate_content(model=model, contents=prompt)
        parsed = parse_match_json(getattr(response, "text", ""))
        if parsed is None:
            return rule_result

        matched_skills = (
            parsed["matched_skills"]
            if isinstance(parsed.get("matched_skills"), list)
            else rule_result.matched_skills
        )
        return MatchResult(
            score=parsed["score"],
            summary_3lines=parsed["summary_3lines"] or rule_result.summary_3lines,
            matched_skills=matched_skills,
            missing_skills=parsed["missing_skills"],
            fit_reason=parsed["fit_reason"] or rule_result.fit_reason,
            source="gemini",
        )
    except Exception:
        return rule_result


def rank_jobs(
    resume_text: str,
    jobs: list[Any],
    *,
    use_gemini: bool = False,
    top_k: int | None = None,
    api_key: str | None = None,
    model: str = "gemini-2.0-flash",
    client: Any = None,
) -> list[tuple[Any, MatchResult]]:
    """여러 공고를 이력서 적합도 점수 내림차순으로 정렬해 반환한다."""
    scored = [
        (
            job,
            match_job(
                resume_text,
                job,
                use_gemini=use_gemini,
                api_key=api_key,
                model=model,
                client=client,
            ),
        )
        for job in jobs
    ]
    scored.sort(key=lambda item: item[1].score, reverse=True)
    if top_k is not None:
        return scored[: max(0, top_k)]
    return scored
