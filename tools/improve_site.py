# -*- coding: utf-8 -*-
"""Podolog sitesi iyilestirmeleri: SEO, icerik, guvenlik, kurumsal kimlik.
Kullanim: python3 improve_site.py <site_dir> <GA_ID veya ->
"""
import json, os, re, shutil, sys, glob
from datetime import date

ROOT = sys.argv[1]
GA_ID = sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] != '-' else ''
DOMAIN = 'https://podologdidemaksoy.com'
TODAY = date.today().isoformat()
FONTSRC = '/tmp/fonts'

# ---------------------------------------------------------------- sayfa meta
META = {
 'index.html': ("Beylikdüzü Podolog | Ayak Bakımı, Tırnak Batması, Mantar | E. Didem Aksoy",
   "Beylikdüzü'nde podolog E. Didem Aksoy: tırnak batması, tırnak mantarı, nasır, topuk çatlağı ve diyabetik ayak bakımı. Steril ortam, randevu: 0538 742 85 95."),
 'hakkimizda/index.html': ("Hakkımızda | Beylikdüzü Podolog E. Didem Aksoy",
   "Podolog E. Didem Aksoy: 20 yıllık deneyim, hijyen ve önleme odaklı çalışma yaklaşımı. Beylikdüzü Ekinoks Rezidans'taki muayenehanemiz hakkında bilgi."),
 'hizmetler/index.html': ("Podolojik Bakım Hizmetleri | Beylikdüzü Podolog",
   "Beylikdüzü'nde koruyucu ayak bakımı, diyabetik ayak, tırnak batması, tırnak mantarı, nasır, topuk çatlağı, deforme tırnak, sporcu ve gebe ayak bakımı."),
 'hizmetler/koruyucu-ayak-bakimi/index.html': ("Koruyucu Ayak Bakımı Beylikdüzü | Podolog E. Didem Aksoy",
   "Podolojik aletlerle doğru tırnak kesimi, freze tekniği ve ölü deriden arındırma ile koruyucu ayak bakımı. Beylikdüzü'nde steril ortamda randevu alın."),
 'hizmetler/diyabetik-ayak-bakimi/index.html': ("Diyabetik Ayak Bakımı Beylikdüzü | Podolog E. Didem Aksoy",
   "Diyabet hastaları için steril koşullarda düzenli podolojik ayak bakımı ve kontrol. Gerekli durumlarda hekime yönlendirme. Beylikdüzü'nde randevu alın."),
 'hizmetler/tirnak-batmasi/index.html': ("Tırnak Batması ve Tel Uygulaması Beylikdüzü | Podolog",
   "Batık tırnakta tırnak kanallarına zarar vermeden podolojik bakım ve tel uygulaması. Beylikdüzü'nde podolog E. Didem Aksoy ile randevu alın."),
 'hizmetler/tirnak-mantari/index.html': ("Tırnak Mantarı Bakımı Beylikdüzü | Podolog E. Didem Aksoy",
   "Tırnak mantarı belirtileri, risk faktörleri ve freze tekniğiyle podolojik bakım. Hekim tedavisini destekleyen yaklaşım. Beylikdüzü'nde randevu alın."),
 'hizmetler/topuk-catlagi/index.html': ("Topuk Çatlağı Bakımı Beylikdüzü | Podolog E. Didem Aksoy",
   "Kuru, sert ve çatlamış topuklarda düzenli podolojik bakım ve evde bakım önerileri. Beylikdüzü'nde podolog E. Didem Aksoy ile randevu alın."),
 'hizmetler/sporcu-ayak-bakimi/index.html': ("Sporcu Ayak Bakımı Beylikdüzü | Podolog E. Didem Aksoy",
   "Koşu ve antrenman yükü altındaki ayaklarda tırnak batması, nasır ve tırnak sorunlarını önlemeye yönelik podolojik bakım. Beylikdüzü'nde randevu."),
 'hizmetler/gebe-ayak-bakimi/index.html': ("Gebe Ayak Bakımı Beylikdüzü | Podolog E. Didem Aksoy",
   "Gebelikte artan yük, ödem ve topuk kuruluğuna karşı konforlu, hijyenik podolojik ayak bakımı. Beylikdüzü'nde podolog E. Didem Aksoy ile randevu alın."),
 'hizmetler/nasir-bakimi/index.html': ("Nasır Bakımı Beylikdüzü | Podolog E. Didem Aksoy",
   "Baskı ve sürtünmeyle oluşan nasırlarda podolojik bakım, nasır ile siğil farkı ve önleme önerileri. Beylikdüzü'nde steril ortamda randevu alın."),
 'hizmetler/deforme-tirnak/index.html': ("Deforme ve Kalın Tırnak Bakımı Beylikdüzü | Podolog",
   "Kalınlaşmış, şekli bozulmuş tırnaklarda değerlendirme ve kontrollü inceltme ile podolojik bakım. Beylikdüzü'nde podolog E. Didem Aksoy ile randevu."),
 'iletisim/index.html': ("İletişim ve Randevu | Beylikdüzü Podolog E. Didem Aksoy",
   "Beylikdüzü Ekinoks Rezidans E1 Blok. Telefon ve WhatsApp: 0538 742 85 95. Pazartesi–Cumartesi 10:00–18:00, Pazar kapalı. Online randevu formu ve yol tarifi."),
 'kvkk/index.html': ("KVKK Aydınlatma Metni ve Çerez Politikası | Podolog E. Didem Aksoy",
   "Kişisel verilerin korunması aydınlatma metni ve sitede kullanılan çerezler hakkında bilgi."),
 'yazilar/index.html': ("Ayak Sağlığı Yazıları | Beylikdüzü Podolog E. Didem Aksoy",
   "Diyabetik ayakta günlük bakım, doğru ayakkabı seçimi ve nasır oluşumunu azaltma üzerine podologdan bilgilendirici yazılar."),
 'yazilar/diyabetik-ayakta-gunluk-bakim/index.html': ("Diyabetik Ayakta Günlük Bakım Nasıl Yapılır? | Podolog",
   "Diyabetik ayakta günlük kontrol, yıkama-kurulama, nemlendirme ve ne zaman uzmana başvurmanız gerektiği. Podolog E. Didem Aksoy'dan öneriler."),
 'yazilar/dogru-ayakkabi-secimi/index.html': ("Doğru Ayakkabı Nasıl Seçilir? Ayak Sağlığı İçin İpuçları | Podolog",
   "Burun genişliği, topuk desteği ve taban yapısı: ayak sağlığı için doğru ayakkabı seçiminde dikkat edilecekler. Podolog E. Didem Aksoy'dan pratik notlar."),
 'yazilar/nasir-olusumunu-azaltma/index.html': ("Nasır Neden Olur, Nasıl Önlenir? | Podolog E. Didem Aksoy",
   "Nasır oluşumunda sürtünme ve baskının rolü, önleme yolları ve ne zaman profesyonel değerlendirme gerektiği. Beylikdüzü podolog önerileri."),
 '404.html': ("Sayfa bulunamadı | Podolog E. Didem Aksoy", "Aradığınız sayfa bulunamadı."),
}

