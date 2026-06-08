# Bazén — filtrace + TČ optimalizace — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Monitorovat bazén, řídit filtraci + AquaTemp CF Mini TČ a optimalizovat běh na nejlepší COP (teplý vzduch) při vyhnutí se vysokému tarifu, se zachováním povinného hygienického minima filtrace; vč. obrazovky na SC01 panelu.

**Architecture:** Veškerá HA konfigurace pro bazén žije v jednom **HA package** (`/config/packages/pool.yaml`, ve zdroji `pool/pool_package.yaml`) — helpery, template binary_sensory, history_stats senzor a jedna řídicí automatizace (single source of truth pro stav filtrace + TČ). TČ integrované přes HACS `Afraskai/cfgroup` (CF Group / AquaTemp cloud). Teplota vody primárně ze SONOFF IP65 ZB sondy. Panel = nová LVGL stránka v ESPHome configu.

**Tech Stack:** Home Assistant (YAML packages, Jinja templates, history_stats, template integration, automations), HACS custom integration (cfgroup), ESPHome + LVGL (SC01 panel), deploy přes scp + `ha core check`.

**Spec:** `docs/superpowers/specs/2026-06-08-bazen-filtrace-tc-optimalizace-design.md`

---

## Konvence ověřování (HA-specifické „testy")

Tento projekt nemá unit-test framework. „Test" v každém tasku = jeden z:
- `ssh root@homeassistant.local "ha core check"` → očekává `Configuration check completed successfully!`
- čtení živého stavu entity přes REST (token v `.mcp.json`, helper níže) → očekává konkrétní hodnotu.
- `esphome config sc01_panel/sc01_panel.yaml` (u panelu) → exit 0.

