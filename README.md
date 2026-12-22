# Gesture Studio

Aplicación de escritorio en desarrollo para Windows 10/11. Su objetivo es permitir que una persona registre sus propios gestos mediante una webcam, los asocie a contenido multimedia y publique el resultado como cámara virtual para OBS, incluso con la interfaz minimizada.

**Estado actual:** fase 0 completada. La detección y la salida a OBS funcionan en Windows de acuerdo con la prueba del usuario. La medición inicial de rendimiento se omitió por decisión del usuario. La siguiente fase es desarrollar el motor modular y la salida de solo contenido.

- [Plan técnico y roadmap](docs/GESTURE_STUDIO_PLAN.md)
- [Instrucciones de desarrollo para agentes](AGENTS.md)

## Qué queremos construir

El MVP permitirá:

- Elegir una webcam e iniciar o detener el reconocimiento.
- Registrar nuevos gestos estáticos de una o dos manos capturando ejemplos.
- Asociar imágenes PNG, JPG o WebP a los gestos y configurar una imagen neutral.
- Organizar los gestos en paquetes locales, importarlos, exportarlos y cambiar el paquete activo durante una sesión.
- Publicar el contenido seleccionado mediante una cámara virtual, con una salida independiente de la vista previa de la webcam.
- Mantener el motor activo desde la bandeja del sistema y funcionar localmente sin cuentas ni servicios de IA externos.

La reproducción de GIF y videos, los gestos dinámicos y el registro de expresiones faciales se contemplan como evoluciones posteriores.

## Estado del código existente

| Archivo o directorio | Función actual |
| --- | --- |
| `gesture_meme.py` | Prototipo Python. Captura webcam, extrae landmarks, aplica reglas y abre ventanas Camera y Meme con diagnóstico. |
| `obs_overlay.py` | Prototipo de publicación mediante pyvirtualcam. Reutiliza `gesture_meme.py` y superpone el meme a la webcam. |
| `models/` | Modelos locales MediaPipe de manos y rostro (`.task`). |
| `memes/` | Imágenes y un video MOV usados por las reglas existentes. |
| `requirements.txt` | Dependencias Python fijadas y verificadas con Python 3.13.3 en Windows. |
| `index.html`, `app.js` | Prototipo web. Usa MediaPipe desde CDN y descarga modelos remotos. |
| `Launch *.command` | Lanzadores de los dos prototipos para macOS. |
| `androidVersion/` | Prototipo separado en Kotlin, CameraX y MediaPipe Tasks Vision. |
| `docs/` | Plan de producto, arquitectura y criterios de aceptación. |

### Flujo actual de escritorio

```mermaid
flowchart LR
    A[Webcam física] --> B[OpenCV]
    B --> C[MediaPipe manos y rostro]
    C --> D[GestureState: reglas geométricas]
    B --> E[Flujo óptico]
    E --> D
    D --> F[Estabilización y selección de meme]
    F --> G[Ventanas Camera y Meme]
    F --> H[Composición webcam + meme]
    H --> I[pyvirtualcam]
    I --> J[OBS]
```

La rama de ventanas corresponde a `gesture_meme.py` y la de cámara virtual a `obs_overlay.py`. La estabilización y el manejo del bucle se implementan en ambos puntos de entrada. La publicación intenta trabajar a 30 FPS, mientras la captura utiliza la cámara de índice `0` y solicita 1280 × 720 en `obs_overlay.py`.

### Gestos de referencia

| Identificador | Activación |
| --- | --- |
| `rockstar` | Pulgar y meñique extendidos (shaka). |
| `default` | Estado neutral. |
| `oneFingerUp` | Índice extendido. |
| `fist` | Cuatro dedos recogidos (puño). |
| `shhh` | Índice cerca de la boca. |
| `muehehe` | Índices de ambas manos juntos. |
| `uwuCat` | Índices juntos y ambos pulgares levantados. |
| `handCoverFace` | Mano cerca de la cara. |
| `twoHandsOnHead` | Ambas manos sobre la cabeza. |
| `handStretchedOut` | Palma abierta. |
| `sideEyeCat`, `sideEyeCatFlip` | Giro de cabeza hacia un lado u otro. |
| `spinCat` | Movimiento horizontal sostenido, estimado por flujo óptico. |

