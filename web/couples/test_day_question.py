"""다음 날 질문 테스트 (docs/superpowers/plans/2026-12-04-day-question.md)."""
from datetime import date

from django.db import IntegrityError, transaction
from django.test import TestCase

from accounts.models import User

from .dayquestion import QUESTIONS, lead, pick_card, question_for, subject, when_word
from .models import Couple, DayNote, Event, Photo

TODAY = date(2026, 12, 4)  # 금요일


class DayQuestionMixin:
    def setUp(self):
        self.couple = Couple.objects.create(start_date=date(2025, 1, 1))
        self.a = User.objects.create_user("a", password="pw", couple=self.couple, nickname="하늘")
        self.b = User.objects.create_user("b", password="pw", couple=self.couple, nickname="바다")
        self.other = Couple.objects.create()
        self.c = User.objects.create_user("c", password="pw", couple=self.other, nickname="별")

    def event(self, day, end=None, scope=Event.SHARED, place="", title="일정", couple=None, user=None):
        return Event.objects.create(
            couple=couple or self.couple, created_by=user or self.a, title=title,
            date=day, end_date=end, scope=scope, place=place,
        )

    def photo(self, day, couple=None):
        return Photo.objects.create(couple=couple or self.couple, uploaded_by=self.a, image="photos/x.png", taken_on=day)

    def note(self, day, user, text=None, asked=True, question="질문"):
        return DayNote.objects.create(couple=user.couple, date=day, user=user, text=text, asked=asked, question=question)


class WordingTests(DayQuestionMixin, TestCase):
    def test_subject_josa(self):
        self.assertEqual(subject("준호"), "준호가")
        self.assertEqual(subject("하늘"), "하늘이")
        self.assertEqual(subject("Kim"), "Kim가")

    def test_when_word(self):
        self.assertEqual(when_word(date(2026, 12, 3), TODAY, False), "어제")
        self.assertEqual(when_word(date(2026, 12, 2), TODAY, False), "그저께")
        self.assertEqual(when_word(date(2026, 12, 1), TODAY, False), "지난 화요일")
        self.assertEqual(when_word(date(2026, 12, 3), TODAY, True), "이번")

    def test_lead(self):
        self.assertEqual(lead("어제", "성수"), "어제 성수에서")
        self.assertEqual(lead("어제", ""), "어제")

    def test_same_question_for_date(self):
        self.assertEqual(len(QUESTIONS), 8)
        d = date(2026, 12, 3)
        self.assertEqual(question_for(d, "어제"), question_for(d, "어제"))
        self.assertNotEqual(question_for(d, "어제"), question_for(date(2026, 12, 2), "어제"))
        self.assertEqual(question_for(d, "어제"), "어제 " + QUESTIONS[d.toordinal() % 8])

    def test_daynote_unique(self):
        self.note(date(2026, 12, 3), self.a)
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.note(date(2026, 12, 3), self.a)


def q(day, lead_words):
    return f"{lead_words} {QUESTIONS[day.toordinal() % 8]}"


