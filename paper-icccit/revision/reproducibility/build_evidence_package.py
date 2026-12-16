#!/usr/bin/env python3
"""Build the OLERS local evidence supplement (Evidence.zip). Standard library only; no network; deterministic output.

From expand.py (in place of the old ZipFile block):

    import sys
    sys.path.insert(0, str(rev / "reproducibility"))
    from build_evidence_package import build_evidence_package
    report = build_evidence_package(
        out / "Evidence.zip",
        extra_files={"manuscript/expanded.md": out / "expanded.md",              # optional; text formats only
                     "letters/Response-to-reviewers.md": out / "Response-to-reviewers.md"})

Command line:

    python3 build_evidence_package.py --out ../expanded/Evidence.zip [--extra NAME=PATH ...] [--no-inference-check]
            [--max-mb 50] [--privacy fail|warn] [--no-selftest] [--study STUDY_ROOT] [--revision REVISION_DIR] [--report FILE]

What goes into the archive (study-relative paths are kept, so the freeze manifest can be checked in place):
  * every entry of the 66-line freeze manifest, byte for byte, except those left out on size, privacy or data-minimisation
    grounds; each exclusion is listed with its reason in completeness-manifest.json and FROZEN-INVENTORY.md, and a frozen
    text file that contains a local absolute path is replaced by a path-redacted reading copy (`.redacted`);
  * the study code, stored results (experiments/derived minus simulation replicate arrays), self-recorded run locks and logs,
    preregistration and plan documents, and the post hoc revision analyses (scripts, results, inputs.json), including
    revision/inference-check when that folder exists at build time;
  * replay/olers_replay.py with its compact inputs and extraction script, README.md, FROZEN-INVENTORY.md,
    completeness-manifest.json and SHA256SUMS;
  * optional documents (manuscript source, build report, letters) under documents/: .md .txt .json .csv only.
After writing, the archive is extracted to a temporary directory and `python -I replay/olers_replay.py` is run there.

Privacy: absolute home paths, e-mail addresses and the local account and author names (found at run time; none is stored in
this file) are searched for in every included file. Non-frozen text files are redacted in place and listed in the manifest;
documents either raise (privacy="fail") or are only reported (privacy="warn").
"""
from __future__ import annotations

import argparse
import getpass
import gzip
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
MANIFEST = "experiments/derived/confirm-v2/freeze-manifest-v2.txt"
RECORD = "experiments/derived/confirm-v2/timestamp-record.json"
DEFAULT_MAX_BYTES = 50_000_000
FROZEN_FILE_CAP = 20_000_000                  # a frozen file larger than this is not shipped
OTHER_FILE_CAP = 8_000_000
DOC_SUFFIXES = {".md", ".txt", ".json", ".csv"}
TEXT_SUFFIXES = {".py", ".sh", ".md", ".txt", ".json", ".jsonl", ".csv", ".log", ".status", ".diff", ".xml", ".prj", ".cpg",
                 ".lock", ".sha256"}
ALLOWED_OTHER = TEXT_SUFFIXES | {".ots"}
ANALYSIS_DIRS = ("selection", "selection-test1", "missing", "missing-other-blocks", "cad-and-pooled", "forecast-ext",
                 "geo-check", "cad-check", "timestamp-check")
ANALYSIS_SUFFIXES = {".py", ".md", ".csv", ".json", ".txt"}
LOG_ALLOW = re.compile(r"^(outcome-access\.jsonl|confirm_v2_.*\.(log|status)|confirm_(freeze|manifest|pooled)\.log|"
                       r"confirm_chain\.status)$")
RESEARCH_ALLOW = {"confirmatory-preregistration.md", "confirmatory-preregistration-v2.md", "pilot-preregistration.md",
                  "preregistration.md", "greatness-contract-v1-locked.json", "greatness-contract-v2-locked.json",
                  "exploratory-plan.md", "ml-benchmark-plan.md", "onset-staging-model-plan.md", "strengthening-plan-v2.md",
                  "next-test-2019-audit.md", "next-test-2019-audit.json", "fresh-sources-survey.md",
                  "fresh-sources-survey.json", "data-sources.jsonl", "data-licences.json", "data-schema.json"}
SKIP_DIRS = {"__pycache__", ".git", ".ipynb_checkpoints"}
SKIP_NAMES = {".DS_Store"}
PUBLIC_EMAILS = {"geo.geography@census.gov"}  # contact line of the Census Bureau's published metadata files
GENERIC_ACCOUNTS = {"user", "root", "admin", "runner", "ubuntu", "build", "test", "guest", "default", "docker", "jenkins",
                    "github", "home", "work", "workspace", "ec2-user", "vagrant"}

