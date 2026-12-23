import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: page
    readonly property var a: backend.about
    property int heartClicks: 0
    signal christmasRequested()
    onVisibleChanged: if (!visible) heartClicks = 0

    Component {
        id: heartParticle
        Icon {
            id: particle
            property real travelX: 0
            property real travelY: 0
            property real spin: 0
            property int lifetime: 720
            readonly property real startX: (parent.width - width) / 2
            readonly property real startY: (parent.height - height) / 2
            glyph: Theme.iHeart
            x: startX
            y: startY
            scale: 0.6
            opacity: 0.95
            Component.onCompleted: flight.start()

            SequentialAnimation {
                id: flight
                ParallelAnimation {
                    NumberAnimation { target: particle; property: "x"; to: particle.startX + particle.travelX; duration: particle.lifetime; easing.type: Easing.OutCubic }
                    NumberAnimation { target: particle; property: "y"; to: particle.startY + particle.travelY; duration: particle.lifetime; easing.type: Easing.OutCubic }
                    NumberAnimation { target: particle; property: "rotation"; to: particle.spin; duration: particle.lifetime; easing.type: Easing.OutQuad }
                    SequentialAnimation {
                        NumberAnimation { target: particle; property: "scale"; to: 1.1; duration: 150; easing.type: Easing.OutBack }
                        NumberAnimation { target: particle; property: "scale"; to: 0.65; duration: particle.lifetime - 150 }
                    }
                    SequentialAnimation {
                        PauseAnimation { duration: 180 }
                        NumberAnimation { target: particle; property: "opacity"; to: 0; duration: particle.lifetime - 180; easing.type: Easing.InQuad }
                    }
                }
                ScriptAction { script: particle.destroy() }
            }
        }
    }

    ScrollView {
        id: scroll
        anchors.fill: parent
        contentWidth: availableWidth
        contentHeight: aboutContent.height

        ColumnLayout {
            id: aboutContent
            width: Math.min(720, scroll.availableWidth - 64)
            height: Math.max(implicitHeight, scroll.availableHeight)
            x: (scroll.availableWidth - width) / 2
            spacing: 0

            Item { Layout.preferredHeight: 36 }
            Image {
                source: backend.logoUrl
                Layout.preferredWidth: 164
                Layout.preferredHeight: 164
                Layout.alignment: Qt.AlignHCenter
                fillMode: Image.PreserveAspectFit
                smooth: true
                mipmap: true
            }
            ColumnLayout {
                Layout.alignment: Qt.AlignHCenter
                Layout.topMargin: 20
                spacing: 8
                Txt { text: a.name; font.pixelSize: 38; font.bold: true; Layout.alignment: Qt.AlignHCenter }
                Txt { text: a.tagline; font.pixelSize: 17; color: Theme.yellow; Layout.alignment: Qt.AlignHCenter }
                Pill { text: "Versión " + a.version; tint: Theme.purpleLight; Layout.alignment: Qt.AlignHCenter; Layout.topMargin: 4 }
            }
            Txt {
                text: a.description
                color: Theme.textDim
                horizontalAlignment: Text.AlignHCenter
                Layout.fillWidth: true
                Layout.maximumWidth: 620
                Layout.alignment: Qt.AlignHCenter
                Layout.topMargin: 28
                font.pixelSize: 15
                lineHeight: 1.25
            }

            // Dedication card with the brand gradient border.
            Rectangle {
                Layout.fillWidth: true
                Layout.topMargin: 36
                implicitHeight: 120
                radius: Theme.radius + 2
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: Theme.purple }
                    GradientStop { position: 0.5; color: Theme.orange }
                    GradientStop { position: 1; color: Theme.yellow }
                }
                Rectangle {
                    id: ded
                    anchors.fill: parent
                    anchors.margins: 2
                    radius: Theme.radius
                    color: Theme.surface
                    Item {
                        id: particleLayer
                        objectName: "heartParticleLayer"
                        anchors.fill: parent
                        anchors.margins: 8
                        clip: true

                        function burst() {
                            const colors = [Theme.orange, Theme.yellow, "#ff779f", Theme.purpleLight]
                            for (let i = 0; i < 8; i++) {
                                const direction = i % 2 === 0 ? -1 : 1
                                const distance = Math.min(width * 0.35, 48 + Math.random() * 120)
                                heartParticle.createObject(particleLayer, {
                                    travelX: direction * distance,
                                    travelY: (Math.random() - 0.5) * (height - 24),
                                    spin: direction * (12 + Math.random() * 35),
                                    size: 11 + Math.floor(Math.random() * 9),
                                    color: colors[i % colors.length],
                                    lifetime: 620 + Math.floor(Math.random() * 250)
                                })
                            }
                        }
                    }
                    Icon {
                        anchors.centerIn: parent
                        glyph: Theme.iHeart
                        size: 36
                        color: Theme.orange
                        scale: heartClick.pressed ? 0.86 : 1
                        Behavior on scale { NumberAnimation { duration: 160; easing.type: Easing.OutBack } }
                    }
                    MouseArea {
                        id: heartClick
                        objectName: "dedicationHeart"
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: {
                            particleLayer.burst()
                            page.heartClicks++
                            if (page.heartClicks === 7) {
                                page.heartClicks = 0
                                page.christmasRequested()
                            }
                        }
                    }
                }
            }

            Item { Layout.fillHeight: true; Layout.minimumHeight: 38; Layout.preferredHeight: 38 }

            ColumnLayout {
                objectName: "aboutFooter"
                Layout.fillWidth: true
                Layout.maximumWidth: 620
                Layout.alignment: Qt.AlignHCenter
                spacing: 12
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 12
                    Icon { glyph: Theme.iLock; color: Theme.muted }
                    Txt { text: "Privacidad: la imagen de tu cámara se procesa solo en tu equipo. De tus gestos se guardan medidas de los dedos, nunca fotos."; color: Theme.muted; font.pixelSize: 13; Layout.fillWidth: true; lineHeight: 1.25 }
                }
                Txt { text: a.credits; color: Theme.muted; font.pixelSize: 12; Layout.alignment: Qt.AlignHCenter; Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter }
            }
            Item { Layout.preferredHeight: 24 }
        }
    }
}
