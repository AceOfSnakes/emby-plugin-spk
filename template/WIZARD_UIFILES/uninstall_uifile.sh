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
        "step_title": "Restart Emby Server After Uninstall",
        "items": [
            {
                "type": "textfield",
                "desc": "Emby API Key and Port used to automatically restart Emby Server after uninstalling (clear the API Key field if you prefer to restart manually):",
                "subitems": [
                    {
                        "key": "wizard_uninst_api_key",
                        "desc": "Emby API Key (Optional)",
                        "defaultValue": "${SAVED_KEY}"
                    },
                    {
                        "key": "wizard_uninst_port",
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
