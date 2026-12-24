#!/bin/bash
# Place one contest case the way the organizers did: macros from this program,
# standard cells from ntuplace3. Prints the legality check and the wirelength.
#
# usage: evaluate.sh <case folder> <ntuplace3> <work folder> [--initial | file.dmp]
#   <case folder>  for example cases-0824/case03, with lefdef/ and bookshelf/
#   --initial      evaluate the supplied placement instead
#   file.dmp       evaluate this placement instead, for example from make_controls.py
#
# ntuplace3 is an x86-64 Linux program and takes 20 to 50 minutes per case.
set -euo pipefail
[ $# -ge 3 ] || { sed -n '2,10p' "$0"; exit 1; }
root=$(cd "$(dirname "$0")/.." && pwd)
case_dir=$(cd "$1" && pwd); placer=$(cd "$(dirname "$2")" && pwd)/$(basename "$2")
name=$(basename "$case_dir"); in=$case_dir/lefdef/$name
mkdir -p "$3"; given=${4:-}
[ -z "$given" ] || [ "$given" = --initial ] || given=$(cd "$(dirname "$4")" && pwd)/$(basename "$4")
cd "$3"

for file in aux nets nodes route scl shapes wts; do ln -sf "$case_dir/bookshelf/$name.$file" .; done
if [ "$given" = --initial ]; then
    cp "$case_dir/bookshelf/$name.pl" .
else
    if [ -n "$given" ]; then
        cp "$given" "$name.dmp"
    else
        "$root/build/dmp" "$in.v" "$in.lef" "$in.def" "$in.mlist" "$in.txt" "$name.dmp" > dmp.log
    fi
    python3 "$root/tools/check_placement.py" "$in.mlist" "$in.lef" "$in.txt" "$name.dmp"
    "$root/build/dmp2pl" "$name.dmp" "$case_dir/bookshelf/$name.pl" "$name.pl"
fi
"$placer" -aux "$name.aux" > ntuplace3.log
grep -aE '^ +HPWL=' ntuplace3.log
