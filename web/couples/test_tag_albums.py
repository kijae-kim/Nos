"""태그 앨범: 캘린더 일정의 #태그가 앨범 이름이 되고, 그 일정 날짜에 찍은 사진이 저절로 모인다."""

import tempfile
from datetime import date
from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from . import tag_albums
from .models import Album, Couple, Event, Label, Photo

User = get_user_model()


class TagAlbumMixin:
    def setUp(self):
        self.couple = Couple.objects.create()
        self.user = User.objects.create_user("a", password="pw", couple=self.couple)
        self.client.force_login(self.user)
        self.override = override_settings(MEDIA_ROOT=tempfile.mkdtemp())
        self.override.enable()

    def tearDown(self):
        self.override.disable()

    def png(self):
        buffer = BytesIO()
        Image.new("RGB", (4, 4), (90, 140, 220)).save(buffer, "PNG")
        return SimpleUploadedFile("사진.png", buffer.getvalue(), content_type="image/png")

    def label(self, name, kind=Label.TAG, color="coral", couple=None):
        return Label.objects.create(couple=couple or self.couple, kind=kind, name=name, color=color)

    def event(self, day, *labels, end=None, title="일정", couple=None, user=None, scope=Event.SHARED):
        e = Event.objects.create(couple=couple or self.couple, created_by=user or self.user, title=title, date=day, end_date=end,
                                 scope=scope)
        e.labels.set(labels)
        return e

    def photo(self, day, couple=None, user=None):
        return Photo.objects.create(couple=couple or self.couple, uploaded_by=user or self.user, image=self.png(), taken_on=day)


class TagAlbumBuildTests(TagAlbumMixin, TestCase):
    def test_photos_on_tagged_event_days_are_grouped_by_tag(self):
        jeju = self.label("제주여행")
        self.event(date(2026, 12, 20), jeju, end=date(2026, 12, 22), title="제주")
        inside = [self.photo(date(2026, 12, 20)), self.photo(date(2026, 12, 22))]
        self.photo(date(2026, 12, 23))  # 다음 날: 들어가지 않는다
        albums = tag_albums.for_couple(self.couple)
        self.assertEqual([a.label for a in albums], [jeju])
        self.assertCountEqual([p.pk for p in albums[0].photos], [p.pk for p in inside])

    def test_photo_without_taken_date_uses_upload_day(self):
        tag = self.label("성수")
        p = Photo.objects.create(couple=self.couple, uploaded_by=self.user, image=self.png())
        self.event(p.shot_date, tag)
        self.assertEqual([x.pk for x in tag_albums.for_couple(self.couple)[0].photos], [p.pk])

    def test_one_photo_can_be_in_two_tag_albums(self):
        a, b = self.label("생일"), self.label("제주여행")
        self.event(date(2026, 12, 21), a)
        self.event(date(2026, 12, 20), b, end=date(2026, 12, 22))
        p = self.photo(date(2026, 12, 21))
        albums = tag_albums.for_couple(self.couple)
        self.assertEqual({x.label.name for x in albums}, {"생일", "제주여행"})
        for x in albums:
            self.assertEqual([q.pk for q in x.photos], [p.pk])

    def test_categories_empty_tags_and_other_couples_are_left_out(self):
        cat = self.label("데이트", kind=Label.CATEGORY)
        empty = self.label("비어 있음")
        self.event(date(2026, 12, 1), cat)
        self.event(date(2026, 12, 2), empty)
        self.photo(date(2026, 12, 1))
        other = Couple.objects.create()
        stranger = User.objects.create_user("z", password="pw", couple=other)
        their = self.label("남의", couple=other)
        self.event(date(2026, 12, 1), their, couple=other, user=stranger)
        self.assertEqual(tag_albums.for_couple(self.couple), [])

    def test_albums_are_newest_first_and_photos_newest_first(self):
        old, new = self.label("봄"), self.label("겨울")
        self.event(date(2026, 4, 1), old)
        self.event(date(2026, 12, 1), new)
        self.photo(date(2026, 4, 1))
        a = self.photo(date(2026, 12, 1))
        albums = tag_albums.for_couple(self.couple)
        self.assertEqual([x.label.name for x in albums], ["겨울", "봄"])
        self.assertEqual(albums[0].photos[0].pk, a.pk)

    def test_personal_event_tags_make_no_album(self):
        """#집·#회사 같은 개인 일정 태그는 앨범이 되지 않는다."""
        home = self.label("집")
        self.event(date(2026, 12, 1), home, scope=Event.PERSONAL)
        self.photo(date(2026, 12, 1))
        self.assertEqual(tag_albums.for_couple(self.couple), [])

    def test_tag_on_shared_and_personal_counts_only_shared_days(self):
        cafe = self.label("카페")
        shared = self.event(date(2026, 12, 1), cafe)
        self.event(date(2026, 12, 2), cafe, scope=Event.PERSONAL)
        inside = self.photo(date(2026, 12, 1))
        self.photo(date(2026, 12, 2))
        albums = tag_albums.for_couple(self.couple)
        self.assertEqual([p.pk for p in albums[0].photos], [inside.pk])
        self.assertEqual(albums[0].events, [shared])
        self.assertEqual([p.pk for p in tag_albums.one(self.couple, cafe).photos], [inside.pk])

    def test_photo_page_skips_personal_tags(self):
        self.event(date(2026, 12, 1), self.label("회사"), scope=Event.PERSONAL)
        self.assertEqual(tag_albums.tags_on(self.couple, date(2026, 12, 1)), [])

    def test_tags_of_a_day(self):
        a, b = self.label("생일"), self.label("제주여행")
        self.event(date(2026, 12, 21), a)
        self.event(date(2026, 12, 20), b, end=date(2026, 12, 22))
        self.assertEqual({l.name for l in tag_albums.tags_on(self.couple, date(2026, 12, 21))}, {"생일", "제주여행"})
        self.assertEqual([l.name for l in tag_albums.tags_on(self.couple, date(2026, 12, 22))], ["제주여행"])


