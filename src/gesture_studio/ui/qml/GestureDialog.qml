import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// One gesture of a profile: its image there, plus the gesture itself (name,
// on/off, and for own gestures sensitivity and samples), shared by all profiles.
AppPopup {
    id: d
    property string gid: ""
    property string pid: ""
    readonly property var prof: {
        const list = backend.profiles
        for (let i = 0; i < list.length; i++) if (list[i].id === pid) return list[i]
        return null
    }
    readonly property var row: {
        if (!prof) return null
        for (let i = 0; i < prof.rows.length; i++) if (prof.rows[i].gestureId === gid) return prof.rows[i]
        return null
    }
    readonly property var g: {
        const list = backend.gestures
        for (let i = 0; i < list.length; i++) if (list[i].id === gid) return list[i]
        return null
    }
    signal recordMore(string gid)
    width: Math.min(760, parent ? parent.width - 80 : 760)
    title: g ? g.name : ""
    subtitle: g ? (g.custom ? "Gesto propio · " + g.kind : "Gesto incluido · se detecta automáticamente") : ""

    function openFor(profileId, id) { pid = profileId; gid = id; open() }
    onGChanged: if (opened && g === null) close()

    RowLayout {
        Layout.fillWidth: true
        spacing: 24
        visible: d.g !== null

        ColumnLayout {
            Layout.preferredWidth: 240
            Layout.fillWidth: false
            Layout.alignment: Qt.AlignTop
            spacing: 10
            MediaThumb {
                Layout.preferredWidth: 240
                Layout.preferredHeight: 220
                source: d.row ? d.row.imageUrl : ""
                placeholder: d.g ? d.g.emoji : ""
                emptyText: "Sin imagen"
            }
            PrimaryButton {
                visible: d.prof !== null
                Layout.fillWidth: true
                text: d.row && d.row.imageId ? "Cambiar imagen" : "Elegir imagen"
                glyph: Theme.iImage
                onClicked: picker.pick("Imagen para «" + d.g.name + "»", d.row ? d.row.imageId : "", (id) => backend.bindImage(d.pid, d.gid, id))
            }
            Txt { text: d.prof ? "En el perfil «" + d.prof.name + "»" : "Crea o instala un perfil para ponerle imagen"; wrapMode: Text.WordWrap; horizontalAlignment: Text.AlignHCenter; Layout.fillWidth: true; color: Theme.muted; font.pixelSize: 12; Layout.alignment: Qt.AlignHCenter }
        }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.alignment: Qt.AlignTop
            spacing: 14

            Txt {
                Layout.fillWidth: true
                text: "Los gestos son de toda la app: el nombre, si está activo y sus ejemplos valen para todos los perfiles; la imagen es solo de este."
                color: Theme.muted; font.pixelSize: 12
            }
            Txt { text: "Nombre"; color: Theme.muted; font.pixelSize: 12 }
            RowLayout {
                Layout.fillWidth: true
                AppTextField {
                    id: nameField
                    Layout.fillWidth: true
                    text: d.g ? d.g.name : ""
                    onAccepted: backend.renameGesture(d.gid, text)
                }
                GhostButton {
                    glyph: Theme.iCheck
                    visible: d.g !== null && nameField.text !== d.g.name
                    onClicked: backend.renameGesture(d.gid, nameField.text)
                }
            }

            AppSwitch {
                title: "Activo"
                description: "Si lo desactivas, no muestra nada en ningún perfil."
                checked: d.g ? d.g.enabled : false
                onToggled: (on) => backend.setGestureEnabled(d.gid, on)
            }

            ColumnLayout {
                visible: d.g !== null && d.g.custom
                Layout.fillWidth: true
                spacing: 8
                RowLayout {
                    Layout.fillWidth: true
                    Txt { text: "Sensibilidad"; font.bold: true; Layout.fillWidth: true }
                    Txt { text: d.g ? sens.value.toFixed(2) : ""; color: Theme.yellow }
                }
                Slider {
                    id: sens
                    Layout.fillWidth: true
                    from: 0.5; to: 2.0; stepSize: 0.05
                    value: d.g && d.g.custom ? d.g.sensitivity : 1
                    onPressedChanged: if (!pressed) backend.setSensitivity(d.gid, value)
                    background: Rectangle {
                        x: sens.leftPadding; y: sens.topPadding + sens.availableHeight / 2 - height / 2
                        width: sens.availableWidth; height: 6; radius: 3
                        color: Theme.surface2
                        Rectangle {
                            width: sens.visualPosition * parent.width; height: parent.height; radius: 3
                            gradient: Gradient {
                                orientation: Gradient.Horizontal
                                GradientStop { position: 0; color: Theme.purple }
                                GradientStop { position: 1; color: Theme.orange }
                            }
                        }
                    }
                    handle: Rectangle {
                        x: sens.leftPadding + sens.visualPosition * (sens.availableWidth - width)
                        y: sens.topPadding + sens.availableHeight / 2 - height / 2
                        width: 20; height: 20; radius: 10
                        color: Theme.yellow
                    }
                }
                RowLayout {
                    Layout.fillWidth: true
                    Txt { text: "Más estricto"; color: Theme.muted; font.pixelSize: 12; Layout.fillWidth: true }
                    Txt { text: "Más fácil"; color: Theme.muted; font.pixelSize: 12 }
                }
                Txt {
                    Layout.fillWidth: true
                    text: d.g ? (d.g.samples + " ejemplos grabados" + (d.g.needsSamples ? " · graba al menos " + backend.minSamples : "")) : ""
                    color: d.g && d.g.needsSamples ? Theme.warn : Theme.muted
                    font.pixelSize: 13
                }
                Flow {
                    Layout.fillWidth: true
                    spacing: 8
                    GhostButton { text: "Grabar más ejemplos"; glyph: Theme.iRecord; onClicked: { d.close(); d.recordMore(d.gid) } }
                    GhostButton {
                        text: "Volver a grabar"
                        glyph: Theme.iRefresh
                        onClicked: confirm.ask("Volver a grabar", "Se borrarán los ejemplos de «" + d.g.name + "» y grabarás unos nuevos. Su nombre e imágenes se conservan.", "Borrar y grabar",
                                               () => { const id = d.gid; backend.clearSamples(id); d.close(); d.recordMore(id) })
                    }
                    GhostButton {
                        text: "Eliminar gesto"
                        glyph: Theme.iDelete
                        danger: true
                        onClicked: confirm.ask("Eliminar gesto", "¿Eliminar «" + d.g.name + "», sus ejemplos y sus imágenes en todos los perfiles?", "Eliminar",
                                               () => backend.deleteGesture(d.gid))
                    }
                }
            }
        }
    }
}
