"""다음 날 질문 테스트 (docs/superpowers/plans/2026-12-04-day-question.md)."""
from datetime import date

from django.db import IntegrityError, transaction
from django.test import TestCase

from accounts.models import User

from .dayquestion import QUESTIONS, lead, question_for, subject, when_word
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
