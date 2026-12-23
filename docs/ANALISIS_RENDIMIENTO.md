# Gesture Studio — Análisis de memoria y rendimiento

**Fecha:** 23 de diciembre de 2026  
**Alcance:** diagnóstico y posibles optimizaciones. Las mediciones y experimentos se realizaron temporalmente, conservando el código de producción y los ajustes del usuario.

## 1. Resumen

El consumo de RAM se concentra en la inferencia de MediaPipe, los recursos multimedia cargados por el perfil y la infraestructura gráfica de Qt.

| Escenario medido | RAM residente | CPU total del equipo |
| --- | ---: | ---: |
| Motor Python sin interfaz a 720p y 30 FPS | 308,6 MB | 11,9 % |
| Aplicación iniciada directamente en la bandeja, motor activo | 370,0 MB | 12,5 % |
| Ventana de Inicio abierta y vistas previas activas | 509,3 MB | 14,6 % |
| Bandeja después de destruir la interfaz QML, motor activo | 452,4 MB | 11,2 % |

La descarga de QML recuperó **56,9 MB (11,2 %)** en esta prueba con el renderizador predeterminado. Tras cerrar la ventana, quedaron 82,4 MB por encima del inicio directo en bandeja. Parte de la infraestructura gráfica, las bibliotecas nativas, las cachés y las asignaciones reutilizables siguen presentes en el proceso.

La prueba previa, con el renderizador de software y muestras más breves, había obtenido 445 MB abiertos y 422 MB cerrados. La magnitud varía según el renderizador y el historial de uso.

La optimización inmediata con una buena relación entre esfuerzo y ahorro potencial es reducir la carga anticipada de recursos multimedia. Para recuperar más memoria al cerrar la ventana, conviene evaluar una separación del proceso de la interfaz QML y el proceso residente del motor.

## 2. Entorno y metodología

- Windows 11 Pro, versión 10.0.26300. AMD Ryzen 5 5600G, 6 núcleos y 12 procesadores lógicos.
- Python 3.13.3, MediaPipe 1.0.0, NumPy 2.5.1, OpenCV contrib 5.0.0.93, PySide6 Essentials 6.12.1, pyvirtualcam 0.15.0 y psutil 7.2.2.
- Configuración de referencia: entrada 1280 × 720 a 30 FPS, detección a 30 FPS y salida de solo contenido 1280 × 720 a 30 FPS.
- Biblioteca local existente: 13 gestos, 17 recursos, 60 muestras y 14 recursos asociados al perfil activo (13 imágenes y un video).
- RAM medida como conjunto de trabajo del proceso (RSS de psutil), en MB decimales. Es la métrica utilizada por el indicador de la aplicación.
- CPU normalizada respecto de los 12 procesadores lógicos. Un 11,9 % equivale aproximadamente a 1,43 procesadores lógicos utilizados por completo.
- Se compararon cuatro configuraciones del motor en procesos independientes, con webcam física y salida OBS Virtual Camera activas después de cerrar OBS. Tras 2,5 segundos de calentamiento, se tomaron seis muestras separadas por un segundo y se calculó la mediana.
- Se midió el escritorio en un mismo proceso, con el renderizador predeterminado de Qt, antes de abrir QML, con la ventana abierta y después de descargarla. Cada escenario tuvo cinco muestras tras estabilizarse.
- Se utilizaron fotogramas sintéticos para aislar modelos y recursos, y un adaptador experimental temporal para medir el detector de manos exclusivamente.

Estas mediciones son referencias breves. El conjunto de trabajo puede cambiar según el estado del sistema operativo y los recursos utilizados. Quedan por medir el consumo de memoria GPU, la latencia, la precisión con resoluciones alternativas y el rendimiento durante una transmisión y un videojuego simultáneos.

## 3. Consumo por componentes

Se cargaron sucesivamente dependencias, recursos, modelos y renderizador en un proceso nuevo. Se ejecutaron 35 inferencias con un fotograma sintético de 720p, sin abrir dispositivos físicos.

