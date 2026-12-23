import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Switch with a title and an optional description, full-width row.
Item {
    id: root
    property string title: ""
    property string description: ""
    property bool checked: false
    signal toggled(bool on)
    implicitHeight: Math.max(col.implicitHeight, 30) + 8
    Layout.fillWidth: true

    RowLayout {
        anchors.fill: parent
        spacing: 16
        ColumnLayout {
            id: col
            spacing: 2
            Layout.fillWidth: true
            Txt { text: root.title; font.pixelSize: 14; Layout.fillWidth: true }
            Txt { text: root.description; visible: text !== ""; color: Theme.muted; font.pixelSize: 12; Layout.fillWidth: true }
        }
        Switch {
            id: sw
            checked: root.checked
            onToggled: root.toggled(checked)
            indicator: Rectangle {
                implicitWidth: 46; implicitHeight: 26
                x: sw.leftPadding
                y: parent.height / 2 - height / 2
                radius: 13
                color: sw.checked ? Theme.purple : Theme.surface2
                border.color: sw.checked ? Theme.purpleLight : Theme.border
                Behavior on color { ColorAnimation { duration: 120 } }
                Rectangle {
                    x: sw.checked ? parent.width - width - 3 : 3
                    y: 3
                    width: 20; height: 20; radius: 10
                    color: sw.checked ? Theme.yellow : Theme.muted
                    Behavior on x { NumberAnimation { duration: 140; easing.type: Easing.OutCubic } }
                }
            }
            HoverHandler { cursorShape: Qt.PointingHandCursor }
        }
    }
}
