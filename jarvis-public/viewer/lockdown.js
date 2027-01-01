
(function(){
  var PIN='jarvis.lock.pin', ON='jarvis.lock.on';
  var hud=document.getElementById('hud');
  var locked=false, mode='', typed='', first='', idle=0, tick=0, hidden=[], oldHud='', busy=false;

  var css=document.createElement('style');
  css.textContent=`
  #jlock{position:fixed;inset:0;z-index:2147483000;display:none;font-family:Bahnschrift,'Segoe UI',sans-serif;color:#ffd5da}
  #jlock.show{display:block}
  #jlock.locked{background:radial-gradient(circle,transparent 35%,rgba(120,0,20,.45));animation:jlPulse 7s ease-in-out infinite}
  #jlock-clock{position:absolute;left:50%;top:calc(50% + 175px);transform:translateX(-50%);text-align:center;white-space:nowrap;display:none}
  #jlock.locked #jlock-clock{display:block}
  #jlock-clock small{display:block;font-size:11px;letter-spacing:5px;color:#ff5c72;text-transform:uppercase}
  #jlock-time{font-size:44px;letter-spacing:4px;text-shadow:0 0 14px #ff1f3d}
  #jlock-box{position:absolute;left:50%;top:18%;transform:translateX(-50%);padding:18px 30px;text-align:center;background:rgba(34,6,12,.75);border:1px solid rgba(255,50,80,.6);border-radius:16px;box-shadow:0 0 30px rgba(255,30,60,.35);display:none}
  #jlock-box.show{display:block;animation:jlIn .4s ease}
  #jlock-title{font-weight:700;letter-spacing:.3em;color:#ff5c72;text-shadow:0 0 10px #ff1f3d;margin-bottom:14px;white-space:nowrap}
  #jlock-dots{display:flex;gap:16px;justify-content:center}
  #jlock-dots i{width:22px;height:22px;border-radius:50%;border:2px solid #ff3b57;transition:.2s}
  #jlock-dots i.on{background:#ff3b57;box-shadow:0 0 14px #ff1f3d;transform:scale(1.15)}
  #jlock-box.shake{animation:jlShake .45s}
  #jlock-ok{position:absolute;left:50%;top:50%;width:130px;height:130px;margin:-65px;opacity:0;fill:none;stroke:#35ffb0;stroke-width:5;filter:drop-shadow(0 0 10px #35ffb0)}
  #jlock-ok.go{animation:jlOk 1.1s ease forwards}
  body.jarvis-locked canvas, body.jarvis-locked #hud{filter:hue-rotate(165deg) saturate(1.7)}
  body.jarvis-locked #hud{left:50%!important;top:50%!important;right:auto!important;bottom:auto!important;transform:translate(-50%,-50%)!important}
  body.jarvis-locked .jlock-hide, body.jarvis-locked #jafk-clock, body.jarvis-locked .scene-tooltip, body.jarvis-locked #tip{opacity:0!important;visibility:hidden!important}
  @keyframes jlPulse{50%{box-shadow:inset 0 0 120px rgba(255,20,50,.45)}}
  @keyframes jlIn{from{opacity:0;margin-top:20px}}
  @keyframes jlShake{20%,60%{margin-left:-14px}40%,80%{margin-left:14px}}
  @keyframes jlOk{30%{opacity:1;transform:scale(1.15)}70%{opacity:1;transform:scale(1)}100%{opacity:0;transform:scale(1.3)}}`;
  document.head.appendChild(css);

  var o=document.createElement('div');
  o.id='jlock';
  o.innerHTML='<div id="jlock-box"><div id="jlock-title"></div><div id="jlock-dots"><i></i><i></i><i></i><i></i></div></div><div id="jlock-clock"><small>Lockdown</small><div id="jlock-time"></div><small id="jlock-date"></small></div><svg id="jlock-ok" viewBox="0 0 52 52"><circle cx="26" cy="26" r="23"/><path d="M15 27l8 8 15-17"/></svg>';
  document.body.appendChild(o);
  function $(id){return document.getElementById(id);}
  var box=$('jlock-box');

  function hash(p){
    return crypto.subtle.digest('SHA-256',new TextEncoder().encode('jarvis:'+p)).then(function(b){return Array.from(new Uint8Array(b)).join('.');});
  }
  function dots(){Array.from($('jlock-dots').children).forEach(function(d,i){d.classList.toggle('on',i<typed.length);});}
  function ask(m,title){
    mode=m; typed=''; dots();
    $('jlock-title').textContent=title;
    o.classList.add('show'); box.classList.add('show');
    wait();
  }
  function wait(){clearTimeout(idle); idle=setTimeout(hide,20000);}
  function hide(){
    clearTimeout(idle); mode=''; typed=''; first='';
    box.classList.remove('show');
    if(!locked) o.classList.remove('show');
  }
  function sweep(){
    var el=hud;
    while(el && el!==document.body){
      Array.from(el.parentNode.children).forEach(function(k){
        if(k===el||k===o||/^(SCRIPT|STYLE|LINK|META|TEMPLATE|CANVAS)$/.test(k.tagName)||k.querySelector('canvas')||k.classList.contains('jlock-hide')) return;
        k.classList.add('jlock-hide'); hidden.push(k);
      });
      el=el.parentNode;
    }
  }
  function clock(){
    var d=new Date();
    $('jlock-time').textContent=d.toLocaleTimeString('en-GB');
    $('jlock-date').textContent=d.toLocaleDateString('en-GB',{weekday:'long',day:'numeric',month:'long'});
    sweep();
  }
  function lock(){
    if(locked) return;
    hide(); locked=true; localStorage.setItem(ON,'1');
    if(document.activeElement) document.activeElement.blur();
    oldHud=hud.style.cssText;
    ['left','top','right','bottom','transform'].forEach(function(p){hud.style.removeProperty(p);});
    document.body.classList.add('jarvis-locked');
    o.classList.add('show','locked');
    clock(); tick=setInterval(clock,500);
  }
  function unlock(){
    locked=false; localStorage.removeItem(ON); hide();
    clearInterval(tick);
    o.classList.remove('locked'); o.classList.add('show');
    document.body.classList.remove('jarvis-locked');
    hud.style.cssText=oldHud;
    hidden.forEach(function(k){k.classList.remove('jlock-hide');}); hidden=[];
    $('jlock-ok').classList.add('go');
    chime();
    setTimeout(function(){$('jlock-ok').classList.remove('go'); if(!locked&&!mode) o.classList.remove('show');},1150);
  }
  function chime(){
    var a=new AudioContext();
    [660,990].forEach(function(f,i){
      var s=a.createOscillator(), g=a.createGain(), t=a.currentTime+i*0.13;
      s.frequency.value=f; g.gain.setValueAtTime(0.2,t); g.gain.exponentialRampToValueAtTime(0.001,t+0.3);
      s.connect(g); g.connect(a.destination); s.start(t); s.stop(t+0.3);
    });
  }
  function shake(title){
    $('jlock-title').textContent=title;
    box.classList.remove('show'); box.classList.add('shake');
    setTimeout(function(){box.classList.remove('shake'); if(mode){box.classList.add('show'); typed=''; dots();}},450);
  }
  function done(){
    var p=typed;
    if(mode==='set'){first=p; ask('confirm','CONFIRM PIN'); return;}
    if(mode==='confirm'){
      if(p!==first){ask('set','CHOOSE A PIN'); shake('NO MATCH'); return;}
      hash(p).then(function(h){localStorage.setItem(PIN,h); lock();});
      return;
    }
    busy=true;
    hash(p).then(function(h){
      busy=false;
      if(h===localStorage.getItem(PIN)) unlock(); else shake('ACCESS DENIED');
    });
  }

  o.addEventListener('click',function(e){
    e.stopPropagation();
    if(locked&&!mode) ask('unlock','ENTER PIN');
  });
  window.addEventListener('keydown',function(e){
    if(!locked&&!mode) return;
    if(e.ctrlKey||e.metaKey||/^F\d+$/.test(e.key)) return;
    e.preventDefault(); e.stopImmediatePropagation();
    if(!mode){ask('unlock','ENTER PIN'); return;}
    if(e.key==='Escape'){hide(); return;}
    wait();
    if(busy||box.classList.contains('shake')) return;
    if(e.key==='Backspace') typed=typed.slice(0,-1);
    else if(/^\d$/.test(e.key)&&typed.length<4) typed+=e.key;
    else return;
    dots();
    if(typed.length===4) setTimeout(done,200);
  },true);

  var CMD=/^\W*((hey |ok )?jarvis\W+)?((go into |activate |start |initiate )?lock ?down( mode)?|lock (yourself|the screen|the system))\W*$/i;
  var real=window.fetch;
  function reply(text){
    return Promise.resolve(new Response(JSON.stringify({answer:text,nodes:[],is_note_query:false}),{headers:{'Content-Type':'application/json'}}));
  }
  window.fetch=function(url,init){
    var u=String(url&&url.url||url);
    if(/\/(chat|remember)/.test(u)){
      var text='';
      try{var b=JSON.parse(init.body); text=b.question||b.text||b.message||'';}catch(_){}
      if(locked) return reply('Jarvis is locked, sir.');
      if(CMD.test(text)){
        if(localStorage.getItem(PIN)){lock(); return reply('Locking down, sir.');}
        ask('set','CHOOSE A PIN'); return reply('Choose a PIN first, sir.');
      }
    }
    return real.apply(this,arguments);
  };

  if(localStorage.getItem(ON)) lock();
})();
