// 홈 질문 카드(다음 날 질문, 별의 질문): 남기면 결과로 바꾸고, 건너뛰면 지운다. 간직하기는 별만 바꾼다.
// JS 가 없으면 폼이 그대로 올라가 홈으로 돌아온다.
(function () {
  function buttons(card, on) { card.querySelectorAll("button").forEach((b) => { b.disabled = !on; }); }

  function fail(card) {
    buttons(card, true);
    alert("저장하지 못했어요. 잠시 뒤 다시 해 볼까요?");
  }

  function keep(card, button) {
    const body = new FormData();
    body.append("csrfmiddlewaretoken", card.querySelector("[name=csrfmiddlewaretoken]").value);
    button.disabled = true;
    fetch(button.formAction, { method: "POST", body, credentials: "same-origin" })
      .then((r) => { if (!r.ok || r.redirected) throw new Error(r.status); return r.json(); })
      .then((d) => {
        button.setAttribute("aria-pressed", d.kept ? "true" : "false");
        button.querySelector("span").textContent = d.kept ? "간직했어요" : "간직하기";
        button.disabled = false;
      })
      .catch(() => { button.disabled = false; alert("간직하지 못했어요. 잠시 뒤 다시 해 볼까요?"); });
  }

  function wire(card) {
    card.addEventListener("submit", (event) => {
      event.preventDefault();
      const submitter = event.submitter;
      if (submitter && submitter.hasAttribute("data-keep")) { keep(card, submitter); return; }
      const body = new FormData(card);
      if (submitter && submitter.name) body.append(submitter.name, submitter.value);
      buttons(card, false);
      fetch(card.action, { method: "POST", body, credentials: "same-origin" })
        .then((r) => {
          if (r.redirected) { location.href = r.url; return; } // 로그인이 끝났으면 로그인 화면으로
          if (r.status === 204) { card.remove(); return; }
          if (r.ok) return r.text().then((html) => { card.outerHTML = html; });
          if (r.status === 400) return r.json().then((d) => {
            let p = card.querySelector(".error");
            if (!p) { p = document.createElement("p"); p.className = "error"; card.querySelector(".day-card-actions").before(p); }
            p.textContent = d.error;
            buttons(card, true);
          });
          throw new Error(r.status);
        })
        .catch(() => fail(card));
    });
  }

  document.querySelectorAll("[data-day-card]").forEach(wire);
})();
