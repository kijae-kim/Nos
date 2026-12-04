"""별의 질문: 데이트와 상관없이 커플마다 가끔, 예고 없이 홈에 뜨는 질문 카드.
설계 docs/superpowers/specs/2026-12-04-date-question-design.md "별의 질문". 질문 목록은 couples/star_questions.py.

'고정 무작위'는 random.Random(f"{커플 pk}:{키}") 로 만든다. 두 사람이 같은 값을 받고, 새로 고침해도 바뀌지 않는다.
"""
import random
from dataclasses import dataclass
from datetime import timedelta

from django.db.models import Max

from .days import date_days
from .models import StarNote
from .star_questions import BY_ID, QUESTIONS, fill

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


# ---------- 어떤 질문을 내나 ----------

BRANCH_WEIGHTS = {"rare": {"us": 2, "partner": 2, "me": 1}}  # 가끔 만나는 커플은 우리·상대를 더 자주
EVEN = {"us": 1, "partner": 1, "me": 1}


def period_of(days_together):
    """연애 기간 표시: '' 모름, lt1 1년 미만, 1to3 1~3년, 3plus 3년 이상."""
    if not days_together:
        return ""
    if days_together < 365:
        return "lt1"
    if days_together < 365 * 3:
        return "1to3"
    return "3plus"


def choose(couple, monday, seg):
    """(question_id, round). 이번 회차에 커플이 받지 않은 질문 가운데 시기가 맞는 것.
    시기 표시가 맞는 질문을 먼저 내고, 다른 시기로 표시된 질문은 내지 않는다. 다 돌면 다음 회차."""
    period = period_of(couple.days_together)
    eligible = [q for q in QUESTIONS if q.period in ("", period)]
    rnd = StarNote.objects.filter(couple=couple).aggregate(m=Max("round"))["m"] or 1
    used = set(StarNote.objects.filter(couple=couple, round=rnd).values_list("question_id", flat=True))
    avail = [q for q in eligible if q.id not in used]
    if not avail:
        rnd, avail = rnd + 1, eligible
    pool = [q for q in avail if q.period] or avail
    rng = _rng(couple, f"q:{monday.isoformat()}")
    weights = BRANCH_WEIGHTS.get(seg, EVEN)
    branches = sorted({q.branch for q in pool})
    branch = rng.choices(branches, weights=[weights[b] for b in branches])[0]
    return rng.choice([q for q in pool if q.branch == branch]).id, rnd


@dataclass
class StarCard:
    note: StarNote
    partner_note: StarNote | None
    text: str

    @property
    def question(self):
        return self.note.question

    @property
    def partner_answered(self):
        return bool(self.partner_note and self.partner_note.answered)


def _partner_row(note, partner):
    return StarNote.objects.filter(couple=note.couple_id, user=partner, question_id=note.question_id,
                                   round=note.round).first()


def _card(note, partner):
    return StarCard(note, _partner_row(note, partner), fill(BY_ID[note.question_id].text, partner.display_name))


def pick_card(couple, user, today):
    """홈에 띄울 별의 질문 카드, 없으면 None. 처음 뜨는 카드는 이때 StarNote 행을 만든다.
    다음 날 카드가 떠 있는 날에는 부르지 않는다 (views.home)."""
    partner = user.partner
    if not partner:
        return None
    # 이미 뜬 카드: 답하거나 건너뛸 때까지 처음 뜬 날 포함 3일 동안 보인다 (주를 넘어가도)
    open_note = (StarNote.objects.filter(couple=couple, user=user, text__isnull=True,
                                         asked_on__range=(today - timedelta(days=LIFE - 1), today))
                 .order_by("-asked_on", "-pk").first())
    if open_note:
        return _card(open_note, partner)
    # 상대가 먼저 받은 카드가 아직 놓여 있으면 같은 질문으로 함께 받는다. 처음 뜬 날도 상대 것을 따라
    # 두 사람의 카드 기간과 함께 열기 날이 같아진다 (늦게 연 사람이 열린 답을 보고 쓰지 못하게)
    mine = StarNote.objects.filter(couple=couple, user=user)
    for theirs in (StarNote.objects.filter(couple=couple, user=partner,
                                           asked_on__range=(today - timedelta(days=LIFE - 1), today))
                   .order_by("-asked_on", "-pk")):
        if not mine.filter(question_id=theirs.question_id, round=theirs.round).exists():
            note, _ = StarNote.objects.get_or_create(couple=couple, user=user, question_id=theirs.question_id,
                                                     round=theirs.round, defaults={"asked_on": theirs.asked_on})
            return _card(note, partner) if is_open(note, today) else None
    monday = _week(today)
    sunday = monday + timedelta(days=6)
    if StarNote.objects.filter(couple=couple, asked_on__range=(monday, sunday)).exists():
        return None  # 이번 주 별의 질문은 이미 왔다 (상대 카드가 닫힌 뒤 열었으면 그 주는 넘어간다)
    day = star_day(couple, monday)
    if day is None or day > today:
        return None
    qid, rnd = choose(couple, monday, segment(couple, monday))
    note, _ = StarNote.objects.get_or_create(couple=couple, user=user, question_id=qid, round=rnd,
                                             defaults={"asked_on": today})
    return _card(note, partner)


