#!/bin/sh
CFG_FILE="/var/packages/EmbyServer/var/.emby_spk_restart_cfg"
SAVED_KEY=""
SAVED_PORT="8096"

if [ -f "$CFG_FILE" ]; then
    . "$CFG_FILE"
    SAVED_KEY="$API_KEY"
    SAVED_PORT="${PORT:-8096}"
fi

# Localized strings based on DSM language
case "${SYNOPKG_DSM_LANGUAGE}" in
    rus)
        STR_STEP_TITLE="Перезапуск Emby Server (необязательно)"
        STR_ITEM_DESC="Введите ключ API Emby для автоматического перезапуска Emby Server после установки или оставьте поле пустым, чтобы перезапустить вручную позже:"
        STR_KEY_DESC="Ключ API Emby (необязательно)"
        STR_PORT_DESC="HTTP-порт Emby"
        ;;
    *)
        STR_STEP_TITLE="Emby Server Restart (Optional)"
        STR_ITEM_DESC="Enter your Emby API Key to automatically restart Emby Server after installation, or leave blank to restart manually later:"
        STR_KEY_DESC="Emby API Key (Optional)"
        STR_PORT_DESC="Emby HTTP Port"
        ;;
esac

OUT_TARGET="${SYNOPKG_TEMP_LOGFILE:-/dev/stdout}"

cat <<EOF > "$OUT_TARGET"
[
    {
        "step_title": "${STR_STEP_TITLE}",
        "items": [
            {
                "type": "textfield",
                "desc": "${STR_ITEM_DESC}",
                "subitems": [
                    {
                        "key": "wizard_emby_api_key",
                        "desc": "${STR_KEY_DESC}",
                        "defaultValue": "${SAVED_KEY}"
                    },
                    {
                        "key": "wizard_emby_port",
                        "desc": "${STR_PORT_DESC}",
                        "defaultValue": "${SAVED_PORT}"
                    }
                ]
            }
        ]
    }
]
EOF
exit 0
