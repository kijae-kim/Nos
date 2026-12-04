"""다음 날 질문: 데이트한 날 1~3일 뒤 홈에 뜨는 질문 카드와 그날 한 줄.
설계 docs/superpowers/specs/2026-12-04-date-question-design.md "다음 날 질문".
데이트한 날 판단은 결산과 같은 couples/days.py 를 쓴다."""
from dataclasses import dataclass
from datetime import date, timedelta

from django.db.models import F
from django.utils import timezone

from .days import date_days, photos_between
from .models import DayNote, Event

# 짝수 칸 큰 질문, 홀수 칸 작은 질문. 날짜로 골라 두 사람이 같은 질문을 받는다
QUESTIONS = [
    "제일 웃겼던 일은?",
    "한 단어로 남긴다면?",
    "가장 오래 기억하고 싶은 장면은?",
    "누가 먼저 배고프다고 했어요?",
    "다음에 또 하고 싶은 건?",
    "제일 맛있었던 건?",
    "상대가 제일 좋아 보였던 순간은?",
    "들은 말 하나를 남긴다면?",
]
WEEKDAYS = "월화수목금토일"


def subject(name):
    """이름 + 주격 조사. 받침이 있으면 '이', 없거나 한글이 아니면 '가'."""
    if not name:
        return name
    code = ord(name[-1]) - 0xAC00
    batchim = 0 <= code <= 11171 and code % 28 != 0
    return name + ("이" if batchim else "가")


def when_word(day, today, trip):
    if trip:
        return "이번"
    ago = (today - day).days
    if ago == 1:
        return "어제"
    if ago == 2:
        return "그저께"
    return f"지난 {WEEKDAYS[day.weekday()]}요일"


def lead(when, place):
    return f"{when} {place}에서" if place else when


def question_for(day, lead_words):
    return f"{lead_words} {QUESTIONS[day.toordinal() % len(QUESTIONS)]}"


WINDOW = 3  # 데이트한 날로부터 1~3일 동안 카드가 뜬다
WEEK_CAP = 2  # 한 주(월~일)에 앱이 먼저 묻는 날짜 수


def _week(day):
    return day - timedelta(days=day.weekday())


def outing_spans(couple, start, end):
    """[start, end] 안의 '물을 날' → 그 나들이의 (첫날, 끝날).
    여러 날 공통 일정은 끝나는 날 하나로 묻고, 끝나는 날이 end 뒤면(아직 진행 중) 하나도 묻지 않는다."""
    spans = {d: (d, d) for d in date_days(couple, start, end)}
    trips = (Event.objects.filter(couple=couple, scope=Event.SHARED, end_date__gt=F("date"))
             .overlapping(start, end).only("date", "end_date"))
    for e in trips:
        d = max(e.date, start)
        while d <= min(e.end_date, end):
            spans.pop(d, None)
            d += timedelta(days=1)
    for e in trips:
        if e.end_date <= end:
            first = spans.get(e.end_date, (e.date, e.end_date))[0]
            spans[e.end_date] = (min(first, e.date), e.end_date)
    return spans


@dataclass
class Card:
    day: date
    question: str
    note: DayNote
    partner_note: DayNote | None

    @property
    def partner_answered(self):
        return bool(self.partner_note and self.partner_note.answered)


def _partner_note(couple, partner, day):
    return DayNote.objects.filter(couple=couple, user=partner, date=day).first()


def _place_word(couple, first, last):
    e = (Event.objects.filter(couple=couple, scope=Event.SHARED).overlapping(first, last)
         .order_by("date", F("start_time").asc(nulls_first=True), "pk").first())
    if not e:
        return ""
    return e.place or e.title


