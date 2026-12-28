"""붙여넣기 채용 공고 텍스트 오프라인 파서.

로켓펀치·점핏 등 WAF/봇 차단 또는 로그인이 필요한 사이트의 공고 본문을
사용자가 직접 복사·붙여넣기했을 때, 외부 네트워크나 LLM 호출 없이
JobPost / pending_post 구조로 파싱한다.
"""

from __future__ import annotations

from datetime import date
import re
from urllib.parse import urlparse

from parsers.base import DeadlineType, canonicalize_url, parse_deadline

MIN_TEXT_LENGTH = 10

_PLATFORM_DOMAINS: tuple[tuple[str, str], ...] = (
    ("rocketpunch.com", "로켓펀치"),
    ("jumpit.saramin.co.kr", "점핏"),
    ("jumpit.co.kr", "점핏"),
    ("wanted.co.kr", "원티드"),
    ("saramin.co.kr", "사람인"),
    ("jobkorea.co.kr", "잡코리아"),
    ("groupby.kr", "그룹바이"),
    ("linkedin.com", "링크드인"),
    ("rememberapp.co.kr", "리멤버"),
    ("programmers.co.kr", "프로그래머스"),
    ("rallit.com", "랠릿"),
    ("greetinghr.com", "그리팅"),
    ("ninehire.site", "나인하이어"),
)

# 섹션 헤더 매칭 규칙 (정규화된 헤더 텍스트 기준)
_SECTION_ALIASES: dict[str, tuple[str, ...]] = {
    "responsibilities": (
        "주요업무",
        "주요 업무",
        "담당업무",
        "담당 업무",
        "업무내용",
        "업무 내용",
        "하는 일",
        "하실 일",
        "이런 일을 해요",
        "이런 업무를 해요",
        "주요 역할",
        "업무 소개",
        "responsibilities",
        "key responsibilities",
        "what you will do",
        "what you'll do",
        "role & responsibilities",
        "job description",
        "duties",
        "your role",
    ),
    "requirements": (
        "자격요건",
        "자격 요건",
        "지원자격",
        "지원 자격",
        "필수요건",
        "필수 요건",
        "필수조건",
        "필수 조건",
        "필수 역량",
        "필수 사항",
        "요구 역량",
        "이런 분을 찾아요",
        "이런 분과 함께하고 싶어요",
        "requirements",
        "qualifications",
        "minimum qualifications",
        "basic qualifications",
        "required skills",
        "what we are looking for",
        "who you are",
        "must have",
        "must-have",
    ),
    "preferred": (
        "우대사항",
        "우대 사항",
        "우대조건",
        "우대 조건",
        "우대역량",
        "우대 역량",
        "이런 분이면 더 좋아요",
        "가산점",
        "플러스 요인",
        "선호 조건",
        "preferred",
        "preferred qualifications",
        "preferred skills",
        "nice to have",
        "nice-to-have",
        "bonus points",
        "good to have",
    ),
    "company_description": (
        "회사소개",
        "회사 소개",
        "기업소개",
        "기업 소개",
        "팀 소개",
        "조직 소개",
        "서비스 소개",
        "포지션 소개",
        "about us",
        "about the company",
        "company overview",
        "who we are",
        "about the team",
    ),
    "_other": (
        "혜택 및 복지",
        "복지 및 혜택",
        "복지",
        "근무조건",
        "근무 조건",
        "근무환경",
        "근무 환경",
        "채용절차",
        "채용 절차",
        "전형절차",
        "전형 절차",
        "지원방법",
        "지원 방법",
        "근무지",
        "근무 위치",
        "유의사항",
        "기타사항",
        "기타 사항",
        "기술스택",
        "기술 스택",
        "benefits",
        "perks",
        "benefits & perks",
        "hiring process",
        "recruitment process",
        "work environment",
        "location",
        "compensation",
        "how to apply",
        "tech stack",
    ),
}

# 인라인 메타데이터 라벨 (예: "회사명: 에이아이랩", "마감일: 2026-06-30")
_INLINE_LABELS: dict[str, tuple[str, ...]] = {
    "company": ("회사명", "기업명", "회사", "company"),
    "position": ("포지션", "포지션명", "채용직무", "모집부문", "모집분야", "직무", "position", "role", "job title"),
    "company_type": ("업종", "산업군", "산업", "industry"),
    "employee_count": ("직원수", "사원수", "기업규모", "팀 규모", "employees", "company size"),
    "deadline": (
        "마감일",
        "채용기간",
        "모집기간",
        "접수기간",
        "지원마감",
        "지원기간",
        "마감",
        "deadline",
        "closing date",
        "application deadline",
    ),
}

