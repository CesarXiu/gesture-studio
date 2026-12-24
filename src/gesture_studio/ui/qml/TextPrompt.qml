import QtQuick
import QtQuick.Layouts

// Ask for a text. ask(title, initial, callback(text) -> error string, hint).
AppPopup {
    id: d
    property var callback: null
    property string error: ""
    width: 460

    function ask(title, initial, cb, hint) {
        d.title = title
        d.subtitle = hint || ""
        field.text = initial || ""
        d.callback = cb
        d.error = ""
        open()
        field.forceActiveFocus()
        field.selectAll()
    }
    function accept() {
        const err = d.callback ? d.callback(field.text) : ""
        if (err) d.error = err
        else close()
    }

    AppTextField { id: field; Layout.fillWidth: true; onAccepted: d.accept() }
    Txt { text: d.error; visible: d.error !== ""; color: Theme.error; Layout.fillWidth: true }
    RowLayout {
        Layout.fillWidth: true
        Item { Layout.fillWidth: true }
        GhostButton { text: "Cancelar"; onClicked: d.close() }
        PrimaryButton { text: "Guardar"; onClicked: d.accept() }
    }
}