| Etapa acumulada | RAM residente | Variación respecto de la etapa anterior |
| --- | ---: | ---: |
| Python + psutil | 19,5 MB | — |
| Importar NumPy | 31,9 MB | +12,4 MB |
| Importar OpenCV | 41,3 MB | +9,4 MB |
| Importar MediaPipe | 88,9 MB | +47,6 MB |
| Importar demás módulos del motor | 89,9 MB | +1,0 MB |
| Cargar biblioteca y clasificador de ejemplos | 89,8 MB | −0,1 MB |
| Cargar recursos del perfil | 141,4 MB | +51,6 MB |
| Inicializar modelo de manos | 218,4 MB | +77,0 MB |
| Inicializar modelo facial | 249,3 MB | +30,9 MB |
| Crear fotograma de entrada | 252,7 MB | +3,4 MB |
| Calentar inferencia con 35 fotogramas | 259,9 MB | +7,2 MB |
| Inicializar y utilizar renderizador | 265,5 MB | +5,6 MB |
| Importar pyvirtualcam | 266,0 MB | +0,5 MB |
| Cerrar modelos y liberar recursos | 122,2 MB | −143,8 MB |

Los incrementos son variaciones observadas de RSS e incluyen posibles efectos de bibliotecas nativas y asignadores. El motor real con webcam y cámara virtual alcanzó 308,6 MB, aproximadamente 42,6 MB más que la prueba sintética completa. Esta diferencia comprende dispositivos, decodificación, buffers, hilos y procesamiento simultáneo, cuyo desglose individual no se determinó.

### 3.1. MediaPipe

[tracking.py](../src/gesture_studio/tracking.py) crea siempre un HandLandmarker para dos manos y un FaceLandmarker para un rostro, con matrices de transformación habilitadas.

- Los archivos de modelo pesan 7,82 MB para manos y 3,76 MB para rostro. La ejecución requiere más memoria por sus tensores, grafos y buffers.
- Inicializar ambos detectores añadió 107,9 MB de RSS sobre las dependencias ya importadas. El mayor incremento individual fue el modelo de manos (77,0 MB).
- Los hilos del proceso aumentaron de 43 a 79 al cargar manos y a 114 al cargar rostro, incluyendo hilos internos de inferencia.
- El método de procesamiento ejecuta ambos detectores sucesivamente por cada fotograma. También se calcula flujo óptico en todos los perfiles.

#### Experimento solo manos

En un proceso independiente se reemplazó temporalmente el adaptador por una variante que carga exclusivamente el detector de manos. La webcam y la salida virtual reales permanecieron activas.

| Adaptador | RAM mediana | CPU mediana | FPS efectivos de salida |
| --- | ---: | ---: | ---: |
| Manos y rostro | 308,6 MB | 11,9 % | 30,0 |
| Solo manos (experimental) | 272,3 MB | 10,0 % | 30,0 |
| Diferencia | −36,3 MB | −1,9 puntos porcentuales | 0 |

El experimento permitió recuperar **36,3 MB (11,8 %)**. Al prescindir del rostro, se pierden los gestos y comportamientos que dependen de sus landmarks.

Una optimización compatible con el producto sería cargar condicionalmente el detector facial según las necesidades del perfil. Debe estar disponible para gestos como silencio, mano en la cara, manos sobre la cabeza y giro de cabeza, y cuando lo requiera la composición de webcam más contenido. Cambiar a un perfil que necesite el rostro debería inicializarlo sin detener la salida virtual. También cabe ofrecer un modo explícito de manos exclusivamente.

### 3.2. Recursos multimedia del perfil

[ContentCache](../src/gesture_studio/rendering.py) decodifica todas las imágenes asociadas al perfil activo a matrices BGRA y abre los decodificadores de video al inicializar el perfil, anticipándose a un posible cambio de gesto.

Una segunda medición aisló esta carga:

| Operación | RAM residente | Variación |
| --- | ---: | ---: |
| Dependencias antes de decodificar recursos | 44,38 MB | — |
| Decodificar las 13 imágenes estáticas | 78,55 MB | +34,17 MB |
| Abrir un decodificador de video sin reproducir fotogramas | 96,39 MB | +17,84 MB |
| Cerrar video y descartar imágenes | 51,37 MB | −45,02 MB |

Tamaños exactos de las matrices de imágenes:

| Contenido | Memoria |
| --- | ---: |
| 13 imágenes BGRA originales | 30,18 MB |
| Las mismas imágenes ajustadas a salida de 1280 × 720, conservando proporción y sin ampliar las menores | 18,10 MB |
| Imagen neutral actual | 2,99 MB |
| Imagen individual más grande | 5,00 MB |

Preescalar todas las imágenes a la resolución de salida permitiría ahorrar **12,08 MB de matrices**. Cargar inicialmente solo la imagen neutral y mantener una caché acotada de las reacciones recientes evitaría conservar los 30,18 MB completos durante el estado inicial. La diferencia máxima inicial en los arrays sería de 27,19 MB, antes de incorporar otras reacciones a la caché.

El decodificador de video añadió 17,84 MB y 12 hilos al abrirse, aunque todavía no se reprodujera. Abrirlo en el momento en que se active el gesto de video y cerrarlo cuando deje de necesitarse evitaría ese coste en periodos de inactividad.

Durante un cambio de perfil la caché nueva se prepara mientras la anterior sigue publicando. Ambas pueden coexistir temporalmente, por lo que una caché grande también aumenta los picos de memoria.

La solución debería combinar caché limitada por bytes, imágenes a resolución adecuada y precarga asíncrona de las reacciones frecuentes. Debe comprobarse el tiempo de activación del primer fotograma de cada recurso antes de fijar un límite.

### 3.3. Clasificador de gestos personalizados

El clasificador de [examples.py](../src/gesture_studio/examples.py) trabaja con vectores normalizados. Con la biblioteca actual, sus matrices de ejemplos positivos y negativos ocupan **36 960 bytes (0,037 MB)**. La carga de biblioteca y generación del clasificador prácticamente no modificaron el RSS.

El reconocimiento personalizado tiene una contribución muy pequeña a la RAM actual. Si se incorporan miles de muestras, convendrá revisar el cálculo de umbrales automáticos, que genera matrices de distancias entre pares y cuya memoria aumenta cuadráticamente con la cantidad de ejemplos de un gesto.

### 3.4. Fotogramas, captura y renderizado

[CameraWorker](../src/gesture_studio/capture.py) conserva únicamente el fotograma más reciente. El motor utiliza hilos separados para captura, detección y publicación. Esto evita que se acumulen fotogramas atrasados en colas ilimitadas.

Un fotograma BGR de 1280 × 720 ocupa 2,76 MB. En 640 × 480 ocupa 0,92 MB. Además de captura y salida, MediaPipe necesita una conversión RGB y buffers internos. El controlador de webcam y la cámara virtual también utilizan memoria nativa adicional.

El renderizador ya reutiliza un lienzo precompuesto para imágenes estáticas en modo de solo contenido. En la prueba sintética se observaron un fotograma de entrada, un fondo y un lienzo de 2,76 MB cada uno, con el fotograma de salida referenciando ese lienzo.

En [engine.py](../src/gesture_studio/engine.py), el método _release libera modelos, dispositivos y cachés, pero los atributos de último fotograma de salida y último reconocimiento permanecen referenciados. Limpiarlos al detener la sesión puede recuperar alrededor del tamaño de un fotograma de salida, una mejora pequeña.

## 4. Configuraciones comparadas con dispositivos reales

| Configuración | Cámara efectiva | Salida | Detecciones/s | RAM mediana | CPU mediana | FPS de salida |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| Referencia, 30 detecciones/s | 1280 × 720 | 1280 × 720 | 30 | 308,6 MB | 11,9 % | 30,0 |
| Reducir exclusivamente detección a 15 | 1280 × 720 | 1280 × 720 | 15 | 308,9 MB | 7,8 % | 30,0 |
| Solicitar entrada 640 × 480 | 640 × 360¹ | 1280 × 720 | 30 | 296,3 MB | 7,4 % | 30,0 |
| Reducir exclusivamente salida a 640 × 480 | 1280 × 720 | 640 × 480 | 30 | 301,2 MB | 11,1 % | 30,0 |

