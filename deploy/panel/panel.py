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
app = Flask(__name__)
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax',
                  SESSION_COOKIE_SECURE=os.environ.get('PANEL_INSECURE') != '1',
                  PERMANENT_SESSION_LIFETIME=dt.timedelta(hours=8))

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
    return g.db
@app.teardown_appcontext
def _close(e):
    d = g.pop('db', None)
    if d: d.close()
def now(): return dt.datetime.now().strftime('%Y-%m-%d %H:%M')
def log(what): db().execute('INSERT INTO log(at,who,what) VALUES(?,?,?)', (now(), session.get('u', '-'), what)); db().commit()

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

def vis():  # yonetici hepsini gorur; digerleri sadece kendilerine acilan randevulari
    if session.get('role') == 'yonetici': return ''
    n = ''.join(c for c in session.get('u', '') if c.isalnum())
    return " AND (',' || a.viewers || ',') LIKE '%%,%s,%%'" % n
def own(): return '' if session.get('role') == 'yonetici' else vis().replace('a.viewers', 'viewers')
def phone_wa(p):
    d = ''.join(c for c in p if c.isdigit())
    if d.startswith('00'): d = d[2:]
    if d.startswith('0'): d = '90' + d[1:]
    if len(d) == 10: d = '90' + d
    return d
def wa_link(p, text): return 'https://wa.me/%s?text=%s' % (phone_wa(p), urllib.parse.quote(text))
def reminder_text(name, at):
    d = dt.datetime.strptime(at, '%Y-%m-%dT%H:%M')
    return 'Merhaba %s, %s tarihinde saat %s için %s randevunuzu hatırlatmak isteriz. Gelemeyecekseniz lütfen haber veriniz.' % (
        name, d.strftime('%d.%m.%Y'), d.strftime('%H:%M'), CLINIC)

BASE = """<!doctype html><html lang=tr><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<meta name=robots content="noindex,nofollow"><title>Randevu Paneli</title>
<style>body{font:16px system-ui;margin:0;background:#f5f6f4;color:#222}header{background:#2b4a3f;color:#fff;padding:10px 16px;display:flex;gap:14px;align-items:center;flex-wrap:wrap}
header a{color:#fff;text-decoration:none}header .r{margin-left:auto}main{max-width:900px;margin:auto;padding:14px}
.c{background:#fff;border-radius:10px;padding:12px 14px;margin:10px 0;box-shadow:0 1px 3px #0002}
input,select,textarea{font:inherit;padding:8px;border:1px solid #bbb;border-radius:6px;width:100%;box-sizing:border-box;margin:3px 0 8px}
button,.b{font:inherit;background:#2b4a3f;color:#fff;border:0;border-radius:6px;padding:8px 14px;text-decoration:none;display:inline-block;cursor:pointer}
.g{background:#25a244}.x{background:#999}.d{background:#b3261e}small{color:#666}.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.row>*{flex:1 1 140px}.row .b,.row button{flex:0 0 auto}table{width:100%;border-collapse:collapse}td,th{padding:6px;border-bottom:1px solid #eee;text-align:left}</style>
<header><b>Randevu Paneli</b>{% if session.u %}<a href=/panel/>Bugün</a><a href=/panel/yeni>Yeni randevu</a><a href=/panel/hastalar>Hastalar</a><a href=/panel/hatirlat>Hatırlatma</a><a href=/panel/ara>Aranacaklar</a>
{% if session.role=='yonetici' %}<a href=/panel/kayit>Kayıt</a>{% endif %}<span class=r>{{session.u}} · <a href=/panel/cikis>Çıkış</a></span>{% endif %}</header><main>{{body|safe}}</main></html>"""
def page(tpl, **k):
    from flask import render_template_string as r
    return r(BASE, body=r(tpl, **k))

