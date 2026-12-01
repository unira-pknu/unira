"""Match named campus menus and preserve identifiable evidence within a document."""

from __future__ import annotations

import re
from datetime import date, timedelta

from .query_transform import attendance_credit_question, normalize_search_terms


VOLUNTEER_CENTER = re.compile(r"사회\s*봉사\s*리더십\s*센터")
STUDY_PERIOD = re.compile(r"타\s*대학\s*(?:교류\s*)?수학\s*기간|(?:국내|국외)\s*(?:대학\s*)?교류\s*수학\s*기간")
_EXCHANGE_APPLICATION = re.compile(r"수학\s*희망\s*학기")
_EXCHANGE_NOTICE = re.compile(r"학점\s*교류|교류\s*(?:수학|신청)|타\s*대학.{0,16}교류")
_STUDENT_DEADLINE = re.compile(r"(?<![가-힣])학생\s*(?:의\s*)?(?:신청|접수)\s*(?:기한|마감(?:일시|일)?)\s*[:：]?\s*")
_EXCHANGE_DATE = re.compile(r"(?:20\d{2}\s*년?\s*[.\-/]?\s*)?\d{1,2}\s*[.\-/월]\s*\d{1,2}\s*[.일]?\s*(?:\([월화수목금토일]\))?(?:\s*\d{1,2}:\d{2})?")
_LEAVE_DURATION = re.compile(r"일반\s*휴학|(?:군(?:입대)?|병역)\s*휴학")
_RESEARCH_RULE = re.compile(r"(?<![가-힣A-Za-z0-9·ㆍ])([가-힣A-Za-z0-9·ㆍ]{2,30})\s*연구소\s*(?:의\s*)?운영\s*세칙")
_VOLUNTEER_FUNCTIONS = re.compile(r"봉사\s*실적|실적.{0,12}관리|관리.{0,12}실적|동아리.{0,10}봉사|봉사.{0,12}지원")
_STUDY_PERIOD_PASSAGE = re.compile(r"수학\s*기간[^\n]{0,160}연장")
_VOLUNTEER_PASSAGE = re.compile(r"봉사\s*실적\s*총괄\s*관리[\s\S]{0,100}동아리별")
_DIRECTOR_APPOINTMENT = re.compile(r"소장[^.!?\n]{0,100}(?:추천|임명)")


