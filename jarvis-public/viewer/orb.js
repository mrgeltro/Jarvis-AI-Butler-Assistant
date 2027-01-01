(function () {
  var box = document.getElementById("hud-orb");
  if (!box) return;
  box.innerHTML =
    '<svg viewBox="0 0 240 240">' +
    '<defs><radialGradient id="jo-core"><stop offset="0" stop-color="#8ffbe8" stop-opacity="0.55"/>' +
    '<stop offset="0.7" stop-color="#2fd9c4" stop-opacity="0.28"/><stop offset="1" stop-color="#2fd9c4" stop-opacity="0.05"/></radialGradient></defs>' +
    '<circle cx="120" cy="120" r="118" fill="rgba(3,14,18,0.65)"/>' +
    '<circle class="jo-thin" cx="120" cy="120" r="112"/>' +
    '<g class="hud-spin-b"><circle class="jo-ticks" cx="120" cy="120" r="103"/></g>' +
    '<circle class="jo-thin" cx="120" cy="120" r="95"/>' +
    '<g class="hud-spin-a"><circle class="jo-seg" cx="120" cy="120" r="89"/></g>' +
    '<circle class="jo-amber" cx="120" cy="120" r="76" transform="rotate(140 120 120)"/>' +
    '<g class="hud-spin-b"><circle class="jo-dots" cx="120" cy="120" r="64"/></g>' +
    '<path d="M176 62 l9 -3 -4 9z" fill="#8ffbe8"/>' +
    '<g class="jo-heart"><circle cx="120" cy="120" r="50" fill="url(#jo-core)"/>' +
    '<circle class="jo-ring" cx="120" cy="120" r="48"/></g>' +
    '<text class="jo-name" x="122" y="125" text-anchor="middle">J.A.R.V.I.S.</text>' +
    '</svg>';

  var css = document.createElement("style");
  css.textContent =
    "#hud-orb .jo-thin{fill:none;stroke:rgba(94,234,212,.35);stroke-width:1}" +
    "#hud-orb .jo-ticks{fill:none;stroke:#5eead4;stroke-width:9;stroke-dasharray:2 6.99;opacity:.75}" +
    "#hud-orb .jo-seg{fill:none;stroke:#7ff7e4;stroke-width:3;stroke-dasharray:170 40 90 30 150 79;filter:drop-shadow(0 0 4px #2fd9c4)}" +
    "#hud-orb .jo-amber{fill:none;stroke:#f5c451;stroke-width:5;stroke-linecap:round;stroke-dasharray:133 345;filter:drop-shadow(0 0 4px #f5a623)}" +
    "#hud-orb .jo-dots{fill:none;stroke:#8ffbe8;stroke-width:3;stroke-linecap:round;stroke-dasharray:.1 7.9;opacity:.8}" +
    "#hud-orb .jo-ring{fill:none;stroke:#7ff7e4;stroke-width:4;filter:drop-shadow(0 0 8px #2fd9c4)}" +
    "#hud-orb .jo-name{font:700 15px Bahnschrift,sans-serif;letter-spacing:.2em;fill:#eafffb;filter:drop-shadow(0 0 5px #2fd9c4)}" +
    "#hud-orb .jo-heart{transform-origin:120px 120px;animation:hudbreath 4.2s ease-in-out infinite}" +
    "body[data-state=listening] #hud-orb .jo-heart{animation-duration:2.2s}" +
    "body[data-state=speaking] #hud-orb .jo-heart{animation:hudpulse .9s ease-in-out infinite}" +
    ".hud-pill-online{display:none!important}";
  document.head.appendChild(css);

  var state = document.getElementById("hud-state");
  if (state) {
    var trim = function () {
      var t = state.textContent || "";
      if (t.indexOf(",") > -1) state.textContent = t.split(",")[0];
    };
    new MutationObserver(trim).observe(state, { childList: true, characterData: true, subtree: true });
    trim();
  }
})();

