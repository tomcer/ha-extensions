# ha_vrt — Modbus větev pro vrt + závlahu (HA Green) — Design spec

**Datum:** 2026-07-06
**Repo:** `/data/projects/tomcer/ha_vrt` (nový samostatný git)
**Cílová platforma:** Home Assistant Green (`homeassistant.local` = `192.168.5.22`)
**Vzor konvence:** `/data/projects/tomcer/ha_extensions/acond` (nativní HA Modbus YAML)

---

## 1. Cíl a motivace

Připojit novou RS485/Modbus větev do Home Assistantu a připravit ji tak, aby na ní šlo
postavit ochranu proti úniku vody a řízení závlahy.

**Motivace (majitel):** rodina nechává otevřené kohoutky → riziko vystřelené koncovky hadice
a neřízeného úniku. Cílový stav (fáze 2): vypínat čerpadlo na noc a přes den hlídat limit
odběru — při překročení vyhodnotit jako únik → vypnout čerpadlo + alarm. Relé v šachtě
ovládají ventily závlahy trávníku.

**Rozsah této specifikace = FÁZE 1:** připravit HA konfiguraci, dokumentaci (register map)
a zprovoznit — tj. entity viditelné a ovladatelné v HA. Automatizace (noční vypnutí, detekce
úniku, plány závlahy) a monitoring dashboardy jsou **fáze 2** a nejsou předmětem tohoto specu.

---

## 2. Zařízení

| Role | Zařízení | Modbus | Poloha |
|---|---|---|---|
| Gateway | **ZLAN 7110M** (WiFi `192.168.5.36`) | TCP → RTU gateway | rozvaděč na plotě |
| Relé / IO | **EBYTE MA01-AACX2240** (2DI+2AI+4DO) | RTU slave | podružná šachta |
| Měnič čerpadla | **Pumpa e-line Drive** (Blue Line 4STE) | RTU slave | šachta u vrtu |

---

## 3. Fyzická topologie sběrnice (RS485)

Tři stanoviště na jednom RS485 vedení — **NENÍ to jedno místo**:

```
[ZLAN 7110M]            [EBYTE MA01]              [Měnič Pumpa]
rozvaděč na plotě  →→→  podružná šachta   →→→    šachta u vrtu
(konec sběrnice)        (uprostřed)              (konec sběrnice)
  120 Ω term.            bez terminátoru          120 Ω term.
```

**Pravidla zapojení:**
- **Daisy-chain (bus), ne hvězda.** A/B kroucená dvoulinka vede ZLAN → EBYTE → měnič.
  EBYTE je průběžný uzel (A/B in → A/B out), žádné dlouhé odbočky (stuby).
- **Terminace 120 Ω jen na dvou fyzických koncích** = ZLAN a měnič. EBYTE uprostřed BEZ
  terminátoru. (ZLAN i EBYTE mají typicky přepínatelný interní 120 Ω; měnič se osadí odporem
  na svorky A+/B-.)
- **Stíněná kroucená dvoulinka** + protažený **společný signálový GND (nebo stínění)** napříč
  všemi třemi rozvaděči — různé zemnící potenciály jinak způsobí common-mode chyby.
- Vzdálenost je bez problému (RS485 zvládá stovky m při 9600 Bd).

**Bench (na stole):** ZLAN + EBYTE krátkým kabelem — terminace neřešíme, slouží k ověření
komunikace, konfigurace a `deploy.sh` ještě před ostrým drátováním.

---

## 4. Modbus parametry sběrnice

Všechna zařízení sdílí **9600 Bd, 8N1**, každé jinou adresu:

| Slave | Zařízení | Adresa | Poznámka |
|---|---|---|---|
| 1 | Měnič Pumpa | F8.00 = **1** | default; potvrdit na displeji |
| 2 | EBYTE MA01 | přepínač = **2** | default je 1 → koliduje s měničem, přenastavit |

