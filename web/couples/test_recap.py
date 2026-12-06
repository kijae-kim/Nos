"""계절·한 해 결산 테스트 (docs/superpowers/plans/2026-12-04-recap.md)."""
from datetime import date, datetime
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User

from .days import date_days, outings
from .models import Couple, DayCover, Event, Photo, Taste
from .recap import available, build, current_card, period_for

S, E = date(2026, 9, 1), date(2026, 11, 30)


class RecapDataMixin:
    def setUp(self):
        # 결산 공개일(입춘 2027-02-04) 전이라도 결산 자체를 시험할 수 있게 공개일을 앞당긴다
        self.open_patch = patch("couples.recap.OPEN_FROM", date(2000, 1, 1))
        self.open_patch.start()
        self.addCleanup(patch.stopall)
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

    def taste(self, category, title, created, couple=None):
        t = Taste.objects.create(couple=couple or self.couple, author=self.a, category=category, title=title)
        tz = timezone.get_current_timezone()
        Taste.objects.filter(pk=t.pk).update(created_at=datetime(created.year, created.month, created.day, 12, tzinfo=tz))
        t.refresh_from_db()
        return t

    def autumn_data(self):
        """가을 2026: 데이트한 날 9/12, 10/3, 10/4, 11/15."""
        self.cafe = self.taste(Taste.PLACE, "성수 카페", date(2026, 10, 3))
        self.event(date(2026, 9, 12), place="성수", title="전시")
        self.event(date(2026, 10, 3), place=" 성수 ")
        self.event(date(2026, 10, 4), place="연남")
        self.event(date(2026, 11, 15))
        self.p1 = self.photo(date(2026, 10, 3), place=self.cafe)
        self.p2 = self.photo(date(2026, 10, 3))
        self.photo(date(2026, 11, 15))
        self.taste("음악", "노래1", date(2026, 9, 20))
        self.taste("음악", "노래2", date(2026, 10, 20))
        self.taste("영화", "영화1", date(2026, 11, 1))
        self.taste("책", "책1", date(2026, 8, 10))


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


class PeriodTests(TestCase):
    def test_seasons(self):
        p = period_for("autumn", 2026)
        self.assertEqual((p.start, p.end, p.opens_on, p.title, p.name),
                         (date(2026, 9, 1), date(2026, 11, 30), date(2026, 12, 1), "2026년 가을", "가을"))
        # 봄은 입춘(2월 4일)부터
        self.assertEqual((period_for("spring", 2026).start, period_for("spring", 2026).opens_on), (date(2026, 2, 4), date(2026, 6, 1)))
        self.assertEqual(period_for("summer", 2026).opens_on, date(2026, 9, 1))

    def test_winter_crosses_year_and_leap_day(self):
        self.assertEqual(period_for("winter", 2026).start, date(2026, 12, 1))
        # 겨울은 입춘 전날까지, 입춘에 열린다 (사용자 결정 2026-12-07)
        self.assertEqual(period_for("winter", 2026).end, date(2027, 2, 3))
        self.assertEqual(period_for("winter", 2026).opens_on, date(2027, 2, 4))

    def test_ipchun_splits_february(self):
        from .recap import _season_of
        self.assertEqual(_season_of(date(2027, 2, 3)), "winter")
        self.assertEqual(_season_of(date(2027, 2, 4)), "spring")

    def test_year_opens_on_last_day(self):
        p = period_for("year", 2026)
        self.assertEqual((p.start, p.end, p.opens_on, p.title, p.name),
                         (date(2026, 1, 1), date(2026, 12, 31), date(2026, 12, 31), "2026년", "한 해"))

    def test_unknown_kind(self):
        with self.assertRaises(ValueError):
            period_for("monsoon", 2026)


