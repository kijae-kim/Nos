"""별의 질문 테스트 (docs/superpowers/plans/2026-12-04-star-question.md)."""
from collections import Counter

from django.test import TestCase

from .star_questions import BY_ID, QUESTIONS, fill


class StarDataTests(TestCase):
    def test_eighty_questions_with_draft_counts(self):
        self.assertEqual(len(QUESTIONS), 80)
        self.assertEqual([q.id for q in QUESTIONS], list(range(1, 81)))
        self.assertEqual(set(BY_ID), set(range(1, 81)))
        c = Counter(q.branch for q in QUESTIONS)
        self.assertEqual((c["us"], c["me"], c["partner"]), (31, 24, 25))
        self.assertTrue({q.period for q in QUESTIONS} <= {"", "lt1", "1to3", "3plus"})

    def test_poems_keep_original_and_work(self):
        poems = [q for q in QUESTIONS if q.quote]
        self.assertEqual(len(poems), 4)
        self.assertEqual({q.source for q in poems}, {"윤동주", "김소월"})
        self.assertTrue(all(q.work for q in poems))
        self.assertFalse(any("「" in q.text for q in QUESTIONS))

    def test_fill_particles(self):
        self.assertEqual(fill("{상대}가 웃던 날, {상대}를 보며, {상대}에게", "준호"),
                         "준호가 웃던 날, 준호를 보며, 준호에게")
        self.assertEqual(fill("{상대}가 {상대}를", "하늘님"), "하늘님이 하늘님을")
        self.assertEqual(fill("{상대} 덕분에", "Sam"), "Sam 덕분에")


# ---------- Task 2: 언제 오나 ----------
from datetime import date, datetime, timedelta  # noqa: E402

from django.utils import timezone  # noqa: E402

from .test_recap import RecapDataMixin  # noqa: E402

M = date(2026, 12, 7)  # 월요일


def week_index(monday):
    return (monday.toordinal() - 1) // 7


class StarMixin(RecapDataMixin):
    def setUp(self):
        super().setUp()
        self.age(self.couple, 200)
        self.age(self.other, 200)

    def age(self, couple, days):
        tz = timezone.get_current_timezone()
        start = M - timedelta(days=days)
        type(couple).objects.filter(pk=couple.pk).update(created_at=datetime(start.year, start.month, start.day, 12, tzinfo=tz))
        couple.refresh_from_db()

    def dates(self, n, before=M):
        for i in range(n):
            self.event(before - timedelta(days=1 + i * 2))

    def note(self, user, qid, asked_on, text=None, kept=False, rnd=1):
        from .models import StarNote
        return StarNote.objects.create(couple=self.couple, user=user, question_id=qid, round=rnd,
                                       asked_on=asked_on, text=text, kept=kept)


