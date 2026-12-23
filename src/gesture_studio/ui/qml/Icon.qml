import QtQuick

Text {
    property string glyph: ""
    property int size: 16
    text: glyph
    color: Theme.text
    font.family: Theme.iconFont
    font.pixelSize: size
    horizontalAlignment: Text.AlignHCenter
    verticalAlignment: Text.AlignVCenter
}