# 빠른 조회를 위해 소문자 정규화 맵 구성
_SECTION_LOOKUP: dict[str, str] = {
    alias.lower(): section
    for section, aliases in _SECTION_ALIASES.items()
    for alias in aliases
}
_INLINE_LOOKUP: dict[str, str] = {
    alias.lower(): field
    for field, aliases in _INLINE_LABELS.items()
    for alias in aliases
}

# 헤더 휴리스틱용 직무/회사 키워드
_POSITION_KEYWORDS = re.compile(
    r"(개발자|엔지니어|매니저|디자이너|분석가|기획자|마케터|연구원|인턴|리드|아키텍트|"
    r"컨설턴트|스페셜리스트|사이언티스트|운영|총괄|담당자|채용|모집|"
    r"\b(?:engineer|developer|manager|analyst|designer|scientist|lead|architect|"
    r"specialist|consultant|intern|pm|po|ml|ai|qa|devops|backend|frontend|fullstack|data)\b)",
    re.IGNORECASE,
)
_COMPANY_KEYWORDS = re.compile(
    r"(\(주\)|주식회사|㈜|\b(?:inc\.?|corp\.?|ltd\.?|co\.?,?\s*ltd\.?|llc)\b|"
    r"랩스|랩|스튜디오|컴퍼니|코리아|네트웍스|솔루션즈|테크놀로지|벤처스)",
    re.IGNORECASE,
)

# 구분선 / 장식 제거
_DECORATION_LINE_RE = re.compile(r"^[\s\-=_*~·•▪▶◆◇■□★☆]+$")
_HEADER_PREFIX_RE = re.compile(r"^(?:#+\s*|[\[\(【<『「]\s*|[•·▪▶►▸◆◇■□★☆✅📌🔹🔸🎯💡🛠📋]\s*|\d+[.)]\s*)+")
_HEADER_SUFFIX_RE = re.compile(r"(?:\s*[\]\)】>』」]|\s*[:：])+$")

# 날짜 패턴 (기간 범위 포함)
_DATE_TOKEN_RE = re.compile(
    r"(?:\d{4}[.\-/]\d{1,2}[.\-/]\d{1,2}"
    r"|\d{4}\s*년\s*\d{1,2}\s*월\s*\d{1,2}\s*일"
    r"|\d{1,2}[./]\d{1,2})"
)
_ROLLING_RE = re.compile(r"(상시\s*채용|상시\s*모집|채용\s*시\s*마감|채용시\s*마감|수시\s*채용|영입\s*종료\s*시|상시)")
_BRACKET_COMPANY_POSITION_RE = re.compile(r"^[\[\(【]([^\]\)】]{1,40})[\]\)】]\s*(.+)$")
_BARE_DOMAIN_RE = re.compile(r"^[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}(?:/[^\s]*)?$")


def normalize_source_url(source_url: str) -> str:
    """출처 URL을 안전하게 정규화(스킴 검증 + 추적 파라미터 제거)."""
    raw = (source_url or "").strip()
    if not raw or any(ch.isspace() for ch in raw):
        return ""

    candidate = raw
    if "://" not in candidate:
        if _BARE_DOMAIN_RE.match(candidate):
            candidate = f"https://{candidate}"
        else:
            return ""

    parsed = urlparse(candidate)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        return ""

    return canonicalize_url(candidate)


def detect_source_platform(url: str) -> str:
    """URL 도메인에서 채용 플랫폼명을 추정한다."""
    normalized = normalize_source_url(url)
    if not normalized:
        return "텍스트 붙여넣기"
    host = (urlparse(normalized).netloc or "").lower()
    for domain, name in _PLATFORM_DOMAINS:
        if host == domain or host.endswith(f".{domain}"):
            return name
    return "기타"


def _normalize_heading_token(text: str) -> str:
    cleaned = _HEADER_PREFIX_RE.sub("", text.strip())
    cleaned = _HEADER_SUFFIX_RE.sub("", cleaned).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned.lower()


def _match_section_header(line: str) -> tuple[str | None, str]:
    """줄이 섹션 헤더인지 판별하고 (섹션키, 같은 줄 잔여 본문) 반환."""
    stripped = line.strip()
    if not stripped or len(stripped) > 80:
        return None, ""

    # 1) 전체 줄이 헤더인 경우 (예: "## 주요업무", "[자격요건]", "우대사항:")
    whole_key = _SECTION_LOOKUP.get(_normalize_heading_token(stripped))
    if whole_key is not None:
        return whole_key, ""

    # 2) "주요업무: 본문..." 또는 "Requirements - ..." 형태
    m = re.match(r"^([^:：]{1,35})\s*[:：]\s*(.+)$", stripped)
    if m:
        left_key = _SECTION_LOOKUP.get(_normalize_heading_token(m.group(1)))
        if left_key is not None:
            return left_key, m.group(2).strip()

    return None, ""


