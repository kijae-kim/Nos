import os
import re
import tempfile
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from . import services
from .models import Album, CalendarFeed, Couple, Event, Label, Photo, Taste, TasteComment, TasteLike, WishPlace

User = get_user_model()


class CoupleFlowTests(TestCase):
    def setUp(self):
        self.a = User.objects.create_user("a", password="pw")
        self.b = User.objects.create_user("b", password="pw")
        self.c = User.objects.create_user("c", password="pw")

    def test_anonymous_is_sent_to_login(self):
        res = self.client.get(reverse("home"))
        self.assertRedirects(res, "/accounts/login/?next=/", fetch_redirect_response=False)

    def test_user_without_couple_is_sent_to_connect(self):
        self.client.force_login(self.a)
        for name in ("home", "us", "calendar"):
            self.assertRedirects(self.client.get(reverse(name)), reverse("couple_connect"))

    def test_create_then_join(self):
        self.client.force_login(self.a)
        res = self.client.post(reverse("couple_create"), {"start_date": "2024-01-01"})
        self.assertRedirects(res, reverse("home"))
        couple = Couple.objects.get()
        self.assertContains(self.client.get(reverse("home")), couple.invite_code)

        self.client.force_login(self.b)
        res = self.client.post(reverse("couple_join"), {"code": couple.invite_code.lower()})
        self.assertRedirects(res, reverse("home"))
        self.b.refresh_from_db()
        self.assertEqual(self.b.couple, couple)
        self.assertEqual(self.b.partner, self.a)

    def test_cannot_join_full_or_unknown_couple(self):
        couple = Couple.objects.create()
        User.objects.filter(pk__in=[self.a.pk, self.b.pk]).update(couple=couple)
        self.client.force_login(self.c)

        res = self.client.post(reverse("couple_join"), {"code": couple.invite_code})
        self.assertContains(res, "이미 두 사람이 연결된 공간이에요.")
        res = self.client.post(reverse("couple_join"), {"code": "ZZZZZZ"})
        self.assertContains(res, "초대 코드를 찾을 수 없어요.")
        self.c.refresh_from_db()
        self.assertIsNone(self.c.couple)

    def test_leave_deletes_empty_couple(self):
        couple = Couple.objects.create()
        User.objects.filter(pk__in=[self.a.pk, self.b.pk]).update(couple=couple)

        self.client.force_login(self.a)
        self.client.post(reverse("couple_leave"))
        self.assertTrue(Couple.objects.filter(pk=couple.pk).exists())

        self.client.force_login(self.b)
        self.client.post(reverse("couple_leave"))
        self.assertFalse(Couple.objects.filter(pk=couple.pk).exists())

    def test_days_together_counts_start_day_as_day_one(self):
        today = timezone.localdate()
        self.assertEqual(Couple(start_date=today).days_together, 1)
        self.assertEqual(Couple(start_date=today - timedelta(days=99)).days_together, 100)
        self.assertIsNone(Couple().days_together)

    def test_profile_update(self):
        couple = Couple.objects.create()
        User.objects.filter(pk=self.a.pk).update(couple=couple)
        self.client.force_login(self.a)
        res = self.client.post(reverse("us"), {"nickname": "곰", "start_date": "2024-03-01"})
        self.assertRedirects(res, reverse("us"))
        self.a.refresh_from_db()
        couple.refresh_from_db()
        self.assertEqual(self.a.nickname, "곰")
        self.assertEqual(str(couple.start_date), "2024-03-01")

        future = (timezone.localdate() + timedelta(days=1)).isoformat()
        res = self.client.post(reverse("us"), {"nickname": "곰", "start_date": future})
        self.assertContains(res, "오늘 이후의 날짜는 선택할 수 없어요.")


class ScreenTests(TestCase):
    """캘린더·취향·앨범을 실제 데이터로 만들고 고칠 수 있는지 확인한다."""

    def setUp(self):
        self.couple = Couple.objects.create(start_date=timezone.localdate() - timedelta(days=99))
        self.a = User.objects.create_user("a", password="pw", couple=self.couple, nickname="하늘")
        self.b = User.objects.create_user("b", password="pw", couple=self.couple, nickname="바다")
        self.client.force_login(self.a)

    def event_form(self, **overrides):
        data = {
            "text": "전시 보러 가기 @데이트 #성수",
            "date": timezone.localdate().isoformat(),
            "start_time": "14:00",
            "end_time": "16:00",
            "place": "성수",
            "scope": "shared",
            "color": "sky",
        }
        data.update(overrides)
        return data

    def test_split_text_separates_title_categories_and_tags(self):
        title, labels = services.split_text("전시 보러 가기 @데이트 #성수 #혼자")
        self.assertEqual(title, "전시 보러 가기")
        self.assertEqual(labels, [(Label.CATEGORY, "데이트"), (Label.TAG, "성수"), (Label.TAG, "혼자")])

    def test_creating_event_makes_labels_and_reuses_them(self):
        self.client.post(reverse("event_create"), self.event_form())
        self.client.post(reverse("event_create"), self.event_form(text="저녁 @데이트"))
        self.assertEqual(Label.objects.filter(couple=self.couple, name="데이트").count(), 1)
        event = Event.objects.get(title="전시 보러 가기")
        self.assertEqual({str(l) for l in event.labels.all()}, {"@데이트", "#성수"})

    def test_label_only_text_is_rejected(self):
        response = self.client.post(reverse("event_create"), self.event_form(text="@데이트"))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Event.objects.exists())

    def test_edit_event_keeps_labels_in_text_and_updates_fields(self):
        self.client.post(reverse("event_create"), self.event_form())
        event = Event.objects.get()
        response = self.client.get(reverse("event_update", args=[event.pk]))
        self.assertIn("@데이트", response.context["form"].initial["text"])
        self.client.post(reverse("event_update", args=[event.pk]), self.event_form(text="성수 산책 #산책", place="서울숲"))
        event.refresh_from_db()
        self.assertEqual(event.title, "성수 산책")
        self.assertEqual(event.place, "서울숲")
        self.assertEqual([str(l) for l in event.labels.all()], ["#산책"])

    def test_personal_event_is_visible_to_partner_too(self):
        # 서로의 일정을 파악하려는 캘린더: 개인 일정도 상대가 본다 (2026-11-25)
        self.client.post(reverse("event_create"), self.event_form(text="혼자 운동", scope="personal"))
        event = Event.objects.get()
        self.client.force_login(self.b)
        self.assertEqual(self.client.get(reverse("event_update", args=[event.pk])).status_code, 200)
        response = self.client.get(reverse("calendar"))
        self.assertIn(event, list(response.context["upcoming"]))

    def test_partner_can_edit_and_delete_shared_event(self):
        self.client.post(reverse("event_create"), self.event_form())
        event = Event.objects.get()
        self.client.force_login(self.b)
        self.client.post(reverse("event_update", args=[event.pk]), self.event_form(text="바뀐 일정"))
        event.refresh_from_db()
        self.assertEqual(event.title, "바뀐 일정")
        self.client.post(reverse("event_delete", args=[event.pk]))
        self.assertFalse(Event.objects.exists())

    def test_calendar_month_and_selected_day(self):
        response = self.client.get(reverse("calendar"), {"month": "2026-11", "day": "2026-11-14"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["first"].month, 11)
        self.assertEqual(response.context["selected"].day, 14)

    def test_calendar_bad_month_falls_back_to_this_month(self):
        response = self.client.get(reverse("calendar"), {"month": "bad", "day": "bad"})
        self.assertEqual(response.context["first"].month, timezone.localdate().month)
        self.assertEqual(response.context["selected"], timezone.localdate())

    @patch("couples.linkpreview.fetch", side_effect=OSError("테스트에서는 인터넷에 나가지 않는다"))
    def test_taste_create_detail_edit_delete(self, _fetch):
        response = self.client.post(reverse("taste_create"), {"category": "영화", "title": "헤어질 결심", "link": "https://example.com/film", "comment": "바다 장면"})
        taste = Taste.objects.get()
        self.assertRedirects(response, reverse("taste_detail", args=[taste.pk]))
        self.assertContains(self.client.get(reverse("taste_detail", args=[taste.pk])), "바다 장면")
        self.client.post(reverse("taste_update", args=[taste.pk]), {"category": "책", "title": "작은 것들의 신", "link": "", "comment": ""})
        taste.refresh_from_db()
        self.assertEqual((taste.category, taste.title), ("책", "작은 것들의 신"))
        self.client.post(reverse("taste_delete", args=[taste.pk]))
        self.assertFalse(Taste.objects.exists())

    def test_taste_filters_by_category_and_author(self):
        Taste.objects.create(couple=self.couple, author=self.a, category="영화", title="영화A")
        Taste.objects.create(couple=self.couple, author=self.b, category="영화", title="영화B")
        Taste.objects.create(couple=self.couple, author=self.b, category="음악", title="음악B")
        response = self.client.get(reverse("tastes"), {"cat": "영화", "who": str(self.b.pk)})
        self.assertEqual([t.title for t in response.context["tastes"]], ["영화B"])

    def image_file(self):
        from io import BytesIO

        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image

        buffer = BytesIO()
        Image.new("RGB", (4, 4), (200, 80, 90)).save(buffer, "PNG")
        return SimpleUploadedFile("photo.png", buffer.getvalue(), content_type="image/png")

    def test_photo_upload_shows_the_image_and_creates_album(self):
        with tempfile.TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            response = self.client.post(
                reverse("photo_create"),
                {"image": self.image_file(), "new_album": "성수동 산책", "taken_on": "2026-11-08", "caption": "전시 앞"},
            )
            photo = Photo.objects.get()
            self.assertRedirects(response, reverse("photo_detail", args=[photo.pk]))
            self.assertEqual(photo.album.title, "성수동 산책")
            self.assertEqual(photo.uploaded_by, self.a)
            page = self.client.get(reverse("photo_detail", args=[photo.pk]))
            self.assertContains(page, photo.image.url)
            self.assertContains(page, "전시 앞")

    def test_photo_edit_changes_caption_and_album(self):
        with tempfile.TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            self.client.post(reverse("photo_create"), {"image": self.image_file(), "caption": "처음"})
            photo = Photo.objects.get()
            album = Album.objects.create(couple=self.couple, title="제주 여행")
            self.client.post(reverse("photo_update", args=[photo.pk]), {"album": album.pk, "caption": "고친 한마디", "taken_on": ""})
            photo.refresh_from_db()
            self.assertEqual((photo.album, photo.caption), (album, "고친 한마디"))

    def test_deleting_album_keeps_photos(self):
        album = Album.objects.create(couple=self.couple, title="첫 캠핑")
        with tempfile.TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            self.client.post(reverse("photo_create"), {"image": self.image_file(), "album": album.pk})
            self.client.post(reverse("album_delete", args=[album.pk]))
        self.assertEqual(Photo.objects.count(), 1)
        self.assertIsNone(Photo.objects.get().album)

    def test_album_pages_render(self):
        self.assertEqual(self.client.get(reverse("albums")).status_code, 200)
        album = Album.objects.create(couple=self.couple, title="첫 캠핑")
        self.assertEqual(self.client.get(reverse("album_detail", args=[album.pk])).status_code, 200)


class HomeDataTests(TestCase):
    def setUp(self):
        self.couple = Couple.objects.create(start_date=timezone.localdate() - timedelta(days=99))
        self.a = User.objects.create_user("a", password="pw", couple=self.couple, nickname="하늘")
        self.b = User.objects.create_user("b", password="pw", couple=self.couple, nickname="바다")
        self.client.force_login(self.a)

    def add_event(self, user, title, scope):
        return services.save_event(
            Event(created_by=user),
            self.couple,
            {"text": title, "date": timezone.localdate() + timedelta(days=2), "start_time": None, "end_time": None, "place": "", "scope": scope, "color": "sky"},
        )

    def test_calendar_lists_shared_and_both_personal_events(self):
        shared = self.add_event(self.a, "공통 데이트", Event.SHARED)
        mine = self.add_event(self.a, "내 운동", Event.PERSONAL)
        partners = self.add_event(self.b, "바다의 개인 약속", Event.PERSONAL)
        response = self.client.get(reverse("calendar"))  # 홈은 '오늘' 카드만 (HomeTodayTests)
        events = list(response.context["upcoming"])
        self.assertIn(shared, events)
        self.assertIn(mine, events)
        self.assertIn(partners, events)  # 개인 일정도 상대가 본다

    def test_home_shows_recent_tastes_and_photos(self):
        Taste.objects.create(couple=self.couple, author=self.b, category="영화", title="헤어질 결심")
        Photo.objects.create(couple=self.couple, uploaded_by=self.b, image="photos/x.png")
        response = self.client.get(reverse("home"))  # 상대가 새로 남긴 것은 '오늘' 카드에
        self.assertContains(response, "헤어질 결심")
        self.assertContains(response, "사진 1장")

    def test_home_empty_state_links_to_create_pages(self):
        # 추억·앨범은 머리 줄 '추가' 가 그 화면의 등록 화면으로 (홈은 아래 바 가운데 자체)
        self.assertContains(self.client.get(reverse("tastes")), reverse("taste_create"))
        self.assertContains(self.client.get(reverse("albums")), reverse("photo_create"))


class TastePhotoTests(TestCase):
    def setUp(self):
        self.couple = Couple.objects.create()
        self.user = User.objects.create_user("a", password="pw", couple=self.couple)
        self.client.force_login(self.user)
        self.media = tempfile.mkdtemp()
        self.override = override_settings(MEDIA_ROOT=self.media)
        self.override.enable()

    def tearDown(self):
        self.override.disable()

    def image_file(self):
        from io import BytesIO

        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image

        buffer = BytesIO()
        Image.new("RGB", (4, 4), (90, 140, 220)).save(buffer, "PNG")
        return SimpleUploadedFile("cover.png", buffer.getvalue(), content_type="image/png")

    def test_taste_can_be_created_with_a_photo(self):
        response = self.client.post(
            reverse("taste_create"),
            {"category": "음악", "title": "밤편지", "link": "", "comment": "", "image": self.image_file()},
        )
        taste = Taste.objects.get()
        self.assertRedirects(response, reverse("taste_detail", args=[taste.pk]))
        self.assertTrue(taste.image.name)
        self.assertContains(self.client.get(reverse("taste_detail", args=[taste.pk])), taste.image.url)

    def test_taste_without_photo_still_saves(self):
        self.client.post(reverse("taste_create"), {"category": "책", "title": "작은 것들의 신", "link": "", "comment": ""})
        self.assertFalse(Taste.objects.get().image)

    def test_clear_image_removes_the_photo(self):
        taste = Taste.objects.create(couple=self.couple, author=self.user, category="영화", title="헤어질 결심", image=self.image_file())
        self.client.post(
            reverse("taste_update", args=[taste.pk]),
            {"category": "영화", "title": "헤어질 결심", "link": "", "comment": "", "clear_image": "on"},
        )
        taste.refresh_from_db()
        self.assertFalse(taste.image)

    def test_forms_render_drop_zone(self):
        self.assertContains(self.client.get(reverse("taste_create")), 'data-dropzone')
        self.assertContains(self.client.get(reverse("photo_create")), 'data-batch-zone')  # 새로 올리기는 여러 장 칸


class UploadStorageTests(TestCase):
    def setUp(self):
        self.couple = Couple.objects.create()
        self.user = User.objects.create_user("a", password="pw", couple=self.couple)
        self.client.force_login(self.user)
        self.media = tempfile.mkdtemp()
        self.override = override_settings(MEDIA_ROOT=self.media)
        self.override.enable()

    def tearDown(self):
        self.override.disable()

    def png(self, name="내 사진.png", size=4):
        from io import BytesIO

        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image

        buffer = BytesIO()
        Image.new("RGB", (size, size), (90, 140, 220)).save(buffer, "PNG")
        return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")

    def test_file_name_is_random_and_kept_per_couple(self):
        self.client.post(reverse("photo_create"), {"image": self.png()})
        photo = Photo.objects.get()
        self.assertTrue(photo.image.name.startswith(f"photos/{self.couple.pk}/"))
        self.assertNotIn("내 사진", photo.image.name)
        self.assertTrue(photo.image.name.endswith(".png"))

    def test_too_large_image_is_rejected(self):
        with patch("couples.storage.MAX_IMAGE_BYTES", 10):
            response = self.client.post(reverse("photo_create"), {"image": self.png()})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Photo.objects.exists())
        self.assertContains(response, "4MB 이하")

    def test_replacing_photo_deletes_the_old_file(self):
        self.client.post(reverse("photo_create"), {"image": self.png()})
        photo = Photo.objects.get()
        old_path = photo.image.path
        self.client.post(reverse("photo_update", args=[photo.pk]), {"image": self.png("two.png", size=6), "caption": ""})
        photo.refresh_from_db()
        self.assertFalse(os.path.exists(old_path))
        self.assertTrue(os.path.exists(photo.image.path))

    def test_removing_taste_photo_deletes_the_file(self):
        taste = Taste.objects.create(couple=self.couple, author=self.user, category="음악", title="밤편지")
        taste.image.save("cover.png", self.png(), save=True)
        old_path = taste.image.path
        self.client.post(reverse("taste_update", args=[taste.pk]), {"category": "음악", "title": "밤편지", "link": "", "comment": "", "clear_image": "on"})
        self.assertFalse(os.path.exists(old_path))


def _png(name="photo.png", color=(200, 80, 90), size=4):
    from io import BytesIO

    from django.core.files.uploadedfile import SimpleUploadedFile
    from PIL import Image

    buffer = BytesIO()
    Image.new("RGB", (size, size), color).save(buffer, "PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


class BatchUploadAndQuotaTests(TestCase):
    """여러 장 올리기(한 장씩 JSON 요청)와 R2 무료 한도를 지키는 저장 공간·횟수 제한."""

    def setUp(self):
        self.media = tempfile.TemporaryDirectory()
        self.addCleanup(self.media.cleanup)
        override = override_settings(MEDIA_ROOT=self.media.name)
        override.enable()
        self.addCleanup(override.disable)
        self.couple = Couple.objects.create()
        self.other = Couple.objects.create()
        self.a = User.objects.create_user("a", password="pw", couple=self.couple)
        self.client.force_login(self.a)

    def post_photo(self, **data):
        data.setdefault("image", _png())
        return self.client.post(reverse("photo_create"), data, HTTP_ACCEPT="application/json")

    def test_json_upload_records_size_and_returns_album(self):
        response = self.post_photo(new_album="제주", taken_on="2026-10-03")
        body = response.json()
        self.assertTrue(body["ok"])
        photo = Photo.objects.get(pk=body["id"])
        self.assertGreater(photo.size, 0)
        self.assertEqual(photo.size, photo.image.size)
        self.assertEqual(body["album"], photo.album_id)

    def test_following_photos_go_into_the_same_new_album(self):
        first = self.post_photo(new_album="제주").json()
        second = self.post_photo(album=str(first["album"])).json()
        third = self.post_photo(new_album="제주").json()  # 이름으로 다시 보내도 같은 앨범
        self.assertEqual({first["album"], second["album"], third["album"]}, {first["album"]})
        self.assertEqual(Album.objects.filter(couple=self.couple).count(), 1)

    def test_json_error_when_no_image(self):
        response = self.client.post(reverse("photo_create"), {}, HTTP_ACCEPT="application/json")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.json()["ok"])
        self.assertTrue(response.json()["error"])

    def test_html_form_still_works_without_script(self):
        response = self.client.post(reverse("photo_create"), {"image": _png()})
        photo = Photo.objects.get()
        self.assertRedirects(response, reverse("photo_detail", args=[photo.pk]))

    def test_per_couple_storage_limit(self):
        Photo.objects.create(couple=self.couple, uploaded_by=self.a, image="x.png", size=1000)
        with override_settings(MEDIA_QUOTA_PER_COUPLE_BYTES=1000 + 10):
            body = self.post_photo().json()
        self.assertFalse(body["ok"])
        self.assertIn("가득", body["error"])
        self.assertEqual(Photo.objects.count(), 1)

    def test_total_storage_limit_counts_every_couple(self):
        b = User.objects.create_user("b", password="pw", couple=self.other)
        Photo.objects.create(couple=self.other, uploaded_by=b, image="x.png", size=5000)
        with override_settings(MEDIA_QUOTA_TOTAL_BYTES=5000 + 10):
            body = self.post_photo().json()
        self.assertFalse(body["ok"])
        self.assertIn("앱 전체", body["error"])

    def test_daily_upload_limit(self):
        with override_settings(MEDIA_UPLOADS_PER_DAY=2):
            self.assertTrue(self.post_photo().json()["ok"])
            self.assertTrue(self.post_photo().json()["ok"])
            body = self.post_photo().json()
        self.assertFalse(body["ok"])
        self.assertIn("2개까지", body["error"])

    def test_deleting_photos_frees_space(self):
        from . import quota

        body = self.post_photo().json()
        used = quota.used_bytes(self.couple)
        self.assertGreater(used, 0)
        self.client.post(reverse("photo_delete", args=[body["id"]]))
        self.assertEqual(quota.used_bytes(self.couple), 0)

    def test_taste_image_counts_toward_storage(self):
        from . import quota

        self.client.post(reverse("taste_create"), {"category": "영화", "title": "패터슨", "image": _png()})
        taste = Taste.objects.get()
        self.assertEqual(taste.image_size, taste.image.size)
        self.assertEqual(quota.used_bytes(self.couple), taste.image_size)
        self.client.post(reverse("taste_update", args=[taste.pk]), {"category": "영화", "title": "패터슨", "clear_image": "on"})
        taste.refresh_from_db()
        self.assertEqual(taste.image_size, 0)

    def test_taste_image_respects_storage_limit(self):
        with override_settings(MEDIA_QUOTA_PER_COUPLE_BYTES=10):
            response = self.client.post(reverse("taste_create"), {"category": "영화", "title": "패터슨", "image": _png()})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Taste.objects.exists())

    def test_upload_page_shows_room_left_and_album_notice(self):
        page = self.client.get(reverse("photo_create"))
        self.assertContains(page, "남은 공간")
        self.assertContains(page, "multiple")
        self.assertContains(page, "data-batch-upload")
        self.assertContains(self.client.get(reverse("albums") + "?uploaded=3"), "사진 3장을 올렸어요")


class DrivePickerButtonTests(TestCase):
    """드라이브에서 가져오기 버튼은 Google 설정이 모두 있을 때만 보인다."""

    def setUp(self):
        self.couple = Couple.objects.create()
        self.client.force_login(User.objects.create_user("a", password="pw", couple=self.couple))

    def test_hidden_without_settings(self):
        with override_settings(DRIVE_PICKER=None):
            self.assertNotContains(self.client.get(reverse("photo_create")), "data-drive-picker")

    def test_shown_with_settings_and_hidden_in_app_browsers(self):
        config = {"client_id": "cid.apps.googleusercontent.com", "api_key": "test-key", "app_id": "123456"}
        with override_settings(DRIVE_PICKER=config):
            page = self.client.get(reverse("photo_create"))
        self.assertContains(page, "Google 드라이브에서 가져오기")
        self.assertContains(page, 'data-client-id="cid.apps.googleusercontent.com"')
        self.assertContains(page, 'data-app-id="123456"')
        self.assertContains(page, "data-drive-picker data-needs-browser")

    def test_not_on_edit_page(self):
        config = {"client_id": "c", "api_key": "k", "app_id": "1"}
        photo = Photo.objects.create(couple=self.couple, uploaded_by=self.couple.members.first(), image="x.png")
        with override_settings(DRIVE_PICKER=config):
            self.assertNotContains(self.client.get(reverse("photo_update", args=[photo.pk])), "data-drive-picker")


