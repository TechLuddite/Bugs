import QtQuick 6.11
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import qs.Commons as Theme
import qs.Ui as Ui
Item {
  id: root
  property bool enabledByUser: false
  property var state: ({})
  property var answer: ({})
  property var conversation: ({messages: []})
  property var dismissedFeed: ({})
  property var feedAnswers: ({})
  property string feedPayload: ""
  property string feedReplyError: ""
  readonly property var feedMessages: (conversation.messages || []).filter(function(message) {
    return (message.ack_ids || [message.id]).some(function(id) { return !root.dismissedFeed[id] })
  }).slice(0, 8)
  property real clock: Date.now() / 1000
  // Connections come from bugs-report; "default" keeps the original paths.
  property var connections: [{id: "default", name: "Agent", color: "#4a90d9", agent: "other"}]
  property string currentConnection: "default"
  property string savedConnection: ""
  property var statusById: ({})
  property var answerById: ({})
  readonly property string home: Quickshell.env("HOME")
  readonly property var currentInfo: connections.find(function(c) { return c.id === root.currentConnection }) || connections[0]
  readonly property string currentName: currentInfo ? currentInfo.name : "Agent"
  readonly property bool multipleConnections: connections.length > 1
  function suffixFor(id) { return id === "default" ? "" : "-" + id }
  function stateDirFor(id) {
    var base = home + "/.local/state/bugs-reports"
    return id === "default" ? base : base + "/connections/" + id
  }
  readonly property string ownState: stateDirFor(currentConnection)
  function storeById(map, id, raw) {
    var next = Object.assign({}, map)
    try { next[id] = JSON.parse(raw) } catch (e) { delete next[id] }
    return next
  }
  // A question or pause on a connection that is not on screen still needs the person.
  function needsYou(id) {
    var s = statusById[id]
    if (!s || s.visible === false || (s.status !== "action" && s.status !== "pause")) return false
    if (clock - (s.updated_at || 0) >= 900) return false
    var a = answerById[id]
    return !(s.status === "action" && a && s.question_id && a.question_id === s.question_id)
  }
  readonly property bool othersNeedYou: connections.some(function(c) { return c.id !== root.currentConnection && root.needsYou(c.id) })
  function switchTo(id) {
    if (id === currentConnection || !connections.some(function(c) { return c.id === id })) return false
    state = ({}); answer = ({}); conversation = ({messages: []})
    dismissedFeed = ({}); feedAnswers = ({}); feedReplyError = ""
    currentConnection = id
    return true
  }
  function selectConnection(id) {
    if (report.busy || feedRespond.running) return
    if (switchTo(id) && !saveConnection.running) {
      saveConnection.command = [home + "/.local/bin/bugs-ui-state", "connection", id]
      saveConnection.running = true
    }
  }
  function pickConnection() {
    var want = savedConnection || currentConnection
    if (!connections.some(function(c) { return c.id === want })) want = connections[0].id
    switchTo(want)
  }
  Component.onCompleted: if (enabledByUser) listConnections.running = true
  readonly property bool bridgeFresh: !!conversation.heartbeat && clock - conversation.heartbeat < 20
  readonly property bool statusFresh: !!state.updated_at && clock - state.updated_at < 90
  readonly property bool waitsForTurn: bridgeFresh && conversation.delivery === "next-turn"
  readonly property string headingTitle: ({idle: "Ready for work", working: "Working", action: "Waiting for input", pause: "Paused", offline: "Disconnected"})[kind] || "Working"
  readonly property string headingTagline: currentName + (!bridgeFresh ? " · offline, queued" :
    waitsForTurn ? " · idle, delivers on next prompt" : " · connected")
  property bool expanded: false
  property bool confirmingClose: false
  readonly property bool composing: report.editing
  property real availableHeight: 720
  property bool reportPreviousExpanded: false
  function openReport() { confirmingClose = false; reportPreviousExpanded = expanded; expanded = true; report.open() }
  function closeReport() { report.close() }
  property real positionX: 1
  property real positionY: 0
  readonly property bool acknowledged: !!state.question_id && answer.question_id === state.question_id
  readonly property string kind: !bridgeFresh && !statusFresh ? "offline" :
    (acknowledged && state.status !== "pause" ? "idle" : (state.status || "working"))
  // These four hues are the user's semantic contract, not theme palette roles.
  readonly property var signals: ({idle: "#48c783", working: "#3ea8f5", action: "#ffc45d", pause: "#ff706a", offline: "#a0a0a0"})
  readonly property color signalColor: signals[kind] || signals.working
  readonly property string bubbleKind: othersNeedYou && kind !== "action" && kind !== "pause" ? "action" : kind
  readonly property color bubbleColor: signals[bubbleKind] || signals.working
  // Follows the Omarchy bar: with a glassy bar the surfaces are see-through and
  // Hyprland blurs what is behind them. That needs a blur layer rule for the
  // bugs-agent-dashboard namespace, see the README.
  property bool glassy: false
  readonly property real glassAlpha: 0.35
  readonly property color solidTint: Qt.tint(Theme.Color.popups.background,
    Qt.rgba(signalColor.r, signalColor.g, signalColor.b, expanded ? 0.10 : 0.12))
  readonly property color tint: glassy ? Qt.rgba(solidTint.r, solidTint.g, solidTint.b, glassAlpha) : solidTint
  readonly property color cardFill: glassy ? Qt.rgba(Theme.Color.popups.background.r, Theme.Color.popups.background.g,
    Theme.Color.popups.background.b, 0.45) : Theme.Color.popups.background
  readonly property var labels: ({idle: "READY", working: "WORKING", action: "YOUR ACTION NEEDED", pause: "PAUSED", offline: "DISCONNECTED"})
  readonly property var glyphs: ({idle: "✓", working: "…", action: "?", pause: "!", offline: "○"})
  readonly property string runtime: Quickshell.env("XDG_RUNTIME_DIR")
  readonly property var hitGeometry: ({width: drag.width, height: drag.height, visible: drag.visible,
    pressed: drag.pressed, hovered: drag.containsMouse})
  readonly property var headerGeometry: ({endX: endButton.x, endWidth: endButton.width,
    width: endButton.parent.width, endText: endButton.text,
    collapseX: collapseButton.x, collapseWidth: collapseButton.width, gap: Theme.Style.spacing.sm,
    confirmInHeader: confirmRow.parent === endButton.parent && confirmRow.height <= endButton.parent.height,
    confirmRight: confirmRow.x + confirmRow.width, height: endButton.parent.height})
  readonly property var placement: ({left: window.panelLeft, top: window.panelTop, handleX: window.handleX,
    handleY: window.handleY, bubbleLeft: window.bubbleLeft, bubbleTop: window.bubbleTop,
    width: window.width, height: window.height, screenWidth: window.screenW, screenHeight: window.screenH})
  function applyState(raw) {
    try {
      var next = JSON.parse(raw)
      if (typeof next !== "object" || next === null) return
      state = next
      if (next.expanded !== undefined && !composing) expanded = next.expanded === true
    } catch (e) {}
  }
  function remember() {
    if (save.running) return
    save.command = [Quickshell.env("HOME") + "/.local/bin/bugs-ui-state", "position",
      String(positionX), String(positionY), expanded ? "1" : "0"]
    save.running = true
  }
  // Collapsing while a message is open keeps the composer and its text. The
  // stored expanded state is left alone then, since it describes the status view.
  function toggle() {
    confirmingClose = false
    expanded = !expanded
    if (!composing) remember()
    else if (expanded) report.focusEditor()
  }
  onExpandedChanged: if (!expanded) confirmingClose = false
  onEnabledByUserChanged: { if (!enabledByUser) confirmingClose = false; else listConnections.running = true }
  Process {
    id: listConnections
    command: [root.home + "/.local/bin/bugs-report", "connections"]
    stdout: StdioCollector {
      onStreamFinished: {
        try {
          var value = JSON.parse(text)
          if (value.ok && value.connections && value.connections.length) { root.connections = value.connections; root.pickConnection() }
        } catch (error) {}
      }
    }
  }
  Process { id: saveConnection }
  FileView {
    path: root.enabledByUser ? (Quickshell.env("XDG_CONFIG_HOME") || root.home + "/.config") + "/bugs/connections.json" : ""
    watchChanges: true
    printErrors: false
    onFileChanged: listConnections.running = true
  }
  FileView {
    path: (Quickshell.env("XDG_CONFIG_HOME") || root.home + "/.config") + "/omarchy/shell.json"
    watchChanges: true
    printErrors: false
    onLoaded: { try { root.glassy = JSON.parse(text()).bar.background === "glassy" } catch (e) { root.glassy = false } }
    onFileChanged: reload()
  }
  FileView {
    path: root.home + "/.local/state/bugs-overlay/connection.json"
    printErrors: false
    onLoaded: { try { root.savedConnection = String(JSON.parse(text()).id || ""); root.pickConnection() } catch (e) {} }
  }
  Variants {
    model: root.enabledByUser ? root.connections : []
    delegate: Component {
      Item {
        required property var modelData
        FileView {
          path: root.runtime + "/bugs-agent-status" + root.suffixFor(modelData.id) + ".json"
          watchChanges: true
          printErrors: false
          onLoaded: root.statusById = root.storeById(root.statusById, modelData.id, text())
          onFileChanged: reload()
        }
        FileView {
          path: root.runtime + "/bugs-agent-answer" + root.suffixFor(modelData.id) + ".json"
          watchChanges: true
          printErrors: false
          onLoaded: root.answerById = root.storeById(root.answerById, modelData.id, text())
          onFileChanged: reload()
        }
      }
    }
  }
  function closeDashboard() {
    if (!confirmingClose || shutdown.running || report.busy) return
    // Ending with a message open keeps its text as the saved draft.
    if (composing) report.close()
    confirmingClose = false
    enabledByUser = false
    shutdown.running = true
  }
  FileView {
    path: root.enabledByUser ? root.ownState + "/topic-answers.json" : ""
    watchChanges: true
    printErrors: false
    onLoaded: { try { root.feedAnswers = JSON.parse(text()).items || ({}) } catch (error) {} }
    onFileChanged: reload()
  }
  FileView {
    path: root.enabledByUser ? root.ownState + "/acknowledged.json" : ""
    watchChanges: true
    printErrors: false
    onLoaded: { try { root.dismissedFeed = JSON.parse(text()).items || ({}) } catch (error) {} }
    onFileChanged: reload()
  }
  FileView {
    path: root.enabledByUser ? root.ownState + "/conversation.json" : ""
    watchChanges: true
    printErrors: false
    onLoaded: { try { root.conversation = JSON.parse(text()) } catch (e) {} }
    onFileChanged: reload()
  }
  Timer { interval: 2000; repeat: true; running: root.enabledByUser; onTriggered: root.clock = Date.now() / 1000 }
  FileView {
    id: data
    path: root.enabledByUser ? root.runtime + "/bugs-agent-status" + root.suffixFor(root.currentConnection) + ".json" : ""
    watchChanges: true
    printErrors: false
    onLoaded: root.applyState(text())
    onFileChanged: reload()
  }
  FileView {
    path: root.enabledByUser ? root.runtime + "/bugs-agent-answer" + root.suffixFor(root.currentConnection) + ".json" : ""
    watchChanges: true
    printErrors: false
    onLoaded: { try { root.answer = JSON.parse(text()) } catch (e) {} }
    onFileChanged: reload()
  }
  FileView {
    path: Quickshell.env("HOME") + "/.local/state/bugs-overlay/position.json"
    printErrors: false
    onLoaded: {
      try {
        var p = JSON.parse(text())
        if (isFinite(p.x) && p.x >= 0 && p.x <= 1) root.positionX = p.x
        if (isFinite(p.y) && p.y >= 0 && p.y <= 1) root.positionY = p.y
        root.expanded = p.expanded === true
      } catch (e) {}
    }
  }
  Process { id: save }
  Process { id: reply }
  Process { id: dismissFeed }
  Process {
    id: feedRespond
    command: [Quickshell.env("HOME") + "/.local/bin/bugs-report", "respond", "--connection", root.currentConnection]
    stdinEnabled: true
    onStarted: { root.feedReplyError = ""; write(root.feedPayload); root.feedPayload = "" }
    stdout: StdioCollector {
      onStreamFinished: {
        try { var value = JSON.parse(text); if (!value.ok) root.feedReplyError = value.error || "Reply could not be saved" }
        catch (error) { root.feedReplyError = "Reply could not be confirmed; check Message before retrying" }
      }
    }
  }
  // Stop the keep-alive service; hiding alone would reappear on its next poll.
  Process {
    id: shutdown
    command: ["systemctl", "--user", "stop", "bugs-overlay.service"]
  }
  PanelWindow {
    id: window
    visible: root.enabledByUser && root.state.visible !== false && !report.captureHidden
    anchors { left: true; top: true }
    implicitWidth: root.expanded ? Math.min(Theme.Style.space(root.composing ? 720 : 520), (screen?.width || 720) - 16) : 64
    implicitHeight: root.expanded ? Math.max(1, Math.min(details.implicitHeight + Theme.Style.spacing.popupPadding * 2,
      root.composing ? root.availableHeight - 16 : (screen?.height || 720) - 76)) : 64
    // positionX and positionY place the collapsed bubble. The expanded panel
    // puts its Collapse button on the bubble's centre, clamped to the screen,
    // so a press on either control leaves the other one under the pointer.
    readonly property real screenW: screen?.width || 720
    readonly property real screenH: screen?.height || 720
    readonly property real bubbleLeft: 8 + root.positionX * Math.max(0, screenW - 80)
    readonly property real bubbleTop: 38 + root.positionY * Math.max(0, screenH - 110)
    readonly property real handleX: Theme.Style.spacing.popupPadding + collapseButton.x + collapseButton.width / 2
    readonly property real handleY: Theme.Style.spacing.popupPadding + collapseButton.y + collapseButton.height / 2
    readonly property real panelLeft: !root.expanded ? bubbleLeft
      : Math.max(8, Math.min(bubbleLeft + 32 - handleX, screenW - width - 8))
    // 38 keeps the panel below the system bar. The composer stays as high as
    // that allows, and only covers the bar when it is too tall to fit below it.
    readonly property real panelTop: !root.expanded ? bubbleTop
      : root.composing ? (height > screenH - 46 ? 8 : 38)
      : Math.max(38, Math.min(bubbleTop + 32 - handleY, screenH - height - 8))
    // Moves the bubble's place to the centre of a control that was just pressed.
    function anchorTo(item) {
      var p = item.mapToItem(null, item.width / 2, item.height / 2)
      root.positionX = Math.max(0, Math.min(1, (panelLeft + p.x - 40) / Math.max(1, screenW - 80)))
      root.positionY = Math.max(0, Math.min(1, (panelTop + p.y - 70) / Math.max(1, screenH - 110)))
    }
    margins.left: panelLeft
    margins.top: panelTop
    color: "transparent"
    WlrLayershell.namespace: "bugs-agent-dashboard"
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.keyboardFocus: root.composing && root.expanded && !report.captureHidden ? WlrKeyboardFocus.OnDemand : WlrKeyboardFocus.None
    exclusionMode: ExclusionMode.Ignore
    Ui.Button {
      id: bubble
      visible: !root.expanded
      anchors.fill: parent
      radius: width / 2
      foreground: Theme.Color.popups.text
      background: drag.pressed ? Theme.Style.pressedFillFor(foreground, Theme.Color.accent) : root.tint
      bordered: true
      objectName: "statusBubble"
      iconText: ""
      Moth {
        objectName: "bubbleMoth"
        anchors.centerIn: parent
        width: parent.width * 0.62
        height: width
        color: Theme.Color.popups.text
      }
      // The glyph keeps status readable without relying on the ring color.
      Rectangle {
        objectName: "statusGlyph"
        z: 2
        width: 22; height: 22; radius: 11
        anchors { right: parent.right; bottom: parent.bottom }
        color: root.bubbleColor
        border.width: 1
        border.color: Theme.Color.popups.background
        Text {
          anchors.centerIn: parent
          text: root.glyphs[root.bubbleKind] || "…"
          color: "#1a1a1a"
          font.pixelSize: 13
          font.bold: true
        }
      }
      Ui.BorderSurface {
        id: statusRing
        property int pulseStep: 0
        anchors.fill: parent
        anchors.margins: 4
        radius: width / 2
        color: "transparent"
        border.width: 2
        border.color: root.bubbleColor
        // A frame-rate animation keeps the entire mobile compositor repainting.
        // Four discrete updates per second retain the working pulse cheaply.
        opacity: root.bubbleKind === "working" ? 0.725 - 0.275 * Math.cos(pulseStep * Math.PI / 5) : 1
        Timer {
          interval: 250
          repeat: true
          running: root.bubbleKind === "working" && window.visible && bubble.visible
          onTriggered: statusRing.pulseStep = (statusRing.pulseStep + 1) % 10
        }
      }
    }
    Ui.BorderSurface {
      visible: root.expanded
      anchors.fill: parent
      radius: Theme.Style.cornerRadius
      color: root.tint
      borderSpec: Theme.Border.surfaceSpec("popups", "border", Theme.Color.popups.border, Theme.Style.normalBorderWidth)
      // The whole surface carries the status hue as a light tint over the theme.
      Flickable {
        anchors.fill: parent
        anchors.margins: Theme.Style.spacing.popupPadding
        clip: true
        contentWidth: width
        contentHeight: details.implicitHeight
        interactive: contentHeight > height
        Column {
          id: details
          width: parent.width
          spacing: Theme.Style.spacing.md
          Item {
            width: parent.width
            height: Math.max(statusHeader.implicitHeight, endButton.height)
          Flow {
            id: statusHeader
            readonly property real controlHeight: Math.max(Theme.Style.spacing.controlHeight,
              collapseButton.implicitHeight, statusLabel.implicitHeight + Theme.Style.spacing.controlPaddingY * 2
              + statusBadge.borderTop + statusBadge.borderBottom)
            width: Math.max(1, parent.width - endButton.width - collapseButton.width - Theme.Style.spacing.sm * 2)
            spacing: Theme.Style.spacing.sm
            Ui.BorderSurface {
              id: statusBadge
              width: statusLabel.implicitWidth + Theme.Style.spacing.controlPaddingX * 2
              height: statusHeader.controlHeight
              radius: Theme.Style.cornerRadius
              color: Qt.tint(root.cardFill, Qt.rgba(root.signalColor.r, root.signalColor.g, root.signalColor.b, 0.13))
              borderSpec: Theme.Border.controlSpec("normal", Theme.Color.popups.text, Theme.Color.accent)
              Label {
                id: statusLabel
                anchors.centerIn: parent
                text: root.acknowledged ? (root.kind === "pause" ? "ANSWER SENT · PAUSED" : "ANSWER SENT") : (root.labels[root.kind] || "WORKING")
                font.pixelSize: Theme.Style.font.caption
              }
            }
            Ui.Button {
              objectName: "backToStatusButton"
              text: "Back to status"
              height: statusHeader.controlHeight
              foreground: Theme.Color.popups.text
              bordered: true
              visible: root.composing
              enabled: !report.busy
              onClicked: root.closeReport()
            }
            Ui.Button {
              text: "Message"
              height: statusHeader.controlHeight
              foreground: Theme.Color.popups.text
              bordered: true
              visible: !root.composing
              onClicked: root.openReport()
            }
          }
            // Always present, also while a message is open: it collapses to
            // the bubble, and the bubble reopens the same view.
            Ui.Button {
              id: collapseButton
              anchors.right: endButton.left
              anchors.rightMargin: Theme.Style.spacing.sm
              anchors.top: parent.top
              objectName: "collapseButton"
              height: statusHeader.controlHeight
              text: "Collapse"
              foreground: Theme.Color.popups.text
              bordered: true
              visible: root.expanded && !confirmRow.visible
              onClicked: { window.anchorTo(collapseButton); root.toggle() }
            }
            Ui.Button {
              id: endButton
              anchors.right: parent.right
              anchors.top: parent.top
              objectName: "closeDashboardButton"
              text: "End"
              height: statusHeader.controlHeight
              foreground: Theme.Color.popups.text
              bordered: true
              visible: root.expanded && !confirmRow.visible
              enabled: !shutdown.running && !report.busy
              onClicked: root.confirmingClose = true
            }
            // The confirmation takes the place of Collapse and End, so nothing
            // below the header moves. Cancel sits where End was pressed.
            Row {
              id: confirmRow
              anchors.right: parent.right
              anchors.top: parent.top
              spacing: Theme.Style.spacing.sm
              visible: root.expanded && root.confirmingClose
              Ui.Button {
                objectName: "confirmCloseDashboardButton"
                text: "End overlay"
                height: statusHeader.controlHeight
                foreground: Theme.Color.popups.text
                bordered: true
                enabled: !shutdown.running
                onClicked: root.closeDashboard()
              }
              Ui.Button {
                objectName: "cancelCloseDashboardButton"
                text: "Cancel"
                height: statusHeader.controlHeight
                foreground: Theme.Color.popups.text
                bordered: true
                onClicked: root.confirmingClose = false
              }
            }
          }
          Row {
            objectName: "connectionSelector"
            visible: root.multipleConnections && !root.composing
            width: parent.width
            spacing: Theme.Style.spacing.xs
            Repeater {
              model: root.multipleConnections ? root.connections : []
              Ui.Button {
                required property var modelData
                objectName: "connectionButton-" + modelData.id
                width: root.connections.length <= 4
                  ? Math.max(implicitWidth, (details.width - Theme.Style.spacing.xs * Math.max(0, root.connections.length - 1)) / Math.max(1, root.connections.length))
                  : implicitWidth
                text: modelData.name + (root.needsYou(modelData.id) && modelData.id !== root.currentConnection ? " ?" : "")
                foreground: Theme.Color.popups.text
                bordered: true
                selected: modelData.id === root.currentConnection
                enabled: !report.busy && !feedRespond.running
                onClicked: root.selectConnection(modelData.id)
                Rectangle {
                  visible: !!modelData.color
                  width: 6
                  height: 6
                  radius: 3
                  anchors.left: parent.left
                  anchors.leftMargin: Theme.Style.spacing.sm
                  anchors.verticalCenter: parent.verticalCenter
                  color: root.needsYou(modelData.id) ? root.signals.action : (modelData.color || Theme.Color.accent)
                  opacity: modelData.id === root.currentConnection ? 1 : 0.7
                }
              }
            }
          }
          Report {
            id: report
            width: parent.width
            availableHeight: root.availableHeight
            fieldBacking: root.glassy ? root.cardFill : "transparent"
            connection: root.currentConnection
            connectionName: root.currentName
            connections: root.connections
            onDestinationChosen: id => root.selectConnection(id)
            onFinished: root.expanded = root.reportPreviousExpanded
          }
          Ui.BorderSurface {
            visible: !root.composing
            width: parent.width
            height: summaryStrip.implicitHeight + Theme.Style.spacing.sm * 2
            radius: Theme.Style.cornerRadius
            color: root.cardFill
            borderSpec: Theme.Border.surfaceSpec("popups", "border", Theme.Color.popups.border, Theme.Style.normalBorderWidth)
            Column {
              id: summaryStrip
              x: Theme.Style.spacing.md
              y: Theme.Style.spacing.sm
              width: parent.width - Theme.Style.spacing.md * 2
              spacing: 2
              Label {
                objectName: "workHeading"
                width: parent.width
                text: root.headingTitle
                font.pixelSize: Theme.Style.font.body
                font.bold: true
                wrapMode: Text.NoWrap
                elide: Text.ElideRight
              }
              Label {
                objectName: "workTagline"
                width: parent.width
                text: root.headingTagline
                opacity: 0.78
                font.pixelSize: Theme.Style.font.caption
                wrapMode: Text.NoWrap
                elide: Text.ElideRight
              }
            }
          }
          Repeater {
            model: root.composing ? [] : root.feedMessages
            Ui.BorderSurface {
              required property var modelData
              width: details.width
              height: feedCard.implicitHeight + Theme.Style.spacing.md * 2
              radius: Theme.Style.cornerRadius
              color: root.cardFill
              borderSpec: Theme.Border.surfaceSpec("popups", "border", Theme.Color.popups.border, Theme.Style.normalBorderWidth)
              Column {
                id: feedCard
                x: Theme.Style.spacing.md; y: Theme.Style.spacing.md
                width: parent.width - Theme.Style.spacing.md * 2
                spacing: Theme.Style.spacing.sm
                // The topic and ACK share one row. Reply choices follow the text they answer.
                Item {
                  width: parent.width
                  height: ackButton.implicitHeight
                  Label {
                    anchors.verticalCenter: parent.verticalCenter
                    width: Math.max(1, parent.width - ackButton.width - Theme.Style.spacing.sm)
                    text: String(modelData.label || "Desktop"); font.pixelSize: Theme.Style.font.caption
                    elide: Text.ElideRight
                  }
                  Ui.Button {
                    id: ackButton
                    anchors.right: parent.right
                    text: "ACK"
                    foreground: Theme.Color.popups.text
                    bordered: true
                    enabled: !dismissFeed.running
                    onClicked: {
                      dismissFeed.command = [Quickshell.env("HOME") + "/.local/bin/bugs-report", "ack", "--connection", root.currentConnection, "--feed-ids"].concat(modelData.ack_ids || [String(modelData.id || "")])
                      dismissFeed.running = true
                    }
                  }
                }
                Label { width: parent.width; text: String(modelData.text || "") }
                Flow {
                  id: topicChoices
                  visible: implicitHeight > 0
                  width: parent.width
                  spacing: Theme.Style.spacing.sm
                  Repeater {
                    model: !root.feedAnswers[modelData.question_id] ? (modelData.choices || []) : []
                    Ui.Button {
                      required property string modelData
                      objectName: "feedChoiceButton"
                      text: modelData
                      foreground: Theme.Color.popups.text
                      bordered: true
                      enabled: root.bridgeFresh && !feedRespond.running
                      onClicked: {
                        root.feedPayload = JSON.stringify({question_id: feedCard.parent.modelData.question_id, choice: modelData}) + "\n"
                        feedRespond.running = true
                      }
                    }
                  }
                }
              }
            }
          }
          Label { visible: !root.composing && root.feedReplyError !== ""; width: parent.width; text: root.feedReplyError; font.pixelSize: Theme.Style.font.caption }
          Ui.PanelSeparator { visible: !root.composing && (root.state.instructions || (root.state.choices || []).length > 0); foreground: Theme.Color.popups.text }
          Label {
            width: parent.width
            visible: !root.composing && text !== ""
            text: root.acknowledged ? "Selected: " + String(root.answer.value || "") + (root.kind === "pause" ? "\n" + String(root.state.instructions || "") : "") : String(root.state.instructions || "")
          }
          Repeater {
            model: root.composing ? [] : (root.state.choices || [])
            Ui.Button {
              required property string modelData
              required property int index
              width: details.width
              height: Math.max(implicitHeight, Theme.Style.space(44))
              foreground: Theme.Color.popups.text
              bordered: true
              focusable: true
              enabled: !root.acknowledged
              opacity: enabled ? 1 : 0.45
              text: modelData
              onClicked: {
                if (reply.running) return
                reply.command = [Quickshell.env("HOME") + "/.local/bin/bugs-ui-state", "answer", String(root.state.question_id || ""), String(index), root.currentConnection]
                reply.running = true
              }
            }
          }
          Label {
            visible: !root.composing && root.feedMessages.length === 0
            width: parent.width
            opacity: 0.55
            text: "No pending updates · hold status badge to drag"
            font.pixelSize: Theme.Style.font.caption
          }
        }
      }
    }
    MouseArea {
      id: drag
      x: 0; y: 0
      width: root.expanded ? statusBadge.width + Theme.Style.spacing.popupPadding : parent.width
      height: root.expanded ? statusBadge.height + Theme.Style.spacing.popupPadding : parent.height
      // Expanded controls remain clickable; only the left badge is a handle.
      hoverEnabled: true
      property bool moving: false
      property real originX: 0
      property real originY: 0
      pressAndHoldInterval: 450
      onPressed: mouse => {
        originX = mouse.x; originY = mouse.y; moving = false
      }
      onPressAndHold: moving = true
      onPositionChanged: mouse => {
        if (!moving) return
        var maxX = Math.max(1, window.screenW - 80)
        var maxY = Math.max(1, window.screenH - 110)
        root.positionX = Math.max(0, Math.min(1, root.positionX + (mouse.x - originX) / maxX))
        root.positionY = Math.max(0, Math.min(1, root.positionY + (mouse.y - originY) / maxY))
      }
      onReleased: { if (moving) root.remember(); else if (!root.expanded) root.toggle(); moving = false }
      onCanceled: moving = false
      onContainsMouseChanged: bubble.hasCursor = containsMouse
    }
  }
}
