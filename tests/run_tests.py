#!/usr/bin/env python3
"""Run the placer on small cases with a known answer and on random cases.

usage: run_tests.py path/to/dmp path/to/dmp2pl

Every output must pass tools/check_placement.py. The named cases also check the
exact position and orientation, worked out by hand from the forces.
"""
import pathlib
import random
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from check_placement import check  # noqa: E402

UNIT = 1000  # database units per micron
failures = 0


def report(name, ok, detail=""):
    global failures
    failures += not ok
    print(f"{'pass' if ok else 'FAIL'}  {name}" + (f"  {detail}" if detail and not ok else ""))


def write_case(base, macros, ios, limit, die=(10000, 10000), kinds=None, cells=(),
               lef_unit=UNIT, spacing=0):
    """macros and cells: (name, kind, x, y, status, orient, {pin: net}).
    ios: (net, x, y). kinds: name -> (width, height, {pin: (x, y)}), in microns."""
    kinds = kinds or {"blk": (2, 2, {"a": (0, 1), "b": (2, 1)})}
    lef = f"UNITS\n  DATABASE MICRONS {lef_unit} ;\nEND UNITS\n\n"
    lef += "MACRO INV\n    CLASS CORE ;\n    SIZE 0.2 BY 0.2 ;\n"
    for pin in "io":
        lef += (f"    PIN {pin}\n        DIRECTION INPUT ;\n        PORT\n        LAYER metal1 ;\n"
                f"        RECT 0.1 0.1 0.1 0.1 ;\n        END\n    END {pin}\n")
    lef += "END INV\n\n"
    for kind, (width, height, pins) in kinds.items():
        lef += f"MACRO {kind}\n CLASS BLOCK ;\n   SIZE {width} BY {height} ;\n"
        for pin, (x, y) in pins.items():
            lef += (f" PIN {pin}\n  DIRECTION INPUT ;\n  PORT\n   LAYER metal4 ;\n"
                    f"   RECT {x} {y} {x} {y} ;\n  END\n END {pin}\n")
        lef += f"END {kind}\n\n"

    mlist = (f"VERSION 5.7 ;\nDESIGN toy ;\nUNITS DISTANCE MICRONS {UNIT} ;\n\n"
             f"DIEAREA ( 0 0 ) ( {die[0]} {die[1]} ) ;\n\nCOMPONENTS {len(macros)} ;\n")
    for name, kind, x, y, status, orient, _ in macros:
        mlist += f"   - {name} {kind} \n      + {status} ( {x} {y} ) {orient} ;\n"
    mlist += "END COMPONENTS\n\nEND DESIGN\n"

    everything = list(cells) + list(macros)
    def_ = f"VERSION 5.7 ;\nCOMPONENTS {len(everything)} ;\n"
    for name, kind, x, y, _, orient, _ in everything:
        def_ += f"- {name} {kind}\n\t+ PLACED ( {x}.000000 {y}.000000 ) {orient} ;\n"
    def_ += f"END COMPONENTS\n\nPINS {len(ios)} ;\n"
    for net, x, y in ios:
        def_ += (f"- {net} + NET {net}\n  + DIRECTION INPUT\n"
                 f"  + FIXED ( {x} {y} ) N\n  + LAYER metal2 ( -70 0 ) ( 70 140 ) ;\n")
    def_ += "END PINS\n"

    verilog = "module toy ;\n// Start cells\n"
    for name, kind, *_, nets in everything:
        ports = ", ".join(f".{pin}({net})" for pin, net in nets.items())
        verilog += f"{kind} {name} ( {ports} );\n"
    verilog += "\nendmodule\n"

    text = {"lef": lef, "mlist": mlist, "def": def_, "v": verilog,
            "txt": f"maximum_displacement_constraint {limit}\n"
                   f"minimum_channel_spacing_between_macros_constraint {spacing}\nmacro_halo 0\n"}
    for suffix, content in text.items():
        pathlib.Path(f"{base}.{suffix}").write_text(content)


