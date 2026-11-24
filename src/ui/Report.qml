import QtQuick 6.11
import QtQuick.Controls as QQC
import Quickshell
import Quickshell.Io
import qs.Commons as Theme
import qs.Ui as Ui
Column {
  id: root
  property bool editing: false
  property bool captureHidden: false
  property string kind: "prompt"
  property string message: ""
  property bool failed: false
  property bool loaded: false
  property real availableHeight: 720
  // Drawn under the editor so text keeps its contrast on a see-through panel.
  property color fieldBacking: "transparent"
  property string operation: ""
  property string payload: ""
  property string submittedId: ""
  property string deliveredReply: ""
  property string connection: "default"
  property string connectionName: "Agent"
  property var connections: []
  // The connection a submission went to, kept while its receipt is shown.
  property string submittedTo: ""
  signal destinationChosen(string id)
  readonly property bool busy: job.running || captureDelay.running
  readonly property alias body: editor.text
  signal finished()
  spacing: Theme.Style.spacing.md
  visible: editing
  function open() {
    editing = true
    message = ""
    if (!loaded) run("load", {})
    else Qt.callLater(() => editor.forceActiveFocus())
  }
  function focusEditor() { Qt.callLater(() => editor.forceActiveFocus()) }
  function run(action, value) {
    if (job.running) return false
    operation = action
    payload = JSON.stringify(value) + "\n"
    job.command = [Quickshell.env("HOME") + "/.local/bin/bugs-report", action, "--connection", root.connection]
    job.running = true
    return true
  }
  function changed() { if (loaded) saveDelay.restart() }
  function close() {
    if (busy) return
    saveDelay.stop()
    run("save", {body: editor.text, kind: kind})
    editing = false
    finished()
  }
  function submit(screen) {
    if (busy || !editor.text.trim()) return
    saveDelay.stop()
    failed = false
    submittedId = ""
    deliveredReply = ""
    message = "Saving report…"
    if (screen) {
      // Persist before hiding; capture starts after the compositor can repaint.
      if (run("save", {body: editor.text, kind: kind})) screenPending = true
    } else run("submit", {body: editor.text, kind: kind, screen: false})
  }
  property bool screenPending: false
  FileView {
    path: root.submittedId ? Quickshell.env("HOME") + "/.local/state/bugs-reports/reports/" + root.submittedId + "/receipt.json" : ""
    watchChanges: true
    printErrors: false
    onLoaded: {
      try {
        var receipt = JSON.parse(text())
        root.deliveredReply = String(receipt.status || "Received") + " · " + String(receipt.reply || "")
      } catch (error) {}
    }
    onFileChanged: reload()
  }
  Timer {
    id: captureDelay
    interval: 300
    onTriggered: root.run("submit", {body: editor.text, kind: root.kind, screen: true})
  }
  Timer {
    id: saveDelay
    interval: 650
    onTriggered: {
      if (job.running) restart()
      else root.run("save", {body: editor.text, kind: root.kind})
    }
  }
  Process {
    id: job
    stdinEnabled: true
    property string response: ""
    onStarted: { response = ""; write(root.payload); root.payload = "" }
    stdout: StdioCollector { onStreamFinished: job.response = text }
    onExited: (code, status) => {
      var result
      try { result = JSON.parse(response) } catch (e) { result = {ok: false, error: "Report helper unavailable; text is retained"} }
      root.captureHidden = false
      if (!result.ok || code !== 0) {
        root.screenPending = false
        root.failed = true
        root.message = result.error || "Could not save report; text is retained"
        return
      }
      if (root.operation === "load") {
        editor.text = result.draft.body
        root.kind = result.draft.kind
        root.loaded = true
        Qt.callLater(() => editor.forceActiveFocus())
      } else if (root.operation === "submit") {
        root.loaded = false
        editor.text = ""
        root.kind = "prompt"
        root.loaded = true
        root.submittedId = result.id
        root.submittedTo = root.connectionName
        root.message = "Queued for " + root.connectionName + " · " + result.id + (result.screen ? " · with screen" : "")
      } else if (root.screenPending) {
        root.screenPending = false
        root.captureHidden = true
        captureDelay.start()
      }
    }
  }
  Label { objectName: "composerTitle"; width: parent.width; text: "Message " + root.connectionName; font.pixelSize: Theme.Style.font.title; elide: Text.ElideRight }
  Flow {
    objectName: "destinationPicker"
    visible: root.connections.length > 1
    width: parent.width
    spacing: Theme.Style.spacing.sm
    Label { text: "To:"; height: Theme.Style.spacing.controlHeight; verticalAlignment: Text.AlignVCenter }
    Repeater {
      model: root.connections.length > 1 ? root.connections : []
      Row {
        required property var modelData
        spacing: Theme.Style.spacing.xs
        Ui.Button {
          objectName: "destinationButton-" + modelData.id
          text: modelData.name
          foreground: Theme.Color.popups.text
          bordered: true
          selected: modelData.id === root.connection
          enabled: !root.busy && !root.screenPending
          onClicked: { root.destinationChosen(modelData.id); editor.forceActiveFocus() }
        }
      }
    }
  }
  Row {
    width: parent.width
    spacing: Theme.Style.spacing.sm
    Repeater {
      model: [{key: "prompt", label: "Message"}, {key: "issue", label: "Issue"}, {key: "feature", label: "Feature"}]
      Ui.Button {
        required property var modelData
        text: modelData.label
        foreground: Theme.Color.popups.text
        bordered: true
        enabled: !root.busy
        selected: root.kind === modelData.key
        onClicked: { root.kind = modelData.key; root.changed(); editor.forceActiveFocus() }
      }
    }
    Ui.Button {
      objectName: "bugsPasteButton"
      text: "Paste"
      foreground: Theme.Color.popups.text
      bordered: true
      enabled: root.loaded && !root.busy && editor.canPaste
      onClicked: { editor.forceActiveFocus(); editor.paste() }
    }
    Ui.Button { text: "Back"; foreground: Theme.Color.popups.text; bordered: true; enabled: !root.busy; onClicked: root.close() }
  }
  QQC.ScrollView {
    width: parent.width
    height: Math.max(80, Math.min(Theme.Style.space(160), root.availableHeight * .3))
    clip: true
    QQC.TextArea {
      id: editor
      objectName: "bugsMessageEditor"
      enabled: !root.busy || root.operation === "save"
      wrapMode: TextEdit.Wrap
      selectByMouse: true
      persistentSelection: true
      textFormat: TextEdit.PlainText
      placeholderText: "What happened, or what would you like? Type or use your dictation control."
      font.family: Theme.Style.font.family
      font.pixelSize: Theme.Style.font.body
      color: Theme.Color.popups.text
      // From the text color, so it stays readable whatever is behind the panel.
      placeholderTextColor: Qt.rgba(color.r, color.g, color.b, 0.7)
      selectionColor: Theme.Style.selectionFillFor(color, Theme.Color.accent)
      selectedTextColor: color
      padding: Theme.Style.spacing.controlPaddingX
      background: Ui.BorderSurface {
        color: Qt.tint(root.fieldBacking, Theme.Style.controlFill(editor.activeFocus, editor.hovered, editor.color, Theme.Color.accent))
        borderSpec: Theme.Border.controlSpec(editor.activeFocus ? "focus" : "normal", editor.color, Theme.Color.accent)
        radius: Theme.Style.cornerRadius
      }
      onTextChanged: root.changed()
      // Universal paste selects the terminal chord when a terminal remains
      // the active normal window behind this focused layer-shell surface.
      Keys.onPressed: function(event) {
        if (event.key === Qt.Key_V && (event.modifiers & Qt.ControlModifier)
            && (event.modifiers & Qt.ShiftModifier)
            && !(event.modifiers & (Qt.AltModifier | Qt.MetaModifier))) {
          editor.paste()
          event.accepted = true
        }
      }
      Keys.onEscapePressed: root.close()
    }
  }
  Label {
    width: parent.width
    text: root.deliveredReply ? root.submittedTo + " · " + root.deliveredReply : (root.message || "Sends to " + root.connectionName + ". Replies appear here and in the status panel. Queued locally when disconnected.")
    color: root.failed ? Theme.Color.urgent : Theme.Color.popups.text
    font.pixelSize: Theme.Style.font.caption
  }
  Row {
    width: parent.width
    spacing: Theme.Style.spacing.sm
    Repeater {
      model: [{label: "Submit", screen: false}, {label: "Submit with screen", screen: true}]
      Ui.Button {
        required property var modelData
        objectName: modelData.screen ? "submitScreenButton" : "submitButton"
        width: (root.width - Theme.Style.spacing.sm) / 2
        height: Math.max(implicitHeight, Theme.Style.space(44))
        text: modelData.label
        foreground: Theme.Color.popups.text
        bordered: true
        enabled: root.loaded && !root.busy && editor.text.trim().length > 0
        opacity: enabled ? 1 : .45
        onClicked: root.submit(modelData.screen)
      }
    }
  }
}
