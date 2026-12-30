# Install and build files

Everything needed to install, package or update Ominis-OSINT lives in this
folder so the repository root stays focused on source and docs.

## Two ways to install the CLI

| Option | Windows | Linux / macOS |
| --- | --- | --- |
| **1. Main installer (recommended)** | Released `Ominis-OSINT-CLI-1.7.2-win64-setup.exe`, or `install\install.bat` from a checkout | `./install/install.sh` from a checkout |
| **2. pip** | `python -m pip install ominis-osint-suite` | `python -m pip install ominis-osint-suite` |

After either option, update with `ominis --update` (short: `ominis -up`, or
`ominis update`). InsightHub updates itself from **Help > Check for updates...**.

## What is in this folder

| File | Purpose |
| --- | --- |
| `install.bat`, `cli_install.ps1`, `cli_uninstall.ps1` | Per-user Windows CLI installer (finds Python 3.11.5+, builds `{app}\venv`, hash-pinned deps, bundled wheel, `ominis.cmd`, user PATH) and uninstall helper. `install\install.bat --uninstall` removes the install. |
| `install.sh` | Per-user Linux/macOS CLI installer (`~/.local/share/ominis-osint/venv`, `~/.local/bin/ominis` wrapper, `--uninstall`). |
| `setup.iss` | Inno Setup 6 script for `dist\Ominis-OSINT-CLI-1.7.2-win64-setup.exe`. Bundles the wheel from `dist\` and `requirements.txt`. |
| `workstation.iss` | Inno Setup 6 script for `dist\InsightHub-Workstation-1.3.1-win64-setup.exe` (same AppId as earlier Workstation installs; removes the old build on upgrade). |
| `workstation.spec` | PyInstaller spec that builds `dist\InsightHub.exe`. |
| `installer.nsi` | Deprecated NSIS stub (kept only to point at the Inno scripts). |
| `requirements*.in`, `requirements*.txt` | Hash-pinned runtime, test, build, audit and fuzz dependency manifests. |

## Build the CLI installer (Windows)

From the repository root, after the wheel exists at
`dist\ominis_osint_suite-1.7.2-py3-none-any.whl`:

```bat
"C:\Program Files (x86)\Inno Setup 6\ISCC.exe" install\setup.iss
```

The result is `dist\Ominis-OSINT-CLI-1.7.2-win64-setup.exe`. Silent install:

```bat
dist\Ominis-OSINT-CLI-1.7.2-win64-setup.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART
```

## Build the InsightHub desktop app and installer (Windows)

```bat
python -m pip install PyInstaller PySide6
python -m PyInstaller --noconfirm --clean install\workstation.spec
"C:\Program Files (x86)\Inno Setup 6\ISCC.exe" install\workstation.iss
```

The results are `dist\InsightHub\InsightHub.exe` (with `dist\InsightHub\_internal\`)
and `dist\InsightHub-1.3.1-win64-setup.exe`. The desktop build is onedir
(launcher exe + `_internal\` folder) rather than one-file, avoiding endpoint
false positives on packed single-file executables.

## Dependency manifests

The files were moved here unchanged from the repository root. CI, Docker,
Renovate (its regex matches nested folders), the SBOM tool and
`tests/test_packaging.py` read them from `install/`. Use them from the
repository root, for example:

```sh
python -m pip install --require-hashes -r install/requirements-test.txt
```
