// 홈 다음 날 질문 카드: 남기면 결과로 바꾸고, 건너뛰면 지운다. JS 가 없으면 폼이 그대로 올라가 홈으로 돌아온다.
(function () {
  const card = document.querySelector("[data-day-card]");
  if (!card) return;
  card.addEventListener("submit", (event) => {
    event.preventDefault();
    const submitter = event.submitter;
    const body = new FormData(card);
    if (submitter && submitter.name) body.append(submitter.name, submitter.value);
    card.querySelectorAll("button").forEach((b) => { b.disabled = true; });
    fetch(card.action, { method: "POST", body, credentials: "same-origin" })
      .then((r) => {
        if (r.redirected) { location.href = r.url; return; } // 로그인이 끝났으면 로그인 화면으로
        if (r.status === 204) { card.remove(); return; }
        if (r.ok) return r.text().then((html) => { card.outerHTML = html; });
        if (r.status === 400) return r.json().then((d) => {
          let p = card.querySelector(".error");
          if (!p) { p = document.createElement("p"); p.className = "error"; card.querySelector(".day-card-actions").before(p); }
          p.textContent = d.error;
          card.querySelectorAll("button").forEach((b) => { b.disabled = false; });
        });
        throw new Error(r.status);
      })
      .catch(() => {
        card.querySelectorAll("button").forEach((b) => { b.disabled = false; });
        alert("저장하지 못했어요. 잠시 뒤 다시 해 볼까요?");
      });
  });
})();