def _match_inline_label(line: str) -> tuple[str | None, str]:
    """줄이 '라벨: 값' 메타데이터 형태인지 판별한다."""
    stripped = line.strip()
    if not stripped:
        return None, ""

    # "마감일 | 2026-06-30" 또는 "마감일: 2026-06-30" 또는 "마감일 2026-06-30"
    m = re.match(r"^([^:：|]{1,24})\s*[:：|]\s*(.+)$", stripped)
    if m:
        label = _normalize_heading_token(m.group(1))
        field = _INLINE_LOOKUP.get(label)
        if field:
            return field, m.group(2).strip()

    # 콜론 없는 마감일 한 줄 (예: "마감일 2026.06.30" / "채용기간 상시채용")
    m2 = re.match(r"^(마감일|채용기간|모집기간|접수기간|지원마감)\s+(.+)$", stripped)
    if m2:
        return "deadline", m2.group(2).strip()

    return None, ""


def _parse_deadline_value(raw_value: str) -> tuple[str, str | None, DeadlineType]:
    """마감일 문자열(범위/접미어 포함)을 (raw, YYYY-MM-DD, DeadlineType)로 변환."""
    raw = (raw_value or "").strip()
    if not raw:
        return "", None, DeadlineType.UNKNOWN

    # 상시채용 우선 확인
    if _ROLLING_RE.search(raw):
        return raw, None, DeadlineType.ROLLING

    # 날짜 토큰 추출 (기간 범위 "2026.05.01 ~ 2026.05.31"이면 마지막 날짜 사용)
    matches = _DATE_TOKEN_RE.findall(raw)
    if matches:
        token = re.sub(r"\s+", " ", matches[-1]).strip()
        # "2026년 5월 31일" 공백 정규화
        token = re.sub(r"(\d{4})\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일", r"\1년 \2월 \3일", token)
        parsed_date, dtype = parse_deadline(token)
        if dtype != DeadlineType.UNKNOWN:
            return raw, parsed_date, dtype

    parsed_date, dtype = parse_deadline(raw)
    return raw, parsed_date, dtype


def _extract_header_company_position(header_lines: list[str]) -> tuple[str, str]:
    """첫 섹션 이전 헤더 줄에서 회사명과 포지션명을 휴리스틱으로 추출."""
    candidates = [
        ln.strip()
        for ln in header_lines
        if ln.strip()
        and not _DECORATION_LINE_RE.match(ln.strip())
        and not ln.strip().startswith(("http://", "https://"))
    ]
    if not candidates:
        return "", ""

    first = candidates[0]

    # 패턴 A: "[회사명] 포지션명"
    m = _BRACKET_COMPANY_POSITION_RE.match(first)
    if m:
        return m.group(1).strip(), m.group(2).strip()

    # 패턴 B: "회사명 - 포지션명" 또는 "회사명 | 포지션명" (단일 헤더 라인 구분자)
    for sep in (" | ", " - ", " · ", " / "):
        if sep in first:
            left, right = [p.strip() for p in first.split(sep, 1)]
            if left and right:
                left_is_pos = bool(_POSITION_KEYWORDS.search(left)) and not bool(
                    _COMPANY_KEYWORDS.search(left)
                )
                right_is_comp = bool(_COMPANY_KEYWORDS.search(right)) or not bool(
                    _POSITION_KEYWORDS.search(right)
                )
                if left_is_pos and right_is_comp and len(candidates) == 1:
                    return right, left
                return left, right

    # 패턴 C: 2줄 이상 헤더
    if len(candidates) >= 2:
        line1, line2 = candidates[0], candidates[1]
        l1_pos = bool(_POSITION_KEYWORDS.search(line1))
        l2_pos = bool(_POSITION_KEYWORDS.search(line2))
        l1_comp = bool(_COMPANY_KEYWORDS.search(line1))
        l2_comp = bool(_COMPANY_KEYWORDS.search(line2))

        # 예: 로켓펀치 복사 시 "백엔드 개발자\n(주)에이아이랩"
        if (l1_pos and not l2_pos) or (l2_comp and not l1_comp):
            return line2, line1
        return line1, line2

    # 단일 줄만 있는 경우: 직무 키워드가 있으면 포지션, 아니면 회사명
    if _POSITION_KEYWORDS.search(first) and not _COMPANY_KEYWORDS.search(first):
        return "", first
    return first, ""


def _join_clean_lines(lines: list[str]) -> str:
    """연속 빈 줄을 정리하고 앞뒤 공백을 제거해 섹션 본문 문자열로 합친다."""
    out: list[str] = []
    prev_blank = False
    for ln in lines:
        s = ln.rstrip()
        if not s.strip():
            if not prev_blank and out:
                out.append("")
            prev_blank = True
        else:
            out.append(s.strip())
            prev_blank = False
    while out and not out[-1]:
        out.pop()
    return "\n".join(out)


