"""Compare whole generated files with KiCad's library: every pad's number, place and size.

usage: python tools/compare_footprints.py <kicad-footprint-generator> <kicad-footprints>
                                          <kicad-footprints at tag 5.1.6, for chips> <out folder>
Writes one .pretty library per family into the out folder.
"""
import glob, re, sys
from collections import Counter
from pathlib import Path
import yaml
from compare_kicad import NUM, dim, packages
from ipc_pretty import Density, chip_part, goals_for, qfn, qfp, save, soic

PAD = re.compile(rf'\(pad "?([^\s"]*)"? smd (\w+) \(at ({NUM}) ({NUM})(?: ({NUM}))?\) '
                 rf'\(size ({NUM}) ({NUM})\) \(layers ([^)]*)\)')


def read(path):
    pads, paste = {}, 0.0
    for n, shape, x, y, rot, w, h, layers in PAD.findall(Path(path).read_text(encoding="utf-8")):
        x, y, w, h = map(float, (x, y, w, h))
        if round(float(rot or 0)) % 180:
            w, h = h, w
        if n:
            pads.setdefault(n, (x, y, w, h))
        elif layers.replace('"', "").split() == ["F.Paste"]:
            paste += w * h
    return pads, paste


def nolead_part(name, d):
    if any(k in d for k in ("lead_center_pos_x", "lead_center_to_center_x", "body_to_inside_lead_edge", "pitch_x", "pitch_y")):
        return None
    setback = dim(d, "lead_to_edge")
    if d.get("ipc_class", "qfn") != "qfn" and setback is None:
        return None
    return qfn(dim(d, "body_size_x"), dim(d, "body_size_y"), dim(d, "lead_len") or dim(d, "lead_len_H"),
               dim(d, "lead_width"), d["pitch"], d["num_pins_x"], d["num_pins_y"],
               lead_len_y=dim(d, "lead_len_V"), setback=setback, ep=exposed(d), ep_mask=opening(d), name=name,
               density=density(d), **missing(d))


def gullwing_part(name, d):
    body = dim(d, "body_size_x"), dim(d, "body_size_y")
    lead = dim(d, "lead_len"), dim(d, "lead_width"), d["pitch"]
    den, nx, ny = density(d), d["num_pins_x"], d["num_pins_y"]
    extra = dict(ep=exposed(d), ep_mask=opening(d), name=name, density=den, **missing(d),
                 goals=goals_for("gullwing_fine", den) if d.get("force_small_pitch_ipc_definition") else None)
    if nx:
        return qfp(*body, dim(d, "overall_size_x"), dim(d, "overall_size_y"), *lead, nx, ny, **extra)
    return soic(*body, dim(d, "overall_size_x"), *lead, 2 * ny, **extra)


def exposed(d):
    ex, ey = dim(d, "EP_size_x"), dim(d, "EP_size_y")
    return (d.get("EP_size_x_overwrite", ex.nom), d.get("EP_size_y_overwrite", ey.nom)) if ex and ey else None


def opening(d):
    x, y = dim(d, "EP_mask_x"), dim(d, "EP_mask_y")
    return (x.nom, y.nom) if x and y else None


def missing(d):
    if d.get("hidden_pins"):
        return dict(omit=tuple(d["hidden_pins"]), keep_numbers=True)
    return dict(omit=tuple(d.get("deleted_pins", ())))


def density(d):
    return {"least": Density.LEAST, "most": Density.MOST}.get(d.get("ipc_density"), Density.NOMINAL)


def chips(gen):
    base, seen = f"{gen}/scripts/SMD_chip_package_rlc-etc", set()
    for g in yaml.safe_load(open(f"{base}/SMD_chip_devices.yaml")).values():
        if g.get("pad_length_addition") or g["fp_lib_name"] not in ("Resistor_SMD", "Capacitor_SMD", "Inductor_SMD"):
            continue
        for f in g["size_definitions"]:
            for d in yaml.safe_load(open(f"{base}/size_definitions/{f}")).values():
                name = f"{g['prefix']}_{d['code_imperial']}_{d['code_metric']}Metric"
                if name not in seen:
                    seen.add(name)
                    yield name, d


def chip_from(name, d):
    gap = dim(d, "terminator_spacing")
    return chip_part(dim(d, "body_length"), dim(d, "body_width"), gap=gap, prefix=name[0], name=name,
                     terminal=None if gap else dim(d, "terminal_length"))


def compare(title, entries, lib, make, out):
    mods = {Path(p).stem: p for p in glob.glob(f"{lib}/*.pretty/*.kicad_mod")}
    count, paste_diff = Counter(), []
    for name, d in entries:
        if name not in mods:
            count["not in the library"] += 1; continue
        try:
            fp = make(name, d)
        except (ValueError, TypeError) as e:
            count["refused"] += 1; print("refused  ", name, "-", e); continue
        if fp is None:
            count["other dimension style"] += 1; print("skipped  ", name); continue
        mine, my_paste = read(save(fp, f"{out}/{title}.pretty", overwrite=True))
        ref, ref_paste = read(mods[name])
        bad = [n for n in sorted(mine.keys() | ref.keys(), key=lambda n: (len(n), n)) if n not in mine
               or n not in ref or any(abs(a - b) > .0011 for a, b in zip(mine[n], ref[n]))]
        generated = "kicad-footprint-generator" in Path(mods[name]).read_text(encoding="utf-8")
        count["identical" if not bad else "different" if generated else "different, KiCad's is hand-drawn"] += 1
        if bad:
            note = [k for k in ("heel_reduction", "edge_heel_reduction") if d.get(k)]
            note += ["corner"] if any(w.startswith("corner") for w in fp.warnings) else []
            note += [] if generated else ["hand-drawn"]
            print("different", name, f"{len(bad)} of {len(ref)} pads, first {bad[0]}:", mine.get(bad[0]),
                  "KiCad", ref.get(bad[0]), " ".join(note))
        if my_paste and ref_paste:
            *_, w, h = mine[max(mine, key=int)]
            ep = w * h
            paste_diff.append(abs(my_paste - ref_paste) / ep)
            if paste_diff[-1] > .03:
                print(f"paste     {name} {my_paste / ep:.0%} of the exposed pad, KiCad {ref_paste / ep:.0%}")
    print(f"{title}: {dict(count)}")
    if paste_diff:
        paste_diff.sort()
        print(f"{title}: paste coverage difference, median {paste_diff[len(paste_diff)//2]:.1%}, max {paste_diff[-1]:.1%}")


if __name__ == "__main__":
    gen, lib, lib516, out = sys.argv[1:]
    compare("nolead", packages(gen, "nolead"), lib, nolead_part, out)
    compare("gullwing", packages(gen, "gullwing"), lib, gullwing_part, out)
    compare("chip", chips(gen), lib516, chip_from, out)
