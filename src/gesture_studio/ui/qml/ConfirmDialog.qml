import QtQuick
import QtQuick.Layouts

AppPopup {
    id: d
    property var onYes: null
    property string message: ""
    property string yesText: "Sí"
    property bool danger: true
    width: 480

    // safe: true for harmless actions (normal button instead of the red one)
    function ask(title, message, yesText, cb, safe) {
        d.danger = !safe
        d.title = title
        d.message = message
        d.yesText = yesText || "Sí"
        d.onYes = cb
        open()
    }

    Txt { text: d.message; color: Theme.textDim; Layout.fillWidth: true }
    RowLayout {
        Layout.fillWidth: true
        Item { Layout.fillWidth: true }
        GhostButton { text: "Cancelar"; onClicked: d.close() }
        PrimaryButton { text: d.yesText; danger: d.danger; onClicked: { d.close(); if (d.onYes) d.onYes() } }
    }
}
