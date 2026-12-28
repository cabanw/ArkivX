# ArkivX — Improvement Plan

Status as of 2026-12-27: **v1.0.0, first Microsoft Store release**
(English only). Scan, duplicates by content, organize by type with a
preview, quarantine + Undo (with tampered-history protection, #24),
protection of system/projects/backups/external drives, Tkinter GUI with
the optional Windows 11 theme (`sv-ttk`), Help menu (User Guide, Report a
Bug, Support, Privacy, About), CLI, MSIX package for the Store
(`packaging\build_msix.ps1`) and a standalone `.exe`
(`packaging\build_exe.ps1`). 49 tests (engine, Undo security, Help menu
and CLI history).

The principle that never changes: **never lose a file**. Every new
feature that moves or removes files must have a preview, Undo and a test
that proves it does not touch anything protected.

---

## v1.x — after the Store launch

| # | Task | Why |
|---|------|-----|
| L1 | **Spanish (and more languages)**: move UI strings to a language module; follow the Windows display language, with a selector in Settings. Store listing per language | v1.0 is English only |
| L2 | **Protect Power BI folders**: treat folders with `.pbix`/`.pbit` and their data files as protected, or at least warn before organizing them | Moving CSVs breaks report data sources |
| L3 | Final icon and Store artwork (current "AX" icons are placeholders) | Branding |
| L4 | In-app Store purchase ("Pro" add-on) if the paid-app model needs a free tier | Monetization |
| L5 | Translate code comments and docstrings to English (identifiers stay) | Documentation in English |

## Short term — v1.1 "Reliable" (2–4 weeks)

Goal: users can run it without help.

### P0 — Validate what exists
| # | Task | Done when… |
|---|------|------------|
| 1 | Manual GUI tests with a written checklist (`docs/manual-tests.md`): project with `.git`/`package.json`, `node_modules`, Undo/History, real external drive (scan yes; organize/remove blocked) | Checklist completed and signed with a date on the `main` build |
| 2 | Confirm the restore of the 21 files from Nov 6 | All 21 back in their original path, or explained why not |
| 3 | **CI on GitHub Actions** (Windows): `unittest` on every PR + MSIX/`.exe` build as an artifact | A PR cannot be merged with failing tests |

### P1 — Safety and operation gaps
| # | Task | Why |
|---|------|-----|
| 4 | **Quarantine cleanup**: show its size in the GUI and a "Empty sessions older than N days" button (with confirmation; marks those sessions as not restorable) | Today `~/.arkivx/cuarentena` grows without limit |
| 5 | **Cancel** long operations (scan/hash) | On a large external drive the only way out today is closing the window |
| 6 | **Progress bar** (files processed / estimated total) | Scanning `D:\` can take minutes with no sign of life |
| 7 | Rotating **error log** in `~/.arkivx/arkivx.log` | To diagnose failures in the packaged app (no console) |
| 8 | Visible version: `__version__` in About (done), `--version` in the CLI and `.exe` metadata | Know which build each user has |

### P2 — Quality
| # | Task |
|---|------|
| 9 | CLI tests (exit codes, `trash-dupes` at a drive root) and GUI smoke tests (logic separated from Tkinter) |
| 10 | Performance test with 100,000 synthetic files; set a maximum acceptable time |
| 11 | Own icon for the app and the window (placeholder icons ship in v1.0) |

### P1 — Code standards (review against general standards)

Baseline measured on 2026-11-10: **ruff** 6–8 minor warnings (`SIM105`,
`SIM112`, `SIM117`, `BLE001` overly broad except…), **4 of 5 files** not
in standard format. Reference standards: PEP 8 (style), PEP 257
(docstrings), PEP 484 (types).

| # | Task | Done when… |
|---|------|------------|
| 12 | `pyproject.toml` with **ruff** config (rules `E,F,W,B,UP,SIM,I,N,BLE`) and `ruff format`; apply formatting in a **format-only** PR (no logic changes, easy to review) | `ruff check` and `ruff format --check` clean |
| 13 | Fix the real warnings (mainly overly broad `except Exception`: catch the specific error or justify it with a comment) | 0 unjustified warnings |
| 14 | Types on the public functions of `core.py` + **mypy** in basic mode | `mypy arkivx` with no errors |
| 15 | **CI blocks** the PR if lint, format or types fail | Required `lint` job on `main` |
| 16 | Manual code review per module with a checklist (`docs/code-review.md`): names, long functions (>60 lines) to split, duplication, error handling, user messages, docstrings. Start with `core.py` | Checklist applied to `core.py`, `cli.py`, `app.py`; findings filed as issues |
| 17 | Measured test coverage (`coverage`) published in CI; initial target ≥ 80% on `core.py` | Report on every PR |

### P1 — Security tests

Baseline measured on 2026-11-10: **bandit** 0 findings in 1,379 lines;
zero runtime dependencies (stdlib only; `sv-ttk` and `send2trash` are
optional). ArkivX's real risk is not the network but **moving or removing
the wrong file**, so the tests focus on that.

**Automated analysis (in CI):**
| # | Task |
|---|------|
| 18 | **bandit** (Python SAST) in CI; fails on medium or high severity |
| 19 | GitHub **CodeQL** (semantic analysis) weekly and on every PR |
| 20 | **pip-audit** of the build dependencies (PyInstaller, sv-ttk) and **Dependabot** for pip and GitHub Actions |
| 21 | Pin GitHub Actions by **SHA** instead of tag (a moved tag cannot change what runs) |
| 22 | Secret scanning (**gitleaks** or GitHub's) on every push |

**Attack/abuse tests (in `tests/test_seguridad.py`):**
| # | Case | Expected |
|---|------|----------|
| 23 | **Race (TOCTOU)**: between scan and removal, the candidate is replaced by a link/junction to `C:\Windows` or another file | The link is not followed; the file is skipped and reported |
| 24 | ✅ **Tampered `historial.json`**: paths pointing to `C:\Windows`, `..\..\`, another drive or the user profile | Done in v1.0: Undo validates every path (inside the original folder or the quarantine) and rejects the rest; 8 tests |
| 25 | Hostile names: paths > 260 characters, Unicode/emoji, reserved names (`CON`, `NUL`), trailing spaces/dots | Does not crash or write outside the folder |
| 26 | Nested and looping junctions and symbolic links | Not traversed; no infinite loops |
| 27 | File in use or access denied while moving/removing | Skipped and reported; the history stays consistent |
| 28 | **Property-based tests** (`hypothesis`): random folder trees → *organize + undo* leaves everything identical (same paths and SHA-256) | 0 differences across thousands of cases |

**Manual review:**
| # | Task |
|---|------|
| 29 | One-page threat model (`docs/security.md`): what ArkivX protects, what it does not (local malware with user permissions), assumptions |
| 30 | Targeted security review of the destructive paths: `eliminar_duplicados`, `aplicar_plan`, `deshacer`, `_validar_carpeta` |
| 31 | Permissions on `~/.arkivx` (history and quarantine for the user only) |

---

## Long term — v1.2 → v2.0 (1–6 months)

### "Control" — the user decides
- **Choose which copy to keep** and which duplicates to remove (a
  checkbox per file in the GUI). Today the heuristic decides alone.
- **User-configurable protected folders** (`~/.arkivx/config.json` +
  settings screen); include game libraries (Steam, Epic, Xbox) as a
  default suggestion.
- Organize **by date** (year/month) as well as by type.
- Custom rules by keyword or extension → folder.

### "Fast" — large drives
- Hash cache (path + size + modified date → SHA-256) in SQLite: the
  second scan of the same drive is almost instant.
- Parallel hashing (threads) with a limit so USB drives are not
  saturated.
- History in SQLite with a limit/rotation (today `historial.json` grows
  forever).

### "Assistant" — suggestions
- Huge files, files not opened for more than a year, empty folders.
- Near-identical photos (perceptual hash) as a *suggestion*, never
  automatic removal.
- Scheduled cleanup with a reminder (e.g. review Downloads every week)
  via Windows Task Scheduler; never removes anything without
  confirmation.

### v2.0 "Product"
- **Continuous security**: full audit before every major version (manual
  review + `/security-review`), SBOM published with every release,
  SHA-256 checksums of the binaries, `SECURITY.md` explaining how to
  report vulnerabilities.
- **Continuous standards**: mandatory code review on every PR against
  `docs/code-review.md`; cyclomatic complexity watched (ruff `C90`) and
  coverage ≥ 90% on `core.py`.
- Redesigned GUI if Tkinter becomes a limit (PySide6 / WinUI / local
  web); the `core.py` engine does not change thanks to the current
  separation.
- Short user manual with screenshots.
- Evaluate macOS/Linux support (the engine already has non-Windows
  branches).

---

## Risks to watch
- **Data loss from a new rule**: every new exclusion/protection ships
  with a regression test (like `TestDiscoExterno`).
- **OneDrive / cloud-only files**: never force downloads in any new
  feature (cache, suggestions, similar photos).
- **Performance on slow USB drives**: measure before parallelizing.
- **Merge without review**: keep PR + green CI as the only way into
  `main`.
- **Language change**: v1.0 creates English category folders
  (`Documents`, `Images`…); sessions created earlier with Spanish
  folders can still be undone because the history stores full paths.