ALT = {
 'koruyucu': 'Podolog tarafından steril aletlerle koruyucu ayak bakımı',
 'batma': 'Batık tırnak (tırnak batması) için podolojik bakım',
 'tel-uygulamasi': 'Tırnak batmasında tel uygulaması',
 'mantar': 'Tırnak mantarında freze tekniğiyle podolojik bakım',
 'topuk': 'Topuk çatlağı için podolojik bakım',
 'nasir': 'Ayakta nasır bakımı',
 'deforme': 'Kalınlaşmış ve deforme tırnak bakımı',
 'diyabetik': 'Diyabetik ayak bakımı ve kontrolü',
 'sporcu': 'Sporcu ayak bakımı',
 'gebe': 'Gebelikte ayak bakımı',
 'ayakkabi': 'Ayak sağlığına uygun ayakkabı seçimi',
 'corap': 'Ayak bakımında doğru çorap seçimi',
 'podolog': 'Podolog E. Didem Aksoy muayenehanesinde ayak bakımı',
 'steril': 'Podoloji muayenehanesinde sterilizasyon ve hijyen alanı',
 'bekleme': 'Beylikdüzü podoloji muayenehanesi bekleme alanı',
 'koltuk': 'Podolojik bakım ünitesi ve ekipman',
}
GALLERY_ALT = {'Bekleme / karşılama alanı', 'Sterilizasyon ve hijyen alanı', 'Bakım ünitesi ve ekipman'}

