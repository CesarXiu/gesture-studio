import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// First-run assistant: welcome -> camera -> OBS -> packs -> ready.
// A new library is empty; step 3 offers the store packs (or continue without).
Rectangle {
    id: w
    property int step: 0
    property int camera: -1
    property bool launchAtLogin: false
    property bool startOnLaunch: true
    readonly property var store: backend.store
    readonly property bool anyInstalled: store.items.some(it => it.installed)
    readonly property int lastStep: 4
    color: Theme.alpha("#05040f", 0.88)

    onVisibleChanged: if (visible) { step = 0; camera = -1 }
    onStepChanged: {
        if (step === 1 && backend.cameras.length === 0 && !backend.scanning) backend.scanCameras()
        if (step === 2 && backend.obsCheck.state !== "ok") backend.checkObs()
        if (step === 3 && !store.loadedOnce && !store.loading) store.refresh()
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
                        model: w.lastStep + 1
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

                // 3 packs
                ColumnLayout {
                    spacing: 12
                    Txt { text: "Elige tus paquetes"; font.pixelSize: 26; font.bold: true }
                    Txt {
                        text: "Un paquete trae imágenes ya asignadas a los gestos. Instala los que quieras (el primero queda activo); podrás añadir más en «Paquetes»."
                        color: Theme.textDim; Layout.fillWidth: true
                    }
                    ListView {
                        id: packList
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        clip: true
                        spacing: 10
                        model: w.store.items
                        ScrollBar.vertical: ScrollBar {}
                        delegate: Rectangle {
                            id: row
                            required property var modelData
                            readonly property bool downloading: w.store.busy === modelData.url
                            width: packList.width
                            height: 92
                            radius: Theme.radiusSmall
                            color: modelData.installed ? Theme.alpha(Theme.ok, 0.08) : Theme.surface2
                            border.color: modelData.installed ? Theme.alpha(Theme.ok, 0.5) : Theme.border
                            RowLayout {
                                anchors.fill: parent
                                anchors.margins: 12
                                spacing: 14
                                Rectangle {
                                    Layout.preferredWidth: 68; Layout.preferredHeight: 68
                                    radius: 10; color: "#0f0d24"; clip: true
                                    Image { id: pimg; anchors.fill: parent; anchors.margins: 4; source: row.modelData.preview; fillMode: Image.PreserveAspectFit; asynchronous: true; sourceSize.height: 136 }
                                    Icon { anchors.centerIn: parent; visible: pimg.status !== Image.Ready; glyph: Theme.iStore; size: 24; color: Theme.muted }
                                }
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 2
                                    Txt { text: row.modelData.name; font.pixelSize: 16; font.bold: true; elide: Text.ElideRight; wrapMode: Text.NoWrap; Layout.fillWidth: true }
                                    Txt {
                                        Layout.fillWidth: true; color: Theme.muted; font.pixelSize: 12; elide: Text.ElideRight; wrapMode: Text.NoWrap
                                        text: [row.modelData.author ? "por " + row.modelData.author : "", row.modelData.gestures ? row.modelData.gestures + " gestos" : ""].filter(x => x).join(" · ")
                                    }
                                    Txt { text: row.modelData.description; visible: text !== ""; color: Theme.textDim; font.pixelSize: 13; elide: Text.ElideRight; wrapMode: Text.NoWrap; Layout.fillWidth: true }
                                }
                                Pill { visible: row.modelData.installed; text: "Instalado"; tint: Theme.ok; dot: true }
                                PrimaryButton {
                                    visible: !row.modelData.installed && !row.downloading
                                    enabled: w.store.busy === "" && row.modelData.safe
                                    text: "Instalar"; glyph: Theme.iAdd
                                    onClicked: {
                                        if (w.anyInstalled) w.store.installQuiet(row.modelData.url, row.modelData.sha256, row.modelData.source)
                                        else w.store.installAndActivate(row.modelData.url, row.modelData.sha256, row.modelData.source)
                                    }
                                }
                                ProgressBar { visible: row.downloading; Layout.preferredWidth: 120; from: 0; to: 1; value: w.store.progress; indeterminate: w.store.progress <= 0 }
                            }
                        }
                        // loading / empty / offline
                        Column {
                            anchors.centerIn: parent
                            visible: packList.count === 0
                            width: parent.width - 40
                            spacing: 10
                            BusyIndicator { running: w.store.loading; visible: running; anchors.horizontalCenter: parent.horizontalCenter }
                            Icon { visible: !w.store.loading; glyph: Theme.iStore; size: 40; color: Theme.muted; anchors.horizontalCenter: parent.horizontalCenter }
                            Txt {
                                width: parent.width
                                horizontalAlignment: Text.AlignHCenter
                                color: Theme.muted
                                text: w.store.loading ? "Buscando paquetes en la tienda…"
                                      : (w.store.errors.length ? "No se pudo abrir la tienda (¿sin internet?). Puedes seguir sin paquetes e instalarlos luego desde «Paquetes»."
                                         : "La tienda todavía no tiene paquetes. Puedes seguir y crear tu perfil en «Perfiles».")
                            }
                            GhostButton { visible: !w.store.loading && w.store.errors.length > 0; text: "Reintentar"; glyph: Theme.iRefresh; compact: true; anchors.horizontalCenter: parent.horizontalCenter; onClicked: w.store.refresh() }
                        }
                    }
                }

                // 4 ready
                ColumnLayout {
                    spacing: 14
                    Item { Layout.fillHeight: true }
                    Txt { text: "🎉"; font.pixelSize: 56; Layout.alignment: Qt.AlignHCenter }
                    Txt { text: "¡Todo listo!"; font.pixelSize: 32; font.bold: true; Layout.alignment: Qt.AlignHCenter }
                    Txt {
                        text: w.anyInstalled ? "Ya puedes usar los gestos con las imágenes de tu paquete. Cuando quieras, crea tu propio perfil o gestos nuevos en «Perfiles»."
                                             : "Aún no tienes perfiles: crea el tuyo en «Perfiles» o instala un paquete en «Paquetes»."
                        color: Theme.textDim; horizontalAlignment: Text.AlignHCenter; Layout.fillWidth: true
                    }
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
                    text: w.step === 0 ? "Empezar" : (w.step === w.lastStep ? "Ir a Gesture Studio"
                          : (w.step === 3 && !w.anyInstalled ? "Continuar sin paquetes" : "Siguiente"))
                    enabled: (w.step !== 1 || w.camera >= 0) && !(w.step === 3 && w.store.busy !== "")
                    implicitHeight: 48
                    onClicked: {
                        if (w.step < w.lastStep) w.step++
                        else backend.finishSetup(w.camera, w.launchAtLogin, w.startOnLaunch)
                    }
                }
            }
        }
    }
}
