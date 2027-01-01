(function () {
  var css = document.createElement("style");
  css.textContent = [
    "#skill-timer{position:fixed;right:320px;top:110px;width:230px;z-index:50;overflow:hidden;display:none!important}",
    "#skill-timer.on{display:block!important;visibility:visible!important;opacity:1;pointer-events:auto}",
    ":where(#skill-timer.on){animation:tmIn .45s cubic-bezier(.2,1.3,.4,1)}",
    "#skill-timer.out{animation:tmOut .3s ease forwards!important}",
    "#skill-timer.min .sk-body{display:none}",
    "#skill-timer .sk-body{text-align:center;font-family:Bahnschrift,system-ui,sans-serif;color:#dff6ff;overflow:hidden}",
    "#tm-ring{position:relative;width:160px;height:160px;margin:4px auto 10px}",
    "#tm-ring svg{width:100%;height:100%;transform:rotate(-90deg)}",
    "#tm-ring circle{fill:none;stroke-width:7}",
    "#tm-bg{stroke:rgba(34,211,238,.15)}",
    "#tm-arc{stroke:#22d3ee;stroke-linecap:round;filter:drop-shadow(0 0 5px #22d3ee);transition:stroke-dashoffset .25s linear}",
    "#tm-time{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;font-size:32px;text-shadow:0 0 10px #22d3ee}",
    "#tm-label{min-height:16px;font-size:13px;opacity:.8}",
    "#skill-timer .tm-b{margin:8px 4px 0;padding:6px 14px;border-radius:10px;border:1px solid rgba(34,211,238,.45);background:rgba(3,14,18,.6);color:#bfe9ff}",
    "#skill-timer.ring #tm-ring{animation:tmPulse .8s ease-in-out infinite}",
    "#skill-timer.ring #tm-arc{stroke:#fbbf24;filter:drop-shadow(0 0 8px #fbbf24)}",
    "@keyframes tmIn{from{opacity:0;transform:translateY(-30px) scale(.9)}}",
    "@keyframes tmOut{to{opacity:0;transform:translateY(-30px) scale(.9)}}",
    "@keyframes tmPulse{50%{transform:scale(1.07)}}"
  ].join("");
  document.head.appendChild(css);

  var card = document.createElement("aside");
  card.id = "skill-timer";
  card.className = "skill-card";
  card.innerHTML = '<div class="sk-head" data-drag><span class="sk-title">TIMER</span><span class="sk-tools">' +
    '<button class="sk-btn" type="button" id="tm-min">&minus;</button>' +
    '<button class="sk-btn" type="button" id="tm-x">&times;</button></span></div>' +
    '<div class="sk-body"><div id="tm-ring"><svg viewBox="0 0 120 120"><circle id="tm-bg" cx="60" cy="60" r="52"/>' +
    '<circle id="tm-arc" cx="60" cy="60" r="52"/></svg><div id="tm-time"></div></div><div id="tm-label"></div>' +
    '<button class="tm-b" type="button" id="tm-pause">Pause</button><button class="tm-b" type="button" id="tm-stop">Cancel</button></div>';
  document.body.appendChild(card);
  if (window.makeDraggable) window.makeDraggable(card, "jarvis.card.timer");

  function $(id) { return card.querySelector(id); }
  var KEY = "jarvis.timer", LEN = 2 * Math.PI * 52;
  var st = null, tick = 0, chime = 0, hiding = 0, audio = null;
  $("#tm-arc").style.strokeDasharray = LEN;

  function send(text) {
    var box = document.getElementById("chat-input");
    var form = document.getElementById("chat-form");
    if (!box || !form) return;
    box.value = text;
    form.requestSubmit();
  }
  function beep() {
    try {
      audio = audio || new (window.AudioContext || window.webkitAudioContext)();
      audio.resume();
      [0, 0.22, 0.44].forEach(function (d) {
        var o = audio.createOscillator(), g = audio.createGain(), t = audio.currentTime + d;
        o.frequency.value = 880;
        g.gain.setValueAtTime(0.15, t);
        g.gain.exponentialRampToValueAtTime(0.001, t + 0.18);
        o.connect(g); g.connect(audio.destination);
        o.start(t); o.stop(t + 0.2);
      });
    } catch (e) {}
  }
  function quiet() { clearInterval(chime); chime = 0; card.classList.remove("ring"); }
  function show() { clearTimeout(hiding); card.classList.remove("out"); card.classList.add("on"); }
  function hide() {
    quiet(); clearInterval(tick); st = null; localStorage.removeItem(KEY);
    card.classList.add("out");
    hiding = setTimeout(function () { card.classList.remove("on", "out"); }, 320);
  }
  function left() { return st.paused ? st.left : Math.max(0, (st.end - Date.now()) / 1000); }
  function draw() {
    var s = Math.ceil(left()), h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60);
    function two(n) { return (n < 10 ? "0" : "") + n; }
    $("#tm-time").textContent = (h ? h + ":" : "") + two(m) + ":" + two(s % 60);
    $("#tm-arc").style.strokeDashoffset = LEN * (1 - (st.total ? left() / st.total : 0));
    $("#tm-label").textContent = st.label || (st.paused ? "Paused" : "");
    $("#tm-pause").textContent = st.paused ? "Resume" : "Pause";
  }
  function finish() {
    clearInterval(tick); localStorage.removeItem(KEY);
    card.classList.add("ring");
    $("#tm-arc").style.strokeDashoffset = 0;
    $("#tm-time").textContent = "DONE";
    var n = 0;
    beep();
    chime = setInterval(function () { beep(); if (++n > 4) { clearInterval(chime); } }, 1200);
    setTimeout(function () { send("timer finished"); }, 1000);
  }
  function run() {
    quiet(); clearInterval(tick); show(); draw();
    localStorage.setItem(KEY, JSON.stringify(st));
    tick = setInterval(function () {
      draw();
      if (!st.paused && left() <= 0) finish();
    }, 250);
  }
  function stop() { if (card.classList.contains("ring")) hide(); else send("cancel the timer"); }
  $("#tm-x").onclick = stop;
  $("#tm-stop").onclick = stop;
  $("#tm-min").onclick = function () { card.classList.toggle("min"); };
  $("#tm-pause").onclick = function () {
    if (st && !card.classList.contains("ring")) send((st.paused ? "resume" : "pause") + " the timer");
  };

  var before = window.fetch;
  window.fetch = function (input) {
    var p = before.apply(this, arguments);
    var url = typeof input === "string" ? input : (input && input.url) || "";
    if (url.indexOf("/chat") !== -1) {
      p.then(function (r) { return r.clone().json(); }).then(function (d) {
        var t = d && d.timer;
        if (!t || t.action === "done") return;
        if (!t.show) { hide(); return; }
        st = { total: t.total, left: t.left, end: Date.now() + t.left * 1000, paused: t.paused, label: t.label };
        run();
      }).catch(function () {});
    }
    return p;
  };

  try {
    var saved = JSON.parse(localStorage.getItem(KEY));
    if (saved && (saved.paused || saved.end > Date.now())) { st = saved; run(); }
  } catch (e) {}
})();
