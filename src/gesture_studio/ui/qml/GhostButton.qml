import QtQuick
import QtQuick.Controls

AbstractButton {
    id: b
    property string glyph: ""
    property bool danger: false
    property bool compact: false
    implicitHeight: compact ? 34 : 40
    implicitWidth: row.implicitWidth + (compact ? 22 : 30)
    hoverEnabled: true
    opacity: enabled ? 1 : 0.45
    readonly property color tint: danger ? Theme.error : Theme.text

    background: Rectangle {
        radius: height / 2
        color: b.pressed ? Theme.surfaceHover : (b.hovered ? Theme.surface2 : "transparent")
        border.width: 1
        border.color: b.danger ? Theme.alpha(Theme.error, 0.6) : Theme.border
    }
    contentItem: Item {
        Row {
            id: row
            anchors.centerIn: parent
            spacing: 7
            Icon { glyph: b.glyph; visible: b.glyph !== ""; size: 14; color: b.tint; anchors.verticalCenter: parent.verticalCenter }
            Txt { text: b.text; visible: b.text !== ""; color: b.tint; font.pixelSize: b.compact ? 13 : 14; wrapMode: Text.NoWrap; anchors.verticalCenter: parent.verticalCenter }
        }
    }
    HoverHandler { cursorShape: Qt.PointingHandCursor }
}
