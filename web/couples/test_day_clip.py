"""2초 영상 (couples/clips.py). 설계 docs/superpowers/specs/2026-12-04-date-question-design.md "2초 영상"."""
import shutil
import tempfile
from datetime import date, time

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import User

from . import clips, quota
from .models import Couple, DayClip, Event

TODAY = date(2026, 12, 4)


def video(size=1000, ctype="video/mp4", name="clip.mp4"):
    return SimpleUploadedFile(name, b"0" * size, content_type=ctype)


class ClipMixin:
    def setUp(self):
        self.media = tempfile.mkdtemp()
        self.override = override_settings(MEDIA_ROOT=self.media)
        self.override.enable()
        self.couple = Couple.objects.create(start_date=date(2025, 1, 1))
        self.a = User.objects.create_user("a", password="pw", couple=self.couple, nickname="하늘", color="rose")
        self.b = User.objects.create_user("b", password="pw", couple=self.couple, nickname="바다", color="lav")
        self.other = Couple.objects.create()
        self.c = User.objects.create_user("c", password="pw", couple=self.other, nickname="별")

    def tearDown(self):
        self.override.disable()
        shutil.rmtree(self.media, ignore_errors=True)

    def event(self, day=TODAY, scope=Event.SHARED, color="sky", start=None, title="성수 저녁", couple=None, end=None):
        return Event.objects.create(couple=couple or self.couple, created_by=self.a, title=title, date=day,
                                    end_date=end, scope=scope, color=color, start_time=start)


class TodayEventTests(ClipMixin, TestCase):
    def test_no_event_no_clip_day(self):
        self.assertIsNone(clips.today_event(self.couple, TODAY))

    def test_personal_event_is_not_a_date(self):
        self.event(scope=Event.PERSONAL)
        self.assertIsNone(clips.today_event(self.couple, TODAY))

    def test_first_shared_event_by_time(self):
        self.event(start=time(19), title="저녁")
        lunch = self.event(start=time(12), title="점심")
        self.assertEqual(clips.today_event(self.couple, TODAY), lunch)

    def test_multi_day_event_counts(self):
        trip = self.event(day=date(2026, 12, 3), end=date(2026, 12, 5), title="여행")
        self.assertEqual(clips.today_event(self.couple, TODAY), trip)

    def test_other_couple_event_ignored(self):
        self.event(couple=self.other)
        self.assertIsNone(clips.today_event(self.couple, TODAY))


class ColorTests(ClipMixin, TestCase):
    def test_event_color(self):
        self.assertEqual(clips.color_for(self.event(color="coral"), self.a), "coral")

    def test_default_sky_uses_my_color(self):
        e = self.event(color="sky")
        self.assertEqual(clips.color_for(e, self.a), "rose")
        self.assertEqual(clips.color_for(e, self.b), "lav")


class SaveTests(ClipMixin, TestCase):
    def test_save_links_event_and_color(self):
        e = self.event(color="coral")
        clip = clips.save_clip(self.couple, self.a, TODAY, video(1234))
        self.assertEqual((clip.event, clip.color, clip.date, clip.size, clip.content_type), (e, "coral", TODAY, 1234, "video/mp4"))
        self.assertTrue(clip.file.name.startswith(f"clips/{self.couple.pk}/"))

    def test_no_event_refused(self):
        with self.assertRaisesMessage(ValueError, "데이트 일정이 있는 날"):
            clips.save_clip(self.couple, self.a, TODAY, video())
        self.assertFalse(DayClip.objects.exists())

    def test_twelve_per_person_per_day(self):
        self.event()
        for _ in range(clips.MAX_PER_DAY):
            clips.save_clip(self.couple, self.a, TODAY, video())
        with self.assertRaisesMessage(ValueError, "12개"):
            clips.save_clip(self.couple, self.a, TODAY, video())
        clips.save_clip(self.couple, self.b, TODAY, video())  # 상대는 따로 센다

    def test_too_big_refused(self):
        self.event()
        with self.assertRaisesMessage(ValueError, "너무 커요"):
            clips.save_clip(self.couple, self.a, TODAY, video(clips.MAX_BYTES + 1))

    def test_only_video_types(self):
        self.event()
        with self.assertRaisesMessage(ValueError, "영상"):
            clips.save_clip(self.couple, self.a, TODAY, video(ctype="image/png", name="x.png"))
        clips.save_clip(self.couple, self.a, TODAY, video(ctype="video/webm;codecs=vp9,opus", name="blob"))
        self.assertEqual(DayClip.objects.get().content_type, "video/webm")
        self.assertTrue(DayClip.objects.get().file.name.endswith(".webm"))

    def test_quota_counts_clips(self):
        self.event()
        clips.save_clip(self.couple, self.a, TODAY, video(5000))
        self.assertEqual(quota.used_bytes(self.couple), 5000)
        self.assertEqual(quota.used_bytes(self.other), 0)

    @override_settings(MEDIA_QUOTA_PER_COUPLE_BYTES=100)
    def test_quota_full_refused(self):
        self.event()
        with self.assertRaisesMessage(ValueError, "가득"):
            clips.save_clip(self.couple, self.a, TODAY, video(500))