class PickTests(DayQuestionMixin, TestCase):
    D3, D2, D1 = date(2026, 12, 3), date(2026, 12, 2), date(2026, 12, 1)

    def test_yesterday_shared_event_asks(self):
        self.event(self.D3, place="성수")
        card = pick_card(self.couple, self.a, TODAY)
        self.assertEqual(card.day, self.D3)
        self.assertEqual(card.question, q(self.D3, "어제 성수에서"))
        n = DayNote.objects.get()
        self.assertEqual((n.user, n.date, n.asked, n.text, n.question), (self.a, self.D3, True, None, card.question))

    def test_title_when_no_place(self):
        self.event(self.D3, title="전시")
        self.assertEqual(pick_card(self.couple, self.a, TODAY).question, q(self.D3, "어제 전시에서"))

    def test_no_place_word(self):
        self.photo(self.D3)
        self.assertEqual(pick_card(self.couple, self.a, TODAY).question, q(self.D3, "어제"))

    def test_personal_only_not_asked(self):
        self.event(self.D3, scope=Event.PERSONAL)
        self.assertIsNone(pick_card(self.couple, self.a, TODAY))

    def test_outside_window(self):
        self.event(TODAY)
        self.event(date(2026, 11, 30))
        self.assertIsNone(pick_card(self.couple, self.a, TODAY))

    def test_photo_day_first(self):
        self.event(self.D3)
        self.event(self.D1)
        self.photo(self.D1)
        self.assertEqual(pick_card(self.couple, self.a, TODAY).day, self.D1)

    def test_recent_when_equal(self):
        self.event(self.D1)
        self.event(self.D3)
        self.assertEqual(pick_card(self.couple, self.a, TODAY).day, self.D3)

    def test_never_reask_after_skip(self):
        self.event(self.D3)
        self.note(self.D3, self.a, text="")
        self.assertIsNone(pick_card(self.couple, self.a, TODAY))

    def test_calendar_note_not_asked_again(self):
        self.event(self.D3)
        self.note(self.D3, self.a, text="좋았어요", asked=False)
        self.assertIsNone(pick_card(self.couple, self.a, TODAY))

    def test_card_persists_until_answered(self):
        self.event(self.D3)
        first = pick_card(self.couple, self.a, TODAY)
        again = pick_card(self.couple, self.a, date(2026, 12, 5))
        self.assertEqual(again.note.pk, first.note.pk)
        self.assertEqual(again.question, first.question)
        self.assertEqual(DayNote.objects.count(), 1)

    def test_pick_twice_same_row(self):
        self.event(self.D3)
        pick_card(self.couple, self.a, TODAY)
        pick_card(self.couple, self.a, TODAY)
        self.assertEqual(DayNote.objects.count(), 1)

    def test_partner_shares_question(self):
        self.event(self.D3)
        self.note(self.D3, self.b, question="바다가 받은 질문")
        self.assertEqual(pick_card(self.couple, self.a, TODAY).question, "바다가 받은 질문")

    def test_partner_answered_flag(self):
        self.event(self.D3)
        self.note(self.D3, self.b, text="회전초밥")
        self.assertTrue(pick_card(self.couple, self.a, TODAY).partner_answered)

    def test_week_cap_blocks_third_date(self):
        # 주 11-30(월)~12-06(일). 이미 두 날짜를 물었다
        self.note(date(2026, 11, 30), self.b)
        self.note(self.D1, self.b)
        self.event(self.D3)
        self.assertIsNone(pick_card(self.couple, self.a, TODAY))

    def test_week_cap_allows_already_asked_date(self):
        self.note(date(2026, 11, 30), self.b)
        self.note(self.D1, self.b)
        self.event(self.D1)
        self.assertEqual(pick_card(self.couple, self.a, TODAY).day, self.D1)

    def test_week_cap_ignores_calendar_notes(self):
        self.note(date(2026, 11, 30), self.b, text="글", asked=False)
        self.note(self.D1, self.b, text="글", asked=False)
        self.event(self.D3)
        self.assertEqual(pick_card(self.couple, self.a, TODAY).day, self.D3)

    def test_week_cap_counts_date_week(self):
        today = date(2026, 12, 1)  # 화
        self.note(date(2026, 11, 24), self.b)
        self.note(date(2026, 11, 25), self.b)
        self.event(date(2026, 11, 29))  # 일요일: 11-23~29 주, 이미 두 날짜
        self.assertIsNone(pick_card(self.couple, self.a, today))
        self.event(date(2026, 11, 30))  # 월요일: 다음 주
        self.assertEqual(pick_card(self.couple, self.a, today).day, date(2026, 11, 30))

    def test_trip_asked_on_end_day(self):
        self.event(self.D1, end=self.D3, place="제주")
        card = pick_card(self.couple, self.a, TODAY)
        self.assertEqual(card.day, self.D3)
        self.assertEqual(card.question, q(self.D3, "이번 제주에서"))

    def test_trip_in_progress_not_asked(self):
        self.event(self.D1, end=date(2026, 12, 5))
        self.assertIsNone(pick_card(self.couple, self.a, TODAY))

    def test_trip_photo_counts_for_end_day(self):
        self.event(date(2026, 11, 30), end=self.D2)
        self.photo(self.D1)
        self.event(self.D3)
        self.assertEqual(pick_card(self.couple, self.a, TODAY).day, self.D2)

    def test_no_partner(self):
        self.event(self.D3, couple=self.other, user=self.c)
        self.assertIsNone(pick_card(self.other, self.c, TODAY))

    def test_other_couple_isolated(self):
        self.event(self.D3, couple=self.other, user=self.c)
        self.assertIsNone(pick_card(self.couple, self.a, TODAY))
        # 다른 커플의 질문은 한 주 셈에 들지 않는다
        self.note(date(2026, 11, 30), self.c)
        self.note(self.D1, self.c)
        self.event(self.D3)
        self.assertEqual(pick_card(self.couple, self.a, TODAY).day, self.D3)