# ---------------------------------------------------------------- metin duzeltmeleri
TEXT = [
 # abartili / dogrulanamayan iddialar
 ('Acısız bakım', 'Konforlu bakım'),
 ('Steril aletlerle, kişiye acı vermeden', 'Steril aletlerle, konforu önceleyen uygulama'),
 ('Steril aletlerle, hijyenik koşullarda ve acı vermeden bakım uygulanır.', 'Steril aletlerle, hijyenik koşullarda ve konforunuz gözetilerek bakım uygulanır.'),
 ('Podolojik teknikle, kişiye acı vermeden uygulama hedeflenir.', 'Podolojik teknikle, konforunuzu gözeten kontrollü uygulama.'),
 ('ağrıyı minimize edecek şekilde planlanmış bakım ve yönlendirme', 'konforunuzu gözeten planlı bakım ve gerektiğinde hekime yönlendirme'),
 ('Amaç konforlu ilerlemektir; podolojik bakım kişiye acı vermeden gerçekleştirilmeyi hedefler.', 'Amaç konforlu ilerlemektir; uygulama kontrollü yapılır ve rahatsızlık hissettiğiniz an ara verilir.'),
 ('Ekip iş birliği', 'Hekime yönlendirme'),
 ('Dermatoloji ve diyabet takibi', 'Gerektiğinde dermatoloji veya diyabet hekimine ya da ilgili hekime'),
 ('Hekim, podolog ve hasta üçgeninde multidisipliner yaklaşım.', 'Gerektiğinde hekiminizle uyumlu, yönlendirmeye açık yaklaşım.'),
 ('Vücudumuzun giriş kapıları tırnaklarımızdır', 'Küçük ayak sorunları ihmal edilmemeli'),
 ('Podolojik sistem; bakteri ve virüs gibi mikroorganizmaların bu giriş kanallarından girmesinin önlenmesine yardımcı olur.',
  'Hijyenik koşullarda yapılan düzenli podolojik bakım, cilt ve tırnak bütünlüğünü korumaya ve enfeksiyon riskini azaltmaya yardımcı olur.'),
 ('Tırnak mantarına podolojik sistemlerle yaklaşıldığında sorunu düzeltebilir, yaşam kalitenizi geri kazanabilirsiniz. Hekim, podolog ve hasta üçgeni içinde multidisipliner çalışan podoloji;',
  'Tırnak mantarının tanı ve ilaç tedavisi hekim tarafından yapılır; podolojik bakım bu süreci destekler. Podoloji;'),
 ('En az bir iş günü öncesi haber vermeniz, planlamaya saygı göstermenize yardımcı olur.', 'Randevunuza gelemeyecekseniz en az bir iş günü önce haber vermenizi rica ederiz.'),
 ('<p>Podoloji alanında çalışan <strong>E. Didem Aksoy</strong>,', '<p>Yaklaşık 20 yıldır podoloji alanında çalışan <strong>E. Didem Aksoy</strong>,'),
 ('Tırnak kanallarına zarar vermeden, tırnak anatomisine uygun bakım', 'Tırnak kanallarına zarar vermeden, tırnak anatomisine uygun bakım'),
 # ulasim: cevre ilceler
 ("Toplu taşıma: Beylikdüzü'nden metrobüs ve İETT otobüs hatlarıyla ulaşabilirsiniz.",
  "Toplu taşıma: Metrobüs ve İETT otobüs hatlarıyla Beylikdüzü, Esenyurt, Büyükçekmece ve Avcılar'dan kolayca ulaşabilirsiniz."),
]
H1_OLD = 'Ayak sağlığınız için <em>güvenilir, ölçülü</em> bir yaklaşım'
H1_NEW = 'Beylikdüzü podolog: <em>güvenilir, ölçülü</em> ayak ve tırnak bakımı'
REVIEWS_URL = 'https://www.google.com/maps/search/?api=1&amp;query=Podolog%20E.%20Didem%20Aksoy%20Beyl%C4%B1kd%C3%BCz%C3%BC'

