# SAM'S GAME LAUNCHER

**Version 0.4.0 · Windows x64 · 7 Days to Die**

Independent launcher by SAM'S STUDIOS for managing multiple game installations, mod collections and isolated user data. Not affiliated with The Fun Pimps.

[Documentación en español](README_ES.md) · [Manual de usuario](MANUAL_ES.md) · [Changelog](CHANGELOG.md)

## Features

- Modular installations with selectable mod collections and per-version EAC settings.
- Overhaul installations with independent AppData and no temporary mod junctions; EAC is disabled for this mode.
- Remembers installation and profile settings; provides shortcuts to relevant folders.
- Modular junction paths require fixed local NTFS drives.

## Getting Started

1. Install or extract SAM'S GAME LAUNCHER on Windows x64.
2. Configure the path to your existing 7 Days to Die installation.
3. Select the appropriate installation mode:
   - **Modular:** For installations using selectable mod collections.
   - **Overhaul:** For standalone total conversion installations.
4. Configure the corresponding AppData directory.
5. Review the selected game version and launch settings before starting the game.

## Safety Recommendations

- Back up existing save games and configuration files.
- Keep different game versions in separate installation directories.
- Use isolated AppData directories to avoid version conflicts.
- Close the game before switching installations or mod profiles.
- Do not use modular mode for standalone overhaul installations.

## Reporting Issues

Community feedback is welcome. When reporting an issue, please include:

- Launcher version.
- Game version.
- Installation mode (Modular or Overhaul).
- Steps to reproduce the issue.
- Expected and actual behavior.
- Relevant logs, with personal information removed.

## Project Goals

- Reliable management of multiple game installations.
- Improved compatibility between game versions and mod collections.
- Safe handling of user data and configuration files.
- Comprehensive English and Spanish documentation.
- Performance-focused development and maintainability.
- Free and open-source community tools.

## Development
Requires Windows x64 and Python 3.12. From PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe main.py
```

To package the application, activate the virtual environment and run `BUILD.ps1`. See the Spanish documentation for configuration and safety precautions. The game and third-party mods are not included.

## Validation

The original release report records 25 passing automated tests using simulated installations. Real game compatibility was not established by that report. See [validation report](INFORME_VALIDACION.md). This repository preparation has not been tested on Windows.

## License

Licensed under the MIT License. See the LICENSE file for details.

