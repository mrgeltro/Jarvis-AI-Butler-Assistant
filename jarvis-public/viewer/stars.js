window.addEventListener('load', function () {
  var box = document.getElementById('jui-settings') || document.getElementById('voice-pop');
  var target = Number(localStorage.getItem('jarvis.stars') || 2500), shown = 0, running = false;
  var row = document.createElement('label'), text = document.createElement('span'), slider = document.createElement('input');
  row.className = 'jui-row';
  slider.type = 'range'; slider.min = '0'; slider.max = '8000'; slider.step = '50'; slider.value = String(target);
  function label() { text.textContent = 'Stars ' + target; }
  function glide() {
    var api = window.jarvisGraph;
    if (!api || !api.panel) { setTimeout(glide, 300); return; }
    shown += (target - shown) * 0.15;
    if (Math.abs(target - shown) < 5) shown = target;
    api.panel.stars.geometry.setDrawRange(0, Math.round(shown));
    if (shown !== target) requestAnimationFrame(glide); else running = false;
  }
  function start() { if (!running) { running = true; glide(); } }
  slider.addEventListener('input', function () {
    target = Number(slider.value); localStorage.setItem('jarvis.stars', slider.value); label(); start();
  });
  label(); row.appendChild(text); row.appendChild(slider); box.appendChild(row);
  start();
});
