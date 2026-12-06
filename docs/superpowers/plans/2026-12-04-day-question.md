# 다음 날 질문 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 데이트한 날 1~3일 뒤 홈에 질문 카드 하나를 띄워 두 사람이 한 줄씩 남기고 함께 열어 보게 하고, 캘린더 날짜 팝업에서도 그날의 한 줄을 보고 쓰게 한다.

**Architecture:** 판단은 `couples/dayquestion.py` 한 곳에 모은다 (어떤 날을 물을지, 문구, 함께 열기, 저장). 데이트한 날은 결산이 쓰는 `couples/days.py` 를 그대로 쓴다. 저장은 새 모델 `DayNote` 하나, 화면은 홈 카드 조각과 날짜 팝업 한 구역이고, 둘 다 같은 POST 주소 `day_note` 로 쓴다.

**Tech Stack:** Django 5.2, 서버 템플릿, 바닐라 JS/CSS. 테스트는 Django TestCase (`cd web && source ../.venv/bin/activate && python manage.py test couples`).

**Spec:** `docs/superpowers/specs/2026-12-04-date-question-design.md` 의 "## 다음 날 질문" 절 (2초 영상 줄은 이번 범위 밖).

## Global Constraints

- 화면 문구는 한국어 부드러운 존댓말, 코드 주석도 한국어.
- 색은 `app.css` 토큰만 쓴다 (`--primary`, `--surface`, `--muted` …). 새 rgba·#fff 리터럴 금지.
- 테마별 문구가 필요하면 `<span class="t-boat">…</span><span class="t-journey">…</span>`.
- 날짜는 한국 시간 `timezone.localdate()`. 주는 월~일.
- 카드 기간: 데이트한 날로부터 1~3일 (화요일 데이트 → 수·목·금). 4일째부터 함께 열기.
- 한 주 두 날짜까지 (앱이 먼저 물은 날짜, 질문 날짜가 속한 주로 센다). 캘린더에서 직접 쓴 것은 세지 않는다.
- `DayNote.text`: null = 물었지만 답 없음, "" = 건너뜀, 글 = 답. 200자까지. (couple, date, user) 하나.
- 상대가 없는 사람(연결 전)에게는 카드를 띄우지 않는다.
- 모델 변경 → 마이그레이션 `couples.0019_daynote`, Neon 확인 숫자 **58 → 59**.
- 새 기능 배포 → `web/accounts/news.py` 맨 위에 소식.
- 화면을 바꾸면 375px 에서 배·여정 × 라이트·다크 네 조합 확인.

## Review Focus

1. **주 경계** — 일요일 데이트와 다음 월요일 데이트는 다른 주로 센다. 같은 주에 이미 두 날짜를 물었어도, 이미 물은 날짜(상대에게 먼저 뜬 날)는 나에게도 뜬다. → Task 2 `test_week_cap_*`.
2. **아직 끝나지 않은 여행** — 끝나는 날이 오늘 이후인 여러 날 공통 일정의 날들은 하나도 묻지 않는다. 여행 중간 날에 찍은 사진도 끝나는 날의 '사진 있음'으로 센다. → Task 2 `test_trip_*`.
3. **함께 열기 전 새어 나가기** — 2~3일째에 아직 안 쓴 사람이 캘린더 팝업이나 홈 결과로 상대 답을 보면 안 된다. → Task 3 `test_visible_*`, Task 5 `test_popup_hides_partner_before_reveal`.
4. **홈을 두 번 빨리 열기** — 행 만들기가 겹쳐도 IntegrityError 없이 행 하나. → Task 2 `test_pick_twice_same_row` (`get_or_create`).
5. **잘못된 쓰기** — 미래·오늘 날짜, 공백뿐인 답, 201자, 남의 커플 날짜(요청자 커플로만 저장되니 남의 행을 못 건드림). → Task 3 `test_post_*`.

---

## File Structure

