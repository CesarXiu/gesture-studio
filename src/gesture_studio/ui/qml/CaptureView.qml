import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Live camera + countdown + progress for backend.capture.
ColumnLayout {
    id: cv
    property string instructions: ""
    readonly property var cap: backend.capture
    signal finishEarly()
    spacing: 12

    Txt { text: cv.instructions; color: Theme.textDim; Layout.fillWidth: true }

    LivePreview {
        id: preview
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.minimumHeight: 260
        kind: "camera"
        placeholder: "Encendiendo la cámara…"

        Rectangle {
            anchors.centerIn: parent
            visible: cv.cap.phase === "countdown"
            width: 120; height: 120; radius: 60
            color: Theme.alpha(Theme.navy, 0.8)
            border.color: Theme.yellow; border.width: 3
            Txt { anchors.centerIn: parent; text: cv.cap.countdown; font.pixelSize: 54; font.bold: true; color: Theme.yellow }
        }
        Pill {
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 14
            visible: cv.cap.message !== "" && cv.cap.phase !== "countdown"
            text: cv.cap.message
            tint: cv.cap.phase === "error" ? Theme.error : (cv.cap.message === "Capturada" || cv.cap.message === "Listo" ? Theme.ok : Theme.yellow)
            implicitHeight: 34
        }
        Connections {
            target: cv.cap
            function onCaptured_one() { preview.blink() }
        }
    }

    RowLayout {
        Layout.fillWidth: true
        spacing: 12
        Rectangle {
            Layout.fillWidth: true
            height: 10; radius: 5
            color: Theme.surface2
            Rectangle {
                width: cv.cap.target > 0 ? parent.width * Math.min(1, cv.cap.captured / cv.cap.target) : 0
                height: parent.height; radius: 5
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: Theme.purple }
                    GradientStop { position: 1; color: Theme.orange }
                }
                Behavior on width { NumberAnimation { duration: 180 } }
            }
        }
        Txt { text: cv.cap.captured + " / " + cv.cap.target; color: Theme.textDim; wrapMode: Text.NoWrap }
    }

    RowLayout {
        Layout.fillWidth: true
        spacing: 10
        GhostButton {
            text: cv.cap.phase === "paused" ? "Continuar" : "Pausa"
            enabled: cv.cap.phase === "capturing" || cv.cap.phase === "paused"
            onClicked: cv.cap.togglePause()
        }
        GhostButton { text: "Empezar de nuevo"; glyph: Theme.iRefresh; onClicked: cv.cap.restart() }
        Item { Layout.fillWidth: true }
        PrimaryButton {
            text: "Terminar ya"
            enabled: cv.cap.captured >= backend.minSamples
            onClicked: cv.finishEarly()
        }
    }
}