def pick_card(couple, user, today):
    """홈에 띄울 질문 카드 하나, 없으면 None. 처음 뜨는 카드는 이때 DayNote 행을 만든다."""
    partner = user.partner
    if not partner:
        return None
    start, end = today - timedelta(days=WINDOW), today - timedelta(days=1)
    # 이미 뜬 카드: 답하거나 건너뛸 때까지 기간 안에서 계속 보인다
    open_note = (DayNote.objects.filter(couple=couple, user=user, asked=True, text__isnull=True,
                                        date__range=(start, end)).order_by("-date").first())
    if open_note:
        return Card(open_note.date, open_note.question, open_note, _partner_note(couple, partner, open_note.date))

    spans = outing_spans(couple, start, end)
    mine = set(DayNote.objects.filter(couple=couple, user=user, date__range=(start, end)).values_list("date", flat=True))
    candidates = [d for d in spans if d not in mine]
    # 고르지 않은 날은 지나간다: 마지막 카드가 처음 뜬 날보다 앞선 날은 그때 이미 후보였으니 다시 묻지 않는다
    last = DayNote.objects.filter(couple=couple, user=user, asked=True).order_by("-created_at").first()
    if last:
        shown_on = timezone.localtime(last.created_at).date()
        candidates = [d for d in candidates if d >= shown_on]
    if not candidates:
        return None
    # 한 주 두 번: 질문 날짜가 속한 주에 이미 물은 날짜(누구에게든)가 둘이면 그 주의 다른 날은 묻지 않는다
    asked = set(DayNote.objects.filter(
        couple=couple, asked=True, date__range=(_week(min(candidates)), _week(max(candidates)) + timedelta(days=6)),
    ).values_list("date", flat=True))
    candidates = [d for d in candidates
                  if d in asked or len({a for a in asked if _week(a) == _week(d)}) < WEEK_CAP]
    if not candidates:
        return None
    # 사진이 있는 나들이 먼저, 같으면 최근 날
    shots = {p.shot_date for p in photos_between(couple, min(spans[d][0] for d in candidates), end).only("taken_on", "created_at")}

    def has_photo(d):
        first, last = spans[d]
        return any(first <= s <= last for s in shots)

    day = max(candidates, key=lambda d: (has_photo(d), d))
    first, last = spans[day]
    partner_note = _partner_note(couple, partner, day)
    if partner_note:
        question = partner_note.question
    else:
        question = question_for(day, lead(when_word(day, today, first != last), _place_word(couple, first, last)))
    note, _ = DayNote.objects.get_or_create(
        couple=couple, date=day, user=user, defaults={"question": question, "asked": True},
    )
    return Card(day, note.question, note, partner_note)


REVEAL_DAYS = 4  # 그 날짜로부터 4일째(카드 기간이 끝난 뒤)에는 남긴 답이 누구에게나 열린다
MAX_TEXT = 200


def visible_notes(couple, user, day, today):
    """그날 나에게 보이는 행. 내 행은 늘, 상대 답은 내가 남기거나 건너뛴 뒤 또는 4일째부터."""
    notes = list(DayNote.objects.filter(couple=couple, date=day).select_related("user"))
    mine = next((n for n in notes if n.user_id == user.pk), None)
    opened = (mine is not None and mine.text is not None) or (today - day).days >= REVEAL_DAYS
    return [n for n in notes if n.user_id == user.pk or (opened and n.answered)]


def save_note(couple, user, day, today, text, skip):
    """한 줄 남기기·고치기·건너뛰기. 잘못된 입력은 ValueError(화면에 보일 문구)."""
    note = DayNote.objects.filter(couple=couple, user=user, date=day).first()
    if skip:
        if not note or not note.asked or note.text is not None:
            raise ValueError("건너뛸 수 없어요.")
        note.text = ""
        note.save(update_fields=["text", "updated_at"])
        return note
    text = (text or "").strip()
    if not text:
        raise ValueError("한 줄을 적어 주세요.")
    if len(text) > MAX_TEXT:
        raise ValueError(f"{MAX_TEXT}자까지 쓸 수 있어요.")
    if note is not None and note.skipped and (today - day).days < REVEAL_DAYS:
        # 건너뛰면 상대 답이 열리니, 열린 답을 보고 나서 쓰는 일은 4일째(누구에게나 열릴 때)부터
        raise ValueError("건너뛴 날은 4일째부터 남길 수 있어요.")
    if note is None:
        # 캘린더에서 직접 쓰는 한 줄: 앱이 먼저 묻지 않았으니 asked=False (한 주 두 번 셈에서 빠진다)
        other = DayNote.objects.filter(couple=couple, date=day).exclude(user=user).first()
        question = other.question if other else question_for(day, lead("그날", _place_word(couple, day, day)))
        note, _ = DayNote.objects.get_or_create(couple=couple, user=user, date=day,
                                                defaults={"question": question, "asked": False})
    note.text = text
    note.save(update_fields=["text", "updated_at"])
    return note
