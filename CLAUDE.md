# MCDU — rules that are never skipped

## LANGUAGE: talk to the user in ITALIAN, always

Every message to the user is in Italian, also after a context compaction. Only what is
written to disk is in English: docs, code, comments, commit messages.

## Read the docs first

At the start of every session and after every context compaction, read
`docs/architecture.md` and `docs/assembly.md`. Keep them current with every decision,
dated, the way the Glareshield V2 docs are kept.

## Every test the user runs gets an HTML checklist (the user, 2026-11-18)

For **every** test the user is asked to run, on the bench or in the sim, write a
self-contained HTML page under `docs/` (like `docs/bench_test.html`), in Italian. It
must give, step by step: what to power and what to unplug, what to wire (pin to pin),
what to measure with the multimeter (range, where each probe goes, the expected value
and what each reading means), every command to run (with a Copy button), what the
result should look like, and fields for the readings plus a "Copia risultati" button.
Ticks and readings saved in localStorage. This is **in addition** to updating
`assembly.md` and `architecture.md`, never instead of them.
The HTML pages are **not committed** (`docs/*.html` is in `.gitignore`): they are for
the user now; whoever clones the project makes their own.

## RULE 1: ALWAYS CHECK THE CLEARANCES OF THE WHOLE, COMPLETE UNIT

Once a case or bezel exists: check the complete unit, with everything in it (display
module, Pico, keyboard board, cables, plugs, screws), and give the user the clearance
table with numbers before calling any printed part ready to print.

## FreeCAD modelling rules (the user, 2026-11-17)

1. **Parts needed in more than one copy (keys, buttons) are driven by a Spreadsheet
   (parameter sheet).** Every size of the part is a named cell; each copy reads its
   own row or its own sheet, so one change updates every copy.
2. **Every solid is a PartDesign Body built from sketches, inside an App::Part.**
   No primitives (Part Box, Cylinder…) and no Part booleans.
3. **Every new element is left with only its Body's Tip visible**; sketches,
   intermediate features and binders hidden.
4. Ask before writing any `.FCStd`; GUI runs pop a Save As: say "ORA PREMO" and wait.

## Standing conventions

* Fenix A320 in MSFS 2024 only. No WinWing / WinCtrl hardware: never plan around it.
* Measure the real part before trusting a seller's drawing or a datasheet.
* Everything is hand soldered: generous spacing, no fine-pitch parts.
* Orders are DigiKey only; parts not on the DigiKey list are in hand.
