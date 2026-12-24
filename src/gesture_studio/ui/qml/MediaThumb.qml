import QtQuick

// Thumbnail of a library image, or a friendly placeholder.
Rectangle {
    id: thumb
    property string source: ""
    property bool video: false
    property string emptyText: "Sin imagen"
    property string placeholder: ""   // generic emoji of the gesture, shown while it has no image
    radius: Theme.radiusSmall
    color: "#0f0d24"
    border.color: Theme.border

    Image {
        anchors.fill: parent
        anchors.margins: 8
        source: parent.source
        fillMode: Image.PreserveAspectFit
        asynchronous: true
        smooth: true
        sourceSize.width: 320
        sourceSize.height: 320
        visible: parent.source !== ""
    }
    Column {
        anchors.centerIn: parent
        visible: parent.source === ""
        spacing: 6
        Icon { visible: placeholder === ""; glyph: Theme.iImage; size: 26; color: Theme.muted; anchors.horizontalCenter: parent.horizontalCenter }
        Text {
            visible: placeholder !== ""
            text: placeholder
            font.family: "Segoe UI Emoji"
            font.pixelSize: Math.max(22, Math.min(56, Math.min(thumb.width / Math.max(2, placeholder.length * 0.9), thumb.height * 0.34)))
            opacity: 0.85
            anchors.horizontalCenter: parent.horizontalCenter
        }
        Txt { text: emptyText; color: Theme.muted; font.pixelSize: 12; anchors.horizontalCenter: parent.horizontalCenter }
    }
    Pill { visible: video; text: "▶ vídeo"; tint: Theme.yellow; anchors.left: parent.left; anchors.top: parent.top; anchors.margins: 8 }
}
