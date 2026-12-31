#!/bin/bash
# By Steve Brown of 80retro.com with a solid assist from Claude.
# Keeps the folder TRS80 of the Pi the same as the folder TRS80 in Google Drive, with rclone: bash google.sh
# Only after setup.sh, and only if you want that. The readme tells how to get a client ID.
set -euo pipefail

version=1.76.1
stop() { echo "$1" >&2; exit 1; }
[ "$(id -u)" != 0 ] || stop "Run this without sudo: bash google.sh"
[ -f /opt/trsdrive/pi/sync.sh ] && [ -d "$HOME/TRS80" ] || stop "Run setup.sh first."
user=$(id -un)

# The rclone of Raspberry Pi OS is too old for this
if [ "$(rclone version 2>/dev/null | head -1)" != "rclone v$version" ]; then
    case $(dpkg --print-architecture) in
        arm64) file=arm64 sum=9265560cfed1f2aad3f1db645cc807df1d635e7d0db276343f1f5d3dd94b9163 ;;
        armhf) file=arm-v7 sum=adac9643351e9f11453dfdf248886cc66d3b1f5e7aef46e857635172149bb32e ;;
        amd64) file=amd64 sum=4518e2fe43af85d241153f03e85e0fc16f52d89c07425fc500cfa23b8b59d108 ;;
        *) stop "I don't know this kind of computer." ;;
    esac
    echo "Getting rclone..."
    new=$(mktemp -d)
    trap 'rm -rf "$new"' EXIT
    curl -fsSL -o "$new/rclone.deb" "https://github.com/rclone/rclone/releases/download/v$version/rclone-v$version-linux-$file.deb"
    echo "$sum  $new/rclone.deb" | sha256sum -c --quiet || stop "What I got isn't rclone $version. Try again."
    sudo dpkg -i "$new/rclone.deb" >/dev/null
fi

if ! rclone listremotes | grep -qx gdrive: || ! rclone lsf gdrive: --max-depth 1 >/dev/null 2>&1; then
    config=$(rclone config file | tail -1)
    if ! rclone listremotes | grep -qx gdrive:; then
        echo
        read -rp "Client ID: " id
        read -rsp "Client secret (you don't see it): " secret
        echo
        [[ $id == *.apps.googleusercontent.com && $secret ]] || stop "That isn't a client ID and its secret. The readme tells how to get them."
        mkdir -p "$(dirname "$config")"
        (umask 077; printf '\n[gdrive]\ntype = drive\nscope = drive\nclient_id = %s\nclient_secret = %s\n' "$id" "$secret" >>"$config")
        chmod 600 "$config"
    fi
    echo
    echo "Open the link that comes now in the browser of your PC, and sign in to Google. That only works if you came here"
    echo "with: ssh -L 53682:localhost:53682 $user@$(hostname).local"
    echo "Google warns that it hasn't verified the app, which is your own. Choose Advanced, then Go to it."
    echo
    rclone config reconnect gdrive: --auto-confirm
    rclone lsf gdrive: --max-depth 1 >/dev/null || stop "I can't get into Google Drive. To start again: rclone config delete gdrive"
fi

rclone mkdir gdrive:TRS80
echo "Syncing for the first time..."
sudo systemctl stop trsdrive-google.timer trsdrive-google.service 2>/dev/null || true
/opt/trsdrive/pi/sync.sh --first
sudo tee /etc/systemd/system/trsdrive-google.service >/dev/null <<END
[Unit]
Description=Google Drive for TRSDrive
Wants=network-online.target
After=network-online.target

[Service]
Type=oneshot
User=$user
ExecStart=/opt/trsdrive/pi/sync.sh
END
sudo tee /etc/systemd/system/trsdrive-google.timer >/dev/null <<END
[Unit]
Description=Google Drive for TRSDrive

[Timer]
OnBootSec=1min
OnUnitInactiveSec=2min

[Install]
WantedBy=timers.target
END
sudo systemctl daemon-reload
sudo systemctl enable -q --now trsdrive-google.timer
sudo systemctl start trsdrive-google.service
cat <<END

The folder TRS80 is now also in Google Drive. New files take about 2 minutes to get there or back.
To see how it goes: journalctl -u trsdrive-google
To stop it:         sudo systemctl disable --now trsdrive-google.timer
END
