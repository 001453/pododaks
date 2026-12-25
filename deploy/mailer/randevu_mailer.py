#!/usr/bin/env python3
"""podologdidemaksoy.com randevu formu -> e-posta.
Sadece 127.0.0.1 uzerinde dinler; nginx /api/randevu adresini buraya yonlendirir.
Ayarlar /etc/podolog-mailer.env dosyasindan (systemd EnvironmentFile) okunur.
"""
import json, os, re, smtplib, ssl, sys
from email.message import EmailMessage
from email.utils import formataddr, make_msgid, formatdate
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

E = os.environ.get
HOST, PORT = E('BIND', '127.0.0.1'), int(E('PORT', '8790'))
SMTP_HOST, SMTP_PORT = E('SMTP_HOST', ''), int(E('SMTP_PORT', '465'))
SMTP_USER, SMTP_PASS = E('SMTP_USER', ''), E('SMTP_PASS', '')
MAIL_TO = E('MAIL_TO', SMTP_USER)
MAIL_TO_GIZEM = E('MAIL_TO_GIZEM', '')   # bos ise Gizem'e ait talepler de MAIL_TO'ya gider
ORIGINS = {o.strip() for o in E('ALLOWED_ORIGINS', 'https://podologdidemaksoy.com,https://www.podologdidemaksoy.com').split(',') if o.strip()}
DRY = E('DRY_RUN') == '1'
EMAIL_RE = re.compile(r'^[^@\s<>"]{1,64}@[^@\s<>"]{1,190}\.[^@\s<>"]{2,24}$')

def one_line(s, n):
    return re.sub(r'[\r\n\t]+', ' ', str(s or '')).strip()[:n]

def send(name, phone, email, lang, body, to=''):
    m = EmailMessage()
    gizem = to == 'gizem'
    site = 'podologizemkurnaz.com' if gizem else 'podologdidemaksoy.com'
    m['Subject'] = f"Web randevu talebi{' (Gizem Kurnaz)' if gizem else ''} - {name} ({lang.upper()})"
    m['From'] = formataddr(('Web sitesi randevu formu', SMTP_USER))
    # Gizem'in talebi hem kendisine hem ana adrese gider
    m['To'] = ', '.join(dict.fromkeys([MAIL_TO_GIZEM, MAIL_TO])) if (gizem and MAIL_TO_GIZEM) else MAIL_TO
    m['Date'] = formatdate(localtime=True)
    m['Message-ID'] = make_msgid(domain=SMTP_USER.split('@')[-1] or None)
    if email: m['Reply-To'] = email
    m.set_content(body + f'\n\n--\nBu mesaj {site} randevu formundan gonderildi.'
                  + (f'\nYanitla dediginizde {email} adresine gider.' if email else f'\nHasta telefonu: {phone}'))
    if DRY:
        print(m.as_string(), flush=True); return
    ctx = ssl.create_default_context()
    if SMTP_PORT == 465:
        s = smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, context=ctx, timeout=20)
    else:
        s = smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=20); s.starttls(context=ctx)
    with s:
        s.login(SMTP_USER, SMTP_PASS); s.send_message(m)

class H(BaseHTTPRequestHandler):
    server_version = 'randevu'
    def out(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code); self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(b))); self.send_header('Cache-Control', 'no-store'); self.end_headers(); self.wfile.write(b)
    def do_GET(self): self.out(405, {'ok': False})
    def do_POST(self):
        if self.path != '/api/randevu': return self.out(404, {'ok': False})
        if self.headers.get('Origin') not in ORIGINS: return self.out(403, {'ok': False, 'e': 'origin'})
        n = int(self.headers.get('Content-Length') or 0)
        if n <= 0 or n > 12000: return self.out(413, {'ok': False})
        try: d = json.loads(self.rfile.read(n).decode('utf-8'))
        except Exception: return self.out(400, {'ok': False})
        if not isinstance(d, dict): return self.out(400, {'ok': False})
        if d.get('website'): return self.out(200, {'ok': True})          # bot tuzagi: sessizce yut
        name, phone = one_line(d.get('name'), 80), one_line(d.get('phone'), 30)
        email, lang = one_line(d.get('email'), 254), one_line(d.get('lang') or 'tr', 5)
        body = str(d.get('message') or '')[:6000]
        if not name or len(re.sub(r'\D', '', phone)) < 7 or d.get('kvkk') is not True or not body.strip():
            return self.out(422, {'ok': False, 'e': 'fields'})
        if email and not EMAIL_RE.match(email): email = ''
        try:
            send(name, phone, email, lang, body, one_line(d.get('to'), 10))
        except Exception as ex:
            print('SMTP hatasi:', type(ex).__name__, ex, file=sys.stderr, flush=True)
            return self.out(502, {'ok': False, 'e': 'smtp'})
        print('gonderildi:', lang, flush=True)
        return self.out(200, {'ok': True})
    def log_message(self, *a): pass   # kisisel veri loglanmaz

if __name__ == '__main__':
    if not DRY and not (SMTP_HOST and SMTP_USER and SMTP_PASS):
        sys.exit('SMTP_HOST / SMTP_USER / SMTP_PASS eksik: /etc/podolog-mailer.env')
    ThreadingHTTPServer((HOST, PORT), H).serve_forever()