# frozen entries that are not shipped verbatim although small enough, with the reason written into the inventory
NOT_SHIPPED = {
    "experiments/raw/nfirs/nfirs_353_2019.jsonl.gz":
        "data minimisation: record-level 2019 NFIRS incidents with geocoded points. The replay needs only county-hour counts, "
        "which come from experiments/scratch/nfirs/rows_353.parquet (shipped).",
}
PANEL_REASON = {
    "experiments/scratch/confirm-v2/C1/panel_2019/predictions.parquet":
        "County-hour predictions of the frozen model for 2019 (5.6 million rows). The window-level expected counts the replay "
        "needs are shipped instead: windows-expected.csv (frozen) and the hourly table in replay/inputs (derived from this file).",
    "experiments/scratch/confirm-v2/C1/panel_2019/exposure.parquet":
        "County-hour outage exposure and covariates for 2019. The replay does not need it: window flags are shipped frozen "
        "(windows-flags.csv) and the shifted-window 'no outage' flags are in replay/inputs.",
}
FROZEN_NOTES = {
    "experiments/derived/confirm/instruments/instrument_L.pkl":
        "Python pickle of the frozen expectation model. Never loaded by the replay; do not unpickle a file that has not "
        "been checked against its manifest hash.",
}
GAPS = [
    ("Raw EAGLE-I county outage records 2014-2025 (annual CSV files of 0.08 to 1.2 GB each)",
     "outage exposure, episodes, events, windows and comparison counties",
     "Not in the freeze manifest and not shipped"),
    ("Daily weather, the NWS watch and warning archive, ACS housing estimates and customer counts (MCC.csv)",
     "the inputs of the frozen expectation model and of the window flags", "Not in the freeze manifest and not shipped"),
    ("Full NFIRS downloads and the daily all-incident count files",
     "the lag features of the expectation model and the eligibility rules", "Not in the freeze manifest and not shipped"),
    ("The 2019 county-hour exposure and prediction panels (about 75 MB)",
     "the window-level expected counts and the shifted-window flags",
     "Frozen manifest entries, hashes only; compact derived tables are shipped instead"),
    ("The training panel and fitting run of the expectation model (2020-2023 non-outage county-hours)",
     "regenerating predictions from the model file", "Not in the manifest and not shipped; the fitted model file is shipped but the replay never loads it"),
    ("Test 1 (2020-2021, 2025) window arrays, pooled parquet and npz files, forecast training tables",
     "recomputing the Test 1 three-day estimates, calibration simulations, forecasts and the post hoc revision analyses",
     "Not in the v2 manifest and not shipped; stored outputs and provenance hashes only"),
    ("The frozen dispatch readers run on the shipped raw dispatch rows (they need pandas, GeoPandas and the Census boundary file)",
     "rebuilding the C2 observed counts instead of reading confirm-hourly.csv",
     "Inputs are shipped; this rebuild is not part of the standalone replay and was not run for this package"),
]
REPLAY_READS = {f"experiments/derived/confirm-v2/{p}" for p in (
    "C1/windows.csv", "C1/windows-expected.csv", "C1/windows-flags.csv", "calibration/dev-cutpoints.json",
    "C2/confirm-expected.csv", "C2/onsets.csv", "C2/c2-calibration.json", "freeze-manifest-v2.txt", "code-freeze.json")}


class BuildError(RuntimeError):
    pass


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()


def fmt_size(n: int) -> str:
    return f"{n / 1e6:.1f} MB" if n >= 1e6 else f"{n / 1e3:.1f} KB"


# ------------------------------------------------------------------------------------------------------ privacy
HOME_RE = re.compile(r"(?<![A-Za-z0-9.\-_~%])(?:/Users/[A-Za-z0-9_.\-]+|/home/[A-Za-z0-9_.\-]+(?=/)|[A-Za-z]:\\Users\\[A-Za-z0-9_.\-]+)")
HOME_RE_B = re.compile(HOME_RE.pattern.encode())
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}")


def personal_tokens(study: Path) -> list[str]:
    """Account and author names found at run time (nothing personal is stored in this source file)."""
    names = set()
    for v in (getpass.getuser(), os.environ.get("USER"), os.environ.get("LOGNAME"), Path.home().name):
        if v:
            names.add(v)
    try:
        import pwd
        pw = pwd.getpwuid(os.getuid())
        names.update([pw.pw_name, pw.pw_gecos.split(",")[0]])
    except Exception:                                                              # noqa: BLE001
        pass
    try:
        owner = json.loads((study / "study.json").read_text()).get("owner")
        if owner:
            names.add(owner)
    except Exception:                                                              # noqa: BLE001
        pass
    toks = set()
    for n in names:
        n = n.strip().lower()
        parts = [n] + re.split(r"[^a-z0-9]+", n)
        toks.update(t for t in parts if len(t) >= 4 and t not in GENERIC_ACCOUNTS)
    return sorted(toks, key=len, reverse=True)


def scan(data: bytes, tokens: list[str], text: bool) -> list[tuple[str, int]]:
    """Hits as (kind, line number). Matched strings are never echoed."""
    hits = {("home path", data.count(b"\n", 0, m.start()) + 1) for m in HOME_RE_B.finditer(data)}
    low = data.lower()
    for t in tokens:
        i = low.find(t.encode())
        while i >= 0:
            hits.add(("account or author name", data.count(b"\n", 0, i) + 1))
            i = low.find(t.encode(), i + 1)
    if text:
        s = data.decode("utf-8", "replace")
        hits |= {("e-mail address", s.count("\n", 0, m.start()) + 1) for m in EMAIL_RE.finditer(s) if m.group() not in PUBLIC_EMAILS}
    return sorted(hits, key=lambda h: (h[1], h[0]))


def redact(text: str, tokens: list[str]) -> str:
    text = HOME_RE.sub("<HOME>", text)
    for t in tokens:
        text = re.sub(re.escape(t), "<USER>", text, flags=re.I)
    return EMAIL_RE.sub(lambda m: m.group() if m.group() in PUBLIC_EMAILS else "<EMAIL>", text)


def is_text(arc: str) -> bool:
    return Path(arc.removesuffix(".redacted")).suffix.lower() in TEXT_SUFFIXES


def hits_in(arc: str, data: bytes, tokens: list[str]):
    body = gzip.decompress(data) if arc.endswith(".gz") and len(data) < 60_000_000 else data
    return scan(body, tokens, is_text(arc))


