#!/usr/bin/env python3
"""python plot_cycles.py measurements.csv requirements.json output_directory"""
import sys
sys.dont_write_bytecode = True

import json
import math
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET

from records import Config, choice, cycles, integer, mass_in_g, norm, num, preprocess, width_in_mm
from vector import draw

DIRECTIONS = ("charge", "discharge")
TYPES = {"charge": "chargecapacity charging chg qcharge qchg 充电 充电容量",
         "discharge": "dischargecapacity discharging dchg qdischarge qdis qdchg 放电 放电容量"}
MODES = {"step": "stepreset resetperstep stepwise perstep stepcumulative 每工步清零 工步重置",
         "phase": "reset perphase phasereset resetperphase cycle_reset percycle perbranch local halfcycle reset_each_step_or_phase 阶段清零",
         "cumulative": "continuous cumulativeacrosscycles total global monotonic runningtotal 累计 累积",
         "delta": "net signed difference baseline subtractfirst netcapacity relative 相对",
         "incremental": "increments increment differential deltaq 逐点增量",
         "auto": "automatic 自动"}


def divide(a, b):
    return None if a is None or b is None or b <= 0 else 100*a/b


def collect(groups, cfg, meta, warn):
    mode = choice(cfg.get("capacity_mode capacity_counter_mode capacity_counting_mode capacity_recording capacity_counter capacity_reset_mode capacity_format", "auto"), MODES)
    meta["counter_mode"] = mode
    source = cfg.get("capacity_source")
    previous = {}
    output = {}
    for n, rows in groups.items():
        state = {s: dict(total=0., points=[], prev=None, valid=True, base=None, endpoint=None, count=0, spans=0) for s in DIRECTIONS}
        last, last_step = None, None
        for r in rows:
            s = r["stage"]
            if s not in DIRECTIONS:
                last = None
                continue
            key = s if s in meta["columns"] and source not in ("single", "common", "capacity") else "capacity"
            q, v = r.get(key), r.get("voltage")
            a = state[s]
            change = last != s or last_step != r["step"]
            fresh = change or a["count"] == 0
            last, last_step = s, r["step"]
            a["count"] += 1
            if fresh:
                a["spans"] += 1
                if a["points"]:
                    a["points"].append(None)
                if mode == "step" and a["count"] > 1:
                    if a["endpoint"] is None:
                        a["valid"] = False
                    else:
                        a["total"] = a["endpoint"]
                    a["prev"] = None
                if mode in ("delta", "cumulative"):
                    ref = previous.get(key, 0.) if mode == "cumulative" else q
                    a["base"] = ref
                    if ref is None or (a["endpoint"] is None and a["count"] > 1):
                        a["valid"] = False
                    elif a["count"] > 1:
                        a["total"] = a["endpoint"]
            previous[key] = q
            if q is None:
                a["endpoint"] = None
                if mode == "incremental":
                    a["valid"] = False
                a["points"].append(None)
                warn("Missing capacity at cycle "+str(n))
                continue
            x = abs(q)
            if mode in ("delta", "cumulative"):
                x = abs(q - a["base"]) if a["base"] is not None else None
            elif mode == "incremental":
                a["total"] += x
                x = 0
            elif mode == "auto" and a["prev"] is not None and x < a["prev"]-1e-9:
                if fresh or x < 1e-8:
                    a["total"] += a["prev"]
                    a["points"].append(None)
                    warn(f"Counter reset detected in cycle {n} {s}")
                else:
                    warn(f"Non-monotone {s} capacity in cycle {n}; check capacity_mode")
            a["prev"] = abs(q)
            a["endpoint"] = a["total"]+x if a["valid"] and x is not None else None
            if v is None:
                warn("Missing voltage at cycle "+str(n))
            a["points"].append(None if v is None or a["endpoint"] is None else (a["endpoint"], v))
        output[n] = state
        for s, a in state.items():
            if a["endpoint"] is None:
                warn(f"Cycle {n}: {s} endpoint unavailable")
    return output


def conventions(cfg):
    typ = choice(cfg.get("retention_capacity_type retention_capacity retention_basis_capacity capacity_for_retention retention_capacity_basis retention_type capacity_type 保持率容量类型", "discharge"), TYPES)
    basis = cfg.get("retention_reference_cycle retention_ref_cycle retention_base_cycle retention_baseline_cycle capacity_retention_reference_cycle reference_cycle baseline_cycle retention_reference retention_baseline retention_basis retention_cycle retention_reference_cycle_number retention_base retention_ref 保持率基准", "first_valid")
    ce = cfg.get("ce_definition coulombic_efficiency_definition coulombic_efficiency_formula ce_formula ce_mode efficiency_definition coulombic_efficiency ce 库仑效率定义", "discharge/charge")
    if isinstance(ce, dict):
        ce = ce["numerator"]+"/"+ce["denominator"]
    ce = norm(ce).removeprefix("ce").replace("100", "").replace("capacity", "").replace("容量", "").replace("q", "").replace("over", "").replace("dividedby", "").replace("to", "").replace("ratio", "")
    numerator = choice(ce, {"discharge": "dischargecharge dchgchg dchchg dischg disc dischch dchc dc 放电充电 放充",
                            "charge": "chargedischarge chgdchg chgdch chgdis cdis chdisch cd 充电放电 充放"})
    return typ, basis, numerator