class PolishTests(TestCase):
    """1단계 다듬기: 이름표 모아 보기, 만든 사람, 하단 탭 글자, 안내 문구, 확인 창 문구."""

    def setUp(self):
        self.couple = Couple.objects.create(start_date=timezone.localdate() - timedelta(days=99))
        self.a = User.objects.create_user("a", password="pw", couple=self.couple, nickname="하늘")
        self.b = User.objects.create_user("b", password="pw", couple=self.couple, nickname="바다")
        self.client.force_login(self.a)

    def add_event(self, user, text, days, scope=Event.SHARED):
        return services.save_event(
            Event(created_by=user),
            self.couple,
            {"text": text, "date": timezone.localdate() + timedelta(days=days), "start_time": None, "end_time": None, "place": "", "scope": scope, "color": "sky"},
        )

    def test_label_filter_lists_upcoming_then_past(self):
        soon = self.add_event(self.a, "바다 보러 @여행", 3)
        later = self.add_event(self.b, "제주 @여행 #비행기", 40)
        past = self.add_event(self.a, "강릉 @여행", -30)
        other = self.add_event(self.a, "영화 @데이트", 2)
        label = Label.objects.get(couple=self.couple, name="여행")
        response = self.client.get(reverse("calendar"), {"label": label.pk})
        self.assertEqual(response.context["label"], label)
        self.assertEqual(response.context["label_upcoming"], [soon, later])
        self.assertEqual(response.context["label_past"], [past])
        self.assertContains(response, "@여행 일정")
        self.assertIn(other.labels.first(), list(response.context["labels"]))

    def test_label_filter_includes_partners_personal_events(self):
        theirs = self.add_event(self.b, "바다 혼자 @운동", 1, Event.PERSONAL)
        mine = self.add_event(self.a, "같이 @운동", 2)
        label = Label.objects.get(couple=self.couple, name="운동")
        response = self.client.get(reverse("calendar"), {"label": label.pk})
        self.assertEqual(response.context["label_upcoming"], [theirs, mine])

    def test_other_couples_label_is_ignored(self):
        other = Couple.objects.create()
        stranger = User.objects.create_user("c", password="pw", couple=other)
        services.save_event(Event(created_by=stranger), other, {"text": "비밀 @여행", "date": timezone.localdate(), "start_time": None, "end_time": None, "place": "", "scope": Event.SHARED, "color": "sky"})
        label = Label.objects.get(couple=other)
        response = self.client.get(reverse("calendar"), {"label": label.pk})
        self.assertIsNone(response.context["label"])
        self.assertNotContains(response, "비밀")
        self.assertEqual(self.client.get(reverse("calendar"), {"label": "x"}).status_code, 200)

    def test_label_chips_link_to_filter(self):
        self.add_event(self.a, "바다 @여행", 1)
        label = Label.objects.get(couple=self.couple, name="여행")
        response = self.client.get(reverse("calendar"))
        self.assertContains(response, f'href="{reverse("calendar")}?label={label.pk}"')

    def test_event_shows_who_made_it(self):
        self.add_event(self.a, "내가 만든 일정", 1)
        self.add_event(self.b, "바다가 만든 일정", 2)
        response = self.client.get(reverse("calendar"))
        self.assertContains(response, 'title="내가 만든 일정"')
        self.assertContains(response, 'title="바다님이 만든 일정"')

    def test_tabbar_has_text_and_flash_notice(self):
        response = self.client.get(reverse("home"))
        for text in ["캘린더", "추억", "메모", "앨범"]:
            self.assertContains(response, f"<span>{text}</span>")
        from django.contrib.messages import get_messages  # noqa: F401
        response = self.client.post(reverse("event_create"), {"text": "확인용", "date": timezone.localdate().isoformat(), "scope": "shared", "color": "sky"}, follow=True)
        if list(response.context["messages"]):
            self.assertContains(response, 'class="notice flash"')

    def test_leave_confirm_has_own_button_label(self):
        response = self.client.get(reverse("us"))
        self.assertContains(response, 'data-confirm-ok="연결 끊기"')


class TasteLikeCommentTests(TestCase):
    """취향 좋아요·댓글."""

    def setUp(self):
        self.couple = Couple.objects.create()
        self.a = User.objects.create_user("a", password="pw", couple=self.couple, nickname="하늘")
        self.b = User.objects.create_user("b", password="pw", couple=self.couple, nickname="바다")
        self.taste = Taste.objects.create(couple=self.couple, author=self.b, category="음악", title="밤편지")
        self.client.force_login(self.a)

    def like(self, **extra):
        return self.client.post(reverse("taste_like", args=[self.taste.pk]), **extra)

    def test_like_toggles(self):
        self.assertRedirects(self.like(), reverse("taste_detail", args=[self.taste.pk]))
        self.assertEqual(self.taste.likes.count(), 1)
        self.like()
        self.assertEqual(self.taste.likes.count(), 0)

    def test_like_json_says_who_likes(self):
        data = self.like(HTTP_ACCEPT="application/json").json()
        self.assertEqual(data, {"liked": True, "count": 1, "text": "내가 좋아해요"})
        TasteLike.objects.create(taste=self.taste, user=self.b)
        data = self.like(HTTP_ACCEPT="application/json").json()
        self.assertEqual(data, {"liked": False, "count": 1, "text": "바다님이 좋아해요"})
        data = self.like(HTTP_ACCEPT="application/json").json()
        self.assertEqual(data["text"], "둘 다 좋아해요")

    def test_detail_shows_like_state(self):
        TasteLike.objects.create(taste=self.taste, user=self.b)
        response = self.client.get(reverse("taste_detail", args=[self.taste.pk]))
        self.assertFalse(response.context["liked"])
        self.assertContains(response, "바다님이 좋아해요")

    def test_comment_create_and_show(self):
        response = self.client.post(reverse("taste_comment_create", args=[self.taste.pk]), {"text": "  이 노래 좋다  "})
        self.assertRedirects(response, reverse("taste_detail", args=[self.taste.pk]) + "#comments", fetch_redirect_response=False)
        comment = self.taste.comments.get()
        self.assertEqual((comment.text, comment.author), ("이 노래 좋다", self.a))
        response = self.client.get(reverse("taste_detail", args=[self.taste.pk]))
        self.assertContains(response, "이 노래 좋다")
        self.assertContains(response, reverse("taste_comment_delete", args=[comment.pk]))

    def test_empty_or_long_comment_is_rejected(self):
        url = reverse("taste_comment_create", args=[self.taste.pk])
        self.assertEqual(self.client.post(url, {"text": "   "}).status_code, 400)
        response = self.client.post(url, {"text": "가" * 301})
        self.assertEqual(response.status_code, 400)
        self.assertContains(response, "300자까지", status_code=400)
        self.assertFalse(self.taste.comments.exists())

    def test_only_author_can_delete_comment(self):
        theirs = TasteComment.objects.create(taste=self.taste, author=self.b, text="바다 댓글")
        mine = TasteComment.objects.create(taste=self.taste, author=self.a, text="내 댓글")
        response = self.client.get(reverse("taste_detail", args=[self.taste.pk]))
        self.assertNotContains(response, reverse("taste_comment_delete", args=[theirs.pk]))
        self.assertEqual(self.client.post(reverse("taste_comment_delete", args=[theirs.pk])).status_code, 404)
        self.client.post(reverse("taste_comment_delete", args=[mine.pk]))
        self.assertEqual(list(self.taste.comments.all()), [theirs])

    def test_other_couple_cannot_like_or_comment(self):
        other = Couple.objects.create()
        stranger = User.objects.create_user("c", password="pw", couple=other)
        self.client.force_login(stranger)
        self.assertEqual(self.like().status_code, 404)
        self.assertEqual(self.client.post(reverse("taste_comment_create", args=[self.taste.pk]), {"text": "안녕"}).status_code, 404)
        self.assertFalse(self.taste.likes.exists() or self.taste.comments.exists())

    def test_like_and_comment_need_post(self):
        self.assertEqual(self.client.get(reverse("taste_like", args=[self.taste.pk])).status_code, 405)

    def test_feed_counts(self):
        TasteLike.objects.create(taste=self.taste, user=self.a)
        TasteLike.objects.create(taste=self.taste, user=self.b)
        TasteComment.objects.create(taste=self.taste, author=self.b, text="하나")
        quiet = Taste.objects.create(couple=self.couple, author=self.a, category="영화", title="조용한 취향")
        response = self.client.get(reverse("tastes"))
        tastes = {t.pk: t for t in response.context["tastes"]}
        self.assertEqual((tastes[self.taste.pk].like_count, tastes[self.taste.pk].comment_count, tastes[self.taste.pk].liked), (2, 1, True))
        self.assertEqual((tastes[quiet.pk].like_count, tastes[quiet.pk].comment_count, tastes[quiet.pk].liked), (0, 0, False))
        self.assertContains(response, 'aria-label="좋아요 2"')

    def test_deleting_taste_removes_likes_and_comments(self):
        TasteLike.objects.create(taste=self.taste, user=self.a)
        TasteComment.objects.create(taste=self.taste, author=self.a, text="지워질 댓글")
        self.client.post(reverse("taste_delete", args=[self.taste.pk]))
        self.assertFalse(TasteLike.objects.exists() or TasteComment.objects.exists())


class CalendarFeedTests(TestCase):
    """캘린더 앱 구독(ICS)."""

    def setUp(self):
        from datetime import time
        self.time = time
        self.couple = Couple.objects.create(start_date=timezone.localdate() - timedelta(days=150))
        self.a = User.objects.create_user("a", password="pw", couple=self.couple, nickname="하늘")
        self.b = User.objects.create_user("b", password="pw", couple=self.couple, nickname="바다")
        self.client.force_login(self.a)

    def add(self, user, text, days=1, scope=Event.SHARED, start=None, end=None, place=""):
        return services.save_event(
            Event(created_by=user),
            self.couple,
            {"text": text, "date": timezone.localdate() + timedelta(days=days), "start_time": start, "end_time": end, "place": place, "scope": scope, "color": "sky"},
        )

    def feed_text(self, user=None):
        feed, _ = CalendarFeed.objects.get_or_create(user=user or self.a)
        self.client.logout()  # 캘린더 앱은 로그인하지 않는다
        response = self.client.get(reverse("calendar_feed", args=[feed.token]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/calendar; charset=utf-8")
        return response.content.decode("utf-8")

    def test_page_creates_feed_and_links(self):
        response = self.client.get(reverse("calendar_subscribe"))
        feed = CalendarFeed.objects.get(user=self.a)
        self.assertGreaterEqual(len(feed.token), 40)
        self.assertContains(response, f"webcal://testserver/calendar/feed/{feed.token}.ics")
        self.assertContains(response, "calendar.google.com/calendar/render?cid=webcal")
        self.assertFalse(feed.include_personal)
        self.assertContains(self.client.get(reverse("us")), reverse("calendar_subscribe"))

    def test_shared_only_by_default(self):
        self.add(self.a, "같이 저녁 @데이트", place="성수, 2층")
        self.add(self.a, "내 운동", scope=Event.PERSONAL)
        self.add(self.b, "바다 개인 약속", scope=Event.PERSONAL)
        text = self.feed_text()
        self.assertIn("SUMMARY:같이 저녁", text)
        self.assertIn("LOCATION:성수\, 2층", text)
        self.assertIn("@데이트", text)
        self.assertNotIn("내 운동", text)
        self.assertNotIn("바다 개인 약속", text)

    def test_include_personal_adds_only_my_personal(self):
        self.client.post(reverse("calendar_subscribe"), {"action": "personal", "include_personal": "on"})
        self.assertTrue(CalendarFeed.objects.get(user=self.a).include_personal)
        self.add(self.a, "내 운동", scope=Event.PERSONAL)
        self.add(self.b, "바다 개인 약속", scope=Event.PERSONAL)
        text = self.feed_text()
        self.assertIn("SUMMARY:내 운동 (개인)", text)
        self.assertIn("CLASS:PRIVATE", text)
        self.assertNotIn("바다 개인 약속", text)
        # 끄면 다시 공통만
        self.client.force_login(self.a)
        self.client.post(reverse("calendar_subscribe"), {"action": "personal"})
        self.assertNotIn("내 운동", self.feed_text())

    def test_times_all_day_and_overnight(self):
        t = self.time
        self.add(self.a, "하루 종일 일정", days=3)
        self.add(self.a, "저녁", days=3, start=t(19, 0), end=t(21, 30))
        self.add(self.a, "밤샘", days=3, start=t(22, 0), end=t(1, 0))
        self.add(self.a, "끝 없음", days=3, start=t(9, 0))
        d = timezone.localdate() + timedelta(days=3)
        nxt = d + timedelta(days=1)
        text = self.feed_text()
        self.assertIn(f"DTSTART;VALUE=DATE:{d:%Y%m%d}\r\nDTEND;VALUE=DATE:{nxt:%Y%m%d}", text)
        self.assertIn(f"DTSTART:{d:%Y%m%d}T100000Z\r\nDTEND:{d:%Y%m%d}T123000Z", text)  # 서울 19시 = UTC 10시
        self.assertIn(f"DTSTART:{d:%Y%m%d}T130000Z\r\nDTEND:{d:%Y%m%d}T160000Z", text)  # 22시 ~ 다음 날 1시
        self.assertIn(f"DTSTART:{d:%Y%m%d}T000000Z\r\nDTEND:{d:%Y%m%d}T010000Z", text)  # 끝이 없으면 1시간

    def test_anniversaries_included(self):
        from anniversaries.models import Anniversary
        Anniversary.objects.create(couple=self.couple, title="바다 생일", date=timezone.localdate() - timedelta(days=3000), repeat_yearly=True)
        text = self.feed_text()
        self.assertIn("SUMMARY:바다 생일\r\nTRANSP:TRANSPARENT\r\nRRULE:FREQ=YEARLY", text)
        self.assertIn("SUMMARY:우리 200일", text)

    def test_format_crlf_and_folding(self):
        self.add(self.a, "아주 긴 제목 " * 12)
        text = self.feed_text()
        self.assertTrue(text.startswith("BEGIN:VCALENDAR\r\nVERSION:2.0\r\n"))
        self.assertTrue(text.endswith("END:VCALENDAR\r\n"))
        self.assertNotIn("\n", text.replace("\r\n", ""))
        for line in text.split("\r\n"):
            self.assertLessEqual(len(line.encode("utf-8")), 75)
        unfolded = text.replace("\r\n ", "")
        self.assertIn("SUMMARY:" + ("아주 긴 제목 " * 12).strip(), unfolded)

    def test_reset_token_blocks_old_url(self):
        feed = CalendarFeed.objects.create(user=self.a)
        old = feed.token
        self.client.post(reverse("calendar_subscribe"), {"action": "reset"})
        feed.refresh_from_db()
        self.assertNotEqual(feed.token, old)
        self.client.logout()
        self.assertEqual(self.client.get(reverse("calendar_feed", args=[old])).status_code, 404)
        self.assertEqual(self.client.get(reverse("calendar_feed", args=[feed.token])).status_code, 200)

    def test_unknown_token_is_404(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse("calendar_feed", args=["nope"])).status_code, 404)

    def test_after_leaving_couple_feed_is_empty(self):
        self.add(self.a, "같이 저녁")
        feed = CalendarFeed.objects.create(user=self.a)
        self.a.couple = None
        self.a.save()
        self.client.logout()
        text = self.client.get(reverse("calendar_feed", args=[feed.token])).content.decode()
        self.assertNotIn("BEGIN:VEVENT", text)

    def test_other_couples_events_never_in_feed(self):
        other = Couple.objects.create()
        stranger = User.objects.create_user("c", password="pw", couple=other)
        services.save_event(Event(created_by=stranger), other, {"text": "남의 일정", "date": timezone.localdate(), "start_time": None, "end_time": None, "place": "", "scope": Event.SHARED, "color": "sky"})
        self.assertNotIn("남의 일정", self.feed_text())


@override_settings(CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "linkpreview-tests"}})
class LinkPreviewTests(TestCase):
    """취향 링크 미리보기. 인터넷에는 나가지 않고 fetch 를 가짜로 바꾼다."""

    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        self.couple = Couple.objects.create()
        self.a = User.objects.create_user("a", password="pw", couple=self.couple, nickname="하늘")
        self.client.force_login(self.a)

    def test_embed_urls(self):
        from .linkpreview import embed_for
        yt = "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ"
        for url in [
            "https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=10",
            "https://youtu.be/dQw4w9WgXcQ?si=abc",
            "https://m.youtube.com/shorts/dQw4w9WgXcQ",
            "https://music.youtube.com/watch?v=dQw4w9WgXcQ",
        ]:
            self.assertEqual(embed_for(url), (yt, 0), url)
        self.assertEqual(
            embed_for("https://open.spotify.com/intl-ko/track/4uLU6hMCjMI75M1A2tKUQC?si=x"),
            ("https://open.spotify.com/embed/track/4uLU6hMCjMI75M1A2tKUQC", 152),
        )
        self.assertEqual(embed_for("https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M")[1], 352)
        for url in ["https://www.youtube.com/watch?v=bad", "https://evil.com/watch?v=dQw4w9WgXcQ",
                    "https://open.spotify.com/user/x", "", "javascript:alert(1)"]:
            self.assertEqual(embed_for(url), ("", 0), url)

    def test_guess_category(self):
        from .linkpreview import guess_category
        self.assertEqual(guess_category("https://open.spotify.com/track/x"), "음악")
        self.assertEqual(guess_category("https://music.youtube.com/watch?v=x"), "음악")
        self.assertEqual(guess_category("https://youtu.be/x"), "영상")
        self.assertEqual(guess_category("https://www.netflix.com/title/1"), "영화")
        self.assertEqual(guess_category("https://naver.me/abc"), "장소")
        self.assertEqual(guess_category("https://example.com"), "")

    def test_blocks_private_addresses(self):
        from .linkpreview import UnsafeURL, check_public
        for url in ["http://127.0.0.1/", "http://localhost/", "http://10.0.0.5/", "http://169.254.169.254/latest/meta-data/",
                    "http://[::1]/", "ftp://example.com/", "http://user:pw@example.com/", "http://example.com:8080/"]:
            with self.assertRaises(UnsafeURL, msg=url):
                check_public(url)

    def test_redirect_to_private_address_is_blocked(self):
        from urllib.error import HTTPError
        from . import linkpreview

        calls = []

        def fake_check(url):
            if "127.0.0.1" in url:
                raise linkpreview.UnsafeURL("내부 주소")

        def fake_open(request, timeout):
            calls.append(request.full_url)
            raise HTTPError(request.full_url, 302, "Found", {"Location": "http://127.0.0.1/admin"}, None)

        with patch.object(linkpreview, "check_public", side_effect=fake_check), \
                patch.object(linkpreview._opener, "open", side_effect=fake_open):
            self.assertTrue(linkpreview.get_preview("https://short.example/x").empty)
        self.assertEqual(calls, ["https://short.example/x"])  # 넘겨준 내부 주소로는 요청하지 않았다

    def test_open_graph_page(self):
        html = (
            '<html><head><meta charset="utf-8"><title>예비 제목</title>'
            '<meta property="og:title" content="성수 카페 &amp; 서점">'
            '<meta property="og:image" content="/img/cover.jpg">'
            '<meta property="og:site_name" content="네이버 지도"></head><body></body></html>'
        ).encode("utf-8")
        with patch("couples.linkpreview.fetch", return_value=("https://map.naver.com/p/1", "text/html; charset=utf-8", html)):
            p = self.client.get(reverse("taste_link_preview"), {"url": "https://map.naver.com/p/1"}).json()
        self.assertEqual(
            (p["ok"], p["title"], p["image"], p["site"], p["category"]),
            (True, "성수 카페 & 서점", "https://map.naver.com/img/cover.jpg", "네이버 지도", "장소"),
        )

    def test_title_fallback_and_http_image_dropped(self):
        from .linkpreview import get_preview
        html = "<html><head><title>  그냥   제목 </title><meta property='og:image' content='http://plain.example/a.jpg'></head></html>".encode("euc-kr")
        with patch("couples.linkpreview.fetch", return_value=("https://www.example.co.kr/a", "text/html; charset=euc-kr", html)):
            p = get_preview("https://www.example.co.kr/a")
        self.assertEqual((p.title, p.image, p.site), ("그냥 제목", "", "example.co.kr"))

    def test_youtube_uses_oembed(self):
        body = b'{"title": "Hype Boy", "author_name": "HYBE LABELS", "thumbnail_url": "https://i.ytimg.com/vi/x/hqdefault.jpg"}'
        with patch("couples.linkpreview.fetch", return_value=("", "application/json", body)) as fetch:
            p = self.client.get(reverse("taste_link_preview"), {"url": "https://youtu.be/dQw4w9WgXcQ"}).json()
        self.assertIn("https://www.youtube.com/oembed?url=", fetch.call_args[0][0])
        self.assertEqual(
            (p["title"], p["site"], p["category"], p["embed"]),
            ("Hype Boy · HYBE LABELS", "YouTube", "영상", "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ"),
        )

    def test_failure_returns_empty_and_saves_taste(self):
        with patch("couples.linkpreview.fetch", side_effect=OSError("down")):
            p = self.client.get(reverse("taste_link_preview"), {"url": "https://example.com/x"}).json()
            self.assertFalse(p["ok"])
            response = self.client.post(reverse("taste_create"), {"category": "영화", "title": "직접 쓴 제목", "link": "https://example.com/x", "comment": ""})
        taste = Taste.objects.get()
        self.assertRedirects(response, reverse("taste_detail", args=[taste.pk]))
        self.assertEqual((taste.title, taste.preview_title), ("직접 쓴 제목", ""))

    def test_saving_stores_preview_once(self):
        html = b'<html><head><meta property="og:title" content="Film"><meta property="og:image" content="https://cdn.example/p.jpg"></head></html>'
        with patch("couples.linkpreview.fetch", return_value=("https://example.com/f", "text/html", html)) as fetch:
            self.client.post(reverse("taste_create"), {"category": "영화", "title": "헤어질 결심", "link": "https://example.com/f", "comment": ""})
            taste = Taste.objects.get()
            self.assertEqual((taste.preview_title, taste.preview_image), ("Film", "https://cdn.example/p.jpg"))
            # 링크를 안 바꾸고 고치면 다시 가져오지 않는다
            self.client.post(reverse("taste_update", args=[taste.pk]), {"category": "영화", "title": "헤어질 결심", "link": "https://example.com/f", "comment": "좋았어"})
            self.assertEqual(fetch.call_count, 1)
            # 링크를 지우면 미리보기도 지운다
            self.client.post(reverse("taste_update", args=[taste.pk]), {"category": "영화", "title": "헤어질 결심", "link": "", "comment": ""})
        taste.refresh_from_db()
        self.assertEqual((taste.preview_title, taste.preview_image), ("", ""))

    def test_feed_and_detail_show_preview(self):
        taste = Taste.objects.create(
            couple=self.couple, author=self.a, category="음악", title="밤편지",
            link="https://open.spotify.com/track/4uLU6hMCjMI75M1A2tKUQC",
            preview_title="밤편지 · 아이유", preview_image="https://i.scdn.co/image/x", preview_site="Spotify",
        )
        feed = self.client.get(reverse("tastes"))
        self.assertContains(feed, 'src="https://i.scdn.co/image/x"')
        self.assertContains(feed, 'referrerpolicy="no-referrer"')
        detail = self.client.get(reverse("taste_detail", args=[taste.pk]))
        self.assertContains(detail, 'src="https://open.spotify.com/embed/track/4uLU6hMCjMI75M1A2tKUQC"')
        self.assertContains(detail, "밤편지 · 아이유")

    def test_preview_needs_login(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse("taste_link_preview"), {"url": "https://example.com"}).status_code, 302)