- Modify `web/couples/models.py` — `DayNote` 모델 (Task 1)
- Create `web/couples/migrations/0019_daynote.py` (Task 1, `makemigrations` 로 만든다)
- Create `web/couples/dayquestion.py` — 문구·고르기·함께 열기·저장 (Task 1~3)
- Modify `web/couples/views.py` — `home` 에 `day_card`, 새 `day_note` 뷰, `day_popup` 에 한 줄 구역 (Task 3~5)
- Modify `web/couples/urls.py` — `day-note/<str:day>/` (Task 3)
- Create `web/templates/couples/_day_card.html` — 홈 질문 카드 (Task 4)
- Create `web/templates/couples/_day_note_result.html` — 남긴 뒤 결과 카드 (Task 4)
- Create `web/templates/couples/_day_notes.html` — 팝업 안 한 줄 구역 (Task 5)
- Modify `web/templates/couples/home.html`, `_day_popup.html` (Task 4, 5)
- Create `web/static/js/day-card.js` — 홈 카드 fetch (Task 4)
- Modify `web/static/js/calendar-popup.js` — 한 줄 폼 (Task 5)
- Modify `web/static/css/app.css` — 맨 끝에 `.day-card`, `.day-notes` 묶음 (Task 4, 5)
- Create `web/couples/test_day_question.py` (Task 1~5)
- Modify `web/accounts/news.py`, `MEMO.md` (Task 6)

---

### Task 1: DayNote 모델과 질문 문구

**Files:**
- Modify: `web/couples/models.py` (Event 뒤)
- Create: `web/couples/migrations/0019_daynote.py`
- Create: `web/couples/dayquestion.py`
- Test: `web/couples/test_day_question.py`

**Interfaces:**
- Produces:
  - `DayNote(couple FK Couple related_name="day_notes", date DateField, user FK accounts.User related_name="day_notes", question CharField(200), text CharField(200, null=True, blank=True), asked BooleanField(default=False), created_at auto_now_add, updated_at auto_now)`, `Meta: constraints=[UniqueConstraint(fields=["couple","date","user"], name="uniq_daynote")]`, `ordering=["date","created_at"]`. 프로퍼티 `answered` (text 가 비어 있지 않은 글), `skipped` (text == "").
  - `dayquestion.QUESTIONS: list[str]` — 8개, 큰·작은 번갈아 (아래 그대로).
  - `dayquestion.subject(name: str) -> str` — "준호" → "준호가", "하늘" → "하늘이"(받침 있으면 "이"), 한글이 아닌 끝 글자는 "가".
  - `dayquestion.when_word(day: date, today: date, trip: bool) -> str` — trip 이면 "이번", 1일 전 "어제", 2일 전 "그저께", 그 밖 "지난 ○요일" (월화수목금토일).
  - `dayquestion.question_for(day: date, lead: str) -> str` — `f"{lead} {QUESTIONS[day.toordinal() % 8]}"`. 날짜만으로 고르니 두 사람이 같은 질문을 받는다.
  - `dayquestion.lead(when: str, place: str) -> str` — 장소가 있으면 `f"{when} {place}에서"`, 없으면 `when`. 캘린더에서 직접 쓸 때 when 은 "그날".

질문 8개 (이 순서 그대로, 짝수 칸 큰 질문 · 홀수 칸 작은 질문):

```python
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
```

- [ ] **Step 1: 실패하는 테스트 쓰기** — `DayQuestionMixin` (test_recap 의 `RecapDataMixin` 과 같은 모양: 커플 `self.couple`, `self.a`(하늘), `self.b`(바다), 다른 커플 `self.other`·`self.c`, 도우미 `event(day, end=None, scope=SHARED, place="", title="일정")`, `photo(day)` = `taken_on=day` 사진) 과 `WordingTests`:
  - `test_subject_josa`: `subject("준호") == "준호가"`, `subject("하늘") == "하늘이"`, `subject("Kim") == "Kim가"`.
  - `test_when_word`: today=2026-12-04(금) 기준 12-03 → "어제", 12-02 → "그저께", 12-01 → "지난 화요일", trip=True → "이번".
  - `test_lead`: `lead("어제", "성수") == "어제 성수에서"`, `lead("어제", "") == "어제"`.
  - `test_same_question_for_date`: `question_for(d, "어제")` 가 같은 날짜에 늘 같고, 이웃한 두 날짜는 서로 다르다 (`QUESTIONS` 8개).
  - `test_daynote_unique`: 같은 (couple, date, user) 두 번째 `create` 는 `IntegrityError` (`transaction.atomic()` 안에서).