**Hardware kroky mimo kód (dělá majitel při drátování):**
1. Měnič: ověřit F8.00=1, F8.01=5 (9600), F8.02=3 (none 8N1).
2. EBYTE: DIP přepínač adresy na 2, baud 9600.
3. ZLAN 7110M: režim **Modbus TCP↔RTU gateway** (ne „transparent"), RS485 9600 8N1,
   TCP port 502, WiFi `192.168.5.36`.

---

## 5. Register map — Pumpa e-line Drive (holding registry: read FC3, write FC6)

| Registr | Veličina | Typ | Škála / hodnoty |
|---|---|---|---|
| `0x2000` | Řídicí příkaz | W | 1=běh, 5=nouz. stop, 6=volné zast., 7=reset poruchy |
| `0x3000` | Stav | R | 1=běží, 2=běží zpětně, 3=stojí |
| `0x1000` | Komunikační setpoint | W/R | -10000..10000 = -100..100 % max. frekvence |
| `0x1001` | Provozní frekvence | R | ×0,01 Hz |
| `0x1004` | Výstupní proud | R | ×0,01 A |
| `0x1005` | Výstupní výkon | R | ×0,1 kW (proxy okamžitého průtoku) |
| `0x100D` | Kumulativní provozní doba | R | h |
| `0x100E` | Kumulativní spotřeba energie | R | kWh |
| `0x100F` | Nastavený tlak | R | ×0,1 bar |
| `0x1010` | Zpětnovazební tlak | R | ×0,1 bar |

**Poruchové kódy (vodárenské):** 0x1B nedostatek vody, 0x1C vysoký tlak, 0x1D nízký tlak,
0x1F prasklé potrubí. (Adresa registru poruchy k ověření na zařízení — doplní se do REGISTER_MAP.md.)

## 5b. Register map — EBYTE MA01-AACX2240

| Funkce | Modbus | Adresa | HA entita |
|---|---|---|---|
| 4× relé DO (ventily závlahy) | coil (R FC01 / W FC05) | 0–3 | `switch` |
| 2× DI (dry contact) | discrete input (FC02) | 0–1 | `binary_sensor` |
| 2× AI (0/4–20 mA) | input register (FC04) | dle manuálu | `sensor` (rezerva) |

---

## 6. Entity v HA (fáze 1)

Cílem fáze 1 je entity **vystavit a ověřit**, ne automatizovat.

**Čerpadlo — čtení (sensor):** stav běhu, frekvence, proud, výkon, zpětnovazební + nastavený
tlak, kumulativní provozní doba, kumulativní spotřeba, poruchový kód.
**Čerpadlo — zápis:** `switch` čerpadlo ON/OFF (1 / 6), `button` reset poruchy (7).
**Stav a poruchy jako čitelný text:** `template` senzory (mapování 0x3000 a poruchového kódu na text).
**EBYTE:** 4× `switch` (relé/ventily), 2× `binary_sensor` (DI), 2× `sensor` (AI, rezerva).

**Rozhodnutí — vypínání čerpadla: pouze Modbus (0x2000)**, bez hardwarové blokace přes relé.
⚠️ **Nutno ověřit na bench**, že Modbus stop drží a že přepnutí na komunikační příkaz nenaruší
lokální autoregulaci konstantního tlaku. Pokud by autoregulace kolidovala, vrátíme se k variantě
HW blokace přes volné relé EBYTE (viz historie rozhodnutí).

---

## 7. Struktura repa (vzor `ha_extensions/acond`)

```
ha_vrt/
  modbus_vrt.yaml              → /config/modbus/        (hub ZLAN + sensors/switches obou slave)
  template_sensors_vrt.yaml    → /config/templates/     (stav/poruchy jako text)
  switch_vrt.yaml              → /config/               (pokud nebude v modbus bloku)
  input_boolean_vrt.yaml       → /config/               (režimové přepínače, rezerva pro fázi 2)
  dashboard_vrt.yaml           (Lovelace karta pro ověření)
  REGISTER_MAP.md              (kompletní mapa registrů — čerpadlo i EBYTE)
  deploy.sh                    (scp na root@homeassistant.local + `ha core check` + volitelný restart)
  secrets.yaml.example         (vrt_host: 192.168.5.36)
  README.md                    (topologie, wiring, adresy, postup nasazení)
  docs/superpowers/specs/2026-07-06-ha-vrt-modbus-design.md  (tento spec)
```

**Nasazení:** `deploy.sh` přes SSH `root@192.168.5.22` (klíč autorizovaný), split-config include
do `/config`. Provádí Claude. Host přes `!secret vrt_host`.

---

## 8. Pořadí prací (dané dostupností HW)

1. **Bench (teď, na stole):** ZLAN + EBYTE. Ověřit ZLAN gateway režim, adresu EBYTE, sepnout/číst
   relé a DI z HA. Odladit `modbus_vrt.yaml` (slave 2) a `deploy.sh` naživo.
2. **Ostré drátování (majitel):** RS485 daisy-chain plot → podružná šachta → vrt, terminace na koncích,
   nastavit F8.00 měniče.
3. **Měnič (slave 1):** přidat do ověřené sběrnice, načíst čtecí registry, ověřit start/stop a chování
   autoregulace tlaku (klíčový bench/ostrý test rozhodnutí Modbus-only stop).

---

## 9. Mimo rozsah (fáze 2)

Automatizace nočního vypnutí, detekce úniku z chování čerpadla (souvislý běh / výkon), plány
závlahy, alarmy, monitoring dashboardy. Případné doplnění vodoměru (pulzní přes DI EBYTE nebo
Modbus průtokoměr), pokud data z měniče nebudou stačit.
