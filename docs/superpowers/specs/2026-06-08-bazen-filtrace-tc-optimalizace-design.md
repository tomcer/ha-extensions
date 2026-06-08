# Bazén — filtrace + TČ optimalizace (návrh / spec)

**Datum:** 2026-06-08
**Repo:** `/data/projects/tomcer/ha_extensions`
**Cíl:** Monitorovat bazén, spolehlivě řídit filtraci a tepelné čerpadlo a optimalizovat běh na nejlepší COP (teplý venkovní vzduch) při vyhnutí se vysokému tarifu — se zachováním povinného hygienického minimálního běhu filtrace.

---

## 1. Kontext a hardware

- **Bazén:** kruhový, trubková konstrukce, ⌀457 × 122 cm. Reálná hladina ≈ **18 m³ vody** (geometricky ~20 m³).
- **Filtrace:** písková, čerpadlo **GLONG FCP-250S** = 5 m³/h jmenovitě → přes pískový filtr reálně ~4 m³/h.
  - Turnover bazénu: 18 m³ / 4 m³·h⁻¹ ≈ **4,5 h na 1 obrátku**. Denní cíl ~1,8 obrátky ≈ 8 h.
- **Tepelné čerpadlo:** AquaTemp **CF Mini ~3 kW** (CF Group / Linked-Go cloud), zapojené **na okruh filtrace** → TČ topí jen když teče voda (běží filtrace). WiFi, dosud řízené jen mobilní aplikací AquaTemp, **v HA zatím vůbec neintegrované**.
- **Teploměr vody:** SONOFF vodотěsná IP65 sonda, zatím jen spárovaná v Z2M, bez přiřazení v HA — entita `sensor.0xa4c13807daf5ffff_temperature` (aktuálně ~19,6 °C). Jediná vodотěsná sonda v síti.
- **Tarif:** HDO signál je fyzicky napojený na Acond (domovní TČ); v HA dostupný jako `binary_sensor.acond_hdo_blokace` (**on = vysoký tarif / blokace**).

**Klíčový fyzikální fakt:** TČ může topit jen za průtoku → „kdy topit" = „kdy pustit filtraci". Optimalizace běhu filtrace tedy zároveň řídí topení.

**Poznámka k tarifu:** dům je pravděpodobně na čerpadlovém tarifu (dlouhé NT pásmo), takže tarif zřídka brzdí a **dominuje teplý čas (COP)** — TČ chceme přes poledne, jen se vyhnout pár VT hodinám.

---

## 2. Existující HA entity (vstupy)

| Role | Entita | Pozn. |
|---|---|---|
| Filtrace (samostatná zásuvka) | `switch.sonoff_1000bf010d` „Filtrace" | NE `switch.sonoff_1000bab79d_3` (4-kanál) |
| Teplota vody (primární) | `sensor.bazen_teplota_vody` ← přejmenovat z `sensor.0xa4c13807daf5ffff_temperature` | SONOFF IP65 sonda |
| Venkovní teplota (COP driver) | `sensor.misol_teplota` | spolehlivá venkovní reference |
| Předpověď (teplá okna) | `sensor.dnesni_predpoved_max`, `number.predpoved_*_virtual_temperature` | OWM |
| Tarif HDO | `binary_sensor.acond_hdo_blokace` | on = VT |
| TČ (po integraci) | `climate.bazen_tc_bazen_heat_pump` + cfgroup senzory `sensor.bazen_tc_bazen_*` (inlet/outlet/ambient/coil/exhaust, operating_mode, operating_state, cloud_status), `switch.bazen_tc_bazen_power`, `binary_sensor.bazen_tc_bazen_fault` | HACS Afraskai/cfgroup; **online jen když běží filtrace** (sdílený okruh) |

---

## 3. Architektura

Tři logické vrstvy, oddělené a samostatně testovatelné:

### 3.1 Integrace TČ (HACS)
- **Afraskai/cfgroup** (CF Group / AquaTemp přes Linked-Go cloud) jako HACS custom repository.
- Poskytne `climate.bazen_tc` (Heat/Off + cílová teplota) a sadu senzorů (teplota vody inlet/outlet, ambient, defrost, příkon).
- `sensor.bazen_teplota_vody` (SONOFF sonda) zůstává **primárním** zdrojem teploty vody; cfgroup `inlet` je sekundární kontrola (funguje jen když TČ napájené/průtok).

### 3.2 Datová/řídicí vrstva (v repu, `pool/`)
- **Helpery (config, laditelné z UI/panelu):**
  - `input_number.bazen_cil_teplota` = **25 °C**
  - `input_number.bazen_filtrace_min_hodiny` = **6 h** (hygiena, poběží VŽDY)
  - `input_number.bazen_filtrace_cil_hodiny` = **8 h** (denní cíl, ≈1,8 obrátky)
  - `input_number.bazen_cop_delta_venek` = **2 °C** (gate: venku ≥ voda + delta pro povolení topení)
  - `input_boolean.bazen_auto` (master auto on/off; off = jen ruční)
- **Odvozené senzory (template):**
  - `sensor.bazen_filtrace_dnes_h` — **history_stats** (type time, switch.Filtrace state on, period daily) → odběhané hodiny dnes
  - `binary_sensor.bazen_cop_ok` — venku (`misol_teplota`) ≥ `voda + cop_delta`
  - `binary_sensor.bazen_teple_okno` — aktuální hodina patří mezi N nejteplejších hodin dne dle forecastu (forecast hint pro hybrid)
  - `binary_sensor.bazen_chce_topit` — `voda < cil_teplota − hystereze` AND `cop_ok` AND `teple_okno` AND HDO=NT
  - `binary_sensor.bazen_hygiena_nesplnena` — `filtrace_dnes_h < min_hodiny`