class EventMemoAndAlbumTabTests(TestCase):
    """일정 메모, 앨범 첫 화면(전체 사진)."""

    setUp = ScreenTests.setUp
    event_form = ScreenTests.event_form

    def test_event_memo_saved_shown_and_editable(self):
        memo = "예약 번호 1234\n우산 챙기기"
        self.client.post(reverse("event_create"), self.event_form(memo=memo))
        event = Event.objects.get()
        self.assertEqual(event.memo, memo)
        calendar = self.client.get(reverse("calendar"))
        self.assertContains(calendar, "예약 번호 1234")
        edit = self.client.get(reverse("event_update", args=[event.pk]))
        self.assertContains(edit, "예약 번호 1234")
        self.client.post(reverse("event_update", args=[event.pk]), self.event_form(memo=""))
        event.refresh_from_db()
        self.assertEqual(event.memo, "")

    def test_past_event_is_read_only_but_deletable(self):
        """지난 일정(오늘보다 전)은 보기만, 지우기는 된다."""
        yesterday = timezone.localdate() - timedelta(days=1)
        event = Event.objects.create(couple=self.couple, created_by=self.a, title="지난 전시", date=yesterday)
        url = reverse("event_update", args=[event.pk])
        page = self.client.get(url)
        self.assertContains(page, "지난 일정은 수정할 수 없어요")
        self.assertContains(page, "<fieldset disabled")
        self.assertNotContains(page, '<button type="submit" class="btn primary">')
        res = self.client.post(url, self.event_form(text="바꾼 이름", date=timezone.localdate().isoformat()))
        event.refresh_from_db()
        self.assertEqual((event.title, event.date), ("지난 전시", yesterday))
        self.assertEqual(res.status_code, 302)
        self.client.post(reverse("event_delete", args=[event.pk]))
        self.assertFalse(Event.objects.exists())

    def test_today_event_still_editable(self):
        event = Event.objects.create(couple=self.couple, created_by=self.a, title="오늘 일정", date=timezone.localdate())
        page = self.client.get(reverse("event_update", args=[event.pk]))
        self.assertNotContains(page, "지난 일정은 수정할 수 없어요")
        self.client.post(reverse("event_update", args=[event.pk]), self.event_form(text="바꾼 오늘 일정"))
        event.refresh_from_db()
        self.assertEqual(event.title, "바꾼 오늘 일정")

    def test_event_memo_too_long_rejected(self):
        res = self.client.post(reverse("event_create"), self.event_form(memo="가" * 1001))
        self.assertEqual(res.status_code, 200)
        self.assertFalse(Event.objects.exists())

    def test_event_memo_in_calendar_feed(self):
        from .ics import build_calendar
        from .models import CalendarFeed

        self.client.post(reverse("event_create"), self.event_form(memo="우산 챙기기"))
        feed = CalendarFeed.objects.create(user=self.a)
        self.assertIn("우산 챙기기", build_calendar(feed))

    def test_album_opens_on_all_photos(self):
        html = self.client.get(reverse("albums")).content.decode()
        self.assertIn('<section class="view on" id="album-photos">', html)
        self.assertIn('<section class="view" id="album-albums">', html)
        self.assertLess(html.index('data-target="album-photos"'), html.index('data-target="album-albums"'))


class LoginRequiredTests(TestCase):
    """로그인하지 않고 열면 오류 대신 로그인 화면으로."""

    def test_album_redirects_to_login(self):
        res = self.client.get(reverse("albums"))
        self.assertEqual(res.status_code, 302)
        self.assertIn(reverse("account_login"), res["Location"])


def gps_jpeg(name="gps.jpg", with_gps=True, size=8):
    """성수(37°32'40.2"N, 127°03'21.6"E = 37.5445, 127.056) 촬영 위치가 든 시험용 JPEG."""
    from io import BytesIO

    from django.core.files.uploadedfile import SimpleUploadedFile
    from PIL import Image
    from PIL.TiffImagePlugin import IFDRational as R

    exif = Image.Exif()
    if with_gps:
        exif[0x8825] = {1: "N", 2: (R(37), R(32), R(402, 10)), 3: "E", 4: (R(127), R(3), R(216, 10))}
    buffer = BytesIO()
    Image.new("RGB", (size, size), (200, 120, 90)).save(buffer, "JPEG", exif=exif)
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/jpeg")


class PhotoLocationTests(TestCase):
    """사진 촬영 위치 저장 (couples/geo.py)."""

    setUp = UploadStorageTests.setUp
    tearDown = UploadStorageTests.tearDown
    png = UploadStorageTests.png

    def test_clean_coords(self):
        from .geo import clean_coords

        self.assertEqual(clean_coords("37.5", "127.0"), (37.5, 127.0))
        for bad in [(91, 0), ("37.5", ""), (0, 0), ("abc", "1"), (None, None), ("37", "181")]:
            self.assertIsNone(clean_coords(*bad), bad)

    def test_gps_from_jpeg(self):
        from .geo import gps_from_image

        lat, lng = gps_from_image(gps_jpeg())
        self.assertAlmostEqual(lat, 37.5445, places=4)
        self.assertAlmostEqual(lng, 127.056, places=4)

    def test_gps_from_broken_or_png(self):
        from io import BytesIO

        from .geo import gps_from_image

        self.assertIsNone(gps_from_image(self.png()))
        self.assertIsNone(gps_from_image(BytesIO(b"")))
        self.assertIsNone(gps_from_image(BytesIO(b"not an image")))
        self.assertIsNone(gps_from_image(gps_jpeg(with_gps=False)))

    def upload(self, image, **extra):
        self.client.post(reverse("photo_create"), {"image": image, **extra})
        return Photo.objects.latest("pk")

    def test_upload_uses_form_coords_first(self):
        photo = self.upload(gps_jpeg(), latitude="35.1", longitude="129.0")
        self.assertEqual((photo.latitude, photo.longitude), (35.1, 129.0))
        self.assertTrue(photo.has_location)

    def test_upload_falls_back_to_exif(self):
        photo = self.upload(gps_jpeg())
        self.assertAlmostEqual(photo.latitude, 37.5445, places=4)
        self.assertAlmostEqual(photo.longitude, 127.056, places=4)

    def test_upload_bad_form_coords_fall_back_to_exif(self):
        photo = self.upload(gps_jpeg(), latitude="0", longitude="0")
        self.assertAlmostEqual(photo.latitude, 37.5445, places=4)

    def test_upload_without_location_succeeds(self):
        photo = self.upload(self.png())
        self.assertIsNone(photo.latitude)
        self.assertIsNone(photo.longitude)
        self.assertFalse(photo.has_location)

    def test_edit_without_new_file_keeps_location(self):
        photo = self.upload(gps_jpeg())
        self.client.post(reverse("photo_update", args=[photo.pk]), {"caption": "한마디만", "latitude": "", "longitude": ""})
        photo.refresh_from_db()
        self.assertEqual(photo.caption, "한마디만")
        self.assertAlmostEqual(photo.latitude, 37.5445, places=4)


class FillLocationsCommandTests(TestCase):
    """이미 올린 사진의 위치 채우기 (fill_photo_locations)."""

    setUp = UploadStorageTests.setUp
    tearDown = UploadStorageTests.tearDown
    png = UploadStorageTests.png

    def make(self, image, **fields):
        return Photo.objects.create(couple=self.couple, uploaded_by=self.user, image=image, **fields)

    def run_command(self, *args):
        import io

        from django.core.management import call_command

        out = io.StringIO()
        call_command("fill_photo_locations", *args, stdout=out)
        return out.getvalue().strip().splitlines()[-1]

    def test_dry_run_and_fill(self):
        gps = self.make(gps_jpeg())
        plain = self.make(self.png())
        known = self.make(gps_jpeg(name="known.jpg"), latitude=35.0, longitude=129.0)

        self.assertEqual(self.run_command("--dry-run"), "(시험) 위치를 찾은 사진 1장 / 살펴본 사진 2장")
        gps.refresh_from_db()
        self.assertIsNone(gps.latitude)

        self.assertEqual(self.run_command(), "위치를 찾은 사진 1장 / 살펴본 사진 2장")
        gps.refresh_from_db(); plain.refresh_from_db(); known.refresh_from_db()
        self.assertAlmostEqual(gps.latitude, 37.5445, places=4)
        self.assertIsNone(plain.latitude)
        self.assertEqual((known.latitude, known.longitude), (35.0, 129.0))

    def test_missing_file_is_skipped(self):
        photo = self.make(gps_jpeg())
        photo.image.storage.delete(photo.image.name)
        self.assertEqual(self.run_command(), "위치를 찾은 사진 0장 / 살펴본 사진 1장")


class PlaceLinkTests(TestCase):
    """장소 위치와 사진 자동 연결 (couples/places.py). 찍은 위치 기준 200m 안 가장 가까운 장소."""

    setUp = UploadStorageTests.setUp
    tearDown = UploadStorageTests.tearDown
    png = UploadStorageTests.png

    def place(self, lat, lng, couple=None, title="장소"):
        return Taste.objects.create(
            couple=couple or self.couple, author=self.user, category=Taste.PLACE, title=title, latitude=lat, longitude=lng
        )

    def photo(self, lat=None, lng=None, **fields):
        return Photo.objects.create(couple=self.couple, uploaded_by=self.user, image=self.png(), latitude=lat, longitude=lng, **fields)

    def test_distance(self):
        from .places import distance_m

        self.assertAlmostEqual(distance_m(37.5445, 127.056, 37.5445, 127.0583), 203, delta=2)

    def test_nearest_and_ties(self):
        from .places import nearest_place

        a = self.place(37.5445, 127.056, title="A")
        b = self.place(37.5455, 127.056, title="B")
        self.assertEqual(nearest_place(self.couple, 37.5450, 127.056), a)  # 거리 같음 → 먼저 만든 것
        self.assertEqual(nearest_place(self.couple, 37.5460, 127.056), b)
        self.assertIsNone(nearest_place(self.couple, 37.5445, 127.060))  # 약 350m

    def test_ignores_other_couple_and_moments(self):
        from .places import nearest_place

        other = Couple.objects.create()
        stranger = User.objects.create_user("z", password="pw", couple=other)
        Taste.objects.create(couple=other, author=stranger, category=Taste.PLACE, title="남의 곳", latitude=37.5445, longitude=127.056)
        Taste.objects.create(couple=self.couple, author=self.user, category="음악", title="노래", latitude=37.5445, longitude=127.056)
        self.assertIsNone(nearest_place(self.couple, 37.5445, 127.056))

    def test_relink_keeps_manual_and_handles_delete(self):
        from .places import relink

        a = self.place(37.5445, 127.056, title="A")
        auto = self.photo(37.5446, 127.056)
        manual = self.photo(37.5446, 127.056, place=None, place_manual=True)
        self.assertEqual(relink(self.couple), 1)
        auto.refresh_from_db(); manual.refresh_from_db()
        self.assertEqual(auto.place, a)
        self.assertIsNone(manual.place)

        b = self.place(37.5450, 127.056, title="B")  # 약 44m 떨어진 새 장소
        a.delete()
        relink(self.couple)
        auto.refresh_from_db(); manual.refresh_from_db()
        self.assertEqual(auto.place, b)
        self.assertTrue(manual.place_manual)
        self.assertIsNone(manual.place)

        b.delete()
        relink(self.couple)
        auto.refresh_from_db()
        self.assertIsNone(auto.place)

    def test_upload_links_to_place(self):
        seongsu = self.place(37.5445, 127.056, title="성수")
        self.client.post(reverse("photo_create"), {"image": gps_jpeg()})
        self.assertEqual(Photo.objects.latest("pk").place, seongsu)


from unittest import mock  # noqa: E402


@override_settings(KAKAO_CLIENT_ID="rest-key", CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "place-search-tests"}})
class PlaceSearchTests(TestCase):
    """장소 검색: 카카오 먼저, 3개 미만이면 OpenStreetMap(Nominatim) 을 뒤에."""

    def setUp(self):
        from django.core.cache import cache

        cache.clear()
        self.couple = Couple.objects.create()
        self.user = User.objects.create_user("s", password="pw", couple=self.couple)
        self.client.force_login(self.user)

    def kakao(self, n):
        docs = [{"place_name": f"카페{i}", "road_address_name": f"서울 성동구 {i}", "address_name": "", "y": "37.5", "x": "127.0", "place_url": f"https://place.map.kakao.com/{i}"} for i in range(n)]
        return {"documents": docs}

    OSM = [{"name": "Tour Eiffel", "display_name": "Tour Eiffel, Paris, France", "lat": "48.858", "lon": "2.294"}]

    def fake(self, kakao_n=0, kakao_error=False, osm_error=False):
        calls = []

        def http_json(url, headers=None):
            calls.append(url)
            if "dapi.kakao.com" in url:
                if kakao_error:
                    raise OSError("down")
                self.assertEqual(headers.get("Authorization"), "KakaoAK rest-key")
                return self.kakao(kakao_n)
            if osm_error:
                raise OSError("down")
            return self.OSM

        return calls, http_json

    def search(self, q, **kw):
        from . import placesearch

        calls, fake = self.fake(**kw)
        with mock.patch.object(placesearch, "_http_json", side_effect=fake):
            return placesearch.search(q), calls

    def test_enough_kakao_results_only(self):
        results, calls = self.search("성수 카페", kakao_n=4)
        self.assertEqual([r["source"] for r in results], ["kakao"] * 4)
        self.assertEqual(results[0], {"name": "카페0", "address": "서울 성동구 0", "lat": 37.5, "lng": 127.0, "url": "https://place.map.kakao.com/0", "source": "kakao"})
        self.assertEqual(len(calls), 1)

    def test_few_kakao_then_osm(self):
        results, _ = self.search("에펠탑", kakao_n=1)
        self.assertEqual([r["source"] for r in results], ["kakao", "osm"])
        self.assertEqual(results[1]["name"], "Tour Eiffel")
        self.assertEqual((results[1]["lat"], results[1]["lng"]), (48.858, 2.294))

    def test_errors_give_empty(self):
        results, _ = self.search("에펠탑", kakao_error=True)
        self.assertEqual([r["source"] for r in results], ["osm"])
        from django.core.cache import cache

        cache.clear()
        results, _ = self.search("아무곳", kakao_error=True, osm_error=True)
        self.assertEqual(results, [])

    def test_no_kakao_key_skips_kakao(self):
        with override_settings(KAKAO_CLIENT_ID=""):
            results, calls = self.search("에펠탑")
        self.assertTrue(all("dapi.kakao.com" not in c for c in calls))
        self.assertEqual(len(results), 1)

    def test_osm_cached(self):
        _, first = self.search("에펠탑", kakao_n=0)
        _, second = self.search("에펠탑", kakao_n=0)
        self.assertEqual(sum("nominatim" in c for c in first), 1)
        self.assertEqual(sum("nominatim" in c for c in second), 0)

    def test_bad_query(self):
        self.assertEqual(self.search("가" * 61)[0], [])
        self.assertEqual(self.search("   ")[0], [])

    def test_endpoint(self):
        from . import placesearch

        with mock.patch.object(placesearch, "search", return_value=[{"name": "x"}]) as s:
            res = self.client.get(reverse("place_search"), {"q": " 성수 "})
        self.assertEqual(res.json(), {"results": [{"name": "x"}]})
        s.assert_called_once_with(" 성수 ")
        self.client.logout()
        self.assertEqual(self.client.get(reverse("place_search"), {"q": "a"}).status_code, 302)


class MomentPlaceFormTests(TestCase):
    """순간 쓰기(태그 하나)와 장소 기록하기(위치)."""

    setUp = UploadStorageTests.setUp
    tearDown = UploadStorageTests.tearDown
    png = UploadStorageTests.png

    def test_moment_form_has_tags_not_place(self):
        html = self.client.get(reverse("taste_create")).content.decode()
        for tag in Taste.MOMENT_TAGS:
            self.assertIn(f'value="{tag}"', html)
        self.assertNotIn('value="장소"', html)
        self.assertNotIn("data-place-picker", html)

    def test_moment_needs_tag(self):
        res = self.client.post(reverse("taste_create"), {"title": "노래"})
        self.assertContains(res, "분류를 하나 골라 주세요.")
        res = self.client.post(reverse("taste_create"), {"title": "곳", "category": "장소"})
        self.assertFalse(Taste.objects.exists())

    def test_place_create_saves_location(self):
        res = self.client.post(
            reverse("taste_create") + "?kind=place",
            {"title": "대림창고", "latitude": "37.5418", "longitude": "127.0565", "address": "서울 성동구 성수이로 78", "place_url": "https://place.map.kakao.com/1"},
        )
        place = Taste.objects.get()
        self.assertRedirects(res, reverse("taste_detail", args=[place.pk]))
        self.assertEqual((place.category, place.latitude, place.longitude, place.address), ("장소", 37.5418, 127.0565, "서울 성동구 성수이로 78"))

    def test_place_zero_coords_is_no_location(self):
        self.client.post(reverse("taste_create") + "?kind=place", {"title": "어딘가", "latitude": "0", "longitude": "0"})
        self.assertFalse(Taste.objects.get().has_location)

    def test_place_form_page_has_picker(self):
        self.assertContains(self.client.get(reverse("taste_create") + "?kind=place"), "data-place-picker")

    def test_from_photo_links_my_photo_only(self):
        mine = Photo.objects.create(couple=self.couple, uploaded_by=self.user, image=self.png(), latitude=37.5, longitude=127.0)
        other = Couple.objects.create()
        stranger = User.objects.create_user("z", password="pw", couple=other)
        theirs = Photo.objects.create(couple=other, uploaded_by=stranger, image=self.png(), latitude=37.5, longitude=127.0)
        self.client.post(reverse("taste_create") + "?kind=place", {"title": "a", "latitude": "37.5", "longitude": "127.0", "from_photo": str(theirs.pk)})
        theirs.refresh_from_db()
        self.assertIsNone(theirs.place)
        self.client.post(reverse("taste_create") + "?kind=place", {"title": "b", "latitude": "37.5", "longitude": "127.0", "from_photo": str(mine.pk)})
        mine.refresh_from_db()
        self.assertEqual(mine.place.title, "b")
        self.assertTrue(mine.place_manual)

    def test_edit_uses_matching_form(self):
        place = Taste.objects.create(couple=self.couple, author=self.user, category="장소", title="곳")
        moment = Taste.objects.create(couple=self.couple, author=self.user, category="음악", title="노래")
        self.assertContains(self.client.get(reverse("taste_update", args=[place.pk])), "data-place-picker")
        html = self.client.get(reverse("taste_update", args=[moment.pk])).content.decode()
        self.assertIn('value="음악"', html)
        self.assertNotIn("data-place-picker", html)
        # 장소 글을 고쳐도 분류는 장소 그대로
        self.client.post(reverse("taste_update", args=[place.pk]), {"title": "곳2", "category": "음악"})
        place.refresh_from_db()
        self.assertEqual((place.title, place.category), ("곳2", "장소"))

    def test_place_save_links_nearby_photos(self):
        photo = Photo.objects.create(couple=self.couple, uploaded_by=self.user, image=self.png(), latitude=37.5419, longitude=127.0566)
        self.client.post(reverse("taste_create") + "?kind=place", {"title": "대림창고", "latitude": "37.5418", "longitude": "127.0565"})
        photo.refresh_from_db()
        self.assertEqual(photo.place.title, "대림창고")
        self.assertFalse(photo.place_manual)

    def test_place_delete_unlinks(self):
        place = Taste.objects.create(couple=self.couple, author=self.user, category="장소", title="곳", latitude=37.5, longitude=127.0)
        photo = Photo.objects.create(couple=self.couple, uploaded_by=self.user, image=self.png(), latitude=37.5, longitude=127.0, place=place)
        self.client.post(reverse("taste_delete", args=[place.pk]))
        photo.refresh_from_db()
        self.assertIsNone(photo.place)


