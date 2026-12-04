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
