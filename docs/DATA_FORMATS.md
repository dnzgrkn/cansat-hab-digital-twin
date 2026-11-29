# Data Formats and Conventions (v2)

This file defines how data moves between our parts of the project. Everyone reads from and writes to these formats, so that nobody has to wait for anybody else: until the real data exists, you can work with a dummy file in the same format.

**Status:** v2 – updated for the SolidWorks tool chain. Changes go through a PR to this file.

---

## 1. General rules

| Rule | Value |
|---|---|
| Units | SI everywhere in exchange files: m, kg, s, Pa, °C, m/s. Exceptions are named in the column name. |
| Column names | `snake_case` with a unit suffix: `altitude_m`, `pressure_pa`, `temp_c` |
| CSV | UTF-8, comma `,` as delimiter, dot `.` as decimal separator, one header row, no index column |
| Time | `t_s` = seconds since **balloon launch** (t = 0). Same clock in every file. |
| Booleans | `0` / `1` |
| File names | lowercase, underscores, version suffix: `container_v1.step`, `trajectory_v2.csv` |
| Versions | Never silently overwrite an exchange file. Bump the version (`_v2`) and say what changed in the PR. |
| Shared values | Only in `params/mission_params.yaml`. Never hard-code them. |

---

## 2. Coordinate frames

**World frame (descent, telemetry, Unity replay)**

- Origin: launch point on the ground.
- `x_m` = East, `y_m` = North, `altitude_m` = up (above launch point).
- Launch point latitude/longitude: `launch_lat_deg`, `launch_lon_deg` in `mission_params.yaml`.

**Body frame (CAD, FEA, thermal)**

- Origin: center of the container's bottom face.
- +Z: along the container axis, toward the top (parachute side).
- +X, +Y: right-handed, +X toward the PocketQube deployment rail opening.
- The FEA and thermal results MUST use the same frame as the CAD, so results can be put back on the model in Unity.

Note for Unity: Unity is Y-up, left-handed. The conversion (Z-up → Y-up) is done only on the Unity side.

---

## 3. Hand-offs

### 3.1 CAD → analysis and Unity (Ege)

| Use | Format | Location | Notes |
|---|---|---|---|
| Source | `.SLDPRT` / `.SLDASM` | `cad/` | SolidWorks native, mm |
| Analysis | `.step` (AP214) | `cad/exports/` | STEP stores units; mm |
| Unity | `.stl` (fine resolution) | `cad/exports/` | SolidWorks STL options: custom, small deviation/angle — the container at coarse resolution has only ~580 triangles, too few for smooth color maps; mm is fine; Furkan scales in Blender |

Required files (each part as a separate solid, named the same in every export):

- `container_stowed_vN.step` / `container_stowed_vN.stl`
- `pocketqube_stowed_vN.step` / `pocketqube_stowed_vN.stl`
- `pocketqube_deployed_vN.step` / `pocketqube_deployed_vN.stl` (solar panels open, boom extended)

File names: lowercase, no spaces, version suffix (e.g. `container_v2.step`, `assembly_v2.stl`).

Part names inside the files: `container_shell`, `container_top_disk`, `container_bottom_disk`, `pq_body`, `pq_panel_left`, `pq_panel_right`, `pq_boom`, `pq_rail`.

Mass table: `cad/mass_table_vN.csv`

```
part_name,material,volume_m3,density_kgpm3,mass_kg
```

### 3.2 Descent model → flight software and Unity (Hüseyin, Caner)

The descent model outputs the "true" flight: where each body really is. One file per body:

- `descent/output/trajectory_container_vN.csv`
- `descent/output/trajectory_payload_vN.csv` (from separation onward; before separation, the payload is inside the container)

Rate: **10 Hz**.

```
t_s,altitude_m,x_m,y_m,vx_mps,vy_mps,vz_mps,
air_density_kgpm3,air_temp_c,air_pressure_pa,
wind_x_mps,wind_y_mps,phase
```

- `vz_mps` is negative when falling.
- `phase`: `ASCENT`, `DESCENT`, `LANDED`.
- Ascent is modelled simply with a constant rate: `ascent_rate_mps` in `mission_params.yaml`.
- Events file: `descent/output/events_vN.csv`

```
t_s,event,body
```

  Events: `RELEASE`, `CONTAINER_CHUTE_OPEN`, `SEPARATION`, `PQ_CHUTE_OPEN`, `CONTAINER_LANDED`, `PQ_LANDED`.

### 3.3 Flight software (SITL) → ground station and Unity (Deniz)

The SITL reads the trajectory files, makes the flight decisions, adds sensor noise and writes telemetry. This is what the ground station and Unity show.

