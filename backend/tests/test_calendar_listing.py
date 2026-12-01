"""calendar_listing: one dated line per event of the run-on 학사일정 page."""

import unittest

from app.document_focus import calendar_listing
from app.generation import _format_source_block

# Shape of the stored main/31 chunk: a cut-off overlap fragment first,
# repeated fragments, then the events with their dates after the names.
RUN_ON = (
    "문서제목: 학사일정\n분류: 대학생활\n파일명: main_31_2026.json\n"
    "본문: 작 2026-09-21 / 종료 2026-09-29 . 2026학년도 학사일정: 제2학기 수업일수 1/3선. "
    "작 2026-09-21 / 종료 2026-09-29 . "
    "2026학년도 학사일정: 제2학기 보강지정. 시작 2026-12-08 / 종료 2026-12-11 . "
    "2026학년도 학사일정: 제2학기 대학원 학위청구 논문 심사 완료. 시작 2026-12-11 / 종료 2026-12-11 . "
    "2026학년도 학사일정: 제2학기 기말고사. 시작 2026-12-14 / 종료 2026-12-20 . "
    "2026학년도 학사일정: 제2학기 기말고사. 시작 2026-12-14 / 종료 2026-12-20 . "
    "2026학년도 학사일정: 동계방학."
)


class CalendarListingTest(unittest.TestCase):
    def test_each_event_gets_its_own_dates(self):
        text = calendar_listing(RUN_ON)
        self.assertIn("- 제2학기 기말고사: 2026-12-14(월) ~ 2026-12-20(일)", text)
        self.assertIn("- 제2학기 대학원 학위청구 논문 심사 완료: 2026-12-11(금)", text)
        self.assertIn("- 제2학기 보강지정: 2026-12-08(화) ~ 2026-12-11(금)", text)
        self.assertEqual(text.count("기말고사"), 1)

    def test_header_is_kept_and_cut_fragments_are_dropped(self):
        text = calendar_listing(RUN_ON)
        self.assertTrue(text.startswith("문서제목: 학사일정\n"))
        self.assertNotIn("작 2026-09-21", text)
        self.assertNotIn("동계방학", text)

    def test_other_text_is_unchanged(self):
        table = "본문: 학사내용 | 2026학년도(안) | 2025학년도\n제2학기 기말고사 | 12.14~12.20 | 12.15~12.21"
        self.assertEqual(calendar_listing(table), table)
        one = "본문: 2026학년도 학사일정: 제2학기 기말고사. 시작 2026-12-14 / 종료 2026-12-20 ."
        self.assertEqual(calendar_listing(one), one)

    def test_answer_context_uses_the_listing(self):
        block = _format_source_block([{"content": RUN_ON, "title": "학사일정", "metadata": {}}], 1000,
                                     "2026 기말고사 일정")
        self.assertIn("- 제2학기 기말고사: 2026-12-14(월) ~ 2026-12-20(일)", block)


if __name__ == "__main__":
    unittest.main()
