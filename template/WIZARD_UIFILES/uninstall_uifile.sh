#!/bin/sh
SCRIPT_DIR=$(dirname "$0")
CFG_FILE="/var/packages/EmbyServer/var/.emby_spk_restart_cfg"
SAVED_KEY=""
SAVED_PORT="8096"

if [ -f "$CFG_FILE" ]; then
    . "$CFG_FILE"
    SAVED_KEY="$API_KEY"
    SAVED_PORT="${PORT:-8096}"
fi

. "${SCRIPT_DIR}/lang/enu.sh"
if [ -n "${SYNOPKG_DSM_LANGUAGE}" ] && [ -f "${SCRIPT_DIR}/lang/${SYNOPKG_DSM_LANGUAGE}.sh" ]; then
    . "${SCRIPT_DIR}/lang/${SYNOPKG_DSM_LANGUAGE}.sh"
fi

OUT_TARGET="${SYNOPKG_TEMP_LOGFILE:-/dev/stdout}"

cat <<EOF > "$OUT_TARGET"
[
    {
        "step_title": "${UNINST_STEP_TITLE}",
        "items": [
            {
                "type": "textfield",
                "desc": "${UNINST_ITEM_DESC}",
                "subitems": [
                    {
                        "key": "wizard_uninst_api_key",
                        "desc": "${KEY_DESC}",
                        "defaultValue": "${SAVED_KEY}"
                    },
                    {
                        "key": "wizard_uninst_port",
                        "desc": "${PORT_DESC}",
                        "defaultValue": "${SAVED_PORT}"
                    }
                ]
            }
        ]
    }
]
EOF
exit 0
