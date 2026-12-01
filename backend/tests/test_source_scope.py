from app.query_plan import SearchTask, target_for, conditions_for, purpose_for
from app.reviewed_campus_sources import source_rows
from app.source_scope import checked_rows, scope_reason


def task(question):
    return SearchTask(text=question, target=target_for(question), conditions=conditions_for(question), purpose=purpose_for(question))


def test_pknu_host_does_not_make_jeju_exchange_rules_general():
    row = {"title": "2023학년도 타 대학(제주대학교) 교류 수학 안내", "url": "https://www.pknu.ac.kr/main/95?no=1", "content": "공결은 제주대학교 교육혁신과로 신청"}
    assert scope_reason(row, task("공결 신청 방법")) is not None
    assert scope_reason(row, task("제주대학교 교류수학 공결 신청 방법")) is None


def test_named_exchange_excludes_another_track_and_season():
    question = task("2026년 하계 충남대학교 학점교류 학생 신청 마감")
    separate = {"title": "2026학년도 충남대학교 하계 혁신융합대학사업 학점교류 안내"}
    winter = {"title": "2026학년도 충남대학교 동계 학점교류 안내"}
    matching = {"title": "2026학년도 충남대학교 하계 학점교류 안내"}
    assert scope_reason(separate, question) == "different_exchange_track"
    assert scope_reason(winter, question) == "different_exchange_season"
    assert scope_reason(matching, question) is None


def test_exchange_school_aliases_reject_different_sender_and_recipient_universities():
    question = task("부경대 학생이 2026학년도 여름 충남대 학점교류 신청은 몇 시까지였어?")
    assert question.target.school == "충남대학교"
    assert scope_reason({"title": "<2026학년도 하계 충북대학교 학점교류 안내>"}, question) == "different_exchange_school"
    assert scope_reason({"title": "<2026학년도 하계 국립충남대학교 교류수학 안내>"}, question) is None
    assert scope_reason({"title": "<2024학년도 하계 한국교원대학교 교류수학 안내>"},
                        task("2024년 여름 인천대 교류수학 안내문 납부 은행")) == "different_exchange_school"


def test_program_attachment_must_match_explicit_year_and_semester():
    question = task("2024년 2학기 대학원혁신사업 DFC 프로젝트 신청서 계좌는 누구 명의야?")
    old = {"title": "대학원혁신프로그램 대학원생 모집",
           "metadata": {"archive_member_original_name": "2024-1학기 DFC 프로젝트 제출양식.hwp"}}
    newer = {"title": "2026-2학기 DFC 프로젝트 신청 안내"}
    assert scope_reason(old, question) == "different_document_term"
    assert scope_reason(newer, question) == "different_document_year"


def test_recent_capstone_attachment_does_not_borrow_another_event_form():
    question = task("최근 캡스톤디자인 경진대회 공지에 첨부된 신청서 파일명 알려줘")
    assert scope_reason({"title": "캡스톤디자인 분반 안내"}, question) == "different_capstone_event"
    assert scope_reason({"title": "캡스톤디자인 경진 대회 참여 안내"}, question) is None


def test_verified_notice_facts_are_bound_to_the_correct_source_and_period():
    cases = [
        ("2024년 여름 인천대 교류수학 안내문에서 수강료 납부 은행이랑 마감 시각을 찾아줘.",
         "신한은행", "2024년 6월 11일 16:00"),
        ("2026학년도 여름 충남대 학점교류 학생 접수는 4월 27일 몇 시에 닫혔어?",
         "2026년 4월 27일", "12:00"),
        ("2024년 2학기 대학원혁신사업 DFC 프로젝트 신청서에 적는 계좌는 누구 명의여야 하고 어떤 사본을 내야 해요?",
         "본인 명의", "통장 사본"),
        ("2026 PBS 영상 공모전에서 숏폼은 주제와 길이가 어떻게 정해져 있었어?", "1분", "공익광고"),
        ("2026년 다문화·탈북학생 멘토링 멘토 모집에서 희망근로지 신청도 해야 했어요?", "희망근로지", "필요가 없"),
    ]
    for question, value, qualifier in cases:
        rows = source_rows(question)
        assert len(rows) == 1, question
        assert scope_reason(rows[0], task(question)) is None
        assert value in rows[0]["content"] and qualifier in rows[0]["content"]
    assert not source_rows("2026년 2학기 DFC 프로젝트 신청서 계좌는 누구 명의여야 해요?")


