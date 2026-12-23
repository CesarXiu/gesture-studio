import QtQuick
import QtQuick.Layouts

RowLayout {
    property string title: ""
    property string subtitle: ""
    default property alias actions: actionsRow.data
    Layout.fillWidth: true
    Layout.fillHeight: false
    spacing: 12
    ColumnLayout {
        Layout.fillWidth: true
        spacing: 4
        Txt { text: title; font.pixelSize: 30; font.bold: true; Layout.fillWidth: true }
        Txt { text: subtitle; visible: text !== ""; color: Theme.muted; font.pixelSize: 14; Layout.fillWidth: true }
    }
    RowLayout { id: actionsRow; spacing: 10 }
}
