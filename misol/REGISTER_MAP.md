# Misol WN90LP - Modbus Register Map

Zdroj: WN90LP Modbus RTU Protocol V1.0.1

## Komunikace

| Parametr | Hodnota |
|----------|---------|
| Protokol | Modbus RTU (via Waveshare RS485-to-ETH) |
| Baud rate | 9600 (default) |
| Data bits | 8, None parity, 1 stop bit |
| Function code | 0x03 (Read Holding Registers) |
| Slave address | 0x90 (144 dec) - default |
| CRC | Polynomial 0x8005 |

## Konfigurace registry (R/W)

| Adresa (hex) | Adresa (dec) | Funkce | R/W | Popis |
|---|---|---|---|---|
| 0x0160 | 352 | Device model | RO | Model code (0x90) |
| 0x0161 | 353 | Baud rate | RW | 1=4800, 2=9600, 3=19200, 4=115200 |
| 0x0162 | 354 | Device address | RW | Range 1-252 |
| 0x0163 | 355 | Device ID MSB | RO | |
| 0x0164 | 356 | Device ID LSB | RO | |

## Senzorové registry (RO)

| Adresa (hex) | Adresa (dec) | Veličina | Výpočet | Rozsah | Invalid |
|---|---|---|---|---|---|
| 0x0165 | 357 | Osvětlení | raw × 10 lux | 0 - 300 000 lx | 0xFFFF |
| 0x0166 | 358 | UV index | raw / 10 | 0 - 15.0 | 0xFFFF |
| 0x0167 | 359 | Teplota | (raw - 400) / 10 °C | -40.0 - 60.0 °C | 0x7FF |
| 0x0168 | 360 | Vlhkost | raw % | 1 - 99 % | 0xFFFF |
| 0x0169 | 361 | Rychlost větru | raw × 0.1 m/s | 0 - 40 m/s | 0xFFFF |
| 0x016A | 362 | Nárazy větru | raw × 0.1 m/s | 0 - 40 m/s | 0xFFFF |
| 0x016B | 363 | Směr větru | raw ° | 0 - 359° | 0xFFFF |
| 0x016C | 364 | Srážky | raw × 0.1 mm | kumulativní | - |
| 0x016D | 365 | Abs. tlak | raw × 0.1 hPa | | 0xFFFF |

## Ověřeno mbpoll testem

```
mbpoll -0 -a 144 -t 4 -r 357 -c 8 -1 192.168.5.23 -p 4196
[357]=0   → Light=0 lx
[358]=0   → UV=0
[359]=625 → Temp=(625-400)/10=22.5°C
[360]=31  → Humidity=31%
[361]=5   → Wind=0.5 m/s
[362]=6   → Gust=0.6 m/s
[363]=193 → Dir=193°
[364]=0   → Rain=0 mm
```

## Poznámky

- Waveshare RS485-to-ETH(B) bridge: `192.168.5.23:4196`
- mbpoll `-t 4` = holding registers (FC3), `-0` = 0-based addressing
- HA Modbus používá 0-based addressing (address: 357 = register 0x0165)
- Teplota používá offset +400 (nikdy záporný raw value)
- Srážky jsou kumulativní od posledního resetu zařízení
