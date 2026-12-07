// 서비스 워커: 홈 화면 설치, 앱을 열 때 바로 뜨는 시작 화면, 기념일 알림(웹 푸시).
// 화면 내용은 저장하지 않는다. 저장하는 것은 개인 정보가 없는 시작 화면(/launch/) 하나뿐이다.
const LAUNCH_CACHE = "nos-launch-v1";
const LAUNCH_URL = "{% url 'launch' %}";

// 시작 화면을 새로 받아 저장한다 (실패하면 전에 저장한 것을 그대로 쓴다)
function saveLaunch() {
  return fetch(LAUNCH_URL, { credentials: "omit", cache: "no-store" })
    .then((res) => (res.ok ? caches.open(LAUNCH_CACHE).then((c) => c.put(LAUNCH_URL, res)) : null))
    .catch(() => null);
}

self.addEventListener("install", (event) => {
  self.skipWaiting();
  event.waitUntil(saveLaunch());
});
self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k.startsWith("nos-launch-") && k !== LAUNCH_CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

// 홈 화면 아이콘으로 앱을 열면(바깥에서 / 로 들어오면) 서버를 기다리지 않고 저장한 시작 화면을 먼저 보여 준다.
// 시작 화면이 곧바로 / 를 다시 부르는데, 그때는 같은 주소에서 온 요청(referrer)이라 그대로 서버로 간다.
// 앱 안에서 누른 링크·새로고침도 같은 주소에서 온 요청이라 지금처럼 서버로 간다.
function isAppOpen(request) {
  if (request.mode !== "navigate" || request.method !== "GET") return false;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin || url.pathname !== "/" || url.search) return false;
  if (!request.referrer) return true;
  try {
    return new URL(request.referrer).origin !== self.location.origin;
  } catch (e) {
    return true;
  }
}

self.addEventListener("fetch", (event) => {
  if (!isAppOpen(event.request)) return;
  event.respondWith(
    caches.match(LAUNCH_URL).then((saved) => {
      event.waitUntil(saveLaunch()); // 다음에 열 때를 위해 새로 받아 둔다 (테마 그림·정적 파일 주소가 바뀌었을 수 있다)
      return saved || fetch(event.request);
    })
  );
});

// 서버(notifications/push.py)가 보낸 알림을 띄운다. 내용: {title, body, url, tag}
self.addEventListener("push", (event) => {
  let data = {};
  try {
    data = event.data ? event.data.json() : {};
  } catch (e) {
    data = { body: event.data ? event.data.text() : "" };
  }
  const icon = "/static/icons/icon-192.png";
  event.waitUntil(
    self.registration.showNotification(data.title || "NÓS", {
      body: data.body || "",
      tag: data.tag,
      icon,
      badge: icon,
      data: { url: data.url || "/" },
    })
  );
});

// 알림을 누르면 열린 앱 창으로 가고, 없으면 새로 연다.
self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const url = new URL((event.notification.data && event.notification.data.url) || "/", self.location.origin).href;
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((windows) => {
      for (const win of windows) {
        if (new URL(win.url).origin === self.location.origin && "focus" in win) {
          // 이 서비스 워커가 다루지 않는 창이면 navigate 가 실패한다. 그때는 새 창으로 연다.
          return win
            .focus()
            .then((w) => (w && "navigate" in w ? w.navigate(url) : Promise.reject()))
            .catch(() => self.clients.openWindow(url));
        }
      }
      return self.clients.openWindow(url);
    })
  );
});
