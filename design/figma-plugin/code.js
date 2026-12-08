// NÓS 그날 기록 프로토타입 (피그마 개발용 플러그인, 앱과 별개)
// 질문 형식(다음 날 질문·별의 질문)과 셋로그 형식(2초 영상) 화면을 375x812 프레임으로 그리고,
// 버튼을 눌러 넘어가는 프로토타입 연결과 흐름 시작점을 만든다.
// 지금 열린 페이지의 기존 화면 오른쪽에 "그날 기록 프로토타입" 구역(섹션)으로 그린다. 다시 실행하면 그 구역만 새로 그린다.
// 색과 문구는 web/static/css/app.css(배 테마·라이트)와 web/templates/couples/_day_card.html, _star_card.html 을 따른다.

const PAGE_NAME = "그날 기록 프로토타입";
const W = 375, H = 812;

// 배 테마 라이트 토큰 (app.css 맨 위)
const C = {
  bg: "#E4EDFB", surface: "#FFFFFF", tile: "#F5F8FE", track: "#D9E3F6",
  text: "#141B3D", muted: "#5E6788", faint: "#9AA3BF",
  primary: "#2A45F5", accent: "#FF5A5F", highlight: "#FFD978", onPastel: "#141B3D",
  coral: "#FFA3A3", sky: "#8FE3EC", lav: "#CFCBFF",
  camBg: "#0E1016", camView: "#2A2F37", ringTrack: "#5C6068",
};
const ME = { name: "나", initial: "나", color: C.sky };
const PARTNER = { name: "민지", initial: "민", color: C.lav };

let F = null; // { regular, bold } 글꼴

// ---------- 기본 도구 ----------

function rgb(hex) {
  const n = parseInt(hex.slice(1), 16);
  return { r: ((n >> 16) & 255) / 255, g: ((n >> 8) & 255) / 255, b: (n & 255) / 255 };
}
function solid(hex, opacity) {
  return [{ type: "SOLID", color: rgb(hex), opacity: opacity === undefined ? 1 : opacity }];
}

async function pickFonts() {
  // 앱 글꼴은 Pretendard. 없으면 맥 기본 한글 글꼴, 그래도 없으면 Inter
  const list = await figma.listAvailableFontsAsync();
  const families = ["Pretendard", "Pretendard Variable", "Apple SD Gothic Neo", "Noto Sans KR", "Inter"];
  for (const fam of families) {
    const styles = list.filter((f) => f.fontName.family === fam).map((f) => f.fontName.style);
    if (!styles.length) continue;
    const regular = ["Regular", "Medium"].find((s) => styles.includes(s)) || styles[0];
    const bold = ["SemiBold", "Semibold", "Bold"].find((s) => styles.includes(s)) || regular;
    F = { regular: { family: fam, style: regular }, bold: { family: fam, style: bold } };
    await figma.loadFontAsync(F.regular);
    await figma.loadFontAsync(F.bold);
    return fam;
  }
  throw new Error("쓸 수 있는 글꼴이 없어요");
}

function text(str, o) {
  o = o || {};
  const t = figma.createText();
  t.fontName = o.bold ? F.bold : F.regular;
  t.characters = str;
  t.fontSize = o.size || 15;
  t.fills = solid(o.color || C.text, o.opacity);
  if (o.lh) t.lineHeight = { value: o.lh, unit: "PERCENT" };
  if (o.align) t.textAlignHorizontal = o.align;
  t.name = o.name || str.slice(0, 20);
  return t;
}

