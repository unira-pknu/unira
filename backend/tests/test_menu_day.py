"""menu_day_digest: the asked day's column of the weekly cafeteria menu."""

from datetime import date

from app.document_focus import menu_day_digest, menu_target_date, menu_week_covers

TUESDAY = date(2026, 12, 1)

# Shape of the stored main/399 page (2026-11-30 week), split into overlapping chunks.
INTRO = ("■ 대연캠퍼스 O 미 래 관 --라일락(한식레스토랑) O 장보고관--타보로(양식레스토랑) "
         "O 다래락--학생식당 (정식, 한식, 분식, 양식) ■ 용당캠퍼스 O 한미르관---한미락 (한식레스토랑) ")
LILAC = ("미래관 라일락 레스토랑 구분 / Monday / Tuesday / Wednesday / Thursday / Friday / 운영정보 "
         "11월 30일 / 12월 1일 / 12월 2일 / 12월 3일 / 12월 4일 중식 (학생, 교직원: 5,500원) / "
         "잡곡밥 / 현미밥 소고기미역국 돈육김치볶음 발사믹 / 오렌지드레싱 깍두기 / "
         "잡곡밥 / 현미밥 콩나물국 닭데리야끼조림 발사믹 / 키위드레싱 배추김치 / "
         "잡곡밥 / 현미밥 고추장찌개 짬뽕불고기 배추김치 / "
         "잡곡밥 / 현미밥 시락국 닭갈비볶음 배추김치 / "
         "잡곡밥 / 현미밥 짬뽕국 탕수육 배추김치 / Open 11:20 Close 14:00 ☎ 629-7515 * 원료수급 사정 ")
DARAE = ("다래락 학생식당 구분 / 메뉴 / 운영 정보 한식 / · 돼지국밥 :5,500 원 / Open 9:00 Close 18:30 "
         "☎ 629-7707 분식 / · 김밥 :2,500 원 * 결제 키오스크 ")
TABORO = "장보고관 타보로 (구.라운지오) 구분 / 메뉴 / 운영 정보 파스타 / 알리올리오 :8,500 / Open 11:00 Close 20:00 "


def test_each_cafeteria_gets_only_the_asked_day():
    text = menu_day_digest([INTRO + LILAC, DARAE + TABORO], TUESDAY, "오늘 학식 메뉴 뭐야?", None)
    assert text.startswith("12월 1일(화)")
    assert "[라일락 레스토랑]" in text
    assert "콩나물국 닭데리야끼조림" in text
    assert "소고기미역국" not in text and "고추장찌개" not in text
    assert "[다래락 학생식당]" in text and "돼지국밥" in text and "김밥" in text
    assert "[타보로 (구.라운지오)]" in text
    assert "한미락" not in text.split("\n\n", 1)[1].split("\n")[0]


def test_named_cafeteria_and_weekend():
    text = menu_day_digest([INTRO + LILAC, DARAE], date(2026, 12, 3), "라일락 점심", "라일락")
    assert "시락국" in text and "다래락" not in text
    assert "주말" in menu_day_digest([INTRO + LILAC], date(2026, 12, 5), "학식", None)


def test_cells_that_do_not_line_up_are_left_out():
    broken = LILAC.replace("배추김치 / 잡곡밥 / 현미밥 시락국", "잡곡밥 / 현미밥 시락국")
    assert "콩나물국" not in menu_day_digest([INTRO + broken], TUESDAY, "오늘 라일락 메뉴", "라일락")


def test_target_day_and_week():
    assert menu_target_date("오늘 학식 메뉴 뭐야?", TUESDAY) == TUESDAY
    assert menu_target_date("내일 점심 뭐 나와?", TUESDAY) == date(2026, 12, 2)
    assert menu_target_date("12월 3일 다래락 저녁", TUESDAY) == date(2026, 12, 3)
    assert menu_target_date("오늘 교내 식당 주간 식단표 메뉴", TUESDAY) == TUESDAY
    for question in ("학식 위치 어디야", "이번 주 학식 메뉴", "전자출결시스템 메뉴얼", "졸업 요건"):
        assert menu_target_date(question, TUESDAY) is None
    title = "교내 식당 주간 식단표: 2026. 11. 30.(월) ~ 12. 4.(금)"
    assert menu_week_covers(title, "2026-11-26T00:00:00+09:00", TUESDAY)
    assert not menu_week_covers(title, "2026-11-26T00:00:00+09:00", date(2026, 12, 8))
    assert not menu_week_covers("교내 식당 주간 식단표: 11. 30.(월) ~ 12. 4.(금)", "2025-11-27T00:00:00+09:00", TUESDAY)
