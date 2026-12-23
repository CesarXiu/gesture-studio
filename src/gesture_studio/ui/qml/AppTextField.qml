import QtQuick
import QtQuick.Controls

TextField {
    id: f
    color: Theme.text
    placeholderTextColor: Theme.muted
    selectionColor: Theme.purple
    selectedTextColor: "white"
    font.pixelSize: 15
    leftPadding: 14; rightPadding: 14
    implicitHeight: 44
    background: Rectangle {
        radius: Theme.radiusSmall
        color: Theme.surface2
        border.width: f.activeFocus ? 2 : 1
        border.color: f.activeFocus ? Theme.purpleLight : Theme.border
    }
}
