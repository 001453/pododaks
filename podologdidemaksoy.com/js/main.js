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
    var m='Merhaba, randevu talebim:\n\nAd Soyad: '+v('ad')+'\nTelefon: '+v('tel');
    if(v('hizmet'))m+='\nHizmet: '+v('hizmet'); if(v('zaman'))m+='\nTercih: '+v('zaman'); if(v('not'))m+='\nNot: '+v('not');
    m+='\nTicari ileti onayı: '+(f.elements['eti'].checked?'Evet':'Hayır');
    if(via==='wa'){window.open('https://wa.me/'+f.dataset.wa+'?text='+encodeURIComponent(m),'_blank');}
    else if(via==='sms'){location.href='sms:'+f.dataset.tel+'?body='+encodeURIComponent(m);}
  });
})();
