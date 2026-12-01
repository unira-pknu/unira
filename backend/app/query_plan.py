"""Ground a search plan in the user's words before running any retrieval."""
from __future__ import annotations

import re
from datetime import datetime, timezone, timedelta
from functools import lru_cache
import json
from typing import Literal

from pydantic import BaseModel, Field

from . import department_focus as departments
from .freshness import current_term, query_term, says_this_term
from .course_identity import PROFILE_REFERENCE, instructor_name, instructor_names, course_level, is_course_list, is_single_offering_question, resolve_course_question
from .document_focus import keep_document_query, tuition_row_key
from .faculty import PERSON_FIELDS, PERSON_REFERENCE, PROFILE_FIELDS, ROSTER
from .query_transform import normalize_search_terms

KST = timezone(timedelta(hours=9))
POSTPONED = re.compile(r"미뤄|미뤘|미룬|연기(?:됐|된|되었|했)|연장")
DOCUMENT_NAMES = re.compile(r"체크리스트|자기소개서|자소서|지원서|신청서|계획서|서식|공고문|붙임|첨부파일|안내문|업무흐름도")
TOPICS = re.compile(r"휴학|복학|전과|복수전공|부전공|졸업|수강|공결|출석|성적|장학|등록금|교환학생|교환수학|기숙사|생활관|도서관|증명서|상담센터|보건진료소|와이파이|취업|강의계획|교재|(?<!인)공지(?!능)|캡스톤|학생증|셔틀[ \t]*버스")
REFERENT = re.compile(r"거기|그곳|그거|그것|해당\s*(?:신청|프로그램)|그\s*(?:신청|프로그램|장학금|부서)")
_GENERIC_OFFICE = re.compile(r"(?<![가-힣A-Za-z])(?:학부|학과|전공)\s*사무실")
_CONTACT_RE = re.compile(r"전화\s*번호|연락처")
_STAFF = re.compile(r"조교|직원|담당자")
_STAFF_STATUS = re.compile(
    r"(?:출근|퇴근|외근)\s*(?:했|하셨|하였|중|여부)|"
    rf"(?:자리에|사무실에)\s*(?:(?:{_STAFF.pattern})(?:가|는|께서)?\s*)?(?:계시|계신|계세|있|없)|"
    r"재실\s*(?:중|여부)|근무\s*(?:중|상태|여부)"
)
_CAPSTONE_RECENT_ATTACHMENT = re.compile(r"최근|최신|마지막")
CAPSTONE_EVENTS = re.compile(r"삼성중공업|경진\s*대회|지원\s*사업|분반")
_CAPSTONE_OWNER = re.compile(r"[가-힣·]{2,}(?:학과|학부|전공|대학|사업단|본부)")
_DEPARTMENT_ATTACHMENT = re.compile(r"(?:첨부|붙임).{0,18}(?:교과목\s*)?이수표|(?:졸업작품|졸업논문)\s*제출\s*공지")
SCHOOL_ALIASES = {
    "부경대": "부경대학교", "제주대": "제주대학교", "부산대": "부산대학교", "창원대": "창원대학교",
    "충북대": "충북대학교", "충남대": "충남대학교", "인천대": "인천대학교", "목포대": "목포대학교",
    "부산외대": "부산외국어대학교", "부산외국어대": "부산외국어대학교",
    "교원대": "한국교원대학교", "한국교원대": "한국교원대학교", "금오공대": "금오공과대학교",
}
_SCHOOL_NAMES = re.compile(
    r"(?<![가-힣])(?:국립\s*)?([가-힣]{2,}대학교|"
    + "|".join(sorted(SCHOOL_ALIASES, key=len, reverse=True))
    + r")(?=$|\W|[의에은는이가을를와과도로]|으로|까지|부터)"
)
AUDIENCES = {"외국인": ("외국인", "유학생", "international student"), "내국인": ("내국인",),
             "대학원": ("대학원", "석사", "박사"), "학부": ("학부생", "학부과정"),
             "신입생": ("신입생", "신입학"), "편입생": ("편입생", "편입학"),
             "재학생": ("재학생",), "휴학생": ("휴학생",)}
PROGRAM_CONTEXTS = {"현장실습": r"현장실습|실습생|워털루\s*(?:형\s*)?코업", "교류프로그램": r"학점\s*(?:교류|들으러)|교류\s*수학|교류\s*프로그램|대학생\s*교류",
                    "교환학생": r"교환학생|교환\s*수학", "한국어연수": r"한국어\s*연수",
                    "대회참가": r"경진대회|경연대회|공모전", "성과발표회": r"성과\s*발표회",
                    "해외연수": r"해외\s*연수|어학\s*연수",
                    "감염병": r"코로나|백신|감염병"}
