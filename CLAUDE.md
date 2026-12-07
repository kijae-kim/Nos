# NÓS (노스)

커플 두 사람만 쓰는 공유 앱. 일정, 취향 공유(음악·영화·영상 등), 데이트 사진, 기념일 D-day.
지금은 본인과 지인들이 쓰는 규모다. NÓS는 포르투갈어로 '우리'이자 '매듭'.

배포 주소: https://nos-rho-jade.vercel.app/ · 저장소: github.com/kijae-kim/Nos

## 작업할 때

- **답변과 화면 문구는 한국어.** 화면 문구는 부드러운 존댓말(“~해요”, “~할까요?”), 코드 주석도 한국어.
- **할 일과 남은 결정은 `MEMO.md`** 에서 관리한다. 작업을 시작하기 전에 읽고, 끝나면 갱신한다.
- 두 컴퓨터(학원 Windows PC, 집 Mac)를 오가며 작업한다. 대화 기록은 공유되지 않으니 맥락은 이 파일과 MEMO.md에 남긴다.
- 화면을 바꾸면 브라우저에서 휴대폰 크기(375px)로 직접 확인한다. 라이트·다크, 배·여정 테마도 함께.
- 비밀 값(DB 주소, 키)은 채팅에 출력하지 않는다. 확인할 때는 형식만 본다.
- **새 기능을 배포할 때 `web/accounts/news.py` 맨 위에 업데이트 소식을 더한다** (앱을 열 때 한 번 팝업으로 보인다).

## 구조

Django 5.2 + 서버 템플릿 + 바닐라 JS/CSS. PWA(홈 화면 설치). 빌드 도구 없음.

```
web/
  config/         설정, URL. settings.py 하나로 개발·배포를 환경 변수로 나눈다
  accounts/       사용자 (닉네임, 커플 연결)
  memos/          메모 (폴더·메모, 줄 목록 JSON, 쓰는 칸 static/js/memo-editor.js)
  couples/        커플 공간·초대 코드, 홈·우리, 캘린더(@카테고리 #태그), 추억(순간·기록 = Taste, 장소는 분류 "장소"), 앨범(캘린더 #태그로 저절로, `tag_albums.py`)·사진
  anniversaries/  기념일 (직접 등록 + 100일·주년 자동 계산)
  templates/      화면. base.html 에 로딩 화면, _splash.html 시작 화면, launch.html 앱을 열 때 먼저 뜨는 쪽(sw.js 가 저장), _icons.html 에 SVG 아이콘
  static/         css/app.css (토큰과 모든 스타일), js/app.js, js/theme.js, icons/
  vercel.json     함수 지역 sin1
tools/make_icons.py   앱 아이콘 PNG·SVG 생성 (로고를 바꾸면 다시 실행)
design/               HTML 시안 (앱과 별개). index.html 화면 시안, logo.html 로고 시안
design/figma-plugin/  피그마 개발용 플러그인: 그날 기록(질문·2초 영상) 화면과 프로토타입을 그린다 (README)
```

## 명령

```bash
python web/manage.py runserver      # 개발 서버 (SQLite)
python web/manage.py test           # 테스트
python web/manage.py seed_demo      # 개발용 더미 데이터
python tools/make_icons.py          # 아이콘 다시 만들기
```

가상환경은 저장소 맨 위 `.venv`. Windows는 `.venv\Scripts\python`, Mac은 `source .venv/bin/activate`.

## 디자인 규칙

