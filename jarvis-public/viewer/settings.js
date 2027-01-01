
(function(){
  function init(){
    var jui = document.getElementById('jui-settings');
    if (!jui || !jui.closest('#voice-pop')) { setTimeout(init, 500); return; }
    var box = jui.parentElement, tab = 'interface';
    var bar = document.createElement('div');
    bar.className = 'set-tabs';
    ['voice','interface'].forEach(function(name){
      var b = document.createElement('button');
      b.type = 'button'; b.textContent = name; b.dataset.tab = name;
      b.onclick = function(e){ e.stopPropagation(); tab = name; show(); };
      bar.appendChild(b);
    });
    box.insertBefore(bar, box.firstChild);
    function show(){
      var group = 'voice';
      Array.prototype.forEach.call(box.children, function(el){
        if (el === bar) return;
        if (el === jui) group = 'interface';
        el.classList.toggle('set-hide', group !== tab);
      });
      Array.prototype.forEach.call(bar.children, function(b){
        b.classList.toggle('on', b.dataset.tab === tab);
      });
    }
    show();
    new MutationObserver(show).observe(box, {childList:true});
  }
  init();
})();

/* spotify-fx */
(function(){
  var shown = new WeakMap();
  setInterval(function(){
    document.querySelectorAll('.sk-title').forEach(function(t){
      if (!/spotify/i.test(t.textContent)) return;
      var head = t.closest('.sk-head');
      if (!head) return;
      var p = head.parentElement, s = getComputedStyle(p);
      var on = s.display !== 'none' && s.visibility !== 'hidden';
      p.classList.add('fx-spot');
      if (on !== shown.get(p)) { p.classList.toggle('fx-in', on); shown.set(p, on); }
    });
  }, 300);
})();
/* see-through */
(function(){
  var ALPHA = 0.75;
  setInterval(function(){
    document.querySelectorAll('body *:not(canvas):not(input):not(svg):not(svg *)').forEach(function(el){
      var m = getComputedStyle(el).backgroundColor.match(/[0-9.]+/g);
      if (!m) return;
      var a = m.length > 3 ? +m[3] : 1;
      if (a <= ALPHA || +m[0] > 80 || +m[1] > 80 || +m[2] > 90) return;
      if (el.offsetWidth < 60 || el.offsetHeight < 24) return;
      if (el.offsetWidth >= innerWidth && el.offsetHeight >= innerHeight) return;
      el.style.setProperty('background-color', 'rgba(' + m[0] + ',' + m[1] + ',' + m[2] + ',' + ALPHA + ')', 'important');
    });
  }, 700);
})();
/* apple-emoji */
(function(){
  var base = 'https://cdn.jsdelivr.net/npm/emoji-datasource-apple@15.1.2/img/apple/64/';
  var re = /\p{Extended_Pictographic}\uFE0F?\p{Emoji_Modifier}?(\u200D\p{Extended_Pictographic}\uFE0F?\p{Emoji_Modifier}?)*/gu;
  var style = document.createElement('style');
  style.textContent = 'img.apple-emoji{width:1.15em!important;height:1.15em!important;vertical-align:-0.2em;border-radius:0!important;box-shadow:none!important;display:inline-block}';
  document.head.appendChild(style);
  function image(ch){
    var code = Array.from(ch).map(function(c){ return c.codePointAt(0).toString(16).padStart(4,'0'); }).join('-');
    var img = document.createElement('img'), retried = false;
    img.className = 'apple-emoji'; img.alt = ch; img.draggable = false;
    img.onerror = function(){
      if (!retried && code.indexOf('fe0f') < 0) { retried = true; img.src = base + code + '-fe0f.png'; }
      else { var s = document.createElement('span'); s.dataset.noEmoji = '1'; s.textContent = ch; img.replaceWith(s); }
    };
    img.src = base + code + '.png';
    return img;
  }
  function swap(){
    var walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT), nodes = [], n;
    while ((n = walker.nextNode())) nodes.push(n);
    nodes.forEach(function(node){
      var p = node.parentElement;
      if (!p || p.closest('script,style,select,textarea,svg,[data-no-emoji]')) return;
      var text = node.nodeValue, last = 0, frag = document.createDocumentFragment();
      text.replace(re, function(ch){
        var at = arguments[arguments.length - 2];
        if (ch.codePointAt(0) < 0x2300) return ch;
        frag.append(text.slice(last, at), image(ch));
        last = at + ch.length;
        return ch;
      });
      if (last) { frag.append(text.slice(last)); node.replaceWith(frag); }
    });
  }
  swap();
  setInterval(swap, 500);
})();

/* map-close */
(function(){
  var style = document.createElement('style');
  style.textContent = '#jm-overlay.jm-closing{animation:jmClose .8s cubic-bezier(.7,0,.3,1) forwards!important;pointer-events:none!important}@keyframes jmClose{0%{clip-path:circle(150% at 50% 50%);transform:scale(1);filter:none;opacity:1}55%{filter:brightness(1.6) blur(2px)}100%{clip-path:circle(0% at 50% 50%);transform:scale(.6);filter:blur(8px);opacity:0}}';
  document.head.appendChild(style);
  var pass = false, busy = false;
  window.addEventListener('click', function(e){
    var btn = e.target.closest && e.target.closest('#jm-close');
    var map = document.getElementById('jm-overlay');
    if (!btn || !map || pass) return;
    e.preventDefault(); e.stopImmediatePropagation();
    if (busy) return;
    busy = true;
    map.classList.add('jm-closing');
    setTimeout(function(){
      pass = true; btn.click(); pass = false;
      setTimeout(function(){ map.classList.remove('jm-closing'); busy = false; }, 1100);
    }, 800);
  }, true);
})();
