import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts

// Gesture pack store: packs from the configured sources (the official
// Gesture Studio store on GitHub plus any other repo or link), import from a
// file or a link. Exporting lives in Perfiles.
Item {
    id: page
    readonly property var store: backend.store
    readonly property bool dialogOpen: files.visible

    onVisibleChanged: if (visible && !store.loadedOnce && !store.loading) store.refresh()

    FileDialog {
        id: files
        title: "Importar paquete"
        fileMode: FileDialog.OpenFile
        nameFilters: ["Paquetes de Gesture Studio (*.gesturepack)"]
        onAccepted: page.store.importFile(selectedFile)
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 32
        spacing: 18

        PageHeader {
            title: "Paquetes"
            subtitle: "Perfiles listos con gestos e imágenes. Se añaden como un perfil nuevo; tus perfiles no se tocan."
            GhostButton { text: "Importar archivo"; glyph: Theme.iFolder; onClicked: files.open() }
            GhostButton {
                text: "Desde enlace"; glyph: Theme.iLink
                onClicked: prompt.ask("Importar desde enlace", "", (t) => page.store.importLink(t),
                                      "Enlace a un .gesturepack, o a un repositorio o carpeta de GitHub (usuario/repo) para añadirlo como fuente.")
            }
            PrimaryButton { text: "Actualizar"; glyph: Theme.iRefresh; enabled: !page.store.loading; onClicked: page.store.refresh() }
        }

        // ---- sources
        Flow {
            Layout.fillWidth: true
            spacing: 8
            Txt { text: "Fuentes:"; color: Theme.muted; font.pixelSize: 13; height: 32; verticalAlignment: Text.AlignVCenter }
            Repeater {
                model: page.store.sources
                delegate: Rectangle {
                    required property var modelData
                    height: 32
                    width: srcRow.implicitWidth + 24
                    radius: 16
                    color: Theme.surface2
                    border.color: modelData.official ? Theme.alpha(Theme.yellow, 0.5) : Theme.border
                    Row {
                        id: srcRow
                        anchors.centerIn: parent
                        spacing: 8
                        Icon { glyph: modelData.official ? Theme.iStore : Theme.iLink; size: 13; color: modelData.official ? Theme.yellow : Theme.textDim; anchors.verticalCenter: parent.verticalCenter }
                        Txt { text: modelData.official ? "Tienda oficial" : modelData.label; font.pixelSize: 13; wrapMode: Text.NoWrap; anchors.verticalCenter: parent.verticalCenter }
                        Icon {
                            glyph: Theme.iClose; size: 11; color: rmArea.containsMouse ? Theme.error : Theme.muted
                            anchors.verticalCenter: parent.verticalCenter
                            MouseArea {
                                id: rmArea
                                anchors.fill: parent; anchors.margins: -6
                                hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: confirm.ask("Quitar fuente", "¿Dejar de mostrar los paquetes de «" + (modelData.official ? "la tienda oficial" : modelData.label) + "»? Los perfiles ya instalados no se borran.",
                                                       "Quitar", () => page.store.removeSource(modelData.text))
                            }
                        }
                    }
                    ToolTip.visible: srcHover.hovered
                    ToolTip.text: modelData.text
                    HoverHandler { id: srcHover }
                }
            }
            GhostButton {
                compact: true; text: "Añadir fuente"; glyph: Theme.iAdd
                onClicked: prompt.ask("Añadir fuente", "", (t) => page.store.addSource(t),
                                      "Repositorio de GitHub (usuario/repo o su enlace), una carpeta (…/tree/main/carpeta), sus releases o un index.json.")
            }
            GhostButton {
                compact: true; text: "Tienda oficial"; glyph: Theme.iStore
                visible: !page.store.sources.some(s => s.official)
                onClicked: page.store.restoreOfficial()
            }
        }

        // ---- problems with sources
        Repeater {
            model: page.store.errors
            delegate: Rectangle {
                required property var modelData
                Layout.fillWidth: true
                implicitHeight: errText.implicitHeight + 20
                radius: Theme.radiusSmall
                color: Theme.alpha(Theme.warn, 0.12)
                border.color: Theme.alpha(Theme.warn, 0.4)
                Txt { id: errText; anchors.fill: parent; anchors.margins: 10; text: modelData; color: Theme.textDim; font.pixelSize: 13 }
            }
        }

        // ---- packs
        GridView {
            id: grid
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            readonly property int cols: Math.max(1, Math.floor(width / 300))
            cellWidth: Math.floor(width / cols)
            cellHeight: 330
            model: page.store.items
            ScrollBar.vertical: ScrollBar {}
            delegate: Item {
                id: cell
                required property var modelData
                width: grid.cellWidth
                height: grid.cellHeight
                readonly property bool downloading: page.store.busy === modelData.url
                Card {
                    anchors.fill: parent
                    anchors.margins: 8
                    padding: 14

                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 130
                        radius: Theme.radiusSmall
                        color: "#0f0d24"
                        border.color: Theme.border
                        clip: true
                        Image {
                            id: prev
                            anchors.fill: parent
                            anchors.margins: 6
                            source: cell.modelData.preview
                            fillMode: Image.PreserveAspectFit
                            asynchronous: true
                            sourceSize.height: 260
                        }
                        Icon {
                            anchors.centerIn: parent
                            visible: prev.status !== Image.Ready
                            glyph: Theme.iStore; size: 36; color: Theme.muted
                        }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Txt { text: cell.modelData.name; font.pixelSize: 17; font.bold: true; elide: Text.ElideRight; wrapMode: Text.NoWrap; Layout.fillWidth: true }
                        Pill { visible: cell.modelData.installed && !cell.modelData.update; text: "Instalado"; tint: Theme.ok }
                        Pill { visible: cell.modelData.update; text: "Nueva versión"; tint: Theme.yellow }
                    }
                    Txt {
                        Layout.fillWidth: true
                        color: Theme.muted; font.pixelSize: 12; elide: Text.ElideRight; wrapMode: Text.NoWrap
                        text: [cell.modelData.author ? "por " + cell.modelData.author : "",
                               cell.modelData.version ? "v" + cell.modelData.version.replace(/^v/, "") : "",
                               cell.modelData.gestures ? cell.modelData.gestures + " gestos" : ""].filter(x => x).join(" · ")
                    }
                    Txt {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        text: cell.modelData.description || "Sin descripción."
                        color: cell.modelData.description ? Theme.textDim : Theme.muted
                        font.pixelSize: 13
                        maximumLineCount: 3
                        elide: Text.ElideRight
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Txt {
                            text: cell.modelData.source === page.store.defaultSource ? "Tienda oficial" : cell.modelData.sourceLabel
                            color: Theme.muted; font.pixelSize: 11; elide: Text.ElideRight; wrapMode: Text.NoWrap; Layout.fillWidth: true
                        }
                        PrimaryButton {
                            visible: !cell.downloading
                            enabled: page.store.busy === "" && cell.modelData.safe
                            text: cell.modelData.update ? "Actualizar" : (cell.modelData.installed ? "Instalar otra vez" : "Instalar")
                            glyph: cell.modelData.installed && !cell.modelData.update ? Theme.iCopy : Theme.iAdd
                            onClicked: {
                                const it = cell.modelData
                                if (it.update)
                                    confirm.ask("Actualizar «" + it.localProfileName + "»",
                                                "Se instalará la versión " + it.version + " (tienes la " + (it.installedVersion || "inicial") + "). "
                                                + "Las imágenes asignadas en ese perfil se reemplazan por las del paquete, así que tus cambios en ese perfil se pierden. "
                                                + "No se borra ninguna imagen ni gesto de tu biblioteca.",
                                                "Actualizar", () => page.store.update(it.url, it.sha256, it.source, it.localProfileId), true)
                                else
                                    page.store.install(it.url, it.sha256, it.source)
                            }
                        }
                        ProgressBar {
                            visible: cell.downloading
                            Layout.preferredWidth: 140
                            from: 0; to: 1
                            value: page.store.progress
                            indeterminate: page.store.progress <= 0
                        }
                    }
                }
            }
        }
    }

    // empty / loading states
    Column {
        anchors.centerIn: parent
        anchors.verticalCenterOffset: 60
        visible: page.store.items.length === 0
        spacing: 12
        Icon {
            glyph: page.store.loading ? Theme.iRefresh : Theme.iStore; size: 44; color: Theme.muted
            anchors.horizontalCenter: parent.horizontalCenter
            RotationAnimation on rotation { running: page.store.loading; loops: Animation.Infinite; from: 0; to: 360; duration: 1000 }
        }
        Txt {
            anchors.horizontalCenter: parent.horizontalCenter
            horizontalAlignment: Text.AlignHCenter
            color: Theme.muted
            text: page.store.loading ? "Buscando paquetes…"
                  : (page.store.sources.length === 0 ? "No tienes fuentes. Añade una o importa un archivo."
                     : "Todavía no hay paquetes en tus fuentes.\nTambién puedes importar un archivo .gesturepack.")
        }
    }
}
