"""연결 끊기는 로그아웃 옆이 아니라 '프로필 수정' 안쪽에, 무엇이 사라지는지 알려 주고 (2026-12-08)."""

import re

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Couple

User = get_user_model()


class LeavePlaceTests(TestCase):
    def setUp(self):
        self.couple = Couple.objects.create()
        self.a = User.objects.create_user("a", password="pw", couple=self.couple, nickname="하늘")
        self.client.force_login(self.a)

    def page(self):
        return self.client.get(reverse("us")).content.decode()

    def test_leave_is_not_next_to_logout(self):
        html = self.page()
        foot = re.search(r'<div class="foot-actions">.*?</div>', html, re.S).group(0)
        self.assertIn(reverse("account_logout"), foot)
        self.assertNotIn(reverse("couple_leave"), foot)

    def test_leave_is_inside_profile_panel(self):
        html = self.page()
        panel = re.search(r'<details class="profile".*?</details>', html, re.S).group(0)
        self.assertIn(f'action="{reverse("couple_leave")}"', panel)
        self.assertIn("data-confirm=", panel)

    def test_confirm_says_partner_keeps_everything(self):
        User.objects.create_user("b", password="pw", couple=self.couple, nickname="바다")
        self.assertIn("바다님에게 그대로 남아요", self.page())

    def test_confirm_warns_everything_is_deleted_when_alone(self):
        self.assertIn("모두 지워지고 되돌릴 수 없어요", self.page())
