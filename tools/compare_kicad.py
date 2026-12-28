"""Compare ipc_pretty with KiCad's official footprints, pad by pad.

usage: python tools/compare_kicad.py <kicad-footprint-generator> <kicad-footprints> <out.csv>

Only the generator's YAML *input dimensions* are read, plus the .kicad_mod results.
"""
import csv, glob, os, re, sys
from collections import Counter, defaultdict
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import yaml
from ipc_pretty import Dim, Density, chip, goals_for, gullwing, nolead
from ipc_pretty.families import _courtyard

NUM = r"[-+]?\d*\.?\d+"


def dim(d, key):
    """Read any of the YAML dimension formats described in the generator's Readme."""
    v, lo, hi = d.get(key), d.get(key + "_min"), d.get(key + "_max")
    if lo is not None and hi is not None:
        return Dim(lo, hi, v if isinstance(v, (int, float)) else None)
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return Dim.exact(v)
    if isinstance(v, str):
        s = v.replace(" ", "")
        if ".." in s:
            n = [float(x) for x in s.split("..")]
            return Dim(n[0], n[-1], n[1] if len(n) == 3 else None)
        if "+/-" in s:
            a, b = s.split("+/-")
            return Dim.pm(float(a), float(b))
        n = [float(x) for x in re.findall(NUM, s)]
        return Dim(n[0] + min(n[1:] + [0]), n[0] + max(n[1:] + [0]), n[0])
    nom, lo, hi, t = (v.get(k) for k in ("nominal", "minimum", "maximum", "tolerance"))
    if t is not None:
        t = t if isinstance(t, list) else [-abs(t), abs(t)]
        if min(t) > 0:  # written as [minus, plus]
            t = [-t[0], t[1]]
        return Dim(nom + min(t), nom + max(t), nom)
    if lo is None or hi is None:
        # One limit missing (one entry spells it "minumum"): KiCad falls back to nominal only.
        return Dim.exact(nom)
    return Dim(lo, hi, nom)


def read_mod(path):
    txt = Path(path).read_text(encoding="utf-8")
    pads = {}
    for num, shape, x, y, rot, w, h in re.findall(
            rf'\(pad "?([^\s"]*)"? smd (\w+) \(at ({NUM}) ({NUM})(?: ({NUM}))?\) \(size ({NUM}) ({NUM})\)', txt):
        if num and num not in pads:
            pads[num] = (shape, *map(float, (x, y, rot or 0, w, h)))
    cy = [tuple(map(float, m)) for m in re.findall(
        rf"\(fp_line \(start ({NUM}) ({NUM})\) \(end ({NUM}) ({NUM})\) \(layer F.CrtYd\)", txt)]
    court = None
    if cy:
        xs, ys = [c[i] for c in cy for i in (0, 2)], [c[i] for c in cy for i in (1, 3)]
        court = (round(max(xs) - min(xs), 3), round(max(ys) - min(ys), 3))
    return pads, court


def zgx(pad, axis):
    shape, x, y, rot, w, h = pad
    if round(rot) % 180:
        w, h = h, w
    c, l, wd = (abs(x), w, h) if axis == "x" else (abs(y), h, w)
    return round(2 * c + l, 4), round(2 * c - l, 4), round(wd, 4)


def packages(root, kind):
    sub = {"gullwing": "Package_Gullwing__QFP_SOIC_SO", "nolead": "Package_NoLead__DFN_QFN_LGA_SON"}[kind]
    for f in sorted(glob.glob(f"{root}/scripts/Packages/{sub}/size_definitions/**/*.y*ml", recursive=True)):
        if "test" in os.path.basename(f):
            continue
        for key, d in (yaml.safe_load(open(f)) or {}).items():
            if key != "FileHeader" and isinstance(d, dict):
                yield key, d


def close(a, b):
    return all(abs(p - q) < .0211 for p, q in zip(a, b))


def same(r):
    return all(abs(r[q] - r[q + "_ref"]) < 0.0011 for q in "ZGX")


