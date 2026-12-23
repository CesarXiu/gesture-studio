import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts

// Grid of library images to pick from. pick(title, currentId, callback(id)).
AppPopup {
    id: d
    property string selectedId: ""
    property var callback: null
    property string noneText: "Sin imagen"
    width: Math.min(860, parent ? parent.width - 80 : 860)
    height: Math.min(640, parent ? parent.height - 80 : 640)
    subtitle: "Elige una imagen de tu biblioteca o añade una nueva."

    function pick(title, current, cb, noneLabel) {
        d.title = title
        d.selectedId = current || ""
        d.callback = cb
        d.noneText = noneLabel || "Sin imagen"
        open()
    }
    function choose(id) {
        close()
        if (d.callback) d.callback(id)
    }

    FileDialog {
        id: files
        title: "Añadir imágenes"
        fileMode: FileDialog.OpenFiles
        nameFilters: ["Imágenes y vídeos (*.png *.jpg *.jpeg *.webp *.bmp *.gif *.mp4 *.mov *.webm *.avi *.mkv)"]
        onAccepted: {
            const id = backend.addImages(selectedFiles)
            if (id) d.choose(id)
        }
    }

    GridView {
        id: grid
        Layout.fillWidth: true
        Layout.fillHeight: true
        clip: true
        cellWidth: Math.floor(width / Math.max(1, Math.floor(width / 170)))
        cellHeight: 190
        model: [{ id: "__add" }, { id: "" }].concat(backend.images)
        ScrollBar.vertical: ScrollBar {}
        delegate: Item {
            required property var modelData
            width: grid.cellWidth
            height: grid.cellHeight
            Card {
                anchors.fill: parent
                anchors.margins: 6
                padding: 10
                hoverable: true
                highlighted: modelData.id !== "__add" && modelData.id === d.selectedId
                onClicked: modelData.id === "__add" ? files.open() : d.choose(modelData.id)
                Item {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    MediaThumb {
                        anchors.fill: parent
                        visible: modelData.id !== "__add"
                        source: modelData.url || ""
                        video: modelData.video || false
                        emptyText: d.noneText
                    }
                    Rectangle {
                        anchors.fill: parent
                        visible: modelData.id === "__add"
                        radius: Theme.radiusSmall
                        color: "transparent"
                        border.color: Theme.purpleLight
                        border.width: 2
                        Column {
                            anchors.centerIn: parent
                            spacing: 6
                            Icon { glyph: Theme.iAdd; size: 26; color: Theme.purpleLight; anchors.horizontalCenter: parent.horizontalCenter }
                            Txt { text: "Añadir imagen"; color: Theme.purpleLight; font.bold: true; anchors.horizontalCenter: parent.horizontalCenter }
                        }
                    }
                }
                Txt {
                    text: modelData.id === "__add" ? "Desde tu equipo" : (modelData.id === "" ? d.noneText : modelData.name)
                    elide: Text.ElideRight; wrapMode: Text.NoWrap; font.pixelSize: 13
                    color: modelData.id === "" ? Theme.muted : Theme.text
                    Layout.fillWidth: true
                    horizontalAlignment: Text.AlignHCenter
                }
            }
        }
    }
}