- **테마 두 개**: `html[data-theme="boat"|"journey"]`. 배(기본: 하늘색·파랑·코랄, 바다를 항해)와 여정(모래·밤하늘·노을, 사막을 걷기, 『연금술사』 모티프). 지금은 배를 다듬고 여정은 나중에.
- **화면 모드**: `html[data-mode="light"|"dark"]`. 기본은 기기 설정. 테마×모드 조합마다 `app.css` 맨 위 토큰을 쓴다. 색을 직접 쓰지 말고 토큰(`--primary`, `--surface`, `--muted` …)을 쓴다.
- 테마마다 다른 문구는 `<span class="t-boat">…</span><span class="t-journey">…</span>`.
- 글꼴은 Pretendard 하나. 굵기와 자간으로 구분한다.
- **로고는 임시로 배**(`_icons.html` 의 `#boat`, 여정 테마는 `#pyramid`, 화면에는 `_logo.html`). 사용자가 직접 만든 로고로 나중에 바꾼다. 바꿀 곳은 MEMO.md에 적어 두었다.
- 새 화면은 먼저 `design/index.html` 시안에서 맞춰 보고 앱에 옮기는 편이 빠르다. Figma는 무료 플랜 한도 때문에 쓰지 않는다.

## 배포

Vercel(Hobby, Root Directory `web`) + Neon Postgres + Cloudflare R2. 세 곳 모두 **싱가포르**(Neon에 서울·도쿄 없음). 자세한 절차는 docs/SETUP.md 배포 섹션.

- main 에 올리면 Vercel이 자동 배포한다. 환경 변수는 Production 에만.
- Vercel `DATABASE_URL` 은 Neon **풀링 주소**(`-pooler`), 이 컴퓨터에서 migrate 할 때는 **직접 연결 주소**.
- **운영 DB 작업은 `ENV_FILE=.env.neon`** 을 붙인다 (예: `ENV_FILE=.env.neon python web/manage.py migrate`). `.env.neon` 은 git 에 없고 컴퓨터마다 만든다. 이걸 붙인 채로 `seed_demo` 를 돌리지 않는다.
- **모델을 바꾸면 운영 DB에도 migrate** 해야 한다. 학원 PC 네트워크는 5432 포트를 막아서 migrate 는 집 Mac에서 한다.
- Vercel은 요청 하나를 4.5MB까지만 받는다. 사진은 서버 한도 4MB이고, 브라우저가 1.5MB 넘는 사진을 긴 변 2048px JPEG로 줄여 보낸다 (`app.js` 사진 칸, 여러 장은 세 장까지 동시에). 업로드 관련 코드를 바꿀 때 이 한도를 지킨다.
- R2 버킷은 비공개. 사진은 1시간짜리 서명 주소로만 보인다.
- **무료 한도를 넘어 과금되면 안 된다.** R2 는 넘으면 카드로 청구되므로 `couples/quota.py` 가 용량(전체 8GB, 커플당 2GB)과 하루 올리기 횟수(300)를 막는다. 파일을 저장하는 새 기능을 만들면 크기를 DB 에 기록하고 이 한도 검사를 거치게 한다. R2 목록 조회(LIST)도 유료 작업이니 쓰지 않는다. Neon Free 는 넘으면 멈추기만 한다.
- Vercel 무료 플랜은 개인·비상업 용도 전용.

## Git

- 작업은 브랜치에서 (`feat/…`, `fix/…`, `docs/…`), main 으로 병합.
- 커밋 메시지는 `feat: 한국어로 무엇을` 형식. 본문에 이유를 적는다.
- 학원 Windows PC에는 GitHub CLI(`gh`)가 없다. PR은 사용자가 GitHub 웹에서 만들거나, 요청하면 로컬에서 병합해 올린다.
- `.env`, `.env.*`, `db.sqlite3`, `web/media/` 는 git 에 올리지 않는다.

## 아직 안 쓰는 것

FastAPI 는 쓰지 않기로 했다 (2026-11-13). 링크 미리보기(`couples/linkpreview.py`)는 Django 안에서 만들었고, 기념일 알림도 Vercel Cron 이 Django 주소를 부르는 방식으로 만든다. 나중에 확장할 때(앱용 API 가 많이 필요해질 때 등) FastAPI 를 더한다.

## 다음에 할 일 (2026-11-13 기준)

자세한 내용과 체크리스트는 `MEMO.md`. 여기에는 순서만 적는다.

### 사용자가 직접 할 일 (이게 먼저)

