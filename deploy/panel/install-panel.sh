#!/bin/bash
# Kullanim: sudo bash /var/www/pododaks/deploy/panel/install-panel.sh
set -e
D=/var/www/pododaks/deploy/panel
python3 -c "import flask" 2>/dev/null || apt-get install -y python3-flask
install -d -m 755 /opt/podolog-panel
install -m 644 $D/panel.py /opt/podolog-panel/
install -d -m 755 /opt/podolog-panel/static
install -d -o www-data -g www-data -m 750 /var/lib/podolog-panel
install -m 644 $D/static/*.png /opt/podolog-panel/static/
install -m 644 $D/podolog-panel.service /etc/systemd/system/
install -m 644 $D/podolog-panel-notify.service $D/podolog-panel-notify.timer /etc/systemd/system/
install -m 644 $D/podolog-panel-backup.service $D/podolog-panel-backup.timer /etc/systemd/system/
install -d -o www-data -g www-data -m 750 /var/backups/podolog-panel
[ -f /etc/podolog-panel.env ] || install -m 600 -o root -g www-data $D/podolog-panel.env.example /etc/podolog-panel.env
chgrp www-data /etc/podolog-panel.env; chmod 640 /etc/podolog-panel.env
systemctl daemon-reload
systemctl enable --now podolog-panel-notify.timer
systemctl enable --now podolog-panel-backup.timer
echo ">> Kullanicilari olusturun (sifreyi siz yazarsiniz):"
echo "   sudo -u www-data env PANEL_DB=/var/lib/podolog-panel/panel.db python3 /opt/podolog-panel/panel.py adduser nihat yonetici"
echo "   sudo -u www-data env PANEL_DB=/var/lib/podolog-panel/panel.db python3 /opt/podolog-panel/panel.py adduser didem personel"
echo "   sudo -u www-data env PANEL_DB=/var/lib/podolog-panel/panel.db python3 /opt/podolog-panel/panel.py adduser gizem personel"
echo ">> Sonra: sudo systemctl enable --now podolog-panel"
echo ">> nginx ayari icin once: sudo bash /var/www/pododaks/deploy/install-mailer.sh (http conf ve security snippet guncellenir)"
