"""상대가 남긴 것 알림 (notifications/partner.py) 과 그것을 부르는 화면들."""

from datetime import date, datetime, timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from couples.models import Couple, Event, Taste, TasteComment

from .models import PushLog
from .partner import notify_partner

User = get_user_model()
SEND = "notifications.partner.send_to_user"


def make_pair():
    couple = Couple.objects.create(start_date=date(2025, 1, 1))
    a = User.objects.create_user("a", password="pw", couple=couple, nickname="하늘")
    b = User.objects.create_user("b", password="pw", couple=couple, nickname="바다")
    return couple, a, b


class NotifyPartnerTests(TestCase):
    def setUp(self):
        self.couple, self.a, self.b = make_pair()
        self.taste = Taste.objects.create(couple=self.couple, author=self.a, title="성수 저녁")

    def test_sends_to_partner_with_title_and_url(self):
        with mock.patch(SEND, return_value=1) as sent:
            self.assertTrue(notify_partner(self.a, "taste", self.taste))
        user, payload = sent.call_args.args
        self.assertEqual(user, self.b)
        self.assertEqual(payload["title"], "하늘님이 추억을 남겼어요")
        self.assertEqual(payload["body"], "성수 저녁")
        self.assertEqual(payload["url"], reverse("taste_detail", args=[self.taste.pk]))
        self.assertEqual(payload["tag"], f"partner-taste-{self.taste.pk}")
        self.assertTrue(PushLog.objects.filter(user=self.b, key=payload["tag"]).exists())

    def test_same_thing_only_once(self):
        with mock.patch(SEND, return_value=1) as sent:
            notify_partner(self.a, "taste", self.taste)
            self.assertFalse(notify_partner(self.a, "taste", self.taste))
        self.assertEqual(sent.call_count, 1)

    def test_partner_turned_off(self):
        self.b.notify_partner = False
        self.b.save()
        with mock.patch(SEND, return_value=1) as sent:
            self.assertFalse(notify_partner(self.a, "taste", self.taste))
        sent.assert_not_called()
        self.assertFalse(PushLog.objects.exists())

    def test_no_partner(self):
        alone = User.objects.create_user("c", password="pw", couple=Couple.objects.create())
        with mock.patch(SEND, return_value=1) as sent:
            self.assertFalse(notify_partner(alone, "taste", self.taste))
        sent.assert_not_called()

    def test_failed_send_leaves_no_log(self):
        with mock.patch(SEND, return_value=0):
            self.assertFalse(notify_partner(self.a, "taste", self.taste))
        self.assertFalse(PushLog.objects.exists())
        with mock.patch(SEND, return_value=1) as sent:
            self.assertTrue(notify_partner(self.a, "taste", self.taste))
        sent.assert_called_once()

    def test_error_is_swallowed(self):
        with mock.patch(SEND, side_effect=RuntimeError("boom")):
            self.assertFalse(notify_partner(self.a, "taste", self.taste))
        self.assertFalse(PushLog.objects.exists())

    def test_photos_grouped_in_ten_minutes(self):
        at = timezone.make_aware(datetime(2026, 12, 8, 20, 3))
        with mock.patch(SEND, return_value=1) as sent, mock.patch("notifications.partner.timezone.now", return_value=at):
            notify_partner(self.a, "photo", None)
            notify_partner(self.a, "photo", None)
        self.assertEqual(sent.call_count, 1)
        later = at + timedelta(minutes=10)
        with mock.patch(SEND, return_value=1) as sent, mock.patch("notifications.partner.timezone.now", return_value=later):
            self.assertTrue(notify_partner(self.a, "photo", None))
        self.assertEqual(sent.call_args.args[1]["url"], reverse("albums"))

    def test_personal_event_not_sent(self):
        event = Event.objects.create(couple=self.couple, created_by=self.a, title="치과", date=date(2026, 12, 10),
                                     scope=Event.PERSONAL)
        with mock.patch(SEND, return_value=1) as sent:
            self.assertFalse(notify_partner(self.a, "event", event))
        sent.assert_not_called()

    def test_shared_event_body_has_date(self):
        event = Event.objects.create(couple=self.couple, created_by=self.a, title="찜질방", date=date(2026, 12, 25))
        with mock.patch(SEND, return_value=1) as sent:
            notify_partner(self.a, "event", event)
        payload = sent.call_args.args[1]
        self.assertEqual(payload["title"], "하늘님이 일정을 더했어요")
        self.assertEqual(payload["body"], "12월 25일 · 찜질방")
        self.assertIn("2026-12-25", payload["url"])

    def test_comment_body_and_anchor(self):
        comment = TasteComment.objects.create(taste=self.taste, author=self.a, text="또 가요")
        with mock.patch(SEND, return_value=1) as sent:
            notify_partner(self.a, "comment", comment)
        payload = sent.call_args.args[1]
        self.assertEqual(payload["body"], "또 가요")
        self.assertTrue(payload["url"].endswith("#comments"))

    def test_day_note_hides_text(self):
        from couples.models import DayNote
        note = DayNote.objects.create(couple=self.couple, user=self.a, date=date(2026, 12, 7),
                                      question="제일 맛있었던 건?", text="비밀 답")
        with mock.patch(SEND, return_value=1) as sent:
            notify_partner(self.a, "day", note)
            notify_partner(self.a, "day", note)  # 고쳐도 같은 날은 한 번
        self.assertEqual(sent.call_count, 1)
        payload = sent.call_args.args[1]
        self.assertNotIn("비밀 답", payload["title"] + payload["body"])
        self.assertEqual(payload["url"], reverse("home"))


