import QtQuick
import QtQuick.Layouts

AppPopup {
    id: d
    property string iid: ""
    readonly property var img: {
        const list = backend.images
        for (let i = 0; i < list.length; i++) if (list[i].id === iid) return list[i]
        return null
    }
    width: Math.min(720, parent ? parent.width - 80 : 720)
    title: img ? img.name : ""
    subtitle: img && img.video ? "Vídeo" : "Imagen"

    function openFor(id) { iid = id; open() }
    onImgChanged: if (opened && img === null) close()

    RowLayout {
        Layout.fillWidth: true
        spacing: 22
        visible: d.img !== null
        MediaThumb {
            Layout.preferredWidth: 300
            Layout.preferredHeight: 280
            source: d.img ? d.img.url : ""
            video: d.img ? d.img.video : false
        }
        ColumnLayout {
            Layout.fillWidth: true
            Layout.alignment: Qt.AlignTop
            spacing: 12
            Txt { text: "Nombre"; color: Theme.muted; font.pixelSize: 12 }
            RowLayout {
                Layout.fillWidth: true
                AppTextField { id: nameField; Layout.fillWidth: true; text: d.img ? d.img.name : ""; onAccepted: backend.renameImage(d.iid, text) }
                GhostButton { glyph: Theme.iCheck; visible: d.img !== null && nameField.text !== d.img.name; onClicked: backend.renameImage(d.iid, nameField.text) }
            }
            Txt { text: "Dónde se usa"; color: Theme.muted; font.pixelSize: 12; Layout.topMargin: 6 }
            Txt {
                Layout.fillWidth: true
                text: d.img && d.img.uses.length ? d.img.uses.join("\n") : "No se usa en ningún perfil."
                color: Theme.textDim; font.pixelSize: 13
            }
            Item { Layout.fillHeight: true; Layout.preferredHeight: 10 }
            GhostButton {
                text: "Eliminar"
                glyph: Theme.iDelete
                danger: true
                onClicked: confirm.ask("Eliminar imagen",
                    "¿Eliminar «" + d.img.name + "»?" + (d.img.uses.length ? " Los gestos que la usan mostrarán la imagen neutral." : ""),
                    "Eliminar", () => backend.removeImage(d.iid))
            }
        }
    }
}
