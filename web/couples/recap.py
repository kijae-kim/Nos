"""계절·한 해 결산. 저장하지 않고 볼 때 계산한다 (예약 작업 없음).

계절은 기상청 기준: 봄 3~5월, 여름 6~8월, 가을 9~11월, 겨울 12월~이듬해 2월(겨울의 연도는 12월이 속한 해).
계절이 끝난 다음 날 열리고, 한 해 결산은 12월 31일에 열린다. 홈 카드는 열린 날부터 7일 동안 보인다.
데이트한 날(couples/days.py)이 2일보다 적은 기간은 결산을 만들지 않는다.
"""
import calendar
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, timedelta

from django.db.models import Min
from django.utils import timezone

from anniversaries import services as anniversary_services

from .days import date_days, outings, photos_between
from .models import DayCover, Event, Photo, Taste

KINDS = ("spring", "summer", "autumn", "winter", "year")
NAMES = {"spring": "봄", "summer": "여름", "autumn": "가을", "winter": "겨울", "year": "한 해"}
SEASONS = ("spring", "summer", "autumn", "winter")
MIN_DAYS = 2
CARD_DAYS = 7
IPCHUN = (2, 4)  # 입춘: 겨울이 끝나고 봄이 시작되는 날 (해마다 2월 3~5일, 4일로 고정)
# 결산은 아직 사용자에게 숨긴다. 첫 겨울(2026년 겨울)이 끝나는 2027년 입춘에 처음 보인다 (사용자 결정 2026-12-07).
OPEN_FROM = date(2027, *IPCHUN)


def shown(today):
    """결산(홈 카드·목록·결산 화면·우리 링크)을 사용자에게 보일 때인지."""
    return today >= OPEN_FROM


@dataclass(frozen=True)
class Period:
    kind: str
    year: int
    start: date
    end: date
    opens_on: date
    name: str
    title: str


def _month_end(year, month):
    return date(year, month, calendar.monthrange(year, month)[1])


def period_for(kind, year):
    if kind not in KINDS:
        raise ValueError(f"알 수 없는 결산: {kind}")
    if kind == "year":
        start, end = date(year, 1, 1), date(year, 12, 31)
        return Period(kind, year, start, end, end, NAMES[kind], f"{year}년")
    if kind == "winter":
        # 겨울은 12월 1일부터 입춘 전날까지, 봄은 입춘부터 5월 끝까지
        start, end = date(year, 12, 1), date(year + 1, *IPCHUN) - timedelta(days=1)
    elif kind == "spring":
        start, end = date(year, *IPCHUN), _month_end(year, 5)
    else:
        first = {"summer": 6, "autumn": 9}[kind]
        start, end = date(year, first, 1), _month_end(year, first + 2)
    return Period(kind, year, start, end, end + timedelta(days=1), NAMES[kind], f"{year}년 {NAMES[kind]}")


def _season_of(day):
    if day.month == 2:
        return "spring" if (day.month, day.day) >= IPCHUN else "winter"
    return {12: "winter", 1: "winter", 2: "winter", 3: "spring", 4: "spring", 5: "spring",
            6: "summer", 7: "summer", 8: "summer"}.get(day.month, "autumn")


@dataclass
class Recap:
    period: Period
    days: int
    outings: int
    top_places: list = field(default_factory=list)
    new_places: list = field(default_factory=list)
    new_place_count: int = 0
    photo_count: int = 0
    best_day: date | None = None
    best_day_photo: Photo | None = None
    moments: list = field(default_factory=list)
    season_counts: list = field(default_factory=list)
    season_bars: list = field(default_factory=list)  # (계절, 날 수, 가장 많은 계절 대비 %)
    top_season: str | None = None
    next_anniversary: object = None


def _local_range(qs, start, end):
    """created_at(시각)을 한국 날짜 기준 [start, end] 로 거른다."""
    return qs.filter(created_at__date__gte=start, created_at__date__lte=end)


def _photos(couple, start, end):
    """기간에 찍은(찍은 날이 없으면 올린) 사진. 올린 순."""
    photos = photos_between(couple, start, end).select_related("place").order_by("created_at", "pk")
    return [p for p in photos if start <= p.shot_date <= end]


