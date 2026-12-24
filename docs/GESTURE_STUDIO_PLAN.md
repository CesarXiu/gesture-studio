# Gesture Studio — Documento inicial del proyecto

**Estado:** propuesta técnica · v0.1  
**Plataforma inicial:** Windows 10/11 · aplicación de escritorio  
**Repositorio de referencia:** [virtualmeowcatcam](https://github.com/burakozturk01/virtualmeowcatcam), fork de [meowmeowcatcam](https://github.com/catherpiee/meowmeowcatcam).

## 1. Visión

Gesture Studio será una aplicación de escritorio que reconoce gestos de las manos y expresiones o movimientos faciales mediante una webcam. El usuario podrá registrar sus propios gestos, asociarlos a contenido multimedia, organizarlos en paquetes intercambiables y publicar el resultado mediante una cámara virtual para utilizarlo en OBS y otras aplicaciones compatibles.

El valor principal del proyecto no es mostrar memes predefinidos: es ofrecer un sistema configurable en el que el usuario pueda crear nuevos gestos sin editar el código fuente ni entrenar manualmente un modelo de inteligencia artificial.

La aplicación deberá continuar procesando la webcam cuando su interfaz esté minimizada o cerrada hacia la bandeja del sistema, sin capturar ventanas ni depender de un navegador abierto.

## 2. Objetivos funcionales

- Seleccionar una webcam y controlar el inicio y la detención de la detección.
- Registrar gestos desde una interfaz visual, guiando al usuario para capturar ejemplos.
- Asignar una imagen, GIF o video a cada gesto.
- Crear, editar, duplicar, importar y exportar paquetes de gestos.
- Cambiar el paquete activo sin reiniciar la aplicación ni la cámara virtual.
- Visualizar el gesto detectado, su nivel de similitud y el contenido que activa.
- Generar una salida de video que OBS pueda recibir como dispositivo de captura.
- Ejecutarse en segundo plano y ofrecer controles desde la bandeja del sistema.
- Funcionar localmente, sin cuentas, conexión a un servidor ni servicios de IA externos.

## 3. Alcance inicial (MVP)

La primera versión debe priorizar una aplicación funcional sobre una interfaz compleja.

| Incluido en el MVP | Evolución posterior |
| --- | --- |
| Gestos estáticos de una o dos manos | Gestos con secuencias de movimiento |
| Registro de varios ejemplos por gesto | Personalización facial y gestos combinados complejos |
| Imágenes PNG, JPG y WebP estáticas | GIF animados y videos en bucle (MP4, WebM) |
| Múltiples paquetes, uno activo | Capas y combinación simultánea de paquetes |
| Salida del contenido seleccionado | Composiciones avanzadas y múltiples salidas |
| Ajustes de cámara, resolución y FPS | Automatización, perfiles por aplicación y hotkeys |
| Almacenamiento local y exportación de paquetes | Catálogo comunitario y sincronización opcional |

La detección facial existente del proyecto de referencia podrá conservarse como un conjunto de reglas predefinidas si resulta compatible. Esto no debe confundirse con la capacidad de registrar expresiones faciales nuevas, que requiere una fase adicional.

## 4. Arquitectura propuesta

Separar la interfaz del motor de reconocimiento desde el principio. El motor debe poder funcionar sin interfaz gráfica.

```mermaid
flowchart TD
    CAM[Webcam física] --> CAP[Captura de fotogramas]
    CAP --> TRACK[MediaPipe: landmarks]
    TRACK --> FEAT[Normalización y extracción de características]
    FEAT --> MATCH[Reconocedor de gestos]
    PACK[Paquete activo] --> MATCH
    MATCH --> STATE[Estabilización y selección]
    STATE --> RENDER[Renderizador de contenido]
    ASSETS[Almacenamiento multimedia] --> RENDER
    RENDER --> VCam[Cámara virtual]
    VCam --> OBS[OBS / aplicaciones compatibles]
    CAP --> UI[Interfaz y vista previa opcional]
    TRACK --> UI
    STATE --> UI
    UI --> PACK
    UI --> STORE[Configuración y persistencia local]
    STORE --> PACK
```

### 4.1 Decisiones de tecnología (provisionales)

| Componente | Propuesta | Motivo |
| --- | --- | --- |
| Motor | Python | Aprovechar el reconocimiento del proyecto de referencia y reducir el costo inicial |
| Captura y procesamiento | OpenCV + NumPy | Manipulación de fotogramas y características |
| Seguimiento | MediaPipe Tasks | Obtención de puntos de referencia de manos y rostro |
| Reconocimiento personalizado | Clasificador local por ejemplos | Permitir registrar gestos sin entrenar una red neuronal desde cero |
| Salida de video | pyvirtualcam + controlador compatible | Separar la publicación de video del detector |
| Interfaz | PySide6 / Qt Quick (QML) | Escritorio, vista previa, bandeja y empaquetado en una misma tecnología; QML permite recarga en vivo durante el desarrollo |
| Persistencia | SQLite + archivos multimedia locales | Simplicidad, relaciones entre entidades y funcionamiento sin conexión |
| Pruebas | pytest | Pruebas del reconocimiento, persistencia y ciclo de vida |
| Empaquetado futuro | PyInstaller, sujeto a validación | Distribución de escritorio sin exigir Python al usuario final |

No fijar versiones de bibliotecas hasta verificar la compatibilidad de Python, MediaPipe, OpenCV y pyvirtualcam en Windows. Preferir una versión de Python y dependencias reproducibles con un archivo de bloqueo o requisitos fijados.

PySide6 es una propuesta, no un requisito definitivo. Si se elige React + TypeScript para la UI, mantener el motor Python separado y usar un canal IPC local con contratos tipados; evaluar Electron o Tauri solo después de validar la cámara virtual. No introducir un servidor HTTP ni una arquitectura distribuida si no aportan valor.

### 4.2 Configuración compartida entre motor e interfaz

Desde la Fase 1, definir un modelo tipado `AppSettings` y un servicio de configuración que permita cargar, validar y guardar ajustes. El motor recibirá una configuración validada al iniciar una sesión, independientemente de cómo la haya editado el usuario.

La configuración se persistirá en un archivo JSON local, ubicado en `%LOCALAPPDATA%\GestureStudio\settings.json` en Windows, con valores predeterminados y versión de esquema. Escribirlo de forma atómica y comunicar los errores de lectura o validación. En la Fase 3, SQLite se utilizará para paquetes, gestos y recursos. Los ajustes de aplicación podrán seguir utilizando JSON a través del mismo contrato de configuración.

Ejemplo del archivo y la configuración conocida del equipo de prueba:

```json
{
  "schemaVersion": 1,
  "input": {
    "deviceIndex": 1,
    "backend": "dshow",
    "width": 1280,
    "height": 720,
    "fps": 30,
    "fourcc": "MJPG",
    "mirror": true
  },
  "output": {
    "backend": "obs",
    "width": 1280,
    "height": 720,
    "fps": 30,
    "mode": "content_only",
    "backgroundColor": "#000000"
  }
}
```

El nombre y el identificador del dispositivo físico se conservarán si el backend permite obtenerlos. El índice anterior corresponde al equipo de prueba y puede cambiar al conectar o desconectar dispositivos. Los valores generales y los backends disponibles se validarán durante la implementación.

- El motor expondrá las operaciones de consultar dispositivos y capacidades disponibles, consultar y validar ajustes, iniciar y detener una sesión, y consultar su estado o errores. El adaptador de captura será responsable de identificar los dispositivos, y el de salida informará los backends y dispositivos compatibles que pueda detectar.
- En la Fase 1, una herramienta de consola podrá listar dispositivos, editar o seleccionar el archivo de configuración e iniciar el motor con esos ajustes. También se podrá editar el JSON directamente.
- En la Fase 4, los selectores y formularios de la aplicación de escritorio utilizarán el mismo servicio y las mismas operaciones, con validaciones idénticas. La interfaz podrá mostrar nombres de dispositivos, resoluciones y FPS disponibles y comunicar errores de apertura o incompatibilidad.
- Los cambios de dispositivo, resolución, FPS o formato se aplicarán al iniciar una nueva sesión de video. Los cambios compatibles con la sesión activa, como seleccionar un paquete, se aplicarán mediante las operaciones del motor previstas para fases posteriores.

Los ajustes de captura y salida serán independientes. Así se podrá detectar desde una webcam a una resolución y publicar el contenido en otra, conservando un formato constante durante cada sesión de salida.

## 5. Motor de reconocimiento

### 5.1 Seguimiento y formación de características

La webcam proporciona fotogramas al detector. MediaPipe devuelve landmarks (puntos de referencia), no una lista ilimitada de gestos personalizados ya reconocidos. Implementar una capa independiente que transforme estos datos en características comparables:

- Posiciones relativas al centro de la mano y normalización de escala.
- Ángulos entre articulaciones y distancias relativas.
- Número de manos presentes y lateralidad.
- Para dos manos, distancia, orientación y posición relativa entre ambas.
- Normalización de rotación cuando corresponda, sin eliminar diferencias de orientación que sean parte del gesto.
- Manejo explícito del espejo de la webcam y la diferencia entre mano izquierda y derecha.

No almacenar como plantilla las coordenadas absolutas de pantalla; producirían un reconocimiento demasiado dependiente de la posición de la persona.

### 5.2 Registro de gestos estáticos

Flujo propuesto:

1. El usuario crea un gesto, le da un nombre y elige una o dos manos.
2. La UI guía la colocación de las manos mediante una vista previa.
3. Se captura una serie de ejemplos de landmarks con pequeñas variaciones de posición, distancia e iluminación.
4. El motor normaliza y descarta ejemplos inválidos o redundantes.
5. Se genera o actualiza un clasificador del paquete activo.
6. El usuario prueba el gesto y lo compara con otros gestos registrados.
7. Asigna el contenido multimedia y guarda.

Como punto de partida, usar varias capturas independientes (por ejemplo, 10–30 ejemplos válidos distribuidos en distintas poses de la misma señal), no cientos de fotogramas idénticos de una sola captura. Esta cantidad es ajustable según los resultados.

Probar primero un método basado en distancia a ejemplos (p. ej., vecinos cercanos, k-NN) o prototipos. Evaluar alternativas como SVM o clasificadores supervisados livianos si se demuestra necesario. La salida será una puntuación de similitud o confianza según el método; no presentarla como probabilidad calibrada si no lo es.

### 5.3 Rechazo y estabilidad

El detector no debe activar un gesto solamente porque sea el más parecido. Debe existir un resultado desconocido o sin gesto.

- Umbral configurable de similitud y margen mínimo entre las mejores coincidencias.
- Rechazo cuando falten manos o landmarks requeridos.
- Captura de ejemplos negativos (posición neutral y gestos que no deben activar contenido).
- Estabilización temporal para evitar parpadeos entre gestos.
- Cooldown, duración mínima de activación y comportamiento de retorno al estado neutral.
- Diagnóstico de conflictos entre gestos similares del mismo paquete.

Los valores iniciales deben ajustarse con pruebas, no asumirse universales. El usuario debe poder probar y volver a registrar un gesto sin perder su asignación multimedia.

### 5.4 Gestos dinámicos y faciales (etapa posterior)

Los gestos dinámicos requieren registrar secuencias, no solamente poses. Incorporar ventanas temporales de landmarks y evaluar comparación de secuencias (por ejemplo DTW) o un clasificador temporal local. Definir inicio, final y duración de las muestras.

Las expresiones faciales pueden extraer características propias del rostro. Diferenciar expresiones, movimiento de cabeza y señales combinadas con manos. Conservar un contrato común de detección, pero usar estrategias y modelos de características adecuados a cada modalidad.

## 6. Gestos, imágenes y perfiles

**Decisión (2026-12-21):** se reemplaza el concepto de «paquete» autocontenido por tres entidades independientes. Los gestos y las imágenes son globales; los perfiles solo guardan relaciones.

- **Catálogo de gestos:** todas las señales detectables. Los gestos de reglas del prototipo forman el catálogo inicial; los gestos registrados por ejemplos (fase 2) se añaden al mismo catálogo y se tratan igual.
- **Biblioteca de imágenes:** archivos multimedia copiados a una carpeta administrada por la aplicación. Inicialmente contiene todo `memes/`.
- **Perfil:** conjunto de asociaciones gesto → imagen y una imagen neutral. Dentro de un perfil cada gesto tiene como máximo una imagen; una imagen puede usarse para varios gestos y en varios perfiles (relación muchos a muchos en conjunto). El perfil inicial «Original» reproduce las asociaciones del prototipo, usando la primera variante donde había selección aleatoria.

Ejemplos de uso: perfil de memes de gatos, perfil para reacciones en streaming, perfil para videojuegos.

### Reglas

- Solo un perfil estará activo en el MVP.
- El mismo gesto puede mostrar imágenes distintas en cada perfil.
- Editar un perfil no afecta a otro. Desactivar un gesto o eliminar una imagen sí afecta a todos los perfiles que los usan.
- Un perfil puede crearse vacío o copiando otro, renombrarse y eliminarse (excepto el activo).
- Cambiar de perfil actualiza las asociaciones y el contenido neutral de forma atómica, sin reiniciar la webcam ni la cámara virtual.
- Si no se reconoce ningún gesto, o el gesto no tiene imagen en el perfil activo, se muestra la imagen neutral del perfil o el color de fondo si no tiene.
- Eliminar una imagen muestra los perfiles y gestos que la usan y exige confirmación (`--force`) para desasociarla.
- Un cambio inválido en la biblioteca (por ejemplo, un archivo faltante) se rechaza y el motor conserva el perfil anterior.

### Modelo de datos

| Entidad | Campos relevantes |
| --- | --- |
| Gesture | id, name, detector (`rule` + regla; `examples` en la fase 2), enabled |
| GestureSample (fase 2) | id, gestureId, featureVersion, normalizedFeatures, capturedAt |
| Image | id, name, file (ruta relativa a la carpeta multimedia) |
| Profile | id, name, neutralImageId, bindings (gestureId → imageId) |
| Library | schemaVersion, activeProfileId, gestures, images, profiles |
| AppSettings | input, output, detection (ver sección 4.2) |

Implementación actual: `library.json` y la carpeta `media/` en `%LOCALAPPDATA%\GestureStudio`, escritos de forma atómica por `LibraryService` (`src/gesture_studio/library.py`). El motor vigila el archivo y aplica los cambios en caliente. SQLite queda como opción si el volumen de muestras lo requiere. Mantener el modelo independiente de los widgets y de las clases de MediaPipe. Los vectores deben incluir versión de características; si cambia su formato, migrarlos cuando sea posible o solicitar una nueva captura.

### Importación y exportación

Proponer un archivo ZIP con extensión propia, por ejemplo `.gesturepack`.

```text
example.gesturepack
├── manifest.json
├── gestures.json
├── samples.json
└── assets/
    ├── neutral.png
    └── reaction.png
```

El manifiesto debe especificar la versión del formato. Importar como un nuevo paquete por defecto; resolver colisiones con IDs nuevos. Validar tipos, tamaños, rutas relativas, archivos faltantes y límites de descompresión. Rechazar rutas fuera de la carpeta de destino, archivos ejecutables y contenido inesperado. Nunca ejecutar código suministrado por un paquete.

## 7. Renderizador y cámara virtual

### 7.1 Salida independiente

La captura física se utilizará para reconocer gestos; no implica que la imagen de la persona deba entrar en OBS.

Modos de salida previstos:

1. **Solo contenido (predeterminado):** imagen o animación asignada al gesto, centrada y escalada sin deformación.
2. **Webcam + contenido (opcional):** composición sobre el video real.
3. **Fondo configurable:** color sólido, chroma key o transparencia cuando el controlador y OBS soporten el formato necesario.

La transparencia no debe darse por garantizada en todos los controladores. Si no está soportada, utilizar un fondo configurable o chroma key.

### 7.2 Integración

- Implementar una interfaz `VideoOutput` con operaciones de inicio, envío de fotogramas y detención.
- Crear primero un adaptador para pyvirtualcam con backend seleccionable.
- En Windows, validar Unity Capture como dispositivo independiente de la cámara virtual de salida de OBS. No asumir que pyvirtualcam instala o crea un controlador por sí mismo.
- Mantener una resolución y formato constantes durante cada sesión.
- Configuración inicial propuesta: 640×480 o 1280×720, 30 FPS de salida.
- Separar frecuencia de detección y frecuencia de publicación para reducir el consumo de CPU; repetir el último fotograma cuando sea necesario.
- Liberar dispositivos correctamente ante errores, desconexión o cierre.

OBS deberá poder añadir Gesture Studio como dispositivo de captura y recibir la salida sin que la ventana de la aplicación esté visible. La prueba debe incluir el escenario de juego a pantalla completa y escritorio de un solo monitor.

## 8. UX/UI

Diseño de escritorio original, orientado a una configuración rápida y a la ejecución en segundo plano.

**Modo streamer y rendimiento:** la UI permite cubrir las vistas de cámara manualmente o mediante OBS WebSocket local, consultando las fuentes activas de la escena de programa y los monitores de la ventana. Un estado desconocido o una desconexión mantiene la vista cubierta. La salida virtual conserva su configuración. La opción de rendimiento muestra CPU y RAM del proceso tanto en la ventana como en la bandeja; las mediciones son informativas y se actualizan cada segundo.

**Ejecución en bandeja:** destruir el motor QML y sus proveedores de imágenes al cerrar la ventana hacia la bandeja; conservar el controlador, el motor de reconocimiento, el perfil y los ajustes. Al restaurar, construir una nueva interfaz dentro del mismo proceso. Preservar temporalmente la interfaz cuando exista un diálogo de edición o registro activo para evitar perder cambios en curso.

### Panel principal

- Vista previa opcional de la cámara física y de la salida procesada.
- Selector del paquete activo.
- Estado de reconocimiento y nombre del gesto actual.
- Botón iniciar/detener motor.
- Estado de la webcam y cámara virtual; diagnóstico visible cuando falte un controlador.

### Gestor de paquetes

- Listado de paquetes y contenido neutral.
- Crear, duplicar, importar, exportar, editar y eliminar.
- Seleccionar el paquete activo.
- Vista de tarjetas con nombre, número de gestos y miniatura.

### Editor de gestos

- Listado con miniaturas, nombre, estado y tipo de señal.
- Asistente de registro: preparación → captura → validación → prueba → asignación.
- Indicador de muestras válidas, vista de landmarks y alertas de gestos similares.
- Selector y vista previa del recurso multimedia.
- Configuración avanzada de sensibilidad, duración y cooldown.
- Guardar o descartar cambios sin alterar el paquete activo hasta confirmar.

### Biblioteca multimedia

- Importar recursos desde el equipo.
- Previsualizar y reutilizar un recurso en distintos gestos.
- Mostrar referencias antes de eliminar archivos.
- Copiar recursos a almacenamiento administrado por la aplicación para evitar perderlos cuando se muevan los originales.

### Ajustes

- Dispositivo de entrada y salida.
- Resolución, FPS, espejo, modo de fondo y encuadre.
- Inicio automático (opcional y desactivado por defecto).
- Idioma, posibilidad de iniciar minimizado y diagnóstico de rendimiento.

### Bandeja del sistema

- Estado: activo, pausado o error.
- Iniciar/detener, cambiar paquete, abrir editor y salir.
- Cerrar la ventana principal puede minimizar a la bandeja previa configuración.
- La opción Salir debe detener las tareas y liberar la webcam.
- Nunca ocultar si la webcam se encuentra activa.

## 9. Organización propuesta del repositorio

Adaptar esta estructura al código real existente; no mover todo de golpe.

```text
gesture-studio/
├── src/gesture_studio/
│   ├── app/               # Arranque y coordinación
│   ├── domain/            # Entidades y contratos
│   ├── capture/           # Webcam y frame source
│   ├── tracking/          # Adaptador MediaPipe
│   ├── recognition/       # Características, matching y estado
│   ├── registration/      # Captura y validación de ejemplos
│   ├── packs/             # Paquetes e importación/exportación
│   ├── media/             # Carga y reproducción de recursos
│   ├── rendering/         # Composición de fotogramas
│   ├── output/            # Adaptadores de cámara virtual
│   ├── persistence/       # SQLite, archivos y migraciones
│   └── ui/                # Ventanas, vistas y controladores Qt
├── tests/
├── resources/
├── scripts/
├── docs/
├── pyproject.toml
└── README.md
```

La versión de referencia puede quedar temporalmente disponible como prototipo para comparar el comportamiento mientras se extraen componentes. No introducir dependencias circulares: UI, persistencia y adaptadores dependen de contratos del motor, no al revés.

## 10. Rendimiento, concurrencia y privacidad

- El procesamiento de video no puede bloquear el hilo de UI.
- Usar colas acotadas o un búfer del último fotograma; descartar cuadros atrasados en lugar de acumular latencia.
- Una sesión debe poseer la webcam; compartir los fotogramas con la vista previa y el registro de ejemplos.
- Suspender o limitar la vista previa cuando no se utilice, conservando el motor activo.
- Evitar decodificar imágenes en cada fotograma; cargar recursos al activar un paquete.
- Medir latencia de detección a salida, FPS efectivos, CPU y memoria con el juego en ejecución.
- Como objetivo provisional, evaluar 10–20 detecciones por segundo y 30 FPS de publicación, ajustándolo al hardware sin afectar innecesariamente el gameplay.
- No enviar fotogramas ni landmarks a servicios externos. Por defecto, guardar ejemplos derivados de landmarks, no fotos ni videos de la persona.
- Los landmarks también pueden ser datos sensibles: permitir eliminar ejemplos y explicar que se incluyen al exportar los paquetes. No exportar configuración privada, cámara física ni rutas absolutas.

## 11. Roadmap de implementación

### Fase 0 — Auditoría y ejecución de referencia (completada)
- [x] Revisar código, dependencias, estructura de gestos, modelos y archivos multimedia existentes.
- [x] Configurar `.venv` con Python 3.13.3 en Windows, instalar requisitos y verificar importaciones, modelos con fotograma sintético y carga multimedia.
- [ ] Revisar licencia y permisos del código, modelos y recursos antes de distribuir modificaciones (omitido por indicación del usuario en esta etapa).
- [x] Reproducir la detección original en Windows y documentar cómo ejecutarla. El usuario confirmó la prueba con `--camera 1`.
- [x] Probar la salida de obs_overlay.py como dispositivo de captura en OBS. Confirmación manual del usuario; OBS registró la fuente `OBS Virtual Camera` a 1280 × 720, 30 FPS y NV12.
- Medir CPU, FPS y latencia iniciales como referencia (omitido por decisión del usuario).

**Criterio de salida:** existe una prueba funcional de webcam → reconocimiento → cámara virtual → OBS.

### Fase 1 — Motor modular y salida (implementada)
- [x] Extraer captura, tracking, reconocimiento por reglas, renderizado y adaptador de salida (`src/gesture_studio/`). Los prototipos reutilizan las reglas, el catálogo y el renderizado extraídos.
- [x] Implementar modo solo contenido y recurso neutral (`output.mode`, `output.neutral`, `output.backgroundColor`).
- [x] Implementar el modelo `AppSettings`, el servicio de configuración JSON y las operaciones de dispositivos y estado de sesión descritas en la sección 4.2 (`Engine.start/stop/status/request_stop`, `probe_devices`, `probe_outputs`).
- [x] Exponer dichas operaciones mediante una herramienta de consola (`studio.py devices|outputs|config|run`).
- [x] Implementar ejecución sin interfaz y apagado controlado. Hilos separados de captura (último fotograma), detección (`detection.fps`) y publicación (`output.fps`); reconexión de la webcam sin detener la salida.
- [ ] Añadir pruebas de contratos y manejo de errores (aplazado por decisión del usuario para acelerar la entrega).

**Criterio de salida:** un proceso sin ventanas publica contenido variable por gesto y libera correctamente los dispositivos al salir.

**Resultados (2026-12-21):** verificado con hardware una sesión de 10 s con webcam índice 1 y `OBS Virtual Camera` en `content_only`: captura, detección y publicación a 30 FPS, parada en 0,6 s y webcam reabrible después. Con dispositivos simulados se verificaron ambos modos de salida, la reconexión tras perder la webcam y la liberación de recursos. El usuario confirmó en OBS, con `studio.py run --camera 1`, que el contenido cambia según el gesto: criterio de salida cumplido. Pendiente: sesiones prolongadas y pruebas automatizadas.

### Fase 2 — Perfiles y reconocimiento personalizado (implementada)
- [x] Catálogo global de gestos, biblioteca de imágenes y perfiles gesto → imagen (sección 6), con el contenido del prototipo como catálogo y perfil iniciales.
- [x] Cambio del perfil activo en caliente sin reiniciar la cámara virtual; consola `studio.py library|gestures|images|profiles` y `run --profile`.
- [x] Diseñar el vector de características versionado y el formato de muestras (`features.py`, versión 1; muestras en `library.json`, ejemplos negativos con `gestureId` `default`).
- [x] Implementar captura guiada de ejemplos estáticos (`registration.SampleRecorder`, reutilizable por la UI; ventana `gestures record`).
- [x] Desarrollar clasificador local, rechazo y estabilización (`examples.ExampleClassifier`: k-NN, umbral automático por gesto, ejemplos negativos, margen contra ambigüedad; estabilizador existente).
- [x] Probar reconocimiento con ejemplos que no se hayan usado para configurarlo (`gestures check` con validación dejando una muestra fuera; evaluación sintética, ver resultados).
- [x] Exponer diagnóstico de similitud y colisiones (`gestures check`, `gestures test`, línea de estado de `run`, `EngineStatus.match_*`).

**Criterio de salida:** registrar al menos tres gestos nuevos, asignarles imágenes en un perfil y reconocerlos sin editar el código fuente. Verificado con dispositivos simulados: dos perfiles asignan imágenes distintas a un mismo gesto y se intercambian sin detener la salida.

**Resultados (2026-12-21), simulados salvo indicación:**
- Ajuste con un modelo cinemático de mano sintético (variación de articulaciones, giro, inclinación, escala, posición y ruido) con 3 gestos registrados (20 muestras) y 9 poses: con poses nuevas no usadas en el registro, 99,6 % reconocidas y 1,3 % de falsas activaciones con poses no registradas, sin ejemplos negativos; con la mano contraria, mismo resultado. Gestos de dos manos reconocidos al 100 % y rechazados con manos separadas u otra forma. `handedness=right` rechaza la mano izquierda.
- Constantes elegidas por esa evaluación: factor de umbral 1,75 sobre el percentil 90 de la dispersión interna, peso de orientación 1,0, margen 1,15. Deben revisarse con datos reales.
- Flujo completo con tracker simulado: `gestures create/record/record-negative/check`, asignación en un perfil, reconocimiento en el motor, rechazo de poses desconocidas (decide la regla), gesto nuevo aplicado en caliente y desactivación.
- Hardware: tipos de resultado reales de MediaPipe compatibles; sesión de 8 s con webcam índice 1 y OBS Virtual Camera con gestos por ejemplos cargados a 30 FPS de captura, detección y salida.
- Pendiente: registrar y probar gestos reales con la webcam del usuario (aplazado por el usuario hasta tener la interfaz), recalibrar umbrales con datos reales y pruebas automatizadas.

### Fase 3 — Persistencia, importación y exportación (exportar/importar implementado)

**Decisión (2026-12-22):** el usuario aplaza esta fase y prioriza la aplicación de escritorio. La fase 4 no depende de ella; exportar/importar se añadirá después como acciones de la página Perfiles.

**Decisión (2026-12-23):** se implementan los paquetes `.gesturepack` con una tienda en GitHub. La tienda oficial es un repositorio aparte, `CesarXiu/gesture-studio-store` (`index.json` + `previews/` + `packs/`, generado con `studio.py packs store`); la app admite además otras fuentes: repositorios, carpetas y releases de GitHub, un `index.json` en cualquier URL HTTPS y enlaces directos a paquetes. Un paquete es un perfil con sus imágenes, gestos asignados y ejemplos de gestos propios; importar siempre crea un perfil nuevo y guarda su origen (`Profile.pack`) para marcar «Instalado» o «Nueva versión». Módulos: `packs.py` (formato, exportar, importar validado, generar la tienda), `packsource.py` (fuentes y descargas), `ui/store.py` + `PacksPage.qml` + `ExportDialog.qml`.

**Resultados (2026-12-23, simulados y estáticos):** exportar el perfil del usuario dio un paquete de 1,6 MB (13 gestos, 14 imágenes, 40 ejemplos) sin rutas locales; importarlo en una biblioteca temporal creó el perfil y reutilizó las 13 imágenes idénticas; reimportarlo no duplicó gestos ni imágenes. Se rechazaron sin tocar la biblioteca un ZIP con `../`, un ejecutable, un paquete sin manifiesto, un archivo que no es ZIP, otra versión de formato, imágenes falsas y un ZIP de 250 MB comprimido. Las fuentes se probaron con respuestas de GitHub simuladas (índice, carpeta `packs/`, solo releases, repositorio inexistente, hash incorrecto). Interfaz sin pantalla: listado, instalación con oferta de activarlo, fuentes y exportación. Pendiente: probar con el repositorio real de la tienda y con red real, y asociar `.gesturepack` al hacer doble clic (con el instalador).

**Decisión (2026-12-23):** una instalación nueva empieza vacía (gestos incluidos + «Mi perfil» sin imágenes) y el asistente inicial ofrece los paquetes de la tienda, con «Continuar sin paquetes»; los memes de `memes/` pasan a ser el paquete `original` de la tienda (`library init --original` conserva el perfil heredado para trabajar sin red). Actualizar un paquete reemplaza en su sitio el perfil instalado (`import_pack(replace_profile=…)`) cuando la versión publicada es mayor; exportar un perfil que vino de un paquete conserva su id. **Resultados (simulados):** biblioteca nueva vacía; el asistente lista la tienda simulada, instala y activa el primer paquete y elimina «Mi perfil» sin tocar; sin red muestra el aviso y permite continuar; actualizar el perfil `original` de 1.0.0 a 1.1.0 lo reemplazó en su sitio, conservando el nombre y el perfil activo.

**Decisión (2026-12-23, revisión):** la biblioteca nueva no tiene perfiles (`activeProfileId` nulo); el motor publica solo el fondo hasta que se instala o crea el primer perfil, que se activa automáticamente. Los gestos sin imagen muestran un emoji genérico. «Girar en la silla» (`spinCat`) sale del catálogo de la aplicación (se conserva la regla para los prototipos). La tienda `CesarXiu/gesture-studio-store` está publicada con «Gatos clásicos» 1.0.0 (11 gestos, sin «Like» ni el vídeo). **Resultados:** con red real, la tienda se lista, se descarga verificando el SHA-256 y se instala; con cámara y salida simuladas, el motor arranca sin perfil y aplica en caliente el paquete al instalarlo.

**Decisión (2026-12-23, menú):** Gestos e Imágenes dejan de ser secciones: todo se hace desde **Perfiles** (tarjetas de perfil, cuadrícula de gestos del perfil elegido con «Nuevo gesto», ventana del gesto con su imagen en ese perfil y sus ajustes globales; las imágenes se añaden y eliminan desde el selector). «Poses a ignorar» pasa a Ajustes → Avanzado. Menú: Inicio · Perfiles · Paquetes · Ajustes · Acerca de. El modelo de datos no cambia (gestos e imágenes siguen siendo globales). **Resultados (sin pantalla):** capturas de Perfiles vacío, con perfil, ventana del gesto y selector de imágenes sin errores de QML.

**Decisión (2026-12-23, distribución):** la aplicación se distribuye con un instalador de Inno Setup (por usuario, sin administrador; `dist\GestureStudio-<versión>-setup.exe`) sobre una carpeta de PyInstaller, publicado como release de GitHub en `CesarXiu/gesture-studio` desde la v0.1.0. Sin firma de código por ahora (aviso de SmartScreen). **Resultados:** el ejecutable empaquetado abre la interfaz y el asistente; una prueba empaquetada cargó los modelos de manos y cara y procesó un fotograma; el instalador se instaló en silencio, la app instalada arrancó y la desinstalación quitó carpeta, acceso y registro. La cámara física y OBS con la app instalada quedan para la prueba del usuario.

- [ ] Migraciones del esquema de `library.json` (o paso a SQLite si el volumen de muestras lo requiere).
- [x] Operaciones CRUD de perfiles, gestos (activar/renombrar) e imágenes (adelantado en la fase 2).
- [x] Carga y cambio del perfil activo (adelantado en la fase 2).
- [x] Exportación e importación validadas de perfiles con sus gestos, muestras e imágenes (`.gesturepack`), y tienda en GitHub con fuentes configurables.

### Fase 4 — Aplicación de escritorio (implementada)

**Decisión (2026-12-22):** UI en PySide6 (`PySide6-Essentials` 6.12.1) en el mismo proceso que el motor. `ui/controller.py` es el único dueño del `Engine`; arranque/parada en hilos de trabajo; las páginas usan `LibraryService`, `SettingsService`, `SampleRecorder` y `ExampleClassifier` sin duplicar validaciones. La captura de ejemplos usa los fotogramas de la sesión (`Engine.last_recognition`, `latest_camera_frame`), así que la webcam se abre una sola vez.

- [x] Construir panel principal (vistas previas de webcam y salida a ~15 fps solo con la página visible, iniciar/detener, perfil activo, gesto, similitud, FPS y errores), gestor de perfiles y editor de gestos.
- [x] Integrar registro visual (asistente: datos → captura guiada → prueba en vivo e imagen; regrabar, ejemplos negativos, sensibilidad, diagnóstico) y biblioteca multimedia (miniaturas, añadir, renombrar, eliminar con referencias).
- [x] Agregar ajustes (búsqueda de cámaras con miniatura, entrada, salida, detección, preferencias `app` de `AppSettings`), diagnóstico y bandeja (estado por color, iniciar/detener, cambiar perfil, abrir, salir liberando la webcam; cerrar oculta en la bandeja; instancia única; inicio con Windows).
- [ ] Probar minimización, cambio de perfil y recuperación ante desconexión con el usuario en su equipo.

**Resultados (2026-12-22):** con Qt sin pantalla y dispositivos simulados se recorrieron todas las páginas, el asistente creó un gesto con 20 ejemplos en ~15 s, lo reconoció en la prueba en vivo y lo asignó a una imagen; el motor lo aplicó en caliente; cambio de perfil desde el menú de la bandeja. En Windows: arranque minimizado en la bandeja e instancia única (la segunda termina y muestra la primera). Con hardware: la UI con webcam índice 1 y OBS Virtual Camera mostró ambas vistas previas a ~30 fps de captura/salida y liberó la webcam al detener. Pendiente: prueba del usuario, prueba con OBS minimizado durante un juego y empaquetado (fase 5).

**Decisión (2026-12-22, rediseño):** a petición del usuario la interfaz pasa de Qt Widgets a Qt Quick/QML (mismo PySide6, sin dependencias nuevas): diseño por tarjetas y más amigable, marca con los colores del logo (morado #8a3dee, naranja #f26a0c/#e4501a, amarillo #ffc542, marino #1b1b3d), asistente de primera configuración (detección de cámaras con foto y propuesta de la que da imagen, comprobación de la cámara virtual de OBS, preferencias de inicio; `app.setupDone`), ajustes simples con sección «Avanzado» y guardado automático, página «Acerca de» con nombre, logo y dedicatoria (texto pendiente del usuario, en `ui/about.py`) y modo `--dev` con recarga de QML al guardar. Python expone el estado y las acciones mediante `ui/backend.py`; el motor, el controlador y las validaciones no cambian. La integración con perfiles/escenas de OBS (obs-websocket) se deja para una ronda posterior por decisión del usuario.

**Resultados del rediseño (2026-12-22):** con Qt sin pantalla y cámara/motor simulados se revisaron capturas del asistente (elige la cámara con imagen y descarta la negra), las seis páginas y los diálogos; el flujo de nuevo gesto capturó 20 ejemplos en ~18 s, guardó el gesto, asignó la imagen, renombró, cambió la sensibilidad y lo eliminó; los ajustes se validan con `AppSettings` (un FPS de 999 se rechaza). En `--dev`, editar un `.qml` recargó la ventana conservando la página y editar un `.py` pidió el reinicio. Pendiente: prueba del usuario con su webcam y OBS en la nueva interfaz.

**Criterio de salida del MVP:** un usuario puede instalar/configurar la aplicación, registrar un gesto, asociarle una imagen, seleccionar un perfil y utilizarlo en OBS en segundo plano sin modificar código.

### Fase 5 — Estabilización y distribución
- [ ] Validar rendimiento mientras se ejecuta un juego.
- [ ] Añadir pruebas de sesiones prolongadas, recursos corruptos, importación y dispositivos ocupados.
- [ ] Empaquetar la aplicación, documentar controlador de video y validar en un Windows limpio.
- [ ] Preparar versiones y changelog.

### Fase 6 — Funcionalidad avanzada
- [ ] GIF y videos animados con reproducción independiente de la detección.
- [ ] Registro de expresiones faciales y gestos dinámicos.
- [ ] Atajos y automatización de paquetes.
- [ ] Composiciones avanzadas y otras plataformas según demanda.

## 12. Criterios de aceptación generales

- La salida de OBS sigue funcionando al minimizar la interfaz durante una sesión de prueba.
- Un gesto desconocido no activa automáticamente el recurso de un gesto registrado.
- Cambiar de paquete conserva la sesión de salida y cambia las asociaciones de manera consistente.
- Reiniciar la aplicación conserva paquetes, ejemplos, recursos y configuración.
- Exportar e importar un paquete en otra instalación recupera sus asociaciones y ejemplos sin depender de rutas originales.
- Al detener el motor o salir, otro programa puede abrir la webcam.
- Si no hay webcam, controlador o recurso válido, la aplicación no se cierra abruptamente y ofrece un diagnóstico útil.
- No se transmite información de la cámara a internet.
- Las pruebas de rendimiento documentan hardware, configuración, carga y resultados reales; no se promete una tasa de FPS que no se haya medido.

## 13. Directrices para Codex

1. Leer este documento y examinar el repositorio real antes de editar.
2. Avanzar fase a fase según el roadmap; no generar toda la arquitectura ni una UI completa en una sola tarea.
3. Reportar incompatibilidades, dependencias, restricciones de licencia y decisiones pendientes antes de una refactorización extensa.
4. Mantener un flujo ejecutable en cada fase, con commits pequeños y cambios reversibles.
5. No reemplazar el detector de referencia por un clasificador complejo antes de establecer una línea base funcional.
6. Separar lógica del dominio, adaptadores del sistema e interfaz. Evitar dependencias innecesarias y servicios remotos.
7. Añadir pruebas para cada funcionalidad, incluyendo ejemplos negativos y cambio de paquetes.
8. Documentar comandos de desarrollo para PowerShell, funcionamiento de los controladores y limitaciones conocidas.
9. No publicar ni reutilizar fuera de los permisos aplicables el código o recursos del repositorio de origen.
10. Actualizar el roadmap cuando se complete una fase o se tome una decisión técnica.

## 14. Decisiones abiertas

- Confirmar si el repositorio de referencia admite legalmente la reutilización y distribución prevista. Si no existe licencia o autorización suficiente, desarrollar una implementación independiente y usar recursos propios o autorizados.
- El flujo real de OBS está validado por el usuario en Windows con `OBS Virtual Camera`. Queda pendiente evaluar otros backends de salida y documentar el rendimiento.
- Tecnología de UI: decidido PySide6 + QML (2026-12-22). Pendiente: integración con OBS (cambiar de perfil según escena o perfil de OBS vía obs-websocket).
- Determinar si se necesita reconocimiento facial personalizado desde el MVP; se ha priorizado el registro estático de manos.
- Medir la precisión y el consumo del clasificador antes de elegir hiperparámetros, cantidades de muestras y FPS definitivos.