# ---------- 답하기 · 간직하기 · 함께 열기 ----------

MAX_TEXT = 200


def is_open(note, today):
    """홈 카드가 아직 놓여 있는지: 답·건너뛰기 전이고 처음 뜬 날 포함 3일 안."""
    return note.text is None and 0 <= (today - note.asked_on).days < LIFE


def visible_partner(note, today):
    """함께 열기: 상대 답은 내가 남기거나 건너뛴 뒤, 또는 처음 뜬 날(둘 중 이른 날)부터 4일째에 보인다."""
    partner_note = (StarNote.objects.filter(couple=note.couple_id, question_id=note.question_id, round=note.round)
                    .exclude(user=note.user_id).select_related("user").first())
    if not partner_note or not partner_note.answered:
        return None
    first = min(note.asked_on, partner_note.asked_on)
    if note.text is not None or (today - first).days >= REVEAL_DAYS - 1:
        return partner_note
    return None


def save(note, today, text, skip):
    """열린 카드에서 한 번만 답하거나 건너뛴다. 잘못된 입력은 ValueError(화면에 보일 문구).
    고치기는 없다: 건너뛰면 상대 답이 열리니, 열린 답을 보고 나서 쓰는 길을 막는다."""
    if not is_open(note, today):
        raise ValueError("이미 지나간 질문이에요.")
    if skip:
        note.text = ""
    else:
        text = (text or "").strip()
        if not text:
            raise ValueError("한 줄을 적어 주세요.")
        if len(text) > MAX_TEXT:
            raise ValueError(f"{MAX_TEXT}자까지 쓸 수 있어요.")
        note.text = text
    note.save(update_fields=["text", "updated_at"])
    return note


def toggle_keep(note):
    """간직하기를 켜고 끈다. 답과 상관없이 언제든 (카드 기간이 지나도)."""
    note.kept = not note.kept
    note.save(update_fields=["kept", "updated_at"])
    return note.kept


# ---------- 다시 보기 (우리 › 별의 질문) ----------

@dataclass
class StarEntry:
    question: object
    text: str
    asked_on: object
    mine: StarNote | None
    theirs: StarNote | None  # 열린 상대 답만 (아니면 None)
    waiting: bool  # 상대가 남겼지만 아직 열리지 않음
    keepers: list


def history(couple, user, today):
    """커플이 받은 별의 질문을 (질문, 회차)로 묶어 처음 뜬 날 최근순으로. 상대 답은 함께 열기 규칙대로만 담는다."""
    partner = user.partner
    name = partner.display_name if partner else ""
    groups = {}
    for n in StarNote.objects.filter(couple=couple).select_related("user").order_by("asked_on", "pk"):
        groups.setdefault((n.question_id, n.round), []).append(n)
    entries = []
    for (qid, _), notes in groups.items():
        q = BY_ID.get(qid)
        if q is None:
            continue
        mine = next((n for n in notes if n.user_id == user.pk), None)
        other = next((n for n in notes if n.user_id != user.pk), None)
        first = min(n.asked_on for n in notes)
        opened = (mine is not None and mine.text is not None) or (today - first).days >= REVEAL_DAYS - 1
        shown = other if other and other.answered and opened else None
        entries.append(StarEntry(
            question=q, text=fill(q.text, name), asked_on=first, mine=mine, theirs=shown,
            waiting=bool(other and other.answered and not shown),
            keepers=[n.user for n in notes if n.kept],
        ))
    entries.sort(key=lambda e: e.asked_on, reverse=True)
    return entries
