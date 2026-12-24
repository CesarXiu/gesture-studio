import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: root
    property bool allowClose: false   // set by the dev reloader
    readonly property bool canUnload: !backend.setupNeeded && !picker.visible && !prompt.visible
        && !confirm.visible && !gestureDialog.visible
        && !recordDialog.visible && !newGesture.visible && !christmas.visible
        && !settingsPage.dialogOpen
        && !packsPage.dialogOpen && !exportDialog.visible
    // side menu: drag its right edge; it snaps to icons only (navMin) or to
    // navOpenMin..navMax, whichever is closer
    readonly property int navMin: 80
    readonly property int navOpenMin: 236
    readonly property int navMax: 360
    readonly property int savedNavWidth: backend.settings.app ? backend.settings.app.sidebarWidth : 248
    property int dragNavWidth: -1     // raw pointer width while dragging
    function snapNav(w) { return w < (navMin + navOpenMin) / 2 ? navMin : Math.max(navOpenMin, Math.min(navMax, w)) }
    readonly property int navWidth: dragNavWidth >= 0 ? snapNav(dragNavWidth) : snapNav(savedNavWidth)
    readonly property bool navCollapsed: navWidth === navMin
    width: 1280
    height: 820
    minimumWidth: 1040
    minimumHeight: 680
    visible: false
    title: "Gesture Studio"
    color: Theme.bg
    font.family: "Segoe UI"

    onClosing: (close) => {
        if (allowClose) return
        close.accepted = false
        if (backend.closeToTray()) root.hide()
        else backend.quit()
    }
    onVisibilityChanged: {
        if (visibility === Window.Minimized || !visible) christmas.close()
    }

    Connections {
        target: backend
        function onToast(message, kind) { toast.show(message, kind) }
        function onShowPage(index) { backend.currentPage = index }
    }

    RowLayout {
        anchors.fill: parent
        spacing: 0

        // ---- sidebar
        Rectangle {
            Layout.fillHeight: true
            id: sidebar
            Layout.preferredWidth: root.navWidth
            Behavior on Layout.preferredWidth {
                enabled: root.dragNavWidth < 0 || root.navCollapsed
                NumberAnimation { duration: 180; easing.type: Easing.OutCubic }
            }
            color: Theme.sidebar
            clip: true

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 16
                anchors.topMargin: 20
                spacing: 6

                RowLayout {
                    spacing: 10
                    Layout.fillWidth: true
                    Layout.leftMargin: 4
                    Image { source: backend.logoUrl; Layout.preferredWidth: 40; Layout.preferredHeight: 40; fillMode: Image.PreserveAspectFit; mipmap: true }
                    Txt {
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        elide: Text.ElideRight
                        opacity: root.navCollapsed ? 0 : 1
                        Behavior on opacity { NumberAnimation { duration: 120 } }
                        textFormat: Text.StyledText
                        text: "Gesture <font color='" + Theme.yellow + "'>Studio</font>"
                        font.pixelSize: 19; font.bold: true; wrapMode: Text.NoWrap
                    }
                }

                // engine state badge + attached icon button
                Item {
                    id: stateBar
                    Layout.fillWidth: true
                    Layout.topMargin: 10
                    Layout.bottomMargin: 14
                    implicitHeight: 40
                    readonly property color tint: backend.status.error ? Theme.error : (backend.status.live ? Theme.ok : (backend.status.running || backend.status.busy ? Theme.warn : Theme.muted))

                    // badge (left part); its right end hides under the button
                    Rectangle {
                        anchors.left: parent.left
                        anchors.top: parent.top
                        anchors.bottom: parent.bottom
                        anchors.right: toggleBtn.horizontalCenter
                        opacity: root.navCollapsed ? 0 : 1
                        visible: opacity > 0
                        Behavior on opacity { NumberAnimation { duration: 120 } }
                        radius: height / 2
                        color: Theme.alpha(stateBar.tint, 0.14)
                        border.color: Theme.alpha(stateBar.tint, 0.45)
                    }
                    Row {
                        opacity: root.navCollapsed ? 0 : 1
                        visible: opacity > 0
                        Behavior on opacity { NumberAnimation { duration: 120 } }
                        anchors.left: parent.left
                        anchors.leftMargin: 16
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: 9
                        Rectangle {
                            width: 10; height: 10; radius: 5
                            anchors.verticalCenter: parent.verticalCenter
                            color: stateBar.tint
                            SequentialAnimation on opacity {
                                running: backend.status.live
                                loops: Animation.Infinite
                                alwaysRunToEnd: true
                                NumberAnimation { to: 0.35; duration: 800 }
                                NumberAnimation { to: 1; duration: 800 }
                            }
                        }
                        Txt {
                            anchors.verticalCenter: parent.verticalCenter
                            text: backend.status.running || backend.status.busy || backend.status.error ? backend.status.stateText : "Desactivado"
                            font.pixelSize: 16; font.bold: true
                            color: backend.status.live ? Theme.ok : Theme.text
                            wrapMode: Text.NoWrap
                        }
                    }

                    // collapsed: the ring around the round button carries the state colour
                    Rectangle {
                        visible: root.navCollapsed
                        anchors.fill: toggleBtn
                        anchors.margins: -4
                        radius: height / 2
                        color: "transparent"
                        border.width: 2
                        border.color: stateBar.tint
                        SequentialAnimation on opacity {
                            running: root.navCollapsed && backend.status.live
                            loops: Animation.Infinite
                            alwaysRunToEnd: true
                            NumberAnimation { to: 0.35; duration: 800 }
                            NumberAnimation { to: 1; duration: 800 }
                        }
                    }

                    // icon button (right part, joined to the badge; a circle when collapsed)
                    AbstractButton {
                        id: toggleBtn
                        anchors.right: parent.right
                        anchors.rightMargin: root.navCollapsed ? (parent.width - width) / 2 : 0
                        anchors.verticalCenter: parent.verticalCenter
                        height: root.navCollapsed ? 40 : parent.height
                        width: root.navCollapsed ? 40 : 52
                        readonly property bool busy: backend.status.busy || backend.status.state === "starting" || backend.status.state === "stopping"
                        enabled: !busy
                        hoverEnabled: true
                        onClicked: backend.toggleEngine()
                        ToolTip.visible: hovered
                        ToolTip.text: (root.navCollapsed ? (backend.status.running || backend.status.busy || backend.status.error ? backend.status.stateText : "Desactivado") + " · " : "")
                                      + (backend.status.running ? "Detener" : "Activar")
                        // always opaque, so the badge never shows through
                        readonly property color fill: busy ? "#4a4373" : (backend.status.running ? "#d93a4f" : Theme.purple)
                        background: Item {
                            Rectangle {   // rounded right end
                                anchors.fill: parent
                                radius: height / 2
                                color: toggleBtn.fill
                            }
                            Rectangle {   // square left edge where it meets the badge
                                visible: !root.navCollapsed
                                width: parent.width / 2; height: parent.height
                                color: toggleBtn.fill
                            }
                            Rectangle {
                                anchors.fill: parent
                                radius: height / 2
                                color: "white"
                                opacity: toggleBtn.pressed ? 0.22 : (toggleBtn.hovered ? 0.12 : 0)
                            }
                        }
                        contentItem: Item {
                            Text {
                                anchors.centerIn: parent
                                visible: !toggleBtn.busy
                                text: backend.status.running ? "■" : "▶"
                                font.family: "Segoe UI Symbol"
                                font.pixelSize: backend.status.running ? 17 : 15
                                color: "white"
                                anchors.horizontalCenterOffset: backend.status.running ? 0 : 2   // optical centring
                            }
                            Icon {
                                anchors.centerIn: parent
                                visible: toggleBtn.busy
                                glyph: Theme.iRefresh
                                size: 15
                                color: "white"
                                RotationAnimation on rotation {
                                    running: toggleBtn.busy
                                    loops: Animation.Infinite
                                    from: 0; to: 360; duration: 900
                                }
                            }
                        }
                        HoverHandler { cursorShape: Qt.PointingHandCursor }
                    }
                }

                Repeater {
                    model: [{ t: "Inicio", g: Theme.iHome }, { t: "Perfiles", g: Theme.iProfile },
                            { t: "Paquetes", g: Theme.iStore }, { t: "Ajustes", g: Theme.iSettings }]
                    delegate: NavItem {
                        required property var modelData
                        required property int index
                        Layout.fillWidth: true
                        text: modelData.t
                        glyph: modelData.g
                        collapsed: root.navCollapsed
                        current: backend.currentPage === index
                        onClicked: backend.currentPage = index
                    }
                }

                Item { Layout.fillHeight: true }

                NavItem {
                    Layout.fillWidth: true
                    collapsed: root.navCollapsed
                    text: "Acerca de"
                    glyph: Theme.iInfo
                    current: backend.currentPage === 4
                    onClicked: backend.currentPage = 4
                }
                Txt { visible: backend.devMode; text: root.navCollapsed ? "dev" : "modo dev · recarga al guardar"; color: Theme.orange; font.pixelSize: 11; Layout.alignment: Qt.AlignHCenter }
            }

            // resize handle on the right edge (double-click: icons only <-> normal)
            Item {
                anchors.top: parent.top
                anchors.bottom: parent.bottom
                anchors.right: parent.right
                width: 8
                Rectangle {
                    anchors.right: parent.right
                    anchors.top: parent.top
                    anchors.bottom: parent.bottom
                    width: 2
                    color: Theme.purple
                    opacity: dragArea.pressed ? 0.9 : (dragArea.containsMouse ? 0.5 : 0)
                    Behavior on opacity { NumberAnimation { duration: 120 } }
                }
                MouseArea {
                    id: dragArea
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.SizeHorCursor
                    preventStealing: true
                    onPositionChanged: (mouse) => {
                        if (!pressed) return
                        const x = mapToItem(sidebar.parent, mouse.x, 0).x
                        root.dragNavWidth = Math.round(x)
                    }
                    onReleased: {
                        if (root.dragNavWidth < 0) return
                        const w = root.snapNav(root.dragNavWidth)
                        root.dragNavWidth = -1
                        if (w !== root.savedNavWidth) backend.setSetting("app", "sidebarWidth", w)
                    }
                    onDoubleClicked: backend.setSetting("app", "sidebarWidth", root.navCollapsed ? 248 : root.navMin)
                }
            }
        }

        // ---- pages
        StackLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.bottomMargin: backend.performance !== "" ? 44 : 0
            currentIndex: backend.currentPage

            HomePage {}
            ProfilesPage {
                onExportProfile: (pid) => exportDialog.openFor(pid)
                onEditGesture: (pid, gid) => gestureDialog.openFor(pid, gid)
                onNewGesture: (pid) => newGesture.start(pid)
            }
            PacksPage { id: packsPage }
            SettingsPage { id: settingsPage; onRecordNegatives: recordDialog.openFor("default", "Poses a ignorar") }
            AboutPage { onChristmasRequested: christmas.open() }
        }
    }

    // ---- shared dialogs (looked up by id from the pages)
    ImagePicker { id: picker }
    TextPrompt { id: prompt }
    ConfirmDialog { id: confirm }
    GestureDialog {
        id: gestureDialog
        onRecordMore: (gid) => {
            const g = gestureDialog.g
            recordDialog.openFor(gid, "Más ejemplos" + (g ? " de «" + g.name + "»" : ""))
        }
    }
    RecordDialog { id: recordDialog }
    NewGestureDialog { id: newGesture }
    ExportDialog { id: exportDialog }
    Connections {
        target: backend.store
        function onInstalled(pid, name) {
            confirm.ask("Paquete instalado", "Se añadió el perfil «" + name + "». ¿Quieres activarlo ahora?", "Activar",
                        () => backend.switchProfile(pid), true)
        }
    }

    Popup {
        id: christmas
        objectName: "christmasPopup"
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: Math.min(720, parent.width - 64)
        height: Math.min(650, parent.height - 48)
        padding: 16
        modal: true
        focus: true
        closePolicy: Popup.CloseOnEscape
        Overlay.modal: Rectangle { color: "#c9050910" }
        background: Rectangle { color: "#070d13"; border.color: "#344954"; radius: 22 }

        contentItem: Item {
            ChristmasTree {
                objectName: "christmasTree"
                anchors.fill: parent
                anchors.bottomMargin: 40
                active: christmas.opened
            }
            Txt {
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.bottom: parent.bottom
                anchors.bottomMargin: 12
                text: "¡Feliz Navidad!"
                color: "#ffe4ac"
                font.family: "Consolas"
                font.pixelSize: 20
                font.bold: true
            }
            GhostButton {
                anchors.top: parent.top
                anchors.right: parent.right
                glyph: Theme.iClose
                compact: true
                onClicked: christmas.close()
            }
        }
    }

    SetupWizard {
        objectName: "setupWizard"
        anchors.fill: parent
        visible: backend.setupNeeded
        z: 50
    }

    Pill {
        objectName: "performancePill"
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.margins: 18
        visible: backend.performance !== ""
        text: backend.performance
        tint: Theme.textDim
        color: Theme.surface2
        dot: true
        implicitHeight: 34
        z: 60
    }

    Toast {
        id: toast
        parent: Overlay.overlay
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 24
        z: 1000
    }
}
