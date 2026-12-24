# Force-Directed Macro Placer

[![CI](https://github.com/inQuitiVe/force-directed-macro-placer/actions/workflows/ci.yml/badge.svg)](https://github.com/inQuitiVe/force-directed-macro-placer/actions/workflows/ci.yml)

**Why it is needed.** A chip mixes millions of small logic cells with a few hundred large blocks such as memories, called macros. Once the macros have legal positions, there is little room left to improve them: in the contest cases below, a macro may move by at most 10 µm on a die that is 6,000 to 8,500 µm wide. It may still be turned around. That costs no area, and it decides which side its pins face and how long the wires to them become.

**What we built.** A C++ program that picks a new orientation and a small move for every movable macro of a design with 1.2 to 1.9 million components, in about two to three minutes. On the official cases of the 2022 CAD Contest, measured with the contest's own flow, in which the program ntuplace3 places the small cells afterwards:

| | Supplied placement | This program |
|---|---|---|
| Total wirelength, case04 | 204.3 m | **187.4 m** (8.3% less) |
| Total wirelength, case03 | 172.6 m | **163.6 m** (5.2% less) |
| Legal results | 5 of 5 cases | **5 of 5 cases** |

Both cases use the same circuit with different starting orientations and limits. On the other two circuits (three cases) the change is between −1.4% and +0.5%, within the variation we measured on them. [Results](#results) shows how, and that the gain comes from turning the macros, not from moving them.

## At a glance

| Property | Value |
|---|---|
| Problem | 2022 CAD Contest (Taiwan), Problem D: Wirelength-Driven Detailed Macro Placement |
| Input | Netlist (Verilog), cell shapes (LEF), layout (DEF), legal macro placement (`.mlist`), limits (`.txt`) |
| Output | Position and orientation of every macro (`.dmp`) |
| Rules | Stay inside the die, orientation N, FN, S or FS, limited move, no overlap, fixed macros unchanged |
| Largest case | 1,931,639 components, 253 macros |
| Run time | 123 to 167 s on case02 and case03, one thread, 2.2 GB of memory. The contest allows 20 minutes |
| Language | C++11, no libraries |

## Flow

```mermaid
flowchart TB
    IN["Netlist, cell shapes, layout, macro placement, limits"] --> P["Read the files"]
    P --> S["Estimate where the standard cells will go<br/>two rounds of force-directed placement"]
    S --> Z["For each macro: zero-force point<br/>in each of the four orientations"]
    Z --> O["Keep the orientation with the nearest zero-force point<br/>and move toward it, up to the limit"]
    O --> L["Resolve overlaps<br/>keep the old position if no legal move is found"]
    L --> OUT["Legal macro placement"]
    OUT --> N["ntuplace3 places the standard cells<br/>and reports the wirelength"]
```

## What we did

The program was the final project of an EDA course in June 2022. In December 2026 it was run again on the official cases, corrected and tested.

| Stage | Work | Where |
|---|---|---|
| Method (2022) | Force-directed placement with four orientations, a move limit and overlap handling | `src/dmp.cpp`, [report](docs/report-2022.pdf) |
| Design (2022) | Readers for Verilog, LEF and DEF, converter for the evaluation | `src/dmp.cpp`, `src/dmp2pl.cpp` |
| Debug (2026) | Crash, illegal results and wrong pin positions, see below | `src/dmp.cpp` |
| Verification (2026) | Legality checker, tests with known answers, CI | `tools/check_placement.py`, `tests/` |
| Evaluation (2026) | All five public cases again, plus runs that separate turning, moving and measurement variation | [docs/results.csv](docs/results.csv) |

**The errors in the 2022 version.** The contest gives no score for a case with an illegal result.

| Error | Effect |
|---|---|
| Reads past the end of a list at the blank line after the last cell | Crash on all five cases on Linux, the contest platform |
| Overlaps missed or accepted: the size of the moving macro was looked up by the wrong name and taken as zero, macros with exactly aligned edges were not compared, and an overlap left after 100 attempts was kept | 21 violations in case02 and 1 in case03, once the crash was fixed |
| Results written in the wrong order when some macros are fixed | Fixed macros moved. The public cases have no fixed macros, so this did not show |
| Starting orientation of the macros ignored | Wrong pin positions in case04, the only case where the macros do not all start as N |

## Design exploration

| Question | Options | Choice |
|---|---|---|
| Where are the standard cells while the macros are placed? | Use the positions in the DEF file, or estimate new ones first | **Estimate, starting from the DEF positions.** Those belong to an earlier macro placement |
| How are orientation and move chosen? | By the zero-force point, where the pulls of all wires cancel out, or by the estimated wirelength | **Zero-force point.** We tried the wirelength in 2026. It was up to 1.2 percentage points better on three cases and up to 1.7 worse on two, so there was no reason to change |
| What if an overlap cannot be resolved? | Accept it, or keep the old position | **Keep the old position** (since 2026). The supplied placement is legal, so every step stays legal |

## Method

1. **Standard cells.** Each cell moves to the average position of the pins it is connected to. This is done twice for all cells. Overlaps between cells are ignored, because ntuplace3 places them later.
2. **Zero-force point.** For each macro and orientation, the program averages *(position of the connected pin − offset of the macro's own pin)* over all connections. At this point the pulls of all wires cancel out.
3. **Move.** The orientation whose zero-force point is nearest to the supplied position is kept. The macro moves toward the point along the longer axis first, then along both, until the limit is reached.
4. **Legal position.** If the new position overlaps another macro, the program changes the move to avoid it. A final check against the die, the limit and every other macro decides whether the move is accepted.

## Verification

| What is tested | How | Result | Command |
|---|---|---|---|
| Rules of the contest | Separate checker in Python, run on the output of the five official cases | 5 of 5 legal | `tools/evaluate.sh` |
| Known answers | Eight small cases worked out by hand: target reached, limit, turning only, overlap, fixed macros, unconnected macro, file units | All pass | `make test` |
| Random cases | 200 crowded layouts with up to 14 macros, some of them fixed | 200 of 200 legal | `make test` |
| Memory errors | The same tests with address and undefined-behavior checks | All pass | CI |

**Not covered.** The ten hidden cases of the contest, and other LEF or DEF files: the reader expects the exact layout of the contest files. A channel spacing or halo other than 0 is refused, since all contest cases use 0.

## Results

Wirelength is the half-perimeter wirelength (HPWL) after ntuplace3 has placed the standard cells, as in the contest. All runs use the case files of 2022-08-24 on the same machine.

| Case | Macros | Move limit | Supplied | This program | Change | Variation of the measurement |
|---|---|---|---|---|---|---|
| case01 | 175 | 10 µm | 109.1 m | 109.6 m | +0.5% | +0.8% to +1.1% |
| case02 | 253 | 10 µm | 141.9 m | 139.9 m | −1.4% | −2.1% to −0.9% |
| case03 | 84 | 5 µm | 172.6 m | 163.6 m | **−5.2%** | −0.1% to +0.3% |
| case04 | 84 | 0 | 204.3 m | 187.4 m | **−8.3%** | not measured |
| case05 | 253 | 0 | 145.3 m | 143.4 m | −1.3% | not measured |

The last column shows how much the result changes when every macro of the supplied placement is shifted by only 0.001 µm (two runs per case). Case04 uses the same circuit as case03, and case05 the same as case02. No macro may move in them, so this test is not possible there.

- **Where there is a gain, it comes from turning.** In case03, turning the macros without moving them gives −5.5%. Moving them without turning gives +0.4%. In case04 the whole gain comes from turning, because the rules allow no move.
- **Differences of 1% or 2% cannot be told apart from variation.** ntuplace3 reacts to a shift of 0.001 µm with up to 2.1%. Only the circuit of case03 and case04 shows a clear improvement.
- **Legal results cost almost nothing.** The 2022 program, with only the crash fixed, gave illegal results for case02 and case03. The legal ones are 0.8% and 0.3% longer, within the variation.

The [2022 report](docs/report-2022.pdf) shows other numbers for the supplied placements, for example 319.8 G instead of 283.7 G database units for case02. The organizers updated the case files after the report was written, and ntuplace3 can give different results on different processors, so its numbers should not be compared with this table.

## Run it

Needs a C++11 compiler and Python 3 without extra packages.

```bash
make            # build/dmp and build/dmp2pl
make test       # under a minute
```

For an official case, download "Problem D: case" from the [contest page](http://iccad-contest.org/2022/tw/03_problems.html) and [ntuplace3](https://github.com/The-OpenROAD-Project/RePlAce/tree/standalone/ntuplace) (x86-64 Linux only), then:

```bash
tools/evaluate.sh cases-0824/case03 ./ntuplace3 work/case03            # this program
tools/evaluate.sh cases-0824/case03 ./ntuplace3 work/initial --initial # supplied placement

# Turning only, moving only and the 0.001 µm shifts, to be passed to evaluate.sh as a fourth argument
in=cases-0824/case03/lefdef/case03
tools/make_controls.py $in.mlist $in.lef $in.txt work/case03/case03.dmp work/controls
```

```text
src/     dmp.cpp (placer), dmp2pl.cpp (writes the result into the file ntuplace3 reads)
tools/   check_placement.py (contest rules), evaluate.sh (one official case),
         make_controls.py (placements that separate the effects)
tests/   run_tests.py
docs/    results.csv (all measurements), report and slides of 2022
```

## Credits

Final project of Introduction to Electronic Design Automation (EE3012) at National Taiwan University, spring 2022, by 邱啟翰 (Chi-Han Chiu), 邱品誠 and 曾皓晨. According to the report, all three worked on the main algorithm and 邱品誠 also wrote the input and output parser. The 2022 version is commit `9c7323b`.

The problem and the case files are by Maxeda Technology and the CAD Contest organizers. They are not included here.
