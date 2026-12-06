"""2초 영상: 데이트 일정이 있는 날 홈의 '기록하기'로 찍는 2초 조각. 두 사람 것을 시간순으로 이어 본다.
설계 docs/superpowers/specs/2026-12-04-date-question-design.md "2초 영상".

- 데이트 일정 = 그날에 걸친 공통 일정 (couples/days.py 와 같은 규칙). 없는 날은 찍을 수 없다.
- 색: 일정 색, 일정 색이 기본값(sky)이면 찍은 사람의 '내 색'. 찍을 때 정해 둔다.
- 저장 공간 한도는 사진과 함께 couples/quota.py 로 지킨다 (R2 과금 방지).
"""
from dataclasses import dataclass

from django.db.models import F

from . import quota
from .models import DayClip, Event
from .storage import delete_file

MAX_PER_DAY = 12  # 한 사람이 하루에 찍는 조각
MAX_BYTES = int(1.5 * 1024 * 1024)  # 2초, 1Mbps 면 약 0.3MB. 넉넉히 1.5MB 까지
TYPES = ("video/mp4", "video/webm")


def today_event(couple, today):
    """그날의 데이트 일정: 그날에 걸친 공통 일정 가운데 첫 일정 (종일 먼저, 시작 시각 순). 없으면 None."""
    return (Event.objects.filter(couple=couple, scope=Event.SHARED).overlapping(today, today)
            .prefetch_related("labels")
            .order_by("date", F("start_time").asc(nulls_first=True), "pk").first())


def color_for(event, user):
    """조각 색. 일정 색이 기본값이면 정하지 않은 것으로 보고 내 색 (일부러 고른 하늘색도 같다)."""
    return user.color if event.color == "sky" else event.color


def mine_today(couple, user, today):
    return DayClip.objects.filter(couple=couple, user=user, date=today).count()


def save_clip(couple, user, today, upload):
    """조각 하나를 저장한다. 잘못되면 ValueError(화면에 보일 문구)."""
    event = today_event(couple, today)
    if event is None:
        raise ValueError("2초 영상은 데이트 일정이 있는 날 남길 수 있어요.")
    if mine_today(couple, user, today) >= MAX_PER_DAY:
        raise ValueError(f"오늘은 {MAX_PER_DAY}개까지 남길 수 있어요.")
    ctype = (getattr(upload, "content_type", "") or "").split(";")[0].strip().lower()
    if ctype not in TYPES:
        raise ValueError("영상 파일만 올릴 수 있어요.")
    if upload.size > MAX_BYTES:
        raise ValueError("영상이 너무 커요. 다시 찍어 주세요.")
    reason = quota.problem(couple, upload.size)
    if reason:
        raise ValueError(reason)
    clip = DayClip(couple=couple, user=user, event=event, date=today, color=color_for(event, user),
                   size=upload.size, content_type=ctype)
    clip.file.save("clip", upload, save=False)
    clip.save()
    return clip


def can_delete(clip, user, today):
    return clip.user_id == user.pk and clip.date == today


def delete_clip(clip, user, today):
    """찍은 사람만, 그날 안에만 지운다. 파일도 지워 용량을 돌려받는다."""
    if not can_delete(clip, user, today):
        raise ValueError("찍은 날에 찍은 사람만 지울 수 있어요.")
    name = clip.file.name
    clip.delete()
    delete_file(name)


def day_clips(couple, day):
    return DayClip.objects.filter(couple=couple, date=day).select_related("user", "event")


@dataclass
class ClipDay:
    date: object
    title: str
    color: str
    count: int


def album_days(couple):
    """앨범의 '2초 영상' 줄: 조각이 있는 날을 최근순으로. 제목·색은 그날 첫 조각 기준."""
    days = {}
    for c in DayClip.objects.filter(couple=couple).select_related("event").order_by("-date", "created_at", "pk"):
        d = days.get(c.date)
        if d is None:
            days[c.date] = ClipDay(c.date, c.event.title if c.event else "그날", c.color, 1)
        else:
            d.count += 1
    return list(days.values())
