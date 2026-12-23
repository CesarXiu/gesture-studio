import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Scan cameras and pick one by its snapshot.
ColumnLayout {
    id: cp
    property int selected: -1
    property bool autoScan: false
    signal chosen(int index)
    spacing: 12

    Component.onCompleted: if (autoScan && backend.cameras.length === 0) backend.scanCameras()

    RowLayout {
        Layout.fillWidth: true
        Txt {
            Layout.fillWidth: true
            color: Theme.muted
            font.pixelSize: 13
            text: backend.scanning ? "Buscando cámaras… cierra otros programas que estén usando la webcam."
                 : backend.cameras.length === 0 ? "Pulsa «Buscar cámaras» para ver una foto de cada una."
                 : "Elige la que muestra tu imagen."
        }
        BusyIndicator { running: backend.scanning; visible: running; implicitWidth: 28; implicitHeight: 28 }
        GhostButton { text: "Buscar cámaras"; glyph: Theme.iRefresh; compact: true; enabled: !backend.scanning; onClicked: backend.scanCameras() }
    }

    Flow {
        Layout.fillWidth: true
        spacing: 14
        Repeater {
            model: backend.cameras
            delegate: Card {
                required property var modelData
                width: 230
                padding: 10
                hoverable: true
                highlighted: modelData.index === cp.selected
                onClicked: { cp.selected = modelData.index; cp.chosen(modelData.index) }
                Rectangle {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 118
                    radius: 10
                    color: "#0a0918"
                    Image {
                        anchors.fill: parent
                        anchors.margins: 1
                        source: backend.streamerCovered ? "" : modelData.preview
                        visible: !backend.streamerCovered
                        fillMode: Image.PreserveAspectFit
                        cache: false
                    }
                    Icon { anchors.centerIn: parent; visible: modelData.preview === "" || backend.streamerCovered; glyph: backend.streamerCovered ? Theme.iLock : Theme.iCamera; size: 28; color: backend.streamerCovered ? Theme.yellow : Theme.muted }
                    Pill {
                        visible: modelData.index === cp.selected
                        text: "Elegida"; tint: Theme.yellow
                        anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 6
                    }
                }
                RowLayout {
                    Layout.fillWidth: true
                    ColumnLayout {
                        spacing: 0
                        Layout.fillWidth: true
                        Txt { text: modelData.name; font.bold: true }
                        Txt { text: modelData.note; color: modelData.usable ? Theme.muted : Theme.warn; font.pixelSize: 12; Layout.fillWidth: true }
                    }
                }
            }
        }
    }
}
