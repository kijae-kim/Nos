"""상대가 남긴 것 알림: 추억·댓글·사진·함께 일정·그날 기록을 새로 남기면 상대 기기로 바로 웹 푸시.

저장이 끝난 뒤 화면(뷰)에서 부른다. 같은 것을 두 번 알리지 않게 PushLog 의 (받는 사람, key) 고유 제약을 쓴다.
사진·2초 영상·댓글은 key 에 10분 단위 묶음을 넣어, 여러 장을 올려도 한 번만 울린다.
설계: docs/superpowers/specs/2026-12-08-partner-push-design.md
"""

import logging

from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils import timezone

from .models import PushLog
from .push import send_to_user

logger = logging.getLogger(__name__)

HIDDEN_HINT = "내 답도 남기면 같이 볼 수 있어요"


def _bucket():
    """현지 시각 10분 묶음 (예: 2026120820 + 0)."""
    now = timezone.localtime(timezone.now())
    return f"{now:%Y%m%d%H}{now.minute // 10}"


def _message(kind, obj):
    """(key, 제목 뒷부분, 내용, 주소). 보내지 않을 것이면 None."""
    if kind == "taste":
        return f"partner-taste-{obj.pk}", "추억을 남겼어요", obj.title, reverse("taste_detail", args=[obj.pk])
    if kind == "comment":
        url = reverse("taste_detail", args=[obj.taste_id]) + "#comments"
        return f"partner-comment-{obj.taste_id}-{_bucket()}", "댓글을 남겼어요", obj.text[:40], url
    if kind == "photo":
        return f"partner-photo-{_bucket()}", "사진을 올렸어요", "앨범에서 볼 수 있어요", reverse("albums")
    if kind == "event":
        if obj.scope != obj.SHARED:
            return None  # 개인 일정은 상대에게 보이지 않는다
        body = f"{obj.date.month}월 {obj.date.day}일 · {obj.title}"
        return f"partner-event-{obj.pk}", "일정을 더했어요", body, f"{reverse('calendar')}?month={obj.date:%Y-%m}&day={obj.date:%Y-%m-%d}"
    if kind == "day":
        # 두 사람 다 써야 열리니 내용은 넣지 않는다. 같은 날은 고쳐도 한 번
        return f"partner-day-{obj.date:%Y-%m-%d}", "그날의 한 줄을 남겼어요", HIDDEN_HINT.replace("답", "한 줄"), reverse("home")
    if kind == "star":
        return f"partner-star-{obj.pk}", "별의 질문에 답했어요", HIDDEN_HINT, reverse("stars")
    if kind == "clip":
        return f"partner-clip-{_bucket()}", "2초 영상을 남겼어요", "그날 영상에서 볼 수 있어요", reverse("clip_day", args=[obj.date.isoformat()])
    raise ValueError(kind)


def notify_partner(user, kind, obj) -> bool:
    """보냈으면 True. 상대가 없거나 알림을 껐거나 이미 보낸 것이면 False. 예외를 밖으로 내지 않는다."""
    try:
        partner = user.partner
        if not partner or not partner.notify_partner:
            return False
        message = _message(kind, obj)
        if message is None:
            return False
        key, what, body, url = message
        # 보내기 전에 기록 자리를 먼저 잡는다. 거의 동시에 두 번 와도 한쪽만 보낸다
        try:
            with transaction.atomic():
                log, created = PushLog.objects.get_or_create(
                    user=partner, key=key, defaults={"sent_on": timezone.localdate()}
                )
        except IntegrityError:
            created = False
        if not created:
            return False
        payload = {"title": f"{user.display_name}님이 {what}", "body": body, "url": url, "tag": key}
        try:
            ok = bool(send_to_user(partner, payload))
        except Exception:
            ok = False
            raise
        finally:
            if not ok:
                log.delete()  # 기기가 없거나 실패하면 기록을 지워 다음에 다시 보낼 수 있게
        return ok
    except Exception:  # 알림 실패가 저장을 막으면 안 된다
        logger.exception("상대 알림 보내기 실패")
        return False