def test_explicit_edition_and_meal_week_are_checked():
    older = {"title": "도서관 운영세칙(개정2025.07.02.)"}
    assert scope_reason(older, task("2026년 6월 도서관 운영세칙의 면제 조건")) == "different_document_year"
    week = {"title": "교내 식당 주간 식단표: 9. 12.(월) ~ 9. 16.(금)", "metadata": {"published_at": "2022-09-08"}}
    assert scope_reason(week, task("2022년 9월 13일 라일락 점심 메뉴")) is None
    assert scope_reason(week, task("2022년 9월 19일 라일락 점심 메뉴")) == "different_meal_week"


def test_named_research_rule_preserves_the_institute_and_amendment_month():
    question = task("2025년 3월 개정 방재연구소 운영세칙의 소장 임명 기준은?")
    current = {"title": "국립부경대학교 공학연구원 방재연구소 운영세칙(2025.03.24. 개정)"}
    later = {"title": "국립부경대학교 공학연구원 방재연구소 운영세칙(개정 2025.06.05.)"}
    different = {"title": "국립부경대학교 한국유엔평화연구소 운영세칙(2025.03.24. 개정)"}
    assert scope_reason(current, question) is None
    assert scope_reason(later, question) == "different_research_rule"
    assert scope_reason(different, question) == "different_research_rule"


def test_course_evaluation_app_must_match_mobile_navigation():
    old_notice = {"title": "2020학년도 2학기 강의평가 실시 안내",
                  "content": "PC는 학사행정정보시스템, 모바일은 수강신청 앱으로 접속하세요."}
    current_guide = {"title": "강의평가",
                     "content": "포털 앱에서 종합정보서비스 → 강의평가를 선택하세요."}
    question = task("폰으로 강의평가 하려면 부경대 포털 앱에서 어느 메뉴로 들어가요?")
    assert scope_reason(old_notice, question) == "different_course_evaluation_app"
    assert scope_reason(current_guide, question) is None
    assert scope_reason(old_notice, task("2020학년도 2학기 강의평가 모바일 앱 메뉴는?")) is None
    assert scope_reason(old_notice, task("PC에서 강의평가는 어디로 들어가요?")) is None


def test_named_foreign_program_notice_can_describe_its_graduate_audience():
    from app.query_transform import transform_query
    question = "2025년 일본 도쿄해양대 프로그램의 신청 대상과 제출 서류"
    rewritten = transform_query(question)
    assert "도쿄해양대" in rewritten and "동경해양대학" in rewritten
    assert transform_query(rewritten) == rewritten
    row = {"title": "동경해양대학2026년도4월 석사과정 OQEANOUS Plus CP 석사생 모집 안내",
           "content": "모집 대상은 석사과정 지원자입니다.", "metadata": {"applicable_school": "동경해양대학"}}
    assert scope_reason(row, task(question)) is None
    assert checked_rows([row], task(question))[0]["metadata"]["request_document_lookup"] is True
    assert scope_reason(row, task("학부생인 제가 도쿄해양대 프로그램에 지원할 수 있나요?")) is not None
    assert scope_reason(row, task("교환학생 신청 대상과 제출 서류")) is not None


def test_naming_the_home_university_does_not_disable_audience_guards():
    row = {"title": "부경대학교 대학원 장학 프로그램 공고"}
    assert scope_reason(row, task("부경대학교 장학 프로그램 신청 대상")) == "restricted_audience"


def test_a_partial_institution_name_does_not_disable_audience_guards():
    row = {"title": "동경해양대학2026년도 석사과정 모집 안내"}
    assert scope_reason(row, task("해양대 프로그램 신청 대상")) == "restricted_audience"


