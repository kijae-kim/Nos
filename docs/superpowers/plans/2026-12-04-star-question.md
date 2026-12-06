# 별의 질문 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 데이트와 상관없이 커플마다 한 주(또는 2주)에 한 번, 무작위 요일에 홈에 '별의 질문' 카드가 뜬다. 두 사람이 같은 질문에 각자 답하고 함께 열며, 답하지 않아도 문구를 간직해 '우리' › 별의 질문에서 다시 본다.

**Architecture:** 판단은 `couples/starquestion.py` 한 곳에 모은다: 언제 오나(세그먼트·쉬는 주·요일), 어떤 질문(갈래·시기·회차), 함께 열기, 저장, 간직. 질문 80개는 데이터 파일 `couples/star_questions.py`. 저장은 새 모델 `StarNote`. 홈은 다음 날 카드가 없을 때만 별의 카드를 띄운다. 쓰기는 다음 날 질문과 같은 fetch 패턴(`day-card.js`)을 재사용한다.

**Tech Stack:** Django 5.2, 서버 템플릿, 바닐라 JS/CSS. 테스트 `cd web && source ../.venv/bin/activate && python manage.py test couples`.

**Spec:** `docs/superpowers/specs/2026-12-04-date-question-design.md` 의 "## 별의 질문" 절과 "검토하며 정한 것". 문구는 `docs/superpowers/specs/2026-12-04-star-questions-draft.md` (80개).

## Global Constraints

- 화면 문구는 한국어 부드러운 존댓말, 코드 주석도 한국어. 색은 `app.css` 토큰만.
- 테마 문구: 여정 "별이 보낸 질문", 배 "병 속 편지" (`t-journey`/`t-boat`).
- 날짜는 `timezone.localdate()`, 주는 월~일.
- 세그먼트는 **그 주 월요일에 직전 4주(28일)** 의 데이트한 날(`days.date_days`)로 정한다: 주 평균 3일 이상(합 12일 이상) → 자주(2주에 한 번), 1일 이상(합 4일 이상) → 주말(주 한 번), 그 밖 → 가끔(주 한 번, "우리"·"상대" 더 자주). 커플 `created_at` 이 그 월요일보다 28일 안쪽이면 '주말'.
- 습관 조절: 그 월요일 전에 처음 뜬 최근 별의 질문 4개(회차·질문 단위) 중 3개 이상에서 **두 사람 모두** 답(글)도 간직도 없으면 → 2주에 한 번.
- 요일·쉬는 주·질문은 `random.Random(f"{couple.pk}:{키}")` 로 정한다(고정 무작위). 두 사람이 같은 값을 받는다.
- 홈 카드는 한 번에 한 장. 다음 날 카드가 먼저.
- 별의 질문이 그 주 일요일까지 한 번도 못 뜨면 그 주는 넘어간다.
- 카드 수명: **처음 뜬 날(asked_on) 포함 3일**. 함께 열기 기간 끝: 처음 뜬 날부터 4일째.
- `StarNote.text`: null 아직 / "" 건너뜀 / 글 답, 200자까지. 간직은 답과 따로.
- 출처: 원문이 아닌 말은 따옴표 없이 "— 노자에게서". 저작권 끝난 시 원문만 따옴표 안에 그대로 쓰고 「작품」과 시인을 밝힌다.
- `{상대}` 는 상대 닉네임. 뒤 조사 가/이, 를/을 을 받침에 맞춘다 (에게·의·에·곁·덕 은 그대로).
- 상대가 없는 사람에게는 카드를 띄우지 않는다.
- 마이그레이션 `couples.0020_starnote`, Neon 확인 숫자 **59 → 60**.
- `web/accounts/news.py` 맨 위 소식 (id 20자 이하).
- 375px 에서 배·여정 × 라이트·다크 확인.

## Review Focus