@override_settings(WEBPUSH_ENABLED=True, VAPID_PUBLIC_KEY="k")
class SettingsTests(TestCase):
    def test_default_on_and_saved(self):
        _, a, _ = make_pair()
        self.assertTrue(a.notify_partner)
        self.client.force_login(a)
        res = self.client.get(reverse("notifications"))
        self.assertContains(res, 'name="notify_partner"')
        self.client.post(reverse("notifications"), {})
        a.refresh_from_db()
        self.assertFalse(a.notify_partner)
        self.client.post(reverse("notifications"), {"notify_partner": "on"})
        a.refresh_from_db()
        self.assertTrue(a.notify_partner)


# ---------- 화면에서 부르기 ----------
import io  # noqa: E402
import tempfile  # noqa: E402

from django.core.files.uploadedfile import SimpleUploadedFile  # noqa: E402
from PIL import Image  # noqa: E402

from couples.models import DayClip, DayNote, Photo, StarNote  # noqa: E402
from couples.test_day_clip import ClipMixin, video  # noqa: E402
from couples.test_star_question import M, StarMixin  # noqa: E402

CALL = "couples.views.notify_partner"


def png():
    buffer = io.BytesIO()
    Image.new("RGB", (4, 4), "white").save(buffer, "PNG")
    return SimpleUploadedFile("p.png", buffer.getvalue(), content_type="image/png")


class ViewCallTests(TestCase):
    def setUp(self):
        self.couple, self.a, self.b = make_pair()
        self.client.force_login(self.a)

    def test_new_moment(self):
        with mock.patch(CALL) as call:
            self.client.post(reverse("taste_create"), {"category": "영화", "title": "헤어질 결심"})
        call.assert_called_once_with(self.a, "taste", Taste.objects.get())

    def test_place_not_sent(self):
        with mock.patch(CALL) as call:
            self.client.post(reverse("taste_create") + "?kind=place", {"title": "성수 카페"})
        call.assert_not_called()

    def test_comment(self):
        taste = Taste.objects.create(couple=self.couple, author=self.b, title="t")
        with mock.patch(CALL) as call:
            self.client.post(reverse("taste_comment_create", args=[taste.pk]), {"text": "좋아요"})
        call.assert_called_once_with(self.a, "comment", TasteComment.objects.get())

    def test_event_create_and_quick_add(self):
        with mock.patch(CALL) as call:
            self.client.post(reverse("event_create"), {"text": "찜질방", "date": "2026-12-25", "scope": "shared",
                                                       "all_day": "on", "color": "sky"})
            self.client.post(reverse("day_popup", args=["2026-12-26"]), {"text": "영화", "date": "2026-12-26",
                                                                         "scope": "shared", "all_day": "on"})
        self.assertEqual([c.args[1] for c in call.call_args_list], ["event", "event"])
        self.assertEqual(Event.objects.count(), 2)

    def test_day_note_not_on_skip(self):
        yesterday = timezone.localdate() - timedelta(days=1)
        with mock.patch(CALL) as call:
            self.client.post(reverse("day_note", args=[yesterday.isoformat()]), {"text": "맛있었어"})
        call.assert_called_once_with(self.a, "day", DayNote.objects.get())
        DayNote.objects.all().delete()
        DayNote.objects.create(couple=self.couple, user=self.a, date=yesterday, question="q", asked=True)
        with mock.patch(CALL) as call:
            self.client.post(reverse("day_note", args=[yesterday.isoformat()]), {"skip": "1"})
        call.assert_not_called()

    def test_photo(self):
        with tempfile.TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            with mock.patch(CALL) as call:
                self.client.post(reverse("photo_create"), {"image": png()})
        call.assert_called_once_with(self.a, "photo", Photo.objects.get())


class ClipCallTests(ClipMixin, TestCase):
    def test_clip(self):
        self.client.force_login(self.a)
        self.event(day=timezone.localdate())
        with mock.patch(CALL) as call:
            self.client.post(reverse("clip_upload"), {"file": video()})
        call.assert_called_once_with(self.a, "clip", DayClip.objects.get())


class StarCallTests(StarMixin, TestCase):
    def test_star_answer_not_skip(self):
        mine = self.note(self.a, 7, M)
        self.client.force_login(self.a)
        with mock.patch("couples.views.timezone.localdate", return_value=M), mock.patch(CALL) as call:
            self.client.post(reverse("star_note", args=[mine.pk]), {"from": "home", "text": "좋아"})
        call.assert_called_once_with(self.a, "star", StarNote.objects.get(pk=mine.pk))