def run(gen, lib):
    mods = {Path(p).stem: p for p in glob.glob(f"{lib}/*.pretty/*.kicad_mod")}
    rows, skipped, courts = [], Counter(), defaultdict(list)

    def add(kind, name, axis, pat, pads, court, padnum, special, cause="", heel=0.0, slug=None):
        if padnum not in pads:
            skipped["pad not found"] += 1; return
        if pads[padnum][0] == "custom":
            skipped["custom-shaped pad"] += 1; return
        ref = zgx(pads[padnum], axis)
        mine, ex = getattr(pat, axis), getattr(pat, "exact_" + axis)
        r = dict(family=kind, footprint=name, axis=axis, special=special)
        for q, k in zip("ZGX", ref):
            r[q + "_ref"], r[q + "_exact"], r[q] = k, round(getattr(ex, q), 4), getattr(mine, q)
        if court:
            r["court_w_ref"], r["court_h_ref"] = court
            r["court_w"], r["court_h"] = pat.courtyard
        if kind == "nolead":
            # What the reference should give once its manual heel cut-back, and its habit of
            # keeping EP clearance even when there is no EP (treated as size 0), are applied.
            g = max(ex.rounded(pat.goals.grid).G + 2 * heel, (slug or 0) + 0.4)
            if not same(r) and abs(g - r["G_ref"]) < .0011 and abs(r["Z"] - r["Z_ref"]) < .0011:
                cause = "manual heel_reduction in KiCad input" if heel else "KiCad applies EP clearance with no EP"
        if "kicad-footprint-generator" not in Path(mods[name]).read_text(encoding="utf-8"):
            cause = "hand-drawn footprint, not generated from these inputs"
        r["cause"] = "" if same(r) else (cause or "UNEXPLAINED")
        r["warnings"] = "; ".join(pat.warnings)
        rows.append(r)

    for kind in ("gullwing", "nolead"):
        for key, d in packages(gen, kind):
            name = key
            if name not in mods:
                skipped[kind + ": key is not a library name"] += 1; continue
            if kind == "nolead" and d.get("ipc_class", "qfn") != "qfn":
                skipped["nolead: pull-back terminals"] += 1; continue
            if kind == "nolead" and any(k in d for k in ("lead_center_pos_x", "lead_to_edge",
                                                          "lead_center_to_center_x", "body_to_inside_lead_edge")):
                skipped["nolead: terminals not at body edge"] += 1; continue
            nx, ny = d["num_pins_x"], d["num_pins_y"]
            special = [k for k in ("heel_reduction", "edge_heel_reduction", "pad_length_addition",
                                   "force_small_pitch_ipc_definition", "ipc_density") if d.get(k)]
            ep = None
            ex, ey = dim(d, "EP_size_x"), dim(d, "EP_size_y")
            if ex and ey:
                ep = (d.get("EP_size_x_overwrite", ex.nom), d.get("EP_size_y_overwrite", ey.nom))
            den = {"least": Density.LEAST, "most": Density.MOST}.get(d.get("ipc_density"), Density.NOMINAL)
            try:
                common = dict(lead_width=dim(d, "lead_width"), pitch=d["pitch"], pins_x=nx, pins_y=ny,
                              ep=ep, density=den, body_x=dim(d, "body_size_x"), body_y=dim(d, "body_size_y"))
                if kind == "gullwing":
                    fine = d.get("force_small_pitch_ipc_definition")
                    pat = gullwing(lead_len=dim(d, "lead_len"), span_x=dim(d, "overall_size_x"),
                                   span_y=dim(d, "overall_size_y"),
                                   goals=goals_for("gullwing_fine", den) if fine else None, **common)
                else:
                    pat = nolead(lead_len=dim(d, "lead_len") or dim(d, "lead_len_H"),
                                 lead_len_y=dim(d, "lead_len_V"), **common)
            except (ValueError, TypeError, IndexError) as e:
                skipped[f"{kind}: {e}"] += 1; continue
            pads, court = read_mod(mods[name])
            if court:
                nb = _courtyard(pat, Dim.exact(common["body_x"].nom), Dim.exact(common["body_y"].nom),
                                nx, ny, d["pitch"])
                courts[kind, "max body (ipc_pretty)"].append(close(pat.courtyard, court))
                courts[kind, "nominal body"].append(close(nb, court))
            if ny:
                # pad 2 rather than 1 where possible: corner pads can be specially shaped
                add(kind, name, "x", pat, pads, court, "2" if ny > 2 else "1", "+".join(special),
                    heel=d.get("heel_reduction", 0) or 0, slug=ep and ep[0])
            if nx:
                add(kind, name, "y", pat, pads, court, str(ny + (2 if nx > 2 else 1)), "+".join(special),
                    heel=d.get("heel_reduction", 0) or 0, slug=ep and ep[1])

    base = f"{gen}/scripts/SMD_chip_package_rlc-etc"
    seen = set()
    for g in yaml.safe_load(open(f"{base}/SMD_chip_devices.yaml")).values():
        if g.get("pad_length_addition") or g["fp_lib_name"] not in ("Resistor_SMD", "Capacitor_SMD", "Inductor_SMD"):
            continue
        for f in g["size_definitions"]:
            for d in yaml.safe_load(open(f"{base}/size_definitions/{f}")).values():
                name = f"{g['prefix']}_{d['code_imperial']}_{d['code_metric']}Metric"
                if name in seen or name not in mods:
                    skipped["chip: not in library"] += name not in mods; continue
                seen.add(name)
                gap = (Dim(d["terminator_spacing_min"], d["terminator_spacing_max"])
                       if "terminator_spacing_min" in d else None)
                term = None if gap else dim(d, "terminal_length")
                if not gap and not term:
                    skipped["chip: other dimension style"] += 1; continue
                try:
                    pat = chip(dim(d, "body_length"), dim(d, "body_width"), terminal=term, gap=gap)
                except ValueError:
                    # e.g. tolerance [0.05, 0.2]: both signs positive, meaning unclear
                    skipped["chip: ambiguous tolerance"] += 1; continue
                pads, court = read_mod(mods[name])
                def urls(t): return set(re.findall(r"https?://[^\s),]+", t))
                descr = re.search(r'\(descr "([^"]*)"', Path(mods[name]).read_text(encoding="utf-8"))
                stale = urls(d.get("size_info", "")) != urls(descr.group(1).split("(Body size")[-1])
                add("chip", name, "x", pat, pads, court, "1", "",
                    cause="library built from a different datasheet than the YAML" if stale else "")
    return rows, skipped, courts


if __name__ == "__main__":
    rows, skipped, courts = run(sys.argv[1], sys.argv[2])
    with open(sys.argv[3], "w", newline="") as f:
        w = csv.DictWriter(f, list(max(rows, key=len)), restval="")
        w.writeheader(); w.writerows(rows)
    print(f"{len(rows)} pad rows, {len({r['footprint'] for r in rows})} footprints; skipped: {dict(skipped)}")
    for kind in ("chip", "gullwing", "nolead"):
        k = [r for r in rows if r["family"] == kind]
        print(f"\n{kind}: {sum(map(same, k))}/{len(k)} pad rows identical")
        print("  causes of the rest:", dict(Counter(r["cause"] for r in k if r["cause"])))
        for q in "ZGX":
            e = sorted(abs(r[q] - r[q + "_ref"]) for r in k)
            print(f"  {q}: identical {sum(v < .0011 for v in e)}, within 0.05 {sum(v < .0511 for v in e)}, "
                  f"median {e[len(e)//2]:.3f}, max {e[-1]:.3f}")
    print("\ncourtyard within 0.02 mm of KiCad:")
    for (kind, rule), v in courts.items():
        print(f"  {kind}, {rule}: {sum(v)}/{len(v)}")