def build(couple, period, today):
    if today < period.opens_on:
        return None
    start, end = period.start, period.end
    days = date_days(couple, start, end)
    if len(days) < MIN_DAYS:
        return None
    recap = Recap(period=period, days=len(days), outings=outings(couple, start, end))

    # 가장 많이 간 곳: (이름, 날짜) 쌍을 한 번씩 센다
    visits = set()
    shared = Event.objects.filter(couple=couple, scope=Event.SHARED).overlapping(start, end)
    for e in shared.only("date", "place"):
        name = e.place.strip()
        if name and start <= e.date <= end:
            visits.add((name, e.date))
    photos = _photos(couple, start, end)
    for p in photos:
        if p.place_id:
            visits.add((p.place.title, p.shot_date))
    counts = Counter(name for name, _ in visits)
    recap.top_places = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:3]

    places = _local_range(Taste.objects.filter(couple=couple, category=Taste.PLACE), start, end).order_by("-created_at", "-pk")
    recap.new_place_count = places.count()
    recap.new_places = list(places[:3])

    recap.photo_count = len(photos)
    if photos:
        per_day = Counter(p.shot_date for p in photos)
        recap.best_day = min(per_day, key=lambda d: (-per_day[d], d))
        cover = DayCover.objects.filter(couple=couple, date=recap.best_day).select_related("photo").first()
        if cover and cover.photo.shot_date == recap.best_day:
            recap.best_day_photo = cover.photo
        else:
            recap.best_day_photo = next(p for p in photos if p.shot_date == recap.best_day)

    moments = _local_range(Taste.objects.filter(couple=couple, category__in=Taste.MOMENT_TAGS), start, end).order_by("-created_at", "-pk")
    by_tag = {}
    for t in moments:
        by_tag.setdefault(t.category, []).append(t)
    recap.moments = [(tag, len(by_tag[tag]), by_tag[tag][0]) for tag in Taste.MOMENT_TAGS if tag in by_tag]

    if period.kind == "year":
        per_season = Counter(_season_of(d) for d in days)
        recap.season_counts = [(NAMES[s], per_season[s]) for s in SEASONS]
        most = max(per_season[s] for s in SEASONS)
        recap.season_bars = [(NAMES[s], per_season[s], round(per_season[s] * 100 / most) if most else 0) for s in SEASONS]
        best = max(SEASONS, key=lambda s: (per_season[s], -SEASONS.index(s)))
        recap.top_season = NAMES[best] if per_season[best] else None

    upcoming, _ = anniversary_services.build(couple, today)
    recap.next_anniversary = upcoming[0] if upcoming else None
    return recap


MIN_YEAR = 2000  # 카메라 시계가 안 맞은 사진(1970년 등) 때문에 결산 목록이 수백 개로 늘지 않게


def _first_year(couple):
    """결산을 찾기 시작할 해: 커플을 만든 해, 가장 이른 일정·찍은 날·올린 날 가운데 가장 이른 해 (2000년 이전은 무시)."""
    years = [timezone.localdate(couple.created_at).year]
    first_event = Event.objects.filter(couple=couple, date__year__gte=MIN_YEAR).aggregate(d=Min("date"))["d"]
    photos = Photo.objects.filter(couple=couple)
    first_taken = photos.filter(taken_on__year__gte=MIN_YEAR).aggregate(d=Min("taken_on"))["d"]
    first_upload = photos.aggregate(d=Min("created_at"))["d"]
    years += [d.year for d in (first_event, first_taken) if d]
    if first_upload:
        years.append(timezone.localdate(first_upload).year)
    return max(MIN_YEAR, min(years))


def _has_enough_days(couple, period):
    return len(date_days(couple, period.start, period.end)) >= MIN_DAYS


def _opened(couple, today):
    """이미 열린 기간 (최근에 열린 순). 첫 해의 1~2월은 전해 겨울이라 그 겨울도 본다."""
    periods = []
    for year in range(_first_year(couple) - 1, today.year + 1):
        for kind in KINDS:
            p = period_for(kind, year)
            if p.opens_on <= today:
                periods.append(p)
    return sorted(periods, key=lambda p: (p.opens_on, p.kind == "year"), reverse=True)


def available(couple, today):
    """열렸고 데이트한 날이 충분한 결산 (최근에 열린 순). 데이트한 날 수만 센다."""
    return [p for p in _opened(couple, today) if _has_enough_days(couple, p)]


def current_card(couple, today):
    """홈 카드: 열린 지 7일이 안 된 결산 가운데 가장 늦게 열린 것. 기간 안이 아니면 DB 를 보지 않는다."""
    candidates = [
        period_for(kind, year)
        for year in (today.year, today.year - 1)
        for kind in KINDS
    ]
    candidates = [p for p in candidates if p.opens_on <= today < p.opens_on + timedelta(days=CARD_DAYS)]
    for p in sorted(candidates, key=lambda p: (p.opens_on, p.kind == "year"), reverse=True):
        if _has_enough_days(couple, p):
            return p
    return None
