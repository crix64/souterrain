#!/bin/sh
# installateur/linux/installer.sh
# Installe Souterrain sur Raspberry Pi, Debian/Ubuntu ou NAS Synology (DSM 7),
# avec une mise à jour automatique chaque nuit. À lancer en administrateur.
set -eu

DEPOT="@DEPOT@"   # rempli à la publication
BIN=/usr/local/bin

erreur() { echo "ERREUR : $*" >&2; exit 1; }

[ "$(id -u)" = 0 ] || erreur "relance la commande avec sudo."
command -v systemctl >/dev/null || erreur "systemd est nécessaire (DSM 7, Debian, Raspberry Pi OS)."
command -v curl >/dev/null || erreur "installe curl puis recommence."

case "$(uname -m)" in
    x86_64) ARCH=amd64 ;;
    aarch64)
        # Raspberry Pi OS 32 bits peut tourner sur un noyau 64 bits.
        if [ "$(getconf LONG_BIT 2>/dev/null || echo 64)" = 32 ]; then ARCH=armv7; else ARCH=arm64; fi ;;
    armv7l) ARCH=armv7 ;;
    *) erreur "processeur $(uname -m) non pris en charge." ;;
esac

VERSION=$(curl -fsSL "https://github.com/$DEPOT/releases/latest/download/version")
case "$VERSION" in ""|*[!0-9.]*) erreur "version publiée illisible." ;; esac
echo "Installation de Souterrain $VERSION ($ARCH)…"

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
curl -fsSL -o "$TMP/a.tar.gz" \
    "https://github.com/$DEPOT/releases/download/v$VERSION/souterrain_${VERSION}_linux_$ARCH.tar.gz"
mkdir -p "$BIN"
tar -xzf "$TMP/a.tar.gz" -C "$TMP" souterrain-maj
install -m 755 "$TMP/souterrain-maj" "$BIN/souterrain-maj"
# Ce programme retélécharge l'archive et vérifie sa signature avant de l'installer.
"$BIN/souterrain-maj" -dossier "$BIN"

# Synology : le module réseau « tun » n'est pas chargé au démarrage.
if [ -f /etc/synoinfo.conf ]; then
    cat > /etc/systemd/system/souterrain-tun.service <<'EOF'
[Unit]
Description=Module tun pour Souterrain
Before=souterrain.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/bin/sh -c '[ -c /dev/net/tun ] || { mkdir -p /dev/net; mknod /dev/net/tun c 10 200; chmod 600 /dev/net/tun; }; lsmod | grep -q "^tun" || insmod /lib/modules/tun.ko'

[Install]
WantedBy=multi-user.target
EOF
    systemctl daemon-reload
    systemctl enable souterrain-tun.service
    systemctl start souterrain-tun.service
fi

"$BIN/souterrain" service install 2>/dev/null || true
"$BIN/souterrain" service start 2>/dev/null || "$BIN/souterrain" service restart

cat > /etc/systemd/system/souterrain-maj.service <<EOF
[Unit]
Description=Mise à jour de Souterrain
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
ExecStart=$BIN/souterrain-maj -dossier $BIN
EOF
cat > /etc/systemd/system/souterrain-maj.timer <<'EOF'
[Unit]
Description=Mise à jour de Souterrain chaque nuit

[Timer]
OnCalendar=*-*-* 04:20:00
RandomizedDelaySec=1800
Persistent=true

[Install]
WantedBy=timers.target
EOF
systemctl daemon-reload
systemctl enable souterrain-maj.timer
systemctl start souterrain-maj.timer

echo
echo "Souterrain est installé. Pour rejoindre ton réseau :"
echo "    sudo souterrain up"
