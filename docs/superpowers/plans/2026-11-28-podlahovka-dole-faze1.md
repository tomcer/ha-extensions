# Podlahovka dole — fáze 1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** HA zavírá smyčky kuchyň + obývák (relé CH1+CH2, NO hlavice), když obývák nepotřebuje teplo, a sbírá data pro optimalizaci.

**Architecture:** Jeden komunikační kanál k Waveshare modulu = stdlib Python skript `ws_relay.py`
(RTU over TCP) volaný z HA `shell_command` (zápis) a `command_line` senzoru (čtení). Relé se
spíná **flash-on pulzem 300 s**, který automatizace obnovuje každou minutu → když HA přestane
běžet, relé do 5 min samo odpadne a NO hlavice otevřou. Logika + data v jednom HA package.

**Tech Stack:** Home Assistant YAML (package, template, command_line, shell_command, history_stats,
utility_meter), Python 3 stdlib (v HA core kontejneru), Modbus RTU over TCP.

**Spec:** `docs/superpowers/specs/2026-11-28-podlahovka-dole-faze1-design.md`

**Odchylka od specu (rozhodnuto v konverzaci 2026-11-28):** místo `modbus:` hubu s `switch`
vlastní skript — nativní integrace neumí flash-on (FC5 s hodnotou = čas ×100 ms; FC6 modul
odmítá s exception 02). Uživatel nechal volbu na nás; fáze 2 to stejně nahradí pluginem.

## Global Constraints
- Modul: `192.168.5.28:4196`, slave 1, RTU over TCP (CRC16). Host/port NE v repu — v `/config/scripts/ws_relay.conf` (repo: `.example`).
- Coils 0–7 = CH1–8 (FC1 čtení, FC5 0xFF00/0x0000), DI 0–7 (FC2), flash-on = FC5 na `0x0200+ch0`, hodnota = desetiny s (max 0x7FFF).
- Ovládat **pouze CH1 (kuchyň) a CH2 (obývák)**. NO hlavice: relé ON = zavřeno.
- Zavřít když `T1 ≥ S1 + 0,2 °C` trvá 5 min; otevřít když `T1 ≤ S1`. Mezi tím drží stav.
- T1 = `sensor.acond_teplota_v_mistnosti`, S1 = `sensor.acond_teplota_v_mistnosti_pozadovana`.
- Fail-safe: automatika off / T1 nebo S1 nevalidní → otevřít (relé off).
- Recorder beze změny. Číselné senzory se `state_class: measurement`.
- Prefix entit `podlahovka_dole_*`; datové Acond senzory `acond_*`.

## Review Focus
1. **HA restart při zavřeném obýváku** — po startu se stav vyhodnotí znovu a relé buď obnoví pulz, nebo vypne; nesmí zůstat ON bez obnovy → Task 3 krok „restart test“.
2. **Modul nedostupný (síť/PoE)** — `shell_command` selže, automatizace nesmí spadnout/zastavit se; status senzor `unavailable`; NO hlavice otevřené → Task 1 test „unreachable host“, Task 3 `continue_on_error`.
3. **T1/S1 `unavailable` (Modbus Acondu výpadek)** — desired = off → relé off → Task 3 template test přes `/api/template`.
4. **Souběžná spojení** — command_line čtení a shell_command zápis ve stejnou chvíli; modul má Multi-TCP, skript otevírá krátké spojení s timeoutem 3 s → Task 1 test 2 paralelní volání.
5. **Pulz přerušený vypnutím** — `off` musí zrušit běžící flash (normální FC5 0x0000) → Task 1 test „pulse then off“.

---

### Task 1: `ws_relay.py` — CLI ke Waveshare modulu

**Files:**
- Create: `podlahovka/scripts/ws_relay.py`
- Create: `podlahovka/scripts/ws_relay.conf.example`
- Test: `podlahovka/scripts/test_ws_relay.sh` (živý test na nezapojeném **CH8**)

**Interfaces:**
- Produces: `python3 ws_relay.py [--conf PATH] status` → stdout JSON `{"coils":"00000000","ch1":0,…,"ch8":0,"di":"00000000"}`, exit 0; chyba → stderr, exit 1.
- `ws_relay.py pulse CH SECONDS` (CH 1–8, SECONDS 1–3276) → flash-on; `ws_relay.py off CH`; `ws_relay.py on CH` (trvale, jen pro ruční test).
- Konfigurace: `--conf` default `/config/scripts/ws_relay.conf`, formát `HOST=…` / `PORT=…` / `SLAVE=1`.

- [ ] **Step 1:** Napsat `test_ws_relay.sh` (proti `$CONF`): status → JSON s klíči; `pulse 8 3` → ch8=1, po 4 s ch8=0; `on 8` + `off 8` → 0; `pulse 8 30` + `off 8` → 0 ihned; 2× status paralelně oba exit 0; `--conf` s hostem `192.0.2.1` → exit 1 do 5 s.
- [ ] **Step 2:** Spustit — FAIL (skript neexistuje).
- [ ] **Step 3:** Implementovat skript (stdlib `socket`/`struct`, CRC16 Modbus, timeout 3 s, ověření echo odpovědi FC5, exception response → exit 1).
- [ ] **Step 4:** Spustit test — PASS.
- [ ] **Step 5:** Commit.