- **Automatizace (`automations_pool.yaml`):** řídicí logika níže.

### 3.3 Prezentace (SC01 panel, fáze 3)
- Nová obrazovka „Bazén" v `sc01_panel/sc01_panel.yaml`.

---

## 4. Řídicí logika (hybrid, 3 priority)

1. **Hygiena (nejvyšší priorita, vždy):** zajistit ≥ `min_hodiny` filtrace/den.
   - Přednostně plánovat hygienický blok do NT + teplého okna.
   - Pokud se den blíží ke konci (např. po 18:00) a `filtrace_dnes_h < min_hodiny` → **dojet filtraci bez ohledu na tarif/teplotu** (čištění má přednost). Bez topení.
2. **Topení (oportunisticky, hybrid):** zapni `climate.bazen_tc` = Heat + filtraci, když `bazen_chce_topit` (voda < cíl − hyst. AND cop_ok AND teplé okno AND NT). Vypni Heat při dosažení cíle (hystereze), defrostu, nízkém ambientu, nebo VT/chladu.
3. **Dofiltrování do cíle:** pokud `filtrace_dnes_h < cil_hodiny` a topení nenatáhlo dost, doběhni filtraci v NT (bez topení).

**Pojistky:**
- Anti-short-cycle: min. souvislý běh filtrace/TČ ~30 min, min. prodleva mezi cykly.
- Nehřát při `defrost` = on nebo ambient pod limitem TČ.
- Hystereze ±0,5 °C kolem `cil_teplota`.
- `bazen_auto` = off → automatika neřídí (jen ruční přepínače).
- Mimo sezónu: master vypnut (volitelně frost protection později — mimo rozsah v1).

---

## 5. Obrazovka „Bazén" (SC01, fáze 3)

Dlaždice ve stylu stávajících stránek panelu:
- Velká **teplota vody** + cílová teplota (25 °C).
- **Stav TČ:** Heat / Off / Defrost, příkon (W), inlet/outlet.
- **Venku** (Misol) + indikace COP OK.
- **Filtrace:** on/off + **hodiny dnes / cíl** (např. „5,2 / 8 h").
- **Tarif:** NT/VT indikátor.
- **Ruční ovládání:** přepínač filtrace, boost topení, master auto on/off.

---

## 6. Soubory

Nová složka `pool/` v `ha_extensions`:
- `pool/helpers_pool.yaml` — input_number/input_boolean (nebo přes UI helpers).
- `pool/template_sensors_pool.yaml` — history_stats + binary template senzory.
- `pool/automations_pool.yaml` — řídicí automatizace.
- `pool/README.md` — popis, entity, ladění parametrů.
- `sc01_panel/sc01_panel.yaml` — nová stránka (fáze 3).

Deploy stávajícím vzorem (scp do `/config/…` + `ha core check` + reload/restart). Začlenění do `/config/configuration.yaml` přes `!include` / packages dle stávající konvence repa (ověřit při implementaci).

---

## 7. Fáze realizace

- **F1 — předpoklady (proklik uživatele):**
  1. V Z2M/HA přiřadit + přejmenovat SONOFF sondu na `sensor.bazen_teplota_vody`, umístit do oblasti Bazén.
  2. HACS → custom repository `https://github.com/Afraskai/cfgroup` (Integration) → instal → konfigurace AquaTemp účtem → ověřit `climate.bazen_tc` + senzory.
- **F2 — jádro optimalizace:** helpery, template senzory (history_stats, cop_ok, teplé okno, chce_topit, hygiena), automatizace; deploy + `ha core check`.
- **F3 — panel:** nová obrazovka „Bazén"; validace `esphome config`.

---

## 8. Verifikace (end-to-end)

1. `sensor.bazen_teplota_vody` čte reálnou teplotu vody (porovnat s cfgroup inlet, ±rozumně).
2. cfgroup: `climate.bazen_tc` umí Heat/Off + setpoint; senzory čtou.
3. Hygiena: i ve studeném/VT dni naběhne ≥ `min_hodiny` filtrace (ověřit `sensor.bazen_filtrace_dnes_h`).
4. Topení: za teplého NT poledne s vodou < 25 °C se zapne TČ Heat + filtrace; po dosažení 25 °C (hystereze) vypne; přes VT/chlad/defrost netopí.
5. Anti-short-cycle drží min. běh.
6. `bazen_auto` off → automatika needituje stav; ruční přepínače fungují.
7. Panel „Bazén" zrcadlí reálný stav a ovládá filtraci/TČ.

---

## 9. Otevřené body (doladit při implementaci)

- Přesné NT/VT chování `acond_hdo_blokace` (potvrdit polaritu on=VT a že platí i pro bazénový okruh / stejnou fázi).
- Začlenění YAML do `/config` (packages vs. include) dle stávající konvence repa.
- N „nejteplejších hodin" pro `teple_okno` (default např. 4–6 h kolem forecast maxima).
- COP gate: relativní (voda + 2 °C) vs. absolutní práh — default relativní.
- Sezónní přepínač / frost protection — mimo v1.
- Čísla `min_hodiny=6` / `cil_hodiny=8` / `cil_teplota=25` — odsouhlasená výchozí, laditelná z panelu.
