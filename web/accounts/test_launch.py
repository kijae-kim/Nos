"""앱을 열 때 시작 화면이 바로 뜨게 (2026-12-07).

서비스 워커가 휴대폰에 저장해 둔 /launch/ (시작 화면만 있는 쪽)를 먼저 보여 주고,
그 쪽이 곧바로 진짜 홈(/)을 불러온다. 서버·DB 가 잠에서 깨는 동안 빈 화면 대신 시작 화면이 보인다.
"""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from couples.models import Couple

User = get_user_model()


class LaunchPageTests(TestCase):
    def test_launch_page_opens_without_login_and_shows_splash(self):
        res = self.client.get(reverse("launch"))
        self.assertEqual(res.status_code, 200)
        html = res.content.decode()
        self.assertIn('id="splash"', html)
        self.assertIn('class="splash-on"', html)  # 처음 연 탭이 아니어도 시작 화면을 보인다
        self.assertIn("js/theme.js", html)  # 테마·모드는 이 기기에 저장한 값으로
        self.assertIn("js/launch.js", html)

    def test_launch_page_has_no_personal_data(self):
        """휴대폰에 저장해 두는 쪽이라 로그인한 사람의 정보가 들어가면 안 된다."""
        couple = Couple.objects.create()
        user = User.objects.create_user("a", password="pw", couple=couple, nickname="하늘닉네임")
        self.client.force_login(user)
        html = self.client.get(reverse("launch")).content.decode()
        self.assertNotIn("하늘닉네임", html)
        self.assertNotIn("data-account-palette", html)
        self.assertNotIn("csrfmiddlewaretoken", html)

    def test_launch_and_app_share_the_same_splash(self):
        for url in (reverse("launch"), reverse("account_login")):
            html = self.client.get(url).content.decode()
            self.assertIn('id="splash"', html)
            self.assertIn("둘이 함께 떠나는 항해", html)
            self.assertIn("js/splash.js", html)

    def test_service_worker_serves_launch_page_on_app_open(self):
        sw = self.client.get(reverse("service_worker")).content.decode()
        self.assertIn('addEventListener("fetch"', sw)
        self.assertIn(reverse("launch"), sw)
        self.assertIn("referrer", sw)  # 앱 안에서 누른 링크(같은 주소에서 온 것)는 그대로 서버로