# ------------------------------------------------------------------------------------------------------ collection
def role_of(name: str) -> str:
    rules = (("experiments/code/", "frozen code"), ("research/confirmatory-preregistration", "preregistration text"),
             ("research/greatness-contract", "locked decision contract"), ("code-freeze.json", "freeze record (hashes of the other 65)"),
             ("/panel_2019/", "intermediate 2019 county-hour panel"),
             ("/confirm-v2/C1/", "C1 input fixed before the outcome read"),
             ("/confirm-v2/C2/", "C2 input fixed before the sealed calls were read"),
             ("/confirm-v2/calibration/", "development-only calibration result"),
             ("/confirm/instruments/", "frozen expectation model or instrument"),
             ("experiments/raw/cad/", "raw dispatch snapshot (city open data)"), ("experiments/raw/census/", "Census place boundary file"),
             ("experiments/raw/nfirs/", "raw 2019 NFIRS incident rows"),
             ("rows_353.parquet", "assigned NFIRS type-353 incident rows 2019-2024"))
    return next((r for k, r in rules if k in name), "frozen input")


class Collector:
    def __init__(self, tokens: list[str], privacy: str):
        self.tokens, self.privacy = tokens, privacy
        self.skip_arcs: set[str] = set()          # frozen paths that must not appear in the archive under their own name
        self.items: dict[str, dict] = {}
        self.excluded: dict[str, dict] = {}
        self.redacted: list[dict] = []
        self.events: list[dict] = []

    def put(self, arc: str, data: bytes, category: str, *, check: str = "redact", note: str = "") -> bool:
        """check: 'redact' (text is redacted in place, other files are left out), 'document' (fail or warn), 'none'."""
        if arc in self.items:
            return False
        source_sha = sha256_bytes(data)
        hits = hits_in(arc, data, self.tokens) if check != "none" else []
        if hits and check == "document":
            self.events.append({"file": arc, "hits": sorted({k for k, _ in hits}), "action": f"document, privacy={self.privacy}"})
            if self.privacy == "fail":
                raise BuildError(f"personal metadata in {arc}: " + "; ".join(f"{k}, line {n}" for k, n in hits[:8]))
        elif hits:
            if not is_text(arc):
                self.exclude(arc, "privacy: a binary file contains personal strings", len(data))
                self.events.append({"file": arc, "hits": sorted({k for k, _ in hits}), "action": "left out"})
                return False
            data = redact(data.decode("utf-8", "replace"), self.tokens).encode("utf-8")
            if scan(data, self.tokens, True):
                raise BuildError(f"redaction of {arc} left personal strings")
            self.redacted.append({"path": arc, "original_sha256": source_sha, "sha256": sha256_bytes(data),
                                  "what": "local absolute paths and account or author names replaced by placeholders"})
            self.events.append({"file": arc, "hits": sorted({k for k, _ in hits}), "action": "redacted in place"})
        self.items[arc] = {"data": data, "category": category, "note": note}
        return True

    def exclude(self, path: str, reason: str, size: int = 0):
        g = self.excluded.setdefault(reason, {"reason": reason, "files": 0, "bytes": 0, "examples": []})
        g["files"] += 1
        g["bytes"] += size
        if len(g["examples"]) < 3:
            g["examples"].append(path)


def walk(root: Path):
    if root.is_dir():
        for p in sorted(root.rglob("*")):
            if p.is_file() and not (set(p.relative_to(root).parts[:-1]) & SKIP_DIRS) and p.name not in SKIP_NAMES:
                yield p


def read_manifest(study: Path) -> list[tuple[int, str, str]]:
    p = study / MANIFEST
    if not p.is_file():
        raise BuildError(f"freeze manifest not found: {p} (run from the full study tree or pass study_root)")
    rows = [(i, *ln.split(maxsplit=1)) for i, ln in enumerate(p.read_text().splitlines(), 1)]
    rows = [(i, sha, name.strip()) for i, sha, name in rows]
    rec = json.loads((study / RECORD).read_text())
    if len(rows) != 66 or sha256_file(p) != rec["manifest_sha256"]:
        raise BuildError("the freeze manifest does not have 66 entries or does not match timestamp-record.json")
    return rows


def frozen_rows(study: Path, c: Collector) -> list[dict]:
    manifest = read_manifest(study)
    missing = [n for _, _, n in manifest if not (study / n).is_file()]
    if missing:
        raise BuildError(f"all-66 check needs the full study tree; missing: {missing}")
    rows, bad = [], []
    for idx, sha, name in manifest:
        data_path = study / name
        size = data_path.stat().st_size
        row = {"index": idx, "path": name, "role": role_of(name), "size_bytes": size, "manifest_sha256": sha, "shipped": False,
               "archive_path": None, "shipped_sha256": None, "hash_matches_manifest": None, "reason_not_shipped": None,
               "redacted_copy": None, "read_by_replay": name in REPLAY_READS, "note": FROZEN_NOTES.get(name, "")}
        if sha256_file(data_path) != sha:
            bad.append(name)
        rows.append(row)
    if bad:
        raise BuildError(f"all-66 check failed: these files differ from the manifest: {bad}")
    for row in rows:
        name, size = row["path"], row["size_bytes"]
        if name in NOT_SHIPPED:
            row["reason_not_shipped"] = NOT_SHIPPED[name]
            continue
        if size > FROZEN_FILE_CAP:
            row["reason_not_shipped"] = f"Above the {FROZEN_FILE_CAP // 10**6} MB per-file size cap. " + PANEL_REASON.get(name, "")
            continue
        data = (study / name).read_bytes()
        hits = hits_in(name, data, c.tokens)
        if not hits:
            c.put(name, data, "frozen manifest entry", check="none", note=row["note"])
            row.update(shipped=True, archive_path=name, shipped_sha256=sha256_bytes(data), hash_matches_manifest=True)
        elif is_text(name):
            arc = name + ".redacted"
            c.put(arc, data, "frozen file, path-redacted reading copy", check="redact",
                  note="its hash necessarily differs from the manifest hash")
            row["redacted_copy"] = arc
            row["reason_not_shipped"] = ("privacy: the file contains a local absolute path with an account name; a path-redacted "
                                         "reading copy is shipped instead. The manifest hash is kept.")
            c.events.append({"file": name, "hits": sorted({k for k, _ in hits}), "action": "frozen file replaced by redacted copy"})
        else:
            row["reason_not_shipped"] = "privacy: a binary frozen file contains personal strings"
    return rows


