import QtQuick
import QtQuick.Layouts

// Row of choices over a [{text, value}] model.
Rectangle {
    id: seg
    property var model: []
    property var current
    signal picked(var value)
    implicitHeight: 40
    implicitWidth: row.implicitWidth + 8
    radius: height / 2
    color: Theme.surface2
    border.color: Theme.border

    Row {
        id: row
        anchors.centerIn: parent
        spacing: 4
        Repeater {
            model: seg.model
            delegate: Rectangle {
                required property var modelData
                readonly property bool on: modelData.value === seg.current
                height: 32
                width: label.implicitWidth + 28
                radius: 16
                gradient: on ? brand : null
                color: on ? "transparent" : (ma.containsMouse ? Theme.surfaceHover : "transparent")
                Gradient {
                    id: brand
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: Theme.purple }
                    GradientStop { position: 1; color: Theme.orange }
                }
                Txt { id: label; anchors.centerIn: parent; text: modelData.text; font.pixelSize: 13; font.bold: parent.on; wrapMode: Text.NoWrap; color: parent.on ? "white" : Theme.textDim }
                MouseArea { id: ma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: seg.picked(modelData.value) }
            }
        }
    }
}