@app.route('/panel/giris', methods=['GET', 'POST'])
def login():
    err = ''
    if request.method == 'POST':
        u = db().execute('SELECT * FROM users WHERE name=?', (request.form.get('u', ''),)).fetchone()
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
    rows = db().execute("SELECT a.*,p.name,p.phone FROM appts a JOIN patients p ON p.id=a.patient_id WHERE substr(a.at,1,10)>=? "
                        + vis() + " ORDER BY a.at LIMIT 60", (today,)).fetchall()
    return page("""<div class=c><b>Yaklaşan randevular</b></div>{% for a in rows %}<div class=c><div class=row><span><b>{{a.at.replace('T',' ')}}</b><br>{{a.name}} <small>{{a.phone}}</small>
<br><small>{{a.status}}{% if a.note %} · {{a.note}}{% endif %}</small></span>
<form method=post action=/panel/durum/{{a.id}} class=row style=flex:0><input type=hidden name=t value={{csrf()}}>
<button name=s value=geldi class=g>Geldi</button><button name=s value=gelmedi class=d>Gelmedi</button><button name=s value=iptal class=x>İptal</button></form></div></div>{% else %}<div class=c>Randevu yok.</div>{% endfor %}""", rows=rows)

@app.route('/panel/durum/<int:i>', methods=['POST'])
@login_required
def durum(i):
    s = request.form.get('s')
    if s not in ('geldi', 'gelmedi', 'iptal', 'planlandi'): abort(400)
    db().execute('UPDATE appts SET status=? WHERE id=?' + own(), (s, i)); db().commit()
    log('durum %s #%s' % (s, i)); return redirect('/panel/')

@app.route('/panel/yeni', methods=['GET', 'POST'])
@login_required
def yeni():
    d = db()
    if request.method == 'POST':
        f = request.form; pid = f.get('pid')
        if not pid:
            if not f.get('name') or not f.get('phone'): abort(400)
            pid = d.execute('INSERT INTO patients(name,phone,consent,created) VALUES(?,?,?,?)',
                            (f['name'].strip(), f['phone'].strip(), 1 if f.get('consent') else 0, now())).lastrowid
        names = [r['name'] for r in d.execute("SELECT name FROM users WHERE role!='yonetici'")]
        v = [n for n in names if f.get('v_' + n)]
        if session['role'] != 'yonetici' and session['u'] not in v: v.append(session['u'])
        d.execute('INSERT INTO appts(patient_id,at,viewers,note,followup,created) VALUES(?,?,?,?,?,?)',
                  (pid, f['at'], ','.join(v), f.get('note', '')[:200], f.get('followup') or None, now())); d.commit()
        log('randevu eklendi hasta #%s' % pid); return redirect('/panel/')
    ps = d.execute('SELECT id,name,phone FROM patients ORDER BY name').fetchall()
    staff = [r['name'] for r in d.execute("SELECT name FROM users WHERE role!='yonetici' ORDER BY name")]
    return page("""<form method=post class=c><input type=hidden name=t value={{csrf()}}>
<b>Kayıtlı hasta</b><select name=pid><option value="">— yeni hasta —</option>{% for p in ps %}<option value={{p.id}}>{{p.name}} · {{p.phone}}</option>{% endfor %}</select>
<div class=row><span>Yeni hasta adı<input name=name></span><span>Telefon<input name=phone placeholder="05xx xxx xx xx"></span></div>
<label><input type=checkbox name=consent style=width:auto> Hasta, iletişim bilgilerinin randevu hatırlatması için kullanılmasını onayladı</label>
<div class=row><span>Tarih ve saat<input type=datetime-local name=at required></span><span>Kontrol / arama tarihi (isteğe bağlı)<input type=date name=followup></span></div>
Kısa not (sağlık bilgisi yazmayın)<input name=note maxlength=200>
{% if session.role=='yonetici' %}<b>Kimler görsün?</b> <small>(sen her zaman görürsün)</small><br>{% for n in staff %}<label><input type=checkbox name="v_{{n}}" checked style=width:auto> {{n|capitalize}}</label> &nbsp; {% endfor %}<br><br>{% endif %}
<button>Kaydet</button></form>""", ps=ps, staff=staff)

