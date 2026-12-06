"""'데이트한 날' 판단. 결산과 다음 날 질문이 함께 쓴다.

데이트한 날 = 그날에 걸친 공통 일정이 있거나, 그날 찍은 사진(찍은 날이 없으면 올린 날, 한국 시간)이 있는 날.
개인 일정만 있는 날은 아니다. 카테고리 이름(@데이트)은 커플마다 달라서 보지 않는다.
"""
from datetime import timedelta

from django.db.models import Q
from django.utils import timezone

from .models import Event, Photo


def _span(start, end):
    d = start
    while d <= end:
        yield d
        d += timedelta(days=1)


def _shared_events(couple, start, end):
    return Event.objects.filter(couple=couple, scope=Event.SHARED).overlapping(start, end).only("date", "end_date")


def photos_between(couple, start, end):
    """기간에 찍은 사진 후보. 찍은 날이 없는 사진은 올린 날 앞뒤 하루까지만 가져온다 (시간대 차이 여유).
    정확한 날짜 판정은 Photo.shot_date 로 한다."""
    day = timedelta(days=1)
    return Photo.objects.filter(couple=couple).filter(
        Q(taken_on__range=(start, end))
        | Q(taken_on__isnull=True, created_at__date__range=(start - day, end + day))
    )


def date_days(couple, start, end):
    """[start, end] 안의 데이트한 날 집합."""
    days = set()
    for e in _shared_events(couple, start, end):
        days.update(_span(max(e.date, start), min(e.end_date or e.date, end)))
    photos = photos_between(couple, start, end).only("taken_on", "created_at")
    for p in photos:
        if start <= p.shot_date <= end:
            days.add(p.shot_date)
    return days


def outings(couple, start, end):
    """데이트 횟수. 여러 날 공통 일정은 기간 안에서 그 일정의 마지막 날 하나로 친다."""
    days = date_days(couple, start, end)
    for e in _shared_events(couple, start, end):
        if e.end_date and e.end_date > e.date:
            last = min(e.end_date, end)
            days.difference_update(d for d in _span(max(e.date, start), last) if d != last)
    return len(days)
