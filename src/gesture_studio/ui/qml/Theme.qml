pragma Singleton
import QtQuick

// Brand palette taken from the logo (assets/logo.png).
QtObject {
    readonly property color purple: "#8a3dee"
    readonly property color purpleLight: "#a64df5"
    readonly property color orange: "#f26a0c"
    readonly property color orangeDeep: "#e4501a"
    readonly property color yellow: "#ffc542"
    readonly property color navy: "#1b1b3d"

    readonly property color bg: "#110f27"
    readonly property color sidebar: "#0c0a1e"
    readonly property color surface: "#1b1838"
    readonly property color surface2: "#24204a"
    readonly property color surfaceHover: "#2c2858"
    readonly property color border: "#2f2a5e"
    readonly property color text: "#f6f4ff"
    readonly property color textDim: "#c3bee6"
    readonly property color muted: "#8f8bb5"
    readonly property color ok: "#3ddc97"
    readonly property color warn: "#ffc542"
    readonly property color error: "#ff5d6c"

    readonly property int radius: 18
    readonly property int radiusSmall: 12
    readonly property string iconFont: "Segoe MDL2 Assets"

    // Segoe MDL2 Assets glyphs
    readonly property string iHome: "\uE80F"
    readonly property string iGesture: "\uE7C9"
    readonly property string iImage: "\uEB9F"
    readonly property string iProfile: "\uE77B"
    readonly property string iSettings: "\uE713"
    readonly property string iInfo: "\uE946"
    readonly property string iPlay: "\uE768"
    readonly property string iStop: "\uE71A"
    readonly property string iAdd: "\uE710"
    readonly property string iDelete: "\uE74D"
    readonly property string iEdit: "\uE70F"
    readonly property string iCamera: "\uE722"
    readonly property string iVideo: "\uE714"
    readonly property string iRefresh: "\uE72C"
    readonly property string iCheck: "\uE73E"
    readonly property string iClose: "\uE711"
    readonly property string iRecord: "\uE7C8"
    readonly property string iHeart: "\uEB51"
    readonly property string iFolder: "\uE838"
    readonly property string iWarning: "\uE7BA"
    readonly property string iCopy: "\uE8C8"
    readonly property string iBack: "\uE72B"
    readonly property string iLink: "\uE71B"
    readonly property string iLock: "\uE72E"
    readonly property string iStore: "\uE719"

    function alpha(c, a) { return Qt.rgba(c.r, c.g, c.b, a) }
}
