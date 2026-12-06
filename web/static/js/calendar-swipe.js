// 폰 달력(templates/couples/calendar.html 의 [data-cal-swipe]) 손짓 두 가지.
// 1) 좌우로 밀기: 왼쪽으로 밀면 다음 달, 오른쪽으로 밀면 전달. 달력이 손가락을 따라오다 넘어간다.
//    페이지를 새로 불러오면 서버(싱가포르)를 기다리느라 버벅여서, 앞뒤 달을 미리 받아 날짜 칸 양옆에
//    붙여 둔다. 밀면 옆 달이 함께 따라 들어오고, 손을 떼면 남은 거리만 미끄러진 뒤 내용을 바꿔 끼운다.
//    짧게 튕겨도 넘어간다. 받지 못하면 예전처럼 그 달 주소로 넘어간다.
// 2) 꾹 눌러 끌기: 날짜를 꾹 누른 채 다른 날까지 끌면 그 사이가 칠해지고, 손을 떼면
//    시작 날 팝업이 끝나는 날을 채운 채 열린다 (6일에서 7일로 끌면 6~7일 일정).
//    끌지 않고 떼면 예전처럼 그날 팝업. (calendar-popup.js 는 이 달력의 꾹 누르기를 맡지 않는다)
(function () {
  "use strict";
  var box = document.querySelector("[data-cal-swipe]");
  if (!box) return;
  var grid = box.querySelector(".days");
  var title = document.querySelector(".mobile-only .cal-head h1");
  var cells = [];
  function collect() { cells = Array.prototype.slice.call(grid.querySelectorAll("[data-date]")); }
  collect();
  var HOLD = 450;      // 꾹 누르기로 보는 시간 (ms)
  var SLOP = 10;       // 이만큼 움직이면 누르기가 아니라 밀기·스크롤
  var TURN = 60;       // 이만큼 밀면 달을 넘긴다
  var FLICK = .35;     // 짧아도 이보다 빠르게(px/ms) 튕기면 넘긴다
  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  var t = null; // { x, y, mode: "wait"|"swipe"|"scroll"|"select", from, to, timer }

  function cellAt(x, y) {
    var el = document.elementFromPoint(x, y);
    el = el && el.closest("[data-date]");
    return el && grid.contains(el) ? el : null;
  }
  function paint() {
    var a = cells.indexOf(t.from), b = cells.indexOf(t.to);
    var lo = Math.min(a, b), hi = Math.max(a, b);
    cells.forEach(function (c, i) {
      var on = i >= lo && i <= hi;
      c.classList.toggle("range", on);
      c.classList.toggle("range-s", on && i === lo);
      c.classList.toggle("range-e", on && i === hi);
    });
  }
  function clearPaint() {
    cells.forEach(function (c) { c.classList.remove("range", "range-s", "range-e"); });
    box.classList.remove("selecting");
  }
  // 넘기기: 날짜 칸(grid) 양옆에 전달·다음 달 칸(peek)을 붙여 둔 띠(track)를 손가락으로 민다.
  // 손을 떼면 남은 거리만 미끄러지고, 끝나면 내용만 바꿔 끼우고 띠를 제자리로 (눈에는 그대로).
  var GAP = 24; // 카드 안쪽 여백보다 넓게: 가만히 있을 때 옆 달이 비치지 않게
  var track = document.createElement("div");
  track.className = "days-track";
  grid.parentNode.insertBefore(track, grid);
  track.appendChild(grid);
  var peek = {};
  [-1, 1].forEach(function (side) {
    var el = document.createElement("div");
    el.className = "days peek";
    el.setAttribute("aria-hidden", "true");
    el.inert = true;
    el.style.transform = "translateX(calc(" + side * 100 + "% + " + side * GAP + "px))";
    track.appendChild(el);
    peek[side] = el;
  });
  function slide(dx, ms) {
    track.style.transition = ms ? "transform " + ms + "ms cubic-bezier(.2, .8, .2, 1)" : "none";
    track.style.transform = dx ? "translateX(" + dx + "px)" : "";
  }

  // 앞뒤 달 미리 받기: 주소 → Promise(달 조각)
  var pages = {};
  function load(url) {
    var abs = new URL(url, location.href).href;
    if (!pages[abs]) pages[abs] = fetch(abs, { credentials: "same-origin" })
      .then(function (r) {
        if (!r.ok || r.redirected) throw new Error(r.status);
        return r.text();
      })
      .then(function (html) {
        var doc = new DOMParser().parseFromString(html, "text/html");
        var nb = doc.querySelector("[data-cal-swipe]");
        var nt = doc.querySelector(".mobile-only .cal-head h1");
        if (!nb || !nt) throw new Error("no calendar");
        return { url: abs, title: nt.innerHTML, days: nb.querySelector(".days").innerHTML,
                 prev: nb.dataset.prev, next: nb.dataset.next };
      })
      .catch(function (err) { delete pages[abs]; throw err; });
    return pages[abs];
  }
  // 옆 달 칸 채우기 (받는 대로)
  function fillPeek(side) {
    var url = side > 0 ? box.dataset.next : box.dataset.prev;
    load(url).then(function (m) {
      var now = side > 0 ? box.dataset.next : box.dataset.prev;
      if (new URL(now, location.href).href === m.url) peek[side].innerHTML = m.days;
    }).catch(function () {});
  }
  fillPeek(1);
  fillPeek(-1);

  var turning = false;
  function turn(dir) {
    var url = dir > 0 ? box.dataset.next : box.dataset.prev;
    var shift = -dir * (grid.offsetWidth + GAP);
    turning = true;
    var ms = reduce ? 0 : 220;
    if (ms) slide(shift, ms);
    var moved = new Promise(function (ok) { setTimeout(ok, ms); });
    var page = load(url);
    page.then(function (m) { title.innerHTML = m.title; }).catch(function () {});
    Promise.all([page, moved]).then(function (res) {
      var m = res[0];
      var old = grid.innerHTML;
      grid.innerHTML = m.days;
      peek[-dir].innerHTML = old;
      peek[dir].innerHTML = "";
      // 복사해 온 칸에는 이전 칸의 '팝업 붙임' 표시가 남아 있으니 지우고 다시 붙인다
      grid.querySelectorAll("[data-popup-bound]").forEach(function (c) { c.removeAttribute("data-popup-bound"); });
      if (window.nosBindDayCells) window.nosBindDayCells(grid);
      slide(0, 0);
      box.dataset.prev = m.prev;
      box.dataset.next = m.next;
      collect();
      history.replaceState(history.state, "", m.url);
      turning = false;
      fillPeek(dir);
    }).catch(function () { location.href = url; });
  }

  box.addEventListener("touchstart", function (e) {
    if (e.touches.length !== 1 || turning) { t = null; return; }
    var p = e.touches[0];
    var cell = cellAt(p.clientX, p.clientY);
    t = { x: p.clientX, y: p.clientY, mode: "wait", from: cell, to: cell, timer: null,
          lx: p.clientX, lt: e.timeStamp, v: 0 };
    if (cell) t.timer = setTimeout(function () {
      if (!t || t.mode !== "wait") return;
      t.mode = "select";
      box.classList.add("selecting");
      if (navigator.vibrate) navigator.vibrate(10);
      paint();
    }, HOLD);
  }, { passive: true });

  box.addEventListener("touchmove", function (e) {
    if (!t) return;
    var p = e.touches[0], dx = p.clientX - t.x, dy = p.clientY - t.y;
    if (t.mode === "select") {
      e.preventDefault(); // 고르는 동안은 화면이 스크롤되지 않게
      var cell = cellAt(p.clientX, p.clientY);
      if (cell && cell !== t.to) { t.to = cell; paint(); }
      return;
    }
    if (t.mode === "wait") {
      if (Math.abs(dx) < SLOP && Math.abs(dy) < SLOP) return;
      clearTimeout(t.timer);
      t.mode = Math.abs(dx) > Math.abs(dy) ? "swipe" : "scroll";
    }
    if (t.mode === "swipe") {
      e.preventDefault();
      var dt = e.timeStamp - t.lt;
      if (dt > 0) t.v = (p.clientX - t.lx) / dt;
      t.lx = p.clientX; t.lt = e.timeStamp;
      if (!reduce) slide(dx, 0);
    }
  }, { passive: false });

  function end(e) {
    if (!t) return;
    var s = t; t = null;
    clearTimeout(s.timer);
    if (s.mode === "select") {
      if (e.cancelable) e.preventDefault(); // 뒤따르는 클릭으로 팝업이 한 번 더 열리지 않게
      var a = s.from.dataset.date, b = s.to.dataset.date;
      var start = a <= b ? s.from : s.to, last = a <= b ? b : a;
      clearPaint();
      if (e.type === "touchcancel" || !window.nosOpenDay) return;
      window.nosOpenDay(start.dataset.dayPopup, last !== start.dataset.date ? { end_date: last } : null);
      return;
    }
    if (s.mode !== "swipe") return;
    var dx = (e.changedTouches[0] ? e.changedTouches[0].clientX : s.x) - s.x;
    var flick = Math.abs(dx) >= 25 && Math.abs(s.v) >= FLICK && (s.v < 0) === (dx < 0);
    if (e.type !== "touchcancel" && (Math.abs(dx) >= TURN || flick)) {
      turn(dx < 0 ? 1 : -1);
    } else {
      slide(0, reduce ? 0 : 180);
    }
  }
  box.addEventListener("touchend", end);
  box.addEventListener("touchcancel", end);

  // 뒤로 가기로 돌아왔을 때 밀려 있던 달력을 제자리로
  window.addEventListener("pageshow", function () { slide(0, 0); clearPaint(); });
})();