def place(dmp, base):
    """Run the placer and the checker. Returns (legal, message, positions)."""
    run = subprocess.run([dmp] + [f"{base}.{s}" for s in ("v", "lef", "def", "mlist", "txt", "dmp")],
                         capture_output=True, text=True, timeout=30)
    if run.returncode:
        return False, f"exit code {run.returncode}: {run.stderr.strip()}", {}
    summary, errors = check(*(f"{base}.{s}" for s in ("mlist", "lef", "txt", "dmp")))
    positions, name = {}, None
    for line in pathlib.Path(f"{base}.dmp").read_text().splitlines():
        word = line.split()
        if word[:1] == ["-"]:
            name = word[1]
        elif word[:1] == ["+"]:
            positions[name] = (int(word[3]), int(word[4]), word[6])
    return not errors, "; ".join([summary] + errors[:5]), positions


def named_cases(dmp, folder):
    one = {"a": "n1"}
    both = {"a": "n1", "b": "n2"}
    cases = {
        # The pin sits left of the macro when it is N, so N reaches n1 with x = 6000.
        "moves to the zero-force point": dict(
            macros=[("m1", "blk", 5000, 4000, "PLACED", "N", one)],
            ios=[("n1", 6000, 5000)], limit=10, want={"m1": (6000, 4000, "N")}),
        "stops at the displacement limit": dict(
            macros=[("m1", "blk", 5000, 4000, "PLACED", "N", one)],
            ios=[("n1", 8000, 5000)], limit=1, want={"m1": (6000, 4000, "FN")}),
        "turns a macro that may not move": dict(
            macros=[("m1", "blk", 4000, 4000, "PLACED", "N", one)],
            ios=[("n1", 9000, 5000)], limit=0, want={"m1": (4000, 4000, "FN")}),
        "two macros with the same target do not overlap": dict(
            macros=[("m1", "blk", 1000, 4000, "PLACED", "N", both),
                    ("m2", "blk", 6000, 4000, "PLACED", "N", both)],
            ios=[("n1", 4000, 5000), ("n2", 6000, 5000)], limit=10,
            want={"m1": (4000, 4000, "N"), "m2": (6000, 4000, "N")}),
        "fixed macro listed first stays": dict(
            macros=[("f1", "blk", 0, 0, "FIXED", "S", {"b": "n9"}),
                    ("m1", "blk", 5000, 5000, "PLACED", "N", one)],
            ios=[("n1", 6000, 6000)], limit=1,
            want={"f1": (0, 0, "S"), "m1": (6000, 5000, "N")}),
        "movable macro does not enter a fixed one": dict(
            macros=[("m1", "blk", 1000, 4000, "PLACED", "N", one),
                    ("f1", "blk", 4000, 4000, "FIXED", "N", {"b": "n9"})],
            ios=[("n1", 4500, 5000)], limit=10,
            want={"m1": (2000, 4000, "FN"), "f1": (4000, 4000, "N")}),
        "LEF with other database units": dict(
            macros=[("m1", "blk", 1000, 4000, "PLACED", "N", one),
                    ("f1", "blk", 4000, 4000, "FIXED", "N", {"b": "n9"})],
            ios=[("n1", 4500, 5000)], limit=10, lef_unit=500,
            want={"m1": (2000, 4000, "FN"), "f1": (4000, 4000, "N")}),
        "unconnected macro stays": dict(
            macros=[("m1", "blk", 3000, 3000, "PLACED", "FS", {"a": "n5"})],
            ios=[("n1", 9000, 9000)], limit=10, want={"m1": (3000, 3000, "FS")}),
    }
    for i, (name, case) in enumerate(cases.items()):
        want = case.pop("want")
        base = folder / f"named{i}"
        write_case(base, **case)
        legal, message, got = place(dmp, base)
        wrong = {m: got.get(m) for m in want if got.get(m) != want[m]}
        report(name, legal and not wrong, f"got {wrong or got}\n{message}")