class DeleteTests(ClipMixin, TestCase):
    def test_owner_same_day_deletes_file(self):
        self.event()
        clip = clips.save_clip(self.couple, self.a, TODAY, video())
        name = clip.file.name
        clips.delete_clip(clip, self.a, TODAY)
        self.assertFalse(DayClip.objects.exists())
        from django.core.files.storage import default_storage
        self.assertFalse(default_storage.exists(name))

    def test_partner_cannot_delete(self):
        self.event()
        clip = clips.save_clip(self.couple, self.a, TODAY, video())
        with self.assertRaises(ValueError):
            clips.delete_clip(clip, self.b, TODAY)

    def test_next_day_cannot_delete(self):
        self.event()
        clip = clips.save_clip(self.couple, self.a, TODAY, video())
        with self.assertRaises(ValueError):
            clips.delete_clip(clip, self.a, date(2026, 12, 5))


class AlbumDayTests(ClipMixin, TestCase):
    def test_days_grouped_recent_first(self):
        self.event(day=date(2026, 12, 3), title="전날", color="mint")
        self.event(title="오늘")
        for d, n in ((date(2026, 12, 3), 2), (TODAY, 3)):
            for _ in range(n):
                clips.save_clip(self.couple, self.a, d, video())
        days = clips.album_days(self.couple)
        self.assertEqual([(x.date, x.title, x.count, x.color) for x in days],
                         [(TODAY, "오늘", 3, "rose"), (date(2026, 12, 3), "전날", 2, "mint")])

    def test_day_clips_in_order(self):
        self.event()
        first = clips.save_clip(self.couple, self.a, TODAY, video())
        second = clips.save_clip(self.couple, self.b, TODAY, video())
        self.assertEqual(list(clips.day_clips(self.couple, TODAY)), [first, second])


class ViewTests(ClipMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.a)

    def test_upload_json(self):
        self.event(day=timezone.localdate())  # 화면은 실제 오늘로 판단한다
        res = self.client.post(reverse("clip_upload"), {"file": video()})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json(), {"count": 1, "left": clips.MAX_PER_DAY - 1, "total": 1})

    def test_home_card_only_on_event_day(self):
        self.assertNotContains(self.client.get(reverse("home")), "data-clip-card")
        self.event(day=timezone.localdate(), color="coral", title="성수 저녁")
        res = self.client.get(reverse("home"))
        self.assertContains(res, "data-clip-card")
        self.assertContains(res, "성수 저녁")
        self.assertContains(res, "기록하기")

    def test_album_shows_clip_days(self):
        today = timezone.localdate()
        self.event(day=today, title="성수 저녁")
        clips.save_clip(self.couple, self.a, today, video())
        res = self.client.get(reverse("albums"))
        self.assertContains(res, "2초 영상")
        self.assertContains(res, reverse("clip_day", args=[today.isoformat()]))

    def test_upload_without_event_400(self):
        res = self.client.post(reverse("clip_upload"), {"file": video()})
        self.assertEqual(res.status_code, 400)
        self.assertIn("error", res.json())

    def test_camera_redirects_without_event(self):
        self.assertRedirects(self.client.get(reverse("clip_camera")), reverse("home"))

    def test_other_couple_day_empty(self):
        res = self.client.get(reverse("clip_day", args=["2026-12-04"]))
        self.assertEqual(res.status_code, 200)

    def test_cannot_delete_other_couple_clip(self):
        self.event(couple=self.other)
        clip = DayClip.objects.create(couple=self.other, user=self.c, date=TODAY, color="sky", file="clips/x.mp4")
        self.assertEqual(self.client.post(reverse("clip_delete", args=[clip.pk])).status_code, 404)