1. **두 사람이 다른 날 홈을 연다** — 하늘이 월요일에 받고 바다가 수요일에 처음 열어도 같은 질문(같은 question_id·회차)을 받는다. 상대 행을 먼저 본다. → Task 3 `test_partner_gets_same_question_later`.
2. **주를 넘는 카드** — 일요일에 처음 뜬 카드는 월·화까지 남고, 그동안 새 주의 별의 질문은 기다린다(카드 한 장). 새 주 요일이 그 사이에 지나도 일요일 전에 뜨면 뜬다. → Task 3 `test_card_crossing_week_blocks_new_one`.
3. **80개를 다 돈 뒤** — 같은 질문이 다음 회차로 다시 나와도 이전 행을 덮지 않는다. → Task 3 `test_new_round_after_all_used`.
4. **다음 날 카드와 겹침** — 별의 날에 다음 날 카드가 떠 있으면 별 카드는 만들지 않고, 다음 날 카드가 사라진 뒤 그 주 안에서 뜬다. → Task 5 `test_day_card_first_then_star`.
5. **건너뛴 뒤 엿보기** — 건너뛰면 상대 답이 열리니, 건너뛴 질문에는 다시 쓸 수 없다. 남의 행 pk 로 쓰거나 간직할 수 없다(404). → Task 4 `test_skip_then_write_blocked`, `test_other_users_note_404`.

---

### Task 1: 질문 데이터와 문구 채우기

**Files:**
- Create: `web/couples/star_questions.py`
- Create: `web/couples/test_star_question.py`

**Interfaces:**
- Produces: `QUESTIONS: list[StarQuestion]`, `BY_ID: dict[int, StarQuestion]`, `@dataclass(frozen=True) StarQuestion(id: int, branch: str, period: str, source: str, text: str, quote: str = "", work: str = "")`. branch ∈ {"us","me","partner"}; period ∈ {"", "lt1", "1to3", "3plus"}; source 는 "노자" 같은 이름(출처 줄은 템플릿이 "— {source}에게서", quote 가 있으면 `“{quote}” 「{work}」 {source}`).
- Produces: `fill(text: str, partner_name: str) -> str`.

- [ ] **Step 1: 실패하는 테스트**

```python
class StarDataTests(TestCase):
    def test_eighty_questions_with_draft_counts(self):
        self.assertEqual(len(QUESTIONS), 80)
        self.assertEqual([q.id for q in QUESTIONS], list(range(1, 81)))
        c = Counter(q.branch for q in QUESTIONS)
        self.assertEqual((c["us"], c["me"], c["partner"]), (31, 24, 25))

    def test_poems_keep_original_and_work(self):
        poems = [q for q in QUESTIONS if q.quote]
        self.assertEqual(len(poems), 4)
        self.assertEqual({q.source for q in poems}, {"윤동주", "김소월"})
        self.assertTrue(all(q.work for q in poems))

    def test_fill_particles(self):
        self.assertEqual(fill("{상대}가 웃던 날, {상대}를 보며, {상대}에게", "준호"),
                         "준호가 웃던 날, 준호를 보며, 준호에게")
        self.assertEqual(fill("{상대}가 {상대}를", "하늘님"), "하늘님이 하늘님을")
        self.assertEqual(fill("{상대} 덕분에", "Sam"), "Sam 덕분에")
```

- [ ] **Step 2:** `python manage.py test couples.test_star_question` → ImportError 로 실패.
- [ ] **Step 3:** 초안 표를 **위에서부터 순서대로** 옮겨 id 1~80 을 붙인다. 갈래 우리/나/상대 → us/me/partner, 시기 "1년 미만"/"1~3년"/"3년 이상" → lt1/1to3/3plus. source 는 절 제목의 사람(소크라테스, 플라톤, 공자, 노자, 카네기, 파인만, 알랭 드 보통, 에리히 프롬, 파울로 코엘료, 나태주). 원문 절 네 줄은 quote(따옴표 안, `/` 줄바꿈 기호 그대로)·work(「」 안, 김소월 줄은 "엄마야 누나야")·source(윤동주/김소월)·text(" — " 뒤 던지는 말)로 나눈다. 문구는 한 글자도 고치지 않는다. `fill` 은 `{상대}(가|이|를|을)?` 정규식으로 받침(`dayquestion.subject` 와 같은 판정)을 보고 조사를 고른다.
- [ ] **Step 4:** 테스트 통과 확인.
- [ ] **Step 5:** `git commit -m "feat: 별의 질문 80개 데이터와 상대 이름 채우기"`

### Task 2: StarNote 모델과 '언제 오나'

**Files:**
- Modify: `web/couples/models.py` (DayNote 뒤)
- Create: `web/couples/migrations/0020_starnote.py` (`makemigrations couples -n starnote`)
- Create: `web/couples/starquestion.py`
- Test: `web/couples/test_star_question.py`

