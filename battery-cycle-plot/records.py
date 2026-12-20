"""Resolve tabular measurements and configuration. No network or external packages."""
import csv
import io
import json
import math
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path


def norm(s):
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]", "", unicodedata.normalize("NFKC", str(s)).lower().replace("μ", "u").replace("−", "-"))


def num(s):
    try:
        v = float(str(s).strip().replace("−", "-"))
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def integer(s):
    v = num(s)
    if v is None or not v.is_integer():
        raise ValueError("Expected integer cycle, got " + str(s))
    return int(v)


def choice(s, groups):
    for k, aliases in groups.items():
        if norm(s) in [norm(a) for a in [k] + aliases.split()]:
            return k
    raise ValueError("Unknown option " + str(s) + ". Choose one of " + ", ".join(groups))


class Config:
    def __init__(self, cfg):
        self.fields = {}
        self.used = set()

        def expand(obj, path):
            for k, v in obj.items():
                p = path + [k]
                self.fields[tuple(p)] = v
                if isinstance(v, dict):
                    expand(v, p)
        expand(cfg, [])

    def get(self, keys, default=None):
        for k in keys.split():
            found = [p for p in self.fields if any(norm(''.join(p[i:])) == norm(k) for i in range(len(p)))]
            if found:
                p = min(found, key=len)
                self.used.add(p)
                return self.fields[p]
        return default

    def unused(self):
        return ['.'.join(p) for p, v in self.fields.items() if not isinstance(v, dict) and
                not any(p[:i] in self.used for i in range(1, len(p)+1))]


def measure(value, default_unit, scales):
    if isinstance(value, dict):
        default_unit = value.get("unit", default_unit)
        value = value.get("value", value.get("amount"))
    m = re.fullmatch(r"\s*([0-9.eE+-]+)\s*([a-zA-Zµμ\u4e00-\u9fff]*)\s*", str(value))
    if not m or num(m[1]) is None or float(m[1]) <= 0:
        raise ValueError("Expected positive amount with unit, got " + str(value))
    unit = norm(m[2] or default_unit)
    if unit not in scales:
        raise ValueError("Missing or unsupported unit " + unit)
    return float(m[1]) * scales[unit]


def mass_in_g(cfg):
    units = dict(g=1, mg=1e-3, ug=1e-6, kg=1e3, 克=1, 毫克=1e-3, 微克=1e-6)
    for u in units:
        v = cfg.get(" ".join(k + "_" + u for k in ("active_material_mass", "active_mass", "mass", "loading_mass")))
        if v is not None:
            return measure(v, u, units)
    return measure(cfg.get("active_material_mass active_mass mass active_material_mass_value active_mass_value mass_value 活性物质质量"),
                   cfg.get("active_material_mass_unit active_mass_unit mass_unit 质量单位", ""), units)


def width_in_mm(cfg):
    units = dict(mm=1, cm=10, inch=25.4, inches=25.4, **{"in": 25.4, "px": 25.4/96})
    for u in units:
        v = cfg.get(" ".join(k + "_" + u for k in ("target_figure_width", "target_width", "figure_width", "fig_width", "width")))
        if v is not None:
            return measure(v, u, units)
    return measure(cfg.get("target_figure_width target_width figure_width width 目标图宽", 170),
                   cfg.get("width_unit figure_width_unit", "mm"), units)


def cycles(value, available):
    if value is None or norm(value) in ("all", "全部"):
        return available
    if isinstance(value, dict):
        value = list(range(integer(value["start"]), integer(value["end"])+1, integer(value.get("step", 1))))
    out = []
    for a in value if isinstance(value, list) else re.split("[,，; ]+", str(value).strip()):
        m = re.fullmatch(r"(\d+)[-:~](\d+)", str(a))
        if m:
            out.extend(range(int(m[1]), int(m[2])+1))
        elif a != "":
            out.append(integer(a))
    if not out:
        raise ValueError("No target cycles specified")
    return list(dict.fromkeys(out))


