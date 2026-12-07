// 앱을 열 때 먼저 뜨는 쪽(/launch/, launch.html): 시작 화면을 보여 주며 곧바로 진짜 홈을 불러온다.
// 홈이 오면 브라우저가 이 쪽을 홈으로 바꾼다. 그 사이(서버·DB 가 깨는 동안) 시작 화면이 움직인다.
(function () {
  var splash = document.getElementById("splash");
  if (splash && window.nosDotField) window.nosDotField(splash.querySelector("canvas"));
  // 홈에서 시작 화면을 한 번 더 보이지 않게 (theme.js 가 이 값을 보고 정한다)
  try { sessionStorage.setItem("splashed", "1"); } catch (e) {}
  // 주소는 그대로 / 이다 (서비스 워커가 / 에 이 쪽을 돌려준다). 이 쪽에서 부르면 같은 주소에서 온 요청이라 서비스 워커가 서버로 보낸다
  var next = location.pathname === "/launch/" ? "/" : location.pathname + location.search;
  location.replace(next);
})();
