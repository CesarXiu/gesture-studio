import QtQuick
import QtQuick.Controls

Rectangle {
    id: n
    property string glyph: ""
    property string text: ""
    property bool current: false
    property bool collapsed: false   // icon only; the label moves to a tooltip
    signal clicked()
    height: 46
    radius: 14
    color: current ? Theme.alpha(Theme.purple, 0.22) : (ma.containsMouse ? Theme.alpha("#ffffff", 0.04) : "transparent")
    Behavior on color { ColorAnimation { duration: 120 } }

    ToolTip.visible: collapsed && ma.containsMouse
    ToolTip.text: text
    ToolTip.delay: 300

    Rectangle {
        visible: n.current
        width: 4; height: 22; radius: 2
        anchors.left: parent.left
        anchors.verticalCenter: parent.verticalCenter
        gradient: Gradient {
            GradientStop { position: 0; color: Theme.yellow }
            GradientStop { position: 1; color: Theme.orange }
        }
    }
    Icon {
        id: ic
        glyph: n.glyph; size: 17
        color: n.current ? Theme.yellow : Theme.textDim
        anchors.verticalCenter: parent.verticalCenter
        // slides from the left edge to the centre when collapsing
        x: n.collapsed ? (n.width - width) / 2 : 18
        Behavior on x { NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }
    }
    Txt {
        text: n.text
        font.pixelSize: 15; font.bold: n.current
        color: n.current ? Theme.text : Theme.textDim
        anchors.left: ic.right
        anchors.leftMargin: 14
        anchors.verticalCenter: parent.verticalCenter
        wrapMode: Text.NoWrap
        opacity: n.collapsed ? 0 : 1
        visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: 120 } }
    }
    MouseArea { id: ma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: n.clicked() }
}
