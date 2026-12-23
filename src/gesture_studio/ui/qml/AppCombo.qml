import QtQuick
import QtQuick.Controls

// ComboBox over a [{text, value}] model; set "current" to select a value.
ComboBox {
    id: c
    property var current
    signal picked(var value)
    textRole: "text"
    valueRole: "value"
    implicitHeight: 38
    implicitWidth: 220
    font.pixelSize: 14
    currentIndex: {
        for (let i = 0; i < model.length; i++)
            if (model[i].value === current) return i
        return -1
    }
    onActivated: (i) => picked(model[i].value)

    contentItem: Txt {
        leftPadding: 12
        text: c.displayText
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
        wrapMode: Text.NoWrap
    }
    indicator: Icon { glyph: "\uE70D"; size: 11; color: Theme.muted; x: c.width - width - 12; y: (c.height - height) / 2 }
    background: Rectangle {
        radius: Theme.radiusSmall
        color: c.hovered ? Theme.surfaceHover : Theme.surface2
        border.color: c.activeFocus ? Theme.purpleLight : Theme.border
    }
    delegate: ItemDelegate {
        required property var modelData
        required property int index
        width: c.width
        contentItem: Txt { text: modelData.text; wrapMode: Text.NoWrap; color: index === c.currentIndex ? Theme.yellow : Theme.text }
        background: Rectangle { color: hovered ? Theme.surfaceHover : "transparent"; radius: 8 }
    }
    popup: Popup {
        y: c.height + 4
        width: c.width
        padding: 6
        implicitHeight: Math.min(contentItem.implicitHeight + 12, 320)
        contentItem: ListView {
            clip: true
            implicitHeight: contentHeight
            model: c.popup.visible ? c.delegateModel : null
        }
        background: Rectangle { color: Theme.surface; radius: Theme.radiusSmall; border.color: Theme.border }
    }
}