// 자동 배치 상자. pad 는 숫자, [세로, 가로], [위, 오른쪽, 아래, 왼쪽]
function box(name, o) {
  o = o || {};
  const f = figma.createFrame();
  f.name = name;
  f.layoutMode = o.dir || "VERTICAL";
  f.itemSpacing = o.gap || 0;
  const p = o.pad === undefined ? 0 : o.pad;
  const [pt, pr, pb, pl] = Array.isArray(p) ? (p.length === 2 ? [p[0], p[1], p[0], p[1]] : p) : [p, p, p, p];
  f.paddingTop = pt; f.paddingRight = pr; f.paddingBottom = pb; f.paddingLeft = pl;
  f.fills = o.fill ? solid(o.fill, o.opacity) : [];
  f.cornerRadius = o.radius || 0;
  f.primaryAxisSizingMode = "AUTO";
  f.counterAxisSizingMode = "AUTO";
  f.primaryAxisAlignItems = o.justify || "MIN";
  f.counterAxisAlignItems = o.cross || (f.layoutMode === "HORIZONTAL" ? "CENTER" : "MIN");
  f.clipsContent = false;
  return f;
}

// 자동 배치 부모에 넣는다. fill: 가로로 채우기, grow: 남는 칸 차지
function add(parent, child, o) {
  o = o || {};
  parent.appendChild(child);
  if (o.fill) child.layoutSizingHorizontal = "FILL";
  if (o.grow) child.layoutGrow = 1;
  return child;
}

function spacer() {
  const s = figma.createFrame();
  s.name = "spacer";
  s.fills = [];
  s.resize(1, 1);
  return s;
}

function circle(d, fill, label, o) {
  o = o || {};
  const f = figma.createFrame();
  f.name = o.name || "avatar";
  f.resize(d, d);
  f.cornerRadius = d / 2;
  f.fills = solid(fill, o.opacity);
  f.layoutMode = "HORIZONTAL";
  f.primaryAxisSizingMode = "FIXED";
  f.counterAxisSizingMode = "FIXED";
  f.primaryAxisAlignItems = "CENTER";
  f.counterAxisAlignItems = "CENTER";
  if (o.stroke) { f.strokes = solid(o.stroke); f.strokeWeight = o.strokeWeight || 2; }
  if (label) f.appendChild(text(label, { size: Math.round(d * 0.4), bold: true, color: o.labelColor || C.onPastel }));
  return f;
}

function vector(name, data, o) {
  o = o || {};
  const v = figma.createVector();
  v.name = name;
  v.vectorPaths = [{ windingRule: o.closed ? "NONZERO" : "NONE", data }];
  if (o.closed) { v.fills = solid(o.color || "#FFFFFF"); v.strokes = []; }
  else {
    v.fills = [];
    v.strokes = solid(o.color || "#FFFFFF");
    v.strokeWeight = o.weight || 2;
    v.strokeCap = "ROUND";
  }
  return v;
}

function star(size, filled) {
  const s = figma.createStar();
  s.name = "star";
  s.resize(size, size);
  s.pointCount = 5;
  s.innerRadius = 0.45;
  s.fills = filled ? solid(C.highlight) : [];
  s.strokes = solid(filled ? "#E9B949" : C.muted);
  s.strokeWeight = 1.5;
  return s;
}

// ---------- 프로토타입 연결 ----------

const reactions = new Map(); // node → reaction[]

function link(node, dest, o) {
  o = o || {};
  const r = {
    trigger: o.trigger || { type: "ON_CLICK" },
    actions: [{
      type: "NODE",
      destinationId: dest.id,
      navigation: "NAVIGATE",
      transition: o.instant ? null : {
        type: o.transition || "SMART_ANIMATE",
        easing: { type: o.easing || "EASE_OUT" },
        duration: o.duration || 0.3,
      },
      preserveScrollPosition: false,
      resetVideoPosition: false,
    }],
  };
  if (!reactions.has(node)) reactions.set(node, []);
  reactions.get(node).push(r);
}
function after(node, dest, seconds, o) {
  link(node, dest, Object.assign({ trigger: { type: "AFTER_TIMEOUT", timeout: seconds } }, o || {}));
}

async function applyLinks() {
  for (const [node, list] of reactions) await node.setReactionsAsync(list);
}

// ---------- 앱 화면 틀 ----------

function screen(name) {
  const s = figma.createFrame();
  s.name = name;
  s.resize(W, H);
  s.fills = solid(C.bg);
  s.clipsContent = true;
  s.layoutMode = "VERTICAL";
  s.primaryAxisSizingMode = "FIXED";
  s.counterAxisSizingMode = "FIXED";
  s.paddingTop = 56; s.paddingLeft = 20; s.paddingRight = 20; s.paddingBottom = 100;
  s.itemSpacing = 16;
  return s;
}