_CAMPUS_MENUS = (
    (r"시설.{0,14}(?:대관|빌리|빌릴)|(?:학교|대학).{0,8}시설.{0,8}(?:빌리|빌릴)", ("시설대관안내",)),
    (r"게시물\s*부착|포스터.{0,16}(?:붙|부착|검인)", ("게시물부착",)),
    (r"국제\s*학생증|\bISIC\b", ("국제학생증발급",)),
    (r"증명서.{0,18}(?:발급|뽑)|(?:무인|24시간).{0,12}발급기", ("제증명발급 안내",)),
    (r"교내.{0,15}주차|주차.{0,12}(?:정기권|요금)|정기\s*주차\s*권", ("주차요금",)),
    (r"백경이|뿌공이|교목|상징.{0,6}(?:나무|동물)", ("상징물",)),
    (r"워커\s*하우스", ("워커하우스",)),
    (r"역사\s*갤러리", ("부경대 역사갤러리",)),
    (r"(?:캠퍼스|대학)\s*투어|고등학교.{0,42}(?:입시|입학).{0,24}(?:접수|신청|전화|연락)", ("투어신청",)),
    (r"기록(?:관|물).{0,16}(?:기증|기부)|기증\s*자료.{0,16}(?:보존|보관)", ("기록물 기증 안내",)),
    (r"부경\s*언론\s*사|종이\s*신문.{0,18}(?:발행|몇\s*번|나오)", ("부경언론사",)),
    (r"도서관.{0,15}(?:소개|운영\s*시설|구성)", ("도서관",)),
    (r"학사\s*일정", ("학사일정",)),
    (r"체육진흥원", ("체육진흥원",)),
    (r"장애\s*학생\s*지원\s*센터", ("장애학생지원센터",)),
    (r"상대\s*평가|출석.{0,22}학점|학점.{0,22}출석", ("성적",)),
    (r"성적자율삭제", ("성적자율삭제",)),
    (r"(?:등록금|학비).{0,60}(?:현금\s*영수증|0\s*원|전액\s*감면)", ("등록금 납부 Q&A",)),
    (r"학적부|개명.{0,16}(?:이름|증빙|정정)", ("학적부기재사항",)),
    (VOLUNTEER_CENTER.pattern, ("사회봉사리더십센터",)),
    (r"사회\s*봉사(?!\s*리더십\s*센터)|봉사.{0,10}(?:교양|학점)", ("사회봉사과목 이수안내",)),
    (STUDY_PERIOD.pattern, ("타대학 이수학점 인정안내",)),
    (_EXCHANGE_APPLICATION.pattern, ("타대학 이수학점 인정안내",)),
    (r"학부제\s*전공\s*배정|전공\s*변경.{0,16}(?:정의|뜻|무엇|뭐)|(?:같은|동일)\s*학부.{0,28}(?:다른\s*전공|전공.{0,6}변경)", ("학부제 전공배정",)),
    (r"재입학", ("재입학",)),
    (r"국가\s*장학금?\s*(?:[IⅠ1]\s*유형|제?1\s*유형)|국가\s*장학금?.{0,8}첫\s*학기", ("국가장학",)),
    (r"교환학생.{0,24}(?:평점|자격|몇\s*학기)", ("교환학생프로그램",)),
    (r"(?:국내|타\s*대학).{0,15}학점\s*교류.{0,16}(?:지원|이수)", ("타대학 이수학점 인정안내",)),
)
_DEPARTMENT_MENUS = (
    (r"학사\s*일정", ("학사일정",)),
    (r"(?:컴퓨터공학(?:과|부|전공)|컴공).{0,24}(?:전공\s*(?:필수|공통)|전필|교과\s*과정|교육\s*과정)", ("컴퓨터공학전공",)),
    (r"연혁|학과.{0,8}역사|역사.{0,8}소개|정원|개명|이름.{0,10}바뀌|명칭.{0,8}변경|편제|개편|부임|신설|생겼",
     ("연혁", "학과연혁", "학과소개 및 입학관련 정보", "일반대학원 학과소개", "부경대학교 수산과학대학")),
    (r"사무실|(?:찾아)?오시는\s*길|(?:학과|전공|학부).{0,15}(?:전화|팩스|연락처)",
     ("오시는길", "오시는 길", "찾아오시는길", "찾아오시는 길", "찾아 오시는 길", "학과사무실", "전공사무실")),
    (r"학과\s*소개|전공\s*소개|학과\s*개요|정체성", ("학과 소개", "학과소개", "전공 소개", "전공소개", "학과개요")),
)
_FACILITIES = {
    "라일락": ("라일락", "미래관"),
    "다래락": ("다래락", "나비센터"),
    "들락날락": ("들락날락", "위드센터"),
    "한미락": ("한미락", "한미르관"),
    "라운지오": ("라운지오", "동원장보고관"),
}
_MEAL_HEADING = re.compile(r"(라일락|다래락|들락날락|한미락|라운지오)\s*\|?\s*구분\s*[/|]")
_MEAL_QUESTION = re.compile(r"식단|메뉴|식당|중식|석식|점심|저녁|정식")
_MEAL_DAY = re.compile(r"(\d{1,2})\s*월\s*(\d{1,2})\s*일")
_MEAL_ROW = re.compile(r"(?<![가-힣])(조식|중식|석식)(?:\s+(?:선택식|정식|일품|단품))?\s*[/|]\s*")
_MEAL_CELL = re.compile(r"[ \t]+[/|][ \t]+")
_MEAL_HOURS = re.compile(r"^(?:Open\s+\d{1,2}:\d{2}\s+Close\s+\d{1,2}:\d{2})(?:\s|$)", re.I)
_MAP_ROOM = re.compile(r"(?<![\w-])(\d{2,5}(?:-\d+)?[A-Za-z]?)\s*·\s*")
_MEAL_WEEK = re.compile(r"(\d{1,2})\s*\.\s*(\d{1,2})\s*\.?\s*(?:\([월화수목금토일]\))?\s*[~～–-]\s*(\d{1,2})\s*\.\s*(\d{1,2})")
_ENROLLMENT_APP = re.compile(r"수강\s*신청\s*앱")
_PORTAL_APP = re.compile(r"포털\s*앱")
_MOBILE = re.compile(r"앱|모바일|(?:휴대|스마트|핸드)\s*폰|(?<![가-힣])폰")
_FACULTY_FAMILY_RULE_TITLE = re.compile(r"교수.*자녀.*강의\s*수강.*성적\s*평가.*공정성")
_EXPLICIT_RULE_VERSION = re.compile(r"(?<!\d)(?:19|20)\d{2}\s*(?:년|학년도|[.\-/]\s*\d)|개정판|시행일")
_ARCHIVE_STORAGE = re.compile(r"기증\s*자료[^\n]{0,30}전용\s*서고")
_LIBRARY_DISCARD_RATE = re.compile(r"연간\s*폐기율")
_COURSE_SHARING_DEFINITION = re.compile(r"참여학부\s*\(과\)")
_ENROLLED_STUDENT = re.compile(r"(?:당해|해당)\s*학기에\s*등록한")
_ENROLLMENT_CERTIFICATE = re.compile(r"재학\s*증명서|다닌다는\s*증명서")
_TUITION_RECEIPT = re.compile(r"현금\s*영수증\s*발행\s*제외")
_ZERO_TUITION_REGISTRATION = re.compile(r"0\s*원이라도[^\n]{0,45}등록")
_CORE_COURSE_ROW = re.compile(r"전공\s*공통\s*\|")