def collect(study: Path, revision: Path, c: Collector, inference: Path | None, extra_files: dict):
    rows = frozen_rows(study, c)
    c.skip_arcs = {r["path"] for r in rows if not r["shipped"]}

    def add_tree(root: Path, prefix: str, category: str, suffixes: set[str], allow=None, cap=OTHER_FILE_CAP,
                 not_selected: str | None = None) -> int:
        n = 0
        for p in walk(root):
            arc = f"{prefix}/{p.relative_to(root).as_posix()}"
            size = p.stat().st_size
            if arc in c.items or arc in c.skip_arcs:
                continue
            if allow is not None and not allow(p):
                if not_selected:
                    c.exclude(arc, not_selected, size)
                continue
            if "/replicates/" in arc and p.suffix == ".npz":
                c.exclude(arc, "simulation replicate arrays of the development calibration (shipped only when "
                               "inference-check/inputs.json lists them)", size)
            elif p.suffix.lower() not in suffixes:
                c.exclude(arc, "file type outside the allow-list (backups, pickles, arrays)", size)
            elif size > cap:
                c.exclude(arc, f"larger than the {cap // 10**6} MB per-file cap", size)
            else:
                n += c.put(arc, p.read_bytes(), category)
        return n

    inference_inputs = add_inference_inputs(study, inference, c) if inference else 0
    add_tree(study / "experiments/code", "experiments/code", "study code", {".py", ".sh"}, allow=lambda p: p.parent == study / "experiments/code")
    add_tree(study / "experiments/derived", "experiments/derived", "stored results and run records", ALLOWED_OTHER)
    add_tree(study / "experiments/logs", "experiments/logs", "self-recorded run logs", ALLOWED_OTHER, allow=lambda p: bool(LOG_ALLOW.match(p.name)),
             not_selected="not selected: run logs outside the confirmatory chain and the outcome-access log (most echo local absolute paths)")
    add_tree(study / "research", "research", "plans, preregistrations, data notes", ALLOWED_OTHER, allow=lambda p: p.name in RESEARCH_ALLOW,
             not_selected="not selected: briefs, ideas, literature lists and other working notes that are not part of the evidence record")
    for d in ANALYSIS_DIRS:
        add_tree(revision / d, f"paper-icccit/revision/{d}", "post hoc revision analysis", ANALYSIS_SUFFIXES)
    inference_included = bool(inference and add_tree(inference, "paper-icccit/revision/inference-check", "inference-check analysis",
                                                     ANALYSIS_SUFFIXES))
    # this package: replay, its compact inputs, extraction script, builder
    for arc, rel in (("replay/olers_replay.py", "replay/olers_replay.py"), ("replay/derive_c1_window_hours.py", "derive_c1_window_hours.py"),
                     ("paper-icccit/revision/reproducibility/build_evidence_package.py", "build_evidence_package.py")):
        c.put(arc, (HERE / rel).read_bytes(), "replay and build code")
    prov = json.loads((HERE / "derived/c1_window_inputs.provenance.json").read_text())
    if sha256_file(HERE / "derive_c1_window_hours.py") != prov["derive_script_sha256"]:
        raise BuildError("derive_c1_window_hours.py changed after the compact inputs were extracted; re-run it")
    manifest_hash = {r["path"]: r["manifest_sha256"] for r in rows}
    for path, h in prov["sources_sha256"].items():
        if path in manifest_hash and manifest_hash[path] != h:
            raise BuildError(f"derived inputs were extracted from a different version of {path}; re-run derive_c1_window_hours.py")
    for n, meta in sorted(prov["outputs"].items()):
        data = (HERE / "derived" / n).read_bytes()
        if sha256_bytes(data) != meta["sha256"]:
            raise BuildError(f"derived input {n} does not match its provenance record; re-run derive_c1_window_hours.py")
        c.put(f"replay/inputs/{n}", data, "compact replay input (derived)")
    c.put("replay/inputs/c1_window_inputs.provenance.json", (HERE / "derived/c1_window_inputs.provenance.json").read_bytes(),
          "compact replay input (derived)")
    # documents supplied by the caller
    for name, path in sorted(extra_files.items()):
        path = Path(path)
        if path.suffix.lower() not in DOC_SUFFIXES:
            raise BuildError(f"document {path.name}: only {sorted(DOC_SUFFIXES)} are accepted (no DOCX, PDF or other binary)")
        if not path.is_file():
            raise BuildError(f"document not found: {path}")
        rel = Path(name.replace("\\", "/").lstrip("/"))
        if ".." in rel.parts or not rel.parts:
            raise BuildError(f"bad document name {name}")
        arc = rel.as_posix() if rel.parts[0] == "documents" else "documents/" + rel.as_posix()
        c.put(arc, path.read_bytes(), "document supplied at build time", check="document")
    return rows, prov, inference_included, inference_inputs