function tabBar(s) {
  const bar = box("탭", { dir: "HORIZONTAL", fill: C.surface, pad: [14, 24], justify: "SPACE_BETWEEN" });
  s.appendChild(bar);
  bar.layoutPositioning = "ABSOLUTE";
  bar.primaryAxisSizingMode = "FIXED";
  bar.counterAxisSizingMode = "FIXED";
  bar.resize(W, 84);
  bar.x = 0; bar.y = H - 84;
  bar.counterAxisAlignItems = "MIN";
  for (const t of ["캘린더", "추억", "홈", "메모", "앨범"]) {
    bar.appendChild(text(t, { size: 11, bold: t === "홈", color: t === "홈" ? C.primary : C.faint }));
  }
}

function homeTop(s) {
  const head = add(s, box("머리", { dir: "HORIZONTAL" }), { fill: true });
  add(head, text("NÓS", { size: 20, bold: true, color: C.primary }));
  add(head, spacer(), { grow: true });
  add(head, circle(32, ME.color, ME.initial, { name: "내 사진" }));
  const hero = add(s, box("D-day", { fill: C.primary, radius: 20, pad: 20, gap: 4 }), { fill: true });
  add(hero, text("우리 · D+412", { size: 24, bold: true, color: "#FFFFFF" }));
  add(hero, text("500일까지 88일 남았어요", { size: 13, color: "#FFFFFF", opacity: 0.8 }));
}

function card(s, name) {
  return add(s, box(name, { fill: C.surface, radius: 20, pad: 20, gap: 12 }), { fill: true });
}

function input(parent, placeholder) {
  const f = add(parent, box("입력", { fill: C.tile, radius: 12, pad: [13, 14] }), { fill: true });
  add(f, text(placeholder, { size: 15, color: C.faint }));
  return f;
}

function primaryBtn(label, fill, color) {
  const b = box(label, { dir: "HORIZONTAL", fill: fill || C.primary, radius: 12, pad: [12, 20], justify: "CENTER" });
  b.appendChild(text(label, { size: 15, bold: true, color: color || "#FFFFFF" }));
  return b;
}
function linkBtn(label) {
  const b = box(label, { dir: "HORIZONTAL", pad: [12, 8] });
  b.appendChild(text(label, { size: 15, color: C.muted }));
  return b;
}

function answerRow(parent, who, said) {
  const row = add(parent, box("답 · " + who.name, { dir: "HORIZONTAL", gap: 10, cross: "MIN" }), { fill: true });
  add(row, circle(28, who.color, who.initial));
  const col = add(row, box("말", { gap: 2 }), { fill: true }); // 가로 줄에서 FILL = 남는 폭 차지
  add(col, text(who.name, { size: 12, color: C.muted }));
  add(col, text(said, { size: 15, lh: 145 }), { fill: true });
  return row;
}

// ---------- 질문 형식: 다음 날 질문 ----------

function clipStrip(parent, title, sub) {
  // 다음 날 질문 카드 맨 위의 그날 영상 줄 (2초 영상 이후, 조각이 있을 때만)
  const strip = add(parent, box("그날 영상", { dir: "HORIZONTAL", fill: C.tile, radius: 14, pad: [10, 12], gap: 10 }), { fill: true });
  const thumb = figma.createRectangle();
  thumb.name = "첫 조각";
  thumb.resize(40, 40);
  thumb.cornerRadius = 8;
  thumb.fills = solid(C.coral);
  add(strip, thumb);
  const col = add(strip, box("글", { gap: 2 }), { grow: true });
  add(col, text(title, { size: 14, bold: true }));
  add(col, text(sub, { size: 12, color: C.muted }));
  const play = add(strip, circle(32, C.primary, null, { name: "재생" }));
  play.appendChild(vector("재생 표시", "M 0 0 L 10 6 L 0 12 Z", { closed: true }));
  return strip;
}

