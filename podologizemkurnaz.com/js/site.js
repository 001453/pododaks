(function(){var b=document.querySelector('.burger'),n=document.getElementById('menu');if(!b||!n)return;
b.addEventListener('click',function(){var o=n.classList.toggle('open');b.setAttribute('aria-expanded',o);b.setAttribute('aria-label',o?'Menüyü kapat':'Menüyü aç')});
n.addEventListener('click',function(e){if(e.target.tagName==='A'){n.classList.remove('open');b.setAttribute('aria-expanded','false')}});})();

/* cerez onayi + GA4 (yalnizca onaydan sonra) */
(function(){
  var id=document.body.getAttribute('data-ga'); if(!id) return;
  var K='gk_cookie_ok';
  function load(){ if(window.__ga) return; window.__ga=1;
    var s=document.createElement('script'); s.async=true; s.src='https://www.googletagmanager.com/gtag/js?id='+id; document.head.appendChild(s);
    window.dataLayer=window.dataLayer||[]; window.gtag=function(){dataLayer.push(arguments);};
    gtag('js',new Date()); gtag('config',id,{anonymize_ip:true});
    document.addEventListener('click',function(e){var a=e.target.closest&&e.target.closest('a'); if(!a) return;
      var h=a.getAttribute('href')||'',p={dil:(document.documentElement.lang||'tr').slice(0,2),sayfa:location.pathname};
      if(h.indexOf('tel:')===0) gtag('event','telefon_tiklama',p);
      else if(h.indexOf('wa.me')>-1) gtag('event','whatsapp_tiklama',p);
      else if(h.indexOf('mailto:')===0) gtag('event','eposta_tiklama',p);
      else if(h.indexOf('/panel/randevu')>-1) gtag('event','randevu_sayfasi_tiklama',p);
      else if(h.indexOf('google.com/maps')>-1) gtag('event','yol_tarifi',p);},true);
  }
  var v=null; try{v=localStorage.getItem(K);}catch(e){}
  if(v==='1'){load();return;} if(v==='0') return;
  var b=document.createElement('div'); b.className='cookie-bar'; b.setAttribute('role','dialog'); b.setAttribute('aria-label','Çerez bildirimi');
  b.innerHTML='<p>'+'Sitemizi geliştirmek için, onay vermeniz halinde analiz çerezleri kullanıyoruz. Ayrıntılar:'+' <a href="'+'/kvkk/'+'">'+'KVKK ve Çerez Politikası'+'</a>.</p><div class="cb-btns"><button type="button" class="cb-no">'+'Reddet'+'</button><button type="button" class="cb-ok">'+'Kabul et'+'</button></div>';
  document.body.appendChild(b);
  function set(x){try{localStorage.setItem(K,x);}catch(e){} b.remove(); if(x==='1') load();}
  b.querySelector('.cb-ok').onclick=function(){set('1');}; b.querySelector('.cb-no').onclick=function(){set('0');};
})();
