# ArkivX — "Every file in its place"

A local Windows desktop app that **organizes files by type** and
**cleans up duplicates by content**, with one golden rule: **nothing is
moved or removed without a plan that the user reviews and approves
first**.

100% local: no cloud, no accounts, no internet. Python 3.11+ and the
standard library only. Two optional packages: `sv-ttk` (Windows 11
look) and `send2trash` (real Recycle Bin).

Published on the Microsoft Store by **WC Developer-US**.
Support: info@wcdeveloper-us.com · https://wcdeveloper-us.com/arkivx/

## What it does

1. **Scan** a folder and show an overview: total files, size, and a
   breakdown by category and by extension.
2. **Find duplicates by content** (not by name), in three steps: same
   size → partial hash (first 64 KB) → full SHA-256. In each group it
   suggests which copy to keep (shortest path, then the oldest) and
   calculates the recoverable space.
3. **Organize by type** with a mandatory preview: it builds the plan of
   moves (file → category folder) and only applies it when the user
   confirms. Categories: Documents, Images, Videos, Audio, Installers,
   Archives, Code, Disk Images and Other. It never overwrites: if the
   destination exists, it renames to `name (1).ext`, `name (2).ext`…
4. **Remove duplicates safely**: to the Recycle Bin if `send2trash` is
   installed; otherwise to a quarantine folder at
   `~/.arkivx/cuarentena/<date-time>/` that keeps the folder structure.
5. **History with Undo**: every session is saved in
   `~/.arkivx/historial.json`. Undo reverts organize moves and restores
   duplicates from the quarantine. (Copies sent to the real Recycle Bin
   are noted as not restorable automatically: restore them from the
   Windows Recycle Bin.) If a file cannot be reverted (in use), the
   session stays pending and clicking Undo again retries only the
   missing files. The history is written atomically; if it gets
   corrupted, it is backed up as `historial.danado-<date>.json` instead
   of being lost.
6. **Undo does not trust the history file**: before moving anything back,
   each path is validated: it must stay inside the session folder (no
   `..`, no links or junctions leading out) and the file being moved
   must be in that folder or in an ArkivX quarantine. Anything else is
   skipped and reported as "Skipped for safety".