LOCAL = {
 "@context": "https://schema.org",
 "@type": ["MedicalBusiness", "LocalBusiness"],
 "@id": DOMAIN + "/#isletme",
 "name": "Podolog E. Didem Aksoy",
 "description": "Beylikdüzü'nde podolojik ayak ve tırnak bakımı: tırnak batması, tırnak mantarı, nasır, topuk çatlağı, diyabetik ayak bakımı.",
 "url": DOMAIN + "/",
 "logo": DOMAIN + "/images/logo.png",
 "image": DOMAIN + "/images/og-image.jpg",
 "telephone": "+905387428595",
 "medicalSpecialty": "Podiatric",
 "address": {"@type": "PostalAddress",
   "streetAddress": "Büyükşehir Mah. Cumhuriyet Cad. Ekinoks Rezidans E1 Blok Kat: 3 Daire: 107",
   "addressLocality": "Beylikdüzü", "addressRegion": "İstanbul", "addressCountry": "TR"},
 "areaServed": ["Beylikdüzü", "Esenyurt", "Büyükçekmece", "Avcılar", "İstanbul"],
 "openingHoursSpecification": [{"@type": "OpeningHoursSpecification",
   "dayOfWeek": ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday"],
   "opens": "10:00", "closes": "18:00"}],
 "founder": {"@type": "Person", "name": "E. Didem Aksoy", "jobTitle": "Podolog"},
 "knowsAbout": ["Podoloji","Ayak bakımı","Tırnak batması","Tırnak mantarı","Nasır","Topuk çatlağı","Diyabetik ayak bakımı"],
}

def ld(obj):
    return '<script type="application/ld+json">' + json.dumps(obj, ensure_ascii=False) + '</script>'

def strip(s):
    import html
    return html.unescape(re.sub(r'<[^>]+>', '', s)).strip()

def faq_schema(s):
    sec = re.search(r'id="sss".*?</section>', s, re.S)
    if not sec: return None
    blk = sec.group(0)
    qs = re.findall(r'<summary[^>]*>(.*?)</summary>\s*(.*?)</details>', blk, re.S)
    if not qs: return None
    return {"@context": "https://schema.org", "@type": "FAQPage",
            "mainEntity": [{"@type": "Question", "name": strip(q),
                            "acceptedAnswer": {"@type": "Answer", "text": strip(a)}} for q, a in qs]}

