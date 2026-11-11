import QtQuick 6.11
import Quickshell
import Quickshell.Io

// Stable entry point. The shell keeps compiled QML per file path for its whole
// run, so new code needs a new path. install.py copies each version of the
// overlay to build/ui-<commit>/ and names it in build/current.json, and this
// loader follows that file. Without it, the overlay loads from src/ui.
// Keep this file unchanged across updates: a change here needs a shell restart.
Item {
  id: root
  property real availableHeight: Quickshell.screens[0]?.height || 720
  readonly property var dashboard: overlay.item ? overlay.item.dashboard : undefined
  readonly property url buildRoot: Qt.resolvedUrl("../../build/")
  property string revision: ""
  FileView {
    path: String(root.buildRoot).replace(/^file:\/\//, "") + "current.json"
    watchChanges: true
    onFileChanged: reload()
    onLoaded: {
      try {
        var value = JSON.parse(text())
        if (/^[0-9a-f]{12}$/.test(value.revision)) root.revision = value.revision
      } catch (e) {}
    }
    onLoadFailed: root.revision = ""
  }
  Loader {
    id: overlay
    source: root.revision ? root.buildRoot + "ui-" + root.revision + "/Bugs.qml" : Qt.resolvedUrl("Bugs.qml")
    onLoaded: item.availableHeight = Qt.binding(function() { return root.availableHeight })
  }
}