El detector utiliza ángulos, distancias relativas, umbrales y un orden de prioridad predefinido. Los gestos se estabilizan durante cinco fotogramas consecutivos y hay un retorno al estado neutral después de 600 ms. Las asociaciones se definen en el diccionario `GESTURE_MEMES`.

## Desarrollo en Windows

### Preparación del entorno

Se requieren Windows 10/11, una webcam, Python y un controlador de cámara virtual compatible para la prueba con OBS. El entorno local está validado con Python 3.13.3 de 64 bits. NumPy 2.5.1 descartó Python 3.11 durante la resolución de dependencias.

Desde PowerShell, en la raíz del repositorio, se puede comenzar con un entorno aislado de Python 3.13:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
```

La instalación de `requirements.txt` se completó en Windows con MediaPipe 1.0.0, NumPy 2.5.1, OpenCV contrib 5.0.0.93, pyvirtualcam 0.15.0 y Pillow 12.3.0. Se conservó `opencv-contrib-python` como única distribución que proporciona `cv2`. `pip check` no reportó incompatibilidades.

### Probar la detección original

Cuando estén instaladas las dependencias:

```powershell
.\.venv\Scripts\python.exe gesture_meme.py
```

Se abren dos ventanas, Camera y Meme. La primera muestra los landmarks y el diagnóstico, y el programa genera `flow_debug_log.csv`. Pulsar `q` o `Esc` para salir.

En Windows, ambos prototipos abren la cámara mediante DirectShow y solicitan 1280 × 720, 30 FPS y MJPEG, parámetros utilizados por OBS para la webcam de prueba. La opción `--camera` permite elegir el índice de captura. En el equipo de prueba, el índice 0 correspondía a `USB Video` y entregaba fotogramas negros; el índice 1 correspondía a `UVC Camera` y se verificaron 20 fotogramas con imagen válida en las ventanas del detector. Para seleccionar esa webcam:

```powershell
.\.venv\Scripts\python.exe gesture_meme.py --camera 1
```

Los índices pueden variar al conectar o retirar dispositivos. La selección automática de backend y Media Foundation se bloqueaban en la prueba inicial.

### Probar la salida hacia OBS

1. Cerrar el detector anterior para liberar la webcam.
2. Disponer de un controlador de cámara virtual compatible en Windows. Unity Capture es un candidato pendiente de validación para recibir la salida en OBS.
3. Ejecutar desde PowerShell:

   ```powershell
   .\.venv\Scripts\python.exe obs_overlay.py
   ```

   También admite `--camera 1` para utilizar la webcam del ejemplo anterior.

4. Identificar el dispositivo que imprime el programa y añadirlo en OBS como dispositivo de captura de video.
5. Probar varios gestos y verificar que OBS recibe la composición.
6. Detener con `Ctrl+C` y comprobar que la webcam queda disponible.

El prototipo publica la imagen de la webcam con una superposición. El meme se dibuja mientras el estado facial sigue vigente. El objetivo del MVP es ofrecer además salida de solo contenido, seleccionable y configurable. Pyvirtualcam necesita un controlador compatible instalado en el sistema. El usuario confirmó la integración con OBS en Windows y el registro local de OBS mostró `OBS Virtual Camera` a 1280 × 720, 30 FPS, formato NV12. La validación de otros controladores está pendiente.

### Comprobaciones estáticas

```powershell
python -c "import ast,pathlib; [ast.parse(p.read_text(encoding='utf-8')) for p in pathlib.Path('.').glob('*.py')]"
Get-Content -Raw app.js | node --input-type=module --check
```

La revisión inicial comprobó la sintaxis de los dos scripts Python y del módulo JavaScript, la existencia de los dos modelos y la de todos los recursos referenciados por Python. Durante la configuración del entorno se importaron ambos scripts, se ejecutaron ambos modelos con un fotograma sintético vacío (resultado `default`), se verificó el flujo óptico y se decodificaron los recursos de imagen y MOV. La captura de la webcam física con DirectShow y el ciclo de visualización se verificaron; el usuario confirmó manualmente la detección y la recepción de la salida en OBS. Se omitió la medición inicial de rendimiento. La validación de sesiones prolongadas y la incorporación de pruebas automatizadas quedan para fases posteriores.

## Hallazgos de la auditoría inicial

| Área | Situación y trabajo pendiente |
| --- | --- |
| Dependencias | Instalación y pruebas básicas correctas con Python 3.13.3 en `.venv`. Se eliminó la segunda distribución de OpenCV del archivo de requisitos. |
| Reconocimiento | Las reglas están acopladas a los resultados de MediaPipe. Falta el registro de muestras, el clasificador personalizado y su rechazo de gestos desconocidos. |
| Captura y salida | Selección de índice mediante `--camera`, resolución y FPS definidos en código. Hay un bucle único de captura, detección, composición y publicación; revisar errores y liberación de recursos, incluido el arranque y la desconexión. |
| Rendimiento | No hay medición de latencia, CPU, memoria ni FPS efectivos en Windows. |
| Web | Descarga dependencias y modelos al iniciar y referencia `memes/crashout cat .jpg`, archivo ausente. Es una implementación distinta de las reglas Python. |
| Android | Usa SDK 35 y Java 17 según Gradle. Su [registro de desarrollo](androidVersion/DEVELOPMENT_LOG.md) informa una compilación anterior exitosa y un fallo al conceder permiso de cámara. El código genera vista previa mediante `ProcessedFrameSink`; el cálculo de yaw actualmente se fija en cero. La salida virtual y el comportamiento en un dispositivo siguen pendientes. |
| Higiene del repositorio | Hay archivos generados de Gradle, un APK y `androidVersion/local.properties` versionados. Deben revisarse en una tarea de mantenimiento específica. |
| Licencia | No se encontró un archivo de licencia en la copia local. Queda pendiente comprobar los derechos de reutilización y distribución del código, modelos y recursos con sus titulares de derechos. |

## Roadmap

| Fase | Entregable |
| --- | --- |
| 0 — Auditoría y referencia (completada) | Webcam → reconocimiento → cámara virtual → OBS probado en Windows. |
| 1 — Motor modular (siguiente) | Proceso independiente de la UI con salida de solo contenido y apagado controlado. |
| 2 — Reconocimiento personalizado | Registrar y reconocer al menos tres gestos nuevos con ejemplos. |
| 3 — Paquetes | Persistencia local, cambio en caliente e importación/exportación. |
| 4 — Aplicación de escritorio | Panel principal, editor, biblioteca y bandeja del sistema. |
| 5 — Distribución | Pruebas de rendimiento, estabilidad e instalador para Windows. |
| 6 — Evolución | GIF, videos, gestos dinámicos y faciales, automatización. |

El stack previsto es Python, OpenCV, NumPy, MediaPipe Tasks, pyvirtualcam, PySide6, SQLite y pytest. Las decisiones sobre versiones y UI se validarán durante las fases correspondientes. Consultar el [plan técnico](docs/GESTURE_STUDIO_PLAN.md) para los criterios de aceptación y la arquitectura propuesta.

## Procedencia

Gesture Studio parte del repositorio [virtualmeowcatcam](https://github.com/burakozturk01/virtualmeowcatcam), fork de [meowmeowcatcam](https://github.com/catherpiee/meowmeowcatcam). Los nombres, modelos y recursos existentes conservan su procedencia. La revisión de autorizaciones de reutilización y distribución forma parte de la fase 0.
