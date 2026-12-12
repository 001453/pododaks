# -*- coding: utf-8 -*-
"""Turkce blog yazilarini sablondan uretir; yazilar dizini, aside ve sitemap'i gunceller.
Kullanim: python3 build_posts.py <site_dir>"""
import json, os, re, sys, html
from datetime import date
sys.path.insert(0, os.path.dirname(__file__))
from posts_tr import POSTS

ROOT = sys.argv[1]
DOMAIN = 'https://podologdidemaksoy.com'
TODAY = date.today().isoformat()
ARROW = '<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg>'
ALT = {'podolog':'Podolog E. Didem Aksoy muayenehanesinde ayak bakımı','batma':'Batık tırnak (tırnak batması) için podolojik bakım',
       'mantar':'Tırnak mantarında freze tekniğiyle podolojik bakım','topuk':'Topuk çatlağı için podolojik bakım','nasir':'Ayakta nasır bakımı',
       'diyabetik':'Diyabetik ayak bakımı ve kontrolü','ayakkabi':'Ayak sağlığına uygun ayakkabı seçimi',
       'sporcu':'Sporcu ayak bakımı','deforme':'Kalınlaşmış ve deforme tırnak bakımı',
       'koruyucu':'Podolog tarafından steril aletlerle koruyucu ayak bakımı','tel-uygulamasi':'Tırnak batmasında tel uygulaması','gebe':'Gebelikte ayak bakımı'}
CTA = ('\n<p class="art-cta"><strong>Aklınıza takılan bir şey mi var?</strong> Ayağınız ya da tırnaklarınızla ilgili bizden görüş almak isterseniz '
       '<a href="/iletisim/">iletişim sayfamızdan</a> bize ulaşabilir ya da <a href="/panel/randevu">online randevu</a> oluşturabilirsiniz.</p>')
TPL = open(os.path.join(ROOT, 'yazilar/nasir-olusumunu-azaltma/index.html'), encoding='utf-8').read()

def esc(s): return html.escape(s, quote=True)

def aside(cur):
    lis = ''.join(f'<li><a href="/yazilar/{p["slug"]}/"' + (' aria-current="page"' if p['slug']==cur else '') +
                  f'>{p["short"]} {ARROW}</a></li>' for p in POSTS)
    return f'<div class="aside-card"><h3>Diğer yazılar</h3><ul class="aside-list">{lis}</ul></div>'

def page(p):
    s = TPL
    url = f'{DOMAIN}/yazilar/{p["slug"]}/'
    s = re.sub(r'<title>.*?</title>', f'<title>{esc(p["title"])} | Podolog E. Didem Aksoy</title>', s)
    s = re.sub(r'(<meta name="description" content=")[^"]*', lambda m: m.group(1)+esc(p['desc']), s)
    s = re.sub(r'(<meta property="og:description" content=")[^"]*', lambda m: m.group(1)+esc(p['desc']), s)
    s = re.sub(r'(<meta property="og:title" content=")[^"]*', lambda m: m.group(1)+esc(p['title']), s)
    s = re.sub(r'(<meta property="og:url" content=")[^"]*', lambda m: m.group(1)+url, s)
    s = re.sub(r'(<link rel="canonical" href=")[^"]*', lambda m: m.group(1)+url, s)
    s = s.replace('<meta property="og:type" content="website">', '<meta property="og:type" content="article">')
    s = re.sub(r'id="pg-yazilar-[^"]*"', f'id="pg-yazilar-{p["slug"]}"', s)
    s = re.sub(r'(<span>/</span><a href="/yazilar/">Yazılar</a><span>/</span>)[^<]*(</p>)', lambda m: m.group(1)+esc(p['short'])+m.group(2), s)
    s = re.sub(r'<h1>.*?</h1><p>.*?</p>', f'<h1>{esc(p["title"])}</h1><p>{esc(p["lead"])}</p>', s, count=1, flags=re.S)
    s = re.sub(r'(<div class="ph-art"><img[^>]*src="/images/)[\w-]+(\.jpg" alt=")[^"]*', lambda m: m.group(1)+p['img']+m.group(2)+ALT[p['img']], s, count=1)
    s = re.sub(r'<article class="prose">.*?<p class="note">', '<article class="prose">'+p['body']+CTA+'\n    <p class="note">', s, count=1, flags=re.S)
    s = re.sub(r'<div class="aside-card"><h3>Diğer yazılar</h3>.*?</ul></div>', aside(p['slug']), s, count=1, flags=re.S)
    # yapilandirilmis veri
    s = re.sub(r'<script type="application/ld\+json">.*?</script>\n?', '', s, flags=re.S)
    bc = {"@context":"https://schema.org","@type":"BreadcrumbList","itemListElement":[
          {"@type":"ListItem","position":1,"name":"Anasayfa","item":DOMAIN+"/"},
          {"@type":"ListItem","position":2,"name":"Yazılar","item":DOMAIN+"/yazilar/"},
          {"@type":"ListItem","position":3,"name":p['short'],"item":url}]}
    art = {"@context":"https://schema.org","@type":"Article","headline":p['title'],"description":p['desc'],
           "image":f"{DOMAIN}/images/{p['img']}.jpg","inLanguage":"tr","mainEntityOfPage":url,
           "datePublished":p.get('date',TODAY),"dateModified":TODAY,
           "author":{"@type":"Person","name":"E. Didem Aksoy","jobTitle":"Podolog"},
           "publisher":{"@type":"Organization","name":"Podolog E. Didem Aksoy","logo":{"@type":"ImageObject","url":DOMAIN+"/images/logo.png"}}}
    s = s.replace('</head>', ''.join('<script type="application/ld+json">'+json.dumps(x,ensure_ascii=False)+'</script>\n' for x in (bc,art))+'</head>', 1)
    d = os.path.join(ROOT, 'yazilar', p['slug']); os.makedirs(d, exist_ok=True)
    open(os.path.join(d, 'index.html'), 'w', encoding='utf-8').write(s)