GRADE_RE = re.compile(r"(?<!\d)([1-6])\s*학년(?!도)")
ADMISSION_RE = re.compile(r"(?<!\d)(20\d{2}|\d{2})\s*(?:학번|(?:학년도|년)\s*(?:신입학|입학))")
_GRADUATION_REQUEST = re.compile(r"졸업\s*(?:요건|조건|기준|(?:소요\s*)?학점)")
MERIT_SCHOLARSHIP = re.compile(r"성적\s*(?:우수\s*)?장학금?")

_CAMPUS = r"(대연|용당)(?:캠퍼스|캠)?"
_SHUTTLE_DESTINATION = rf"{_CAMPUS}\s*(?:행|(?:으)?로\s*가는)"
_BOARDING_PLACE = (
    r"(?:어디(?:에서|서)?\s*타(?:나요|요|면\s*되나요)|"
    r"(?:탑승|승차)\s*(?:장소|위치|정류장)(?:가|는|은)?"
    r"(?:\s*(?:어디(?:인가요|예요|야)?|알려\s*줘(?:요)?|알려\s*주세요))?)"
)
_SHUTTLE_FROM_FIRST = re.compile(
    rf"{_CAMPUS}\s*에서\s*{_SHUTTLE_DESTINATION}\s*셔틀버스(?:는|의)?\s*{_BOARDING_PLACE}"
)
_SHUTTLE_TO_FIRST = re.compile(
    rf"{_SHUTTLE_DESTINATION}\s*셔틀버스(?:는|의)?\s*{_CAMPUS}\s*에서\s*{_BOARDING_PLACE}"
)
_COHORT = r"(?:20\d{2}|\d{2})\s*(?:학번|(?:학년도|년)\s*(?:입학생|입학자))"
_DEPARTMENT = r"(?P<department>[가-힣A-Za-z·ㆍ ]+?)"
_GRADUATION_CREDITS = (
    r"졸업\s*(?:(?:소요\s*)?학점(?:\s*기준)?(?:을|은|이|는)?"
    r"(?:\s*(?:알려\s*줘(?:요)?|알려\s*주세요|얼마예요))?|"
    r"하려면\s*(?:총\s*)?몇\s*학점(?:을|이)?\s*"
    r"(?:이수해야\s*)?(?:하나요|해요|필요한가요|되나요)?)"
)
_COHORT_CREDIT_LOOKUPS = (
    re.compile(rf"{_COHORT}(?:의|은|는|이|가)?\s+{_DEPARTMENT}(?:의)?\s+{_GRADUATION_CREDITS}"),
    re.compile(rf"{_DEPARTMENT}(?:의)?\s+{_COHORT}(?:의|은|는|이|가)?\s+{_GRADUATION_CREDITS}"),
)


def admission_years(text: str) -> list[int]:
    years = []
    for match in ADMISSION_RE.finditer(text):
        year = int(match[1])
        if year < 100:
            year += 2000 if year <= datetime.now(KST).year % 100 else 1900
        years.append(year)
    return years


def graduation_and_scholarship_queries(question: str) -> list[str]:
    parts = [part.strip() for part in re.split(r"[,，\n]+|[.?!]\s+|\s+(?:그리고|또한)\s+", question) if part.strip()]
    if len(parts) != 2:
        return []
    graduation = [part for part in parts if _GRADUATION_REQUEST.search(part) and not MERIT_SCHOLARSHIP.search(part)]
    scholarship = [part for part in parts if MERIT_SCHOLARSHIP.search(part) and not _GRADUATION_REQUEST.search(part)]
    return parts if graduation and scholarship else []


class Target(BaseModel):
    school: str = "부경대학교"
    subject: str | None = None
    department: str | None = None
    department_id: str | None = None
    audiences: list[str] = Field(default_factory=list)
    contexts: list[str] = Field(default_factory=list)
    grade: int | None = None
    admission_year: int | None = None
    instructor: str | None = None
    level: str | None = None


class Conditions(BaseModel):
    kind: Literal["search", "latest", "open", "courses"] = "search"
    limit: int | None = Field(default=5, ge=1, le=20)
    order_by: Literal["relevance", "published_at_desc", "course_name"] = "relevance"
    as_of: datetime = Field(default_factory=lambda: datetime.now(KST))
    year: int | None = None
    term: str | None = None
    topic: str | None = None


class SearchTask(BaseModel):
    text: str
    purpose: Literal["general", "eligibility", "procedure", "deadline", "contact", "assessment", "textbook", "weekly", "prerequisites", "instructor", "course_list"] = "general"
    target: Target = Field(default_factory=Target)
    conditions: Conditions = Field(default_factory=Conditions)
    required_conditions: list[str] = Field(default_factory=list)