def parse_pasted_job_text(
    raw_text: str,
    *,
    source_url: str = "",
    company_hint: str = "",
    position_hint: str = "",
) -> dict:
    """붙여넣은 채용 공고 텍스트를 JobPost / pending_post 호환 dict로 파싱한다.

    Args:
        raw_text: 사용자가 복사해 붙여넣은 채용 공고 본문 텍스트.
        source_url: 원본 공고 URL (선택). 추적 파라미터를 제거하고 플랫폼을 식별한다.
        company_hint: 사용자가 직접 입력한 회사명 힌트 (선택, 자동 추출보다 우선).
        position_hint: 사용자가 직접 입력한 포지션명 힌트 (선택, 자동 추출보다 우선).

    Returns:
        service.build_post() 및 app.py의 pending_post 파이프라인과 호환되는 dict.

    Raises:
        ValueError: 텍스트가 비어 있거나 최소 길이 미만일 때.
    """
    text = (raw_text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        raise ValueError("붙여넣은 채용 공고 텍스트가 비어 있습니다.")
    if len(re.sub(r"\s+", "", text)) < MIN_TEXT_LENGTH:
        raise ValueError(
            f"채용 공고 본문이 너무 짧습니다. 최소 {MIN_TEXT_LENGTH}자 이상의 공고 내용을 붙여넣어 주세요."
        )

    normalized_url = normalize_source_url(source_url)
    source_platform = detect_source_platform(normalized_url)

    sections: dict[str, list[str]] = {
        "responsibilities": [],
        "requirements": [],
        "preferred": [],
        "company_description": [],
    }
    inline_meta: dict[str, str] = {}
    header_lines: list[str] = []
    body_fallback_lines: list[str] = []
    current_section: str | None = None
    seen_any_section = False
    rolling_fallback_raw = ""

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            if current_section in sections:
                sections[current_section].append("")
            continue
        if _DECORATION_LINE_RE.match(line):
            continue

        # 1) 섹션 헤더 우선 검사
        sec_key, inline_rest = _match_section_header(line)
        if sec_key is not None:
            current_section = sec_key
            seen_any_section = True
            if inline_rest and sec_key in sections:
                sections[sec_key].append(inline_rest)
            continue

        # 2) 인라인 메타데이터 라벨 검사 (회사명:, 포지션:, 마감일: 등)
        meta_key, meta_val = _match_inline_label(line)
        if meta_key is not None:
            if meta_key not in inline_meta and meta_val:
                inline_meta[meta_key] = meta_val
            continue

        # 3) 단독 상시채용/마감 문구 보조 탐지
        if not rolling_fallback_raw and len(line) <= 30 and _ROLLING_RE.search(line):
            rolling_fallback_raw = line

        # 4) 현재 섹션에 귀속
        if not seen_any_section:
            header_lines.append(line)
            body_fallback_lines.append(line)
        elif current_section in sections:
            sections[current_section].append(line)

    # 회사명 / 포지션명 결정 (힌트 > 인라인 라벨 > 헤더 휴리스틱)
    inferred_company, inferred_position = _extract_header_company_position(header_lines)
    company = (company_hint or "").strip() or inline_meta.get("company", "") or inferred_company
    position = (position_hint or "").strip() or inline_meta.get("position", "") or inferred_position

    # 마감일 파싱
    deadline_source = inline_meta.get("deadline", "") or rolling_fallback_raw
    deadline_raw, deadline_parsed, deadline_type = _parse_deadline_value(deadline_source)

    responsibilities = _join_clean_lines(sections["responsibilities"])
    requirements = _join_clean_lines(sections["requirements"])
    preferred = _join_clean_lines(sections["preferred"])
    company_description = _join_clean_lines(sections["company_description"])

    # 구조화된 섹션이 전혀 없는 자유 형식 텍스트면 본문을 주요업무에 보존
    if not any((responsibilities, requirements, preferred, company_description)):
        responsibilities = _join_clean_lines(body_fallback_lines)

    return {
        "url": normalized_url,
        "company": company,
        "company_type": inline_meta.get("company_type", ""),
        "employee_count": inline_meta.get("employee_count", ""),
        "company_description": company_description,
        "position": position,
        "responsibilities": responsibilities,
        "requirements": requirements,
        "preferred": preferred,
        "deadline_raw": deadline_raw,
        "deadline_parsed": deadline_parsed,
        "deadline_type": deadline_type.value,
        "created_at": date.today().isoformat(),
        "status": "interest",
        "memo": "",
        "source_platform": source_platform,
    }