function dayQuestionHome() {
  const s = screen("A1 홈 · 다음 날 질문");
  homeTop(s);
  const c = card(s, "다음 날 질문 카드");
  const strip = clipStrip(c, "어제 · 성수 저녁", "두 사람 7조각 · 14초");
  add(c, text("제일 웃겼던 일은?", { size: 20, bold: true }), { fill: true });
  input(c, "한 단어도 괜찮아요");
  add(c, text(PARTNER.name + "가 남겼어요. 쓰면 함께 열려요.", { size: 13, color: C.muted }), { fill: true });
  const actions = add(c, box("버튼", { dir: "HORIZONTAL", gap: 4, justify: "MAX" }), { fill: true });
  add(actions, linkBtn("건너뛰기"));
  const save = add(actions, primaryBtn("남기기"));
  tabBar(s);
  return { s, strip, save };
}

function dayQuestionResult() {
  const s = screen("A2 홈 · 다음 날 질문 · 함께 열림");
  homeTop(s);
  const c = card(s, "다음 날 질문 결과");
  add(c, text("제일 웃겼던 일은?", { size: 20, bold: true }), { fill: true });
  answerRow(c, ME, "횡단보도 앞에서 둘이 동시에 우산 편 거");
  answerRow(c, PARTNER, "우산 두 개 들고 나왔는데 둘 다 내 거였던 거");
  tabBar(s);
  return { s };
}

// ---------- 질문 형식: 별의 질문 (배 테마 이름은 '병 속 편지') ----------

function starHead(parent) {
  const head = add(parent, box("머리", { dir: "HORIZONTAL", gap: 6 }));
  add(head, star(16, true));
  add(head, text("병 속 편지", { size: 13, bold: true, color: C.primary }));
}

function starQuestionHome(kept) {
  const s = screen(kept ? "B1k 홈 · 별의 질문 · 간직함" : "B1 홈 · 별의 질문");
  homeTop(s);
  const c = card(s, "별의 질문 카드");
  starHead(c);
  const quote = add(c, box("인용", { gap: 4 }), { fill: true });
  add(quote, text("“별 하나에 추억과 / 별 하나에 사랑과”", { size: 14, color: C.muted, lh: 150 }), { fill: true });
  add(quote, text("「별 헤는 밤」 윤동주", { size: 12, color: C.faint }));
  add(c, text("우리 추억 가운데 별 하나를 고른다면 어떤 날이에요?", { size: 20, bold: true, lh: 140 }), { fill: true });
  input(c, "한 단어도 괜찮아요");
  const actions = add(c, box("버튼", { dir: "HORIZONTAL", gap: 4 }), { fill: true });
  const keep = add(actions, box(kept ? "간직했어요" : "간직하기", { dir: "HORIZONTAL", gap: 4, pad: [12, 4] }));
  add(keep, star(16, kept));
  add(keep, text(kept ? "간직했어요" : "간직하기", { size: 15, color: kept ? C.text : C.muted, bold: kept }));
  add(actions, spacer(), { grow: true });
  add(actions, linkBtn("건너뛰기"));
  const save = add(actions, primaryBtn("남기기"));
  tabBar(s);
  return { s, keep, save };
}

function starQuestionResult() {
  const s = screen("B2 홈 · 별의 질문 · 남긴 뒤");
  homeTop(s);
  const c = card(s, "별의 질문 결과");
  starHead(c);
  add(c, text("우리 추억 가운데 별 하나를 고른다면 어떤 날이에요?", { size: 20, bold: true, lh: 140 }), { fill: true });
  const mine = add(c, box("내 답", { fill: C.tile, radius: 12, pad: [12, 14] }), { fill: true });
  add(mine, text("비 오던 성수, 우산 하나로 걸었던 날", { size: 15, lh: 145 }), { fill: true });
  add(c, text("남겼어요. " + PARTNER.name + "가 쓰면 함께 열려요.", { size: 13, color: C.muted }), { fill: true });
  const more = add(c, box("다시 보기", { dir: "HORIZONTAL", pad: [6, 0] }));
  add(more, text("우리 › 별의 질문에서 다시 볼 수 있어요 ›", { size: 13, bold: true, color: C.primary }));
  tabBar(s);
  return { s, more };
}

