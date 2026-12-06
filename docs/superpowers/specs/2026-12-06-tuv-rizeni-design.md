# Řízení ohřevu TUV z HA — návrh

Stav: **návrh k odsouhlasení** (2026-12-06). Budeme ho za provozu přizpůsobovat.

## Proč

- Opakovaně dochází teplá voda. Spodní čidlo zásobníku (`sensor.acond_tuv_aktualni`) bývá 9–13 h denně pod 35 °C.
- Časový plán Acondu ohřívá kolem půlnoci a ve 13 h. Večerní okno se objevuje jen občas, ranní chybí. Odpolední ohřev ve všední dny přerušuje VT ve 14:00.
- Acond se řídí **spodním** čidlem. Při sprše spodek rychle vychladne a Acond začne ohřívat uprostřed odběru. Silné čerpadlo výměníku pak hydrobox (290 l) **promíchá** a horká horní vrstva se rozředí. TČ nestíhá dohřívat, takže další sprcha je vlažná.
- Ohřev z 45 na 53 °C stojí na stupeň zhruba 2× víc než začátek ohřevu. Každý stupeň navíc je drahý.

## Cíle

1. **Nádrž plná před odběry:** večer na celou noc a ranní sprchy, odpoledne na večerní koupání.
2. **Neohřívat během odběru**, aby se nerozbilo vrstvení. Dohřát až po jeho skončení.
3. **Ohřívat jen v NT** a vcelku. Ohřev nemá přerušovat VT.
4. **Ráno dohřát jen tolik, kolik stačí na omezenou ranní hygienu**, žádný ohřev na plnou teplotu.
5. Teploty a okna nastavitelná v HA, abychom je mohli postupně optimalizovat.

**Nechceme:** aby výpadek HA znamenal studenou vodu (květnový incident s 19 °C).

## Co víme (ověřeno)

- **Zápis žádané TUV přes Modbus funguje:** holding 40005, slave 2, addr 4, hodnota ×10. Acond hodnotu převezme do zhruba 35 s (30005, web R815 i R3128). Ověřeno 6. 12. 2026.
  - V HA to dělá `input_number.acond_dhw_temp_target` a automatizace `acond_set_dhw_temp`.
  - Při změně v Acondu ji HA převezme zpět do posuvníku (`acond_sync_dhw_temp_slider`).
- **Časový plán TUV** zapíná a vypíná **R805.3** přes webové rozhraní (`shell_command.acond_dhw_schedule_off/on`). Ověřeno v květnu.
- **HDO / VT:** Acond ve VT neběží vůbec, signál je `binary_sensor.acond_hdo_blokace`. Rozpis za 15 dní seděl na minutu:
  - Po–Pá: 06:20–07:20 · 08:55–09:55 · 14:00–15:00 · 20:00–21:00
  - So–Ne: 08:45–09:45 · 12:30–13:30 · 17:30–18:30 · 20:30–21:30
- Ohřev celé nádrže trvá 40–90 min a stojí zhruba 3–4 kWh elektřiny. Mezi −3 a −8 °C venku je rozdíl v účinnosti jen 5–15 %. Večerní ohřev je energeticky nastejno s ranním a je lepší kvůli komfortu.
- Cirkulace TUV (`switch.sonoff_1002184724`) jede 5 min po pohybu v koupelně rodičů, nejvýš jednou za 30 min (od 6. 12.).

## Přístupy

| | Jak | Plus | Mínus |
|---|---|---|---|
| A | Přepínat časový plán Acondu (R805.3) | ověřená páka | Když HA vypadne s plánem „neohřívat“, voda vychladne. Hrubé řízení. |
| **B (vybráno)** | Plán v Acondu **trvale vypnutý**, HA mění **žádanou teplotu** podle režimu | Acond vždy drží aspoň minimum. Jemné řízení. Jde přes Modbus. | Je potřeba změřit hysterezi Acondu. |
| C | Nechat Acond a jen upravit jeho okna | nic se nestaví | Neřeší ohřev uprostřed sprchy. Nejde optimalizovat. |

## Verze 1 — zjednodušená (rozhodnutí uživatele 2026-12-06)

Hlídání minima a detekce odběru **počkají na 2–3 čidla v boxu**. Spodní čidlo samo stav nádrže zkresluje, protože po sprše je dole studeno, i když je nahoře horká voda.

Verze 1 je jen časový program žádané (plán v Acondu vypnutý, HA zapisuje přes Modbus):

| Režim | Kdy | Žádaná |
|---|---|---|
| `rano` | ranní okno | **40 °C** |
| `ohrev` | cyklus 1 (odpoledne) | **50 °C** |
| `vecer` | cyklus 2 (po koupání dětí 19–20:30) | **40 °C** |
| `klid` | mimo okna | **25 °C**: prakticky neohřívá, jen pojistka při úplně vyprázdněné nádrži |

- Okna jsou nastavitelná (`input_datetime`), Po–Pá jinak než So–Ne, a mimo VT.
- Zápis při změně režimu a navíc každých 30 min.
- Výpadek HA: zůstane poslední hodnota. Rizikem je `klid` 25 °C, proto HA pošle upozornění, když bude dole déle než 6 h pod 25 °C. Záloha: zapnout zpět plán Acondu (R805.3 = 1).

