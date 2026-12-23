# -*- coding: utf-8 -*-
"""Cok dilli site ureticisi.
  python3 i18n.py extract <site_dir>         -> tools/i18n/segments.json (Turkce metin parcalari)
  python3 i18n.py build <site_dir> [lang..]  -> /en /ar /ru /de sayfalari + hreflang + dil secici
Ceviriler: tools/i18n/<lang>.json  {"turkce": "ceviri"}
"""
import glob, html, json, os, re, sys
from urllib.parse import quote, unquote

HERE = os.path.dirname(os.path.abspath(__file__))
I18N = os.path.join(HERE, 'i18n')
DOMAIN = 'https://podologdidemaksoy.com'
LANGS = ['en', 'de', 'ru', 'ar']
LANG_NAMES = {'tr': 'Türkçe', 'en': 'English', 'de': 'Deutsch', 'ru': 'Русский', 'ar': 'العربية'}
LANG_SHORT = {'tr': 'TR', 'en': 'EN', 'de': 'DE', 'ru': 'RU', 'ar': 'AR'}
OG_LOCALE = {'tr': 'tr_TR', 'en': 'en_US', 'de': 'de_DE', 'ru': 'ru_RU', 'ar': 'ar_AR'}

PATHS = {
 '/yazilar/tirnak-teli-acitir-mi-ne-kadar-kalir/': '/articles/does-a-nail-brace-hurt/',
 '/': '/', '/hakkimizda/': '/about/', '/hizmetler/': '/services/', '/iletisim/': '/contact/', '/kvkk/': '/privacy/', '/yazilar/': '/articles/',
 '/hizmetler/koruyucu-ayak-bakimi/': '/services/preventive-foot-care/',
 '/hizmetler/diyabetik-ayak-bakimi/': '/services/diabetic-foot-care/',
 '/hizmetler/tirnak-batmasi/': '/services/ingrown-toenail/',
 '/hizmetler/tirnak-mantari/': '/services/nail-fungus/',
 '/hizmetler/topuk-catlagi/': '/services/cracked-heels/',
 '/hizmetler/sporcu-ayak-bakimi/': '/services/sports-foot-care/',
 '/hizmetler/gebe-ayak-bakimi/': '/services/pregnancy-foot-care/',
 '/hizmetler/nasir-bakimi/': '/services/corns-and-calluses/',
 '/hizmetler/deforme-tirnak/': '/services/thickened-nails/',
 '/yazilar/podolog-nedir/': '/articles/what-is-a-podologist/',
 '/yazilar/tirnak-batmasi-neden-olur/': '/articles/ingrown-toenail-causes/',
 '/yazilar/tirnak-mantari-belirtileri/': '/articles/nail-fungus-symptoms/',
 '/yazilar/topuk-catlagi-neden-olur/': '/articles/cracked-heels-causes/',
 '/yazilar/nasir-ve-sigil-farki/': '/articles/corn-vs-wart/',
 '/yazilar/diyabetik-ayakta-gunluk-bakim/': '/articles/diabetic-daily-foot-care/',
 '/yazilar/dogru-ayakkabi-secimi/': '/articles/choosing-the-right-shoes/',
 '/yazilar/nasir-olusumunu-azaltma/': '/articles/preventing-corns/',
 '/yazilar/ayak-terlemesi-ve-koku/': '/articles/sweaty-and-smelly-feet/',
 '/yazilar/yasla-kalinlasan-tirnaklar/': '/articles/thickened-toenails-with-age/',
 '/yazilar/medikal-ayak-bakimi-nedir/': '/articles/what-is-medical-foot-care/',
 '/yazilar/vho-tel-uygulamasi-nedir/': '/articles/vho-nail-brace/',
 '/yazilar/ayak-tirnagi-nasil-kesilir/': '/articles/how-to-cut-toenails/',
 '/yazilar/tirnak-teli-mi-tirnak-cekme-mi/': '/articles/nail-brace-or-nail-removal/',
 '/yazilar/esenyurt-avcilar-buyukcekmece-podolog/': '/articles/podologist-near-beylikduzu/',
 '/yazilar/hamilelikte-ayak-bakimi/': '/articles/foot-care-in-pregnancy/',
 '/yazilar/cocuklarda-tirnak-batmasi/': '/articles/ingrown-toenails-in-children/',
 '/yazilar/kisin-ayak-bakimi/': '/articles/winter-foot-care/',
 '/yazilar/sporcularda-ayak-sorunlari/': '/articles/foot-problems-in-athletes/',
 '/yazilar/yaslilarda-ayak-bakimi/': '/articles/foot-care-for-seniors/',
 '/yazilar/batik-tirnakta-ne-zaman-basvurulmali/': '/articles/ingrown-toenail-when-to-seek-help/',
 '/yazilar/nasir-tekrar-neden-cikar/': '/articles/why-corns-keep-coming-back/',
 '/yazilar/ayak-tirnagi-sorununda-kime-basvurulur/': '/articles/who-to-see-for-toenail-problems/',
 '/yazilar/ilk-podolog-randevusunda-neler-olur/': '/articles/what-to-expect-at-your-first-podologist-visit/',
 '/yazilar/yabanci-hastalar-icin-podolog-rehberi/': '/articles/podologist-in-istanbul-guide-for-international-patients/',
 '/yazilar/bakim-sonrasi-evde-dikkat-edilecekler/': '/articles/home-care-after-podiatric-foot-care/',
 '/yazilar/ayak-tirnagi-renk-degisimi/': '/articles/toenail-colour-changes-what-they-may-mean/',
 '/yazilar/istanbul-havalimanindan-podologa-ulasim/': '/articles/getting-to-us-from-istanbul-airport/',
}
INLINE = {'strong', 'em', 'b', 'i', 'br', 'small'}
ATTRS = ('alt', 'placeholder', 'aria-label', 'title', 'label')
# Sayfanin JS icin kullandigi metinler (main.js varsayilanlari Turkce)
JS_KEYS = {
 'cookie_text': 'Sitemizi geliştirmek için, onay vermeniz halinde analiz çerezleri kullanıyoruz. Ayrıntılar:',
 'cookie_link': 'KVKK ve Çerez Politikası', 'cookie_ok': 'Kabul et', 'cookie_no': 'Reddet',
 'cookie_aria': 'Çerez bildirimi',
 'msg_head': 'Merhaba, randevu talebim:', 'msg_name': 'Ad Soyad', 'msg_tel': 'Telefon', 'msg_svc': 'Hizmet',
 'msg_time': 'Tercih', 'msg_note': 'Not', 'msg_eti': 'Ticari ileti onayı', 'yes': 'Evet', 'no': 'Hayır',
 'mail_subject': 'Randevu talebi',
 'sending': 'Gönderiliyor…', 'sent_ok': 'Talebiniz iletildi. En kısa sürede size dönüş yapacağız.',
 'sent_fields': 'Lütfen ad soyad ve telefon numaranızı (en az 7 rakam) kontrol edin.',
 'sent_wait': 'Kısa sürede çok fazla deneme yapıldı. Lütfen bir dakika sonra tekrar deneyin.',
 'sent_err': 'Şu anda gönderilemedi. Lütfen WhatsApp ile gönderin ya da bizi arayın.',
}

