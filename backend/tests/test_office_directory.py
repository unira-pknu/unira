import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.office_directory import _directory, lookup
from app.routers.ask import _ask_events, ask
from app.schemas import AskRequest


@pytest.mark.parametrize(("question", "expected", "excluded"), [
    ("영어영문학부 사무실 위치와 전화번호 알려줘", ("인문사회과학동 1027호", "수업·학사 051-629-5371", "장학·비교과 프로그램 051-629-5370"), ("5383",)),
    ("영어 영문학과 사무실 전화번호 알려줘", ("영어영문학부", "051-629-5371", "051-629-5370"), ("1027호",)),
    ("영어영문학부가 어디에 있어?", ("대연캠퍼스 인문사회경영관(C25)",), ("1027호", "인문사회과학동", "051-629")),
    ("간호학과 위치와 연락처 알려줘", ("장영실관(C12)", "051-629-5780"), ("308호",)),
    ("간호학과 위치와 사무실 전화번호 알려줘", ("장영실관(C12)", "051-629-5780"), ("308호",)),
    ("간호학과 사무실 전화번호와 위치 알려줘", ("장영실관 308호", "051-629-5780"), ()),
    ("화학공학과 건물 위치", ("공학1관(E13)", "공학2관(E21)"), ("1121호", "사무실")),
    ("화학공학과 학과 건물과 사무실은 어디야?", ("공학1관(E13)", "공학2관(E21)", "화학공학과 사무실은", "1121호"), ()),
    ("컴공 몇 호관이야?", ("누리관(A13)", "웅비관(A12)"), ("2131호", "1320호")),
    ("간호학과에 직접 방문하려면 캠퍼스·건물·호수가 어디인지, 대표 전화번호는 무엇인지 공식 안내를 근거로 각각 알려줘.",
     ("장영실관 308호", "051-629-5780"), ("5789",)),
    ("경영학부 사무실 위치랑 전화번호 알려줘", ("709호", "졸업 051-629-5715", "수강 051-629-5717"), ("5709",)),
    ("총무과 어디야?", ("본관 503호",), ("미래관", "5111")),
    ("국제교류본부 대표 번호가 뭐예요?", ("051-629-6915",), ("6901", "미래관")),
    ("국제교류부 전화번호 알려줘", ("051-629-6901",), ("6915",)),
    ("컴퓨터·인공지능공학부 사무실 연락처가 어떻게 되나요?", ("051-629-6261", "051-629-6263"), ("2131호",)),
    ("대연캠퍼스 도서관 위치와 대표 전화번호가 궁금해요.", ("용소로 45", "051-629-6702~6706"), ("신선로", "5254")),
    ("용당캠퍼스 공학도서관 전화번호 알려줘", ("051-629-5254~5255",), ("6702", "신선로")),
    ("미디어커뮤니케이션학부 사무실 위치와 연락처 알려줘", ("언론정보전공", "351호", "미디어ICT공학전공", "507호", "4620"), ()),
    ("미디어커뮤니케이션학부의 미디어ICT공학전공 사무실은 어디에 있어?", ("507호",), ("351호", "5475")),
    ("컴공 사무실 가려면 어디야?", ("누리관", "2131호"), ("6263",)),
    ("생태공학전공 사무실 위치", ("210호", "210A호", "출처별"), ()),
    ("AXIC자유전공학부 사무실 위치와 전화번호 알려줘", ("2027학년도 신설", "공식 안내에서 찾을 수 없습니다"), ("6868",)),
])
def test_named_office_facts_are_cited(question, expected, excluded):
    result = lookup(question)
    assert result is not None
    assert all(value in result.answer for value in expected)
    assert all(value not in result.answer for value in excluded)
    assert all(f"[{i}]" in result.answer for i, _ in enumerate(result.rows, start=1))


@pytest.mark.parametrize("question", [
    "부산대학교 간호학과 연락처", "간호학과 교수실 전화번호", "2023년 간호학과 위치",
    "총무과 위치와 도서관 전화번호", "국제교류본부 전화번호랑 교환학생 자격 알려줘",
    "도서관 운영시간", "영어영문학부 교수실 전화번호", "부경대학교 학과사무실 연락처",
    "패션디자인학과 건물 위치",
])
def test_queries_with_other_scope_keep_regular_search(question):
    assert lookup(question) is None


def test_single_location_reply_is_one_cited_sentence():
    result = lookup("영어영문학부는 어디에 있어?")
    assert result is not None
    assert result.answer == "영어영문학부에서 사용하는 건물은 **대연캠퍼스 인문사회경영관(C25)**입니다. [1]"
    assert len(result.rows) == 1


def test_catalog_supports_audit_question_wording_for_every_record():
    names, _ = _directory()
    records = {record["name"] for record in names.values()}
    assert len(records) >= 179
    for name in records:
        question = f"부경대학교 {name}의 공식 대표 전화번호나 대표 내선은 무엇이고, 방문하는 경우 어느 캠퍼스·건물·호실로 가야 하나요?"
        result = lookup(question)
        assert result is not None, name
        assert all(row["url"].startswith(("http://", "https://")) for row in result.rows), name


def test_json_and_stream_return_same_office_facts_without_calling_model():
    state = SimpleNamespace(settings=SimpleNamespace(openai_model="test", max_chars_per_chunk=500),
                            openai=Mock(), system_prompt="test")
    question = "재무과 대표 전화번호와 사무실 위치 알려줘"
    response = ask(AskRequest(question=question, include_evidence=True), state=state, user_id="audit")
    events = list(_ask_events(state=state, user_id="audit", question=question, chat_history=[]))
    last = json.loads(events[-1][len("data: "):])
    assert response.answer == last["answer"]
    assert response.answer.startswith("재무과의 위치는 ")
    assert "대표 051-629-5134" in response.answer and "본관 401호" in response.answer
    assert response.evaluation_evidence["answer_mode"] == "direct"
    assert not response.evaluation_evidence["generation"]["invalid_citation_indices"]
    assert all(source.uri == "https://www.pknu.ac.kr/main/279" for source in response.sources)
    state.openai.chat.completions.create.assert_not_called()


def test_safety_office_accepts_spoken_room_number_and_uses_department_source():
    result = lookup("안전공학전공 사무실에 찾아갈 때 캠퍼스 건물하고 문에 적힌 방 번호를 알려줘.")
    assert result is not None
    assert "대연캠퍼스 나래관(A23) 423호" in result.answer
    assert [row["url"] for row in result.rows] == ["http://safety.pknu.ac.kr/safety/2067"]