def add_inference_inputs(study: Path, inference: Path, c: Collector) -> int:
    """Ship the saved inputs that inference-check/inputs.json lists (aggregate simulation arrays, JSON summaries), at their
    study-relative paths, after checking size and SHA-256 against that file. Returns how many were added."""
    spec = inference / "inputs.json"
    if not spec.is_file():
        return 0
    n = 0
    for r in json.loads(spec.read_text()).get("inputs", []):
        rel = Path(str(r["path"]).replace("\\", "/"))
        if rel.is_absolute() or ".." in rel.parts:
            raise BuildError(f"inference-check input with an unsafe path: {r['path']}")
        arc, p = rel.as_posix(), study / rel
        if arc in c.items or arc in c.skip_arcs:
            continue
        if not p.is_file():
            raise BuildError(f"inference-check input listed in inputs.json is missing from the study tree: {arc}")
        data = p.read_bytes()
        if len(data) != r["bytes"] or sha256_bytes(data) != r["sha256"]:
            raise BuildError(f"inference-check input differs from inference-check/inputs.json (size or SHA-256): {arc}")
        if p.suffix.lower() not in ALLOWED_OTHER | {".npz", ".npy"} or len(data) > OTHER_FILE_CAP:
            raise BuildError(f"inference-check input of an unexpected type or size: {arc}")
        n += c.put(arc, data, "inference-check input (aggregate simulation arrays and summaries)")
    return n


# ------------------------------------------------------------------------------------------------------ generated documents
def inventory_md(rows: list[dict]) -> str:
    n = sum(r["shipped"] for r in rows)
    out = ["# Frozen-file inventory: all 66 entries of freeze-manifest-v2.txt", "",
           f"{n} of {len(rows)} entries are in this archive byte for byte and match their manifest hash. {len(rows) - n} are not; "
           "their hashes stay in the timestamped manifest and the reason is given below. Machine-readable version: "
           "completeness-manifest.json.", "", "| # | Path | Role | Bytes | In archive | Reason if not, or note |", "|--:|:--|:--|--:|:--|:--|"]
    for r in rows:
        state = "yes, hash verified" if r["shipped"] else ("redacted copy only" if r["redacted_copy"] else "no")
        out.append(f"| {r['index']} | `{r['path']}` | {r['role']} | {r['size_bytes']:,} | {state} | {r['reason_not_shipped'] or r['note']} |")
    return "\n".join(out) + "\n"


