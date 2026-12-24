# AGENTS.md — Gesture Studio

## Contexto y alcance

- Leer [README.md](README.md) y [docs/GESTURE_STUDIO_PLAN.md](docs/GESTURE_STUDIO_PLAN.md) antes de implementar cambios. El plan contiene la visión, criterios de aceptación, decisiones abiertas y roadmap.
- El producto objetivo es una aplicación Windows 10/11, local y configurable, con reconocimiento personalizado de gestos y salida mediante cámara virtual hacia OBS.
- Las fases 0 y 1 están completadas; la 2 (perfiles y gestos por ejemplos) y la 4 (aplicación de escritorio PySide6 + QML) están implementadas y pendientes de la prueba del usuario. De la fase 3 están implementados los paquetes `.gesturepack` (exportar/importar y tienda en GitHub, pendientes de prueba con red real); las migraciones siguen aplazadas. Mantener operativos `studio_app.py`, `studio.py` y los prototipos. Mantener operativos `studio.py` y los prototipos Python con OBS.
- El reconocimiento por ejemplos de una o dos manos, el contenido estático y un único perfil activo definen el alcance del MVP. Los gestos y las imágenes son globales; un perfil asigna como máximo una imagen por gesto y una imagen puede repetirse entre gestos y perfiles. Las funcionalidades avanzadas pertenecen a fases posteriores.

## Mapa del repositorio

