// 2초 영상 카메라 (templates/couples/clip_camera.html). 카메라 시험판(camera-lab.js)에서 확인한 방식:
// 카메라 화면과 상대 사진 스티커를 캔버스(720x960, 미리보기와 같은 3:4 구도)에 그리고 canvas.captureStream() + 마이크 소리를 2초 녹화한다.
// 녹화가 끝나면 바로 올린다. 실패하면 '다시 올리기'. 크기 한도와 하루 12개는 서버(couples/clips.py)가 다시 검사한다.
(function () {
  const root = document.querySelector("[data-cam]");
  if (!root) return;
  const $ = (s) => root.querySelector(s);
  const preview = $("[data-preview]");
  const view = $("[data-view]");
  const sticker = $("[data-sticker]");
  const avatar = $("[data-avatar]");
  const shot = $("[data-shot]");
  const flip = $("[data-flip]");
  const toast = $("[data-toast]");
  const help = $("[data-help]");
  const retry = $("[data-retry]");
  const save = $("[data-save]");
  const csrf = root.querySelector("input[name=csrfmiddlewaretoken]").value;
  const maxBytes = Number(root.dataset.maxBytes);
  const TYPES = ["video/mp4;codecs=avc1.42E01E,mp4a.40.2", "video/mp4", "video/webm;codecs=vp9,opus", "video/webm;codecs=vp8,opus", "video/webm"];
  const W = 720, H = 960, SECONDS = 2;
  let saved = null, openSeq = 0, stream = null, facing = "environment", left = Number(root.dataset.left), busy = false, pending = null, toastTimer = 0;

  function say(text, keep) {
    toast.textContent = text;
    toast.classList.add("on");
    clearTimeout(toastTimer);
    if (!keep) toastTimer = setTimeout(() => toast.classList.remove("on"), 2200);
  }
  function ready() {
    shot.disabled = !stream || busy || left <= 0;
    flip.disabled = !stream || busy;
  }

  // ---------- 카메라 ----------
  async function open() {
    const mine = ++openSeq;  // 여러 번 눌러도 마지막 열기만 반영한다
    help.hidden = true;
    if (stream) stream.getTracks().forEach((t) => t.stop());
    stream = null;
    ready();
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || !window.MediaRecorder) {
      showHelp("이 브라우저에서는 영상을 찍을 수 없어요. 사파리나 크롬으로 열어 주세요.");
      return;
    }
    let got;
    try {
      got = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: facing, width: { ideal: 1280 }, height: { ideal: 720 } },
        audio: true,
      });
    } catch (e) {
      if (mine !== openSeq) return;
      showHelp(e.name === "NotAllowedError"
        ? "카메라와 마이크를 쓸 수 있게 허락해 주세요. 아이폰은 설정 › 사파리(또는 NÓS) › 카메라·마이크에서 켤 수 있어요."
        : "카메라를 열지 못했어요. 다른 앱이 카메라를 쓰고 있으면 닫고 다시 열어 주세요.");
      return;
    }
    if (mine !== openSeq) { got.getTracks().forEach((t) => t.stop()); return; }
    stream = got;
    preview.srcObject = stream;
    preview.classList.toggle("mirror", facing === "user");
    ready();
    if (left <= 0) say("오늘은 다 남겼어요. 내일 또 만나요.", true);
  }
  function showHelp(text) {
    help.querySelector("[data-help-text]").textContent = text;
    help.hidden = false;
  }

  // ---------- 스티커: 상대 사진을 끌어 놓고, 끌어 옮기고, 화면 밖으로 빼면 지운다 ----------
  let stickerImg = null;
  if (sticker.dataset.src) { stickerImg = new Image(); stickerImg.src = sticker.dataset.src; }

  function placeAt(clientX, clientY) {
    const r = view.getBoundingClientRect();
    const w = sticker.offsetWidth || r.width * 0.24;
    const x = Math.min(Math.max(clientX - r.left - w / 2, 0), r.width - w);
    const y = Math.min(Math.max(clientY - r.top - w / 2, 0), r.height - w);
    sticker.style.left = (x / r.width * 100) + "%";
    sticker.style.top = (y / r.height * 100) + "%";
  }
  function inside(clientX, clientY) {
    const r = view.getBoundingClientRect();
    return clientX >= r.left && clientX <= r.right && clientY >= r.top && clientY <= r.bottom;
  }
  function dragFrom(el, e, onEnd) {
    e.preventDefault();
    el.setPointerCapture(e.pointerId);
    let moved = false;
    const move = (ev) => { moved = true; sticker.hidden = false; placeAt(ev.clientX, ev.clientY); };
    const up = (ev) => {
      el.removeEventListener("pointermove", move);
      el.removeEventListener("pointerup", up);
      el.removeEventListener("pointercancel", up);
      onEnd(moved, ev);
    };
    el.addEventListener("pointermove", move);
    el.addEventListener("pointerup", up);
    el.addEventListener("pointercancel", up);
  }
  if (avatar) {
    avatar.addEventListener("pointerdown", (e) => dragFrom(avatar, e, (moved, ev) => {
      if (!moved) {  // 누르기만 하면 오른쪽 위에 놓는다
        const r = view.getBoundingClientRect();
        sticker.hidden = false;
        placeAt(r.left + r.width * 0.78, r.top + r.height * 0.2);
      } else if (!inside(ev.clientX, ev.clientY)) {
        sticker.hidden = true;
      }
    }));
  }
  sticker.addEventListener("pointerdown", (e) => dragFrom(sticker, e, (moved, ev) => {
    if (moved && !inside(ev.clientX, ev.clientY)) sticker.hidden = true;
  }));

  // ---------- 캔버스에 그리기 ----------
  function drawFrame(ctx) {
    const vw = preview.videoWidth, vh = preview.videoHeight;
    if (vw && vh) {
      const k = Math.max(W / vw, H / vh), dw = vw * k, dh = vh * k;
      ctx.save();
      if (facing === "user") { ctx.translate(W, 0); ctx.scale(-1, 1); }  // 앞 카메라는 미리보기처럼 거울로
      ctx.drawImage(preview, (W - dw) / 2, (H - dh) / 2, dw, dh);
      ctx.restore();
    }
    if (sticker.hidden) return;
    const r = view.getBoundingClientRect(), s = sticker.getBoundingClientRect();
    const d = s.width / r.width * W, x = (s.left - r.left) / r.width * W, y = (s.top - r.top) / r.height * H;
    const cx = x + d / 2, cy = y + d / 2;
    ctx.save();
    ctx.beginPath(); ctx.arc(cx, cy, d / 2, 0, Math.PI * 2); ctx.fillStyle = "#fff"; ctx.fill();
    ctx.beginPath(); ctx.arc(cx, cy, d / 2 - 6, 0, Math.PI * 2); ctx.clip();
    if (stickerImg && stickerImg.complete && stickerImg.naturalWidth) {
      const iw = stickerImg.naturalWidth, ih = stickerImg.naturalHeight, k = Math.max(d / iw, d / ih);
      ctx.drawImage(stickerImg, cx - iw * k / 2, cy - ih * k / 2, iw * k, ih * k);
    } else {
      ctx.fillStyle = getComputedStyle(sticker).backgroundColor || "#CFCBFF";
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
    let running = true;
    const tick = () => {
      if (!running) return;
      drawFrame(ctx);
      if (preview.requestVideoFrameCallback) preview.requestVideoFrameCallback(tick);
      else requestAnimationFrame(tick);
    };
    tick();
    const out = canvas.captureStream(30);
    stream.getAudioTracks().forEach((t) => out.addTrack(t));
    return { out, stop: () => { running = false; out.getVideoTracks().forEach((t) => t.stop()); } };
  }

  // ---------- 찍기 ----------
  function record() {
    if (busy || !stream || left <= 0) return;
    const type = TYPES.find((t) => MediaRecorder.isTypeSupported(t)) || "";
    const cs = canvasStream();
    let rec;
    try {
      rec = new MediaRecorder(cs.out, Object.assign({ videoBitsPerSecond: 1000000, audioBitsPerSecond: 64000 }, type ? { mimeType: type } : {}));
    } catch (e) {
      cs.stop();
      say("녹화를 시작하지 못했어요.");
      return;
    }
    const chunks = [];
    rec.ondataavailable = (e) => { if (e.data && e.data.size) chunks.push(e.data); };
    rec.onstop = () => {
      cs.stop();
      root.classList.remove("rec");
      upload(new Blob(chunks, { type: (rec.mimeType || type || "video/mp4").split(";")[0] }));
    };
    busy = true;
    ready();
    save.hidden = true;  // 새로 찍으면 저장 버튼은 새 조각 것으로 바뀐다
    root.classList.add("rec");  // 고리가 2초 동안 차오른다 (CSS)
    rec.start();
    setTimeout(() => rec.state !== "inactive" && rec.stop(), SECONDS * 1000);
  }

  async function upload(blob) {
    pending = blob;
    retry.hidden = true;
    if (blob.size > maxBytes) { done(); say("영상이 너무 커요. 다시 찍어 주세요."); pending = null; return; }
    const form = new FormData();
    form.append("file", blob, blob.type.includes("webm") ? "clip.webm" : "clip.mp4");
    say("올리는 중…", true);
    try {
      const res = await fetch(root.dataset.upload, { method: "POST", body: form, headers: { "X-CSRFToken": csrf }, credentials: "same-origin" });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        pending = null;
        say(data.error || "올리지 못했어요.", true);
      } else {
        pending = null;
        offerSave(blob);
        left = data.left;
        say(left > 0 ? "남겼어요 · 오늘 " + data.total + "조각" : "남겼어요 · 오늘은 다 남겼어요", left <= 0);
      }
    } catch (e) {
      say("올리지 못했어요. 연결을 확인해 주세요.", true);
      retry.hidden = false;
    }
    done();
  }
  function done() { busy = false; ready(); }

  // ---------- 사진 앱에 저장 (올리기에 성공한 조각만) ----------
  function offerSave(blob) {
    const ext = blob.type.includes("webm") ? "webm" : "mp4";
    const stamp = new Date().toTimeString().slice(0, 8).replace(/:/g, "");
    saved = new File([blob], "nos-" + stamp + "." + ext, { type: blob.type || "video/" + ext });
    save.hidden = false;
  }
  save.addEventListener("click", async () => {
    if (!saved) return;
    // 아이폰·안드로이드: 공유 창에서 '비디오 저장'(사진 앱)을 고른다
    if (navigator.canShare && navigator.canShare({ files: [saved] })) {
      try {
        await navigator.share({ files: [saved] });
        return;
      } catch (e) {
        if (e.name === "AbortError") return;  // 공유 창을 닫았다
      }
    }
    // 공유 창이 없으면 파일로 내려받는다
    const url = URL.createObjectURL(saved);
    const a = document.createElement("a");
    a.href = url;
    a.download = saved.name;
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
    say("내려받았어요. 파일 앱이나 다운로드에서 볼 수 있어요.");
  });

  shot.addEventListener("click", record);
  flip.addEventListener("click", () => { facing = facing === "user" ? "environment" : "user"; open(); });
  retry.addEventListener("click", () => { if (pending && !busy) { busy = true; ready(); upload(pending); } });
  $("[data-retry-open]").addEventListener("click", open);
  document.addEventListener("visibilitychange", () => {
    // 다른 앱에 다녀오면 카메라가 꺼져 있을 수 있다
    if (document.visibilityState === "visible" && stream && stream.getVideoTracks().every((t) => t.readyState === "ended")) open();
  });
  open();
})();