README = """# OLERS evidence supplement (local working copy)

What stands behind the confirmatory numbers of the OLERS manuscript, Test 2: the frozen preregistration, locked decision
contract, code, window and input tables, stored results, a standalone replay of the C1 (2019 NFIRS rescues) and C2 (city
dispatch calls) endpoint calculations, and the post hoc revision analyses with their provenance files. It is a local copy
for review: not a public release, no archive identifier, and nothing here is an independent replication.

## Run the replay (seconds, offline)

    python3 -I replay/olers_replay.py [--json replay-report.json]

Needs Python 3.9 or newer and NumPy only (run-tested with Python 3.12 and 3.14 and NumPy 2.5; syntax-checked on 3.9). It reads
no pickle and uses no network. Exit status 0 means every check passed. NumPy does not guarantee identical random streams
across major versions, so under a very different NumPy the resampled intervals could differ; the replay would then report a
mismatch.

Hash checks without Python, from the archive root: `shasum -a 256 -c SHA256SUMS` checks every other file in the archive, and
`shasum -a 256 -c experiments/derived/confirm-v2/freeze-manifest-v2.txt` re-hashes the shipped frozen files in place (the
entries that are not shipped are reported as unreadable). The replay does both.
{inference_run}
## What is and is not reproduced here

| Item | Level |
|:--|:--|
| C1 surge ratio SR, absolute excess A, percentile and BCa intervals, SR P value, rules R1' and R2', secondary measures 1-8, item-9 sensitivities | Recomputed from shipped tables and compared number by number with C1/results.json |
| C2 A_CAD, SR_CAD, whole-county and per-agency estimates, intervals, rule R3' | Recomputed and compared with C2/results.json |
| Post hoc per-event table, leave-one-event-out and leave-one-agency-out values | Recomputed and compared with experiments/derived/confirm-v2/post-unseal |
| Frozen code, preregistration, contract, window tables, raw dispatch snapshots, Census boundary, assigned NFIRS rows, model files | Shipped and hash-checked against the freeze manifest; not re-run |
| Test 1 three-day estimates, calibration simulations, forecasts, model benchmark, post hoc revision analyses | Stored outputs, scripts and provenance hashes only; their large inputs are not shipped, so they are not replayed (inference-check, when included, can be re-run: see above) |
| Raw outage, weather, warning and full NFIRS data; fitted-model training; the 2019 panels | Not included (see below) |

For each stored results file the replay prints how many numeric entries it recomputed and names those it does not: run
metadata, the calibration-based power figure, and for C2 the Montgomery sick-person counts and the NYC unoccupied-class
estimate (these need call labels or raw calls).

What the replay takes as given: the C1 expected counts (the fitted model files are shipped, but the replay does not load
them, and the 2019 county-hour feature and prediction panels needed to regenerate predictions are not shipped; the table in
replay/inputs agrees with the frozen four- and six-hour sums), the C1 observed counts (extracted by
replay/derive_c1_window_hours.py from the shipped table experiments/scratch/nfirs/rows_353.parquet; they agree with the
per-event table of post-unseal/checks.json), and the C2 observed counts (confirm-hourly.csv, the table the unseal step wrote;
its expected counts equal the frozen confirm-expected.csv). The raw dispatch snapshots, crosswalk and sealed intervals behind
those counts are shipped, but rebuilding them needs the frozen readers and GeoPandas and is not part of the replay.

## Not reproducible end to end from this archive

None of the following is needed by the replay; all of it is needed to go from public raw data to the stored results.

{gaps}

## The 66-entry freeze manifest

{summary}

At build time the builder re-hashed all 66 entries in the full study tree and they matched (completeness-manifest.json,
author_side_checks). That needs the files that are not shipped, so it is an author-side check: from this archive a reader can
re-hash the shipped files and see in FROZEN-INVENTORY.md and completeness-manifest.json exactly which are missing.

## Timestamp proof, locks and logs

* `freeze-manifest-v2.txt.ots` is an OpenTimestamps proof file for the SHA-256 digest of the freeze manifest;
  `timestamp-record.json` is the author's own note on that stamp (calendar servers, Bitcoin block values read from a public
  explorer). The replay checks locally that the proof commits to the manifest digest and that its commitment path ends in the
  Merkle root written in the record. It fetches no block header; complete verification needs an OpenTimestamps client and
  Bitcoin data (`ots verify`).
* `C1/unseal.lock` and `C2/unseal.lock` are JSON files written by the study's own unseal code at the start and end of each
  block run, from the local clock. `experiments/logs/outcome-access.jsonl` is the study code's own append-only log of its
  data queries. Both are self-recorded: not independent access logs and not tamper-evident.
* A proof of this kind can bound when the manifest digest existed. It cannot show when outcome files were first read, and
  nothing here establishes an independently verified chronology. The Test 1 manifest, proof and locks are under
  experiments/derived/confirm.

## Dependencies and provenance

Replay: Python 3.9+ and NumPy. Re-running the shipped analysis scripts (not tested from this archive) needs the full study
tree and the environment recorded in their inputs.json files (Python 3.12.13, NumPy 2.5.2, pandas 3.0.5, pyarrow 21.0.0,
scikit-learn 1.9.0). Each post hoc analysis folder holds its plan, README, script, results and an inputs.json with the hashes
of its inputs, many of which are not shipped.

## Layout

    README.md, FROZEN-INVENTORY.md, completeness-manifest.json, SHA256SUMS
    replay/                  olers_replay.py, derive_c1_window_hours.py, inputs/ (compact derived tables and provenance)
    experiments/code/        study code
    experiments/derived/     stored results, freeze records, proof file, run locks
    experiments/raw, scratch/  frozen raw dispatch snapshots, Census boundary, assigned NFIRS rows
    experiments/logs/        self-recorded logs
    research/                preregistrations, locked contracts, plans, data notes
    paper-icccit/revision/   post hoc analyses (scripts, results, inputs.json){inference}
    documents/               manuscript source, build report and letters supplied at build time (text only)

## Third-party data

Dispatch snapshots come from seven city open-data portals, the boundary file from the U.S. Census Bureau, the incident rows
from the public NFIRS release; licence notes are in research/data-licences.json. They are shipped here for review only; check
each source's terms before any wider release.

## Privacy redactions

{redaction}
"""


def make_readme(rows: list[dict], inference_included: bool, n_redacted: int, inference_inputs: int = 0) -> str:
    ship, no = [r for r in rows if r["shipped"]], [r for r in rows if not r["shipped"]]
    summary = (f"{len(ship)} of {len(rows)} entries ({fmt_size(sum(r['size_bytes'] for r in ship))}) are shipped byte for byte "
               f"and match the manifest. {len(no)} are not ({fmt_size(sum(r['size_bytes'] for r in no))}):\n\n"
               + "\n".join(f"* `{r['path']}` ({fmt_size(r['size_bytes'])}): {r['reason_not_shipped']}" for r in no))
    redaction = ("Local absolute paths and account or author names found in text files were replaced by placeholders "
                 f"(`<HOME>`, `<USER>`, `<EMAIL>`). {n_redacted} file(s) were changed this way; they are listed under `redacted` in "
                 "completeness-manifest.json with the hash of the original. A frozen file that needed this is not shipped under its "
                 "own name: a `.redacted` reading copy is shipped and the frozen entry is marked as not shipped byte for byte."
                 if n_redacted else "No file needed redaction.")
    inf = ("; includes inference-check/ and, at their original study-relative paths, the saved inputs listed in its "
           "inputs.json" if inference_inputs else "; includes inference-check/") if inference_included else ""
    inference_run = ("\nSecond analysis: `python3 -I -B paper-icccit/revision/inference-check/run.py` re-runs the post hoc calibration "
                     "audit from the saved simulation arrays and summaries shipped at the study-relative paths listed in its "
                     "inputs.json. It needs NumPy and SciPy, rewrites its own output files in place (run it on a copy) and prints "
                     "its own verification line.\n" if inference_inputs else "")
    return README.format(gaps="\n".join(f"* {a}: needed for {b}. {s}." for a, b, s in GAPS), summary=summary,
                         inference=inf, redaction=redaction, inference_run=inference_run)


