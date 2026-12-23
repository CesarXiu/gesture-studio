import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: page
    property string selectedId: backend.activeProfileId
    readonly property var prof: {
        const list = backend.profiles
        for (let i = 0; i < list.length; i++) if (list[i].id === selectedId) return list[i]
        return list.length ? list[0] : null
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 32
        spacing: 20

        PageHeader {
            title: "Perfiles"
            subtitle: "Cada perfil decide qué imagen muestra cada gesto. Cambiar de perfil no corta la imagen en OBS."
            PrimaryButton {
                text: "Nuevo perfil"; glyph: Theme.iAdd
                onClicked: prompt.ask("Nuevo perfil", "", (name) => backend.createProfile(name, ""))
            }
        }

        ListView {
            id: list
            Layout.fillWidth: true
            Layout.preferredHeight: 132
            orientation: ListView.Horizontal
            spacing: 14
            clip: true
            model: backend.profiles
            ScrollBar.horizontal: ScrollBar {}
            delegate: Card {
                required property var modelData
                width: 230
                height: 118
                hoverable: true
                highlighted: page.prof !== null && modelData.id === page.prof.id
                onClicked: page.selectedId = modelData.id
                RowLayout {
                    Layout.fillWidth: true
                    Txt { text: modelData.name; font.pixelSize: 17; font.bold: true; elide: Text.ElideRight; wrapMode: Text.NoWrap; Layout.fillWidth: true }
                    Pill { visible: modelData.active; text: "Activo"; tint: Theme.ok; dot: true }
                }
                Txt { text: modelData.assigned + " gestos con imagen"; color: Theme.muted; font.pixelSize: 13 }
                Item { Layout.fillHeight: true }
                GhostButton {
                    visible: !modelData.active
                    compact: true
                    text: "Activar"
                    glyph: Theme.iPlay
                    onClicked: backend.switchProfile(modelData.id)
                }
            }
        }

        Card {
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: page.prof !== null

            RowLayout {
                Layout.fillWidth: true
                spacing: 10
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 2
                    Txt { text: page.prof ? "Imágenes de «" + page.prof.name + "»" : ""; font.pixelSize: 18; font.bold: true; Layout.fillWidth: true }
                    Txt { text: "Toca un gesto para elegir su imagen en este perfil."; color: Theme.muted; font.pixelSize: 13 }
                }
                GhostButton {
                    compact: true; text: "Duplicar"; glyph: Theme.iCopy
                    onClicked: prompt.ask("Duplicar perfil", page.prof.name + " (copia)", (name) => backend.createProfile(name, page.prof.id))
                }
                GhostButton {
                    compact: true; text: "Renombrar"; glyph: Theme.iEdit
                    onClicked: prompt.ask("Cambiar nombre", page.prof.name, (name) => backend.renameProfile(page.prof.id, name))
                }
                GhostButton {
                    compact: true; text: "Eliminar"; glyph: Theme.iDelete; danger: true
                    enabled: page.prof !== null && !page.prof.active
                    ToolTip.visible: hovered && !enabled
                    ToolTip.text: "No puedes eliminar el perfil activo."
                    onClicked: confirm.ask("Eliminar perfil", "¿Eliminar el perfil «" + page.prof.name + "»? Los gestos y las imágenes no se borran.", "Eliminar",
                                           () => { backend.deleteProfile(page.prof.id); page.selectedId = backend.activeProfileId })
                }
            }

            GridView {
                id: grid
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                readonly property int cols: Math.max(1, Math.floor(width / 190))
                cellWidth: Math.floor(width / cols)
                cellHeight: 200
                model: page.prof ? [{ gestureId: "__neutral", gesture: "Sin gesto (neutral)", enabled: true,
                                      imageId: page.prof.neutralImageId, imageUrl: page.prof.neutralUrl }].concat(page.prof.rows) : []
                ScrollBar.vertical: ScrollBar {}
                delegate: Item {
                    id: cell
                    required property var modelData
                    width: grid.cellWidth
                    height: grid.cellHeight
                    readonly property bool neutral: modelData.gestureId === "__neutral"
                    Card {
                        anchors.fill: parent
                        anchors.margins: 6
                        padding: 10
                        hoverable: true
                        color: cell.neutral ? Theme.alpha(Theme.purple, hovered ? 0.24 : 0.14) : (hovered ? Theme.surfaceHover : Theme.surface2)
                        opacity: modelData.enabled ? 1 : 0.5
                        onClicked: {
                            const pid = page.prof.id
                            if (cell.neutral)
                                picker.pick("Imagen cuando no haces ningún gesto", modelData.imageId, (id) => backend.setNeutral(pid, id), "Solo fondo")
                            else
                                picker.pick("Imagen para «" + modelData.gesture + "»", modelData.imageId, (id) => backend.bindImage(pid, modelData.gestureId, id))
                        }
                        MediaThumb { Layout.fillWidth: true; Layout.fillHeight: true; source: modelData.imageUrl; emptyText: cell.neutral ? "Solo fondo" : "Sin imagen" }
                        Txt { text: modelData.gesture; font.bold: true; font.pixelSize: 13; elide: Text.ElideRight; wrapMode: Text.NoWrap; Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter }
                    }
                }
            }
        }
    }
}
