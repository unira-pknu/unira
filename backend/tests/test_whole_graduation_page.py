"""A department 졸업요건 page joins as one whole, always-kept passage."""

from app.retrieval import _DEPARTMENT_GUIDE_TOPICS, _whole_graduation_pages


def _row(index, body, title="졸업요건", source="src_grad"):
    return {"id": f"{source}-{index}", "source_id": source, "title": title, "chunk_index": index,
            "content": f"문서제목: {title}\n본문: {body}", "metadata": {}}


def test_chunks_merge_without_the_repeated_overlap():
    overlap = "3) ( 편입생 ) 교양교육과정 이수 불요 ※ 단 , 비동일계 편입학생은 선수과목을 이수하여야 한다 ."
    rows = [
        _row(2, f"{overlap} {overlap} 5. 졸업자격인증제 캡스톤디자인 Ⅰ , Ⅱ 이수 26 학번부터 TOEIC 650점"),
        _row(1, f"졸업소요학점 132 학점 전공 81 학점 {overlap}"),
    ]
    merged = _whole_graduation_pages(rows)
    assert len(merged) == 1 and merged[0]["_focused_document"] and merged[0]["_whole_page"]
    body = merged[0]["content"].split("\n본문: ", 1)[1]
    assert body.index("132 학점") < body.index("캡스톤디자인") < body.index("TOEIC")
    assert body.count("비동일계 편입학생") == 1


def test_other_pages_are_left_alone():
    rows = [_row(0, "교수 목록", title="교수진", source="src_faculty"),
            *(_row(index, "x" * 10, source="src_long") for index in range(7))]
    assert _whole_graduation_pages(rows) == rows


def test_toeic_and_capstone_questions_reach_the_graduation_page():
    graduation = next(pattern for pattern, words in _DEPARTMENT_GUIDE_TOPICS if words == ("졸업요건",))
    for question in ("컴퓨터공학과 졸업요건", "컴공 26학번 졸업하려면 토익 필요해?", "졸업 자격 인증 뭐야", "졸업하려면 캡스톤 들어야 돼?"):
        assert graduation.search(question)
    assert not graduation.search("졸업식 언제야")
