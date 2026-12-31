#!/bin/bash
# fussmedikal.com -> podologdidemaksoy.com kalici yonlendirme. Yalnizca yeni bir nginx dosyasi ekler.
# Kullanim: cd /var/www/pododaks && git pull && sudo bash deploy/yonlendir-fuss.sh
set -e
IP=89.23.93.4
A=fussmedikal.com
F=/etc/nginx/sites-available/$A
L=/etc/nginx/sites-enabled/$A

for h in $A www.$A; do
  g=$(getent ahostsv4 $h | awk '{print $1; exit}')
  [ "$g" = "$IP" ] || { echo "DNS henuz yayilmadi: $h -> ${g:-bulunamadi}. Birkac saat sonra ayni komutu tekrar calistirin."; exit 1; }
done

if [ ! -e $F ]; then
  cat > $F <<'NGINX'
server {
    listen 80;
    listen [::]:80;
    server_name fussmedikal.com www.fussmedikal.com;
    return 301 https://podologdidemaksoy.com/;
}
NGINX
fi
ln -sfn $F $L
if nginx -t; then systemctl reload nginx; else rm -f $L $F; echo "nginx ayari geri alindi"; exit 1; fi

# https sertifikasi (Google profilindeki baglanti https oldugu icin gerekli)
certbot --nginx -d $A -d www.$A --redirect --non-interactive
curl -s -o /dev/null -w "fussmedikal.com: %{http_code} -> %{redirect_url}\n" https://$A/medikal-ayak-bakimi