- [ ] **Step 2: 실패 확인** — `python manage.py test couples.test_day_question` → ImportError (`dayquestion` 없음).
- [ ] **Step 3: 모델·문구 구현** — 위 Interfaces 대로. 받침 판별은 `(ord(ch) - 0xAC00) % 28 != 0` (가~힣 범위일 때만). 그다음 `python manage.py makemigrations couples --name daynote` → `0019_daynote.py`.
- [ ] **Step 4: 통과 확인** — 같은 명령 → OK. `python manage.py makemigrations --check --dry-run` → No changes.
- [ ] **Step 5: 커밋**

```bash
git add web/couples/models.py web/couples/migrations/0019_daynote.py web/couples/dayquestion.py web/couples/test_day_question.py
git commit -m "feat: 그날 한 줄 저장 모델과 질문 문구"
```

---

### Task 2: 어떤 날을 물을지 고르기

**Files:**
- Modify: `web/couples/dayquestion.py`
- Test: `web/couples/test_day_question.py`

**Interfaces:**
- Consumes: `days.date_days(couple, start, end)`, `days.photos_between(couple, start, end)`, `Event.objects.filter(...).overlapping(start, end)`, Task 1 의 문구 함수와 `DayNote`.
- Produces:
  - `WINDOW = 3`, `WEEK_CAP = 2`.
  - `outing_spans(couple, start, end) -> dict[date, tuple[date, date]]` — [start, end] 안의 '물을 날' → 그 나들이의 (첫날, 끝날). 하루짜리는 (d, d). 여러 날 공통 일정은 끝나는 날 하나만 키가 되고, 끝나는 날이 `end` 보다 뒤면(아직 진행 중이거나 기간 밖) 그 일정의 날은 하나도 넣지 않는다. 여행 날과 겹친 사진만 있는 날도 여행에 흡수된다.
  - `@dataclass Card: day: date, question: str, note: DayNote, partner_note: DayNote | None` — `partner_answered` 프로퍼티 (상대 행이 있고 `answered`).
  - `pick_card(couple, user, today) -> Card | None`.

`pick_card` 규칙 (스펙 순서 그대로):
1. 상대가 없으면 None.
2. 이미 뜬 카드 이어 보기: 내 행 중 `asked=True, text__isnull=True, date__range=(today-3, today-1)` 가 있으면 가장 최근 것으로 Card (행은 새로 만들지 않는다).
3. 새 후보: `outing_spans(couple, today-3, today-1)` 의 날 중 나에게 어떤 행도 없는 날 (캘린더에서 직접 쓴 날도 다시 묻지 않는다).
4. 한 주 두 번: 후보 날짜의 주(월~일)에 이 커플의 `asked=True` 행 날짜(서로 다른 날짜)가 이미 2개 이상이고 후보가 그 안에 없으면 뺀다.
5. 순서: 나들이 기간(첫날~끝날)에 찍은 사진이 있는 날 먼저, 같으면 최근 날. 첫 번째 하나.
6. 문구: 장소는 그 나들이 기간에 걸친 첫 공통 일정(`date`, `start_time` nulls first, `pk` 순)의 `place`, 없으면 `title`. trip = 첫날 != 끝날. `question = question_for(day, lead(when_word(day, today, trip), place))`. 상대에게 이미 행이 있으면 상대 행의 `question` 을 그대로 쓴다 (두 사람이 같은 문구).
7. `DayNote.objects.get_or_create(couple, date=day, user, defaults={question, asked=True})`.