def pages(root):
    out = []
    for f in sorted(glob.glob(os.path.join(root, '**', 'index.html'), recursive=True)):
        rel = '/' + os.path.relpath(os.path.dirname(f), root).replace(os.sep, '/') + '/'
        rel = '/' if rel == '/./' else rel
        if rel.split('/')[1] in LANGS: continue
        if rel in PATHS: out.append((rel, f))
    return out

TOK = re.compile(r'(<!--.*?-->|<[^>]+>)', re.S)

def norm(t):
    return re.sub(r'\s+', ' ', t).strip()

def has_words(t):
    return re.search(r'[A-Za-zÇĞİÖŞÜçğıöşü]', html.unescape(re.sub(r'<[^>]+>', '', t))) is not None

def tagname(tok):
    m = re.match(r'</?\s*([a-zA-Z0-9]+)', tok)
    return m.group(1).lower() if m else None

def walk(s, fn_text, fn_attr):
    """HTML'i token'lara bol; metin+inline etiket dizilerini fn_text ile, ozellikleri fn_attr ile donustur."""
    toks = TOK.split(s)
    out, run, skip = [], [], None
    def flush():
        if not run: return
        raw = ''.join(run); run.clear()
        if has_words(raw):
            lead = raw[:len(raw) - len(raw.lstrip())]; trail = raw[len(raw.rstrip()):]
            out.append(lead + fn_text(raw.strip()) + trail)
        else:
            out.append(raw)
    for t in toks:
        if not t: continue
        if t.startswith('<!--'):
            flush(); out.append(t)
            if 'i18n-skip' in t and not t.startswith('<!--/'): skip = 'i18n'
            if t.startswith('<!--/i18n-skip'): skip = None
            continue
        if skip:
            if t.startswith('<'):
                n = tagname(t)
                if skip in ('script', 'style', 'svg') and t.startswith('</') and n == skip: skip = None
            out.append(t); continue
        if t.startswith('<'):
            n = tagname(t)
            if n in ('script', 'style', 'svg') and not t.startswith('</') and not t.endswith('/>'):
                flush(); out.append(fn_attr(t)); skip = n
                if n == 'script' and 'application/ld+json' in t: skip = 'script'
                continue
            if n in INLINE:
                run.append(fn_attr(t)); continue
            flush(); out.append(fn_attr(t)); continue
        run.append(t)
    flush()
    return ''.join(out)

