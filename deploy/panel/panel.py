#!/usr/bin/env python3
"""Podolog randevu ve takip paneli (2 kullanici). Veri: SQLite, sadece ad/telefon/randevu/kisa not.
Kullanim:  python3 panel.py adduser <kullanici> <yonetici|personel>   (sifreyi siz yazarsiniz)
           python3 panel.py run
"""
import os, sys, sqlite3, secrets, getpass, urllib.parse, datetime as dt
from functools import wraps
from flask import Flask, g, request, session, redirect, url_for, render_template_string, abort, Response
from werkzeug.security import generate_password_hash, check_password_hash

DB = os.environ.get('PANEL_DB', '/var/lib/podolog-panel/panel.db')
KEY = os.environ.get('PANEL_SECRET_FILE', '/var/lib/podolog-panel/secret')
CLINIC = 'Podolog E. Didem Aksoy'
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

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT UNIQUE, role TEXT, pw TEXT);
CREATE TABLE IF NOT EXISTS patients(id INTEGER PRIMARY KEY, name TEXT, phone TEXT, note TEXT, consent INTEGER DEFAULT 0, created TEXT);
CREATE TABLE IF NOT EXISTS appts(id INTEGER PRIMARY KEY, patient_id INTEGER, at TEXT, status TEXT DEFAULT 'planlandi',
  shared INTEGER DEFAULT 1, note TEXT, followup TEXT, reminded TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS log(id INTEGER PRIMARY KEY, at TEXT, who TEXT, what TEXT);
"""
def db():
    if 'db' not in g:
        os.makedirs(os.path.dirname(DB), exist_ok=True)
        g.db = sqlite3.connect(DB); g.db.row_factory = sqlite3.Row; g.db.executescript(SCHEMA)
        if 'viewers' not in [r[1] for r in g.db.execute('PRAGMA table_info(appts)')]:
            g.db.execute("ALTER TABLE appts ADD COLUMN viewers TEXT DEFAULT ''"); g.db.execute("UPDATE appts SET viewers=''"); g.db.commit()
        if 'missed' not in [r[1] for r in g.db.execute('PRAGMA table_info(appts)')]:
            g.db.execute("ALTER TABLE appts ADD COLUMN missed TEXT"); g.db.commit()
    return g.db
@app.teardown_appcontext
def _close(e):
    d = g.pop('db', None)
    if d: d.close()
def now(): return dt.datetime.now().strftime('%Y-%m-%d %H:%M')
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
    if request.method == 'POST' and request.endpoint != 'login' and (not session.get('t') or request.form.get('t') != session.get('t')): abort(400)
app.jinja_env.globals['csrf'] = csrf

def vis(): return ''  # herkes herkesin eklediklerini gorur
def own(): return ''
def phone_wa(p):
    d = ''.join(c for c in p if c.isdigit())
    if d.startswith('00'): d = d[2:]
    if d.startswith('0'): d = '90' + d[1:]
    if len(d) == 10: d = '90' + d
    return d
def wa_link(p, text): return 'https://wa.me/%s?text=%s' % (phone_wa(p), urllib.parse.quote(text))
def imza():
    from flask import has_request_context
    u = (session.get('u') or '').lower() if has_request_context() else ''
    return IMZA.get(u, CLINIC)
def reminder_text(name, at):
    d = dt.datetime.strptime(at.replace(' ', 'T')[:16], '%Y-%m-%dT%H:%M')
    return 'Merhaba %s, %s tarihinde saat %s için randevunuzu hatırlatmak isteriz. Gelemeyecekseniz lütfen haber veriniz.\n%s' % (
        name, d.strftime('%d.%m.%Y'), d.strftime('%H:%M'), imza())

BASE = """<!doctype html><html lang=tr><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<meta name=robots content="noindex,nofollow"><title>Randevu Paneli</title>
<link rel=manifest href=/panel/manifest.json><meta name=theme-color content="#2b4a3f"><link rel=apple-touch-icon href=/panel/ikon/180.png>
<meta name=apple-mobile-web-app-capable content=yes><meta name=apple-mobile-web-app-title content=Randevu>
<style>body{font:16px system-ui;margin:0;background:#f5f6f4;color:#222}header{background:#2b4a3f;color:#fff;padding:10px 16px;display:flex;gap:14px;align-items:center;flex-wrap:wrap}
header a{color:#fff;text-decoration:none}header .r{margin-left:auto}main{max-width:900px;margin:auto;padding:14px}
.c{background:#fff;border-radius:10px;padding:12px 14px;margin:10px 0;box-shadow:0 1px 3px #0002}
input,select,textarea{font:inherit;padding:8px;border:1px solid #bbb;border-radius:6px;width:100%;box-sizing:border-box;margin:3px 0 8px}
button,.b{font:inherit;background:#2b4a3f;color:#fff;border:0;border-radius:6px;padding:8px 14px;text-decoration:none;display:inline-block;cursor:pointer}
.g{background:#25a244}.x{background:#999}.d{background:#b3261e}small{color:#666}.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.row>*{flex:1 1 140px}.row .b,.row button{flex:0 0 auto}table{width:100%;border-collapse:collapse}td,th{padding:6px;border-bottom:1px solid #eee;text-align:left}</style>
<header><b>Randevu Paneli</b>{% if session.u %}<a href=/panel/>Bugün</a><a href=/panel/yeni>Yeni randevu</a><a href=/panel/takvim>Takvim</a><a href=/panel/hastalar>Hastalar</a><a href=/panel/hatirlat>Hatırlatma</a><a href=/panel/ara>Aranacaklar</a>
<a href=/panel/kayit>Kim ne yaptı</a><span class=r>{{session.u}} · <a href=/panel/sifre>Şifre</a> · <a href=/panel/cikis>Çıkış</a></span>{% endif %}</header><main>{{body|safe}}</main></html>"""
def page(tpl, **k):
    from flask import render_template_string as r
    return r(BASE, body=r(tpl, **k))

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

@app.route('/panel/')
@login_required
def home():
    today = dt.date.today().isoformat()
    sek = request.args.get('g', 'yaklasan')
    if sek not in ('yaklasan', 'gecmis', 'hepsi'): sek = 'yaklasan'
    ara_q = request.args.get('q', '').strip()[:40]
    cond = {'yaklasan': 'substr(a.at,1,10)>=?', 'gecmis': 'substr(a.at,1,10)<?', 'hepsi': '?=?'}[sek]
    prm = [today] if sek != 'hepsi' else [today, today]
    sql = "SELECT a.*,p.name,p.phone FROM appts a JOIN patients p ON p.id=a.patient_id WHERE " + cond
    if ara_q: sql += " AND (p.name LIKE ? OR p.phone LIKE ?)"; prm += ['%' + ara_q + '%'] * 2
    sql += " ORDER BY a.at " + ('ASC' if sek == 'yaklasan' else 'DESC') + " LIMIT 200"
    rows = db().execute(sql, prm).fetchall()
    rows = [dict(r, wa=wa_link(r['phone'], reminder_text(r['name'], r['at']))) for r in rows]
    n = dt.datetime.now().strftime('%Y-%m-%dT%H:%M'); lim = (dt.datetime.now() + dt.timedelta(days=2)).strftime('%Y-%m-%dT%H:%M')
    q = lambda s, a=(): db().execute(s, a).fetchone()[0]
    sayi = dict(
        hat=q("SELECT COUNT(*) FROM appts WHERE status='planlandi' AND reminded IS NULL AND at>? AND at<=?", (n, lim)),
        gel=q("SELECT COUNT(*) FROM appts WHERE status='gelmedi' AND missed IS NULL"),
        ara=q("SELECT COUNT(*) FROM appts WHERE followup IS NOT NULL AND followup<=? AND status!='iptal'", (dt.date.today().isoformat(),)))
    return page("""<div class=c><b>Bugün yapılacaklar</b><div class=row style=margin-top:6px>
<a class="b {{'g' if sayi.hat else 'x'}}" href=/panel/hatirlat>Hatırlatılacak: {{sayi.hat}}</a>
<a class="b {{'g' if sayi.gel else 'x'}}" href=/panel/hatirlat>Gelmeyene yazılacak: {{sayi.gel}}</a>
<a class="b {{'g' if sayi.ara else 'x'}}" href=/panel/ara>Aranacak / kontrol: {{sayi.ara}}</a></div></div>
<div class=c><div class=row><a class="b {{'g' if sek=='yaklasan' else 'x'}}" href="/panel/?g=yaklasan">Yaklaşan</a><a class="b {{'g' if sek=='gecmis' else 'x'}}" href="/panel/?g=gecmis">Geçmiş</a><a class="b {{'g' if sek=='hepsi' else 'x'}}" href="/panel/?g=hepsi">Hepsi</a></div>
<form class=row style=margin-top:8px><input type=hidden name=g value={{sek}}><input name=q value="{{aq}}" placeholder="Hasta adı / telefon ara"><button>Ara</button></form></div>{% for a in rows %}<div class=c><div class=row><span><b>{{a.at.replace('T',' ')}}</b><br>{{a.name}} <small>{{a.phone}}</small>
<br><small>{{a.status}}{% if a.note %} · {{a.note}}{% endif %}{% if a.viewers %} · ekleyen: {{a.viewers}}{% endif %}</small>
<br><a class="b g" target=_blank rel=noopener href="{{a.wa}}">WhatsApp</a> <a class="b x" href="tel:{{a.phone}}">Ara</a> <a class="b x" href="/panel/duzenle/{{a.id}}">Düzenle</a></span>
<form method=post action=/panel/durum/{{a.id}} class=row style=flex:0><input type=hidden name=t value={{csrf()}}>
<button name=s value=geldi class=g>Geldi</button><button name=s value=gelmedi class=d>Gelmedi</button><button name=s value=iptal class=x>İptal</button></form></div></div>{% else %}<div class=c>Bu görünümde randevu yok.</div>{% endfor %}
<div class=c><b>Son işlemler</b> <small><a href=/panel/kayit>(tümü)</a></small><table>{% for r in son %}<tr><td><small>{{r.at}}</small></td><td>{{r.who}}</td><td>{{r.what}}</td></tr>{% endfor %}</table></div>""", rows=rows, sayi=sayi, sek=sek, aq=ara_q,
        son=db().execute('SELECT * FROM log WHERE what NOT LIKE ? ORDER BY id DESC LIMIT 6', ('giris%',)).fetchall())


def _active_conflicts(rows):
    """Ayni anda (29 dk icinde) iki aktif randevusu olan randevu id'leri."""
    pts = []
    for r in rows:
        if r['status'] in ('iptal', 'gelmedi'): continue
        try: pts.append((r['id'], dt.datetime.strptime(r['at'].replace(' ', 'T')[:16], '%Y-%m-%dT%H:%M')))
        except ValueError: pass
    bad = set()
    for i, (a, ta) in enumerate(pts):
        for b, tb in pts[i + 1:]:
            if abs((ta - tb).total_seconds()) < 30 * 60: bad.update((a, b))
    return bad

SLOT0, SLOT1 = 9, 19  # takvim gun gorunumu saat araligi

@app.route('/panel/takvim')
@login_required
def takvim():
    import calendar
    today = dt.date.today()
    gun = request.args.get('gun')
    if gun:
        try: d0 = dt.date.fromisoformat(gun)
        except ValueError: abort(400)
        rows = db().execute("SELECT a.id,a.at,a.status,a.note,a.viewers,p.name,p.phone FROM appts a JOIN patients p ON p.id=a.patient_id WHERE substr(a.at,1,10)=? ORDER BY a.at", (d0.isoformat(),)).fetchall()
        bad = _active_conflicts(rows); slots = []
        for h in range(SLOT0, SLOT1):
            for m in (0, 30):
                lab = '%02d:%02d' % (h, m); nxt = '%02d:%02d' % ((h, m + 30) if m == 0 else (h + 1, 0))
                items = [r for r in rows if lab <= r['at'].replace(' ', 'T')[11:16] < nxt]
                slots.append((lab, items))
        inside = {r['id'] for _, it in slots for r in it}
        diger = [r for r in rows if r['id'] not in inside]
        return page("""<div class=c><div class=row><a class="b x" href="/panel/takvim?gun={{(d0-td(1)).isoformat()}}">&larr; Önceki</a><b style=text-align:center>{{d0.strftime('%d.%m.%Y')}} · {{gunad[d0.weekday()]}}</b><a class="b x" href="/panel/takvim?gun={{(d0+td(1)).isoformat()}}">Sonraki &rarr;</a></div>
<div class=row style=margin-top:8px><a class="b x" href="/panel/takvim?ay={{d0.strftime('%Y-%m')}}">Aylık görünüm</a><a class="b g" href="/panel/yeni?at={{d0.isoformat()}}T10:00">+ Randevu ekle</a></div></div>
{% if bad %}<div class=c style="background:#fdecea;color:#b3261e"><b>Dikkat:</b> kırmızı işaretli randevular birbirine 30 dakikadan yakın.</div>{% endif %}
<div class=c><table>{% for lab, it in slots %}<tr><td style=width:56px><b>{{lab}}</b></td><td>{% for r in it %}<div style="padding:4px 6px;margin:2px 0;border-radius:6px;background:{% if r.id in bad %}#fdecea{% elif r.status in ('iptal','gelmedi') %}#eee{% else %}#e8f3ed{% endif %}"><a href=/panel/duzenle/{{r.id}}><b>{{r.name}}</b></a> <small>{{r.at.replace('T',' ')[11:16]}}{% if r.status!='planlandi' %} · {{r.status}}{% endif %}{% if r.viewers %} · ekleyen: {{r.viewers}}{% endif %}</small></div>{% else %}<a href="/panel/yeni?at={{d0.isoformat()}}T{{lab}}" style="color:#25a244;text-decoration:none">+ boş</a>{% endfor %}</td></tr>{% endfor %}</table></div>
{% if diger %}<div class=c><b>Mesai dışı saatler</b>{% for r in diger %}<div style="padding:4px 6px;margin:2px 0;border-radius:6px;background:{% if r.id in bad %}#fdecea{% else %}#e8f3ed{% endif %}"><a href=/panel/duzenle/{{r.id}}><b>{{r.name}}</b></a> <small>{{r.at.replace('T',' ')[11:16]}}</small></div>{% endfor %}</div>{% endif %}""",
            d0=d0, slots=slots, diger=diger, bad=bad, td=lambda n: dt.timedelta(days=n), gunad=['Pazartesi', 'Salı', 'Çarşamba', 'Perşembe', 'Cuma', 'Cumartesi', 'Pazar'])
    ay = request.args.get('ay') or today.strftime('%Y-%m')
    try: y, m = map(int, ay.split('-')); first = dt.date(y, m, 1)
    except ValueError: abort(400)
    last = dt.date(y + (m == 12), m % 12 + 1, 1)
    rows = db().execute("SELECT a.id,a.at,a.status FROM appts a WHERE substr(a.at,1,10)>=? AND substr(a.at,1,10)<? ORDER BY a.at", (first.isoformat(), last.isoformat())).fetchall()
    bygun = {}
    for r in rows: bygun.setdefault(r['at'][:10], []).append(r)
    info = {k: (sum(1 for r in v if r['status'] not in ('iptal', 'gelmedi')), bool(_active_conflicts(v))) for k, v in bygun.items()}
    weeks = calendar.Calendar(0).monthdatescalendar(y, m)
    prev = (first - dt.timedelta(days=1)).strftime('%Y-%m'); nxt = last.strftime('%Y-%m')
    ayad = ['Ocak', 'Şubat', 'Mart', 'Nisan', 'Mayıs', 'Haziran', 'Temmuz', 'Ağustos', 'Eylül', 'Ekim', 'Kasım', 'Aralık'][m - 1]
    return page("""<div class=c><div class=row><a class="b x" href="/panel/takvim?ay={{prev}}">&larr;</a><b style=text-align:center>{{ayad}} {{y}}</b><a class="b x" href="/panel/takvim?ay={{nxt}}">&rarr;</a></div></div>
<div class=c><table style=table-layout:fixed><tr>{% for n in ['Pzt','Sal','Çar','Per','Cum','Cmt','Paz'] %}<th style=text-align:center>{{n}}</th>{% endfor %}</tr>
{% for w in weeks %}<tr>{% for d in w %}{% set c = info.get(d.isoformat()) %}<td style="text-align:center;padding:0;{% if d==today %}background:#e8f3ed;{% endif %}{% if d.month!=m %}opacity:.35;{% endif %}"><a href="/panel/takvim?gun={{d.isoformat()}}" style="display:block;padding:10px 0;color:#222;text-decoration:none">{{d.day}}<br>{% if c %}<small style="{% if c[1] %}color:#b3261e;font-weight:bold{% endif %}">{{c[0]}}{% if c[1] %}!{% endif %}</small>{% else %}<small>&nbsp;</small>{% endif %}</a></td>{% endfor %}</tr>{% endfor %}</table>
<small>Sayı = o günkü randevu. Kırmızı ünlem = aynı saatte çakışan randevu var.</small></div>
<div class=c><a class="b g" href="/panel/takvim?gun={{today.isoformat()}}">Bugünün saatleri</a></div>""",
        weeks=weeks, info=info, today=today, m=m, y=y, ayad=ayad, prev=prev, nxt=nxt)

@app.route('/panel/durum/<int:i>', methods=['POST'])
@login_required
def durum(i):
    s = request.form.get('s')
    if s not in ('geldi', 'gelmedi', 'iptal', 'planlandi'): abort(400)
    db().execute('UPDATE appts SET status=? WHERE id=?' + own(), (s, i)); db().commit()
    log('durum: %s' % s, i)
    return redirect('/panel/sonraki/%d' % i if s == 'geldi' else '/panel/')

def followup_text(name):
    return 'Merhaba %s, ziyaretinizden sonra nasıl olduğunuzu sormak istedik. Kontrol için yeni bir randevu planlamak isterseniz bize yazabilirsiniz.\n%s' % (name, imza())

REVIEW_URL = os.environ.get('REVIEW_URL', '').strip()

def review_text(name):
    return 'Merhaba %s, bizi tercih ettiğiniz için teşekkür ederiz. Dilerseniz deneyiminizi şu bağlantıdan paylaşabilirsiniz: %s\n%s' % (name, REVIEW_URL, imza())

@app.route('/panel/yorum/<int:i>', methods=['POST'])
@login_required
def yorum(i):
    if not REVIEW_URL: abort(404)
    a = db().execute('SELECT a.id,p.name,p.phone FROM appts a JOIN patients p ON p.id=a.patient_id WHERE a.id=?', (i,)).fetchone() or abort(404)
    log('yorum istegi gonderildi', i)
    return redirect(wa_link(a['phone'], review_text(a['name'])))

@app.route('/panel/sonraki/<int:i>')
@login_required
def sonraki(i):
    a = db().execute('SELECT a.*,p.name,p.phone FROM appts a JOIN patients p ON p.id=a.patient_id WHERE a.id=?', (i,)).fetchone() or abort(404)
    return page("""<div class=c><b>{{a.name}}</b> geldi olarak işaretlendi.<br>Takip (kontrol) için ne zaman aransın / yazılsın?</div>
<form method=post action=/panel/takip/{{a.id}} class=c><input type=hidden name=t value={{csrf()}}>
<div class=row><button name=gun value=3>3 gün sonra</button><button name=gun value=7>1 hafta sonra</button><button name=gun value=14>2 hafta sonra</button><button name=gun value=30>1 ay sonra</button></div>
<div class=row style=margin-top:8px><span>Başka tarih<input type=date name=tarih></span><button name=gun value=ozel>Kaydet</button></div>
<div class=row style=margin-top:8px><button name=gun value=yok class=x>Takip gerekmiyor</button><a class="b g" href="/panel/yeni?pid={{a.patient_id}}">Yeni randevu ver</a></div></form>
{% if rv %}<form method=post action=/panel/yorum/{{a.id}} target=_blank class=c><input type=hidden name=t value={{csrf()}}><button class=g>Google yorum isteği gönder (WhatsApp)</button><br><small>Teşekkür mesajı; indirim veya hediye vaadi içermez.</small></form>{% endif %}""", a=a, rv=bool(REVIEW_URL))

@app.route('/panel/takip/<int:i>', methods=['POST'])
@login_required
def takip(i):
    g = request.form.get('gun', 'yok'); f = None
    if g.isdigit(): f = (dt.date.today() + dt.timedelta(days=int(g))).isoformat()
    elif g == 'ozel':
        try: f = dt.date.fromisoformat(request.form.get('tarih', '')).isoformat()
        except ValueError: abort(400)
    db().execute('UPDATE appts SET followup=? WHERE id=?', (f, i)); db().commit()
    log('takip tarihi: %s' % (f or 'yok'), i); return redirect('/panel/')

def hata(msg):
    return page("<div class=c style=color:#b3261e>{{m}}<br><br><a class='b x' href=javascript:history.back()>Geri dön</a></div>", m=msg)

def conflicts(at, exclude=0):
    try: t = dt.datetime.strptime(at.replace(' ', 'T')[:16], '%Y-%m-%dT%H:%M')
    except ValueError: return []
    lo = (t - dt.timedelta(minutes=29)).strftime('%Y-%m-%dT%H:%M'); hi = (t + dt.timedelta(minutes=29)).strftime('%Y-%m-%dT%H:%M')
    return db().execute("SELECT a.id,a.at,p.name FROM appts a JOIN patients p ON p.id=a.patient_id WHERE a.status NOT IN ('iptal','gelmedi') AND a.at>=? AND a.at<=? AND a.id!=?", (lo, hi, exclude)).fetchall()

def confirm(action, form, rows):
    return page("""<div class=c><b>Dikkat: bu saate yakın başka randevu var</b><ul>{% for r in rows %}<li>{{r.at.replace('T',' ')}} · {{r.name}}</li>{% endfor %}</ul>
<form method=post action="{{action}}"><input type=hidden name=t value={{csrf()}}>{% for k,v in form.items() if k!='t' and k!='force' %}<input type=hidden name="{{k}}" value="{{v}}">{% endfor %}<input type=hidden name=force value=1>
<div class=row><button class=d>Yine de kaydet</button><a class="b x" href=javascript:history.back()>Vazgeç</a></div></form></div>""", rows=rows, action=action, form=form)

def phone_ok(ph): return len(''.join(c for c in ph if c.isdigit())) >= 10

@app.route('/panel/yeni', methods=['GET', 'POST'])
@login_required
def yeni():
    d = db()
    if request.method == 'POST':
        f = request.form; pid = f.get('pid')
        try: dt.datetime.strptime(f.get('at', ''), '%Y-%m-%dT%H:%M')
        except ValueError: return hata('Tarih ve saat geçersiz.')
        if not pid:
            if not f.get('name', '').strip() or not phone_ok(f.get('phone', '')): return hata('Hasta adı ve geçerli bir telefon numarası (en az 10 rakam) yazın.')
            mevcut = [r for r in d.execute('SELECT id,phone FROM patients').fetchall() if phone_wa(r['phone']) == phone_wa(f['phone'])]
            if mevcut: pid = mevcut[0]['id']  # ayni telefon: ikinci kayit acilmaz
        if not f.get('force'):
            c = conflicts(f['at'])
            if c: return confirm('/panel/yeni', f, c)
        if not pid:
            pid = d.execute('INSERT INTO patients(name,phone,consent,created) VALUES(?,?,?,?)',
                            (f['name'].strip(), f['phone'].strip(), 1 if f.get('consent') else 0, now())).lastrowid
        v = [session['u']]  # ekleyen kisi
        d.execute('INSERT INTO appts(patient_id,at,viewers,note,followup,created) VALUES(?,?,?,?,?,?)',
                  (pid, f['at'], ','.join(v), f.get('note', '')[:200], f.get('followup') or None, now())); d.commit()
        log('randevu eklendi: %s %s' % (d.execute('SELECT name FROM patients WHERE id=?', (pid,)).fetchone()['name'], f['at'].replace('T', ' '))); return redirect('/panel/')
    ps = d.execute('SELECT id,name,phone FROM patients ORDER BY name').fetchall()
    return page("""<form method=post class=c><input type=hidden name=t value={{csrf()}}>
<b>Kayıtlı hasta</b><select name=pid><option value="">— yeni hasta —</option>{% for p in ps %}<option value={{p.id}}{% if request.args.pid==p.id|string %} selected{% endif %}>{{p.name}} · {{p.phone}}</option>{% endfor %}</select>
<div class=row><span>Yeni hasta adı<input name=name></span><span>Telefon<input name=phone placeholder="05xx xxx xx xx"></span></div>
<label><input type=checkbox name=consent style=width:auto> Hasta, iletişim bilgilerinin randevu hatırlatması için kullanılmasını onayladı</label>
<div class=row><span>Tarih ve saat<input type=datetime-local name=at required value="{{request.args.at or ''}}"></span><span>Kontrol / arama tarihi (isteğe bağlı)<input type=date name=followup></span></div>
Kısa not (sağlık bilgisi yazmayın)<input name=note maxlength=200>

<button>Kaydet</button></form>""", ps=ps)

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
        fu = f.get('followup') or None
        if fu:
            try: dt.date.fromisoformat(fu)
            except ValueError: return hata('Takip tarihi geçersiz.')
        if st == 'planlandi' and not f.get('force'):
            c = conflicts(at, i)
            if c: return confirm('/panel/duzenle/%d' % i, f, c)
        eski = a['at'].replace(' ', 'T')[:16]
        reminded = a['reminded'] if at == eski else None   # tarih degisince hatirlatma yeniden yapilabilir
        missed = a['missed'] if (st == 'gelmedi' and a['status'] == 'gelmedi') else None
        d.execute('UPDATE appts SET at=?,status=?,note=?,followup=?,reminded=?,missed=? WHERE id=?', (at, st, f.get('note', '')[:200], fu, reminded, missed, i)); d.commit()
        ne = []
        if at != eski: ne.append('tarih %s -> %s' % (eski.replace('T', ' '), at.replace('T', ' ')))
        if st != a['status']: ne.append('durum %s -> %s' % (a['status'], st))
        log('randevu duzenlendi: %s' % (', '.join(ne) or 'not/takip'), i)
        return redirect('/panel/hasta/%d' % a['patient_id'])
    return page("""<div class=c><b>{{a.name}}</b> <small>{{a.phone}}</small></div>
<form method=post class=c><input type=hidden name=t value={{csrf()}}>
<div class=row><span>Tarih ve saat<input type=datetime-local name=at required value="{{a.at.replace(' ','T')[:16]}}"></span>
<span>Durum<select name=status>{% for s,l in [('planlandi','Planlandı'),('geldi','Geldi'),('gelmedi','Gelmedi'),('iptal','İptal')] %}<option value={{s}}{% if a.status==s %} selected{% endif %}>{{l}}</option>{% endfor %}</select></span></div>
<div class=row><span>Takip (kontrol) tarihi<input type=date name=followup value="{{a.followup or ''}}"></span></div>
Kısa not (sağlık bilgisi yazmayın)<input name=note maxlength=200 value="{{a.note or ''}}">
<small>Tarihi değiştirirseniz hasta için hatırlatma yeniden listeye girer.</small><br><br><button>Kaydet</button></form>""", a=a)

@app.route('/panel/hastaduzenle/<int:i>', methods=['GET', 'POST'])
@login_required
def hastaduzenle(i):
    d = db(); p = d.execute('SELECT * FROM patients WHERE id=?', (i,)).fetchone() or abort(404)
    if request.method == 'POST':
        n = request.form.get('name', '').strip(); ph = request.form.get('phone', '').strip()
        if not n or not phone_ok(ph): return hata('Ad ve geçerli bir telefon numarası (en az 10 rakam) yazın.')
        if any(r['id'] != i and phone_wa(r['phone']) == phone_wa(ph) for r in d.execute('SELECT id,phone FROM patients').fetchall()):
            return hata('Bu telefon numarası başka bir hastada kayıtlı.')
        d.execute('UPDATE patients SET name=?,phone=? WHERE id=?', (n, ph, i)); d.commit()
        log('hasta bilgisi duzenlendi: %s' % n); return redirect('/panel/hasta/%d' % i)
    return page("""<form method=post class=c><input type=hidden name=t value={{csrf()}}><b>Hasta bilgisi</b>
<div class=row><span>Ad Soyad<input name=name required value="{{p.name}}"></span><span>Telefon<input name=phone required value="{{p.phone}}"></span></div><button>Kaydet</button></form>""", p=p)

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

@app.route('/panel/hastalar')
@login_required
def hastalar():
    q = '%' + request.args.get('q', '') + '%'
    rows = db().execute("""SELECT p.*,
      (SELECT COUNT(*) FROM appts a WHERE a.patient_id=p.id AND a.status='geldi') g,
      (SELECT COUNT(*) FROM appts a WHERE a.patient_id=p.id AND a.status='gelmedi') gm,
      (SELECT COUNT(*) FROM appts a WHERE a.patient_id=p.id) n
      FROM patients p WHERE p.name LIKE ? OR p.phone LIKE ? ORDER BY p.name LIMIT 200""", (q, q)).fetchall()
    return page("""<form class=c><input name=q placeholder="Ara (ad / telefon)" value="{{request.args.q}}">{% if session.role=='yonetici' or session.u=='didem' %}<a class="b x" href=/panel/indir>Excel (CSV): tüm kayıtlar</a><a class="b x" href="/panel/indir?tur=kayit">Excel: Kim ne yaptı</a>{% endif %}</form><div class=c><table><tr><th>Hasta<th>Telefon<th>Geldi<th>Gelmedi</tr>
{% for r in rows %}<tr><td><a href=/panel/hasta/{{r.id}}>{{r.name}}</a></td><td>{{r.phone}}</td><td>{{r.g}}</td><td>{{r.gm}}</td></tr>{% endfor %}</table></div>""", rows=rows)

@app.route('/panel/hasta/<int:i>')
@login_required
def hasta(i):
    p = db().execute('SELECT * FROM patients WHERE id=?', (i,)).fetchone() or abort(404)
    rows = db().execute('SELECT * FROM appts WHERE patient_id=? ORDER BY at DESC', (i,)).fetchall()
    return page("""<div class=c><b>{{p.name}}</b> <small>{{p.phone}}</small><br><small>Hatırlatma onayı: {{'var' if p.consent else 'işaretli değil'}}</small>
<div class=row style=margin-top:8px><a class="b g" href="tel:{{p.phone}}">Ara</a><a class="b g" target=_blank rel=noopener href="{{wa}}">WhatsApp</a><a class="b x" href="/panel/yeni?pid={{p.id}}">Yeni randevu</a><a class="b x" href="/panel/hastaduzenle/{{p.id}}">Bilgiyi düzenle</a></div>
<form method=post action=/panel/onay/{{p.id}} style=margin-top:8px><input type=hidden name=t value={{csrf()}}><button class=x>Onay durumunu değiştir</button></form></div>
<div class=c><table><tr><th>Tarih<th>Durum<th>Not<th></tr>{% for a in rows %}<tr><td>{{a.at.replace('T',' ')}}</td><td>{{a.status}}</td><td>{{a.note or ''}}{% if a.followup %} <small>(kontrol: {{a.followup}})</small>{% endif %}</td><td><a href=/panel/duzenle/{{a.id}}>düzenle</a></td></tr>{% endfor %}</table></div>""", p=p, rows=rows, wa=wa_link(p['phone'], 'Merhaba %s,\n%s' % (p['name'], imza())))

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
    items = [dict(r, link=wa_link(r['phone'], reminder_text(r['name'], r['at']))) for r in rows]
    mrows = db().execute("SELECT a.*,p.name,p.phone FROM appts a JOIN patients p ON p.id=a.patient_id WHERE a.status='gelmedi' AND a.missed IS NULL ORDER BY a.at DESC LIMIT 30").fetchall()
    missed = [dict(r, link=wa_link(r['phone'], 'Merhaba %s, %s tarihli randevunuza gelemediniz. Yeni bir randevu planlamak isterseniz bize yazabilirsiniz.\n%s' % (r['name'], r['at'][:10], imza()))) for r in mrows]
    return page("""<div class=c><b>Önümüzdeki 2 gün: hatırlatma gönderilecekler</b><br><small>WhatsApp'a basınca mesaj hazır açılır, siz gönder'e basarsınız. Sonra "Gönderildi" deyin.</small></div>
{% for a in items %}<div class=c><div class=row><span><b>{{a.at.replace('T',' ')}}</b> {{a.name}}{% if not a.consent %}<br><small style=color:#b3261e>Onay işaretli değil</small>{% endif %}</span>
<a class="b g" target=_blank rel=noopener href="{{a.link}}">WhatsApp</a>
<form method=post action=/panel/gonderildi/{{a.id}}><input type=hidden name=t value={{csrf()}}><button>Gönderildi</button></form></div></div>{% else %}<div class=c>Bekleyen hatırlatma yok.</div>{% endfor %}
<div class=c><b>Gelmeyenlere yeni randevu mesajı</b></div>{% for a in missed %}<div class=c><div class=row><span>{{a.name}} <small>{{a.at.replace('T',' ')}}</small></span>
<a class="b g" target=_blank rel=noopener href="{{a.link}}">WhatsApp</a>
<form method=post action=/panel/yazildi/{{a.id}}><input type=hidden name=t value={{csrf()}}><button class=x>Yazıldı</button></form></div></div>{% else %}<div class=c>Yok.</div>{% endfor %}""", items=items, missed=missed)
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
    rows = [dict(r, wa=wa_link(r['phone'], followup_text(r['name']))) for r in rows]
    return page("""<div class=c><b>Aranacak / kontrol zamanı gelenler</b></div>{% for a in rows %}<div class=c><div class=row><span><b>{{a.name}}</b> <small>{{a.phone}}</small><br><small>Kontrol tarihi: {{a.followup}}{% if a.note %} · {{a.note}}{% endif %}</small></span>
<a class="b g" href="tel:{{a.phone}}">Ara</a><a class="b g" target=_blank rel=noopener href="{{a.wa}}">WhatsApp</a><a class="b x" href="/panel/yeni?pid={{a.patient_id}}">Randevu ver</a>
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
        rows = db().execute("""SELECT p.id, p.name, p.phone, p.consent, p.created, a.at, a.status, a.followup, a.note, a.viewers, a.reminded, a.missed
          FROM patients p LEFT JOIN appts a ON a.patient_id=p.id ORDER BY p.name, a.at DESC""").fetchall()
        w.writerow(['Hasta no', 'Hasta', 'Telefon', 'Hatirlatma onayi', 'Hasta eklendi', 'Randevu', 'Durum', 'Takip tarihi', 'Not', 'Randevuyu ekleyen', 'Hatirlatma yapildi', 'Gelmeyene yazildi'])
        for r in rows: w.writerow([_csv_cell('evet' if r[k] else 'hayir') if k == 'consent' else _csv_cell(r[k]) for k in r.keys()])
        ad = 'randevular'
    log('csv indirdi: ' + tur)
    return Response('\ufeff' + o.getvalue(), mimetype='text/csv; charset=utf-8',
        headers={'Content-Disposition': 'attachment; filename=%s-%s.csv' % (ad, dt.date.today().isoformat())})

@app.route('/panel/kayit')
@login_required
def kayit():
    rows = db().execute('SELECT * FROM log ORDER BY id DESC LIMIT 150').fetchall()
    return page("<div class=c><b>Son işlemler (herkes görür)</b><table>{% for r in rows %}<tr><td>{{r.at}}</td><td>{{r.who}}</td><td>{{r.what}}</td></tr>{% endfor %}</table></div>", rows=rows)

def http_get(url, params):
    import urllib.request
    with urllib.request.urlopen(url + '?' + urllib.parse.urlencode(params), timeout=20) as r: return r.read().decode()
def sms_netgsm(phone, text):
    u, pw, h = (os.environ.get(k) for k in ('NETGSM_USER', 'NETGSM_PASS', 'NETGSM_HEADER'))
    if not (u and pw and h): return None
    d = phone_wa(phone)[2:] if phone_wa(phone).startswith('90') else phone_wa(phone)
    res = http_get('https://api.netgsm.com.tr/sms/send/get', dict(usercode=u, password=pw, gsmno=d, message=text, msgheader=h, dil='TR'))
    return res.split()[0] == '00'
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