def _course_evaluation_navigation(question: str) -> bool:
    """Recognize general navigation while leaving dated notices to ordinary search."""
    return bool(
        re.search(r"(?:강의|수업)\s*평가", question)
        and (_MOBILE.search(question) or re.search(r"포털|메뉴|경로|어디|어떻|방법|하는\s*법", question))
        and not _ENROLLMENT_APP.search(question)
        and not re.search(r"20\d{2}\s*(?:학년도|년|[-/]\s*[12])|공지|공고|기간|마감|기한|언제", question)
    )


def course_evaluation_app_mismatch(question: str, content: str) -> bool:
    """An enrollment-app-only passage cannot answer a portal or mobile navigation request."""
    return bool(
        _ENROLLMENT_APP.search(content)
        and not _PORTAL_APP.search(content)
        and _MOBILE.search(question)
        and _course_evaluation_navigation(question)
    )


_ARTICLE = r"제\s*(\d+)\s*조(?:\s*의\s*(\d+))?"
_ARTICLE_HEADING = re.compile(_ARTICLE + r"\s*[(（]")
_ASKED_DATE = re.compile(r"(?<!\d)((?:19|20)\d{2})\s*년(?:도)?(?:\s*(\d{1,2})\s*월(?:\s*(\d{1,2})\s*일)?)?")
_RULE_TITLE_DATE = re.compile(r"(?<!\d)((?:19|20)\d{2})\s*[.\-/년]\s*(\d{1,2})\s*[.\-/월]\s*(\d{1,2})(?!\d)")
_SHORT_RULE_DATE = re.compile(r"(?<!\d)(\d{2})\s*[.\-/]\s*(\d{1,2})\s*[.\-/]\s*(\d{1,2})(?!\d)|(?:개정\s*|\()(\d{2})(\d{2})(\d{2})(?!\d)")
_HISTORY_ROW = re.compile(r"(?<!\S)((?:19|20)\d{2})\s*[.년]\s*(\d{1,2})\s*[.월](?:\s*(\d{1,2})\s*[.일])?(?=\s|$)")


def research_rule_name(question: str) -> str | None:
    names = set(_RESEARCH_RULE.findall(question))
    return next(iter(names)) if len(names) == 1 else None


def keep_document_query(question: str) -> bool:
    """Preserve a source title and the related facts in a single lookup."""
    if re.search(r"[;\n]|그리고|별도로|아울러|비교", question):
        return False
    if any(not re.search(r"제외|빼고", clause) for clause in re.split(r"\?\s*(?=\S)", question)[1:]):
        return False
    return bool(
        research_rule_name(question)
        or STUDY_PERIOD.search(question)
        or _EXCHANGE_APPLICATION.search(question)
        or attendance_credit_question(question)
        or (len(set(_LEAVE_DURATION.findall(question))) >= 2 and re.search(r"기간|제한|산입", question))
        or rule_title_pattern(question)
        or "학부제 전공배정" in menu_titles(question)
        or (re.search(r"공고|공지", question) and re.search(r"첨부|붙임|파일명", question))
        or (VOLUNTEER_CENTER.search(question) and _VOLUNTEER_FUNCTIONS.search(question))
    )


def research_rule_mismatch(question: str, title: str) -> bool:
    wanted = research_rule_name(question)
    if not wanted or re.search(r"비교|차이", question):
        return False
    actual = research_rule_name(title)
    if not actual:
        return False
    if wanted.casefold() != actual.casefold():
        return True
    dates = set(_ASKED_DATE.findall(question)) | set(_RULE_TITLE_DATE.findall(question))
    editions = set(_RULE_TITLE_DATE.findall(title))
    if len(dates) != 1 or len(editions) != 1:
        return False
    return any(expected and int(expected) != int(value)
               for expected, value in zip(next(iter(dates)), next(iter(editions))))


def rule_title_pattern(question: str) -> str:
    """Identify a specific repository rule before generic ranking."""
    if name := research_rule_name(question):
        return f"%{name}%연구소%운영%세칙%"
    if re.search(r"직장\s*어린이집.{0,16}운영\s*세칙", question):
        return "%직장어린이집%운영세칙%"
    if re.search(r"다전공.{0,18}지침", question) and re.search(r"학생\s*설계\s*전공", question):
        return "%다전공%설치%운영%지침%"
    if re.search(r"소\s*단위\s*전공|마이크로\s*(?:전공|디그리)", question) and re.search(r"이수|수료|신청|운영\s*지침", question):
        return "%소단위전공%운영%지침%"
    if re.search(r"교직\s*과정", question) and not re.search(r"복수\s*전공", question):
        if re.search(r"신청|자격|선발", question):
            return "%교원양성%운영%지침%"
    if re.search(r"도서관.{0,12}(?:장서|도서|책).{0,8}(?:폐기|처분)", question):
        return "%도서관%장서%폐기%업무지침%"
    if re.search(r"전공.{0,10}(?:교육과정|교과목|수업).{0,14}(?:공유|나눠\s*쓰|공동\s*활용)", question) and re.search(r"규정|지침|공유제", question):
        return "%전공교육과정%공유제%지침%"
    if re.search(r"시설.{0,32}(?:사용|이용|빌리|빌릴|빌려)|(?:시설|공간)\s*대관", question) and re.search(r"허가|승인|허락", question) and re.search(r"지침|규정", question):
        return "%시설물%사용%허가%지침%"
    if re.search(r"학생\s*생활관", question) and re.search(r"외박.*수칙|수칙.*외박", question):
        return "%학생생활관%생활수칙%"
    if _ENROLLMENT_CERTIFICATE.search(question) and re.search(r"규정|지침", question):
        return "%학력증명서%발급%처리%지침%"
    if (_EXPLICIT_RULE_VERSION.search(question) or not re.search(r"자녀|부모", question)
            or not re.search(r"교수|부모의?\s*강의|부모님\s*강의", question)
            or not re.search(r"수강|필수\s*(?:교과)?과목|분반", question)):
        return ""
    return "%교수%자녀%강의%수강%성적%평가%공정성%"


