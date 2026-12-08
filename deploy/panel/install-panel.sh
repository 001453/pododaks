#!/bin/bash
# Kullanim: sudo bash /var/www/pododaks/deploy/panel/install-panel.sh
set -e
D=/var/www/pododaks/deploy/panel
python3 -c "import flask" 2>/dev/null || apt-get install -y python3-flask
install -d -m 755 /opt/podolog-panel
install -m 644 $D/panel.py /opt/podolog-panel/
install -m 644 $D/podolog-panel.service /etc/systemd/system/
systemctl daemon-reload
echo ">> Kullanicilari olusturun (sifreyi siz yazarsiniz):"
echo "   sudo -u www-data env PANEL_DB=/var/lib/podolog-panel/panel.db python3 /opt/podolog-panel/panel.py adduser nihat yonetici"
echo "   sudo -u www-data env PANEL_DB=/var/lib/podolog-panel/panel.db python3 /opt/podolog-panel/panel.py adduser didem personel"
echo "   sudo -u www-data env PANEL_DB=/var/lib/podolog-panel/panel.db python3 /opt/podolog-panel/panel.py adduser ozge personel"
echo ">> Sonra: sudo systemctl enable --now podolog-panel"
echo ">> nginx ayari icin once: sudo bash /var/www/pododaks/deploy/install-mailer.sh (http conf ve security snippet guncellenir)"