- [ ] **Step 1: 실패하는 테스트 쓰기** — `PickTests(DayQuestionMixin, TestCase)`, today = 2026-12-04(금):
  - `test_yesterday_shared_event_asks`: 12-03 공통 일정 place="성수" → `card.question == "어제 성수에서 " + QUESTIONS[date(2026,12,3).toordinal() % 8]`, 행 하나 `asked=True, text=None`.
  - `test_title_when_no_place` / `test_no_place_word`: place 없으면 title 을 쓰고, 사진만 있는 날은 "어제 …" (장소 말 없음).
  - `test_personal_only_not_asked`: 개인 일정만 → None.
  - `test_outside_window`: 12-04(오늘)·11-30(4일 전) 일정 → None.
  - `test_photo_day_first`: 12-03 일정만, 12-01 일정+사진 → 12-01.
  - `test_recent_when_equal`: 12-01·12-03 둘 다 일정만 → 12-03.
  - `test_never_reask_after_skip`: 12-03 행 text="" → None (12-03 에 다른 후보 없음).
  - `test_calendar_note_not_asked_again`: 12-03 에 `asked=False` 답 행 → None.
  - `test_card_persists_until_answered`: 첫 호출로 12-03 카드, 다음 날(today=12-05) 다시 부르면 같은 행, 행 수 1.
  - `test_pick_twice_same_row`: 같은 today 로 두 번 → 행 하나.
  - `test_partner_shares_question`: b 행이 먼저 생기고 a 가 부르면 a.question == b.question.
  - `test_week_cap_blocks_third_date`: 주 11-30~12-06. b 에게 `asked=True` 행 11-30, 12-01 이 이미 있음(질문 날짜 2개). 12-03 일정 → a 에게 None. 같은 상황에서 12-01 일정은 a 에게 뜬다 (`test_week_cap_allows_already_asked_date`).
  - `test_week_cap_counts_date_week`: today=12-01(화), 11-29(일) 일정, 그 주(11-23~29)에 이미 두 날짜 → None. 같은 상황에서 11-30(월) 일정은 뜬다.
  - `test_trip_asked_on_end_day`: 공통 일정 12-01~12-03 place="제주" → 12-03, 문구가 "이번 제주에서 "로 시작.
  - `test_trip_in_progress_not_asked`: 공통 일정 12-01~12-05 → None (12-01·12-02·12-03 모두 안 묻는다).
  - `test_trip_photo_counts_for_end_day`: 여행 11-30~12-02 + 12-01 사진, 12-03 일정만 → 12-02 가 먼저.
  - `test_no_partner`: 상대 없는 사용자 → None.
  - `test_other_couple_isolated`: 다른 커플 일정·행은 영향 없음 (c 의 12-03 일정 → a 는 None; c 의 행은 cap 에 세지 않음).
- [ ] **Step 2: 실패 확인** — `python manage.py test couples.test_day_question.PickTests` → AttributeError (`pick_card` 없음).
- [ ] **Step 3: 구현** — 위 규칙대로. 사진 있음은 `photos_between(couple, today-3-기간여유, today-1)` 한 번으로 가져와 `shot_date` 로 각 나들이 기간에 넣는다 (여행 첫날이 창보다 앞일 수 있으니 시작점은 후보 나들이 첫날 중 가장 이른 날). 쿼리 수는 창 밖 날짜에 비례하지 않게.
- [ ] **Step 4: 통과 확인** — 같은 명령 → OK.
- [ ] **Step 5: 커밋**

```bash
git add web/couples/dayquestion.py web/couples/test_day_question.py
git commit -m "feat: 다음 날 질문으로 물을 날 고르기"
```

---

### Task 3: 함께 열기와 쓰기 주소

**Files:**
- Modify: `web/couples/dayquestion.py`, `web/couples/views.py`, `web/couples/urls.py`
- Test: `web/couples/test_day_question.py`

**Interfaces:**
- Consumes: Task 1~2.
- Produces:
  - `REVEAL_DAYS = 4`.
  - `visible_notes(couple, user, day, today) -> list[DayNote]` — 내 행(있으면, 답·건너뜀 모두)은 늘 포함, 상대 행은 `answered` 이고 (내 행이 답했거나 건너뛰었거나, `(today - day).days >= 4`) 일 때만. 답 없는 행(null)은 상대 것이면 빼고, 화면에서는 `answered` 만 글로 보인다.
  - `save_note(couple, user, day, today, text: str | None, skip: bool) -> DayNote` — 행이 없으면 `asked=False`, question = 상대 행 question 또는 `question_for(day, lead("그날", place))` 로 만든다. skip 은 `asked=True` 이고 text null 인 행에서만 (그 밖에는 ValueError). 답은 strip 후 1~200자 (아니면 ValueError). 이미 답한 행은 고친다.
  - URL `path("day-note/<str:day>/", views.day_note, name="day_note")` — POST 전용(`require_POST`, `login_required`). 필드 `text`, `skip`("1"이면 건너뛰기), `from`("home" | "calendar").
    - 날짜가 잘못됐거나 `day >= today` → 400.
    - `ValueError` → 400 + `{"ok": false, "error": "한 줄을 적어 주세요."}` 또는 "200자까지 쓸 수 있어요."
    - from=home: 건너뛰기면 `204`, 답이면 `_day_note_result.html` 조각 HTML (200).
    - from=calendar: `{"ok": true, "popup": reverse("day_popup", args=[day])}`.
    - 그 밖(JS 없음): `redirect("home")`.

