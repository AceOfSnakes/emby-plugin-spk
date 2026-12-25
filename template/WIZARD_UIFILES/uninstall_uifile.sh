#!/bin/sh
CFG_FILE="/var/packages/EmbyServer/var/.emby_spk_restart_cfg"
SAVED_KEY=""
SAVED_PORT="8096"

if [ -f "$CFG_FILE" ]; then
    . "$CFG_FILE"
    SAVED_KEY="$API_KEY"
    SAVED_PORT="${PORT:-8096}"
fi

SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
[ -f "${SCRIPT_DIR}/lang/enu.sh" ] && . "${SCRIPT_DIR}/lang/enu.sh"
[ -n "$SYNOPKG_DSM_LANGUAGE" ] && [ -f "${SCRIPT_DIR}/lang/${SYNOPKG_DSM_LANGUAGE}.sh" ] && . "${SCRIPT_DIR}/lang/${SYNOPKG_DSM_LANGUAGE}.sh"

OUT_TARGET="${SYNOPKG_TEMP_LOGFILE:-/dev/stdout}"

cat <<EOF > "$OUT_TARGET"
[
    {
        "step_title": "${STR_UNINST_STEP_TITLE}",
        "items": [
            {
                "type": "textfield",
                "desc": "${STR_UNINST_ITEM_DESC}",
                "subitems": [
                    {
                        "key": "wizard_uninst_api_key",
                        "desc": "${STR_KEY_DESC}",
                        "defaultValue": "${SAVED_KEY}"
                    },
                    {
                        "key": "wizard_uninst_port",
                        "desc": "${STR_PORT_DESC}",
                        "defaultValue": "${SAVED_PORT}"
                    }
                ]
            }
        ]
    }
]
