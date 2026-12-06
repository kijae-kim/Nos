"""다음 날 질문 테스트 (docs/superpowers/plans/2026-12-04-day-question.md)."""
from datetime import date, datetime, time, timedelta
from unittest.mock import patch

from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone
from django.urls import reverse

from accounts.models import User

from .dayquestion import QUESTIONS, lead, pick_card, question_for, save_note, subject, visible_notes, when_word
from .models import Couple, DayNote, Event, Photo

TODAY = date(2026, 12, 4)  # 금요일


class DayQuestionMixin:
    def setUp(self):
        self.couple = Couple.objects.create(start_date=date(2025, 1, 1))
        self.a = User.objects.create_user("a", password="pw", couple=self.couple, nickname="하늘")
        self.b = User.objects.create_user("b", password="pw", couple=self.couple, nickname="바다")
        self.other = Couple.objects.create()
        self.c = User.objects.create_user("c", password="pw", couple=self.other, nickname="별")

    def event(self, day, end=None, scope=Event.SHARED, place="", title="일정", couple=None, user=None):
        return Event.objects.create(
            couple=couple or self.couple, created_by=user or self.a, title=title,
            date=day, end_date=end, scope=scope, place=place,
        )

    def photo(self, day, couple=None):
        return Photo.objects.create(couple=couple or self.couple, uploaded_by=self.a, image="photos/x.png", taken_on=day)

    def note(self, day, user, text=None, asked=True, question="질문"):
        return DayNote.objects.create(couple=user.couple, date=day, user=user, text=text, asked=asked, question=question)


class WordingTests(DayQuestionMixin, TestCase):
    def test_subject_josa(self):
        self.assertEqual(subject("준호"), "준호가")
        self.assertEqual(subject("하늘"), "하늘이")
        self.assertEqual(subject("Kim"), "Kim가")

    def test_when_word(self):
        self.assertEqual(when_word(date(2026, 12, 3), TODAY, False), "어제")
        self.assertEqual(when_word(date(2026, 12, 2), TODAY, False), "그저께")
        self.assertEqual(when_word(date(2026, 12, 1), TODAY, False), "지난 화요일")
        self.assertEqual(when_word(date(2026, 12, 3), TODAY, True), "이번")

    def test_lead(self):
        self.assertEqual(lead("어제", "성수"), "어제 성수에서")
        self.assertEqual(lead("어제", ""), "어제")

    def test_same_question_for_date(self):
        self.assertEqual(len(QUESTIONS), 8)
        d = date(2026, 12, 3)
        self.assertEqual(question_for(d, "어제"), question_for(d, "어제"))
        self.assertNotEqual(question_for(d, "어제"), question_for(date(2026, 12, 2), "어제"))
        self.assertEqual(question_for(d, "어제"), "어제 " + QUESTIONS[d.toordinal() % 8])

    def test_daynote_unique(self):
        self.note(date(2026, 12, 3), self.a)
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.note(date(2026, 12, 3), self.a)


def q(day, lead_words):
    return f"{lead_words} {QUESTIONS[day.toordinal() % 8]}"


