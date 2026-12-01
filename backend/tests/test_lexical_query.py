"""Keyword-search query: every word is AND-ed, so question-framing words must go."""

import unittest

from app.query_transform import transform_query
from app.retrieval import _lexical_fallback_query, _lexical_query_text, _query_term_groups


def lexical(question):
    return _lexical_query_text(question, _query_term_groups(question))


class LexicalFallbackTests(unittest.TestCase):
    def test_named_volunteer_center_does_not_trigger_a_broad_volunteering_query(self):
        self.assertEqual(lexical("사회 봉사 리더십 센터는 동아리 봉사를 지원하나요?"),
                         '사회봉사리더십센터 OR "사회 봉사 리더십 센터"')
        self.assertIn('"봉사활동 학점"', lexical("사회봉사과목 교양 학점은?"))

    def test_voluntary_grade_deletion_uses_the_official_topic(self):
        expected = '자율삭제 OR "성적 자율삭제" OR "성적 자율 삭제"'
        for question in ("성적자율삭제 평점", "성적 빼기 신청한 과목", "학점 포기 기록"):
            with self.subTest(question=question):
                self.assertEqual(lexical(question), expected)

    def test_tuition_installments_match_official_and_colloquial_labels(self):
        for question in (
            "등록금 분납 방법",
            "등록금 분할 납부 방법",
            "등록금을 나누어 내는 방법",
            "학비를 여러 번에 나눠서 낼 수 있나요?",
        ):
            with self.subTest(question=question):
                self.assertEqual(lexical(question), '분할납부 OR "분할 납부" OR 분납')
        self.assertEqual(lexical("등록금 납부 안내"), "등록금")
        self.assertNotIn("분할납부", lexical("기숙사비를 나눠 내는 방법"))

    def test_specific_topics_do_not_fan_out_to_common_terms(self):
        for question, required, broad in (
            ("포털 앱에서 강의평가 메뉴가 어디예요?", "강의평가", "포털"),
            ("온라인 공개강좌 학점은 최대 몇 학점이야?", "공개강좌", "이수학점"),
            ("학생생활관 외박 신청은 어디서 해?", "외박신청", "학생생활관"),
        ):
            with self.subTest(question=question):
                query = lexical(question)
                self.assertIn(required, query)
                self.assertNotIn(broad, query.split(" OR "))

    def test_graduation_credits_do_not_search_all_credit_bearing_documents(self):
        for question in ("졸업하려면 총 몇 학점?", "2024학년도 입학생 컴공 졸업학점 기준", "컴퓨터·인공지능공학부 졸업요건"):
            with self.subTest(question=question):
                query = lexical(question)
                self.assertIn("졸업소요학점", query)
                self.assertNotIn("학점", query.split(" OR "))
                self.assertNotIn("컴퓨터·인공지능공학부", query.split(" OR "))
                self.assertNotIn("졸업작품", query)

    def test_degree_deferral_does_not_expand_to_all_graduation_documents(self):
        for question in ("졸업유예 신청 기간", "학사학위취득유예 신청"):
            query = lexical(question)
            self.assertIn("학사학위취득유예", query)
            self.assertNotIn("졸업논문", query)
            self.assertNotIn("졸업작품", query)

    def test_department_contact_requires_both_the_department_and_office_words(self):
        query = lexical("컴퓨터·인공지능공학부 사무실 연락처")
        for branch in query.split(" OR "):
            self.assertEqual(4, branch.count('"'))
            self.assertTrue(any(name in branch for name in ("컴퓨터", "인공지능")))
        self.assertIn('"학부사무실"', query)

    def test_leave_procedure_uses_application_and_form_terms_without_bare_leave(self):
        query = lexical("휴학 신청 방법과 신청 마감일")
        self.assertIn("휴학신청", query)
        self.assertIn("휴학원", query)
        self.assertNotIn("휴학", query.split(" OR "))
        self.assertNotIn('"휴학 신청"', query)
        self.assertNotIn('"휴학 및 복학"', query)

    def test_shuttle_topic_does_not_require_campus_names_with_inflected_suffixes(self):
        query = lexical("대연캠퍼스에서 용당캠퍼스로 가는 셔틀버스 이용 방법")
        self.assertIn("셔틀버스", query)
        self.assertNotIn("대연캠퍼스", query)
        self.assertNotIn("용당캠퍼스", query)

    def test_explicit_regular_registration_does_not_search_other_stages(self):
        expected = '본수강신청 "2025학년도 1학기" OR 본수강신청 "2025 1학기"'
        self.assertEqual(lexical("2025학년도 1학기 학부 본수강신청 기간"), expected)
        self.assertEqual(lexical("2025년 1학기 본 수강 신청은 며칠까지였어?"), expected)
        self.assertIn('"2025학년도 2학기"', lexical("2025년 2학기 본수강신청 기간"))
        self.assertIn("수강신청", lexical("본수강신청 기간").split(" OR "))
        self.assertIn("수강신청", lexical("수강신청 기간").split(" OR "))

    def test_named_exchange_document_uses_literal_institution_and_academic_year(self):
        question = "<2026학년도 1학기 타 대학 교류 수학 안내(연세대학교)> / 1. [연세대학교] 2026학년도 1학기 국내교환학생(타대생)을 위한 학사안내 내용을 알려줘"
        self.assertEqual(lexical(question), "연세대학교 2026학년도")

    def test_academic_year_suffix_is_not_removed_as_a_particle(self):
        self.assertIn("2026학년도", _lexical_fallback_query("2026학년도 강의편람 내용"))

    def test_notice_label_before_academic_year_does_not_strip_its_suffix(self):
        for prefix in ("[필독]", "[공지]"):
            with self.subTest(prefix=prefix):
                query = _lexical_fallback_query(prefix + "2026학년도 강의편람 내용")
                self.assertIn("2026학년도", query)

    def test_multiple_institutions_are_not_arbitrarily_reduced_to_one(self):
        query = _lexical_fallback_query("2026학년도 연세대학교 고려대학교 교류 안내")
        self.assertIn("연세대학교", query)
        self.assertIn("고려대학교", query)

    def test_question_words_are_dropped_from_the_topic(self):
        # 2026-11-03: "학사경고 기준" matched 0 chunks; "학사경고" alone found the guideline.
        self.assertEqual(lexical("학사경고 기준"), "학사경고")
        self.assertEqual(lexical("학사경고 받는 기준이랑 받으면 어떻게 돼?"), "학사경고")
        self.assertEqual(lexical("학생증 재발급 방법"), "학생증 재발급")

    def test_question_words_stay_when_nothing_specific_is_left(self):
        # A bare common word would scan most of the table; keep the AND narrower.
        self.assertEqual(lexical("기준"), "기준")
        self.assertEqual(_lexical_fallback_query("졸업 기준"), "졸업 기준")