class MemoriesScreenTests(TestCase):
    """추억 화면(순간·기록), 이름 바꾸기, 앨범 지도 정리."""

    setUp = UploadStorageTests.setUp
    tearDown = UploadStorageTests.tearDown
    png = UploadStorageTests.png

    def make(self, category, title, **fields):
        return Taste.objects.create(couple=self.couple, author=self.user, category=category, title=title, **fields)

    def test_moment_tab_default_hides_places(self):
        self.make("음악", "밤편지")
        self.make("장소", "대림창고", latitude=37.54, longitude=127.05)
        html = self.client.get(reverse("tastes")).content.decode()
        self.assertIn("밤편지", html)
        self.assertNotIn("대림창고", html)
        for chip in ["전체", *Taste.MOMENT_TAGS]:
            self.assertIn(f">{chip}<", html)
        self.assertIn('aria-label="순간 추가"', html)

    def test_record_tab_lists_places(self):
        self.make("음악", "밤편지")
        place = self.make("장소", "대림창고", latitude=37.54, longitude=127.05)
        self.make("장소", "옛날 곳")  # 위치 없음
        Photo.objects.create(couple=self.couple, uploaded_by=self.user, image=self.png(), place=place)
        html = self.client.get(reverse("tastes") + "?tab=record").content.decode()
        self.assertIn("대림창고", html)
        self.assertIn("옛날 곳", html)
        self.assertIn("위치 넣기", html)
        self.assertIn("data-record-map", html)
        self.assertIn("사진 1장", html)
        self.assertNotIn("밤편지", html)
        self.assertIn(reverse("taste_create") + "?kind=place", html)

    def test_place_map_data(self):
        mine = self.make("장소", "대림창고", latitude=37.54, longitude=127.05, address="성수")
        self.make("장소", "옛날 곳")
        other = Couple.objects.create()
        stranger = User.objects.create_user("z", password="pw", couple=other)
        Taste.objects.create(couple=other, author=stranger, category="장소", title="남의 곳", latitude=1, longitude=1)
        data = self.client.get(reverse("place_map_data")).json()["places"]
        self.assertEqual([p["id"] for p in data], [mine.pk])
        self.assertEqual(set(data[0]), {"id", "name", "lat", "lng", "photos", "url", "address", "strip"})
        self.client.logout()
        self.assertEqual(self.client.get(reverse("place_map_data")).status_code, 302)

    def test_old_album_map_redirects(self):
        res = self.client.get(reverse("albums") + "?view=map&focus=37.5,127.0")
        self.assertRedirects(res, reverse("tastes") + "?tab=record&focus=37.5,127.0", fetch_redirect_response=False)
        self.assertEqual(self.client.get("/albums/map/data/").status_code, 404)
        html = self.client.get(reverse("albums")).content.decode()
        self.assertNotIn("album-map", html)
        self.assertNotIn("js/map.js", html)

    def test_names_and_quick_menu(self):
        html = self.client.get(reverse("home")).content.decode()
        self.assertIn("<span>추억</span>", html)
        self.assertNotIn("<span>취향</span>", html)
        html = self.client.get(reverse("tastes")).content.decode()
        self.assertIn(">순간</a>", html)
        self.assertIn(">기록</a>", html)

    def test_moment_likes_kept(self):
        song = self.make("음악", "밤편지")
        TasteLike.objects.create(taste=song, user=self.user)
        self.assertContains(self.client.get(reverse("tastes")), 'aria-label="좋아요 1"')

    def test_photo_detail_place_and_map_links(self):
        place = self.make("장소", "대림창고", latitude=37.54, longitude=127.05)
        linked = Photo.objects.create(couple=self.couple, uploaded_by=self.user, image=self.png(), latitude=37.54, longitude=127.05, place=place)
        located = Photo.objects.create(couple=self.couple, uploaded_by=self.user, image=self.png(), latitude=35.1, longitude=129.0)
        plain = Photo.objects.create(couple=self.couple, uploaded_by=self.user, image=self.png())
        self.assertContains(self.client.get(reverse("photo_detail", args=[linked.pk])), reverse("taste_detail", args=[place.pk]))
        self.assertContains(self.client.get(reverse("photo_detail", args=[located.pk])), "tab=record&amp;focus=35.1,129.0")
        self.assertContains(self.client.get(reverse("photo_detail", args=[plain.pk])), "위치 없음")


class PlacePhotoTests(TestCase):
    """장소 화면의 사진 모음·고르기, 사진 수정의 장소 칸, 사진에서 위치 가져오기 목록."""

    setUp = UploadStorageTests.setUp
    tearDown = UploadStorageTests.tearDown
    png = UploadStorageTests.png

    def place(self, title="대림창고", **fields):
        return Taste.objects.create(couple=self.couple, author=self.user, category="장소", title=title, latitude=37.5418, longitude=127.0565, **fields)

    def photo(self, couple=None, user=None, **fields):
        return Photo.objects.create(couple=couple or self.couple, uploaded_by=user or self.user, image=self.png(), **fields)

    def stranger_photo(self):
        other = Couple.objects.create()
        stranger = User.objects.create_user("z", password="pw", couple=other)
        return self.photo(couple=other, user=stranger, latitude=37.5, longitude=127.0)

    def test_place_detail_shows_linked_photos(self):
        place = self.place()
        linked = self.photo(place=place)
        self.photo()
        html = self.client.get(reverse("taste_detail", args=[place.pk])).content.decode()
        self.assertIn("이곳에서 찍은 사진", html)
        self.assertIn(reverse("photo_detail", args=[linked.pk]), html)
        self.assertEqual(html.count('class="tile"'), 1)
        self.assertIn("data-mini-map", html)
        self.assertIn(reverse("place_photos_edit", args=[place.pk]), html)

    def test_pick_photos_attach_and_detach(self):
        place = self.place()
        keep = self.photo(place=place)
        drop = self.photo(place=place)
        add = self.photo()
        theirs = self.stranger_photo()
        res = self.client.post(reverse("place_photos_edit", args=[place.pk]), {"photos": [keep.pk, add.pk, theirs.pk]})
        self.assertRedirects(res, reverse("taste_detail", args=[place.pk]))
        for p in (keep, drop, add, theirs):
            p.refresh_from_db()
        self.assertEqual((keep.place, add.place, drop.place, theirs.place), (place, place, None, None))
        self.assertTrue(keep.place_manual and add.place_manual and drop.place_manual)
        self.assertFalse(theirs.place_manual)

    def test_pick_photos_page_lists_my_photos(self):
        place = self.place()
        mine = self.photo(place=place)
        self.stranger_photo()
        html = self.client.get(reverse("place_photos_edit", args=[place.pk])).content.decode()
        self.assertIn(f'value="{mine.pk}" checked', html)
        self.assertEqual(html.count('name="photos"'), 1)

    def test_moment_has_no_photo_picker(self):
        song = Taste.objects.create(couple=self.couple, author=self.user, category="음악", title="노래")
        self.assertEqual(self.client.get(reverse("place_photos_edit", args=[song.pk])).status_code, 404)

    def edit(self, photo, choice):
        return self.client.post(reverse("photo_update", args=[photo.pk]), {"caption": "", "place_choice": choice})

    def test_photo_place_choice(self):
        place = self.place()
        photo = self.photo(latitude=37.5419, longitude=127.0566)
        self.edit(photo, "none")
        photo.refresh_from_db()
        self.assertEqual((photo.place, photo.place_manual), (None, True))
        self.edit(photo, str(place.pk))
        photo.refresh_from_db()
        self.assertEqual((photo.place, photo.place_manual), (place, True))
        self.edit(photo, "auto")
        photo.refresh_from_db()
        self.assertEqual((photo.place, photo.place_manual), (place, False))  # 200m 안이라 자동으로 다시 붙음

    def test_photo_place_choice_rejects_other_couple(self):
        other = Couple.objects.create()
        stranger = User.objects.create_user("y", password="pw", couple=other)
        theirs = Taste.objects.create(couple=other, author=stranger, category="장소", title="남의 곳")
        photo = self.photo()
        res = self.edit(photo, str(theirs.pk))
        self.assertEqual(res.status_code, 200)  # 폼 오류로 다시 보임
        photo.refresh_from_db()
        self.assertIsNone(photo.place)

    def test_photo_edit_initial_choice(self):
        place = self.place()
        auto = self.photo(place=place)
        manual = self.photo(place=place, place_manual=True)
        import re

        def checked(photo):
            html = self.client.get(reverse("photo_update", args=[photo.pk])).content.decode()
            return re.findall(r'name="place_choice" value="([^"]+)"[^>]*checked', html)

        self.assertEqual(checked(auto), ["auto"])
        self.assertEqual(checked(manual), [str(place.pk)])

    def test_photo_choices_for_picker(self):
        mine = self.photo(latitude=37.5, longitude=127.0)
        self.photo()
        self.stranger_photo()
        data = self.client.get(reverse("place_photo_choices")).json()["photos"]
        self.assertEqual([p["id"] for p in data], [mine.pk])
        self.assertEqual(set(data[0]), {"id", "src", "lat", "lng", "taken"})


class PlaceSearchSettingsTests(TestCase):
    """설정을 덮어쓰지 않은 실제 설정으로도 검색이 오류 없이 돈다 (KAKAO_CLIENT_ID 가 settings 에 있어야 한다)."""

    def test_search_with_real_settings(self):
        from . import placesearch

        with mock.patch.object(placesearch, "_http_json", return_value=[]):
            self.assertEqual(placesearch.search("성수"), [])


class MemoriesReviewFixTests(TestCase):
    """최종 검토에서 나온 것: 긴 해외 주소, 지운 장소의 직접 연결 사진."""

    setUp = UploadStorageTests.setUp
    tearDown = UploadStorageTests.tearDown
    png = UploadStorageTests.png

    def test_long_osm_address_is_trimmed(self):
        from . import placesearch

        long_name = "가" * 150
        osm = [{"name": long_name, "display_name": "아주 긴 주소, " * 40, "lat": "48.1", "lon": "11.5"}]
        with override_settings(KAKAO_CLIENT_ID=""), mock.patch.object(placesearch, "_http_json", return_value=osm):
            from django.core.cache import cache

            cache.clear()
            r = placesearch.search("뮌헨 시골")[0]
        self.assertLessEqual(len(r["address"]), 200)
        self.assertLessEqual(len(r["name"]), 100)

    def test_too_long_hidden_address_still_saves(self):
        res = self.client.post(reverse("taste_create") + "?kind=place", {"title": "곳", "latitude": "48.1", "longitude": "11.5", "address": "가" * 250})
        place = Taste.objects.get()
        self.assertRedirects(res, reverse("taste_detail", args=[place.pk]))
        self.assertEqual(len(place.address), 200)

    def test_deleted_place_photos_go_back_to_auto(self):
        a = Taste.objects.create(couple=self.couple, author=self.user, category="장소", title="A", latitude=37.5445, longitude=127.056)
        b = Taste.objects.create(couple=self.couple, author=self.user, category="장소", title="B", latitude=37.5449, longitude=127.056)
        photo = Photo.objects.create(couple=self.couple, uploaded_by=self.user, image=self.png(), latitude=37.5445, longitude=127.056, place=a, place_manual=True)
        self.client.post(reverse("taste_delete", args=[a.pk]))
        photo.refresh_from_db()
        self.assertEqual((photo.place, photo.place_manual), (b, False))


class RegionMapTests(TestCase):
    """색칠 지도: 점(장소·사진 위치)과 직접 표시(RegionMark)."""

    setUp = UploadStorageTests.setUp
    tearDown = UploadStorageTests.tearDown
    png = UploadStorageTests.png

    def mark(self, data, raw=None):
        import json as _json

        body = raw if raw is not None else _json.dumps(data)
        return self.client.post(reverse("region_mark"), body, content_type="application/json")

    def test_data_points_and_marks(self):
        from .models import RegionMark

        Taste.objects.create(couple=self.couple, author=self.user, category="장소", title="곳", latitude=37.54, longitude=127.05)
        Taste.objects.create(couple=self.couple, author=self.user, category="장소", title="위치 없음")
        Taste.objects.create(couple=self.couple, author=self.user, category="음악", title="노래", latitude=1, longitude=1)
        Photo.objects.create(couple=self.couple, uploaded_by=self.user, image=self.png(), latitude=33.5, longitude=126.5)
        Photo.objects.create(couple=self.couple, uploaded_by=self.user, image=self.png())
        other = Couple.objects.create()
        stranger = User.objects.create_user("z", password="pw", couple=other)
        Taste.objects.create(couple=other, author=stranger, category="장소", title="남의 곳", latitude=35.0, longitude=129.0)
        Photo.objects.create(couple=other, uploaded_by=stranger, image=self.png(), latitude=35.1, longitude=129.1)
        RegionMark.objects.create(couple=self.couple, level="sigungu", code="11040", state="on")
        RegionMark.objects.create(couple=other, level="sigungu", code="21010", state="on")

        data = self.client.get(reverse("region_data")).json()
        self.assertEqual(
            sorted((p["kind"], p["lat"], p["lng"]) for p in data["points"]),
            [("photo", 33.5, 126.5), ("place", 37.54, 127.05)],
        )
        self.assertEqual(data["marks"], [{"level": "sigungu", "code": "11040", "state": "on"}])

    def test_mark_on_off_auto(self):
        from .models import RegionMark

        self.assertEqual(self.mark({"level": "dong", "code": "1104065", "state": "on"}).json(), {"ok": True})
        self.mark({"level": "dong", "code": "1104065", "state": "off"})
        m = RegionMark.objects.get()
        self.assertEqual((m.state, m.updated_by), ("off", self.user))
        self.mark({"level": "dong", "code": "1104065", "state": "auto"})
        self.assertFalse(RegionMark.objects.exists())

    def test_mark_rejects_bad_input(self):
        bad = [
            {"level": "gu", "code": "11040", "state": "on"},
            {"level": "sigungu", "code": "11040", "state": "maybe"},
            {"level": "sigungu", "code": "abc", "state": "on"},
            {"level": "sigungu", "code": "1", "state": "on"},
            {"level": "sigungu", "code": "12345678901", "state": "on"},
        ]
        for data in bad:
            self.assertEqual(self.mark(data).status_code, 400, data)
        self.assertEqual(self.mark(None, raw="x").status_code, 400)
        self.assertEqual(self.mark(None, raw="[1]").status_code, 400)

    def test_login_required(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse("region_data")).status_code, 302)
        self.assertEqual(self.mark({"level": "dong", "code": "1104065", "state": "on"}).status_code, 302)