class WhenTests(StarMixin, TestCase):
    def test_segment_by_last_four_weeks(self):
        from .starquestion import segment
        self.dates(3)
        self.assertEqual(segment(self.couple, M), "rare")
        self.event(M - timedelta(days=20))
        self.assertEqual(segment(self.couple, M), "weekend")
        for i in range(8):
            self.event(M - timedelta(days=2 + i * 2))
        self.assertEqual(segment(self.couple, M), "often")
        # 그 주 안(월요일 이후)의 데이트는 세지 않는다
        self.assertEqual(segment(self.other, M), "rare")

    def test_new_couple_is_weekend(self):
        from .starquestion import segment
        self.age(self.couple, 10)
        self.assertEqual(segment(self.couple, M), "weekend")

    def test_star_day_fixed_and_in_week(self):
        from .starquestion import star_day
        for k in range(6):
            monday = M + timedelta(weeks=k)
            d = star_day(self.couple, monday)
            self.assertEqual(d, star_day(self.couple, monday))
            self.assertTrue(monday <= d <= monday + timedelta(days=6))

    def test_often_skips_every_other_week(self):
        from .starquestion import star_day
        self.event(M - timedelta(days=200), end=M + timedelta(days=200))
        start = M if week_index(M) % 2 == 0 else M + timedelta(weeks=1)
        for pair in range(4):
            a = star_day(self.couple, start + timedelta(weeks=pair * 2))
            b = star_day(self.couple, start + timedelta(weeks=pair * 2 + 1))
            self.assertEqual((a is None) + (b is None), 1)

    def test_quiet_when_three_of_last_four_untouched(self):
        from .starquestion import quiet
        for i, qid in enumerate((1, 2, 3, 4)):
            day = M - timedelta(days=7 * (4 - i))
            self.note(self.a, qid, day, text="" if qid == 1 else None)
            self.note(self.b, qid, day, text="답" if qid == 4 else None)
        self.assertTrue(quiet(self.couple, M))
        from .models import StarNote
        StarNote.objects.filter(user=self.a, question_id=2).update(kept=True)
        self.assertFalse(quiet(self.couple, M))

    def test_quiet_couple_gets_star_every_other_week(self):
        from .starquestion import star_day
        self.dates(6)  # 습관이 없으면 주 한 번인 커플
        for i, qid in enumerate((1, 2, 3, 4)):
            day = M - timedelta(days=35 - 7 * i)
            self.note(self.a, qid, day)
            self.note(self.b, qid, day)
        mate = M + timedelta(weeks=1) if week_index(M) % 2 == 0 else M - timedelta(weeks=1)
        self.assertEqual((star_day(self.couple, M) is None) + (star_day(self.couple, mate) is None), 1)


# ---------- Task 3: 어떤 질문 · 카드 고르기 ----------
from .star_questions import QUESTIONS as ALL_QUESTIONS  # noqa: E402


class PickTests(StarMixin, TestCase):
    def star_week(self, start=M, room=0):
        """별의 날이 있고 그 뒤로 room 일이 같은 주에 남는 첫 월요일과 그 별의 날."""
        from .starquestion import star_day
        monday = start
        while True:
            d = star_day(self.couple, monday)
            if d and d + timedelta(days=room) <= monday + timedelta(days=6):
                return monday, d
            monday += timedelta(weeks=1)

    def pick(self, user, today):
        from .starquestion import pick_card
        return pick_card(self.couple, user, today)

    def answer(self, card):
        card.note.text = "답"
        card.note.save()

    def test_no_card_before_star_day_and_card_on_it(self):
        monday, d = self.star_week()
        if d > monday:
            self.assertIsNone(self.pick(self.a, d - timedelta(days=1)))
        card = self.pick(self.a, d)
        self.assertEqual(card.note.asked_on, d)
        self.assertEqual(card.note.round, 1)

    def test_card_persists_three_days_then_gone(self):
        monday, d = self.star_week()
        card = self.pick(self.a, d)
        for k in (1, 2):
            self.assertEqual(self.pick(self.a, d + timedelta(days=k)).note, card.note)
        later = self.pick(self.a, d + timedelta(days=3))
        self.assertTrue(later is None or later.note != card.note)
        card.note.refresh_from_db()
        self.assertIsNone(card.note.text)

    def test_one_per_week(self):
        monday, d = self.star_week(room=1)
        self.answer(self.pick(self.a, d))
        self.assertIsNone(self.pick(self.a, d + timedelta(days=1)))

    def test_missed_week_is_dropped(self):
        from .models import StarNote
        monday, d = self.star_week()
        nxt, d2 = self.star_week(monday + timedelta(weeks=1))
        card = self.pick(self.a, d2)
        self.assertEqual(card.note.asked_on, d2)
        self.assertEqual(StarNote.objects.filter(user=self.a).count(), 1)

    def test_partner_gets_same_question_later(self):
        monday, d = self.star_week(room=2)
        ca = self.pick(self.a, d)
        cb = self.pick(self.b, d + timedelta(days=2))
        self.assertEqual((cb.note.question_id, cb.note.round), (ca.note.question_id, ca.note.round))
        self.assertEqual(cb.partner_note, ca.note)

    def test_card_crossing_week_blocks_new_one(self):
        from .starquestion import star_day
        old = self.note(self.a, 5, M - timedelta(days=1))  # 지난 일요일에 뜬 카드
        self.assertEqual(self.pick(self.a, M).note, old)
        self.assertEqual(self.pick(self.a, M + timedelta(days=1)).note, old)
        today = max(star_day(self.couple, M), M + timedelta(days=2))
        card = self.pick(self.a, today)
        self.assertNotEqual(card.note, old)
        self.assertEqual(card.note.asked_on, today)

    def test_new_round_after_all_used(self):
        for q in ALL_QUESTIONS:
            self.note(self.a, q.id, M - timedelta(days=400), text="답")
        monday, d = self.star_week()
        card = self.pick(self.a, d)
        self.assertEqual(card.note.round, 2)

    def test_period_tag_preferred_and_wrong_period_excluded(self):
        self.couple.start_date = timezone.localdate() - timedelta(days=400)
        self.couple.save()
        tagged = {q.id for q in ALL_QUESTIONS if q.period == "1to3"}
        wrong = {q.id for q in ALL_QUESTIONS if q.period in ("lt1", "3plus")}
        got, monday = [], M
        for _ in range(len(tagged) + 6):
            monday, d = self.star_week(monday)
            card = self.pick(self.a, d)
            got.append(card.note.question_id)
            self.answer(card)
            monday += timedelta(weeks=1)
        self.assertEqual(set(got[:len(tagged)]), tagged)
        self.assertFalse(set(got) & wrong)

    def test_rare_couple_leans_on_us_and_partner(self):
        from .star_questions import BY_ID
        got, monday = [], M
        for _ in range(30):
            monday, d = self.star_week(monday)
            card = self.pick(self.a, d)
            got.append(BY_ID[card.note.question_id].branch)
            self.answer(card)
            monday += timedelta(weeks=1)
        c = Counter(got)
        self.assertLess(c["me"], c["us"])
        self.assertLess(c["me"], c["partner"])

    def test_no_partner_no_card(self):
        from .starquestion import pick_card
        for k in range(7):
            self.assertIsNone(pick_card(self.other, self.c, M + timedelta(days=k)))

    def test_text_fills_partner_name(self):
        q = next(q for q in ALL_QUESTIONS if "{상대}가" in q.text)
        self.note(self.a, q.id, M)
        card = self.pick(self.a, M)
        self.assertIn("바다가", card.text)
        self.assertNotIn("{상대}", card.text)