ALIASES = {
    "cycle": "cycle cycleindex cycleno cyclenumber cyc cycno cycleid ncycle loop loopindex 圈数 圈号 循环 循环号 循环序号 循环编号 循环序列 循环次数 周次 循环数",
    "stage": "stage phase status state mode type steptype stepname stepstatus stepmode steplabel stepstate operation direction chargedischarge cd 工作状态 工步类型 工步名称 工步状态 状态 阶段 充放电 充放电状态 工步",
    "step": "stepindex stepid stepno stepnumber step 工步号 工步序号 工步编号 步次",
    "voltage": "voltage volt v e ecell potential cellvoltage u 电压 工作电压 端电压 电位",
    "current": "current cur curr i cellcurrent 电流 工作电流",
    "capacity": "capacity cap q specificcapacity speccap spcapacity stepcapacity capacitycounter qstep capacityspecific 容量 比容量 工步容量 充放电容量",
    "charge": "chargecapacity chargecap chargeq qcharge qchg qch qcha chgcap chgcapacity chcapacity capcharge capacitycharge ccharge charge specificchargecapacity chargespecificcapacity chargecapacityspecific 充电容量 充容量 充电比容量 充比容量",
    "discharge": "dischargecapacity dischargecap dischargeq qdischarge qdchg qdis qdch qdcha dchgcap dchcap discap dchgcapacity discapacity dchcapacity capdischarge capacitydischarge discharge specificdischargecapacity dischargespecificcapacity dischargecapacityspecific 放电容量 放容量 放电比容量 放比容量"
}
ALIASES["charge"] += " chgcapacity qchargecycle qchrg chcap chg"
ALIASES["discharge"] += " qdischargecycle qdchrg dchg"
ALIASES["capacity"] += " chargeordischargecapacity qspec capacitystep cumulativecapacity capacitytotal totalcapacity 容量累计 累计容量"
ALIASES["stage"] += " steptypename steptypecode stepdescription stepkind action process segment stepstatusname 工步模式 充放电类型"
ALIASES["cycle"] += " cyclen cycindex cyclenr cyclenum cyclenumb 周期 周期号 圈次"
ALIASES["voltage"] += " ewe workingvoltage 电池电压"
UNIT_RE = {"voltage": r"(mv|uv|v|毫伏|伏)", "current": r"(ma|ua|a|毫安|安)",
           "capacity": r"((?:mah|uah|ah|毫安时|安时|库仑|c)(?:per)?(?:kg|mg|g|克)?1?)"}


def header_kind(name, role):
    s = norm(name)
    names = ALIASES[role].split()
    if s in names:
        return True, ""
    kind = "capacity" if role in ("charge", "discharge") else role
    if kind in UNIT_RE:
        m = re.search(UNIT_RE[kind] + "$", s)
        if m and s[:m.start()] in names:
            return True, m[1]
    return False, ""


def read_table(csv_path, cfg):
    data = Path(csv_path).read_bytes()
    try:
        raw = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raw = data.decode("gb18030")
    first = raw.splitlines()[0]
    reader = csv.DictReader(io.StringIO(raw), delimiter=max(",;\t", key=first.count))
    fields = reader.fieldnames
    if len(set(fields)) != len(fields):
        raise ValueError("Duplicate header")
    mapping = cfg.get("columns column_map column_mapping csv_columns", {})
    cols, units = {}, {}
    for key in ALIASES:
        mapped = mapping.get(key) or mapping.get({"stage": "step_type", "charge": "charge_capacity",
                                                 "discharge": "discharge_capacity"}.get(key, key))
        mapped = mapped or cfg.get(key+"_column "+key+"_col")
        candidates = [h for h in fields if header_kind(h, key)[0]]
        if not mapped and len(candidates) > 1:
            if key == "stage":
                candidates = [h for h in candidates if norm(h) != "工步"]
            if key == "step":
                candidates = [h for h in candidates if norm(h) != "step"]
            if len(candidates) > 1:
                raise ValueError("Set columns." + key + " explicitly: " + str(candidates))
        h = mapped or next(iter(candidates), None)
        if h and h not in fields:
            raise ValueError("Header not found: " + h)
        if h:
            cols[key] = h
            kind = "capacity" if key in ("charge", "discharge") else key
            if kind in UNIT_RE:
                u = header_kind(h, key)[1]
                if not u and mapped:
                    m = re.search(UNIT_RE[kind] + "$", norm(h))
                    u = m[1] if m and m.start() > 0 else ""
                configured = cfg.get(key+"_unit units_"+key+" "+kind+"_unit units_"+kind+" input_"+kind+"_unit")
                units[key] = norm(configured or u)
    if not all(k in cols for k in ("cycle", "voltage")) or not {"capacity", "charge", "discharge"} & cols.keys():
        raise ValueError("Map cycle, voltage and capacity columns. Headers: "+str(fields))
    if "stage" not in cols and "step" in cols:
        cols["stage"] = cols["step"]
    return list(reader), cols, units


def factor(key, u, mass):
    if key == "voltage":
        return {"v": 1, "mv": .001, "uv": .000001, "伏": 1, "毫伏": .001}.get(u)
    if key == "current":
        return {"a": 1000, "ma": 1, "ua": .001, "安": 1000, "毫安": 1}.get(u)
    u = u.replace("per", "").replace("克", "g").rstrip("1")
    for base, scale in (("mah", 1.), ("uah", .001), ("ah", 1000.), ("毫安时", 1.), ("安时", 1000.), ("c", 1/3.6), ("库仑", 1/3.6)):
        if u.startswith(base):
            div = {"": mass, "g": 1., "kg": 1000., "mg": .001}.get(u[len(base):])
            return scale/div if div else None