class TagAlbumPageTests(TagAlbumMixin, TestCase):
    def test_album_tab_lists_tag_albums_not_manual_ones(self):
        Album.objects.create(couple=self.couple, title="옛 수동 앨범")
        jeju = self.label("제주여행")
        self.event(date(2026, 12, 20), jeju)
        self.photo(date(2026, 12, 20))
        html = self.client.get(reverse("albums")).content.decode()
        self.assertIn("#제주여행", html)
        self.assertIn(reverse("tag_album", args=[jeju.pk]), html)
        self.assertNotIn("옛 수동 앨범", html)

    def test_empty_album_tab_explains_tags(self):
        self.assertContains(self.client.get(reverse("albums")), "#태그")

    def test_tag_album_page_shows_photos_and_events(self):
        jeju = self.label("제주여행")
        self.event(date(2026, 12, 20), jeju, end=date(2026, 12, 22), title="제주 가는 날")
        p = self.photo(date(2026, 12, 21))
        res = self.client.get(reverse("tag_album", args=[jeju.pk]))
        self.assertContains(res, "#제주여행")
        self.assertContains(res, "제주 가는 날")
        self.assertContains(res, f'{reverse("photo_detail", args=[p.pk])}?from=tag&amp;tag={jeju.pk}')

    def test_tag_album_of_category_or_other_couple_is_404(self):
        cat = self.label("데이트", kind=Label.CATEGORY)
        self.assertEqual(self.client.get(reverse("tag_album", args=[cat.pk])).status_code, 404)
        other = Couple.objects.create()
        theirs = self.label("남의", couple=other)
        self.assertEqual(self.client.get(reverse("tag_album", args=[theirs.pk])).status_code, 404)

    def test_photo_from_tag_album_swipes_within_album_and_goes_back_there(self):
        jeju = self.label("제주여행")
        self.event(date(2026, 12, 20), jeju, end=date(2026, 12, 22))
        a = self.photo(date(2026, 12, 22))
        b = self.photo(date(2026, 12, 20))
        self.photo(date(2026, 12, 25))  # 앨범 밖
        res = self.client.get(reverse("photo_detail", args=[a.pk]) + f"?from=tag&tag={jeju.pk}")
        self.assertEqual(res.context["position"], (1, 2))
        self.assertEqual(res.context["next_url"], f'{reverse("photo_detail", args=[b.pk])}?from=tag&tag={jeju.pk}')
        self.assertEqual(res.context["back_url"], reverse("tag_album", args=[jeju.pk]))

    def test_photo_page_links_its_tag_albums(self):
        jeju = self.label("제주여행")
        self.event(date(2026, 12, 20), jeju)
        p = self.photo(date(2026, 12, 20))
        html = self.client.get(reverse("photo_detail", args=[p.pk])).content.decode()
        self.assertIn(reverse("tag_album", args=[jeju.pk]), html)
        self.assertIn("#제주여행", html)

    def test_upload_and_edit_have_no_album_choice(self):
        self.assertNotContains(self.client.get(reverse("photo_create")), 'name="new_album"')
        p = self.photo(date(2026, 12, 1))
        self.assertNotContains(self.client.get(reverse("photo_update", args=[p.pk])), 'name="album"')

    def test_old_manual_album_address_goes_to_album_tab(self):
        album = Album.objects.create(couple=self.couple, title="옛 앨범")
        self.assertRedirects(self.client.get(reverse("album_detail", args=[album.pk])), reverse("albums") + "?tab=albums",
                             fetch_redirect_response=False)