def breadcrumb(s):
    nav = re.search(r'<p class="crumbs">(.*?)</p>', s, re.S)
    if not nav: return None
    items = re.findall(r'<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', nav.group(1), re.S)
    lst = [{"@type": "ListItem", "position": i+1, "name": strip(n), "item": DOMAIN + h} for i,(h,n) in enumerate(items)]
    canon = re.search(r'<link rel="canonical" href="([^"]+)"', s)
    h1 = re.search(r'<h1[^>]*>(.*?)</h1>', s, re.S)
    if canon and h1: lst.append({"@type": "ListItem", "position": len(lst)+1, "name": strip(h1.group(1)), "item": canon.group(1)})
    return {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": lst} if lst else None

FONT_CSS = []
def setup_fonts():
    d = os.path.join(ROOT, 'fonts'); os.makedirs(d, exist_ok=True)
    specs = [('inter', 'Inter', [400,500,600,700]), ('plus-jakarta-sans', 'Plus Jakarta Sans', [500,600,700,800])]
    ranges = {'latin': 'U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD',
              'latin-ext': 'U+0100-02BA,U+02BD-02C5,U+02C7-02CC,U+02CE-02D7,U+02DD-02FF,U+0304,U+0308,U+0329,U+1D00-1DBF,U+1E00-1E9F,U+1EF2-1EFF,U+2020,U+20A0-20AB,U+20AD-20C0,U+2113,U+2C60-2C7F,U+A720-A7FF'}
    for pkg, fam, ws in specs:
        src = glob.glob(f'{FONTSRC}/fontsource-{pkg}-*/files')[0]
        for w in ws:
            for sub in ('latin-ext', 'latin'):
                fn = f'{pkg}-{sub}-{w}-normal.woff2'
                shutil.copy(os.path.join(src, fn), d)
                FONT_CSS.append(f"@font-face{{font-family:'{fam}';font-style:normal;font-display:swap;font-weight:{w};src:url(/fonts/{fn}) format('woff2');unicode-range:{ranges[sub]}}}")
    css = os.path.join(ROOT, 'css', 'style.css')
    c = open(css, encoding='utf-8').read()
    c = re.sub(r'/\* fonts-start \*/.*?/\* fonts-end \*/\n?', '', c, flags=re.S)
    c = '/* fonts-start */\n' + '\n'.join(FONT_CSS) + '\n/* fonts-end */\n' + c
    if '.cookie-bar' not in c:
        c += ("\n.cookie-bar{position:fixed;left:16px;right:16px;bottom:16px;z-index:9999;max-width:720px;margin:0 auto;"
              "background:#fff;color:var(--ink);border:1px solid var(--line);border-radius:14px;box-shadow:var(--shadow);"
              "padding:16px 18px;display:flex;gap:14px;align-items:center;flex-wrap:wrap;font-size:14px;line-height:1.5}"
              ".cookie-bar p{margin:0;flex:1 1 320px}.cookie-bar a{color:var(--teal)}"
              ".cookie-bar .cb-btns{display:flex;gap:8px}.cookie-bar button{border:0;border-radius:10px;padding:9px 16px;"
              "font:600 14px var(--font);cursor:pointer}.cookie-bar .cb-ok{background:var(--teal);color:#fff}"
              ".cookie-bar .cb-no{background:var(--teal-50);color:var(--ink)}\n"
              ".footer-contact a{color:inherit;text-decoration:none}\n")
    open(css, 'w', encoding='utf-8').write(c)

def make_images():
    from PIL import Image, ImageDraw, ImageFont, ImageFilter
    img_dir = os.path.join(ROOT, 'images')
    navy, orange = (15, 61, 110), (232, 132, 58)
    bold = '/usr/share/fonts/opentype/inter/Inter-ExtraBold.otf'
    semi = '/usr/share/fonts/opentype/inter/Inter-SemiBold.otf'
    def foot_icon(d, ox, oy, k, col_body=navy, col_toe=orange):
        d.ellipse([ox+12*k, oy+14*k, ox+38*k, oy+50*k], fill=col_body)
        for (cx, cy, r, c) in [(20,9,4.2,col_toe),(28.5,7.5,3.1,col_body),(35,9.5,2.7,col_body),(40,13,2.3,col_body),(43.5,17.5,1.9,col_body)]:
            d.ellipse([ox+(cx-r)*k, oy+(cy-r)*k, ox+(cx+r)*k, oy+(cy+r)*k], fill=c)
    # og-image 1200x630
    bg = Image.open(os.path.join(img_dir, 'koruyucu.jpg')).convert('RGB')
    bg = bg.resize((1200, int(bg.height*1200/bg.width))).crop((0, 0, 1200, 630))
    ov = Image.new('RGBA', (1200, 630), (0,0,0,0)); od = ImageDraw.Draw(ov)
    for x in range(1200):
        a = int(240 * max(0, 1 - x/820))
        od.line([(x,0),(x,630)], fill=(*navy, a))
    og = Image.alpha_composite(bg.convert('RGBA'), ov); d = ImageDraw.Draw(og)
    foot_icon(d, 70, 70, 2.2, (255,255,255), orange)
    d.text((190, 82), 'PODOLOG', font=ImageFont.truetype(bold, 40), fill='white')
    d.text((190, 132), 'E. Didem Aksoy', font=ImageFont.truetype(semi, 32), fill=orange)
    d.text((70, 270), 'Beylikdüzü\nAyak ve Tırnak Bakımı', font=ImageFont.truetype(bold, 60), fill='white', spacing=10)
    d.text((70, 440), 'Tırnak batması · Tırnak mantarı · Nasır\nTopuk çatlağı · Diyabetik ayak', font=ImageFont.truetype(semi, 28), fill=(230,238,246), spacing=8)
    d.text((70, 545), 'Randevu: 0538 742 85 95', font=ImageFont.truetype(bold, 30), fill=orange)
    og.convert('RGB').save(os.path.join(img_dir, 'og-image.jpg'), quality=86, optimize=True)
    # favicon / logo kare
    for size, name in [(512,'logo.png'),(180,'apple-touch-icon.png'),(32,'favicon-32.png')]:
        k = size/56.0
        im = Image.new('RGBA', (size,size), (255,255,255,255)); dd = ImageDraw.Draw(im)
        foot_icon(dd, size*0.5-28*k, size*0.5-28*k+1*k, k)
        im.save(os.path.join(img_dir, name))
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 56 56"><rect width="56" height="56" rx="12" fill="#fff"/>'
           '<g transform="translate(0,2)"><path d="M22 44c-6.5 0-9-5-8-12 .8-5.5 3.5-9 3.5-13.5 0-3.5 3-5.5 7.5-5.5s9.5 2 11 6c1.6 4.4-1.4 8-2 13-.8 6.6-3 12-12 12z" fill="#0f3d6e"/>'
           '<circle cx="20" cy="9" r="4.2" fill="#e8843a"/><circle cx="28.5" cy="7.5" r="3.1" fill="#0f3d6e"/><circle cx="35" cy="9.5" r="2.7" fill="#0f3d6e"/>'
           '<circle cx="40" cy="13" r="2.3" fill="#0f3d6e"/><circle cx="43.5" cy="17.5" r="1.9" fill="#0f3d6e"/></g></svg>')
    open(os.path.join(ROOT, 'favicon.svg'), 'w').write(svg)
    shutil.copy(os.path.join(img_dir, 'favicon-32.png'), os.path.join(ROOT, 'favicon.ico'))

