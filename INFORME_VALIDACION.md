# Informe de validación — Sam's Game Launcher 0.4.0

## Alcance

Se añadió compatibilidad con instalaciones Overhaul manteniendo el camino Modular de 0.3.1. No se accedió a instalaciones reales ni se modificaron juegos, mods, mundos o partidas. Las pruebas usaron exclusivamente carpetas y ejecutables ficticios en temporales de `tests`.

## Implementado

- La configuración anterior sin `installation_type` se carga como Modular.
- Overhaul muestra «No aplicable» en colecciones, ofrece Abrir AppData/Abrir Juego y mantiene EAC desactivado y bloqueado.
- Overhaul inicia directamente `7DaysToDie.exe` con `-UserDataFolder`, sin crear enlaces ni modificar `Game\Mods`.
- La AppData del Overhaul no puede solaparse con Game/AppData de otras instalaciones.
- El cierre del proceso vuelve a desbloquear los controles de ambos tipos.
- El comportamiento Modular sigue usando el flujo existente de 0.3.1.

## Comprobaciones ejecutadas

- 25 pruebas automatizadas aprobadas.
- `compileall` de aplicación, módulos y pruebas aprobado.
- Pruebas ficticias de configuración antigua/nueva, lanzamiento sin junction, conservación de Game\Mods y AppData\Mods, cambio entre tipos y desbloqueo de controles.
- EXE empaquetado para Windows x64; cabecera PE AMD64 verificada. El EXE se mantuvo abierto durante cinco segundos usando un `LOCALAPPDATA` temporal; no se ejecutó ningún juego.
- ZIP contiene ejecutable, fuente, pruebas y manual; el checksum SHA-256 del archivo lateral coincide con el ZIP.
- El ZIP 0.3.1 se conserva con su checksum original: `00058ad51c9d5aa822d06b0f329a4798c36887b736b1d99968e33d4d8c674553`.

## Pendiente real

No se ejecutó ningún juego real. Por tanto, siguen sin confirmar para Undead Legacy u otros Overhauls el arranque directo del ejecutable, el soporte efectivo de `-UserDataFolder`, la ubicación de saves/logs y qué carpetas de mods carga cada build. EAC está deliberadamente bloqueado para Overhaul.

La prueba manual recomendada está descrita en `MANUAL_ES.md`; debe empezar con AppData temporal y confirmar que `Game\Mods` permanece intacta.