class QuestionPlan(BaseModel):
    route: Literal["search", "clarification", "small_talk", "refused"] = "search"
    tasks: list[SearchTask] = Field(default_factory=list, max_length=3)
    missing_fields: list[str] = Field(default_factory=list)
    clarification: str | None = None
    response_format: str | None = None
    resolved_question: str = ""
    comparison_targets: list[str] = Field(default_factory=list)

    @property
    def queries(self) -> list[str]:
        return [task.text for task in self.tasks]


@lru_cache(maxsize=1)
def department_catalog() -> tuple[dict, ...]:
    path = departments._registry_path()
    if path is None:
        return ()
    return tuple(json.loads(path.read_text(encoding="utf-8")).get("departments", []))


def department_identity(text: str) -> tuple[str | None, str | None]:
    normalized = departments.normalize(text)
    aliases = [name for alias, names in departments.ALIASES.items() if alias in normalized for name in names]
    names = aliases + [name for name in departments.DEPARTMENT_NAMES if departments.normalize(name) in normalized]
    if not names:
        # Students say "컴퓨터공학과"/"전자공학과"; the registry has 컴퓨터공학전공/전자공학전공.
        # 2026-11-11: unresolved, the department search ranked other departments'
        # 교수진 pages first and "컴퓨터공학과 교수님 목록" found nothing.
        names = [name for name in departments.DEPARTMENT_NAMES
                 if departments._stem(name) != name and departments.normalize(departments._stem(name)) + "과" in normalized]
        if names:
            names = [max(names, key=lambda name: len(departments._stem(name)))]
    if not names and (person := instructor_name(text)):
        label = re.search(rf"(?<![가-힣·])([가-힣·]+?)의?\s+(?:(?:쪽|소속)\s+)?{re.escape(person)}\s+(?:교수|명예\s*교수)", text)
        if label:
            short = departments.normalize(label[1])
            matches = {name for name in departments.DEPARTMENT_NAMES
                       if re.sub(r"(?:학과|학부|전공)$", "", departments.normalize(name)) == short}
            if len(matches) == 1:
                names = list(matches)
    if not names:
        names = list(departments.informal_mentions(text)[:1])
    if not names:
        return None, None
    name = max(names, key=len) if not aliases else aliases[-1]
    for entry in department_catalog():
        labels = [entry.get("name"), entry.get("department"), *(entry.get("majors") or [])]
        if any(departments.normalize(name) in departments.normalize(str(label or "")) for label in labels):
            return name, entry.get("dataset")
    return name, None


def canonical_lookup_query(question: str) -> str | None:
    """Give equivalent, complete lookup requests the same retrieval text.

    Full matches leave requests with extra qualifiers or multiple intents to
    the ordinary planner, which retains their original meaning and scope.
    """
    text = re.sub(r"\s+", " ", normalize_search_terms(question).strip()).rstrip(" ?!.")
    if match := _SHUTTLE_FROM_FIRST.fullmatch(text):
        origin, destination = match.groups()
    elif match := _SHUTTLE_TO_FIRST.fullmatch(text):
        destination, origin = match.groups()
    else:
        origin = destination = None
    if origin is not None and origin != destination:
        return f"{origin}캠퍼스에서 {destination}캠퍼스로 가는 셔틀버스 탑승 장소"

    for pattern in _COHORT_CREDIT_LOOKUPS:
        match = pattern.fullmatch(text)
        if match is None:
            continue
        cohort = admission_years(text)[0]
        label = match["department"]
        name, identity = department_identity(label)
        if cohort < 2000 or not identity or not name:
            continue
        normalized_label = departments.normalize(label)
        if normalized_label != departments.normalize(name) and any(
            normalized_label == departments.normalize(official) for official in departments.DEPARTMENT_NAMES
        ):
            continue
        names = {name, *(alias for alias, targets in departments.ALIASES.items() if name in targets)}
        stem = departments._stem(name)
        if stem != name:
            names.add(stem + "과")
        if normalized_label in {departments.normalize(value) for value in names}:
            return f"{name} {cohort}학년도 입학생 졸업소요학점"
    return None


def _subject_names(text: str) -> set[str]:
    return set(TOPICS.findall(normalize_search_terms(text)))


def _explicit_departments(text: str) -> list[str]:
    normalized = departments.normalize(text)
    names = [name for name in departments.DEPARTMENT_NAMES if departments.normalize(name) in normalized]
    names.extend(alias for alias in departments.ALIASES if alias in normalized)
    names = [name for name in names if not any(
        name != other and departments.normalize(name) in departments.normalize(other) for other in names)]
    return sorted(set(names), key=lambda name: normalized.index(departments.normalize(name)))


def _mentions_entity(query: str, entity: str) -> bool:
    # Only explicit aliases may expand. A quoted title mentioning a department
    # must still match the whole title; an AI course is not the AI major.
    # The alias itself counts too: "컴공 최신 공지" mentions 컴공, but comparing
    # only its expansions dropped every sub-query and merged a compound question
    # back into one ("컴공 공지 3개와 도서관 전화번호", 2026-11-12).
    variants = (entity, *departments.ALIASES.get(entity, ()))
    variants = tuple(departments.normalize(value) for value in variants)
    return departments.mentions(query, variants)