- `src/gesture_studio/`: motor modular. `settings` (`AppSettings`, `SettingsService`), `capture` (`open_camera`, `probe_devices`, `CameraWorker`), `tracking` (`MediaPipeTracker`), `rules` (geometría, flujo óptico y `GestureState`), `recognition` (`Recognizer`, `GestureStabilizer`), `catalog` (gestos, imágenes y perfil iniciales; `GESTURE_MEMES` de los prototipos), `library` (`Library`, `LibraryService`, `ResolvedProfile`, `Sample`; `library.json` + `media/`), `features` (vector versionado, `observe`, `hand_vector`, `pair_vector`), `examples` (`ExampleClassifier`, `Match`), `registration` (`SampleRecorder`, reutilizable por la UI), `packs` (`.gesturepack`: `export_profile`, `inspect_pack`, `import_pack` validado, `build_store`), `packsource` (fuentes de paquetes: GitHub, `index.json`, enlaces; descargas HTTPS verificadas), `live` (ventanas de consola `gestures record/test`), `rendering` (`ContentCache`, `Renderer`, `overlay_rgba_with_border`), `output` (`VideoOutput`, `VirtualCamOutput`, `PreviewWindowOutput`), `engine` (`Engine`, `EngineStatus`) y `cli`.
- `src/gesture_studio/ui/`: aplicación de escritorio en PySide6 + QML. `app` (arranque, instancia única, registro, `--dev` con recarga de QML y reinicio ante cambios `.py`), `controller` (`EngineController`, único dueño del `Engine`), `backend` (`Backend`, objeto `backend` de QML: estado, biblioteca, ajustes y acciones como slots; las validaciones siguen en el motor), `session` (`CaptureSession`: captura guiada y prueba en vivo), `store` (`Store`, objeto `backend.store`: tienda de paquetes, importar y exportar), `providers` (imágenes `image://frames|media|probe`), `tray` (bandeja), `about` (textos de «Acerca de»), `common` (colores de marca, conversiones, icono, `run_async`), `autostart` y `qml/` (`Main.qml`, `Theme.qml` singleton con la paleta del logo, páginas `*Page.qml`, diálogos y componentes; todos registrados en `qml/qmldir`).
- `studio_app.py`: lanzador de la aplicación de escritorio. `studio.py`: lanzador de la consola del motor (ambos añaden `src` a `sys.path`).
- `packaging/`: `gesture_studio.spec` (PyInstaller, carpeta `dist\GestureStudio\`) e `installer.iss` (Inno Setup, `dist\GestureStudio-<versión>-setup.exe`); `tools/build_release.ps1` ejecuta ambos. `paths.FROZEN` distingue la app empaquetada. `build/` y `dist/` no se versionan.
- `assets/`: logo de la aplicación. `logo.png` (1024 px, fondo transparente) es la fuente: la UI lo carga para la ventana y la bandeja (con punto de estado) y `tools/export_icon.py` genera `gesture-studio.ico` y los PNG de 16 a 512 px. Regenerarlos si cambia el logo.
- `gesture_meme.py`: prototipo con ventanas OpenCV; importa reglas y catálogo del paquete. Punto de entrada `main()`.
- `obs_overlay.py`: prototipo que publica webcam + meme con pyvirtualcam; importa `gesture_meme` y el renderizado del paquete. Punto de entrada `main()`.
- `models/`: modelos `.task` de MediaPipe. `memes/`: catálogo multimedia heredado; algunos nombres contienen espacios finales antes de la extensión.
- `app.js` / `index.html`: prototipo web separado basado en MediaPipe servido por CDN.
- `androidVersion/`: implementación Kotlin con `MainActivity`, `MediaPipeAnalyzer`, `GestureState`, `MemeRenderer`, `MemeCatalog` y `ProcessedFrameSink`. Su historial se documenta en `androidVersion/DEVELOPMENT_LOG.md`.
- `requirements.txt`: versiones verificadas con Python 3.13.3 en Windows. Los lanzadores `.command` corresponden a macOS.

## Resultados de la fase 0

1. Revisión de procedencia, licencia y permisos aplazada por decisión del usuario en la fase 0.
2. Entorno `.venv` validado con Python 3.13.3 en Windows. Conservar una sola distribución de OpenCV. Continuar con la prueba física de los dispositivos.
3. `gesture_meme.py`: webcam física y detección confirmadas por el usuario con `--camera 1` en el equipo de prueba.
4. `obs_overlay.py`: recepción de la cámara virtual en OBS confirmada por el usuario, con la fuente `OBS Virtual Camera` a 1280 × 720 y 30 FPS. Queda pendiente verificar otros controladores y los escenarios de cierre prolongado.
5. Medición inicial de rendimiento omitida por decisión del usuario.

El criterio funcional de salida de la fase 0 está cumplido con el flujo webcam → reconocimiento → cámara virtual → OBS verificado por el usuario. Continuar con la fase 1 según el plan técnico.

## Arquitectura y criterios de implementación

- Separar captura, seguimiento, reconocimiento, estado temporal, renderizado, salida virtual, persistencia y UI mediante contratos claros. La estructura `src/gesture_studio/` es una propuesta para introducir gradualmente al extraer el motor.
- `AppSettings`, el servicio de configuración JSON y las operaciones del motor (sección 4.2 del plan) están en `src/gesture_studio/`. La consola y la futura UI deben consumir las mismas operaciones y validaciones; no duplicar reglas de validación en la UI.
- Conservar el flujo ejecutable del prototipo mientras se extraen los componentes. Evitar cambios ajenos a la fase activa y dependencias innecesarias.
- Asegurar que el motor funcione sin interfaz, con una sola sesión propietaria de la webcam. Usar buffers acotados y separar la frecuencia de detección de la publicación cuando se implemente el motor modular.
- Gestionar explícitamente formato de fotogramas, espejo, resolución, contexto de los dispositivos, desconexiones y cierre. La UI debe acceder al motor mediante sus contratos y conservar la capacidad de apagarlo desde la bandeja.
- Al desarrollar el reconocimiento por ejemplos, versionar las características, utilizar coordenadas relativas y permitir rechazo de poses desconocidas. Validar una y dos manos, lateralidad, similitud y estabilidad temporal con muestras positivas y negativas.
- Al ampliar perfiles, mantener persistencia local, cambio atómico del perfil activo y una sesión de salida estable. Los gestos nuevos por ejemplos se añaden al mismo catálogo con otro tipo de detector. Validar las rutas relativas y el contenido al importar archivos `.gesturepack`.
- Preservar la privacidad. Procesar localmente la webcam, guardar características derivadas de landmarks por defecto y evitar incorporar rutas locales o configuración privada en los paquetes exportados.
- Windows y OBS son el objetivo inicial. Tratar las versiones web, Android y macOS como referencias independientes salvo que una tarea abarque explícitamente esas plataformas. No incorporar archivos de compilación, entornos virtuales ni configuraciones de equipo nuevos al control de versiones.

## Comandos y validación

Desde la raíz, usando PowerShell:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe gesture_meme.py
.\.venv\Scripts\python.exe obs_overlay.py
.\.venv\Scripts\pythonw.exe studio_app.py
.\.venv\Scripts\python.exe studio_app.py --dev
.\.venv\Scripts\python.exe studio.py devices
.\.venv\Scripts\python.exe studio.py run --camera 1
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\tools\build_release.ps1
```

Python 3.13.3 es la versión verificada en el entorno local. NumPy 2.5.1 requiere Python 3.12 o posterior. Ejecutar los prototipos secuencialmente para evitar competir por la misma webcam.

- Para comprobar sintaxis de Python sin importar módulos: `python -c "import ast,pathlib; [ast.parse(p.read_text(encoding='utf-8')) for p in pathlib.Path('.').glob('*.py')] + [ast.parse(p.read_text(encoding='utf-8')) for p in pathlib.Path('src').rglob('*.py')]"`.
- Para comprobar sintaxis del prototipo web, si se modifica: `Get-Content -Raw app.js | node --input-type=module --check`.
- Las pruebas pytest del motor se aplazaron por decisión del usuario en la fase 1; incorporarlas cuando se solicite. Probar geometría, reconocimiento con ejemplos no usados durante el registro, rechazo, estabilidad, cambio de paquete y liberación de dispositivos con fuentes/salidas simuladas cuando corresponda.
- Reservar las pruebas de webcam, controlador, OBS, ejecución minimizada y rendimiento en juego para pruebas de integración reales. Diferenciar en los informes los resultados simulados, estáticos y de hardware.

## Flujo de trabajo

- Examinar el estado y las convenciones existentes antes de editar. Mantener cambios pequeños, revisables y acordes con la fase y el alcance solicitado.
- Actualizar el README al variar los comandos o capacidades actuales y el roadmap del plan técnico al completar una fase o tomar una decisión técnica. Registrar resultados y limitaciones reales.
- Verificar `git diff` y las pruebas pertinentes antes de entregar cambios. Informar claramente los puntos que sigan pendientes.