- `telemetry/output/telemetry_container_vN.csv`
- `telemetry/output/telemetry_payload_vN.csv`

Rate: **1 Hz** (to be confirmed against the guide, CTR16).

**Container telemetry:**
```
t_s,packet_count,state,altitude_m,pressure_pa,temp_internal_c,voltage_v,
gps_lat_deg,gps_lon_deg,gps_alt_m,gps_sats,cmd_echo
```

**Payload (PocketQube) telemetry:**
```
t_s,packet_count,state,altitude_m,pressure_pa,temp_internal_c,voltage_v,
gyro_x_dps,gyro_y_dps,gyro_z_dps,accel_x_mps2,accel_y_mps2,accel_z_mps2,
mag_x_ut,mag_y_ut,mag_z_ut,gps_lat_deg,gps_lon_deg,gps_alt_m,gps_sats,
panel_voltage_v,panels_deployed,boom_deployed,
ext_temp_c,humidity_pct,uv_index,cmd_echo
```
(In the real files each header is one line; long headers are split here only for reading.)

**States:**

| Container | Payload |
|---|---|
| `PRE_LAUNCH` | `STOWED` |
| `ASCENT` | `SEPARATED` |
| `RELEASED` | `PANELS_DEPLOYED` |
| `DESCENT` | `BOOM_DEPLOYED` |
| `SEPARATION_DONE` | `LANDED` |
| `LANDED` | |

These column names and states will be checked against the AAS 2027 telemetry fields (Mustafa, requirements list). The AAS packet string itself (comma-separated, fixed field order) is produced as a second output from this CSV, so the CSV stays easy to use.

### 3.4 FEA and thermal → Unity (Caner, Hüseyin → Mehmet, Furkan)

FEA is done in **SolidWorks Simulation** (replaces Salome + Elmer).

**Step 1 – Raw export (Caner, Hüseyin)**
- Run every study on the current CAD assembly, in the **default coordinate system**
  (body frame, section 2: origin at the container's bottom-face center, +Z up).
- Export nodal results with Results → List (node number, X, Y, Z, value) and save as CSV.
- Location: `analysis/<structural|thermal>/raw/<case>_<field>_vN.csv` (unchanged SolidWorks output).

**Step 2 – Standard CSV (Mehmet, `tools/fea_to_unity.py`)**
- Location: `analysis/<structural|thermal>/results/<case>_vN.csv`
- Units: SI (m, Pa, °C).

      node_id,x_m,y_m,z_m,von_mises_pa,ux_m,uy_m,uz_m,temperature_c

- Fields a case does not have are written as `0` (e.g. temperature in a structural case).
- The exact raw column names and units depend on the SolidWorks version; the converter is written after the first sample export.

**Step 3 – Unity (Furkan)**
- For every vertex of the Unity mesh, take the value of the nearest FEA node
  (after converting Unity Y-up back to the body frame and m ↔ mm) and color it with a fixed colormap.
- The Unity mesh comes from a fine-resolution STL export of the same CAD version.
- Optional: show the displaced shape with an exaggeration factor.

Case names: `opening_shock`, `drop_30g`, `thermal_cold`, `thermal_hot`.

Each case also gets a summary CSV: `<case>_summary_vN.csv`

    case,max_von_mises_pa,yield_strength_pa,factor_of_safety,max_displacement_m,min_temp_c,max_temp_c

---

## 4. Additions to `params/mission_params.yaml`

```yaml
ascent_rate_mps: 5              # TODO: confirm
launch_lat_deg: 38.0            # TODO: choose a launch site
launch_lon_deg: 27.0            # TODO: choose a launch site
telemetry_rate_hz: 1            # TODO: confirm against guide (CTR16)
trajectory_rate_hz: 10
```

---

## 5. Who depends on what

| File | Produced by | Used by |
|---|---|---|
| `mission_params.yaml` | Mustafa | everyone |
| CAD exports + mass table | Ege | Caner, Hüseyin, Furkan, Mustafa |
| `trajectory_*.csv`, `events_*.csv` | Hüseyin, Caner | Deniz, Furkan |
| `telemetry_*.csv` | Deniz | Mehmet, Furkan |
| FEA standard CSV + summaries | Caner, Hüseyin (raw), Mehmet (standard CSV) | Furkan, Mustafa |

---

## Changelog

| Version | Date | Summary |
|---|---|---|
| v1 | 2026-11-26 | First version. |
| v2 | 2026-11-29 | SolidWorks CAD (replaces FreeCAD); SolidWorks Simulation FEA (replaces Salome + Elmer); new FEA → Unity format (section 3.4). |
