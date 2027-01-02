#!/usr/bin/env python3
"""Podolog randevu ve takip paneli (2 kullanici). Veri: SQLite, sadece ad/telefon/randevu/kisa not.
Kullanim:  python3 panel.py adduser <kullanici> <yonetici|personel>   (sifreyi siz yazarsiniz)
           python3 panel.py run
"""
import os, sys, sqlite3, secrets, getpass, urllib.parse, datetime as dt
from functools import wraps
from flask import Flask, g, request, session, redirect, url_for, render_template_string, abort, Response, has_request_context
from werkzeug.security import generate_password_hash, check_password_hash
import time
os.environ['TZ'] = 'Europe/Istanbul'  # sunucu UTC olsa bile randevu saatleri Turkiye saati
try: time.tzset()
except AttributeError: pass

DB = os.environ.get('PANEL_DB', '/var/lib/podolog-panel/panel.db')
KEY = os.environ.get('PANEL_SECRET_FILE', '/var/lib/podolog-panel/secret')
CLINIC = os.environ.get('CLINIC_NAME', 'Podolog E. Didem Aksoy')
SITE = os.environ.get('SITE_URL', 'https://podologdidemaksoy.com').rstrip('/')
ADRES = os.environ.get('CLINIC_ADRES', 'Büyükşehir Mah. Cumhuriyet Cad. Ekinoks Rezidans E1 Blok Kat: 3 Daire: 107, Beylikdüzü / İstanbul')
HARITA = os.environ.get('CLINIC_HARITA', 'https://www.google.com/maps/search/?api=1&query=Podolog%20E.%20Didem%20Aksoy&query_place_id=ChIJh4eOJwpftRQR_I1aaGof8Kk')
HARITA_GIZEM = os.environ.get('CLINIC_HARITA_GIZEM', 'https://www.google.com/maps/search/?api=1&query=Podolog%20Gizem%20Kurnaz&query_place_id=ChIJ3enncWNftRQR7uS8DJUU1JA')
# WhatsApp/SMS mesajlarinin altina giren imza: mesaji hazirlayan kullanici
IMZA = {'fussmedikal': 'FussMedikal', 'didem': 'Podolog E. Didem Aksoy', 'gizem': 'Podolog Gizem Kurnaz'}
app = Flask(__name__)
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax',
                  SESSION_COOKIE_SECURE=os.environ.get('PANEL_INSECURE') != '1',
                  PERMANENT_SESSION_LIFETIME=dt.timedelta(days=7))

def secret():
    os.makedirs(os.path.dirname(KEY), exist_ok=True)
    if not os.path.exists(KEY):
        fd = os.open(KEY, os.O_WRONLY | os.O_CREAT, 0o600); os.write(fd, secrets.token_hex(32).encode()); os.close(fd)
    return open(KEY).read()