- [ ] **Step 1: 실패하는 테스트 쓰기** — `RevealTests`, `DayNotePostTests` (Task 4 의 결과 조각이 아직 없으니 from=home 답 테스트는 상태 코드와 저장만 본다; 조각 내용은 Task 4):
  - `test_visible_only_mine_before_answer`: day=12-03, today=12-04, b 답함, a 행 null → 결과는 `[a 행]` 하나 (b 행 없음).
  - `test_visible_both_after_my_answer`, `test_visible_after_my_skip`: a 답/건너뜀 → b 행 포함.
  - `test_visible_day4_for_everyone`: today=12-07 (12-03 로부터 4일째), a 행 없음 → b 행 포함. today=12-06 → 빠짐.
  - `test_save_creates_calendar_note`: 행 없을 때 save → `asked=False`, question 이 "그날 "로 시작.
  - `test_save_reuses_partner_question`.
  - `test_skip_only_on_asked_open_row`: 답한 행에 skip → ValueError.
  - `test_edit_own_answer`: 두 번 save → 행 하나, 글 바뀜.
  - `test_post_answer_home`: a 로그인, 12-03 asked 행, POST text="회전초밥" from=home → 200, 행 text 저장.
  - `test_post_skip_home`: skip=1 → 204, text == "".
  - `test_post_calendar_json`: from=calendar → JSON `ok` true, `popup` 주소.
  - `test_post_rejects_today_and_future`: day=today, day=today+1 → 400, 행 없음.
  - `test_post_rejects_blank_and_long`: "   " → 400, "가"*201 → 400.
  - `test_post_bad_date`: "2026-13-01" → 400 (404 아님).
  - `test_post_get_not_allowed`: GET → 405.
  - `test_post_other_couple_untouched`: c 로그인해 같은 날짜로 POST → c 커플 행만 생기고 a·b 행 그대로.
- [ ] **Step 2: 실패 확인** — `python manage.py test couples.test_day_question.RevealTests couples.test_day_question.DayNotePostTests` → 실패 (`visible_notes` 없음, URL 없음).
- [ ] **Step 3: 구현** — 위 Interfaces 대로. 뷰는 판단 없이 `save_note` 를 부르고 응답만 고른다.
- [ ] **Step 4: 통과 확인** — 같은 명령 → OK (from=home 답 테스트가 템플릿 없음으로 실패하면 Task 4 Step 3 의 `_day_note_result.html` 을 빈 껍데기로 먼저 만든다 — Ruling 으로 적는다).
- [ ] **Step 5: 커밋**

```bash
git add web/couples/dayquestion.py web/couples/views.py web/couples/urls.py web/couples/test_day_question.py
git commit -m "feat: 그날 한 줄 쓰기와 함께 열기 규칙"
```

---

### Task 4: 홈 질문 카드

**Files:**
- Create: `web/templates/couples/_day_card.html`, `web/templates/couples/_day_note_result.html`, `web/static/js/day-card.js`
- Modify: `web/couples/views.py` (`home` 맥락), `web/templates/couples/home.html`, `web/static/css/app.css`
- Test: `web/couples/test_day_question.py`

**Interfaces:**
- Consumes: `pick_card`, `Card`, `visible_notes`, URL `day_note`, `subject`.
- Produces: `home` 맥락 `"day_card": dayquestion.pick_card(couple, user, today)`. 홈 템플릿에서 `recap_card` 바로 위에 `{% if day_card %}{% include "couples/_day_card.html" %}{% endif %}`.

카드 모양 (스펙 그림 그대로, 영상 줄 없이):

```
┌─────────────────────────────────┐
│ 어제 성수에서 제일 웃겼던 일은?   │   <h2> card.question
│ [ 한 단어도 괜찮아요        ]    │   input name=text maxlength=200 placeholder 그대로
│ 바다가 남겼어요. 쓰면 함께 열려요. │   card.partner_answered 일 때만, {{ partner|subject }}
│              건너뛰기   남기기  │   button name=skip value=1 / submit
└─────────────────────────────────┘
```

