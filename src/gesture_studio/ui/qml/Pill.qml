import QtQuick

// Small rounded label with an optional status dot.
Rectangle {
    property string text: ""
    property color tint: Theme.muted
    property bool dot: false
    property bool pulse: false
    implicitHeight: 26
    implicitWidth: row.implicitWidth + 20
    radius: height / 2
    color: Theme.alpha(tint, 0.16)
    border.width: 1
    border.color: Theme.alpha(tint, 0.35)

    Row {
        id: row
        anchors.centerIn: parent
        spacing: 6
        Rectangle {
            visible: dot
            width: 8; height: 8; radius: 4
            color: tint
            anchors.verticalCenter: parent.verticalCenter
            SequentialAnimation on opacity {
                running: pulse
                loops: Animation.Infinite
                NumberAnimation { to: 0.3; duration: 700 }
                NumberAnimation { to: 1; duration: 700 }
            }
        }
        Txt { text: parent.parent.text; color: tint; font.pixelSize: 12; font.bold: true; wrapMode: Text.NoWrap; anchors.verticalCenter: parent.verticalCenter }
    }
}