class PickTests(DayQuestionMixin, TestCase):
    D3, D2, D1 = date(2026, 12, 3), date(2026, 12, 2), date(2026, 12, 1)

    def test_yesterday_shared_event_asks(self):
        self.event(self.D3, place="성수")
        card = pick_card(self.couple, self.a, TODAY)
        self.assertEqual(card.day, self.D3)
        self.assertEqual(card.question, q(self.D3, "어제 성수에서"))
        n = DayNote.objects.get()
        self.assertEqual((n.user, n.date, n.asked, n.text, n.question), (self.a, self.D3, True, None, card.question))

    def test_title_when_no_place(self):
        self.event(self.D3, title="전시")
        self.assertEqual(pick_card(self.couple, self.a, TODAY).question, q(self.D3, "어제 전시에서"))

    def test_no_place_word(self):
        self.photo(self.D3)
        self.assertEqual(pick_card(self.couple, self.a, TODAY).question, q(self.D3, "어제"))

    def test_personal_only_not_asked(self):
        self.event(self.D3, scope=Event.PERSONAL)
        self.assertIsNone(pick_card(self.couple, self.a, TODAY))

    def test_outside_window(self):
        self.event(TODAY)
        self.event(date(2026, 11, 30))
        self.assertIsNone(pick_card(self.couple, self.a, TODAY))

    def test_photo_day_first(self):
        self.event(self.D3)
        self.event(self.D1)
        self.photo(self.D1)
        self.assertEqual(pick_card(self.couple, self.a, TODAY).day, self.D1)

    def test_recent_when_equal(self):
        self.event(self.D1)
        self.event(self.D3)
        self.assertEqual(pick_card(self.couple, self.a, TODAY).day, self.D3)

    def test_never_reask_after_skip(self):
        self.event(self.D3)
        self.note(self.D3, self.a, text="")
        self.assertIsNone(pick_card(self.couple, self.a, TODAY))

    def test_calendar_note_not_asked_again(self):
        self.event(self.D3)
        self.note(self.D3, self.a, text="좋았어요", asked=False)
        self.assertIsNone(pick_card(self.couple, self.a, TODAY))

    def test_card_persists_until_answered(self):
        self.event(self.D3)
        first = pick_card(self.couple, self.a, TODAY)
        again = pick_card(self.couple, self.a, date(2026, 12, 5))
        self.assertEqual(again.note.pk, first.note.pk)
        self.assertEqual(again.question, first.question)
        self.assertEqual(DayNote.objects.count(), 1)

    def test_pick_twice_same_row(self):
        self.event(self.D3)
        pick_card(self.couple, self.a, TODAY)
        pick_card(self.couple, self.a, TODAY)
        self.assertEqual(DayNote.objects.count(), 1)

    def test_partner_shares_question(self):
        self.event(self.D3)
        self.note(self.D3, self.b, question="바다가 받은 질문")
        self.assertEqual(pick_card(self.couple, self.a, TODAY).question, "바다가 받은 질문")

    def test_partner_answered_flag(self):
        self.event(self.D3)
        self.note(self.D3, self.b, text="회전초밥")
        self.assertTrue(pick_card(self.couple, self.a, TODAY).partner_answered)

    def test_week_cap_blocks_third_date(self):
        # 주 11-30(월)~12-06(일). 이미 두 날짜를 물었다
        self.note(date(2026, 11, 30), self.b)
        self.note(self.D1, self.b)
        self.event(self.D3)
        self.assertIsNone(pick_card(self.couple, self.a, TODAY))

    def test_week_cap_allows_already_asked_date(self):
        self.note(date(2026, 11, 30), self.b)
        self.note(self.D1, self.b)
        self.event(self.D1)
        self.assertEqual(pick_card(self.couple, self.a, TODAY).day, self.D1)

    def test_week_cap_ignores_calendar_notes(self):
        self.note(date(2026, 11, 30), self.b, text="글", asked=False)
        self.note(self.D1, self.b, text="글", asked=False)
        self.event(self.D3)
        self.assertEqual(pick_card(self.couple, self.a, TODAY).day, self.D3)

    def test_week_cap_counts_date_week(self):
        today = date(2026, 12, 1)  # 화
        self.note(date(2026, 11, 24), self.b)
        self.note(date(2026, 11, 25), self.b)
        self.event(date(2026, 11, 29))  # 일요일: 11-23~29 주, 이미 두 날짜
        self.assertIsNone(pick_card(self.couple, self.a, today))
        self.event(date(2026, 11, 30))  # 월요일: 다음 주
        self.assertEqual(pick_card(self.couple, self.a, today).day, date(2026, 11, 30))

    def test_trip_asked_on_end_day(self):
        self.event(self.D1, end=self.D3, place="제주")
        card = pick_card(self.couple, self.a, TODAY)
        self.assertEqual(card.day, self.D3)
        self.assertEqual(card.question, q(self.D3, "이번 제주에서"))

    def test_trip_in_progress_not_asked(self):
        self.event(self.D1, end=date(2026, 12, 5))
        self.assertIsNone(pick_card(self.couple, self.a, TODAY))

    def test_trip_photo_counts_for_end_day(self):
        self.event(date(2026, 11, 30), end=self.D2)
        self.photo(self.D1)
        self.event(self.D3)
        self.assertEqual(pick_card(self.couple, self.a, TODAY).day, self.D2)

    def test_no_partner(self):
        self.event(self.D3, couple=self.other, user=self.c)
        self.assertIsNone(pick_card(self.other, self.c, TODAY))

    def test_other_couple_isolated(self):
        self.event(self.D3, couple=self.other, user=self.c)
        self.assertIsNone(pick_card(self.couple, self.a, TODAY))
        # 다른 커플의 질문은 한 주 셈에 들지 않는다
        self.note(date(2026, 11, 30), self.c)
        self.note(self.D1, self.c)
        self.event(self.D3)
        self.assertEqual(pick_card(self.couple, self.a, TODAY).day, self.D3)