def rule_edition_mismatch(question: str, title: str) -> bool:
    """Compare the requested month or day when a named rule has an edition date."""
    pattern = rule_title_pattern(question)
    if not pattern or not re.search(pattern.strip("%").replace("%", ".*"), title):
        return False
    requested = set(_ASKED_DATE.findall(question)) | set(_RULE_TITLE_DATE.findall(question))
    actual = set(_RULE_TITLE_DATE.findall(title))
    if not actual:
        for short in _SHORT_RULE_DATE.findall(title):
            y, m, d = short[:3] if short[0] else short[3:]
            actual.add(("20" + y, m, d))
    if len(requested) != 1 or len(actual) != 1:
        return False
    return any(expected and int(expected) != int(value)
               for expected, value in zip(next(iter(requested)), next(iter(actual))))


def article_passage(content: str, question: str, *, title: str = "") -> str:
    """Keep the requested article and its definitions or conditions together."""
    requested = set(re.findall(_ARTICLE, question))
    if (not requested and _FACULTY_FAMILY_RULE_TITLE.search(title) and rule_title_pattern(question)
            and re.search(r"필수\s*(?:교과)?과목|다른\s*분반|타\s*분반", question)
            and not re.search(r"신고|예외|단일\s*분반|분반(?:이|은|도)?\s*(?:없|하나|한\s*개)", question)):
        requested = {("3", "")}
    if len(requested) != 1:
        return ""
    headings = list(_ARTICLE_HEADING.finditer(content))
    for index, heading in enumerate(headings):
        if tuple(value or "" for value in heading.groups()) in requested:
            end = headings[index + 1].start() if index + 1 < len(headings) else len(content)
            return content[heading.start():end].strip()
    return ""


def history_passage(content: str, question: str, title: str) -> str:
    """Bind names and facts to the dates at the start of chronology rows."""
    if "연혁" not in title and "역사갤러리" not in re.sub(r"\s+", "", title):
        return ""
    requested = _ASKED_DATE.findall(question)
    fields = [{value for value in values if value} for values in zip(*requested)]
    if not fields or any(len(values) > 1 for values in fields):
        return ""
    wanted = [int(next(iter(values))) if values else None for values in fields]
    dates = list(_HISTORY_ROW.finditer(content))
    passages = []
    for index, match in enumerate(dates):
        actual = [int(value) if value else None for value in match.groups()]
        if any(expected is not None and expected != value for expected, value in zip(wanted, actual)):
            continue
        end = dates[index + 1].start() if index + 1 < len(dates) else len(content)
        # The legacy flattening includes year-only headings before some rows.
        passages.append(re.sub(r"\s+(?:19|20)\d{2}\s*$", "", content[match.start():end]).strip())
    return "\n".join(dict.fromkeys(passages))