**Interfaces:**
- Produces: `StarNote(couple FK related_name="star_notes", user FK related_name="star_notes", question_id PositiveSmallInteger, round PositiveSmallInteger default 1, asked_on DateField, text CharField(200, null, blank), kept bool default False, created_at, updated_at)`; `UniqueConstraint(couple, user, question_id, round, name="uniq_starnote")`; ordering `-asked_on, pk`; properties `answered`, `skipped`, `question` (→ `BY_ID[question_id]`).
- Produces in `starquestion.py`: `segment(couple, monday) -> "often"|"weekend"|"rare"`, `quiet(couple, monday) -> bool` (습관 조절), `star_day(couple, monday) -> date | None` (그 주 별의 날, 쉬는 주면 None). 상수 `LIFE = 3`, `REVEAL_DAYS = 4`.

- [ ] **Step 1: 실패하는 테스트** (`RecapDataMixin` 의 `event` 를 빌려 쓴다. 날짜는 월요일 `M = date(2026, 12, 7)`)

```python
class WhenTests(...):
    def test_segment_by_last_four_weeks(self):         # 직전 28일 데이트 날 12 → often, 4 → weekend, 3 → rare
    def test_new_couple_is_weekend(self):              # created_at 이 M-10일 → 데이트 0일이어도 weekend
    def test_star_day_fixed_and_in_week(self):         # 같은 (couple, M) 은 늘 같은 날, M..M+6 안
    def test_often_skips_every_other_week(self):       # often 커플: 연속 두 주 중 정확히 하나만 None
    def test_quiet_when_three_of_last_four_untouched(self):
        # 최근 4개 질문 중 3개는 두 사람 모두 text in (None, "") 이고 kept=False → quiet True, star_day 2주에 한 번
        # 그중 하나에 한 사람이 kept=True 로 바꾸면 quiet False
```

- [ ] **Step 2:** 실패 확인.
- [ ] **Step 3:** 모델·마이그레이션, 그리고 세 함수. 쉬는 주는 두 주를 한 쌍(`monday.toordinal() // 14`)으로 묶고 `Random(f"{pk}:pair:{쌍}")` 로 그 쌍 안에서 쉴 주를 고른다. 요일은 `Random(f"{pk}:day:{monday}").randrange(7)`. 습관은 `asked_on < monday` 인 행을 (question_id, round) 로 묶어 최근 4묶음을 본다.
- [ ] **Step 4:** 통과 확인, `python manage.py test couples` 전체 통과.
- [ ] **Step 5:** `git commit -m "feat: 별의 질문 모델과 오는 날 정하기"`

### Task 3: 어떤 질문 · 카드 고르기

**Files:** Modify `web/couples/starquestion.py`, Test `web/couples/test_star_question.py`

**Interfaces:**
- Produces: `@dataclass StarCard(note: StarNote, partner_note: StarNote | None, text: str)` (text 는 `fill` 을 마친 던지는 말), property `partner_answered`; `period_of(days_together) -> str`; `choose(couple, monday, seg) -> tuple[int, int]` (question_id, round); `pick_card(couple, user, today) -> StarCard | None`.

`pick_card` 순서:
1. 상대가 없으면 None.
2. 열린 카드: 내 행 중 text null 이고 `asked_on >= today - (LIFE-1)` 인 가장 최근 것 → 그 카드.
3. 이번 주(`monday = _week(today)`)에 내 행(asked_on 이 이번 주)이 이미 있으면 None.
4. `star_day(couple, monday)` 가 None 이거나 today 보다 뒤면 None.
5. 상대가 이번 주에 받은 행이 있으면 그 (question_id, round), 없으면 `choose`.
6. `get_or_create(couple, user, question_id, round, defaults={"asked_on": today})`.

`choose`: 이번 회차 = 커플 행의 최대 round(없으면 1). 커플이 이번 회차에 받은 질문을 뺀 나머지 중 시기가 비었거나 `period_of(days_together)` 와 같은 것이 후보. 후보가 없으면 round+1 로 다시. 시기가 맞는 표시 질문이 후보에 있으면 그것들만 먼저. 갈래는 가중치(가끔 커플: us 2·partner 2·me 1, 그 밖 1·1·1)로 후보가 있는 갈래 중에서 고르고, 그 안에서 질문을 고른다. 모두 `Random(f"{pk}:q:{monday}")`.

- [ ] **Step 1: 실패하는 테스트**

