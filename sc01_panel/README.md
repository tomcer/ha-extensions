# SC01 Panel — stolní HA ovladač

Panlee SC01 Plus (= **WT32-SC01 Plus**: ESP32-S3, 3,5" 480×320 ST7796 i80, dotyk FT6336)
jako stolní ovladač Home Assistant. Firmware **ESPHome + LVGL**, nativní HA API.

## Obrazovky

Swipe doleva/doprava přepíná stránky:

1. **Světla & žaluzie** (výchozí) — stmívání obyvák/jídelna/podhled (slidery), toggly pokojů
   dětí (Kuba/Tomík/Holky), žaluzie: vše roztáhnout/zatáhnout + přízemí/patro/pracovna ▲▼.
2. **Meteo** (Misol) — teplota, vlhkost, tlak, světlo, UV, déšť.
3. **Tepelné čerpadlo** (Acond) — TUV stav + boost toggle + žádaná TUV slider; místnost,
   výstup/zpátečka, příkon. *(Řízení jen přes HA helpery, ne přímý Modbus — viz acond projekt.)*

4. *(budoucí)* Závlaha — přidat jako další `page_*` v `lvgl:`.

## První flash

```bash
cd sc01_panel
cp secrets.yaml.example secrets.yaml      # vyplň wifi/API/OTA
# vygeneruj API klíč:
openssl rand -base64 32                    # → api_encryption_key v secrets.yaml

# instalace esphome (jednou):
python3 -m venv .esphome-venv && source .esphome-venv/bin/activate
pip install esphome

# validace bez HW:
esphome config sc01_panel.yaml

# flash přes USB-C (poprvé), pak už OTA:
esphome run sc01_panel.yaml
```

Po flashnutí: v HA se objeví zařízení **SC01 Panel** (ESPHome integrace). Entita
`light.sc01_panel_podsviceni` umožní ovládat jas displeje z HA.

## Mapování na HA entity

| UI prvek | HA entita | akce |
|----------|-----------|------|
| Obyvák/Jídelna/Podhled slider | `light.obyvak_strop` / `light.jidelna_ch1` / `light.bled_podhled` | `light.turn_on brightness_pct` |
| Kuba/Tomík/Holky toggle | `light.pokoje_kluci_l1` / `_l2` / `light.pokoj_holky` | `light.toggle` |
| Vše roztáhnout/zatáhnout | `cover.vsecny_zaluzie` | `cover.open_cover` / `close_cover` |
| Přízemí/Patro/Pracovna ▲▼ | `cover.zaluzie_prizemi` / `zaluzie_patro` / `senzor_..._zaluzie_pracovna` | `cover.open_cover` / `close_cover` |
| Meteo | `sensor.misol_*` | read-only |
| TUV boost | `input_boolean.acond_dhw_boost` | `input_boolean.toggle` |
| Žádaná TUV | `input_number.acond_dhw_temp_target` | `input_number.set_value` |

## Hardware pinout

i80 bus: dc=GPIO0, wr=GPIO47, data=[9,46,3,8,18,17,16,15], reset=GPIO4.
Touch FT6336 I2C: sda=GPIO6, scl=GPIO5, int=GPIO7. Podsvícení: GPIO45 (ledc PWM).
Strapping piny (0/3/45/46) mají `ignore_strapping_warning`.
Display: ST7796, bgr, invert_colors, swap_xy (landscape 480×320).

## Přidání 4. obrazovky (závlaha)

V `lvgl: → pages:` přidej nový `- id: page_zavlaha` se stejnou strukturou jako
`page_tc`. Swipe navigace funguje automaticky (page.next/previous přes všechny pages).
Pro cyklické přetočení přidej `page_wrap: true` k pages.

## Pozn. / troubleshooting

- ESPHome ≥ 2024.6 (LVGL). i80 bus nativní (PR#8230 v mainline).
- Verze 2024.10 historicky rozbila touch na WT32-SC01 — když dotyk nereaguje, zkus jinou verzi.
- Barvy špatně → zkontroluj `color_order: bgr` + `invert_colors: true`.
- Dotyk posunutý/zrcadlený → lad `touchscreen: transform` (swap_xy/mirror_x/mirror_y).
- České znaky chybí → glyf set ve `font:` (proměnná `czech_glyphs`).
