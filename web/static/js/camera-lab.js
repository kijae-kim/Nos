// 카메라 시험판 (버리는 코드, 2초 영상 4단계). 확인할 것: 카메라 열기, 2초 녹화, 형식(mp4/webm), 회전, 소리.
// 찍은 영상은 Blob URL 로 이 화면에서만 다시 튼다. 서버에 올리지 않는다.
(function () {
  const $ = (s) => document.querySelector(s);
  const preview = $("[data-preview]");
  const status = $("[data-status]");
  const clipsEl = $("[data-clips]");
  const logEl = $("[data-log]");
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

  function record() {
    const type = TYPES.find((t) => MediaRecorder.isTypeSupported(t)) || "";
    let rec;
    try {
      rec = new MediaRecorder(stream, type ? { mimeType: type, videoBitsPerSecond: 2500000 } : { videoBitsPerSecond: 2500000 });
    } catch (e) {
      log("녹화 시작 실패: " + e.name + " " + e.message);
      return;
    }
    const chunks = [];
    const started = performance.now();
    rec.ondataavailable = (e) => { if (e.data && e.data.size) chunks.push(e.data); };
    rec.onstop = () => {
      const blob = new Blob(chunks, { type: rec.mimeType || type });
      addClip(blob, rec.mimeType || type, Math.round(performance.now() - started));
      btn.record.disabled = false;
      say("찍었어요. 아래에서 다시 틀어 보세요.");
    };
    btn.record.disabled = true;
    say("찍는 중… 2초");
    rec.start();
    setTimeout(() => rec.state !== "inactive" && rec.stop(), 2000);
  }

  function addClip(blob, mime, ms) {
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
    const head = "조각 " + n + " (" + facing + "): " + (mime || "형식 모름") + ", " + Math.round(blob.size / 1024) + "KB, 녹화 " + ms + "ms";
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
