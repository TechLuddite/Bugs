import QtQuick 6.11
import Quickshell
import Quickshell.Io
Item {
  id: root
  property real availableHeight: Quickshell.screens[0]?.height || 720
  property alias dashboard: workDashboard
  Dashboard { id: workDashboard; availableHeight: root.availableHeight }
  IpcHandler {
    target: "bugs"
    function dashboard(action: string): string {
      if (action !== "show" && action !== "hide") return "invalid action"
      workDashboard.enabledByUser = action === "show"
      return "ok"
    }
    function report(action: string): string {
      if (action === "open") {
        workDashboard.enabledByUser = true
        workDashboard.openReport()
      } else if (action === "close") workDashboard.closeReport()
      else return "invalid action"
      return "ok"
    }
    function status(): string {
      return JSON.stringify({visible: workDashboard.enabledByUser,
        expanded: workDashboard.expanded, composing: workDashboard.composing,
        connectionFresh: workDashboard.bridgeFresh, activity: workDashboard.kind})
    }
  }
}
