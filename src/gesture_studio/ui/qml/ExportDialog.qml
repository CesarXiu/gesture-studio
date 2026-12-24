import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts

// Export a profile as a .gesturepack: metadata, then where to save it.
AppPopup {
    id: d
    property string profileId: ""
    property string packId: ""        // kept when the profile came from a pack
    property string error: ""
    readonly property bool busy: backend.store.busy === "export"
    title: "Exportar como paquete"
    subtitle: "Incluye las imágenes del perfil, sus gestos y los ejemplos de tus gestos propios (puntos de la mano, nunca fotos)."
    width: 560

    function openFor(pid) {
        const def = backend.store.exportDefaults(pid)
        profileId = pid
        packId = def.packId
        nameField.text = def.name
        authorField.text = def.author
        versionField.text = def.version
        descField.text = def.description
        saveDialog.currentFile = def.file
        error = ""
        open()
        nameField.forceActiveFocus()
    }

    FileDialog {
        id: saveDialog
        title: "Guardar paquete"
        fileMode: FileDialog.SaveFile
        defaultSuffix: "gesturepack"
        nameFilters: ["Paquetes de Gesture Studio (*.gesturepack)"]
        onAccepted: {
            d.error = backend.store.exportProfile(d.profileId, selectedFile, nameField.text, descField.text,
                                                  authorField.text, versionField.text, d.packId)
            if (!d.error) d.close()
        }
    }

    GridLayout {
        Layout.fillWidth: true
        columns: 2
        columnSpacing: 14
        rowSpacing: 10
        Txt { text: "Nombre" }
        AppTextField { id: nameField; Layout.fillWidth: true; maximumLength: 80 }
        Txt { text: "Autor" }
        AppTextField { id: authorField; Layout.fillWidth: true; maximumLength: 80; placeholderText: "Opcional" }
        Txt { text: "Versión" }
        AppTextField { id: versionField; Layout.fillWidth: true; maximumLength: 32; placeholderText: "1.0.0" }
        Txt { text: "Descripción"; Layout.alignment: Qt.AlignTop; Layout.topMargin: 10 }
        ScrollView {
            Layout.fillWidth: true
            Layout.preferredHeight: 96
            TextArea {
                id: descField
                wrapMode: TextArea.Wrap
                color: Theme.text
                placeholderText: "Qué gestos trae y para qué sirve (opcional)"
                placeholderTextColor: Theme.muted
                selectionColor: Theme.purple
                font.pixelSize: 14
                background: Rectangle { radius: Theme.radiusSmall; color: Theme.surface2; border.color: descField.activeFocus ? Theme.purpleLight : Theme.border; border.width: descField.activeFocus ? 2 : 1 }
            }
        }
    }
    Txt {
        visible: d.packId !== ""
        Layout.fillWidth: true
        color: Theme.muted; font.pixelSize: 12
        text: "Este perfil viene del paquete «" + d.packId + "»: se exporta con el mismo id, así que publicarlo con una versión mayor lo ofrece como actualización."
    }
    Txt { text: d.error; visible: d.error !== ""; color: Theme.error; Layout.fillWidth: true }
    RowLayout {
        Layout.fillWidth: true
        Item { Layout.fillWidth: true }
        GhostButton { text: "Cancelar"; onClicked: d.close() }
        PrimaryButton {
            text: d.busy ? "Guardando…" : "Elegir dónde guardar"
            glyph: Theme.iFolder
            enabled: !d.busy && nameField.text.trim() !== "" && versionField.text.trim() !== ""
            onClicked: saveDialog.open()
        }
    }
}
