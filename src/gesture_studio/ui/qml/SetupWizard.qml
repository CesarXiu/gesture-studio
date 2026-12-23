import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// First-run assistant: welcome -> camera -> OBS -> ready.
Rectangle {
    id: w
    property int step: 0
    property int camera: -1
    property bool launchAtLogin: false
    property bool startOnLaunch: true
    color: Theme.alpha("#05040f", 0.88)

    onVisibleChanged: if (visible) { step = 0; camera = -1 }
    onStepChanged: {
        if (step === 1 && backend.cameras.length === 0 && !backend.scanning) backend.scanCameras()
        if (step === 2 && backend.obsCheck.state !== "ok") backend.checkObs()
    }
    Connections {
        target: backend
        function onCamerasChanged() { if (w.camera < 0) w.camera = backend.suggestedCamera }
    }
    MouseArea { anchors.fill: parent }  // block clicks behind

    Rectangle {
        anchors.centerIn: parent
        width: Math.min(900, parent.width - 60)
        height: Math.min(660, parent.height - 60)
        radius: 28
        color: Theme.surface
        border.color: Theme.border

        ColumnLayout {
            anchors.fill: parent
            anchors.margins: 36
            spacing: 18

            RowLayout {
                Layout.fillWidth: true
                Row {
                    spacing: 8
                    Repeater {
                        model: 4
                        delegate: Rectangle {
                            required property int index
                            width: index === w.step ? 30 : 10; height: 10; radius: 5
                            color: index <= w.step ? Theme.yellow : Theme.surface2
                            Behavior on width { NumberAnimation { duration: 160 } }
                        }
                    }
                }
                Item { Layout.fillWidth: true }
                Txt { text: "Omitir"; color: Theme.muted; font.underline: skipMa.containsMouse
                      MouseArea { id: skipMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: backend.skipSetup() } }
            }

            StackLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                currentIndex: w.step

                // 0 welcome
                ColumnLayout {
                    spacing: 16
                    Item { Layout.fillHeight: true }
                    Image { source: backend.logoUrl; Layout.preferredWidth: 170; Layout.preferredHeight: 170; Layout.alignment: Qt.AlignHCenter; fillMode: Image.PreserveAspectFit; mipmap: true }
                    Txt { text: "¡Bienvenido a Gesture Studio!"; font.pixelSize: 32; font.bold: true; Layout.alignment: Qt.AlignHCenter }
                    Txt { text: "Haz un gesto frente a tu cámara y OBS mostrará la imagen que elijas.\nVamos a dejarlo listo en menos de un minuto."; color: Theme.textDim; font.pixelSize: 16; horizontalAlignment: Text.AlignHCenter; Layout.fillWidth: true }
                    Item { Layout.fillHeight: true }
                }

                // 1 camera
                ColumnLayout {
                    spacing: 12
                    Txt { text: "¿Cuál es tu cámara?"; font.pixelSize: 26; font.bold: true }
                    Txt { text: "Buscamos las cámaras de tu equipo. Elige la que muestra tu imagen."; color: Theme.textDim; Layout.fillWidth: true }
                    ScrollView {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        contentWidth: availableWidth
                        CameraPicker {
                            width: parent.width
                            selected: w.camera
                            onChosen: (i) => w.camera = i
                        }
                    }
                }

                // 2 OBS
                ColumnLayout {
                    spacing: 14
                    Txt { text: "Conecta con OBS"; font.pixelSize: 26; font.bold: true }
                    Txt { text: "Gesture Studio envía la imagen a OBS como si fuera una cámara."; color: Theme.textDim; Layout.fillWidth: true }
                    Repeater {
                        model: ["Abre OBS Studio.",
                                "En «Fuentes» pulsa + y elige «Dispositivo de captura de vídeo».",
                                "En «Dispositivo» elige «OBS Virtual Camera». (No pulses «Iniciar cámara virtual» en OBS.)"]
                        delegate: RowLayout {
                            required property string modelData
                            required property int index
                            Layout.fillWidth: true
                            spacing: 14
                            Rectangle {
                                width: 32; height: 32; radius: 16
                                gradient: Gradient {
                                    GradientStop { position: 0; color: Theme.purple }
                                    GradientStop { position: 1; color: Theme.orange }
                                }
                                Txt { anchors.centerIn: parent; text: index + 1; font.bold: true; color: "white" }
                            }
                            Txt { text: modelData; Layout.fillWidth: true; font.pixelSize: 15 }
                        }
                    }
                    Rectangle {
                        Layout.fillWidth: true
                        Layout.topMargin: 8
                        implicitHeight: 64
                        radius: Theme.radiusSmall
                        color: backend.obsCheck.state === "ok" ? Theme.alpha(Theme.ok, 0.12) : (backend.obsCheck.state === "error" ? Theme.alpha(Theme.error, 0.12) : Theme.surface2)
                        border.color: backend.obsCheck.state === "ok" ? Theme.ok : (backend.obsCheck.state === "error" ? Theme.error : Theme.border)
                        RowLayout {
                            anchors.fill: parent
                            anchors.margins: 14
                            spacing: 12
                            BusyIndicator { running: backend.obsCheck.state === "checking"; visible: running; implicitWidth: 28; implicitHeight: 28 }
                            Icon { visible: backend.obsCheck.state === "ok" || backend.obsCheck.state === "error"; glyph: backend.obsCheck.state === "ok" ? Theme.iCheck : Theme.iWarning; color: backend.obsCheck.state === "ok" ? Theme.ok : Theme.error; size: 18 }
                            Txt { text: backend.obsCheck.message || "Comprobando la cámara virtual…"; Layout.fillWidth: true; font.pixelSize: 14 }
                            GhostButton { text: "Probar otra vez"; compact: true; enabled: backend.obsCheck.state !== "checking"; onClicked: backend.checkObs() }
                        }
                    }
                    Txt { text: "Puedes seguir aunque falle: lo puedes arreglar luego en Ajustes."; color: Theme.muted; font.pixelSize: 12 }
                    Item { Layout.fillHeight: true }
                }

                // 3 ready
                ColumnLayout {
                    spacing: 14
                    Item { Layout.fillHeight: true }
                    Txt { text: "🎉"; font.pixelSize: 56; Layout.alignment: Qt.AlignHCenter }
                    Txt { text: "¡Todo listo!"; font.pixelSize: 32; font.bold: true; Layout.alignment: Qt.AlignHCenter }
                    Txt { text: "Ya puedes usar los gestos incluidos. Cuando quieras, crea los tuyos en «Gestos»."; color: Theme.textDim; horizontalAlignment: Text.AlignHCenter; Layout.fillWidth: true }
                    ColumnLayout {
                        Layout.maximumWidth: 520
                        Layout.alignment: Qt.AlignHCenter
                        Layout.topMargin: 10
                        AppSwitch { title: "Empezar a detectar al abrir la app"; checked: w.startOnLaunch; onToggled: (on) => w.startOnLaunch = on }
                        AppSwitch { title: "Iniciar con Windows"; checked: w.launchAtLogin; onToggled: (on) => w.launchAtLogin = on }
                    }
                    Item { Layout.fillHeight: true }
                }
            }

            RowLayout {
                Layout.fillWidth: true
                GhostButton { text: "Atrás"; glyph: Theme.iBack; visible: w.step > 0; onClicked: w.step-- }
                Item { Layout.fillWidth: true }
                Txt {
                    visible: w.step === 1 && w.camera < 0 && !backend.scanning
                    text: "Elige una cámara para continuar"
                    color: Theme.muted; font.pixelSize: 13
                }
                PrimaryButton {
                    text: w.step === 0 ? "Empezar" : (w.step === 3 ? "Ir a Gesture Studio" : "Siguiente")
                    enabled: w.step !== 1 || w.camera >= 0
                    implicitHeight: 48
                    onClicked: {
                        if (w.step < 3) w.step++
                        else backend.finishSetup(w.camera, w.launchAtLogin, w.startOnLaunch)
                    }
                }
            }
        }
    }
}