```python
    def test_no_card_before_star_day_and_card_on_it(self)
    def test_card_persists_three_days_then_gone(self)        # asked_on, +1, +2 보이고 +3 None, 행은 text None 그대로
    def test_one_per_week(self)                              # 답한 뒤 같은 주에 새 카드 없음
    def test_missed_week_is_dropped(self)                    # 그 주 내내 홈을 안 열면 다음 주에 지난 주 질문은 안 뜸
    def test_partner_gets_same_question_later(self)          # Review Focus 1
    def test_card_crossing_week_blocks_new_one(self)         # Review Focus 2
    def test_new_round_after_all_used(self)                  # Review Focus 3: 80개 행(round 1)을 만들어 두면 round 2 로 나옴
    def test_period_tag_preferred_and_wrong_period_excluded(self)  # days_together 400 → "1to3" 표시 질문 먼저, "lt1"/"3plus" 는 안 나옴
    def test_rare_couple_leans_on_us_and_partner(self)       # 가끔 커플로 20주 고르면 me 비율이 가장 낮다
    def test_no_partner_no_card(self)
    def test_text_fills_partner_name(self)                   # {상대} 가 있는 질문이면 상대 닉네임이 들어감
```

- [ ] **Step 2–4:** 실패 확인 → 구현 → 통과, 전체 통과.
- [ ] **Step 5:** `git commit -m "feat: 별의 질문 고르기와 홈 카드 판단"`

### Task 4: 답하기 · 건너뛰기 · 간직하기 · 함께 열기

**Files:** Modify `web/couples/starquestion.py`, `web/couples/views.py`, `web/couples/urls.py`; Create `web/templates/couples/_star_note_result.html`; Test 같은 파일.

**Interfaces:**
- Produces: `visible_partner(note: StarNote, today) -> StarNote | None` (같은 couple·question_id·round 의 상대 행이 답했고, 내 text 가 None 이 아니거나 `today - 둘 중 이른 asked_on >= REVEAL_DAYS` 일 때), `save(note, today, text, skip) -> StarNote`, `toggle_keep(note) -> bool`.
- 답하기·건너뛰기는 **열린 카드에서 한 번만**: text 가 null 이고 카드 수명 안일 때. 그 밖(이미 답함·건너뜀·수명 끝)은 ValueError "이미 지나간 질문이에요." 고치기는 하지 않는다. 그래서 건너뛴 뒤 상대 답을 보고 쓰는 길이 없다.
- 글 검사 문구는 다음 날 질문과 같다: "한 줄을 적어 주세요.", "200자까지 쓸 수 있어요."
- 간직은 언제든(수명이 끝난 뒤에도) 내 행에서 켜고 끈다.
- Views: `star_note(request, pk)` (`@login_required @require_POST`, 내 행이 아니면 404, `from=home` 이면 건너뛰기 204·답이면 `_star_note_result.html`, 400 JSON, 그 밖 redirect home), `star_keep(request, pk)` (JSON `{"kept": bool}`; `next` 가 있으면 그 주소로 redirect — 목록 화면의 JS 없는 폼용).
- URLs: `star-note/<int:pk>/` name `star_note`, `star-keep/<int:pk>/` name `star_keep`.

- [ ] **Step 1: 실패하는 테스트**

```python
    def test_answer_then_result_shows_partner_if_answered(self)
    def test_skip_returns_204_and_card_gone(self)
    def test_skip_then_write_blocked(self)               # Review Focus 5
    def test_other_users_note_404(self)                  # star_note, star_keep 모두
    def test_keep_toggles_and_does_not_close_card(self)  # 간직 후에도 pick_card 는 그 카드
    def test_keep_only_is_not_counted_as_untouched(self) # quiet() 판단에서 kept 는 손댄 것으로 친다
    def test_reveal_on_day_four(self)
    def test_bad_text_400(self)                          # 빈 글, 201자
```

- [ ] **Step 2–4:** 실패 확인 → 구현 → 통과, 전체 통과.
- [ ] **Step 5:** `git commit -m "feat: 별의 질문 답하기와 간직하기"`

### Task 5: 홈 카드 화면

**Files:** Create `web/templates/couples/_star_card.html`; Modify `web/couples/views.py` (home), `web/templates/couples/home.html`, `web/templates/_icons.html` (`#i-star`, `#i-star-fill`), `web/static/js/day-card.js`, `web/static/css/app.css`; Test 같은 파일.

