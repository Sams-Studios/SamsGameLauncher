# Changelog

## 0.4.0 — Compatibilidad con Overhauls

- Añadido el tipo de instalación Overhaul desde la configuración de rutas; las instalaciones y configuraciones anteriores siguen siendo Modulares.
- La interfaz muestra «No aplicable» para colecciones, «Abrir Juego» y AppData; EAC queda desactivado y bloqueado.
- Overhaul inicia directamente `7DaysToDie.exe` con su AppData independiente, sin crear enlaces ni tocar `Game\Mods`.
- Añadidas pruebas con instalaciones ficticias para configuración, cambios de interfaz y preservación de `Game\Mods`.

## 0.3.1 — Corrección de controles tras cerrar el juego

- Al terminar el proceso del juego, se desbloquean de nuevo todos los controles.
- La actualización periódica de colecciones conserva los controles bloqueados mientras el juego está activo.

## 0.3.0 — Diseño definitivo

- Interfaz única con selector de versión, selector dinámico de colecciones, Abrir AppData, Abrir Mods, Easy Anti-Cheat y JUGAR.
- Descubrimiento automático de versiones y subcarpetas de Colecciones.
- Configuración manual alternativa mediante rutas externas.
- Persistencia de última colección y EAC por versión.
- Lanzamiento con AppData independiente y `-UserDataFolder`.
- Soporte de `7DaysToDie.exe` y `7DaysToDie_EAC.exe`.
- Junction temporal por colección y ausencia de junction en Vanilla vacío.
- Actualización dinámica de colecciones sin reiniciar.
- Conservadas las entregas 0.1.0 y 0.2.0.

## 0.2.0

- Motor experimental de lanzamiento y recuperación.

## 0.1.0

- Primera entrega integral; conservada sin modificaciones.
