# ha_vrt — Modbus větev (vrt + závlaha) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Připojit RS485/Modbus větev (čerpadlo Pumpa e-line Drive + relé EBYTE pro závlahu) do Home Assistant Green přes ZLAN 7110M gateway a zprovoznit entity (fáze 1).

**Architecture:** Nativní HA Modbus integrace (split-config YAML), jeden Modbus TCP hub → ZLAN gateway (`192.168.5.36:502`) → RTU sběrnice se dvěma slave (měnič adr. 1, EBYTE adr. 2). Nasazení přes `deploy.sh` (SSH scp na `/config`, `ha core check`). Vzor = `/data/projects/tomcer/ha_extensions/acond`.

**Tech Stack:** Home Assistant OS, Modbus integrace (YAML), `mbpoll` (bench CLI), SSH/scp, HA CLI (`ha core check`/`restart`).

## Global Constraints

- Cílový HA: `root@homeassistant.local` = `192.168.5.22`, config v `/config`. SSH klíč autorizovaný.
- Modbus hub: TCP, host `!secret vrt_host` (= `192.168.5.36`), port `502`.
- Sběrnice: **9600 8N1**, sdílená. Slave adresy: **měnič = 1**, **EBYTE = 2** (bez kolize).
- Měnič registry = holding (read FC3 `-t 3`, write FC6). EBYTE: relé = coil (`-t 0`), DI = discrete (`-t 1`), AI = input register (`-t 4`).
- Vypínání čerpadla = **pouze Modbus** (0x2000: 1=běh, 6=volné zast., 7=reset). Žádná HW blokace.
- `mbpoll` používej vždy s `-0` (zero-based adresování → adresa = raw číslo registru).
- Convention: soubory `*_vrt.yaml`, split-config include do `/config/{modbus,templates}`.
- Fáze 1 = vystavit + ověřit entity. Automatizace/alarmy = mimo rozsah (fáze 2).
- Nikdy nedávej tajemství (token/heslo) literálně do příkazu; `secrets.yaml` je v `.gitignore`.

---

## Poznámka k bench stavu (2026-07-06)

- `mbpoll` dostupný v `/usr/bin/mbpoll`. HA `192.168.5.22:8123` dosažitelná z workstationu.
- ⚠️ **`192.168.5.36:502` aktuálně odmítá spojení** — ZLAN musí být napájený, na WiFi a v režimu
  **Modbus TCP↔RTU gateway** (TCP server, port 502). Task 1 je gate; bez něj Task 3+ nelze bench-ověřit.
- EBYTE je na stole připojený k ZLAN. Měnič zatím není na sběrnici (šachta) → Task 6 se **autoří teď**,
  **ověří** až po zadrátování.

---

## File Structure

```
ha_vrt/
  deploy.sh                    # SSH scp na /config + ha core check + volitelný restart
  secrets.yaml.example         # vrt_host: 192.168.5.36
  .gitignore                   # secrets.yaml, logy
  README.md                    # topologie, wiring, adresy, postup nasazení
  REGISTER_MAP.md              # kompletní registry: měnič + EBYTE (+ zjištěné bench hodnoty)
  modbus_vrt.yaml              # → /config/modbus/  — hub + sensors/switches (EBYTE + měnič)
  template_sensors_vrt.yaml    # → /config/templates/ — stav běhu / poruchy jako text
  dashboard_vrt.yaml           # Lovelace karta pro ověření entit
```

---

### Task 1: Bench gate — ZLAN gateway dostupný a v Modbus režimu

**Files:** žádné (ověření prostředí + zápis zjištění do `REGISTER_MAP.md` v Tasku 4).

**Interfaces:**
- Produces: potvrzený TCP endpoint `192.168.5.36:502` v gateway režimu pro všechny další tasky.

- [ ] **Step 1: Ověř dosažitelnost TCP portu**

Run:
```bash
timeout 4 bash -c 'cat </dev/null >/dev/tcp/192.168.5.36/502 && echo OPEN' || echo REFUSED
```
Expected: `OPEN`. Pokud `REFUSED` → majitel: zapnout ZLAN, připojit na WiFi (`192.168.5.36`),
v jeho web UI nastavit **Work Mode = TCP Server**, **port 502**, RS485 **9600/8/N/1**,
**Protocol/Transfer = Modbus TCP↔RTU (gateway)**. Bez `OPEN` NEPOKRAČUJ.