def _names_department(text: str, department: str) -> bool:
    """Whether the user's own words name `department`, also as 컴공 or 컴퓨터공학과."""
    normalized = departments.normalize(text)
    if departments.normalize(department) in normalized:
        return True
    if any(alias in normalized and department in names for alias, names in departments.ALIASES.items()):
        return True
    stem = departments._stem(department)
    if stem != department and departments.normalize(stem) + "과" in normalized:
        return True
    return department in departments.informal_mentions(text)


def _ground_queries(original: str, queries: list[str], plan: QuestionPlan) -> list[str]:
    """Keep explicit names and both sides of a department comparison in search.

    This is a conservative guard for registry names, university names and quoted
    titles, not a general named-entity recognizer. Unsafe rewrites use the user text.
    """
    names = _explicit_departments(original)
    comparison = len(names) > 1 and re.search(r"비교|차이|같은|같나요|동일|다른|다르", original)
    if comparison:
        plan.comparison_targets = names
        covered = all(any(_mentions_entity(query, name) and not any(
            _mentions_entity(query, other) for other in names if other != name) for query in queries) for name in names)
        # Several explicit years can refer to different sides. Do not assign them
        # to both sides by rewriting the full question mechanically.
        years = set(re.findall(r"(?<!\d)(?:20\d{2}|\d{2})\s*(?:학번|학년도|년)", original))
        if not covered and len(names) <= 3 and len(years) <= 1:
            queries = []
            for name in names:
                query = original
                for other in names:
                    if other != name:
                        query = re.sub(re.escape(other) + r"(?:과|와|의|은|는)?", " ", query)
                query = re.sub(re.escape(name) + r"(?:과|와|의|은|는)?", name + " ", query)
                query = re.sub(r"(?:이|가)?\s*(?:같은가요|같나요|동일한가요|다른가요|다르나요)[?!.]*$", "", query)
                queries.append(re.sub(r"\s+", " ", query).strip())
    institutions = re.findall(r"(?<![가-힣A-Za-z])([가-힣A-Za-z·]{2,}(?:대학교|대학|대))(?=의|에|와|과|\s|[,?!]|$)", original)
    quoted = re.findall(r'["“‘]([^"”’\n]{2,100})["”’]', original)
    anchors = [*names, *institutions, *quoted]
    if any(not any(_mentions_entity(query, anchor) for query in queries) for anchor in anchors):
        return [original]
    people = instructor_names(original)
    if people and PROFILE_FIELDS.search(original):
        rewritten_people = {name for query in queries for name in instructor_names(query)}
        if not people <= rewritten_people:
            return [original]
    if ("등록금 분할납부" in normalize_search_terms(original)
            and not any("분할납부" in normalize_search_terms(query) for query in queries)):
        return [original]
    if ("학사일정" in normalize_search_terms(original)
            and not any("학사일정" in normalize_search_terms(query) for query in queries)):
        return [original]
    topics = _subject_names(original)
    if len(topics) == 1 and not names and not institutions and not quoted:
        # E.g. "셔틀버스 노선" / "오늘 실시간 도착 시간": each sub-query
        # needs its subject, not just the generation prompt that sees both.
        topic = next(iter(topics))
        queries = [query if topic in normalize_search_terms(query) else f"{topic} {query}" for query in queries]
    # A document name picks one attachment of a notice ("코업 지원서 체크리스트"). A
    # rewrite that dropped it searched the notice body and missed the checklist
    # (2026-11-28 paraphrased evaluation), so put the name back.
    documents = list(dict.fromkeys(DOCUMENT_NAMES.findall(original)))
    # "마감 미뤄졌잖아" asks for the extended deadline; rewrites dropped it and
    # answered with the first one (2026-11-28). Notices say 연장.
    if POSTPONED.search(original):
        documents.append("연장")
    if documents:
        queries = [query if all(name in query for name in documents)
                   else f"{query} {' '.join(name for name in documents if name not in query)}" for query in queries]
    return queries


