"""별의 질문 테스트 (docs/superpowers/plans/2026-12-04-star-question.md)."""
from collections import Counter

from django.test import TestCase

from .star_questions import BY_ID, QUESTIONS, fill


class StarDataTests(TestCase):
    def test_eighty_questions_with_draft_counts(self):
        self.assertEqual(len(QUESTIONS), 80)
        self.assertEqual([q.id for q in QUESTIONS], list(range(1, 81)))
        self.assertEqual(set(BY_ID), set(range(1, 81)))
        c = Counter(q.branch for q in QUESTIONS)
        self.assertEqual((c["us"], c["me"], c["partner"]), (31, 24, 25))
        self.assertTrue({q.period for q in QUESTIONS} <= {"", "lt1", "1to3", "3plus"})

    def test_poems_keep_original_and_work(self):
        poems = [q for q in QUESTIONS if q.quote]
        self.assertEqual(len(poems), 4)
        self.assertEqual({q.source for q in poems}, {"윤동주", "김소월"})
        self.assertTrue(all(q.work for q in poems))
        self.assertFalse(any("「" in q.text for q in QUESTIONS))

    def test_fill_particles(self):
        self.assertEqual(fill("{상대}가 웃던 날, {상대}를 보며, {상대}에게", "준호"),
                         "준호가 웃던 날, 준호를 보며, 준호에게")
        self.assertEqual(fill("{상대}가 {상대}를", "하늘님"), "하늘님이 하늘님을")
        self.assertEqual(fill("{상대} 덕분에", "Sam"), "Sam 덕분에")


# ---------- Task 2: 언제 오나 ----------
from datetime import date, datetime, timedelta  # noqa: E402

from django.utils import timezone  # noqa: E402

from .test_recap import RecapDataMixin  # noqa: E402

M = date(2026, 12, 7)  # 월요일


def week_index(monday):
    return (monday.toordinal() - 1) // 7


class StarMixin(RecapDataMixin):
    def setUp(self):
        super().setUp()
        self.age(self.couple, 200)
        self.age(self.other, 200)

    def age(self, couple, days):
        tz = timezone.get_current_timezone()
        start = M - timedelta(days=days)
        type(couple).objects.filter(pk=couple.pk).update(created_at=datetime(start.year, start.month, start.day, 12, tzinfo=tz))
        couple.refresh_from_db()

    def dates(self, n, before=M):
        for i in range(n):
            self.event(before - timedelta(days=1 + i * 2))

    def note(self, user, qid, asked_on, text=None, kept=False, rnd=1):
        from .models import StarNote
        return StarNote.objects.create(couple=self.couple, user=user, question_id=qid, round=rnd,
                                       asked_on=asked_on, text=text, kept=kept)


class WhenTests(StarMixin, TestCase):
    def test_segment_by_last_four_weeks(self):
        from .starquestion import segment
        self.dates(3)
        self.assertEqual(segment(self.couple, M), "rare")
        self.event(M - timedelta(days=20))
        self.assertEqual(segment(self.couple, M), "weekend")
        for i in range(8):
            self.event(M - timedelta(days=2 + i * 2))
        self.assertEqual(segment(self.couple, M), "often")
        # 그 주 안(월요일 이후)의 데이트는 세지 않는다
        self.assertEqual(segment(self.other, M), "rare")

    def test_new_couple_is_weekend(self):
        from .starquestion import segment
        self.age(self.couple, 10)
        self.assertEqual(segment(self.couple, M), "weekend")

    def test_star_day_fixed_and_in_week(self):
        from .starquestion import star_day
        for k in range(6):
            monday = M + timedelta(weeks=k)
            d = star_day(self.couple, monday)
            self.assertEqual(d, star_day(self.couple, monday))
            self.assertTrue(monday <= d <= monday + timedelta(days=6))

    def test_often_skips_every_other_week(self):
        from .starquestion import star_day
        self.event(M - timedelta(days=200), end=M + timedelta(days=200))
        start = M if week_index(M) % 2 == 0 else M + timedelta(weeks=1)
        for pair in range(4):
            a = star_day(self.couple, start + timedelta(weeks=pair * 2))
            b = star_day(self.couple, start + timedelta(weeks=pair * 2 + 1))
            self.assertEqual((a is None) + (b is None), 1)

    def test_quiet_when_three_of_last_four_untouched(self):
        from .starquestion import quiet
        for i, qid in enumerate((1, 2, 3, 4)):
            day = M - timedelta(days=7 * (4 - i))
            self.note(self.a, qid, day, text="" if qid == 1 else None)
            self.note(self.b, qid, day, text="답" if qid == 4 else None)
        self.assertTrue(quiet(self.couple, M))
        from .models import StarNote
        StarNote.objects.filter(user=self.a, question_id=2).update(kept=True)
        self.assertFalse(quiet(self.couple, M))

    def test_quiet_couple_gets_star_every_other_week(self):
        from .starquestion import star_day
        self.dates(6)  # 습관이 없으면 주 한 번인 커플
        for i, qid in enumerate((1, 2, 3, 4)):
            day = M - timedelta(days=35 - 7 * i)
            self.note(self.a, qid, day)
            self.note(self.b, qid, day)
        mate = M + timedelta(weeks=1) if week_index(M) % 2 == 0 else M - timedelta(weeks=1)
        self.assertEqual((star_day(self.couple, M) is None) + (star_day(self.couple, mate) is None), 1)
