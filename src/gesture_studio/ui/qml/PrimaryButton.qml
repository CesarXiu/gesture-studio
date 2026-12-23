import QtQuick
import QtQuick.Controls

// Brand gradient button (purple -> orange).
AbstractButton {
    id: b
    property string glyph: ""
    property bool danger: false
    property int size: 15
    implicitHeight: 44
    implicitWidth: row.implicitWidth + 36
    hoverEnabled: true
    opacity: enabled ? 1 : 0.45

    background: Rectangle {
        radius: height / 2
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0; color: b.danger ? "#c2304a" : Theme.purple }
            GradientStop { position: 1; color: b.danger ? Theme.orangeDeep : Theme.orange }
        }
        Rectangle {
            anchors.fill: parent
            radius: parent.radius
            color: "white"
            opacity: b.pressed ? 0.18 : (b.hovered ? 0.08 : 0)
        }
    }
    contentItem: Item {
        Row {
            id: row
            anchors.centerIn: parent
            spacing: 8
            Icon { glyph: b.glyph; visible: b.glyph !== ""; size: b.size; color: "white"; anchors.verticalCenter: parent.verticalCenter }
            Txt { text: b.text; color: "white"; font.pixelSize: b.size; font.bold: true; wrapMode: Text.NoWrap; anchors.verticalCenter: parent.verticalCenter }
        }
    }
    HoverHandler { cursorShape: Qt.PointingHandCursor }
}