def make_manifest(rows: list[dict], prov: dict, c: Collector, inference_included: bool, inference_inputs: int = 0) -> dict:
    ship = [r for r in rows if r["shipped"]]
    by_cat: dict[str, int] = {}
    for it in c.items.values():
        by_cat[it["category"]] = by_cat.get(it["category"], 0) + 1
    return {
        "schema": "olers-completeness-manifest/1",
        "frozen_manifest": {"path": MANIFEST, "entries": len(rows), "proof_file": MANIFEST + ".ots", "timestamp_record": RECORD,
                            "note": "entries 1-65 are the files listed in code-freeze.json; entry 66 is code-freeze.json itself"},
        "summary": {"entries": len(rows), "shipped_verbatim": len(ship), "not_shipped_verbatim": len(rows) - len(ship),
                    "bytes_shipped": sum(r["size_bytes"] for r in ship),
                    "bytes_not_shipped": sum(r["size_bytes"] for r in rows if not r["shipped"])},
        "author_side_checks": {"all66_rehashed_in_full_study_tree_at_build": True, "all66_match_manifest": True,
                               "note": "needs the files that are not shipped, so readers of this archive cannot repeat it"},
        "frozen_files": rows,
        "compact_replay_inputs": prov,
        "other_files_by_category": dict(sorted(by_cat.items())),
        "inference_check_included": inference_included,
        "inference_check_saved_inputs_added": inference_inputs,
        "documents": sorted(a for a in c.items if a.startswith("documents/")),
        "left_out_of_archive": sorted(c.excluded.values(), key=lambda g: g["reason"]),
        "redacted": c.redacted,
        "privacy_events": [{"file": e["file"], "action": e["action"]} for e in c.events],
        "not_reproducible_end_to_end": [{"item": a, "needed_for": b, "status": s} for a, b, s in GAPS],
        "timestamp_materials": {
            "proof_file": MANIFEST + ".ots", "record": RECORD,
            "locks": ["experiments/derived/confirm-v2/C1/unseal.lock", "experiments/derived/confirm-v2/C2/unseal.lock"],
            "access_log": "experiments/logs/outcome-access.jsonl",
            "status": "the proof commits to the manifest digest (checked locally by replay/olers_replay.py); the locks and the log "
                      "are self-recorded with the local clock and are not independent access logs; there is no independently "
                      "verified chronology"},
    }


# ------------------------------------------------------------------------------------------------------ zip and self-test
def write_zip(path: Path, items: dict):
    first = [a for a in ("README.md", "FROZEN-INVENTORY.md", "completeness-manifest.json", "SHA256SUMS") if a in items]
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for arc in first + sorted(a for a in items if a not in first):
            zi = zipfile.ZipInfo(arc, date_time=(1980, 1, 1, 0, 0, 0))
            zi.compress_type, zi.create_system, zi.external_attr = zipfile.ZIP_DEFLATED, 3, 0o100644 << 16
            z.writestr(zi, items[arc]["data"], compresslevel=9)


def run_selftest(zip_path: Path, python: str, run_inference: bool = False) -> dict:
    """Extract the archive to a temporary directory and run the replay there (and, when its saved inputs are shipped,
    inference-check/run.py, which needs SciPy as well)."""
    if subprocess.run([python, "-I", "-c", "import numpy"], capture_output=True).returncode:
        return {"status": "skipped", "reason": "numpy is not importable by " + python}
    with tempfile.TemporaryDirectory(prefix="olers-selftest-") as td, tempfile.TemporaryDirectory(prefix="olers-report-") as rd:
        root = Path(td)
        with zipfile.ZipFile(zip_path) as z:
            for n in z.namelist():
                if n.startswith("/") or ".." in Path(n).parts:
                    raise BuildError(f"unsafe name in archive: {n}")
            z.extractall(root)
        rep = Path(rd) / "replay-report.json"
        p = subprocess.run([python, "-I", "replay/olers_replay.py", "--json", str(rep)], cwd=root, capture_output=True, text=True,
                           env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}, timeout=1800)
        out = {"status": "passed" if p.returncode == 0 else "failed", "returncode": p.returncode,
               "stdout_tail": p.stdout.strip().splitlines()[-4:], "stderr_tail": p.stderr.strip().splitlines()[-6:]}
        if rep.is_file():
            r = json.loads(rep.read_text())
            out.update(checks=r["summary"]["checks"], failed=r["summary"]["failed"], numpy=r["environment"]["numpy"],
                       python=r["environment"]["python"])
        script = root / "paper-icccit/revision/inference-check/run.py"
        if run_inference and out["status"] == "passed" and script.is_file():
            if subprocess.run([python, "-I", "-c", "import scipy"], capture_output=True).returncode:
                out["inference_check"] = {"status": "skipped", "reason": "scipy is not importable by " + python}
            else:
                q = subprocess.run([python, "-I", "-B", str(script)], cwd=root, capture_output=True, text=True, timeout=1800)
                m = re.search(r"verification:\s*(\d+)\s*/\s*(\d+)", q.stdout)
                ok = q.returncode == 0 and bool(m) and m.group(1) == m.group(2)
                out["inference_check"] = {"status": "passed" if ok else "failed", "returncode": q.returncode,
                                          "verification": m.group(0) if m else None,
                                          "stdout_tail": q.stdout.strip().splitlines()[-3:],
                                          "stderr_tail": q.stderr.strip().splitlines()[-5:]}
                if not ok:
                    out["status"] = "failed"
        return out


