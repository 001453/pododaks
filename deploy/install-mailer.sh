#!/bin/bash
# Kullanim: sudo bash /var/www/pododaks/deploy/install-mailer.sh
set -e
D=/var/www/pododaks/deploy
install -d -m 755 /opt/podolog-mailer
install -m 644 $D/mailer/randevu_mailer.py /opt/podolog-mailer/
install -m 644 $D/mailer/podolog-mailer.service /etc/systemd/system/
if [ ! -f /etc/podolog-mailer.env ]; then
  install -m 600 $D/mailer/podolog-mailer.env.example /etc/podolog-mailer.env
  echo ">> /etc/podolog-mailer.env olusturuldu. Sifreyi yazin: sudo nano /etc/podolog-mailer.env"
fi
cp /etc/nginx/snippets/podolog-security.conf /root/podolog-security.conf.bak 2>/dev/null || true
install -m 644 $D/podolog-http.conf /etc/nginx/conf.d/podolog-http.conf
install -m 644 $D/podolog-security.conf /etc/nginx/snippets/podolog-security.conf
if nginx -t; then systemctl reload nginx; else
  echo "nginx testi basarisiz, eski ayar geri aliniyor"; cp /root/podolog-security.conf.bak /etc/nginx/snippets/podolog-security.conf; rm -f /etc/nginx/conf.d/podolog-http.conf; nginx -t && systemctl reload nginx; exit 1; fi
systemctl daemon-reload
if grep -q BURAYA_ /etc/podolog-mailer.env; then echo ">> Sifre henuz yazilmamis; yazdiktan sonra: sudo systemctl enable --now podolog-mailer"; else systemctl enable podolog-mailer; systemctl restart podolog-mailer; systemctl --no-pager status podolog-mailer | head -5; fi
