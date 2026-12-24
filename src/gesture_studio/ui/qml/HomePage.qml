import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Streamer view: active profile with its gestures (live highlight) on the
// left; OBS output, own camera and quick fixes on the right.
Item {
    id: page
    readonly property var st: backend.status
    readonly property var prof: {
        const list = backend.profiles
        for (let i = 0; i < list.length; i++) if (list[i].active) return list[i]
        return null
    }
    readonly property var tiles: prof ? [{ gestureId: "", gesture: "Sin gesto", enabled: true, emoji: "😐",
                                           imageId: prof.neutralImageId, imageUrl: prof.neutralUrl }].concat(prof.rows) : []

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 28
        spacing: 18

        // ---- header
        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: false
            spacing: 14
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2
                Txt { text: st.running ? "¡En directo!" : "¡Hola!"; font.pixelSize: 28; font.bold: true }
                Txt {
                    Layout.fillWidth: true
                    color: Theme.muted
                    text: st.error ? "Algo falló al iniciar. Mira el aviso de abajo."
                        : st.running ? "Haz un gesto: su tarjeta se ilumina y OBS muestra la imagen."
                        : "Pulsa ▶ (arriba a la izquierda) y haz un gesto frente a la cámara."
                }
            }
        }

        Repeater {
            model: st.problems
            delegate: Rectangle {
                required property string modelData
                Layout.fillWidth: true
                implicitHeight: warnRow.implicitHeight + 24
                radius: Theme.radiusSmall
                color: Theme.alpha(Theme.error, 0.12)
                border.color: Theme.alpha(Theme.error, 0.5)
                RowLayout {
                    id: warnRow
                    anchors.fill: parent
                    anchors.margins: 12
                    spacing: 12
                    Icon { glyph: Theme.iWarning; color: Theme.error; size: 18 }
                    Txt { text: modelData; Layout.fillWidth: true; font.pixelSize: 13 }
                    GhostButton { text: "Ir a Ajustes"; compact: true; onClicked: backend.currentPage = 3 }
                }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 18

            // ---- profile + gestures
            Card {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.minimumWidth: 300
                Layout.preferredWidth: 300
                padding: 18

                RowLayout {
                    visible: backend.profiles.length > 0
                    Layout.fillWidth: true
                    spacing: 12
                    AppCombo {
                        Layout.fillWidth: true
                        Layout.maximumWidth: 320
                        model: backend.profiles.map(p => ({ text: p.name, value: p.id }))
                        current: backend.activeProfileId
                        onPicked: (id) => { if (id !== backend.activeProfileId) backend.switchProfile(id) }
                    }
                    GhostButton {
                        glyph: Theme.iAdd
                        compact: true
                        implicitWidth: 38
                        ToolTip.visible: hovered
                        ToolTip.text: "Nuevo perfil (copia del actual)"
                        onClicked: prompt.ask("Nuevo perfil", "", (name) => backend.createAndActivateProfile(name))
                    }
                    Item { Layout.fillWidth: true }
                }
                Txt {
                    visible: page.prof !== null
                    text: "Toca una tarjeta para cambiar su imagen en este perfil."
                    color: Theme.muted; font.pixelSize: 12
                }

                // ---- no profile yet: packs or a new profile
                ColumnLayout {
                    visible: page.prof === null
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    spacing: 12
                    Item { Layout.fillHeight: true }
                    Icon { glyph: Theme.iProfile; size: 40; color: Theme.purpleLight; Layout.alignment: Qt.AlignHCenter }
                    Txt {
                        text: backend.profiles.length ? "Elige un perfil" : "Aún no tienes perfiles"
                        font.pixelSize: 20; font.bold: true; Layout.alignment: Qt.AlignHCenter
                    }
                    Txt {
                        text: "Un perfil decide qué imagen sale en OBS con cada gesto. Instala un paquete listo para usar o crea uno y ponle tus imágenes."
                        color: Theme.muted; horizontalAlignment: Text.AlignHCenter
                        Layout.fillWidth: true; Layout.maximumWidth: 420; Layout.alignment: Qt.AlignHCenter
                    }
                    RowLayout {
                        spacing: 10
                        Layout.alignment: Qt.AlignHCenter
                        PrimaryButton { text: "Ver paquetes"; glyph: Theme.iStore; onClicked: backend.currentPage = 2 }
                        GhostButton {
                            text: "Crear perfil"; glyph: Theme.iAdd
                            onClicked: prompt.ask("Nuevo perfil", "", (name) => backend.createAndActivateProfile(name))
                        }
                    }
                    Item { Layout.fillHeight: true }
                }

                GridView {
                    id: grid
                    visible: page.prof !== null
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    readonly property int cols: Math.max(3, Math.floor(width / 165))
                    cellWidth: Math.floor(width / cols)
                    cellHeight: Math.round(cellWidth * 0.85) + 36
                    model: page.tiles
                    ScrollBar.vertical: ScrollBar {}
                    delegate: Item {
                        id: cell
                        required property var modelData
                        readonly property bool neutral: modelData.gestureId === ""
                        readonly property bool now: page.st.running && (neutral ? page.st.gestureId === "" : page.st.gestureId === modelData.gestureId)
                        width: grid.cellWidth
                        height: grid.cellHeight
                        Card {
                            anchors.fill: parent
                            anchors.margins: 5
                            padding: 8
                            hoverable: true
                            highlighted: cell.now
                            color: cell.now ? Theme.alpha(Theme.yellow, 0.10) : (hovered ? Theme.surfaceHover : Theme.surface2)
                            opacity: modelData.enabled ? 1 : 0.45
                            onClicked: {
                                const pid = page.prof.id
                                if (cell.neutral)
                                    picker.pick("Imagen cuando no haces ningún gesto", modelData.imageId, (id) => backend.setNeutral(pid, id), "Solo fondo")
                                else
                                    picker.pick("Imagen para «" + modelData.gesture + "»", modelData.imageId, (id) => backend.bindImage(pid, modelData.gestureId, id))
                            }
                            MediaThumb {
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                source: modelData.imageUrl
                                placeholder: modelData.emoji || ""
                                emptyText: cell.neutral ? "Solo fondo" : "Sin imagen"
                                Pill {
                                    visible: cell.now
                                    text: "AHORA"; tint: Theme.yellow; dot: true; pulse: true
                                    anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 6
                                }
                            }
                            Txt {
                                text: modelData.gesture
                                font.pixelSize: 13; font.bold: cell.now
                                color: cell.now ? Theme.yellow : (cell.neutral ? Theme.muted : Theme.text)
                                elide: Text.ElideRight; wrapMode: Text.NoWrap
                                horizontalAlignment: Text.AlignHCenter
                                Layout.fillWidth: true
                            }
                        }
                    }
                }
            }

            // ---- OBS, camera, quick fixes
            ColumnLayout {
                Layout.fillHeight: true
                Layout.fillWidth: false
                Layout.preferredWidth: Math.max(330, Math.min(500, page.width * 0.36))
                spacing: 18

                Card {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.preferredHeight: 3
                    Layout.minimumHeight: 150
                    padding: 16
                    title: "Lo que ve OBS"
                    subtitle: st.outputDevice !== "" ? "Enviando a " + st.outputDevice : "Fuente «OBS Virtual Camera» en OBS."
                    LivePreview { kind: "output"; Layout.fillWidth: true; Layout.fillHeight: true; placeholder: "OBS no recibe imagen" }
                }
                Card {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.preferredHeight: 2
                    Layout.minimumHeight: 120
                    padding: 16
                    LivePreview { kind: "camera"; Layout.fillWidth: true; Layout.fillHeight: true; placeholder: "La cámara está apagada" }
                }
                Card {
                    Layout.fillWidth: true
                    Layout.fillHeight: false
                    padding: 16
                    RowLayout {
                        Layout.fillWidth: true
                        Txt { text: "Conexión"; font.pixelSize: 16; font.bold: true; Layout.fillWidth: true }
                        Txt {
                            visible: st.running
                            text: st.detectionFps + " det/s · " + st.outputFps + " fps"
                            color: Theme.muted; font.pixelSize: 12
                        }
                    }
                    GridLayout {
                        Layout.fillWidth: true
                        columns: 2
                        columnSpacing: 10
                        rowSpacing: 4
                        Icon { glyph: Theme.iCamera; color: Theme.textDim; size: 14 }
                        Txt { text: st.running && st.camera !== "" ? st.camera + " · " + st.cameraSize : "Cámara apagada"; Layout.fillWidth: true; color: Theme.textDim; font.pixelSize: 13 }
                        Icon { glyph: Theme.iVideo; color: Theme.textDim; size: 14 }
                        Txt { text: st.outputDevice !== "" ? st.outputDevice : "Sin cámara virtual"; Layout.fillWidth: true; color: Theme.textDim; font.pixelSize: 13 }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 6
                        GhostButton {
                            Layout.fillWidth: true
                            compact: true
                            text: "Recargar"
                            glyph: Theme.iRefresh
                            enabled: !st.busy
                            ToolTip.visible: hovered
                            ToolTip.text: st.running ? "Vuelve a abrir la webcam y la salida a OBS. Úsalo si la imagen se congela." : "Enciende la webcam y la salida a OBS."
                            onClicked: backend.restartEngine()
                        }
                        GhostButton {
                            Layout.fillWidth: true
                            compact: true
                            text: "Probar OBS"
                            glyph: Theme.iLink
                            enabled: backend.obsCheck.state !== "checking"
                            ToolTip.visible: hovered
                            ToolTip.text: "Comprueba que la cámara virtual de OBS esté disponible."
                            onClicked: backend.checkObs()
                        }
                        GhostButton {
                            Layout.fillWidth: true
                            compact: true
                            text: "Cambiar"
                            glyph: Theme.iCamera
                            ToolTip.visible: hovered
                            ToolTip.text: "Elegir otra cámara en Ajustes."
                            onClicked: backend.currentPage = 3
                        }
                    }
                    Txt {
                        visible: backend.obsCheck.message !== "" && backend.obsCheck.state !== "unknown"
                        text: backend.obsCheck.message
                        Layout.fillWidth: true
                        font.pixelSize: 12
                        color: backend.obsCheck.state === "ok" ? Theme.ok : (backend.obsCheck.state === "error" ? Theme.error : Theme.muted)
                    }
                }
            }
        }
    }
}