# ------------------------------------------------------------------------------------------------------ public API
def build_evidence_package(out_zip, *, extra_files: dict | None = None, inference_dir="auto", max_bytes: int = DEFAULT_MAX_BYTES,
                           privacy: str = "fail", selftest: bool = True, study_root=None, revision_dir=None,
                           python: str | None = None) -> dict:
    """Build Evidence.zip at out_zip and return a JSON-serialisable report. Raises BuildError on any failure.

    extra_files   {archive name: path}; stored under documents/; .md .txt .json .csv only
    inference_dir "auto" (revision/inference-check if it exists), a path, or None
    privacy       "fail" raises if a document holds personal metadata; "warn" only reports it
    selftest      extract the archive and run replay/olers_replay.py in it (needs numpy for `python`)
    """
    if privacy not in ("fail", "warn"):
        raise BuildError("privacy must be 'fail' or 'warn'")
    study = Path(study_root).resolve() if study_root else HERE.parents[2]
    revision = Path(revision_dir).resolve() if revision_dir else study / "paper-icccit" / "revision"
    if not (study / "experiments").is_dir():
        raise BuildError(f"study root {study} has no experiments/ directory; pass study_root=")
    inference = revision / "inference-check" if inference_dir == "auto" else (Path(inference_dir) if inference_dir else None)
    out_zip = Path(out_zip)
    c = Collector(personal_tokens(study), privacy)
    rows, prov, inference_included, inference_inputs = collect(study, revision, c, inference, dict(extra_files or {}))
    docs = {"README.md": make_readme(rows, inference_included, len(c.redacted), inference_inputs), "FROZEN-INVENTORY.md": inventory_md(rows),
            "completeness-manifest.json": json.dumps(make_manifest(rows, prov, c, inference_included, inference_inputs),
                                                     indent=1, sort_keys=True) + "\n"}
    for arc, text in docs.items():
        if scan(text.encode(), c.tokens, True):
            raise BuildError(f"generated {arc} contains personal strings")
        c.put(arc, text.encode(), "documentation", check="none")
    c.put("SHA256SUMS", "".join(f"{sha256_bytes(it['data'])}  {a}\n" for a, it in sorted(c.items.items())).encode(),
          "documentation", check="none")
    tmp = out_zip.with_name(out_zip.name + ".tmp")
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    try:
        write_zip(tmp, c.items)
        size = tmp.stat().st_size
        if size > max_bytes:
            raise BuildError(f"archive is {size:,} bytes, above the limit of {max_bytes:,}")
        st = run_selftest(tmp, python or sys.executable, inference_inputs > 0) if selftest else {"status": "not run"}
        if st["status"] == "failed":
            raise BuildError("replay self-test failed: " + json.dumps(st, indent=1))
        os.replace(tmp, out_zip)
    finally:
        if tmp.exists():
            tmp.unlink()
    return {"zip": str(out_zip), "zip_bytes": size, "zip_sha256": sha256_file(out_zip), "n_files": len(c.items),
            "frozen_total": len(rows), "frozen_shipped": sum(r["shipped"] for r in rows),
            "frozen_missing": [r["path"] for r in rows if not r["shipped"]],
            "frozen_not_shipped": [{"path": r["path"], "reason": r["reason_not_shipped"]} for r in rows if not r["shipped"]],
            "privacy_hits": c.events,
            "inference_check_included": inference_included, "inference_check_inputs_added": inference_inputs,
            "documents": sorted(a for a in c.items if a.startswith("documents/")),
            "redacted": [r["path"] for r in c.redacted], "privacy_events": c.events, "selftest": st}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Build the OLERS evidence supplement (offline, deterministic).")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--extra", action="append", default=[], metavar="NAME=PATH",
                    help="document to include under documents/ (.md .txt .json .csv only); repeatable")
    ap.add_argument("--no-inference-check", action="store_true")
    ap.add_argument("--max-mb", type=float, default=DEFAULT_MAX_BYTES / 1e6)
    ap.add_argument("--privacy", choices=("fail", "warn"), default="fail")
    ap.add_argument("--no-selftest", action="store_true")
    ap.add_argument("--study", type=Path, help="study root (default: inferred from this file's location)")
    ap.add_argument("--revision", type=Path, help="revision directory (default: <study>/paper-icccit/revision)")
    ap.add_argument("--report", type=Path, help="write the build report JSON here")
    a = ap.parse_args(argv)
    extra = {}
    for e in a.extra:
        if "=" not in e:
            ap.error("--extra needs NAME=PATH")
        k, v = e.split("=", 1)
        extra[k] = Path(v)
    try:
        rep = build_evidence_package(a.out, extra_files=extra, inference_dir=None if a.no_inference_check else "auto",
                                     max_bytes=int(a.max_mb * 1e6), privacy=a.privacy, selftest=not a.no_selftest,
                                     study_root=a.study, revision_dir=a.revision)
    except BuildError as e:
        print("BUILD FAILED:", e, file=sys.stderr)
        return 2
    print(f"wrote {rep['zip']}  {rep['zip_bytes']:,} bytes  sha256 {rep['zip_sha256'][:16]}...  files {rep['n_files']}")
    print(f"frozen entries shipped byte for byte: {rep['frozen_shipped']} of {rep['frozen_total']}")
    for r in rep["frozen_not_shipped"]:
        print(f"  not shipped verbatim: {r['path']}")
    print(f"inference-check included: {rep['inference_check_included']}   documents: {len(rep['documents'])}   "
          f"redacted text files: {len(rep['redacted'])}")
    st = rep["selftest"]
    print(f"self-test: {st['status']}" + (f" ({st.get('checks')} checks, python {st.get('python')}, numpy {st.get('numpy')})"
                                          if st["status"] in ("passed", "failed") else f" {st.get('reason', '')}"))
    if "inference_check" in st:
        ic = st["inference_check"]
        print(f"inference-check/run.py in the extracted archive: {ic['status']} {ic.get('verification') or ic.get('reason', '')}")
    if st["status"] == "skipped":
        print("WARNING: the replay was not run on the built archive", file=sys.stderr)
    if a.report:
        a.report.write_text(json.dumps(rep, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