- `<form class="day-card card" method="post" action="{% url 'day_note' card.day|date:'Y-m-d' %}" data-day-card>` + `{% csrf_token %}` + hidden `from=home`. JS 없이도 POST → 홈으로 돌아온다.
- 결과 조각 `_day_note_result.html` (맥락 `note`, `partner_note`, `partner`): 상대 답이 열렸으면 두 답을 나란히(이름 + 글), 아니면 "남겼어요. {{ partner.display_name|subject }} 쓰면 함께 열려요." `subject` 는 템플릿 필터로도 쓰니 사람 이름 필터가 모인 `accounts/templatetags/people.py` 에 `subject` 필터를 더한다 (`{% load people %}`, 구현은 `dayquestion.subject` 를 부른다).
- `day-card.js`: `[data-day-card]` 제출을 가로채 `fetch(form.action, {method:"POST", body:new FormData(form, submitter), credentials:"same-origin"})`. 204 → 카드 지우기. 200 → 카드 자리에 받은 HTML. 400 → 카드 안에 JSON `error` 를 `<p class="error">` 로. 그 밖 → `alert("저장하지 못했어요. 잠시 뒤 다시 해 볼까요?")` (calendar-popup.js 와 같은 문구). `home.html` 에 `{% block extra_body %}<script src="{% static 'js/day-card.js' %}" defer></script>{% endblock %}` (home 은 아직 extra_body 를 쓰지 않는다).
- CSS: `app.css` 맨 끝 `/* ---------- 다음 날 질문 ---------- */` 묶음. 카드는 기존 `.card` 를 쓰고 질문은 `--text`, 안내는 `--muted`, 버튼은 기존 `.btn primary` · `.link-btn`.

- [ ] **Step 1: 실패하는 테스트 쓰기** — `HomeCardTests` (`couples.views.timezone.localdate` 를 2026-12-04 로 patch, test_recap 의 RecapViewTests 와 같은 방식):
  - `test_home_shows_card`: 12-03 공통 일정 place="성수" → 응답에 "어제 성수에서", `data-day-card`, "건너뛰기".
  - `test_home_partner_left_line`: b 답함 → "바다가 남겼어요. 쓰면 함께 열려요." (바다 받침 없음 → "가").
  - `test_home_no_card_without_date`: 일정 없음 → `data-day-card` 없음.
  - `test_result_fragment_waiting`: a 답, b 아직 → 결과에 "남겼어요. 바다가 쓰면 함께 열려요."
  - `test_result_fragment_both`: b 이미 답 → 결과에 b 의 글과 a 의 글 둘 다.
  - `test_result_gone_next_load`: a 답한 뒤 홈 GET → `data-day-card` 없음, 결과 문구 없음.
- [ ] **Step 2: 실패 확인** — `python manage.py test couples.test_day_question.HomeCardTests` → 실패.
- [ ] **Step 3: 구현** — 위대로.
- [ ] **Step 4: 통과 확인** — 같은 명령 → OK. 그다음 전체 `python manage.py test` → 507 + 새 테스트 모두 OK.
- [ ] **Step 5: 브라우저 확인** — 미리보기 서버 "nos", 데모 계정(로그인 값은 `seed_demo` 에 있다, 채팅에 쓰지 않는다)에 shell 로 어제 공통 일정을 만들고 375px 에서: 카드가 뜬다 → 남기기 → 결과로 바뀐다 → 새로고침하면 없다. 다른 날로 건너뛰기 → 바로 사라진다. 배·여정 × 라이트·다크 네 조합 스크린샷, 콘솔 오류 없음.
- [ ] **Step 6: 커밋**

```bash
git add web/templates/couples/_day_card.html web/templates/couples/_day_note_result.html web/static/js/day-card.js web/couples/views.py web/templates/couples/home.html web/static/css/app.css web/couples/test_day_question.py web/accounts/templatetags/people.py
git commit -m "feat: 홈 다음 날 질문 카드"
```

---

### Task 5: 캘린더 날짜 팝업의 한 줄

**Files:**
- Create: `web/templates/couples/_day_notes.html`
- Modify: `web/couples/views.py` (`day_popup`), `web/templates/couples/_day_popup.html`, `web/static/js/calendar-popup.js`, `web/static/css/app.css`
- Test: `web/couples/test_day_question.py`

**Interfaces:**
- Consumes: `visible_notes`, `save_note`(URL `day_note` from=calendar), `DayNote`.
- Produces: `day_popup` 맥락에 `"notes": visible_notes(...)`, `"note_question"`, `"my_note"`, `"can_write": the_day < today`. 일정 목록 바로 아래, 빠른 추가 폼 위에 `{% include "couples/_day_notes.html" %}`.

