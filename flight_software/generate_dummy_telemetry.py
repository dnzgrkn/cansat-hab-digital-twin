"""Generate dummy telemetry CSV files in the format of telemetry/TELEMETRY_FORMAT.md.

The flight here is deliberately simple (constant ascent rate, steady-state
parachute descent, constant wind). It is NOT the real simulation: it only
exists so the ground station and Unity can be built before the real SITL
output is ready.

Usage:
    python flight_software/generate_dummy_telemetry.py
    python flight_software/generate_dummy_telemetry.py --out telemetry/dummy --seed 1
"""

from __future__ import annotations

import argparse
import csv
import math
import random
from pathlib import Path

# ---------------------------------------------------------------------------
# Mission values. Read from params/mission_params.yaml when available.
# ---------------------------------------------------------------------------
DEFAULTS = {
    "release_altitude_m": 25000.0,
    "separation_fraction": 0.9,
    "ascent_rate_mps": 5.0,
    "container_descent_rate_mps": 10.0,  # sea-level steady rate, container alone
    "pq_descent_rate_mps_min": 3.0,
    "pq_descent_rate_mps_max": 5.0,
    "launch_lat_deg": 38.0,
    "launch_lon_deg": 27.0,
}
COMBINED_SEA_LEVEL_RATE_MPS = 13.7  # container + PocketQube under the container chute
WIND_EAST_MPS = 6.0
WIND_NORTH_MPS = 2.0
PRE_LAUNCH_S = 30
POST_LANDING_S = 30
PANEL_DELAY_S = 5
BOOM_COMMAND_DELAY_S = 20  # after panels deploy
CHUTE_OPEN_DELAY_S = 2     # RELEASED -> DESCENT


def load_params(repo_root: Path) -> dict:
    params = dict(DEFAULTS)
    path = repo_root / "params" / "mission_params.yaml"
    if not path.exists():
        return params
    try:
        import yaml  # type: ignore
    except ImportError:
        print("PyYAML not installed, using built-in defaults.")
        return params
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    for key in params:
        if key in data and data[key] is not None:
            params[key] = float(data[key])
    return params


# ---------------------------------------------------------------------------
# 1976 U.S. Standard Atmosphere, 0-32 km
# ---------------------------------------------------------------------------
G0 = 9.80665
R_AIR = 287.053
RHO0 = 1.225


def atmosphere(h_m: float) -> tuple[float, float, float]:
    """Return (temperature_K, pressure_Pa, density_kg_m3) at geopotential altitude h."""
    h = max(0.0, min(h_m, 32000.0))
    if h <= 11000:
        t = 288.15 - 0.0065 * h
        p = 101325.0 * (t / 288.15) ** (G0 / (R_AIR * 0.0065))
    elif h <= 20000:
        t = 216.65
        p = 22632.06 * math.exp(-G0 * (h - 11000) / (R_AIR * t))
    else:
        t = 216.65 + 0.001 * (h - 20000)
        p = 5474.89 * (t / 216.65) ** (-G0 / (R_AIR * 0.001))
    return t, p, p / (R_AIR * t)


def pressure_to_altitude(p_pa: float) -> float:
    """Invert the standard atmosphere by bisection (what a barometric sensor would do)."""
    lo, hi = 0.0, 32000.0
    for _ in range(50):
        mid = 0.5 * (lo + hi)
        if atmosphere(mid)[1] > p_pa:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def steady_rate(sea_level_rate: float, h: float) -> float:
    """Steady descent rate scales with 1/sqrt(density)."""
    return sea_level_rate * math.sqrt(RHO0 / atmosphere(h)[2])


