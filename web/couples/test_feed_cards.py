"""추억 피드 카드를 인스타 피드처럼: 위에 올린 사람, 가운데 큰 사진(없으면 글 그림), 아래 좋아요·댓글과 글."""

import re

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Couple, Taste, TasteComment, TasteLike

User = get_user_model()


class FeedCardTests(TestCase):
    def setUp(self):
        self.couple = Couple.objects.create()
        self.a = User.objects.create_user("a", password="pw", couple=self.couple, nickname="하늘", color="mint")
        self.b = User.objects.create_user("b", password="pw", couple=self.couple, nickname="바다", color="coral")
        self.client.force_login(self.a)

    def feed(self):
        return self.client.get(reverse("tastes")).content.decode()

    def card(self, html, title):
        cards = re.findall(r'<article class="post.*?</article>', html, re.S)
        found = [c for c in cards if f"<h3>{title}</h3>" in c]
        self.assertEqual(len(found), 1, f"{title} 카드가 하나 있어야 해요")
        return found[0]

    def test_card_has_author_header_with_avatar_name_and_category(self):
        Taste.objects.create(couple=self.couple, author=self.b, category="영화", title="헤어질 결심")
        c = self.card(self.feed(), "헤어질 결심")
        head = re.search(r'<header class="post-head">.*?</header>', c, re.S).group(0)
        self.assertIn('class="av', head)
        self.assertIn("바다", head)
        self.assertIn("영화", head)

    def test_no_template_comment_leaks_into_page(self):
        Taste.objects.create(couple=self.couple, author=self.a, category="책", title="책 한 권")
        self.assertNotIn("{#", self.feed())

    def test_card_color_is_author_color(self):
        Taste.objects.create(couple=self.couple, author=self.b, category="영화", title="헤어질 결심")
        self.assertIn('style="--cat: var(--coral)"', self.card(self.feed(), "헤어질 결심"))

    def test_text_only_card_shows_comment_as_big_quote(self):
        Taste.objects.create(couple=self.couple, author=self.a, category="책", title="작은 것들의 신", comment="밤에 같이 읽자")
        c = self.card(self.feed(), "작은 것들의 신")
        self.assertRegex(c, re.compile(r'class="post-media text-only".*?밤에 같이 읽자', re.S))
        self.assertNotIn("<img class=\"post-img\"", c)

    def test_like_button_works_from_feed(self):
        t = Taste.objects.create(couple=self.couple, author=self.b, category="음악", title="밤편지")
        TasteLike.objects.create(taste=t, user=self.b)
        c = self.card(self.feed(), "밤편지")
        self.assertIn(f'action="{reverse("taste_like", args=[t.pk])}"', c)
        self.assertIn("data-like", c)
        self.assertRegex(c, r"좋아요 <b data-like-count>1</b>개")
        res = self.client.post(reverse("taste_like", args=[t.pk]), HTTP_ACCEPT="application/json")
        self.assertEqual(res.json()["count"], 2)

    def test_comment_link_and_count(self):
        t = Taste.objects.create(couple=self.couple, author=self.a, category="영상", title="브이로그")
        TasteComment.objects.create(taste=t, author=self.b, text="좋다")
        c = self.card(self.feed(), "브이로그")
        self.assertIn(f'{reverse("taste_detail", args=[t.pk])}#comments', c)
        self.assertIn("댓글 1개 모두 보기", c)
