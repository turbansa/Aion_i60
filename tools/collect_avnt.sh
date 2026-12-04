#!/usr/bin/env bash
# collect_avnt.sh — сбор артефактов из смонтированного дампа AVNT (ГУ Aion i60, T51).
#
# Цель: найти звено, которое выставляет ADB-состояние 400000 (у нас рутина AE65
# даёт только 000000 через scos.adb.usb1). Ищем писателей: init-триггеры,
# scos-демон, KitchenSink, usb-конфиги, settings.
#
# Использование (запускается на машине с дампом, НЕ на ГУ):
#   ./collect_avnt.sh /путь/к/смонтированному/AVNT [каталог_вывода]
#
# Результат: каталог avnt_collect/ — его целиком закинуть на GitHub.
# Источник читается только (никаких записей в дамп).
set -u

SRC="${1:?использование: $0 <точка_монтирования_AVNT> [каталог_вывода]}"
OUT="${2:-avnt_collect}"
mkdir -p "$OUT/hits"

if [ ! -d "$SRC" ]; then
    echo "[!] нет каталога: $SRC"; exit 1
fi
echo "[*] AVNT: $SRC -> $OUT"

# --- 1. Все *.rc — триггеры on property: (кто реагирует на sys.usb.* / scos.adb.*) ---
find "$SRC" -type f -name '*.rc' > "$OUT/rc_list.txt" 2>/dev/null
echo "[*] rc-файлов: $(wc -l < "$OUT/rc_list.txt")"
xargs -r -a "$OUT/rc_list.txt" grep -HnE 'scos\.adb|adbd|sys\.usb|usb_gadget|400000' \
    > "$OUT/hits/rc_adb_usb.txt" 2>/dev/null

# --- 2. Все *.prop / build.prop / default.prop — режимы ADB и usb-конфиг ---
find "$SRC" -type f \( -name '*.prop' -o -name 'build.prop' \) > "$OUT/prop_list.txt" 2>/dev/null
xargs -r -a "$OUT/prop_list.txt" grep -HnE 'debuggable|adb|sys\.usb|scos' \
    > "$OUT/hits/props_adb.txt" 2>/dev/null

# --- 3. Текстовые файлы со строкой scos.adb (конфиги, xml, te, джава-сырцы) ---
grep -rIln 'scos\.adb' "$SRC" > "$OUT/text_scos_adb.txt" 2>/dev/null
echo "[*] текстовых файлов со scos.adb: $(wc -l < "$OUT/text_scos_adb.txt")"
grep -rIlnE '\b400000\b' "$SRC" --include='*.rc' --include='*.xml' --include='*.prop' \
    --include='*.conf' --include='*.te' --include='*.json' >> "$OUT/text_scos_adb.txt" 2>/dev/null
sort -u "$OUT/text_scos_adb.txt" -o "$OUT/text_scos_adb.txt"

# --- 4. Бинари (scos-демон, HAL) со строкой scos.adb / scos. — кандидаты на писателя пропа ---
find "$SRC" -type f -size -8M \( -path '*/bin/*' -o -path '*/sbin/*' \) 2>/dev/null |
while IFS= read -r f; do
    if grep -aq 'scos' "$f" 2>/dev/null; then
        echo "$f" >> "$OUT/bin_scos.txt"
        if grep -aq 'scos\.adb' "$f" 2>/dev/null; then
            echo "$f" >> "$OUT/bin_scos_adb.txt"
            strings "$f" 2>/dev/null | grep -E 'scos\.|adb|400000|usb' > "$OUT/hits/strings_$(echo "$f" | tr '/' '_').txt"
        fi
    fi
done
echo "[*] бинарей со 'scos': $(wc -l < "$OUT/bin_scos.txt" 2>/dev/null || echo 0), со 'scos.adb': $(wc -l < "$OUT/bin_scos_adb.txt" 2>/dev/null || echo 0)"

# --- 5. KitchenSink / Syncore APK и SettingsProvider ---
find "$SRC" -type f -iname '*.apk' 2>/dev/null | grep -iE 'kitchen|syncore|scos|settings|eng' \
    > "$OUT/apk_candidates.txt"
find "$SRC" -type f \( -iname '*kitchen*' -o -iname '*syncore*' \) 2>/dev/null >> "$OUT/apk_candidates.txt"
sort -u "$OUT/apk_candidates.txt" -o "$OUT/apk_candidates.txt"

# --- 6. /data: persistent_properties и settings_global.xml (adb_enabled, adb_wifi_enabled) ---
find "$SRC" -type f \( -name 'persistent_properties' -o -name 'settings_global.xml' \
    -o -name 'settings_secure.xml' \) > "$OUT/data_adb_files.txt" 2>/dev/null
xargs -r -a "$OUT/data_adb_files.txt" grep -HnE 'adb' > "$OUT/hits/data_adb.txt" 2>/dev/null

# --- 7. sepolicy: кто имеет право трогать adb/scos-пропы ---
find "$SRC" -type f -name '*.te' 2>/dev/null |
xargs -r grep -lE 'scos|adb' > "$OUT/hits/sepolicy_adb_list.txt" 2>/dev/null

# --- итог ---
echo
echo "=== ИТОГ (что смотреть в первую очередь) ==="
for f in hits/rc_adb_usb.txt hits/props_adb.txt text_scos_adb.txt bin_scos_adb.txt apk_candidates.txt data_adb_files.txt; do
    [ -s "$OUT/$f" ] && echo "  $OUT/$f ($(wc -l < "$OUT/$f") строк)"
done
echo "[*] закинь каталог $OUT на GitHub — разберём и найдём писателя 400000"