# ---------- Task 4: 답하기 · 건너뛰기 · 간직하기 · 함께 열기 ----------
from unittest.mock import patch  # noqa: E402

from django.urls import reverse  # noqa: E402


class WriteTests(StarMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.mine = self.note(self.a, 7, M)
        self.theirs = self.note(self.b, 7, M)
        self.client.force_login(self.a)
        self.today(M)

    def today(self, day):
        p = patch("couples.views.timezone.localdate", return_value=day)
        p.start()
        self.addCleanup(p.stop)

    def post(self, note, **data):
        return self.client.post(reverse("star_note", args=[note.pk]), {"from": "home", **data})

    def test_answer_then_result_shows_partner_if_answered(self):
        r = self.post(self.mine, text="  좋아  ")
        self.assertContains(r, "좋아")
        self.assertContains(r, "바다가 쓰면 함께 열려요")
        self.mine.refresh_from_db()
        self.assertEqual(self.mine.text, "좋아")
        self.theirs.text = "바다답"
        self.theirs.save()
        other = self.note(self.a, 8, M)
        self.note(self.b, 8, M, text="바다둘")
        self.assertContains(self.post(other, text="둘"), "바다둘")

    def test_skip_returns_204_and_card_gone(self):
        from .starquestion import pick_card
        self.assertEqual(self.post(self.mine, skip="1").status_code, 204)
        self.mine.refresh_from_db()
        self.assertEqual(self.mine.text, "")
        self.assertIsNone(pick_card(self.couple, self.a, M))

    def test_skip_then_write_blocked(self):
        self.post(self.mine, skip="1")
        r = self.post(self.mine, text="엿보고 쓰기")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["error"], "이미 지나간 질문이에요.")

    def test_expired_card_cannot_be_answered(self):
        old = self.note(self.a, 9, M - timedelta(days=3))
        self.assertEqual(self.post(old, text="늦은 답").status_code, 400)

    def test_other_users_note_404(self):
        self.assertEqual(self.post(self.theirs, text="남의 것").status_code, 404)
        self.assertEqual(self.client.post(reverse("star_keep", args=[self.theirs.pk])).status_code, 404)

    def test_keep_toggles_and_does_not_close_card(self):
        from .starquestion import pick_card
        url = reverse("star_keep", args=[self.mine.pk])
        self.assertEqual(self.client.post(url).json(), {"kept": True})
        self.assertEqual(pick_card(self.couple, self.a, M).note, self.mine)
        self.assertEqual(self.client.post(url).json(), {"kept": False})

    def test_keep_only_is_not_counted_as_untouched(self):
        from .starquestion import quiet, toggle_keep
        for i, qid in enumerate((1, 2, 3)):
            self.note(self.a, qid, M - timedelta(days=7 * (3 - i)))
        nxt = M + timedelta(weeks=1)
        self.assertTrue(quiet(self.couple, nxt))
        toggle_keep(self.mine)
        from .models import StarNote
        toggle_keep(StarNote.objects.get(user=self.a, question_id=1))
        self.assertFalse(quiet(self.couple, nxt))

    def test_reveal_on_day_four(self):
        from .starquestion import visible_partner
        self.theirs.text = "바다답"
        self.theirs.save()
        self.assertIsNone(visible_partner(self.mine, M + timedelta(days=2)))
        self.assertEqual(visible_partner(self.mine, M + timedelta(days=3)), self.theirs)
        self.mine.text = ""
        self.mine.save()
        self.assertEqual(visible_partner(self.mine, M), self.theirs)

    def test_bad_text_400(self):
        r = self.post(self.mine, text="   ")
        self.assertEqual((r.status_code, r.json()["error"]), (400, "한 줄을 적어 주세요."))
        r = self.post(self.mine, text="가" * 201)
        self.assertEqual((r.status_code, r.json()["error"]), (400, "200자까지 쓸 수 있어요."))