¹ La webcam negoció 640 × 360 pese a solicitar 640 × 480. La salida se conservó a 720p.

| Cambio | Diferencia de RAM | Diferencia de CPU |
| --- | ---: | ---: |
| Detección a 15 FPS | +0,3 MB (variación insignificante) | −4,1 puntos porcentuales |
| Cámara a 640 × 360 | −12,3 MB | −4,5 puntos porcentuales |
| Salida a 640 × 480 | −7,4 MB | −0,8 puntos porcentuales |

Reducir la frecuencia de detección tiene valor principalmente para disminuir el uso de CPU. La RAM casi no varía porque los modelos, imágenes y buffers continúan residentes. Con cinco fotogramas de estabilización, el tiempo aproximado para reunir cinco detecciones pasa de 167 ms a 333 ms al reducir de 30 a 15 detecciones/s, antes de incluir latencia adicional.

Reducir la resolución de entrada disminuye CPU y memoria, manteniendo la salida de contenido a 720p. Debe comprobarse la precisión de reconocimiento con las manos pequeñas o alejadas de la cámara antes de convertirlo en un valor predeterminado.

## 5. Por qué queda RAM al cerrar la ventana

La implementación de [Window](../src/gesture_studio/ui/app.py) destruye el QQmlApplicationEngine y sus proveedores de imágenes al cerrar hacia la bandeja. El motor, el controlador Python y los dispositivos permanecen activos. Al restaurar se construye una interfaz QML nueva.

El proceso importa Qt Widgets desde su inicio porque utiliza QApplication, QSystemTrayIcon y QMenu para funcionar en la bandeja. Abrir la ventana carga Qt Quick, controles, recursos gráficos y bibliotecas del renderizador. Destruir el motor QML libera sus objetos de interfaz, aunque las bibliotecas nativas y los asignadores pueden conservar páginas de memoria residentes durante la vida del proceso.

| Etapa del mismo proceso de escritorio | RAM mediana | CPU mediana | FPS de salida |
| --- | ---: | ---: | ---: |
| Iniciar directamente en bandeja y activar motor | 370,0 MB | 12,5 % | 29,7 |
| Abrir Inicio con vistas previas en directo | 509,3 MB | 14,6 % | 29,9 |
| Cerrar y descargar QML | 452,4 MB | 11,2 % | 29,8 |

En ese experimento se recuperaron 56,9 MB al cerrar, pero permanecieron 82,4 MB adicionales respecto del arranque directo en bandeja. Esa diferencia es una observación de RSS y su atribución precisa a cada biblioteca o asignación gráfica está pendiente.

La caché global de miniaturas en [common.py](../src/gesture_studio/ui/common.py) contiene QImage indexadas por ruta, fecha de modificación y tamaño de miniatura. La caché conserva las entradas al descargar QML y puede acumular variantes antiguas cuando se modifican archivos o tamaños solicitados.

Al abrir Inicio, la caché medía 5,04 MB y continuaba ocupando exactamente 5,04 MB tras destruir la ventana. Acotarla por bytes y vaciarla al cerrar la interfaz recuperaría esa memoria, especialmente con una biblioteca grande.

### Alternativa de arquitectura con procesos separados

Un proceso independiente que contenga la interfaz QML podría terminar completamente al cerrar la ventana, liberando también las bibliotecas y el estado gráfico de ese proceso. El motor y la bandeja se quedarían en el proceso residente. La comunicación se podría realizar mediante IPC local con contratos tipados para configuración, estado y acciones, usando un medio eficiente y acotado para las vistas previas.

