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
  var lead=function(){if(window.gtag)gtag('event','conversion',{send_to:'AW-18615963169/NTNUCJTfr9gdEKGc5KxF',value:1.0,currency:'TRY'});};
  var dl=f.elements['dil'],li={tr:0,en:1,de:2,ru:3,ar:4}[(document.documentElement.lang||'tr').slice(0,2)];if(dl&&li!=null)dl.selectedIndex=li;
  var sync=function(){f.querySelectorAll('[data-other]').forEach(function(o){var w=document.getElementById(o.dataset.other);if(!w)return;var on=o.tagName==='OPTION'?o.selected:o.checked;w.hidden=!on;});};
  f.addEventListener('change',sync);sync();
  f.addEventListener('submit',function(ev){ev.preventDefault();
    if(!f.checkValidity()){f.reportValidity();return;}
    if(window.gtag)gtag('event','randevu_formu',{yontem:via,dil:(document.documentElement.lang||'tr').slice(0,2)});
    var v=function(n){return (f.elements[n].value||'').trim();};
    var m=_t('msg_head','Merhaba, randevu talebim:')+'\n';
    f.querySelectorAll('[data-q]').forEach(function(q){if(q.hidden)return;
      var l=q.querySelector('legend,label');if(!l)return;var k=l.textContent.replace(/[\s*:]+$/,'').trim(),val='';
      var cs=q.querySelectorAll('input[type=checkbox]');
      if(cs.length){var a=[];cs.forEach(function(c){if(c.checked){var t=q.querySelector('label[for="'+c.id+'"]');a.push(t?t.textContent.trim():'');}});val=a.join(', ');}
      else{var e=q.querySelector('select,input,textarea');if(!e)return;val=e.tagName==='SELECT'?(e.value?e.options[e.selectedIndex].text:''):e.value.trim();}
      if(val)m+='\n'+k+(/[?؟]$/.test(k)?' ':': ')+val;});
    m+='\n'+_t('msg_eti','Ticari ileti onayı')+': '+(f.elements['eti'].checked?_t('yes','Evet'):_t('no','Hayır'));
    if(via==='wa'){lead();window.open('https://wa.me/'+f.dataset.wa+'?text='+encodeURIComponent(m+'\n(Didem Aksoy)'),'_blank','noopener');}
    else if(via==='sms'){lead();location.href='sms:'+f.dataset.tel+'?body='+encodeURIComponent(m);}
    else if(via==='mail'){
      var st=document.getElementById('form-status'),bt=f.querySelector('[data-via=mail]');
      var show=function(t,bad){st.hidden=false;st.textContent=t;st.classList.toggle('err',!!bad);};
      show(_t('sending','Gönderiliyor…'));bt.disabled=true;
      fetch('/api/randevu',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:v('ad'),phone:v('tel'),email:v('eposta'),website:v('website'),kvkk:f.querySelector('#f-kvkk').checked,lang:(document.documentElement.lang||'tr').slice(0,2),message:m})})
      .then(function(r){return r.json().catch(function(){return{};}).then(function(j){if(!r.ok||!j.ok)throw r.status;});})
      .then(function(){show(_t('sent_ok','Talebiniz iletildi. En kısa sürede size dönüş yapacağız.'));f.reset();sync();if(dl&&li!=null)dl.selectedIndex=li;if(window.gtag)gtag('event','randevu_eposta');lead();})
      .catch(function(c){if(c===422){show(_t('sent_fields','Lütfen ad soyad ve telefon numaranızı (en az 7 rakam) kontrol edin.'),1);return;}if(c===429){show(_t('sent_wait','Kısa sürede çok fazla deneme yapıldı. Lütfen bir dakika sonra tekrar deneyin.'),1);return;}show(_t('sent_err','Şu anda gönderilemedi. Lütfen WhatsApp ile gönderin ya da bizi arayın.'),1);})
      .then(function(){bt.disabled=false;});
    }
  });
})();

/* cerez onayi + GA4 (yalnizca onaydan sonra) */
(function(){
  var id=document.body.getAttribute('data-ga'); if(!id) return;
  var K='pd_cookie_ok2', ADS='AW-18615963169';
  function load(){ if(window.__ga) return; window.__ga=1;
    var s=document.createElement('script'); s.async=true; s.src='https://www.googletagmanager.com/gtag/js?id='+id; document.head.appendChild(s);
    window.dataLayer=window.dataLayer||[]; window.gtag=function(){dataLayer.push(arguments);};
    gtag('js',new Date()); gtag('config',id,{anonymize_ip:true}); gtag('config',ADS);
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
  var b=document.createElement('div'); b.className='cookie-bar'; b.setAttribute('role','dialog'); b.setAttribute('aria-label',_t('cookie_aria','Çerez bildirimi'));
  b.innerHTML='<p>'+_t('cookie_text','Sitemizi geliştirmek ve reklamlarımızı ölçmek için, onay vermeniz halinde analiz ve reklam ölçüm çerezleri kullanıyoruz. Ayrıntılar:')+' <a href="'+_t('privacy_url','/kvkk/')+'">'+_t('cookie_link','KVKK ve Çerez Politikası')+'</a>.</p><div class="cb-btns"><button type="button" class="cb-no">'+_t('cookie_no','Reddet')+'</button><button type="button" class="cb-ok">'+_t('cookie_ok','Kabul et')+'</button></div>';
  document.body.appendChild(b);
  function set(x){try{localStorage.setItem(K,x);}catch(e){} b.remove(); if(x==='1') load();}
  b.querySelector('.cb-ok').onclick=function(){set('1');}; b.querySelector('.cb-no').onclick=function(){set('0');};
})();