def card(p):
    return (f'  <a class="svc svc-art" href="/yazilar/{p["slug"]}/"><span class="svc-img"><img decoding="async" class="ph " src="/images/{p["img"]}.jpg" alt="{ALT[p["img"]]}" width="1200" height="800" loading="lazy"><span class="svc-tag">Ayak sağlığı</span></span>\n'
            f'    <span class="svc-body"><h3>{esc(p["short"])}</h3><p>{esc(p["lead"])}</p><span class="more">Devamını oku {ARROW}</span></span></a>\n')

RELATED = {'tirnak-batmasi':['tirnak-batmasi-neden-olur','cocuklarda-tirnak-batmasi','vho-tel-uygulamasi-nedir','tirnak-teli-mi-tirnak-cekme-mi','ayak-tirnagi-nasil-kesilir'],'tirnak-mantari':['tirnak-mantari-belirtileri'],
 'topuk-catlagi':['kisin-ayak-bakimi','topuk-catlagi-neden-olur'],'nasir-bakimi':['nasir-ve-sigil-farki','nasir-olusumunu-azaltma'],
 'diyabetik-ayak-bakimi':['diyabetik-ayakta-gunluk-bakim'],'koruyucu-ayak-bakimi':['kisin-ayak-bakimi','medikal-ayak-bakimi-nedir','podolog-nedir','ayak-terlemesi-ve-koku','dogru-ayakkabi-secimi'],
 'sporcu-ayak-bakimi':['ayak-terlemesi-ve-koku','dogru-ayakkabi-secimi','tirnak-batmasi-neden-olur'],'deforme-tirnak':['yasla-kalinlasan-tirnaklar','ayak-tirnagi-nasil-kesilir','tirnak-mantari-belirtileri'],
 'gebe-ayak-bakimi':['hamilelikte-ayak-bakimi','topuk-catlagi-neden-olur']}
def related():
    by = {p['slug']: p for p in POSTS}
    for svc, slugs in RELATED.items():
        f = os.path.join(ROOT, 'hizmetler', svc, 'index.html'); s = open(f, encoding='utf-8').read()
        s = re.sub(r'<div class="aside-card rel-posts">.*?</ul></div>', '', s, flags=re.S)
        lis = ''.join(f'<li><a href="/yazilar/{x}/">{by[x]["short"]} {ARROW}</a></li>' for x in slugs)
        s = s.replace('</aside>', f'<div class="aside-card rel-posts"><h3>İlgili yazılar</h3><ul class="aside-list">{lis}</ul></div>\n  </aside>', 1)
        open(f, 'w', encoding='utf-8').write(s)

def main():
    for p in POSTS: page(p)
    related()
    # yazilar dizini
    f = os.path.join(ROOT, 'yazilar/index.html'); s = open(f, encoding='utf-8').read()
    s = re.sub(r'(<section><div class="container"><div class="services">\n).*?(</div></div></section>)', lambda m: m.group(1)+''.join(card(p) for p in POSTS)+m.group(2), s, count=1, flags=re.S)
    s = re.sub(r'(<meta name="description" content=")[^"]*', lambda m: m.group(1)+'Podolog nedir, tırnak batması, tırnak mantarı, kalın tırnak, ayak terlemesi, topuk çatlağı, nasır ve diyabetik ayak bakımı üzerine podologdan bilgilendirici yazılar.', s)
    open(f, 'w', encoding='utf-8').write(s)
    # ana sayfa: en yeni 3 yazi
    f = os.path.join(ROOT, 'index.html'); s = open(f, encoding='utf-8').read()
    blk = re.search(r'id="blog".*?</section>', s, re.S)
    if blk:
        b = blk.group(0)
        nb = re.sub(r'(<div class="services">\n?).*?(</div></div>)', lambda m: m.group(1)+''.join(card(p) for p in POSTS[:3])+m.group(2), b, count=1, flags=re.S)
        s = s.replace(b, nb); open(f, 'w', encoding='utf-8').write(s)
    # sitemap
    f = os.path.join(ROOT, 'sitemap.xml'); sm = open(f, encoding='utf-8').read()
    for p in POSTS:
        loc = f'{DOMAIN}/yazilar/{p["slug"]}/'
        if loc not in sm:
            sm = sm.replace('</urlset>', f'  <url><loc>{loc}</loc><lastmod>{TODAY}</lastmod></url>\n</urlset>')
    open(f, 'w', encoding='utf-8').write(sm)
    print('posts:', len(POSTS))

main()
