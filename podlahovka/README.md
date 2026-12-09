# Podlahovka — řízení smyček přes Waveshare relé

Fáze 1 (2026-11-28): dolní rozdělovač, zavírání **kuchyň + obývák**, když Acond topí jen kvůli
virtuálnímu okruhu 2 (horní patro). Spec: `docs/superpowers/specs/2026-11-28-podlahovka-dole-faze1-design.md`.

## Soubory
- `podlahovka_dole_package.yaml` → `/config/packages/podlahovka_dole.yaml` (helpery, logika, data, automatizace)
- `scripts/ws_relay.py` → `/config/scripts/ws_relay.py` — jediný kanál k modulu (RTU over TCP, stdlib)
- `scripts/ws_relay.conf.example` → na HA `/config/scripts/ws_relay.conf` (HOST/PORT/SLAVE, není v repu)
- `scripts/test_ws_relay.sh` — živý test, sahá **jen na CH8**: `CONF=… ./scripts/test_ws_relay.sh`
- `deploy.sh` — scp + `ha core check` (restart jen při nové integraci)
- Dashboard: sekce „Podlahovka dole“ v `acond/dashboard_acond.yaml` (= `/config/dashboard_technika.yaml`)

## Kanály (dolní modul)
| CH | smyčka | hlavice | relé ON | řízeno |
|---|---|---|---|---|
| 1 | Kuchyň | NO | zavřeno | ano |
| 2 | Obývák střed + kraj | NO | zavřeno | ano |
| 3 | Pracovna | NC | otevřeno | ne |
| 4 | Pokoj hosté | NC | otevřeno | ne |
| 5–8 | – | – | – | – |
Neřízené (vždy otevřené): koupelna, šatna+zádveří, WC+chodba, prádelna. Dílna má vlastní termostat.

## Logika
- Zavřít: `T1 ≥ S1 + zavrit_od` (−0,1 °C) trvá `prodleva` (5 min). Otevřít: `T1 ≤ S1 + otevrit_pod` (−0,2 °C; do 29. 11. 2026 −0,3 — dole ráno klesalo na 20,7).
  T1/S1 = termostat Acondu v obýváku. Data 14.–28. 11.: Acond startuje kvůli okruhu 1 až při
  T1 ≈ S1 − 0,3…0,5; regulace AcondTherm = ekviterm s korekcí místností.
- **Watchdog:** relé se spíná flash-on pulzem 300 s (FC5 na 0x0200+ch), automatizace obnovuje
  každou minutu. HA neběží → do 5 min odpadne → NO hlavice otevřou.
- Modul nezvládá souběžná TCP spojení → `ws_relay.py` serializuje volání zámkem v /tmp.
- Automatika off / T1 nebo S1 nevalidní → otevřít.

## Data
`sensor.acond_duvod_topeni` (TUV / jen okruh 2 / okruh 1 / HDO blokace / neběží, atribut `zdroj`),
0/1 senzory se `state_class: measurement` (trvalé hodinové statistiky), denní `history_stats`
a `utility_meter.acond_spotreba_den`. Signál čerpadla 2 (jen nastavení v Acondu) se použije po
zapnutí `input_boolean.acond_p2_signal_validovan`.

## Pokoj pro hosty — termostat (od 2026-12-06)

`pokoj_hoste_package.yaml` → `/config/packages/pokoj_hoste.yaml`. Smyčka CH4 (hlavice NC) se otevírá podle
`sensor.th_pokoj_hoste_temperature`: 07:00 21,5 °C · 15:00 20 °C · 21:00 19 °C (noc/minimum), hystereze
otevřít ≤ žádaná − 0,2, zavřít ≥ žádaná. Watchdog pulz 300 s jako u CH1/CH2 — výpadek HA = smyčka zavřená.
Teplo jde jen když TČ topí (pokoj si o topení u Acondu neřekne).

## Okruh 2 (Kuba) — noční útlum (od 2026-12-10)

`okruh2_utlum_package.yaml` → `/config/packages/okruh2_utlum.yaml`. Ve 20:00 si zapamatuje žádanou okruhu 2
a sníží ji na 20,0 °C, v 5:00 ji vrátí. Vypnutí `input_boolean.okruh2_utlum` vrátí denní hodnotu hned.
Výpadek HA v noci = zůstane 20,0 °C, dokud HA nenaběhne.
