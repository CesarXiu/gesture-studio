# AGENTS.md — Gesture Studio

## Contexto y alcance

- Leer [README.md](README.md) y [docs/GESTURE_STUDIO_PLAN.md](docs/GESTURE_STUDIO_PLAN.md) antes de implementar cambios. El plan contiene la visión, criterios de aceptación, decisiones abiertas y roadmap.
- El producto objetivo es una aplicación Windows 10/11, local y configurable, con reconocimiento personalizado de gestos y salida mediante cámara virtual hacia OBS.
- La fase 0 está completada. La siguiente fase es el motor modular y la salida de solo contenido. Mantener el flujo Python y OBS verificado mientras se extraen componentes.
- El reconocimiento por ejemplos de una o dos manos, el contenido estático y un único paquete activo definen el alcance del MVP. Las funcionalidades avanzadas pertenecen a fases posteriores.

## Mapa del repositorio

- `gesture_meme.py`: geometría (`classify_hand`, `angle_deg`, `yaw_from_transform_matrix`), flujo óptico (`frame_flow_signal`), reglas (`GestureState`), catálogo (`GESTURE_MEMES`) y ejecución con ventanas OpenCV. Punto de entrada `main()`.
- `obs_overlay.py`: importa el módulo anterior, aplica el renderizado con `overlay_rgba_with_border` y publica fotogramas BGR con pyvirtualcam. Punto de entrada `main()`.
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
- Implementar el modelo `AppSettings`, el servicio de configuración JSON y el acceso a dispositivos y estado de sesión según la sección 4.2 del plan. La consola y la futura UI deben consumir las mismas operaciones y validaciones del motor.
- Conservar el flujo ejecutable del prototipo mientras se extraen los componentes. Evitar cambios ajenos a la fase activa y dependencias innecesarias.
- Asegurar que el motor funcione sin interfaz, con una sola sesión propietaria de la webcam. Usar buffers acotados y separar la frecuencia de detección de la publicación cuando se implemente el motor modular.
- Gestionar explícitamente formato de fotogramas, espejo, resolución, contexto de los dispositivos, desconexiones y cierre. La UI debe acceder al motor mediante sus contratos y conservar la capacidad de apagarlo desde la bandeja.
- Al desarrollar el reconocimiento por ejemplos, versionar las características, utilizar coordenadas relativas y permitir rechazo de poses desconocidas. Validar una y dos manos, lateralidad, similitud y estabilidad temporal con muestras positivas y negativas.
- Al desarrollar paquetes, mantener persistencia local, cambio atómico del paquete activo y una sesión de salida estable. Validar las rutas relativas y el contenido al importar archivos `.gesturepack`.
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
```

Python 3.13.3 es la versión verificada en el entorno local. NumPy 2.5.1 requiere Python 3.12 o posterior. Ejecutar los prototipos secuencialmente para evitar competir por la misma webcam.

- Para comprobar sintaxis de Python sin importar módulos: `python -c "import ast,pathlib; [ast.parse(p.read_text(encoding='utf-8')) for p in pathlib.Path('.').glob('*.py')]"`.
- Para comprobar sintaxis del prototipo web, si se modifica: `Get-Content -Raw app.js | node --input-type=module --check`.
- Incorporar pytest al crear el motor. Probar geometría, reconocimiento con ejemplos no usados durante el registro, rechazo, estabilidad, cambio de paquete y liberación de dispositivos con fuentes/salidas simuladas cuando corresponda.
- Reservar las pruebas de webcam, controlador, OBS, ejecución minimizada y rendimiento en juego para pruebas de integración reales. Diferenciar en los informes los resultados simulados, estáticos y de hardware.

## Flujo de trabajo

- Examinar el estado y las convenciones existentes antes de editar. Mantener cambios pequeños, revisables y acordes con la fase y el alcance solicitado.
- Actualizar el README al variar los comandos o capacidades actuales y el roadmap del plan técnico al completar una fase o tomar una decisión técnica. Registrar resultados y limitaciones reales.
- Verificar `git diff` y las pruebas pertinentes antes de entregar cambios. Informar claramente los puntos que sigan pendientes.