# ---------- Task 5: 홈 카드 ----------
class HomeStarTests(StarMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.a)

    def home(self, day):
        with patch("couples.views.timezone.localdate", return_value=day):
            return self.client.get(reverse("home")).content.decode()

    def test_home_shows_star_card_on_star_day(self):
        self.note(self.a, 7, M)
        html = self.home(M)
        for s in ("별이 보낸 질문", "병 속 편지", "— 소크라테스에게서", "data-keep", "간직하기", "한 단어도 괜찮아요"):
            self.assertIn(s, html)
        self.assertIn(reverse("star_note", args=[self.a.star_notes.get().pk]), html)

    def test_poem_shows_original_and_work(self):
        q = next(q for q in ALL_QUESTIONS if q.quote)
        self.note(self.a, q.id, M)
        html = self.home(M)
        self.assertIn(f"「{q.work}」", html)
        self.assertIn(q.source, html)
        self.assertNotIn("에게서", html)

    def test_day_card_first_then_star(self):
        from .models import StarNote
        from .starquestion import star_day
        monday = M
        while star_day(self.couple, monday) is None:
            monday += timedelta(weeks=1)
        day = star_day(self.couple, monday)
        self.event(day - timedelta(days=1))
        html = self.home(day)
        self.assertIn("어제", html)
        self.assertNotIn("별이 보낸 질문", html)
        self.assertFalse(StarNote.objects.exists())
        with patch("couples.views.timezone.localdate", return_value=day):
            self.client.post(reverse("day_note", args=[(day - timedelta(days=1)).isoformat()]), {"text": "답", "from": "home"})
        self.assertIn("별이 보낸 질문", self.home(day))

    def test_home_hint_when_partner_answered(self):
        self.note(self.a, 7, M)
        self.note(self.b, 7, M, text="비밀")
        html = self.home(M)
        self.assertIn("바다가 남겼어요. 쓰면 함께 열려요.", html)
        self.assertNotIn("비밀", html)


