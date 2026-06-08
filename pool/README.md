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
- `dashboard_bazen.yaml` — Lovelace view (vlož přes UI → Edit Dashboard → Raw config).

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