function starList() {
  const s = screen("B3 우리 › 별의 질문");
  s.paddingBottom = 24;
  const head = add(s, box("머리", { dir: "HORIZONTAL", gap: 12 }), { fill: true });
  const back = add(head, circle(36, C.surface, "‹", { name: "뒤로", labelColor: C.text }));
  add(head, text("별의 질문", { size: 18, bold: true }));

  add(s, text("우리가 모은 문장", { size: 15, bold: true }));
  const k = card(s, "간직한 질문");
  const kr = add(k, box("줄", { dir: "HORIZONTAL", gap: 6 }));
  add(kr, star(14, true));
  add(kr, text("둘 다 간직했어요 · 12월 2일", { size: 12, color: C.muted }));
  add(k, text("“하늘을 우러러 / 한 점 부끄럼이 없기를”", { size: 13, color: C.muted }), { fill: true });
  add(k, text("요즘 나에게 떳떳하고 싶은 건 뭐예요?", { size: 16, bold: true }), { fill: true });
  answerRow(k, ME, "약속 시간 지키기");
  answerRow(k, PARTNER, "운동 다시 시작한 거");

  add(s, text("지난 질문", { size: 15, bold: true }));
  const p = card(s, "지난 질문");
  add(p, text("11월 25일", { size: 12, color: C.muted }));
  add(p, text(PARTNER.name + "와 처음 손잡았던 날, 기억나요?", { size: 16, bold: true }), { fill: true });
  answerRow(p, ME, "영화관 나오는 계단");
  add(p, text(PARTNER.name + "가 남겼어요 · 함께 열리기를 기다려요", { size: 13, color: C.muted }), { fill: true });
  return { s, back };
}

// ---------- 셋로그 형식: 2초 영상 ----------

function clipHome(withEvent) {
  const s = screen(withEvent ? "C1 홈 · 2초 영상 · 일정 있는 날" : "C2 홈 · 2초 영상 · 일정 없는 날");
  homeTop(s);
  const c = card(s, "기록 카드");
  const color = withEvent ? C.coral : ME.color;
  const tag = add(c, box("색", { dir: "HORIZONTAL", gap: 8 }));
  add(tag, circle(10, color, null, { name: "색 점" }));
  add(tag, text(withEvent ? "@데이트" : "내 색", { size: 13, color: C.muted }));
  if (withEvent) {
    add(c, text("성수 저녁", { size: 18, bold: true }));
    const meta = add(c, box("오늘", { dir: "HORIZONTAL", gap: 6 }), { fill: true });
    add(meta, text("19:00 · ", { size: 13, color: C.muted }));
    const watch = add(meta, box("지금까지", { dir: "HORIZONTAL" }));
    add(watch, text("오늘 3조각 ▶", { size: 13, bold: true, color: C.primary }));
    var watchBtn = watch;
  } else {
    add(c, text("지금 이 순간, 남겨 둘까요?", { size: 18, bold: true }), { fill: true });
    add(c, text("일정 없이 남겨요", { size: 13, color: C.muted }));
  }
  const rec = add(c, primaryBtn("기록하기", color, C.onPastel), { fill: true });
  tabBar(s);
  return { s, rec, watch: watchBtn };
}

