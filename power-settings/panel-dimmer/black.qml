import QtQuick
import Quickshell
import Quickshell.Wayland

// Some panels still display an image at hardware brightness zero.
ShellRoot {
    Variants {
        model: Quickshell.screens.filter(s => s.name === Quickshell.env("DIMMER_PANEL"))
        PanelWindow {
            required property var modelData
            screen: modelData
            color: "black"
            anchors { top: true; bottom: true; left: true; right: true }
            exclusionMode: ExclusionMode.Ignore
            mask: Region {}
            WlrLayershell.layer: WlrLayer.Overlay
            WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
            WlrLayershell.namespace: "panel-dimmer-black"
        }
    }
}
