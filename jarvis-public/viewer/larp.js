(function () {
  var E = "\u20ac", on = false, asked = 0, music = false, worth = 0, timers = [], root = null, raf = 0, ac = null;
  var START = 2400000000, nativeFetch = window.fetch;

  var css = document.createElement("style");
  css.textContent =
    "body>*:not(#larp):not(script):not(style){transition:filter 1.4s}" +
    "body.larp>*:not(#larp):not(script):not(style){filter:hue-rotate(-55deg) saturate(1.25)}" +
    "body.larp #hud-orb .jo-amber{stroke:#b6f551}" +
    "#larp{position:fixed;inset:0;z-index:60;pointer-events:none;font-family:Bahnschrift,sans-serif;color:#d9ffe6;transition:opacity .8s}" +
    "#larp canvas.rain{position:absolute;inset:0;width:100%;height:100%}" +
    ".lp{position:absolute;width:250px;padding:12px 14px;border:1px solid rgba(57,255,136,.45);border-radius:14px;background:rgba(3,20,12,.75);box-shadow:0 0 22px rgba(57,255,136,.18);pointer-events:auto;touch-action:none;animation:lpin .7s cubic-bezier(.22,1,.36,1) both}" +
    ".lp h4{margin:0 0 6px;font-size:11px;letter-spacing:.3em;color:#39ff88}" +
    ".lp b{display:block;font-size:24px;font-variant-numeric:tabular-nums;text-shadow:0 0 12px rgba(57,255,136,.7)}" +
    ".lp small{color:#7fd6a0}.lp canvas{display:block;width:100%;height:70px;margin-top:8px}" +
    "#lp-title{position:absolute;left:0;right:0;top:38%;text-align:center;font-size:8vw;font-weight:700;letter-spacing:.2em;color:#39ff88;text-shadow:0 0 40px #39ff88;animation:lptitle 3s ease both}" +
    "#lp-flash{position:absolute;inset:0;background:radial-gradient(circle,rgba(57,255,136,.55),transparent 70%);animation:lpflash 1.2s ease both}" +
    "#lp-tape{position:absolute;left:0;right:0;bottom:0;overflow:hidden;white-space:nowrap;background:rgba(3,20,12,.85);border-top:1px solid rgba(57,255,136,.4);padding:5px 0;font-size:12px;letter-spacing:.1em}" +
    "#lp-tape span{display:inline-block;padding-left:100%;animation:lptape 30s linear infinite}" +
    "#lp-sim{position:absolute;left:50%;top:10px;transform:translateX(-50%);font-size:11px;letter-spacing:.4em;padding:3px 12px;border:1px solid #39ff88;border-radius:99px;background:rgba(3,20,12,.8)}" +
    ".lp-toast{position:absolute;right:18px;top:80px;padding:10px 16px;border-left:3px solid #39ff88;border-radius:10px;background:rgba(3,20,12,.9);font-size:13px;animation:lptoast 4.5s ease both}" +
    "@keyframes lpin{from{opacity:0;transform:translateX(-40px) scale(.9)}}" +
    "@keyframes lptitle{0%{opacity:0;transform:scale(2)}20%,75%{opacity:1;transform:scale(1)}100%{opacity:0;transform:scale(.9)}}" +
    "@keyframes lpflash{0%{opacity:0}30%{opacity:1}100%{opacity:0}}" +
    "@keyframes lptape{to{transform:translateX(-100%)}}" +
    "@keyframes lptoast{0%{opacity:0;transform:translateX(60px)}10%,85%{opacity:1;transform:none}100%{opacity:0;transform:translateX(60px)}}";
  document.head.appendChild(css);

  function tone(freq, to, len, when) {
    try {
      ac = ac || new AudioContext();
      var o = ac.createOscillator(), g = ac.createGain(), t = ac.currentTime + (when || 0);
      o.frequency.setValueAtTime(freq, t);
      o.frequency.exponentialRampToValueAtTime(to, t + len);
      g.gain.setValueAtTime(0.07, t);
      g.gain.exponentialRampToValueAtTime(0.001, t + len);
      o.connect(g); g.connect(ac.destination); o.start(t); o.stop(t + len);
    } catch (e) {}
  }
  function ching() { tone(1320, 1320, 0.15); tone(1760, 1760, 0.4, 0.09); }
  function el(tag, id, cls, html, parent) {
    var d = document.createElement(tag);
    if (id) d.id = id;
    if (cls) d.className = cls;
    d.innerHTML = html || "";
    (parent || root).appendChild(d);
    return d;
  }
  function money(n) { return E + Math.round(n).toLocaleString("en-GB"); }
  function toast(text) {
    if (!on) return;
    var t = el("div", "", "lp-toast", text);
    ching();
    setTimeout(function () { t.remove(); }, 4600);
  }
  function drag(p) {
    p.onpointerdown = function (e) {
      var x = e.clientX - p.offsetLeft, y = e.clientY - p.offsetTop;
      p.setPointerCapture(e.pointerId);
      p.onpointermove = function (m) { p.style.left = (m.clientX - x) + "px"; p.style.top = (m.clientY - y) + "px"; };
      p.onpointerup = function () { p.onpointermove = null; };
    };
  }
  function rain() {
    var c = el("canvas", "", "rain"), x = c.getContext("2d");
    c.width = innerWidth; c.height = innerHeight;
    var bills = [], i, began = performance.now();
    for (i = 0; i < 90; i++) bills.push({ x: Math.random() * c.width, y: -Math.random() * c.height * 1.5 - 30, v: 3 + Math.random() * 4, a: Math.random() * 6, s: 0.7 + Math.random() * 0.7 });
    cancelAnimationFrame(raf);
    (function frame(now) {
      x.clearRect(0, 0, c.width, c.height);
      bills.forEach(function (b) {
        b.y += b.v; b.a += 0.04; b.x += Math.sin(b.a) * 1.4;
        x.save(); x.translate(b.x, b.y); x.rotate(Math.sin(b.a) * 0.6); x.scale(b.s, b.s * (0.5 + Math.abs(Math.cos(b.a)) * 0.5));
        x.fillStyle = "#1f9d55"; x.fillRect(-26, -13, 52, 26);
        x.strokeStyle = "#b8ffd0"; x.strokeRect(-22, -9, 44, 18);
        x.fillStyle = "#e8fff0"; x.font = "bold 15px sans-serif"; x.textAlign = "center"; x.fillText(E, 0, 5);
        x.restore();
      });
      if (now - began < 7000 && on) raf = requestAnimationFrame(frame); else c.remove();
    })(began);
  }
  function panel(left, top, html) {
    var p = el("div", "", "lp", html);
    p.style.left = left + "px"; p.style.top = top + "px";
    drag(p);
    return p;
  }
  function start() {
    if (on) return;
    on = true; worth = START;
    if (root) root.remove();
    root = el("div", "larp", "", "", document.body);
    document.body.classList.add("larp");
    el("div", "lp-flash"); el("div", "lp-title", "", "LARP MODE");
    el("div", "lp-sim", "", "SIMULATION");
    tone(90, 900, 1.2); tone(1320, 1760, 0.5, 1.2);
    rain();
    var a = panel(20, 100, "<h4>NET WORTH</h4><b></b><small>+12.4% today</small><canvas width='250' height='70'></canvas>");
    var b = panel(20, 290, "<h4>TRADING DESK</h4><canvas width='250' height='70'></canvas><small>BUY ORDERS FILLING</small>");
    var line = [], candles = [], last = 40, i;
    for (i = 0; i < 50; i++) line.push(20 + i * 0.7 + Math.random() * 10);
    function candle() { var o = last; last = Math.max(8, Math.min(62, o + (Math.random() - 0.4) * 18)); candles.push([o, last]); if (candles.length > 24) candles.shift(); }
    for (i = 0; i < 24; i++) candle();
    function tick() {
      worth += Math.random() * 90000;
      a.querySelector("b").textContent = money(worth);
      line.shift(); line.push(52 + Math.random() * 14);
      var x = a.querySelector("canvas").getContext("2d");
      x.clearRect(0, 0, 250, 70); x.strokeStyle = "#39ff88"; x.lineWidth = 2; x.beginPath();
      line.forEach(function (v, n) { x.lineTo(n * 5.1, 70 - v); });
      x.stroke();
      candle();
      var y = b.querySelector("canvas").getContext("2d");
      y.clearRect(0, 0, 250, 70);
      candles.forEach(function (k, n) {
        y.fillStyle = k[1] >= k[0] ? "#39ff88" : "#ff5d6c";
        y.fillRect(n * 10.4 + 4, 66 - Math.max(k[0], k[1]) - 5, 1, Math.abs(k[1] - k[0]) + 10);
        y.fillRect(n * 10.4 + 1, 70 - Math.max(k[0], k[1]), 7, Math.abs(k[1] - k[0]) + 2);
      });
    }
    tick();
    timers.push(setInterval(tick, 600));
    var news = [E + "48,200 received", "Your yacht is ready, sir", "Private jet fuelled", "Dividend: " + E + "1,300,000", "Monaco penthouse: offer accepted", "Your accountant has fainted"], n = 0;
    timers.push(setInterval(function () { toast(news[n++ % news.length]); }, 9000));
    var tape = "JRVS +18.2% \u25b2 &nbsp; YACHT +7.4% \u25b2 &nbsp; LMBO +12.9% \u25b2 &nbsp; CAVIAR +3.1% \u25b2 &nbsp; BTLR +99.9% \u25b2 &nbsp; SOCKS -0.2% \u25bc &nbsp; ";
    el("div", "lp-tape", "", "<span>" + tape + tape + "</span>");
  }
  function stop() {
    on = false; asked = 0;
    timers.forEach(clearInterval); timers = [];
    document.body.classList.remove("larp");
    tone(900, 80, 1);
    var old = root; root = null;
    if (old) { old.style.opacity = "0"; setTimeout(function () { old.remove(); }, 900); }
    if (music) { music = false; send("pause"); }
  }
  function send(q) {
    return nativeFetch.call(window, "/chat", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ question: q }) });
  }
  function say(answer) {
    return Promise.resolve(new Response(JSON.stringify({ answer: answer, nodes: [], is_note_query: false }), { headers: { "Content-Type": "application/json" } }));
  }
  function handle(q) {
    var t = q.toLowerCase().replace(/[.!?,]+/g, "").replace(/^\s*(hey |ok |okay )?jarvis\s*/, "").trim();
    if (on && /^((disable|stop|end|exit|turn off)( the)? (larp|lark|money)( mode)?|back to reality)$/.test(t)) {
      stop();
      return say("Back to reality, sir. Your actual balance was too painful to display.");
    }
    if (/^((enable|start|activate|turn on) )?(the )?(larp|lark|money) mode$|^(start|activate) (the )?larp$/.test(t)) {
      start(); asked = Date.now();
      return say("Welcome back, billionaire. Markets are open. Shall I play the larp mix on Spotify, sir?");
    }
    if (!on) return null;
    if (asked && Date.now() - asked < 60000) {
      if (/^(yes|yeah|yea|yep|sure|ok|okay|play it|do it|go on|please)\b/.test(t)) { asked = 0; music = true; return send("play playlist larp mix"); }
      if (/^(no|nah|nope|not now)\b/.test(t)) { asked = 0; return say("Silence it is, sir. Very old money."); }
    }
    if (/net worth|my balance|how rich/.test(t)) return say("Your entirely imaginary net worth is " + money(worth).replace(E, "") + " euros, sir.");
    var buy = t.match(/^buy (.+)$/);
    if (buy) {
      var thing = buy[1].replace(/^(me |the |a |an )+/, "");
      worth -= 450000; rain(); toast("PURCHASED: " + thing.replace(/[<>&]/g, "").toUpperCase());
      return say("Done in this simulation, sir. The " + thing + " is yours. I did not even haggle.");
    }
    if (/liquidate|sell everything|cash out/.test(t)) {
      rain(); toast("ALL POSITIONS SOLD"); ching();
      return say("Liquidating everything, sir. It is raining money, purely for dramatic effect.");
    }
    return null;
  }
  window.fetch = function (input, init) {
    try {
      var url = typeof input === "string" ? input : (input && input.url) || "";
      if (url.indexOf("/chat") !== -1 && init && typeof init.body === "string") {
        var reply = handle(String(JSON.parse(init.body).question || ""));
        if (reply) return reply;
      }
    } catch (e) { console.error("larp", e); }
    return nativeFetch.apply(this, arguments);
  };
})();
