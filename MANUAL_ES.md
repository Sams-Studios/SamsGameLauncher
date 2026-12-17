# Manual de uso — Sam's Game Launcher 0.4.0

## Preparación que debes realizar

Crea personalmente la estructura que corresponda bajo `7 Days To Die Sam's Launcher`. Las instalaciones existentes y las configuraciones anteriores se tratan como **MODULAR**.

Para una instalación Modular, prepara:

```text
<nombre de la versión>\
  Game\
  AppData\
  Colecciones\
```

Dentro de `Colecciones`, crea una subcarpeta por cada colección. Los nombres son libres. Una colección llamada `Vanilla` debe estar completamente vacía.

- `Game\` debe contener `7DaysToDie.exe`.
- Si EAC está activado, `Game\` también debe contener `7DaysToDie_EAC.exe`.
- `AppData\` debe ser una carpeta independiente para esa versión.
- `Colecciones\ColecciónElegida\` puede estar en cualquier unidad local NTFS fija.
- No uses la aplicación para mover, borrar, renombrar ni copiar el contenido.

Para un Overhaul, configura las rutas de Game y AppData; Colecciones no es necesaria. `Game` debe contener el Overhaul completo y su `7DaysToDie.exe`. Asigna una AppData propia que no se solape con el Game o AppData de otra instalación. El lanzador no inspecciona ni cambia el contenido de `Game\Mods`.

## Pantalla principal

La pantalla tiene únicamente:

1. Selector de versión del juego.
2. Selector de colecciones disponibles (en Overhaul muestra «No aplicable»).
3. Abrir AppData.
4. Abrir Mods (Modular) o Abrir Juego (Overhaul).
5. Easy Anti-Cheat.
6. JUGAR.

Al elegir una versión se muestran únicamente las subcarpetas existentes en su carpeta `Colecciones`. La lista se vuelve a consultar al cambiar el foco y cada 1,5 segundos, así que los cambios manuales aparecen sin reiniciar.

La última colección seleccionada se recuerda por versión. AppData se comparte entre todas las colecciones de una misma versión.

## Elegir tipo de instalación

Haz clic derecho sobre el selector de versión y elige `Configurar rutas…`. En el campo `Tipo de instalación`, selecciona `MODULAR` o `OVERHAUL` y guarda. Al cambiar de versión la interfaz se adapta automáticamente. Todas las instalaciones descubiertas y los archivos de configuración anteriores siguen siendo `MODULAR` hasta que cambies el tipo manualmente.

En Overhaul, el selector de colecciones queda deshabilitado, EAC aparece desactivado y bloqueado, y el botón de carpetas abre el juego. Cambiar a Modular restaura el selector de colecciones, `Abrir Mods` y EAC.

## Rutas alternativas

Si Game, AppData o Colecciones están en otra ubicación, haz clic derecho sobre el selector de versión y selecciona `Configurar rutas`. En Modular, configura las tres carpetas; en Overhaul, Game y AppData son necesarias y Colecciones no aplica. Si ninguna versión puede detectarse automáticamente, el mismo menú permite introducir una versión y sus rutas.

No se crean carpetas ni se reorganizan archivos al guardar rutas.

## Apertura de carpetas

- Abrir AppData abre la carpeta de datos de la versión seleccionada.
- En Modular, Abrir Mods abre la colección seleccionada.
- En Overhaul, Abrir Juego abre la carpeta Game.

## Lanzamiento

Al pulsar JUGAR en Modular, el lanzador:

1. Valida Game, AppData y colección.
2. Bloquea el inicio si `Game\Mods` contiene elementos o `AppData\Mods` ya existe.
3. Valida que una colección llamada Vanilla esté vacía.
4. Para una colección normal crea temporalmente `AppData\Mods` como junction a la colección, sin copiar ni mover nada.
5. Para Vanilla no crea junction.
6. Inicia el EXE elegido con `-UserDataFolder=<AppData>`.
7. Retira únicamente la junction creada si el proceso termina y destino e identidad siguen coincidiendo.

El cierre de la aplicación mientras el juego está activo conserva la protección y la recuperación de la junction.

En Overhaul, JUGAR inicia directamente `Game\7DaysToDie.exe` con `-UserDataFolder=<AppData>`. No requiere una colección, no crea `AppData\Mods` como enlace y no crea, mueve, renombra ni elimina archivos de `Game\Mods`. Si la AppData del Overhaul coincide o se solapa con el Game/AppData de otra instalación, el inicio se bloquea.

## Easy Anti-Cheat

Al desactivar EAC se inicia `7DaysToDie.exe`. Al activarlo se inicia `7DaysToDie_EAC.exe`; si no existe el archivo, JUGAR se bloquea. Esta versión no modifica Steam, DRM, licencias ni registros del sistema.

En Overhaul EAC siempre permanece desactivado y bloqueado.

## Compatibilidad real pendiente

Las pruebas automatizadas usan instalaciones ficticias. No se ha ejecutado ningún juego real ni se ha confirmado que una build concreta de 7 Days to Die o un Overhaul interprete exactamente `-UserDataFolder`, cargue sus mods desde Game\Mods o arranque correctamente de forma directa. EAC tampoco se valida para Overhauls, donde está bloqueado. El lanzador no afirma compatibilidad real hasta una prueba manual controlada.

Prueba manual recomendada:

1. Usa una AppData completamente nueva y una colección vacía o temporal.
2. Para Modular, comprueba personalmente que `Game\Mods` esté vacío. Para Overhaul, conserva y revisa sus archivos tal como están.
3. Ejecuta una versión real una sola vez.
4. Cierra el juego; para Modular verifica que la colección original no cambió y que la junction temporal de AppData desapareció. Para Overhaul confirma que `Game\Mods` no cambió.
5. Revisa donde quedaron logs y partidas antes de usar datos importantes.

## Recuperación

Si el proceso del lanzador termina inesperadamente, al reiniciar analiza el diario. Solo retira una junction confirmada con destino e identidad coincidentes. Ante una ruta nueva, un destino distinto o identidad desconocida, no elimina nada y solicita revisión manual.

Para Overhaul el diario solo registra la espera del proceso: el lanzador no elimina ni recupera enlaces o archivos del juego.