class RevealTests(DayQuestionMixin, TestCase):
    D = date(2026, 12, 3)

    def test_visible_only_mine_before_answer(self):
        mine = self.note(self.D, self.a)
        self.note(self.D, self.b, text="비밀")
        self.assertEqual(visible_notes(self.couple, self.a, self.D, TODAY), [mine])

    def test_visible_both_after_my_answer(self):
        self.note(self.D, self.a, text="좋았어요")
        theirs = self.note(self.D, self.b, text="비밀")
        self.assertIn(theirs, visible_notes(self.couple, self.a, self.D, TODAY))

    def test_visible_after_my_skip(self):
        self.note(self.D, self.a, text="")
        theirs = self.note(self.D, self.b, text="비밀")
        self.assertIn(theirs, visible_notes(self.couple, self.a, self.D, TODAY))

    def test_visible_day4_for_everyone(self):
        theirs = self.note(self.D, self.b, text="비밀")
        self.assertNotIn(theirs, visible_notes(self.couple, self.a, self.D, date(2026, 12, 6)))
        self.assertIn(theirs, visible_notes(self.couple, self.a, self.D, date(2026, 12, 7)))

    def test_partner_open_row_never_listed(self):
        self.note(self.D, self.a, text="좋았어요")
        self.note(self.D, self.b)
        self.assertEqual(len(visible_notes(self.couple, self.a, self.D, TODAY)), 1)

    def test_save_creates_calendar_note(self):
        self.event(self.D, place="성수")
        n = save_note(self.couple, self.a, self.D, TODAY, "좋았어요", skip=False)
        self.assertFalse(n.asked)
        self.assertEqual(n.question, q(self.D, "그날 성수에서"))
        self.assertEqual(n.text, "좋았어요")

    def test_save_reuses_partner_question(self):
        self.note(self.D, self.b, question="바다 질문")
        self.assertEqual(save_note(self.couple, self.a, self.D, TODAY, "글", skip=False).question, "바다 질문")

    def test_skip_only_on_asked_open_row(self):
        self.note(self.D, self.a, text="좋았어요")
        with self.assertRaises(ValueError):
            save_note(self.couple, self.a, self.D, TODAY, None, skip=True)
        with self.assertRaises(ValueError):
            save_note(self.couple, self.a, date(2026, 12, 2), TODAY, None, skip=True)

    def test_edit_own_answer(self):
        save_note(self.couple, self.a, self.D, TODAY, "처음", skip=False)
        save_note(self.couple, self.a, self.D, TODAY, "  고친 글  ", skip=False)
        self.assertEqual(DayNote.objects.get().text, "고친 글")


