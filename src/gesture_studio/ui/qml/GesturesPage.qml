import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: page
    signal editGesture(string gid)
    signal newGesture()
    signal recordNegatives()

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 32
        spacing: 20

        PageHeader {
            title: "Gestos"
            subtitle: "Toca un gesto para cambiar su imagen o ajustarlo. Crea los tuyos enseñándoselos a la cámara."
            GhostButton {
                text: "Poses a ignorar (" + backend.negatives + ")"
                ToolTip.visible: hovered
                ToolTip.text: "Graba poses normales (manos relajadas, teclado…) que NO deben activar nada."
                onClicked: page.recordNegatives()
            }
            PrimaryButton { text: "Nuevo gesto"; glyph: Theme.iAdd; onClicked: page.newGesture() }
        }

        Rectangle {
            visible: backend.diagnostics.length > 0
            Layout.fillWidth: true
            implicitHeight: diag.implicitHeight + 28
            radius: Theme.radius
            color: Theme.alpha(Theme.purple, 0.10)
            border.color: Theme.alpha(Theme.purple, 0.35)
            ColumnLayout {
                id: diag
                anchors.fill: parent
                anchors.margins: 14
                spacing: 6
                Txt { text: "Salud de tus gestos"; font.bold: true }
                Flow {
                    Layout.fillWidth: true
                    spacing: 8
                    Repeater {
                        model: backend.diagnostics
                        delegate: Pill {
                            required property var modelData
                            text: modelData.text
                            tint: modelData.level === "ok" ? Theme.ok : Theme.warn
                        }
                    }
                }
            }
        }

        GridView {
            id: grid
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            readonly property int cols: Math.max(1, Math.floor(width / 230))
            cellWidth: Math.floor(width / cols)
            cellHeight: 280
            model: backend.gestures
            ScrollBar.vertical: ScrollBar {}
            delegate: Item {
                required property var modelData
                width: grid.cellWidth
                height: grid.cellHeight
                Card {
                    anchors.fill: parent
                    anchors.margins: 8
                    padding: 14
                    hoverable: true
                    opacity: modelData.enabled ? 1 : 0.55
                    onClicked: page.editGesture(modelData.id)
                    MediaThumb {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        source: modelData.imageUrl
                        emptyText: "Sin imagen"
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 2
                            Txt { text: modelData.name; font.pixelSize: 16; font.bold: true; elide: Text.ElideRight; wrapMode: Text.NoWrap; Layout.fillWidth: true }
                            Txt {
                                text: modelData.custom ? modelData.kind + " · " + modelData.samples + " ejemplos" : "Incluido"
                                color: modelData.needsSamples ? Theme.warn : Theme.muted
                                font.pixelSize: 12; Layout.fillWidth: true; elide: Text.ElideRight; wrapMode: Text.NoWrap
                            }
                        }
                        Switch {
                            id: sw
                            checked: modelData.enabled
                            onToggled: backend.setGestureEnabled(modelData.id, checked)
                            ToolTip.visible: hovered
                            ToolTip.text: checked ? "Activo" : "Desactivado"
                            indicator: Rectangle {
                                implicitWidth: 40; implicitHeight: 22; radius: 11
                                x: sw.leftPadding; y: parent.height / 2 - height / 2
                                color: sw.checked ? Theme.purple : Theme.surface2
                                border.color: sw.checked ? Theme.purpleLight : Theme.border
                                Rectangle {
                                    x: sw.checked ? parent.width - width - 3 : 3; y: 3
                                    width: 16; height: 16; radius: 8
                                    color: sw.checked ? Theme.yellow : Theme.muted
                                    Behavior on x { NumberAnimation { duration: 140 } }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
