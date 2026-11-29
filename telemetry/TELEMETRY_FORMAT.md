# Telemetry Format Specification (v1)

Owner: Deniz Gürkan (`flight_software/`, `telemetry/`)
Consumers: Mehmet (Open MCT ground station), Furkan (Unity XR replay)
Parent document: `docs/DATA_FORMATS.md` (section 3.3)

This file is the detailed contract for the telemetry CSV files. If you read telemetry, code against this file. If something here conflicts with `DATA_FORMATS.md`, this file wins for telemetry and `DATA_FORMATS.md` will be updated.

---

## 1. Files

| File | Body | Starts | Ends |
|---|---|---|---|
| `telemetry/output/telemetry_container_vN.csv` | Container | t = −30 s (pre-launch) | container landed + 30 s |
| `telemetry/output/telemetry_payload_vN.csv` | PocketQube | separation | PocketQube landed + 30 s |

The PocketQube is powered off inside the container until separation, so its file starts at separation.

Dummy files (fake but realistic data, same format) are in `telemetry/dummy/`. They are produced by `flight_software/generate_dummy_telemetry.py`. Use them until the real SITL output exists.

---

## 2. CSV rules

- UTF-8, comma delimiter, dot decimal separator, one header row, `\n` line endings.
- Rate: **1 Hz** (one row per second). `t_s` increases by exactly 1.0 between rows.
- No empty fields. Every row has every column.
- Booleans are `0` / `1`.
- `t_s` = seconds since balloon launch. Negative values = pre-launch.
- Column order is fixed as listed below. Readers should still look columns up by name, not by position.

---

## 3. Container columns

| # | Column | Type | Unit | Decimals | Typical range | Notes |
|---|---|---|---|---|---|---|
| 1 | `t_s` | float | s | 1 | −30 … ~7000 | mission time |
| 2 | `packet_count` | int | – | 0 | 1 … | +1 every row, starts at 1 |
| 3 | `state` | string | – | – | see section 5 | |
| 4 | `altitude_m` | float | m | 1 | 0 … 25 000 | from barometric pressure, relative to launch site |
| 5 | `pressure_pa` | float | Pa | 0 | 2 500 … 101 325 | |
| 6 | `temp_internal_c` | float | °C | 1 | −30 … 40 | inside the container |
| 7 | `voltage_v` | float | V | 2 | 3.3 … 4.2 | battery |
| 8 | `gps_lat_deg` | float | ° | 6 | | WGS84 |
| 9 | `gps_lon_deg` | float | ° | 6 | | WGS84 |
| 10 | `gps_alt_m` | float | m | 1 | 0 … 25 000 | above launch site |
| 11 | `gps_sats` | int | – | 0 | 0 … 14 | |
| 12 | `cmd_echo` | string | – | – | | last command received, `NONE` if none |

---

## 4. PocketQube (payload) columns

| # | Column | Type | Unit | Decimals | Typical range | Notes |
|---|---|---|---|---|---|---|
| 1 | `t_s` | float | s | 1 | | |
| 2 | `packet_count` | int | – | 0 | 1 … | |
| 3 | `state` | string | – | – | see section 5 | |
| 4 | `altitude_m` | float | m | 1 | 0 … 22 500 | |
| 5 | `pressure_pa` | float | Pa | 0 | | |
| 6 | `temp_internal_c` | float | °C | 1 | −30 … 40 | |
| 7 | `voltage_v` | float | V | 2 | 3.3 … 4.2 | |
| 8–10 | `gyro_x_dps`, `gyro_y_dps`, `gyro_z_dps` | float | °/s | 2 | −360 … 360 | body rates |
| 11–13 | `accel_x_mps2`, `accel_y_mps2`, `accel_z_mps2` | float | m/s² | 3 | −50 … 50 | |
| 14–16 | `mag_x_ut`, `mag_y_ut`, `mag_z_ut` | float | µT | 2 | −65 … 65 | magnetometer at the boom tip |
| 17 | `gps_lat_deg` | float | ° | 6 | | |
| 18 | `gps_lon_deg` | float | ° | 6 | | |
| 19 | `gps_alt_m` | float | m | 1 | | |
| 20 | `gps_sats` | int | – | 0 | 0 … 14 | |
| 21 | `panel_voltage_v` | float | V | 2 | 0 … 6 | 0 while panels are stowed |
| 22 | `panels_deployed` | bool | – | – | 0/1 | |
| 23 | `boom_deployed` | bool | – | – | 0/1 | |
| 24 | `ext_temp_c` | float | °C | 1 | −60 … 40 | science payload |
| 25 | `humidity_pct` | float | % | 1 | 0 … 100 | science payload |
| 26 | `uv_index` | float | – | 1 | 0 … 20 | science payload |
| 27 | `cmd_echo` | string | – | – | | |

---

## 5. States and transitions

### Container

| State | Entered when |
|---|---|
| `PRE_LAUNCH` | power-on, before launch (t < 0) |
| `ASCENT` | altitude rising above 50 m |
| `RELEASED` | released from the balloon (altitude starts to fall) |
| `DESCENT` | container parachute open (descent rate settles) |
| `SEPARATION_DONE` | PocketQube released at 90% of peak altitude |
| `LANDED` | altitude < 5 m and descent rate < 0.5 m/s for 5 s |

### PocketQube

| State | Entered when |
|---|---|
| `SEPARATED` | separation from the container (first row of the file) |
| `PANELS_DEPLOYED` | 5 s after separation (C6) |
| `BOOM_DEPLOYED` | after the `BOOM_DEPLOY` command (C9) |
| `LANDED` | same rule as the container |

States only move forward. A state never goes back.

---

## 6. Commands (`cmd_echo`)

| Command | Target | Effect |
|---|---|---|
| `NONE` | both | no command received yet |
| `BOOM_DEPLOY` | payload | extends the 220 mm magnetometer boom |
| `CAM_ON` | payload | starts nadir video (not represented by any column yet) |

`cmd_echo` keeps showing the last received command until a new one arrives.

---

## 7. AAS packet string

The AAS competition defines its own comma-separated telemetry packet with a fixed field order. Our CSV stays the main format because it is easy to read. The SITL will also write the AAS-style packets as a plain text file (`telemetry_container_vN.aas.txt`, one packet per line) once the field list has been checked against the 2027 guide (Mustafa, requirements list).

---

## 8. Changes

Any change to this file goes through a PR and bumps the version (v1 → v2). Mehmet and Furkan must approve changes that rename or remove columns.

| Version | Date | Change |
|---|---|---|
| v1 | 2026-11-26 | First version |