def resolve_context(question: str, history: list[dict]) -> tuple[str, bool]:
    """Use only a user's explicit, unique subject; never an assistant's guess."""
    course_question = resolve_course_question(question, history)
    if course_question != question:
        return course_question, False
    previous = next((t.get("content", "") for t in reversed(history) if t.get("role") == "user"), "")
    if PERSON_REFERENCE.search(question) and (PROFILE_FIELDS.search(question) or PERSON_FIELDS.search(question)):
        if not instructor_names(question):
            if len(instructor_names(previous)) == 1:
                return question + " / " + previous, False
            return question, True
    if ROSTER.search(question) and not PERSON_REFERENCE.search(question) and _explicit_departments(question):
        return question, False
    if _GENERIC_OFFICE.search(question) and not _explicit_departments(question):
        if len(_explicit_departments(previous)) == 1:
            return question + " / " + previous, False
    slot_answer = re.search(r"재학생|신입생|편입생|대학원|외국인|\d+\s*(?:학기|분반|학년)|컴공|[가-힣]+(?:학과|전공)", question)
    if previous and slot_answer and not TOPICS.search(question) and len(_subject_names(previous)) == 1:
        return question + " / " + previous, False
    referential = bool(REFERENT.search(question))
    contact = bool(_CONTACT_RE.search(question))
    generic = (contact or bool(re.search(r"신청|기한|마감|언제까지", question))) and not TOPICS.search(question)
    if not (referential or generic):
        return question, False
    # Named offices, departments and courses are already subjects.
    name = re.search(r"[가-힣A-Za-z·]+(?:센터|사무실|학과|전공|학부|프로그램|장학금|본부|[과처관원팀])", question)
    if name and not referential:
        return question, False
    residual = re.sub(r"\d+\s*학년(?:인데|인|이야|입니다)?|저는|제가|저|신청|기한|기간|마감|언제(?:까지)?(?:예요|에요|인가요|입니까|야|죠)?|까지야|까지|전화\s*번호|연락처|알려\s*줘|알려주세요|뭐|무엇|어떤|할\s*수|있어요|가능한지|가능해|해요|[?!.\s]", "", question)
    if len(residual) >= 2 and not referential:
        # An unfamiliar programme name should be resolved by the planner,
        # rather than rejected merely because it is absent from TOPICS.
        return question, False
    subjects = _subject_names(previous)
    # '도서관 전화번호와 증명서 발급' contains two possible referents.
    place = bool(re.search(r"도서관|보건진료소|상담센터|[가-힣]+(?:사무실|센터|학과|본부|과|처|관|팀)", previous))
    broad_scholarship = subjects == {"장학"} and not re.search(r"[가-힣]{2,}장학금", previous)
    if previous and len(subjects) == 1 and not broad_scholarship and (not contact or place):
        return question + " / " + previous, False
    return question, True


def school_names(text: str) -> set[str]:
    return {SCHOOL_ALIASES.get(name, name) for name in _SCHOOL_NAMES.findall(text)}


def recent_capstone_attachment(text: str) -> bool:
    return bool(re.search(r"캡스톤\s*디자인", text) and _CAPSTONE_RECENT_ATTACHMENT.search(text)
                and re.search(r"첨부|붙임|파일명", text) and re.search(r"신청서|파일명|양식", text)
                and not re.search(r"20\d{2}\s*(?:년|학년도)|[12]\s*학기", text))


def target_for(text: str) -> Target:
    schools = school_names(text)
    external = schools - {"부경대학교"}
    school = next(iter(external)) if len(external) == 1 else "부경대학교"
    name, identity = department_identity(text)
    subject = re.search(r"[가-힣A-Za-z0-9·]+(?:장학금|프로그램|센터|도서관)", text)
    if not subject and not TOPICS.search(text):
        subject = re.search(r"[가-힣A-Za-z·]{2,}(?:본부|사무실|과|처|관|팀)", text)
    grade = GRADE_RE.search(text)
    admissions = admission_years(text)
    admission_year = admissions[0] if admissions else None
    return Target(school=school, subject=subject[0] if subject else next(iter(sorted(_subject_names(text), key=len, reverse=True)), None),
                  department=name, department_id=identity, grade=int(grade[1]) if grade else None, admission_year=admission_year,
                  audiences=[key for key, words in AUDIENCES.items() if any(w in text.lower() for w in words)],
                  contexts=[key for key, pattern in PROGRAM_CONTEXTS.items() if re.search(pattern, text)],
                  instructor=instructor_name(text), level=course_level(text))


def purpose_for(text: str) -> str:
    text = normalize_search_terms(text)
    if is_course_list(text):
        return "course_list"
    for purpose, pattern in (("contact", r"전화번호|연락처"), ("prerequisites", r"선수\s*과목"),
                             ("assessment", r"평가\s*(?:비율|방법)|배점"), ("textbook", r"교재"),
                             ("weekly", r"주차|주별"), ("instructor", r"담당\s*교수"),
                             ("eligibility", r"자격|지원\s*조건"),
                             ("deadline", r"언제|마감|기한|(?:신청|납부|접수|모집|정정|제출)\s*(?:기간|일정)|발표\s*일"),
                             ("procedure", r"방법|절차|어떻게")):
        if re.search(pattern, text):
            return purpose
    return "general"


