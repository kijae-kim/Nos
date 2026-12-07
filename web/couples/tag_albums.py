"""태그 앨범 (2026-12-07): 캘린더 일정의 #태그가 앨범 이름이 된다.

그 태그가 붙은 일정의 날짜(여러 날 일정이면 그 사이 모든 날)에 찍은 사진이 저절로 모인다.
사진을 앨범에 넣거나 앨범을 만들 일이 없고, 한 사진이 여러 태그 앨범에 들어갈 수 있다.
@카테고리는 쓰지 않는다 (@데이트 처럼 넓어서 거의 모든 사진이 한 앨범에 들어간다).
개인 일정(#집·#회사 등)도 쓰지 않는다: 함께한 날의 사진만 모은다. 같은 태그가 공통·개인 일정에
모두 붙어 있으면 공통 일정의 날짜만 센다.
모델은 그대로 두고 날짜로 계산만 한다. 예전 수동 앨범(Album)은 데이터만 남기고 화면에서 숨겼다.
"""

from dataclasses import dataclass, field
from datetime import date, timedelta

from .models import Event, Label


@dataclass
class TagAlbum:
    label: Label
    events: list = field(default_factory=list)  # 날짜순
    photos: list = field(default_factory=list)  # 찍은 날 최근순

    @property
    def latest(self):
        return self.photos[0].shot_date if self.photos else date.min


def _days(event):
    d, last = event.date, event.last_date
    while d <= last:
        yield d
        d += timedelta(days=1)


def _shared(couple):
    """앨범에 쓰는 일정: 우리 커플의 공통 일정만."""
    return Event.objects.filter(couple=couple, scope=Event.SHARED)


def _tag_days(couple):
    """태그 → (그 태그 일정들, 그 일정들이 걸친 날짜 집합)."""
    out = {}
    events = _shared(couple).filter(labels__kind=Label.TAG).prefetch_related("labels").distinct()
    for e in events.order_by("date", "pk"):
        for label in e.labels.all():
            if label.kind != Label.TAG:
                continue
            evs, days = out.setdefault(label, ([], set()))
            evs.append(e)
            days.update(_days(e))
    return out


def for_couple(couple):
    """사진이 한 장이라도 있는 태그 앨범들. 가장 최근에 찍은 사진이 있는 앨범부터."""
    tag_days = _tag_days(couple)
    if not tag_days:
        return []
    photos = list(couple.photos.all())  # 기본 순서가 찍은 날 최근순
    albums = []
    for label, (events, days) in tag_days.items():
        inside = [p for p in photos if p.shot_date in days]
        if inside:
            albums.append(TagAlbum(label=label, events=events, photos=inside))
    albums.sort(key=lambda a: (a.latest, a.label.pk), reverse=True)
    return albums


def one(couple, label):
    """태그 하나의 앨범 (사진이 없어도 돌려준다)."""
    events, days = _tag_days(couple).get(label, ([], set()))
    return TagAlbum(label=label, events=events, photos=[p for p in couple.photos.all() if p.shot_date in days])


def tags_on(couple, day):
    """그날 걸쳐 있는 일정의 #태그들 (사진 화면에서 이 사진이 든 앨범을 보여 줄 때)."""
    return list(
        Label.objects.filter(couple=couple, kind=Label.TAG, events__in=_shared(couple).overlapping(day, day))
        .distinct().order_by("name")
    )