FOOTER_CONTACT = ('<h4>İletişim</h4><ul class="footer-contact">'
  '<li><a href="tel:+905387428595">0538 742 85 95</a></li>'
  '<li><a href="https://wa.me/905387428595?text=Merhaba%2C%20randevu%20almak%20istiyorum." target="_blank" rel="noopener">WhatsApp ile yazın</a></li>'
  '<li><a href="/iletisim/#randevu">Online randevu formu</a></li></ul>')

COOKIE_KVKK = ('<h2>Çerezler ve web analitiği</h2>'
  '<p>Sitemizde, sitenin çalışması için gerekli olmayan hiçbir çerez siz onay vermeden kullanılmaz. '
  'Ziyaretçi sayısı ve hangi sayfaların okunduğunu anlamak için Google Analytics (Google LLC) yalnızca çerez bildiriminde '
  '"Kabul et" seçeneğini işaretlemeniz halinde çalışır. Bu araç IP adresinizin kısaltılmış hali, tarayıcı ve cihaz bilgisi gibi '
  'verileri işleyebilir ve bu veriler yurt dışındaki sunuculara aktarılabilir. Onayınızı istediğiniz zaman tarayıcınızın çerezlerini '
  'silerek geri alabilirsiniz; bu durumda bildirim tekrar gösterilir. Yazı tipleri ve görseller kendi sunucumuzdan yüklenir.</p>')

