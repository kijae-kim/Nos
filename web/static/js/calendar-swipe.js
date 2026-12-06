// 폰 달력(templates/couples/calendar.html 의 [data-cal-swipe]) 손짓 두 가지.
// 1) 좌우로 밀기: 왼쪽으로 밀면 다음 달, 오른쪽으로 밀면 전달. 달력이 손가락을 따라오다 넘어간다.
// 2) 꾹 눌러 끌기: 날짜를 꾹 누른 채 다른 날까지 끌면 그 사이가 칠해지고, 손을 떼면
//    시작 날 팝업이 끝나는 날을 채운 채 열린다 (6일에서 7일로 끌면 6~7일 일정).
//    끌지 않고 떼면 예전처럼 그날 팝업. (calendar-popup.js 는 이 달력의 꾹 누르기를 맡지 않는다)
(function () {
  "use strict";
  var box = document.querySelector("[data-cal-swipe]");
  if (!box) return;
  var grid = box.querySelector(".days");
  var cells = Array.prototype.slice.call(grid.querySelectorAll("[data-date]"));
  var HOLD = 450;      // 꾹 누르기로 보는 시간 (ms)
  var SLOP = 10;       // 이만큼 움직이면 누르기가 아니라 밀기·스크롤
  var TURN = 60;       // 이만큼 밀면 달을 넘긴다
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
  function slide(dx, animate) {
    grid.style.transition = animate ? "transform .22s ease, opacity .22s ease" : "none";
    grid.style.transform = dx ? "translateX(" + dx + "px)" : "";
    grid.style.opacity = dx ? String(Math.max(.35, 1 - Math.abs(dx) / 400)) : "";
  }

  box.addEventListener("touchstart", function (e) {
    if (e.touches.length !== 1) { t = null; return; }
    var p = e.touches[0];
    var cell = cellAt(p.clientX, p.clientY);
    t = { x: p.clientX, y: p.clientY, mode: "wait", from: cell, to: cell, timer: null };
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
      slide(reduce ? 0 : dx, false);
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
    if (e.type !== "touchcancel" && Math.abs(dx) >= TURN) {
      var url = dx < 0 ? box.dataset.next : box.dataset.prev;
      if (!reduce) slide(dx < 0 ? -grid.offsetWidth : grid.offsetWidth, true);
      location.href = url;
    } else {
      slide(0, true);
    }
  }
  box.addEventListener("touchend", end);
  box.addEventListener("touchcancel", end);

  // 뒤로 가기로 돌아왔을 때 밀려 있던 달력을 제자리로
  window.addEventListener("pageshow", function () { slide(0, false); clearPaint(); });
})();
