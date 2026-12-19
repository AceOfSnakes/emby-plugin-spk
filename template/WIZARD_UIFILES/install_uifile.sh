#!/bin/sh
CFG_FILE="/var/packages/EmbyServer/var/.emby_spk_restart_cfg"
SAVED_KEY=""
SAVED_PORT="8096"

if [ -f "$CFG_FILE" ]; then
    . "$CFG_FILE"
    SAVED_KEY="$API_KEY"
    SAVED_PORT="${PORT:-8096}"
fi

OUT_TARGET="${SYNOPKG_TEMP_LOGFILE:-/dev/stdout}"

cat <<EOF > "$OUT_TARGET"
[
    {
        "step_title": "Emby Server Restart (Optional)",
        "items": [
            {
                "type": "textfield",
                "desc": "Enter your Emby API Key to automatically restart Emby Server after installation, or leave blank to restart manually later:",
                "subitems": [
                    {
                        "key": "wizard_emby_api_key",
                        "desc": "Emby API Key (Optional)",
                        "defaultValue": "${SAVED_KEY}"
                    },
                    {
                        "key": "wizard_emby_port",
                        "desc": "Emby HTTP Port",
                        "defaultValue": "${SAVED_PORT}"
                    }
                ]
            }
        ]
    }
]
EOF
exit 0
