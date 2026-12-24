import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Everything about profiles in one place: the profiles, the image of each
// gesture in the selected one, new gestures and images (from the picker).
Item {
    id: page
    property string selectedId: backend.activeProfileId
    signal exportProfile(string pid)
    signal editGesture(string pid, string gid)
    signal newGesture(string pid)
    readonly property var prof: {
        const list = backend.profiles
        for (let i = 0; i < list.length; i++) if (list[i].id === selectedId) return list[i]
        for (let i = 0; i < list.length; i++) if (list[i].active) return list[i]
        return list.length ? list[0] : null
    }
    function createProfile() {
        prompt.ask("Nuevo perfil", "", (name) => {
            const before = backend.profiles.map(p => p.id)
            const err = backend.createProfile(name, "")
            if (!err) {
                const added = backend.profiles.filter(p => before.indexOf(p.id) < 0)
                if (added.length) page.selectedId = added[0].id
            }
            return err
        }, "Empieza vacío: luego eliges una imagen para cada gesto.")
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 32
        spacing: 20

        PageHeader {
            title: "Perfiles"
            subtitle: "Un perfil decide qué imagen sale en OBS con cada gesto. Crea el tuyo o instala uno desde Paquetes."
        }

        // ---- no profile yet
        Card {
            visible: backend.profiles.length === 0
            Layout.fillWidth: true
            Layout.fillHeight: true
            Item { Layout.fillHeight: true }
            Icon { glyph: Theme.iProfile; size: 40; color: Theme.purpleLight; Layout.alignment: Qt.AlignHCenter }
            Txt { text: "Aún no tienes perfiles"; font.pixelSize: 20; font.bold: true; Layout.alignment: Qt.AlignHCenter }
            Txt {
                text: "Instala un paquete listo para usar o crea tu perfil y elige una imagen para cada gesto."
                color: Theme.muted; horizontalAlignment: Text.AlignHCenter
                Layout.fillWidth: true; Layout.maximumWidth: 460; Layout.alignment: Qt.AlignHCenter
            }
            RowLayout {
                spacing: 10
                Layout.alignment: Qt.AlignHCenter
                PrimaryButton { text: "Ver paquetes"; glyph: Theme.iStore; onClicked: backend.currentPage = 2 }
                GhostButton { text: "Crear perfil"; glyph: Theme.iAdd; onClicked: page.createProfile() }
            }
            Item { Layout.fillHeight: true }
        }

        // ---- the profiles (+ new)
        ListView {
            id: list
            visible: backend.profiles.length > 0
            Layout.fillWidth: true
            Layout.preferredHeight: 104
            orientation: ListView.Horizontal
            spacing: 14
            clip: true
            model: backend.profiles.concat([{ id: "__new" }])
            ScrollBar.horizontal: ScrollBar {}
            delegate: Card {
                id: pc
                required property var modelData
                readonly property bool add: modelData.id === "__new"
                width: add ? 170 : 220
                height: 92
                padding: 16
                hoverable: true
                highlighted: !add && page.prof !== null && modelData.id === page.prof.id
                color: add ? (hovered ? Theme.alpha(Theme.purple, 0.20) : "transparent") : (hovered ? Theme.surfaceHover : Theme.surface)
                border.color: add ? Theme.alpha(Theme.purpleLight, 0.7) : (highlighted ? Theme.yellow : Theme.border)
                onClicked: add ? page.createProfile() : page.selectedId = modelData.id
                RowLayout {
                    visible: !pc.add
                    Layout.fillWidth: true
                    Txt { text: pc.modelData.name || ""; font.pixelSize: 16; font.bold: true; elide: Text.ElideRight; wrapMode: Text.NoWrap; Layout.fillWidth: true }
                    Pill { visible: pc.modelData.active === true; text: "Activo"; tint: Theme.ok; dot: true }
                }
                Txt {
                    visible: !pc.add
                    text: (pc.modelData.assigned || 0) + ((pc.modelData.assigned || 0) === 1 ? " gesto con imagen" : " gestos con imagen") + (pc.modelData.packVersion ? " · v" + pc.modelData.packVersion : "")
                    color: Theme.muted; font.pixelSize: 12; elide: Text.ElideRight; wrapMode: Text.NoWrap; Layout.fillWidth: true
                }
                Item { visible: pc.add; Layout.fillHeight: true }
                RowLayout {
                    visible: pc.add
                    Layout.alignment: Qt.AlignHCenter
                    spacing: 8
                    Icon { glyph: Theme.iAdd; color: Theme.purpleLight; size: 18 }
                    Txt { text: "Nuevo perfil"; color: Theme.purpleLight; font.bold: true }
                }
                Item { visible: pc.add; Layout.fillHeight: true }
            }
        }

        // ---- the selected profile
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
                    Txt { text: page.prof ? page.prof.name : ""; font.pixelSize: 20; font.bold: true; Layout.fillWidth: true; elide: Text.ElideRight; wrapMode: Text.NoWrap }
                    Txt { text: "Toca un gesto para elegir su imagen o ajustarlo."; color: Theme.muted; font.pixelSize: 13; Layout.fillWidth: true }
                }
                PrimaryButton {
                    visible: page.prof !== null && !page.prof.active
                    text: "Activar"; glyph: Theme.iPlay
                    onClicked: backend.switchProfile(page.prof.id)
                }
                GhostButton {
                    compact: true; glyph: Theme.iEdit
                    ToolTip.visible: hovered; ToolTip.text: "Renombrar"
                    onClicked: prompt.ask("Cambiar nombre", page.prof.name, (name) => backend.renameProfile(page.prof.id, name))
                }
                GhostButton {
                    compact: true; glyph: Theme.iCopy
                    ToolTip.visible: hovered; ToolTip.text: "Duplicar"
                    onClicked: prompt.ask("Duplicar perfil", page.prof.name + " (copia)", (name) => backend.createProfile(name, page.prof.id))
                }
                GhostButton {
                    compact: true; text: "Exportar como paquete"; glyph: Theme.iStore
                    ToolTip.visible: hovered
                    ToolTip.text: "Guardar este perfil como paquete (.gesturepack) para compartirlo o publicarlo."
                    onClicked: page.exportProfile(page.prof.id)
                }
                GhostButton {
                    compact: true; glyph: Theme.iDelete; danger: true
                    enabled: page.prof !== null && !page.prof.active
                    ToolTip.visible: hovered
                    ToolTip.text: enabled ? "Eliminar perfil" : "No puedes eliminar el perfil activo."
                    onClicked: confirm.ask("Eliminar perfil", "¿Eliminar el perfil «" + page.prof.name + "»? Las imágenes y los gestos no se borran.", "Eliminar",
                                           () => { backend.deleteProfile(page.prof.id); page.selectedId = backend.activeProfileId })
                }
            }

            Flow {
                visible: backend.diagnostics.length > 0
                Layout.fillWidth: true
                spacing: 8
                Repeater {
                    model: backend.diagnostics
                    delegate: Pill {
                        required property var modelData
                        text: modelData.text
                        tint: modelData.level === "ok" ? Theme.ok : Theme.warn
                    }
                }
            }

            GridView {
                id: grid
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                readonly property int cols: Math.max(1, Math.floor(width / 190))
                cellWidth: Math.floor(width / cols)
                cellHeight: 210
                model: page.prof ? [{ gestureId: "__neutral", gesture: "Sin gesto", enabled: true, emoji: "😐",
                                      imageId: page.prof.neutralImageId, imageUrl: page.prof.neutralUrl }]
                                   .concat(page.prof.rows).concat([{ gestureId: "__new" }]) : []
                ScrollBar.vertical: ScrollBar {}
                delegate: Item {
                    id: cell
                    required property var modelData
                    width: grid.cellWidth
                    height: grid.cellHeight
                    readonly property bool neutral: modelData.gestureId === "__neutral"
                    readonly property bool add: modelData.gestureId === "__new"
                    Card {
                        anchors.fill: parent
                        anchors.margins: 6
                        padding: 10
                        hoverable: true
                        color: cell.add ? (hovered ? Theme.alpha(Theme.purple, 0.20) : "transparent")
                             : cell.neutral ? Theme.alpha(Theme.purple, hovered ? 0.24 : 0.14) : (hovered ? Theme.surfaceHover : Theme.surface2)
                        border.color: cell.add ? Theme.alpha(Theme.purpleLight, 0.7) : Theme.border
                        opacity: cell.add || cell.modelData.enabled ? 1 : 0.5
                        onClicked: {
                            const pid = page.prof.id
                            if (cell.add)
                                page.newGesture(pid)
                            else if (cell.neutral)
                                picker.pick("Imagen cuando no haces ningún gesto", cell.modelData.imageId, (id) => backend.setNeutral(pid, id), "Solo fondo")
                            else
                                page.editGesture(pid, cell.modelData.gestureId)
                        }
                        MediaThumb {
                            visible: !cell.add
                            Layout.fillWidth: true; Layout.fillHeight: true
                            source: cell.modelData.imageUrl || ""
                            placeholder: cell.modelData.emoji || ""
                            emptyText: cell.neutral ? "Solo fondo" : (cell.modelData.enabled === false ? "Desactivado" : "Sin imagen")
                        }
                        Item {
                            visible: cell.add
                            Layout.fillWidth: true; Layout.fillHeight: true
                            Column {
                                anchors.centerIn: parent
                                spacing: 8
                                Icon { glyph: Theme.iAdd; size: 30; color: Theme.purpleLight; anchors.horizontalCenter: parent.horizontalCenter }
                                Txt { text: "Enséñale uno nuevo\na la cámara"; color: Theme.muted; font.pixelSize: 12; horizontalAlignment: Text.AlignHCenter; anchors.horizontalCenter: parent.horizontalCenter }
                            }
                        }
                        Txt {
                            text: cell.add ? "Nuevo gesto" : cell.modelData.gesture
                            color: cell.add ? Theme.purpleLight : Theme.text
                            font.bold: true; font.pixelSize: 13; elide: Text.ElideRight; wrapMode: Text.NoWrap
                            Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter
                        }
                    }
                }
            }
        }
    }
}
