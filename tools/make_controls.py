#!/usr/bin/env python3
"""Write the control placements used in the README, to separate the effects.

usage: make_controls.py case.mlist case.lef case.txt case.dmp <output folder>

turn.dmp    orientations of case.dmp at the supplied positions
move.dmp    positions of case.dmp with the supplied orientations
shift1.dmp  supplied placement, every macro shifted by 2 database units
shift2.dmp  the same with another random seed
"""
import pathlib
import random
import re
import sys

from check_placement import check, read_placement, read_sizes

LINE = re.compile(r"(- (\S+) \S+\s+\+ (?:PLACED|FIXED) \( )(\S+) (\S+)( \) )(\w+)")


def shifted(supplied, die, sizes, unit, seed):
    rng = random.Random(seed)
    result = {name: (x, y, orient) for name, (_, _, x, y, orient) in supplied.items()}

    def box(name):
        x, y, _ = result[name]
        width, height = sizes[supplied[name][0]]
        return x, y, x + round(width * unit), y + round(height * unit)

    for name in sorted(supplied):
        old = result[name]
        result[name] = (old[0] + rng.choice((-2, 2)), old[1], old[2])
        a = box(name)
        if a[0] < die[0] or a[2] > die[2] or any(
                a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]
                for b in (box(other) for other in result if other != name)):
            result[name] = old
    return result


def main():
    if len(sys.argv) != 6:
        sys.exit(__doc__)
    mlist, lef, txt, dmp, folder = sys.argv[1:]
    unit, die, supplied = read_placement(mlist)
    _, _, placed = read_placement(dmp)
    sizes = read_sizes(lef)
    controls = {
        "turn": {n: (supplied[n][2], supplied[n][3], placed[n][4]) for n in supplied},
        "move": {n: (placed[n][2], placed[n][3], supplied[n][4]) for n in supplied},
        "shift1": shifted(supplied, die, sizes, unit, 1),
        "shift2": shifted(supplied, die, sizes, unit, 2),
    }
    pathlib.Path(folder).mkdir(parents=True, exist_ok=True)
    text = pathlib.Path(mlist).read_text()
    for tag, position in controls.items():
        path = pathlib.Path(folder) / f"{tag}.dmp"
        path.write_text(LINE.sub(
            lambda m: "{}{} {}{}{}".format(m[1], *position[m[2]][:2], m[5], position[m[2]][2]), text))
        summary, errors = check(mlist, lef, txt, path)
        print(f"{tag}: {summary}, {'ILLEGAL' if errors else 'legal'}")


if __name__ == "__main__":
    main()
