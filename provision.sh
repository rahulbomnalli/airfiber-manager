#!/bin/sh
set -eu
base=/mnt/airfiber-manager
lan=192.168.32.1
mkdir -p "$base/state" /mnt/airfiber-backups
chmod 700 "$base/state" /mnt/airfiber-backups
umask 077
if [ ! -s "$base/key.pem" ] || [ ! -s "$base/cert.pem" ]; then
    openssl req -x509 -nodes -newkey rsa:2048 -days 825 \
        -subj "/CN=$lan" -addext "subjectAltName=IP:$lan" \
        -keyout "$base/key.pem" -out "$base/cert.pem" 2>/dev/null
fi
printf '%s\n' '/:root:$p$root' > "$base/httpd.conf"
if [ ! -e "$base/state/active" ] && [ -s /tmp/wpa_sta0.conf ]; then
    "$base/uplink" adopt
fi
for file in /mnt/www/index.html /mnt/www/wifi.html /mnt/www/cgi-bin/wifi-api /etc/firewall.user /etc/rc.local; do
    backup="/mnt/airfiber-backups/$(basename "$file").before-manager"
    if [ -e "$file" ] && [ ! -e "$backup" ]; then cp -p "$file" "$backup"; fi
done
if ! grep -qF '/mnt/airfiber-manager/firewall' /etc/firewall.user; then
    printf '\n[ ! -x /mnt/airfiber-manager/firewall ] || /mnt/airfiber-manager/firewall\n' >> /etc/firewall.user
fi
"$base/firewall" panel
cp "$base/init" /etc/init.d/airfiber-manager
chmod 755 /etc/init.d/airfiber-manager
/etc/init.d/airfiber-manager enable

# Retire the previous loop so turning Wi-Fi off lasts until a user reconnects.
sed -i '/^\/usr\/sbin\/wifi-autoconnect[[:blank:]]/d' /etc/rc.local
for pid in $(ps | awk '$NF=="wifi-autoconnec" {print $1}'); do
    if [ -r "/proc/$pid/cmdline" ] && tr '\000' '\n' < "/proc/$pid/cmdline" | grep -qx /usr/sbin/wifi-autoconnect; then
        kill "$pid" 2>/dev/null || :
    fi
done
if [ -e /etc/wifi-saved.conf ]; then chmod 600 /etc/wifi-saved.conf; fi
/etc/init.d/airfiber-manager restart

install_page() {
    cp "$base/$1" "/mnt/www/$2.stage"
    chmod "$3" "/mnt/www/$2.stage"
    mv "/mnt/www/$2.stage" "/mnt/www/$2"
}
install_page retired-api cgi-bin/wifi-api 755
install_page wifi.html wifi.html 644
install_page landing.html index.html 644
