#!/usr/bin/env python3
"""Real Dashboard/Report QML on a private Wayland compositor and fake inbox."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time


QML = '''import QtQuick
import Quickshell
import QtTest
ShellRoot {
  Service { id: service }
  Dashboard { id: dashboard; enabledByUser: true }
  TestCase { id: keyEvents; when: false; visible: false }
  property int step: 0
  function check(value, message) { if (!value) throw new Error(message) }
  function findChoice(node, seen, target) {
    if (!node || seen.indexOf(node) >= 0 || seen.length > 300) return null
    seen.push(node)
    if (node.objectName === (target || "feedChoiceButton") && (target || node.text === "Proceed")) return node
    var items = []
    if (node.data) for (var i = 0; i < node.data.length; i++) items.push(node.data[i])
    if (node.children) for (var j = 0; j < node.children.length; j++) items.push(node.children[j])
    if (node.contentItem) items.push(node.contentItem)
    for (var k = 0; k < items.length; k++) { var found = findChoice(items[k], seen, target); if (found) return found }
    return null
  }
  Timer {
    interval: 200; repeat: true; running: true
    onTriggered: {
      try {
        if (step === 0) {
          check(service.dashboard !== undefined, "standalone service must expose its dashboard")
          check(service.panels === undefined, "bridge service must omit device control panels")
          check(dashboard.kind === "offline", "missing heartbeat must be stale")
          check(!!findChoice(dashboard, [], "bubbleMoth"), "the collapsed bubble shows the moth")
          check(!!findChoice(dashboard, [], "statusGlyph"), "the collapsed bubble keeps a status glyph")
          dashboard.conversation = {heartbeat: Date.now()/1000, messages: [{id:"synthetic-topic",ack_ids:["reply-one","reply-two"],question_id:"synthetic-question",choices:["Proceed","No"],label:"Cooling",text:"Synthetic reply"}]}
          dashboard.state = {status:"working",task:"Synthetic work ".repeat(40),progress:"Verbose duplicated progress ".repeat(40)}
          dashboard.expanded = true
        } else if (step === 1) {
          check(dashboard.kind === "working", "fresh bridge must show activity")
          check(!dashboard.glassy && dashboard.tint.a === 1, "the panel is solid without a glassy bar")
          dashboard.glassy = true
          check(dashboard.tint.a < 0.5 && dashboard.cardFill.a < 0.5, "a glassy bar makes the panel and cards see-through")
          check(dashboard.connections.length === 2 && dashboard.currentConnection === "default", "two connections, default first")
          check(dashboard.headingTagline.indexOf("Desktop Codex") === 0, "tagline names the shown connection")
          check(dashboard.othersNeedYou && dashboard.bubbleKind === "action", "a question on another connection marks the bubble")
          var other = findChoice(dashboard, [], "connectionButton-portal")
          check(!!other && other.text === "Portal Claude ?", "selector names the waiting connection with a text cue")
          var heading = findChoice(dashboard, [], "workHeading")
          var tagline = findChoice(dashboard, [], "workTagline")
          check(!!heading && heading.text.length < 60 && heading.text.indexOf("Synthetic") < 0,
            "heading stays compact independently of verbose task metadata")
          check(!!tagline && tagline.text.length < 80 && tagline.text.indexOf("Verbose") < 0,
            "tagline must not repeat detailed progress")
          check(dashboard.headerGeometry.endText === "End", "rename Close to End")
          check(Math.abs(dashboard.headerGeometry.endX + dashboard.headerGeometry.endWidth - dashboard.headerGeometry.width) < 1,
            "End must stay at the far right of the header")
          var place = dashboard.placement
          var wantLeft = Math.max(8, Math.min(place.bubbleLeft + 32 - place.handleX, place.screenWidth - place.width - 8))
          check(place.handleX > 0 && Math.abs(place.left - wantLeft) < 1, "the expanded panel puts Collapse on the bubble's place")
          check(place.left >= 8 && place.left + place.width <= place.screenWidth - 8 + 1, "the expanded panel stays on screen")
          var headerHeight = dashboard.headerGeometry.height
          findChoice(dashboard, [], "closeDashboardButton").clicked()
          var confirm = findChoice(dashboard, [], "confirmCloseDashboardButton")
          check(dashboard.confirmingClose && !!confirm && confirm.visible, "End asks before ending")
          var asking = dashboard.headerGeometry
          check(asking.confirmInHeader && asking.height === headerHeight, "the confirmation stays in the header and moves nothing below it")
          check(Math.abs(asking.confirmRight - asking.width) < 1, "Cancel takes End's place at the right edge")
          findChoice(dashboard, [], "cancelCloseDashboardButton").clicked()
          check(!dashboard.confirmingClose, "Cancel withdraws the confirmation")
          var choice = findChoice(dashboard, [])
          check(!!choice, "contextual choices must render in the topic card")
          choice.clicked()
          check(dashboard.feedMessages.length === 1, "topic card must be visible")
          dashboard.dismissedFeed = {"reply-one": true,"reply-two": true}
          check(dashboard.feedMessages.length === 0, "ACK must clear the whole topic's current messages")
          dashboard.conversation = {heartbeat: Date.now()/1000 - 60, messages: []}
        } else if (step === 2) {
          check(dashboard.kind === "offline", "expired heartbeat must not drift to working")
          dashboard.conversation = {heartbeat: Date.now()/1000, messages: [], delivery: "next-turn"}
          check(dashboard.waitsForTurn && dashboard.headingTagline.indexOf("delivers on next prompt") > 0 &&
            dashboard.headingTagline.length < 80, "an idle session without a watcher says messages wait")
          dashboard.conversation = {heartbeat: Date.now()/1000,messages:[]}
          dashboard.state = {status:"idle"}
          dashboard.expanded = false
          dashboard.openReport()
        } else if (step === 3) {
          check(dashboard.kind === "idle" && dashboard.composing, "compose a message while connected")
          var editor = findChoice(dashboard, [], "bugsMessageEditor")
          check(!!editor, "message editor must be loaded")
          check(Math.abs(editor.placeholderTextColor.a - 0.7) < 0.01 && Qt.colorEqual(Qt.rgba(editor.placeholderTextColor.r, editor.placeholderTextColor.g, editor.placeholderTextColor.b, 1), editor.color),
            "the placeholder is drawn from the text color")
          editor.text = "clipboard-fixture"
          editor.selectAll()
          editor.copy()
          editor.cursorPosition = editor.text.length
          editor.deselect()
          editor.forceActiveFocus()
          keyEvents.parent = editor
          keyEvents.keyClick(Qt.Key_V, Qt.ControlModifier | Qt.ShiftModifier)
          check(editor.text === "clipboard-fixtureclipboard-fixture", "terminal paste chord must paste into overlay")
          editor.selectAll()
          var paste = findChoice(dashboard, [], "bugsPasteButton")
          check(!!paste && paste.enabled, "Paste button must be available")
          paste.clicked()
          check(editor.text === "clipboard-fixture", "Paste button must use the selection")
          keyEvents.keyClick(Qt.Key_V, Qt.ControlModifier)
          check(editor.text === "clipboard-fixtureclipboard-fixture", "ordinary Ctrl+V must remain supported")
          var title = findChoice(dashboard, [], "composerTitle")
          check(!!title && title.text === "Message Desktop Codex", "composer names its destination")
          var portal = findChoice(dashboard, [], "destinationButton-portal")
          check(!!portal && portal.enabled, "destination picker offers the other connection")
          portal.clicked()
          check(dashboard.currentConnection === "portal" && title.text === "Message Portal Claude", "picking a destination switches it")
          var collapse = findChoice(dashboard, [], "collapseButton")
          var header = dashboard.headerGeometry
          check(!!collapse && collapse.visible && collapse.text === "Collapse", "Collapse stays available while composing")
          check(Math.abs(header.collapseX + header.collapseWidth + header.gap - header.endX) < 1, "Collapse sits just left of End")
          var back = findChoice(dashboard, [], "backToStatusButton")
          check(!!back && back.visible && back.text === "Back to status", "Back to status stays in the header while composing")
          var composer = dashboard.placement
          check(composer.top >= 38 || composer.height > composer.screenHeight - 46, "the composer leaves the system bar clear when it fits below it")
          var end = findChoice(dashboard, [], "closeDashboardButton")
          check(!!end && end.visible && end.enabled, "End works while composing")
          end.clicked()
          check(dashboard.confirmingClose && dashboard.headerGeometry.confirmInHeader, "End asks in the header while composing")
          findChoice(dashboard, [], "cancelCloseDashboardButton").clicked()
          check(!dashboard.confirmingClose && dashboard.composing, "Cancel returns to the open message")
          var typed = editor.text
          collapse.clicked()
          check(!dashboard.expanded && dashboard.composing, "Collapse keeps the open message")
          dashboard.toggle()
          check(dashboard.expanded && dashboard.composing && editor.text === typed, "the bubble returns to the message with its text")
          var submit = findChoice(dashboard, [], "submitButton")
          check(!!submit && submit.enabled, "submit is available")
          submit.clicked()
        } else if (step === 4) {
          check(dashboard.headingTagline.indexOf("Portal Claude") === 0, "status follows the chosen connection")
          check(dashboard.kind === "action" && !dashboard.othersNeedYou, "the shown connection's question is no longer another's")
          dashboard.closeReport()
        } else if (step === 5) {
          check(!dashboard.composing && !dashboard.expanded, "restore the user's collapsed view")
          var rest = dashboard.placement
          check(Math.abs(rest.left - rest.bubbleLeft) < 1 && Math.abs(rest.top - rest.bubbleTop) < 1, "the bubble sits at its stored place")
          dashboard.positionX = 1
          dashboard.positionY = 1
          dashboard.expanded = true
        } else if (step === 6) {
          var edge = dashboard.placement
          check(edge.left + edge.width <= edge.screenWidth - 8 + 1 && edge.top + edge.height <= edge.screenHeight - 8 + 1,
            "a bubble at the far corner expands inside the screen")
          var pressX = edge.left + edge.handleX, pressY = edge.top + edge.handleY
          findChoice(dashboard, [], "collapseButton").clicked()
          var after = dashboard.placement
          check(!dashboard.expanded && Math.abs(after.left + 32 - pressX) < 2 && Math.abs(after.top + 32 - pressY) < 2,
            "Collapse leaves the bubble under the press")
          console.log("DASHBOARD_BRIDGE_OK")
          Qt.quit()
        }
        step++
      } catch (error) { console.error(error); Qt.quit(1) }
    }
  }
}
'''


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--compositor', required=True)
    parser.add_argument('--compositor-library-path', default='')
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix='bugs-') as temporary, tempfile.TemporaryDirectory(prefix='r-') as private_runtime:
        root = Path(temporary)
        runtime = Path(private_runtime)
        for name in ['home', 'home/.local/bin']:
            (root / name).mkdir(parents=True, exist_ok=True, mode=0o700)
        for name in ['Commons', 'Ui', 'services']:
            (root / name).symlink_to(Path('/usr/share/omarchy/shell') / name, target_is_directory=True)
        for name in ['Service.qml', 'Bugs.qml', 'Dashboard.qml', 'Report.qml', 'Label.qml', 'Moth.qml']:
            shutil.copy2(repo / 'src/ui' / name, root / name)
        helper = root / 'home/.local/bin/bugs-report'
        helper.write_text('''#!/usr/bin/python3
import json,sys,pathlib,os
home=pathlib.Path(os.environ['HOME'])
with (home/'calls.jsonl').open('a') as log: log.write(json.dumps(sys.argv[1:])+'\\n')
if sys.argv[1]=='respond':
 value=json.loads(sys.stdin.readline())
 (home/'responded.json').write_text(json.dumps(value))
if sys.argv[1]=='connections':
 print(json.dumps({"ok":True,"connections":[{"id":"default","name":"Desktop Codex","color":"#4a90d9","agent":"codex"},{"id":"portal","name":"Portal Claude","color":"#d97a4a","agent":"claude-code"}]}))
elif sys.argv[1]=='submit':
 sys.stdin.readline(); print(json.dumps({"ok":True,"id":"20261110T000000Z-000000000000","screen":False}))
else:
 print(json.dumps({"ok":True,"draft":{"body":"Synthetic message","kind":"prompt"}}))
''')
        (root / 'home/.local/bin/bugs-ui-state').symlink_to(repo / 'src/bugs-ui-state')
        (runtime / 'bugs-agent-status-portal.json').write_text(json.dumps(dict(
            status='action', task='Portal work', progress='Waiting', instructions='Pick one',
            needs_user=True, visible=True, question_id='portal-question', choices=['Yes', 'No'], updated_at=time.time())))
        helper.chmod(0o700)
        (root / 'shell.qml').write_text(QML)
        (root / 'sway.conf').write_text('output * mode 1280x720\nseat * hide_cursor 100\n')
        env = dict(os.environ, HOME=str(root / 'home'), XDG_RUNTIME_DIR=str(runtime),
                   XDG_CONFIG_HOME=str(root / 'home/.config'), XDG_STATE_HOME=str(root / 'home/.local/state'),
                   XDG_DATA_HOME=str(root / 'home/.local/share'), XDG_CACHE_HOME=str(root / 'home/.cache'),
                   HYPRLAND_INSTANCE_SIGNATURE='', DBUS_SESSION_BUS_ADDRESS='unix:path=/nonexistent-dashboard-fixture',
                   QT_QPA_PLATFORM='wayland', QT_QUICK_BACKEND='software', QS_DISABLE_CRASH_HANDLER='1')
        compositor_env = dict(env, WLR_BACKENDS='headless', WLR_RENDERER='pixman', WLR_LIBINPUT_NO_DEVICES='1',
                              LD_LIBRARY_PATH=args.compositor_library_path)
        with (root / 'compositor.log').open('w+') as log:
            process = subprocess.Popen([args.compositor, '-c', str(root / 'sway.conf')], env=compositor_env, stdout=log, stderr=log)
            try:
                for _ in range(100):
                    sockets = [p for p in runtime.glob('wayland-*') if p.is_socket()]
                    if sockets:
                        break
                    if process.poll() is not None:
                        log.seek(0); raise RuntimeError(log.read()[-2000:])
                    time.sleep(.05)
                if not sockets:
                    raise RuntimeError('Private Wayland socket unavailable')
                env['WAYLAND_DISPLAY'] = sockets[0].name
                result = subprocess.run(['quickshell', '-p', str(root / 'shell.qml')], env=env,
                                         capture_output=True, text=True, timeout=15)
                output = result.stdout + result.stderr
                print(output[-5000:])
                if result.returncode or 'DASHBOARD_BRIDGE_OK' not in output or 'ReferenceError' in output or 'Failed to start IPC server' in output:
                    log.seek(0)
                    print(log.read()[-4000:])
                    raise RuntimeError('Dashboard bridge QML failed')
                assert json.loads((root / 'home/responded.json').read_text()) == {'question_id':'synthetic-question','choice':'Proceed'}
                calls = [json.loads(line) for line in (root / 'home/calls.jsonl').read_text().splitlines()]
                assert ['respond', '--connection', 'default'] in calls, calls
                assert ['submit', '--connection', 'portal'] in calls, calls
                assert json.loads((root / 'home/.local/state/bugs-overlay/connection.json').read_text()) == {'id': 'portal'}
                print('MULTI_CONNECTION_OK')
            finally:
                process.terminate(); process.wait(timeout=5)


if __name__ == '__main__':
    main()