# ---------------------------------------------------------------------------
# Truth trajectory (1 Hz)
# ---------------------------------------------------------------------------
def simulate(params: dict) -> dict:
    release_alt = params["release_altitude_m"]
    sep_alt = params["separation_fraction"] * release_alt
    pq_rate = 0.5 * (params["pq_descent_rate_mps_min"] + params["pq_descent_rate_mps_max"])

    container = []  # dicts: t, h, x, y, vz
    payload = []
    events = {}

    t, h, x, y = -float(PRE_LAUNCH_S), 0.0, 0.0, 0.0
    phase = "PRE"
    pq = None  # payload state once separated
    landed_container_t = None
    landed_pq_t = None

    while True:
        # --- container ---
        if phase == "PRE":
            vz = 0.0
            if t >= 0:
                phase = "ASCENT"
        if phase == "ASCENT":
            vz = params["ascent_rate_mps"]
            if h >= release_alt:
                h = release_alt
                phase = "FALL_COMBINED"
                events["RELEASE"] = t
        if phase == "FALL_COMBINED":
            vz = -steady_rate(COMBINED_SEA_LEVEL_RATE_MPS, h)
            if h <= sep_alt:
                phase = "FALL_ALONE"
                events["SEPARATION"] = t
                pq = {"h": h, "x": x, "y": y}
        if phase == "FALL_ALONE":
            vz = -steady_rate(params["container_descent_rate_mps"], h)
        if phase == "LANDED":
            vz = 0.0

        if phase in ("ASCENT", "FALL_COMBINED", "FALL_ALONE"):
            h = max(0.0, h + vz)
            x += WIND_EAST_MPS
            y += WIND_NORTH_MPS
            if h == 0.0 and phase != "ASCENT":
                phase = "LANDED"
                landed_container_t = t
                events["CONTAINER_LANDED"] = t
        container.append({"t": t, "h": h, "x": x, "y": y, "vz": vz})

        # --- payload ---
        if pq is not None:
            if landed_pq_t is None:
                pvz = -steady_rate(pq_rate, pq["h"])
                pq["h"] = max(0.0, pq["h"] + pvz)
                pq["x"] += WIND_EAST_MPS
                pq["y"] += WIND_NORTH_MPS
                if pq["h"] == 0.0:
                    landed_pq_t = t
                    events["PQ_LANDED"] = t
            else:
                pvz = 0.0
            payload.append({"t": t, "h": pq["h"], "x": pq["x"], "y": pq["y"], "vz": pvz})

        done_c = landed_container_t is not None and t >= landed_container_t + POST_LANDING_S
        done_p = landed_pq_t is not None and t >= landed_pq_t + POST_LANDING_S
        if done_c and done_p:
            break
        t += 1.0

    # trim container rows after its own post-landing window
    container = [r for r in container if r["t"] <= landed_container_t + POST_LANDING_S]
    return {"container": container, "payload": payload, "events": events}


# ---------------------------------------------------------------------------
# Sensor models (simple, with noise)
# ---------------------------------------------------------------------------
M_PER_DEG_LAT = 111_320.0


def gps(row: dict, params: dict, rng: random.Random) -> tuple[float, float, float, int]:
    lat0, lon0 = params["launch_lat_deg"], params["launch_lon_deg"]
    lat = lat0 + (row["y"] + rng.gauss(0, 2.5)) / M_PER_DEG_LAT
    lon = lon0 + (row["x"] + rng.gauss(0, 2.5)) / (M_PER_DEG_LAT * math.cos(math.radians(lat0)))
    alt = max(0.0, row["h"] + rng.gauss(0, 4.0))
    sats = rng.randint(8, 12)
    return lat, lon, alt, sats


def baro(row: dict, rng: random.Random) -> tuple[float, float]:
    p = atmosphere(row["h"])[1] + rng.gauss(0, 3.0)
    alt = max(0.0, pressure_to_altitude(p))
    return p, alt


def internal_temp(prev: float, ambient_c: float) -> float:
    target = 0.4 * ambient_c + 15.0  # insulated box with electronics heating it
    return prev + 0.002 * (target - prev)


def fmt(v: float, d: int) -> str:
    return f"{v:.{d}f}"


CONTAINER_COLS = [
    "t_s", "packet_count", "state", "altitude_m", "pressure_pa", "temp_internal_c",
    "voltage_v", "gps_lat_deg", "gps_lon_deg", "gps_alt_m", "gps_sats", "cmd_echo",
]
PAYLOAD_COLS = [
    "t_s", "packet_count", "state", "altitude_m", "pressure_pa", "temp_internal_c", "voltage_v",
    "gyro_x_dps", "gyro_y_dps", "gyro_z_dps",
    "accel_x_mps2", "accel_y_mps2", "accel_z_mps2",
    "mag_x_ut", "mag_y_ut", "mag_z_ut",
    "gps_lat_deg", "gps_lon_deg", "gps_alt_m", "gps_sats",
    "panel_voltage_v", "panels_deployed", "boom_deployed",
    "ext_temp_c", "humidity_pct", "uv_index", "cmd_echo",
]


def container_rows(sim: dict, params: dict, rng: random.Random):
    ev = sim["events"]
    t_int = 20.0
    for i, r in enumerate(sim["container"], start=1):
        t = r["t"]
        if t < 0:
            state = "PRE_LAUNCH"
        elif "RELEASE" not in ev or t < ev["RELEASE"]:
            state = "ASCENT"
        elif t < ev["RELEASE"] + CHUTE_OPEN_DELAY_S:
            state = "RELEASED"
        elif t < ev["SEPARATION"]:
            state = "DESCENT"
        elif t < ev["CONTAINER_LANDED"]:
            state = "SEPARATION_DONE"
        else:
            state = "LANDED"
        amb_c = atmosphere(r["h"])[0] - 273.15
        t_int = internal_temp(t_int, amb_c)
        p, alt = baro(r, rng)
        lat, lon, galt, sats = gps(r, params, rng)
        volt = 4.15 - 0.6 * (i / len(sim["container"])) + rng.gauss(0, 0.005)
        yield [
            fmt(t, 1), str(i), state, fmt(alt, 1), fmt(p, 0), fmt(t_int + rng.gauss(0, 0.1), 1),
            fmt(volt, 2), fmt(lat, 6), fmt(lon, 6), fmt(galt, 1), str(sats), "NONE",
        ]