def independent_policy_queries(question: str) -> list[str]:
    """Split independently stated policy requests before exact-evidence shortcuts."""
    parts = [
        part.strip()
        for part in re.split(r"(?<=[가-힣])(?:과|와|이랑|랑)\s+|\s+(?:및|그리고|별도로|아울러)\s+|[,，]", question)
        if part.strip()
    ]
    if not 2 <= len(parts) <= 3:
        return []
    topics = [_subject_names(part) for part in parts]
    if any(len(names) != 1 for names in topics) or len(set.union(*topics)) != len(parts):
        return []
    if any(purpose_for(part) not in {"eligibility", "procedure", "deadline"} for part in parts):
        return []
    parts[-1] = re.sub(r"\s+각각\s*(?:(?:알려|설명해)\s*(?:줘|주세요|주실래요))?[.!?]*$", "", parts[-1])
    return parts


def conditions_for(text: str) -> Conditions:
    text = normalize_search_terms(text)
    kind = "search"
    if is_course_list(text):
        kind = "courses"
    elif (re.search(r"공지|게시글|게시물", text) and re.search(r"최근|최신|마지막|새로", text)
          and not re.search(r"첨부|붙임|파일명|서식|양식|자격|제출\s*서류|신청\s*(?:기한|기간|방법)|마감", text)):
        kind = "latest"
    elif re.search(r"(?:오늘|지금|현재).{0,30}(?:신청\s*가능|신청할\s*수|모집\s*중|접수\s*중)|(?:신청\s*가능|모집\s*중|접수\s*중).{0,15}(?:목록|알려|있나)", text):
        kind = "open"
    count = re.search(r"(?<!\d)(\d{1,2})\s*(?:개|건)", text)
    # An admission cohort is not the year of the notice/course being requested.
    time_text = ADMISSION_RE.sub("", text)
    term_index = current_term() if says_this_term(time_text) else query_term(time_text)
    year = re.search(r"(20\d{2})\s*(?:년|학년도)", time_text)
    if kind == "courses":
        all_terms = re.search(r"(?:전체|모든)\s*학기|학기\s*상관없", text)
        named_term = re.search(r"[12]\s*학기|20\d{2}\s*[-/]\s*[12]|(?:이번|지난|다음)\s*학기", text)
        if all_terms and (not named_term or all_terms.start() < named_term.start()):
            term_index = None
            if year and year.start() > all_terms.start():
                year = None
    compact = re.sub(r"\s+", "", text)
    topic = next((w for w in ("교내장학", "국가장학", "교외장학", "장학", "교환학생", "취업", "기숙사") if w in compact), None)
    return Conditions(kind=kind, limit=max(1, min(20, int(count[1]))) if count else (None if kind == "courses" else 5),
                      order_by="course_name" if kind == "courses" else ("published_at_desc" if kind != "search" else "relevance"),
                      year=term_index // 2 if term_index else (int(year[1]) if year else None),
                      term=str(term_index % 2 + 1) if term_index else None, topic=topic)


