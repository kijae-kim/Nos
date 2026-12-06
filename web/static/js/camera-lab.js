// 카메라 시험판 (버리는 코드, 2초 영상 4단계). 확인할 것: 카메라 열기, 2초 녹화, 형식(mp4/webm), 회전, 소리.
// 찍은 영상은 Blob URL 로 이 화면에서만 다시 튼다. 서버에 올리지 않는다.
// 스티커 새기기: 카메라 화면과 상대 사진 스티커를 캔버스에 그리고 canvas.captureStream() + 마이크 소리를 녹화한다.
// 아이폰에서 화질·초당 프레임·소리가 괜찮은지 본다 (2초 영상 설계 "스티커").
(function () {
  const $ = (s) => document.querySelector(s);
  const preview = $("[data-preview]");
  const status = $("[data-status]");
  const clipsEl = $("[data-clips]");
  const logEl = $("[data-log]");
  const view = $("[data-view]");
  const sticker = $("[data-sticker]");
  const burn = $("[data-burn]");
  const btn = { open: $("[data-open]"), flip: $("[data-flip]"), record: $("[data-record]"), copy: $("[data-copy]") };
  const TYPES = [
    "video/mp4;codecs=avc1.42E01E,mp4a.40.2",
    "video/mp4",
    "video/webm;codecs=vp9,opus",
    "video/webm;codecs=vp8,opus",
    "video/webm",
  ];
  let stream = null;
  let facing = "environment";
  let count = 0;
  const lines = [];

  function log(line) { lines.push(line); logEl.textContent = lines.join("\n"); }
  function say(text) { status.textContent = text; }

  function env() {
    const standalone = window.matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
    log("기기: " + navigator.userAgent);
    log("홈 화면 앱: " + (standalone ? "예" : "아니요") + " · 화면 " + screen.width + "x" + screen.height
        + " · 방향 " + ((screen.orientation && screen.orientation.type) || window.orientation));
    log("MediaRecorder: " + (window.MediaRecorder ? "있음" : "없음"));
    if (window.MediaRecorder) {
      log("지원 형식: " + TYPES.map((t) => t + (MediaRecorder.isTypeSupported(t) ? " ○" : " ×")).join(" | "));
    }
  }

  async function open() {
    if (stream) stream.getTracks().forEach((t) => t.stop());
    say("카메라를 여는 중이에요…");
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: facing, width: { ideal: 1280 }, height: { ideal: 720 } },
        audio: true,
      });
    } catch (e) {
      say("카메라를 열지 못했어요: " + e.name);
      log("열기 실패 (" + facing + "): " + e.name + " " + e.message);
      return;
    }
    preview.srcObject = stream;
    preview.classList.toggle("mirror", facing === "user");
    const v = stream.getVideoTracks()[0];
    const a = stream.getAudioTracks()[0];
    const s = v.getSettings();
    log("열림 (" + facing + "): " + s.width + "x" + s.height + " " + Math.round(s.frameRate || 0) + "fps, 소리 트랙 " + (a ? "있음" : "없음"));
    say(facing === "user" ? "앞 카메라예요." : "뒤 카메라예요.");
    btn.flip.disabled = false;
    btn.record.disabled = !window.MediaRecorder;
  }

  // ---------- 스티커: 끌어 옮기기 ----------
  let stickerImg = null;
  if (sticker.dataset.src) {
    stickerImg = new Image();
    stickerImg.src = sticker.dataset.src;
  }
  burn.addEventListener("change", () => { sticker.hidden = !burn.checked; });
  sticker.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    sticker.setPointerCapture(e.pointerId);
    const r = view.getBoundingClientRect();
    const w = sticker.offsetWidth;
    const move = (ev) => {
      const x = Math.min(Math.max(ev.clientX - r.left - w / 2, 0), r.width - w);
      const y = Math.min(Math.max(ev.clientY - r.top - w / 2, 0), r.height - w);
      sticker.style.left = (x / r.width * 100) + "%";
      sticker.style.top = (y / r.height * 100) + "%";
    };
    const up = () => { sticker.removeEventListener("pointermove", move); sticker.removeEventListener("pointerup", up); };
    sticker.addEventListener("pointermove", move);
    sticker.addEventListener("pointerup", up);
  });

  // ---------- 캔버스: 미리보기와 같은 구도(3:4, 가운데 잘라 채우기)로 그린다 ----------
  const W = 720, H = 960;
  function drawFrame(ctx) {
    const vw = preview.videoWidth, vh = preview.videoHeight;
    if (vw && vh) {
      const scale = Math.max(W / vw, H / vh);
      const dw = vw * scale, dh = vh * scale;
      ctx.save();
      if (facing === "user") { ctx.translate(W, 0); ctx.scale(-1, 1); }  // 앞 카메라는 미리보기처럼 거울로
      ctx.drawImage(preview, (W - dw) / 2, (H - dh) / 2, dw, dh);
      ctx.restore();
    }
    // 스티커: 화면에서 놓인 자리를 캔버스 비율로 옮긴다
    const r = view.getBoundingClientRect(), s = sticker.getBoundingClientRect();
    const x = (s.left - r.left) / r.width * W, y = (s.top - r.top) / r.height * H, d = s.width / r.width * W;
    const cx = x + d / 2, cy = y + d / 2, rad = d / 2;
    ctx.save();
    ctx.beginPath(); ctx.arc(cx, cy, rad, 0, Math.PI * 2); ctx.closePath();
    ctx.fillStyle = "#fff"; ctx.fill();
    ctx.beginPath(); ctx.arc(cx, cy, rad - 6, 0, Math.PI * 2); ctx.clip();
    if (stickerImg && stickerImg.complete && stickerImg.naturalWidth) {
      const iw = stickerImg.naturalWidth, ih = stickerImg.naturalHeight, k = Math.max(d / iw, d / ih);
      ctx.drawImage(stickerImg, cx - iw * k / 2, cy - ih * k / 2, iw * k, ih * k);
    } else {
      ctx.fillStyle = getComputedStyle(sticker).backgroundColor || "#8FE3EC";
      ctx.fillRect(x, y, d, d);
      ctx.fillStyle = "#fff";
      ctx.font = "700 " + Math.round(d * 0.42) + "px Pretendard, sans-serif";
      ctx.textAlign = "center"; ctx.textBaseline = "middle";
      ctx.fillText(sticker.dataset.initial || "?", cx, cy);
    }
    ctx.restore();
  }

  function canvasStream() {
    const canvas = document.createElement("canvas");
    canvas.width = W; canvas.height = H;
    const ctx = canvas.getContext("2d");
    let frames = 0, running = true;
    const tick = () => {
      if (!running) return;
      drawFrame(ctx); frames += 1;
      if (preview.requestVideoFrameCallback) preview.requestVideoFrameCallback(tick);
      else requestAnimationFrame(tick);
    };
    tick();
    const out = canvas.captureStream(30);
    stream.getAudioTracks().forEach((t) => out.addTrack(t));
    return { out, stop: () => { running = false; out.getVideoTracks().forEach((t) => t.stop()); return frames; } };
  }

  function record() {
    const type = TYPES.find((t) => MediaRecorder.isTypeSupported(t)) || "";
    const burning = burn.checked;
    let canvasRec = null;
    if (burning) {
      if (!HTMLCanvasElement.prototype.captureStream) { log("캔버스 녹화 없음 (captureStream 없음)"); return; }
      canvasRec = canvasStream();
    }
    let rec;
    try {
      rec = new MediaRecorder(burning ? canvasRec.out : stream, type ? { mimeType: type, videoBitsPerSecond: 2500000 } : { videoBitsPerSecond: 2500000 });
    } catch (e) {
      log("녹화 시작 실패" + (burning ? " (스티커)" : "") + ": " + e.name + " " + e.message);
      if (canvasRec) canvasRec.stop();
      return;
    }
    const chunks = [];
    const started = performance.now();
    rec.ondataavailable = (e) => { if (e.data && e.data.size) chunks.push(e.data); };
    rec.onstop = () => {
      const ms = performance.now() - started;
      const fps = canvasRec ? Math.round(canvasRec.stop() / (ms / 1000)) : null;
      const blob = new Blob(chunks, { type: rec.mimeType || type });
      addClip(blob, rec.mimeType || type, Math.round(ms), burning ? "스티커, 그린 프레임 " + fps + "fps" : "");
      btn.record.disabled = false;
      say("찍었어요. 아래에서 다시 틀어 보세요.");
    };
    btn.record.disabled = true;
    say("찍는 중… 2초");
    rec.start();
    setTimeout(() => rec.state !== "inactive" && rec.stop(), 2000);
  }

  function addClip(blob, mime, ms, extra) {
    count += 1;
    const n = count;
    const li = document.createElement("li");
    const video = document.createElement("video");
    video.controls = true;
    video.playsInline = true;
    video.src = URL.createObjectURL(blob);
    const info = document.createElement("p");
    info.className = "lab-status";
    li.append(video, info);
    clipsEl.prepend(li);
    const head = "조각 " + n + " (" + facing + (extra ? ", " + extra : "") + "): " + (mime || "형식 모름") + ", " + Math.round(blob.size / 1024) + "KB, 녹화 " + ms + "ms";
    info.textContent = head;
    video.addEventListener("loadedmetadata", () => {
      const line = head + ", 영상 " + video.videoWidth + "x" + video.videoHeight + ", 길이 " + (isFinite(video.duration) ? video.duration.toFixed(2) + "초" : "알 수 없음");
      info.textContent = line;
      log(line);
    }, { once: true });
    video.addEventListener("error", () => log("조각 " + n + " 재생 실패: " + (video.error && video.error.code)), { once: true });
  }

  btn.open.addEventListener("click", open);
  btn.flip.addEventListener("click", () => { facing = facing === "user" ? "environment" : "user"; open(); });
  btn.record.addEventListener("click", record);
  btn.copy.addEventListener("click", () => {
    const text = lines.join("\n");
    (navigator.clipboard ? navigator.clipboard.writeText(text) : Promise.reject())
      .then(() => say("결과를 복사했어요. 채팅에 붙여 넣어 주세요."))
      .catch(() => say("복사하지 못했어요. 아래 글을 길게 눌러 복사해 주세요."));
  });
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    say("이 브라우저에서는 카메라를 쓸 수 없어요.");
    btn.open.disabled = true;
  }
  env();
})();