// 카메라 화면. p: 고리가 찬 정도(0~1), sticker: 상대 사진 스티커를 놓았는지, saved: 남긴 직후 안내
function camera(name, o) {
  const s = figma.createFrame();
  s.name = name;
  s.resize(W, H);
  s.fills = solid(C.camBg);
  s.clipsContent = true;

  const view = figma.createRectangle();
  view.name = "카메라 화면";
  view.resize(W, 640);
  view.fills = solid(C.camView);
  view.bottomLeftRadius = 24; view.bottomRightRadius = 24;
  s.appendChild(view);

  const close = circle(36, "#000000", null, { name: "닫기", opacity: 0.35 });
  close.appendChild(vector("x", "M 0 0 L 12 12 M 12 0 L 0 12"));
  s.appendChild(close); close.x = 16; close.y = 52;

  const chip = box("칩", { dir: "HORIZONTAL", gap: 6, pad: [8, 12], radius: 99, fill: "#000000", opacity: 0.35 });
  chip.appendChild(circle(8, o.color, null, { name: "색 점" }));
  chip.appendChild(text(o.chip, { size: 13, color: "#FFFFFF" }));
  s.appendChild(chip); chip.x = 62; chip.y = 54;

  if (o.sticker) {
    const st = circle(84, PARTNER.color, PARTNER.initial, { name: "스티커", stroke: "#FFFFFF", strokeWeight: 4 });
    s.appendChild(st); st.x = 252; st.y = 150;
  }

  const toast = text(o.saved ? "남겼어요 · 오늘 " + o.count + "조각" : " ", { size: 13, color: "#FFFFFF", name: "안내" });
  s.appendChild(toast); toast.x = (W - toast.width) / 2; toast.y = 600;

  // 아래 줄: 상대 사진 · 촬영 · 전환
  const av = circle(56, PARTNER.color, PARTNER.initial, { name: "상대 사진", stroke: "#FFFFFF" });
  s.appendChild(av); av.x = 36; av.y = 692;
  const avLabel = text("끌어 놓기", { size: 11, color: C.faint });
  s.appendChild(avLabel); avLabel.x = 64 - avLabel.width / 2; avLabel.y = 756;

  const shutter = figma.createFrame();
  shutter.name = "촬영 버튼";
  shutter.resize(88, 88);
  shutter.fills = [];
  const track = figma.createEllipse();
  track.name = "고리";
  track.resize(88, 88);
  track.fills = solid(C.ringTrack);
  track.arcData = { startingAngle: 0, endingAngle: 2 * Math.PI, innerRadius: 0.86 };
  shutter.appendChild(track);
  const ring = figma.createEllipse();
  ring.name = "채움";
  ring.resize(88, 88);
  ring.fills = solid(o.color);
  const start = -Math.PI / 2;
  ring.arcData = { startingAngle: start, endingAngle: start + Math.max(o.p, 0.001) * 2 * Math.PI, innerRadius: 0.86 };
  shutter.appendChild(ring);
  const dot = figma.createEllipse();
  dot.name = "흰 원";
  dot.resize(70, 70);
  dot.fills = solid("#FFFFFF");
  shutter.appendChild(dot); dot.x = 9; dot.y = 9;
  s.appendChild(shutter); shutter.x = (W - 88) / 2; shutter.y = 676;
  const shotLabel = text("촬영", { size: 13, color: "#FFFFFF" });
  s.appendChild(shotLabel); shotLabel.x = (W - shotLabel.width) / 2; shotLabel.y = 770;

  const flip = circle(48, "#FFFFFF", null, { name: "전환", opacity: 0.14 });
  flip.appendChild(vector("전환 표시",
    "M 2 9 C 2 4 6 1 11 1 C 14 1 16 2 18 4 M 18 4 L 18 0 M 18 4 L 14 4 M 20 11 C 20 16 16 19 11 19 C 8 19 6 18 4 16 M 4 16 L 4 20 M 4 16 L 8 16"));
  s.appendChild(flip); flip.x = W - 36 - 48 - 4; flip.y = 696;
  const flipLabel = text("전환", { size: 11, color: C.faint });
  s.appendChild(flipLabel); flipLabel.x = flip.x + 24 - flipLabel.width / 2; flipLabel.y = 756;

  return { s, close, av, shutter };
}

