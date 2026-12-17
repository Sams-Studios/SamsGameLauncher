# SAM'S GAME LAUNCHER

**Version 0.4.0 · Windows x64 · 7 Days to Die**

Independent launcher by SAM'S STUDIOS for managing multiple game installations, mod collections and isolated user data. Not affiliated with The Fun Pimps.

[Documentación en español](README_ES.md) · [Manual de usuario](MANUAL_ES.md) · [Changelog](CHANGELOG.md)

## Features

- Modular installations with selectable mod collections and per-version EAC settings.
- Overhaul installations with independent AppData and no temporary mod junctions; EAC is disabled for this mode.
- Remembers installation and profile settings; provides shortcuts to relevant folders.
- Modular junction paths require fixed local NTFS drives.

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

Pending owner approval. No open-source license has been granted by this preparation.