def test_capstone_event_support_is_not_the_general_student_application():
    row = {"title": "2026학년도 2학기 캡스톤디자인 성과발표회 지원사업 신청 안내",
           "content": "지원대상: 캡스톤디자인 교과목 운영 학부(과). 신청서를 공문 제출"}
    assert scope_reason(row, task("캡스톤디자인 신청 방법")) == "different_program_context"
    assert scope_reason(row, task("캡스톤디자인 성과발표회 지원사업 신청 방법")) is None
    general = {"title": "캡스톤디자인 운영 안내", "content": "신청팀은 경진대회에 참가해야 합니다."}
    assert scope_reason(general, task("캡스톤디자인 신청 방법")) is None


def test_international_freshman_dormitory_notice_is_not_general():
    row = {"title": "2026학년도 외국인 특별전형 신·편입학 합격자 안내", "content": "기숙사 신청과 결핵증명서"}
    assert scope_reason(row, task("기숙사 신청 자격")) == "restricted_audience"
    assert scope_reason(row, task("외국인 신입생 기숙사 신청 자격")) is None


def test_one_major_selection_rule_cannot_be_generalized():
    row = {"title": "전과 세부 선발기준", "content": "위성정보융합공학전공 전입 선발 직전 2개 학기 2.50 이상"}
    assert scope_reason(row, task("전과 신청 자격")) == "department_specific_rule"
    common = {"title": "전과에 관한 규정", "content": "1개 학기 이상 이수한 학생이 신청할 수 있다"}
    assert scope_reason(common, task("전과 신청 자격")) is None


def test_department_must_match_metadata_even_if_title_mentions_computer():
    row = {"title": "컴퓨터공학전공 관련 수강신청", "metadata": {"department_id": "humanbio"}}
    assert scope_reason(row, task("컴공 최신 공지 3개")) == "different_department"


def test_catalog_can_list_restricted_notices_without_claiming_eligibility():
    row = {"title": "외국인 대학원생 장학 안내", "metadata": {"department_id": "ce"}}
    assert scope_reason(row, task("컴공 최신 공지 3개")) is None
    assert scope_reason(row, task("컴공 장학금 신청 자격")) == "restricted_audience"


def test_emergency_exception_requires_explicit_context():
    row = {"title": "외국인 학생 휴학", "content": "감염병 확산에 따라 국내 입국이 어려운 경우 증빙 없이 신청"}
    assert scope_reason(row, task("외국인 학생 휴학 방법")) == "conditional_exception"
    assert scope_reason(row, task("감염병으로 입국이 어려운 외국인 학생 휴학 방법")) is None


def test_compatible_sources_keep_scope_and_condition_evidence():
    rows = checked_rows([{"title": "휴복학 안내", "content": "공통 절차"}], task("휴학 신청 방법"))
    assert rows[0]["metadata"]["validated_target"]["school"] == "부경대학교"
    assert "신청자격" in rows[0]["metadata"]["applicability_note"]


def test_completion_credits_do_not_establish_application_eligibility():
    row = {"title": "다전공 안내", "content": "이수조건 부전공 21학점 복수전공 36학점"}
    assert scope_reason(row, task("복수전공 신청 자격")) == "completion_not_application_eligibility"
    row["content"] += " 신청자격 1개 학기 이상 이수한 학생"
    assert scope_reason(row, task("복수전공 신청 자격")) is None


def test_explicit_grade_and_cohort_mismatch():
    row = {"title": "복수전공 안내", "metadata": {"applicable_grades": [3, 4]}}
    assert scope_reason(row, task("26학번 2학년 복수전공 신청 자격")) == "different_grade"


def test_internship_lodging_is_not_the_university_dormitory():
    row = {"title": "한국해양과학기술원 하계 현장실습 운영 안내", "content": "기숙사는 근무지 40km 이내 거주자 이용 불가"}
    assert scope_reason(row, task("기숙사 신청 자격")) == "different_program_context"
    assert scope_reason(row, task("한국해양과학기술원 현장실습 기숙사 신청 자격")) is None


def test_syllabus_with_generic_reason_word_is_not_absence_policy():
    row = {"title": "사유와표현", "metadata": {"source_dataset": "pknu_syllabus"}, "content": "과목 개요"}
    assert scope_reason(row, task("공결로 인정되는 사유")) == "different_document_purpose"