구역 내용:
- 질문: 행이 하나라도 있으면 그 행의 `question`, 없으면 그리지 않는다 (쓰기 칸만).
- 열린 답: `notes` 중 `answered` 인 것을 이름과 함께. 상대 답이 아직 닫혀 있고 상대 행이 `answered` 이면 "{{ partner|subject }} 남겼어요. 쓰면 함께 열려요." (홈과 같은 문구).
- `can_write` 이면 폼 `<form method="post" action="{% url 'day_note' … %}" data-note-form>` + hidden `from=calendar`, 칸 하나(`maxlength=200`, 내 답이 있으면 값으로 채움), 버튼 "남기기" (내 답이 있으면 "고치기"). 내 행이 없으면 구역 제목 "이날 한 줄 남기기".
- 오늘·미래 날짜는 폼 없음.
- `calendar-popup.js` 의 `wire()` 에서 `[data-note-form]` 제출: fetch POST, `ok` 면 `open(d.popup)` 으로 팝업 다시 그리기, 400 이면 JSON `error` 를 폼 안 `<p class="error">` 로, 그 밖 기존 alert. 기존 `[data-popup-form]` 처리와 섞지 않는다.

- [ ] **Step 1: 실패하는 테스트 쓰기** — `PopupNoteTests` (today patch 2026-12-04):
  - `test_popup_past_day_has_write_form`: 11-20 GET → "이날 한 줄 남기기", `data-note-form`.
  - `test_popup_today_no_form`: 12-04 → `data-note-form` 없음.
  - `test_popup_hides_partner_before_reveal`: 12-03, b 답 "비밀", a 없음 → 응답에 "비밀" 없음, "바다가 남겼어요" 있음.
  - `test_popup_shows_both_after_answer`: a·b 답 → 두 글 모두, 버튼 "고치기", 칸 값이 a 의 글.
  - `test_popup_day4_reveal`: 11-30 b 답, a 없음 → "비밀" 보임.
  - `test_calendar_note_not_in_week_cap`: a 가 캘린더로 12-01·12-02 를 씀(asked=False) → 12-03 일정 카드가 b 에게 뜬다.
- [ ] **Step 2: 실패 확인** — `python manage.py test couples.test_day_question.PopupNoteTests` → 실패.
- [ ] **Step 3: 구현** — 위대로.
- [ ] **Step 4: 통과 확인** — 같은 명령 → OK, 전체 `python manage.py test` OK.
- [ ] **Step 5: 브라우저 확인** — 375px 캘린더에서 지난 날짜 팝업: 쓰기 → 팝업이 다시 그려지며 내 답이 보인다 → 고치기. 오늘 팝업에는 폼 없음. 네 조합, 콘솔 오류 없음.
- [ ] **Step 6: 커밋**

```bash
git add web/templates/couples/_day_notes.html web/couples/views.py web/templates/couples/_day_popup.html web/static/js/calendar-popup.js web/static/css/app.css web/couples/test_day_question.py
git commit -m "feat: 캘린더 날짜 팝업에 그날 한 줄"
```

---

### Task 6: 소식과 MEMO

**Files:**
- Modify: `web/accounts/news.py`, `MEMO.md`

- [ ] **Step 1: 소식** — `news.py` 맨 위에 id `"2026-12-day-question"`, 날짜 `"2026. 12. 4."`, 제목 "데이트 다음 날, 한 줄을 남겨요", 본문 두세 줄: 데이트한 뒤 며칠 동안 홈에 질문 하나가 떠요 · 둘 다 쓰면 함께 열려요 · 캘린더 지난 날짜에서도 한 줄을 남길 수 있어요. 기존 항목과 같은 모양(키 이름)으로.
- [ ] **Step 2: MEMO** — "그날 기록" 체크리스트의 다음 날 질문을 완료로, `couples.0019_daynote` → Neon 확인 숫자 **59**, 맥에서 `ENV_FILE=.env.neon python web/manage.py migrate` 가 배포 전에 필요하다고 적는다.
- [ ] **Step 3: 전체 테스트** — `python manage.py test` → 전부 OK. `python manage.py makemigrations --check --dry-run` → No changes.
- [ ] **Step 4: 커밋**

```bash
git add web/accounts/news.py MEMO.md
git commit -m "feat: 다음 날 질문 업데이트 소식과 MEMO 갱신"
```
