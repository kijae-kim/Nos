"""다음 날 질문: 데이트한 날 1~3일 뒤 홈에 뜨는 질문 카드와 그날 한 줄.
설계 docs/superpowers/specs/2026-12-04-date-question-design.md "다음 날 질문".
데이트한 날 판단은 결산과 같은 couples/days.py 를 쓴다."""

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