def attr_walk(tag, fn):
    def rep(m):
        v = html.unescape(m.group(3))
        return m.group(1) + m.group(2) + '="' + html.escape(fn(v), quote=True) + '"' if has_words(v) else m.group(0)
    tag = re.sub(r'(\s)(' + '|'.join(ATTRS) + r')="([^"]*)"', rep, tag)
    if tag.startswith('<meta') and re.search(r'(name="description"|property="og:(title|description)")', tag):
        tag = re.sub(r'(\s)(content)="([^"]*)"', rep, tag)
    # wa.me hazir mesajlari
    def wa(m):
        return m.group(1) + quote(fn(unquote(m.group(2))), safe='') + m.group(3)
    tag = re.sub(r'(href="https://wa\.me/\d+\?text=)([^"]*)(")', wa, tag)
    return tag

def ld_strings(obj, fn):
    if isinstance(obj, dict): return {k: (ld_strings(v, fn) if k not in ('@type', '@context', '@id', 'url', 'item', 'image', 'logo', 'telephone', 'email', 'mainEntityOfPage', 'datePublished', 'dateModified', 'opens', 'closes', 'dayOfWeek', 'addressCountry') else v) for k, v in obj.items()}
    if isinstance(obj, list): return [ld_strings(v, fn) for v in obj]
    if isinstance(obj, str) and has_words(obj): return fn(obj)
    return obj

def process_ld(s, fn):
    def rep(m):
        o = json.loads(m.group(1))
        return '<script type="application/ld+json">' + json.dumps(ld_strings(o, fn), ensure_ascii=False) + '</script>'
    return re.sub(r'<script type="application/ld\+json">(.*?)</script>', rep, s, flags=re.S)

def title_text(s, fn):
    return re.sub(r'<title>(.*?)</title>', lambda m: '<title>' + html.escape(fn(html.unescape(m.group(1))), quote=False) + '</title>', s, flags=re.S)

