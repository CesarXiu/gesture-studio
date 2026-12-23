import QtQuick
import QtQuick.Layouts

// Rounded surface. Children go into the inner column ("content").
Rectangle {
    id: card
    property string title: ""
    property string subtitle: ""
    property int padding: 20
    property bool hoverable: false
    property bool highlighted: false
    property alias hovered: mouse.containsMouse
    default property alias content: inner.data
    signal clicked()

    radius: Theme.radius
    color: hoverable && mouse.containsMouse ? Theme.surfaceHover : Theme.surface
    border.width: highlighted ? 2 : 1
    border.color: highlighted ? Theme.yellow : Theme.border
    implicitHeight: inner.implicitHeight + 2 * padding
    implicitWidth: inner.implicitWidth + 2 * padding
    Behavior on color { ColorAnimation { duration: 120 } }

    MouseArea {
        id: mouse
        anchors.fill: parent
        hoverEnabled: card.hoverable
        enabled: card.hoverable
        cursorShape: card.hoverable ? Qt.PointingHandCursor : Qt.ArrowCursor
        onClicked: card.clicked()
    }

    ColumnLayout {
        id: inner
        anchors.fill: parent
        anchors.margins: card.padding
        spacing: 12

        ColumnLayout {
            visible: card.title !== ""
            spacing: 2
            Layout.fillWidth: true
            Txt { text: card.title; font.pixelSize: 16; font.bold: true; Layout.fillWidth: true }
            Txt { text: card.subtitle; visible: text !== ""; color: Theme.muted; font.pixelSize: 13; Layout.fillWidth: true }
        }
    }
}