REST helper (používá se v krocích „ověř stav"):
```bash
HATOKEN=$(python3 -c "import json;print(json.load(open('.mcp.json'))['mcpServers']['homeassistant']['headers']['Authorization'].split()[-1])")
hastate() { curl -s -H "Authorization: Bearer $HATOKEN" "http://homeassistant.local:8123/api/states/$1" | python3 -c 'import sys,json;d=json.load(sys.stdin);print(d.get("state"),"|",d.get("attributes",{}).get("friendly_name"))'; }
# použití: hastate sensor.bazen_teplota_vody
```

---

## File Structure

| Soubor | Odpovědnost |
|---|---|
| `pool/pool_package.yaml` | **Celá HA konfigurace bazénu** (helpery, template binary_sensory, history_stats, řídicí automatizace) — deploy → `/config/packages/pool.yaml` |
| `pool/configuration_snippet.yaml` | Jednorázová úprava `configuration.yaml` (povolení packages) + poznámky |
| `pool/deploy.sh` | scp package do `/config/packages/`, povolení packages, `ha core check`, volitelný restart |
| `pool/README.md` | Popis modulu, entity, ladění parametrů |
| `sc01_panel/sc01_panel.yaml` | **Modify** — nová LVGL stránka „Bazén" + nav |

**Rozhodnutí:** Vše v jednom package souboru (ne rozdělené per-doménové includy jako acond/misol). Důvod: `input_number:`/`input_boolean:` jsou v `/config` single-include (zabrané acondem), takže přidání per-key by vyžadovalo restrukturalizaci sdílených includů. Package merguje každou doménu bez kolize a drží feature pohromadě (co se mění spolu, žije spolu). Cena: jednorázové povolení packages v `configuration.yaml`.

---

## Fáze F1 — Předpoklady (akce uživatele + ověření)

> Tyto dva tasky vyžadují proklik v HA/HACS UI (nelze ze scriptu). Worker uživatele navede a poté **ověří** výsledek přes REST. Bez F1 nelze F2 plně validovat (chybí `climate.bazen_tc_bazen_heat_pump`).

### Task 1: Přiřadit + přejmenovat ZB sondu teploty vody

**Files:** žádné v repu (HA UI akce + ověření).

- [ ] **Step 1: Pokyn uživateli (přiřazení sondy)**

Sdělit uživateli, ať v HA provede:
1. Settings → Devices & Services → entita `sensor.0xa4c13807daf5ffff_temperature` (SONOFF „Waterproof IP65 … probe").
2. Přejmenovat **Entity ID** na `sensor.bazen_teplota_vody`, název „Bazén teplota vody".
3. Přiřadit do oblasti (area) „Bazén" (vytvořit, pokud neexistuje).

- [ ] **Step 2: Ověřit, že entita existuje pod novým ID**

Run:
```bash
hastate sensor.bazen_teplota_vody
```
Expected: vypíše číslo (např. `19.6 | Bazén teplota vody`), NE `None`. Pokud `None`, uživatel ještě nepřejmenoval — počkat.

- [ ] **Step 3: Commit** — žádný (jen HA stav). Pokračovat.

---

### Task 2: Nainstalovat HACS cfgroup integraci (AquaTemp CF Mini)

**Files:** žádné v repu (HACS UI + ověření).

- [ ] **Step 1: Pokyn uživateli (HACS instalace)**

Sdělit uživateli:
1. HACS → ⋮ → Custom repositories → URL `https://github.com/Afraskai/cfgroup`, typ **Integration** → Add.
2. HACS → vyhledat „CF Group" / „cfgroup" → Download → restart HA.
3. Settings → Devices & Services → Add Integration → „CF Group / AquaTemp" → zadat **přihlášení z AquaTemp mobilní app** (email/heslo) → vybrat zařízení (CF Mini).
4. Přejmenovat hlavní climate **Entity ID** na `climate.bazen_tc_bazen_heat_pump`.

- [ ] **Step 2: Ověřit climate entitu + senzory**

Run:
```bash
hastate climate.bazen_tc_bazen_heat_pump
curl -s -H "Authorization: Bearer $HATOKEN" "http://homeassistant.local:8123/api/states" \
 | python3 -c 'import sys,json,re;[print(s["entity_id"],"=",s["state"]) for s in json.load(sys.stdin) if re.search("cfgroup|aquatemp|bazen_tc|cf_mini",s["entity_id"],re.I)]'
```
Expected: `climate.bazen_tc_bazen_heat_pump` existuje (stav `heat`/`off`/`idle`); vypíše se sada senzorů (inlet/outlet/ambient/mode/defrost). Pozn. zaznamenat reálná entity_id senzorů (inlet teplota TČ) do README v Tasku 11.

- [ ] **Step 3: Commit** — žádný. F1 hotová.

---

## Fáze F2 — Jádro optimalizace (repo + deploy)

### Task 3: Povolit HA packages + založit prázdný package

**Files:**
- Create: `pool/configuration_snippet.yaml`
- Create: `pool/pool_package.yaml`
- HA: `/config/configuration.yaml` (přidat 2 řádky), `/config/packages/pool.yaml`

- [ ] **Step 1: Vytvořit `pool/configuration_snippet.yaml`**

```yaml
# =============================================================================
# Bazén - jednorázová úprava /config/configuration.yaml
# =============================================================================
# Přidej NA ZAČÁTEK configuration.yaml (pokud blok homeassistant: ještě není):
#
# homeassistant:
#   packages: !include_dir_named packages/
#
# Poté stačí kopírovat pool_package.yaml do /config/packages/pool.yaml
# (vše ostatní – helpery, template, history_stats, automatizace – je v packagi).
# =============================================================================
```

- [ ] **Step 2: Vytvořit `pool/pool_package.yaml` (zatím jen hlavička)**

```yaml
# =============================================================================
# Bazén — filtrace + TČ optimalizace (HA package)
# Deploy: ./pool/deploy.sh  → /config/packages/pool.yaml
# Spec: docs/superpowers/specs/2026-06-08-bazen-filtrace-tc-optimalizace-design.md
# =============================================================================
```

- [ ] **Step 3: Povolit packages na HA + nahrát prázdný package**

Run:
```bash
# přidat homeassistant: packages blok, pokud chybí
ssh root@homeassistant.local 'grep -q "packages: !include_dir_named" /config/configuration.yaml || \
  sed -i "1i homeassistant:\n  packages: !include_dir_named packages/\n" /config/configuration.yaml'
ssh root@homeassistant.local 'mkdir -p /config/packages'
scp -q pool/pool_package.yaml root@homeassistant.local:/config/packages/pool.yaml
ssh root@homeassistant.local 'ha core check'
```
Expected: `Configuration check completed successfully!`

- [ ] **Step 4: Commit**

```bash
git add pool/configuration_snippet.yaml pool/pool_package.yaml
git commit -m "pool: enable HA package + scaffold pool_package"
```

---

### Task 4: Helpery (input_number + input_boolean)

**Files:**
- Modify: `pool/pool_package.yaml`

- [ ] **Step 1: Přidat helpery do `pool/pool_package.yaml`**

Připojit za hlavičku:
```yaml
input_number:
  bazen_cil_teplota:
    name: "Bazén cílová teplota"
    min: 18
    max: 32
    step: 0.5
    unit_of_measurement: "°C"
    icon: mdi:pool-thermometer
    mode: slider
  bazen_filtrace_min_hodiny:
    name: "Bazén filtrace minimum (hygiena)"
    min: 1
    max: 24
    step: 0.5
    unit_of_measurement: "h"
    icon: mdi:clock-check
    mode: slider
  bazen_filtrace_cil_hodiny:
    name: "Bazén filtrace denní cíl"
    min: 1
    max: 24
    step: 0.5
    unit_of_measurement: "h"
    icon: mdi:clock-outline
    mode: slider
  bazen_cop_delta_venek:
    name: "Bazén COP delta (venku ≥ voda +)"
    min: 0
    max: 10
    step: 0.5
    unit_of_measurement: "°C"
    icon: mdi:delta
    mode: slider

input_boolean:
  bazen_auto:
    name: "Bazén automatika"
    icon: mdi:robot
```

- [ ] **Step 2: Deploy + config check**

Run:
```bash
scp -q pool/pool_package.yaml root@homeassistant.local:/config/packages/pool.yaml
ssh root@homeassistant.local 'ha core check'
```
Expected: `Configuration check completed successfully!`

- [ ] **Step 3: Reload helpers + nastavit výchozí hodnoty**

Run:
```bash
ssh root@homeassistant.local 'ha core restart'   # input_* se načtou až po restartu
sleep 45
curl -s -H "Authorization: Bearer $HATOKEN" -X POST "http://homeassistant.local:8123/api/services/input_number/set_value" -H 'Content-Type: application/json' -d '{"entity_id":"input_number.bazen_cil_teplota","value":25}'
curl -s -H "Authorization: Bearer $HATOKEN" -X POST "http://homeassistant.local:8123/api/services/input_number/set_value" -H 'Content-Type: application/json' -d '{"entity_id":"input_number.bazen_filtrace_min_hodiny","value":6}'
curl -s -H "Authorization: Bearer $HATOKEN" -X POST "http://homeassistant.local:8123/api/services/input_number/set_value" -H 'Content-Type: application/json' -d '{"entity_id":"input_number.bazen_filtrace_cil_hodiny","value":8}'
curl -s -H "Authorization: Bearer $HATOKEN" -X POST "http://homeassistant.local:8123/api/services/input_number/set_value" -H 'Content-Type: application/json' -d '{"entity_id":"input_number.bazen_cop_delta_venek","value":2}'
curl -s -H "Authorization: Bearer $HATOKEN" -X POST "http://homeassistant.local:8123/api/services/input_boolean/turn_off" -H 'Content-Type: application/json' -d '{"entity_id":"input_boolean.bazen_auto"}'
```

- [ ] **Step 4: Ověřit helpery**

Run:
```bash
for e in input_number.bazen_cil_teplota input_number.bazen_filtrace_min_hodiny input_number.bazen_filtrace_cil_hodiny input_number.bazen_cop_delta_venek input_boolean.bazen_auto; do hastate $e; done
```
Expected: `25.0`, `6.0`, `8.0`, `2.0`, `off`.

- [ ] **Step 5: Commit**

```bash
git add pool/pool_package.yaml
git commit -m "pool: add config helpers (target temp, filter hours, COP delta, auto)"
```

---

### Task 5: history_stats senzor (odběhané hodiny filtrace dnes)

**Files:**
- Modify: `pool/pool_package.yaml`

- [ ] **Step 1: Přidat sensor do `pool/pool_package.yaml`**

Připojit:
```yaml
sensor:
  - platform: history_stats
    name: "Bazén filtrace dnes"
    unique_id: bazen_filtrace_dnes_h
    entity_id: switch.sonoff_1000bf010d
    state: "on"
    type: time
    start: "{{ today_at('00:00') }}"
    end: "{{ now() }}"
```

- [ ] **Step 2: Deploy + config check**

Run:
```bash
scp -q pool/pool_package.yaml root@homeassistant.local:/config/packages/pool.yaml
ssh root@homeassistant.local 'ha core check'
```
Expected: `Configuration check completed successfully!`

- [ ] **Step 3: Reload + ověřit**

Run:
```bash
curl -s -H "Authorization: Bearer $HATOKEN" -X POST "http://homeassistant.local:8123/api/services/homeassistant/reload_all" -H 'Content-Type: application/json' -d '{}' >/dev/null
sleep 5
hastate sensor.bazen_filtrace_dnes
```
Expected: číslo v hodinách (např. `3.42 | Bazén filtrace dnes`), NE `None`/`unknown`.

- [ ] **Step 4: Commit**

```bash
git add pool/pool_package.yaml
git commit -m "pool: add history_stats sensor for daily filtration hours"
```

---

### Task 6: Template binary_sensory (COP OK, teplé okno, chce topit)

**Files:**
- Modify: `pool/pool_package.yaml`

- [ ] **Step 1: Přidat template do `pool/pool_package.yaml`**

Připojit:
```yaml
template:
  - binary_sensor:
      - name: "Bazén COP OK"
        unique_id: bazen_cop_ok
        icon: mdi:heat-pump
        state: >
          {{ states('sensor.misol_teplota')|float(-99)
             >= states('sensor.bazen_teplota_vody')|float(99)
                + states('input_number.bazen_cop_delta_venek')|float(2) }}

      - name: "Bazén teplé okno"
        unique_id: bazen_teple_okno
        icon: mdi:weather-sunny
        state: >
          {{ states('sensor.misol_teplota')|float(-99)
             >= states('sensor.dnesni_predpoved_max')|float(99) - 3 }}

      - name: "Bazén chce topit"
        unique_id: bazen_chce_topit
        icon: mdi:fire
        state: >
          {{ is_state('input_boolean.bazen_auto','on')
             and states('sensor.bazen_teplota_vody')|float(99)
                 < states('input_number.bazen_cil_teplota')|float(25) - 0.5
             and is_state('binary_sensor.bazen_cop_ok','on')
             and is_state('binary_sensor.bazen_teple_okno','on')
             and is_state('binary_sensor.acond_hdo_blokace','off')
             and states('sensor.bazen_tc_bazen_operating_state') != 'defrost'
             and not is_state('binary_sensor.bazen_tc_bazen_fault','on') }}
```

- [ ] **Step 2: Deploy + config check**

Run:
```bash
scp -q pool/pool_package.yaml root@homeassistant.local:/config/packages/pool.yaml
ssh root@homeassistant.local 'ha core check'
```
Expected: `Configuration check completed successfully!`

- [ ] **Step 3: Reload + ověřit logiku**

Run:
```bash
curl -s -H "Authorization: Bearer $HATOKEN" -X POST "http://homeassistant.local:8123/api/services/homeassistant/reload_all" -H 'Content-Type: application/json' -d '{}' >/dev/null
sleep 5
for e in binary_sensor.bazen_cop_ok binary_sensor.bazen_teple_okno binary_sensor.bazen_chce_topit; do hastate $e; done
hastate sensor.misol_teplota; hastate sensor.bazen_teplota_vody; hastate sensor.dnesni_predpoved_max
```
Expected: binary senzory vrací `on`/`off` (ne `unavailable`). Ručně ověřit konzistenci: `cop_ok` = (misol ≥ voda+2); `chce_topit` musí být `off`, dokud `bazen_auto` je `off`.

- [ ] **Step 4: Commit**

```bash
git add pool/pool_package.yaml
git commit -m "pool: add COP/warm-window/should-heat template binary sensors"
```

---

### Task 7: Řídicí automatizace (single source of truth)

**Files:**
- Modify: `pool/pool_package.yaml`

- [ ] **Step 1: Přidat automatizaci do `pool/pool_package.yaml`**

Připojit. Jedna automatizace řídí filtraci i TČ → žádné konflikty mezi automatizacemi. Anti-short-cycle: vypnutí filtrace až po 30 min běhu.
```yaml
automation:
  - id: bazen_rizeni
    alias: "Bazén - řízení filtrace + TČ"
    mode: single
    trigger:
      - platform: time_pattern
        minutes: "/5"
      - platform: state
        entity_id:
          - binary_sensor.bazen_chce_topit
          - input_boolean.bazen_auto
    condition:
      - condition: state
        entity_id: input_boolean.bazen_auto
        state: "on"
    variables:
      filt_h: "{{ states('sensor.bazen_filtrace_dnes')|float(0) }}"
      min_h: "{{ states('input_number.bazen_filtrace_min_hodiny')|float(6) }}"
      cil_h: "{{ states('input_number.bazen_filtrace_cil_hodiny')|float(8) }}"
      nt: "{{ is_state('binary_sensor.acond_hdo_blokace','off') }}"
      pozde: "{{ now().hour >= 18 }}"
      chce_topit: "{{ is_state('binary_sensor.bazen_chce_topit','on') }}"
      hygiena: "{{ filt_h < min_h and (pozde or nt) }}"
      topup: "{{ filt_h < cil_h and nt }}"
      desired_filter: "{{ chce_topit or hygiena or topup }}"
      filt_on: "{{ is_state('switch.sonoff_1000bf010d','on') }}"
      filt_stable: "{{ (now() - states.switch.sonoff_1000bf010d.last_changed).total_seconds() > 1800 }}"
      heat_on: "{{ is_state('climate.bazen_tc_bazen_heat_pump','heat') }}"
    action:
      # --- filtrace ---
      - choose:
          - conditions: "{{ desired_filter and not filt_on }}"
            sequence:
              - service: switch.turn_on
                target: { entity_id: switch.sonoff_1000bf010d }
          - conditions: "{{ not desired_filter and filt_on and filt_stable }}"
            sequence:
              - service: climate.set_hvac_mode
                target: { entity_id: climate.bazen_tc_bazen_heat_pump }
                data: { hvac_mode: "off" }
              - service: switch.turn_off
                target: { entity_id: switch.sonoff_1000bf010d }
      # --- topení (jen za běhu filtrace) ---
      - choose:
          - conditions: "{{ chce_topit and filt_on and not heat_on }}"
            sequence:
              - service: climate.set_temperature
                target: { entity_id: climate.bazen_tc_bazen_heat_pump }
                data: { temperature: "{{ states('input_number.bazen_cil_teplota')|float(25) }}" }
              - service: climate.set_hvac_mode
                target: { entity_id: climate.bazen_tc_bazen_heat_pump }
                data: { hvac_mode: "heat" }
          - conditions: "{{ not chce_topit and heat_on }}"
            sequence:
              - service: climate.set_hvac_mode
                target: { entity_id: climate.bazen_tc_bazen_heat_pump }
                data: { hvac_mode: "off" }
```

- [ ] **Step 2: Deploy + config check**

Run:
```bash
scp -q pool/pool_package.yaml root@homeassistant.local:/config/packages/pool.yaml
ssh root@homeassistant.local 'ha core check'
```
Expected: `Configuration check completed successfully!`

- [ ] **Step 3: Reload automatizací + ověřit existenci**

Run:
```bash
curl -s -H "Authorization: Bearer $HATOKEN" -X POST "http://homeassistant.local:8123/api/services/automation/reload" -H 'Content-Type: application/json' -d '{}' >/dev/null
sleep 3
hastate automation.bazen_rizeni
```
Expected: `on | Bazén - řízení filtrace + TČ`.

- [ ] **Step 4: Suchý test logiky (auto stále OFF → žádná akce)**

Run:
```bash
hastate input_boolean.bazen_auto   # musí být off
hastate switch.sonoff_1000bf010d   # zaznamenat stav
curl -s -H "Authorization: Bearer $HATOKEN" -X POST "http://homeassistant.local:8123/api/services/automation/trigger" -H 'Content-Type: application/json' -d '{"entity_id":"automation.bazen_rizeni"}'
sleep 3
hastate switch.sonoff_1000bf010d   # NESMÍ se změnit (condition bazen_auto=off zablokuje)
```
Expected: stav filtrace beze změny (automatika zablokována `bazen_auto=off`).

- [ ] **Step 5: Commit**

```bash
git add pool/pool_package.yaml
git commit -m "pool: add single control automation (filtration + heat pump)"
```

---

### Task 8: deploy.sh + README

**Files:**
- Create: `pool/deploy.sh`
- Create: `pool/README.md`

- [ ] **Step 1: Vytvořit `pool/deploy.sh`**

```bash
#!/bin/bash
# =============================================================================
# Bazén - Deploy HA package to Home Assistant via SSH
# Usage: ./deploy.sh [ha_host]
# =============================================================================
set -e
HA_HOST="${1:-homeassistant.local}"
HA_CONFIG="/config"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

echo "=== Deploying Bazén package to ${HA_HOST} ==="
if ! ssh -o ConnectTimeout=3 root@${HA_HOST} "echo ok" > /dev/null 2>&1; then
  echo "ERROR: Cannot connect to root@${HA_HOST}" >&2; exit 1
fi

# Ensure packages enabled
ssh root@${HA_HOST} 'grep -q "packages: !include_dir_named" /config/configuration.yaml || \
  sed -i "1i homeassistant:\n  packages: !include_dir_named packages/\n" /config/configuration.yaml'

# Deploy package
ssh root@${HA_HOST} "mkdir -p ${HA_CONFIG}/packages"
scp -q "${SCRIPT_DIR}/pool_package.yaml" root@${HA_HOST}:${HA_CONFIG}/packages/pool.yaml

echo "Validating HA configuration..."
if ssh root@${HA_HOST} "ha core check" 2>&1 | grep -q "completed successfully"; then
  echo "Configuration valid!"
  read -p "Restart Home Assistant? [y/N] " -n 1 -r; echo
  [[ $REPLY =~ ^[Yy]$ ]] && ssh root@${HA_HOST} "ha core restart" && echo "Restarting..."
else
  echo "WARNING: Configuration check had issues:"; ssh root@${HA_HOST} "ha core check" 2>&1
fi
echo "=== Deploy complete ==="
```

- [ ] **Step 2: Vytvořit `pool/README.md`**

```markdown
# Bazén — filtrace + TČ optimalizace

Řízení filtrace (GLONG FCP-250S ~4 m³/h efektivně, bazén ~18 m³) a tepelného
čerpadla AquaTemp CF Mini (CF Group cloud, HACS Afraskai/cfgroup) s optimalizací
na COP (teplý vzduch) + vyhnutí se vysokému tarifu, se zachováním hygienického
minima filtrace. TČ topí jen za běhu filtrace (sdílený okruh).

## Soubory
- `pool_package.yaml` — celý HA package → `/config/packages/pool.yaml` (helpery,
  template binary_sensory, history_stats, řídicí automatizace).
- `configuration_snippet.yaml` — jednorázové povolení packages v configuration.yaml.
- `deploy.sh` — scp + `ha core check`.

## Entity
| Role | Entita |
|---|---|
| Filtrace | `switch.sonoff_1000bf010d` |
| Teplota vody | `sensor.bazen_teplota_vody` (SONOFF IP65 sonda) |
| TČ | `climate.bazen_tc_bazen_heat_pump` (+ cfgroup senzory inlet/outlet/ambient/defrost) |
| Venku (COP) | `sensor.misol_teplota` |
| Forecast max | `sensor.dnesni_predpoved_max` |
| Tarif HDO | `binary_sensor.acond_hdo_blokace` (on = vysoký) |
| Hodiny filtrace dnes | `sensor.bazen_filtrace_dnes` |

## Helpery (ladění z panelu/UI)
- `input_number.bazen_cil_teplota` (25 °C)
- `input_number.bazen_filtrace_min_hodiny` (6 h, hygiena – poběží vždy)
- `input_number.bazen_filtrace_cil_hodiny` (8 h, denní cíl)
- `input_number.bazen_cop_delta_venek` (2 °C, venku ≥ voda + delta)
- `input_boolean.bazen_auto` (master automatika; OFF = jen ruční)

## Logika (automation `bazen_rizeni`, každých 5 min)
1. Hygiena (vždy): `filtrace_dnes < min_h` a (NT nebo po 18:00) → filtrace ON.
2. Topení (oportunisticky): voda < cíl−0,5 ∧ COP OK ∧ teplé okno ∧ NT → TČ Heat + filtrace.
3. Dofiltrování: `filtrace_dnes < cil_h` ∧ NT → filtrace ON.
- Anti-short-cycle: vypnutí filtrace až po 30 min běhu.

## Deploy
`./pool/deploy.sh`
```

- [ ] **Step 3: chmod + commit**

```bash
chmod +x pool/deploy.sh
git add pool/deploy.sh pool/README.md
git commit -m "pool: add deploy script and README"
```

---

### Task 9: Živý end-to-end test optimalizace (zapnout automatiku)

**Files:** žádné (živé ověření).

- [ ] **Step 1: Zapnout automatiku a sledovat reakci**

Run:
```bash
curl -s -H "Authorization: Bearer $HATOKEN" -X POST "http://homeassistant.local:8123/api/services/input_boolean/turn_on" -H 'Content-Type: application/json' -d '{"entity_id":"input_boolean.bazen_auto"}'
curl -s -H "Authorization: Bearer $HATOKEN" -X POST "http://homeassistant.local:8123/api/services/automation/trigger" -H 'Content-Type: application/json' -d '{"entity_id":"automation.bazen_rizeni"}'
sleep 5
for e in binary_sensor.bazen_chce_topit sensor.bazen_filtrace_dnes switch.sonoff_1000bf010d climate.bazen_tc_bazen_heat_pump; do hastate $e; done
```
Expected: stav odpovídá logice — ověřit ručně proti aktuálním podmínkám:
- Pokud voda < 24,5 ∧ venku ≥ voda+2 ∧ jsme v teplém okně ∧ NT → `chce_topit=on`, filtrace `on`, `climate.bazen_tc_bazen_heat_pump=heat`.
- Pokud `filtrace_dnes < 6` ∧ (NT/po 18:00) → filtrace `on` i bez topení.
- Jinak (vše splněno, voda na cíli) → filtrace se po 30 min vypne, TČ `off`.

- [ ] **Step 2: Zaznamenat výsledek + případně doladit prahy**

Zapsat pozorování (kdy se zaplo/vyplo) uživateli; nabídnout doladění `bazen_cop_delta_venek` / `min_hodiny` přes panel.

- [ ] **Step 3: Commit** — žádný (jen runtime). F2 hotová.

---

## Fáze F3 — Obrazovka „Bazén" na SC01 panelu

> Panel config `sc01_panel/sc01_panel.yaml` je velký LVGL soubor s existujícími stránkami (světla/žaluzie, meteo, TČ). Tasky níže **kopírují idiom existující meteo stránky** (karty/dlaždice + on_value lambdy) — před psaním přečíst existující stránku jako vzor.

### Task 10: Nová LVGL stránka „Bazén"

**Files:**
- Modify: `sc01_panel/sc01_panel.yaml`

- [ ] **Step 1: Přečíst vzor existujících stránek**

Run:
```bash
grep -nE "id: page_(meteo|blinds|tc|lights)|pages:|^  - id: page" sc01_panel/sc01_panel.yaml | head
```
Prostudovat strukturu jedné karty na meteo stránce (label + value + jednotka) a způsob bindování (`lvgl.label.update` v intervalu / on_value triggerech sensorů). Nová stránka MUSÍ matchovat tento idiom (rozměry, barvy, fonty).

- [ ] **Step 2: Přidat stránku `page_pool`**

Přidat novou stránku do `pages:` se 6 dlaždicemi (rozvržení dle meteo karet — stejné `width/height/bg_color/font`):
1. **Voda** — velká hodnota ← `sensor.bazen_teplota_vody` (°C) + malý cíl ← `input_number.bazen_cil_teplota`.
2. **TČ** — stav ← `climate.bazen_tc_bazen_heat_pump` (Heat/Off/Defrost) + příkon (cfgroup power senzor, entity_id z Tasku 2).
3. **Venku** — ← `sensor.misol_teplota` + ikona COP ← `binary_sensor.bazen_cop_ok`.
4. **Filtrace** — stav ← `switch.sonoff_1000bf010d` + „X / Y h" ← `sensor.bazen_filtrace_dnes` / `input_number.bazen_filtrace_cil_hodiny`.
5. **Tarif** — NT/VT ← `binary_sensor.acond_hdo_blokace` (on=VT, červená).
6. **Ovládání** — tlačítka: toggle filtrace (`switch.toggle`), toggle automatika (`input_boolean.toggle bazen_auto`), boost topení (climate set heat + cíl).

Bindování přes ESPHome `homeassistant` text/sensor entity + `on_value` lambda `lvgl.label.update` (přesně jako meteo dlaždice). Pro každou HA entitu přidat odpovídající `text_sensor:`/`sensor:` `platform: homeassistant` (pokud ještě v configu není).

- [ ] **Step 3: Zapojit do navigace**

Najít nav cyklus (memory: „Nav fixed to cycle only 4 main pages") a přidat `page_pool` do cyklu (světla/žaluzie → meteo → TČ → **bazén** → zpět).

- [ ] **Step 4: Validovat ESPHome config**

Run:
```bash
cd sc01_panel && esphome config sc01_panel.yaml >/tmp/poolcfg.log 2>&1; echo "EXIT=$?"; tail -5 /tmp/poolcfg.log
```
Expected: `EXIT=0`.

- [ ] **Step 5: Commit**

```bash
git add sc01_panel/sc01_panel.yaml
git commit -m "panel: add Bazén screen (water/HP/outdoor/filtration/tariff/controls)"
```

- [ ] **Step 6: Flash (akce uživatele / dohodnout)**

Panel se NEFLASHUJE automaticky (memory). Sdělit uživateli příkaz:
```bash
cd sc01_panel && esphome run sc01_panel.yaml
# po flashi: pkill -9 -f esphome   (uvolnit API sloty)
```

---

### Task 11: Doplnit reálná cfgroup entity_id do README

**Files:**
- Modify: `pool/README.md`

- [ ] **Step 1: Zjistit reálná cfgroup senzor entity_id**

Run:
```bash
curl -s -H "Authorization: Bearer $HATOKEN" "http://homeassistant.local:8123/api/states" \
 | python3 -c 'import sys,json,re;[print(s["entity_id"]) for s in json.load(sys.stdin) if re.search("bazen_tc|cfgroup|aquatemp",s["entity_id"],re.I)]'
```

- [ ] **Step 2: Doplnit konkrétní entity_id (inlet/outlet/ambient/defrost/power) do tabulky entit v `pool/README.md`** (nahradit obecné „cfgroup senzory" reálnými ID).

- [ ] **Step 3: Commit**

```bash
git add pool/README.md
git commit -m "pool: document actual cfgroup entity ids"
```

---

### Task 12: Lovelace dashboard do HA (telefon/web)

**Files:**
- Create: `pool/dashboard_bazen.yaml`

> Vzor: `acond/dashboard_acond.yaml`, `misol/dashboard_meteo.yaml` (raw Lovelace YAML k vložení přes UI → Edit Dashboard → Raw configuration editor, nebo jako nová view).

- [ ] **Step 1: Vytvořit `pool/dashboard_bazen.yaml`**

```yaml
# =============================================================================
# Bazén - Lovelace view (vlož přes UI: Dashboard → Edit → Raw config / nová view)
# =============================================================================
title: Bazén
path: bazen
icon: mdi:pool
cards:
  - type: thermostat
    entity: climate.bazen_tc_bazen_heat_pump
    name: Tepelné čerpadlo

  - type: glance
    title: Stav
    columns: 3
    entities:
      - entity: sensor.bazen_teplota_vody
        name: Voda
      - entity: sensor.bazen_tc_bazen_ambient_temperature
        name: Venku (TČ)
      - entity: sensor.bazen_tc_bazen_inlet_temperature
        name: Inlet
      - entity: sensor.bazen_tc_bazen_operating_state
        name: Režim TČ
      - entity: sensor.bazen_tc_bazen_cloud_status
        name: Cloud
      - entity: binary_sensor.bazen_tc_bazen_fault
        name: Porucha

  - type: entities
    title: Filtrace + tarif
    entities:
      - entity: switch.sonoff_1000bf010d
        name: Filtrace
      - entity: sensor.bazen_filtrace_dnes
        name: Filtrace dnes (h)
      - entity: input_number.bazen_filtrace_cil_hodiny
        name: Denní cíl (h)
      - entity: input_number.bazen_filtrace_min_hodiny
        name: Minimum / hygiena (h)
      - entity: binary_sensor.acond_hdo_blokace
        name: Vysoký tarif (HDO)
      - entity: binary_sensor.bazen_cop_ok
        name: COP OK
      - entity: binary_sensor.bazen_teple_okno
        name: Teplé okno
      - entity: binary_sensor.bazen_chce_topit
        name: Chce topit

  - type: entities
    title: Řízení
    entities:
      - entity: input_boolean.bazen_auto
        name: Automatika
      - entity: input_number.bazen_cil_teplota
        name: Cílová teplota vody
      - entity: input_number.bazen_cop_delta_venek
        name: COP delta (venku ≥ voda +)

  - type: history-graph
    title: Teplota vody + filtrace (24 h)
    hours_to_show: 24
    entities:
      - entity: sensor.bazen_teplota_vody
      - entity: sensor.bazen_tc_bazen_inlet_temperature
      - entity: switch.sonoff_1000bf010d
```

- [ ] **Step 2: Ověřit YAML validitu**

Run:
```bash
python3 -c "import yaml,sys; yaml.safe_load(open('pool/dashboard_bazen.yaml')); print('YAML OK')"
```
Expected: `YAML OK`.

- [ ] **Step 3: Pokyn uživateli k importu**

Sdělit: HA → Dashboard → Edit (⋮) → buď „Raw configuration editor" (vložit jako novou view do `views:`), nebo vytvořit novou dashboard a vložit. Ověřit, že karty renderují (climate, glance, entities, history-graph).

- [ ] **Step 4: Commit**

```bash
git add pool/dashboard_bazen.yaml
git commit -m "pool: add Lovelace dashboard (thermostat, status, filtration, controls)"
```

---

## Self-Review (proti specu)

- **§1 hardware / objemy** → zachyceno v README + komentářích (Task 8). ✓
- **§2 entity** → použité v Tasku 6/7/10; ZB sonda (Task 1), cfgroup (Task 2). ✓
- **§3.1 cfgroup integrace** → Task 2. ✓
- **§3.2 helpery/template/history_stats/automatizace** → Tasky 4–7. ✓
- **§3.3 panel** → Task 10. ✓
- **§4 řídicí logika (3 priority + pojistky)** → Task 7 (hygiena/topení/dofiltrování, anti-short-cycle 30 min, hystereze 0,5 °C). Defrost gate vyřešen: `chce_topit` (Task 6) obsahuje `operating_state != 'defrost'` + `fault` off (reálná cfgroup ID ověřena live testem 2026-06-08). ✓
- **§7 fáze F1/F2/F3** → mapováno na Tasky 1–2 / 3–9 / 10–11. ✓
- **§8 verifikace** → pokryto kroky „ověř stav" + Task 9 (e2e) + Task 10 step 4. ✓
- **Placeholder scan** → bez TBD; jediná odložená konkrétnost (cfgroup entity_id) má explicitní task (11) a discovery krok. ✓
- **Type/název konzistence** → `sensor.bazen_filtrace_dnes` (history_stats name „Bazén filtrace dnes" → slug `bazen_filtrace_dnes`) použito konzistentně v Tasku 5/7/10. `climate.bazen_tc_bazen_heat_pump`, `sensor.bazen_teplota_vody` konzistentní. ✓

**Reálná cfgroup entity_id (ověřeno live testem 2026-06-08, TČ online ~80 s po zapnutí filtrace):**
- `climate.bazen_tc_bazen_heat_pump` (hvac_modes off/heat, target step 0,5, max 40)
- `switch.bazen_tc_bazen_power`
- `sensor.bazen_tc_bazen_inlet_temperature` (voda do TČ), `..._outlet_temperature`, `..._ambient_temperature`, `..._coil_temperature`, `..._exhaust_temperature`
- `sensor.bazen_tc_bazen_operating_state` (string: „heating"/„idle"/„defrost"), `..._operating_mode` (číslo), `..._target_temperature`, `..._cloud_status` (online/offline)
- `binary_sensor.bazen_tc_bazen_fault`