function playback() {
  // 그날 영상: 두 사람의 조각을 시간순으로 이어 튼다 (한 파일로 합치지 않는다)
  const s = figma.createFrame();
  s.name = "C9 그날 영상";
  s.resize(W, H);
  s.fills = solid(C.camBg);
  const view = figma.createRectangle();
  view.name = "조각";
  view.resize(W, H);
  view.fills = solid(C.camView);
  s.appendChild(view);
  const n = 7, gap = 4, w = (W - 32 - gap * (n - 1)) / n;
  for (let i = 0; i < n; i++) {
    const bar = figma.createRectangle();
    bar.name = "조각 " + (i + 1);
    bar.resize(w, 3);
    bar.cornerRadius = 2;
    bar.fills = solid("#FFFFFF", i < 3 ? 1 : 0.35);
    s.appendChild(bar); bar.x = 16 + i * (w + gap); bar.y = 52;
  }
  const who = box("찍은 사람", { dir: "HORIZONTAL", gap: 6 });
  who.appendChild(circle(22, PARTNER.color, PARTNER.initial));
  who.appendChild(text(PARTNER.name + " · 19:12", { size: 12, color: "#FFFFFF" }));
  s.appendChild(who); who.x = 16; who.y = 66;
  const close = circle(36, "#000000", null, { name: "닫기", opacity: 0.35 });
  close.appendChild(vector("x", "M 0 0 L 12 12 M 12 0 L 0 12"));
  s.appendChild(close); close.x = W - 52; close.y = 62;
  const cap = text("성수 저녁 · 3 / 7", { size: 13, color: "#FFFFFF" });
  s.appendChild(cap); cap.x = 16; cap.y = H - 60;
  return { s, close };
}

// ---------- 배치와 실행 ----------

function label(str, x, y) {
  const t = text(str, { size: 28, bold: true, color: C.text });
  t.x = x; t.y = y;
  return t;
}

