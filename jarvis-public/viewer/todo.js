(function () {
  var css = document.createElement("style");
  css.textContent = [
    "#skill-todo{position:fixed;right:26px;top:110px;width:270px;z-index:50;display:none!important}",
    "#skill-todo.tdo-on{display:block!important;visibility:visible!important;opacity:1;pointer-events:auto}",
    ":where(#skill-todo.tdo-on){animation:tdoIn .45s cubic-bezier(.2,1.3,.4,1)}",
    "#skill-todo.tdo-out{animation:tdoOut .3s ease forwards!important}",
    "#skill-todo.tdo-min .sk-body{display:none}",
    "#tdo-list{max-height:260px;overflow-y:auto;margin:0;padding:0;list-style:none}",
    "#tdo-list li{display:flex;align-items:center;gap:9px;padding:7px 2px;border-bottom:1px solid rgba(34,211,238,.15);animation:tdoRow .35s ease both;font:14px Bahnschrift,system-ui,sans-serif;color:#dff6ff}",
    "#tdo-list .c{width:17px;height:17px;flex:none;border-radius:50%;border:2px solid #22d3ee;background:none;box-shadow:0 0 7px #22d3ee;padding:0}",
    "#tdo-list li.done .c{background:#22d3ee}",
    "#tdo-list li.done .t{text-decoration:line-through;opacity:.5}",
    "#tdo-list .t{flex:1;overflow-wrap:anywhere}",
    "#tdo-list .x{background:none;border:0;color:#7dd3fc;font-size:16px}",
    "#tdo-new{width:100%;box-sizing:border-box;margin-top:9px;padding:7px 10px;border-radius:10px;border:1px solid rgba(34,211,238,.35);background:rgba(3,14,18,.6);color:#dff6ff;outline:none}",
    "@keyframes tdoIn{from{opacity:0;transform:translateX(50px) scale(.9)}}",
    "@keyframes tdoOut{to{opacity:0;transform:translateX(50px) scale(.9)}}",
    "@keyframes tdoRow{from{opacity:0;transform:translateX(16px)}}"
  ].join("");
  document.head.appendChild(css);

  var card = document.createElement("aside");
  card.id = "skill-todo";
  card.className = "skill-card fx-spot";
  card.innerHTML = '<div class="sk-head" data-drag><span class="sk-title">TO-DO LIST</span><span class="sk-tools">' +
    '<button class="sk-btn" type="button" id="tdo-min">&minus;</button>' +
    '<button class="sk-btn" type="button" id="tdo-close">&times;</button></span></div>' +
    '<div class="sk-body"><ul id="tdo-list"></ul><input id="tdo-new" placeholder="Add an item, press Enter" autocomplete="off"></div>';
  document.body.appendChild(card);
  if (window.makeDraggable) window.makeDraggable(card, "jarvis.card.todo");

  var list = card.querySelector("#tdo-list");
  var timer = 0;

  function send(text) {
    var box = document.getElementById("chat-input");
    var form = document.getElementById("chat-form");
    if (!box || !form) return;
    box.value = text;
    form.requestSubmit();
  }
  function show() {
    clearTimeout(timer);
    card.classList.remove("tdo-out");
    card.classList.add("tdo-on", "fx-in");
  }
  function hide() {
    card.classList.add("tdo-out");
    card.classList.remove("fx-in");
    timer = setTimeout(function () { card.classList.remove("tdo-on", "tdo-out"); }, 320);
  }
  function button(cls, label, fn) {
    var b = document.createElement("button");
    b.type = "button"; b.className = cls; b.textContent = label; b.onclick = fn;
    return b;
  }
  function render(items) {
    list.textContent = "";
    items.forEach(function (it, n) {
      var li = document.createElement("li");
      if (it.done) li.className = "done";
      li.style.animationDelay = (n * 0.05) + "s";
      var t = document.createElement("span");
      t.className = "t"; t.textContent = it.text;
      li.appendChild(button("c", "", function () { send("tick off " + it.text); }));
      li.appendChild(t);
      li.appendChild(button("x", "\u00d7", function () { send("delete " + it.text + " from my list"); }));
      list.appendChild(li);
    });
    if (!items.length) {
      var e = document.createElement("li");
      e.textContent = "Nothing to do, sir.";
      list.appendChild(e);
    }
  }
  card.querySelector("#tdo-close").onclick = hide;
  card.querySelector("#tdo-min").onclick = function () { card.classList.toggle("tdo-min"); };
  card.querySelector("#tdo-new").addEventListener("keydown", function (e) {
    e.stopPropagation();
    if (e.key === "Enter" && this.value.trim()) {
      send("add " + this.value.trim() + " to my list");
      this.value = "";
    }
  });

  var before = window.fetch;
  window.fetch = function (input) {
    var p = before.apply(this, arguments);
    var url = typeof input === "string" ? input : (input && input.url) || "";
    if (url.indexOf("/chat") !== -1) {
      p.then(function (r) { return r.clone().json(); }).then(function (d) {
        if (!d || !d.todo) return;
        render(d.todo.items);
        if (d.todo.show) show(); else hide();
      }).catch(function () {});
    }
    return p;
  };
})();

/* todo-fix */
(function () {
  var css = document.createElement("style");
  var x = "#skill-todo #tdo-list .x, #skill-todo #tdo-close";
  var bars = "#skill-todo #tdo-list .x::before, #skill-todo #tdo-list .x::after, #skill-todo #tdo-close::before, #skill-todo #tdo-close::after";
  css.textContent =
    "#skill-todo, #skill-todo .sk-body{overflow:hidden!important}" +
    "#skill-todo #tdo-list{overflow-x:hidden;overflow-y:auto;scrollbar-width:none}" +
    "#skill-todo #tdo-list::-webkit-scrollbar{display:none}" +
    x + "{position:relative;width:24px;height:24px;min-width:24px;padding:0;flex:none;font-size:0!important}" +
    bars + "{content:'';position:absolute;left:50%;top:50%;width:12px;height:2px;border-radius:2px;background:currentColor;transform:translate(-50%,-50%) rotate(45deg)}" +
    "#skill-todo #tdo-list .x::after, #skill-todo #tdo-close::after{transform:translate(-50%,-50%) rotate(-45deg)}";
  document.head.appendChild(css);
})();