def passage_cue(question: str, title: str) -> re.Pattern | None:
    """Identify the requested passage within a verified source title."""
    if title == "타대학 이수학점 인정안내" and STUDY_PERIOD.search(question):
        return _STUDY_PERIOD_PASSAGE
    if title == "타대학 이수학점 인정안내" and _EXCHANGE_APPLICATION.search(question):
        return re.compile(r"수학\s*희망\s*학기\s*2\s*개월\s*이전")
    if title == "상징물" and re.search(r"백경이|뿌공이", question):
        return re.compile(r"향유고래|부산\s*갈매기")
    if "워커하우스" in title and "사령부" in question:
        return re.compile(r"미\s*(?:제\s*)?8\s*군\s*사령부")
    if title == "사회봉사리더십센터" and _VOLUNTEER_FUNCTIONS.search(question):
        return _VOLUNTEER_PASSAGE
    if ("소장" in question and re.search(r"임명|추천", question)
            and research_rule_name(question) and research_rule_name(title)
            and not research_rule_mismatch(question, title)):
        return _DIRECTOR_APPOINTMENT
    if title == "기록물 기증 안내" and re.search(r"보존|보관", question):
        return _ARCHIVE_STORAGE
    if re.search(r"장서\s*폐기\s*업무\s*지침", title) and re.search(r"폐기율|퍼센트|비율|%", question):
        return _LIBRARY_DISCARD_RATE
    if re.search(r"전공교육과정\s*공유제", title) and re.search(r"정의|용어|명칭|뭐라고|무엇", question):
        return _COURSE_SHARING_DEFINITION
    if title == "성적" and attendance_credit_question(question):
        return re.compile(r"수업시간\s*(?:수\s*)?의\s*3분의\s*2|출석.{0,20}3분의\s*2")
    if title == "학부제 전공배정" and re.search(r"전공\s*변경|다른\s*전공", question):
        return re.compile(r"전공\s*변경.{0,30}최초로\s*배정")
    if re.search(r"시설물\s*사용\s*(?:및\s*)?허가", title) and rule_title_pattern(question):
        return re.compile(r"총무과가\s*이를\s*담당[^\n]{0,100}체육시설물은\s*체육진흥원")
    if re.search(r"생활관\s*생활수칙", title) and "외박" in question:
        return re.compile(r"외박.{0,130}생활관\s*홈페이지.{0,100}외박\s*대장")
    if re.search(r"학력증명서\s*발급\s*처리", title) and _ENROLLMENT_CERTIFICATE.search(question) and re.search(r"대상|요건|조건|누가|등록|어떤", question):
        return _ENROLLED_STUDENT
    if "등록금 납부 Q&A" in title:
        if re.search(r"현금\s*영수증", question):
            return _TUITION_RECEIPT
        if re.search(r"0\s*원|전액\s*감면", question):
            return _ZERO_TUITION_REGISTRATION
        if re.search(r"가상\s*계좌|두\s*번|나눠\s*(?:서\s*)?(?:내|납부)", question):
            return re.compile(r"금액이\s*정확히\s*일치.{0,55}분할\s*입금\s*불가")
    if title == "컴퓨터공학전공" and re.search(r"전공\s*(?:필수|공통)|전필", question):
        return _CORE_COURSE_ROW
    return None


def exchange_student_deadline_question(question: str, title: str) -> bool:
    return bool(_EXCHANGE_NOTICE.search(title) and _EXCHANGE_NOTICE.search(question)
                and re.search(r"신청|접수", question) and re.search(r"기한|마감|언제|몇\s*시|닫혔", question)
                and not re.search(r"추천|공문|대학.{0,8}제출|어디|제출처|신청\s*방법|장학", question))


def exchange_student_deadline_passage(content: str, question: str, title: str) -> str:
    """Keep a directly labelled student deadline separate from staff submission dates."""
    if not exchange_student_deadline_question(question, title):
        return ""
    student = _STUDENT_DEADLINE.search(content)
    if not student or not (deadline := _EXCHANGE_DATE.match(content, student.end())):
        return ""
    lines = [content[student.start():deadline.end()].strip()]
    if "휴학생" in question and (eligibility := re.search(r"휴학생[^\n.!?]{0,80}?교류[^\n.!?]{0,15}?불가", content)):
        lines.insert(0, eligibility[0])
    return "\n".join(lines)


def tuition_row_key(question: str) -> str:
    """Identify one regular-fee row only when the request supplies every key."""
    question = normalize_search_terms(question)
    if not re.search(r"등록금|입학금|수업료", question) or re.search(r"분할\s*납부|분납|회차|학과별", question):
        return ""
    if set(re.findall(r"[가-힣]{2,}대학교", question)) - {"부경대학교", "국립부경대학교"}:
        return ""
    parts = [
        set(re.findall(r"(?<!\d)(20\d{2})\s*(?:학년도|년|[-/])\s*([12])\s*(?:학기|(?=\s|$))", question)),
        set(re.findall(r"(?<![가-힣])(?:[가-힣]{2,12}대학원|학부)(?![가-힣])", question)),
        set(re.findall(r"(?<![가-힣])[가-힣]+계열(?:\s*\([가-힣·]+\))?", question)),
        set(re.findall(r"신입생|재학생", question)),
    ]
    if any(len(values) != 1 for values in parts):
        return ""
    (year, term), level, category, student = (next(iter(values)) for values in parts)
    category = re.sub(r"\s+", "", category)
    return f"{year}학년도 {term}학기 / {level} / {category} / 학생구분 {student}."


def tuition_passage(content: str, key: str) -> str:
    if not key:
        return ""
    row = re.escape("정규 등록금: " + key)
    amount = r"[\d,]+원"
    match = re.search(rf"{row}\s*입학금 {amount}, 수업료 {amount}, 총액 {amount}\."
                      r"(?:\s*공식 대조 상태: [a-z_]+\.)?", " ".join(content.split()))
    return match[0] if match else ""