@app.route('/panel/hastalar')
@login_required
def hastalar():
    q = '%' + request.args.get('q', '') + '%'
    rows = db().execute("SELECT p.*,(SELECT COUNT(*) FROM appts a WHERE a.patient_id=p.id" + vis() + ") n FROM patients p WHERE p.name LIKE ? OR p.phone LIKE ? ORDER BY p.name LIMIT 100", (q, q)).fetchall()
    if session['role'] != 'yonetici': rows = [r for r in rows if r['n']]
    return page("""<form class=c><input name=q placeholder=Ara value="{{request.args.q}}"></form><div class=c><table>{% for r in rows %}<tr><td>{{r.name}}</td><td>{{r.phone}}</td><td>{{r.n}} randevu</td></tr>{% endfor %}</table></div>""", rows=rows)

@app.route('/panel/hatirlat')
@login_required
def hatirlat():
    lim = (dt.datetime.now() + dt.timedelta(days=2)).strftime('%Y-%m-%dT%H:%M')
    rows = db().execute("SELECT a.*,p.name,p.phone,p.consent FROM appts a JOIN patients p ON p.id=a.patient_id WHERE a.status='planlandi' AND a.reminded IS NULL AND a.at>? AND a.at<=? "
                        + vis() + " ORDER BY a.at", (dt.datetime.now().strftime('%Y-%m-%dT%H:%M'), lim)).fetchall()
    items = [dict(r, link=wa_link(r['phone'], reminder_text(r['name'], r['at']))) for r in rows]
    return page("""<div class=c><b>Önümüzdeki 2 gün: hatırlatma gönderilecekler</b><br><small>WhatsApp'a basınca mesaj hazır açılır, siz gönder'e basarsınız. Sonra "Gönderildi" deyin.</small></div>
{% for a in items %}<div class=c><div class=row><span><b>{{a.at.replace('T',' ')}}</b> {{a.name}}{% if not a.consent %}<br><small style=color:#b3261e>Onay işaretli değil</small>{% endif %}</span>
<a class="b g" target=_blank rel=noopener href="{{a.link}}">WhatsApp</a>
<form method=post action=/panel/gonderildi/{{a.id}}><input type=hidden name=t value={{csrf()}}><button>Gönderildi</button></form></div></div>{% else %}<div class=c>Bekleyen hatırlatma yok.</div>{% endfor %}""", items=items)
@app.route('/panel/gonderildi/<int:i>', methods=['POST'])
@login_required
def gonderildi(i):
    db().execute('UPDATE appts SET reminded=? WHERE id=?' + own(), (now(), i)); db().commit()
    log('hatirlatma gonderildi #%s' % i); return redirect('/panel/hatirlat')

@app.route('/panel/ara')
@login_required
def ara():
    rows = db().execute("SELECT a.*,p.name,p.phone FROM appts a JOIN patients p ON p.id=a.patient_id WHERE a.followup IS NOT NULL AND a.followup<=? AND a.status!='iptal' "
                        + vis() + " ORDER BY a.followup", (dt.date.today().isoformat(),)).fetchall()
    return page("""<div class=c><b>Aranacak / kontrol zamanı gelenler</b></div>{% for a in rows %}<div class=c><div class=row><span><b>{{a.name}}</b> <small>{{a.phone}}</small><br><small>Kontrol tarihi: {{a.followup}}{% if a.note %} · {{a.note}}{% endif %}</small></span>
<a class="b g" href="tel:{{a.phone}}">Ara</a>
<form method=post action=/panel/arandi/{{a.id}}><input type=hidden name=t value={{csrf()}}><button class=x>Arandı</button></form></div></div>{% else %}<div class=c>Aranacak kimse yok.</div>{% endfor %}""", rows=rows)
@app.route('/panel/arandi/<int:i>', methods=['POST'])
@login_required
def arandi(i):
    db().execute('UPDATE appts SET followup=NULL WHERE id=?' + own(), (i,)); db().commit()
    log('arandi #%s' % i); return redirect('/panel/ara')

@app.route('/panel/kayit')
@login_required
@admin_only
def kayit():
    rows = db().execute('SELECT * FROM log ORDER BY id DESC LIMIT 150').fetchall()
    return page("<div class=c><b>Son işlemler</b><table>{% for r in rows %}<tr><td>{{r.at}}</td><td>{{r.who}}</td><td>{{r.what}}</td></tr>{% endfor %}</table></div>", rows=rows)

def cli():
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
