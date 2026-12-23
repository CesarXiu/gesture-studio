import QtQuick

// Stack of short messages at the bottom of the window.
Column {
    id: t
    spacing: 8
    width: Math.min(520, parent.width - 80)
    function show(message, kind) {
        items.append({ message: message, kind: kind || "info" })
        if (items.count > 3) items.remove(0)
    }
    ListModel { id: items }
    Repeater {
        model: items
        delegate: Rectangle {
            required property string message
            required property string kind
            required property int index
            width: t.width
            height: msg.implicitHeight + 24
            radius: 14
            color: Theme.surface2
            border.color: kind === "error" ? Theme.error : (kind === "ok" ? Theme.ok : Theme.border)
            Row {
                anchors.fill: parent
                anchors.margins: 12
                spacing: 10
                Icon {
                    glyph: kind === "error" ? Theme.iWarning : Theme.iCheck
                    color: kind === "error" ? Theme.error : (kind === "ok" ? Theme.ok : Theme.yellow)
                }
                Txt { id: msg; text: message; width: parent.width - 30; font.pixelSize: 13 }
            }
            Timer { interval: kind === "error" ? 6000 : 3200; running: true; onTriggered: items.remove(index) }
            MouseArea { anchors.fill: parent; onClicked: items.remove(index) }
        }
    }
}
