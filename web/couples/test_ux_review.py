"""UX 점검에서 남은 것 (2026-12-08): 홈 순서, 추억 거르기 칩, 추억 상세, 우리 화면, 앨범, 초대 공유."""

import re
from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from anniversaries.models import Anniversary

from .models import Couple, Taste

User = get_user_model()


class Base(TestCase):
    def setUp(self):
        self.couple = Couple.objects.create(start_date=timezone.localdate() - timedelta(days=95))
        self.a = User.objects.create_user("a", password="pw", couple=self.couple, nickname="하늘")
        self.b = User.objects.create_user("b", password="pw", couple=self.couple, nickname="바다")
        self.client.force_login(self.a)

    def get(self, name, *args):
        return self.client.get(reverse(name, args=args)).content.decode()


class HomeOrderTests(Base):
    def test_today_comes_before_anniversaries(self):
        html = self.get("home")
        self.assertLess(html.index("<h2>오늘</h2>"), html.index("<h2>다가오는 기념일</h2>"))

    def test_next_anniversary_in_dday_card_is_not_listed_again(self):
        """D-day 카드의 '100일까지 5일'이 아래 목록에 또 나오지 않게. 그다음 것부터."""
        Anniversary.objects.create(couple=self.couple, title="바다 생일", date=timezone.localdate() + timedelta(days=30))
        res = self.client.get(reverse("home"))
        first = res.context["next_item"]
        self.assertEqual(first.title, "100일")
        titles = [i.title for i in res.context["anniversaries"]]
        self.assertNotIn("100일", titles)
        self.assertIn("바다 생일", titles)


class WhoMenuTests(Base):
    """'누가' 버튼은 제목 줄의 작은 버튼 그대로 (2026-11-23 결정), 누를 때마다 바뀌는 대신 세 가지 중 고르는 작은 메뉴."""

    def menu(self, query=""):
        html = self.client.get(reverse("tastes") + query).content.decode()
        return re.search(r'<details class="who-menu".*?</details>', html, re.S).group(0)

    def test_who_button_opens_three_choices(self):
        menu = self.menu()
        self.assertIn('class="who-pill"', menu)
        self.assertEqual(len(re.findall(r'<a class="who-opt', menu)), 3)
        for label in ("둘 다", "하늘", "바다"):
            self.assertIn(label, menu)
        self.assertEqual(menu.count('aria-current="true"'), 1)  # 지금 고른 것

    def test_choices_keep_category(self):
        menu = self.menu("?cat=영화")
        self.assertIn(f"who={self.b.pk}", menu)
        self.assertIn("cat=%EC%98%81%ED%99%94", menu)


class TasteDetailTests(Base):
    def test_empty_note_is_not_shown(self):
        t = Taste.objects.create(couple=self.couple, author=self.a, category="영화", title="헤어질 결심")
        self.assertNotIn("한마디는 없어요", self.get("taste_detail", t.pk))

    def test_edit_and_delete_live_in_a_menu(self):
        t = Taste.objects.create(couple=self.couple, author=self.a, category="영화", title="헤어질 결심")
        html = self.get("taste_detail", t.pk)
        menu = re.search(r'<details class="more-menu".*?</details>', html, re.S).group(0)
        self.assertIn(reverse("taste_update", args=[t.pk]), menu)
        self.assertIn(reverse("taste_delete", args=[t.pk]), menu)


class UsPageTests(Base):
    def test_profile_edit_appears_once(self):
        self.assertEqual(self.get("us").count(">프로필 수정<"), 1)


class InviteShareTests(TestCase):
    def test_invite_has_share_button_with_code(self):
        couple = Couple.objects.create()
        user = User.objects.create_user("a", password="pw", couple=couple)
        self.client.force_login(user)
        html = self.client.get(reverse("home")).content.decode()
        self.assertIn("data-share-invite", html)
        self.assertIn(couple.invite_code, html)


    def test_share_link_prefills_the_code_on_connect(self):
        couple = Couple.objects.create()
        owner = User.objects.create_user("a", password="pw", couple=couple)
        self.client.force_login(owner)
        html = self.client.get(reverse("home")).content.decode()
        self.assertIn(f'{reverse("couple_connect")}?code={couple.invite_code}', html)
        newbie = User.objects.create_user("n", password="pw")
        self.client.force_login(newbie)
        html = self.client.get(reverse("couple_connect") + f"?code={couple.invite_code}").content.decode()
        self.assertRegex(html, rf'name="code"[^>]*value="{couple.invite_code}"')


class AlbumClipsTests(Base):
    def test_clips_row_sits_under_the_tabs_inside_all_photos(self):
        """탭(전체 사진 / 앨범)이 맨 위, 2초 영상 줄은 '전체 사진' 쪽 안에."""
        from .models import DayClip

        DayClip.objects.create(couple=self.couple, user=self.a, date=timezone.localdate(), color="sky", file="clips/x.mp4")
        html = self.get("albums")
        tabs = html.index('class="segment two"')
        photos = html.index('id="album-photos"')
        clips = html.index("2초 영상")
        self.assertLess(tabs, photos)
        self.assertLess(photos, clips)