def random_case(dmp, folder, seed):
    """A legal random start with tight space, mixed sizes and some fixed macros."""
    rng = random.Random(seed)
    die = (20000, 20000)
    kinds = {}
    for k in range(3):
        width, height = rng.randint(1, 5), rng.randint(1, 5)
        kinds[f"block{k}"] = (width, height, {
            p: (round(rng.uniform(0, width), 2), round(rng.uniform(0, height), 2)) for p in "ab"})
    nets = [f"n{i}" for i in range(6)]
    boxes, macros = [], []
    for _ in range(300):
        kind = rng.choice(list(kinds))
        width, height = kinds[kind][0] * UNIT, kinds[kind][1] * UNIT
        x, y = (rng.randrange(0, die[d] - s + 1, 500) for d, s in ((0, width), (1, height)))
        if all(x >= b[2] or b[0] >= x + width or y >= b[3] or b[1] >= y + height for b in boxes):
            boxes.append((x, y, x + width, y + height))
            macros.append((f"m{len(macros)}", kind, x, y, rng.choice(["PLACED"] * 4 + ["FIXED"]),
                           rng.choice(["N", "FN", "S", "FS"]), {p: rng.choice(nets) for p in "ab"}))
        if len(macros) == 14:
            break
    cells = [(f"c{i}", "INV", rng.randrange(19000), rng.randrange(19000), "PLACED", "N",
              {"i": rng.choice(nets), "o": rng.choice(nets)}) for i in range(20)]
    ios = [(n, rng.randrange(20001), rng.choice([0, 20000])) for n in nets[:4]]
    base = folder / f"random{seed}"
    write_case(base, macros, ios, rng.choice([0, 1, 3, 10]), die, kinds, cells)
    legal, message, got = place(dmp, base)
    return seed, legal, message, sum(got.get(m[0], m[2:4])[:2] != (m[2], m[3]) for m in macros)


def random_cases(dmp, folder, count=200):
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda seed: random_case(dmp, folder, seed), range(count)))
    bad = [(seed, message) for seed, legal, message, _ in results if not legal]
    for seed, message in bad[:3]:
        print(f"seed {seed}: {message}")
    moved = sum(r[3] for r in results)
    report(f"random cases: {count - len(bad)} of {count} legal, {moved} macros moved", not bad and moved > 0)


def converter(dmp2pl, folder):
    base = folder / "named4"  # a fixed and a moved macro
    pl = folder / "in.pl"
    pl.write_text("UCLA pl 1.0\n# comment\n\nc1 5 6 : N\nm1 5000 5000 : N\nf1 0 0 : S\n")
    subprocess.run([dmp2pl, f"{base}.dmp", pl, folder / "out.pl"], check=True)
    got = (folder / "out.pl").read_text().splitlines()[3:]
    report("dmp2pl writes macros and keeps cells",
           got == ["c1 5 6 : N", "m1 6000 5000 : N /FIXED", "f1 0 0 : S /FIXED"], str(got))


def bad_input(dmp, folder):
    run = subprocess.run([dmp] + ["/nonexistent/x"] * 6, capture_output=True, timeout=30)
    report("missing input file is an error", run.returncode == 1)
    write_case(folder / "spacing", [("m1", "blk", 0, 0, "PLACED", "N", {"a": "n1"})],
               [("n1", 9000, 5000)], 1, spacing=2)
    legal, message, _ = place(dmp, folder / "spacing")
    report("spacing other than 0 is refused", "not supported" in message, message)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    placer, converter_path = (str(pathlib.Path(a).resolve()) for a in sys.argv[1:])
    with tempfile.TemporaryDirectory() as tmp:
        named_cases(placer, pathlib.Path(tmp))
        converter(converter_path, pathlib.Path(tmp))
        bad_input(placer, pathlib.Path(tmp))
        random_cases(placer, pathlib.Path(tmp))
    print("all tests passed" if not failures else f"{failures} failed")
    sys.exit(bool(failures))