def run(csv_path, config_path, folder):
    cfg = Config(json.loads(Path(config_path).read_text(encoding="utf-8-sig")))
    mass = mass_in_g(cfg)
    width = width_in_mm(cfg)
    warnings = Counter()

    def warn(msg):
        warnings[msg] += 1

    groups, meta = preprocess(csv_path, cfg, mass, warn)
    data = collect(groups, cfg, meta, warn)
    ordered = sorted(data)
    targets = cycles(cfg.get("target_cycles selected_cycles profile_cycles cycles_to_plot voltage_cycles curve_cycles plot_cycles charge_discharge_cycles cycles 目标循环", ordered[:3]), ordered)
    show = cycles(cfg.get("cycling_cycles performance_cycles cycle_range cycling_range", ordered), ordered)
    first, final = cfg.get("start_cycle min_cycle"), cfg.get("end_cycle max_cycle")
    show = sorted(n for n in show if (first is None or n >= integer(first)) and (final is None or n <= integer(final)))
    if not show:
        raise ValueError("Empty cycle range")
    typ, basis, num_key = conventions(cfg)
    den_key = "charge" if num_key == "discharge" else "discharge"

    def endpoint(n, key):
        return data[n][key]["endpoint"] if n in data else None

    if isinstance(basis, dict):
        basis = basis.get("cycle", basis.get("type"))
    if num(basis) is not None:
        base = integer(basis)
    elif norm(basis).startswith("cycle") and num(norm(basis)[5:]) is not None:
        base = integer(norm(basis)[5:])
    else:
        kind = choice(basis, {"first_valid": "firstvalidcycle firstavailable firstnonzero 首个有效循环",
                              "first": "firstcycle firstrecordedcycle 首圈", "target": "firsttargetcycle firstselectedcycle",
                              "maximum": "max peak maxcapacity maximumcapacity"})
        valid = [n for n in ordered if (endpoint(n, typ) or 0) > 0]
        base = {"first": ordered[0], "target": targets[0], "first_valid": next(iter(valid), None),
                "maximum": max(valid, key=lambda n: endpoint(n, typ), default=None)}[kind]
    ref = endpoint(base, typ)
    if not ref:
        warn("Reference capacity unavailable or zero; retention omitted")
    metrics = []
    for n in show:
        if n not in data:
            warn(f"Missing cycle {n}")
        charge, discharge = (endpoint(n, s) for s in DIRECTIONS)
        ce = divide(endpoint(n, num_key), endpoint(n, den_key))
        if ce is None:
            warn(f"CE unavailable for cycle {n}")
        metrics.append(dict(cycle=n, charge_mAh_g=charge, discharge_mAh_g=discharge,
                            retention_pct=divide(endpoint(n, typ), ref), ce_pct=ce))
    for n in targets:
        if n not in data:
            warn(f"Missing target cycle {n}")
        else:
            for s in DIRECTIONS:
                if not any(data[n][s]["points"]):
                    warn(f"No {s} profile at cycle {n}")
    visible = choice(cfg.get("plot_capacity_type cycling_capacity_type capacity_plot capacity_series", "both"),
                     dict(TYPES, both="all chargeanddischarge"))
    title = str(cfg.get("title figure_title", "Charge, discharge and cycling performance"))
    meta.update(mass_g=mass, width_mm=width, target_cycles=targets, retention_capacity=typ,
                reference_cycle=base, reference_mAh_g=ref, ce_definition=f"{num_key}/{den_key} × 100%",
                capacity_series=visible, unused_config=cfg.unused())
    if meta["unused_config"]:
        warn("Review unused configuration: "+", ".join(meta["unused_config"]))
    out = Path(folder)
    out.mkdir(parents=True, exist_ok=True)
    svg = draw(data, metrics, meta, title)
    ET.fromstring(svg)
    info = {"status": "success", "figure": "figure.svg", "outputs": ["figure.svg"],
            "case_id": cfg.get("case_id", Path(csv_path).stem),
            "evidence": {"input": Path(csv_path).name, "config": Path(config_path).name,
                         "source_cycles": ordered, "measured_profile_points": {
                             n: {k:sum(p is not None for p in a["points"]) for k,a in data[n].items()}
                             for n in targets if n in data}},
            "limitations": ["Endpoints require an observed capacity. Missing ratios are null."],
            "changes": ["Converted measured voltage to V and specific capacity to mAh/g.",
                        "Preserved row order within each cycle. No interpolation."],
            "settings": meta, "metrics": metrics, "warnings": [m+(f" ({c} rows)" if c > 1 else "") for m,c in warnings.items()]}
    payload = json.dumps(info, ensure_ascii=False, indent=2, allow_nan=False)
    (out/"figure.svg").write_text(svg, encoding="utf-8")
    (out/"result.json").write_text(payload+"\n", encoding="utf-8")
    print(f"{len(metrics)} cycles, {len(targets)} requested profiles, {len(warnings)} warnings")
    for w in list(warnings)[:12]:
        print(" -", w)


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit("Usage: python plot_cycles.py DATA.csv CONFIG.json OUTPUT_DIR")
    run(*sys.argv[1:])
