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