class RecapBuildTests(RecapDataMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.autumn_data()
        self.period = period_for("autumn", 2026)

    def test_none_before_open_and_with_too_few_days(self):
        self.assertIsNone(build(self.couple, self.period, date(2026, 11, 30)))
        self.event(date(2026, 10, 1), couple=self.other, user=self.c)
        self.assertIsNone(build(self.other, self.period, date(2026, 12, 1)))

    def test_counts(self):
        r = build(self.couple, self.period, date(2026, 12, 1))
        self.assertEqual((r.days, r.outings, r.photo_count), (4, 4, 3))
        self.assertEqual(r.top_places[0], ("성수", 2))
        self.assertIn(("성수 카페", 1), r.top_places)
        self.assertIn(("연남", 1), r.top_places)
        self.assertEqual(r.best_day, date(2026, 10, 3))
        self.assertEqual(r.best_day_photo, self.p1)
        self.assertEqual(r.new_place_count, 1)
        self.assertEqual(r.new_places, [self.cafe])
        self.assertEqual([(m[0], m[1]) for m in r.moments], [("영화", 1), ("음악", 2)])
        self.assertEqual(r.season_counts, [])
        self.assertIsNone(r.top_season)

    def test_best_day_photo_prefers_day_cover(self):
        DayCover.objects.create(couple=self.couple, date=date(2026, 10, 3), photo=self.p2)
        self.assertEqual(build(self.couple, self.period, date(2026, 12, 1)).best_day_photo, self.p2)


class RecapListTests(RecapDataMixin, TestCase):
    def test_year_season_counts(self):
        for d in (date(2026, 1, 10), date(2026, 4, 5), date(2026, 4, 6), date(2026, 10, 3)):
            self.event(d)
        r = build(self.couple, period_for("year", 2026), date(2026, 12, 31))
        self.assertEqual(r.season_counts, [("봄", 2), ("여름", 0), ("가을", 1), ("겨울", 1)])
        self.assertEqual(r.top_season, "봄")

    def test_current_card_window(self):
        self.autumn_data()
        self.assertEqual(current_card(self.couple, date(2026, 12, 1)).kind, "autumn")
        self.assertEqual(current_card(self.couple, date(2026, 12, 7)).kind, "autumn")
        self.assertIsNone(current_card(self.couple, date(2026, 12, 8)))

    def test_available_lists_opened_recaps_newest_first(self):
        self.autumn_data()
        self.event(date(2026, 4, 5))
        self.event(date(2026, 4, 6))
        self.assertEqual([(p.kind, p.year) for p in available(self.couple, date(2026, 12, 31))],
                         [("year", 2026), ("autumn", 2026), ("spring", 2026)])


class RecapViewTests(RecapDataMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.autumn_data()
        self.client.force_login(self.a)
        patcher = patch("couples.views.timezone.localdate", return_value=date(2026, 12, 1))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_detail_shows_scenes(self):
        r = self.client.get(reverse("recap", args=["autumn", 2026]))
        self.assertContains(r, "2026년 가을")
        self.assertContains(r, "성수")
        self.assertContains(r, "함께한 날 4일")
        self.assertContains(r, 'class="recap-scene', count=6)

    def test_detail_404_when_not_open_unknown_or_too_few(self):
        for kind, year in (("autumn", 2027), ("monsoon", 2026), ("spring", 2026)):
            self.assertEqual(self.client.get(reverse("recap", args=[kind, year])).status_code, 404)

    def test_home_card_during_window_only(self):
        self.assertContains(self.client.get(reverse("home")), "우리의 가을이 도착했어요")
        with patch("couples.views.timezone.localdate", return_value=date(2026, 12, 8)):
            self.assertNotContains(self.client.get(reverse("home")), "도착했어요")

    def test_us_links_to_list_and_list_shows_opened(self):
        self.assertContains(self.client.get(reverse("us")), reverse("recaps"))
        self.assertContains(self.client.get(reverse("recaps")), reverse("recap", args=["autumn", 2026]))

    def test_other_couple_cannot_see(self):
        self.client.force_login(self.c)
        self.assertEqual(self.client.get(reverse("recap", args=["autumn", 2026])).status_code, 404)

    def test_year_recap_has_season_scene(self):
        self.event(date(2026, 4, 5))
        with patch("couples.views.timezone.localdate", return_value=date(2026, 12, 31)):
            r = self.client.get(reverse("recap", args=["year", 2026]))
        self.assertContains(r, "가을에 제일 많이 만났어요")


class RecapReviewFixTests(RecapDataMixin, TestCase):
    def test_first_year_ignores_bogus_old_dates_and_null_taken_on(self):
        from .recap import _first_year
        self.photo(None)
        self.photo(date(1970, 1, 1))
        self.photo(date(2024, 5, 1))
        self.assertEqual(_first_year(self.couple), 2024)

    def test_available_query_count_is_bounded(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        self.autumn_data()
        self.photo(date(1970, 1, 1))
        with CaptureQueriesContext(connection) as ctx:
            available(self.couple, date(2026, 12, 31))
        self.assertLess(len(ctx.captured_queries), 80)

    def test_season_bars_are_relative_to_busiest_season(self):
        for m, n in ((4, 30), (10, 15)):
            for d in range(1, n + 1):
                self.event(date(2026, m, d))
        r = build(self.couple, period_for("year", 2026), date(2026, 12, 31))
        self.assertEqual([(name, pct) for name, _, pct in r.season_bars], [("봄", 100), ("여름", 0), ("가을", 50), ("겨울", 0)])

    def test_current_card_outside_window_does_no_queries(self):
        with self.assertNumQueries(0):
            self.assertIsNone(current_card(self.couple, date(2026, 12, 20)))


class OpenFromTests(RecapDataMixin, TestCase):
    """결산은 2027년 입춘(2월 4일)부터 사용자에게 보인다. 그 전에는 홈 카드·목록·결산 화면·우리 링크가 모두 숨는다."""

    def setUp(self):
        super().setUp()
        self.open_patch.stop()  # 실제 공개일로
        self.client.force_login(self.a)
        self.event(date(2026, 10, 3))  # 2026년 가을·한 해도 날 수는 충분하다 (숨김 때문에만 404)
        self.event(date(2026, 10, 9))
        self.event(date(2027, 1, 10))
        self.event(date(2027, 1, 20))

    def test_hidden_before_ipchun(self):
        with patch("couples.views.timezone.localdate", return_value=date(2026, 12, 8)):
            self.assertNotContains(self.client.get(reverse("home")), "도착했어요")
            self.assertNotContains(self.client.get(reverse("us")), reverse("recaps"))
            self.assertEqual(self.client.get(reverse("recaps")).status_code, 404)
            self.assertEqual(self.client.get(reverse("recap", args=["autumn", 2026])).status_code, 404)
        with patch("couples.views.timezone.localdate", return_value=date(2026, 12, 31)):
            self.assertEqual(self.client.get(reverse("recap", args=["year", 2026])).status_code, 404)

    def test_winter_opens_on_ipchun(self):
        with patch("couples.views.timezone.localdate", return_value=date(2027, 2, 4)):
            self.assertContains(self.client.get(reverse("home")), reverse("recap", args=["winter", 2026]))
            self.assertContains(self.client.get(reverse("us")), reverse("recaps"))
            self.assertEqual(self.client.get(reverse("recap", args=["winter", 2026])).status_code, 200)
