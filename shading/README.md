# Shading - forecast-driven žaluzie + markýza

Predikativní stínění pro letní přehřívání. Místo čekání na vnitřní teplotu spouští
stínění na základě OWM předpovědi maxima na den.

## Soubory

- `template_sensors_shading.yaml` — drop do `/config/templates/`
  - `sensor.dnesni_predpoved_max` (trigger-based, hourly + on HA start)
  - `binary_sensor.dnes_horko` (forecast > 27 °C)
  - `binary_sensor.loznice_prehriva` (Meter Pro CO2 A7 > 24 °C, fail-safe override)
  - `binary_sensor.slunce_na_jizni_fasadu` (Hue Motion South lux > 15k)
  - `binary_sensor.slunce_na_zapadni_fasadu_v2` (sun azimut 200-285° + el > 8° + Misol lux > 8k)

## Logika

```
Jih:
  dnes_horko (forecast max > 27)
    AND slunce_na_jizni_fasadu (Hue South lux > 15k)
    AND jizni wind_alarm OFF
  => set_cover_position 0

Západ + Markýza:
  (dnes_horko OR loznice_prehriva)   ← bedroom override
    AND slunce_na_zapadni_fasadu_v2
    AND zapadni wind_alarm OFF (+ markýza: all rain/wind/storm safety)
  => set_cover_position 0 / open markýza
```

Reopen při sunsetu, noční zavírání drží existující "Zaluzie vecer zatahnout".
Markýza se zatahuje když sun mimo fasádu (binary OFF + 30 min), nezávisle na sunsetu.

## Předpoklady (entity v HA)

- `weather.forecast_domov` — OWM integrace s daily forecast
- `sensor.huemotion_lux_south_illuminance` — Philips Hue Outdoor Motion na jižní fasádě
- `sensor.misol_osvetleni` — Misol meteostanice (střešní lux)
- `sensor.meter_pro_co2_a7_teplota` — SwitchBot Meter Pro CO2 A7 v ložnici (přes Matter bridge Hub 2)
- `switch.{jizni,zapadni}_fasada_virtual_wind_alarm` — KNX free@home wind alarmy

## Hardware doporučení

Pro **plnou symetrii a maximální spolehlivost** koupit druhý Hue Outdoor Motion
na západní fasádu — vznikne `sensor.huemotion_lux_west_illuminance` a template
západního senzoru se zjednoduší na:

```yaml
state: "{{ states('sensor.huemotion_lux_west_illuminance') | int(0) > 15000 }}"
```

(Současný azimut+Misol fallback řeší root cause "střešní lux není fasádní lux"
jen částečně.)

## Související automatizace v `/config/automations.yaml`

Tyto ID byly upraveny (nejsou v repu, popis pro reference):

| ID | Alias | Změna |
|---|---|---|
| 1777973646801 | Jih - letní stínění | brightness_alarm → slunce_na_jizni_fasadu + dnes_horko; smazány Acond/Misol thresholdy |
| 1777973646802 | Jih - po stínění otevřít | brightness_alarm OFF 30min → sun event=sunset |
| 1777975008801 | Západ - letní stínění | slunce_na_zapadni_fasadu → _v2 + dnes_horko; smazány Acond/Misol thresholdy |
| 1777975008802 | Západ - po stínění otevřít | binary OFF 30min → sun event=sunset |
| 1777975008804 | Markýza - vysunout | slunce_na_zapadni_fasadu → _v2 + dnes_horko; smazána Acond podmínka |
| 1777975008806 | Markýza - zatáhnout po západu | slunce_na_zapadni_fasadu → _v2 (jen rename) |
| 1777975008802 | Západ - po stínění otevřít | + cílový blind cover.fr_okno (pro sunset reopen v lock módu) |
| 1777975008803 | Západ - vítr bezpečnost | + cílový blind cover.fr_okno |
| 1777975008805 | Markýza - zatáhnout | + trigger lock=locked |
| 1778500001000 | Zámek zamčen - zhasnout dům | NEW: lock=locked + denní (6-22) → vypne ostatni+deti světla, Daikin, soundbar, TV |
| 1778500002000 | Zámek odemčen v noci - chodba | NEW: lock=unlocked + sun below horizon → zapne svetlo_chodba_dole |
| 1778500003000 | Západ - shading fr.okno když zamčeno | NEW: lock=locked + (dnes_horko OR loznice_prehriva) + sun on west → close fr.okno (markýza se v lock módu nevysouvá) |
| 1778500004000 | Hub 2 tlačítko 1 (ON) | NEW: stisk → close cover.vsecny_zaluzie + retract markýza |
| 1778500005000 | Hub 2 tlačítko 2 (OFF) | NEW: stisk → open cover.vsecny_zaluzie (markýza beze změny) |

## Pozadí (root causes řešené tímto designem)

1. **KNX jižní brightness alarm rozbitý** (`switch.jizni_fasada_virtual_brightness_alarm`
   7 dní v kuse OFF, 0 změn) → jih se nikdy nestínil. Řešení: použít existující
   Hue South lux místo KNX čidla.

2. **Misol střešní lux jako proxy pro západní fasádní insolaci selhával** —
   23.5.2026 v 16:01 propad 30k → 8.7k během 30s (oblačnost přes zenit) zhasl
   `slunce_na_zapadni_fasadu`, žaluzije se v 16:45 otevřely a 4 hodiny pak slunce
   pražilo nechráněně na ložnici. Řešení: lower lux floor 8k + azimut/elevation
   guard; cílově Hue Outdoor na západní fasádu.

3. **Reaktivní teplotní threshold** (Acond v místnosti > 22°C) se aktivoval pozdě —
   v chladná-rána-horké-dny začalo stínění až kolem 11:30, kdy už místnosti
   natápěly. Řešení: forecast-driven (predikativní) — stínit od rána pokud
   předpověď > 27 °C, nezávisle na aktuální vnitřní teplotě.
