"""별의 질문: 데이트와 상관없이 커플마다 가끔, 예고 없이 홈에 뜨는 질문 카드.
설계 docs/superpowers/specs/2026-12-04-date-question-design.md "별의 질문". 질문 목록은 couples/star_questions.py.

'고정 무작위'는 random.Random(f"{커플 pk}:{키}") 로 만든다. 두 사람이 같은 값을 받고, 새로 고침해도 바뀌지 않는다.
"""
import random
from datetime import timedelta

from .days import date_days
from .models import StarNote

LIFE = 3  # 카드는 처음 뜬 날 포함 3일 동안 홈에 놓인다
REVEAL_DAYS = 4  # 처음 뜬 날부터 4일째에는 남긴 답이 누구에게나 열린다
LOOKBACK = 28  # 세그먼트는 그 주 월요일에 직전 4주로 정한다
OFTEN_DAYS = 12  # 4주 동안 데이트한 날 12일 이상(주 평균 3일) → 자주 만나는 커플
WEEKEND_DAYS = 4  # 4일 이상(주 평균 1일) → 주말 커플, 그 밖 → 가끔 만나는 커플


def _week(day):
    return day - timedelta(days=day.weekday())


def _rng(couple, key):
    return random.Random(f"{couple.pk}:{key}")


def segment(couple, monday):
    """'often'(동거 등, 2주에 한 번) / 'weekend'(주 한 번) / 'rare'(장거리 등, 주 한 번, 우리·상대 더 자주)."""
    start = monday - timedelta(days=LOOKBACK)
    if couple.created_at and couple.created_at.date() > start:
        return "weekend"  # 연결된 지 4주가 안 된 커플
    days = len(date_days(couple, start, monday - timedelta(days=1)))
    if days >= OFTEN_DAYS:
        return "often"
    if days >= WEEKEND_DAYS:
        return "weekend"
    return "rare"


def quiet(couple, monday):
    """그 월요일 전에 뜬 최근 별의 질문 4개 중 3개 이상에서 두 사람 모두 답도 간직도 하지 않았으면 True."""
    groups = {}
    for n in StarNote.objects.filter(couple=couple, asked_on__lt=monday).only("question_id", "round", "asked_on", "text", "kept"):
        g = groups.setdefault((n.question_id, n.round), {"on": n.asked_on, "touched": False})
        g["on"] = max(g["on"], n.asked_on)
        g["touched"] = g["touched"] or n.answered or n.kept
    recent = sorted(groups.values(), key=lambda g: g["on"], reverse=True)[:4]
    return sum(not g["touched"] for g in recent) >= 3


def star_day(couple, monday):
    """그 주에 별의 질문이 오는 날, 쉬는 주면 None. 2주에 한 번이면 두 주를 한 쌍으로 묶어 하나를 쉰다."""
    if segment(couple, monday) == "often" or quiet(couple, monday):
        week = (monday.toordinal() - 1) // 7
        if week % 2 != _rng(couple, f"pair:{week // 2}").randrange(2):
            return None
    return monday + timedelta(days=_rng(couple, f"day:{monday.isoformat()}").randrange(7))