def test_individual_syllabus_is_not_a_major_curriculum_comparison():
    row = {"title": "2026-1 컴퓨터공학개론", "metadata": {"source_dataset": "pknu_syllabus"}, "content": "강의계획서"}
    assert scope_reason(row, task("컴퓨터공학전공 전공필수 과목")) == "different_document_purpose"
    assert scope_reason(row, task("컴퓨터공학개론 강의계획서 평가 방법")) is None


def test_sibling_majors_with_the_same_dataset_are_still_distinct():
    row = {"title": "컴퓨터공학전공 교과과정", "metadata": {"department_id": "ce"}, "content": "전공필수 목록"}
    assert scope_reason(row, task("인공지능전공 전공필수 과목")) == "different_major"
    assert scope_reason(row, task("컴퓨터공학전공 전공필수 과목")) is None


def test_infection_exception_does_not_replace_general_absence_reasons():
    row = {"title": "출석인정 신청 안내", "content": "감염 증상은 진단서 제출, 백신 접종 차수별 1회만 가능"}
    assert scope_reason(row, task("공결 신청 방법")) == "conditional_exception"


def test_non_degree_language_course_rules_are_not_general_student_rules():
    row = {"title": "국립부경대학교 한국어연수과정 운영 지침", "content": "질병 1개월 미만 결석"}
    assert scope_reason(row, task("공결 인정 사유")) == "different_program_context"


def test_future_amendment_is_not_current_policy():
    from datetime import datetime
    from app.query_plan import KST
    row = {"title": "학사운영 규정(개정 2027.07.01.)"}
    request = task("공결 인정 사유")
    request.conditions.as_of = datetime(2026, 11, 7, tzinfo=KST)
    assert scope_reason(row, request) == "future_amendment"
    request.conditions.kind = "latest"
    assert scope_reason(row, request) is None  # An announcement can describe a future amendment.


def test_admission_table_section_does_not_apply_to_enrolled_students():
    row = {"title": "학생생활관 입실생 선발지침", "content": "수시전형 합격자 정시전형 합격자 편입생 합격자 신청기간"}
    assert scope_reason(row, task("재학생 기숙사 신청 자격")) == "restricted_student_section"


def test_spreadsheet_row_instructor_and_term_are_checked():
    row = {"title": "개설 교과목", "metadata": {"structured_table": {"kind": "spreadsheet", "rows": [
        {"fields": {"staff_name": "오정은", "course_name": "수리학및실험", "year": "2026", "term": "2"}}]}}}
    request = task("2026년 2학기 유승호 교수님 소프트웨어공학 강의실")
    assert scope_reason(row, request) == "different_instructor"
    row["metadata"]["structured_table"]["rows"][0]["fields"]["staff_name"] = "유승호"
    request.conditions.term = "1"
    assert scope_reason(row, request) == "different_course_term"


def test_old_unstructured_spreadsheet_cannot_establish_professor_course_relation():
    row = {"title": "개설 교과목", "content": "유승호 수리학및실험", "metadata": {"source_ext": ".xlsx"}}
    assert scope_reason(row, task("유승호 교수님 소프트웨어공학 강의실")) == "unverified_spreadsheet_instructor"
def test_reviewed_forms_keep_ordinary_audience_checks_for_personal_application():
    text = "2026년 다문화·탈북학생 멘토링 멘토용 자기소개서는 최대 몇 글자까지 쓰나요?"
    rows = source_rows(text)
    assert len(rows) == 1
    assert "300자" in rows[0]["content"]
    assert scope_reason(rows[0], task(text)) is None
    personal = text + " 제가 지원할 수 있나요?"
    assert scope_reason(rows[0], task(personal)) == "restricted_audience"


def test_credit_exchange_wording_keeps_the_matching_archived_guide():
    text = "2024년 여름 인천대학교 계절학기 학점교류 학번은 언제 문자로 알려주나요?"
    rows = source_rows(text)
    assert len(checked_rows(rows, task(text))) == 1
    assert rows[0]["metadata"]["archive_member_original_name"].endswith("안내문.hwp")