Pokračování (minimum, detekce odběru) podle níže uvedeného návrhu, až budou čidla.

## Návrh (varianta B) — cílový stav

### Režimy a žádané teploty

HA každou minutu vybere jeden režim a jeho žádanou zapíše do Acondu. Zapisuje se při změně a navíc každých 30 min, kvůli limitu MaxCommDataRefresh 40:00 na Acondu.

| Režim | Kdy | Žádaná (výchozí, nastavitelná) |
|---|---|---|
| `udrzovaci` | mimo okna | **40 °C**: minimum, aby voda nikdy nedošla |
| `rano` | ranní okno | **43 °C**: jen na omezenou hygienu |
| `ohrev` | odpolední a večerní okno | **50 °C** |
| `odber` | probíhá odběr a ještě 10 min po něm | **35 °C**: Acond nezačne ohřívat uprostřed sprchy |

Pořadí priorit: `odber` > okna > `udrzovaci`.

Režim `odber` trvá nejvýš 45 min, pak se vrátí podle oken. Je to pojistka proti chybné detekci.

### Okna (`input_datetime`, nastavitelná na dashboardu)

| | ranní (`rano`) | hlavní (`ohrev`) | večerní (`ohrev`) |
|---|---|---|---|
| Po–Pá | 04:30–06:15 | 12:00–14:00 | 21:00–22:30 |
| So–Ne | 06:00–08:30 | 14:00–17:00 | 21:30–23:00 |

Okno končí aspoň pár minut před dalším VT. Kdyby VT přece začalo během okna, Acond ohřev sám zastaví a okno pokračuje po VT, pokud ještě trvá. V první verzi jsou okna pevná. Automatické odvození z historie HDO přijde později.

### Detekce odběru

`binary_sensor.tuv_odber`. Zapne se, když platí **kterékoli**:
- „LK3 TUV výstup“ stoupne o ≥ 3 °C za ≤ 2 min, tedy teplá voda proudí trubkou,
- spodní čidlo klesne o ≥ 1 °C za ≤ 3 min, když Acond neohřívá.

**Neplatí** během běhu cirkulace a 10 min po něm, protože cirkulace teče stejnou trubkou.

Vypne se, když výstup 5 min klesá nebo stojí a spodní čidlo se nehýbe.

Prahy jsou výchozí. Doladíme je ve fázi „stín“ podle skutečných sprch.

### Vypnutí časového plánu Acondu

Při nasazení se přes web jednou zapíše R805.3 = 0. HA hlídá, že plán zůstává vypnutý: pokud se v pollingu objeví 1, zapíše znovu 0 a upozorní.

Tlačítko „Mimořádný ohřev“ se upraví: místo přepínání plánu dočasně nastaví režim `ohrev` do konce ohřevu.

### Výpadek HA

V Acondu zůstane poslední žádaná:
- nejčastěji 40 °C (`udrzovaci`): v pořádku,
- nejhůř 35 °C (`odber`): voda vlažná, ale ne studená.

Co Acond udělá po uplynutí limitu MaxCommDataRefresh, je neověřené. Ověří se testem: na 45 min zastavit zápisy a sledovat.

Záloha: nastavit v Acondu jeho vlastní časový plán tak, aby dával smysl i bez HA, a v nouzi ho stačí jedním kliknutím zapnout.

### Legionela

1. 12. ohřál Acond na 59 °C. Vypadá to na jeho vlastní týdenní antilegionelní cyklus. Necháváme ho Acondu. Ve fázi „stín“ ověřit, že běží i s vypnutým plánem a se žádanou 40 °C.

### Dashboard (Technika → TUV)

Režim a důvod, žádaná teď, okna, teploty režimů, `tuv_odber`, graf 48 h. Graf už je, doplní se o režim a odběr.

## Postup

1. **Stín (2–3 dny):** HA počítá režim a detekci odběru, ale nic nezapisuje, jen loguje. Ověříme detekci proti skutečným sprchám a změříme hysterezi Acondu (při jaké spodní teplotě začíná ohřívat vzhledem k žádané).
2. **Ostrý provoz:** vypnout plán R805.3 a HA začne zapisovat žádanou.
3. **Vyhodnocení po týdnu:** hodiny pod 35 °C dole, počet ohřevů a přerušených ohřevů, kWh na TUV za den, stížnosti na studenou vodu.
4. **Později:** čidlo nahoře v nádrži a výpočet zásoby teplé vody, okna podle počasí (hlavní ohřev v nejteplejší části dne), automatické okno z historie HDO, optimalizace teplot podle skutečné spotřeby.

## Soubory

- `acond/tuv_rizeni_package.yaml` → `/config/packages/tuv_rizeni.yaml`: helpery, `binary_sensor.tuv_odber`, `sensor.tuv_rezim`, automatizace zápisu.
- Úprava `acond/automation_acond.yaml`: boost, sync posuvníku. Sync se nesmí prát s HA řízením, posuvník bude ukazovat, ne řídit.
- Dashboard: `acond/dashboard_acond.yaml`.

## Nechávám na implementaci

- Přesné šablony detekce, názvy entit, rozložení dashboardu.
- Jestli „stín“ loguje do logbooku, nebo do `sensor.tuv_rezim_navrh`.
