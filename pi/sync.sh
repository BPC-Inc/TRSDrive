#!/bin/bash
# By Steve Brown of 80retro.com with a solid assist from Claude.
# Makes the folder TRS80 and the one in Google Drive the same. google.sh has this run every 2 minutes.
# What is replaced or deleted on one side goes to the folder Replaced on the other side, with the date and time in its
# name. The two folders Replaced aren't synced.
set -uo pipefail
remote=gdrive:TRS80
folder=$HOME/TRS80
filters=$HOME/.config/trsdrive-filters
printf '%s\n' '- /Replaced/**' '- *.partial' '- .*' '- ~*' '- desktop.ini' >"$filters"

sync() {
    # Without a limit on what may be deleted, as nothing is really gone. If a whole side is empty, it stops anyway
    rclone bisync "$folder" "$remote" --filters-file "$filters" --drive-skip-gdocs \
        --backup-dir1 "$folder/Replaced" --backup-dir2 "$remote/Replaced" \
        --suffix " $(date '+%Y-%m-%d %H%M%S')" --suffix-keep-extension \
        --conflict-resolve newer --conflict-loser delete --max-delete 100 \
        --resilient --recover --max-lock 5m --color NEVER "$@"
}

if [ "${1:-}" = --first ]; then
    sync --resync --resync-mode newer
    exit
fi
sync
result=$?
if [ $result = 7 ]; then # it can't tell any more what changed on which side. Then the newest of each file wins
    sync --resync --resync-mode newer
    result=$?
fi
exit $result
