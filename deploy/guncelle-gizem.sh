#!/bin/bash
# Kullanim: cd /var/www/pododaks && git pull && sudo bash deploy/guncelle-gizem.sh
set -e
D=/var/www/pododaks/deploy
T=$(date +%Y%m%d-%H%M%S)
cp /opt/podolog-panel/panel.py /root/panel.py.$T
cp /opt/podolog-mailer/randevu_mailer.py /root/randevu_mailer.py.$T
install -m 644 $D/panel/panel.py /opt/podolog-panel/
install -m 644 $D/mailer/randevu_mailer.py /opt/podolog-mailer/
systemctl restart podolog-panel podolog-mailer

# nginx: canli dosyada certbot'un SSL satirlari oldugu icin dosya degistirilmez, sadece gerekli kisim eklenir
F=$(readlink -f /etc/nginx/sites-enabled/podologizemkurnaz.com)
cp $F /root/nginx-gizem.$T
python3 - "$F" <<'PY'
import re, sys
p = sys.argv[1]; s = open(p).read()
if 'location = /panel/randevu' not in s:
    eski = '    if ($request_method !~ ^(GET|HEAD)$) { return 405; }\n'
    if eski not in s or '    location / {\n' not in s: sys.exit('nginx dosyasi beklenenden farkli, degistirilmedi')
    yeni = """    location = /panel/randevu {
        limit_req zone=podolog_panel burst=30 nodelay;
        limit_req_status 429;
        client_max_body_size 16k;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_pass http://127.0.0.1:8791;
    }
"""
    s = s.replace(eski, yeni).replace('    location / {\n', '    location / {\n' + eski.replace('    if', '        if'))
    open(p, 'w').write(s)
if 'googletagmanager' not in s:
    # olcum (Google Analytics) icin yalnizca Gizem sitesinin guvenlik basligi genisletilir
    yeni_csp = 'Content-Security-Policy "default-src \'self\'; script-src \'self\' https://www.googletagmanager.com; connect-src \'self\' https://*.google-analytics.com https://*.analytics.google.com https://www.googletagmanager.com; img-src \'self\' data: https://*.google-analytics.com https://www.googletagmanager.com; style-src \'self\' \'unsafe-inline\'; font-src \'self\'; frame-src https://maps.google.com https://www.google.com; frame-ancestors \'self\'; base-uri \'self\'; form-action \'self\'; object-src \'none\'"'
    s, n = re.subn(r'Content-Security-Policy "[^"]*"', lambda m: yeni_csp, s)
    if not n: sys.exit('nginx dosyasinda guvenlik basligi bulunamadi')
    open(p, 'w').write(s)
PY
if nginx -t; then systemctl reload nginx; else cp /root/nginx-gizem.$T $F; echo "nginx ayari geri alindi"; exit 1; fi
# Didem sitesinin guvenlik basligi (Google Ads olcumu icin); hata olursa eskisine doner
S=/etc/nginx/snippets/podolog-security.conf
cp $S /root/podolog-security.$T
install -m 644 $D/podolog-security.conf $S
if nginx -t; then systemctl reload nginx; else cp /root/podolog-security.$T $S; echo "Didem nginx ayari geri alindi"; exit 1; fi
sleep 2
systemctl is-active podolog-panel podolog-mailer
curl -s -o /dev/null -w "Gizem randevu sayfasi: %{http_code}\n" https://podologizemkurnaz.com/panel/randevu
