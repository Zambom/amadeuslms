/*
 * Aviso de expiração de sessão por inatividade.
 *
 * O servidor decide a expiração (amadeus/accounts/session.py). Esta página:
 * - conta o tempo localmente e, na hora do aviso, confirma no servidor (outra aba
 *   pode ter renovado a sessão);
 * - mostra o aviso com contagem regressiva e os botões "Continuar conectado" e "Sair";
 * - informa a atividade do usuário (teclado, mouse, rolagem, toque) ao servidor no
 *   máximo uma vez por minuto, como a v1. Com o aviso aberto, só os botões contam;
 * - ao chegar a zero, consulta o servidor, que encerra a sessão e grava o evento, e
 *   vai para a tela de login.
 */
(function () {
  "use strict";

  var root = document.getElementById("session-timeout");
  if (!root || !window.fetch) return;

  var cfg = {
    statusUrl: root.dataset.statusUrl,
    renewUrl: root.dataset.renewUrl,
    loginUrl: root.dataset.loginUrl,
    csrf: root.dataset.csrf,
    timeout: parseInt(root.dataset.timeout, 10),
    warning: parseInt(root.dataset.warning, 10),
  };
  var ACTIVITY_INTERVAL = 60 * 1000;
  var RETRY_DELAY = 30 * 1000;

  var dialog = root.querySelector("dialog");
  var countdown = root.querySelector("[data-countdown]");
  var countdownSr = root.querySelector("[data-countdown-sr]");
  var deadline = Date.now() + cfg.timeout * 1000;
  var lastReport = Date.now();
  var checkTimer = null;
  var tickTimer = null;
  var busy = false;

  function format(seconds) {
    var m = Math.floor(seconds / 60);
    var s = seconds % 60;
    return m + ":" + (s < 10 ? "0" : "") + s;
  }

  function remaining() {
    return Math.max(0, Math.round((deadline - Date.now()) / 1000));
  }

  function goToLogin(url) {
    var next = window.location.pathname + window.location.search;
    window.location.assign((url || cfg.loginUrl) + "?next=" + encodeURIComponent(next));
  }

  function schedule(delay) {
    clearTimeout(checkTimer);
    var ms = delay !== undefined ? delay : deadline - cfg.warning * 1000 - Date.now();
    checkTimer = setTimeout(check, Math.max(0, ms));
  }

  function tick() {
    // Só atualiza o contador; quem consulta o servidor é o agendamento em apply().
    countdown.textContent = format(remaining());
  }

  function showWarning() {
    if (dialog.open) return;
    tick();
    countdownSr.textContent = format(remaining()); // lido uma vez pelo leitor de tela
    if (typeof dialog.showModal === "function") dialog.showModal();
    else dialog.setAttribute("open", "");
    clearInterval(tickTimer);
    tickTimer = setInterval(tick, 1000);
  }

  function hideWarning() {
    clearInterval(tickTimer);
    if (dialog.open) dialog.close();
  }

  function apply(state) {
    if (!state.authenticated) {
      hideWarning();
      goToLogin(state.login_url);
      return;
    }
    cfg.warning = state.warning;
    deadline = Date.now() + state.remaining * 1000;
    if (state.remaining <= cfg.warning) {
      showWarning();
      // Consulta logo depois do fim do prazo; no mínimo 1 s entre consultas.
      schedule(Math.max(1000, state.remaining * 1000 + 250));
    } else {
      hideWarning();
      schedule();
    }
  }

  function request(method) {
    var headers = { Accept: "application/json" };
    if (method === "POST") headers["X-CSRFToken"] = cfg.csrf;
    return fetch(method === "POST" ? cfg.renewUrl : cfg.statusUrl, {
      method: method,
      headers: headers,
      credentials: "same-origin",
    }).then(function (response) {
      if (response.status !== 200 && response.status !== 401) throw new Error(response.status);
      return response.json();
    });
  }

  function check() {
    request("GET").then(apply, function () {
      schedule(RETRY_DELAY);
    });
  }

  function renew() {
    if (busy) return;
    busy = true;
    lastReport = Date.now();
    request("POST")
      .then(apply, function () {
        schedule(RETRY_DELAY);
      })
      .then(function () {
        busy = false;
      });
  }

  function onActivity() {
    if (dialog.open) return;
    if (Date.now() - lastReport >= ACTIVITY_INTERVAL) renew();
  }

  root.querySelector("[data-renew]").addEventListener("click", renew);
  dialog.addEventListener("cancel", function (event) {
    // Esc fecha o aviso só se renovar a sessão; nunca some sem ação.
    event.preventDefault();
    renew();
  });
  ["keydown", "mousedown", "mousemove", "wheel", "scroll", "touchstart"].forEach(function (name) {
    window.addEventListener(name, onActivity, { passive: true });
  });
  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState === "visible") check();
  });
  document.body.addEventListener("htmx:afterRequest", function () {
    // Requisições HTMX também renovam a sessão no servidor.
    lastReport = Date.now();
    deadline = Date.now() + cfg.timeout * 1000;
    schedule();
  });

  schedule();
})();