def menu_titles(question: str, *, department: bool = False) -> list[str]:
    rules = _DEPARTMENT_MENUS if department else _CAMPUS_MENUS
    titles = [title for pattern, values in rules if re.search(pattern, question, re.IGNORECASE) for title in values]
    if not department and _course_evaluation_navigation(question):
        titles.append("강의평가")
    if not department and attendance_credit_question(question):
        titles.append("성적")
    if not department and re.search(r"택시|도로명|주소|지하철|환승|출구|부산역", question):
        campuses = [campus for campus in ("대연", "용당") if re.search(rf"{campus}\s*캠", question)]
        if len(campuses) == 1:
            titles.append(f"{campuses[0]}캠퍼스")
    return list(dict.fromkeys(titles))


def meal_facility(question: str) -> str | None:
    if not _MEAL_QUESTION.search(question):
        return None
    names = [name for name, aliases in _FACILITIES.items() if any(alias in question for alias in aliases)]
    return names[0] if len(names) == 1 else None


def meal_passage(content: str, facility: str) -> str:
    """Keep a named cafeteria's header and rows together in legacy flattened HTML."""
    for heading in _MEAL_HEADING.finditer(content):
        if heading[1] != facility:
            continue
        next_heading = _MEAL_HEADING.search(content, heading.end())
        passage = content[heading.start():next_heading.start() if next_heading else None]
        if len(passage) <= 4000:
            return passage.strip()
    return ""


def dated_meal_passage(passage: str, question: str, facility: str) -> str | None:
    """Select a date column only when the flattened header and meal cells align."""
    targets = {tuple(map(int, match)) for match in _MEAL_DAY.findall(question)}
    meals = [label for label, pattern in (("조식", r"조식|아침"), ("중식", r"중식|점심"), ("석식", r"석식|저녁"))
             if re.search(pattern, question)]
    if len(targets) != 1 or len(meals) > 1:
        return None
    rows = list(_MEAL_ROW.finditer(passage))
    header = passage[:rows[0].start()] if rows else ""
    dates = [tuple(map(int, match)) for match in _MEAL_DAY.findall(header)]
    month, day = next(iter(targets))
    date = f"{month}월 {day}일"
    found = []
    if (month, day) in dates and len(dates) == len(set(dates)):
        column = dates.index((month, day))
        for index, row in enumerate(rows):
            if meals and row[1] != meals[0]:
                continue
            end = rows[index + 1].start() if index + 1 < len(rows) else len(passage)
            cells = _MEAL_CELL.split(passage[row.end():end].strip().rstrip("/|").strip())
            if _MEAL_HOURS.match(cells[-1]):
                cells.pop()
            category = ""
            if len(cells) == len(dates) + 1 and cells[0] in {"정식", "일품", "특식", "단품"}:
                category = f" {cells.pop(0)}"
            if len(cells) == len(dates) and cells[column].strip():
                found.append(f"{date} {row[1]}{category} | {cells[column].strip()}")
    return f"{facility}\n" + "\n".join(found) if found else ""


def campus_room_passage(content: str, question: str, title: str) -> str:
    """Keep each campus-map room number with the label that follows it."""
    if not re.search(r"(?:대연|용당)캠퍼스\s*건물\s*안내", title) or not re.search(r"사무실|호실|방\s*번호", question):
        return ""
    rooms = list(_MAP_ROOM.finditer(content))
    matches = []
    compact_question = re.sub(r"\s+", "", question)
    for index, room in enumerate(rooms[:-1]):
        label = content[room.end():rooms[index + 1].start()].strip()
        if match := re.fullmatch(r"(.{2,35}?)\s*사무실", label):
            entity = re.sub(r"\s+", "", match[1])
            if entity in compact_question:
                matches.append(f"{room[1]}호 | {label}")
    return "\n".join(dict.fromkeys(matches))


def meal_date_mismatch(question: str, title: str, published_at: str) -> bool:
    if "식단표" not in title or not _MEAL_QUESTION.search(question):
        return False
    week = _MEAL_WEEK.search(title)
    dates = {(int(m), int(d)) for m, d in re.findall(r"(\d{1,2})\s*월\s*(\d{1,2})\s*일", question)}
    if week is None or len(dates) != 1:
        return False
    target = next(iter(dates))
    first_month, first_day, last_month, last_day = map(int, week.groups())
    start, end = (first_month, first_day), (last_month, last_day)
    if start > end:  # A December–January week spans the year boundary.
        return not (target >= start or target <= end)
    if not start <= target <= end:
        return True
    years = set(re.findall(r"(?<!\d)(20\d{2})\s*년", question))
    published = re.match(r"(20\d{2})-(\d{2})-", published_at)
    # An early January menu can be posted in December of the previous year.
    return bool(len(years) == 1 and published and abs(int(published[2]) - target[0]) < 11
                and published[1] not in years)