def process(path, rel):
    s = open(path, encoding='utf-8').read()
    title, desc = META.get(rel, (None, None))
    if title:
        s = re.sub(r'<title>.*?</title>', f'<title>{title}</title>', s, flags=re.S)
        s = re.sub(r'(<meta property="og:title" content=")[^"]*', r'\g<1>' + title.replace('\\','\\\\'), s)
    if desc:
        s = re.sub(r'(<meta name="description" content=")[^"]*', lambda m: m.group(1) + desc, s)
        if 'og:description' in s:
            s = re.sub(r'(<meta property="og:description" content=")[^"]*', lambda m: m.group(1) + desc, s)
        else:
            s = s.replace('<meta property="og:url"', f'<meta property="og:description" content="{desc}">\n<meta property="og:url"', 1)
    # google fonts -> yerel
    s = re.sub(r'<link rel="preconnect" href="https://fonts\.g[^>]*>\n?', '', s)
    s = re.sub(r'<link href="https://fonts\.googleapis\.com[^>]*>\n?', '', s)
    # head eklemeleri
    extra = ('<link rel="icon" href="/favicon.svg" type="image/svg+xml">\n'
             '<link rel="icon" href="/images/favicon-32.png" sizes="32x32" type="image/png">\n'
             '<link rel="apple-touch-icon" href="/images/apple-touch-icon.png">\n'
             '<meta name="theme-color" content="#0f3d6e">\n'
             f'<meta property="og:image" content="{DOMAIN}/images/og-image.jpg">\n'
             '<meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">\n'
             '<meta name="twitter:card" content="summary_large_image">\n'
             '<meta name="format-detection" content="telephone=yes">\n')
    s = re.sub(r'<!-- seo-extra -->.*?<!-- /seo-extra -->\n?', '', s, flags=re.S)
    s = s.replace('<link rel="stylesheet" href="/css/style.css">',
                  '<!-- seo-extra -->\n' + extra + '<!-- /seo-extra -->\n<link rel="stylesheet" href="/css/style.css">', 1)
    if rel == '404.html':
        s = re.sub(r'<link rel="canonical"[^>]*>\n?', '', s)
        if 'noindex' not in s:
            s = s.replace('<meta name="viewport"', '<meta name="robots" content="noindex">\n<meta name="viewport"', 1)
    # alt metinleri
    def fix_img(m):
        tag = m.group(0)
        name = re.search(r'/images/([\w-]+)\.jpg', tag)
        alt = re.search(r'alt="([^"]*)"', tag)
        if name and alt and alt.group(1) not in GALLERY_ALT and name.group(1) in ALT:
            tag = tag.replace(f'alt="{alt.group(1)}"', f'alt="{ALT[name.group(1)]}"')
        if 'decoding=' not in tag: tag = tag.replace('<img ', '<img decoding="async" ', 1)
        return tag
    s = re.sub(r'<img[^>]*>', fix_img, s)
    # metin duzeltmeleri
    for a, b in TEXT: s = s.replace(a, b)
    if rel == 'index.html':
        s = re.sub(r'(<h1[^>]*>)\s*' + re.escape(H1_OLD) + r'\s*(</h1>)', r'\g<1>' + H1_NEW + r'\g<2>', s, count=1)
    s = s.replace('href="https://www.google.com/maps"', f'href="{REVIEWS_URL}"')
    # footer iletisim
    if 'footer-contact' not in s:
        s = s.replace('<h4 style="margin-top:1.4rem">Adres</h4>', FOOTER_CONTACT.replace('<h4>', '<h4 style="margin-top:1.4rem">') + '<h4 style="margin-top:1.4rem">Adres</h4>', 1)
    # structured data
    s = re.sub(r'<script type="application/ld\+json">.*?</script>\n?', '', s, flags=re.S)
    blocks = []
    if rel in ('index.html', 'iletisim/index.html', 'hakkimizda/index.html'):
        blocks.append(LOCAL)
    if rel == 'index.html':
        f = faq_schema(s)
        if f: blocks.append(f)
    b = breadcrumb(s)
    if b and rel != 'index.html': blocks.append(b)
    if rel.startswith('hizmetler/') and rel.count('/') == 2:
        blocks.append({"@context": "https://schema.org", "@type": "Service", "name": strip(re.search(r'<h1[^>]*>(.*?)</h1>', s, re.S).group(1)),
                       "serviceType": "Podolojik bakım", "provider": {"@id": DOMAIN + "/#isletme"},
                       "areaServed": "Beylikdüzü, İstanbul", "url": DOMAIN + '/' + rel.replace('index.html', '')})
    if blocks:
        s = s.replace('</head>', ''.join(ld(x) + '\n' for x in blocks) + '</head>', 1)
    # GA kimligi (cerez onayindan sonra yuklenir)
    s = re.sub(r'<body([^>]*?)( data-ga="[^"]*")?>', lambda m: f'<body{m.group(1)}' + (f' data-ga="{GA_ID}"' if GA_ID else '') + '>', s, count=1)
    if rel == 'kvkk/index.html' and 'Çerezler ve web analitiği' not in s:
        s = re.sub(r'(</article>|</section>\s*</main>|</main>)', COOKIE_KVKK + r'\1', s, count=1)
    open(path, 'w', encoding='utf-8').write(s)