- [ ] **Step 2: Ověř, že gateway odpovídá na Modbus (probe libovolného slave)**

Run:
```bash
mbpoll -0 -m tcp -a 2 -t 0 -r 0 -c 1 -1 192.168.5.36
```
Expected: buď hodnota coilu (EBYTE odpoví), nebo `Timeout` (gateway žije, slave zatím ne).
`Connection refused` = gateway režim/port špatně → zpět na Step 1.

---

### Task 2: Repo scaffolding — deploy.sh, secrets, README, .gitignore

**Files:**
- Create: `ha_vrt/deploy.sh`, `ha_vrt/secrets.yaml.example`, `ha_vrt/README.md`
- Modify: `ha_vrt/.gitignore` (už existuje)

**Interfaces:**
- Produces: `deploy.sh [ha_host]` — scp `modbus_vrt.yaml`→`/config/modbus/`, `template_sensors_vrt.yaml`→`/config/templates/`, `ha core check`, volitelný restart.

- [ ] **Step 1: Napiš `deploy.sh`** (vzor `ha_extensions/acond/deploy.sh`)

```bash
#!/bin/bash
# Deploy ha_vrt (Modbus vrt+závlaha) to Home Assistant via SSH
# Usage: ./deploy.sh [ha_host]   (default homeassistant.local)
set -e
HA_HOST="${1:-homeassistant.local}"
HA_CONFIG="/config"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

echo "=== Deploying ha_vrt to ${HA_HOST} ==="
if ! ssh -o ConnectTimeout=3 root@${HA_HOST} "echo ok" >/dev/null 2>&1; then
  echo "ERROR: Cannot connect to root@${HA_HOST}" >&2; exit 1
fi

ssh root@${HA_HOST} "mkdir -p ${HA_CONFIG}/modbus ${HA_CONFIG}/templates"
scp -q "${SCRIPT_DIR}/modbus_vrt.yaml"           root@${HA_HOST}:${HA_CONFIG}/modbus/
scp -q "${SCRIPT_DIR}/template_sensors_vrt.yaml"  root@${HA_HOST}:${HA_CONFIG}/templates/

if ! ssh root@${HA_HOST} "grep -q vrt_host ${HA_CONFIG}/secrets.yaml 2>/dev/null"; then
  echo "WARNING: vrt_host chybí v secrets.yaml!"
  echo "  ssh root@${HA_HOST} 'echo \"vrt_host: \\\"192.168.5.36\\\"\" >> ${HA_CONFIG}/secrets.yaml'"
fi

echo "Validating HA configuration..."
if ssh root@${HA_HOST} "ha core check" 2>&1 | grep -q "successful"; then
  echo "Configuration valid!"
  read -p "Restart Home Assistant? [y/N] " -n 1 -r; echo
  [[ $REPLY =~ ^[Yy]$ ]] && ssh root@${HA_HOST} "ha core restart" && echo "Restarting..."
else
  echo "WARNING: config check issues:"; ssh root@${HA_HOST} "ha core check" 2>&1
fi
echo "=== Deploy complete ==="
```

- [ ] **Step 2: Napiš `secrets.yaml.example`**

```yaml
# Zkopíruj na HA do /config/secrets.yaml (nebo přidej řádek). NECOMMITovat reálný soubor.
vrt_host: "192.168.5.36"
```

- [ ] **Step 3: Napiš `README.md`** (topologie z §3 specu, tabulka adres z §4, postup: uprav secrets → `./deploy.sh` → ověř entity). Odkaž spec a REGISTER_MAP.md.

- [ ] **Step 4: `chmod +x deploy.sh` a commit**

```bash
cd /data/projects/tomcer/ha_vrt
chmod +x deploy.sh
git add deploy.sh secrets.yaml.example README.md .gitignore
git commit -m "Add deploy.sh, secrets example a README pro ha_vrt"
```

---

### Task 3: Bench-ověř EBYTE na sběrnici (výchozí adresa 1)

**Files:** žádné (zjištěné hodnoty půjdou do `REGISTER_MAP.md` v Tasku 4).

**Interfaces:**
- Consumes: Task 1 (gateway `OPEN`).
- Produces: potvrzení, že EBYTE komunikuje; mapa coilů (relé) a DI ověřená naživo.

- [ ] **Step 1: Přečti 4 coily relé (DO) z EBYTE na adrese 1**

