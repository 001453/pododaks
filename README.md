# pododaks

Podolog E. Didem Aksoy web sitesi (podologdidemaksoy.com).

- `podologdidemaksoy.com/` : statik site dosyaları (HTML, CSS, JS, görseller, sitemap, robots.txt)

Bu proje kendi klasöründe izole tutulur. Sunucuda ayrı bir nginx sunucu bloğu ve kendi web kök dizini kullanılır; diğer siteler (nihatcetinkaya.com vb.) bu klasöre bağlı değildir.

## Sunucu

- Web kökü: `/var/www/pododaks/podologdidemaksoy.com`
- Nginx: `/etc/nginx/sites-available/podologdidemaksoy.com` + `deploy/podolog-security.conf` (`/etc/nginx/snippets/` altına kopyalanır)
- Güncelleme: `sudo git -C /var/www/pododaks pull`
- SSL: certbot (otomatik yenileme)
