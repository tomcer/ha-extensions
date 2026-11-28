# Podlahovka dole — fáze 1: zavírání obýváku + kuchyně, sběr dat

Datum: 2026-11-28 · Stav: návrh ke schválení

## Proč
Acond má jeden fyzický okruh (čerpadlo 1). Okruh 2 je virtuální: HA posílá teplotu z pokoje
Kuby (`sensor.temp_okruh_2_temperature`) do holding registru `T_act_indoor2`. Když chce teplo
horní patro, voda teče i do dolního rozdělovače a přetápí open space obývák + kuchyň.
Doloženo historií 27. 11. 17:00–23:00: TČ běžel, okruh 2 = 17,6 °C, obývák (termostat Acondu)
stoupal 21,6 → 22,5 °C při žádané 21,5 °C.

## Cíle
- Zavřít smyčky obývák + kuchyň, když okruh 1 (obývák) teplo nepotřebuje.
- Sbírat data, aby šlo logiku později optimalizovat (hystereze, horní patro, další smyčky).

## Ne-cíle (fáze 1)
- Horní rozdělovač, druhý modul, regulace po místnostech.
- Pracovna, pokoj pro hosty, šatna, WC/chodba, prádelna — beze změny (relé off).
- Dílna — vlastní pevný termostat. Koupelna — neřízená.

## Anti-cíle
- Nikdy nezavřít obývák, když Acond topí kvůli okruhu 1 (termostat v obýváku → zacyklení TČ).
- Žádný stav, kdy výpadek HA/modulu/čidla nechá obývák zavřený.

## Hardware (ověřeno 2026-11-28)
Waveshare Modbus POE ETH Relay (B), `192.168.5.28:4196`, RTU over TCP, slave 1, FW 1.00.
FC1/FC5/FC15 otestovány (single + all ON/OFF). Z HA Green dosažitelný.

| CH | smyčka | hlavice | relé OFF | relé ON |
|---|---|---|---|---|
| 1 | Kuchyň | NO | otevřeno | zavřeno |
| 2 | Obývák střed + kraj | NO | otevřeno | zavřeno |
| 3 | Pracovna | NC | zavřeno | otevřeno |
| 4 | Pokoj pro hosty | NC | zavřeno | otevřeno |
| 5–8 | nezapojeno | – | – | – |

## Zvažované přístupy
1. **Podle termostatu obýváku (zvoleno).** Porovnání `T_act_indoor1` vs `T_set_indoor1` (čidlo
   Acondu). Stejný signál, jakým se rozhoduje Acond → nemůže zavřít, když okruh 1 chce teplo.
2. Zavírat jen během chodu TČ — úspora ~6 W nestojí za 3–5 min průtoku obývákem při každém startu.
3. Per-místnost termostaty v HA — až pro horní patro.
- **Čerpadlo 2 jako signál (doplněk).** Uživatel zapne v Acondu čerpadlo okruhu 2 jen
  v nastavení — fyzicky nebude nikdy existovat. Bit 5 `TC_status` (`binary_sensor.acond_obeh_cerpadlo_okruh_2`)
  pak má hlásit poptávku okruhu 2. Použití: **jen data a validace** (senzor „důvod topení“
  ho preferuje, když dává smysl). Řídicí rozhodnutí zůstává na T1/S1 — je bezpečné i když
  se signál ukáže nespolehlivý.
  **Podmínka:** čerpadlo 1 musí běžet i když teplo chce jen okruh 2. Ověřit po přepnutí:
  situace T1 ≥ S1 ∧ T2 < S2 ∧ TČ v chodu ⇒ P1 on ∧ P2 on. Když P1 vypadne → nastavení vrátit.
- InfluxDB/Grafana zamítnuto pro fázi 1 (údržba navíc); vestavěný recorder + dlouhodobé statistiky stačí.

## Návrh
**Modbus hub** `podlahovka_dole` (`/config/modbus/`, vlastní soubor): `type: rtuovertcp`,
host z `secrets.yaml`, 2 switche (`command_type: coil`, adresy 0, 1), verify čtením coils.
Pouze CH1+CH2 v fázi 1; CH3–8 se nedefinují (nelze je omylem sepnout).

**Logika** (balíček `packages/podlahovka_dole.yaml`):
- `input_boolean.podlahovka_dole_automatika` — hlavní vypínač; off → relé 1+2 off (otevřeno).
- Zavřít (relé ON) když `T1 ≥ S1 + 0,2 °C` trvá 5 min.
- Otevřít (relé OFF) když `T1 ≤ S1` (bez prodlevy).
- Hodnoty hystereze jako `input_number`, ať jdou ladit bez editace YAML.
- Fail-safe: T1/S1 `unavailable`/`unknown` nebo hub nedostupný → relé OFF. Při startu HA
  vyhodnotit znovu. NO hlavice = výpadek modulu/napájení/HA ⇒ otevřeno samo.

**Sběr dat** (stejný balíček):
- Numerické 0/1 senzory se `state_class: measurement` (→ trvalé hodinové statistiky):
  obývák zavřen, TČ v chodu, „topí jen kvůli okruhu 2“ (= TČ v chodu ∧ T1 ≥ S1).
- `sensor` „důvod topení“: `okruh 1` / `jen okruh 2` / `neběží` / `HDO blokace`.
  Zdroj: P2 bit, pokud validován; jinak odvození TČ v chodu ∧ T1 ≥ S1. Atribut `zdroj` říká který.
- Číselné 0/1 senzory i pro P1 a P2 (trvalé statistiky — porovnání s odvozeným signálem).
- `history_stats` denně: hodiny běhu TČ, hodiny „jen okruh 2“, hodiny obývák zavřen.
- `utility_meter` denně na `sensor.acond_spotreba_celkova`.
- Opravit `sensor.acond_teplota_mistnost_2_pozadovana` (nyní `unavailable`) — potřebné pro analýzu.
- Recorder beze změny (30 dní raw); dlouhodobé statistiky trvale.

**Dashboard**: karta na stávajícím Acond dashboardu — stav relé, důvod topení, T1/S1/T2,
graf 24 h, vypínač automatiky.

## Necháno na implementaci
Přesné názvy entit, umístění karty, zda history_stats vs. template + utility_meter.

## Ověření
1. Hub: switch v HA přepne relé (cvaknutí + čtení coils z WKS).
2. Logika: dočasně posunout hysterezi/setpoint helper tak, aby podmínka platila → relé ON;
   zpět → OFF. Simulace `unavailable` → OFF.
3. Po 2–3 dnech vyhodnotit z historie: podíl „jen okruh 2“, přetápění obýváku nad S1.