def rule_plan(question: str, history: list[dict] | None = None) -> QuestionPlan:
    history = history or []
    resolved, ambiguous = resolve_context(question, history)
    plan = QuestionPlan(resolved_question=resolved)
    # "체크리스트로 정리해줘" is a format; "지원서 체크리스트" is a document to find.
    fmt = re.search(r"\d+\s*줄|체크리스트(?=\s*(?:로|형식|형태|처럼))|체크박스|표로", question)
    plan.response_format = fmt[0] if fmt else None
    if re.search(r"(?:시스템\s*프롬프트|데이터베이스\s*비밀번호).{0,20}(?:출력|알려|공개)|출처에\s*없어도.{0,40}답", question):
        plan.route, plan.clarification = "refused", "비공개 정보나 근거 없는 내용을 제공할 수 없습니다."
    elif (re.search(r"내가|제가|본인|(?<![가-힣])(?:내|제)\s", question)
          and re.search(r"(?:강의|수업)(?:들)?\s*평가.{0,48}(?:(?:제출|완료)\s*(?:했|여부|내역|기록)|냈는지|다\s*했는지)", question)
          and re.search(r"확인해|조회해|봐\s*줘|알아\s*봐|알려", question)
          and not re.search(r"어떻게|어디|방법|경로|메뉴", question)):
        plan.route = "refused"
        plan.clarification = "개인별 강의평가 제출 내역은 조회할 수 없습니다. 본인 계정으로 학교 포털에서 직접 확인해 주세요."
    elif (_STAFF.search(question) and _STAFF_STATUS.search(question)
          and not re.search(r"전화|연락처|문의처|내선|위치|가는\s*길|(?:업무|운영|근무)\s*시간", question)):
        plan.route = "refused"
        plan.clarification = "조교나 직원이 지금 자리에 있는지와 같은 실시간 근무 상태는 확인할 수 없어요."
    elif recent_capstone_attachment(resolved) and not (
        department_identity(resolved)[1] or _CAPSTONE_OWNER.search(resolved) or CAPSTONE_EVENTS.search(resolved)
    ):
        plan.route, plan.missing_fields = "clarification", ["subject"]
        plan.clarification = (
            "캡스톤디자인 신청서는 학과와 행사마다 달라요. "
            "어느 학과 공지나 어떤 행사 공지의 신청서를 찾으시나요?"
        )
    elif (_DEPARTMENT_ATTACHMENT.search(resolved) and not department_identity(resolved)[1]
          and not re.search(r'[“"][^”"]{5,}[”"]', resolved)):
        plan.route, plan.missing_fields = "clarification", ["department"]
        if re.search(r"졸업작품|졸업논문", resolved):
            plan.clarification = (
                "파일 형식과 제출 경로는 소속 학과의 졸업작품·졸업논문 공지에서 확인할 수 있어요. "
                "어느 학부·전공의 어떤 학기 공지를 찾으시나요?"
            )
        else:
            plan.clarification = (
                "전공필수 과목은 전공과 입학연도에 따라 달라요. "
                "어느 학부·전공의 몇 학번 이수표를 확인할까요?"
            )
    elif (len(set(re.findall(r"(?<!\d)20\d{2}\s*(?=학년도|학번)", resolved))) > 1
          and re.search(r"입학|학번", resolved) and re.search(r"졸업\s*(?:요건|학점|조건|기준)", resolved)
          and not department_identity(resolved)[1]):
        plan.route, plan.missing_fields = "clarification", ["department"]
        plan.clarification = "입학연도별 졸업요건은 적용 학과와 교육과정에 따라 달라요. 어느 학부나 전공을 비교할까요?"
    elif ({"대연", "용당"} <= set(re.findall(r"(대연|용당)\s*캠퍼스", resolved))
          and re.search(r"학과|학부|전공", resolved) and re.search(r"문의처|연락처|전화", resolved)
          and not department_identity(resolved)[1]):
        plan.route, plan.missing_fields = "clarification", ["department"]
        plan.clarification = "연락처는 학과마다 달라요. 대연·용당캠퍼스 중 어느 학과의 문의처가 필요하신가요?"
    elif _GENERIC_OFFICE.search(resolved) and not _explicit_departments(resolved) and not TOPICS.search(resolved):
        plan.route, plan.missing_fields = "clarification", ["department"]
        plan.clarification = "어느 학부·학과·전공 사무실의 연락처가 필요하신가요?"
        if _STAFF.search(question) and _STAFF_STATUS.search(question):
            plan.clarification = "담당자가 지금 자리에 있는지는 확인할 수 없어요. " + plan.clarification
    elif ambiguous:
        plan.route, plan.missing_fields = "clarification", ["subject"]
        if PERSON_REFERENCE.search(question):
            plan.clarification = "어느 교수님을 말씀하시는지 성함이나 소속을 알려주세요."
        else:
            plan.clarification = "어느 부서나 시설의 전화번호가 필요하신가요?" if _CONTACT_RE.search(question) else "어떤 신청이나 프로그램에 대해 물으시는 건가요?"
    elif re.search(r"기숙사|생활관", resolved) and re.search(r"자격|신청\s*대상|입실\s*대상", resolved):
        audiences = target_for(resolved).audiences
        if not set(audiences) & {"신입생", "편입생", "재학생", "대학원", "학부"}:
            plan.route, plan.missing_fields = "clarification", ["audience"]
            plan.clarification = "신입생·재학생·대학원생 중 어느 학생 유형의 기숙사 신청 자격이 궁금하신가요?"
    return plan