@patch("couples.views.timezone.localdate", return_value=TODAY)
class DayNotePostTests(DayQuestionMixin, TestCase):
    D = date(2026, 12, 3)

    def post(self, day, user=None, **data):
        self.client.force_login(user or self.a)
        return self.client.post(reverse("day_note", args=[day if isinstance(day, str) else day.isoformat()]), data)

    def test_post_answer_home(self, _):
        self.note(self.D, self.a)
        res = self.post(self.D, text="회전초밥", **{"from": "home"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(DayNote.objects.get(user=self.a).text, "회전초밥")

    def test_post_skip_home(self, _):
        self.note(self.D, self.a)
        res = self.post(self.D, skip="1", **{"from": "home"})
        self.assertEqual(res.status_code, 204)
        self.assertEqual(DayNote.objects.get(user=self.a).text, "")

    def test_post_calendar_json(self, _):
        res = self.post(self.D, text="좋았어요", **{"from": "calendar"})
        self.assertEqual(res.json(), {"ok": True, "popup": reverse("day_popup", args=["2026-12-03"])})

    def test_post_without_js_redirects_home(self, _):
        res = self.post(self.D, text="좋았어요")
        self.assertRedirects(res, reverse("home"), fetch_redirect_response=False)

    def test_post_rejects_today_and_future(self, _):
        for day in (TODAY, TODAY + timedelta(days=1)):
            self.assertEqual(self.post(day, text="글").status_code, 400)
        self.assertFalse(DayNote.objects.exists())

    def test_post_rejects_blank_and_long(self, _):
        self.assertEqual(self.post(self.D, text="   ").json()["error"], "한 줄을 적어 주세요.")
        res = self.post(self.D, text="가" * 201)
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.json()["error"], "200자까지 쓸 수 있어요.")
        self.assertFalse(DayNote.objects.exists())

    def test_post_bad_date(self, _):
        self.assertEqual(self.post("2026-13-01", text="글").status_code, 400)

    def test_post_get_not_allowed(self, _):
        self.client.force_login(self.a)
        self.assertEqual(self.client.get(reverse("day_note", args=["2026-12-03"])).status_code, 405)

    def test_post_other_couple_untouched(self, _):
        mine = self.note(self.D, self.a, text="원래 글")
        self.post(self.D, user=self.c, text="별의 글", **{"from": "calendar"})
        mine.refresh_from_db()
        self.assertEqual(mine.text, "원래 글")
        self.assertEqual(DayNote.objects.get(user=self.c).couple, self.other)


@patch("couples.views.timezone.localdate", return_value=TODAY)
class HomeCardTests(DayQuestionMixin, TestCase):
    D = date(2026, 12, 3)

    def home(self):
        self.client.force_login(self.a)
        return self.client.get(reverse("home")).content.decode()

    def answer(self, text):
        self.client.force_login(self.a)
        return self.client.post(reverse("day_note", args=["2026-12-03"]), {"text": text, "from": "home"}).content.decode()

    def test_home_shows_card(self, _):
        self.event(self.D, place="성수")
        html = self.home()
        self.assertIn("어제 성수에서", html)
        self.assertIn("data-day-card", html)
        self.assertIn("건너뛰기", html)
        self.assertIn("한 단어도 괜찮아요", html)

    def test_home_partner_left_line(self, _):
        self.event(self.D)
        self.note(self.D, self.b, text="비밀")
        html = self.home()
        self.assertIn("바다가 남겼어요. 쓰면 함께 열려요.", html)
        self.assertNotIn("비밀", html)

    def test_home_no_card_without_date(self, _):
        self.assertNotIn("data-day-card", self.home())

    def test_result_fragment_waiting(self, _):
        self.event(self.D)
        self.home()
        self.assertIn("남겼어요. 바다가 쓰면 함께 열려요.", self.answer("회전초밥"))

    def test_result_fragment_both(self, _):
        self.event(self.D)
        self.home()
        self.note(self.D, self.b, text="비밀")
        html = self.answer("회전초밥")
        self.assertIn("비밀", html)
        self.assertIn("회전초밥", html)

    def test_result_gone_next_load(self, _):
        self.event(self.D)
        self.home()
        self.answer("회전초밥")
        html = self.home()
        self.assertNotIn("data-day-card", html)
        self.assertNotIn("함께 열려요", html)


@patch("couples.views.timezone.localdate", return_value=TODAY)
class PopupNoteTests(DayQuestionMixin, TestCase):
    D = date(2026, 12, 3)

    def popup(self, day, user=None):
        self.client.force_login(user or self.a)
        return self.client.get(reverse("day_popup", args=[day.isoformat()])).content.decode()

    def test_popup_past_day_has_write_form(self, _):
        html = self.popup(date(2026, 11, 20))
        self.assertIn("이날 한 줄 남기기", html)
        self.assertIn("data-note-form", html)

    def test_popup_today_no_form(self, _):
        self.assertNotIn("data-note-form", self.popup(TODAY))

    def test_popup_hides_partner_before_reveal(self, _):
        self.note(self.D, self.b, text="비밀", question="어제 성수에서 제일 웃겼던 일은?")
        html = self.popup(self.D)
        self.assertNotIn("비밀", html)
        self.assertIn("바다가 남겼어요. 쓰면 함께 열려요.", html)
        self.assertIn("어제 성수에서 제일 웃겼던 일은?", html)

    def test_popup_shows_both_after_answer(self, _):
        self.note(self.D, self.a, text="회전초밥")
        self.note(self.D, self.b, text="비밀")
        html = self.popup(self.D)
        self.assertIn("비밀", html)
        self.assertIn("고치기", html)
        self.assertIn('value="회전초밥"', html)

    def test_popup_day4_reveal(self, _):
        self.note(date(2026, 11, 30), self.b, text="비밀")
        self.assertIn("비밀", self.popup(date(2026, 11, 30)))

    def test_calendar_note_not_in_week_cap(self, _):
        self.client.force_login(self.a)
        for d in ("2026-12-01", "2026-12-02"):
            self.client.post(reverse("day_note", args=[d]), {"text": "글", "from": "calendar"})
        self.event(self.D)
        self.assertEqual(pick_card(self.couple, self.b, TODAY).day, self.D)


class ReviewFixTests(DayQuestionMixin, TestCase):
    def test_passed_over_day_not_asked_after_answer(self):
        self.event(date(2026, 12, 2))
        self.event(date(2026, 12, 3))
        card = pick_card(self.couple, self.a, TODAY)
        save_note(self.couple, self.a, card.day, TODAY, "좋았어요", skip=False)
        self.assertIsNone(pick_card(self.couple, self.a, TODAY))
        self.assertIsNone(pick_card(self.couple, self.a, date(2026, 12, 5)))

    def test_newer_day_still_asked_after_answer(self):
        self.event(date(2026, 12, 2))
        card = pick_card(self.couple, self.a, TODAY)
        save_note(self.couple, self.a, card.day, TODAY, "좋았어요", skip=False)
        # 카드가 처음 뜬 때를 TODAY 로 (created_at 은 실제 시계라 날짜가 지나면 이 테스트가 깨진다)
        DayNote.objects.filter(pk=card.note.pk).update(
            created_at=timezone.make_aware(datetime.combine(TODAY, time(12))))
        self.event(date(2026, 12, 5))
        self.assertEqual(pick_card(self.couple, self.a, date(2026, 12, 6)).day, date(2026, 12, 5))

    def test_no_writing_over_skip_before_day4(self):
        self.note(date(2026, 12, 3), self.a, text="")
        with self.assertRaises(ValueError):
            save_note(self.couple, self.a, date(2026, 12, 3), TODAY, "엿보고 쓰기", skip=False)
        n = save_note(self.couple, self.a, date(2026, 12, 3), date(2026, 12, 7), "나중에 쓰기", skip=False)
        self.assertEqual(n.text, "나중에 쓰기")