def payload_rows(sim: dict, params: dict, rng: random.Random):
    ev = sim["events"]
    t_sep = ev["SEPARATION"]
    t_panels = t_sep + PANEL_DELAY_S
    t_boom = t_panels + BOOM_COMMAND_DELAY_S
    t_int = atmosphere(sim["payload"][0]["h"])[0] - 273.15 + 20.0
    spin_dps = 25.0
    heading = 0.0
    n = len(sim["payload"])
    for i, r in enumerate(sim["payload"], start=1):
        t = r["t"]
        landed = "PQ_LANDED" in ev and t >= ev["PQ_LANDED"]
        panels = 1 if t >= t_panels else 0
        boom = 1 if t >= t_boom else 0
        if landed:
            state = "LANDED"
        elif boom:
            state = "BOOM_DEPLOYED"
        elif panels:
            state = "PANELS_DEPLOYED"
        else:
            state = "SEPARATED"
        cmd = "BOOM_DEPLOY" if t >= t_boom else "NONE"

        amb_k, _, _ = atmosphere(r["h"])
        amb_c = amb_k - 273.15
        t_int = internal_temp(t_int, amb_c)
        p, alt = baro(r, rng)
        lat, lon, galt, sats = gps(r, params, rng)

        # attitude: slow spin under the parachute, damped once landed
        rate = 0.0 if landed else spin_dps * (0.5 if boom else 1.0)
        heading = (heading + rate) % 360.0
        gyro = (rng.gauss(0, 1.5), rng.gauss(0, 1.5), rate + rng.gauss(0, 1.0))
        if t - t_sep < 3:  # separation jolt
            accel = (rng.gauss(0, 4), rng.gauss(0, 4), 9.81 + rng.gauss(15, 5))
        else:
            accel = (rng.gauss(0, 0.3), rng.gauss(0, 0.3), 9.81 + rng.gauss(0, 0.3))
        hr = math.radians(heading)
        bx, by, bz = 26.0, 2.0, -40.0  # rough Earth field near Izmir, uT
        noise = 0.4 if boom else 3.0     # boom moves the sensor away from electronics noise
        mag = (bx * math.cos(hr) + by * math.sin(hr) + rng.gauss(0, noise),
               -bx * math.sin(hr) + by * math.cos(hr) + rng.gauss(0, noise),
               bz + rng.gauss(0, noise))

        panel_v = 0.0
        if panels:
            panel_v = max(0.0, 5.2 * (0.7 + 0.3 * math.cos(hr)) + rng.gauss(0, 0.05))
        volt = 4.1 - 0.4 * (i / n) + (0.05 if panels else 0.0) + rng.gauss(0, 0.005)

        ext_temp = amb_c + rng.gauss(0, 0.3)
        hum = min(100.0, max(0.0, 70.0 * math.exp(-r["h"] / 2500.0) + 1.0 + rng.gauss(0, 0.5)))
        uv = max(0.0, 6.0 + 0.35 * r["h"] / 1000.0 + rng.gauss(0, 0.2))

        yield [
            fmt(t, 1), str(i), state, fmt(alt, 1), fmt(p, 0), fmt(t_int + rng.gauss(0, 0.1), 1),
            fmt(volt, 2),
            *(fmt(v, 2) for v in gyro), *(fmt(v, 3) for v in accel), *(fmt(v, 2) for v in mag),
            fmt(lat, 6), fmt(lon, 6), fmt(galt, 1), str(sats),
            fmt(panel_v, 2), str(panels), str(boom),
            fmt(ext_temp, 1), fmt(hum, 1), fmt(uv, 1), cmd,
        ]


def write_csv(path: Path, cols: list[str], rows) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(cols)
        for row in rows:
            assert len(row) == len(cols)
            w.writerow(row)
            n += 1
    return n


def main() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=repo_root / "telemetry" / "dummy")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--version", default="v1")
    args = ap.parse_args()

    params = load_params(repo_root)
    rng = random.Random(args.seed)
    sim = simulate(params)

    nc = write_csv(args.out / f"telemetry_container_{args.version}.csv", CONTAINER_COLS,
                   container_rows(sim, params, rng))
    npay = write_csv(args.out / f"telemetry_payload_{args.version}.csv", PAYLOAD_COLS,
                     payload_rows(sim, params, rng))

    ev = sim["events"]
    print(f"container rows: {nc}, payload rows: {npay}")
    for name, t in sorted(ev.items(), key=lambda kv: kv[1]):
        print(f"  {name:<17} t = {t:8.0f} s  ({t / 60:6.1f} min)")


if __name__ == "__main__":
    main()