### Task 2: Acond — požadovaná teplota okruhu 2

**Files:** Modify: `acond/modbus_acond.yaml` (za „Acond Teplota místnost 2“)

- [ ] **Step 1:** Přidat input senzor address 2 (30003 `T_set_indoor2`), slave 2, `unique_id: acond_room_temp_2_setpoint` (navazuje na existující registry entitu `sensor.acond_teplota_mistnost_2_pozadovana`), scale 0.1, °C, precision 1.
- [ ] **Step 2:** Nasadit (`scp` → `/config/modbus/`), `ha core check` OK — nasazení s restartem až v Task 4.
- [ ] **Step 3:** Commit.

### Task 3: Package `podlahovka_dole`

**Files:**
- Create: `podlahovka/podlahovka_dole_package.yaml` → `/config/packages/podlahovka_dole.yaml`
- Create: `podlahovka/deploy.sh` (scp package + skript, `ha core check`, bez restartu)

**Interfaces (entity):**
- `input_boolean.podlahovka_dole_automatika` (initial ne — drží stav; po prvním nasazení zapnout ručně)
- `input_number.podlahovka_dole_hystereze` 0–1 °C step 0.1, výchozí 0.2; `input_number.podlahovka_dole_prodleva` 0–30 min, výchozí 5
- `input_boolean.acond_p2_signal_validovan` (default off)
- `shell_command.podlahovka_dole_pulse` (data `ch`, `sec`), `shell_command.podlahovka_dole_off` (data `ch`)
- `sensor.podlahovka_dole_rele` (command_line, scan 60 s, state = `coils`, atributy ch1–ch8, di)
- `binary_sensor.podlahovka_dole_zavrit` (template, desired; `delay_on` = prodleva min) — logika: nevalidní/automatika off → off; `T1 ≥ S1+h` → on; `T1 ≤ S1` → off; jinak `this.state`.
- `binary_sensor.podlahovka_kuchyn_zavreno` (ch1==1), `binary_sensor.podlahovka_obyvak_zavreno` (ch2==1)
- `sensor.acond_duvod_topeni`: `TUV` (ohrev_tuv) / `jen okruh 2` / `okruh 1` / `HDO blokace` / `neběží`; atribut `zdroj` = `p2` (když validováno: běží ∧ P2 ∧ T1 ≥ S1) nebo `teploty` (běží ∧ T1 ≥ S1).
- Číselné 0/1 (`state_class: measurement`): `sensor.podlahovka_obyvak_zavreno_num`, `sensor.acond_v_chodu_num`, `sensor.acond_cerpadlo_1_num`, `sensor.acond_cerpadlo_2_num`, `sensor.acond_jen_okruh_2_num`.
- `history_stats` (dnes od půlnoci, h): `sensor.acond_chod_dnes`, `sensor.acond_jen_okruh_2_dnes`, `sensor.podlahovka_obyvak_zavreno_dnes`.
- `utility_meter.acond_spotreba_den` (daily) ze `sensor.acond_spotreba_celkova`.
- Automatizace `podlahovka_dole_sync`: trigger změna `podlahovka_dole_zavrit`, `/1 min`, HA start; desired on → pulse CH1+CH2 300 s; jinak off CH1+CH2; `continue_on_error: true`; pak `update_entity` rele senzoru. `mode: queued`, max 2.

- [ ] **Step 1:** Napsat package + `deploy.sh`.
- [ ] **Step 2:** `deploy.sh` → `ha core check` OK; `ws_relay.conf` vytvořit na HA (host .28).
- [ ] **Step 3:** Restart HA; ověřit přes REST: entity existují, `sensor.podlahovka_dole_rele` = `00000000`, `sensor.acond_teplota_mistnost_2_pozadovana` má číslo.
- [ ] **Step 4:** Template test přes `/api/template` — logika desired pro (T1,S1,h,prev) = (21.7,21.5,0.2,off)→on, (21.6,21.5,0.2,off)→off, (21.6,21.5,0.2,on)→on, (21.5,…,on)→off, (unavailable)→off.
- [ ] **Step 5:** Živý test relé: hystereze dočasně 0 → (T1>S1 teď?) desired on po prodlevě → `rele` = `11000000`, ověřit i z WKS `ws_relay.py status`; vrátit 0.2 → off → `00000000`.
- [ ] **Step 6:** Restart test: s desired on restartovat HA → po startu pulz obnoven (ch1/ch2 = 1 a drží > 5 min).
- [ ] **Step 7:** Commit.

### Task 4: Dashboard + dokumentace

**Files:** Create `podlahovka/dashboard_card.yaml`, `podlahovka/README.md`; Modify paměť `reference_waveshare_relay.md`.

- [ ] **Step 1:** Karta: automatika, hystereze/prodleva, stav kuchyň/obývák, důvod topení, T1/S1/T2/S2, denní statistiky, history-graph 24 h.
- [ ] **Step 2:** README (soubory, entity, deploy, watchdog chování, test na CH8).
- [ ] **Step 3:** Commit.
