// 결산: 한 장씩 넘겨 보기. 오른쪽 2/3 을 누르면 다음, 왼쪽 1/3 이면 이전. 방향키도 같다.
// 마지막 장면에서 다음으로 가면 결산 목록으로. JS 가 없으면 장면이 세로로 이어진다 (.recap 에 .paged 가 없을 때).
(function () {
  const root = document.querySelector(".recap");
  if (!root) return;
  const scenes = Array.from(root.querySelectorAll(".recap-scene"));
  const bars = root.querySelector(".recap-bars");
  if (!scenes.length) return;
  let index = 0;

  scenes.forEach(() => bars.appendChild(document.createElement("li")));
  root.classList.add("paged");

  function show(next) {
    if (next >= scenes.length) {
      location.href = root.dataset.done;
      return;
    }
    index = Math.max(0, next);
    scenes.forEach((scene, i) => {
      scene.classList.toggle("on", i === index);
      scene.setAttribute("aria-hidden", i === index ? "false" : "true");
    });
    Array.from(bars.children).forEach((bar, i) => bar.classList.toggle("seen", i <= index));
  }

  root.addEventListener("click", (event) => {
    if (event.target.closest("a, button")) return;
    const left = event.clientX < window.innerWidth / 3;
    show(index + (left ? -1 : 1));
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "ArrowRight" || event.key === " ") { event.preventDefault(); show(index + 1); }
    if (event.key === "ArrowLeft") show(index - 1);
    if (event.key === "Escape") location.href = root.dataset.done;
  });
  show(0);
})();
