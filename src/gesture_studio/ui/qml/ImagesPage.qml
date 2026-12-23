import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts

Item {
    id: page
    readonly property bool dialogOpen: files.visible
    signal editImage(string iid)

    FileDialog {
        id: files
        title: "Añadir imágenes"
        fileMode: FileDialog.OpenFiles
        nameFilters: ["Imágenes y vídeos (*.png *.jpg *.jpeg *.webp *.bmp *.gif *.mp4 *.mov *.webm *.avi *.mkv)"]
        onAccepted: backend.addImages(selectedFiles)
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 32
        spacing: 20

        PageHeader {
            title: "Imágenes"
            subtitle: "Tu biblioteca de imágenes y vídeos. Se comparte entre todos los perfiles."
            PrimaryButton { text: "Añadir imágenes"; glyph: Theme.iAdd; onClicked: files.open() }
        }

        GridView {
            id: grid
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            readonly property int cols: Math.max(1, Math.floor(width / 200))
            cellWidth: Math.floor(width / cols)
            cellHeight: 236
            model: backend.images
            ScrollBar.vertical: ScrollBar {}
            delegate: Item {
                required property var modelData
                width: grid.cellWidth
                height: grid.cellHeight
                Card {
                    anchors.fill: parent
                    anchors.margins: 8
                    padding: 12
                    hoverable: true
                    onClicked: page.editImage(modelData.id)
                    MediaThumb { Layout.fillWidth: true; Layout.fillHeight: true; source: modelData.url; video: modelData.video }
                    Txt { text: modelData.name; font.bold: true; elide: Text.ElideRight; wrapMode: Text.NoWrap; Layout.fillWidth: true }
                    Txt {
                        text: modelData.uses.length === 0 ? "Sin usar" : "Usada " + modelData.uses.length + (modelData.uses.length === 1 ? " vez" : " veces")
                        color: Theme.muted; font.pixelSize: 12
                    }
                }
            }
        }
    }

    Column {
        anchors.centerIn: parent
        visible: backend.images.length === 0
        spacing: 12
        Icon { glyph: Theme.iImage; size: 48; color: Theme.muted; anchors.horizontalCenter: parent.horizontalCenter }
        Txt { text: "Aún no tienes imágenes. ¡Añade la primera!"; color: Theme.muted; anchors.horizontalCenter: parent.horizontalCenter }
    }
}