JS_EXTRA = r"""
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
  var b=document.createElement('div'); b.className='cookie-bar'; b.setAttribute('role','dialog'); b.setAttribute('aria-label','Çerez bildirimi');
  b.innerHTML='<p>Sitemizi geliştirmek için, onay vermeniz halinde analiz çerezleri kullanıyoruz. Ayrıntılar: <a href="/kvkk/">KVKK ve Çerez Politikası</a>.</p><div class="cb-btns"><button type="button" class="cb-no">Reddet</button><button type="button" class="cb-ok">Kabul et</button></div>';
  document.body.appendChild(b);
  function set(x){try{localStorage.setItem(K,x);}catch(e){} b.remove(); if(x==='1') load();}
  b.querySelector('.cb-ok').onclick=function(){set('1');}; b.querySelector('.cb-no').onclick=function(){set('0');};
})();
"""

def main():
    setup_fonts()
    make_images()
    for path in glob.glob(os.path.join(ROOT, '**', '*.html'), recursive=True):
        process(path, os.path.relpath(path, ROOT).replace(os.sep, '/'))
    js = os.path.join(ROOT, 'js', 'main.js'); c = open(js, encoding='utf-8').read()
    c = re.sub(r'\n/\* cerez onayi.*', '', c, flags=re.S)
    c = c.replace("window.open('https://wa.me/'+f.dataset.wa+'?text='+encodeURIComponent(m),'_blank');",
                  "window.open('https://wa.me/'+f.dataset.wa+'?text='+encodeURIComponent(m),'_blank','noopener');")
    open(js, 'w', encoding='utf-8').write(c + JS_EXTRA)
    # sitemap
    sm = open(os.path.join(ROOT, 'sitemap.xml'), encoding='utf-8').read()
    sm = re.sub(r'\s*<url><loc>[^<]*404\.html</loc>.*?</url>', '', sm)
    sm = re.sub(r'<lastmod>[^<]*</lastmod>', f'<lastmod>{TODAY}</lastmod>', sm)
    open(os.path.join(ROOT, 'sitemap.xml'), 'w', encoding='utf-8').write(sm)
    open(os.path.join(ROOT, 'robots.txt'), 'w').write(f'User-agent: *\nAllow: /\nDisallow: /404.html\n\nSitemap: {DOMAIN}/sitemap.xml\n')
    ht = os.path.join(ROOT, '.htaccess')
    if os.path.exists(ht): os.remove(ht)

main()
print('ok')
