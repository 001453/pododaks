var I18N=(function(){try{var e=document.getElementById('i18n');return e?JSON.parse(e.textContent):{};}catch(x){return {};}})();
function _t(k,d){return I18N[k]||d;}
(function(){
  var btns=document.querySelectorAll('.menu-btn'), nav=document.getElementById('nav');
  if(nav){
    btns.forEach(function(b){b.addEventListener('click',function(){
      var o=nav.classList.toggle('open'); btns[0].setAttribute('aria-expanded',o);
      document.body.style.overflow=o?'hidden':'';});});
    nav.querySelectorAll('a').forEach(function(a){a.addEventListener('click',function(){
      nav.classList.remove('open');document.body.style.overflow='';});});
  }
  var sl=document.querySelector('.slider');
  if(sl){var ss=sl.querySelectorAll('.slide'),ds=sl.querySelectorAll('.dot'),i=0,tm;
    function go(n){i=(n+ss.length)%ss.length;ss.forEach(function(x,k){x.classList.toggle('on',k===i);x.setAttribute('aria-hidden',k!==i);});
      ds.forEach(function(x,k){x.classList.toggle('on',k===i);});clearInterval(tm);tm=setInterval(function(){go(i+1);},6500);}
    ds.forEach(function(d,k){d.onclick=function(){go(k);};});
    sl.querySelector('.sl-prev').onclick=function(){go(i-1);};sl.querySelector('.sl-next').onclick=function(){go(i+1);};go(0);}
  var f=document.getElementById('randevu-form'); if(!f) return; var via='wa';
  f.querySelectorAll('[data-via]').forEach(function(b){b.addEventListener('click',function(){via=b.dataset.via;});});
  f.addEventListener('submit',function(ev){ev.preventDefault();
    if(!f.checkValidity()){f.reportValidity();return;}
    var v=function(n){return (f.elements[n].value||'').trim();};
    var m=_t('msg_head','Merhaba, randevu talebim:')+'\n\n'+_t('msg_name','Ad Soyad')+': '+v('ad')+'\n'+_t('msg_tel','Telefon')+': '+v('tel');
    if(v('hizmet'))m+='\n'+_t('msg_svc','Hizmet')+': '+v('hizmet'); if(v('zaman'))m+='\n'+_t('msg_time','Tercih')+': '+v('zaman'); if(v('not'))m+='\n'+_t('msg_note','Not')+': '+v('not');
    m+='\n'+_t('msg_eti','Ticari ileti onayı')+': '+(f.elements['eti'].checked?_t('yes','Evet'):_t('no','Hayır'));
    if(via==='wa'){window.open('https://wa.me/'+f.dataset.wa+'?text='+encodeURIComponent(m),'_blank','noopener');}
    else if(via==='sms'){location.href='sms:'+f.dataset.tel+'?body='+encodeURIComponent(m);}
    else if(via==='mail'&&f.dataset.mail){location.href='mailto:'+f.dataset.mail+'?subject='+encodeURIComponent(_t('mail_subject','Randevu talebi')+' - '+v('ad'))+'&body='+encodeURIComponent(m);}
  });
})();

/* cerez onayi + GA4 (yalnizca onaydan sonra) */
(function(){
  var id=document.body.getAttribute('data-ga'); if(!id) return;
  var K='pd_cookie_ok';
  function load(){ if(window.__ga) return; window.__ga=1;
    var s=document.createElement('script'); s.async=true; s.src='https://www.googletagmanager.com/gtag/js?id='+id; document.head.appendChild(s);
    window.dataLayer=window.dataLayer||[]; window.gtag=function(){dataLayer.push(arguments);};
    gtag('js',new Date()); gtag('config',id,{anonymize_ip:true});
    document.addEventListener('click',function(e){var a=e.target.closest&&e.target.closest('a'); if(!a) return;
      var h=a.getAttribute('href')||''; if(h.indexOf('tel:')===0) gtag('event','telefon_tiklama');
      else if(h.indexOf('wa.me')>-1) gtag('event','whatsapp_tiklama');},true);
    var f=document.getElementById('randevu-form'); if(f) f.addEventListener('submit',function(){gtag('event','randevu_formu');});
  }
  var v=null; try{v=localStorage.getItem(K);}catch(e){}
  if(v==='1'){load();return;} if(v==='0') return;
  var b=document.createElement('div'); b.className='cookie-bar'; b.setAttribute('role','dialog'); b.setAttribute('aria-label',_t('cookie_aria','Çerez bildirimi'));
  b.innerHTML='<p>'+_t('cookie_text','Sitemizi geliştirmek için, onay vermeniz halinde analiz çerezleri kullanıyoruz. Ayrıntılar:')+' <a href="'+_t('privacy_url','/kvkk/')+'">'+_t('cookie_link','KVKK ve Çerez Politikası')+'</a>.</p><div class="cb-btns"><button type="button" class="cb-no">'+_t('cookie_no','Reddet')+'</button><button type="button" class="cb-ok">'+_t('cookie_ok','Kabul et')+'</button></div>';
  document.body.appendChild(b);
  function set(x){try{localStorage.setItem(K,x);}catch(e){} b.remove(); if(x==='1') load();}
  b.querySelector('.cb-ok').onclick=function(){set('1');}; b.querySelector('.cb-no').onclick=function(){set('0');};
})();
