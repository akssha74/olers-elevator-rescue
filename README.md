# OLERS: elevator rescues around power-outage onset

Code and derived data for the paper

> A. Sharma and L. Prasad, "OLERS, a Framework for Measuring and Forecasting the Surge in Elevator Rescues When the
> Power Fails," accepted at the IEEE International Conference on Computational, Communication and Information
> Technology (ICCCIT 2027), Paper 304.

OLERS links county power-outage records (EAGLE-I), fire-department elevator rescues (NFIRS incident type 353) and
dispatch calls from seven agencies, and compares counties with large outages to nearby counties with little reported
power loss.

## Reproduce the main estimates (seconds, offline)

```
python3 -I replay/olers_replay.py
```

Needs Python 3.9+ and NumPy. It recomputes the 2019 onset estimates (C1: SR, A, intervals, decision rules) and the
dispatch estimates (C2), checks the stored results number by number, and checks the freeze manifest, run locks and
timestamp proof. `paper-icccit/revision/inference-check/run.py` (NumPy and SciPy) reruns the calibration and power
audit from the saved simulation arrays.

## What is here

- `experiments/code/` - analysis code (frozen versions used for the tests)
- `experiments/derived/` - plans, decision contracts, freeze manifests, timestamp proofs, run locks and stored results
- `replay/` - standalone replay and its compact derived inputs
- `paper-icccit/revision/` - post hoc sensitivity analyses, calibration audit and timestamp check
- `documents/supplement/OLERS-supplement.md` - supplementary material for the paper
- `EVIDENCE.md` - full description of the evidence package, what is and is not reproducible, and the 66-entry
  frozen-file inventory (`completeness-manifest.json`, `FROZEN-INVENTORY.md`)

## Data sources (not redistributed here)

Raw data are public and are cited in the paper; download them from the sources below to rebuild the linkage:

- EAGLE-I county outage records, Oak Ridge National Laboratory (figshare, doi:10.6084/m9.figshare.24237376.v4;
  2025 data doi:10.13139/ORNLNCCS/3012826)
- NFIRS Public Data Release Lite, U.S. Fire Administration
- Dispatch records: open-data portals of San Francisco, Montgomery County (MD), New York City, Ramsey County (MN),
  Seattle, Cincinnati and Everett
- U.S. Census Bureau ZCTA-county relationship file, ACS 2019-2023 5-year estimates, 2020 Census redistricting data
- Open-Meteo weather API; Iowa Environmental Mesonet NWS warnings archive

The replay works without them. Rebuilding everything from raw downloads also needs the files listed as not shipped
in `FROZEN-INVENTORY.md`.

## Integrity

`shasum -a 256 -c SHA256SUMS` checks every distributed file. The OpenTimestamps proof shows the Test 2 freeze manifest
existed by 2026-09-30 09:31:14 UTC (Bitcoin block 969288); it cannot show when outcome data were first viewed. This is
a replay on the same data, not an independent replication.

## Licence

Code: MIT (see `LICENSE`). Third-party data keep their original terms.
