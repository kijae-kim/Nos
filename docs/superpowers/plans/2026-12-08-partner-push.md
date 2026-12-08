# 상대가 남긴 것 알림 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 상대가 추억·댓글·사진·함께 일정·그날 기록을 새로 남기면 내 기기로 웹 푸시를 바로 보낸다.

**Architecture:** `notifications/partner.py` 의 `notify_partner(user, kind, obj)` 하나를 저장이 끝난 뷰에서 부른다. 중복 막기는 기존 `PushLog` (user, key) 고유 제약 + 묶음 key. 설정은 `User.notify_partner`.

**Tech Stack:** Django 5.2, pywebpush (기존 `notifications/push.send_to_user`).

**Spec:** `docs/superpowers/specs/2026-12-08-partner-push-design.md`

## Global Constraints

- 화면·알림 문구는 부드러운 존댓말, 코드 주석은 한국어.
- 알림 실패가 저장을 막으면 안 된다 (예외를 밖으로 내지 않는다).
- 한 줄·별의 질문 답의 내용은 알림에 넣지 않는다.
- 모델 변경 → 운영 DB migrate (MEMO 에 적기).

## Review Focus

- 상대 없음(혼자 커플)·설정 끔·기기 없음 → 아무것도 안 보내고 PushLog 도 남기지 않는다.
- 개인 일정 → 보내지 않는다.
- 사진 여러 장 같은 10분 안 → 한 번.
- 보내기 실패(기기 0개 성공) → PushLog 지워서 다음에 다시 시도할 수 있게.
- 한 줄 고치기(두 번째 저장) → 다시 보내지 않는다 (같은 날 key).

---

### Task 1: `notify_partner` 와 설정 칸

**Files:** Create `notifications/partner.py`, `notifications/test_partner.py`; Modify `accounts/models.py` (+ 마이그레이션), `notifications/views.py` (설정 저장), `templates/notifications/settings.html`.

**Interfaces — Produces:** `notify_partner(user, kind: str, obj) -> bool`. kind ∈ `"taste" | "comment" | "photo" | "event" | "day" | "star" | "clip"`. obj 는 각각 Taste, TasteComment, Photo, Event, DayNote, StarNote, DayClip.

| kind | key | 제목 | 내용 | url |
|---|---|---|---|---|
| taste | `partner-taste-<pk>` | `{이름}님이 추억을 남겼어요` | 추억 제목 | taste_detail |
| comment | `partner-comment-<taste pk>-<10분>` | `{이름}님이 댓글을 남겼어요` | 댓글 앞 40자 | taste_detail#comments |
| photo | `partner-photo-<10분>` | `{이름}님이 사진을 올렸어요` | `앨범에서 볼 수 있어요` | albums |
| event | `partner-event-<pk>` | `{이름}님이 일정을 더했어요` | `M월 D일 · 제목` | 캘린더 그 날짜 |
| day | `partner-day-<date>` | `{이름}님이 그날의 한 줄을 남겼어요` | `내 한 줄도 남기면 같이 볼 수 있어요` | home |
| star | `partner-star-<note pk>` | `{이름}님이 별의 질문에 답했어요` | `내 답도 남기면 같이 볼 수 있어요` | stars |
| clip | `partner-clip-<10분>` | `{이름}님이 2초 영상을 남겼어요` | `그날 영상에서 볼 수 있어요` | clip_day 그 날짜 |

`<10분>` = 현지 시각 `YYYYmmddHH` + `분//10`. 개인 일정(scope personal)은 False.

- [ ] 테스트(실패 확인): 보냄·설정 끔·상대 없음·개인 일정·같은 10분 두 번 → 한 번·실패 시 PushLog 없음·예외가 나도 False·한 줄 내용 없음.
- [ ] 구현 + `User.notify_partner` (기본 True) + 마이그레이션 + 설정 화면 칸 "상대가 남긴 것 알림".
- [ ] 테스트 통과.

### Task 2: 뷰에서 부르기

**Files:** Modify `couples/views.py` (taste_create — 장소 kind 아닐 때만, taste_comment_create, photo_create, event_create, day_popup 빠른 추가, day_note 건너뛰기 아닐 때, star_note 건너뛰기 아닐 때, clip_upload), `couples/clips.py` 가 저장한 DayClip 을 돌려주는지 확인. Test: `notifications/test_partner.py` 에 뷰 테스트 (send_to_user 를 mock).

- [ ] 각 뷰 테스트(실패 확인) → 부르기 → 통과 → 전체 테스트.
