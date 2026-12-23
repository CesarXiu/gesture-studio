import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Record more samples for an existing gesture, or "poses to ignore".
AppPopup {
    id: d
    property string instructions: ""
    width: Math.min(820, parent ? parent.width - 80 : 820)
    height: Math.min(700, parent ? parent.height - 60 : 700)
    closePolicy: Popup.NoAutoClose

    function openFor(gid, title) {
        d.title = title
        d.subtitle = "Se captura solo cuando mantienes la pose quieta."
        open()
        d.instructions = backend.beginRecording(gid)
    }
    function save() {
        backend.saveRecording()
        close()
    }
    onClosed: backend.cancelRecording()

    Connections {
        target: backend.capture
        enabled: d.opened
        function onFinished() { d.save() }
    }
    CaptureView {
        Layout.fillWidth: true
        Layout.fillHeight: true
        instructions: d.instructions
        onFinishEarly: backend.capture.finish()
    }
}