Run:
```bash
mbpoll -0 -m tcp -a 1 -t 0 -r 0 -c 4 -1 192.168.5.36
```
Expected: 4 hodnoty (0/1). Pokud `Timeout` → zkontroluj DIP adresu (default 1), baud 9600, kabeláž A/B.

- [ ] **Step 2: Sepni relé 1 (coil 0 = 1) a ověř cvaknutí**

Run:
```bash
mbpoll -0 -m tcp -a 1 -t 0 -r 0 192.168.5.36 1   # zapni
mbpoll -0 -m tcp -a 1 -t 0 -r 0 192.168.5.36 0   # vypni
```
Expected: slyšitelné cvaknutí relé, zápis bez chyby.

- [ ] **Step 3: Přečti 2 DI a 2 AI (ověření funkčních kódů)**

Run:
```bash
mbpoll -0 -m tcp -a 1 -t 1 -r 0 -c 2 -1 192.168.5.36   # discrete inputs (DI)
mbpoll -0 -m tcp -a 1 -t 4 -r 0 -c 2 -1 192.168.5.36   # input registers (AI)
```
Expected: hodnoty bez chyby (potvrdí adresy a FC pro pozdější HA config).

---

### Task 4: Nastav EBYTE adresu na 2 (bez kolize s měničem) + zapiš do dokumentace

**Files:**
- Create: `ha_vrt/REGISTER_MAP.md`

**Interfaces:**
- Consumes: Task 3 (EBYTE komunikuje na adrese 1).
- Produces: EBYTE trvale na adrese **2**, 9600 8N1; zdokumentovaný registr adresy.

- [ ] **Step 1: Zjisti registr adresy z manuálu EBYTE MA01-AACX2240**

Stáhni manuál (cdebyte id 1442) a najdi holding registr „device address" (parametrová oblast).
Zaznamenej přesnou adresu registru a hodnotu funkce pro baud. (Default: adresa 1, 9600 8N1.)

- [ ] **Step 2: Zapiš novou adresu = 2 přes aktuální adresu 1**

Run (dosaď `<ADDR_REG>` z manuálu, zero-based):
```bash
mbpoll -0 -m tcp -a 1 -t 3 -r <ADDR_REG> 192.168.5.36 2
```
Expected: zápis OK. Alternativa: EBYTE „IO module configuration test tool" (Windows).

- [ ] **Step 3: Ověř, že EBYTE odpovídá na nové adrese 2 a nemizí na 1**

Run:
```bash
mbpoll -0 -m tcp -a 2 -t 0 -r 0 -c 4 -1 192.168.5.36   # musí odpovědět
mbpoll -0 -m tcp -a 1 -t 0 -r 0 -c 4 -1 192.168.5.36   # musí Timeout
```
Expected: adr. 2 = hodnoty, adr. 1 = `Timeout`.

- [ ] **Step 4: Napiš `REGISTER_MAP.md`** — sekce EBYTE (coils 0–3 = relé/ventily, DI 0–1, AI 0–1,
registr adresy, ověřené bench hodnoty + datum) a sekce Měnič (celá tabulka z §5 specu). Přidej řádek
„EBYTE nastaven na adresu 2 dne 2026-07-06, ověřeno mbpoll".

- [ ] **Step 5: Commit**

```bash
cd /data/projects/tomcer/ha_vrt
git add REGISTER_MAP.md
git commit -m "Nastav EBYTE na adresu 2, dokumentuj register map (EBYTE + měnič)"
```

---

### Task 5: HA Modbus config — EBYTE entity (relé + DI + AI) + deploy + ověření

**Files:**
- Create: `ha_vrt/modbus_vrt.yaml`

**Interfaces:**
- Consumes: Task 2 (deploy.sh), Task 4 (EBYTE na adrese 2).
- Produces: HA entity `switch.zavlaha_ventil_1..4`, `binary_sensor.vrt_di_1..2`, `sensor.vrt_ai_1..2`.

- [ ] **Step 1: Napiš `modbus_vrt.yaml` (hub + EBYTE blok)**