# ------------------------------------------------------------------ extract
def extract(root):
    segs = {}
    def add(t):
        k = norm(t)
        if k and has_words(k): segs.setdefault(k, len(segs))
        return t
    for rel, f in pages(root):
        s = strip_generated(open(f, encoding='utf-8').read())
        body = s
        walk(body, add, lambda tag: attr_walk(tag, add))
        process_ld(s, add)
    for v in JS_KEYS.values(): add(v)
    os.makedirs(I18N, exist_ok=True)
    keys = sorted(segs, key=segs.get)
    json.dump(keys, open(os.path.join(I18N, 'segments.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print(len(keys), 'segments,', sum(len(k) for k in keys), 'chars')

# ------------------------------------------------------------------ build
def strip_generated(s):
    s = re.sub(r'<!-- i18n-head -->.*?<!-- /i18n-head -->\n?', '', s, flags=re.S)
    s = re.sub(r'<!--i18n-skip-->.*?<!--/i18n-skip-->', '', s, flags=re.S)
    s = re.sub(r'<script type="application/json" id="i18n">.*?</script>\n?', '', s, flags=re.S)
    return s

def lang_url(lang, trpath):
    if lang == 'tr': return trpath
    return '/' + lang + PATHS[trpath]

def switcher(lang, trpath):
    items = []
    for l in ['tr'] + LANGS:
        cur = ' aria-current="true"' if l == lang else ''
        items.append(f'<a href="{lang_url(l, trpath)}" hreflang="{l}" lang="{l}"{cur} title="{LANG_NAMES[l]}">{LANG_SHORT[l]}</a>')
    return '<!--i18n-skip--><span class="lang-switch">' + ''.join(items) + '</span><!--/i18n-skip-->'

def head_links(lang, trpath):
    out = ['<!-- i18n-head -->']
    for l in ['tr'] + LANGS:
        out.append(f'<link rel="alternate" hreflang="{l}" href="{DOMAIN}{lang_url(l, trpath)}">')
    out.append(f'<link rel="alternate" hreflang="x-default" href="{DOMAIN}{lang_url("en", trpath)}">')
    for l in ['tr'] + LANGS:
        if l != lang: out.append(f'<meta property="og:locale:alternate" content="{OG_LOCALE[l]}">')
    out.append('<!-- /i18n-head -->')
    return '\n'.join(out) + '\n'

def rewrite_urls(s, lang):
    def href(m):
        p = m.group(2); base, frag = (p.split('#', 1) + [''])[:2]
        if base == '' and frag: return m.group(0)
        if base == '/panel/randevu': return m.group(1) + '/panel/randevu?dil=' + lang + m.group(3)
        if base in PATHS:
            return m.group(1) + lang_url(lang, base) + ('#' + frag if frag else '') + m.group(3)
        return m.group(0)
    s = re.sub(r'(href=")(/[^"]*)(")', href, s)
    def absu(m):
        p = m.group(2)
        return m.group(1) + DOMAIN + lang_url(lang, p) + m.group(3) if p in PATHS else m.group(0)
    s = re.sub(r'((?:content|href)="' + re.escape(DOMAIN) + r')(/[^"]*)(")', lambda m: (m.group(1)[:-len(DOMAIN)] + DOMAIN + lang_url(lang, m.group(2)) + m.group(3)) if m.group(2) in PATHS else m.group(0), s)
    s = re.sub(r'("(?:url|item|mainEntityOfPage|@id)": ")' + re.escape(DOMAIN) + r'(/[^"#]*)(#[^"]*)?(")',
               lambda m: m.group(1) + DOMAIN + (lang_url(lang, m.group(2)) if m.group(2) in PATHS else m.group(2)) + (m.group(3) or '') + m.group(4), s)
    return s

WRITE_NOTE = {
 'en': '<strong>Write to us in your own language.</strong> Send us a WhatsApp message or an e-mail in English or any language you prefer – we will reply to you in your language, usually the same day.',
 'de': '<strong>Schreiben Sie uns in Ihrer Sprache.</strong> Senden Sie uns eine WhatsApp-Nachricht oder E-Mail auf Deutsch – wir antworten Ihnen auf Deutsch, meist noch am selben Tag.',
 'ru': '<strong>Пишите нам на своём языке.</strong> Отправьте сообщение в WhatsApp или письмо на русском — мы ответим вам по-русски, обычно в тот же день.',
 'ar': '<strong>راسلنا بلغتك.</strong> أرسل لنا رسالة واتساب أو بريدًا إلكترونيًا بالعربية، وسنرد عليك بالعربية، غالبًا في اليوم نفسه.',
}

def write_first(s, lang):
    """Yabanci dil sayfalarinda yazili iletisimi one cikar."""
    note = WRITE_NOTE[lang]
    def cta(m):
        blk = m.group(0)
        tel = re.search(r'<a class="btn btn-coral" href="tel:[^"]*">.*?</a>', blk, re.S)
        wa = re.search(r'<a class="btn btn-white" href="https://wa\.me/[^"]*"[^>]*>.*?</a>', blk, re.S)
        if not (tel and wa): return blk
        t2 = tel.group(0).replace('btn btn-coral', 'btn btn-white'); w2 = wa.group(0).replace('btn btn-white', 'btn btn-coral')
        blk = blk.replace(tel.group(0), '\x00').replace(wa.group(0), '')
        return blk.replace('\x00', w2 + '\n      ' + t2 + f'\n      <p class="lang-note">{note}</p>')
    s = re.sub(r'<div class="aside-card aside-cta">.*?</div>', cta, s, flags=re.S)
    s = re.sub(r'(<form[^>]*id="randevu-form")', lambda m: f'<p class="lang-note lang-note-box">{note}</p>' + m.group(1), s, count=1)
    return s

def decorate(s, lang, trpath, tr_json=None):
    s = strip_generated(s)
    s = re.sub(r'<html[^>]*>', f'<html lang="{lang}"' + (' dir="rtl"' if lang == 'ar' else '') + '>', s, count=1)
    s = re.sub(r'(<meta property="og:locale" content=")[^"]*', lambda m: m.group(1) + OG_LOCALE[lang], s)
    s = s.replace('<link rel="stylesheet" href="/css/style.css', head_links(lang, trpath) + '<link rel="stylesheet" href="/css/style.css', 1)
    s = s.replace('<div class="tb-left">', '<div class="tb-left">' + switcher(lang, trpath), 1)
    if tr_json:
        s = s.replace('</head>', '<script type="application/json" id="i18n">' + json.dumps(tr_json, ensure_ascii=False) + '</script>\n</head>', 1)
    return s

def asset_versions(root):
    import hashlib
    v = lambda p: hashlib.md5(open(os.path.join(root, p), 'rb').read()).hexdigest()[:8]
    return v('css/style.css'), v('js/main.js')

def build(root, langs):
    cv, jv = asset_versions(root)
    f404 = os.path.join(root, '404.html'); t = open(f404, encoding='utf-8').read()
    t = re.sub(r'/css/style\.css(\?v=\w+)?"', f'/css/style.css?v={cv}"', t); t = re.sub(r'/js/main\.js(\?v=\w+)?"', f'/js/main.js?v={jv}"', t)
    open(f404, 'w', encoding='utf-8').write(t)
    import datetime
    today = datetime.date.today()
    upd = lambda t: re.sub(r'<time datetime="[\d-]+">[\d.]+</time>', f'<time datetime="{today.isoformat()}">{today.strftime("%d.%m.%Y")}</time>', t)
    for rel, f in pages(root):
        s = open(f, encoding='utf-8').read()
        s = upd(s)
        s = re.sub(r'/css/style\.css(\?v=\w+)?"', f'/css/style.css?v={cv}"', s)
        s = re.sub(r'/js/main\.js(\?v=\w+)?"', f'/js/main.js?v={jv}"', s)
        open(f, 'w', encoding='utf-8').write(decorate(s, 'tr', rel))
    for lang in langs:
        tr = json.load(open(os.path.join(I18N, lang + '.json'), encoding='utf-8'))
        missing = set()
        def T(t):
            k = norm(t)
            if k in tr and tr[k]: return tr[k]
            if has_words(k): missing.add(k)
            return t
        js = {k: T(v) for k, v in JS_KEYS.items()}
        js['privacy_url'] = lang_url(lang, '/kvkk/')
        for rel, f in pages(root):
            s = strip_generated(open(f, encoding='utf-8').read())
            s = walk(s, T, lambda tag: attr_walk(tag, T))
            s = process_ld(s, T)
            s = rewrite_urls(s, lang)
            s = re.sub(r'(<link rel="canonical" href=")[^"]*', lambda m: m.group(1) + DOMAIN + lang_url(lang, rel), s)
            s = re.sub(r'(<meta property="og:url" content=")[^"]*', lambda m: m.group(1) + DOMAIN + lang_url(lang, rel), s)
            s = s.replace('"inLanguage": "tr"', f'"inLanguage": "{lang}"')
            s = write_first(s, lang)
            s = decorate(s, lang, rel, js)
            out = os.path.join(root, lang, PATHS[rel].strip('/')) if PATHS[rel] != '/' else os.path.join(root, lang)
            os.makedirs(out, exist_ok=True)
            open(os.path.join(out, 'index.html'), 'w', encoding='utf-8').write(s)
        print(lang, 'pages ok; missing:', len(missing))
        if missing:
            json.dump(sorted(missing), open(os.path.join(I18N, f'missing-{lang}.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    sitemap(root)

def sitemap(root):
    from datetime import date
    today = date.today().isoformat()
    langs = ['tr'] + [l for l in LANGS if os.path.isdir(os.path.join(root, l))]
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">']
    for rel in PATHS:
        alts = ''.join(f'<xhtml:link rel="alternate" hreflang="{l}" href="{DOMAIN}{lang_url(l, rel)}"/>' for l in langs)
        if len(langs) > 1: alts += f'<xhtml:link rel="alternate" hreflang="x-default" href="{DOMAIN}{lang_url("en", rel)}"/>'
        for l in langs:
            out.append(f'  <url><loc>{DOMAIN}{lang_url(l, rel)}</loc><lastmod>{today}</lastmod>{alts}</url>')
    out.append('</urlset>')
    open(os.path.join(root, 'sitemap.xml'), 'w', encoding='utf-8').write('\n'.join(out) + '\n')

if __name__ == '__main__':
    cmd, root = sys.argv[1], sys.argv[2]
    if cmd == 'extract': extract(root)
    else: build(root, sys.argv[3:] or LANGS)
