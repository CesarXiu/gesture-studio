import QtQuick

// Live frames from the engine ("camera" or "output"), ~15 fps while visible.
Rectangle {
    id: lp
    property string kind: "camera"
    property string placeholder: "La cámara está apagada"
    property bool flash: false
    readonly property bool covered: backend.streamerCovered && (kind === "camera" || backend.status.mode === "webcam_overlay")
    readonly property bool active: !covered && visible && backend.status.running && Window.window !== null
        && Window.window.visible && Window.window.visibility !== Window.Minimized
    property int counter: 0
    radius: Theme.radiusSmall
    color: "#0a0918"
    clip: true

    Timer {
        interval: 66
        repeat: true
        running: lp.active
        onTriggered: lp.counter++
    }
    Image {
        id: img
        anchors.fill: parent
        anchors.margins: 1
        fillMode: Image.PreserveAspectFit
        cache: false
        smooth: true
        visible: lp.active
        source: lp.active ? "image://frames/" + lp.kind + "/" + lp.counter : ""
    }
    Column {
        anchors.centerIn: parent
        spacing: 10
        visible: !lp.active
        Icon { glyph: lp.covered ? Theme.iLock : (lp.kind === "camera" ? Theme.iCamera : Theme.iVideo); size: 34; color: lp.covered ? Theme.yellow : Theme.muted; anchors.horizontalCenter: parent.horizontalCenter }
        Txt { text: lp.covered ? "Modo streamer activado" : (backend.status.busy ? "Encendiendo…" : lp.placeholder); color: lp.covered ? Theme.yellow : Theme.muted; font.pixelSize: 13; anchors.horizontalCenter: parent.horizontalCenter }
        Txt { visible: lp.covered; text: "Cámara oculta"; color: Theme.muted; font.pixelSize: 12; anchors.horizontalCenter: parent.horizontalCenter }
    }
    Rectangle {
        anchors.fill: parent
        radius: parent.radius
        color: "transparent"
        border.width: 6
        border.color: Theme.yellow
        opacity: 0
        SequentialAnimation on opacity {
            id: flashAnim
            running: false
            NumberAnimation { to: 1; duration: 60 }
            NumberAnimation { to: 0; duration: 260 }
        }
    }
    function blink() { flashAnim.restart() }
}