Como referencia, el motor sin UI consumió 308,6 MB y la aplicación en bandeja antes de cargar QML alcanzó 370,0 MB. Si se mantiene Qt Widgets para la bandeja, una primera meta de separación sería acercarse a esos 370 MB al cerrar la interfaz, evitando parte de los 82,4 MB adicionales observados después de abrirla. Una bandeja residente más ligera podría acercarse aún más a la referencia del motor aislado.

Estos valores son objetivos de evaluación. La arquitectura de procesos separados todavía requiere una prueba, pues la memoria total podría aumentar mientras ambos procesos estén abiertos si duplican bibliotecas o buffers. También habría que asegurar el inicio de una sola instancia, la recuperación de la interfaz, el registro de gestos, las notificaciones y la comunicación de los cambios de estado sin duplicar la propiedad de la webcam.

## 6. Prioridades de optimización

| Prioridad | Optimización | Ahorro observado o potencial | Validación necesaria |
| --- | --- | --- | --- |
| 1 | Abrir videos solo al activar su gesto y liberar decodificadores inactivos | Un decoder añadió 17,84 MB y 12 hilos sin reproducir video | Latencia de activación y reproducción continua |
| 1 | Acotar caché de imágenes por bytes y conservar los recursos ajustados a salida | 30,18 MB de arrays actuales; preescalar ahorraría 12,08 MB, y una caché limitada podría recuperar una parte adicional | Primer acceso rápido, cambios de gesto y de perfil |
| 1 | Limitar caché de miniaturas y vaciarla al liberar QML | 5,04 MB retenidos después de abrir Inicio; puede crecer con la biblioteca | Regeneración al restaurar la interfaz |
| 2 | Cargar el detector facial condicionalmente o habilitar modo solo manos | 36,3 MB menos en el experimento de manos exclusivamente | Preservar gestos y composiciones que requieren rostro |
| 2 | Ofrecer entradas y tasas de detección más económicas para streaming | 15 detecciones/s redujo CPU 4,1 puntos; la cámara de menor resolución liberó 12,3 MB y redujo CPU 4,5 puntos | Precisión de landmarks y tiempo de respuesta |
| 3 | Separar la UI QML del proceso residente en bandeja | 82,4 MB de diferencia entre inicio en bandeja y después de usar QML | IPC, ciclo de vida, estabilidad y consumo conjunto |
| 4 | Limpiar el último fotograma y reconocimiento al detener motor | Hasta alrededor de 2,76 MB por fotograma de salida 720p | Apagado y reinicio normal |

Los ahorros potenciales pueden solaparse entre sí, en especial las estrategias de reducción de resolución y tamaño de la caché. Cada cambio requiere una medición nueva con el mismo perfil, resolución, modo de salida y renderizador.

## 7. Criterios para una implementación posterior

- Mantener la sesión de webcam y cámara virtual cuando se cierra o restaura la interfaz.
- Conservar la resolución y frecuencia de salida configuradas, incluidos 30 FPS a 720p.
- Verificar reconocimiento de gestos reales, gestos que utilizan el rostro, transparencia, reproducción de multimedia y cambios de perfil.
- Medir RAM y CPU antes y después de cada cambio, tanto con ventana abierta como en bandeja.
- Probar sesiones prolongadas y cambios repetidos de ventana, perfil y recursos para identificar acumulaciones de memoria.
- Medir la demora al activar recursos por primera vez y el comportamiento con un juego y OBS ejecutándose simultáneamente.

## Conclusión

Los aproximadamente 309 MB del motor sin interfaz tienen una explicación técnica concreta. MediaPipe representa la mayor carga fija, las imágenes y los decodificadores multimedia añaden memoria recuperable, y los vectores de gestos personalizados representan una parte mínima del consumo actual.

La descarga de QML ya reduce RAM y trabajo de previsualización. Las próximas optimizaciones de menor complejidad son la carga diferida de videos, el control de cachés y las imágenes ajustadas a la resolución de salida. Para recuperar una proporción mayor de la memoria residente después de usar la ventana, la separación de procesos merece una prueba propia. La carga condicional del modelo facial puede producir otro ahorro cuando el perfil permite operar únicamente con manos.
