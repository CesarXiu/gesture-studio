import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Centered modal card. Put content as children; set title.
Popup {
    id: p
    property string title: ""
    property string subtitle: ""
    default property alias body: col.data
    parent: Overlay.overlay
    anchors.centerIn: parent
    modal: true
    focus: true
    padding: 28
    width: Math.min(560, parent ? parent.width - 80 : 560)
    closePolicy: Popup.CloseOnEscape
    Overlay.modal: Rectangle { color: Theme.alpha("#05040f", 0.72) }
    enter: Transition {
        NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 140 }
        NumberAnimation { property: "scale"; from: 0.96; to: 1; duration: 160; easing.type: Easing.OutCubic }
    }
    background: Rectangle { radius: 24; color: Theme.surface; border.color: Theme.border }

    contentItem: ColumnLayout {
        spacing: 16
        RowLayout {
            Layout.fillWidth: true
            visible: p.title !== ""
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 4
                Txt { text: p.title; font.pixelSize: 22; font.bold: true; Layout.fillWidth: true }
                Txt { text: p.subtitle; visible: text !== ""; color: Theme.muted; Layout.fillWidth: true }
            }
            GhostButton { glyph: Theme.iClose; compact: true; onClicked: p.close(); Layout.alignment: Qt.AlignTop }
        }
        ColumnLayout {
            id: col
            spacing: 14
            Layout.fillWidth: true
            Layout.fillHeight: true
        }
    }
}
