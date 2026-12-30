# Install and build files

Installer and build scripts live at the repository root; the hash-pinned
dependency manifests live together in [`requirements/`](requirements/).

## Two ways to install the CLI

| Option | Windows | Linux / macOS |
| --- | --- | --- |
| **1. Main installer (recommended)** | Released `Ominis-OSINT-CLI-1.7.3-win64-setup.exe`, or `install.bat` from a checkout | `./install.sh` from a checkout |
| **2. pip** | `python -m pip install ominis-osint-suite` | `python -m pip install ominis-osint-suite` |

After either option, update with `ominis --update` (short: `ominis -up`, or
`ominis update`). InsightHub updates itself from **Help > Check for updates...**.

## Root installer and build files

| File | Purpose |
| --- | --- |
| `install.bat`, `cli_install.ps1`, `cli_uninstall.ps1` | Per-user Windows CLI installer (finds Python 3.11.5+, builds `{app}\venv`, hash-pinned deps, bundled wheel, `ominis.cmd`, user PATH) and uninstall helper. `install.bat --uninstall` removes the install. |
| `install.sh` | Per-user Linux/macOS CLI installer (`~/.local/share/ominis-osint/venv`, `~/.local/bin/ominis` wrapper, `--uninstall`). |
| `setup.iss` | Inno Setup 6 script for `dist\Ominis-OSINT-CLI-1.7.3-win64-setup.exe`. Bundles the wheel from `dist\` and `requirements\requirements.txt`. |
| `workstation.iss` | Inno Setup 6 script for `dist\InsightHub-Workstation-1.3.2-win64-setup.exe` (same AppId as earlier Workstation installs; removes the old build on upgrade). |
| `workstation.spec` | PyInstaller spec that builds the onedir `dist\InsightHub\InsightHub.exe` + `_internal\` folder. |
| `installer.nsi` | Deprecated NSIS stub (kept only to point at the Inno scripts). |

## `requirements/`

All hash-pinned dependency manifests live in `requirements/`:
`requirements.in`, `requirements.txt`, `requirements-test.in`,
`requirements-test.txt`, `requirements-workstation-test.in`,
`requirements-workstation-test.txt`, `requirements-build.in`,
`requirements-build.txt`, `requirements-pip-audit.in`,
`requirements-pip-audit.txt`, `requirements-fuzz.in`, `requirements-fuzz.txt`.
CI, Docker, Renovate, the SBOM tool and `tests/test_packaging.py` read them
from there. Use them from the repository root, for example:

```sh
python -m pip install --require-hashes -r requirements/requirements-test.txt
```

## Build the CLI installer (Windows)

From the repository root, after the wheel exists at
`dist\ominis_osint_suite-1.7.3-py3-none-any.whl`:

```bat
"C:\Program Files (x86)\Inno Setup 6\ISCC.exe" setup.iss
```

The result is `dist\Ominis-OSINT-CLI-1.7.3-win64-setup.exe`. Silent install:

```bat
dist\Ominis-OSINT-CLI-1.7.3-win64-setup.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART
```

## Build the InsightHub desktop app and installer (Windows)

```bat
python -m pip install PyInstaller PySide6
python -m PyInstaller --noconfirm --clean workstation.spec
"C:\Program Files (x86)\Inno Setup 6\ISCC.exe" workstation.iss
```

The results are `dist\InsightHub\InsightHub.exe` (with `dist\InsightHub\_internal\`)
and `dist\InsightHub-Workstation-1.3.2-win64-setup.exe`. The desktop build is
onedir (launcher exe + `_internal\` folder) rather than one-file, avoiding
endpoint false positives on packed single-file executables.
