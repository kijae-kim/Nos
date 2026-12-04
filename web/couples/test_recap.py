"""계절·한 해 결산 테스트 (docs/superpowers/plans/2026-12-04-recap.md)."""
from datetime import date, datetime

from django.test import TestCase
from django.utils import timezone

from accounts.models import User

from .days import date_days, outings
from .models import Couple, Event, Photo

S, E = date(2026, 9, 1), date(2026, 11, 30)


class RecapDataMixin:
    def setUp(self):
        self.couple = Couple.objects.create(start_date=date(2025, 1, 1))
        self.a = User.objects.create_user("a", password="pw", couple=self.couple, nickname="하늘")
        self.b = User.objects.create_user("b", password="pw", couple=self.couple, nickname="바다")
        self.other = Couple.objects.create()
        self.c = User.objects.create_user("c", password="pw", couple=self.other, nickname="별")

    def event(self, day, end=None, scope=Event.SHARED, place="", couple=None, user=None, title="일정"):
        return Event.objects.create(
            couple=couple or self.couple, created_by=user or self.a, title=title,
            date=day, end_date=end, scope=scope, place=place,
        )

    def photo(self, day, couple=None, user=None, place=None, created=None):
        p = Photo.objects.create(
            couple=couple or self.couple, uploaded_by=user or self.a, image="photos/x.png", taken_on=day, place=place,
        )
        if created:
            Photo.objects.filter(pk=p.pk).update(created_at=created)
            p.refresh_from_db()
        return p


class DateDaysTests(RecapDataMixin, TestCase):
    def test_shared_event_and_photo_days_count_personal_does_not(self):
        self.event(date(2026, 9, 5))
        self.event(date(2026, 9, 6), scope=Event.PERSONAL)
        self.photo(date(2026, 9, 7))
        self.assertEqual(date_days(self.couple, S, E), {date(2026, 9, 5), date(2026, 9, 7)})

    def test_multi_day_event_is_clipped_to_period(self):
        self.event(date(2026, 11, 29), end=date(2026, 12, 2))
        self.assertEqual(date_days(self.couple, S, E), {date(2026, 11, 29), date(2026, 11, 30)})

    def test_outings_counts_multi_day_event_once(self):
        self.event(date(2026, 10, 1), end=date(2026, 10, 3))
        self.event(date(2026, 10, 10))
        self.assertEqual(len(date_days(self.couple, S, E)), 4)
        self.assertEqual(outings(self.couple, S, E), 2)

    def test_photo_without_taken_on_uses_upload_day(self):
        tz = timezone.get_current_timezone()
        self.photo(None, created=datetime(2026, 10, 20, 12, 0, tzinfo=tz))
        self.assertEqual(date_days(self.couple, S, E), {date(2026, 10, 20)})

    def test_other_couple_is_ignored(self):
        self.event(date(2026, 9, 5), couple=self.other, user=self.c)
        self.photo(date(2026, 9, 7), couple=self.other, user=self.c)
        self.assertEqual(date_days(self.couple, S, E), set())