```yaml
# ha_vrt — Modbus hub (ZLAN 7110M) + entity
# Přidej do configuration.yaml:  modbus: !include modbus/modbus_vrt.yaml  (nebo !include_dir_merge_list modbus)
- name: vrt
  type: tcp
  host: !secret vrt_host
  port: 502
  delay: 1
  timeout: 10
  retries: 3
  message_wait_milliseconds: 300

  switches:
    # EBYTE relé DO 0..3 = ventily závlahy (coil, FC01/05), slave 2
    - name: "Závlaha ventil 1"
      unique_id: zavlaha_ventil_1
      slave: 2
      address: 0
      write_type: coil
      verify: { input_type: coil, address: 0 }
      scan_interval: 15
    - name: "Závlaha ventil 2"
      unique_id: zavlaha_ventil_2
      slave: 2
      address: 1
      write_type: coil
      verify: { input_type: coil, address: 1 }
      scan_interval: 15
    - name: "Závlaha ventil 3"
      unique_id: zavlaha_ventil_3
      slave: 2
      address: 2
      write_type: coil
      verify: { input_type: coil, address: 2 }
      scan_interval: 15
    - name: "Závlaha ventil 4"
      unique_id: zavlaha_ventil_4
      slave: 2
      address: 3
      write_type: coil
      verify: { input_type: coil, address: 3 }
      scan_interval: 15

  binary_sensors:
    - name: "VRT DI 1"
      unique_id: vrt_di_1
      slave: 2
      address: 0
      input_type: discrete_input
      scan_interval: 15
    - name: "VRT DI 2"
      unique_id: vrt_di_2
      slave: 2
      address: 1
      input_type: discrete_input
      scan_interval: 15

  sensors:
    - name: "VRT AI 1"
      unique_id: vrt_ai_1
      slave: 2
      address: 0
      input_type: input
      data_type: uint16
      scan_interval: 30
    - name: "VRT AI 2"
      unique_id: vrt_ai_2
      slave: 2
      address: 1
      input_type: input
      data_type: uint16
      scan_interval: 30
```

- [ ] **Step 2: Zajisti include v HA configuration.yaml** (jen jednou)

Run:
```bash
ssh root@192.168.5.22 "grep -n 'modbus' /config/configuration.yaml || echo 'NO modbus include'"
```
Pokud chybí, přidej `modbus: !include_dir_merge_list modbus/` do `/config/configuration.yaml`
(sloučí `acond` i `vrt`). Pokud už `modbus:` existuje jako list, sjednoť na `!include_dir_merge_list modbus/`
a přesuň `modbus_acond.yaml` do `/config/modbus/` (už tam je dle acond/deploy.sh).

- [ ] **Step 3: Přidej `vrt_host` do secrets a nasaď**

Run:
```bash
ssh root@192.168.5.22 "grep -q vrt_host /config/secrets.yaml || echo 'vrt_host: \"192.168.5.36\"' >> /config/secrets.yaml"
cd /data/projects/tomcer/ha_vrt && ./deploy.sh 192.168.5.22
```
Expected: `Configuration valid!` z `ha core check`. Na dotaz restart → `y`.

- [ ] **Step 4: Ověř entity v HA a sepni relé z HA**

Run (token ze souboru, ne literálně):
```bash
TOKEN=$(python3 -c "import json;print(json.load(open('/data/projects/tomcer/ha_extensions/.mcp.json'))['mcpServers']['homeassistant']['headers']['Authorization'].split()[1])")
curl -s -H "Authorization: Bearer $TOKEN" http://192.168.5.22:8123/api/states/switch.zavlaha_ventil_1 | python3 -m json.tool
curl -s -X POST -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"entity_id":"switch.zavlaha_ventil_1"}' http://192.168.5.22:8123/api/services/switch/turn_on
```
Expected: entita existuje (state `on/off`), po `turn_on` relé cvakne a `verify` vrátí `on`.

- [ ] **Step 5: Commit**

```bash
cd /data/projects/tomcer/ha_vrt
git add modbus_vrt.yaml
git commit -m "HA Modbus config: EBYTE relé závlahy + DI/AI (slave 2), ověřeno v HA"
```

---

### Task 6: HA Modbus config — měnič čerpadla (čtení + řízení)

**Files:**
- Modify: `ha_vrt/modbus_vrt.yaml` (přidat entity měniče, slave 1)

**Interfaces:**
- Consumes: Task 5 (hub `vrt`).
- Produces: `sensor.cerpadlo_*`, `switch.cerpadlo`, `button`/`switch` reset poruchy.
- **Ověření** až po zadrátování měniče na sběrnici; config se autoří teď.

- [ ] **Step 1: Přidej do `modbus_vrt.yaml` senzory měniče (holding, slave 1)**