# The main homepage's 학사일정 page (main/31) is stored as one run-on line:
# "…논문 심사 완료. 시작 2026-12-11 / 종료 2026-12-11 . 2026학년도 학사일정:
# 제2학기 기말고사. 시작 2026-12-14 / 종료 2026-12-20 . …". Each event's
# dates follow its name, so the model read the 12-11 right before "기말고사"
# as the exam date (measured 2026-12-01). Chunk overlap also repeats
# fragments whose names are cut off ("3선. 시작 …").
_CALENDAR_EVENT = re.compile(
    r"(\d{4}학년도)\s*학사일정\s*:\s*([^.:\n]+?)\s*\.\s*시작\s*(\d{4}-\d{2}-\d{2})\s*/\s*종료\s*(\d{4}-\d{2}-\d{2})\s*\."
)
_WEEKDAYS = "월화수목금토일"


def _dated(day: str) -> str:
    try:
        return f"{day}({_WEEKDAYS[date.fromisoformat(day).weekday()]})"
    except ValueError:
        return day


def calendar_listing(content: str) -> str:
    """One "- 행사: 시작 ~ 종료" line per event of a run-on calendar page.

    Fragments without their "학사일정:" prefix are overlap leftovers whose
    name is cut off; the full event is listed elsewhere, so they are dropped.
    Other text is returned unchanged.
    """
    events = list(_CALENDAR_EVENT.finditer(content))
    if len(events) < 2:
        return content
    head, marker, _body = content.partition("본문:")
    if not marker:
        head = ""
    seen: set[tuple[str, str, str]] = set()
    lines: list[str] = []
    years: list[str] = []
    for match in events:
        year, name, start, end = match.groups()
        key = (name.strip(), start, end)
        if key in seen:
            continue
        seen.add(key)
        if year not in years:
            years.append(year)
        period = _dated(start) if start == end else f"{_dated(start)} ~ {_dated(end)}"
        lines.append(f"- {key[0]}: {period}")
    title = f"{'·'.join(years)} 학사일정 (행사: 날짜)"
    return f"{head}본문: {title}\n" + "\n".join(lines)



# "오늘 학식 메뉴 뭐야?" names neither a cafeteria nor a date, so the weekly
# menu (main/399) never joined the candidates and the answer fell back to the
# student-life guide PDF (measured 2026-12-01). These resolve the asked day and
# collect that day's column of every cafeteria from the week's menu.
_MENU_QUESTION = re.compile(r"학식|식단|메뉴|반찬|밥|중식|석식|조식|점심|저녁|아침")
_NOT_MENU = re.compile(r"위치|어디|운영\s*시간|몇\s*시|전화|번호|가격|얼마|메뉴얼|매뉴얼")
_RELATIVE_DAYS = (("그저께", -2), ("그제", -2), ("어제", -1), ("오늘", 0), ("내일", 1), ("모레", 2))


def menu_target_date(question: str, today: date) -> date | None:
    """The day a cafeteria-menu question asks about; today when none is named."""
    if not _MENU_QUESTION.search(question) or _NOT_MENU.search(question):
        return None
    if not (_MEAL_QUESTION.search(question) or "학식" in question or "밥" in question):
        return None
    days = set(_MEAL_DAY.findall(question))
    if len(days) > 1:
        return None
    if days:
        month, day = map(int, next(iter(days)))
        candidates = []
        for year in (today.year - 1, today.year, today.year + 1):
            try:
                candidates.append(date(year, month, day))
            except ValueError:
                pass
        return min(candidates, key=lambda value: abs((value - today).days)) if candidates else None
    for word, offset in _RELATIVE_DAYS:
        if word in question:
            return today + timedelta(days=offset)
    # Not "주간": the search planner may rewrite "학식 메뉴" as "주간 식단표".
    if re.search(r"이번\s*주|다음\s*주|지난\s*주|일주일|요일", question):
        return None
    return today


def menu_week_covers(title: str, published_at: str, target: date) -> bool:
    """Whether a weekly menu titled "…: 11. 30.(월) ~ 12. 4.(금)" includes the
    target day or the weekend right around it."""
    if "식단표" not in title:
        return False
    week = _MEAL_WEEK.search(title)
    published = re.match(r"(20\d{2})-(\d{2})-(\d{2})", published_at or "")
    if week is None or published is None:
        return False
    first_month, first_day, last_month, last_day = map(int, week.groups())
    posted = date(*map(int, published.groups()))
    try:
        start = date(posted.year + (1 if first_month < posted.month - 6 else 0), first_month, first_day)
        end = date(start.year + (1 if last_month < first_month else 0), last_month, last_day)
    except ValueError:
        return False
    return start - timedelta(days=2) <= target <= end + timedelta(days=2) and posted <= start + timedelta(days=1)


_MENU_NAMES = re.compile(r"라일락|다래락|들락날락|한미락|타보로|라운지오")
_MENU_HEADING = re.compile(r"구분\s*/")
_MENU_ROW = re.compile(r"(?<![가-힣])(조식|중식|석식)\s*(\([^)]{0,60}\))?\s*/")
_MENU_END = re.compile(r"/?\s*(?:Open\s+\d|\d{1,2}:\d{2}\s*[~～-]|☎|\*\s)")
# A day's cell ends with its kimchi side; the cell itself contains " / " too
# ("잡곡밥 / 현미밥", "발사믹 / 오렌지드레싱"), so " / " alone can't split days.
_MENU_CELL_END = re.compile(r"((?:깍두기|배추김치|열무김치|총각김치|김치|겉절이|석박지))\s*/\s*")


