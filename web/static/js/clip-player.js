// 그날 영상 (templates/couples/clip_day.html): 조각을 찍은 순서대로 이어 튼다. 한 파일로 합치지 않고
// 다음 조각을 숨은 video 로 미리 불러 끊김을 줄인다. 소리가 있어 ▶ 를 눌러야 시작한다. 왼쪽·오른쪽을 누르면 이전·다음.
(function () {
  const root = document.querySelector("[data-player]");
  const data = root && root.querySelector("[data-items]");
  if (!data) return;
  const items = JSON.parse(data.textContent);
  const video = root.querySelector("[data-video]");
  const next = root.querySelector("[data-next]");
  const start = root.querySelector("[data-start]");
  const who = root.querySelector("[data-who]");
  const pos = root.querySelector("[data-pos]");
  const bars = root.querySelectorAll(".player-bars i");
  const del = root.querySelector("[data-delete]");
  let i = 0, playing = false;

  function show(n, play) {
    i = Math.max(0, Math.min(n, items.length - 1));
    const it = items[i];
    video.src = it.url;
    who.textContent = it.who + " · " + it.time;
    pos.textContent = i + 1;
    bars.forEach((b, k) => { b.classList.toggle("done", k < i); b.classList.toggle("now", k === i); });
    del.hidden = !it.del;
    if (it.del) del.action = it.del;
    if (items[i + 1]) next.src = items[i + 1].url;  // 다음 조각 미리 불러오기
    if (play) video.play().catch(() => { playing = false; start.hidden = false; });
  }

  start.addEventListener("click", () => {
    playing = true;
    start.hidden = true;
    if (i >= items.length - 1 && video.ended) show(0, true);
    else video.play().catch(() => { playing = false; start.hidden = false; });
  });
  video.addEventListener("ended", () => {
    if (i < items.length - 1) show(i + 1, playing);
    else { playing = false; start.hidden = false; bars.forEach((b) => b.classList.add("done")); }
  });
  video.addEventListener("click", () => {
    if (video.paused) start.click();
    else { video.pause(); playing = false; start.hidden = false; }
  });
  root.querySelector("[data-prev]").addEventListener("click", () => show(i - 1, playing));
  root.querySelector("[data-next-btn]").addEventListener("click", () => {
    if (i < items.length - 1) show(i + 1, playing);
  });
  del.addEventListener("submit", (e) => { if (!confirm("이 조각을 지울까요?")) e.preventDefault(); });
  show(0, false);
})();