```yaml
  # --- Měnič Pumpa e-line Drive (slave 1, holding FC3) ---
  sensors:
    - name: "Čerpadlo frekvence"
      unique_id: cerpadlo_freq
      slave: 1
      address: 4097          # 0x1001
      input_type: holding
      data_type: uint16
      scale: 0.01
      unit_of_measurement: "Hz"
      state_class: measurement
      scan_interval: 15
    - name: "Čerpadlo proud"
      unique_id: cerpadlo_current
      slave: 1
      address: 4100          # 0x1004
      input_type: holding
      data_type: uint16
      scale: 0.01
      unit_of_measurement: "A"
      device_class: current
      state_class: measurement
      scan_interval: 15
    - name: "Čerpadlo výkon"
      unique_id: cerpadlo_power
      slave: 1
      address: 4101          # 0x1005
      input_type: holding
      data_type: uint16
      scale: 0.1
      unit_of_measurement: "kW"
      device_class: power
      state_class: measurement
      scan_interval: 15
    - name: "Čerpadlo tlak zpětná vazba"
      unique_id: cerpadlo_pressure_fb
      slave: 1
      address: 4112          # 0x1010
      input_type: holding
      data_type: uint16
      scale: 0.1
      unit_of_measurement: "bar"
      device_class: pressure
      state_class: measurement
      scan_interval: 15
    - name: "Čerpadlo tlak nastavený"
      unique_id: cerpadlo_pressure_set
      slave: 1
      address: 4111          # 0x100F
      input_type: holding
      data_type: uint16
      scale: 0.1
      unit_of_measurement: "bar"
      device_class: pressure
      scan_interval: 60
    - name: "Čerpadlo provozní hodiny"
      unique_id: cerpadlo_runtime_h
      slave: 1
      address: 4109          # 0x100D
      input_type: holding
      data_type: uint16
      unit_of_measurement: "h"
      state_class: total_increasing
      scan_interval: 300
    - name: "Čerpadlo spotřeba energie"
      unique_id: cerpadlo_energy_kwh
      slave: 1
      address: 4110          # 0x100E
      input_type: holding
      data_type: uint16
      unit_of_measurement: "kWh"
      device_class: energy
      state_class: total_increasing
      scan_interval: 300
    - name: "Čerpadlo stav raw"
      unique_id: cerpadlo_status_raw
      slave: 1
      address: 12288         # 0x3000
      input_type: holding
      data_type: uint16
      scan_interval: 10
```

- [ ] **Step 2: Přidej switch a reset do `modbus_vrt.yaml` (zápis 0x2000, slave 1)**

```yaml
  switches:
    # (za EBYTE ventily) — čerpadlo ON/OFF přes 0x2000: 1=běh, 6=volné zastavení
    - name: "Čerpadlo"
      unique_id: cerpadlo_switch
      slave: 1
      address: 8192          # 0x2000
      write_type: holding
      command_on: 1
      command_off: 6
      verify:
        input_type: holding
        address: 12288       # 0x3000
        state_on: 1
        state_off: 3
      scan_interval: 10
    # Reset poruchy: krátký "switch" zapisující 7 (v HA sepni a vrať)
    - name: "Čerpadlo reset poruchy"
      unique_id: cerpadlo_fault_reset
      slave: 1
      address: 8192          # 0x2000
      write_type: holding
      command_on: 7
      command_off: 6
      scan_interval: 3600
```

- [ ] **Step 3: `ha core check` (config validní i bez připojeného měniče)**

Run:
```bash
cd /data/projects/tomcer/ha_vrt && ./deploy.sh 192.168.5.22
```
Expected: `Configuration valid!`. Entity měniče budou `unavailable` dokud není na sběrnici — OK.

- [ ] **Step 4: Commit**

```bash
cd /data/projects/tomcer/ha_vrt
git add modbus_vrt.yaml
git commit -m "HA Modbus config: měnič čerpadla — čtení + start/stop (slave 1)"
```

- [ ] **Step 5: (po zadrátování) Bench měniče na sběrnici**

Run:
```bash
mbpoll -0 -m tcp -a 1 -t 3 -r 12288 -c 1 -1 192.168.5.36   # 0x3000 stav (3=stojí)
mbpoll -0 -m tcp -a 1 -t 3 -r 4097  -c 1 -1 192.168.5.36   # 0x1001 frekvence
```
Expected: platné hodnoty. Pak z HA ověř `switch.cerpadlo` start/stop a **sleduj, zda měnič drží
lokální autoregulaci tlaku** (rozhodnutí Modbus-only stop). Nálezy zapiš do REGISTER_MAP.md.

