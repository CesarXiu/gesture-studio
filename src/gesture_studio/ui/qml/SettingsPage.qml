import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts

Item {
    id: page
    readonly property bool dialogOpen: colorDialog.visible
    signal recordNegatives()
    readonly property var s: backend.settings
    property bool advanced: false
    readonly property var resolutions: [
        { text: "640 × 480", value: "640x480" }, { text: "1280 × 720 (HD)", value: "1280x720" },
        { text: "1920 × 1080 (Full HD)", value: "1920x1080" }]
    function set(section, key, value) { backend.setSetting(section, key, value) }
    function setRes(section, v) {
        const p = v.split("x")
        backend.setSize(section, parseInt(p[0]), parseInt(p[1]))
    }

    ColorDialog {
        id: colorDialog
        title: "Color de fondo"
        selectedColor: page.s.output ? page.s.output.backgroundColor : "#000000"
        onAccepted: page.set("output", "backgroundColor", selectedColor.toString().substring(0, 7))
    }

    ScrollView {
        id: scroll
        anchors.fill: parent
        contentWidth: availableWidth
        ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

        ColumnLayout {
            width: scroll.availableWidth - 64
            x: 32
            spacing: 20

            Item { Layout.preferredHeight: 12 }
            PageHeader {
                title: "Ajustes"
                subtitle: "Los cambios se guardan solos."
            }

            Rectangle {
                visible: backend.restartNeeded
                Layout.fillWidth: true
                implicitHeight: 60
                radius: Theme.radiusSmall
                color: Theme.alpha(Theme.yellow, 0.12)
                border.color: Theme.alpha(Theme.yellow, 0.5)
                RowLayout {
                    anchors.fill: parent
                    anchors.margins: 12
                    Icon { glyph: Theme.iRefresh; color: Theme.yellow }
                    Txt { text: "Reinicia la detección para aplicar los cambios (OBS dejará de recibir imagen un par de segundos)."; Layout.fillWidth: true; font.pixelSize: 13 }
                    PrimaryButton { text: "Reiniciar ahora"; onClicked: backend.applyRestart() }
                }
            }

            // ---- camera
            Card {
                Layout.fillWidth: true
                title: "Cámara"
                subtitle: "Ahora: Cámara " + (page.s.input ? page.s.input.deviceIndex : "?") + (backend.status.running ? " · en uso" : "")
                CameraPicker {
                    Layout.fillWidth: true
                    selected: page.s.input ? page.s.input.deviceIndex : -1
                    onChosen: (i) => backend.chooseCamera(i)
                }
                AppSwitch {
                    title: "Imagen en espejo"
                    description: "Como un selfie: tu mano derecha aparece a la derecha."
                    checked: page.s.input ? page.s.input.mirror : true
                    onToggled: (on) => page.set("input", "mirror", on)
                }
            }

            // ---- OBS
            Card {
                Layout.fillWidth: true
                title: "OBS"
                subtitle: "En OBS: Fuentes → + → Dispositivo de captura de vídeo → «OBS Virtual Camera». No pulses «Iniciar cámara virtual» en OBS."
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 12
                    GhostButton { text: "Probar conexión"; glyph: Theme.iLink; enabled: backend.obsCheck.state !== "checking"; onClicked: backend.checkObs() }
                    Txt {
                        Layout.fillWidth: true
                        text: backend.obsCheck.message
                        font.pixelSize: 13
                        color: backend.obsCheck.state === "ok" ? Theme.ok : (backend.obsCheck.state === "error" ? Theme.error : Theme.muted)
                    }
                }
                Txt { text: "Qué se envía a OBS"; color: Theme.muted; font.pixelSize: 12; Layout.topMargin: 4 }
                Segmented {
                    model: [{ text: "Solo la imagen del gesto", value: "content_only" }, { text: "Mi cámara + la imagen", value: "webcam_overlay" }]
                    current: page.s.output ? page.s.output.mode : ""
                    onPicked: (v) => page.set("output", "mode", v)
                }
                Txt { text: "Cuando no haces ningún gesto"; color: Theme.muted; font.pixelSize: 12; Layout.topMargin: 4 }
                Segmented {
                    model: [{ text: "Imagen neutral del perfil", value: "asset" }, { text: "Solo el color de fondo", value: "background" }]
                    current: page.s.output ? page.s.output.neutral : ""
                    onPicked: (v) => page.set("output", "neutral", v)
                }
                Txt { text: "Color de fondo"; color: Theme.muted; font.pixelSize: 12; Layout.topMargin: 4 }
                Row {
                    spacing: 10
                    Repeater {
                        model: [{ c: "#000000", t: "Negro" }, { c: "#00ff00", t: "Verde (chroma)" }, { c: "#0000ff", t: "Azul (chroma)" }, { c: "#ffffff", t: "Blanco" }, { c: "#1b1b3d", t: "Marino" }]
                        delegate: Rectangle {
                            required property var modelData
                            readonly property bool on: page.s.output && page.s.output.backgroundColor.toLowerCase() === modelData.c
                            width: 38; height: 38; radius: 19
                            color: modelData.c
                            border.width: on ? 3 : 1
                            border.color: on ? Theme.yellow : Theme.border
                            ToolTip.visible: swMa.containsMouse
                            ToolTip.text: modelData.t
                            MouseArea { id: swMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: page.set("output", "backgroundColor", modelData.c) }
                        }
                    }
                    GhostButton { text: "Otro…"; compact: true; onClicked: colorDialog.open() }
                }
            }

            // ---- app
            Card {
                Layout.fillWidth: true
                title: "Modo streamer"
                subtitle: "Oculta la vista previa de la webcam cuando compartes tu pantalla. Los gestos y la salida configurada hacia OBS siguen funcionando."
                AppCombo {
                    Layout.fillWidth: true
                    model: [{ text: "Desactivado", value: "off" }, { text: "Automático (OBS WebSocket)", value: "auto" }, { text: "Siempre activo", value: "always" }]
                    current: page.s.app ? page.s.app.streamerMode : "off"
                    onPicked: (v) => page.set("app", "streamerMode", v)
                }
                ColumnLayout {
                    visible: page.s.app && page.s.app.streamerMode === "auto"
                    Layout.fillWidth: true
                    spacing: 10
                    Txt { text: "En OBS, activa el servidor en Herramientas → Configuración del servidor WebSocket e introduce sus ajustes aquí. La webcam queda cubierta mientras la conexión no esté disponible."; color: Theme.muted; font.pixelSize: 13; Layout.fillWidth: true }
                    RowLayout {
                        Layout.fillWidth: true
                        Txt { text: "Puerto" }
                        SpinBox { from: 1; to: 65535; editable: true; value: page.s.app ? page.s.app.obsPort : 4455; onValueModified: page.set("app", "obsPort", value) }
                        AppTextField {
                            Layout.fillWidth: true
                            placeholderText: "Contraseña WebSocket de OBS"
                            echoMode: TextInput.Password
                            text: page.s.app ? page.s.app.obsPassword : ""
                            onEditingFinished: page.set("app", "obsPassword", text)
                        }
                    }
                    Txt { text: backend.streamerStatus; color: backend.streamerCovered ? Theme.warn : Theme.ok; font.pixelSize: 13; Layout.fillWidth: true }
                }
            }

            Card {
                Layout.fillWidth: true
                title: "Aplicación"
                AppSwitch {
                    title: "Mostrar rendimiento"
                    description: "CPU y memoria de Gesture Studio en una etiqueta flotante y en la bandeja del sistema."
                    checked: page.s.app ? page.s.app.showPerformance : false
                    onToggled: (on) => page.set("app", "showPerformance", on)
                }
                AppSwitch {
                    title: "Iniciar con Windows"
                    description: "Gesture Studio se abre en la bandeja al encender el equipo."
                    checked: page.s.app ? page.s.app.launchAtLogin : false
                    onToggled: (on) => page.set("app", "launchAtLogin", on)
                }
                AppSwitch {
                    title: "Empezar a detectar al abrir"
                    description: "Enciende la cámara y la salida a OBS en cuanto se abre la app."
                    checked: page.s.app ? page.s.app.startEngineOnLaunch : false
                    onToggled: (on) => page.set("app", "startEngineOnLaunch", on)
                }
                AppSwitch {
                    title: "Abrir minimizada"
                    description: "Empieza escondida junto al reloj, sin abrir la ventana."
                    checked: page.s.app ? page.s.app.startMinimized : false
                    onToggled: (on) => page.set("app", "startMinimized", on)
                }
                AppSwitch {
                    title: "Seguir funcionando al cerrar la ventana"
                    description: "La X esconde la ventana y la app sigue junto al reloj. Para cerrarla del todo usa «Salir» en su icono."
                    checked: page.s.app ? page.s.app.closeToTray : true
                    onToggled: (on) => page.set("app", "closeToTray", on)
                }
            }

            // ---- advanced
            Card {
                Layout.fillWidth: true
                hoverable: !page.advanced
                onClicked: page.advanced = true
                RowLayout {
                    Layout.fillWidth: true
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2
                        Txt { text: "Avanzado"; font.pixelSize: 16; font.bold: true }
                        Txt { text: "Resolución, fotogramas por segundo y detección. Normalmente no hace falta tocarlo."; color: Theme.muted; font.pixelSize: 13; Layout.fillWidth: true }
                    }
                    GhostButton { text: page.advanced ? "Ocultar" : "Mostrar"; compact: true; onClicked: page.advanced = !page.advanced }
                }
                GridLayout {
                    visible: page.advanced
                    Layout.fillWidth: true
                    columns: 2
                    columnSpacing: 24
                    rowSpacing: 12

                    Txt { text: "Resolución de la cámara" }
                    AppCombo { model: page.resolutions; current: page.s.input ? page.s.input.width + "x" + page.s.input.height : ""; onPicked: (v) => page.setRes("input", v) }
                    Txt { text: "FPS de la cámara" }
                    SpinBox { from: 5; to: 60; value: page.s.input ? page.s.input.fps : 30; editable: true; onValueModified: page.set("input", "fps", value) }
                    Txt { text: "Controlador de la cámara" }
                    AppCombo {
                        model: [{ text: "DirectShow (recomendado)", value: "dshow" }, { text: "Media Foundation", value: "msmf" }, { text: "Automático", value: "any" }]
                        current: page.s.input ? page.s.input.backend : ""
                        onPicked: (v) => page.set("input", "backend", v)
                    }
                    Txt { text: "Cámara virtual" }
                    AppCombo {
                        model: [{ text: "OBS Virtual Camera", value: "obs" }, { text: "Unity Capture", value: "unitycapture" }]
                        current: page.s.output ? page.s.output.backend : ""
                        onPicked: (v) => page.set("output", "backend", v)
                    }
                    Txt { text: "Resolución hacia OBS" }
                    AppCombo { model: page.resolutions; current: page.s.output ? page.s.output.width + "x" + page.s.output.height : ""; onPicked: (v) => page.setRes("output", v) }
                    Txt { text: "FPS hacia OBS" }
                    SpinBox { from: 10; to: 60; value: page.s.output ? page.s.output.fps : 30; editable: true; onValueModified: page.set("output", "fps", value) }
                    Txt { text: "Detecciones por segundo"; ToolTip.text: "Menos = menos CPU (útil mientras juegas)." }
                    SpinBox { from: 5; to: 60; value: page.s.detection ? page.s.detection.fps : 30; editable: true; onValueModified: page.set("detection", "fps", value) }
                    Txt { text: "Estabilidad (detecciones seguidas)" }
                    SpinBox { from: 1; to: 30; value: page.s.detection ? page.s.detection.stableFrames : 5; editable: true; onValueModified: page.set("detection", "stableFrames", value) }
                    Txt { text: "Volver a neutral tras (ms)" }
                    SpinBox { from: 0; to: 5000; stepSize: 100; value: page.s.detection ? page.s.detection.neutralFallbackMs : 600; editable: true; onValueModified: page.set("detection", "neutralFallbackMs", value) }
                    Txt { text: "Resolución para detectar" }
                    AppCombo {
                        model: [{ text: "640 px (ligera)", value: 640 }, { text: "960 px", value: 960 }, { text: "Completa de la cámara", value: 0 }]
                        current: page.s.detection ? page.s.detection.maxWidth : 640
                        onPicked: (v) => page.set("detection", "maxWidth", v)
                    }
                    Txt { text: "Detección de cara" }
                    AppCombo {
                        model: [{ text: "Solo si un gesto la usa", value: "auto" }, { text: "Siempre", value: "on" }]
                        current: page.s.detection ? page.s.detection.face : "auto"
                        onPicked: (v) => page.set("detection", "face", v)
                    }
                }
                Flow {
                    visible: page.advanced
                    Layout.fillWidth: true
                    spacing: 10
                    GhostButton {
                        text: "Poses a ignorar (" + backend.negatives + ")"; glyph: Theme.iRecord; compact: true
                        ToolTip.visible: hovered
                        ToolTip.text: "Graba poses normales (manos relajadas, teclado…) que NO deben activar tus gestos propios."
                        onClicked: page.recordNegatives()
                    }
                    GhostButton { text: "Restablecer avanzados"; glyph: Theme.iRefresh; compact: true; onClicked: confirm.ask("Restablecer", "¿Volver a los valores de fábrica de resolución, FPS y detección?", "Restablecer", () => backend.resetSettings()) }
                    GhostButton { text: "Repetir configuración inicial"; glyph: Theme.iPlay; compact: true; onClicked: backend.runSetupAgain() }
                    GhostButton { text: "Abrir carpeta de datos"; glyph: Theme.iFolder; compact: true; onClicked: backend.openDataFolder() }
                }
            }
            Item { Layout.preferredHeight: 20 }
        }
    }
}