- home: `day_card = dayquestion.pick_card(...)`, `star_card = None if day_card else starquestion.pick_card(...)`. 템플릿은 다음 날 카드 다음 자리에 `{% if star_card %}{% include %}`.
- 카드 모양(설계 그림 그대로): 머리 `✦ 별이 보낸 질문`(여정) / `병 속 편지`(배), 던지는 말, 출처 줄(quote 면 `“…” 「작품」 시인` 을 위에 따로, 아니면 끝에 `— 노자에게서`), 입력 칸(placeholder "한 단어도 괜찮아요"), 상대가 남겼으면 "{상대|subject} 남겼어요. 쓰면 함께 열려요.", 버튼 `☆ 간직하기`(별 아이콘, 간직하면 채운 별·"간직했어요", `aria-pressed`) · 건너뛰기 · 남기기.
- JS: `day-card.js` 를 `[data-day-card]` 여러 개(`querySelectorAll`)에 걸게 바꾸고, `[data-keep]` 버튼은 submit 을 막고 `star_keep` 에 fetch 후 `aria-pressed`·글자만 바꾼다.
- CSS: `.star-card` 는 `.day-card` 를 이어 쓰고 머리만 더한다. 여정에서 별 아이콘이 한 번 반짝이며 커지는 짧은 애니메이션(`prefers-reduced-motion` 이면 끔). 토큰만.

- [ ] **Step 1: 실패하는 테스트**

```python
    def test_home_shows_star_card_on_star_day(self)          # "별이 보낸 질문", "병 속 편지", 출처 "에게서" 또는 「
    def test_day_card_first_then_star(self)                  # Review Focus 4: 다음 날 카드가 있는 날엔 별 행도 안 생김, 그 카드를 답한 뒤 홈에 별 카드
    def test_home_hint_when_partner_answered(self)
```

- [ ] **Step 2–4:** 실패 확인 → 구현 → 통과, 전체 통과.
- [ ] **Step 5:** 브라우저 375px 에서 네 조합, 간직·건너뛰기·남기기 동작, 콘솔 오류 없음 확인 (로컬 데이터로 별의 날을 오늘로 맞추려면 셸에서 행을 직접 만든다).
- [ ] **Step 6:** `git commit -m "feat: 홈 별의 질문 카드"`

### Task 6: '우리' › 별의 질문 목록 · 소식 · MEMO

**Files:** Create `web/templates/couples/stars.html`; Modify `web/couples/views.py` (`star_list`), `web/couples/urls.py` (`stars/` name `stars`), `web/templates/couples/us.html` (결산 아래 줄: 아이콘 `#i-star`, "별의 질문", "지난 질문과 우리가 모은 문장"), `web/accounts/news.py`, `MEMO.md`, `web/static/css/app.css`; Test 같은 파일.

- `star_list`: 커플 행을 (question_id, round) 로 묶어 처음 뜬 날 최근순. 위에 **"우리가 모은 문장"**(둘 중 하나라도 kept 인 질문: 문구 + 간직한 사람 이름), 아래에 **지난 질문**(문구, 날짜, 내 답, 상대 답은 `visible_partner` 규칙으로만, 아니면 "아직 열리지 않았어요"). 각 줄에 간직 토글(내 행이 있을 때만, JS 없이도 되는 폼 + `next`).
- 빈 목록: "아직 받은 별의 질문이 없어요. 가끔, 예고 없이 찾아와요."
- 소식: id `"2026-12-star"`, 제목 "가끔, 별의 질문이 찾아와요", 항목 2~3개(언제 오는지, 간직하기, 우리 › 별의 질문).
- MEMO: 별의 질문 체크, Neon 확인 숫자 60.

- [ ] **Step 1: 실패하는 테스트**

```python
    def test_us_links_to_stars(self)
    def test_list_shows_kept_with_keeper_name(self)
    def test_list_hides_unrevealed_partner_answer(self)
    def test_list_keep_form_without_js_redirects_back(self)
    def test_other_couple_rows_not_listed(self)
```

- [ ] **Step 2–4:** 실패 확인 → 구현 → 통과, 전체 통과.
- [ ] **Step 5:** 브라우저 375px 확인.
- [ ] **Step 6:** `git commit -m "feat: 별의 질문 목록, 업데이트 소식과 MEMO"`