def merge_overlapping(bodies: list[str]) -> str:
    """Join consecutive chunks, dropping the text a chunk repeats from the last."""
    merged = ""
    for body in bodies:
        body = body.strip()
        tail = merged[-40:]
        if tail and tail in body:
            body = body[body.rindex(tail) + len(tail):]
        merged = f"{merged} {body}" if merged else body
    return merged


def _day_cells(row: str, count: int) -> list[str] | None:
    parts = _MENU_CELL_END.split(row)
    cells = ["".join(parts[index:index + 2]).strip(" /") for index in range(0, len(parts) - 1, 2)]
    if parts[-1].strip(" /"):
        cells.append(parts[-1].strip(" /"))
    return cells if len(cells) == count and all(cells) else None


def menu_day_digest(bodies: list[str], target: date, question: str, facility: str | None) -> str:
    """Every cafeteria's rows for the target day, or a closed-day note.

    Only rows whose day cells line up one-to-one with the date header are
    used; anything else is left out rather than risk another day's menu.
    """
    weekday = "월화수목금토일"[target.weekday()]
    label = f"{target.month}월 {target.day}일({weekday})"
    if target.weekday() >= 5:
        return f"{label}은 주말이라 주간 식단표(월–금)에 이 날짜의 식단이 없습니다."
    text = merge_overlapping(bodies)
    # The cafeteria is the last name right before "구분 /": the page intro
    # lists every cafeteria ("…한미락 (한식레스토랑) 미래관 라일락 레스토랑 구분").
    sections = []
    for heading in _MENU_HEADING.finditer(text):
        window = text[max(0, heading.start() - 30):heading.start()]
        names = list(_MENU_NAMES.finditer(window))
        if names:
            name = names[-1]
            # "타보로 (구.라운지오)": the old name in parentheses is not the label.
            if len(names) > 1 and re.search(r"\(\s*구\s*\.?\s*$", window[:name.start()]):
                name = names[-2]
            sections.append((name[0], window[name.start():].strip(), heading.start(), heading.end()))
    wanted = {facility, {"라운지오": "타보로"}.get(facility or "")} - {None, ""}
    meals = [name for name, pattern in (("조식", r"조식|아침"), ("중식", r"중식|점심"), ("석식", r"석식|저녁"))
             if re.search(pattern, question)]
    found, standing_blocks = [], []
    for index, (cafeteria, name, _start, body_start) in enumerate(sections):
        if wanted and cafeteria not in wanted:
            continue
        end = sections[index + 1][2] - 30 if index + 1 < len(sections) else len(text)
        body = text[body_start:max(body_start, end)]
        rows = list(_MENU_ROW.finditer(body))
        header = body[:rows[0].start()] if rows else body
        dates = [tuple(map(int, match)) for match in _MEAL_DAY.findall(header)]
        hours = re.search(r"(?:Open\s+\d{1,2}:\d{2}\s+Close\s+\d{1,2}:\d{2}|\d{1,2}:\d{2}\s*[~～-]\s*\d{1,2}:\d{2})", body)
        lines = []
        if dates and len(dates) == len(set(dates)) and (target.month, target.day) in dates:
            column = dates.index((target.month, target.day))
            for row_index, row in enumerate(rows):
                if meals and row[1] not in meals:
                    continue
                row_end = rows[row_index + 1].start() if row_index + 1 < len(rows) else len(body)
                cells_text = body[row.end():row_end]
                stop = _MENU_END.search(cells_text)
                cells = _day_cells(cells_text[:stop.start()] if stop else cells_text, len(dates))
                if cells:
                    price = f" {row[2]}" if row[2] else ""
                    lines.append(f"{row[1]}{price}: {cells[column]}")
        elif not dates and not rows and (facility or len(body) < 1500):
            # 다래락·타보로 list a standing menu, the same every day.
            standing = re.sub(r"/?\s*Open\s+\d{1,2}:\d{2}\s+Close\s+\d{1,2}:\d{2}\s*(?:☎\s*[\d-]+)?", " ", body)
            standing = re.split(r"\*\s|■", standing)[0]
            standing = re.sub(r"\s+", " ", standing).strip(" /")
            lines.append("(날짜와 관계없는 상시 메뉴) " + (standing[:600] + "…" if len(standing) > 600 else standing))
        if lines:
            block = f"[{name}]" + (f" 운영 {hours[0]}" if hours else "") + "\n" + "\n".join(lines)
            (standing_blocks if lines[0].startswith("(날짜와") else found).append(block)
    if found or standing_blocks:
        return f"{label} 교내 식당 식단 (주간 식단표에서 이 날짜 칸만 옮김)\n\n" + "\n\n".join(found + standing_blocks)
    return ""