1. **집 Mac 에서 Neon migrate** — 이걸 해야 배포 사이트가 열린다 (지금은 로그인 화면이 500).
   `git pull` → `.env.neon` 만들기(pooling 끈 직접 연결 주소) → `ENV_FILE=.env.neon python web/manage.py migrate`
   → `showmigrations | grep -c "\[X\]"` 가 **44**. 절차는 MEMO "집 맥에서: Neon 에 DB 표 만들기".
2. Neon 콘솔에서 Autoscaling 최대 0.25 CU.
3. 키 발급 후 Vercel 환경 변수(Production)에 넣고 재배포: 카카오(`KAKAO_CLIENT_ID`), 구글(`GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`), 드라이브(`GOOGLE_PICKER_API_KEY`, `GOOGLE_PROJECT_NUMBER`). 절차는 docs/SETUP.md "소셜 로그인 설정", "드라이브에서 골라 가져오기".
4. 실제 폰에서 시험 (MEMO "실제 폰에서 시험" 목록): 홈 화면 설치, 카카오·구글 로그인, 카톡 안 브라우저, 드라이브 가져오기, HEIC 여러 장, 캘린더 앱 구독(아이폰 webcal·구글), 유튜브·스포티파이 재생, 네이버 지도·인스타 링크 미리보기, 시작 화면 속도.

### 코드 작업 (순서대로)

1. ~~캘린더 주·일 보기, 추가 화면 바텀시트~~ — 둘 다 하지 않기로 함 (2026-11-13). 대신 달력 칸 크기·날짜 숫자 폭을 맞췄다.
2. **폰 시험에서 나온 문제 고치기** (2단계).
   - ~~정적 파일 버전~~ 완료 (2026-11-13): 주소 뒤 `?v=<내용 해시>` (`config/storage.py`), `vercel.json` 이 1년 캐시.
   - ~~넓은 화면 달력 칸 이름표 거르기~~ 흐리게 완료 (2026-11-18).
3. ~~기념일 알림 (웹 푸시)~~ 코드 완료 (2026-11-13, `notifications` 앱). 남은 것: 운영 열쇠·Vercel 환경 변수 4개·폰 시험 (docs/SETUP.md "기념일 알림 설정"). 마이그레이션 확인 숫자 46.
4. ~~추억(순간·기록)~~, ~~색칠 지도~~, ~~가고 싶은 곳 저장~~ 코드 완료. 캘린더 묶음·프로필 묶음·사진 핀·캘린더 팝업·메모(`memos` 앱)·써 보며 나온 것 12가지(2026-11-23, 글로 일정·+ 버튼 화면별·홈 오늘 카드·색 12개·메모 알림)도 완료. 다음: 1년 리캡(후순위). Neon 확인 숫자 58. 운영 작은 사진 채우기 완료(2026-11-18).
   (이전 메모) ~~추억(순간·기록)~~ 코드 완료 (2026-11-19). 남은 것: 운영 카카오맵 빈 화면(맥 `.env` 에 `KAKAO_JS_KEY` 넣고 재현), Neon migrate 확인 숫자 49.
5. 구글 포토에서 골라 가져오기 (필요하면).
6. 앱으로: 새 로고(사용자가 만들어 옴: `tools/make_icons.py`, `_icons.html` `#boat`, `base.html`), 여정 테마 다듬기, Capacitor iOS 앱·애플 로그인·TestFlight.

### 남은 결정

- 취향·사진을 작성자만 고칠 수 있게 할지 (지금은 두 사람 모두).
- 사진 원본 보관 여부 (지금은 1.5MB 넘으면 2048px 로 줄여 저장).

### 지금까지 한 것 (2026-11-13)

1단계 다듬기(이름표 모아 보기, 탭 글자, 안내 문구 자동 사라짐, 앱 디자인 확인 창, 일정 만든 사람), 3단계(테마·화면 모드 계정 저장, 취향 좋아요·댓글), 캘린더 앱 구독(ICS, 개인 일정은 각자 켤 때만), 링크 미리보기(유튜브·스포티파이 바로 재생). 모두 main 에 병합됨. 테스트 110개. 마이그레이션은 모델을 바꿀 때마다 늘었으니 맥 migrate 숫자는 MEMO 를 따른다.
