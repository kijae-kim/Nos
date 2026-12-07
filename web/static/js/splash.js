// 시작 화면의 점 물결 바탕. app.js(앱 화면)와 launch.js(앱을 열 때 먼저 뜨는 /launch/)가 같이 쓴다.
(function () {
  // 점들이 물결치는 바탕. 손가락이나 마우스를 움직이면 물결의 중심이 따라온다. 멈추는 함수를 돌려준다.
  window.nosDotField = function (canvas) {
    var ctx = canvas.getContext("2d");
    var dpr = window.devicePixelRatio || 1;
    var W = canvas.clientWidth, H = canvas.clientHeight, GAP = 22;
    canvas.width = W * dpr; canvas.height = H * dpr; ctx.scale(dpr, dpr);
    var cx = W / 2, cy = H / 2, tx = cx, ty = cy, frame = null, still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    var onMove = function (e) { tx = e.clientX; ty = e.clientY; };
    canvas.parentElement.addEventListener("pointermove", onMove);
    function draw(now) {
      var t = now / 1000;
      cx += (tx - cx) * 0.08; cy += (ty - cy) * 0.08;
      ctx.clearRect(0, 0, W, H);
      ctx.fillStyle = "#fff";
      for (var row = 0, y = GAP / 2; y < H; y += GAP * 0.866, row++) {
        for (var x = row % 2 ? GAP : GAP / 2; x < W; x += GAP) {
          var dist = Math.sqrt((x - cx) * (x - cx) + (y - cy) * (y - cy));
          var wave = 0.5 + 0.5 * Math.sin(dist * 0.05 - t * 2.4);
          var band = Math.exp(-Math.pow((dist - 210) / 70, 2)); // 로고와 글자 자리는 비우고 바깥에서 물결친다
          var amount = wave * band;
          ctx.globalAlpha = 0.12 + 0.45 * amount;
          ctx.beginPath(); ctx.arc(x, y, 0.8 + 3.2 * amount, 0, 6.2832); ctx.fill();
        }
      }
      if (!still) frame = requestAnimationFrame(draw);
    }
    frame = requestAnimationFrame(draw);
    return function () {
      still = true;
      if (frame) cancelAnimationFrame(frame);
      canvas.parentElement.removeEventListener("pointermove", onMove);
    };
  };
})();