def stage_name(value, extra):
    s = norm(value)
    if s in extra:
        return extra[s]
    if any(k in s for k in ("rest", "idle", "pause", "standby", "wait", "ocv", "impedance", "静置", "搁置", "休息", "等待", "暂停", "开路", "结束", "脉冲测试")):
        return "rest"
    if s in ("d", "dc", "dis", "dchg", "dch", "放") or s.endswith(("放", "dis")) or any(k in s for k in ("放电", "dchg", "dischg", "discharge", "dch", "discharging")):
        return "discharge"
    if s in ("c", "ch", "cc", "cv", "cccv", "充") or s.endswith(("充", "ch")) or any(k in s for k in ("充电", "charge", "chg", "charging")):
        return "charge" if s not in ("cc", "cv", "cccv") else None
    return None


def preprocess(path, cfg, mass, warn):
    rows, cols, units = read_table(path, cfg)
    defaults = dict(voltage="v", current="ma", capacity="mah", charge="mah", discharge="mah")
    factors = {}
    for k, u in units.items():
        if not u:
            units[k] = defaults[k]
            warn("Unit inferred for " + k + ": " + units[k])
        factors[k] = factor(k, units[k], mass)
        if factors[k] is None:
            raise ValueError("Unsupported unit: " + k + " " + units[k])
    special = {}
    for k, v in cfg.get("stage_map step_map step_type_map", {}).items():
        if isinstance(v, list):
            special.update({norm(name): k for name in v})
        else:
            special[norm(k)] = v
    for k in ("charge", "discharge", "rest"):
        special.update({norm(name): k for name in cfg.get(k+"_steps "+k+"_labels", [])})
    if set(special.values()) - {"charge", "discharge", "rest"}:
        raise ValueError("Check stage_map values")
    offset = integer(cfg.get("cycle_offset cycle_number_offset cycle_index_offset", 0))
    start = cfg.get("cycle_start cycle_number_start")
    by_cycle = defaultdict(list)
    votes = Counter()
    tol = float(cfg.get("current_threshold_ma rest_threshold_ma current_tolerance_ma", 0))
    for line, row in enumerate(rows, 2):
        def col(k):
            return row.get(cols.get(k), "") or ""
        if num(col("cycle")) is None:
            warn("Row without cycle ignored")
            continue
        n = integer(col("cycle")) + offset
        if start is not None and not by_cycle:
            offset += integer(start)-n
            n = integer(start)
        p = {"line": line, "step": col("step"), "label": col("stage")}
        for k in factors:
            v = num(col(k))
            p[k] = None if v is None else v*factors[k]
        s = p["stage"] = stage_name(p["label"], special)
        i = p.get("current")
        if i is not None and abs(i) > tol and s in ("charge", "discharge"):
            votes[1 if (i > 0) == (s == "charge") else -1] += 1
        by_cycle[n].append(p)
    sign = cfg.get("charge_current_sign current_sign_convention current_convention positive_current current_sign")
    if sign is not None:
        if str(sign).strip() in ("-1", "-", "+1", "+", "1"):
            sign = -1 if str(sign).startswith("-") else 1
        else:
            sign = 1 if choice(sign, {"positive": "charge positivecharge chargepositive positiveischarge 正 正充负放",
                                      "negative": "discharge negativeduringcharge negativecharge chargenegative positiveisdischarge positivedischarge dischargepositive 负 负充正放"}) == "positive" else -1
    else:
        sign = -1 if votes[-1] > votes[1] else 1
    used_sign = False
    for group in by_cycle.values():
        for p in group:
            if p["stage"]:
                continue
            i = p.get("current")
            if i is not None:
                used_sign = True
                p["stage"] = "rest" if abs(i) <= tol else ("charge" if i*sign > 0 else "discharge")
            elif "current" not in cols:
                hits = [k for k in ("charge", "discharge") if p.get(k) is not None]
                if len(hits) == 1:
                    p["stage"] = hits[0]
            if not p["stage"]:
                warn("Unclassified row excluded")
    if used_sign and not votes and not any(norm(k[-1]) in ("chargecurrentsign", "currentsignconvention", "currentconvention", "positivecurrent", "currentsign") for k in cfg.used):
        warn("Assumed positive current is charge")
    if not by_cycle:
        raise ValueError("No usable cycles")
    return by_cycle, {"columns": cols, "units": units, "cycle_offset": offset, "positive_current": "charge" if sign == 1 else "discharge"}
