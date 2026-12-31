#!/bin/bash
# By Steve Brown of 80retro.com with a solid assist from Claude.
# Sets up TRSDrive on a Raspberry Pi with Raspberry Pi OS: bash setup.sh
# It shares the folder TRS80 with the TRS-80 and with Windows, and starts by itself. Run it again after a new download,
# or when the address of the Pi has changed. That keeps the files, the password and the sign-in for Google Drive.
set -euo pipefail

stop() { echo "$1" >&2; exit 1; }
[ "$(id -u)" != 0 ] || stop "Run this without sudo: bash setup.sh"
command -v apt-get >/dev/null && [ -d /run/systemd/system ] || stop "This is for Raspberry Pi OS."
here=$(cd "$(dirname "$0")" && pwd)
top=$(dirname "$here")
user=$(id -un)
folder=$HOME/TRS80
[[ $folder =~ ^[A-Za-z0-9/._-]+$ ]] || stop "I can't use the folder $folder, because of the characters in its name."

echo "Getting what's needed..."
sudo apt-get update -q >/dev/null
sudo DEBIAN_FRONTEND=noninteractive apt-get install -qy python3 samba >/dev/null

# ---- TRSDrive ----

sudo install -d /opt/trsdrive /opt/trsdrive/trs80 /opt/trsdrive/pi
sudo install -m 644 "$top/trsdrive.py" /opt/trsdrive/
sudo install -m 644 "$top/trs80/"{DRIVE.CMD,GET.BAS,PUT.BAS} /opt/trsdrive/trs80/
sudo install -m 755 "$here/"{google,sync}.sh /opt/trsdrive/pi/
mkdir -p "$folder"
python3 /opt/trsdrive/trsdrive.py setup "$folder" >/dev/null
python3 /opt/trsdrive/trsdrive.py drive
sudo tee /etc/systemd/system/trsdrive.service >/dev/null <<END
[Unit]
Description=TRSDrive, files for a TRS-80
Wants=network-online.target
After=network-online.target

[Service]
User=$user
ExecStart=/usr/bin/python3 /opt/trsdrive/trsdrive.py
Restart=always
RestartSec=5
NoNewPrivileges=yes
ProtectSystem=full

[Install]
WantedBy=multi-user.target
END
sudo systemctl daemon-reload
sudo systemctl enable -q trsdrive
sudo systemctl restart trsdrive

# ---- The folder for Windows ----

sudo tee /etc/samba/trsdrive.conf >/dev/null <<END
[TRS80]
comment = Files for the TRS-80
path = $folder
valid users = $user
force user = $user
read only = no
create mask = 0644
directory mask = 0755
END
if ! grep -qxF "include = /etc/samba/trsdrive.conf" /etc/samba/smb.conf; then
    printf '\ninclude = /etc/samba/trsdrive.conf\n' | sudo tee -a /etc/samba/smb.conf >/dev/null
fi
if ! sudo pdbedit -L -u "$user" >/dev/null 2>&1; then
    echo
    echo "Choose a password for opening the folder from Windows. You don't see it while you type."
    until sudo smbpasswd -a "$user"; do echo "Try again."; done
fi
sudo systemctl enable -q smbd
sudo systemctl restart smbd

# ---- Wi-Fi ----

# To save power it sleeps now and then, and the TRS-80 would have to wait
if [ -d /etc/NetworkManager/conf.d ]; then
    printf '[connection]\nwifi.powersave = 2\n' | sudo tee /etc/NetworkManager/conf.d/trsdrive.conf >/dev/null
fi
if [ -d /sys/class/net/wlan0 ] && command -v iw >/dev/null; then
    sudo iw dev wlan0 set power_save off || true
fi

address=$(cd /opt/trsdrive && python3 -c "import trsdrive; print(trsdrive.own_address())")
for _ in {1..20}; do
    if (exec 3<>"/dev/tcp/$address/8089") 2>/dev/null; then ready=yes; break; fi
    sleep .5
done
[ "${ready:-}" ] || stop "TRSDrive doesn't answer. This tells why: journalctl -u trsdrive"
cat <<END

TRSDrive is running, and starts by itself with the Pi.

  On the TRS-80:   type DRIVE, press A, and type $address
  On Windows:      open \\\\$address\\TRS80 in File Explorer, and sign in as $user
  Google Drive:    if you want it too, type: bash /opt/trsdrive/pi/google.sh

Give the Pi a fixed address in your router, so that $address stays right.
END