class DepartmentScopeTests(unittest.TestCase):
    # 2026-11-11: "컴퓨터·인공지능공학부" alone matched 21,077 chunks and timed out;
    # AND-ed with the topic it is 313 chunks.
    NAMES = ("컴공", "컴퓨터·인공지능공학부", "컴퓨터인공지능공학부")

    def test_department_is_and_ed_with_the_topic(self):
        # Office questions use the letterhead phrases (department AND office word).
        for question in ("컴퓨터공학과 사무실이 어디야?", "컴퓨터·인공지능공학부 사무실 위치"):
            with self.subTest(question=question):
                for branch in lexical(question).split(" OR "):
                    self.assertTrue(any(name in branch for name in ("컴퓨터", "인공지능")))
                    self.assertIn("사무실", branch)

    def test_honorific_and_list_words_go_next_to_the_department(self):
        self.assertEqual(lexical("컴퓨터공학과 교수님 목록"), " OR ".join(f"{name} 교수" for name in self.NAMES))

    def test_department_never_stands_alone_in_a_topic_query(self):
        # Graduation questions search compound terms only; the department filter
        # of the rag search scopes them (see the graduation test above).
        query = lexical("컴공 졸업요건")
        self.assertIn("졸업소요학점", query)
        self.assertNotRegex(query, r"(^| OR )(컴공|컴퓨터·인공지능공학부|컴퓨터인공지능공학부)( OR |$)")

    def test_department_alone_skips_the_keyword_search(self):
        self.assertEqual(lexical("컴공"), "")
        self.assertEqual(lexical("컴공 위치"), "")

    def test_list_words_stay_without_a_department(self):
        # Bare "교수" matches 112k chunks; keep the narrower AND.
        self.assertEqual(lexical("교수님 목록"), "교수님 목록")


class PortalTermTests(unittest.TestCase):
    def test_portal_searches_the_system_name_and_address(self):
        # 2026-11-11: "부경대 포털 주소" matched neither "포털시스템" nor the URL token.
        query = lexical("부경대학교 포털 주소")
        self.assertIn("포털시스템", query)
        self.assertIn("portal.pknu.ac.kr", query)
        self.assertNotRegex(query, r"(^| OR )포털( OR |$)")


class CreditExchangeTermTests(unittest.TestCase):
    def test_credit_exchange_is_not_a_credits_question(self):
        # 2026-11-10: "학점교류" searched "학점 OR 소요학점 OR 이수학점" and timed out.
        self.assertNotIn("학점", [term for term, _ in _query_term_groups("충북대학교 학점교류 신청 방법")])
        self.assertEqual(lexical("충북대학교 학점교류 신청 방법"), "충북대학교 학점교류 신청")

    def test_a_real_credits_question_about_exchange_still_counts(self):
        self.assertIn("학점", [term for term, _ in _query_term_groups("학점교류 학점 인정 몇 학점까지")])


class DormitoryTermTests(unittest.TestCase):
    def test_dormitory_searches_the_school_word(self):
        # 2026-11-06: "기숙사" alone ranked exchange notices about other universities' dorms first.
        query = transform_query("기숙사 신청은 어떻게 해?")
        self.assertIn("학생생활관", query)
        self.assertEqual(lexical(query), "학생생활관")
        self.assertIn("생활관", [term for term, _ in _query_term_groups(query)])


if __name__ == "__main__":
    unittest.main()
