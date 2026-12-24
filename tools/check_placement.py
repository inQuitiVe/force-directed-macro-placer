#!/usr/bin/env python3
"""Check a macro placement (.dmp) against the five legality rules of the contest.

usage: check_placement.py case.mlist case.lef case.txt case.dmp

Rules: inside the die, orientation N/FN/S/FS, displacement within the limit,
no two macros overlap, FIXED macros unchanged. Exit code 0 only if all hold.
"""
import re
import sys

COMPONENT = re.compile(
    r"-\s+(\S+)\s+(\S+)\s+\+\s+(FIXED|PLACED)\s+\(\s*(-?\d+)\s+(-?\d+)\s*\)\s+(\w+)\s*;")


def read_placement(path):
    text = open(path).read()
    unit = int(re.search(r"UNITS DISTANCE MICRONS (\d+)", text).group(1))
    die = [int(v) for v in re.search(
        r"DIEAREA \( (\S+) (\S+) \) \( (\S+) (\S+) \)", text).groups()]
    macros = {}
    for name, kind, status, x, y, orient in COMPONENT.findall(text):
        if name in macros:
            sys.exit(f"{path}: {name} is listed twice")
        macros[name] = (kind, status, int(x), int(y), orient)
    declared = int(re.search(r"^COMPONENTS (\d+)", text, re.M).group(1))
    if declared != len(macros):
        sys.exit(f"{path}: {declared} components declared, {len(macros)} read")
    return unit, die, macros


def read_sizes(path):
    """Macro sizes in microns, from the LEF."""
    sizes, kind = {}, None
    for line in open(path):
        word = line.split()
        if word[:1] == ["MACRO"]:
            kind = word[1]
        elif word[:1] == ["SIZE"] and kind:
            sizes[kind] = (float(word[1]), float(word[3]))
    return sizes


def check(mlist, lef, txt, dmp):
    """Return (summary line, list of violations)."""
    unit, die, before = read_placement(mlist)
    _, _, after = read_placement(dmp)
    sizes = read_sizes(lef)
    limit = float(re.search(r"maximum_displacement_constraint\s+(\S+)",
                            open(txt).read()).group(1)) * unit

    errors = []
    if set(before) != set(after):
        errors.append(f"macro names differ: {sorted(set(before) ^ set(after))[:4]}")
    boxes, moved, turned, longest = [], 0, 0, 0
    for name, (kind, _, x, y, orient) in after.items():
        if name not in before:
            continue
        _, status, x0, y0, orient0 = before[name]
        width, height = (round(v * unit) for v in sizes[kind])
        distance = abs(x - x0) + abs(y - y0)
        moved += distance > 0
        turned += orient != orient0
        longest = max(longest, distance)
        if orient not in ("N", "FN", "S", "FS"):
            errors.append(f"orientation: {name} is {orient}")
        if status == "FIXED" and (distance or orient != orient0):
            errors.append(f"fixed macro changed: {name}")
        if distance > limit:
            errors.append(f"displacement: {name} moved {distance}, limit {limit:.0f}")
        if x < die[0] or y < die[1] or x + width > die[2] or y + height > die[3]:
            errors.append(f"outside the die: {name}")
        boxes.append((x, y, x + width, y + height, name))

    boxes.sort()
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            if b[0] >= a[2]:
                break
            if a[1] < b[3] and b[1] < a[3]:
                errors.append(f"overlap: {a[4]} and {b[4]}, "
                              f"{min(a[2], b[2]) - b[0]} x {min(a[3], b[3]) - max(a[1], b[1])}")

    summary = (f"{len(after)} macros, {moved} moved, {turned} turned, "
               f"longest move {longest} of {limit:.0f}")
    return summary, errors


def main():
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    summary, errors = check(*sys.argv[1:])
    print(summary)
    for error in errors[:20]:
        print("  " + error)
    print(f"ILLEGAL: {len(errors)} violations" if errors else "LEGAL")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