# ---------- Task 6: 우리 › 별의 질문 ----------
class StarListTests(StarMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.a)
        p = patch("couples.views.timezone.localdate", return_value=M)
        p.start()
        self.addCleanup(p.stop)

    def page(self):
        return self.client.get(reverse("stars")).content.decode()

    def test_us_links_to_stars(self):
        self.assertContains(self.client.get(reverse("us")), reverse("stars"))

    def test_empty_list(self):
        self.assertIn("아직 받은 별의 질문이 없어요", self.page())

    def test_list_shows_kept_with_keeper_name(self):
        from .star_questions import BY_ID
        self.note(self.a, 12, M - timedelta(days=7), text="답", kept=True)
        self.note(self.b, 12, M - timedelta(days=7), kept=True)
        html = self.page()
        self.assertIn("우리가 모은 문장", html)
        self.assertIn(BY_ID[12].text[:10], html)
        self.assertIn("하늘", html)
        self.assertIn("바다", html)

    def test_list_hides_unrevealed_partner_answer(self):
        self.note(self.a, 7, M)
        self.note(self.b, 7, M, text="비밀")
        html = self.page()
        self.assertNotIn("비밀", html)
        self.assertIn("아직 열리지 않았어요", html)
        self.note(self.a, 8, M - timedelta(days=3))
        self.note(self.b, 8, M - timedelta(days=3), text="열린답")
        self.assertIn("열린답", self.page())

    def test_list_keep_form_without_js_redirects_back(self):
        n = self.note(self.a, 7, M - timedelta(days=7))
        r = self.client.post(reverse("star_keep", args=[n.pk]), {"next": reverse("stars")})
        self.assertRedirects(r, reverse("stars"))
        n.refresh_from_db()
        self.assertTrue(n.kept)
        self.assertIn(reverse("star_keep", args=[n.pk]), self.page())

    def test_other_couple_rows_not_listed(self):
        from .models import StarNote
        from .star_questions import BY_ID
        StarNote.objects.create(couple=self.other, user=self.c, question_id=13, asked_on=M, kept=True, text="남의답")
        html = self.page()
        self.assertNotIn("남의답", html)
        self.assertNotIn(BY_ID[13].text[:10], html)


# ---------- 마지막 검토에서 고친 것 ----------
class ReviewFixTests(StarMixin, TestCase):
    def pick(self, user, today):
        from .starquestion import pick_card
        return pick_card(self.couple, user, today)

    def test_partner_joins_even_if_star_day_changes_midweek(self):
        self.note(self.a, 5, M + timedelta(days=1))
        with patch("couples.starquestion.star_day", return_value=None):
            card = self.pick(self.b, M + timedelta(days=2))
        self.assertEqual((card.note.question_id, card.note.asked_on), (5, M + timedelta(days=1)))

    def test_partner_joins_card_across_week(self):
        self.note(self.a, 5, M - timedelta(days=1))  # 지난 일요일에 받은 카드
        card = self.pick(self.b, M)
        self.assertEqual((card.note.question_id, card.note.asked_on), (5, M - timedelta(days=1)))

    def test_late_partner_misses_week_instead_of_new_question(self):
        from .models import StarNote
        self.note(self.a, 5, M)
        self.assertIsNone(self.pick(self.b, M + timedelta(days=4)))
        self.assertFalse(StarNote.objects.filter(user=self.b).exists())

    def test_late_opener_cannot_write_after_reveal(self):
        from .starquestion import save, visible_partner
        self.note(self.b, 5, M, text="바다답")
        card = self.pick(self.a, M + timedelta(days=2))
        self.assertIsNone(visible_partner(card.note, M + timedelta(days=2)))
        self.assertIsNotNone(visible_partner(card.note, M + timedelta(days=3)))
        with self.assertRaises(ValueError):
            save(card.note, M + timedelta(days=3), "엿보고 쓰기", False)
