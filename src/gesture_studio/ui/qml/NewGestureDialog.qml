import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// 1) name and hands  2) guided capture  3) test and pick the image.
AppPopup {
    id: d
    property int step: 0
    property int hands: 1
    property string side: "any"
    property string error: ""
    property string createdId: ""
    property string imageId: ""
    property string profileId: ""   // the new gesture gets its image in this profile
    readonly property var imageInfo: {
        const list = backend.images
        for (let i = 0; i < list.length; i++) if (list[i].id === imageId) return list[i]
        return null
    }
    width: Math.min(860, parent ? parent.width - 80 : 860)
    height: Math.min(720, parent ? parent.height - 60 : 720)
    closePolicy: Popup.NoAutoClose
    title: ["Nuevo gesto", "Enséñale tu gesto", "¡Pruébalo!"][step]
    subtitle: ["Ponle nombre y dinos cuántas manos usa.",
               "Haz el gesto frente a la cámara. Entre capturas muévelo un poco: más cerca, más lejos, girado…",
               "Haz el gesto y comprueba que se reconoce. Luego elige qué imagen mostrará."][step]

    function start(pid) {
        profileId = pid || ""
        step = 0; hands = 1; side = "any"; error = ""; createdId = ""; imageId = ""
        nameField.text = ""
        open()
        nameField.forceActiveFocus()
    }
    function next() {
        const err = backend.beginNewGesture(nameField.text, hands, side)
        if (err) { error = err; return }
        error = ""
        step = 1
    }
    function captured() {
        const id = backend.saveNewGesture()
        if (!id) { backend.capture.restart(); return }
        createdId = id
        step = 2
        backend.capture.startTest(id)
    }
    function finish() {
        if (createdId && imageId) backend.bindImage(profileId, createdId, imageId)
        close()
    }
    onClosed: backend.cancelRecording()

    Connections {
        target: backend.capture
        enabled: d.opened && d.step === 1
        function onFinished() { d.captured() }
    }

    // step dots
    Row {
        spacing: 8
        Repeater {
            model: 3
            delegate: Rectangle {
                required property int index
                width: index === d.step ? 28 : 10; height: 10; radius: 5
                color: index <= d.step ? Theme.yellow : Theme.surface2
                Behavior on width { NumberAnimation { duration: 160 } }
            }
        }
    }

    StackLayout {
        Layout.fillWidth: true
        Layout.fillHeight: true
        currentIndex: d.step

        // -- 1: name and hands
        ColumnLayout {
            spacing: 14
            Txt { text: "Nombre del gesto"; color: Theme.muted; font.pixelSize: 12 }
            AppTextField { id: nameField; Layout.fillWidth: true; placeholderText: "Ej.: Victoria, Corazón, Pulgar arriba…"; onAccepted: d.next() }
            Txt { text: "¿Cuántas manos?"; color: Theme.muted; font.pixelSize: 12; Layout.topMargin: 6 }
            RowLayout {
                spacing: 14
                Repeater {
                    model: [{ n: 1, emoji: "✋", text: "Una mano" }, { n: 2, emoji: "🙌", text: "Dos manos" }]
                    delegate: Card {
                        required property var modelData
                        Layout.preferredWidth: 200
                        hoverable: true
                        highlighted: d.hands === modelData.n
                        onClicked: d.hands = modelData.n
                        Txt { text: modelData.emoji; font.pixelSize: 40; Layout.alignment: Qt.AlignHCenter; textFormat: Text.PlainText }
                        Txt { text: modelData.text; font.bold: true; Layout.alignment: Qt.AlignHCenter }
                    }
                }
            }
            ColumnLayout {
                visible: d.hands === 1
                spacing: 8
                Txt { text: "¿Con qué mano?"; color: Theme.muted; font.pixelSize: 12; Layout.topMargin: 6 }
                Segmented {
                    model: [{ text: "Cualquiera", value: "any" }, { text: "Izquierda", value: "left" }, { text: "Derecha", value: "right" }]
                    current: d.side
                    onPicked: (v) => d.side = v
                }
            }
            Txt { text: d.error; visible: d.error !== ""; color: Theme.error }
            Item { Layout.fillHeight: true }
            RowLayout {
                Layout.fillWidth: true
                Icon { glyph: Theme.iLock; color: Theme.muted }
                Txt { text: "Solo se guardan medidas de la posición de tus dedos, nunca fotos de la cámara."; color: Theme.muted; font.pixelSize: 12; Layout.fillWidth: true }
                GhostButton { text: "Cancelar"; onClicked: d.close() }
                PrimaryButton { text: "Siguiente"; onClicked: d.next() }
            }
        }

        // -- 2: capture
        ColumnLayout {
            spacing: 10
            CaptureView {
                Layout.fillWidth: true
                Layout.fillHeight: true
                instructions: (d.hands === 2 ? "Usa las dos manos. " : "") + "Mantén la pose quieta un momento en cada captura."
                onFinishEarly: backend.capture.finish()
            }
            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                GhostButton { text: "Cancelar"; onClicked: d.close() }
            }
        }

        // -- 3: test and image
        ColumnLayout {
            spacing: 12
            RowLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 18
                LivePreview { kind: "camera"; Layout.fillWidth: true; Layout.fillHeight: true }
                ColumnLayout {
                    Layout.preferredWidth: 220
                    Layout.fillWidth: false
                    Layout.fillHeight: true
                    spacing: 10
                    Txt { text: "Imagen"; color: Theme.muted; font.pixelSize: 12 }
                    MediaThumb {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 190
                        source: d.imageInfo ? d.imageInfo.url : ""
                        emptyText: "Sin elegir"
                    }
                    GhostButton {
                        Layout.fillWidth: true
                        text: d.imageId ? "Cambiar imagen" : "Elegir imagen"
                        glyph: Theme.iImage
                        onClicked: picker.pick("Imagen para tu gesto", d.imageId, (id) => d.imageId = id)
                    }
                    Item { Layout.fillHeight: true }
                }
            }
            Rectangle {
                Layout.fillWidth: true
                implicitHeight: 52
                radius: Theme.radiusSmall
                color: backend.capture.testOk ? Theme.alpha(Theme.ok, 0.15) : Theme.surface2
                border.color: backend.capture.testOk ? Theme.ok : Theme.border
                Txt {
                    anchors.centerIn: parent
                    text: backend.capture.testText
                    font.pixelSize: 18; font.bold: true
                    color: backend.capture.testOk ? Theme.ok : Theme.textDim
                }
            }
            RowLayout {
                Layout.fillWidth: true
                Txt { text: "Si no lo reconoce bien, luego puedes grabar más ejemplos o subir la sensibilidad."; color: Theme.muted; font.pixelSize: 12; Layout.fillWidth: true }
                PrimaryButton { text: "Guardar gesto"; glyph: Theme.iCheck; onClicked: d.finish() }
            }
        }
    }
}
