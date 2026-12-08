from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils.functional import cached_property


# 커플 앱과 같은 12색 (순환 import 를 피해 여기 둔다. couples.models.COLOR_CHOICES 와 같아야 한다)
COLOR_CHOICES = [
    ("sky", "하늘"),
    ("rose", "장미"),
    ("sand", "모래"),
    ("lav", "라벤더"),
    ("sage", "세이지"),
    ("peach", "복숭아"),
    ("coral", "코랄"),
    ("blue", "파랑"),
    ("mint", "민트"),
    ("lime", "라임"),
    ("mauve", "모브"),
    ("stone", "돌"),
]


class User(AbstractUser):
    PALETTE_CHOICES = [("boat", "배"), ("journey", "여정")]
    MODE_CHOICES = [("system", "기기 설정"), ("light", "라이트"), ("dark", "다크")]

    nickname = models.CharField("닉네임", max_length=20, blank=True)
    # 테마와 화면 모드. 계정에 두어 휴대폰을 바꾸거나 새로 설치해도 그대로 따라온다 (static/js/theme.js)
    palette = models.CharField("테마", max_length=10, choices=PALETTE_CHOICES, default="boat")
    mode = models.CharField("화면 모드", max_length=10, choices=MODE_CHOICES, default="system")
    # 기념일 알림. 당일 알림은 항상 보내고, 하루 전·일주일 전은 사람마다 고른다 (notifications 앱)
    notify_day_before = models.BooleanField("하루 전 알림", default=False)
    notify_week_before = models.BooleanField("일주일 전 알림", default=False)
    # 상대가 메모를 고치고 나가면 알림 (memos.notify). 웹 푸시를 켠 기기가 있을 때만 실제로 간다
    notify_memo = models.BooleanField("메모 알림", default=True)
    # 상대가 추억·사진·일정·그날 기록을 새로 남기면 바로 알림 (notifications.partner)
    notify_partner = models.BooleanField("상대가 남긴 것 알림", default=True)
    # 처음 한 번 튜토리얼을 봤는지, 마지막으로 본 업데이트 소식 (accounts/news.py). 기기를 바꿔도 다시 뜨지 않게 계정에 둔다
    tutorial_done = models.BooleanField("튜토리얼 봄", default=False)
    news_seen = models.CharField("마지막으로 본 소식", max_length=20, blank=True)
    # 프로필: 내 색(일정 만든 사람 점·아바타 바탕), 이모지, 사진(256px JPEG 바이트, DB 에 둔다)
    color = models.CharField("내 색", max_length=10, choices=COLOR_CHOICES, default="sky")
    emoji = models.CharField("이모지", max_length=16, blank=True)
    # 사진 바이트는 Avatar 표에 따로 둔다 (로그인 확인 때마다 사용자 행을 읽으므로)
    has_avatar = models.BooleanField(default=False, editable=False)  # avatar 를 읽지 않고 알기 위해
    avatar_version = models.PositiveIntegerField(default=0, editable=False)
    couple = models.ForeignKey(
        "couples.Couple",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="members",
    )

    @property
    def display_name(self):
        if self.nickname:
            return self.nickname
        if self.first_name:
            return self.first_name
        if self.email:
            return self.email.split("@")[0]
        return self.username

    @property
    def avatar_url(self):
        if not self.has_avatar:
            return ""
        from django.urls import reverse

        return f"{reverse('avatar', args=[self.pk])}?v={self.avatar_version}"

    @cached_property
    def partner(self):
        if not self.couple_id:
            return None
        # 한 요청 안에서는 한 번만 묻는다 (사이드바 등 여러 곳에서 쓴다)
        return type(self).objects.filter(couple_id=self.couple_id).exclude(pk=self.pk).first()


class Avatar(models.Model):
    """프로필 사진 256px JPEG 바이트. 사용자 행과 떼어 두어 평소에는 읽지 않는다."""

    user = models.OneToOneField(User, on_delete=models.CASCADE, primary_key=True, related_name="avatar_data")
    data = models.BinaryField()