class WishlistTests(TestCase):
    """가고 싶은 곳과 목록."""

    setUp = UploadStorageTests.setUp
    tearDown = UploadStorageTests.tearDown

    def make_list(self, name="맛집", color="rose", couple=None):
        from .models import WishList

        return WishList.objects.create(couple=couple or self.couple, name=name, color=color)

    def wish_data(self, **extra):
        data = {"name": "성수 카페", "latitude": "37.5446", "longitude": "127.0559", "address": "서울 성동구", "memo": "브런치"}
        data.update(extra)
        return data

    def test_list_create_and_duplicate(self):
        from .models import WishList

        self.client.post(reverse("wishlist_create"), {"name": "맛집", "color": "rose"})
        res = self.client.post(reverse("wishlist_create"), {"name": "맛집", "color": "sky"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(WishList.objects.count(), 1)

    def test_wish_save_with_lists_and_merge_new_list(self):
        from .models import WishPlace

        food, trip = self.make_list("맛집"), self.make_list("여행", "sky")
        res = self.client.post(reverse("wish_create"), self.wish_data(lists=[food.pk, trip.pk], new_list=" 맛집 "))
        wish = WishPlace.objects.get()
        self.assertRedirects(res, reverse("wishes"))
        self.assertEqual((wish.latitude, wish.longitude, wish.memo), (37.5446, 127.0559, "브런치"))
        self.assertEqual(sorted(l.name for l in wish.lists.all()), ["맛집", "여행"])
        self.client.post(reverse("wish_create"), self.wish_data(name="부산", new_list="부산 여행"))
        self.assertEqual(WishPlace.objects.get(name="부산").lists.get().name, "부산 여행")

    def test_deleted_list_choice_shows_error(self):
        """고르는 사이에 상대가 목록을 지우면 왜 저장이 안 됐는지 보여 준다."""
        gone = self.make_list("카페")
        pk = gone.pk
        gone.delete()
        res = self.client.post(reverse("wish_create"), self.wish_data(lists=[pk]))
        self.assertContains(res, "목록이 바뀌었어요. 다시 골라 주세요.")

    def test_wish_needs_location(self):
        from .models import WishPlace

        for coords in ({"latitude": "", "longitude": ""}, {"latitude": "0", "longitude": "0"}):
            res = self.client.post(reverse("wish_create"), self.wish_data(**coords))
            self.assertContains(res, "위치를 골라 주세요.")
        self.assertFalse(WishPlace.objects.exists())

    def test_other_couple_list_and_wish(self):
        from .models import WishPlace

        other = Couple.objects.create()
        stranger = User.objects.create_user("z", password="pw", couple=other)
        theirs = self.make_list("남의 목록", couple=other)
        self.client.post(reverse("wish_create"), self.wish_data(lists=[theirs.pk]))
        self.assertFalse(WishPlace.objects.exists())
        their_wish = WishPlace.objects.create(couple=other, name="남의 곳", latitude=35, longitude=129, created_by=stranger)
        self.assertEqual(self.client.get(reverse("wish_update", args=[their_wish.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("wish_delete", args=[their_wish.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("wishlist_delete", args=[theirs.pk])).status_code, 404)

    def test_list_delete_keeps_places(self):
        from .models import WishList, WishPlace

        food = self.make_list("맛집")
        self.client.post(reverse("wish_create"), self.wish_data(lists=[food.pk]))
        self.client.post(reverse("wishlist_delete", args=[food.pk]))
        self.assertFalse(WishList.objects.exists())
        self.assertEqual(WishPlace.objects.get().lists.count(), 0)

    def test_page_filter_and_order(self):
        from django.utils import timezone as tz

        from .models import WishPlace

        food = self.make_list("맛집")
        done = WishPlace.objects.create(couple=self.couple, name="다녀온 곳", latitude=37.5, longitude=127, visited_at=tz.now())
        todo = WishPlace.objects.create(couple=self.couple, name="갈 곳", latitude=37.5, longitude=127)
        other = WishPlace.objects.create(couple=self.couple, name="다른 곳", latitude=37.5, longitude=127)
        todo.lists.add(food); done.lists.add(food)
        html = self.client.get(reverse("wishes")).content.decode()
        self.assertLess(html.index("갈 곳"), html.index("다녀온 곳"))
        html = self.client.get(reverse("wishes") + f"?list={food.pk}").content.decode()
        self.assertIn("갈 곳", html)
        self.assertNotIn("다른 곳", html)

    def test_edit_from_record_map_goes_back_there(self):
        """기록 지도 겹쳐 보기에서 들어온 고치기 화면은 기록 탭으로 돌아간다."""
        from .models import WishPlace

        w = WishPlace.objects.create(couple=self.couple, name="성수 카페", latitude=37.5, longitude=127)
        back = reverse("tastes") + "?tab=record"
        url = reverse("wish_update", args=[w.pk])
        self.assertContains(self.client.get(url + "?from=record"), f'href="{back}"')
        self.assertNotContains(self.client.get(url), f'href="{back}"')
        self.assertRedirects(self.client.post(url + "?from=record", self.wish_data()), back, fetch_redirect_response=False)
        self.assertRedirects(self.client.post(url + "?from=evil", self.wish_data()), reverse("wishes"))

    def test_recent_visits_first(self):
        """다녀온 곳끼리는 최근에 다녀온 곳이 먼저."""
        from datetime import timedelta

        from django.utils import timezone as tz

        from .models import WishPlace

        now = tz.now()
        WishPlace.objects.create(couple=self.couple, name="예전에 간 곳", latitude=37.5, longitude=127, visited_at=now - timedelta(days=30))
        WishPlace.objects.create(couple=self.couple, name="어제 간 곳", latitude=37.5, longitude=127, visited_at=now - timedelta(days=1))
        WishPlace.objects.create(couple=self.couple, name="아직 갈 곳", latitude=37.5, longitude=127)
        names = list(WishPlace.objects.values_list("name", flat=True))
        self.assertEqual(names, ["아직 갈 곳", "어제 간 곳", "예전에 간 곳"])

    def test_login_required(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse("wishes")).status_code, 302)


class WishVisitedTests(TestCase):
    """다녀왔어요 → 기록 장소, 지도 데이터, 기록 탭 카드."""

    setUp = UploadStorageTests.setUp
    tearDown = UploadStorageTests.tearDown
    png = UploadStorageTests.png

    def wish(self, couple=None, **fields):
        from .models import WishPlace

        data = {"name": "성수 카페", "latitude": 37.5446, "longitude": 127.0559, "address": "서울 성동구", "place_url": "https://place.map.kakao.com/1"}
        data.update(fields)
        return WishPlace.objects.create(couple=couple or self.couple, **data)

    def test_visited_creates_one_record(self):
        w = self.wish()
        photo = Photo.objects.create(couple=self.couple, uploaded_by=self.user, image=self.png(), latitude=37.5447, longitude=127.0559)
        res = self.client.post(reverse("wish_visited", args=[w.pk]))
        place = Taste.objects.get(category="장소")
        self.assertRedirects(res, reverse("taste_detail", args=[place.pk]))
        self.assertEqual((place.title, place.latitude, place.address, place.author), ("성수 카페", 37.5446, "서울 성동구", self.user))
        w.refresh_from_db(); photo.refresh_from_db()
        self.assertTrue(w.is_visited)
        self.assertEqual((w.visited_place, photo.place), (place, place))
        res = self.client.post(reverse("wish_visited", args=[w.pk]))
        self.assertRedirects(res, reverse("taste_detail", args=[place.pk]))
        self.assertEqual(Taste.objects.filter(category="장소").count(), 1)

    def test_visited_again_after_record_deleted(self):
        w = self.wish()
        self.client.post(reverse("wish_visited", args=[w.pk]))
        w.refresh_from_db()
        first_at = w.visited_at
        w.visited_place.delete()
        self.client.post(reverse("wish_visited", args=[w.pk]))
        w.refresh_from_db()
        self.assertEqual(Taste.objects.filter(category="장소").count(), 1)
        self.assertIsNotNone(w.visited_place)
        self.assertEqual(w.visited_at, first_at)

    def test_visited_other_couple_and_get(self):
        other = Couple.objects.create()
        theirs = self.wish(couple=other)
        self.assertEqual(self.client.post(reverse("wish_visited", args=[theirs.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("wish_visited", args=[self.wish().pk])).status_code, 405)

    def test_map_data(self):
        from django.utils import timezone as tz

        from .models import WishList

        food = WishList.objects.create(couple=self.couple, name="맛집", color="rose")
        todo = self.wish(name="갈 곳")
        todo.lists.add(food)
        self.wish(name="다녀온 곳", visited_at=tz.now())
        self.wish(couple=Couple.objects.create(), name="남의 곳")
        data = self.client.get(reverse("wish_map_data")).json()["places"]
        self.assertEqual(sorted(p["name"] for p in data), ["갈 곳", "다녀온 곳"])
        self.assertEqual(set(data[0]), {"id", "name", "lat", "lng", "color", "visited", "url", "address", "photos", "lists"})
        got = {p["name"]: p for p in data}
        self.assertEqual((got["갈 곳"]["color"], got["다녀온 곳"]["color"]), ("rose", "peach"))
        self.assertEqual([p["name"] for p in self.client.get(reverse("wish_map_data") + "?open=1").json()["places"]], ["갈 곳"])
        self.assertEqual([p["name"] for p in self.client.get(reverse("wish_map_data") + f"?list={food.pk}").json()["places"]], ["갈 곳"])

    def test_record_tab_card_counts_open(self):
        from django.utils import timezone as tz

        self.wish(name="a"); self.wish(name="b"); self.wish(name="c", visited_at=tz.now())
        html = self.client.get(reverse("tastes") + "?tab=record").content.decode()
        self.assertIn(reverse("wishes"), html)
        self.assertIn("가고 싶은 곳 · 2곳", html)


class MultiDayEventTests(TestCase):
    """여러 날 일정 (하루 종일만)."""

    setUp = ScreenTests.setUp
    event_form = ScreenTests.event_form

    def make(self, start, end=None, title="여행", user=None, scope=Event.SHARED):
        return Event.objects.create(couple=self.couple, created_by=user or self.a, title=title, date=start, end_date=end, scope=scope)

    def test_create_multi_day_clears_times(self):
        day = timezone.localdate()
        self.client.post(reverse("event_create"), self.event_form(date=day.isoformat(), end_date=(day + timedelta(days=2)).isoformat()))
        e = Event.objects.get()
        self.assertEqual(e.end_date, day + timedelta(days=2))
        self.assertEqual((e.start_time, e.end_time), (None, None))
        self.assertTrue(e.is_multi_day)
        self.assertEqual(e.span_days, 3)

    def test_end_date_same_day_is_single(self):
        day = timezone.localdate()
        self.client.post(reverse("event_create"), self.event_form(end_date=day.isoformat()))
        e = Event.objects.get()
        self.assertIsNone(e.end_date)
        self.assertFalse(e.is_multi_day)
        self.assertIsNotNone(e.start_time)

    def test_end_date_before_start_rejected(self):
        day = timezone.localdate()
        res = self.client.post(reverse("event_create"), self.event_form(end_date=(day - timedelta(days=1)).isoformat()))
        self.assertContains(res, "끝나는 날은 시작하는 날보다 뒤여야 해요.")
        self.assertFalse(Event.objects.exists())

    def test_longer_than_60_days_rejected(self):
        day = timezone.localdate()
        res = self.client.post(reverse("event_create"), self.event_form(end_date=(day + timedelta(days=60)).isoformat()))
        self.assertContains(res, "여러 날 일정은 60일까지 넣을 수 있어요.")
        self.client.post(reverse("event_create"), self.event_form(end_date=(day + timedelta(days=59)).isoformat()))
        self.assertEqual(Event.objects.get().span_days, 60)

    def test_month_shows_event_started_last_month(self):
        first = timezone.localdate().replace(day=1)
        start = first - timedelta(days=4)
        e = self.make(start, first + timedelta(days=1))
        res = self.client.get(reverse("calendar") + f"?month={first:%Y-%m}&day={first + timedelta(days=1):%Y-%m-%d}")
        cells = {c["date"]: c for week in res.context["weeks"] for c in week}
        self.assertIn(e, cells[first]["events"])
        self.assertIn(e, cells[first + timedelta(days=1)]["events"])
        self.assertNotIn(e, cells[first + timedelta(days=2)]["events"])
        # 그날 일정은 이제 날짜 팝업에서 본다
        self.assertIn(e, list(self.client.get(reverse("day_popup", args=[(first + timedelta(days=1)).isoformat()])).context["events"]))

    def test_ongoing_trip_upcoming_and_editable(self):
        today = timezone.localdate()
        trip = self.make(today - timedelta(days=1), today + timedelta(days=1))
        done = self.make(today - timedelta(days=2), today - timedelta(days=1), title="끝난 여행")
        self.assertIn(trip, list(self.client.get(reverse("calendar")).context["upcoming"]))
        self.assertIn(trip, list(self.client.get(reverse("home")).context["today_events"]))
        self.assertFalse(trip.is_past)
        self.assertTrue(done.is_past)
        page = self.client.get(reverse("event_update", args=[trip.pk]))
        self.assertNotContains(page, "지난 일정은 수정할 수 없어요")
        self.client.post(reverse("event_update", args=[trip.pk]), self.event_form(
            text="부산 여행", date=trip.date.isoformat(), end_date=trip.end_date.isoformat()))
        trip.refresh_from_db()
        self.assertEqual(trip.title, "부산 여행")
        self.assertContains(self.client.get(reverse("event_update", args=[done.pk])), "지난 일정은 수정할 수 없어요")

    def test_edit_form_prefills_end_date(self):
        today = timezone.localdate()
        trip = self.make(today, today + timedelta(days=2))
        page = self.client.get(reverse("event_update", args=[trip.pk]))
        self.assertEqual(page.context["form"].initial["end_date"], trip.end_date)

    def test_ics_multi_day_all_day(self):
        from .models import CalendarFeed

        today = timezone.localdate()
        self.make(today + timedelta(days=3), today + timedelta(days=5))
        feed, _ = CalendarFeed.objects.get_or_create(user=self.a)
        text = self.client.get(reverse("calendar_feed", args=[feed.token])).content.decode()
        self.assertIn(f"DTSTART;VALUE=DATE:{today + timedelta(days=3):%Y%m%d}", text)
        self.assertIn(f"DTEND;VALUE=DATE:{today + timedelta(days=6):%Y%m%d}", text)

    def test_event_item_shows_range(self):
        today = timezone.localdate()
        start, end = today + timedelta(days=1), today + timedelta(days=3)
        self.make(start, end)
        res = self.client.get(reverse("calendar"))
        self.assertContains(res, f"{start.month}. {start.day}. – {end.month}. {end.day}. · 하루 종일")

    def test_label_past_uses_last_date(self):
        today = timezone.localdate()
        label = Label.objects.create(couple=self.couple, kind=Label.TAG, name="부산")
        trip = self.make(today - timedelta(days=1), today + timedelta(days=1))
        trip.labels.add(label)
        res = self.client.get(reverse("calendar") + f"?label={label.pk}")
        self.assertIn(trip, res.context["label_upcoming"])
        self.assertNotIn(trip, res.context["label_past"])


class CalendarLaneTests(TestCase):
    """큰 달력: 여러 날 막대 조각과 줄(lane)."""

    setUp = ScreenTests.setUp

    def week(self):
        # 다음 주 일요일부터 7일 (오늘과 상관없이 미래)
        today = timezone.localdate()
        sunday = today + timedelta(days=(6 - today.weekday()) % 7 + 7)
        return [sunday + timedelta(days=i) for i in range(7)]

    def make(self, start, end=None, title="일정"):
        return Event.objects.create(couple=self.couple, created_by=self.a, title=title, date=start, end_date=end)

    def lanes(self, week, events):
        from .views import calendar_lanes

        return calendar_lanes(week, events)

    def test_multi_day_keeps_lane_start_end_title(self):
        w = self.week()
        single = self.make(w[1], title="하루")
        trip = self.make(w[1], w[3], title="여행")
        days = self.lanes(w, [single, trip])
        pieces = {i: [p for p in day if p["event"] == trip] for i, day in enumerate(days)}
        self.assertEqual({i: [p["lane"] for p in ps] for i, ps in pieces.items() if ps}, {1: [0], 2: [0], 3: [0]})
        self.assertEqual([(p["start"], p["end"], p["title"]) for i in (1, 2, 3) for p in pieces[i]],
                         [(True, False, True), (False, False, False), (False, True, False)])
        self.assertEqual([p["lane"] for p in days[1] if p["event"] == single], [1])

    def test_title_on_week_first_cell(self):
        w = self.week()
        trip = self.make(w[0] - timedelta(days=2), w[1])
        days = self.lanes(w, [trip])
        self.assertEqual([(p["start"], p["title"], p["end"]) for p in days[0]], [(False, True, False)])
        self.assertEqual([(p["start"], p["title"], p["end"]) for p in days[1]], [(False, False, True)])

    def test_cells_overflow_and_hole(self):
        w = self.week()
        a = self.make(w[2], w[3], "가")
        b = self.make(w[3], w[4], "나")
        c = self.make(w[3], title="다")
        res = self.client.get(reverse("calendar") + f"?month={w[3]:%Y-%m}")
        cells = {cell["date"]: cell for week in res.context["weeks"] for cell in week}
        self.assertEqual(cells[w[3]]["more"], 1)
        self.assertEqual([p["event"] for p in cells[w[3]]["pieces"]], [a, b])
        # 4번째 날(w[4])은 줄 0 이 비고 줄 1 에 '나'
        self.assertIsNone(cells[w[4]]["pieces"][0])
        self.assertEqual(cells[w[4]]["pieces"][1]["event"], b)
        self.assertContains(res, 'class="piece multi s')

    def test_time_fields_fit(self):
        self.assertContains(self.client.get(reverse("event_create")), 'class="time-row"')


class EventMoveTests(TestCase):
    """큰 달력에서 끌어서 옮기기 (event_move)."""

    setUp = ScreenTests.setUp

    def make(self, start, end=None, user=None, scope=Event.SHARED, **kw):
        return Event.objects.create(couple=self.couple, created_by=user or self.a, title="일정", date=start, end_date=end, scope=scope, **kw)

    def move(self, event, day, raw=None):
        import json

        body = raw if raw is not None else json.dumps({"date": day.isoformat() if hasattr(day, "isoformat") else day})
        return self.client.post(reverse("event_move", args=[event.pk]), body, content_type="application/json")

    def test_move_single_keeps_time(self):
        from datetime import time

        today = timezone.localdate()
        e = self.make(today + timedelta(days=1), start_time=time(14), end_time=time(16))
        res = self.move(e, today + timedelta(days=5))
        self.assertEqual(res.json(), {"ok": True, "date": (today + timedelta(days=5)).isoformat(), "end_date": None})
        e.refresh_from_db()
        self.assertEqual((e.date, e.start_time, e.end_time), (today + timedelta(days=5), time(14), time(16)))

    def test_move_multi_day_keeps_length_across_month(self):
        from datetime import date

        e = self.make(date(2027, 11, 29), date(2027, 12, 2))
        self.move(e, date(2027, 12, 27))
        e.refresh_from_db()
        self.assertEqual((e.date, e.end_date), (date(2027, 12, 27), date(2027, 12, 30)))

    def test_ongoing_trip_can_be_pushed_but_not_into_past(self):
        today = timezone.localdate()
        trip = self.make(today - timedelta(days=1), today + timedelta(days=1))
        self.assertEqual(self.move(trip, today).status_code, 200)
        trip.refresh_from_db()
        self.assertEqual((trip.date, trip.end_date), (today, today + timedelta(days=2)))
        res = self.move(trip, today - timedelta(days=5))
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.json(), {"ok": False, "error": "지난 날로는 옮길 수 없어요."})

    def test_past_event_cannot_move(self):
        today = timezone.localdate()
        e = self.make(today - timedelta(days=3))
        res = self.move(e, today + timedelta(days=1))
        self.assertEqual(res.json(), {"ok": False, "error": "지난 일정은 옮길 수 없어요."})
        e.refresh_from_db()
        self.assertEqual(e.date, today - timedelta(days=3))

    def test_partner_personal_movable_and_other_couple_404(self):
        today = timezone.localdate()
        theirs = self.make(today + timedelta(days=1), user=self.b, scope=Event.PERSONAL)
        self.assertEqual(self.move(theirs, today + timedelta(days=2)).status_code, 200)  # 개인 일정도 함께 보고 고친다
        other = Couple.objects.create()
        u = User.objects.create_user("c", password="pw", couple=other)
        foreign = Event.objects.create(couple=other, created_by=u, title="남", date=today + timedelta(days=1))
        self.assertEqual(self.move(foreign, today + timedelta(days=2)).status_code, 404)

    def test_bad_input(self):
        e = self.make(timezone.localdate() + timedelta(days=1))
        self.assertEqual(self.client.get(reverse("event_move", args=[e.pk])).status_code, 405)
        for raw in ('"x"', "x", '{"date": "2026-13-01"}', "{}"):
            res = self.move(e, None, raw=raw)
            self.assertEqual(res.status_code, 400, raw)
            self.assertEqual(res.json()["error"], "옮기지 못했어요. 잠시 뒤 다시 해 볼까요?")

    def test_message_and_undo_button(self):
        today = timezone.localdate()
        e = self.make(today + timedelta(days=1))
        new = today + timedelta(days=4)
        self.move(e, new)
        page = self.client.get(reverse("calendar") + f"?month={new:%Y-%m}")
        self.assertContains(page, f"{new.month}월 {new.day}일로 옮겼어요.")
        self.assertContains(page, f'data-undo-event="{e.pk}"')
        self.assertContains(page, f'data-undo-date="{today + timedelta(days=1):%Y-%m-%d}"')
        # 한 번만 보인다
        self.assertNotContains(self.client.get(reverse("calendar")), "로 옮겼어요.")

    def test_undo_hidden_when_it_would_be_past(self):
        """옮긴 그날은 되돌려도 지난 일정이 아니다. 자정이 지나 옛 날짜가 지난 날이 되면 되돌리기를 감춘다."""
        today = timezone.localdate()
        e = self.make(today)
        self.move(e, today + timedelta(days=3))
        with patch("django.utils.timezone.localdate", return_value=today + timedelta(days=1)):
            page = self.client.get(reverse("calendar"))
        self.assertContains(page, "로 옮겼어요.")
        self.assertNotContains(page, "data-undo-event")

    def test_drag_attributes_on_big_calendar(self):
        today = timezone.localdate()
        e = self.make(today + timedelta(days=1))
        page = self.client.get(reverse("calendar") + f"?month={e.date:%Y-%m}")
        self.assertContains(page, f'data-drop-date="{e.date:%Y-%m-%d}"')
        self.assertContains(page, 'draggable="true"')
        self.assertContains(page, "calendar-drag.js")

    def test_far_date_is_400_not_500(self):
        today = timezone.localdate()
        e = self.make(today + timedelta(days=1), today + timedelta(days=3))
        res = self.move(e, "9999-12-31")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.json()["error"], "옮기지 못했어요. 잠시 뒤 다시 해 볼까요?")

    def test_old_notice_is_dropped(self):
        """옮긴 지 오래된 안내(다시 불러오기가 끊긴 경우 등)는 나중에 보이지 않는다."""
        from datetime import datetime

        today = timezone.localdate()
        e = self.make(today + timedelta(days=1))
        self.move(e, today + timedelta(days=2))
        later = timezone.now() + timedelta(minutes=11)
        with patch("django.utils.timezone.now", return_value=later):
            page = self.client.get(reverse("calendar"))
        self.assertNotContains(page, "로 옮겼어요.")

    def test_undo_says_reverted_without_button(self):
        import json

        today = timezone.localdate()
        e = self.make(today + timedelta(days=1))
        self.move(e, today + timedelta(days=4))
        self.client.post(reverse("event_move", args=[e.pk]), json.dumps({"date": (today + timedelta(days=1)).isoformat(), "undo": True}), content_type="application/json")
        page = self.client.get(reverse("calendar"))
        self.assertContains(page, "되돌렸어요.")
        self.assertNotContains(page, "data-undo-event")

    def test_big_calendar_has_server_today(self):
        page = self.client.get(reverse("calendar"))
        self.assertContains(page, f'data-today="{timezone.localdate():%Y-%m-%d}"')

    def test_login_required(self):
        e = self.make(timezone.localdate() + timedelta(days=1))
        self.client.logout()
        self.assertEqual(self.move(e, timezone.localdate()).status_code, 302)


class LabelManageTests(TestCase):
    """이름표(@카테고리 #태그) 관리 화면."""

    setUp = ScreenTests.setUp
    event_form = ScreenTests.event_form

    def label(self, name, kind=Label.TAG, color="sky", couple=None):
        return Label.objects.create(couple=couple or self.couple, kind=kind, name=name, color=color)

    def event(self, *labels, user=None, scope=Event.SHARED):
        e = Event.objects.create(couple=self.couple, created_by=user or self.a, title="일정", date=timezone.localdate() + timedelta(days=1), scope=scope)
        e.labels.add(*labels)
        return e

    def test_create_without_event_and_list(self):
        res = self.client.post(reverse("label_create"), {"kind": "tag", "name": "카페", "color": "rose"})
        self.assertRedirects(res, reverse("labels"))
        lab = Label.objects.get(name="카페")
        self.assertEqual((lab.kind, lab.color), (Label.TAG, "rose"))
        page = self.client.get(reverse("labels"))
        self.assertContains(page, "#카페")
        self.assertEqual([l.count for l in page.context["tags"] if l.pk == lab.pk], [0])
        self.assertNotIn("counts", page.context)

    def test_create_duplicate_and_bad_names(self):
        self.label("카페")
        res = self.client.post(reverse("label_create"), {"kind": "tag", "name": " 카페 ", "color": "rose"})
        self.assertContains(res, "이미 있는 태그예요.")
        for bad in ("동네 카페", "@카페", "#카페", ""):
            res = self.client.post(reverse("label_create"), {"kind": "category", "name": bad, "color": "rose"})
            self.assertEqual(res.status_code, 200, bad)
        self.assertContains(self.client.post(reverse("label_create"), {"kind": "tag", "name": "동네 카페", "color": "sky"}),
                            "태그에는 띄어쓰기와 @·# 를 넣을 수 없어요.")
        # 종류가 다르면 같은 이름도 된다
        self.client.post(reverse("label_create"), {"kind": "category", "name": "카페", "color": "sky"})
        self.assertEqual(Label.objects.filter(name="카페").count(), 2)

    def test_rename_and_recolor_shows_in_event_text(self):
        lab = self.label("성수")
        e = self.event(lab)
        self.client.post(reverse("label_update", args=[lab.pk]), {"name": "성수동", "color": "lav"})
        lab.refresh_from_db()
        self.assertEqual((lab.name, lab.color), ("성수동", "lav"))
        page = self.client.get(reverse("event_update", args=[e.pk]))
        self.assertIn("#성수동", page.context["form"].initial["text"])

    def test_rename_to_existing_merges(self):
        old = self.label("성수", color="sky")
        target = self.label("성수동", color="rose")
        only_old = self.event(old)
        both = self.event(old, target)
        res = self.client.post(reverse("label_update", args=[old.pk]), {"name": "성수동", "color": "lav"}, follow=True)
        self.assertContains(res, "#성수동에 합쳤어요.")
        self.assertFalse(Label.objects.filter(pk=old.pk).exists())
        target.refresh_from_db()
        self.assertEqual(target.color, "rose")
        self.assertEqual(list(only_old.labels.all()), [target])
        self.assertEqual(list(both.labels.all()), [target])

    def test_delete_keeps_events(self):
        lab = self.label("성수")
        e = self.event(lab)
        self.client.post(reverse("label_delete", args=[lab.pk]))
        self.assertFalse(Label.objects.filter(pk=lab.pk).exists())
        self.assertTrue(Event.objects.filter(pk=e.pk).exists())
        self.assertEqual(e.labels.count(), 0)

    def test_other_couple_404(self):
        other = Couple.objects.create()
        lab = self.label("남의것", couple=other)
        self.assertEqual(self.client.get(reverse("label_update", args=[lab.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("label_delete", args=[lab.pk])).status_code, 404)
        self.assertNotContains(self.client.get(reverse("labels")), "남의것")

    def test_counts_include_partner_personal(self):
        lab = self.label("운동")
        self.event(lab)
        self.event(lab, user=self.b, scope=Event.PERSONAL)
        self.assertEqual([l.count for l in self.client.get(reverse("labels")).context["tags"] if l.pk == lab.pk], [2])

    def test_calendar_links(self):
        self.assertContains(self.client.get(reverse("calendar")), reverse("labels"))
        lab = self.label("성수")
        self.event(lab)
        self.assertContains(self.client.get(reverse("calendar")), "태그 관리")

    def test_merge_queries_do_not_grow_with_events(self):
        """합치기는 일정 수와 상관없이 같은 수의 쿼리로."""
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        def merge(n, suffix):
            old, target = self.label("가" + suffix), self.label("나" + suffix)
            for _ in range(n):
                self.event(old)
            with CaptureQueriesContext(connection) as ctx:
                self.client.post(reverse("label_update", args=[old.pk]), {"name": "나" + suffix, "color": "sky"})
            self.assertEqual(target.events.count(), n)
            return len(ctx)

        self.assertEqual(merge(1, "1"), merge(6, "2"))

    def test_merge_message_vowel_ending(self):
        """받침 없는 이름도 어색하지 않게 ('#데이트 과' 가 아니라 '#데이트에')."""
        old = self.label("데이투")
        self.label("데이트")
        res = self.client.post(reverse("label_update", args=[old.pk]), {"name": "데이트", "color": "sky"}, follow=True)
        self.assertContains(res, "#데이트에 합쳤어요.")

    def test_calendar_sets_csrf_cookie_for_drag(self):
        """끌어서 옮기기는 csrftoken 쿠키를 읽으므로 캘린더가 쿠키를 꼭 준다."""
        from django.test import Client

        c = Client(enforce_csrf_checks=True)
        c.force_login(self.a)
        res = c.get(reverse("calendar"))
        self.assertIn("csrftoken", res.cookies)

    def test_login_required(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse("labels")).status_code, 302)


class PhotoThumbTests(TestCase):
    """작은 사진(320px): 만들기·지우기·한도·채우기 명령·앨범 격자."""

    setUp = UploadStorageTests.setUp
    tearDown = UploadStorageTests.tearDown

    def jpeg(self, name="a.jpg", w=600, h=400, gps=True):
        import io

        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image

        img = Image.new("RGB", (w, h), (200, 80, 60))
        buf = io.BytesIO()
        exif = Image.Exif()
        if gps:
            exif[0x8825] = {1: "N", 2: (37.0, 32.0, 0.0), 3: "E", 4: (127.0, 3.0, 0.0)}
            exif[0x010F] = "TestCam"
        img.save(buf, "JPEG", exif=exif)
        return SimpleUploadedFile(name, buf.getvalue(), content_type="image/jpeg")

    def upload(self, **kw):
        self.client.post(reverse("photo_create"), {"image": self.jpeg(**kw)})
        return Photo.objects.latest("pk")

    def test_upload_makes_small_thumb_without_exif(self):
        from django.core.files.storage import default_storage
        from PIL import Image

        p = self.upload()
        self.assertTrue(p.thumb.name.endswith("-thumb.jpg"))
        self.assertEqual(p.thumb.name, p.image.name.rsplit(".", 1)[0] + "-thumb.jpg")
        with default_storage.open(p.thumb.name, "rb") as f:
            raw = f.read()
            img = Image.open(f)
            img.load()
        self.assertEqual(max(img.size), 320)
        self.assertEqual(len(img.getexif()), 0)
        self.assertNotIn(b"TestCam", raw)
        self.assertEqual(p.thumb_size, len(raw))
        self.assertEqual(p.thumb_url, p.thumb.url)

    def test_replace_and_delete_remove_thumb(self):
        from django.core.files.storage import default_storage

        p = self.upload()
        old = p.thumb.name
        self.client.post(reverse("photo_update", args=[p.pk]), {"image": self.jpeg("b.jpg"), "caption": ""})
        p.refresh_from_db()
        self.assertFalse(default_storage.exists(old))
        self.assertTrue(default_storage.exists(p.thumb.name))
        current = p.thumb.name
        self.client.post(reverse("photo_delete", args=[p.pk]))
        self.assertFalse(default_storage.exists(current))

    def test_leave_removes_thumbs(self):
        from django.core.files.storage import default_storage

        p = self.upload()
        name = p.thumb.name
        self.client.post(reverse("couple_leave"))
        self.assertFalse(default_storage.exists(name))

    def test_thumb_failure_keeps_upload(self):
        from .thumbs import make_thumb

        self.assertIsNone(make_thumb(__import__("io").BytesIO(b"not an image")))
        with patch("couples.thumbs.make_thumb", return_value=None):
            p = self.upload()
        self.assertFalse(p.thumb)
        self.assertEqual(p.thumb_size, 0)
        self.assertEqual(p.thumb_url, p.image.url)

    def test_quota_counts_thumbs(self):
        from . import quota

        p = self.upload()
        self.assertEqual(quota.used_bytes(self.couple), p.size + p.thumb_size)

    def test_command_fills_missing_thumbs(self):
        from io import StringIO

        from django.core.management import call_command

        with patch("couples.thumbs.make_thumb", return_value=None):
            p = self.upload()
        out = StringIO()
        call_command("make_photo_thumbs", "--dry-run", stdout=out)
        p.refresh_from_db()
        self.assertFalse(p.thumb)
        self.assertIn("1장", out.getvalue())
        out = StringIO()
        call_command("make_photo_thumbs", stdout=out)
        p.refresh_from_db()
        self.assertTrue(p.thumb)
        self.assertIn("만든 1장", out.getvalue())

    def test_album_grid_uses_thumb(self):
        p = self.upload()
        self.assertContains(self.client.get(reverse("albums")), p.thumb.url)


class PhotoMapDataTests(TestCase):
    """사진 핀(photo_map_data)과 장소 사진 줄(place_photo_strip)."""

    setUp = UploadStorageTests.setUp
    tearDown = UploadStorageTests.tearDown

    def photo(self, lat=37.5, lng=127.0, place=None, couple=None, taken=None, thumb=True):
        from datetime import date

        p = Photo.objects.create(couple=couple or self.couple, uploaded_by=self.user, image="photos/x.jpg", latitude=lat, longitude=lng,
                                 place=place, taken_on=taken or date(2026, 11, 8))
        if thumb:
            p.thumb = f"photos/x-{p.pk}-thumb.jpg"
            p.save(update_fields=["thumb"])
        return p

    def place(self, lat=37.5, lng=127.0, couple=None):
        return Taste.objects.create(couple=couple or self.couple, author=self.user, category=Taste.PLACE, title="장소", latitude=lat, longitude=lng)

    def data(self):
        return {p["id"]: p for p in self.client.get(reverse("photo_map_data")).json()["photos"]}

    def test_which_photos_get_pins(self):
        free = self.photo()
        linked = self.photo(place=self.place())
        no_coord_place = Taste.objects.create(couple=self.couple, author=self.user, category=Taste.PLACE, title="위치 없음")
        manual = self.photo(place=no_coord_place)
        no_loc = self.photo(lat=None, lng=None)
        other = Couple.objects.create()
        foreign = self.photo(couple=other)
        ids = set(self.data())
        self.assertIn(free.pk, ids)
        self.assertIn(manual.pk, ids)
        self.assertFalse({linked.pk, no_loc.pk, foreign.pk} & ids)

    def test_pin_fields_and_missing_thumb(self):
        from datetime import date

        p = self.photo(taken=date(2026, 11, 8))
        q = self.photo(thumb=False, taken=None)
        Photo.objects.filter(pk=q.pk).update(taken_on=None)
        d = self.data()
        self.assertEqual(set(d[p.pk]), {"id", "lat", "lng", "thumb", "url", "date"})
        self.assertEqual(d[p.pk]["date"], "2026-11-08")
        self.assertEqual(d[p.pk]["url"], reverse("photo_detail", args=[p.pk]))
        self.assertIsNotNone(d[p.pk]["thumb"])
        self.assertIsNone(d[q.pk]["thumb"])
        self.assertEqual(d[q.pk]["date"], timezone.localdate().isoformat())

    def test_pins_capped_at_500_newest(self):
        from datetime import date, timedelta as td

        base = date(2025, 1, 1)
        Photo.objects.bulk_create([
            Photo(couple=self.couple, uploaded_by=self.user, image="photos/x.jpg", latitude=37.5, longitude=127.0, taken_on=base + td(days=i))
            for i in range(501)
        ])
        photos = self.client.get(reverse("photo_map_data")).json()["photos"]
        self.assertEqual(len(photos), 500)
        self.assertEqual(photos[0]["date"], (base + td(days=500)).isoformat())
        self.assertNotIn(base.isoformat(), {p["date"] for p in photos})

    def test_place_strip(self):
        from datetime import date, timedelta as td

        pl = self.place()
        Photo.objects.bulk_create([
            Photo(couple=self.couple, uploaded_by=self.user, image="photos/x.jpg", latitude=37.5, longitude=127.0, place=pl, taken_on=date(2026, 1, 1) + td(days=i))
            for i in range(61)
        ])
        res = self.client.get(reverse("place_photo_strip", args=[pl.pk])).json()
        self.assertEqual(len(res["photos"]), 60)
        self.assertEqual(res["total"], 61)
        self.assertEqual(res["photos"][0]["date"], "2026-01-02")  # 최근 60장 (가장 오래된 1장 빠짐), 날짜 순
        self.assertEqual(res["more_url"], reverse("taste_detail", args=[pl.pk]))
        other = self.place(couple=Couple.objects.create())
        self.assertEqual(self.client.get(reverse("place_photo_strip", args=[other.pk])).status_code, 404)

    def test_place_data_has_strip_url(self):
        pl = self.place()
        places = self.client.get(reverse("place_map_data")).json()["places"]
        self.assertEqual(places[0]["strip"], reverse("place_photo_strip", args=[pl.pk]))

    def test_login_required(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse("photo_map_data")).status_code, 302)


class PhotoPinScreenTests(TestCase):
    setUp = UploadStorageTests.setUp
    tearDown = UploadStorageTests.tearDown

    def test_record_tab_has_photo_overlay(self):
        page = self.client.get(reverse("tastes") + "?tab=record")
        self.assertContains(page, "data-photo-overlay")
        self.assertContains(page, f'data-photo-url="{reverse("photo_map_data")}"')
        self.assertContains(page, "사진도 보기")


class PhotoPinReviewFixTests(TestCase):
    """최종 검토에서 나온 것."""

    setUp = UploadStorageTests.setUp
    tearDown = UploadStorageTests.tearDown

    def test_pin_url_not_url_encoded(self):
        """서명 주소의 & 를 %26 으로 바꾸면 R2 가 거절한다. 핀은 DOM 으로 만들고 주소를 그대로 쓴다."""
        from pathlib import Path

        js = (Path(__file__).resolve().parent.parent / "static/js/map.js").read_text()
        self.assertNotIn("encodeURIComponent)", js)
        self.assertIn("function photoPinEl", js)
        self.assertIn("photoPinEl: photoPinEl", js)

    def test_grids_use_thumbs(self):
        for name in ("templates/couples/place_photos.html", "templates/couples/home.html"):
            from pathlib import Path

            html = (Path(__file__).resolve().parent.parent / name).read_text()
            self.assertNotIn("p.image.url", html, name)

    def test_strip_falls_back_to_original(self):
        from datetime import date

        place = Taste.objects.create(couple=self.couple, author=self.user, category=Taste.PLACE, title="장소", latitude=37.5, longitude=127.0)
        p = Photo.objects.create(couple=self.couple, uploaded_by=self.user, image="photos/x.jpg", place=place, taken_on=date(2026, 1, 1))
        item = self.client.get(reverse("place_photo_strip", args=[place.pk])).json()["photos"][0]
        self.assertEqual(item["thumb"], p.image.url)

    def test_thumb_storage_error_keeps_upload(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        png = UploadStorageTests.png(self)
        from unittest.mock import MagicMock

        broken = MagicMock()
        broken.save.side_effect = OSError("R2 down")
        with patch("couples.thumbs.default_storage", broken):  # 작은 사진 저장만 실패
            res = self.client.post(reverse("photo_create"), {"image": png})
        self.assertEqual(res.status_code, 302)
        p = Photo.objects.get()
        self.assertFalse(p.thumb)


class PhotoPinMinorTests(TestCase):
    """사진 핀 작은 것들."""

    setUp = UploadStorageTests.setUp
    tearDown = UploadStorageTests.tearDown

    def photo(self, **kw):
        from datetime import date

        kw.setdefault("taken_on", date(2026, 1, 1))
        return Photo.objects.create(couple=self.couple, uploaded_by=self.user, image=kw.pop("image", "photos/x.jpg"), **kw)

    def test_command_skips_heic_and_names_storage(self):
        from io import StringIO

        from django.core.management import call_command

        self.photo(image="photos/a.heic")
        out = StringIO()
        call_command("make_photo_thumbs", stdout=out)
        text = out.getvalue()
        self.assertIn("HEIC 1장은 건너뛰어요", text)
        self.assertIn("저장소: FileSystemStorage", text)  # 감싼 이름(DefaultStorage) 말고 실제 저장소
        self.assertIn("만든 0장 · 못 만든 0장", text)

    def test_big_non_jpeg_pixels_rejected(self):
        import io

        from PIL import Image

        from .thumbs import make_thumb

        buf = io.BytesIO()
        Image.new("1", (7000, 7000)).save(buf, "PNG")  # 4900만 화소 PNG
        self.assertIsNone(make_thumb(buf))

    def test_strip_takes_newest_60_in_date_order(self):
        from datetime import date, timedelta as td

        place = Taste.objects.create(couple=self.couple, author=self.user, category=Taste.PLACE, title="장소", latitude=37.5, longitude=127.0)
        for i in range(61):
            self.photo(place=place, taken_on=date(2026, 1, 1) + td(days=i))
        dates = [p["date"] for p in self.client.get(reverse("place_photo_strip", args=[place.pk])).json()["photos"]]
        self.assertEqual(dates[0], "2026-01-02")
        self.assertEqual(dates[-1], (date(2026, 1, 1) + td(days=60)).isoformat())
        self.assertEqual(dates, sorted(dates))

    def test_cluster_strip_capped(self):
        from pathlib import Path

        js = (Path(__file__).resolve().parent.parent / "static/js/map.js").read_text()
        self.assertIn("STRIP_MAX = 60", js)

    def test_quota_leaves_room_for_thumb(self):
        from . import quota

        with override_settings(MEDIA_QUOTA_PER_COUPLE_BYTES=1000):
            self.assertIsNone(quota.problem(self.couple, 100, with_thumb=True))
            self.assertIsNotNone(quota.problem(self.couple, 1000, with_thumb=True))
            self.assertIsNone(quota.problem(self.couple, 1000))  # 취향 이미지 등 작은 사진이 없는 파일  # 원본만으로는 딱 맞아도 작은 사진 자리가 없다

    def test_pin_colors_are_tokens(self):
        from pathlib import Path

        css = (Path(__file__).resolve().parent.parent / "static/css/app.css").read_text()
        self.assertIn("--pin-ring:", css)
        for rule in (".photo-pin {", ".wish-pin {", ".map-pin {"):
            line = next(l for l in css.splitlines() if l.startswith(rule))
            self.assertNotIn("#fff", line, rule)


class ScreenTidyTests(TestCase):
    """화면 정리: 사진 올리기 자리, 위 로고·우리, 장소 기록하기 버튼, 목록 칩."""

    setUp = ScreenTests.setUp

    def test_album_upload_button_in_header_once(self):
        html = self.client.get(reverse("albums")).content.decode()
        head = html.split('<h1 class="page-title">앨범</h1>')[1].split("</header>")[0]
        self.assertIn(reverse("photo_create"), head)  # 사진이 있든 없든 머리의 같은 자리
        self.assertNotIn(f'<a class="btn primary" href="{reverse("photo_create")}">', html)

    def test_brand_head_on_other_tabs(self):
        for name in ("tastes", "calendar", "albums"):
            html = self.client.get(reverse(name)).content.decode()
            self.assertIn('class="row-between home-head brand-head"', html, name)
            self.assertIn(reverse("us"), html, name)

    def test_no_place_record_button(self):
        self.assertNotContains(self.client.get(reverse("tastes") + "?tab=record"), "장소 기록하기")

    def test_wish_list_chip_styles(self):
        from pathlib import Path

        css = (Path(__file__).resolve().parent.parent / "static/css/app.css").read_text()
        self.assertIn('.wish-list-pick .choice input[type="checkbox"]', css)
        self.assertIn(".wish-list-pick .choice:has(input:checked)", css)
        self.assertNotIn(".wish-list-pick .choice { border-left", css)


class WishOnRecordTabTests(TestCase):
    """기록 탭의 가고 싶은 곳: 펼쳐 보기, 지도 카드의 목록 이름, 겹쳐 보기 핀 묶음."""

    setUp = ScreenTests.setUp

    def make(self):
        from .models import WishList, WishPlace

        busan = WishList.objects.create(couple=self.couple, name="부산여행", color="sky")
        food = WishList.objects.create(couple=self.couple, name="맛집", color="rose")
        w = WishPlace.objects.create(couple=self.couple, name="해운대", latitude=35.16, longitude=129.16, address="부산 해운대구")
        w.lists.add(busan, food)
        done = WishPlace.objects.create(couple=self.couple, name="다녀온 곳", latitude=35.1, longitude=129.0, visited_at=timezone.now())
        return w, done

    def test_map_data_has_list_names(self):
        w, _ = self.make()
        item = next(p for p in self.client.get(reverse("wish_map_data")).json()["places"] if p["id"] == w.pk)
        self.assertEqual(item["lists"], [{"name": "맛집", "color": "rose"}, {"name": "부산여행", "color": "sky"}])

    def test_record_tab_expands_wish_lists_inline(self):
        """가고 싶은 곳 카드를 누르면 장소가 아니라 목록(태그)이 펼쳐진다. 누르면 그 목록의 가고 싶은 곳 화면."""
        from .models import WishList

        w, done = self.make()
        busan = WishList.objects.get(name="부산여행")
        done.lists.add(busan)
        html = self.client.get(reverse("tastes") + "?tab=record").content.decode()
        self.assertIn('<button type="button" class="wish-card card" aria-expanded="false" aria-controls="wish-inline"', html)
        inline = html.split('id="wish-inline"')[1].split("</ul>")[0]
        self.assertIn("부산여행", inline)
        self.assertIn("맛집", inline)
        self.assertIn(f'{reverse("wishes")}?list={busan.pk}', inline)
        self.assertNotIn("해운대", inline)  # 장소 이름은 나오지 않는다
        self.assertIn("1곳", inline)  # 다녀온 곳은 세지 않는다 (부산여행: 해운대만)
        self.assertIn(reverse("wishlist_create"), inline)
        self.assertIn(f'href="{reverse("wishes")}"', inline)

    def test_overlay_pins_not_clustered_with_records(self):
        from pathlib import Path

        js = (Path(__file__).resolve().parent.parent / "static/js/map.js").read_text()
        self.assertIn("overlayClusterer", js)
        self.assertIn("overlayCluster", js)


class WishAllLinkIconTests(TestCase):
    setUp = ScreenTests.setUp

    def test_all_link_uses_list_icon(self):
        html = self.client.get(reverse("tastes") + "?tab=record").content.decode()
        links = html.split('class="wish-inline-links"')[1].split("</li>")[0]
        all_link = links.split("전체 보기")[0]
        self.assertIn("#i-list", all_link)
        self.assertNotIn("#i-heart", all_link)
        self.assertIn('id="i-list"', html)


class WishOverlayNearRecordTests(TestCase):
    """기록 지도 겹쳐 보기(?open=1): 이미 기록한 장소 100m 안의 가고 싶은 곳은 빼서 핀이 겹치지 않게."""

    setUp = ScreenTests.setUp

    def test_open_overlay_skips_wishes_at_recorded_places(self):
        from .models import WishPlace

        Taste.objects.create(couple=self.couple, author=self.a, category=Taste.PLACE, title="광안리", latitude=35.1532, longitude=129.1187)
        same = WishPlace.objects.create(couple=self.couple, name="광안리 카페", latitude=35.1535, longitude=129.1189)  # 약 40m
        far = WishPlace.objects.create(couple=self.couple, name="해운대", latitude=35.1587, longitude=129.1604)
        data = self.client.get(reverse("wish_map_data") + "?open=1").json()
        ids = {p["id"] for p in data["places"]}
        self.assertEqual(ids, {far.pk})
        # 빠진 가고 싶은 곳은 그 자리 기록 장소에 색·목록으로 알려 준다 (기록 핀을 그 색으로)
        rec = Taste.objects.get(title="광안리")
        self.assertEqual(data["matched"], [{"place": rec.pk, "color": same.color, "name": "광안리 카페", "lists": []}])
        # 가고 싶은 곳 화면(open 없음)에서는 그대로 보인다
        all_ids = {p["id"] for p in self.client.get(reverse("wish_map_data")).json()["places"]}
        self.assertEqual(all_ids, {same.pk, far.pk})

    def test_other_couple_places_do_not_hide(self):
        from .models import WishPlace

        other = Couple.objects.create()
        u = User.objects.create_user("c", password="pw", couple=other)
        Taste.objects.create(couple=other, author=u, category=Taste.PLACE, title="남의 장소", latitude=35.1532, longitude=129.1187)
        mine = WishPlace.objects.create(couple=self.couple, name="광안리 카페", latitude=35.1535, longitude=129.1189)
        ids = {p["id"] for p in self.client.get(reverse("wish_map_data") + "?open=1").json()["places"]}
        self.assertEqual(ids, {mine.pk})


class ClusterAndLabelDimTests(TestCase):
    """카카오 묶음 숫자를 누르면 카드, 넓은 화면 큰 달력은 이름표로 거르면 나머지를 흐리게."""

    setUp = ScreenTests.setUp

    def test_kakao_cluster_click_shows_cards(self):
        from pathlib import Path

        js = (Path(__file__).resolve().parent.parent / "static/js/map.js").read_text()
        self.assertGreaterEqual(js.count("disableClickZoom: true"), 2)  # 기록 묶음, 사진 묶음

    def test_big_calendar_dims_other_events_when_filtered(self):
        day = timezone.localdate() + timedelta(days=1)
        tag = Label.objects.create(couple=self.couple, kind=Label.TAG, name="성수")
        tagged = Event.objects.create(couple=self.couple, created_by=self.a, title="성수 산책", date=day)
        tagged.labels.add(tag)
        other = Event.objects.create(couple=self.couple, created_by=self.a, title="다른 일정", date=day)
        html = self.client.get(reverse("calendar") + f"?label={tag.pk}&month={day:%Y-%m}").content.decode()
        piece = lambda e: html.split(f'data-event-id="{e.pk}"')[0].rsplit("<span", 1)[1]
        self.assertIn("dim", piece(other))
        self.assertNotIn("dim", piece(tagged))
        plain = self.client.get(reverse("calendar") + f"?month={day:%Y-%m}").content.decode()
        self.assertNotIn(" dim", plain.split('class="big-days"')[1])


class WideAlbumGridTests(TestCase):
    """넓은 화면에서 앨범 사진 칸이 너무 크지 않게."""

    def test_wide_grid_rules(self):
        import re
        from pathlib import Path

        css = (Path(__file__).resolve().parent.parent / "static/css/app.css").read_text()
        wide = css[css.index("/* 넓은 화면 사진 칸 */"):]
        self.assertRegex(wide, r"\.photos \{ grid-template-columns: repeat\(5, 1fr\)")
        self.assertRegex(wide, r"\.photos\.recent \{ grid-template-columns: repeat\(4, 1fr\)")
        self.assertRegex(wide, r"\.albums \{ grid-template-columns: repeat\(4, 1fr\)")


class TopBottomColorTests(TestCase):
    """폰에서 위(상태 표시줄)·아래 바탕을 앱 배경색으로."""

    setUp = ScreenTests.setUp

    def read(self, rel):
        from pathlib import Path

        return (Path(__file__).resolve().parent.parent / rel).read_text()

    def test_single_theme_color_meta_and_status_bar(self):
        html = self.client.get(reverse("home")).content.decode()
        self.assertEqual(html.count('name="theme-color"'), 1)
        self.assertIn('id="theme-color"', html)
        self.assertIn('name="apple-mobile-web-app-status-bar-style" content="black-translucent"', html)

    def test_theme_js_follows_theme_and_mode(self):
        js = self.read("static/js/theme.js")
        for color in ("#E4EDFB", "#F8F0E3", "#0B1026", "#16121A"):  # 각 테마·모드의 --bg-1
            self.assertIn(color, js)
        self.assertIn("MutationObserver", js)

    def test_phone_background_matches_app(self):
        css = self.read("static/css/app.css")
        self.assertIn("@media (max-width: 899px) { html, body { background: var(--bg-2); } }", css)

    def test_manifest_colors_are_app_background(self):
        body = self.client.get(reverse("manifest")).content.decode()
        self.assertIn('"theme_color": "#E4EDFB"', body)


class DayPopupTests(TestCase):
    """날짜 팝업: 그날 일정 + 빠른 추가."""

    setUp = ScreenTests.setUp

    def url(self, day):
        return reverse("day_popup", args=[day.isoformat() if hasattr(day, "isoformat") else day])

    def test_lists_day_events_including_multi_day_and_hides_others(self):
        day = timezone.localdate() + timedelta(days=3)
        mine = Event.objects.create(couple=self.couple, created_by=self.a, title="저녁", date=day)
        trip = Event.objects.create(couple=self.couple, created_by=self.a, title="여행", date=day - timedelta(days=1), end_date=day + timedelta(days=1))
        Event.objects.create(couple=self.couple, created_by=self.b, title="바다 개인", date=day, scope=Event.PERSONAL)
        other = Couple.objects.create()
        u = User.objects.create_user("c", password="pw", couple=other)
        Event.objects.create(couple=other, created_by=u, title="남의 일정", date=day)
        html = self.client.get(self.url(day)).content.decode()
        self.assertIn("저녁", html)
        self.assertIn("여행", html)
        self.assertIn("바다 개인", html)  # 개인 일정도 상대가 본다 (2026-11-25)
        self.assertNotIn("남의 일정", html)
        self.assertIn(reverse("event_update", args=[mine.pk]), html)
        self.assertIn(f"{day.month}월 {day.day}일", html)
        self.assertNotIn("<html", html)  # 조각만

    def test_quick_add_saves_and_returns_calendar_url(self):
        day = timezone.localdate() + timedelta(days=3)
        res = self.client.post(self.url(day), {"text": "전시 @데이트", "date": day.isoformat(), "all_day": "on", "scope": "shared"})
        self.assertEqual(res.status_code, 200)
        e = Event.objects.get(title="전시")
        self.assertEqual((e.date, e.color, e.place, e.memo), (day, "sky", "", ""))
        self.assertEqual([str(l) for l in e.labels.all()], ["@데이트"])
        self.assertEqual(res.json(), {"ok": True, "url": reverse("calendar") + f"?month={day:%Y-%m}&day={day:%Y-%m-%d}"})

    def test_quick_add_errors_stay_in_popup(self):
        day = timezone.localdate() + timedelta(days=3)
        res = self.client.post(self.url(day), {"text": "@데이트", "date": day.isoformat(), "scope": "shared"})
        self.assertEqual(res.status_code, 400)
        self.assertContains(res, "태그만 적으면", status_code=400)
        res = self.client.post(self.url(day), {"text": "여행", "date": day.isoformat(), "end_date": (day - timedelta(days=1)).isoformat(), "scope": "shared"})
        self.assertContains(res, "끝나는 날은 시작하는 날보다 뒤여야 해요.", status_code=400)
        self.assertFalse(Event.objects.exists())

    def test_bad_day_and_login(self):
        self.assertEqual(self.client.get(reverse("day_popup", args=["2026-13-40"])).status_code, 404)
        self.client.logout()
        self.assertEqual(self.client.get(self.url(timezone.localdate())).status_code, 302)

    def test_full_form_takes_text(self):
        page = self.client.get(reverse("event_create") + "?date=2026-12-01&text=전시 보러 가기")
        self.assertEqual(page.context["form"].initial["text"], "전시 보러 가기")
        self.assertEqual(str(page.context["form"].initial["date"]), "2026-12-01")


class CalendarPopupScreenTests(TestCase):
    """캘린더 화면: 칸을 누르면 팝업(스크립트 없으면 일정 추가 화면), 버튼 없음, 폰 칸에 이름."""

    setUp = ScreenTests.setUp

    def test_cells_link_to_add_and_popup(self):
        day = timezone.localdate()
        html = self.client.get(reverse("calendar")).content.decode()
        self.assertIn(f'href="{reverse("event_create")}?date={day:%Y-%m-%d}"', html)
        self.assertIn(f'data-day-popup="{reverse("day_popup", args=[day.isoformat()])}"', html)
        self.assertIn('<dialog class="day-sheet"', html)
        self.assertIn("calendar-popup.js", html)

    def test_add_buttons_removed_and_list_is_upcoming(self):
        html = self.client.get(reverse("calendar")).content.decode()
        self.assertNotIn("일정 추가</a>", html)
        mobile = html.split('class="mobile-only"')[1].split('class="desktop-only"')[0]
        self.assertIn("다가오는 일정", mobile)

    def test_phone_cells_show_event_names(self):
        day = timezone.localdate() + timedelta(days=1)
        Event.objects.create(couple=self.couple, created_by=self.a, title="성수 산책", date=day)
        html = self.client.get(reverse("calendar") + f"?month={day:%Y-%m}").content.decode()
        mobile = html.split('class="mobile-only"')[1].split('class="desktop-only"')[0]
        self.assertIn("성수 산책", mobile.split('class="days"')[1])


class CalendarPopupScriptTests(TestCase):
    """팝업 스크립트: 꾹 눌러 연 직후 바깥 누름 무시, 로그인 만료·서버 오류는 팝업에 페이지를 넣지 않음."""

    def js(self):
        from pathlib import Path

        return (Path(__file__).resolve().parent.parent / "static/js/calendar-popup.js").read_text()

    def test_backdrop_click_right_after_open_is_ignored(self):
        js = self.js()
        self.assertIn("openedAt", js)
        self.assertIn("Date.now() - openedAt", js)

    def test_redirect_and_non_400_errors(self):
        js = self.js()
        self.assertIn("r.redirected", js)
        self.assertIn('searchParams.set("next", location.pathname + location.search)', js)
        self.assertIn("r.status === 400", js)


class CalendarPopupMinorTests(TestCase):
    """캘린더 팝업 작은 것들."""

    setUp = ScreenTests.setUp

    def read(self, rel):
        from pathlib import Path

        return (Path(__file__).resolve().parent.parent / rel).read_text()

    def test_popup_order_all_day_first_then_time(self):
        from datetime import time

        day = timezone.localdate() + timedelta(days=2)
        late = Event.objects.create(couple=self.couple, created_by=self.a, title="저녁", date=day, start_time=time(19))
        trip = Event.objects.create(couple=self.couple, created_by=self.a, title="여행", date=day - timedelta(days=1), end_date=day + timedelta(days=1))
        early = Event.objects.create(couple=self.couple, created_by=self.a, title="아침", date=day, start_time=time(8))
        allday = Event.objects.create(couple=self.couple, created_by=self.a, title="하루 종일", date=day)
        events = list(self.client.get(reverse("day_popup", args=[day.isoformat()])).context["events"])
        self.assertEqual(events, [trip, allday, early, late])

    def test_calendar_view_drops_unused_values(self):
        ctx = self.client.get(reverse("calendar")).context
        for key in ("day_events", "list_title", "new_event_url"):
            self.assertNotIn(key, ctx)

    def test_phone_cell_has_no_aria_label_hiding_names(self):
        html = self.client.get(reverse("calendar")).content.decode()
        mobile = html.split('class="mobile-only"')[1].split('class="desktop-only"')[0]
        self.assertNotIn("일정 보기·추가", mobile)

    def test_popup_compact_help_and_date_errors(self):
        day = timezone.localdate()
        html = self.client.get(reverse("day_popup", args=[day.isoformat()])).content.decode()
        self.assertNotIn("여행처럼 며칠 이어지면", html)
        res = self.client.post(reverse("day_popup", args=[day.isoformat()]), {"text": "x", "date": "", "scope": "shared"})
        self.assertContains(res, 'class="error"', status_code=400)

    def test_full_form_takes_times_end_and_scope(self):
        page = self.client.get(reverse("event_create") + "?date=2026-12-01&text=전시&start_time=14:00&end_time=16:00&end_date=2026-12-03&scope=personal")
        init = page.context["form"].initial
        self.assertEqual((init["start_time"], init["end_time"], init["end_date"], init["scope"]), ("14:00", "16:00", "2026-12-03", "personal"))
        bad = self.client.get(reverse("event_create") + "?scope=evil").context["form"].initial
        self.assertNotIn("scope", bad)

    def test_scrim_token_and_script_details(self):
        css = self.read("static/css/app.css")
        self.assertIn("--scrim:", css)
        self.assertIn(".day-sheet::backdrop { background: var(--scrim); }", css)
        js = self.read("static/js/calendar-popup.js")
        self.assertNotIn("X-Requested-With", js)
        self.assertIn("seq", js)  # 늦게 온 응답 버리기
        self.assertIn("sheet-open", js)  # 뒤 화면 스크롤 막기
        self.assertIn('"start_time", "end_time", "end_date", "scope"', js)


class DailyFixScreenTests(TestCase):
    """써 보며 나온 것: 오늘 표시, 추억 누가 버튼, 색칠 지도의 가고 싶은 곳."""

    setUp = ScreenTests.setUp

    def test_calendar_today_is_not_selected_fill(self):
        html = self.client.get(reverse("calendar")).content.decode()
        self.assertIn(" today", html)
        self.assertNotIn(" sel\"", html)

    def test_moment_tab_has_small_who_pill(self):
        html = self.client.get(reverse("tastes")).content.decode()
        self.assertNotIn("segment three", html)
        self.assertIn('class="who-pill"', html)
        self.assertIn("둘 다", html)
        self.assertIn(f'href="?who={self.a.pk}"', html)  # 다음은 나
        html = self.client.get(reverse("tastes") + f"?who={self.a.pk}").content.decode()
        self.assertIn(f'href="?who={self.b.pk}"', html)  # 다음은 상대
        html = self.client.get(reverse("tastes") + f"?who={self.b.pk}&cat=영화").content.decode()
        self.assertIn('href="?cat=%EC%98%81%ED%99%94"', html)  # 다음은 둘 다, 태그는 그대로

    def test_record_tab_has_no_who_pill(self):
        html = self.client.get(reverse("tastes") + "?tab=record").content.decode()
        self.assertNotIn("who-pill", html)

    def test_region_data_has_open_wishes_only(self):
        from django.utils import timezone as tz

        WishPlace.objects.create(couple=self.couple, name="갈 곳", latitude=35.1, longitude=129.0, created_by=self.a)
        WishPlace.objects.create(couple=self.couple, name="다녀옴", latitude=33.5, longitude=126.5, created_by=self.a, visited_at=tz.now())
        other = Couple.objects.create()
        WishPlace.objects.create(couple=other, name="남의", latitude=36, longitude=127)
        points = self.client.get(reverse("region_data")).json()["points"]
        self.assertEqual([(p["lat"], p["lng"]) for p in points if p["kind"] == "wish"], [(35.1, 129.0)])
        self.assertNotIn("name", points[0])


class FabTests(TestCase):
    """아래 바 가운데는 홈 (2026-12-03). 추가는 화면마다 머리 줄의 '추가' 버튼."""

    setUp = ScreenTests.setUp

    def fab(self, url):
        html = self.client.get(url).content.decode()
        m = re.search(r'<a class="fab[^"]*"[^>]*>', html)
        self.assertIsNotNone(m)
        return m.group(0)

    def add(self, url):
        """머리 줄의 '추가' 버튼 (한 화면에 하나)."""
        html = self.client.get(url).content.decode()
        tags = re.findall(r'<a class="add-btn"[^>]*>', html)
        self.assertEqual(len(tags), 1, url)
        return tags[0]

    def test_fab_is_home_everywhere(self):
        for url in [reverse("home"), reverse("calendar"), reverse("tastes"), reverse("albums"), reverse("memos")]:
            tag = self.fab(url)
            self.assertIn(f'href="{reverse("home")}"', tag)
            self.assertIn('aria-label="홈"', tag)
            self.assertNotIn("data-fab", tag)
        self.assertIn('class="fab on"', self.fab(reverse("home")))
        self.assertNotIn(" on", self.fab(reverse("calendar")).split('class="')[1].split('"')[0])

    def test_calendar_has_no_add_or_arrow_buttons_and_swipes(self):
        # 폰 달력: 추가·이전·다음 버튼 대신 좌우로 밀어 달을 넘기고, 날짜를 눌러(꾹 끌어) 일정을 더한다
        today = timezone.localdate()
        html = self.client.get(reverse("calendar")).content.decode()
        mobile = html.split('class="mobile-only"')[1].split('class="desktop-only"')[0]
        self.assertNotIn("data-add-popup", mobile)
        self.assertNotIn("이전 달", mobile)
        self.assertNotIn("다음 달", mobile)
        nxt = (today.replace(day=1) + timedelta(days=40)).replace(day=1)
        self.assertIn(f'data-next="?month={nxt:%Y-%m}"', mobile)
        self.assertIn(f'data-date="{today.isoformat()}"', mobile)
        self.assertIn("js/calendar-swipe.js", html)

    def test_memories_both_tabs_and_album_open_page_popup(self):
        tag = self.add(reverse("tastes"))
        self.assertIn(f'data-add-page="{reverse("taste_create")}"', tag)
        self.assertIn('aria-label="순간 추가"', tag)
        tag = self.add(reverse("tastes") + "?tab=record")
        self.assertIn(f'data-add-page="{reverse("taste_create")}?kind=place"', tag)
        self.assertIn('aria-label="기록 추가"', tag)
        tag = self.add(reverse("albums"))
        self.assertIn(f'data-add-page="{reverse("photo_create")}"', tag)

    def test_memo_add_is_plain_link_and_home_has_none(self):
        tag = self.add(reverse("memos"))
        self.assertIn(f'href="{reverse("memo_new")}"', tag)
        self.assertNotIn("data-add", tag)
        self.assertNotIn('class="add-btn"', self.client.get(reverse("home")).content.decode())


class ColorPaletteTests(TestCase):
    """색 12개, 고르는 칸은 이름 없이 동그라미만."""

    setUp = ScreenTests.setUp

    def test_twelve_colors_and_new_color_saves(self):
        from .models import COLOR_CHOICES

        self.assertEqual(len(COLOR_CHOICES), 12)
        html = self.client.get(reverse("event_create")).content.decode()
        self.assertEqual(html.count('class="swatch"'), 12)
        self.assertIn('<span class="sr-only">코랄</span>', html)
        self.client.post(reverse("event_create"), ScreenTests.event_form(self, color="coral"))
        self.assertEqual(Event.objects.get().color, "coral")


class QuickParseTests(TestCase):
    """글로 일정: '12월 25일 찜질방가기' 같은 글에서 날짜·시간·이름을 찾는다."""

    from datetime import date as _d

    TODAY = _d(2026, 11, 23)  # 월요일

    def p(self, text):
        from .quickparse import parse

        return parse(text, self.TODAY)

    def test_month_day_and_title(self):
        from datetime import date

        r = self.p("12월 25일 찜질방가기")
        self.assertEqual((r["date"], r["title"], r["start_time"], r["end_date"]), (date(2026, 12, 25), "찜질방가기", None, None))
        self.assertEqual(self.p("12월 25일에 찜질방")["title"], "찜질방")

    def test_past_date_goes_to_next_year_and_slash(self):
        from datetime import date

        self.assertEqual(self.p("3월 1일 등산")["date"], date(2027, 3, 1))
        self.assertEqual(self.p("12/25 파티")["date"], date(2026, 12, 25))
        self.assertEqual(self.p("11월 23일 오늘 것")["date"], date(2026, 11, 23))

    def test_day_only_this_or_next_month(self):
        from datetime import date

        self.assertEqual(self.p("25일 영화")["date"], date(2026, 11, 25))
        self.assertEqual(self.p("5일 병원")["date"], date(2026, 12, 5))

    def test_relative_days_and_weekdays(self):
        from datetime import date

        self.assertEqual(self.p("내일 산책")["date"], date(2026, 11, 24))
        self.assertEqual(self.p("모레 쇼핑")["date"], date(2026, 11, 25))
        self.assertEqual(self.p("오늘 저녁")["date"], date(2026, 11, 23))
        self.assertEqual(self.p("금요일 장보기")["date"], date(2026, 11, 27))
        self.assertEqual(self.p("월요일 회의")["date"], date(2026, 11, 23))  # 오늘이 월요일
        self.assertEqual(self.p("이번 주 토요일 캠핑")["date"], date(2026, 11, 28))
        r = self.p("다음 주 금요일 여행")
        self.assertEqual((r["date"], r["title"]), (date(2026, 12, 4), "여행"))

    def test_times(self):
        from datetime import time

        r = self.p("내일 저녁 7시 영화")
        self.assertEqual((r["start_time"], r["title"]), (time(19), "영화"))
        self.assertEqual(self.p("내일 오후 3시 반 카페")["start_time"], time(15, 30))
        self.assertEqual(self.p("내일 19:30 저녁")["start_time"], time(19, 30))
        self.assertEqual(self.p("내일 오전 10시 20분 병원")["start_time"], time(10, 20))
        self.assertEqual(self.p("내일 11시 브런치")["start_time"], time(11))
        r = self.p("내일 3시~5시 스터디")
        self.assertEqual((r["start_time"], r["end_time"], r["title"]), (time(15), time(17), "스터디"))

    def test_ranges(self):
        from datetime import date

        r = self.p("12월 25일~27일 여행")
        self.assertEqual((r["date"], r["end_date"], r["title"]), (date(2026, 12, 25), date(2026, 12, 27), "여행"))
        r = self.p("25~27일 제주")
        self.assertEqual((r["date"], r["end_date"]), (date(2026, 11, 25), date(2026, 11, 27)))
        r = self.p("12월 30일~1월 2일 해돋이")
        self.assertEqual((r["date"], r["end_date"]), (date(2026, 12, 30), date(2027, 1, 2)))

    def test_no_date_and_labels_kept(self):
        self.assertIsNone(self.p("그냥 글"))
        self.assertIsNone(self.p(""))
        self.assertIsNone(self.p("13월 40일 이상"))
        self.assertEqual(self.p("@데이트 내일 산책 #공원")["title"], "@데이트 산책 #공원")
        self.assertEqual(self.p("내일")["title"], "")


class QuickParseReviewTests(TestCase):
    """최종 검토: 흔한 말투에서 엉뚱한 날짜·시간을 고르지 않게."""

    TODAY = QuickParseTests.TODAY
    p = QuickParseTests.p

    def test_hours_and_durations_are_not_dates_or_times(self):
        from datetime import date

        r = self.p("내일 2시간 산책")
        self.assertEqual((r["date"], r["start_time"], r["title"]), (date(2026, 11, 24), None, "2시간 산책"))
        self.assertIsNone(self.p("1박 2일 캠핑"))
        self.assertIsNone(self.p("3일 동안 여행"))
        self.assertEqual(self.p("12월 1일 1박 2일 캠핑")["title"], "1박 2일 캠핑")

    def test_impossible_month_day_is_not_guessed(self):
        self.assertIsNone(self.p("2월 30일 파티"))
        self.assertIsNone(self.p("11월 31일 모임"))
        self.assertIsNone(self.p("2/30 파티"))

    def test_day_range_across_months(self):
        from datetime import date

        r = self.p("30일~2일 여행")
        self.assertEqual((r["date"], r["end_date"], r["title"]), (date(2026, 11, 30), date(2026, 12, 2), "여행"))


class CalendarQuickTests(TestCase):
    """캘린더 위 글로 일정 입력칸."""

    setUp = ScreenTests.setUp

    def test_parsed_gives_day_and_fields(self):
        res = self.client.get(reverse("calendar_quick"), {"q": "12월 25일 저녁 7시 찜질방"}).json()
        year = timezone.localdate().year if timezone.localdate() <= timezone.localdate().replace(month=12, day=25) else timezone.localdate().year + 1
        self.assertTrue(res["ok"])
        self.assertEqual(res["day"], f"{year}-12-25")
        self.assertEqual(res["popup"], reverse("day_popup", args=[f"{year}-12-25"]))
        self.assertEqual(res["fields"], {"text": "찜질방", "start_time": "19:00", "end_time": "", "end_date": ""})

    def test_unparsed_goes_to_form_with_text(self):
        res = self.client.get(reverse("calendar_quick"), {"q": "찜질방 가기"}).json()
        self.assertFalse(res["ok"])
        self.assertEqual(res["url"], reverse("event_create") + "?text=%EC%B0%9C%EC%A7%88%EB%B0%A9+%EA%B0%80%EA%B8%B0")

    def test_login_required_and_input_on_calendar(self):
        html = self.client.get(reverse("calendar")).content.decode()
        self.assertIn("data-quick-url", html)
        self.client.logout()
        self.assertEqual(self.client.get(reverse("calendar_quick"), {"q": "내일"}).status_code, 302)


class HomeTodayTests(TestCase):
    """홈: 기념일 아래 목록 넷 대신 '오늘' 카드 하나 (오늘·내일 일정, 상대가 새로 남긴 것)."""

    tearDown = UploadStorageTests.tearDown
    png = UploadStorageTests.png

    def setUp(self):
        UploadStorageTests.setUp(self)
        User.objects.create_user("b", password="pw", couple=self.couple, nickname="바다")

    def ctx(self):
        return self.client.get(reverse("home")).context

    def test_today_and_tomorrow_events_only_visible_ones(self):
        today = timezone.localdate()
        partner = self.user.partner
        mine = Event.objects.create(couple=self.couple, created_by=self.user, title="오늘 저녁", date=today)
        tomorrow = Event.objects.create(couple=self.couple, created_by=self.user, title="내일 산책", date=today + timedelta(days=1))
        theirs = Event.objects.create(couple=self.couple, created_by=partner, title="상대 개인", date=today, scope=Event.PERSONAL)
        Event.objects.create(couple=self.couple, created_by=self.user, title="모레", date=today + timedelta(days=2))
        other = Couple.objects.create()
        stranger = User.objects.create_user("z", password="pw", couple=other)
        Event.objects.create(couple=other, created_by=stranger, title="남의 일정", date=today)
        ctx = self.ctx()
        self.assertEqual([e.title for e in ctx["today_events"]], [mine.title, theirs.title, tomorrow.title])
        self.assertIsNone(ctx["next_event"])
        html = self.client.get(reverse("home")).content.decode()
        for gone in ("최근 남긴 추억", "최근 사진", "<h2>메모</h2>", "다가오는 일정"):
            self.assertNotIn(gone, html)
        self.assertIn("오늘", html)

    def test_next_event_when_nothing_today(self):
        later = Event.objects.create(couple=self.couple, created_by=self.user, title="다음 주 여행", date=timezone.localdate() + timedelta(days=6))
        ctx = self.ctx()
        self.assertEqual(list(ctx["today_events"]), [])
        self.assertEqual(ctx["next_event"], later)
        self.assertContains(self.client.get(reverse("home")), "오늘은 일정이 없어요")

    def test_recent_news_from_both_newest_first_with_who(self):
        """오늘 카드: 최근 3일 동안 두 사람이 남기거나 고친 것, 최근순, 누가 했는지 (2026-11-25)."""
        from memos.models import Memo, MemoFolder

        partner = self.user.partner
        now = timezone.now()
        folder = MemoFolder.objects.create(couple=self.couple, name="여행계획")
        mine_memo = Memo.objects.create(couple=self.couple, folder=folder, title="건의사항", lines=[], created_by=self.user, updated_by=self.user)
        their_memo = Memo.objects.create(couple=self.couple, folder=folder, title="테스트1", lines=[], created_by=self.user, updated_by=partner)
        Memo.objects.filter(pk=their_memo.pk).update(updated_at=now - timedelta(hours=5))
        Memo.objects.filter(pk=mine_memo.pk).update(updated_at=now - timedelta(minutes=1))
        movie = Taste.objects.create(couple=self.couple, author=partner, category="영화", title="상대 영화")
        Taste.objects.filter(pk=movie.pk).update(created_at=now - timedelta(hours=2))
        old = Taste.objects.create(couple=self.couple, author=self.user, category="음악", title="옛 노래")
        Taste.objects.filter(pk=old.pk).update(created_at=now - timedelta(days=4))
        for _ in range(2):
            p = Photo.objects.create(couple=self.couple, uploaded_by=self.user, image=self.png())
            Photo.objects.filter(pk=p.pk).update(created_at=now - timedelta(hours=1))
        p = Photo.objects.create(couple=self.couple, uploaded_by=partner, image=self.png())
        Photo.objects.filter(pk=p.pk).update(created_at=now - timedelta(hours=3))
        other = Couple.objects.create()
        stranger = User.objects.create_user("z", password="pw", couple=other)
        Taste.objects.create(couple=other, author=stranger, category="영화", title="남의 영화")
        news = self.ctx()["recent_news"]
        self.assertEqual([(n["who"], n["text"]) for n in news], [
            ("나", "메모 · 건의사항"),
            ("나", "사진 2장"),
            ("바다", "순간 · 상대 영화"),
            ("바다", "사진 1장"),
            ("바다", "메모 · 테스트1"),
        ])
        html = self.client.get(reverse("home")).content.decode()
        self.assertIn("최근에 남긴 것", html)
        for hidden in ("옛 노래", "남의 영화"):
            self.assertNotIn(hidden, html)



class HomeTodayTextTests(TestCase):
    def test_ago_and_time_text(self):
        from datetime import time

        from .views import _ago

        self.assertEqual([_ago(timedelta(seconds=20)), _ago(timedelta(minutes=5)), _ago(timedelta(hours=3)), _ago(timedelta(days=2))],
                         ["방금", "5분 전", "3시간 전", "2일 전"])
        couple = Couple.objects.create()
        user = User.objects.create_user("a", password="pw", couple=couple)
        self.client.force_login(user)
        Event.objects.create(couple=couple, created_by=user, title="저녁", date=timezone.localdate(), start_time=time(19))
        Event.objects.create(couple=couple, created_by=user, title="카페", date=timezone.localdate(), start_time=time(15, 30))
        html = self.client.get(reverse("home")).content.decode()
        self.assertIn("오후 7시<", html)
        self.assertIn("오후 3시 30분", html)


class AddSheetTests(TestCase):
    """+ 는 어디서나 그 화면의 추가 팝업, 등록 화면은 ?sheet=1 로 팝업 안에."""

    setUp = ScreenTests.setUp

    def test_every_screen_has_one_sheet_and_script_and_no_arc_menu(self):
        for url in (reverse("home"), reverse("calendar"), reverse("tastes"), reverse("albums")):
            html = self.client.get(url).content.decode()
            self.assertEqual(html.count('class="day-sheet"'), 1, url)
            self.assertIn("js/calendar-popup.js", html)
            self.assertNotIn('class="quick"', html)

    def test_sheet_mode_has_no_tabbar(self):
        html = self.client.get(reverse("taste_create") + "?sheet=1").content.decode()
        self.assertIn("in-sheet", html)
        self.assertNotIn('class="tabbar"', html)
        self.assertNotIn('class="day-sheet"', html)
        self.assertIn('class="tabbar"', self.client.get(reverse("taste_create")).content.decode())

    def test_memories_has_no_add_button(self):
        html = self.client.get(reverse("tastes")).content.decode()
        self.assertNotIn(f'<a class="btn primary" href="{reverse("taste_create")}">', html)  # 폰은 + 로 (넓은 화면만 wide-add)


class SheetFrameHeaderTests(TestCase):
    setUp = ScreenTests.setUp

    def test_same_origin_frame_allowed_only(self):
        res = self.client.get(reverse("taste_create") + "?sheet=1")
        self.assertEqual(res["X-Frame-Options"], "SAMEORIGIN")


class AddSheetReviewTests(TestCase):
    """+ 추가 팝업 검토: 로그인 만료, 넓은 화면 추억 추가, 같은 사이트로만 이동."""

    setUp = ScreenTests.setUp

    def read(self, rel):
        from pathlib import Path

        return (Path(__file__).resolve().parent.parent / rel).read_text()

    def test_memories_add_button_is_link_without_script(self):
        # 스크립트가 없어도 '추가' 는 등록 화면 링크 (폰·넓은 화면 모두 같은 버튼)
        html = self.client.get(reverse("tastes")).content.decode()
        self.assertIn(f'class="add-btn" href="{reverse("taste_create")}"', html)
        html = self.client.get(reverse("tastes") + "?tab=record").content.decode()
        self.assertIn(f'class="add-btn" href="{reverse("taste_create")}?kind=place"', html)

    def test_scripts_guard_login_origin_and_top_level_sheet(self):
        popup = self.read("static/js/calendar-popup.js")
        self.assertIn("next.origin !== location.origin", popup)
        self.assertIn("/accounts/login/", popup)
        app = self.read("static/js/app.js")
        self.assertIn('searchParams.delete("sheet")', app)  # 팝업 밖에서 ?sheet=1 로 열리면 보통 화면으로
        self.assertIn('e.key === "Escape"', app)


class PartnerPersonalEventTests(TestCase):
    """개인 일정도 상대가 본다 (서로의 일정을 파악하려는 캘린더). 다른 커플은 여전히 못 본다."""

    setUp = ScreenTests.setUp

    def test_partner_sees_my_personal_event_everywhere(self):
        today = timezone.localdate()
        mine = Event.objects.create(couple=self.couple, created_by=self.b, title="바다 야근", date=today, scope=Event.PERSONAL)
        other = Couple.objects.create()
        stranger = User.objects.create_user("z", password="pw", couple=other)
        hidden = Event.objects.create(couple=other, created_by=stranger, title="남의 개인", date=today, scope=Event.PERSONAL)
        self.assertIn(mine, list(Event.objects.visible_to(self.a)))
        self.assertNotIn(hidden, list(Event.objects.visible_to(self.a)))
        self.assertIn(mine, list(self.client.get(reverse("calendar")).context["upcoming"]))
        self.assertIn(mine, list(self.client.get(reverse("day_popup", args=[today.isoformat()])).context["events"]))
        self.assertIn(mine, self.client.get(reverse("home")).context["today_events"])
        self.assertEqual(self.client.get(reverse("event_update", args=[mine.pk])).status_code, 200)

    def test_ics_still_only_my_personal(self):
        from .models import CalendarFeed

        Event.objects.create(couple=self.couple, created_by=self.b, title="바다 개인", date=timezone.localdate(), scope=Event.PERSONAL)
        Event.objects.create(couple=self.couple, created_by=self.a, title="하늘 개인", date=timezone.localdate(), scope=Event.PERSONAL)
        feed = CalendarFeed.objects.create(user=self.a, include_personal=True)
        body = self.client.get(reverse("calendar_feed", args=[feed.token])).content.decode()
        self.assertIn("하늘 개인", body)
        self.assertNotIn("바다 개인", body)


class PersonalEventNameTests(TestCase):
    """개인 일정은 '개인' 대신 만든 사람 닉네임으로 표시."""

    setUp = ScreenTests.setUp

    def test_personal_event_shows_creator_nickname(self):
        Event.objects.create(couple=self.couple, created_by=self.b, title="야근", date=timezone.localdate() + timedelta(days=1), scope=Event.PERSONAL)
        Event.objects.create(couple=self.couple, created_by=self.a, title="운동", date=timezone.localdate() + timedelta(days=2), scope=Event.PERSONAL)
        html = self.client.get(reverse("calendar")).content.decode()
        self.assertIn('야근<span class="kind">바다</span>', html)
        self.assertIn('운동<span class="kind">하늘</span>', html)
        self.assertNotIn('<span class="kind">개인</span>', html)


class MemoriesTabIconTests(TestCase):
    setUp = ScreenTests.setUp

    def test_memories_tab_uses_journal_icon(self):
        html = self.client.get(reverse("home")).content.decode()
        self.assertIn('id="i-journal"', html)
        tab = html[html.index('<span>추억</span>') - 120:html.index('<span>추억</span>')]
        self.assertIn("#i-journal", tab)


class AnnotatedOrderTests(TestCase):
    """좋아요·댓글 수를 세는(annotate) 쿼리는 모델 기본 정렬을 쓰지 않는다 (Django 3.1+) → 정렬을 직접 쓴다."""

    setUp = ScreenTests.setUp

    def test_moments_newest_first(self):
        old = Taste.objects.create(couple=self.couple, author=self.a, category="영화", title="옛 영화")
        new = Taste.objects.create(couple=self.couple, author=self.a, category="음악", title="새 노래")
        Taste.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=3))
        self.assertEqual([t.pk for t in self.client.get(reverse("tastes")).context["tastes"]], [new.pk, old.pk])

    def test_wish_lists_by_name(self):
        from .models import WishList

        for name in ("하와이", "강릉", "부산"):
            WishList.objects.create(couple=self.couple, name=name)
        lists = self.client.get(reverse("tastes") + "?tab=record").context["wish_lists"]
        self.assertEqual([l.name for l in lists], ["강릉", "부산", "하와이"])


class PhoneOverflowGuardTests(TestCase):
    """아이폰 사파리: 긴 한 줄 글이 화면 격자를 넓혀 오른쪽이 잘리던 것, 작은 입력 칸 확대를 막는다."""

    def test_css_guards(self):
        from pathlib import Path

        css = (Path(__file__).resolve().parent.parent / "static/css/app.css").read_text()
        self.assertIn(".page { grid-template-columns: minmax(0, 1fr); }", css)
        self.assertIn(".page > * { min-width: 0; }", css)
        self.assertIn(".today-rows .main strong { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }", css)  # 오늘 줄 긴 제목
        self.assertIn("input, textarea, select { font-size: max(16px, 1em) !important; }", css)



class SecurityReviewTests(TestCase):
    """보안 점검 (2026-11-25)."""

    def setUp(self):
        from django.core.cache import cache

        cache.clear()
        self.couple = Couple.objects.create()
        self.a = User.objects.create_user("a", password="pw", couple=self.couple)
        self.b = User.objects.create_user("b", password="pw", couple=self.couple)

    def test_invite_code_rotates_when_partner_leaves_and_when_full(self):
        old = self.couple.invite_code
        self.client.force_login(self.b)
        self.client.post(reverse("couple_leave"))
        self.couple.refresh_from_db()
        self.assertNotEqual(self.couple.invite_code, old)
        # 나간 사람은 옛 코드로 다시 못 들어온다
        res = self.client.post(reverse("couple_join"), {"code": old})
        self.assertContains(res, "초대 코드를 찾을 수 없어요.")
        self.b.refresh_from_db()
        self.assertIsNone(self.b.couple_id)
        # 새 코드로 들어오면(두 사람이 차면) 코드가 또 바뀐다
        new = self.couple.invite_code
        self.client.post(reverse("couple_join"), {"code": new})
        self.couple.refresh_from_db()
        self.assertEqual(self.couple.members.count(), 2)
        self.assertNotEqual(self.couple.invite_code, new)

    def test_join_attempts_are_limited(self):
        u = User.objects.create_user("c", password="pw")
        self.client.force_login(u)
        for _ in range(10):
            self.client.post(reverse("couple_join"), {"code": "ZZZZZZ"})
        target = Couple.objects.create()
        res = self.client.post(reverse("couple_join"), {"code": target.invite_code})
        self.assertContains(res, "잠시 뒤 다시 해 볼까요?")
        u.refresh_from_db()
        self.assertIsNone(u.couple_id)

    def test_link_preview_card_built_without_html_strings(self):
        from pathlib import Path

        js = (Path(__file__).resolve().parent.parent / "static/js/app.js").read_text()
        start = js.index("function show(data)")
        block = js[start:js.index("function look()", start)]
        self.assertNotIn("innerHTML =", block.replace('card.innerHTML = ""', ""))
        self.assertIn("img.src = data.image", block)

    def test_hsts_one_year_in_production_settings(self):
        from pathlib import Path

        settings_py = (Path(__file__).resolve().parent.parent / "config/settings.py").read_text()
        self.assertIn("SECURE_HSTS_SECONDS = 60 * 60 * 24 * 365", settings_py)


class CalendarLabelZoneTests(TestCase):
    """태그를 누르면 태그 줄·목록만 바꿔 끼운다 (calendar-labels.js)."""

    setUp = ScreenTests.setUp

    def test_zones_and_script(self):
        html = self.client.get(reverse("calendar")).content.decode()
        self.assertEqual(html.count("data-label-zone"), 2)  # 폰·넓은 화면
        self.assertIn("js/calendar-labels.js", html)


class AlbumCoverTests(TestCase):
    """앨범 대표 사진: 사진 화면에서 '앨범 대표 사진으로'. 정하지 않으면 예전처럼 최근 사진들."""

    setUp = UploadStorageTests.setUp
    tearDown = UploadStorageTests.tearDown
    png = UploadStorageTests.png

    def test_set_cover_from_photo_and_shown_on_album_list(self):
        album = Album.objects.create(couple=self.couple, title="제주")
        a = Photo.objects.create(couple=self.couple, uploaded_by=self.user, image=self.png(), album=album)
        b = Photo.objects.create(couple=self.couple, uploaded_by=self.user, image=self.png(), album=album)
        html = self.client.get(reverse("photo_detail", args=[a.pk])).content.decode()
        self.assertIn(reverse("photo_set_cover", args=[a.pk]), html)
        self.assertIn("앨범 대표 사진으로", html)
        self.client.post(reverse("photo_set_cover", args=[a.pk]))
        album.refresh_from_db()
        self.assertEqual(album.cover, a)
        self.assertIn("대표 사진이에요", self.client.get(reverse("photo_detail", args=[a.pk])).content.decode())
        res = self.client.get(reverse("albums"))
        self.assertContains(res, 'class="cover one"')
        self.assertEqual(res.context["albums"][0].cover_photo, a)
        self.assertIsNotNone(b)

    def test_cover_ignored_when_photo_left_album_and_rules(self):
        album = Album.objects.create(couple=self.couple, title="제주")
        other = Album.objects.create(couple=self.couple, title="부산")
        a = Photo.objects.create(couple=self.couple, uploaded_by=self.user, image=self.png(), album=album)
        album.cover = a
        album.save()
        Photo.objects.filter(pk=a.pk).update(album=other)  # 다른 앨범으로 옮김
        album.refresh_from_db()
        self.assertIsNone(album.cover_photo)
        loose = Photo.objects.create(couple=self.couple, uploaded_by=self.user, image=self.png())
        self.assertNotIn("앨범 대표 사진으로", self.client.get(reverse("photo_detail", args=[loose.pk])).content.decode())
        self.assertEqual(self.client.get(reverse("photo_set_cover", args=[a.pk])).status_code, 405)
        stranger_couple = Couple.objects.create()
        stranger = User.objects.create_user("z", password="pw", couple=stranger_couple)
        self.client.force_login(stranger)
        self.assertEqual(self.client.post(reverse("photo_set_cover", args=[a.pk])).status_code, 404)

    def test_deleting_cover_photo_clears_cover(self):
        album = Album.objects.create(couple=self.couple, title="제주")
        a = Photo.objects.create(couple=self.couple, uploaded_by=self.user, image=self.png(), album=album)
        album.cover = a
        album.save()
        self.client.post(reverse("photo_delete", args=[a.pk]))
        album.refresh_from_db()
        self.assertIsNone(album.cover)


class PhotoSwipeTests(TestCase):
    """사진을 옆으로 넘겨 보기: 연 곳(전체 사진·앨범)의 순서대로, 뒤로는 연 곳으로."""

    setUp = UploadStorageTests.setUp
    tearDown = UploadStorageTests.tearDown
    png = UploadStorageTests.png

    def make(self, n, album=None):
        out = []
        for i in range(n):
            p = Photo.objects.create(couple=self.couple, uploaded_by=self.user, image=self.png(), album=album)
            out.append(p)
        return out

    def test_from_all_uses_grid_order_and_back_to_all(self):
        album = Album.objects.create(couple=self.couple, title="제주")
        a, b, c = self.make(3, album=album)
        grid = [p.pk for g in self.client.get(reverse("albums")).context["photo_groups"] for p in g["photos"]]
        mid = grid[1]
        ctx = self.client.get(reverse("photo_detail", args=[mid]) + "?from=all").context
        self.assertEqual(ctx["prev_url"], reverse("photo_detail", args=[grid[0]]) + "?from=all")
        self.assertEqual(ctx["next_url"], reverse("photo_detail", args=[grid[2]]) + "?from=all")
        self.assertEqual(ctx["back_url"], reverse("albums"))  # 앨범이 있어도 전체 사진으로
        first = self.client.get(reverse("photo_detail", args=[grid[0]]) + "?from=all").context
        self.assertIsNone(first["prev_url"])

    def test_from_album_stays_in_album(self):
        album = Album.objects.create(couple=self.couple, title="제주")
        inside = self.make(2, album=album)
        self.make(2)  # 앨범 밖
        order = [p.pk for p in self.client.get(reverse("album_detail", args=[album.pk])).context["photos"]]
        ctx = self.client.get(reverse("photo_detail", args=[order[0]]) + "?from=album").context
        self.assertEqual(ctx["next_url"], reverse("photo_detail", args=[order[1]]) + "?from=album")
        self.assertIsNone(ctx["prev_url"])
        self.assertEqual(ctx["back_url"], reverse("album_detail", args=[album.pk]))
        self.assertEqual(len(inside), 2)

    def test_grid_links_carry_from(self):
        album = Album.objects.create(couple=self.couple, title="제주")
        (p,) = self.make(1, album=album)
        self.assertContains(self.client.get(reverse("albums")), reverse("photo_detail", args=[p.pk]) + "?from=all")
        self.assertContains(self.client.get(reverse("album_detail", args=[album.pk])), reverse("photo_detail", args=[p.pk]) + "?from=album")
        html = self.client.get(reverse("photo_detail", args=[p.pk]) + "?from=all").content.decode()
        self.assertIn("data-photo-swipe", html)

    def test_strip_lists_neighbors_for_in_page_swipe(self):
        """넘길 때 화면을 다시 받지 않도록 앞뒤 두 장까지의 주소·사진을 함께 내려준다."""
        album = Album.objects.create(couple=self.couple, title="제주")
        self.make(6, album=album)
        order = [p.pk for p in self.client.get(reverse("album_detail", args=[album.pk])).context["photos"]]
        page = lambda pk: reverse("photo_detail", args=[pk]) + "?from=album"
        strip = self.client.get(page(order[2])).context["strip"]
        self.assertEqual([s["page"] for s in strip], [page(pk) for pk in order[0:5]])
        mid = strip[2]
        self.assertEqual((mid["prev"], mid["next"], mid["pos"]), (page(order[1]), page(order[3]), "3 / 6"))
        self.assertIsNone(strip[0]["prev"])
        self.assertTrue(all(s["src"] and s["thumb"] for s in strip))
        # 다른 곳에서 열면 넘기지 않으니 비어 있다
        self.assertEqual(self.client.get(reverse("photo_detail", args=[order[2]])).context["strip"], [])


class FeedAuthorColorTests(TestCase):
    """추억 피드 카드의 바탕색은 올린 사람의 '내 색' (누가 올렸는지 한눈에)."""

    setUp = ScreenTests.setUp

    def test_card_uses_author_color(self):
        User.objects.filter(pk=self.a.pk).update(color="mint")
        User.objects.filter(pk=self.b.pk).update(color="coral")
        Taste.objects.create(couple=self.couple, author=self.a, category="음악", title="내 노래")
        Taste.objects.create(couple=self.couple, author=self.b, category="음악", title="상대 노래")
        html = self.client.get(reverse("tastes")).content.decode()
        cards = dict(re.findall(r'style="--cat: var\(--(\w+)\)".*?<h3>(.*?)</h3>', html, re.S))
        self.assertEqual(cards, {"mint": "내 노래", "coral": "상대 노래"})


class DayPhotoTests(TestCase):
    """캘린더 칸 배경: 그날 찍은 사진 하나 (자동, 사진 화면에서 직접 고를 수도)."""

    setUp = UploadStorageTests.setUp
    tearDown = UploadStorageTests.tearDown
    png = UploadStorageTests.png

    def photo(self, day, couple=None):
        return Photo.objects.create(couple=couple or self.couple, uploaded_by=self.user, image=self.png(), taken_on=day)

    def cells(self):
        return {c["date"]: c for week in self.client.get(reverse("calendar")).context["weeks"] for c in week}

    def test_day_with_photo_gets_first_photo_automatically(self):
        today = timezone.localdate()
        first = self.photo(today)
        self.photo(today)
        cells = self.cells()
        self.assertEqual(cells[today]["photo"], first.thumb_url)
        other = today.replace(day=1) if today.day != 1 else today + timedelta(days=1)
        self.assertIsNone(cells[other]["photo"])

    def test_photo_without_taken_on_uses_upload_day(self):
        p = Photo.objects.create(couple=self.couple, uploaded_by=self.user, image=self.png())
        self.assertEqual(self.cells()[timezone.localdate()]["photo"], p.thumb_url)

    def test_chosen_cover_wins_and_other_couple_ignored(self):
        today = timezone.localdate()
        self.photo(today)
        chosen = self.photo(today)
        other = Couple.objects.create()
        self.photo(today, couple=other)
        back = reverse("photo_detail", args=[chosen.pk]) + "?from=all"
        res = self.client.post(reverse("photo_set_day_cover", args=[chosen.pk]), {"next": back})
        self.assertRedirects(res, back, fetch_redirect_response=False)
        self.assertEqual(self.cells()[today]["photo"], chosen.thumb_url)
        html = self.client.get(reverse("photo_detail", args=[chosen.pk])).content.decode()
        self.assertIn("캘린더 대표 사진이에요", html)

    def test_cover_moves_back_to_auto_when_photo_date_changes(self):
        today = timezone.localdate()
        auto = self.photo(today)
        chosen = self.photo(today)
        self.client.post(reverse("photo_set_day_cover", args=[chosen.pk]))
        Photo.objects.filter(pk=chosen.pk).update(taken_on=today - timedelta(days=400))
        self.assertEqual(self.cells()[today]["photo"], auto.thumb_url)

    def test_cannot_pick_other_couples_photo_or_unsafe_next(self):
        other = Couple.objects.create()
        theirs = self.photo(timezone.localdate(), couple=other)
        self.assertEqual(self.client.post(reverse("photo_set_day_cover", args=[theirs.pk])).status_code, 404)
        mine = self.photo(timezone.localdate())
        res = self.client.post(reverse("photo_set_day_cover", args=[mine.pk]), {"next": "https://evil.example/"})
        self.assertRedirects(res, reverse("photo_detail", args=[mine.pk]), fetch_redirect_response=False)

    def test_calendar_cell_shows_photo_background(self):
        self.photo(timezone.localdate())
        html = self.client.get(reverse("calendar")).content.decode()
        self.assertIn("has-photo", html)
        self.assertIn("--photo: url(", html)

    def test_calendar_has_event_photo_switch_on_both_layouts(self):
        html = self.client.get(reverse("calendar")).content.decode()
        self.assertEqual(html.count("data-cal-view-toggle aria-pressed"), 2)  # 폰·넓은 화면, 화살표 옆 동그라미
        self.assertNotIn("cal-view-row", html)  # 따로 한 줄을 차지하지 않는다 (달력 칸이 작아졌었다)
        self.assertIn('localStorage.getItem("nos.calView")', html)  # 그리기 전에 고른 보기 적용

    def test_day_without_photo_uses_memory_thumbnail(self):
        """그날 앨범 사진이 없을 때만 그날 남긴 추억의 미리보기·사진이 칸 배경이 된다."""
        today = timezone.localdate()
        t = Taste.objects.create(couple=self.couple, author=self.user, category="음악", title="My Wish",
                                 preview_image="https://i.ytimg.com/vi/abc/hqdefault.jpg")
        Taste.objects.create(couple=self.couple, author=self.user, category="영화", title="글만")  # 그림 없는 추억은 건너뜀
        self.assertEqual(self.cells()[today]["photo"], t.preview_image)
        p = self.photo(today)  # 그날 사진이 생기면 사진이 먼저
        self.assertEqual(self.cells()[today]["photo"], p.thumb_url)

    def test_memory_thumbnail_prefers_uploaded_image_and_other_couple_ignored(self):
        today = timezone.localdate()
        other = Couple.objects.create()
        Taste.objects.create(couple=other, author=self.user, category="음악", title="남의", preview_image="https://x.example/a.jpg")
        t = Taste.objects.create(couple=self.couple, author=self.user, category="책", title="책", image=self.png(),
                                 preview_image="https://x.example/b.jpg")
        self.assertEqual(self.cells()[today]["photo"], t.image.url)

    def test_memory_thumbnail_url_cannot_break_css(self):
        Taste.objects.create(couple=self.couple, author=self.user, category="영상", title="이상한 주소",
                             preview_image="https://x.example/a'b(c) d.jpg")
        self.assertEqual(self.cells()[timezone.localdate()]["photo"], "https://x.example/a%27b%28c%29%20d.jpg")
