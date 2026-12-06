"""일정 쓰는 곳마다 @카테고리·#태그가 무슨 일을 하는지 짧게 알려 준다 (_label_guide.html)."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Couple

User = get_user_model()


class LabelGuideTests(TestCase):
    def setUp(self):
        self.couple = Couple.objects.create()
        self.user = User.objects.create_user("a", password="pw", couple=self.couple)
        self.client.force_login(self.user)

    def assert_guide(self, html):
        self.assertIn('class="label-guide', html)
        self.assertIn("@카테고리", html)
        self.assertIn("#태그", html)
        self.assertIn("앨범", html)  # #태그는 그날 사진이 모이는 앨범 이름이 된다

    def test_event_form_explains_at_and_hash(self):
        self.assert_guide(self.client.get(reverse("event_create")).content.decode())

    def test_day_popup_explains_at_and_hash(self):
        self.assert_guide(self.client.get(reverse("day_popup", args=["2026-12-20"])).content.decode())

    def test_labels_page_explains_at_and_hash(self):
        self.assert_guide(self.client.get(reverse("labels")).content.decode())

    def test_guide_under_inputs_opens_only_on_focus(self):
        """일정 글 칸 아래 안내는 쓰려고 할 때(칸에 포커스)만 펼쳐진다. 태그 관리에서는 늘 보인다."""
        for url in (reverse("event_create"), reverse("day_popup", args=["2026-12-20"])):
            self.assertIn('class="label-guide-wrap on-focus"', self.client.get(url).content.decode())
        self.assertNotIn("on-focus", self.client.get(reverse("labels")).content.decode())