app.secret_key = secret()
import json

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT UNIQUE, role TEXT, pw TEXT);
CREATE TABLE IF NOT EXISTS patients(id INTEGER PRIMARY KEY, name TEXT, phone TEXT, note TEXT, consent INTEGER DEFAULT 0, created TEXT);
CREATE TABLE IF NOT EXISTS appts(id INTEGER PRIMARY KEY, patient_id INTEGER, at TEXT, status TEXT DEFAULT 'planlandi',
  shared INTEGER DEFAULT 1, note TEXT, followup TEXT, reminded TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS log(id INTEGER PRIMARY KEY, at TEXT, who TEXT, what TEXT);
CREATE TABLE IF NOT EXISTS notlar(id INTEGER PRIMARY KEY, txt TEXT, due TEXT, saat TEXT, who TEXT, created TEXT, done TEXT, done_by TEXT);
CREATE TABLE IF NOT EXISTS kasa(id INTEGER PRIMARY KEY, tur TEXT, sahip TEXT, tutar INTEGER, yontem TEXT, durum TEXT, patient_id INTEGER,
  kategori TEXT, aciklama TEXT, tarih TEXT, who TEXT, created TEXT, odeyen_who TEXT, iptal TEXT, iptal_who TEXT);
CREATE TABLE IF NOT EXISTS silinen(id INTEGER PRIMARY KEY, at TEXT, who TEXT, veri TEXT);
CREATE TABLE IF NOT EXISTS talepler(id INTEGER PRIMARY KEY, name TEXT, phone TEXT, at TEXT, status TEXT DEFAULT 'bekliyor', created TEXT);
"""
# Randevu ve hasta kayitlarini herkes gorur. Alt kullanici yalniz kendi taleplerini, notlarini ve islemlerini gorur.
# Listede olmayanlar (didem, FussMedikal) her seyi gorur.
KISITLI = ('gizem',)
def kisitli():
    from flask import has_request_context
    if not has_request_context(): return None
    u = (session.get('u') or '').lower()
    return u if u in KISITLI else None

def _gorunum(u):
    # u KISITLI listesinden gelir (sabit deger), SQL'e gomulmesi guvenlidir
    return {'talepler': "SELECT * FROM main.talepler WHERE lower(ifnull(sahip,''))='%s'" % u,
            'notlar': "SELECT * FROM main.notlar WHERE lower(ifnull(who,''))='%s'" % u,
            'log': "SELECT * FROM main.log WHERE lower(ifnull(who,''))='%s'" % u}

class Baglanti(sqlite3.Connection):
    """Kisitli kullanicida her SELECT ayni adli, suzulmus gecici tablolar (WITH) uzerinden calisir."""
    def execute(self, sql, params=()):
        u = kisitli()
        if u and sql.lstrip()[:6].upper() == 'SELECT':
            sql = 'WITH ' + ', '.join('%s AS (%s)' % kv for kv in _gorunum(u).items()) + ' ' + sql.lstrip()
        return super().execute(sql, params)

def db():
    if 'db' not in g:
        os.makedirs(os.path.dirname(DB), exist_ok=True)
        g.db = sqlite3.connect(DB, factory=Baglanti); g.db.row_factory = sqlite3.Row; g.db.executescript(SCHEMA)
        if 'viewers' not in [r[1] for r in g.db.execute('PRAGMA table_info(appts)')]:
            g.db.execute("ALTER TABLE appts ADD COLUMN viewers TEXT DEFAULT ''"); g.db.execute("UPDATE appts SET viewers=''"); g.db.commit()
        for tb in ('talepler', 'patients'):
            if tb == 'talepler' and 'sahip' not in [r[1] for r in g.db.execute('PRAGMA table_info(talepler)')]:
                g.db.execute('ALTER TABLE talepler ADD COLUMN sahip TEXT'); g.db.commit()
            if 'dil' not in [r[1] for r in g.db.execute('PRAGMA table_info(%s)' % tb)]:
                g.db.execute("ALTER TABLE %s ADD COLUMN dil TEXT" % tb); g.db.commit()
        for col in ('kaynak', 'kaynak_at', 'kaynak_not'):
            if col not in [r[1] for r in g.db.execute('PRAGMA table_info(patients)')]:
                g.db.execute("ALTER TABLE patients ADD COLUMN %s TEXT" % col); g.db.commit()
        for col in ('missed', 'onay_gon', 'prev', 'prev_at', 'kontrol_ok', 'yorum', 'kontrol', 'sure', 'son_isl'):
            if col not in [r[1] for r in g.db.execute('PRAGMA table_info(appts)')]:
                g.db.execute("ALTER TABLE appts ADD COLUMN %s TEXT" % col); g.db.commit()
        if g.db.execute('PRAGMA user_version').fetchone()[0] < 1:
            g.db.execute("UPDATE appts SET status='geldi' WHERE status='planlandi' AND EXISTS(SELECT 1 FROM kasa k WHERE k.tur='gelir' AND k.iptal IS NULL "
                         "AND k.patient_id=appts.patient_id AND k.tarih=substr(appts.at,1,10))")
            g.db.execute('PRAGMA user_version=1'); g.db.commit()
    return g.db
@app.teardown_appcontext
def _close(e):
    d = g.pop('db', None)
    if d: d.close()
def now(): return dt.datetime.now().strftime('%Y-%m-%d %H:%M')
def dokun(i):
    db().execute('UPDATE appts SET son_isl=? WHERE id=?', (session.get('u', ''), i))

def log(what, appt=None):
    if appt:
        r = db().execute('SELECT p.name,a.at FROM appts a JOIN patients p ON p.id=a.patient_id WHERE a.id=?', (appt,)).fetchone()
        if r: what += ' - %s (%s)' % (r['name'], r['at'].replace('T', ' '))
    db().execute('INSERT INTO log(at,who,what) VALUES(?,?,?)', (now(), session.get('u', 'otomatik'), what)); db().commit()

def login_required(f):
    @wraps(f)
    def w(*a, **k):
        if 'u' not in session: return redirect(url_for('login'))
        return f(*a, **k)
    return w
def admin_only(f):
    @wraps(f)
    def w(*a, **k):
        if session.get('role') != 'yonetici': abort(403)
        return f(*a, **k)
    return w
def csrf(): 
    if 't' not in session: session['t'] = secrets.token_hex(16)
    return session['t']
@app.before_request
def chk():
    if request.method == 'POST' and request.endpoint not in ('login', 'randevu') and (not session.get('t') or request.form.get('t') != session.get('t')): abort(400)
app.jinja_env.globals['csrf'] = csrf

_KAYIT = {'appts': ('durum', 'geri', 'tasi', 'duzenle', 'sahip_degis', 'kaydedildi', 'sonraki', 'takip', 'adim', 'gonderildi', 'yazildi', 'arandi'),
          'patients': ('hasta', 'hastaduzenle', 'mesaj', 'onay', 'kaynak'), 'talepler': ('talep_islem',), 'notlar': ('not_islem',)}
@app.before_request
def yetki():
    if not kisitli(): return
    i = (request.view_args or {}).get('i')
    for tablo, uclar in _KAYIT.items():
        if request.endpoint in uclar and i is not None and not db().execute('SELECT 1 FROM %s WHERE id=?' % tablo, (i,)).fetchone(): abort(404)
    pid = request.values.get('pid')
    if pid and not db().execute('SELECT 1 FROM patients WHERE id=?', (pid,)).fetchone(): abort(404)

def vis(): return ''  # herkes herkesin eklediklerini gorur
def own(): return ''
def phone_wa(p):
    d = ''.join(c for c in (p or '') if c.isdigit())
    if d.startswith('00'): d = d[2:]
    if d.startswith('0'): d = '90' + d[1:]
    if len(d) == 10: d = '90' + d
    return d
def wa_link(p, text):
    # telefon kayitli degilse numara yazilmaz: WhatsApp kisi secme ekrani acilir, mesaj hazir gelir
    q = urllib.parse.quote(text)
    # telefonda yalniz WhatsApp Business acilir (sirket hatti ona bagli); wa.me kisisel WhatsApp'i acabiliyor
    d = phone_wa(p)
    hedef = 'send?%stext=%s' % ('phone=%s&' % d if d else '', q)
    ua = request.headers.get('User-Agent', '') if has_request_context() else ''
    if 'iPhone' in ua: return 'whatsapp-smb://' + hedef
    if 'Android' in ua: return 'intent://%s#Intent;scheme=whatsapp;package=com.whatsapp.w4b;end' % hedef
    return 'https://wa.me/%s?text=%s' % (d, q)
def imza():
    from flask import has_request_context
    u = (session.get('u') or '').lower() if has_request_context() else ''
    # FussMedikal hattindan gonderimde imza kurum adi degil, hastanin sahibi olan podologdur
    kim = CLINIC if u == 'fussmedikal' else IMZA.get(u, CLINIC)
    return IMZA['gizem'] if kim == CLINIC and _gizemin() else kim
def _gizemin():
    from flask import has_app_context
    return has_app_context() and g.get('sahip') == 'gizem'
def harita(): return HARITA_GIZEM if _gizemin() else HARITA
def mesaj_sahibi(sahip): g.sahip = (sahip or '').split(',')[0].strip().lower()
def hasta_sahibi(pid):
    r = db().execute("SELECT viewers FROM appts WHERE patient_id=? ORDER BY at DESC LIMIT 1", (pid,)).fetchone()
    mesaj_sahibi(r['viewers'] if r else '')
DILLER = ('tr', 'en', 'de', 'ru', 'ar')
def _dl(dil): return dil if dil in DILLER else 'tr'
def reminder_text(name, at, dil='tr'):
    d = dt.datetime.strptime(at.replace(' ', 'T')[:16], '%Y-%m-%dT%H:%M'); dil = _dl(dil)
    D, H = d.strftime('%d.%m.%Y'), d.strftime('%H:%M')
    if dil == 'en': return 'Hello %s, a friendly reminder of your appointment on %s at %s (Istanbul time). If you cannot come, please let us know.\n%s' % (name, D, H, imza())
    if dil == 'de': return 'Guten Tag %s, wir erinnern Sie an Ihren Termin am %s um %s Uhr (Istanbuler Zeit). Falls Sie nicht kommen können, geben Sie uns bitte Bescheid.\n%s' % (name, D, H, imza())
    if dil == 'ru': return 'Здравствуйте, %s! Напоминаем о вашей записи на %s в %s (стамбульское время). Если вы не сможете прийти, пожалуйста, сообщите нам.\n%s' % (name, D, H, imza())
    if dil == 'ar': return 'مرحباً %s، نذكّرك بموعدك بتاريخ %s الساعة %s (بتوقيت إسطنبول). إذا لم تتمكن من الحضور، يرجى إبلاغنا.\n%s' % (name, D, H, imza())
    return 'Merhaba %s, %s tarihinde saat %s için randevunuzu hatırlatmak isteriz. Gelemeyecekseniz lütfen haber veriniz.\n%s' % (name, D, H, imza())
def _dt(at): return dt.datetime.strptime(at.replace(' ', 'T')[:16], '%Y-%m-%dT%H:%M')
def confirm_text(name, at, dil='tr'):
    d = _dt(at); dil = _dl(dil); D, H = d.strftime('%d.%m.%Y'), d.strftime('%H:%M')
    if dil == 'en': return 'Hello %s, your appointment is booked for %s at %s (Istanbul time).\nAddress: %s\nMap: %s\nIf you cannot come, please let us know.\n%s' % (name, D, H, ADRES, harita(), imza())
    if dil == 'de': return 'Guten Tag %s, Ihr Termin ist für den %s um %s Uhr (Istanbuler Zeit) eingetragen.\nAdresse: %s\nKarte: %s\nFalls Sie nicht kommen können, geben Sie uns bitte Bescheid.\n%s' % (name, D, H, ADRES, harita(), imza())
    if dil == 'ru': return 'Здравствуйте, %s! Ваша запись оформлена на %s в %s (стамбульское время).\nАдрес: %s\nКарта: %s\nЕсли вы не сможете прийти, пожалуйста, сообщите нам.\n%s' % (name, D, H, ADRES, harita(), imza())
    if dil == 'ar': return 'مرحباً %s، تم تأكيد موعدك بتاريخ %s الساعة %s (بتوقيت إسطنبول).\nالعنوان: %s\nالخريطة: %s\nإذا لم تتمكن من الحضور، يرجى إبلاغنا.\n%s' % (name, D, H, ADRES, harita(), imza())
    return 'Merhaba %s, randevunuz %s tarihinde saat %s için oluşturuldu.\nAdres: %s\nHarita: %s\nGelemeyecekseniz lütfen haber veriniz.\n%s' % (name, D, H, ADRES, harita(), imza())
def red_text(name, at, dil='tr'):
    d = _dt(at); dil = _dl(dil); D, H = d.strftime('%d.%m.%Y'), d.strftime('%H:%M')
    if dil == 'en': return 'Hello %s, unfortunately %s %s is not available. Please write us another day and time that suits you and we will arrange it.\n%s' % (name, D, H, imza())
    if dil == 'de': return 'Guten Tag %s, leider ist der %s um %s Uhr nicht verfügbar. Schreiben Sie uns gern einen anderen Tag und eine andere Uhrzeit, dann richten wir es ein.\n%s' % (name, D, H, imza())
    if dil == 'ru': return 'Здравствуйте, %s! К сожалению, на %s в %s записаться нельзя. Напишите, пожалуйста, другой удобный день и время, и мы всё организуем.\n%s' % (name, D, H, imza())
    if dil == 'ar': return 'مرحباً %s، للأسف الموعد %s الساعة %s غير متاح. يرجى كتابة يوم ووقت آخر يناسبك وسنقوم بترتيبه.\n%s' % (name, D, H, imza())
    return 'Merhaba %s, %s için talebiniz o saatte uygun değil. Size uygun başka bir gün ve saat yazarsanız ayarlayalım.\n%s' % (name, d.strftime('%d.%m.%Y %H:%M'), imza())
def missed_text(name, at):
    return 'Merhaba %s, %s tarihli randevunuza gelemediniz. Yeni bir randevu planlamak isterseniz bize yazabilirsiniz.\n%s' % (name, _dt(at).strftime('%d.%m.%Y'), imza())
def review_text(name):
    return 'Merhaba %s, bizi tercih ettiğiniz için teşekkür ederiz. Dilerseniz deneyiminizi şu bağlantıdan paylaşabilirsiniz: %s\n%s' % (name, REVIEW_URL, imza())
REVIEW_URL = os.environ.get('REVIEW_URL', '').strip()
HAZIR = [('Adres ve harita', lambda n: 'Merhaba %s, adresimiz: %s\nHarita: %s\n%s' % (n, ADRES, harita(), imza())),
         ('Randevuyu erteleme', lambda n: 'Merhaba %s, randevunuzu başka bir güne almak isterseniz uygun olduğunuz gün ve saati yazabilirsiniz.\n%s' % (n, imza())),
         ('Randevu iptal edildi', lambda n: 'Merhaba %s, randevunuz iptal edilmiştir. Yeniden planlamak isterseniz bize yazabilirsiniz.\n%s' % (n, imza())),
         ('Kısa gecikme', lambda n: 'Merhaba %s, randevunuzda kısa bir gecikme olacak, anlayışınız için teşekkür ederiz.\n%s' % (n, imza())),
         ('Yeni randevu planlayalım', lambda n: 'Merhaba %s, yeni bir randevu planlamak isterseniz uygun gün ve saati yazabilirsiniz.\n%s' % (n, imza())),
         ('Merhaba', lambda n: 'Merhaba %s,\n%s' % (n, imza()))]

RENK = {'gizem': '#1e6fd9', 'didem': '#2e9e4f', 'fussmedikal': '#d81b60'}
GELMEDI = '#8e44ad'
KONTROL = '#e0a800'
KISA = [('gizem', 'Gizem'), ('didem', 'Didem'), ('fussmedikal', 'FussMedikal')]
def renk(n): return RENK.get((n or '').split(',')[0].strip().lower(), '#777777')
def acik(n): return renk(n) + '1f'
def rk(a):
    if a['status'] == 'gelmedi': return GELMEDI
    try: kt = a['kontrol']
    except (KeyError, IndexError): kt = None
    return KONTROL if kt == '1' or kt == 1 else renk(a['viewers'])
def rka(a): return rk(a) + '1f'
def sure(a):
    try: v = int(a['sure'] or 30)
    except (KeyError, IndexError, ValueError, TypeError): v = 30
    return v if 30 <= v <= 480 else 30
def sure_yaz(m): return (('%d saat' % (m // 60) if m % 60 == 0 else '%d,5 saat' % (m // 60)) if m >= 60 else '%d dk' % m).replace(' ', '\u00a0')
SURELER = [30, 60, 90, 120, 150, 180, 240]
def _bit(a): return _dt(a['at']) + dt.timedelta(minutes=sure(a))
def legend():
    from markupsafe import Markup
    return Markup('<div class=c style="padding:8px 12px"><small>Kimin hastası:</small> ' + ' '.join(
        '<span style="display:inline-block;margin:2px 4px;padding:3px 12px;border-radius:12px;background:%s;color:#fff;font-size:14px">%s</span>' % (RENK[k], l) for k, l in KISA) +
        '<span style="display:inline-block;margin:2px 4px;padding:3px 12px;border-radius:12px;background:%s;color:#fff;font-size:14px">Gelmeyen</span><span style="display:inline-block;margin:2px 4px;padding:3px 12px;border-radius:12px;background:%s;color:#222;font-size:14px">Kontrol</span></div>' % (GELMEDI, KONTROL))
app.jinja_env.globals.update(renk=renk, acik=acik, rk=rk, rka=rka, legend=legend, sure=sure, sure_yaz=sure_yaz, bitis=lambda a: _bit(a).strftime('%H:%M'))

def _sahip(d, ad, varsayilan):
    m = {r['name'].lower(): r['name'] for r in d.execute('SELECT name FROM users').fetchall()}
    return m.get((ad or '').strip().lower(), varsayilan)

def step(a):
    """Randevunun siradaki adimi: None | ('durum',) | ('kontrol',) | ('wa', tur, etiket)"""
    try: at = _dt(a['at'])
    except ValueError: return None
    n = dt.datetime.now(); old = (n - at).days > 14; st = a['status']
    if st == 'planlandi':
        if at < n: return ('durum',)
        if not a['onay_gon']: return ('wa', 'onay', 'Onay mesajı gönder (adres ile)')
        if not a['reminded'] and at - n <= dt.timedelta(days=2): return ('wa', 'hatirlat', 'Hatırlat (WhatsApp)')
    elif st == 'geldi' and not old:
        if not a['kontrol_ok'] and not a['followup']: return ('kontrol',)
        if REVIEW_URL and not a['yorum'] and (a['viewers'] or '').lower() != 'gizem': return ('wa', 'yorum', 'Google yorum isteği gönder')
    elif st == 'gelmedi' and not a['missed'] and not old: return ('wa', 'yeniden', 'Yeni randevu mesajı gönder')
    return None

def geri_banner():
    i = request.args.get('geri', '')
    if not i.isdigit(): return None
    r = db().execute('SELECT a.id,a.status,a.prev,a.prev_at,p.name FROM appts a JOIN patients p ON p.id=a.patient_id WHERE a.id=?', (int(i),)).fetchone()
    if r and r['prev'] and r['prev_at'] >= (dt.datetime.now() - dt.timedelta(minutes=10)).strftime('%Y-%m-%d %H:%M'): return r
    return None

STEP_HTML = """{% macro adim(a) %}{% set st = a.step %}{% if st %}{% if st[0]=='wa' %}<form method=post action=/panel/adim/{{a.id}}/{{st[1]}} target=_blank data-sonra="" style="margin:8px 0 4px"><input type=hidden name=t value={{csrf()}}><button class=g style="width:100%;padding:14px;font-size:18px">{{st[2]}}</button></form>
{% elif st[0]=='kontrol' %}<a class="b g" href=/panel/sonraki/{{a.id}} style="display:block;text-align:center;padding:14px;font-size:18px;margin:8px 0 4px">Kontrol / takip planla</a>
{% elif st[0]=='durum' %}<form method=post action=/panel/durum/{{a.id}} class=row style="margin:8px 0 4px"><input type=hidden name=t value={{csrf()}}><button name=s value=geldi class=g style="padding:14px;font-size:18px;flex:1">Geldi</button><button name=s value=gelmedi class=d style="padding:14px;font-size:18px;flex:1">Gelmedi</button></form>{% endif %}{% endif %}{% endmacro %}"""

MINI_HTML = """{% macro mini(a) %}{% set st = a.step %}{% if st %}{% if st[0]=='wa' %}<form method=post action=/panel/adim/{{a.id}}/{{st[1]}} target=_blank data-sonra="" style="display:inline"><input type=hidden name=t value={{csrf()}}><button class=g style="padding:4px 10px;min-height:34px;font-size:14px">{{st[2].split(' (')[0]}}</button></form>
{% elif st[0]=='kontrol' %}<a class="b g" style="padding:4px 10px;min-height:34px;font-size:14px" href=/panel/sonraki/{{a.id}}>Kontrol planla</a>
{% elif st[0]=='durum' %}<form method=post action=/panel/durum/{{a.id}} style="display:inline"><input type=hidden name=t value={{csrf()}}><button name=s value=geldi class=g style="padding:4px 10px;min-height:34px;font-size:14px">Geldi</button> <button name=s value=gelmedi class=d style="padding:4px 10px;min-height:34px;font-size:14px">Gelmedi</button></form>{% endif %}{% endif %}{% endmacro %}"""

BASE = """<!doctype html><html lang=tr><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<meta name=robots content="noindex,nofollow"><title>Randevu Paneli</title>
<link rel=manifest href=/panel/manifest.json><meta name=theme-color content="#2b4a3f"><link rel=apple-touch-icon href=/panel/ikon/180.png>
<meta name=apple-mobile-web-app-capable content=yes><meta name=apple-mobile-web-app-title content=Randevu>
<style>*{-webkit-tap-highlight-color:transparent}body{font:16px/1.4 system-ui;margin:0;background:#f5f6f4;color:#222;-webkit-text-size-adjust:100%}
header{background:#2b4a3f;color:#fff;padding:10px 16px;padding-top:max(10px,env(safe-area-inset-top));display:flex;gap:10px;align-items:center}
header a{color:#fff;text-decoration:none}header .r{margin-left:auto;font-size:14px;text-align:right}main{max-width:900px;margin:auto;padding:12px 12px calc(96px + env(safe-area-inset-bottom))}
.c{background:#fff;border-radius:12px;padding:12px 14px;margin:10px 0;box-shadow:0 1px 3px #0002;overflow-x:auto}
input,select,textarea{font:inherit;font-size:16px;padding:10px;min-height:44px;border:1px solid #bbb;border-radius:8px;width:100%;box-sizing:border-box;margin:3px 0 8px;background:#fff}
input[type=checkbox]{width:22px;min-height:22px;vertical-align:middle;margin:0 6px 0 0}
button,.b{font:inherit;background:#2b4a3f;color:#fff;border:0;border-radius:8px;padding:10px 14px;min-height:44px;box-sizing:border-box;text-decoration:none;display:inline-flex;align-items:center;justify-content:center;cursor:pointer;touch-action:manipulation}
.g{background:#25a244}.x{background:#8a8a8a}.d{background:#b3261e}small{color:#666}.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.row>*{flex:1 1 140px}.row .b,.row button{flex:0 0 auto}table{width:100%;border-collapse:collapse}td,th{padding:8px 6px;border-bottom:1px solid #eee;text-align:left}
nav.tab{position:fixed;left:0;right:0;bottom:0;z-index:10;background:#fff;border-top:1px solid #ddd;display:flex;padding-bottom:env(safe-area-inset-bottom);box-shadow:0 -2px 6px #0001}
nav.tab>a,nav.tab summary{flex:1;text-align:center;padding:10px 2px 8px;color:#2b4a3f;text-decoration:none;font-size:12px;list-style:none;cursor:pointer}
nav.tab>a b,nav.tab summary b{display:block;font-size:22px;line-height:1.1}nav.tab summary::-webkit-details-marker{display:none}
nav.tab details{flex:1;position:relative}nav.tab details[open] .menu{display:block}
nav.tab .menu{display:none;position:absolute;right:0;bottom:100%;background:#fff;border-radius:12px;box-shadow:0 2px 12px #0003;min-width:210px;padding:6px 0;margin-bottom:6px}
nav.tab .menu a{display:block;padding:13px 18px;color:#222;text-decoration:none;font-size:16px}
@media(max-width:600px){.row .b,.row button{flex:1 1 auto}main{padding-left:8px;padding-right:8px}.c{padding:12px}}
@media(min-width:700px){nav.tab{max-width:520px;left:50%;right:auto;transform:translateX(-50%);border-radius:14px 14px 0 0;width:100%}}</style>
<header><b>Randevu Paneli</b>{% if session.u %}<span class=r>{{session.u}}</span>{% endif %}</header><main>{{body|safe}}</main><script src=/panel/betik defer></script>
{% if session.u %}<nav class=tab><a href=/panel/><b>&#9776;</b>Bugün</a><a href=/panel/takvim><b>&#128197;</b>Takvim</a><a href=/panel/yeni><b>&#10133;</b>Yeni</a><a href=/panel/hastalar><b>&#128100;</b>Hastalar</a>
<details><summary><b>&#8943;</b>Daha fazla</summary><div class=menu><a href=/panel/kasa>Kasa defteri</a><a href=/panel/istatistik>İstatistik</a><a href=/panel/sirayla>Hatırlatmalar (sırayla)</a><a href=/panel/notlar>Notlar / Ajanda</a><a href=/panel/gelmeyenler>Gelmeyenler</a><a href=/panel/iptaller>İptaller</a><a href=/panel/ara>Aranacaklar</a><a href=/panel/kayit>Kim ne yaptı</a><a href=/panel/sifre>Şifre değiştir</a><a href=/panel/cikis>Çıkış</a></div></details></nav>{% endif %}</html>"""
def page(tpl, **k):
    from flask import render_template_string as r
    return r(BASE, body=r(tpl, **k))


APPJS = r"""(function(){
(function(){var f=document.getElementById('rdosya');if(!f)return;
var V=JSON.parse(document.getElementById('rvar').textContent),kutu=document.getElementById('rsonuc');
var adlar={},teller={};V.ad.forEach(function(a){adlar[anahtar(a)]=1});V.tel.forEach(function(t){teller[t]=1});
function anahtar(a){return a.replace(/I/g,'\u0131').replace(/\u0130/g,'i').toLowerCase().split(/\s+/).filter(Boolean).join(' ')}
function sade(a){var m={'\u00e7':'c','\u011f':'g','\u0131':'i','\u00f6':'o','\u015f':'s','\u00fc':'u','\u00e2':'a'};
return anahtar(a).replace(/\u0307/g,'').replace(/[\u00e7\u011f\u0131\u00f6\u015f\u00fc\u00e2]/g,function(c){return m[c]}).replace(/[^a-z0-9]+/g,' ').split(' ').filter(function(w){return w&&!/^(hanim|hn|bey|abla|abi|hoca|hasta|ayak|nasir|tirnak|mantar|musteri|\d+)$/.test(w)})}
var bos=V.bos.map(function(a){return{ad:a,s:sade(a)}});
function benzer(ad){var s=sade(ad),bulunan=null;if(!s.length)return null;for(var i=0;i<bos.length;i++){var b=bos[i],t=b.s;if(!t.length||b.alindi)continue;
if(s.slice().sort().join(' ')==t.slice().sort().join(' '))return{b:b,ayni:true};
var kisa=s.length<t.length?s:t,uzun=kisa===s?t:s;if(!bulunan&&kisa.every(function(w){return uzun.indexOf(w)>-1}))bulunan={b:b,ayni:false}}return bulunan}
function no(t){var d=t.replace(/\D/g,'');if(d.indexOf('00')==0)d=d.slice(2);if(d.charAt(0)=='0')d='90'+d.slice(1);if(d.length==10)d='90'+d;return d}
function qp(v){var b=v.replace(/=([0-9A-Fa-f]{2})|[^]/g,function(m,h){return '%'+(h||('0'+m.charCodeAt(0).toString(16)).slice(-2))});try{return decodeURIComponent(b)}catch(e){return v}}
function oku(metin){var s=metin.replace(/\r\n?/g,'\n').replace(/\n[ \t]/g,'').replace(/(QUOTED-PRINTABLE[^\n]*)((?:=\n[^\n]*)+)/gi,function(m,a,b){return a+b.replace(/=\n/g,'')}).split('\n'),o=[],k=null;
s.forEach(function(l){if(/^BEGIN:VCARD/i.test(l)){k={fn:'',n:'',tel:'',tum:[]};return}if(!k)return;if(/^END:VCARD/i.test(l)){o.push(k);k=null;return}
var i=l.indexOf(':');if(i<0)return;var bas=l.slice(0,i).toUpperCase(),v=l.slice(i+1),alan=bas.split(';')[0].replace(/^ITEM\d+\./,'');if(alan!='FN'&&alan!='N'&&alan!='TEL')return;
if(bas.indexOf('QUOTED-PRINTABLE')>-1)v=qp(v);
if(alan=='TEL'){var d=v.replace(/[^\d+]/g,'');if(d.replace(/\D/g,'').length>=10){k.tum.push(no(d));if(!k.tel||/^(\+?90|0)?5/.test(d))k.tel=d}}
else if(alan=='FN')k.fn=v;else{var p=v.split(';');k.n=[p[1],p[2],p[0]].filter(Boolean).join(' ')}});return o}
function el(t,x){var e=document.createElement(t);if(x)e.textContent=x;return e}
f.addEventListener('change',function(){var dosya=f.files[0];if(!dosya)return;var r=new FileReader();r.onload=function(){
var yeni=[],atla=0,telsiz=0;
oku(r.result).forEach(function(k){var ad=(k.fn||k.n).replace(/\\([,;])/g,'$1').replace(/[,;]/g,' ').replace(/\s+/g,' ').trim().slice(0,52);
if(!ad||!k.tel){telsiz++;return}var t=no(k.tel);if(k.tum.some(function(x){return teller[x]})){atla++;return}
var e=benzer(ad),o={ad:ad,tel:k.tel,sec:true,not:''};
if(e&&e.ayni){e.b.alindi=true;o.ad=e.b.ad;o.not='kay\u0131tl\u0131 hasta, yaln\u0131z telefonu eklenecek'}
else{if(e){o.sec=false;o.not='benzer kay\u0131t var: '+e.b.ad}
if(adlar[anahtar(o.ad)]){o.ad=o.ad+' ('+t.slice(-4)+')';o.sec=false;o.not='ayn\u0131 isimde kay\u0131t var, numaras\u0131 farkl\u0131'}
if(adlar[anahtar(o.ad)]){atla++;return}}
k.tum.forEach(function(x){teller[x]=1});adlar[anahtar(o.ad)]=1;yeni.push(o)});
yeni.sort(function(a,b){return a.ad.localeCompare(b.ad,'tr')});ciz(yeni,atla,telsiz)};r.readAsText(dosya,'utf-8')});
function ciz(yeni,atla,telsiz){kutu.textContent='';
var bilgi=el('p',yeni.length+' ki\u015fi listede. '+atla+' ki\u015fi zaten kay\u0131tl\u0131 veya tekrar, '+telsiz+' kay\u0131tta ad ya da telefon yok. Hasta olmayanlar\u0131n i\u015faretini kald\u0131r\u0131n.');kutu.appendChild(bilgi);if(!yeni.length)return;
var ara=el('input');ara.placeholder='Listede ara';ara.style.cssText='width:100%;box-sizing:border-box';kutu.appendChild(ara);
var hepsi=el('button','T\u00fcm\u00fcn\u00fc i\u015faretle / kald\u0131r');hepsi.type='button';kutu.appendChild(hepsi);
var satirlar=yeni.map(function(k){var l=el('label');l.style.cssText='display:block;padding:8px 0;border-bottom:1px solid #eee';var c=el('input');c.type='checkbox';c.checked=k.sec;c.style.width='auto';l.appendChild(c);l.appendChild(document.createTextNode(' '+k.ad+' '));l.appendChild(el('small',k.tel));if(k.not){var u=el('small',' \u2014 '+k.not);u.style.color='#b45309';l.appendChild(u)}kutu.appendChild(l);return{l:l,c:c,k:k}});
var kaydet=el('button');kaydet.type='button';kaydet.style.width='100%';kutu.appendChild(kaydet);
function say(){kaydet.textContent=satirlar.filter(function(s){return s.c.checked}).length+' ki\u015fiyi hasta olarak kaydet'}say();
kutu.addEventListener('change',say);
ara.addEventListener('input',function(){var q=anahtar(ara.value);satirlar.forEach(function(s){s.l.style.display=anahtar(s.k.ad+' '+s.k.tel).indexOf(q)>-1?'block':'none'})});
hepsi.addEventListener('click',function(){var ac=!satirlar.every(function(s){return s.c.checked});satirlar.forEach(function(s){s.c.checked=ac});say()});
kaydet.addEventListener('click',function(){var sec=satirlar.filter(function(s){return s.c.checked}),toplam=sec.length,i=0;if(!toplam||!confirm(toplam+' ki\u015fi hasta olarak kaydedilsin mi?'))return;kaydet.disabled=true;
var t=document.querySelector('input[name=t]').value;
(function gonder(){if(i>=toplam){location.href='/panel/hastalar';return}
var g=new URLSearchParams();g.append('t',t);g.append('kaydet','1');var n=0;while(i+n<toplam&&g.toString().length<9000){var k=sec[i+n].k;g.append('sec',k.ad+', '+k.tel);n++}
kaydet.textContent='Kaydediliyor... '+i+' / '+toplam;
fetch('/panel/hasta-toplu',{method:'POST',body:g,credentials:'same-origin'}).then(function(y){if(!y.ok||y.url.indexOf('giris')>-1)throw 0;i+=n;gonder()}).catch(function(){kaydet.disabled=false;kaydet.textContent='Hata olu\u015ftu ('+i+' / '+toplam+' kaydedildi). Sayfay\u0131 yenileyip dosyay\u0131 tekrar se\u00e7in.'})})()})}
})();
function pad(n){return(n<10?'0':'')+n}
document.addEventListener('submit',function(e){var g=e.target.getAttribute('data-sonra');if(g!==null){setTimeout(function(){if(g)location.href=g;else location.reload()},1500)}});
var ha=document.getElementById('hara');
if(ha&&!ha.value){var sat=[].slice.call(document.querySelectorAll('#hliste .hs'));ha.addEventListener('input',function(){var q=ha.value.trim(),n=0;sat.forEach(function(s){var g=!q||eslesme(q,s.getAttribute('data-ara'))!==null;s.hidden=!g;if(g)n++});document.querySelectorAll('#hliste .harf').forEach(function(h){h.hidden=!!q});document.getElementById('hsayi').textContent=n+' kişi gösteriliyor'})}
var hl=document.getElementById('hliste');
if(hl){var x0=null,y0=0;
var ac=function(s){var m=s.querySelector('.islem'),kapali=m.hidden;hl.querySelectorAll('.islem').forEach(function(x){x.hidden=true});m.hidden=!kapali};
hl.addEventListener('touchstart',function(e){x0=e.touches[0].clientX;y0=e.touches[0].clientY},{passive:true});
hl.addEventListener('touchend',function(e){var s=e.target.closest('.hs');if(!s||x0===null)return;var dx=e.changedTouches[0].clientX-x0,dy=e.changedTouches[0].clientY-y0;x0=null;if(Math.abs(dx)>60&&Math.abs(dy)<40)ac(s)},{passive:true});
hl.addEventListener('click',function(e){var b=e.target.closest('.uc');if(b)ac(b.closest('.hs'))})}
var kv=document.getElementById('kveri');
if(kv){var KL=JSON.parse(kv.textContent),kh=document.getElementById('khara'),ks=document.getElementById('ksonuc'),kp=document.getElementById('kpid'),ko=document.getElementById('kodeme'),kc=document.getElementById('ksecili'),kb=document.getElementById('kbos'),ksh=document.querySelector('select[name=sahip]'),ilk=ksh.value;
var kac=function(t){return String(t).replace(/&/g,'&amp;').replace(/</g,'&lt;')};
var kdurum=function(acik){ko.disabled=!acik;ko.style.opacity=acik?1:.4};
var ksec=function(h){kp.value=h?h[0]:'';ksh.value=(h&&h[3])||ilk;kh.hidden=true;ks.innerHTML='';kb.hidden=true;
kc.innerHTML='<div class=c style="background:#e8f3ed;box-shadow:none"><b>'+(h?kac(h[1]):'Hasta seçilmedi')+'</b> <button type=button class=x id=kdeg style="margin-left:8px">Değiştir</button></div>';kdurum(true);
document.getElementById('kdeg').addEventListener('click',function(){kp.value='';ksh.value=ilk;kc.innerHTML='';kh.hidden=false;kb.hidden=false;kh.value='';kdurum(false);kh.focus()})};
kh.addEventListener('input',function(){var q=kh.value.trim();if(!q){ks.innerHTML='';return}
var m=KL.map(function(h){return [eslesme(q,h[1]+' · '+h[2]),h]}).filter(function(x){return x[0]!==null}).sort(function(a,b){return a[0]-b[0]}).map(function(x){return x[1]}).slice(0,8);
ks.innerHTML=m.length?m.map(function(h){return '<button type=button data-kh="'+h[0]+'" style="display:block;width:100%;text-align:left;margin:4px 0;padding:12px;background:#2b4a3f">'+kac(h[1])+(h[2]?' <small style=color:#cfe3da>'+kac(h[2])+'</small>':'')+'</button>'}).join(''):'<small>Kayıtlı hasta bulunamadı.</small>'});
kh.addEventListener('keydown',function(e){if(e.key==='Enter')e.preventDefault()});
ks.addEventListener('click',function(e){var b=e.target.closest('[data-kh]');if(b)ksec(KL.filter(function(h){return h[0]==b.getAttribute('data-kh')})[0])});
kb.addEventListener('click',function(){ksec(null)});
if(!ko.hasAttribute('data-acik'))kdurum(false);else ksec(null)}
var vd=document.getElementById('veri');if(!vd)return;
var D=JSON.parse(vd.textContent),BUSY=D.busy,ALL=D.ps,NOTES=D.notes||{};
var at=document.getElementById('at'),sel=document.getElementById('pid'),hq=document.getElementById('hq'),mini=document.getElementById('mini');
var AYLAR=['Ocak','Şubat','Mart','Nisan','Mayıs','Haziran','Temmuz','Ağustos','Eylül','Ekim','Kasım','Aralık'],mY,mM;
function iso(d){return d.getFullYear()+'-'+pad(d.getMonth()+1)+'-'+pad(d.getDate())}
function ds(){return iso(new Date())}
function mins(t){return +t.slice(0,2)*60+ +t.slice(3,5)}
function esc(t){return String(t).replace(/&/g,'&amp;').replace(/</g,'&lt;')}
function setDate(d){at.value=d+'T'+((at.value||'').slice(11,16)||'10:00');mY=undefined;paint();var t=document.querySelector('[data-t]');if(t&&t.scrollIntoView)t.scrollIntoView({block:'center',behavior:'smooth'})}
function setTime(t){at.value=((at.value||'').slice(0,10)||ds())+'T'+t;paint()}
function paint(){var sr=document.getElementById('sure'),cd=sr?+sr.value:30,d=(at.value||'').slice(0,10),cur=(at.value||'').slice(11,16),list=BUSY.filter(function(x){return x[0].slice(0,10)==d}),near=[];
document.querySelectorAll('[data-t]').forEach(function(b){var t=b.getAttribute('data-t'),bad=list.some(function(x){var s=mins(x[0].slice(11));return s<mins(t)+cd&&mins(t)<s+(x[4]||30)});b.style.background=bad?'#d98a00':(cur==t?'#25a244':'#8a8a8a')});
var g=document.getElementById('gun');
if(d){g.style.display='block';g.innerHTML='<b>'+d.split('-').reverse().join('.')+' günü randevuları</b><br>'+(list.length?list.map(function(x){return '<span style="display:inline-block;width:10px;height:10px;border-radius:50%;background:'+x[2]+';margin-right:6px"></span>'+x[0].slice(11)+' · '+esc(x[1])+' <small style="color:'+x[2]+'">('+esc(x[3])+')</small>'}).join('<br>'):'<small>Bu gün henüz randevu yok.</small>')+(NOTES[d]?'<br><b>Notlar:</b> '+NOTES[d].map(esc).join(' · '):'')}else g.style.display='none';
if(cur)near=list.filter(function(x){var s=mins(x[0].slice(11));return s<mins(cur)+cd&&mins(cur)<s+(x[4]||30)});
document.getElementById('uyari').innerHTML=near.length?'Bu saatte başka randevu da var (yine de kaydedebilirsiniz): '+near.map(function(x){return x[0].slice(11)+' '+esc(x[1])+' ('+esc(x[3])+')'}).join(', '):'';
drawMini()}
function drawMini(){if(mY===undefined){var b=(at.value||ds()).slice(0,10).split('-');mY=+b[0];mM=+b[1]-1}
var first=new Date(mY,mM,1),start=(first.getDay()+6)%7,days=new Date(mY,mM+1,0).getDate(),cs=(at.value||'').slice(0,10),cnt={};
BUSY.forEach(function(x){var k=x[0].slice(0,10);cnt[k]=(cnt[k]||0)+1});
var h='<div class=row style=margin-bottom:6px><button type=button class=x data-mv="-1" style="flex:0 0 52px">&larr;</button><b style=text-align:center>'+AYLAR[mM]+' '+mY+'</b><button type=button class=x data-mv="1" style="flex:0 0 52px">&rarr;</button></div><table style=table-layout:fixed><tr>';
['Pzt','Sal','Çar','Per','Cum','Cmt','Paz'].forEach(function(n){h+='<th style=text-align:center;padding:2px>'+n+'</th>'});h+='</tr><tr>';
for(var i=0;i<start;i++)h+='<td></td>';
for(var d=1;d<=days;d++){var k=mY+'-'+pad(mM+1)+'-'+pad(d),on=(k==cs);
h+='<td style="padding:2px"><button type=button data-date="'+k+'" style="width:100%;min-height:46px;padding:2px;background:'+(on?'#25a244':(k==ds()?'#e8f3ed':'#fff'))+';color:'+(on?'#fff':'#222')+';border:1px solid #ddd;line-height:1.1;display:block">'+d+'<br><small style="color:'+(on?'#fff':'#25a244')+'">'+(cnt[k]?cnt[k]:'&nbsp;')+(NOTES[k]?' <span style="color:'+(on?'#fff':'#e0a800')+'">&#9679;</span>':'')+'</small></button></td>';
if((start+d)%7==0&&d<days)h+='</tr><tr>'}
mini.innerHTML=h+'</tr></table><small>Gün altındaki sayı = o günkü randevu sayısı.</small>'}
document.addEventListener('click',function(e){var b=e.target.closest?e.target.closest('[data-date],[data-t],[data-mv],[data-hasta],[data-degistir]'):null;if(!b)return;
if(b.hasAttribute('data-hasta'))secHasta(b.getAttribute('data-hasta'));
else if(b.hasAttribute('data-degistir'))secHasta('');
else if(b.hasAttribute('data-date'))setDate(b.getAttribute('data-date'));
else if(b.hasAttribute('data-t'))setTime(b.getAttribute('data-t'));
else{mM+= +b.getAttribute('data-mv');if(mM<0){mM=11;mY--}if(mM>11){mM=0;mY++}drawMini()}});
at.addEventListener('input',function(){mY=undefined;paint()});var sr0=document.getElementById('sure');if(sr0)sr0.addEventListener('change',paint);
var tk=document.querySelector('select[name=tekrar]'),ad=document.querySelector('select[name=adet]');
function ozet(){var o=document.getElementById('ozet'),v=(at.value||'');if(!tk||tk.value=='0'||v.length<16){if(o)o.innerHTML='';return}
var gap=+tk.value,n=+ad.value,p=v.slice(0,10).split('-'),out=[];for(var k=0;k<n;k++){var d=new Date(+p[0],+p[1]-1,+p[2]+gap*k);out.push(pad(d.getDate())+'.'+pad(d.getMonth()+1)+'.'+d.getFullYear())}
o.innerHTML='<small>Saat '+v.slice(11,16)+' için şu günlere randevu oluşturulur:</small><br>'+out.join(', ')}
if(tk){tk.addEventListener('change',function(){document.getElementById('adetbox').style.display=tk.value=='0'?'none':'';ozet()});ad.addEventListener('change',ozet);at.addEventListener('input',ozet);at.addEventListener('change',ozet)}
document.addEventListener('click',function(e){if(e.target.closest&&e.target.closest('[data-date],[data-t]'))setTimeout(ozet,0)});ozet();
function hastaBul(id){return ALL.filter(function(p){return p[0]==id})[0]}
function secHasta(id){sel.value=id||'';var p=id?hastaBul(id):null,sc=document.getElementById('secili'),yb=document.getElementById('yenibox');
if(p){sc.innerHTML='<div class=c style="background:#e8f3ed;box-shadow:none"><b>Seçilen:</b> '+esc(p[1])+' <button type=button class=x data-degistir="1" style="margin-left:8px">Değiştir</button></div>';yb.style.display='none';document.getElementById('sonuc').innerHTML='';hq.value='';hq.style.display='none'}
else{sc.innerHTML='';yb.style.display='';hq.style.display=''}}
function say(t){return t.replace(/\D/g,'')}
function duz(t){var m={'ç':'c','ğ':'g','ı':'i','ö':'o','ş':'s','ü':'u','â':'a','î':'i','û':'u'};return t.replace(/[İI]/g,'i').toLowerCase().replace(/\u0307/g,'').replace(/[çğıöşüâîû]/g,function(c){return m[c]}).replace(/\s+/g,' ').trim()}
function fark(a,b){var o2=null,o=[],i,j;for(j=0;j<=b.length;j++)o[j]=j;for(i=1;i<=a.length;i++){var s=[i];for(j=1;j<=b.length;j++){s[j]=Math.min(o[j]+1,s[j-1]+1,o[j-1]+(a[i-1]!=b[j-1]?1:0));if(i>1&&j>1&&a[i-1]==b[j-2]&&a[i-2]==b[j-1])s[j]=Math.min(s[j],o2[j-2]+1)}o2=o;o=s}return o[b.length]}
function eslesme(q,metin){var k=duz(q),a=duz(metin.split(' · ')[0]),r=say(k);if(r.length>=3&&say(metin).indexOf(r)>-1)return 0;var ks=k.split(' '),ws=a.split(' ');
if(ks.every(function(x){return a.indexOf(x)>-1})||a.replace(/ /g,'').indexOf(k.replace(/ /g,''))>-1)return 0;
return ks.every(function(x){if(a.indexOf(x)>-1)return true;var izin=x.length<4?0:x.length<7?1:2;return izin>0&&ws.some(function(w){return Math.min(fark(x,w),fark(x,w.slice(0,x.length)))<=izin})})?1:null}
hq.addEventListener('input',function(){var q=hq.value.trim(),r=document.getElementById('sonuc');if(!q){r.innerHTML='';return}
var m=ALL.map(function(p){return [eslesme(q,p[1]),p]}).filter(function(x){return x[0]!==null}).sort(function(x,y){return x[0]-y[0]}).map(function(x){return x[1]}).slice(0,15);
r.innerHTML=m.length?m.map(function(p){return '<button type=button class=x data-hasta="'+p[0]+'" style="display:flex;width:100%;justify-content:flex-start;margin:4px 0;padding:12px;background:#2b4a3f">'+esc(p[1])+'</button>'}).join(''):'<small>Kayıtlı hasta bulunamadı. Aşağıya yeni hasta adı ve telefonu yazın.</small>'});
sel.style.display='none';if(sel.value)secHasta(sel.value);
paint();
})();"""

@app.route('/panel/betik')
def appjs():
    return Response(APPJS, content_type='application/javascript; charset=utf-8', headers={'Cache-Control': 'no-cache'})

@app.route('/panel/manifest.json')
def manifest():
    import json
    return Response(json.dumps({'name': 'Randevu Paneli', 'short_name': 'Randevu', 'start_url': '/panel/', 'scope': '/panel/', 'display': 'standalone',
        'background_color': '#f5f6f4', 'theme_color': '#2b4a3f',
        'icons': [{'src': '/panel/ikon/%d.png' % n, 'sizes': '%dx%d' % (n, n), 'type': 'image/png', 'purpose': 'any'} for n in (192, 512)]}), mimetype='application/manifest+json')
@app.route('/panel/ikon/<int:n>.png')
def ikon(n):
    if n not in (180, 192, 512): abort(404)
    return Response(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static', 'ikon-%d.png' % n), 'rb').read(), mimetype='image/png')

@app.route('/panel/giris', methods=['GET', 'POST'])
def login():
    err = ''
    if request.method == 'POST':
        since = (dt.datetime.now() - dt.timedelta(minutes=10)).strftime('%Y-%m-%d %H:%M')
        if db().execute("SELECT COUNT(*) FROM log WHERE what LIKE 'basarisiz giris%' AND at>=?", (since,)).fetchone()[0] >= 10:
            return page("<div class=c style=color:#b3261e>Çok fazla hatalı deneme yapıldı. 10 dakika sonra tekrar deneyin.</div>")
        u = db().execute('SELECT * FROM users WHERE name=? COLLATE NOCASE', (request.form.get('u', '').strip(),)).fetchone()
        if u and check_password_hash(u['pw'], request.form.get('p', '')):
            session.clear(); session.permanent = True; session.update(u=u['name'], role=u['role']); log('giris'); return redirect('/panel/')
        err = 'Kullanıcı adı veya şifre hatalı'; log('basarisiz giris: ' + request.form.get('u', '')[:30])
    return page("<div class=c><form method=post><input type=hidden name=t value=x><p>Kullanıcı<input name=u autofocus><p>Şifre<input type=password name=p><button>Giriş</button><p style=color:#b3261e>{{err}}</form></div>", err=err)
@app.route('/panel/cikis')
def logout(): session.clear(); return redirect('/panel/giris')

# ---- hasta arama: Turkce harf / buyuk-kucuk farketmez, yakin yazilanlar da cikar
def _duz(t):
    t = (t or '').replace('İ', 'i').replace('I', 'i').lower()
    return ' '.join(t.translate(str.maketrans('çğıöşüâîû', 'cgiosuaiu')).replace('\u0307', '').split())

def _fark(a, b):
    """Harf hatasi sayisi (eksik, fazla, yanlis, yer degistirmis)."""
    once2, once = None, list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        simdi = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            simdi[j] = min(once[j] + 1, simdi[j - 1] + 1, once[j - 1] + (a[i - 1] != b[j - 1]))
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]: simdi[j] = min(simdi[j], once2[j - 2] + 1)
        once2, once = once, simdi
    return once[-1]

def _eslesme(q, ad, tel):
    """0 = birebir, 1 = yakin, None = ilgisiz."""
    import re
    k, a = _duz(q), _duz(ad)
    if not k: return 0
    rk_ = re.sub(r'\D', '', k)
    if len(rk_) >= 3 and rk_ in re.sub(r'\D', '', tel or ''): return 0
    if all(x in a for x in k.split()) or k.replace(' ', '') in a.replace(' ', ''): return 0
    for x in k.split():
        if x in a: continue
        izin = 0 if len(x) < 4 else 1 if len(x) < 7 else 2
        if not izin or not any(min(_fark(x, w), _fark(x, w[:len(x)])) <= izin for w in a.split()): return None
    return 1

@app.route('/panel/liste')
@login_required
def liste():
    today = dt.date.today().isoformat()
    sek = request.args.get('g', 'yaklasan')
    if sek not in ('yaklasan', 'gecmis', 'hepsi'): sek = 'yaklasan'
    ara_q = request.args.get('q', '').strip()[:40]
    cond = {'yaklasan': 'substr(a.at,1,10)>=?', 'gecmis': 'substr(a.at,1,10)<?', 'hepsi': '?=?'}[sek]
    prm = [today] if sek != 'hepsi' else [today, today]
    sql = "SELECT a.*,p.name,p.phone FROM appts a JOIN patients p ON p.id=a.patient_id WHERE " + cond
    if ara_q:
        ids = [r['id'] for r in db().execute('SELECT id,name,phone FROM patients').fetchall() if _eslesme(ara_q, r['name'], r['phone']) is not None]
        sql += " AND p.id IN (%s)" % (','.join(map(str, ids)) or '0')
    sql += " ORDER BY a.at " + ('ASC' if sek == 'yaklasan' else 'DESC') + " LIMIT 200"
    rows = db().execute(sql, prm).fetchall()
    rows = [dict(r, step=step(r)) for r in rows]
    n = dt.datetime.now().strftime('%Y-%m-%dT%H:%M'); lim = (dt.datetime.now() + dt.timedelta(days=2)).strftime('%Y-%m-%dT%H:%M')
    q = lambda s, a=(): db().execute(s, a).fetchone()[0]
    sayi = dict(
        hat=q("SELECT COUNT(*) FROM appts WHERE status='planlandi' AND reminded IS NULL AND at>? AND at<=?", (n, lim)),
        gel=q("SELECT COUNT(*) FROM appts WHERE status='gelmedi' AND missed IS NULL"),
        ara=q("SELECT COUNT(*) FROM appts WHERE followup IS NOT NULL AND followup<=? AND status!='iptal'", (dt.date.today().isoformat(),)))
    return page(STEP_HTML + """{% if gb %}<div class=c style=background:#fff8e1><form method=post action=/panel/geri/{{gb.id}} class=row><input type=hidden name=t value={{csrf()}}><input type=hidden name=sonra value=/panel/><span><b>{{gb.name}}</b>: {{gb.status}} olarak işaretlendi.</span><button class=x>Geri al</button></form></div>{% endif %}<div class=c><b>Bugün yapılacaklar</b><div class=row style=margin-top:6px>
<a class="b {{'g' if sayi.hat else 'x'}}" href=/panel/sirayla>Hatırlatılacak: {{sayi.hat}}</a>
<a class="b {{'g' if sayi.gel else 'x'}}" href=/panel/gelmeyenler>Gelmeyene yazılacak: {{sayi.gel}}</a>
<a class="b {{'g' if sayi.ara else 'x'}}" href=/panel/ara>Aranacak / kontrol: {{sayi.ara}}</a></div></div>
{{ legend() }}<div class=c><div class=row><a class="b {{'g' if sek=='yaklasan' else 'x'}}" href="/panel/liste?g=yaklasan">Yaklaşan</a><a class="b {{'g' if sek=='gecmis' else 'x'}}" href="/panel/liste?g=gecmis">Geçmiş</a><a class="b {{'g' if sek=='hepsi' else 'x'}}" href="/panel/liste?g=hepsi">Hepsi</a></div>
<form class=row style=margin-top:8px><input type=hidden name=g value={{sek}}><input name=q value="{{aq}}" placeholder="Hasta adı / telefon ara"><button>Ara</button></form></div>{% for a in rows %}<div class=c style="border-left:8px solid {{rk(a)}}"><div class=row><span><b>{{a.at.replace('T',' ')}}</b><br>{{a.name}} <small>{{a.phone or 'telefon yok'}}</small>
<br><small>{% if a.kontrol=='1' %}<b style="background:#e0a800;color:#222;border-radius:4px;padding:0 5px">KONTROL</b> {% endif %}{{a.status}}{% if a.note %} · {{a.note}}{% endif %}{% if a.viewers %} · <b style="color:{{rk(a)}}">hasta: {{a.viewers}}</b>{% endif %}</small>
</span></div>{{ adim(a) }}
<div class=row style="margin-top:6px">{% if a.phone %}<a class="b x" href="tel:{{a.phone}}">Ara</a>{% endif %}<a class="b x" href="/panel/mesaj/{{a.patient_id}}">Mesaj</a><a class="b x" href="/panel/duzenle/{{a.id}}">Düzenle</a>
{% if a.status=='planlandi' %}<form method=post action=/panel/durum/{{a.id}} style=flex:0><input type=hidden name=t value={{csrf()}}><button name=s value=iptal class=x>İptal</button></form>{% endif %}</div></div>{% else %}<div class=c>Bu görünümde randevu yok.</div>{% endfor %}
<div class=c><b>Son işlemler</b> <small><a href=/panel/kayit>(tümü)</a></small><table>{% for r in son %}<tr><td><small>{{r.at}}</small></td><td>{{r.who}}</td><td>{{r.what}}</td></tr>{% endfor %}</table></div>""", rows=rows, sayi=sayi, sek=sek, aq=ara_q, gb=geri_banner(),
        son=db().execute('SELECT * FROM log WHERE what NOT LIKE ? ORDER BY id DESC LIMIT 6', ('giris%',)).fetchall())


def _active_conflicts(rows):
    """Sureleri cakisan (ust uste binen) iki aktif randevunun id'leri."""
    pts = []
    for r in rows:
        if r['status'] in ('iptal', 'gelmedi'): continue
        try: s = _dt(r['at']); pts.append((r['id'], s, s + dt.timedelta(minutes=sure(r))))
        except ValueError: pass
    bad = set()
    for i, (a, sa, ea) in enumerate(pts):
        for b, sb, eb in pts[i + 1:]:
            if sa < eb and sb < ea: bad.update((a, b))
    return bad

SLOT0, SLOT1 = 9, 22  # takvim gun gorunumu saat araligi (aksam istisna randevulari icin 22:00)

GUNAD = ['Pazartesi', 'Salı', 'Çarşamba', 'Perşembe', 'Cuma', 'Cumartesi', 'Pazar']
AYAD = ['Ocak', 'Şubat', 'Mart', 'Nisan', 'Mayıs', 'Haziran', 'Temmuz', 'Ağustos', 'Eylül', 'Ekim', 'Kasım', 'Aralık']

def _taraf(a): return 1 if (a['viewers'] or '').strip().lower().startswith('gizem') else 0

def _gun_html(d0, taban, aylik_link=False):
    import math
    from flask import render_template_string as r
    from markupsafe import Markup
    rows = db().execute("SELECT a.*,p.name,p.phone FROM appts a JOIN patients p ON p.id=a.patient_id WHERE substr(a.at,1,10)=? ORDER BY a.at", (d0.isoformat(),)).fetchall()
    rows = [dict(x, step=step(x)) for x in rows]
    bad = _active_conflicts(rows)
    notlar_gun = db().execute("SELECT * FROM notlar WHERE due=? ORDER BY done IS NOT NULL, saat IS NULL, saat, id", (d0.isoformat(),)).fetchall()
    labs = []; starts = []
    for h in range(SLOT0, SLOT1):
        for m in (0, 30):
            labs.append('%02d:%02d' % (h, m)); starts.append(dt.datetime.combine(d0, dt.time(h, m)))
    N = len(labs); grid_end = starts[-1] + dt.timedelta(minutes=30)
    blocks = []; diger = []
    gelmedi_n = sum(1 for x in rows if x['status'] == 'gelmedi'); iptal_n = sum(1 for x in rows if x['status'] == 'iptal')
    rows = [x for x in rows if x['status'] not in ('iptal', 'gelmedi')] if True else rows
    for x in rows:
        try: s = _dt(x['at'])
        except ValueError: diger.append(x); continue
        if not (starts[0] <= s < grid_end): diger.append(x); continue
        i = int((s - starts[0]).total_seconds() // 1800)
        n = 1 if x['status'] in ('iptal', 'gelmedi') else max(1, math.ceil((_bit(x) - starts[i]).total_seconds() / 1800))
        blocks.append({'a': x, 'i': i, 'n': min(n, N - i), 'lane': 0})
    blocks.sort(key=lambda b: (b['i'], -b['n']))
    L2 = []; covered = []
    for g_ in (0, 1):   # 0 = sol (Didem, FussMedikal), 1 = sag (Gizem)
        lane_end = []; cov = [False] * N
        for b in blocks:
            if _taraf(b['a']) != g_: continue
            for l, e in enumerate(lane_end):
                if e <= b['i']: b['lane'] = l; lane_end[l] = b['i'] + b['n']; break
            else: b['lane'] = len(lane_end); lane_end.append(b['i'] + b['n'])
            for k in range(b['i'], b['i'] + b['n']): cov[k] = True
        L2.append(max(1, len(lane_end))); covered.append(cov)
    for b in blocks:
        if _taraf(b['a']): b['lane'] += L2[0]
    L = L2[0] + L2[1]
    diger.sort(key=lambda x: (_taraf(x), x['at']))
    return Markup(r(MINI_HTML + """<div class=c><div class=row><a class="b x" href="{{taban}}?gun={{(d0-td(1)).isoformat()}}">&larr;</a><b style=text-align:center>{{d0.strftime('%d.%m.%Y')}} · {{gunad[d0.weekday()]}}{% if d0==today %} (bugün){% endif %}</b><a class="b x" href="{{taban}}?gun={{(d0+td(1)).isoformat()}}">&rarr;</a></div>
<div class=row style=margin-top:8px>{% if aylik_link %}<a class="b x" href="/panel/takvim?ay={{d0.strftime('%Y-%m')}}">Aylık görünüm</a>{% endif %}<a class="b g" href="/panel/yeni?at={{d0.isoformat()}}T10:00">+ Randevu ekle</a></div></div>
<div class=c style="background:#fffbe6"><div class=row style="justify-content:space-between"><b>Notlar / ajanda</b><a class="b x" style="padding:4px 12px;min-height:34px;font-size:14px;flex:0 0 auto" href="/panel/notlar?tarih={{d0.isoformat()}}">+ Not ekle</a></div>{% for n in notlar_gun %}<div class=row style="gap:6px;margin-top:6px;align-items:center"><div style="flex:1;min-width:0;word-break:break-word;{% if n.done %}text-decoration:line-through;color:#888{% endif %}">{% if n.saat %}<b>{{n.saat}}</b> {% endif %}{{n.txt}} <small style="color:{{renk(n.who)}}">{{n.who}}</small></div>{% if not n.done %}<form method=post action=/panel/not/{{n.id}}/tamam style="flex:0 0 auto"><input type=hidden name=t value={{csrf()}}><input type=hidden name=geri value="{{taban}}?gun={{d0.isoformat()}}"><button class=g style="padding:4px 12px;min-height:34px;font-size:14px">Tamam</button></form>{% endif %}</div>{% else %}<small style="color:#888">Bu güne not yok.</small>{% endfor %}</div>
{% if bad %}<div class=c style="background:#fff3e0;color:#8a5200"><b>Bilgi:</b> aynı saate denk gelen randevular yan yana gösterilir. Sorun değil, sadece hatırlatma.</div>{% endif %}
{% if aktif %}<details class=c><summary><b>Toplu işlem</b> <small>({{aktif}} planlı randevu)</small></summary><div class=row style="margin-top:8px"><form method=post action=/panel/gun/{{d0.isoformat()}}/ertele style=flex:1><input type=hidden name=t value={{csrf()}}><button class=x style="width:100%">Hepsini ertesi güne kaydır</button></form><form method=post action=/panel/gun/{{d0.isoformat()}}/gelmedi style=flex:1><input type=hidden name=t value={{csrf()}}><button class=d style="width:100%">Hepsi gelmedi</button></form></div><small>Ertesi güne kaydırırken saatler aynı kalır, hastalara yeni onay mesajı gönderilebilir. "Hepsi gelmedi": planlı tüm randevular mor "Gelmeyenler" listesine gider. İşlemden önce gelenleri "Geldi" yapın.</small></details>{% endif %}
{% set kolon = '50px repeat(%d,minmax(0,%.3ffr)) repeat(%d,minmax(0,%.3ffr)) 26px' % (L2[0], 1/L2[0], L2[1], 1/L2[1]) %}<div class=c><div style="display:grid;grid-template-columns:{{kolon}};column-gap:6px;margin-bottom:4px;text-align:center;font-weight:800"><div style="grid-column:2/span {{L2[0]}};color:{{renk('didem')}}">Didem</div><div style="grid-column:{{2+L2[0]}}/span {{L2[1]}};color:{{renk('gizem')}}">Gizem</div></div><div style="display:grid;grid-template-columns:{{kolon}};column-gap:6px;grid-auto-rows:minmax(38px,auto)">
{% for lab in labs %}{% set ri = loop.index %}{% set k = loop.index0 %}<div style="grid-row:{{ri}};grid-column:1/-1;border-bottom:1px solid #eee"></div><div style="grid-row:{{ri}};grid-column:1;align-self:center"><b>{{lab}}</b></div>{% for ad, bas in [('didem',2),('gizem',2+L2[0])] %}{% if not covered[loop.index0][k] %}<a href="/panel/yeni?at={{d0.isoformat()}}T{{lab}}&sahip={{ad}}" style="grid-row:{{ri}};grid-column:{{bas}}/span {{L2[loop.index0]}};align-self:center;text-align:center;color:#25a244;text-decoration:none">+ boş</a>{% endif %}{% endfor %}{% if covered[0][k] or covered[1][k] %}<a href="/panel/yeni?at={{d0.isoformat()}}T{{lab}}" title="Bu saate yine de randevu ver" style="grid-row:{{ri}};grid-column:{{L+2}};align-self:center;text-align:center;color:#999;text-decoration:none;font-size:20px">+</a>{% endif %}{% endfor %}
{% for b in blocks %}{% set r = b.a %}<a href=/panel/tasi/{{r.id}} style="display:block;grid-row:{{b.i+1}} / span {{b.n}};grid-column:{{b.lane+2}};align-self:stretch;margin:3px 0;padding:6px 10px;border-radius:6px;box-sizing:border-box;min-width:0;text-decoration:none;color:#222;border-left:6px solid {{rk(r)}};background:{% if r.status=='iptal' %}#eee{% else %}{{rka(r)}}{% endif %}"><b style="font-size:17px">{{r.name}}</b><br><small>{% if r.kontrol=='1' %}<b style="background:#e0a800;color:#222;border-radius:4px;padding:0 5px">KONTROL</b> {% endif %}{{r.at.replace('T',' ')[11:16]}}{% if sure(r)>30 %}–{{bitis(r)}}{% endif %} · <b>{{sure_yaz(sure(r))}}</b>{% if r.status=='geldi' %} · <b style="background:#1e7d36;color:#fff;border-radius:4px;padding:0 5px">&#10003; GELDİ</b>{% elif r.status!='planlandi' %} · {{r.status}}{% endif %}{% if r.viewers %} · <b style="color:{{rk(r)}}">{{r.viewers}}</b>{% endif %}</small></a>{% endfor %}
</div></div>
{% if gelmedi_n or iptal_n %}<div class=c style="padding:8px 12px"><small>Bu günden kalkanlar: {% if gelmedi_n %}<a href=/panel/gelmeyenler style="color:#8e44ad"><b>{{gelmedi_n}} gelmedi</b></a>{% endif %}{% if gelmedi_n and iptal_n %} · {% endif %}{% if iptal_n %}<a href=/panel/iptaller style="color:#666"><b>{{iptal_n}} iptal</b></a>{% endif %} (listelerinde duruyor)</small></div>{% endif %}
{% if diger %}<div class=c><b>Mesai dışı saatler</b>{% for r in diger %}<div style="padding:5px 8px;margin:3px 0;border-radius:6px;border-left:6px solid {{rk(r)}};background:{{rka(r)}}"><a href=/panel/duzenle/{{r.id}}><b>{{r.name}}</b></a> <small>{{r.at.replace('T',' ')[11:16]}} · {{r.viewers}}</small></div>{% endfor %}</div>{% endif %}""",
        d0=d0, gelmedi_n=gelmedi_n, iptal_n=iptal_n, notlar_gun=notlar_gun, labs=labs, blocks=blocks, covered=covered, L=L, diger=diger, bad=bad, L2=L2, aktif=sum(1 for x in rows if x['status']=='planlandi'), td=lambda n: dt.timedelta(days=n), gunad=GUNAD, taban=taban, today=dt.date.today(), aylik_link=aylik_link))

def _ay_html(y, m, secili, taban):
    import calendar
    from flask import render_template_string as r
    from markupsafe import Markup
    first = dt.date(y, m, 1); last = dt.date(y + (m == 12), m % 12 + 1, 1)
    rows = db().execute("SELECT a.id,a.at,a.status,a.sure FROM appts a WHERE substr(a.at,1,10)>=? AND substr(a.at,1,10)<? ORDER BY a.at", (first.isoformat(), last.isoformat())).fetchall()
    bygun = {}
    for x in rows: bygun.setdefault(x['at'][:10], []).append(x)
    info = {k: (sum(1 for x in v if x['status'] not in ('iptal', 'gelmedi')), bool(_active_conflicts(v))) for k, v in bygun.items()}
    hf = calendar.Calendar(0).monthdatescalendar(y, m); ntm = {}
    for x in db().execute("SELECT due FROM notlar WHERE done IS NULL AND due>=? AND due<=?", (hf[0][0].isoformat(), hf[-1][-1].isoformat())): ntm[x['due']] = ntm.get(x['due'], 0) + 1
    prev = (first - dt.timedelta(days=1)).strftime('%Y-%m'); nxt = last.strftime('%Y-%m')
    return Markup(r("""<div class=c><div class=row><a class="b x" href="{{taban}}?ay={{prev}}{% if secili %}&gun={{secili.isoformat()}}{% endif %}">&larr;</a><b style=text-align:center>{{ayad}} {{y}}</b><a class="b x" href="{{taban}}?ay={{nxt}}{% if secili %}&gun={{secili.isoformat()}}{% endif %}">&rarr;</a></div>
<table style="table-layout:fixed;margin-top:6px"><tr>{% for n in ['Pzt','Sal','Çar','Per','Cum','Cmt','Paz'] %}<th style=text-align:center>{{n}}</th>{% endfor %}</tr>
{% for w in weeks %}<tr>{% for d in w %}{% set c = info.get(d.isoformat()) %}<td style="text-align:center;padding:1px;{% if d.month!=m %}opacity:.35;{% endif %}"><a href="{{taban}}?gun={{d.isoformat()}}&ay={{d.strftime('%Y-%m') if d.month==m else ym}}" style="display:block;padding:7px 0;border-radius:8px;text-decoration:none;{% if secili==d %}background:#25a244;color:#fff{% elif d==today %}background:#e8f3ed;color:#222{% else %}color:#222{% endif %}">{{d.day}}<br>{% if c %}<small style="{% if secili==d %}color:#fff{% elif c[1] %}color:#b36b00;font-weight:bold{% endif %}">{{c[0]}}{% if c[1] %}*{% endif %}</small>{% else %}<small>&nbsp;</small>{% endif %}{% if ntm.get(d.isoformat()) %}<span style="color:{{'#fff' if secili==d else '#e0a800'}};font-size:11px"> ●</span>{% endif %}</a></td>{% endfor %}</tr>{% endfor %}</table>
<small>Sayı = o günkü randevu sayısı, sarı nokta = o güne not var. Bir güne dokunursanız saatleri aşağıda açılır.</small></div>""",
        weeks=hf, ntm=ntm, info=info, today=dt.date.today(), m=m, y=y, ayad=AYAD[m - 1], prev=prev, nxt=nxt, taban=taban, secili=secili, ym='%04d-%02d' % (y, m)))

@app.route('/panel/takvim')
@login_required
def takvim():
    today = dt.date.today()
    gun = request.args.get('gun')
    if gun:
        try: d0 = dt.date.fromisoformat(gun)
        except ValueError: abort(400)
        return page("""{{ legend() }}{{ g }}""", g=_gun_html(d0, '/panel/takvim', True))
    ay = request.args.get('ay') or today.strftime('%Y-%m')
    try: y, m = map(int, ay.split('-')); dt.date(y, m, 1)
    except ValueError: abort(400)
    return page("""{{ a }}{{ legend() }}<div class=c><a class="b g" href="/panel/takvim?gun={{today.isoformat()}}">Bugünün saatleri</a></div>""", a=_ay_html(y, m, None, '/panel/takvim'), today=today)

@app.route('/panel/')
@login_required
def home():
    today = dt.date.today()
    try: d0 = dt.date.fromisoformat(request.args.get('gun') or today.isoformat())
    except ValueError: d0 = today
    try: y, m = map(int, (request.args.get('ay') or d0.strftime('%Y-%m')).split('-')); dt.date(y, m, 1)
    except ValueError: y, m = d0.year, d0.month
    n = dt.datetime.now().strftime('%Y-%m-%dT%H:%M'); lim = (dt.datetime.now() + dt.timedelta(days=2)).strftime('%Y-%m-%dT%H:%M')
    q = lambda s, a=(): db().execute(s, a).fetchone()[0]
    sayi = dict(
        hat=q("SELECT COUNT(*) FROM appts WHERE status='planlandi' AND reminded IS NULL AND at>? AND at<=?", (n, lim)),
        gel=q("SELECT COUNT(*) FROM appts WHERE status='gelmedi' AND missed IS NULL"),
        tal=q("SELECT COUNT(*) FROM talepler WHERE status='bekliyor'"),
        nt=q("SELECT COUNT(*) FROM notlar WHERE done IS NULL AND due IS NOT NULL AND due<=?", (today.isoformat(),)),
        ara=q("SELECT COUNT(*) FROM appts WHERE followup IS NOT NULL AND followup<=? AND status!='iptal'", (today.isoformat(),)))
    return page("""{% if gb %}<div class=c style=background:#fff8e1><form method=post action=/panel/geri/{{gb.id}} class=row><input type=hidden name=t value={{csrf()}}><input type=hidden name=sonra value=/panel/><span><b>{{gb.name}}</b>: {{gb.status}} olarak işaretlendi.</span><button class=x>Geri al</button></form></div>{% endif %}
<div class=c style="padding:8px"><div class=row style="gap:6px">{% for h, l, c in [('/panel/talepler','Talep',sayi.tal),('/panel/notlar','Not',sayi.nt),('/panel/sirayla','Hatırlatma',sayi.hat),('/panel/gelmeyenler','Gelmeyen',sayi.gel),('/panel/ara','Aranacak',sayi.ara)] %}<a class="b {{'g' if c else 'x'}}" href="{{h}}" style="padding:6px 12px;min-height:36px;font-size:14px;flex:0 0 auto">{{l}} {{c}}</a>{% endfor %}
<a class="b g" href=/panel/kasa style="padding:6px 12px;min-height:36px;font-size:14px;flex:0 0 auto">Kasa</a><a class="b x" href=/panel/istatistik style="padding:6px 12px;min-height:36px;font-size:14px;flex:0 0 auto">İstatistik</a><a class="b x" href=/panel/liste style="padding:6px 12px;min-height:36px;font-size:14px;flex:0 0 auto">Tüm liste</a><a class="b x" href=/panel/kayit style="padding:6px 12px;min-height:36px;font-size:14px;flex:0 0 auto">Son işlemler</a></div></div>
{{ ay }}{{ legend() }}{{ gun }}""", gb=geri_banner(), sayi=sayi, ay=_ay_html(y, m, d0, '/panel/'), gun=_gun_html(d0, '/panel/'))

@app.route('/panel/durum/<int:i>', methods=['POST'])
@login_required
def durum(i):
    s = request.form.get('s')
    if s not in ('geldi', 'gelmedi', 'iptal', 'planlandi'): abort(400)
    db().execute('UPDATE appts SET prev=status, prev_at=?, status=? WHERE id=?' + own(), (now(), s, i)); dokun(i); db().commit()
    log('durum: %s' % s, i)
    return redirect('/panel/sonraki/%d?geri=%d' % (i, i) if s == 'geldi' else '/panel/?geri=%d' % i)

@app.route('/panel/geri/<int:i>', methods=['POST'])
@login_required
def geri(i):
    a = db().execute('SELECT prev,prev_at FROM appts WHERE id=?', (i,)).fetchone() or abort(404)
    if a['prev'] and a['prev_at'] >= (dt.datetime.now() - dt.timedelta(minutes=10)).strftime('%Y-%m-%d %H:%M'):
        db().execute('UPDATE appts SET status=?, prev=NULL, prev_at=NULL WHERE id=?', (a['prev'], i)); db().commit()
        log('durum geri alindi: %s' % a['prev'], i)
    return redirect(request.form.get('sonra') or '/panel/')

ADIM = {'onay': ('onay_gon', lambda a: confirm_text(a['name'], a['at'], a['dil']), 'onay mesaji gonderildi'),
        'hatirlat': ('reminded', lambda a: reminder_text(a['name'], a['at'], a['dil']), 'hatirlatma gonderildi'),
        'yeniden': ('missed', lambda a: missed_text(a['name'], a['at']), 'gelmeyene mesaj yazildi'),
        'yorum': ('yorum', lambda a: review_text(a['name']), 'yorum istegi gonderildi')}

@app.route('/panel/adim/<int:i>/<tur>', methods=['POST'])
@login_required
def adim(i, tur):
    if tur not in ADIM or (tur == 'yorum' and not REVIEW_URL): abort(404)
    a = db().execute('SELECT a.*,p.name,p.phone,p.dil FROM appts a JOIN patients p ON p.id=a.patient_id WHERE a.id=?', (i,)).fetchone() or abort(404)
    mesaj_sahibi(a['viewers'])
    if tur == 'yorum' and _gizemin(): abort(404)   # yorum baglantisi Didem'in profiline ait
    col, txt, lg = ADIM[tur]
    db().execute('UPDATE appts SET %s=? WHERE id=?' % col, (now(), i)); db().commit(); log(lg, i)
    return redirect(wa_link(a['phone'], txt(a)))

def followup_text(name):
    return 'Merhaba %s, ziyaretinizden sonra nasıl olduğunuzu sormak istedik. Kontrol için yeni bir randevu planlamak isterseniz bize yazabilirsiniz.\n%s' % (name, imza())

@app.route('/panel/sonraki/<int:i>')
@login_required
def sonraki(i):
    a = db().execute('SELECT a.*,p.name,p.phone FROM appts a JOIN patients p ON p.id=a.patient_id WHERE a.id=?', (i,)).fetchone() or abort(404)
    return page("""{% if gb %}<div class=c style=background:#fff8e1><form method=post action=/panel/geri/{{gb.id}} class=row><input type=hidden name=t value={{csrf()}}><input type=hidden name=sonra value=/panel/><span>Yanlışlıkla mı bastınız?</span><button class=x>Geri al</button></form></div>{% endif %}<div class=c><b>{{a.name}}</b> geldi olarak işaretlendi.<br><a class="b g" style="margin:8px 0" href="/panel/kasa/yeni?pid={{a.patient_id}}">Ödeme al</a><br>Takip (kontrol) için ne zaman aransın / yazılsın?</div>
<form method=post action=/panel/takip/{{a.id}} class=c><input type=hidden name=t value={{csrf()}}>
<div class=row><button name=gun value=3>3 gün sonra</button><button name=gun value=7>1 hafta sonra</button><button name=gun value=14>2 hafta sonra</button><button name=gun value=30>1 ay sonra</button></div>
<div class=row style=margin-top:8px><span>Başka tarih<input type=date name=tarih></span><button name=gun value=ozel>Kaydet</button></div>
<div class=row style=margin-top:8px><button name=gun value=yok class=x>Takip gerekmiyor</button><a class="b g" href="/panel/yeni?pid={{a.patient_id}}&kontrol=1">Kontrol randevusu ver</a></div></form>
{% if rv %}<form method=post action=/panel/adim/{{a.id}}/yorum target=_blank class=c><input type=hidden name=t value={{csrf()}}><button class=g>Google yorum isteği gönder (WhatsApp)</button><br><small>Teşekkür mesajı; indirim veya hediye vaadi içermez.</small></form>{% endif %}{{ kutu }}""", a=a, kutu=kaynak_kutu(db().execute('SELECT * FROM patients WHERE id=?', (a['patient_id'],)).fetchone(), '/panel/sonraki/%d' % i), rv=bool(REVIEW_URL) and (a['viewers'] or '').lower() != 'gizem', gb=geri_banner())

@app.route('/panel/takip/<int:i>', methods=['POST'])
@login_required
def takip(i):
    g = request.form.get('gun', 'yok'); f = None
    if g.isdigit(): f = (dt.date.today() + dt.timedelta(days=int(g))).isoformat()
    elif g == 'ozel':
        try: f = dt.date.fromisoformat(request.form.get('tarih', '')).isoformat()
        except ValueError: abort(400)
    db().execute('UPDATE appts SET followup=?, kontrol_ok=? WHERE id=?', (f, now(), i)); db().commit()
    log('takip tarihi: %s' % (f or 'yok'), i); return redirect('/panel/')

def hata(msg):
    ref = request.referrer or ''
    ref = ref if ref.startswith(request.host_url) else '/panel/'
    return page("<div class=c style=color:#b3261e>{{m}}<br><br><a class='b x' href=\"{{ref}}\">Geri dön</a></div>", m=msg, ref=ref)

def conflicts(at, exclude=0):
    try: t = dt.datetime.strptime(at.replace(' ', 'T')[:16], '%Y-%m-%dT%H:%M')
    except ValueError: return []
    lo = (t - dt.timedelta(minutes=29)).strftime('%Y-%m-%dT%H:%M'); hi = (t + dt.timedelta(minutes=29)).strftime('%Y-%m-%dT%H:%M')
    return db().execute("SELECT a.id,a.at,p.name FROM appts a JOIN patients p ON p.id=a.patient_id WHERE a.status NOT IN ('iptal','gelmedi') AND a.at>=? AND a.at<=? AND a.id!=?", (lo, hi, exclude)).fetchall()

def confirm(action, form, rows):
    return page("""<div class=c><b>Dikkat: bu saate yakın başka randevu var</b><ul>{% for r in rows %}<li>{{r.at.replace('T',' ')}} · {{r.name}}</li>{% endfor %}</ul>
<form method=post action="{{action}}"><input type=hidden name=t value={{csrf()}}>{% for k,v in form.items() if k!='t' and k!='force' %}<input type=hidden name="{{k}}" value="{{v}}">{% endfor %}<input type=hidden name=force value=1>
<div class=row><button class=d>Yine de kaydet</button>{% if action=='/panel/yeni' %}<button class=x name=duzelt value=1 formaction=/panel/yeni>Vazgeç, düzelt</button>{% else %}<a class="b x" href="{{action}}">Vazgeç</a>{% endif %}</div></form></div>""", rows=rows, action=action, form=form)

def phone_ok(ph): return len(''.join(c for c in (ph or '') if c.isdigit())) >= 10
def phone_opt_ok(ph): return not (ph or '').strip() or phone_ok(ph)  # telefon bos olabilir, yazildiysa gecerli olmali

def yeni_form(v=None, err=''):
    d = db(); v = v or {}
    ps = d.execute('SELECT id,name,phone FROM patients ORDER BY name').fetchall()
    today = dt.date.today(); gn = ['Pzt', 'Sal', 'Çar', 'Per', 'Cum', 'Cmt', 'Paz']
    gunler = [((today + dt.timedelta(days=k)).isoformat(), 'Bugün' if k == 0 else 'Yarın' if k == 1 else '%s %d' % (gn[(today + dt.timedelta(days=k)).weekday()], (today + dt.timedelta(days=k)).day)) for k in range(8)]
    saatler = ['%02d:%02d' % (h, m) for h in range(SLOT0, SLOT1) for m in (0, 30)]
    notes = {}
    for x in d.execute("SELECT due,saat,txt FROM notlar WHERE done IS NULL AND due>=? ORDER BY due,saat", (today.isoformat(),)): notes.setdefault(x['due'], []).append(((x['saat'] + ' ') if x['saat'] else '') + x['txt'][:80])
    busy = [[r['at'].replace(' ', 'T')[:16], r['name'], renk(r['viewers']), (r['viewers'] or '').split(',')[0], sure(r)] for r in d.execute("SELECT a.at,p.name,a.viewers,a.sure FROM appts a JOIN patients p ON p.id=a.patient_id WHERE a.status NOT IN ('iptal','gelmedi') AND substr(a.at,1,10)>=? ORDER BY a.at", (today.isoformat(),)).fetchall()]
    sec = str(v.get('pid') or request.args.get('pid') or '')
    kisiler = [r['name'] for r in d.execute('SELECT name FROM users ORDER BY name').fetchall()]
    sahip = v.get('sahip') or next((k for k in kisiler if k.lower() == request.args.get('sahip', '').lower()), session.get('u'))
    return page("""{% if err %}<div class=c style="background:#fdecea;color:#b3261e"><b>{{err}}</b><br><small>Girdiğiniz bilgiler aşağıda duruyor, düzeltip tekrar kaydedin.</small></div>{% endif %}
<form method=post action=/panel/yeni class=c><input type=hidden name=t value={{csrf()}}>
<b>Hasta</b> <small>(kayıtlıysa adını veya telefonunu yazın, çıkan listeden dokunun)</small><input id=hq placeholder="Ada veya telefona göre ara" autocomplete=off><div id=sonuc></div><div id=secili></div><select name=pid id=pid><option value="">— yeni hasta —</option>{% for p in ps %}<option value={{p.id}}{% if sec==p.id|string %} selected{% endif %}>{{p.name}} · {{p.phone or 'telefon yok'}}</option>{% endfor %}</select>
<div id=yenibox><small>Kayıtlı değilse yeni hasta bilgisini yazın:</small><div class=row><span>Yeni hasta adı<input name=name value="{{v.get('name','')}}"></span><span>Telefon <small>(isteğe bağlı)</small><input name=phone placeholder="05xx xxx xx xx" inputmode=tel value="{{v.get('phone','')}}"></span></div>
<label><input type=checkbox name=consent{% if v.get('consent') %} checked{% endif %}> Hasta, iletişim bilgilerinin randevu hatırlatması için kullanılmasını onayladı</label></div>
<div class=c style="background:#f5f6f4;box-shadow:none"><b>Bu hasta kimin?</b> <small>(renk ve "kimin hastası" bilgisi ona göre olur; başkasının hastasını da ekleyebilirsiniz)</small>
<select name=sahip>{% for k in kisiler %}<option value="{{k}}"{% if k==sahip %} selected{% endif %}>{{k}}{% if k==session.u %} (ben){% endif %}</option>{% endfor %}</select></div>
{{ legend() }}<p><b>1) Takvimden günü seçin</b><div class=row style=gap:6px><button type=button class=x data-date="{{gunler[0][0]}}" style="flex:0 0 auto">Bugün</button><button type=button class=x data-date="{{gunler[1][0]}}" style="flex:0 0 auto">Yarın</button></div><div id=mini><small>Takvim yükleniyor... Görünmezse sayfayı yenileyin (bilgisayarda Ctrl+F5). Yine görünmezse panelin son sürümü sunucuya yüklenmemiş olabilir.</small></div>
<div id=gun class=c style="background:#f5f6f4;box-shadow:none;display:none"></div>
<p><b>2) Saati seçin</b> <small>(turuncu = bu saatte başka randevu var, yine de verebilirsiniz)</small><div class=row style=gap:6px>{% for t in saatler %}<button type=button data-t={{t}} class=x style="flex:0 0 auto;padding:8px 10px">{{t}}</button>{% endfor %}</div>
<div id=uyari style="color:#b36b00;font-weight:bold;margin:6px 0"></div>
<div class=c style="background:#f5f6f4;box-shadow:none"><b>3) Randevu zamanı</b><small> (takvim ve saat düğmeleri bunu doldurur, elle de değiştirebilirsiniz)</small>
<input type=datetime-local name=at id=at required value="{{v.get('at') or request.args.at or ''}}">
<br>Muayene süresi <small>(uzun sürecekse seçin, takvimde o kadar saat dolu görünür)</small><select name=sure id=sure>{% for m in sureler %}<option value={{m}}{% if (v.get('sure') or '30')==m|string %} selected{% endif %}>{{sure_yaz(m)}}</option>{% endfor %}</select></div>
<label style="display:block;padding:10px;border-radius:8px;background:#fff6d6"><input type=checkbox name=kontrol value=1{% if v.get('kontrol') or request.args.kontrol %} checked{% endif %}> <b>Bu bir kontrol randevusu</b> <small>(takvimde sarı görünür)</small></label>
<div class=c style="background:#f5f6f4;box-shadow:none"><b>Bu hasta düzenli geliyor mu?</b><br><small>Her seferinde yeniden randevu girmemek için seçin. Tek seferlikse dokunmayın.</small>
<select name=tekrar>{% for k, l in [('0','Tek seferlik (tekrar yok)'),('7','Her hafta aynı gün ve saatte'),('14','2 haftada bir aynı gün ve saatte'),('28','4 haftada bir aynı gün ve saatte')] %}<option value={{k}}{% if v.get('tekrar')==k %} selected{% endif %}>{{l}}</option>{% endfor %}</select>
<div id=adetbox{% if (v.get('tekrar') or '0')=='0' %} style=display:none{% endif %}>Toplam kaç randevu oluşturulsun? (ilki dahil)<select name=adet>{% for n in range(2,13) %}<option value={{n}}{% if (v.get('adet') or '4')==n|string %} selected{% endif %}>{{n}}</option>{% endfor %}</select>
<div id=ozet style="margin-top:6px"></div></div></div>
<div class=c style="background:#f5f6f4;box-shadow:none"><b>Kontrol hatırlatması</b> <small>(isteğe bağlı)</small><br><small>Seçtiğiniz tarihte hasta "Aranacaklar" listesine düşer; arayıp yeni randevu önerirsiniz. Randevu günü hatırlatması bundan ayrıdır, otomatik çıkar.</small>
<input type=date name=followup value="{{v.get('followup','')}}"></div>
Kısa not (sağlık bilgisi yazmayın)<input name=note maxlength=200 value="{{v.get('note','')}}">
<button style="width:100%;padding:14px;font-size:18px">Kaydet</button></form>
<script type="application/json" id=veri>{{ {"busy": busy, "ps": ps_js, "notes": notes}|tojson }}</script>""", ps=ps, gunler=gunler, saatler=saatler, sureler=SURELER, busy=busy, notes=notes, ps_js=[[p['id'], ('%s · %s' % (p['name'], p['phone'])) if p['phone'] else p['name']] for p in ps], v=v, err=err, sec=sec, kisiler=kisiler, sahip=sahip)

@app.route('/panel/yeni', methods=['GET', 'POST'])
@login_required
def yeni():
    d = db()
    if request.method == 'POST':
        f = request.form; pid = f.get('pid')
        if f.get('duzelt'): return yeni_form(f)
        try: base = dt.datetime.strptime(f.get('at', ''), '%Y-%m-%dT%H:%M')
        except ValueError: return yeni_form(f, 'Tarih ve saat seçilmemiş veya geçersiz.')
        try: gap = int(f.get('tekrar') or 0); adet = int(f.get('adet') or 1)
        except ValueError: return yeni_form(f, 'Tekrar bilgisi geçersiz.')
        if gap not in (0, 7, 14, 28) or not 1 <= adet <= 12: return yeni_form(f, 'Tekrar bilgisi geçersiz.')
        try: sm = int(f.get('sure') or 30)
        except ValueError: sm = 30
        if sm not in SURELER: sm = 30
        ats = [(base + dt.timedelta(days=gap * k)).strftime('%Y-%m-%dT%H:%M') for k in range(adet if gap else 1)]
        if not pid:
            if not f.get('name', '').strip(): return yeni_form(f, 'Hasta adı yazılmamış.')
            if not phone_opt_ok(f.get('phone', '')): return yeni_form(f, 'Telefon numarası geçersiz. Yazacaksanız en az 10 rakam yazın (örnek: 0532 123 45 67), ya da boş bırakın.')
            if f.get('phone', '').strip():  # telefon yazildiysa: ayni telefon ikinci kayit acmaz (telefonsuz hastalar birlestirilmez)
                mevcut = [r for r in d.execute('SELECT id,phone FROM patients').fetchall() if phone_wa(r['phone']) == phone_wa(f['phone'])]
                if mevcut: pid = mevcut[0]['id']
        if not pid:
            pid = d.execute('INSERT INTO patients(name,phone,consent,created) VALUES(?,?,?,?)',
                            (f['name'].strip(), f.get('phone', '').strip(), 1 if f.get('consent') else 0, now())).lastrowid
        sahip = _sahip(d, f.get('sahip'), session['u'])
        ids = []
        for x in ats:
            ids.append(d.execute('INSERT INTO appts(patient_id,at,viewers,note,followup,created,kontrol,sure) VALUES(?,?,?,?,?,?,?,?)',
                      (pid, x, sahip, f.get('note', '')[:200], f.get('followup') or None, now(), '1' if f.get('kontrol') else None, str(sm))).lastrowid)
        for _i in ids: dokun(_i)
        d.commit()
        ad = d.execute('SELECT name FROM patients WHERE id=?', (pid,)).fetchone()['name']
        log('randevu eklendi: %s %s (hasta: %s)%s' % (ad, ats[0].replace('T', ' '), sahip, (' (+%d tekrar, %d günde bir)' % (len(ats) - 1, gap)) if len(ats) > 1 else ''))
        return redirect('/panel/kaydedildi/%d' % ids[0])
    return yeni_form()

GUN_AD = ['Pazartesi', 'Salı', 'Çarşamba', 'Perşembe', 'Cuma', 'Cumartesi', 'Pazar']

@app.route('/panel/notlar')
@login_required
def notlar():
    d = db(); bugun = dt.date.today(); b = bugun.isoformat(); y = (bugun + dt.timedelta(days=1)).isoformat()
    acik = d.execute("SELECT * FROM notlar WHERE done IS NULL ORDER BY due IS NULL, due, saat IS NULL, saat, id").fetchall()
    gec = [n for n in acik if n['due'] and n['due'] < b]
    bug = [n for n in acik if n['due'] == b]
    yak = {}
    for n in acik:
        if n['due'] and n['due'] > b: yak.setdefault(n['due'], []).append(n)
    tarihsiz = [n for n in acik if not n['due']]
    bitti = d.execute("SELECT * FROM notlar WHERE done IS NOT NULL ORDER BY done DESC LIMIT 10").fetchall()
    def gun_ad(s):
        x = dt.date.fromisoformat(s); k = (x - bugun).days
        return '%s · %s%s' % (x.strftime('%d.%m.%Y'), GUN_AD[x.weekday()], ' (yarın)' if s == y else '')
    return page("""{% macro nota(n, tik=True) %}<div style="padding:8px 10px;margin:6px 0;border-radius:8px;background:#f5f6f4;border-left:5px solid {{renk(n.who)}}"><div style="white-space:pre-wrap;word-break:break-word">{% if n.saat %}<b>{{n.saat}}</b> {% endif %}{{n.txt}}</div>
<small style="color:#666">{{n.who}}{% if n.due and n.due<bugun_ %} · <b style="color:#b3261e">gecikmiş ({{n.due[8:]}}.{{n.due[5:7]}})</b>{% endif %}</small>
<div class=row style="margin-top:6px;gap:6px">{% if tik %}<form method=post action=/panel/not/{{n.id}}/tamam style="flex:0 0 auto"><input type=hidden name=t value={{csrf()}}><button class=g style="padding:6px 14px;min-height:36px;font-size:15px">Tamam</button></form>{% else %}<form method=post action=/panel/not/{{n.id}}/geri style="flex:0 0 auto"><input type=hidden name=t value={{csrf()}}><button class=x style="padding:6px 14px;min-height:36px;font-size:15px">Geri al</button></form>{% endif %}
<form method=post action=/panel/not/{{n.id}}/sil style="flex:0 0 auto"><input type=hidden name=t value={{csrf()}}><button class=d style="padding:6px 14px;min-height:36px;font-size:15px">Sil</button></form></div></div>{% endmacro %}
<form method=post action=/panel/not/ekle class=c><input type=hidden name=t value={{csrf()}}><b>Yeni not</b><textarea name=txt rows=3 maxlength=400 required placeholder="Örn: Cuma 15:00 malzeme siparişi ver" style="width:100%;box-sizing:border-box;padding:10px;font-size:17px;border:1px solid #bbb;border-radius:10px;margin:6px 0"></textarea>
<div class=row><span>Tarih <small>(isteğe bağlı, ajandada görünür)</small><input type=date name=due value="{{on_tarih}}"></span><span>Saat <small>(isteğe bağlı)</small><input type=time name=saat></span></div>
<small>Hasta sağlık bilgisi, TC kimlik, ödeme bilgisi yazmayın. Hasta notları için hastanın kendi sayfasını kullanın.</small><br><br><button class=g style="width:100%">Notu ekle</button></form>
{% if gec %}<div class=c style="background:#fdecea"><b style="color:#b3261e">Gecikmiş ({{gec|length}})</b>{% for n in gec %}{{ nota(n) }}{% endfor %}</div>{% endif %}
<div class=c><b>Bugün · {{bugun.strftime('%d.%m.%Y')}} {{gunad[bugun.weekday()]}}</b>{% for n in bug %}{{ nota(n) }}{% else %}<br><small>Bugün için not yok.</small>{% endfor %}</div>
{% for gun, lst in yak.items() %}<div class=c><b>{{gun_ad(gun)}}</b>{% for n in lst %}{{ nota(n) }}{% endfor %}</div>{% endfor %}
{% if tarihsiz %}<div class=c><b>Tarihsiz notlar ({{tarihsiz|length}})</b>{% for n in tarihsiz %}{{ nota(n) }}{% endfor %}</div>{% endif %}
{% if bitti %}<details class=c><summary><b>Tamamlananlar</b> <small>(son 10)</small></summary>{% for n in bitti %}{{ nota(n, False) }}{% endfor %}</details>{% endif %}""",
        on_tarih=(request.args.get('tarih') if (request.args.get('tarih') or '')[:2] == '20' and len(request.args.get('tarih')) == 10 else ''), gec=gec, bug=bug, yak=yak, tarihsiz=tarihsiz, bitti=bitti, bugun=bugun, bugun_=b, gunad=GUNAD, gun_ad=gun_ad)

@app.route('/panel/not/ekle', methods=['POST'])
@login_required
def not_ekle():
    f = request.form; txt = (f.get('txt') or '').strip()[:400]
    if not txt: return hata('Not boş olamaz.')
    due = f.get('due') or None; saat = f.get('saat') or None
    if due:
        try: dt.date.fromisoformat(due)
        except ValueError: return hata('Tarih geçersiz.')
    if saat:
        try: dt.datetime.strptime(saat, '%H:%M')
        except ValueError: return hata('Saat geçersiz.')
    db().execute('INSERT INTO notlar(txt,due,saat,who,created) VALUES(?,?,?,?,?)', (txt, due, saat, session.get('u'), now())); db().commit()
    log('not eklendi%s' % (' (%s)' % due if due else ''))
    return redirect('/panel/notlar')

@app.route('/panel/not/<int:i>/<islem>', methods=['POST'])
@login_required
def not_islem(i, islem):
    d = db(); n = d.execute('SELECT * FROM notlar WHERE id=?', (i,)).fetchone() or abort(404)
    if islem == 'tamam': d.execute('UPDATE notlar SET done=?, done_by=? WHERE id=?', (now(), session.get('u'), i))
    elif islem == 'geri': d.execute('UPDATE notlar SET done=NULL, done_by=NULL WHERE id=?', (i,))
    elif islem == 'sil': d.execute('DELETE FROM notlar WHERE id=?', (i,))
    else: abort(400)
    d.commit(); log('not %s' % islem)
    geri = request.form.get('geri') or ''
    if geri.startswith('/panel/') and '//' not in geri and '\\' not in geri and len(geri) < 120: return redirect(geri)
    return redirect('/panel/notlar')

@app.route('/panel/sahip/<int:i>', methods=['POST'])
@login_required
def sahip_degis(i):
    d = db(); a = d.execute('SELECT * FROM appts WHERE id=?', (i,)).fetchone() or abort(404)
    yeni = _sahip(d, request.form.get('sahip'), a['viewers'])
    if yeni != a['viewers']:
        d.execute('UPDATE appts SET viewers=? WHERE id=?', (yeni, i)); dokun(i); d.commit()
        log('hasta sahibi %s -> %s' % (a['viewers'] or '-', yeni), i)
    return redirect('/panel/tasi/%d?gun=%s' % (i, a['at'][:10]))

@app.route('/panel/gun/<tarih>/<islem>', methods=['POST'])
@login_required
def gun_toplu(tarih, islem):
    try: g0 = dt.date.fromisoformat(tarih)
    except ValueError: abort(400)
    if islem not in ('ertele', 'gelmedi'): abort(400)
    d = db(); rows = d.execute("SELECT id,at FROM appts WHERE substr(at,1,10)=? AND status='planlandi'", (tarih,)).fetchall()
    for r in rows:
        if islem == 'ertele':
            yeni_at = (_dt(r['at']) + dt.timedelta(days=1)).strftime('%Y-%m-%dT%H:%M')
            d.execute("UPDATE appts SET at=?,reminded=NULL,onay_gon=NULL WHERE id=?", (yeni_at, r['id']))
        else:
            d.execute("UPDATE appts SET prev=status, prev_at=?, status='gelmedi' WHERE id=?", (now(), r['id']))
    d.commit()
    log('toplu islem: %s, %s, %d randevu' % (islem, tarih, len(rows)))
    return redirect('/panel/?gun=%s' % ((g0 + dt.timedelta(days=1)) if islem == 'ertele' else g0).isoformat())

@app.route('/panel/tasi/<int:i>', methods=['GET', 'POST'])
@login_required
def tasi(i):
    d = db()
    a = d.execute('SELECT a.*,p.name,p.phone FROM appts a JOIN patients p ON p.id=a.patient_id WHERE a.id=?', (i,)).fetchone() or abort(404)
    eski = a['at'].replace(' ', 'T')[:16]
    if request.method == 'POST':
        at = request.form.get('at', '')
        try: dt.datetime.strptime(at, '%Y-%m-%dT%H:%M')
        except ValueError: return hata('Tarih ve saat geçersiz.')
        if at != eski:
            d.execute("UPDATE appts SET at=?,status='planlandi',reminded=NULL,onay_gon=NULL,missed=NULL WHERE id=?", (at, i)); dokun(i); d.commit()
            log('randevu tasindi: %s -> %s' % (eski.replace('T', ' '), at.replace('T', ' ')), i)
        return redirect('/panel/kaydedildi/%d' % i)
    try: gun = dt.date.fromisoformat(request.args.get('gun', eski[:10]))
    except ValueError: gun = dt.date.fromisoformat(eski[:10])
    bugun = dt.date.today(); gunler = [bugun + dt.timedelta(days=k) for k in range(0, 21)]
    if gun not in gunler: gunler = [gun] + gunler if gun < bugun else gunler + [gun]
    dolu = {}
    kendi = sure(a); digerleri = [(r, r['name'].split()[0]) for r in d.execute("SELECT a.at,a.sure,p.name FROM appts a JOIN patients p ON p.id=a.patient_id WHERE substr(a.at,1,10)=? AND a.status NOT IN ('iptal','gelmedi') AND a.id!=?", (gun.isoformat(), i))]
    slots = []
    for h in range(SLOT0, SLOT1):
        for m in (0, 30):
            lab = '%02d:%02d' % (h, m); nxt = '%02d:%02d' % ((h, m + 30) if m == 0 else (h + 1, 0))
            sl = dt.datetime.combine(gun, dt.time(h, m)); ad = [n for r, n in digerleri if _dt(r['at']) < sl + dt.timedelta(minutes=kendi) and sl < _bit(r)]
            slots.append((lab, '%sT%s' % (gun.isoformat(), lab), ad))
    a = dict(a, step=step(a))
    yarin = (_dt(eski) + dt.timedelta(days=1)).strftime('%Y-%m-%dT%H:%M'); hafta = (_dt(eski) + dt.timedelta(days=7)).strftime('%Y-%m-%dT%H:%M')
    return page(STEP_HTML + """<div class=c><b style="font-size:19px">{{a.name}}</b> <small>{{a.phone or 'telefon yok'}}</small><br><small>Şu anki randevu: <b>{{eski.replace('T',' ')}}</b> · süre: {{sure_yaz(sure(a))}}{% if a.son_isl %} · son işlem: <b>{{a.son_isl}}</b>{% endif %}</small></div>
<div class=c>{{ adim(a) }}<form method=post action=/panel/durum/{{a.id}}><input type=hidden name=t value={{csrf()}}><div class=row>{% if not (a.step and a.step[0]=='durum') %}<button name=s value=geldi class=g>Geldi</button><button name=s value=gelmedi class=d>Gelmedi (mor)</button>{% endif %}<button name=s value=iptal class=x>İptal et</button></div></form>
<div class=row style="margin-top:8px">{% if a.phone %}<a class="b x" href="tel:{{a.phone}}">Ara</a>{% endif %}<a class="b x" href="/panel/mesaj/{{a.patient_id}}">Mesaj</a><a class="b x" href="/panel/hasta/{{a.patient_id}}">Hasta dosyası</a></div></div>
<form method=post action=/panel/sahip/{{a.id}} class=c><input type=hidden name=t value={{csrf()}}><b>Bu hasta kimin?</b> <small>(renk buna göre değişir; örneğin Didem'in hastasını Gizem'e verebilirsiniz)</small><div class=row style="margin-top:8px"><select name=sahip>{% for k in kisiler %}<option value="{{k}}"{% if k==a.viewers %} selected{% endif %}>{{k}}{% if k==session.u %} (ben){% endif %}</option>{% endfor %}</select><button class=g style="flex:0 0 auto">Kaydet</button></div></form>
<form method=post class=c><input type=hidden name=t value={{csrf()}}><b>Hızlı işlem</b><div class=row style="margin-top:8px"><button name=at value="{{yarin}}" class=x>Yarın aynı saat</button><button name=at value="{{hafta}}" class=x>1 hafta sonra</button></div></form>

<div class=c><b>Başka gün seç</b><div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:8px">{% for g in gunler %}<a href="/panel/tasi/{{a.id}}?gun={{g.isoformat()}}" style="padding:7px 10px;border-radius:10px;text-align:center;text-decoration:none;font-size:14px;color:{{'#fff' if g==gun else '#222'}};background:{{'#25a244' if g==gun else '#eef2ef'}}">{{['Pzt','Sal','Çar','Per','Cum','Cmt','Paz'][g.weekday()]}}<br>{{g.strftime('%d.%m')}}</a>{% endfor %}</div></div>
<form method=post class=c><input type=hidden name=t value={{csrf()}}><b>Yeni saat</b> <small>({{gun.strftime('%d.%m.%Y')}} {{gunad[gun.weekday()]}}) · dokununca taşınır</small>
<div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:8px">{% for lab, val, ad in slots %}<button name=at value="{{val}}" style="width:auto;padding:10px 14px;font-size:16px;border-radius:10px;border:{{'2px solid #25a244' if val==eski else '0'}};background:{{'#e8d9f0' if ad else '#25a244'}};color:{{'#222' if ad else '#fff'}}">{{lab}}{% if ad %}<br><small>{{ad|join(', ')}}</small>{% endif %}</button>{% endfor %}</div>
<small>Yeşil: boş saat. Mor-gri: o saatte başka randevu var (yine de seçilebilir).</small></form>
<div class=row><a class="b x" href="/panel/duzenle/{{a.id}}">Tüm bilgileri düzenle</a><a class="b x" href="/panel/hasta/{{a.patient_id}}">Hasta dosyası</a><a class="b x" href="/panel/?gun={{eski[:10]}}">Geri</a></div>""", a=a, eski=eski, gun=gun, gunler=gunler, slots=slots, gunad=GUNAD, yarin=yarin, hafta=hafta, kisiler=[r['name'] for r in d.execute('SELECT name FROM users ORDER BY name').fetchall()])

@app.route('/panel/kaydedildi/<int:i>')
@login_required
def kaydedildi(i):
    a = db().execute('SELECT a.*,p.name,p.phone FROM appts a JOIN patients p ON p.id=a.patient_id WHERE a.id=?', (i,)).fetchone() or abort(404)
    a = dict(a, step=None if a['onay_gon'] else ('wa', 'onay', 'Onay mesajı gönder (adres ile)'))
    return page(STEP_HTML + """<div class=c><b>Randevu kaydedildi</b><br>{{a.name}} · {{a.at.replace('T',' ')}}</div>
<div class=c>{% if a.onay_gon %}<small>Onay mesajı gönderildi.</small>{% endif %}{{ adim(a) }}<div class=row style=margin-top:8px><a class="b x" href=/panel/>Şimdi değil, ana sayfa</a><a class="b x" href="/panel/takvim?gun={{a.at[:10]}}">Takvimde gör</a></div></div>{{ kutu }}""", a=a,
        kutu=kaynak_kutu(db().execute('SELECT * FROM patients WHERE id=?', (a['patient_id'],)).fetchone(), '/panel/kaydedildi/%d' % i))

@app.route('/panel/duzenle/<int:i>', methods=['GET', 'POST'])
@login_required
def duzenle(i):
    d = db()
    a = d.execute('SELECT a.*,p.name,p.phone FROM appts a JOIN patients p ON p.id=a.patient_id WHERE a.id=?', (i,)).fetchone() or abort(404)
    if request.method == 'POST':
        f = request.form; at = f.get('at', ''); st = f.get('status', '')
        if st not in ('planlandi', 'geldi', 'gelmedi', 'iptal'): abort(400)
        try: dt.datetime.strptime(at, '%Y-%m-%dT%H:%M')
        except ValueError: return hata('Tarih ve saat geçersiz.')
        try: sm = int(f.get('sure') or 30)
        except ValueError: sm = 30
        if sm not in SURELER: sm = 30
        fu = f.get('followup') or None
        if fu:
            try: dt.date.fromisoformat(fu)
            except ValueError: return hata('Takip tarihi geçersiz.')
        eski = a['at'].replace(' ', 'T')[:16]
        sahip = _sahip(d, f.get('sahip'), a['viewers'])
        reminded = a['reminded'] if at == eski else None   # tarih degisince hatirlatma yeniden yapilabilir
        missed = a['missed'] if (st == 'gelmedi' and a['status'] == 'gelmedi') else None
        d.execute('UPDATE appts SET at=?,status=?,note=?,followup=?,reminded=?,missed=?,onay_gon=?,kontrol=?,viewers=?,sure=? WHERE id=?', (at, st, f.get('note', '')[:200], fu, reminded, missed, a['onay_gon'] if at == eski else None, '1' if f.get('kontrol') else None, sahip, str(sm), i)); dokun(i); d.commit()
        ne = []
        if at != eski: ne.append('tarih %s -> %s' % (eski.replace('T', ' '), at.replace('T', ' ')))
        if st != a['status']: ne.append('durum %s -> %s' % (a['status'], st))
        if sm != sure(a): ne.append('sure %d -> %d dk' % (sure(a), sm))
        if sahip != a['viewers']: ne.append('hasta sahibi %s -> %s' % (a['viewers'] or '-', sahip))
        log('randevu duzenlendi: %s' % (', '.join(ne) or 'not/takip'), i)
        return redirect('/panel/hasta/%d' % a['patient_id'])
    return page("""<div class=c><b>{{a.name}}</b> <small>{{a.phone or 'telefon yok'}}{% if a.son_isl %} · son işlem: <b>{{a.son_isl}}</b>{% endif %}</small></div>
<form method=post class=c><input type=hidden name=t value={{csrf()}}>
<div class=row><span>Tarih ve saat<input type=datetime-local name=at required value="{{a.at.replace(' ','T')[:16]}}"></span>
<span>Durum<select name=status>{% for s,l in [('planlandi','Planlandı'),('geldi','Geldi'),('gelmedi','Gelmedi'),('iptal','İptal')] %}<option value={{s}}{% if a.status==s %} selected{% endif %}>{{l}}</option>{% endfor %}</select></span></div>
<div class=row><span>Muayene süresi<select name=sure>{% for m in sureler %}<option value={{m}}{% if sure(a)==m %} selected{% endif %}>{{sure_yaz(m)}}</option>{% endfor %}</select></span></div>
<div class=row><span>Bu hasta kimin?<select name=sahip>{% for k in kisiler %}<option value="{{k}}"{% if k==a.viewers %} selected{% endif %}>{{k}}</option>{% endfor %}</select></span></div>
<label style="display:block;padding:10px;border-radius:8px;background:#fff6d6;margin-bottom:8px"><input type=checkbox name=kontrol value=1{% if a.kontrol=='1' %} checked{% endif %}> <b>Bu bir kontrol randevusu</b> <small>(sarı görünür)</small></label>
<div class=row><span>Takip (kontrol) tarihi<input type=date name=followup value="{{a.followup or ''}}"></span></div>
Kısa not (sağlık bilgisi yazmayın)<input name=note maxlength=200 value="{{a.note or ''}}">
<small>Tarihi değiştirirseniz hasta için hatırlatma yeniden listeye girer.</small><br><br><button>Kaydet</button></form>""", a=a, sureler=SURELER, kisiler=[r['name'] for r in d.execute('SELECT name FROM users ORDER BY name').fetchall()])

@app.route('/panel/hastaduzenle/<int:i>', methods=['GET', 'POST'])
@login_required
def hastaduzenle(i):
    d = db(); p = d.execute('SELECT * FROM patients WHERE id=?', (i,)).fetchone() or abort(404)
    if request.method == 'POST':
        n = request.form.get('name', '').strip(); ph = request.form.get('phone', '').strip()
        if not n or not phone_opt_ok(ph): return hata('Ad yazın. Telefon yazacaksanız en az 10 rakam olmalı, istemezseniz boş bırakın.')
        if ph and any(r['id'] != i and phone_wa(r['phone']) == phone_wa(ph) for r in d.execute('SELECT id,phone FROM patients').fetchall()):
            return hata('Bu telefon numarası başka bir hastada kayıtlı.')
        d.execute('UPDATE patients SET name=?,phone=? WHERE id=?', (n, ph, i)); d.commit()
        log('hasta bilgisi duzenlendi: %s' % n); return redirect('/panel/hasta/%d' % i)
    return page("""<form method=post class=c><input type=hidden name=t value={{csrf()}}><b>Hasta bilgisi</b>
<div class=row><span>Ad Soyad<input name=name required value="{{p.name}}"></span><span>Telefon <small>(isteğe bağlı)</small><input name=phone value="{{p.phone or ''}}"></span></div><button>Kaydet</button></form>""", p=p)

@app.route('/panel/sifre', methods=['GET', 'POST'])
@login_required
def sifre():
    msg = ''
    if request.method == 'POST':
        f = request.form; u = db().execute('SELECT * FROM users WHERE name=?', (session['u'],)).fetchone()
        if not check_password_hash(u['pw'], f.get('eski', '')): msg = 'Eski şifre hatalı.'
        elif len(f.get('yeni', '')) < 10 or f['yeni'] != f.get('yeni2'): msg = 'Yeni şifre en az 10 karakter olmalı ve iki kez aynı yazılmalı.'
        else:
            db().execute('UPDATE users SET pw=? WHERE name=?', (generate_password_hash(f['yeni']), session['u'])); db().commit()
            log('sifre degisti'); msg = 'Şifreniz değiştirildi.'
    return page("""<form method=post class=c><input type=hidden name=t value={{csrf()}}><b>Şifre değiştir</b>
Eski şifre<input type=password name=eski required autocomplete=current-password>Yeni şifre (en az 10 karakter)<input type=password name=yeni required autocomplete=new-password>Yeni şifre (tekrar)<input type=password name=yeni2 required autocomplete=new-password>
<button>Değiştir</button><p>{{msg}}</p></form>""", msg=msg)

_ABC = 'abcçdefgğhıijklmnoöpqrsştuüvwxyz'

def _trsira(ad):
    """Turkce alfabe sirasi."""
    t = (ad or '').replace('I', 'ı').replace('İ', 'i').lower().strip()
    return [_ABC.index(c) + 1 if c in _ABC else 0 for c in t]

def _basharf(ad):
    c = (ad or '').strip()[:1]
    if not c.isalpha(): return '#'
    return {'i': 'İ', 'ı': 'I'}.get(c, c.upper())

@app.route('/panel/hastalar')
@login_required
def hastalar():
    q = request.args.get('q', '').strip()[:40]
    rows = db().execute("""SELECT p.*,
      (SELECT COUNT(*) FROM appts a WHERE a.patient_id=p.id AND a.status='geldi') g,
      (SELECT COUNT(*) FROM appts a WHERE a.patient_id=p.id AND a.status='gelmedi') gm,
      (SELECT COUNT(*) FROM appts a WHERE a.patient_id=p.id AND a.status='iptal') ip,
      (SELECT COUNT(*) FROM appts a WHERE a.patient_id=p.id AND a.status='planlandi') pl
      FROM patients p""").fetchall()
    hepsi = sorted(rows, key=lambda r: (_trsira(r['name']), r['id']))
    liste = [dict(r, no=no, harf=_basharf(r['name']), y=_eslesme(q, r['name'], r['phone'])) for no, r in enumerate(hepsi, 1)]
    liste = [r for r in liste if r['y'] is not None]
    if q: liste.sort(key=lambda r: (r['y'], r['no']))
    telsiz = sum(1 for r in rows if not r['phone'])
    return page("""<style>.hs{display:flex;align-items:center;gap:10px;padding:9px 0;border-bottom:1px solid #eee}.hs .no{flex:none;width:34px;text-align:right;color:#888;font-size:13px;font-variant-numeric:tabular-nums}
.hs .ad{flex:1;min-width:0;text-decoration:none;color:#222}.hs .ad b{display:block;overflow-wrap:anywhere}.hs .b{flex:none;min-height:38px;padding:6px 12px;font-size:14px}.hs{flex-wrap:wrap;touch-action:pan-y}.hs .uc{flex:none;min-height:38px;min-width:30px;padding:0;background:transparent;color:#555;font-size:22px}
.hs .islem{flex-basis:100%;display:flex;gap:8px;justify-content:flex-end}
.harf{position:sticky;top:0;background:#e8f3ed;color:#2b4a3f;font-weight:bold;padding:4px 10px;border-radius:6px;margin-top:8px}.roz{font-size:12px;border-radius:6px;padding:1px 7px;margin-right:4px;background:#eef2ef}[hidden]{display:none!important}</style>
<div class=c><div class=row style="justify-content:space-between"><b style="flex:1;font-size:19px">Hastalar ({{toplam}})</b><a class="b g" style="flex:0 0 auto" href=/panel/hasta-toplu>+ Toplu ekle</a></div>
<form style="margin-top:8px"><input name=q id=hara placeholder="Ara: ad veya telefon" value="{{q}}" autocomplete=off></form>
<small id=hsayi>{{liste|length}} kişi gösteriliyor{% if telsiz %} · {{telsiz}} kişinin telefonu yok{% endif %}</small><br><small>Düzenlemek veya silmek için hastayı sağa kaydırın (ya da &#8942; düğmesine basın).</small></div>
<div class=c style="overflow:visible" id=hliste>{% set son = namespace(h=None) %}{% for r in liste %}{% if not q and r.harf != son.h %}{% set son.h = r.harf %}<div class=harf>{{r.harf}}</div>{% endif %}
<div class=hs data-ara="{{r.name}} · {{r.phone or ''}}"><span class=no>{{r.no}}</span><a class=ad href=/panel/hasta/{{r.id}}><b>{{r.name}}</b><small>{{r.phone or 'telefon yok'}}</small>{% if r.pl or r.g or r.gm or r.ip %}<br>{% if r.pl %}<span class=roz style="background:#e8f0fc">Planlı {{r.pl}}</span>{% endif %}{% if r.g %}<span class=roz style="background:#e6f4ea">Geldi {{r.g}}</span>{% endif %}{% if r.gm %}<span class=roz style="background:#f1e6f7">Gelmedi {{r.gm}}</span>{% endif %}{% if r.ip %}<span class=roz>İptal {{r.ip}}</span>{% endif %}{% endif %}</a>{% if r.phone %}<a class="b x" href="tel:{{r.phone}}">Ara</a>{% endif %}<a class="b g" href="/panel/yeni?pid={{r.id}}">Randevu</a><button type=button class=uc aria-label="Düzenle veya sil">&#8942;</button><div class=islem hidden><a class="b x" href=/panel/hastaduzenle/{{r.id}}>Düzenle</a><a class="b d" href=/panel/hasta/{{r.id}}/sil>Sil</a></div></div>{% else %}<div>Kayıt bulunamadı.</div>{% endfor %}</div>
{% if session.role=='yonetici' or session.u=='didem' %}<div class=c><a class="b x" href=/panel/indir>Excel (CSV): tüm kayıtlar + kasa</a> <a class="b x" href="/panel/indir?tur=kayit">Excel: Kim ne yaptı</a></div>{% endif %}""", liste=liste, q=q, toplam=len(rows), telsiz=telsiz)

@app.route('/panel/hasta/<int:i>/sil', methods=['GET', 'POST'])
@login_required
def hasta_sil(i):
    d = db(); p = d.execute('SELECT * FROM patients WHERE id=?', (i,)).fetchone() or abort(404)
    rand = [dict(r) for r in d.execute('SELECT * FROM appts WHERE patient_id=?', (i,)).fetchall()]
    odeme = [dict(r) for r in d.execute('SELECT * FROM kasa WHERE patient_id=?', (i,)).fetchall()]
    u = kisitli()   # alt kullanici yalniz tamamen kendine ait hastayi silebilir
    if u and any(not (x or '').strip().lower().startswith(u) for x in [r['viewers'] for r in rand] + [k['sahip'] for k in odeme]):
        return hata('Bu hastada başkasına ait randevu veya ödeme var; silmeyi Didem ya da yönetici yapabilir.')
    if request.method == 'POST':
        # silinen kayit panelden kalkar; yanlislikla silinirse geri alinabilsin diye bir kopyasi saklanir
        d.execute('INSERT INTO silinen(at,who,veri) VALUES(?,?,?)', (now(), session.get('u', ''), json.dumps({'hasta': dict(p), 'randevular': rand, 'odemeler': odeme}, ensure_ascii=False)))
        d.execute("UPDATE kasa SET patient_id=NULL, aciklama=trim(ifnull(aciklama,'') || ?) WHERE patient_id=?", (' [%s]' % p['name'], i))
        d.execute('DELETE FROM appts WHERE patient_id=?', (i,))
        d.execute('DELETE FROM patients WHERE id=?', (i,)); d.commit()
        log('hasta kaydi silindi: %s (%d randevu)' % (p['name'], len(rand))); return redirect('/panel/hastalar')
    return page("""<div class=c><b>{{p.name}} silinsin mi?</b><p>Hasta kaydı{% if nr %} ve <b>{{nr}} randevusu</b>{% endif %} panelden kaldırılacak.{% if no %} {{no}} ödeme kaydı kasada kalır.{% endif %}</p>
<form method=post><input type=hidden name=t value={{csrf()}}><div class=row><a class="b x" href=/panel/hasta/{{p.id}}>Vazgeç</a><button class=d>Evet, sil</button></div></form></div>""", p=p, nr=len(rand), no=len(odeme))

def _ad_anahtar(ad): return ' '.join(ad.replace('I', 'ı').replace('İ', 'i').lower().split())

def _satirlar(metin):
    """Her satir: Ad Soyad [, telefon]. Ayni ad listede bir kez alinir."""
    import re
    out = []; gorulen = set()
    for l in (metin or '').splitlines()[:1000]:
        m = re.match(r'^(.*?)[\s,;]+(\+?[\d ()-]{10,})\s*$', l.strip())
        ad, tel = (m.group(1), m.group(2).strip()) if m else (l, '')
        ad = ad.strip(' ,;\t')[:60]
        if ad and _ad_anahtar(ad) not in gorulen: gorulen.add(_ad_anahtar(ad)); out.append((ad, tel if phone_ok(tel) else ''))
    return out

@app.route('/panel/hasta-toplu', methods=['GET', 'POST'])
@login_required
def hasta_toplu():
    d = db()
    kayitli = d.execute('SELECT id,name,phone FROM patients').fetchall()
    var = {_ad_anahtar(r['name'] or '') for r in kayitli}
    telefonsuz = {_ad_anahtar(r['name'] or ''): r['id'] for r in kayitli if not (r['phone'] or '').strip()}
    if request.method == 'POST' and request.form.get('kaydet'):
        n = 0; g_n = 0
        for x in request.form.getlist('sec'):
            for ad, tel in _satirlar(x):
                k = _ad_anahtar(ad)
                if tel and k in telefonsuz:
                    d.execute('UPDATE patients SET phone=? WHERE id=?', (tel, telefonsuz.pop(k))); g_n += 1; continue
                if k in var: continue
                d.execute('INSERT INTO patients(name,phone,consent,created) VALUES(?,?,0,?)', (ad, tel, now())); var.add(_ad_anahtar(ad)); n += 1
        d.commit(); log('toplu hasta eklendi: %d kisi, telefonu tamamlanan: %d' % (n, g_n))
        return page("""<div class=c><b>{{n}} hasta kaydedildi.</b><br><a class="b g" href=/panel/hastalar>Hasta listesine git</a></div>""", n=n)
    if request.method == 'POST':
        rows = _satirlar(request.form.get('liste'))
        yeni = [(ad, tel) for ad, tel in rows if _ad_anahtar(ad) not in var]
        return page("""<div class=c><b>{{yeni|length}} yeni kişi.</b> {% if atla %}<small>{{atla}} kişi zaten kayıtlı, atlandı.</small>{% endif %}<br>Hasta <b>olmayanların</b> işaretini kaldırın, sonra en alttan kaydedin.</div>
<form method=post class=c><input type=hidden name=t value={{csrf()}}><input type=hidden name=kaydet value=1>{% for ad, tel in yeni %}<label style="display:block;padding:8px 0;border-bottom:1px solid #eee"><input type=checkbox name=sec value="{{ad}}{% if tel %}, {{tel}}{% endif %}" checked style="width:auto"> {{ad}} <small>{{tel}}</small></label>{% endfor %}<br><button style="width:100%">İşaretlileri hasta olarak kaydet</button></form>""", yeni=yeni, atla=len(rows) - len(yeni))
    rvar = {'ad': [r['name'] or '' for r in kayitli], 'tel': [phone_wa(r['phone']) for r in kayitli if r['phone']],
            'bos': [r['name'] or '' for r in kayitli if not (r['phone'] or '').strip()]}
    return page("""<div class=c><b>Telefon rehberinden ekle</b><br><small>Rehberden dışa aktardığınız .vcf dosyasını seçin. Dosya sunucuya yüklenmez; yalnız işaretlediğiniz kişilerin adı ve telefonu kaydedilir.</small><br><br><input type=file id=rdosya accept=".vcf,text/vcard,text/x-vcard"><div id=rsonuc></div></div><script type="application/json" id=rvar>{{ rvar|tojson }}</script><form method=post class=c><input type=hidden name=t value={{csrf()}}><b>Toplu hasta ekle</b><br><small>Her satıra bir kişi: Ad Soyad. Telefon varsa virgülden sonra yazın. Bir sonraki ekranda seçip kaydedeceksiniz.</small><textarea name=liste rows=14 style="width:100%;box-sizing:border-box"></textarea><br><br><button style="width:100%">Listeyi kontrol et</button></form>""", rvar=rvar)


# ---------------- Herkese acik randevu talebi ----------------
ONLINE_GUN = [int(x) for x in os.environ.get('ONLINE_GUN', '0,1,2,3,4,5').split(',') if x.strip()]  # 0=Pzt
try: ONLINE_BAS, ONLINE_BIT = [int(x) for x in os.environ.get('ONLINE_SAAT', '10-18').split('-')]
except ValueError: ONLINE_BAS, ONLINE_BIT = 10, 18
ONLINE_ILERI = 14

def _ser():
    from itsdangerous import URLSafeTimedSerializer
    return URLSafeTimedSerializer(app.secret_key, salt='rv')

def _bos_slotlar(d0):
    d = db(); dolu = []
    for r in d.execute("SELECT at,sure FROM appts WHERE substr(at,1,10)=? AND status!='iptal'", (d0.isoformat(),)): dolu.append((_dt(r['at']), sure(r)))
    for r in d.execute("SELECT at FROM talepler WHERE substr(at,1,10)=? AND status='bekliyor'", (d0.isoformat(),)): dolu.append((_dt(r['at']), 30))
    en_erken = dt.datetime.now() + dt.timedelta(hours=2); out = []
    for h in range(ONLINE_BAS, ONLINE_BIT):
        for m in (0, 30):
            t = dt.datetime.combine(d0, dt.time(h, m))
            if t < en_erken or any(x < t + dt.timedelta(minutes=30) and t < x + dt.timedelta(minutes=sm) for x, sm in dolu): continue
            out.append(t.strftime('%Y-%m-%dT%H:%M'))
    return out

TXT = {
 'tr': dict(title='Randevu Talebi', sub='Randevu talebi', s1='1. Gün seçin', s2='2. Saat seçin', s3='3. Bilgileriniz', gunler=['Pzt','Sal','Çar','Per','Cum','Cmt','Paz'],
   bos='Bu gün için boş saat kalmadı, başka bir gün seçin.', ad='Ad soyad', tel='Telefon', telph='05xx xxx xx xx',
   kvkk='Adım ve telefon numaramın, randevu talebimin değerlendirilmesi ve bana ulaşılması amacıyla işlenmesini kabul ediyorum. Bu forma sağlık bilgisi yazmayacağım.', kvkkl='KVKK aydınlatma metni', kvkku='/kvkk/',
   btn='Randevu talebi gönder', ok='Talebiniz alındı.', okt='{w} için talebiniz ekibimize ulaştı. Onaylandığında WhatsApp veya telefonla size haber vereceğiz. <b>Onay mesajı gelene kadar randevu kesinleşmiş sayılmaz.</b>', acil='Acil bir durumda lütfen bizi telefonla arayın.', tz='',
   e_bekle='Lütfen birkaç saniye sonra tekrar gönderin.', e_bilgi='Ad soyad ve geçerli bir telefon numarası yazın (örnek: 0532 123 45 67).', e_onay='Devam etmek için onay kutusunu işaretleyin.', e_saat='Seçtiğiniz saat artık uygun değil, lütfen başka bir saat seçin.', e_dolu='Şu an yeni talep alamıyoruz. Lütfen bizi telefonla arayın.'),
 'en': dict(title='Appointment request', sub='Appointment request', s1='1. Choose a day', s2='2. Choose a time', s3='3. Your details', gunler=['Mon','Tue','Wed','Thu','Fri','Sat','Sun'],
   bos='No free times left on this day, please choose another day.', ad='Full name', tel='Phone (with country code)', telph='+44 7xxx xxx xxx',
   kvkk='I agree that my name and phone number are processed to handle my appointment request and to contact me. I will not write any health information in this form.', kvkkl='Privacy notice', kvkku='/en/privacy/',
   btn='Send appointment request', ok='Your request has been received.', okt='Your request for {w} has reached our team. We will confirm by WhatsApp or phone. <b>Your appointment is not confirmed until you receive our confirmation message.</b> You can write to us in your own language.', acil='In an emergency, please call us by phone.', tz='All times are Istanbul time (UTC+3).',
   e_bekle='Please wait a few seconds and send again.', e_bilgi='Please enter your full name and a valid phone number with country code (for example +44 7911 123456).', e_onay='Please tick the consent box to continue.', e_saat='The time you chose is no longer available, please choose another time.', e_dolu='We cannot take new requests right now. Please call us.'),
 'de': dict(title='Terminanfrage', sub='Terminanfrage', s1='1. Tag wählen', s2='2. Uhrzeit wählen', s3='3. Ihre Angaben', gunler=['Mo','Di','Mi','Do','Fr','Sa','So'],
   bos='An diesem Tag ist keine Uhrzeit mehr frei, bitte wählen Sie einen anderen Tag.', ad='Vor- und Nachname', tel='Telefon (mit Landesvorwahl)', telph='+49 15x xxxxxxxx',
   kvkk='Ich bin damit einverstanden, dass mein Name und meine Telefonnummer zur Bearbeitung meiner Terminanfrage und zur Kontaktaufnahme verarbeitet werden. Ich schreibe keine Gesundheitsdaten in dieses Formular.', kvkkl='Datenschutzhinweis', kvkku='/de/privacy/',
   btn='Terminanfrage senden', ok='Ihre Anfrage ist eingegangen.', okt='Ihre Anfrage für {w} ist bei unserem Team angekommen. Wir bestätigen per WhatsApp oder Telefon. <b>Der Termin gilt erst als bestätigt, wenn Sie unsere Bestätigungsnachricht erhalten haben.</b> Sie können uns in Ihrer eigenen Sprache schreiben.', acil='Im Notfall rufen Sie uns bitte telefonisch an.', tz='Alle Zeiten sind Istanbuler Zeit (UTC+3).',
   e_bekle='Bitte warten Sie einige Sekunden und senden Sie erneut.', e_bilgi='Bitte geben Sie Ihren Namen und eine gültige Telefonnummer mit Landesvorwahl an (z. B. +49 151 12345678).', e_onay='Bitte setzen Sie das Häkchen bei der Einwilligung.', e_saat='Die gewählte Uhrzeit ist nicht mehr frei, bitte wählen Sie eine andere.', e_dolu='Wir können derzeit keine neuen Anfragen annehmen. Bitte rufen Sie uns an.'),
 'ru': dict(title='Запрос на запись', sub='Запрос на запись', s1='1. Выберите день', s2='2. Выберите время', s3='3. Ваши данные', gunler=['Пн','Вт','Ср','Чт','Пт','Сб','Вс'],
   bos='На этот день свободного времени не осталось, выберите другой день.', ad='Имя и фамилия', tel='Телефон (с кодом страны)', telph='+7 9xx xxx xx xx',
   kvkk='Я согласен(на) на обработку моего имени и номера телефона для рассмотрения запроса на запись и связи со мной. Я не буду указывать в этой форме сведения о здоровье.', kvkkl='Уведомление о конфиденциальности', kvkku='/ru/privacy/',
   btn='Отправить запрос на запись', ok='Ваш запрос получен.', okt='Ваш запрос на {w} получен нашей командой. Мы подтвердим запись через WhatsApp или по телефону. <b>Запись считается подтверждённой только после нашего сообщения.</b> Вы можете писать нам на своём языке.', acil='В экстренном случае, пожалуйста, позвоните нам.', tz='Время указано стамбульское (UTC+3).',
   e_bekle='Подождите несколько секунд и отправьте снова.', e_bilgi='Укажите имя и действующий номер телефона с кодом страны (например, +7 912 345 67 89).', e_onay='Отметьте галочку согласия, чтобы продолжить.', e_saat='Выбранное время уже недоступно, выберите другое.', e_dolu='Сейчас мы не можем принять новые запросы. Пожалуйста, позвоните нам.'),
 'ar': dict(title='طلب موعد', sub='طلب موعد', s1='1. اختر اليوم', s2='2. اختر الوقت', s3='3. بياناتك', gunler=['الإثنين','الثلاثاء','الأربعاء','الخميس','الجمعة','السبت','الأحد'],
   bos='لا توجد أوقات متاحة في هذا اليوم، يرجى اختيار يوم آخر.', ad='الاسم الكامل', tel='رقم الهاتف (مع رمز الدولة)', telph='+966 5x xxx xxxx',
   kvkk='أوافق على معالجة اسمي ورقم هاتفي لغرض تقييم طلب الموعد والتواصل معي. لن أكتب أي معلومات صحية في هذا النموذج.', kvkkl='إشعار الخصوصية', kvkku='/ar/privacy/',
   btn='إرسال طلب الموعد', ok='تم استلام طلبك.', okt='وصل طلبك لموعد {w} إلى فريقنا. سنؤكد لك عبر واتساب أو الهاتف. <b>لا يُعتبر الموعد مؤكداً حتى تصلك رسالة التأكيد.</b> يمكنك مراسلتنا بلغتك.', acil='في الحالات الطارئة يرجى الاتصال بنا هاتفياً.', tz='جميع الأوقات بتوقيت إسطنبول (UTC+3).',
   e_bekle='يرجى الانتظار بضع ثوانٍ ثم الإرسال مرة أخرى.', e_bilgi='يرجى كتابة اسمك ورقم هاتف صحيح مع رمز الدولة (مثال: +966 5x xxx xxxx).', e_onay='يرجى تحديد مربع الموافقة للمتابعة.', e_saat='الوقت الذي اخترته لم يعد متاحاً، يرجى اختيار وقت آخر.', e_dolu='لا يمكننا استقبال طلبات جديدة حالياً. يرجى الاتصال بنا.'),
}
HAVA = {
 'tr': ('Havalimanından mı geliyorsunuz? Havaist ile Beylikdüzü (Marmarapark) durağına gelip bize WhatsApp\'tan yazabilirsiniz (0538 742 85 95).', 'Ulaşım tarifi', '/yazilar/istanbul-havalimanindan-podologa-ulasim/'),
 'en': ('Coming from the airport? Take Havaist to the Beylikdüzü (Marmarapark) stop, then message us on WhatsApp (0538 742 85 95).', 'Directions', '/en/articles/getting-to-us-from-istanbul-airport/'),
 'de': ('Kommen Sie vom Flughafen? Fahren Sie mit Havaist bis Beylikdüzü (Marmarapark) und schreiben Sie uns per WhatsApp (0538 742 85 95).', 'Wegbeschreibung', '/de/articles/getting-to-us-from-istanbul-airport/'),
 'ru': ('Приезжаете из аэропорта? Доезжайте на Havaist до остановки Beylikdüzü (Marmarapark) и напишите нам в WhatsApp (0538 742 85 95).', 'Как добраться', '/ru/articles/getting-to-us-from-istanbul-airport/'),
 'ar': ('هل أنت قادم من المطار؟ استقل حافلة Havaist إلى محطة Beylikdüzü (Marmarapark) ثم راسلنا عبر واتساب (0538 742 85 95).', 'الاتجاهات', '/ar/articles/getting-to-us-from-istanbul-airport/'),
}
PUB = """<!doctype html><html lang={{dil}} dir="{{'rtl' if dil=='ar' else 'ltr'}}"><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><meta name=robots content="noindex,nofollow"><title>{{t.title}}</title>
<style>body{font-family:system-ui,sans-serif;margin:0;background:#f4f6f5;color:#222}main{max-width:560px;margin:0 auto;padding:14px}h1{font-size:22px;margin:8px 0}.c{background:#fff;border-radius:12px;padding:14px;margin:12px 0;box-shadow:0 1px 3px #0001}
.g{display:flex;flex-wrap:wrap;gap:8px}.g a{padding:9px 12px;border-radius:10px;background:#eef2ef;text-decoration:none;color:#222;font-size:15px;text-align:center}.g a.on{background:#25a244;color:#fff}
.s{position:relative}.s input{position:absolute;opacity:0;width:100%;height:100%;margin:0;cursor:pointer}.s span{display:block;padding:10px 14px;border-radius:10px;background:#eef2ef;font-size:16px}.s input:checked+span{background:#25a244;color:#fff}.s input:focus-visible+span{outline:3px solid #1e6fd9}
input[type=text],input[type=tel]{width:100%;box-sizing:border-box;padding:12px;font-size:17px;border:1px solid #bbb;border-radius:10px;margin:4px 0 10px}button{width:100%;padding:15px;font-size:18px;border:0;border-radius:12px;background:#25a244;color:#fff}
.e{background:#fdecea;color:#b3261e;padding:10px;border-radius:10px}.k{font-size:14px;color:#444}.h{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);opacity:0}small{color:#555}.lg{display:flex;gap:6px;flex-wrap:wrap;margin:6px 0}.lg a{padding:4px 10px;border-radius:8px;background:#e3e9e5;color:#222;text-decoration:none;font-size:14px}.lg a.on{background:#222;color:#fff}</style></head><body><main>
<h1>{{clinic}}</h1><div class=lg>{% for k in ['tr','en','de','ru','ar'] %}<a href="/panel/randevu?dil={{k}}{{kq}}" class="{{'on' if k==dil else ''}}">{{k|upper}}</a>{% endfor %}</div><div>{{t.sub}}</div>{% if hava %}<div class=c><small>{{hava[0]}} {% if not hedef %}<a href="{{hava[1+1]}}">{{hava[1]}}</a>{% endif %}</small></div>{% endif %}{% if bitti %}<div class=c><b>{{t.ok}}</b><p>{{t.okt.replace('{w}', bitti)|safe}}</p><p class=k>{{t.acil}}</p></div>
{% else %}{% if err %}<div class="c e">{{err}}</div>{% endif %}
<div class=c><b>{{t.s1}}</b><div class=g style=margin-top:8px>{% for d in gunler %}<a href="/panel/randevu?dil={{dil}}{{kq}}&gun={{d.isoformat()}}" class="{{'on' if d==gun else ''}}">{{t.gunler[d.weekday()]}}<br>{{d.strftime('%d.%m')}}</a>{% endfor %}</div></div>
<form method=post class=c><input type=hidden name=k value="{{tok}}"><input type=hidden name=dil value="{{dil}}"><input type=hidden name=h value="{{hedef}}"><div class=h><label>Web<input name=web autocomplete=off tabindex=-1></label></div>
<b>{{t.s2}}</b> <small>({{gun.strftime('%d.%m.%Y')}} {{t.gunler[gun.weekday()]}}){% if t.tz %} · {{t.tz}}{% endif %}</small><div class=g style=margin:8px>{% for s in slots %}<label class=s><input type=radio name=at value="{{s}}" required><span>{{s[11:]}}</span></label>{% else %}<small>{{t.bos}}</small>{% endfor %}</div>
<b>{{t.s3}}</b><br><label>{{t.ad}}<input type=text name=name maxlength=60 required autocomplete=name value="{{f.get('name','')}}"></label><label>{{t.tel}}<input type=tel name=phone maxlength=24 required autocomplete=tel placeholder="{{t.telph}}" value="{{f.get('phone','')}}" dir=ltr></label>
<label class=k><input type=checkbox name=kvkk value=1 required> {{t.kvkk}} <a href="{{'/kvkk/' if hedef else t.kvkku}}" target=_blank rel=noopener>{{t.kvkkl}}</a></label><br><br>
<button {{'disabled' if not slots}}>{{t.btn}}</button></form>{% endif %}</main></body></html>"""

@app.route('/panel/randevu', methods=['GET', 'POST'])
def randevu():
    from flask import render_template_string as r
    d = db(); today = dt.date.today()
    dil = _dl((request.form.get('dil') or request.args.get('dil') or 'tr').lower()); t_ = TXT[dil]
    gunler = [today + dt.timedelta(days=i) for i in range(ONLINE_ILERI) if (today + dt.timedelta(days=i)).weekday() in ONLINE_GUN]
    if not gunler: abort(404)
    try: gun = dt.date.fromisoformat(request.args.get('gun', ''))
    except ValueError: gun = gunler[0]
    if gun not in gunler: gun = gunler[0]
    hedef = (request.form.get('h') or request.args.get('k') or '').lower()
    if 'podologizemkurnaz' in (request.host or '').lower(): hedef = 'gizem'
    hedef = 'gizem' if hedef == 'gizem' else ''
    kq = '&k=gizem' if hedef else ''
    klinik = IMZA['gizem'] if hedef else CLINIC
    err = None; f = request.form
    if request.method == 'POST':
        try: yas = time.time() - _ser().loads(f.get('k', ''), max_age=3600)
        except Exception: yas = -1
        name = f.get('name', '').strip()[:60]; phone = f.get('phone', '').strip()[:24]; at = f.get('at', '')
        try: t = dt.datetime.strptime(at, '%Y-%m-%dT%H:%M')
        except ValueError: t = None
        if f.get('web'): return redirect('/panel/randevu')
        rakam = len(''.join(c for c in phone if c.isdigit()))
        tel_ok = phone_ok(phone) if dil == 'tr' else (rakam >= 8 and phone.startswith(('+', '00')))
        if yas < 3: err = t_['e_bekle']
        elif len(name) < 3 or not tel_ok: err = t_['e_bilgi']
        elif not f.get('kvkk'): err = t_['e_onay']
        elif not t or t.date() not in gunler or at not in _bos_slotlar(t.date()):
            err = t_['e_saat']
            if t and t.date() in gunler: gun = t.date()
        elif d.execute("SELECT COUNT(*) FROM talepler WHERE status='bekliyor'").fetchone()[0] >= 40 or \
                sum(1 for x in d.execute("SELECT phone FROM talepler WHERE status='bekliyor'") if phone_wa(x['phone']) == phone_wa(phone)) >= 2:
            err = t_['e_dolu']
        else:
            d.execute('INSERT INTO talepler(name,phone,at,created,dil,sahip) VALUES(?,?,?,?,?,?)', (name, phone, at, now(), dil, hedef or None))
            d.execute('INSERT INTO log(at,who,what) VALUES(?,?,?)', (now(), 'web', 'online randevu talebi (%s): %s %s' % (dil.upper(), name, at.replace('T', ' ')))); d.commit()
            talep_epostasi(name, phone, at, dil, hedef)
            return r(PUB, bitti=t.strftime('%d.%m.%Y %H:%M'), clinic=klinik, hedef=hedef, kq=kq, err=None, gunler=gunler, gun=gun, slots=[], tok='', f={}, t=t_, dil=dil, hava=HAVA.get(dil))
    return r(PUB, bitti=None, clinic=klinik, hedef=hedef, kq=kq, err=err, gunler=gunler, gun=gun, slots=_bos_slotlar(gun), tok=_ser().dumps(time.time()), f=f, t=t_, dil=dil, hava=HAVA.get(dil))

@app.route('/panel/talepler')
@login_required
def talepler():
    d = db()
    rows = d.execute("SELECT * FROM talepler WHERE status='bekliyor' ORDER BY at").fetchall()
    son = d.execute("SELECT * FROM talepler WHERE status!='bekliyor' ORDER BY id DESC LIMIT 8").fetchall()
    return page("""<div class=c><b>Online randevu talepleri</b><br><small>Onayla'ya basınca randevu takvime yazılır ve onay mesajı hazırlanır. Uygun değilse "Uygun değil" ile başka saat yazılır.</small><br><small>Talep linki: <b>/panel/randevu</b> (Google profili ve siteye bu adres konur)</small></div>
{% for a in rows %}<div class=c style="border-left:8px solid #25a244"><b>{{a.at.replace('T',' ')}}</b> · {{a.name}}{% if a.dil and a.dil!='tr' %} <span style="background:#e3e9e5;border-radius:6px;padding:1px 7px;font-size:13px">{{a.dil|upper}}</span>{% endif %}{% if a.sahip=='gizem' %} <b style="background:#1e6fd9;color:#fff;border-radius:6px;padding:1px 7px;font-size:13px">Gizem</b>{% endif %}<br><small>{{a.phone or 'telefon yok'}} · talep: {{a.created}}{% if a.dil and a.dil!='tr' %} · mesaj {{a.dil|upper}} dilinde hazırlanır{% endif %}</small>
<div class=row style=margin-top:8px><form method=post action=/panel/talep/{{a.id}}/onay><input type=hidden name=t value={{csrf()}}><button class=g>Onayla</button></form>
<form method=post action=/panel/talep/{{a.id}}/red target=_blank data-sonra="/panel/talepler"><input type=hidden name=t value={{csrf()}}><button class=x>Uygun değil</button></form>{% if a.phone %}<a class="b x" href="tel:{{a.phone}}">Ara</a>{% endif %}</div></div>{% else %}<div class=c>Bekleyen talep yok.</div>{% endfor %}
{% if son %}<div class=c><b>Son sonuçlanan talepler</b>{% for a in son %}<div><small>{{a.at.replace('T',' ')}} · {{a.name}} · {{a.status}}</small></div>{% endfor %}</div>{% endif %}""", rows=rows, son=son)

@app.route('/panel/talep/<int:i>/<islem>', methods=['POST'])
@login_required
def talep_islem(i, islem):
    d = db(); x = d.execute("SELECT * FROM talepler WHERE id=? AND status='bekliyor'", (i,)).fetchone() or abort(404)
    if islem == 'onay':
        mevcut = [r for r in d.execute('SELECT id,phone FROM patients').fetchall() if phone_wa(r['phone']) == phone_wa(x['phone'])]
        pid = mevcut[0]['id'] if mevcut else d.execute('INSERT INTO patients(name,phone,consent,created,dil) VALUES(?,?,?,?,?)', (x['name'], x['phone'], 1, now(), x['dil'])).lastrowid
        if mevcut and x['dil'] and x['dil'] != 'tr': d.execute('UPDATE patients SET dil=? WHERE id=?', (x['dil'], pid))
        aid = d.execute('INSERT INTO appts(patient_id,at,viewers,note,created) VALUES(?,?,?,?,?)', (pid, x['at'], _sahip(d, x['sahip'] or session['u'], session['u']), 'online talep', now())).lastrowid
        d.execute("UPDATE talepler SET status='onaylandi' WHERE id=?", (i,)); d.commit()
        log('online talep onaylandi: %s %s' % (x['name'], x['at'].replace('T', ' ')))
        return redirect('/panel/kaydedildi/%d' % aid)
    if islem == 'red':
        d.execute("UPDATE talepler SET status='uygun degil' WHERE id=?", (i,)); d.commit()
        log('online talep: uygun degil - %s %s' % (x['name'], x['at'].replace('T', ' ')))
        mesaj_sahibi(x['sahip'])
        return redirect(wa_link(x['phone'], red_text(x['name'], x['at'], x['dil'])))
    abort(404)

@app.route('/panel/hasta/<int:i>')
@login_required
def hasta(i):
    p = db().execute('SELECT * FROM patients WHERE id=?', (i,)).fetchone() or abort(404)
    rows = db().execute('SELECT * FROM appts WHERE patient_id=? ORDER BY at DESC', (i,)).fetchall()
    ng = dt.datetime.now().strftime('%Y-%m-%dT%H:%M')
    ozet = dict(geldi=sum(1 for r in rows if r['status'] == 'geldi'), gelmedi=sum(1 for r in rows if r['status'] == 'gelmedi'), iptal=sum(1 for r in rows if r['status'] == 'iptal'),
                son=next((r['at'].replace('T', ' ')[:16] for r in rows if r['status'] == 'geldi'), None),
                siradaki=next((r['at'].replace('T', ' ')[:16] for r in reversed(rows) if r['status'] == 'planlandi' and r['at'].replace(' ', 'T') >= ng), None))
    gecmis = db().execute("SELECT at,who,what FROM log WHERE what LIKE ? ORDER BY id DESC LIMIT 25", ('%' + p['name'] + '%',)).fetchall()
    sahip = next((r['viewers'] for r in rows if r['viewers']), '')
    ilk = ''.join(w[0] for w in p['name'].split()[:2]).upper()
    renk = rk(rows[0]) if rows else '#8a948f'
    return page("""<div class=c><div class=row style="justify-content:flex-start;gap:12px"><div style="flex:none;width:54px;height:54px;border-radius:50%;background:{{renk}};color:#fff;display:flex;align-items:center;justify-content:center;font-size:20px;font-weight:bold">{{ilk}}</div>
<div><b style="font-size:19px">{{p.name}}</b><br><small>{{p.phone or 'telefon yok'}}{% if sahip %} · hastası: <b style="color:{{renk}}">{{sahip}}</b>{% endif %}</small><br><small>Hasta no: #{{p.id}} · kayıt: {{(p.created or '')[:10]}}</small></div></div>
<div class=row style="margin-top:10px;gap:6px;justify-content:flex-start"><span style="background:#e6f4ea;border-radius:8px;padding:4px 10px">Geldi <b>{{oz.geldi}}</b></span><span style="background:#f1e6f7;border-radius:8px;padding:4px 10px">Gelmedi <b>{{oz.gelmedi}}</b></span><span style="background:#eee;border-radius:8px;padding:4px 10px">İptal <b>{{oz.iptal}}</b></span><span style="background:#eef2ef;border-radius:8px;padding:4px 10px">Son ziyaret <b>{{oz.son or '-'}}</b></span><span style="background:#e8f0fc;border-radius:8px;padding:4px 10px">Sıradaki <b>{{oz.siradaki or '-'}}</b></span></div>
<div class=row style="margin-top:10px">{% if p.phone %}<a class="b g" href="tel:{{p.phone}}">Ara</a>{% endif %}<a class="b g" href="/panel/mesaj/{{p.id}}">Mesaj</a><a class="b g" href="/panel/yeni?pid={{p.id}}">Yeni randevu</a><a class="b g" href="/panel/kasa/yeni?pid={{p.id}}">Ödeme al</a><a class="b x" href="/panel/hastaduzenle/{{p.id}}">Düzenle</a></div></div>
{{ kutu }}
<details class=c open><summary><b>Randevular ({{rows|length}})</b></summary><table style=margin-top:8px>{% for a in rows %}<tr style="border-left:6px solid {{rk(a)}}"><td>{{a.at.replace('T',' ')[:16]}}{% if a.kontrol=='1' %} <b style="background:#e0a800;border-radius:4px;padding:0 5px">KONTROL</b>{% endif %}<br><small style="color:{{rk(a)}}">{{a.viewers}}</small></td><td>{{a.status}}</td><td><small>{{a.note or ''}}{% if a.followup %} (kontrol: {{a.followup}}){% endif %}</small></td><td><a href=/panel/duzenle/{{a.id}}>düzenle</a></td></tr>{% else %}<tr><td>Henüz randevu yok.</td></tr>{% endfor %}</table></details>
<details class=c><summary><b>İşlem geçmişi ({{gecmis|length}})</b></summary><small>Bu hastayla ilgili son kayıtlar: kim, ne zaman, ne yaptı.</small>{% for g in gecmis %}<div style="padding:4px 0;border-bottom:1px solid #eee"><small>{{g.at}} · <b>{{g.who}}</b><br>{{g.what}}</small></div>{% else %}<div><small>Kayıt yok.</small></div>{% endfor %}</details>
<div class=c><a class="b d" href=/panel/hasta/{{p.id}}/sil>Hastayı sil</a></div>
<details class=c><summary><b>Mesaj izni</b></summary><small>Hatırlatma mesajı onayı: <b>{{'var' if p.consent else 'işaretli değil'}}</b></small>
<form method=post action=/panel/onay/{{p.id}} style=margin-top:8px><input type=hidden name=t value={{csrf()}}><button class=x>Onay durumunu değiştir</button></form>
<p><small>Bu panele sağlık bilgisi, TC kimlik no ya da kart numarası yazılmaz.</small></p></details>""", p=p, rows=rows, oz=ozet, gecmis=gecmis, sahip=sahip, ilk=ilk, renk=renk, kutu=kaynak_kutu(p, '/panel/hasta/%d' % i))

# Hasta bizi nereden buldu (ileride istatistik icin)
KAYNAKLAR = ['Google arama', 'Google Harita', 'Instagram', 'Web sitesi', 'Tanıdık tavsiyesi', 'Doktor yönlendirmesi', 'Tabela / yoldan geçerken', 'Eski hastamız']   # listede olmayan: aciklama kutusuna yazilir, 'Diğer' olarak saklanir

def kaynak_kutu(p, geri):
    from flask import render_template_string as r
    from markupsafe import Markup
    return Markup(r("""<details class=c><summary><b>Bizi nereden buldunuz?</b>{% if p.kaynak %} <small>&#10003; {{p.kaynak}}</small>{% endif %}</summary><form method=post action=/panel/kaynak/{{p.id}} style=margin-top:8px><input type=hidden name=t value={{csrf()}}><input type=hidden name=geri value="{{geri}}"><button name=k value=yaz tabindex=-1 aria-hidden=true style="position:absolute;left:-9999px">kaydet</button>
<small>{% if p.kaynak %}Değiştirmek için başkasına dokunun.{% else %}Hastaya sorup dokunun.{% endif %}</small>
<div class=row style="gap:6px;margin-top:8px;justify-content:flex-start">{% for k in liste %}<button name=k value="{{k}}" class="{{'g' if p.kaynak==k else 'x'}}" style="flex:0 0 auto">{% if p.kaynak==k %}&#10003; {% endif %}{{k}}</button>{% endfor %}</div>
<div style="margin-top:8px"><small>Açıklama (listede yoksa buraya yazın)</small><div class=row style="gap:6px"><input name=aciklama maxlength=120 value="{{p.kaynak_not or ''}}" placeholder="ör. komşusu söylemiş, broşür" autocomplete=off><button name=k value=yaz style="flex:0 0 auto">Kaydet</button></div></div></form></details>""", p=p, geri=geri, liste=KAYNAKLAR))

@app.route('/panel/kaynak/<int:i>', methods=['POST'])
@login_required
def kaynak(i):
    d = db(); p = d.execute('SELECT * FROM patients WHERE id=?', (i,)).fetchone() or abort(404)
    k = request.form.get('k', '')
    if k != 'yaz' and k not in KAYNAKLAR: abort(400)
    ac = request.form.get('aciklama', p['kaynak_not'] or '').strip()[:120]
    if k == 'yaz': k = p['kaynak'] or ('Diğer' if ac else None)
    if k == 'Diğer' and not ac: k = None
    if k != p['kaynak'] or ac != (p['kaynak_not'] or ''):
        d.execute('UPDATE patients SET kaynak=?,kaynak_at=?,kaynak_not=? WHERE id=?', (k, now() if k else None, ac or None, i)); d.commit()
        log('nereden buldu: %s%s - %s' % (k or 'silindi', ' (%s)' % ac if ac else '', p['name']))
    geri = request.form.get('geri', '')
    if geri.startswith('/panel/') and '//' not in geri and '\\' not in geri and len(geri) < 120: return redirect(geri)
    return redirect('/panel/hasta/%d' % i)

@app.route('/panel/istatistik')
@login_required
def istatistik():
    bugun = dt.date.today()
    donem = request.args.get('d', 'ay')
    if donem not in ('hafta', 'ay', 'yil', 'hepsi'): donem = 'ay'
    try: geri = max(0, min(int(request.args.get('g', 0)), 500))   # kac donem oncesi
    except ValueError: geri = 0
    if donem == 'hafta':
        bas = bugun - dt.timedelta(days=bugun.weekday() + 7 * geri); son = bas + dt.timedelta(days=6)
        baslik = '%d %s - %d %s %d' % (bas.day, AYAD[bas.month - 1], son.day, AYAD[son.month - 1], son.year)
    elif donem == 'ay':
        y, m = divmod(bugun.year * 12 + bugun.month - 1 - geri, 12)
        bas = dt.date(y, m + 1, 1); son = (bas + dt.timedelta(days=31)).replace(day=1) - dt.timedelta(days=1)
        baslik = '%s %d' % (AYAD[m], y)
    elif donem == 'yil':
        y = max(bugun.year - geri, 2000); bas, son = dt.date(y, 1, 1), dt.date(y, 12, 31); baslik = str(y)
    else: bas, son, baslik = dt.date.min, dt.date.max, 'Tüm zamanlar'
    rows = db().execute("SELECT a.patient_id pid,a.at,a.status,a.viewers,p.kaynak,p.kaynak_not,p.name FROM appts a JOIN patients p ON p.id=a.patient_id WHERE a.status!='iptal' ORDER BY a.at,a.id").fetchall()
    ilk, gelen, ziyaret, yeni, kay, isim = set(), {}, {}, {}, {}, {}
    for x in rows:
        kim = (x['viewers'] or '').split(',')[0].strip().lower()
        kim = kim if kim in ('didem', 'gizem') else 'diger'
        if x['status'] == 'gelmedi' or x['at'][:10] > bugun.isoformat(): continue
        yeni_mi = x['pid'] not in ilk; ilk.add(x['pid'])   # ilk randevu, kimin adina ise onun yeni hastasi
        if not bas.isoformat() <= x['at'][:10] <= son.isoformat(): continue
        if yeni_mi or x['status'] == 'geldi':   # isim listesi: yeni veya gelen hasta
            h = isim.setdefault(kim, {}).setdefault(x['pid'], dict(pid=x['pid'], ad=x['name'], yeni=False, n=0, kaynak=x['kaynak'], ac=x['kaynak_not']))
            h['yeni'] = h['yeni'] or yeni_mi; h['n'] += x['status'] == 'geldi'
        if yeni_mi:
            yeni[kim] = yeni.get(kim, 0) + 1
            k = x['kaynak'] or 'Sorulmadı'; kay[(k, kim)] = kay.get((k, kim), 0) + 1
        if x['status'] == 'geldi':
            gelen.setdefault(kim, set()).add(x['pid']); ziyaret[kim] = ziyaret.get(kim, 0) + 1
    if kisitli(): kimler = [(kisitli(), kisitli().capitalize())]
    else: kimler = [('didem', 'Didem'), ('gizem', 'Gizem')] + ([('diger', 'Diğer')] if 'diger' in yeni or 'diger' in ziyaret else [])
    satirlar = [(k, [kay.get((k, u), 0) for u, _ in kimler]) for k in KAYNAKLAR + ['Diğer', 'Sorulmadı']]
    satirlar = [(k, v) for k, v in satirlar if any(v)]
    listeler = [(ad, sorted(isim.get(u, {}).values(), key=lambda h: _trsira(h['ad']))) for u, ad in kimler]
    return page("""<div class=c><b style="font-size:19px">Hasta istatistiği</b><div class=row style="margin-top:8px;gap:6px">{% for k,l in [('hafta','Hafta'),('ay','Ay'),('yil','Yıl'),('hepsi','Tümü')] %}<a class="b {{'g' if donem==k else 'x'}}" href="/panel/istatistik?d={{k}}">{{l}}</a>{% endfor %}</div>
<div class=row style="margin-top:8px;gap:6px;align-items:center">{% if donem!='hepsi' %}<a class="b x" style="flex:0 0 52px" href="/panel/istatistik?d={{donem}}&g={{geri+1}}">&larr;</a>{% endif %}<b style="text-align:center">{{baslik}}</b>{% if donem!='hepsi' %}{% if geri %}<a class="b x" style="flex:0 0 52px" href="/panel/istatistik?d={{donem}}&g={{geri-1}}">&rarr;</a>{% else %}<span style="flex:0 0 52px"></span>{% endif %}{% endif %}</div></div>
<div class=c><table><tr><th></th>{% for u,ad in kimler %}<th>{{ad}}</th>{% endfor %}</tr>
<tr><td><b>Yeni hasta</b></td>{% for u,ad in kimler %}<td><b>{{yeni.get(u,0)}}</b></td>{% endfor %}</tr>
<tr><td>Gelen hasta</td>{% for u,ad in kimler %}<td>{{gelen.get(u,())|length}}</td>{% endfor %}</tr>
<tr><td>Ziyaret sayısı</td>{% for u,ad in kimler %}<td>{{ziyaret.get(u,0)}}</td>{% endfor %}</tr></table></div>
<div class=c><b>Yeni hastalar bizi nereden buldu?</b><table style="margin-top:8px"><tr><th></th>{% for u,ad in kimler %}<th>{{ad}}</th>{% endfor %}</tr>{% for k,v in satirlar %}<tr><td>{{k}}</td>{% for n in v %}<td>{{n}}</td>{% endfor %}</tr>{% else %}<tr><td>Bu dönemde yeni hasta yok.</td></tr>{% endfor %}</table></div>
{% for ad, hl in listeler %}<details class=c open><summary><b>{{ad}} hastaları ({{hl|length}})</b></summary>{% for h in hl %}<div style="padding:7px 0;border-bottom:1px solid #eee"><a href=/panel/hasta/{{h.pid}} style="color:#222"><b>{{loop.index}}. {{h.ad}}</b></a><br><small>{% if h.yeni %}<b style="color:#25a244">Yeni</b> · {% endif %}{% if h.n %}{{h.n}} ziyaret{% else %}henüz "Geldi" işaretlenmedi{% endif %} · {{h.kaynak or 'nereden bulduğu sorulmadı'}}{% if h.ac %} ({{h.ac}}){% endif %}</small></div>{% else %}<div><small>Bu dönemde hasta yok.</small></div>{% endfor %}</details>{% endfor %}
<div class=c><small><b>Yeni hasta:</b> panelde ilk randevusu bu döneme denk gelen kişi. <b>Gelen hasta / Ziyaret:</b> yalnız "Geldi" işaretlenen randevular sayılır.</small></div>""", donem=donem, geri=geri, baslik=baslik, kimler=kimler, yeni=yeni, gelen=gelen, ziyaret=ziyaret, satirlar=satirlar, listeler=listeler)

@app.route('/panel/onay/<int:i>', methods=['POST'])
@login_required
def onay(i):
    db().execute('UPDATE patients SET consent=1-consent WHERE id=?', (i,)); db().commit(); log('hatirlatma onayi degisti hasta #%s' % i); return redirect('/panel/hasta/%d' % i)

@app.route('/panel/hatirlat')
@login_required
def hatirlat():
    lim = (dt.datetime.now() + dt.timedelta(days=2)).strftime('%Y-%m-%dT%H:%M')
    rows = db().execute("SELECT a.*,p.name,p.phone,p.consent FROM appts a JOIN patients p ON p.id=a.patient_id WHERE a.status='planlandi' AND a.reminded IS NULL AND a.at>? AND a.at<=? "
                        + vis() + " ORDER BY a.at", (dt.datetime.now().strftime('%Y-%m-%dT%H:%M'), lim)).fetchall()
    items = [(mesaj_sahibi(r['viewers']), dict(r, link=wa_link(r['phone'], reminder_text(r['name'], r['at']))))[1] for r in rows]
    mrows = db().execute("SELECT a.*,p.name,p.phone FROM appts a JOIN patients p ON p.id=a.patient_id WHERE a.status='gelmedi' AND a.missed IS NULL ORDER BY a.at DESC LIMIT 30").fetchall()
    missed = [mesaj_sahibi(r['viewers']) or dict(r, link=wa_link(r['phone'], 'Merhaba %s, %s tarihli randevunuza gelemediniz. Yeni bir randevu planlamak isterseniz bize yazabilirsiniz.\n%s' % (r['name'], r['at'][:10], imza()))) for r in mrows]
    return page("""<div class=c><b>Önümüzdeki 2 gün: hatırlatma gönderilecekler</b><br><small>WhatsApp'a basınca mesaj hazır açılır, siz gönder'e basarsınız. Sonra "Gönderildi" deyin.</small></div>
{% for a in items %}<div class=c><div class=row><span><b>{{a.at.replace('T',' ')}}</b> {{a.name}}{% if not a.consent %}<br><small style=color:#b3261e>Onay işaretli değil</small>{% endif %}</span>
<a class="b g" target=_blank rel=noopener href="{{a.link}}">WhatsApp</a>
<form method=post action=/panel/gonderildi/{{a.id}}><input type=hidden name=t value={{csrf()}}><button>Gönderildi</button></form></div></div>{% else %}<div class=c>Bekleyen hatırlatma yok.</div>{% endfor %}
<div class=c><b>Gelmeyenlere yeni randevu mesajı</b></div>{% for a in missed %}<div class=c><div class=row><span>{{a.name}} <small>{{a.at.replace('T',' ')}}</small></span>
<a class="b g" target=_blank rel=noopener href="{{a.link}}">WhatsApp</a>
<form method=post action=/panel/yazildi/{{a.id}}><input type=hidden name=t value={{csrf()}}><button class=x>Yazıldı</button></form></div></div>{% else %}<div class=c>Yok.</div>{% endfor %}""", items=items, missed=missed)

@app.route('/panel/sirayla')
@login_required
def sirayla():
    lim = (dt.datetime.now() + dt.timedelta(days=2)).strftime('%Y-%m-%dT%H:%M')
    rows = db().execute("SELECT a.*,p.name,p.phone FROM appts a JOIN patients p ON p.id=a.patient_id WHERE a.status='planlandi' AND a.reminded IS NULL AND a.at>? AND a.at<=? ORDER BY a.at",
                        (dt.datetime.now().strftime('%Y-%m-%dT%H:%M'), lim)).fetchall()
    try: k = max(0, int(request.args.get('k', 0)))
    except ValueError: k = 0
    if k >= len(rows): k = 0
    return page("""<div class=c><b>Hatırlatmalar, sırayla</b><br><small>WhatsApp açılır, mesajı gönderirsiniz, bu sayfa otomatik sıradakine geçer.</small></div>
{% if rows %}{% set a = rows[k] %}<div class=c style="font-size:18px"><small>{{k+1}} / {{rows|length}}</small><br><b>{{a.at.replace('T',' ')}}</b><br>{{a.name}} <small>{{a.phone or 'telefon yok'}}</small>
<form method=post action=/panel/adim/{{a.id}}/hatirlat target=_blank data-sonra="/panel/sirayla" style=margin-top:12px><input type=hidden name=t value={{csrf()}}>
<button class=g style="width:100%;padding:16px;font-size:20px">WhatsApp'ta gönder, sıradakine geç</button></form>
{% if rows|length > 1 %}<a class="b x" href="/panel/sirayla?k={{k+1}}" style="display:block;text-align:center;margin-top:10px">Bunu atla</a>{% endif %}</div>
{% else %}<div class=c>Bekleyen hatırlatma yok.</div>{% endif %}""", rows=rows, k=k)

@app.route('/panel/gelmeyenler')
@login_required
def gelmeyenler():
    rows = db().execute("SELECT a.*,p.name,p.phone FROM appts a JOIN patients p ON p.id=a.patient_id WHERE a.status='gelmedi' ORDER BY (a.missed IS NOT NULL), a.at DESC LIMIT 60").fetchall()
    rows = [dict(r, step=step(r) if not r['missed'] else None) for r in rows]
    return page(STEP_HTML + """<div class=c><b>Gelmeyenler</b><br><small>Yeni randevu mesajı gönderilmemiş olanlar üstte.</small></div>
{% for a in rows %}<div class=c style="border-left:8px solid {{rk(a)}}"><b>{{a.name}}</b> <small>{{a.phone or 'telefon yok'}} · {{a.at.replace('T',' ')}}{% if a.viewers %} · <b style="color:{{rk(a)}}">{{a.viewers}}</b>{% endif %}</small>
{% if a.missed %}<br><small>Mesaj yazıldı: {{a.missed}}</small>{% endif %}{{ adim(a) }}
<div class=row style=margin-top:6px>{% if a.phone %}<a class="b x" href="tel:{{a.phone}}">Ara</a>{% endif %}<a class="b x" href="/panel/yeni?pid={{a.patient_id}}">Randevu ver</a></div></div>{% else %}<div class=c>Gelmeyen yok.</div>{% endfor %}<div class=c><a class="b x" href=/panel/iptaller>İptal edilenleri gör</a></div>""", rows=rows)

@app.route('/panel/iptaller')
@login_required
def iptaller():
    rows = db().execute("SELECT a.*,p.name,p.phone FROM appts a JOIN patients p ON p.id=a.patient_id WHERE a.status='iptal' ORDER BY a.at DESC LIMIT 60").fetchall()
    return page("""<div class=c><b>İptal edilenler</b><br><small>Son 60 iptal. Hasta tekrar gelmek isterse "Yeniden planla" ile randevuyu geri alabilirsiniz.</small></div>
{% for a in rows %}<div class=c style="border-left:8px solid {{rk(a)}}"><b>{{a.name}}</b> <small>{{a.phone or 'telefon yok'}} · {{a.at.replace('T',' ')}}{% if a.viewers %} · <b style="color:{{rk(a)}}">{{a.viewers}}</b>{% endif %}{% if a.son_isl %} · iptal eden/son işlem: {{a.son_isl}}{% endif %}</small>
<div class=row style=margin-top:6px>{% if a.phone %}<a class="b x" href="tel:{{a.phone}}">Ara</a>{% endif %}<a class="b g" href="/panel/tasi/{{a.id}}">Yeniden planla</a><a class="b x" href="/panel/yeni?pid={{a.patient_id}}">Yeni randevu</a></div></div>{% else %}<div class=c>İptal edilen randevu yok.</div>{% endfor %}""", rows=rows)

@app.route('/panel/mesaj/<int:i>')
@login_required
def mesaj(i):
    p = db().execute('SELECT * FROM patients WHERE id=?', (i,)).fetchone() or abort(404)
    hasta_sahibi(i)
    items = [(t, wa_link(p['phone'], f(p['name']))) for t, f in HAZIR]
    if REVIEW_URL and not _gizemin(): items.append(('Google yorum isteği', wa_link(p['phone'], review_text(p['name']))))
    return page("""<div class=c><b>{{p.name}}</b> <small>{{p.phone or 'telefon yok'}}</small><br><small>Mesajın altına sizin adınız yazılır. Gönder'e siz basarsınız.</small></div>
{% for t, l in items %}<div class=c><a class="b g" target=_blank rel=noopener href="{{l}}" style="display:block;text-align:center;padding:12px">{{t}}</a></div>{% endfor %}
<div class=c><a class="b x" href="/panel/hasta/{{p.id}}">Hasta kartı</a></div>""", p=p, items=items)

@app.route('/panel/yazildi/<int:i>', methods=['POST'])
@login_required
def yazildi(i):
    db().execute('UPDATE appts SET missed=? WHERE id=?', (now(), i)); db().commit(); log('gelmeyene mesaj yazildi', i); return redirect('/panel/hatirlat')
@app.route('/panel/gonderildi/<int:i>', methods=['POST'])
@login_required
def gonderildi(i):
    db().execute('UPDATE appts SET reminded=? WHERE id=?' + own(), (now(), i)); db().commit()
    log('hatirlatma elle gonderildi', i); return redirect('/panel/hatirlat')

@app.route('/panel/ara')
@login_required
def ara():
    rows = db().execute("SELECT a.*,p.name,p.phone FROM appts a JOIN patients p ON p.id=a.patient_id WHERE a.followup IS NOT NULL AND a.followup<=? AND a.status!='iptal' "
                        + vis() + " ORDER BY a.followup", (dt.date.today().isoformat(),)).fetchall()
    rows = [mesaj_sahibi(r['viewers']) or dict(r, wa=wa_link(r['phone'], followup_text(r['name']))) for r in rows]
    return page("""<div class=c><b>Aranacak / kontrol zamanı gelenler</b></div>{% for a in rows %}<div class=c style="border-left:8px solid #e0a800"><div class=row><span><b>{{a.name}}</b> <small>{{a.phone or 'telefon yok'}}</small><br><small>Kontrol tarihi: {{a.followup}}{% if a.note %} · {{a.note}}{% endif %}</small></span>
{% if a.phone %}<a class="b g" href="tel:{{a.phone}}">Ara</a>{% endif %}<a class="b g" target=_blank rel=noopener href="{{a.wa}}">WhatsApp</a><a class="b x" href="/panel/yeni?pid={{a.patient_id}}&kontrol=1">Kontrol randevusu ver</a>
<form method=post action=/panel/arandi/{{a.id}}><input type=hidden name=t value={{csrf()}}><button class=x>Arandı</button></form></div></div>{% else %}<div class=c>Aranacak kimse yok.</div>{% endfor %}""", rows=rows)
@app.route('/panel/arandi/<int:i>', methods=['POST'])
@login_required
def arandi(i):
    db().execute('UPDATE appts SET followup=NULL WHERE id=?' + own(), (i,)); db().commit()
    log('arandi', i); return redirect('/panel/ara')

def _csv_cell(v):
    v = '' if v is None else str(v)
    return "'" + v if v and v[0] in '=+-@' else v

@app.route('/panel/indir')
@login_required
def indir():
    if session.get('role') != 'yonetici' and session.get('u') != 'didem': abort(403)
    import io, csv
    tur = request.args.get('tur', 'randevu')
    o = io.StringIO(); w = csv.writer(o, delimiter=';')
    if tur == 'kayit':
        w.writerow(['Zaman', 'Kim', 'Ne yapti'])
        for r in db().execute('SELECT at,who,what FROM log ORDER BY id DESC').fetchall(): w.writerow([_csv_cell(x) for x in r])
        ad = 'kayit'
    else:
        rows = db().execute("""SELECT p.id, p.name, p.phone, p.consent, p.created, a.at, a.status, a.followup, a.note, a.viewers, a.reminded, a.missed, p.kaynak, p.kaynak_not
          FROM patients p LEFT JOIN appts a ON a.patient_id=p.id ORDER BY p.name, a.at DESC""").fetchall()
        w.writerow(['Hasta no', 'Hasta', 'Telefon', 'Hatirlatma onayi', 'Hasta eklendi', 'Randevu', 'Durum', 'Takip tarihi', 'Not', 'Randevuyu ekleyen', 'Hatirlatma yapildi', 'Gelmeyene yazildi', 'Bizi nereden buldu', 'Nereden buldu aciklama'])
        for r in rows: w.writerow([_csv_cell('evet' if r[k] else 'hayir') if k == 'consent' else _csv_cell(r[k]) for k in r.keys()])
        w.writerow([]); w.writerow(['KASA DEFTERI'])
        _kasa_csv(w)
        ad = 'tum-kayitlar'
    log('csv indirdi: ' + tur)
    return Response('\ufeff' + o.getvalue(), mimetype='text/csv; charset=utf-8',
        headers={'Content-Disposition': 'attachment; filename=%s-%s.csv' % (ad, dt.date.today().isoformat())})

@app.route('/panel/kayit')
@login_required
def kayit():
    rows = db().execute('SELECT * FROM log ORDER BY id DESC LIMIT 150').fetchall()
    return page("<div class=c><b>Son işlemler (herkes görür)</b><table>{% for r in rows %}<tr><td>{{r.at}}</td><td>{{r.who}}</td><td>{{r.what}}</td></tr>{% endfor %}</table></div>", rows=rows)

# ---- KASA: her podologun geliri ve gideri ayri tutulur, ikisi de ikisini gorur
KASA_KIM = (('didem', 'Didem'), ('gizem', 'Gizem'))
YONTEM = (('nakit', 'Nakit'), ('kart', 'Kart'), ('havale', 'Havale'))
KATEGORI = ('Kira', 'Aidat', 'Malzeme', 'Fatura', 'Vergi / muhasebe', 'Maaş', 'Diğer')

def _kurus(t):
    """'1.500,50' / '1500,5' / '1.500' / '1500' -> kurus; gecersizse None"""
    import re
    s = (t or '').replace('TL', '').replace('₺', '').replace(' ', '').strip()
    if ',' in s: s = s.replace('.', '').replace(',', '.')
    elif re.fullmatch(r'[0-9]{1,3}([.][0-9]{3})+', s): s = s.replace('.', '')
    if not re.fullmatch(r'[0-9]{1,8}([.][0-9]{1,2})?', s): return None
    k = int(round(float(s) * 100))
    return k if k > 0 else None

def tl(k):
    s = '{:,.2f}'.format(abs(k) / 100).replace(',', '_').replace('.', ',').replace('_', '.')
    return ('-' if k < 0 else '') + (s[:-3] if s.endswith(',00') else s) + ' TL'
app.jinja_env.globals['tl'] = tl

def _pay(r, kim):
    """Kaydin bu podologa dusen tutari; 'ortak' gider yari yariya (kurus artani Didem'e)."""
    if r['sahip'] == kim: return r['tutar']
    if r['sahip'] == 'ortak': return r['tutar'] - r['tutar'] // 2 if kim == 'didem' else r['tutar'] // 2
    return 0

KASA_AY = ('Ocak', 'Şubat', 'Mart', 'Nisan', 'Mayıs', 'Haziran', 'Temmuz', 'Ağustos', 'Eylül', 'Ekim', 'Kasım', 'Aralık')

def _donem(tip, gun):
    if tip == 'yil':
        a, b = dt.date(gun.year, 1, 1), dt.date(gun.year, 12, 31)
        return a, b, dt.date(gun.year - 1, 1, 1), dt.date(gun.year + 1, 1, 1), str(gun.year)
    if tip == 'gun': return gun, gun, gun - dt.timedelta(days=1), gun + dt.timedelta(days=1), gun.strftime('%d.%m.%Y')
    if tip == 'hafta':
        a = gun - dt.timedelta(days=gun.weekday()); b = a + dt.timedelta(days=6)
        return a, b, a - dt.timedelta(days=7), a + dt.timedelta(days=7), '%s - %s' % (a.strftime('%d.%m'), b.strftime('%d.%m.%Y'))
    a = gun.replace(day=1); s = (a + dt.timedelta(days=32)).replace(day=1); b = s - dt.timedelta(days=1)
    return a, b, (a - dt.timedelta(days=1)).replace(day=1), s, '%s %d' % (KASA_AY[a.month - 1], a.year)

_KASA_SEC = 'SELECT k.*, p.name hasta FROM kasa k LEFT JOIN patients p ON p.id=k.patient_id '

@app.route('/panel/kasa')
@login_required
def kasa():
    tip = request.args.get('tip', 'gun')
    if tip not in ('gun', 'hafta', 'ay', 'yil'): tip = 'gun'
    try: gun = dt.date.fromisoformat(request.args.get('t', ''))
    except ValueError: gun = dt.date.today()
    kimf = request.args.get('kim', '')
    if kimf not in ('didem', 'gizem'): kimf = ''
    a, b, once, sonra, baslik = _donem(tip, gun)
    rows = db().execute(_KASA_SEC + "WHERE k.tarih BETWEEN ? AND ? AND k.durum='odendi' ORDER BY k.tarih DESC, k.id DESC", (a.isoformat(), b.isoformat())).fetchall()
    bekleyen = db().execute(_KASA_SEC + "WHERE k.durum='bekliyor' AND k.iptal IS NULL ORDER BY k.tarih, k.id").fetchall()
    ozet = []
    for kim, ad in KASA_KIM:
        canli = [r for r in rows if not r['iptal']]
        gelir = sum(_pay(r, kim) for r in canli if r['tur'] == 'gelir')
        gider = sum(_pay(r, kim) for r in canli if r['tur'] == 'gider')
        yont = [(e, sum(_pay(r, kim) for r in canli if r['tur'] == 'gelir' and r['yontem'] == y)) for y, e in YONTEM]
        ozet.append(dict(kim=kim, ad=ad, gelir=gelir, gider=gider, kalan=gelir - gider, yont=yont,
                         alacak=sum(_pay(r, kim) for r in bekleyen if r['tur'] == 'gelir'),
                         borc=sum(_pay(r, kim) for r in bekleyen if r['tur'] == 'gider')))
    if kimf:
        rows = [r for r in rows if r['sahip'] in (kimf, 'ortak')]
        bekleyen = [r for r in bekleyen if r['sahip'] in (kimf, 'ortak')]
    kisiler = [(k, a_) for k, a_ in KASA_KIM if not kimf or k == kimf]
    aylar = []
    if tip == 'yil':
        for no, ad_ in enumerate(KASA_AY, 1):
            ayin = [r for r in rows if not r['iptal'] and int(r['tarih'][5:7]) == no]
            h = []
            for k, _a in kisiler:
                gl = sum(_pay(r, k) for r in ayin if r['tur'] == 'gelir'); gd = sum(_pay(r, k) for r in ayin if r['tur'] == 'gider')
                h.append(dict(kim=k, gelir=gl, gider=gd, kalan=gl - gd, bos=not (gl or gd)))
            aylar.append(dict(ad=ad_, t='%d-%02d-01' % (gun.year, no), h=h))
    yillar = []
    if tip == 'yil':
        hepsi = db().execute("SELECT * FROM kasa WHERE durum='odendi' AND iptal IS NULL").fetchall()
        for y in sorted({r['tarih'][:4] for r in hepsi} | {str(dt.date.today().year)}, reverse=True):
            yilin = [r for r in hepsi if r['tarih'][:4] == y]
            h = []
            for k, _a in kisiler:
                gl = sum(_pay(r, k) for r in yilin if r['tur'] == 'gelir'); gd = sum(_pay(r, k) for r in yilin if r['tur'] == 'gider')
                h.append(dict(kim=k, gelir=gl, gider=gd, kalan=gl - gd, bos=not (gl or gd)))
            yillar.append(dict(ad=y, t=y + '-01-01', h=h))
    def sutunlar(liste): return [(k, [r for r in liste if r['sahip'] in (k, 'ortak')]) for k, _a in kisiler]
    gunler = [] if tip == 'yil' else [(t, sutunlar([r for r in rows if r['tarih'] == t])) for t in sorted({r['tarih'] for r in rows}, reverse=True)]
    u = (session.get('u') or '').lower()
    def iptal_edebilir(r): return session.get('role') == 'yonetici' or u in (r['sahip'], (r['who'] or '').lower())
    return page("""<style>.ks{display:flex;justify-content:space-between;gap:8px;padding:3px 0}.kr{display:flex;gap:10px;justify-content:space-between;padding:9px 0;border-bottom:1px solid #eee}.kr>div:first-child{min-width:0;overflow-wrap:anywhere}.sil{opacity:.55;text-decoration:line-through}.iki{display:grid;grid-template-columns:repeat({{kisiler|length}},minmax(0,1fr));gap:8px;align-items:start}.iki>div{min-width:0}.kh{padding:8px 0;border-bottom:1px solid #eee;overflow-wrap:anywhere}.gn{background:#e8f3ed;color:#2b4a3f;font-weight:bold;padding:4px 10px;border-radius:6px;margin-top:10px}.kk{display:flex;gap:6px;flex-wrap:wrap}.kk .b,.kk button{flex:1;padding:8px}</style>
<div class=c><div class=kk>{% for k,l in [('gun','Gün'),('hafta','Hafta'),('ay','Ay'),('yil','Yıl')] %}<a class="b {{'g' if tip==k else 'x'}}" href="?tip={{k}}&t={{gun}}&kim={{kimf}}">{{l}}</a>{% endfor %}</div>
<div class=kk style="margin-top:8px;align-items:center"><a class="b x" style="flex:0 0 52px" href="?tip={{tip}}&t={{once}}&kim={{kimf}}">&larr;</a><b style="flex:1;text-align:center">{{baslik}}</b><a class="b x" style="flex:0 0 52px" href="?tip={{tip}}&t={{sonra}}&kim={{kimf}}">&rarr;</a></div>
<div class=kk style=margin-top:8px><a class="b g" href="/panel/kasa/yeni?tur=gelir">+ Ödeme al</a><a class="b d" href="/panel/kasa/yeni?tur=gider">+ Gider</a></div></div>
<div class=iki style="grid-template-columns:repeat(2,minmax(0,1fr))">{% for o in ozet %}<div class=c style="border-top:6px solid {{renk(o.kim)}};padding:10px"><b>{{o.ad}}</b>
<div class=ks><span>Gelir</span><b style="color:#1e7d36">{{tl(o.gelir)}}</b></div><div class=ks><span>Gider</span><b style="color:#b3261e">{{tl(o.gider)}}</b></div>
<div class=ks style="border-top:1px solid #eee"><span>Kalan</span><b style="font-size:17px;white-space:nowrap">{{tl(o.kalan)}}</b></div>
<small>{% for e,v in o.yont %}{{e}} {{tl(v)}}{% if not loop.last %} · {% endif %}{% endfor %}{% if o.alacak %}<br>Bekleyen alacak: <b>{{tl(o.alacak)}}</b>{% endif %}{% if o.borc %}<br>Ödenecek gider: <b>{{tl(o.borc)}}</b>{% endif %}</small></div>{% endfor %}</div>
<div class=c><div class=kk>{% for k,l in [('','İkisi'),('didem','Didem'),('gizem','Gizem')] %}<a class="b {{'g' if kimf==k else 'x'}}" href="?tip={{tip}}&t={{gun}}&kim={{k}}">{{l}}</a>{% endfor %}</div></div>
{% macro satir(r, k, bek) %}<div class=kh><div class="{{'sil' if r.iptal else ''}}"><b style="font-size:17px;color:{{'#1e7d36' if r.tur=='gelir' else '#b3261e'}}">{{'+' if r.tur=='gelir' else '-'}}{{tl(pay(r, k))}}</b><br>
<b>{{r.hasta or r.kategori or ('Ödeme' if r.tur=='gelir' else 'Gider')}}</b><br>{% if r.aciklama %}{{r.aciklama}}<br>{% endif %}
<small>{% if r.sahip=='ortak' %}Ortak {{tl(r.tutar)}} yarısı · {% endif %}{% if bek %}{{r.tarih[8:]}}.{{r.tarih[5:7]}} · {% endif %}{{dict(yontem).get(r.yontem, 'yöntem yok')}} · giren: {{r.who}} {{r.created[11:]}}{% if r.iptal %} · iptal: {{r.iptal_who}}{% endif %}</small></div>
{% if bek %}<form method=post action=/panel/kasa/{{r.id}}/odendi><input type=hidden name=t value={{csrf()}}><select name=yontem required style="min-height:34px;padding:4px;margin:4px 0"><option value="">Nasıl?</option>{% for y,e in yontem %}<option value={{y}}>{{e}}</option>{% endfor %}</select><button class=g style="min-height:34px;padding:4px 10px;font-size:14px">Ödendi</button></form>{% endif %}
{% if not r.iptal and iptal_edebilir(r) %}<form method=post action=/panel/kasa/{{r.id}}/iptal onsubmit="return confirm('Bu kayıt iptal edilsin mi?')"><input type=hidden name=t value={{csrf()}}><button class=x style="min-height:30px;padding:2px 10px;font-size:13px;margin-top:4px">İptal et</button></form>{% endif %}</div>{% endmacro %}
{% macro baslik_satiri() %}<div class=iki>{% for k,ad in kisiler %}<div style="text-align:center;font-weight:bold;color:#fff;background:{{renk(k)}};border-radius:6px;padding:4px">{{ad}}</div>{% endfor %}</div>{% endmacro %}
{% macro sutun(cols, bek) %}<div class=iki>{% for k,l in cols %}<div>{% for r in l %}{{ satir(r, k, bek) }}{% else %}<div class=kh style="color:#aaa;text-align:center">–</div>{% endfor %}</div>{% endfor %}</div>{% endmacro %}
{% if bekleyen %}<div class=c><b>Bekleyenler</b>{{ baslik_satiri() }}{{ sutun(sutunlar(bekleyen), True) }}</div>{% endif %}
{% macro tablo(satirlar, gorunum) %}{% for m in satirlar %}<a href="?tip={{gorunum}}&t={{m.t}}&kim={{kimf}}" style="display:block;color:#222;text-decoration:none"><div class=gn>{{m.ad}}</div><div class=iki>{% for h in m.h %}<div style="padding:4px 2px;text-align:center">{% if h.bos %}<span style=color:#aaa>–</span>{% else %}<small style=color:#1e7d36>Gelir {{tl(h.gelir)}}</small><br><small style=color:#b3261e>Gider {{tl(h.gider)}}</small><br><b>{{tl(h.kalan)}}</b>{% endif %}</div>{% endfor %}</div></a>{% endfor %}{% endmacro %}
{% if tip=='yil' %}<div class=c><b>Yıl yıl</b><br><small>Yıla dokununca ayları açılır.</small>{{ baslik_satiri() }}{{ tablo(yillar, 'yil') }}</div>
<div class=c><b>Ay ay {{baslik}}</b><br><small>Aya dokununca hareketleri açılır.</small>{{ baslik_satiri() }}{{ tablo(aylar, 'ay') }}</div>
{% else %}<div class=c><b>Hareketler</b>{% if gunler %}{{ baslik_satiri() }}{% for t,cols in gunler %}<div class=gn>{{t[8:]}} {{aylar_ad[t[5:7]|int - 1]}}</div>{{ sutun(cols, False) }}{% endfor %}{% else %}<div><small>Bu dönemde kayıt yok.</small></div>{% endif %}</div>{% endif %}
{% if session.role=='yonetici' or session.u=='didem' %}<div class=c><a class="b x" href="/panel/kasa/indir?tip={{tip}}&t={{gun}}">Excel (CSV): bu dönem</a> <a class="b x" href=/panel/indir>Tüm kayıtlar + kasa</a></div>{% endif %}
<div class=c><small>İç takip içindir; makbuz veya fatura yerine geçmez. Kayıt silinmez, iptal edilir. "Ortak" gider iki kişiye yarı yarıya yazılır.</small></div>""",
        tip=tip, gun=gun.isoformat(), once=once.isoformat(), sonra=sonra.isoformat(), baslik=baslik, kimf=kimf, ozet=ozet, rows=rows, bekleyen=bekleyen, yontem=YONTEM, dict=dict, iptal_edebilir=iptal_edebilir,
        kisiler=kisiler, aylar=aylar, yillar=yillar, gunler=gunler, sutunlar=sutunlar, pay=_pay, aylar_ad=KASA_AY)

def odeme_gelisi(pid, tarih, sahip):
    """Hastadan odeme alinan gun: randevusu 'geldi' olur, randevusu yoksa takvime 'geldi' olarak eklenir."""
    d = db()
    if tarih > dt.date.today().isoformat(): return
    rows = d.execute("SELECT id,status,viewers FROM appts WHERE patient_id=? AND substr(at,1,10)=? AND status!='iptal' ORDER BY at", (pid, tarih)).fetchall()
    if any(r['status'] == 'geldi' for r in rows): return
    if rows:
        kim = lambda r: (r['viewers'] or '').split(',')[0].strip().lower()
        if kisitli(): rows = [r for r in rows if kim(r) == kisitli()]
        if not rows: return
        r = sorted(rows, key=lambda r: (r['status'] != 'planlandi', kim(r) != sahip))[0]
        i = r['id']
        d.execute("UPDATE appts SET prev=status, prev_at=?, status='geldi' WHERE id=?", (now(), i))
    else:
        saat = dt.datetime.now().strftime('%H:%M') if tarih == dt.date.today().isoformat() else '12:00'
        i = d.execute("INSERT INTO appts(patient_id,at,status,viewers,note,created,sure) VALUES(?,?,'geldi',?,?,?,'30')",
                      (pid, '%sT%s' % (tarih, saat), _sahip(d, sahip, session['u']), 'randevusuz geliş', now())).lastrowid
    dokun(i); d.commit(); log('durum: geldi (ödeme alındı)', i)

@app.route('/panel/kasa/yeni', methods=['GET', 'POST'])
@login_required
def kasa_yeni():
    f = request.form if request.method == 'POST' else request.args
    tur = 'gider' if f.get('tur') == 'gider' else 'gelir'
    pid = f.get('pid', '')
    p = db().execute('SELECT * FROM patients WHERE id=?', (pid,)).fetchone() if pid.isdigit() else None
    u = (session.get('u') or '').lower()
    sahip = f.get('sahip') or (u if u in ('didem', 'gizem') else '')
    if p and not f.get('sahip'):
        r = db().execute("SELECT viewers FROM appts WHERE patient_id=? ORDER BY at DESC LIMIT 1", (p['id'],)).fetchone()
        v = (r['viewers'] or '').split(',')[0].strip().lower() if r else ''
        if v in ('didem', 'gizem'): sahip = v
    err = ''
    if request.method == 'POST':
        tutar = _kurus(f.get('tutar')); kalan_t = (f.get('kalan') or '').strip(); kalan = _kurus(kalan_t) if kalan_t not in ('', '0') else None
        yontem = f.get('yontem', ''); bekliyor = f.get('durum') == 'bekliyor'
        try: tarih = dt.date.fromisoformat(f.get('tarih', '')).isoformat()
        except ValueError: tarih = ''
        izinli = ('didem', 'gizem') + (('ortak',) if tur == 'gider' else ())
        if not tutar: err = 'Tutarı yazın (örnek: 1500 ya da 1.500,50).'
        elif kalan_t not in ('', '0') and not kalan: err = 'Kalan borç tutarı anlaşılamadı.'
        elif sahip not in izinli: err = 'Kimin kasası olduğunu seçin.'
        elif not bekliyor and yontem not in dict(YONTEM): err = 'Ödeme şeklini seçin: nakit, kart ya da havale.'
        elif not tarih: err = 'Tarihi seçin.'
        elif tur == 'gider' and f.get('kategori') not in KATEGORI: err = 'Giderin ne olduğunu seçin (kira, malzeme...).'
        else:
            kategori = f.get('kategori') if tur == 'gider' and f.get('kategori') in KATEGORI else None
            aciklama = f.get('aciklama', '').strip()[:300]
            def ekle(t, durum, y):
                db().execute('INSERT INTO kasa(tur,sahip,tutar,yontem,durum,patient_id,kategori,aciklama,tarih,who,created) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                             (tur, sahip, t, y, durum, p['id'] if p and tur == 'gelir' else None, kategori, aciklama, tarih, session['u'], now()))
            ekle(tutar, 'bekliyor' if bekliyor else 'odendi', None if bekliyor else yontem)
            if kalan and tur == 'gelir' and not bekliyor: ekle(kalan, 'bekliyor', None)
            db().commit()
            if p and tur == 'gelir' and f.get('geldi'): odeme_gelisi(p['id'], tarih, sahip)
            # islem gecmisine hasta adi yazilmaz: tutar bilgisi yalniz kasada durur
            log('kasa: %s eklendi (%s, %s)' % (tur, sahip, tl(tutar)))
            return redirect('/panel/kasa?tip=gun&t=' + tarih)
    hastalar = []
    if not p and tur == 'gelir':
        rows = db().execute("""SELECT p.id, p.name, p.phone, (SELECT viewers FROM appts a WHERE a.patient_id=p.id ORDER BY at DESC LIMIT 1) v FROM patients p""").fetchall()
        for r in sorted(rows, key=lambda r: _trsira(r['name'])):
            v = (r['v'] or '').split(',')[0].strip().lower()
            hastalar.append([r['id'], r['name'], r['phone'] or '', v if v in ('didem', 'gizem') else ''])
    return page("""<form method=post class=c><input type=hidden name=t value={{csrf()}}><input type=hidden name=tur value={{tur}}>
<b style=font-size:19px>{{'Ödeme al' if tur=='gelir' else 'Gider ekle'}}</b>{% if err %}<p style=color:#b3261e>{{err}}</p>{% endif %}
{% if p %}<p><b>{{p.name}}</b><input type=hidden name=pid value={{p.id}}> <a href=/panel/kasa/yeni style=margin-left:8px>Başka hasta</a></p>{% elif tur=='gelir' %}<input type=hidden name=pid id=kpid>
<div style=margin-top:10px><input id=khara placeholder="Hasta ara: ad veya telefon" autocomplete=off><div id=ksonuc></div><div id=ksecili></div><button type=button class=x id=kbos style=margin-top:6px>Hasta seçmeden devam</button></div>
<script type="application/json" id=kveri>{{ hastalar|tojson }}</script>{% endif %}
<fieldset id=kodeme {{'data-acik=1'|safe if gonderildi else ''}} style="border:0;padding:0;margin:0;min-width:0">
<p>Kimin kasası<select name=sahip required><option value="">Seçin</option>{% for k,l in kim %}<option value={{k}} {{'selected' if sahip==k else ''}}>{{l}}</option>{% endfor %}{% if tur=='gider' %}<option value=ortak {{'selected' if sahip=='ortak' else ''}}>Ortak (yarı yarıya)</option>{% endif %}</select>
<p>Tutar (TL)<input name=tutar inputmode=decimal value="{{v.get('tutar','')}}" required>
{% if tur=='gider' %}<p>Ne gideri?<select name=kategori required><option value="">Seçin</option>{% for k in kategori %}<option {{'selected' if v.get('kategori')==k else ''}}>{{k}}</option>{% endfor %}</select>{% endif %}
<p>Açıklama<textarea name=aciklama maxlength=300 rows=2 placeholder="{{'Ne için alındı, not' if tur=='gelir' else 'Örnek: Ocak kirası, eldiven alımı'}}">{{v.get('aciklama','')}}</textarea>
{% if tur=='gelir' %}<small>Sağlık bilgisi yazmayın.</small>{% endif %}
<p>Ödeme şekli<select name=yontem><option value="">Seçin</option>{% for y,e in yontem %}<option value={{y}} {{'selected' if v.get('yontem')==y else ''}}>{{e}}</option>{% endfor %}</select>
<p>Durum<select name=durum><option value=odendi>Ödendi</option><option value=bekliyor {{'selected' if v.get('durum')=='bekliyor' else ''}}>Bekliyor</option></select>
{% if tur=='gelir' %}<p>Kalan borç (kısmi ödemede)<input name=kalan inputmode=decimal value="{{v.get('kalan','')}}">{% endif %}
<p>Tarih<input type=date name=tarih value="{{v.get('tarih') or bugun}}" required>
{% if tur=='gelir' %}<p><label><input type=checkbox name=geldi value=1 {{'checked' if not gonderildi or v.get('geldi') else ''}} style="width:auto;margin-right:8px">Hasta geldi (takvime ve istatistiğe işlensin)</label><br><small>Eski borç ödemesiyse işareti kaldırın.</small>{% endif %}
<div class=row style=margin-top:8px><button class=g>Kaydet</button></div></fieldset><p><a class="b x" href=/panel/kasa>Vazgeç</a></p></form>""",
        tur=tur, p=p, hastalar=hastalar, sahip=sahip, err=err, v=f, kim=KASA_KIM, yontem=YONTEM, kategori=KATEGORI, bugun=dt.date.today().isoformat(), gonderildi=request.method == 'POST')

@app.route('/panel/kasa/<int:i>/<islem>', methods=['POST'])
@login_required
def kasa_islem(i, islem):
    r = db().execute('SELECT * FROM kasa WHERE id=? AND iptal IS NULL', (i,)).fetchone() or abort(404)
    u = (session.get('u') or '').lower()
    if islem == 'odendi':
        y = request.form.get('yontem', '')
        if y not in dict(YONTEM) or r['durum'] != 'bekliyor': abort(400)
        db().execute("UPDATE kasa SET durum='odendi', yontem=?, tarih=?, odeyen_who=? WHERE id=?", (y, dt.date.today().isoformat(), session['u'], i))
    elif islem == 'iptal':
        if session.get('role') != 'yonetici' and u not in (r['sahip'], (r['who'] or '').lower()): abort(403)
        db().execute('UPDATE kasa SET iptal=?, iptal_who=? WHERE id=?', (now(), session['u'], i))
    else: abort(404)
    db().commit(); log('kasa: kayit %d %s (%s, %s)' % (i, islem, r['sahip'], tl(r['tutar'])))
    return redirect('/panel/kasa')

def _kasa_csv(w, kosul='', deger=()):
    """Kasa satirlari, altinda kisiye gore toplam (iptaller toplama girmez)."""
    para = lambda k: ('%.2f' % (k / 100)).replace('.', ',')
    rows = db().execute(_KASA_SEC + kosul + 'ORDER BY k.tarih, k.id', deger).fetchall()
    w.writerow(['Tarih', 'Tur', 'Kimin', 'Tutar', 'Odeme sekli', 'Durum', 'Hasta', 'Kategori', 'Aciklama', 'Giren', 'Kayit zamani', 'Iptal'])
    for r in rows:
        w.writerow([_csv_cell(x) for x in (r['tarih'], r['tur'], r['sahip'])] + [para(r['tutar'])]
                   + [_csv_cell(x) for x in (r['yontem'], r['durum'], r['hasta'], r['kategori'], r['aciklama'], r['who'], r['created'], r['iptal'])])
    w.writerow([]); w.writerow(['Toplam', 'Gelir', 'Gider', 'Kalan', 'Bekleyen alacak', 'Odenecek gider'])
    for kim, ad in KASA_KIM:
        t = lambda tur, durum: sum(_pay(r, kim) for r in rows if not r['iptal'] and r['tur'] == tur and r['durum'] == durum)
        gelir, gider = t('gelir', 'odendi'), t('gider', 'odendi')
        w.writerow([ad] + [para(x) for x in (gelir, gider, gelir - gider, t('gelir', 'bekliyor'), t('gider', 'bekliyor'))])

@app.route('/panel/kasa/indir')
@login_required
def kasa_indir():
    if session.get('role') != 'yonetici' and session.get('u') != 'didem': abort(403)
    import io, csv
    tip = request.args.get('tip', 'ay')
    if tip not in ('gun', 'hafta', 'ay', 'yil'): tip = 'ay'
    try: gun = dt.date.fromisoformat(request.args.get('t', ''))
    except ValueError: gun = dt.date.today()
    a, b = _donem(tip, gun)[:2]
    o = io.StringIO(); w = csv.writer(o, delimiter=';')
    _kasa_csv(w, 'WHERE k.tarih BETWEEN ? AND ? ', (a.isoformat(), b.isoformat()))
    log('csv indirdi: kasa')
    return Response('\ufeff' + o.getvalue(), mimetype='text/csv; charset=utf-8',
        headers={'Content-Disposition': 'attachment; filename=kasa-%s-%s.csv' % (a.isoformat(), b.isoformat())})

def http_get(url, params):
    import urllib.request
    with urllib.request.urlopen(url + '?' + urllib.parse.urlencode(params), timeout=20) as r: return r.read().decode()
def sms_netgsm(phone, text):
    u, pw, h = (os.environ.get(k) for k in ('NETGSM_USER', 'NETGSM_PASS', 'NETGSM_HEADER'))
    if not (u and pw and h): return None
    d = phone_wa(phone)[2:] if phone_wa(phone).startswith('90') else phone_wa(phone)
    res = http_get('https://api.netgsm.com.tr/sms/send/get', dict(usercode=u, password=pw, gsmno=d, message=text, msgheader=h, dil='TR'))
    return res.split()[0] == '00'
def talep_epostasi(name, phone, at, dil='tr', hedef=''):
    # Yeni online talep gelince kurum e-postasina haber verir (sunucudaki mevcut randevu e-posta servisi uzerinden).
    # Hata olursa panel etkilenmez; talep zaten panelde gorunur.
    import json, threading, urllib.request
    url = os.environ.get('MAILER_URL', 'http://127.0.0.1:8790/api/randevu')
    if os.environ.get('TALEP_EPOSTA', '1') == '0': return
    govde = ('Gizem Kurnaz icin ' if hedef == 'gizem' else '') + 'Yeni online randevu talebi geldi%s.\n\nAd soyad: %s\nTelefon: %s\nIstenen zaman: %s\n\nOnaylamak veya baska saat onermek icin panelde Talep ekranini acin:\n%s/panel/talepler' % ('' if dil == 'tr' else ' (hasta dili: %s - mesaji o dilde hazirlar)' % dil.upper(), name, phone, at.replace('T', ' '), SITE)
    veri = json.dumps(dict(name=name, phone=phone, lang=dil, kvkk=True, message=govde, to=hedef)).encode('utf-8')
    def gonder():
        try:
            rq = urllib.request.Request(url, data=veri, headers={'Content-Type': 'application/json', 'Origin': SITE})
            urllib.request.urlopen(rq, timeout=15).read()
        except Exception as e: print('talep e-postasi gonderilemedi:', type(e).__name__, flush=True)
    threading.Thread(target=gonder, daemon=True).start()
def telegram(text):
    t, c = os.environ.get('TG_TOKEN'), os.environ.get('TG_CHAT')
    if t and c:
        try: http_get('https://api.telegram.org/bot%s/sendMessage' % t, dict(chat_id=c, text=text))
        except Exception as e: print('telegram hata', e)
def notify():
    # Her 30 dk calisir: 26 saat icindeki randevulara onayli hastalara SMS atar; ekibe Telegram ozeti gonderir.
    with app.app_context():
        d = db(); n = dt.datetime.now()
        lo, hi = n.strftime('%Y-%m-%dT%H:%M'), (n + dt.timedelta(hours=26)).strftime('%Y-%m-%dT%H:%M')
        for a in d.execute("SELECT a.*,p.name,p.phone,p.consent FROM appts a JOIN patients p ON p.id=a.patient_id WHERE a.status='planlandi' AND a.reminded IS NULL AND a.at>? AND a.at<=?", (lo, hi)).fetchall():
            if not a['consent']: continue
            try: ok = sms_netgsm(a['phone'], reminder_text(a['name'], a['at']))
            except Exception as e: print('sms hata', e); ok = False
            if ok:
                d.execute('UPDATE appts SET reminded=? WHERE id=?', (now() + ' (otomatik SMS)', a['id'])); d.commit()
                d.execute('INSERT INTO log(at,who,what) VALUES(?,?,?)', (now(), 'otomatik', 'SMS hatirlatma: %s (%s)' % (a['name'], a['at'].replace('T', ' ')))); d.commit()
        # sabah ozeti (08:00-08:29 arasi bir kez)
        if n.hour == 8 and n.minute < 30:
            rs = d.execute("SELECT a.at,p.name FROM appts a JOIN patients p ON p.id=a.patient_id WHERE substr(a.at,1,10)=? AND a.status='planlandi' ORDER BY a.at", (n.date().isoformat(),)).fetchall()
            ar = d.execute("SELECT p.name FROM appts a JOIN patients p ON p.id=a.patient_id WHERE a.followup IS NOT NULL AND a.followup<=? AND a.status!='iptal'", (n.date().isoformat(),)).fetchall()
            telegram('Bugun %d randevu:\n%s\n\nAranacak: %d kisi' % (len(rs), '\n'.join(r['at'][11:] + ' ' + r['name'] for r in rs), len(ar)))

def cli():
    if len(sys.argv) >= 2 and sys.argv[1] == 'notify': return notify()
    if len(sys.argv) >= 2 and sys.argv[1] == 'backup':
        d = os.environ.get('PANEL_BACKUP_DIR', '/var/backups/podolog-panel'); os.makedirs(d, exist_ok=True)
        dst = os.path.join(d, 'panel-%s.db' % dt.date.today().isoformat())
        src = sqlite3.connect(DB); out = sqlite3.connect(dst); src.backup(out); out.close(); src.close()
        os.chmod(dst, 0o600)
        for f in sorted(os.listdir(d))[:-30]: os.remove(os.path.join(d, f))
        return print('yedek:', dst)
    if len(sys.argv) >= 4 and sys.argv[1] == 'renameuser':
        old, new = sys.argv[2], sys.argv[3]
        if not new.isalnum(): sys.exit('yeni ad harf/rakam olmali')
        with app.app_context():
            d = db()
            if not d.execute('SELECT 1 FROM users WHERE name=?', (old,)).fetchone(): sys.exit('kullanici yok: ' + old)
            if d.execute('SELECT 1 FROM users WHERE name=? COLLATE NOCASE', (new,)).fetchone(): sys.exit('bu ad zaten var')
            d.execute('UPDATE users SET name=? WHERE name=?', (new, old)); d.execute('UPDATE log SET who=? WHERE who=?', (new, old))
            d.execute('UPDATE appts SET viewers=? WHERE viewers=?', (new, old)); d.commit()
        return print('tamam: %s -> %s (sifre ayni kaldi)' % (old, new))
    if len(sys.argv) >= 3 and sys.argv[1] == 'deluser':
        with app.app_context(): db().execute('DELETE FROM users WHERE name=?', (sys.argv[2],)); db().commit()
        return print('silindi:', sys.argv[2])
    if len(sys.argv) >= 4 and sys.argv[1] == 'adduser':
        if sys.argv[3] not in ('yonetici', 'personel') or not sys.argv[2].isalnum(): sys.exit('rol: yonetici | personel; kullanici adi harf/rakam')
        pw = getpass.getpass('Sifre (en az 10 karakter): ')
        if len(pw) < 10 or pw != getpass.getpass('Tekrar: '): sys.exit('Sifre kisa veya eslesmiyor')
        with app.app_context():
            db().execute('INSERT OR REPLACE INTO users(name,role,pw) VALUES(?,?,?)', (sys.argv[2], sys.argv[3], generate_password_hash(pw))); db().commit()
        print('tamam')
    else:
        app.run('127.0.0.1', int(os.environ.get('PANEL_PORT', 8791)))
if __name__ == '__main__': cli()