async function main() {
  const fam = await pickFonts();

  const page = figma.currentPage;
  for (const old of page.children.filter((n) => n.name === PAGE_NAME)) old.remove();
  const existing = page.children;
  const right = existing.length ? Math.max(...existing.map((n) => n.x + n.width)) : 0;
  const top = existing.length ? Math.min(...existing.map((n) => n.y)) : 0;
  const before = new Set(existing.map((n) => n.id));

  const GAP = 60, ROW = 1000;
  function place(frames, row) {
    frames.forEach((f, i) => { f.x = i * (W + GAP); f.y = row * ROW + 80; });
  }

  // 질문 형식
  const a1 = dayQuestionHome(), a2 = dayQuestionResult();
  const b1 = starQuestionHome(false), b1k = starQuestionHome(true), b2 = starQuestionResult(), b3 = starList();
  // 셋로그 형식
  const c1 = clipHome(true), c2 = clipHome(false);
  const coral = { color: C.coral, chip: "@데이트 · 성수 저녁" };
  const mine = { color: ME.color, chip: "내 색" };
  const cam = camera("C3 카메라", Object.assign({ p: 0 }, coral));
  const rec = camera("C4 촬영 중", Object.assign({ p: 1 }, coral));
  const saved = camera("C5 남겼어요", Object.assign({ p: 0, saved: true, count: 4 }, coral));
  const camS = camera("C6 카메라 · 스티커", Object.assign({ p: 0, sticker: true }, coral));
  const recS = camera("C7 촬영 중 · 스티커", Object.assign({ p: 1, sticker: true }, coral));
  const savedS = camera("C8 남겼어요 · 스티커", Object.assign({ p: 0, sticker: true, saved: true, count: 4 }, coral));
  const camM = camera("C3m 카메라 · 내 색", Object.assign({ p: 0 }, mine));
  const recM = camera("C4m 촬영 중 · 내 색", Object.assign({ p: 1 }, mine));
  const savedM = camera("C5m 남겼어요 · 내 색", Object.assign({ p: 0, saved: true, count: 1 }, mine));
  const play = playback();

  place([a1.s, a2.s], 0);
  place([b1.s, b1k.s, b2.s, b3.s], 1);
  place([c1.s, cam.s, rec.s, saved.s, camS.s, recS.s, savedS.s, play.s], 2);
  place([c2.s, camM.s, recM.s, savedM.s], 3);
  label("질문 형식 · 다음 날 질문", 0, 0);
  label("질문 형식 · 별의 질문 (병 속 편지)", 0, ROW);
  label("셋로그 형식 · 2초 영상 (일정 있는 날: 일정 색)", 0, ROW * 2);
  label("셋로그 형식 · 2초 영상 (일정 없는 날: 내 색)", 0, ROW * 3);

  // 다음 날 질문
  link(a1.save, a2.s);
  link(a1.strip, play.s, { transition: "DISSOLVE" });
  // 별의 질문
  link(b1.keep, b1k.s);
  link(b1k.keep, b1.s);
  link(b1.save, b2.s);
  link(b1k.save, b2.s);
  link(b2.more, b3.s, { transition: "DISSOLVE" });
  link(b3.back, b2.s, { transition: "DISSOLVE" });
  // 2초 영상: 고리가 2초 동안 차오르고(스마트 애니메이트, 일정한 속도) 바로 남겼어요 → 1.5초 뒤 다시 카메라
  const flows = [
    [cam, rec, saved, c1.s],
    [camS, recS, savedS, c1.s],
    [camM, recM, savedM, c2.s],
  ];
  for (const [c, r, sv, home] of flows) {
    link(c.shutter, r.s, { easing: "LINEAR", duration: 2 });
    after(r.s, sv.s, 0.01, { transition: "DISSOLVE", duration: 0.2 });
    after(sv.s, c.s, 1.5, { transition: "DISSOLVE", duration: 0.3 });
    link(c.close, home, { transition: "DISSOLVE" });
  }
  link(cam.av, camS.s, { trigger: { type: "ON_DRAG" } });
  link(c1.rec, cam.s, { transition: "DISSOLVE" });
  link(c1.watch, play.s, { transition: "DISSOLVE" });
  link(c2.rec, camM.s, { transition: "DISSOLVE" });
  link(play.close, c1.s, { transition: "DISSOLVE" });

  await applyLinks();

  // 이번에 만든 것을 한 구역으로 묶어 기존 화면 오른쪽에 둔다
  const made = page.children.filter((n) => !before.has(n.id));
  const section = figma.createSection();
  section.name = PAGE_NAME;
  const PAD = 120;
  for (const n of made) { section.appendChild(n); n.x += PAD; n.y += PAD; }
  const w = Math.max(...made.map((n) => n.x + n.width)) + PAD;
  const h = Math.max(...made.map((n) => n.y + n.height)) + PAD;
  section.resizeWithoutConstraints(w, h);
  section.x = right + 400;
  section.y = top;

  // 흐름 시작점은 기존 것을 두고 덧붙인다 (다시 실행하면 같은 이름은 바꾼다)
  const starts = [
    { nodeId: a1.s.id, name: "다음 날 질문" },
    { nodeId: b1.s.id, name: "별의 질문" },
    { nodeId: c1.s.id, name: "2초 영상 · 일정 있는 날" },
    { nodeId: c2.s.id, name: "2초 영상 · 일정 없는 날" },
  ];
  // 피그마는 같은 프레임이 두 번 들어가면 받지 않는다: 프레임마다 하나만 남기고, 없어진 프레임은 뺀다
  const names = new Set(starts.map((f) => f.name));
  const byNode = new Map();
  for (const f of page.flowStartingPoints || []) {
    if (names.has(f.name) || byNode.has(f.nodeId)) continue;
    if (!(await figma.getNodeByIdAsync(f.nodeId))) continue;
    byNode.set(f.nodeId, f);
  }
  for (const f of starts) byNode.set(f.nodeId, f);
  page.flowStartingPoints = [...byNode.values()];

  figma.currentPage.selection = [section];
  figma.viewport.scrollAndZoomIntoView([section]);
  const count = made.filter((n) => n.type === "FRAME").length;
  figma.closePlugin("화면 " + count + "개를 오른쪽 '" + PAGE_NAME + "' 구역에 그렸어요 (글꼴: " + fam + "). ▶ 옆 흐름에서 골라 보세요.");
}

main().catch((e) => {
  const msg = "만들지 못했어요: " + (e && e.message ? e.message : e);
  console.error(e);
  figma.notify(msg, { error: true, timeout: 15000 });
  setTimeout(() => figma.closePlugin(), 15000);
});
