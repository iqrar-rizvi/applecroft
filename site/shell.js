/* Email: shown only after a sum is answered, so the address is not in the page. Written by shell.py. */
(function(){var sm=document.getElementById('showmail');if(!sm)return;
 var box=document.getElementById('mailbox'),f=document.getElementById('mcheck'),q=document.getElementById('mq'),ans=document.getElementById('mans'),err=document.getElementById('merr'),rev=document.getElementById('mreveal'),addr=document.getElementById('maddr'),cp=document.getElementById('mcopy'),tt=document.getElementById('toast'),x=0,y=0,ok=false;
 function newQ(){x=2+Math.floor(Math.random()*7);y=2+Math.floor(Math.random()*7);q.textContent='What is '+x+' + '+y+'?';ans.value=''}
 sm.onclick=function(){var open=box.hidden;box.hidden=!open;sm.setAttribute('aria-expanded',open);if(open&&!ok){newQ();ans.focus()}};
 f.onsubmit=function(e){e.preventDefault();if(parseInt(ans.value,10)===x+y){ok=true;err.textContent='';f.hidden=true;addr.textContent=atob("aXFyYXIuaC5yaXp2aStwb3J0Zm9saW9AZ21haWwuY29t");rev.hidden=false;cp.focus()}else{err.textContent='Not quite. Try again.';newQ();ans.focus()}};
 cp.onclick=function(){var t=addr.textContent;function say(m){tt.textContent=m;tt.classList.add('on');setTimeout(function(){tt.classList.remove('on')},2500)}try{navigator.clipboard.writeText(t).then(function(){say('Email copied')},function(){say('Copy blocked. Select the address and press Ctrl+C.')})}catch(e){say('Copy blocked. Select the address and press Ctrl+C.')}};
})();
/* Theme, shared with the portfolio (same key, same address). Written by shell.py. */
(function(){
var SUN='<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>',MOON='<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M20 14.5A8 8 0 019.5 4 8 8 0 1020 14.5z"/></svg>';
var r=document.documentElement,saved=null;try{saved=localStorage.getItem('theme')}catch(e){}
var h=(location.hash||'').replace('#','').split('&');
function set(t){r.setAttribute('data-theme',t);var b=document.getElementById('theme');if(!b)return;var d=t==='dark',l=d?'Switch to Light Mode':'Switch to Dark Mode';b.innerHTML=d?SUN:MOON;b.setAttribute('aria-label',l);b.title=l}
set(h.indexOf('light')>-1?'light':h.indexOf('dark')>-1?'dark':saved||(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light'));
document.addEventListener('DOMContentLoaded',function(){
 set(r.getAttribute('data-theme'));
 document.getElementById('theme').onclick=function(){var n=r.getAttribute('data-theme')==='dark'?'light':'dark';set(n);try{localStorage.setItem('theme',n)}catch(e){}};
});
})();
/* A small button back to the top, shown once the bottom of the page is reached; the same as the portfolio's. */
document.addEventListener('DOMContentLoaded', function () {
  var footer = document.querySelector('footer.site'), main = document.getElementById('main'), last = document.getElementById('theme');
  if (!footer || !main || !last) return;
  var b = document.createElement('button');
  b.type = 'button';
  b.className = 'totop';
  b.setAttribute('aria-label', 'Back to top');
  b.innerHTML = '<span aria-hidden="true">\u2191</span> Top';
  document.body.insertBefore(b, footer);
  function check() {
    var page = document.documentElement;
    var on = scrollY > 0 && innerHeight + scrollY >= page.scrollHeight - 6;
    b.style.bottom = footer.offsetHeight - parseFloat(getComputedStyle(footer).paddingTop) + 8 + 'px';
    b.style.right = page.clientWidth - last.getBoundingClientRect().right + 'px';
    b.classList.toggle('on', on);
  }
  b.addEventListener('click', function () {
    main.setAttribute('tabindex', '-1');
    main.focus({ preventScroll: true });
    scrollTo({ top: 0, behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth' });
  });
  addEventListener('scroll', check, { passive: true });
  addEventListener('resize', check);
  if (window.ResizeObserver) new ResizeObserver(check).observe(document.body);
  check();
});