---

### Task 7: Template senzory — stav a poruchy jako čitelný text

**Files:**
- Create: `ha_vrt/template_sensors_vrt.yaml`

**Interfaces:**
- Consumes: Task 6 (`sensor.cerpadlo_status_raw`, `sensor.cerpadlo_fault_raw` pokud přidán).
- Produces: `sensor.cerpadlo_stav`, `sensor.cerpadlo_porucha`.

- [ ] **Step 1: Napiš `template_sensors_vrt.yaml`**

```yaml
- sensor:
    - name: "Čerpadlo stav"
      unique_id: cerpadlo_stav
      state: >
        {% set s = states('sensor.cerpadlo_status_raw') | int(-1) %}
        {% if s == 1 %}Běží
        {% elif s == 2 %}Běží zpětně
        {% elif s == 3 %}Stojí
        {% else %}Neznámý{% endif %}
      icon: >
        {{ 'mdi:water-pump' if states('sensor.cerpadlo_status_raw')|int(0) in [1,2] else 'mdi:water-pump-off' }}
```

Pozn.: poruchový registr měniče doplň, až ověříš jeho adresu na zařízení (Task 6 Step 5);
pak přidej `sensor.cerpadlo_porucha` s mapováním kódů 0x1B/0x1C/0x1D/0x1F (viz REGISTER_MAP.md).

- [ ] **Step 2: Nasaď a validuj**

Run:
```bash
cd /data/projects/tomcer/ha_vrt && ./deploy.sh 192.168.5.22
```
Expected: `Configuration valid!`. `sensor.cerpadlo_stav` zobrazí text dle raw stavu.

- [ ] **Step 3: Commit**

```bash
cd /data/projects/tomcer/ha_vrt
git add template_sensors_vrt.yaml
git commit -m "Template senzor: stav čerpadla jako text"
```

---

### Task 8: Ověřovací dashboard + finalizace dokumentace

**Files:**
- Create: `ha_vrt/dashboard_vrt.yaml`
- Modify: `ha_vrt/README.md`, `ha_vrt/REGISTER_MAP.md`

**Interfaces:**
- Consumes: entity z Tasků 5–7.
- Produces: Lovelace karta (YAML mode) pro rychlé ověření.

- [ ] **Step 1: Napiš `dashboard_vrt.yaml`** — `entities` karta se všemi `switch.zavlaha_ventil_*`,
`switch.cerpadlo`, `sensor.cerpadlo_*`, `sensor.cerpadlo_stav`, `binary_sensor.vrt_di_*`.
(Vlož do dashboardu ručně nebo přes resources — postup do README.)

- [ ] **Step 2: Doplň README** — sekce „Ověření" (mbpoll příkazy, HA entity), „Nasazení" (`./deploy.sh`),
„Fáze 2 TODO" (automatizace noční vypnutí, detekce úniku, plány závlahy).

- [ ] **Step 3: Commit + první push**

```bash
cd /data/projects/tomcer/ha_vrt
git add dashboard_vrt.yaml README.md REGISTER_MAP.md
git commit -m "Ověřovací dashboard + finalizace dokumentace ha_vrt"
# push: až bude vytvořen remote (viz níže)
```

---

## Self-Review

**Spec coverage:** §2 zařízení → Tasky 3–6. §3 topologie → README (Task 2/8). §4 sběrnice/adresy →
Task 1,4 + Global Constraints. §5 register map měnič → Task 6 + REGISTER_MAP. §5b EBYTE → Task 3–5.
§6 entity → Tasky 5–7. §7 struktura repa → Tasky 2,5,7,8. §8 pořadí prací → pořadí Tasků 1→3→4→5→6.
§9 mimo rozsah → README „Fáze 2 TODO". ✅

**Otevřené (hardware-verifikační, ne placeholdery):** registr adresy EBYTE (Task 4 Step 1 — z manuálu),
registr poruchy měniče (Task 6/7 — z zařízení), přesná adresa AI registrů EBYTE (Task 3 Step 3 ověří).

**Remote repo:** vytvoří se na pokyn uživatele (`gh`/GitHub `tomcer/ha_vrt`), pak `git remote add origin` + push.
```