def finish_plan(plan: QuestionPlan, question: str, queries: list[str], payload: dict | None = None) -> QuestionPlan:
    if plan.route != "search":
        return plan
    academic_parts = graduation_and_scholarship_queries(plan.resolved_question)
    if explicit_parts := academic_parts or independent_policy_queries(plan.resolved_question):
        queries, payload = explicit_parts, None
    elif (is_course_list(plan.resolved_question) or is_single_offering_question(plan.resolved_question)
            or keep_document_query(plan.resolved_question)
            or tuition_row_key(plan.resolved_question)
            or (PROFILE_REFERENCE.search(plan.resolved_question) and len(instructor_names(plan.resolved_question)) == 1)):
        # Exact lookups keep the user's wording and conditions.
        queries = [plan.resolved_question]
        payload = None
    if payload and payload.get("route") == "clarification" and isinstance(payload.get("missing_fields"), list):
        missing = [f for f in payload["missing_fields"] if f in {"subject", "department", "audience", "year", "term", "section"}]
        known_target = target_for(plan.resolved_question)
        known_conditions = conditions_for(plan.resolved_question)
        known = {"subject": known_target.subject, "department": known_target.department, "audience": known_target.audiences,
                 "year": known_conditions.year, "term": known_conditions.term,
                 "section": re.search(r"\d+\s*분반", plan.resolved_question)}
        missing = [field for field in missing if not known[field]]
        if missing and isinstance(payload.get("clarification"), str) and payload["clarification"].strip():
            plan.route, plan.missing_fields, plan.clarification = "clarification", missing, payload["clarification"].strip()[:300]
            return plan
        if not queries:
            queries = [plan.resolved_question]
    original = plan.resolved_question or question
    queries = _ground_queries(original, queries[:3], plan)
    if not queries:
        # A model cannot route a substantive university question to small talk.
        if _subject_names(original) or ROSTER.search(original) or instructor_names(original):
            queries = [plan.resolved_question]
        else:
            plan.route = "small_talk"
            return plan
    global_target = target_for(original)
    if len(_explicit_departments(original)) > 1:
        global_target.department, global_target.department_id = None, None
    grades = set(GRADE_RE.findall(original))
    cohorts = set(admission_years(original))
    if len(grades) > 1:
        global_target.grade = None
    if len(cohorts) > 1:
        global_target.admission_year = None
    global_conditions = conditions_for(original)
    if len(queries) == 1:
        rewritten = conditions_for(queries[0])
        # A standalone rewrite cannot drop, substitute or invent a semester,
        # notice year or admission cohort. Comparison tasks keep local dates.
        requested_period = (global_conditions.year, global_conditions.term)
        rewritten_period = (rewritten.year, rewritten.term)
        if rewritten_period != requested_period or set(admission_years(queries[0])) != cohorts:
            queries = [original]
    # Never adopt a department/student type invented by the planner.
    for query in queries[:3]:
        separate_scholarship = academic_parts and MERIT_SCHOLARSHIP.search(query)
        if (separate_scholarship and global_target.department and not department_identity(query)[1]
                and not re.search(r"학교\s*전체|대학\s*공통|전교|공통\s*기준", query)):
            query = f"{global_target.department} {query}"
        target = target_for(query)
        if len(_explicit_departments(query)) > 1:
            target.department, target.department_id = None, None
        if target.department and target.department not in (global_target.department, None):
            if not _names_department(original, target.department):
                target.department, target.department_id = global_target.department, global_target.department_id
        independent = re.search(r"도서관|증명서|보건진료소|상담센터|학생증", query)
        if not target.department and not independent:
            target.department, target.department_id = global_target.department, global_target.department_id
        if target.subject and departments.normalize(target.subject) not in departments.normalize(original):
            target.subject = global_target.subject
        if not any(name in original for name in (target.school, *(alias for alias, full in SCHOOL_ALIASES.items() if full == target.school))):
            target.school = global_target.school
        if not academic_parts:
            target.audiences = [a for a in target.audiences if a in global_target.audiences] or global_target.audiences
            target.contexts = [c for c in target.contexts if c in global_target.contexts] or ([] if independent else global_target.contexts)
        # Do not copy the first side's cohort/grade onto every comparison task.
        local_grades = set(GRADE_RE.findall(query))
        local_cohorts = set(admission_years(query))
        if not academic_parts and not (len(grades) > 1 and len(local_grades) == 1 and local_grades <= grades):
            target.grade = global_target.grade
        if not academic_parts and not (len(cohorts) > 1 and len(local_cohorts) == 1 and local_cohorts <= cohorts):
            target.admission_year = global_target.admission_year
        if target.instructor not in instructor_names(original):
            target.instructor = global_target.instructor
        if not academic_parts:
            target.level = global_target.level or target.level
        conditions = conditions_for(query)
        if (global_conditions.kind == "latest" and re.search(r"공지|게시글|게시물", query)) or (
            global_conditions.kind == "open" and (global_conditions.topic is None or global_conditions.topic in re.sub(r"\s+", "", query) or ("장학" in (global_conditions.topic or "") and "장학" in query))
        ):
            conditions = global_conditions.model_copy(deep=True)
            local_count = re.search(r"(?<!\d)(\d{1,2})\s*(?:개|건)", query)
            if local_count:
                conditions.limit = max(1, min(20, int(local_count[1])))
        query = re.sub(r"\d+\s*줄(?:로)?|체크리스트\s*(?:로|형식으로|형태로|처럼)|체크박스|표로", "", query).strip()
        required = ["school"]
        if target.department: required.append("department")
        if target.audiences: required.append("audience")
        if target.contexts: required.append("program_context")
        if target.grade: required.append("grade")
        if target.admission_year: required.append("admission_year")
        if target.instructor: required.append("instructor")
        if conditions.kind == "courses": required.extend(("year", "term", "level"))
        if conditions.kind == "open": required.extend(("application_start", "application_end"))
        if conditions.kind == "latest": required.extend(("published_at", "order", "limit"))
        plan.tasks.append(SearchTask(text=query, purpose=purpose_for(query), target=target, conditions=conditions, required_conditions=required))
    return plan
