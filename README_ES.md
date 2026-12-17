# Sam's Game Launcher

**v0.4.0 — compatibilidad con instalaciones Overhaul.**

Una pantalla selecciona una instalación Modular o Overhaul. Las instalaciones modulares mantienen el funcionamiento de 0.3.1; Overhaul inicia directamente su propio juego, conserva `Game\Mods` y usa su AppData independiente sin crear enlaces temporales.

## Carpeta aprobada

```text
7 Days To Die Sam's Launcher\
  7 Days To Die V2.6\Game\
  7 Days To Die V2.6\AppData\
  7 Days To Die V2.6\Colecciones\
  7 Days To Die V3.4\Game\
  7 Days To Die V3.4\AppData\
  7 Days To Die V3.4\Colecciones\
  7 Days To Die V3.4 Pruebas\Game\
  7 Days To Die V3.4 Pruebas\AppData\
  7 Days To Die V3.4 Pruebas\Colecciones\
  7 Days To Die V3.5\Game\
  7 Days To Die V3.5\AppData\
  7 Days To Die V3.5\Colecciones\
  SamsGameLauncher\
```

Las rutas Modulares que intervienen en junctions requieren discos locales NTFS fijos. Overhaul no crea junctions; configura sus carpetas Game y AppData existentes e independientes. Si una ruta está fuera de la estructura, usa el menú contextual de la versión (`clic derecho` sobre el selector) para configurar las rutas.

## Funciones

- Detecta las instalaciones con una carpeta estándar. Las existentes y las configuraciones sin tipo se consideran Modular.
- Detecta y actualiza las subcarpetas reales de `Colecciones`.
- Recuerda la última colección y el estado de EAC de cada versión.
- Configura el tipo desde el menú contextual del selector de versión y «Configurar rutas».
- Modular: abre AppData y la colección seleccionada; inicia el juego con `-UserDataFolder` y administra la junction temporal de 0.3.1.
- Overhaul: muestra «No aplicable» para colecciones, ofrece Abrir AppData y Abrir Juego, bloquea EAC y no modifica `Game\Mods` ni crea enlaces.
- Cada Overhaul debe usar una AppData que no se solape con el Game o AppData de otras instalaciones.

## Desarrollo

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe main.py
```

## Entrega

Ejecuta `.\BUILD.ps1` desde Windows x64. Genera `releases\SamsGameLauncher-0.4.0-Integral`, `dist\SamsGameLauncher-0.4.0-Integral.zip` y el checksum correspondiente. No sobrescribe entregas anteriores. Las entregas 0.3.1 se conservan.

## Licencia

Pendiente de aprobación por el titular. Esta preparación no concede una licencia de código abierto.
