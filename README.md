# Gesture Studio

Aplicación de escritorio en desarrollo para Windows 10/11. Su objetivo es permitir que una persona registre sus propios gestos mediante una webcam, los asocie a contenido multimedia y publique el resultado como cámara virtual para OBS, incluso con la interfaz minimizada.

**Estado actual:** fase 4 implementada: aplicación de escritorio (`studio_app.py`, PySide6 + QML) con asistente de primera configuración, inicio, gestos propios por ejemplos, imágenes, perfiles, ajustes, «Acerca de» y bandeja del sistema sobre el motor modular `src/gesture_studio/`. De la fase 3 están los paquetes `.gesturepack`: exportar e importar perfiles y una tienda en GitHub con fuentes configurables; las migraciones siguen aplazadas. Las pruebas unitarias también están aplazadas. Pendiente: la prueba del usuario con la interfaz y sus propios gestos.

## Instalar

Descarga `GestureStudio-<versión>-setup.exe` de las [releases](https://github.com/CesarXiu/gesture-studio/releases) y ejecútalo. Requiere Windows 10/11 de 64 bits y OBS Studio 28 o posterior (para la cámara virtual). Se instala para tu usuario sin permisos de administrador (el instalador permite instalar para todos), crea el acceso en el menú Inicio y se desinstala desde Configuración → Aplicaciones. Tus perfiles, imágenes y ajustes quedan en `%LOCALAPPDATA%\GestureStudio` y se conservan al actualizar o desinstalar. El instalador no está firmado: Windows SmartScreen puede mostrar «Windows protegió su PC»; pulsa «Más información» → «Ejecutar de todas formas».

## Abrir la aplicación (desde el código)

```powershell
.\.venv\Scripts\pythonw.exe studio_app.py          # sin ventana de consola
.\.venv\Scripts\python.exe studio_app.py           # con consola (muestra el registro)
.\.venv\Scripts\python.exe studio_app.py --dev     # desarrollo: recarga al guardar
```

La primera vez se abre un asistente: busca las cámaras y propone la que da imagen, comprueba la cámara virtual de OBS y ofrece los **paquetes de la tienda** para instalar los que quieras (el primero queda activo) o **continuar sin paquetes**. Una instalación nueva empieza sin perfiles: solo los 11 gestos incluidos, que muestran un emoji genérico mientras no tienen imagen. Inicio invita a instalar un paquete o crear un perfil; el primer perfil que instalas o creas queda activo, y mientras no hay ninguno OBS recibe solo el fondo. Sin internet, el asistente lo indica y se puede seguir. Después:

1. **Iniciar** (barra lateral, bajo el nombre; siempre visible). La barra lateral cambia de ancho arrastrando su borde derecho (por debajo de cierto ancho se queda en solo iconos; doble clic alterna) y lo recuerda al reabrir; contraída, el botón redondo muestra el estado con un anillo de color. En OBS añade un «Dispositivo de captura de vídeo» con **OBS Virtual Camera** (sin pulsar «Iniciar cámara virtual» en OBS).
   **Inicio** es la vista para el directo: selector de perfil (con «+» para crear uno nuevo copiando el actual) y los gestos e imágenes del perfil activo (la tarjeta del gesto detectado se ilumina y tocar una cambia su imagen), «Lo que ve OBS», tu cámara en pequeño y «Conexión» con «Recargar» (reabre cámara y salida), «Probar OBS» y «Cambiar» (cámara).
2. **Perfiles**: todo lo necesario para armar tu propio paquete. Arriba las tarjetas de tus perfiles y «Nuevo perfil»; abajo, el perfil elegido con sus acciones (activar, renombrar, duplicar, **exportar como paquete**, eliminar) y la cuadrícula de gestos: «Sin gesto» (imagen neutral), cada gesto con su imagen (o un emoji genérico si no tiene) y la tarjeta **Nuevo gesto** (nombre, una o dos manos, captura guiada de 20 ejemplos, prueba en vivo e imagen para ese perfil). Tocar un gesto abre su ventana: imagen en ese perfil, nombre, activarlo o desactivarlo y, si es propio, sensibilidad y ejemplos. Los gestos son de toda la app (valen para todos los perfiles); la imagen es de cada perfil. Las imágenes se añaden y se eliminan desde el selector de imagen, que indica dónde se usa cada una. El perfil activo también se cambia desde Inicio o desde la bandeja sin cortar OBS.
3. **Paquetes**: la tienda de paquetes (`.gesturepack`). Muestra los paquetes de la tienda oficial (`CesarXiu/gesture-studio-store` en GitHub) y de las fuentes que añadas (otro repositorio, una carpeta, sus releases o un `index.json`), e importa archivos o enlaces directos. Instalar un paquete siempre crea un perfil nuevo; luego ofrece activarlo. Ver [Paquetes de gestos](#paquetes-de-gestos-gesturepack).
4. **Ajustes**: cámara (con foto de cada una), qué se envía a OBS, color de fondo y comportamiento de la app; los valores técnicos están en «Avanzado», junto con **Poses a ignorar** (ejemplos negativos para los gestos propios). Los cambios se guardan solos; si afectan a la sesión en marcha aparece «Reiniciar ahora».

   **Modo streamer** permite ocultar las vistas de la webcam (incluida la vista de salida si incluye la cámara) sin detener la detección ni cambiar la publicación hacia OBS. «Siempre activo» oculta las vistas; «Automático» consulta la escena de programa de OBS, sus fuentes habilitadas, grupos y monitores capturados. Para el automático, activa el servidor en OBS → Herramientas → Configuración del servidor WebSocket, e indica el puerto (4455 por defecto) y contraseña en Gesture Studio. La conexión es local (`127.0.0.1`); los ajustes se guardan en el archivo JSON local. Si OBS no responde o el monitor no puede identificarse, la vista queda cubierta. Las transiciones de escena pueden introducir un breve retraso en el modo automático.

   **Aplicación → Mostrar rendimiento** activa la etiqueta flotante con CPU (porcentaje de la capacidad de los procesadores lógicos) y memoria RAM residente del proceso de Gesture Studio. Los valores se actualizan cada segundo y aparecen también al pasar el puntero sobre el icono de la bandeja y en su menú contextual al abrirlo.

Con `--dev`, guardar un archivo `.qml` (`src/gesture_studio/ui/qml/`) recarga la ventana en el acto sin detener el motor, y guardar un `.py` reinicia la aplicación.

Cerrar la ventana la deja funcionando en la bandeja (configurable) y libera la interfaz QML, sus imágenes y sus previsualizaciones de cámara. El motor y el perfil activo siguen funcionando; abrirla desde la bandeja reconstruye la ventana con la página y la configuración actuales. Si hay un editor o asistente abierto, la ventana se conserva temporalmente para que puedas terminar la edición. **Salir** en el menú de la bandeja detiene el motor y libera la webcam. Solo puede haber una instancia abierta: abrirla de nuevo restaura la interfaz del proceso existente. Opciones en Ajustes → Aplicación: abrir minimizada (sin cargar la interfaz), empezar a detectar al abrir e iniciar con Windows (entrada en `HKCU\...\Run`). El registro de eventos se guarda en `%LOCALAPPDATA%\GestureStudio\gesture-studio.log`. `--minimized`, `--config` y `--data-dir` funcionan como en la consola.

Para ahorrar memoria, la interfaz se dibuja con el renderizador de software de Qt (no carga el controlador gráfico en el proceso); con `GESTURE_STUDIO_GPU=1` se usa la GPU. El motor carga las imágenes del perfil reducidas al tamaño de salida en una caché acotada y abre cada video solo mientras se muestra su gesto, con un hilo de decodificación. MediaPipe trabaja sobre el fotograma reducido a 640 px de ancho y el modelo de cara (~32 MB) solo se carga si algún gesto de cara (silencio, mano sobre la cara, dos manos sobre la cabeza, mirada de reojo) tiene imagen en el perfil activo o se envía la cámara con la imagen; ambos se pueden cambiar en Ajustes → Avanzado. Detalles y mediciones en [docs/ANALISIS_RENDIMIENTO.md](docs/ANALISIS_RENDIMIENTO.md).

El logo está en `assets/logo.png`; la app lo usa en la ventana, la bandeja y «Acerca de», y sus colores definen el tema (`ui/qml/Theme.qml`). Los textos de «Acerca de» se editan en `src/gesture_studio/ui/about.py`. Para accesos directos e instalador se usa `assets/gesture-studio.ico`. Si cambias el logo, reemplaza `logo.png` y ejecuta `.\.venv\Scripts\python.exe tools\export_icon.py`.

La consola `studio.py` sigue disponible y usa los mismos archivos; no ejecutes `studio.py run` y la aplicación con el motor iniciado a la vez (compiten por la webcam).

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
| `studio.py` | Consola del motor: dispositivos, configuración y ejecución sin ventanas. |
| `src/gesture_studio/` | Motor modular: `settings`, `library` (gestos, imágenes y perfiles), `catalog` (contenido inicial), `capture`, `tracking`, `rules`, `recognition`, `rendering`, `output`, `engine`, `cli`. |
| `gesture_meme.py` | Prototipo Python con ventanas Camera y Meme y diagnóstico. Importa reglas y catálogo desde `src/gesture_studio/`. |
| `obs_overlay.py` | Prototipo de publicación mediante pyvirtualcam. Reutiliza `gesture_meme.py` y el renderizado del paquete para superponer el meme a la webcam. |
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
| `spinCat` | Movimiento horizontal sostenido, estimado por flujo óptico. Solo en los prototipos: la aplicación ya no lo ofrece como gesto. |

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

La instalación de `requirements.txt` se completó en Windows con MediaPipe 1.0.0, NumPy 2.5.1, OpenCV contrib 5.0.0.93, pyvirtualcam 0.15.0, Pillow 12.3.0 y PySide6-Essentials 6.12.1 (interfaz). Se conservó `opencv-contrib-python` como única distribución que proporciona `cv2`. `pip check` no reportó incompatibilidades.

### Motor sin interfaz (fase 1)

`studio.py` usa el motor modular. Ejecutar desde la raíz:

```powershell
.\.venv\Scripts\python.exe studio.py devices              # lista webcams por índice (cierra antes otros programas que la usen)
.\.venv\Scripts\python.exe studio.py outputs              # comprueba backends de cámara virtual (obs, unitycapture)
.\.venv\Scripts\python.exe studio.py config init          # crea %LOCALAPPDATA%\GestureStudio\settings.json
.\.venv\Scripts\python.exe studio.py config set input.deviceIndex 1
.\.venv\Scripts\python.exe studio.py config show
.\.venv\Scripts\python.exe studio.py run                  # sesión sin ventanas hasta Ctrl+C
.\.venv\Scripts\python.exe studio.py run --camera 1 --mode webcam_overlay --stats 5
.\.venv\Scripts\python.exe studio.py run --preview        # ventana de la salida, sin OBS (q/Esc para salir)
```

Las opciones de `run` (`--camera`, `--mode`, `--output`, `--device`, `--preview`) no se guardan. `--config RUTA` permite usar otro archivo. Ajustes disponibles (`config set seccion.clave valor`):

| Sección | Claves |
| --- | --- |
| `input` | `deviceIndex`, `backend` (`dshow`, `msmf`, `any`), `width`, `height`, `fps`, `fourcc` (`"MJPG"` o `null`), `mirror` |
| `output` | `backend` (`obs`, `unitycapture`, `window`), `device`, `width`, `height`, `fps`, `mode` (`content_only`, `webcam_overlay`), `backgroundColor` (`#RRGGBB`), `neutral` (`asset` muestra el recurso neutral, `background` solo el color de fondo) |
| `detection` | `fps` (frecuencia máxima de detección), `stableFrames`, `neutralFallbackMs` |

El archivo se valida al cargarlo y al guardarlo, y se escribe de forma atómica; los errores indican la clave afectada. Si no existe se usan los valores predeterminados.

Funcionamiento: un hilo lee la webcam y conserva solo el último fotograma; otro ejecuta MediaPipe, las reglas y la estabilización a `detection.fps`; un tercero publica a `output.fps` repitiendo el último contenido. En modo `content_only` (predeterminado) la imagen de la webcam no sale del equipo: OBS recibe el recurso centrado y escalado sobre el color de fondo. Si la webcam deja de entregar fotogramas, el motor intenta reabrirla cada 2 s sin detener la cámara virtual. `Ctrl+C`, `Ctrl+Break` o cerrar la ventana de vista previa detienen la sesión y liberan webcam, modelos y cámara virtual. Antes de ejecutar `run` con el backend `obs`, detener «Iniciar cámara virtual» en OBS: ambos usan el mismo dispositivo.

Limitaciones: OpenCV no ofrece nombres de webcam, por lo que se identifican por índice y los índices pueden cambiar.

### Gestos, imágenes y perfiles

Hay un catálogo global de gestos, una biblioteca global de imágenes y perfiles que asocian cada gesto a una imagen. Dentro de un perfil un gesto tiene como máximo una imagen; una misma imagen puede usarse en varios gestos y perfiles. Se guarda en `%LOCALAPPDATA%\GestureStudio\library.json` y las imágenes se copian a `%LOCALAPPDATA%\GestureStudio\media\`. Si no existe, se crea con los 11 gestos de reglas y sin perfiles; `studio.py library init --original` crea además las imágenes de `memes/` y el perfil `original`. El gesto «Girar en la silla» (`spinCat`) ya no forma parte del catálogo y se quita de las bibliotecas existentes al cargarlas.

```powershell
.\.venv\Scripts\python.exe studio.py gestures list                       # catálogo e imagen en el perfil activo
.\.venv\Scripts\python.exe studio.py images list                         # biblioteca y dónde se usa cada imagen
.\.venv\Scripts\python.exe studio.py images add C:\ruta\gato.png "Gato" --id gato
.\.venv\Scripts\python.exe studio.py profiles create streaming --name "Streaming" --copy-from original
.\.venv\Scripts\python.exe studio.py profiles bind streaming fist gato     # puño -> gato en ese perfil
.\.venv\Scripts\python.exe studio.py profiles unbind streaming shhh        # ese gesto mostrará la neutral
.\.venv\Scripts\python.exe studio.py profiles neutral streaming none       # neutral = color de fondo
.\.venv\Scripts\python.exe studio.py profiles show streaming
.\.venv\Scripts\python.exe studio.py profiles use streaming                # cambia el perfil activo
.\.venv\Scripts\python.exe studio.py run --profile streaming
```

Otras operaciones: `profiles list|rename|delete`, `images remove ID [--force]`, `images rename`, `gestures enable|disable|rename`, `library path|show|init --force` (recrea la biblioteca inicial). `--data-dir RUTA` usa otra carpeta de datos.

### Gestos personalizados por ejemplos

Un gesto nuevo se crea sin programar: se registra con ejemplos de la webcam y entra en el mismo catálogo que los gestos de reglas. Las órdenes que abren ventana usan la webcam, así que `studio.py run` no debe estar en marcha a la vez.

```powershell
.\.venv\Scripts\python.exe studio.py gestures create victoria "Victoria" --hands 1     # --hands 2 para gestos de dos manos
.\.venv\Scripts\python.exe studio.py gestures record victoria                          # ventana de captura guiada (20 ejemplos)
.\.venv\Scripts\python.exe studio.py gestures record-negative                          # opcional: poses que NO deben activar nada
.\.venv\Scripts\python.exe studio.py gestures check                                    # muestras, umbrales, validación y gestos parecidos
.\.venv\Scripts\python.exe studio.py gestures test                                     # ventana con el gesto reconocido y su similitud
.\.venv\Scripts\python.exe studio.py profiles bind original victoria cat               # asignarle una imagen
```

- **Captura guiada:** tras una cuenta atrás, captura automáticamente cuando la pose está quieta un momento y es distinta de las anteriores; pide mover un poco la mano entre capturas para cubrir variaciones. `ESPACIO` pausa, `ENTER` guarda antes de llegar al objetivo, `ESC` cancela sin guardar.
- **Qué se guarda:** solo un vector de características derivado de los landmarks (versión 1), nunca imágenes. Posiciones relativas a la muñeca, normalizadas por el tamaño de la palma y por la rotación en el plano; ángulos de los dedos; orientación con menor peso; para dos manos, también su posición relativa. La mano izquierda se refleja, así que un gesto de una mano funciona con cualquiera; `--handedness left|right` exige una mano concreta.
- **Reconocimiento:** vecinos más cercanos con un umbral automático por gesto, calculado a partir de la variación de sus propias muestras. Un gesto solo se activa si es suficientemente parecido, si está más cerca que los ejemplos negativos y si no es ambiguo con otro gesto; si no, decide la regla correspondiente o se muestra la imagen neutral. Prioridad: girar en la silla > gesto por ejemplos > otras reglas. La similitud mostrada es una puntuación (50 % = límite de aceptación), no una probabilidad.
- **Ajustes:** `gestures sensitivity ID --sensitivity 1.2` (0,5–2; mayor = acepta más). `gestures clear-samples ID` borra las muestras para volver a grabarlas sin perder la imagen asignada. `gestures delete ID` elimina un gesto por ejemplos con sus muestras y asociaciones (los de reglas solo se desactivan).
- Con `studio.py run` en marcha, los gestos y muestras nuevos se aplican en ~1 s. La línea de estado (`--stats 5`) muestra el gesto por ejemplos más cercano, su similitud y el motivo de aceptación o rechazo.

Con `studio.py run` en marcha, cualquier cambio guardado desde otra consola (`profiles use`, `bind`, desactivar un gesto…) se aplica en ~1 s sin reiniciar la webcam ni la cámara virtual. Si el cambio es inválido (por ejemplo, falta un archivo), se ignora y se mantiene el perfil anterior. Un gesto desactivado o sin imagen en el perfil activo muestra la imagen neutral.

### Paquetes de gestos (`.gesturepack`)

Un paquete comparte un perfil: sus imágenes y vídeos, la imagen neutral, los gestos asignados y los ejemplos de los gestos propios (vectores de puntos de la mano, nunca fotos). No lleva rutas de tu equipo, ajustes, ejemplos negativos ni código. Es un ZIP con `manifest.json`, `preview.jpg` y `media/` (formato descrito en `src/gesture_studio/packs.py`).

- **Exportar:** Perfiles → «Exportar» (nombre, autor, versión y descripción), o `studio.py packs export PERFIL archivo.gesturepack --name "…" --author "…" --version 1.0.0`.
- **Importar:** Paquetes → «Importar archivo» / «Desde enlace», o `studio.py packs import archivo.gesturepack [--activate]`. Se valida todo antes de tocar la biblioteca: estructura del ZIP (sin rutas fuera de la carpeta, sin ejecutables, límites de tamaño y de compresión), manifiesto, gestos, ejemplos y que cada imagen se pueda abrir y coincida con su SHA-256. Los gestos de reglas se enlazan con los tuyos; los gestos propios se crean con un id nuevo (o se reutilizan si ya tienes uno con los mismos ejemplos); las imágenes idénticas a las que ya tienes no se duplican.
- **Fuentes** (Paquetes → «Añadir fuente»): `usuario/repo` o su enlace de GitHub (lee `index.json` en la raíz; si no hay, lista `packs/`; si tampoco, los `.gesturepack` de sus releases), una carpeta `https://github.com/usuario/repo/tree/main/carpeta`, `https://github.com/usuario/repo/releases`, o la URL de un `index.json`. Solo HTTPS; la descarga se comprueba con el SHA-256 del índice. Listar repositorios usa la API pública de GitHub (unas 60 consultas por hora sin cuenta). La red solo se usa al abrir Paquetes o al pulsar «Actualizar», «Instalar» o «Desde enlace».

**Actualizar:** un perfil instalado desde un paquete guarda su id y versión. Si la tienda publica una versión mayor (comparación numérica: 1.1.0 > 1.0.0), la tarjeta muestra «Nueva versión» y «Actualizar» reemplaza las imágenes asignadas de ese perfil, conservando su nombre y si está activo (se aplica en caliente); tus cambios en ese perfil se pierden y nada se borra de la biblioteca. Exportar un perfil que vino de un paquete conserva su id y propone la siguiente versión, así que al publicarlo se ofrece como actualización. Las bibliotecas creadas antes de los paquetes tratan su perfil «Original» como el paquete `original` 1.0.0.

**El paquete «original»:** los memes de `memes/` ya no se copian en una instalación nueva; se publican en la tienda como el paquete `original`. Para generarlo: `studio.py --data-dir carpeta-temporal library init --original` y `studio.py --data-dir carpeta-temporal packs export original ..\gesture-studio-store\packs\original.gesturepack --name "Gatos clásicos" --author Cesar --version 1.0.0` (o exporta tu propio perfil «Original», que ya tiene el id `original`). `library init --original` también sirve para trabajar sin red.

**Publicar un paquete nuevo en la tienda** (repositorio `CesarXiu/gesture-studio-store`, que la app lee por defecto; clonado junto a este, en `..\gesture-studio-store`):

1. **Arma el perfil en la app:** Perfiles → «+ Nuevo perfil», elige la imagen de cada gesto (y de «Sin gesto», si quieres) y crea gestos nuevos con «Nuevo gesto» si hace falta.
2. **Exporta:** en ese perfil, «Exportar como paquete». Pon nombre, autor, versión (p. ej. `1.0.0`) y descripción, y guárdalo en `..\gesture-studio-store\packs\`. El nombre del archivo da igual; la tienda distingue cada paquete por su id, que muestra el diálogo. Desde la consola: `studio.py packs export <perfil> ..\gesture-studio-store\packs\<id>.gesturepack --name "Nombre" --author Autor --version 1.0.0`.
3. **Regenera el índice y súbelo:**

```powershell
.\.venv\Scripts\python.exe studio.py packs store ..\gesture-studio-store   # index.json + previews/
cd ..\gesture-studio-store
git add -A
git commit -m "Añade el paquete <nombre>"
git push
```

En la app, Paquetes → «Actualizar» muestra el paquete nuevo. `packs store` rechaza dos paquetes con el mismo id.

**Publicar una versión nueva de un paquete:** exporta desde el mismo perfil; el diálogo conserva el id y propone la siguiente versión (1.0.0 → 1.0.1). Guárdalo encima del archivo anterior en `packs\` y repite el paso 3. Quien lo tenga instalado verá «Nueva versión» y «Actualizar» reemplazará su perfil en el sitio.

**Tamaño:** GitHub no admite archivos de más de 100 MB en un repositorio (avisa desde 50 MB) y los enlaces de Git LFS no se descargan directamente. Para paquetes con vídeos grandes, reduce los vídeos o publica el `.gesturepack` como archivo de una release (la app también los encuentra ahí). Los límites de la app son otros (200 MB por archivo, 600 MB en total).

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
2. Disponer de un controlador de cámara virtual compatible en Windows. `studio.py outputs` indica cuáles están disponibles; en el equipo de prueba solo lo está `OBS Virtual Camera` (Unity Capture no está instalado).
3. Ejecutar desde PowerShell:

   ```powershell
   .\.venv\Scripts\python.exe obs_overlay.py
   ```

   También admite `--camera 1` para utilizar la webcam del ejemplo anterior.

4. Identificar el dispositivo que imprime el programa y añadirlo en OBS como dispositivo de captura de video.
5. Probar varios gestos y verificar que OBS recibe la composición.
6. Detener con `Ctrl+C` y comprobar que la webcam queda disponible.

El prototipo publica la imagen de la webcam con una superposición. El meme se dibuja mientras el estado facial sigue vigente. El objetivo del MVP es ofrecer además salida de solo contenido, seleccionable y configurable. Pyvirtualcam necesita un controlador compatible instalado en el sistema. El usuario confirmó la integración con OBS en Windows y el registro local de OBS mostró `OBS Virtual Camera` a 1280 × 720, 30 FPS, formato NV12. La validación de otros controladores está pendiente.

### Compilar el instalador

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt   # PyInstaller (solo para compilar)
winget install JRSoftware.InnoSetup                                   # Inno Setup 6
.\tools\build_release.ps1
```

`packaging/gesture_studio.spec` empaqueta la aplicación con PyInstaller en `dist\GestureStudio\` (carpeta con `GestureStudio.exe`, sin consola; incluye QML, modelos y logo, no `memes/` ni los prototipos) y `packaging/installer.iss` genera `dist\GestureStudio-<versión>-setup.exe`; la versión sale de `gesture_studio.__version__`. Empaquetada, la app busca modelos y logo junto al ejecutable, «Iniciar con Windows» registra `GestureStudio.exe --minimized` (el desinstalador lo quita) y «Reiniciar ahora» relanza el `.exe`. Para publicar: subir la versión en `src/gesture_studio/__init__.py`, compilar, etiquetar `vX.Y.Z` y adjuntar el instalador a la release de GitHub.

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
| 1 — Motor modular (implementada) | Proceso independiente de la UI con salida de solo contenido y apagado controlado. |
| 2 — Perfiles y reconocimiento personalizado (implementada) | Perfiles gesto → imagen y gestos nuevos registrados por ejemplos. Verificación del usuario con su webcam pendiente (prevista con la interfaz). |
| 3 — Persistencia e intercambio (aplazada) | Migraciones e importación/exportación de perfiles. |
| 4 — Aplicación de escritorio (implementada) | Panel principal, editor de gestos, biblioteca, perfiles, ajustes y bandeja del sistema. |
| 5 — Distribución | Pruebas de rendimiento, estabilidad e instalador para Windows. |
| 6 — Evolución | GIF, videos, gestos dinámicos y faciales, automatización. |

El stack previsto es Python, OpenCV, NumPy, MediaPipe Tasks, pyvirtualcam, PySide6, SQLite y pytest. Las decisiones sobre versiones y UI se validarán durante las fases correspondientes. Consultar el [plan técnico](docs/GESTURE_STUDIO_PLAN.md) para los criterios de aceptación y la arquitectura propuesta.

## Procedencia

Gesture Studio parte del repositorio [virtualmeowcatcam](https://github.com/burakozturk01/virtualmeowcatcam), fork de [meowmeowcatcam](https://github.com/catherpiee/meowmeowcatcam). Los nombres, modelos y recursos existentes conservan su procedencia. La revisión de autorizaciones de reutilización y distribución se aplazó por decisión del usuario y sigue pendiente antes de distribuir.