7. **Safety guard**: ArkivX refuses to work on the root of a drive, your
   user profile (`C:\Users\YourName`) or its parent (`C:\Users`), and
   system folders (Windows, Program Files, ProgramData…) or anything
   inside them. The path is resolved before it is checked, so a shortcut
   or junction pointing at `C:\Windows` is blocked too. A folder of yours
   that is merely named "Recovery" or "Windows" can be used. Files that
   are in use or access-denied are skipped and reported, never forced.
   **External drives**: the root of a non-system drive (`D:\`, a USB
   stick) can be **scanned** and **searched for duplicates** (read only).
   **Organize** and **Remove Duplicates** stay blocked there (drives
   often hold games or installed apps with identical files that must not
   be deleted): choose a subfolder. The root of `C:\` stays blocked for
   everything.
8. **What is never touched** (not counted, moved or removed):
   - symbolic links and junctions;
   - hidden or system files and folders (Windows attribute or a name
     starting with `.`), `desktop.ini`, `Thumbs.db`, Office lock files
     `~$…`;
   - application and dependency folders: `AppData`, `node_modules`,
     `.git`, `.venv`, `venv`, `__pycache__`, `site-packages`…;
   - for duplicates, also: empty files (0 bytes, e.g. `__init__.py`),
     hard links to the same file and cloud-only files (OneDrive), so
     they are not downloaded.
9. **Protected projects**: a folder with `.git`, `package.json`,
   `requirements.txt`, `pyproject.toml`, `solution.xml`,
   `[Content_Types].xml`, `.sln`, `.csproj`, `.pbip`… (and everything
   below it) is treated as a project or package. Copies of projects
   (v1/v2, a Power Platform solution unzipped twice) are intentional:
   their files show as 🔒 *protected* and are **never** removed. If a
   file also has loose copies outside projects, one loose copy is kept
   and only the other loose copies are candidates. Organize also refuses
   if the chosen folder is itself a project. The same applies to
   **Lightroom catalogs** (`.lrcat`, `… Previews.lrdata`) and **Windows
   backups** (`WindowsImageBackup`, `FileHistory`): they are scanned and
   counted, but never organized and no duplicates are removed inside.
10. **Check before removing**: right before each duplicate is sent to the
    Recycle Bin or quarantine, ArkivX checks again (SHA-256) that the
    copy being kept still exists and is identical, and that the
    candidate has not changed. If anything changed since the scan, it is
    skipped.

## Running it on Windows

Requirement: Python 3.11 or later (with Tkinter, included in the
official python.org installer).

Run every command from the **repository root** (the folder that contains
`README.md` and the `arkivx\` subfolder).

### Window (GUI)

```bat
python -m arkivx.app
```

`python arkivx\app.py` also works. Flow: choose the folder → **Scan** →
**Find Duplicates** / **Preview Organization** (review the preview) →
**Remove Duplicates** or **Apply Plan** → **Undo Last Session** if
something is not the way you wanted.

The **Help** menu has the User Guide, Report a Bug (opens an email to
support with the app and Windows versions only; no file names or paths),
Support, Privacy Policy and About.

### Command line (CLI)

```bat
python -m arkivx.cli scan "C:\Users\YourName\Downloads"
python -m arkivx.cli dupes "C:\Users\YourName\Downloads"
python -m arkivx.cli organize "C:\Users\YourName\Downloads" --dry-run
python -m arkivx.cli organize "C:\Users\YourName\Downloads" --apply
python -m arkivx.cli trash-dupes "C:\Users\YourName\Downloads" --apply
python -m arkivx.cli undo
python -m arkivx.cli history
```

Without `--apply`, `organize` and `trash-dupes` are **dry runs**: they
show exactly what would happen and touch nothing. `scan` and `dupes`
accept `--json` for machine-readable output. (`historial` still works as
an alias of `history`.)

### Optional packages

```bat
pip install sv-ttk       :: Windows 11 look (light/dark follows Windows)
pip install send2trash   :: real Recycle Bin for removed duplicates
```

Without `send2trash`, duplicates go to the quarantine
(`%USERPROFILE%\.arkivx\cuarentena\`), which can be undone with one
click. If the scanned folder is on another drive (USB, `D:`), the
quarantine is created on that same drive (`D:\.arkivx-cuarentena\`) so
large files are not copied between drives and `C:` does not fill up.

### Tests

```bat
python -m unittest discover -s tests -v
```

## Building

### Microsoft Store package (MSIX)

```bat
powershell -ExecutionPolicy Bypass -File packaging\build_msix.ps1 -Version 1.0.0.0
```

See [packaging/msix/README.md](packaging/msix/README.md). The Store signs
the package; no certificate is needed.

### Standalone .exe (PyInstaller)

```bat
powershell -ExecutionPolicy Bypass -File packaging\build_exe.ps1
```

The script runs the tests (it does not build if they fail), creates a
clean virtual environment in `build\venv` (so the .exe does not pick up
packages from the global Python, e.g. Anaconda), installs PyInstaller
and produces **`dist\ArkivX.exe`**: a single file, no console, no Python
required (~11 MB).

By default it does **not** include send2trash: removed duplicates go to
the quarantine and Undo can restore them. With `-ConPapelera` they go to
the Windows Recycle Bin, but Undo can no longer restore them.

The standalone .exe is not signed: the first time, Windows SmartScreen
may warn ("More info" → "Run anyway").

## Structure

```
ArkivX/                ← repository root (run commands here)
├── arkivx/
│   ├── __init__.py    ← __version__
│   ├── core.py    ← engine: scan, hashing, duplicates, plan, apply,
│   │                recycle bin/quarantine, history and undo
│   ├── cli.py     ← command line (uses core)
│   └── app.py     ← Tkinter window (uses core; long tasks on a thread)
├── tests/
│   ├── test_core.py       ← engine tests
│   ├── test_seguridad.py  ← tampered-history (Undo) security tests
│   └── test_app.py        ← Help menu and CLI history tests
├── packaging/
│   ├── ArkivX.py      ← entry point for PyInstaller
│   ├── build_exe.ps1  ← builds dist\ArkivX.exe
│   ├── build_msix.ps1 ← builds the Microsoft Store package
│   └── msix/          ← MSIX manifest, Store icons, .ico
├── requirements.txt   ← optional packages only
├── ROADMAP.md
└── README.md
```

User data (outside the project): `%USERPROFILE%\.arkivx\` with
`historial.json` and `cuarentena\`. (Internal file and key names are kept
in Spanish for compatibility with existing histories.)

## Design decisions

- **Organize is not recursive**: only loose files at the top of the
  chosen folder are moved, so structures the user already built are not
  taken apart. (Scanning and finding duplicates are recursive.)
- **Keep = shortest path, then the oldest**: a simple, predictable
  heuristic; the "main" copy is usually the one with the most direct
  path.
- **Quarantine by default, without send2trash**: we prefer our own
  reversible mechanism over the Recycle Bin without Undo.
- **Tkinter instead of PySide6**: nothing to install on Windows; the GUI
  and the CLI share the same engine (`core.py`), so a future interface
  change does not touch the logic.

## Next steps

Detailed short- and long-term plan: [ROADMAP.md](ROADMAP.md).
