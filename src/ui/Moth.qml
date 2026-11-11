import QtQuick 6.11
import QtQuick.Shapes 6.11

// The Bugs moth, drawn from the path data in moth.svg (64 x 64 view box).
// Static by design: no animation (decision, 2026-11-10).
Item {
  id: moth
  property color color: "white"
  implicitWidth: 64
  implicitHeight: 64
  Shape {
    width: 64
    height: 64
    scale: Math.min(moth.width, moth.height) / 64
    anchors.centerIn: parent
    preferredRendererType: Shape.CurveRenderer
    ShapePath {
      strokeWidth: -1
      fillColor: moth.color
      fillRule: ShapePath.OddEvenFill
      PathSvg { path: "M34 25 C44 24 55 27 62 35 C59 41 55 46 50 50 C44 49 38 46 35 42 Z M47.6 37 a2.4 2.4 0 1 0 4.8 0 a2.4 2.4 0 1 0 -4.8 0 Z M30 25 C20 24 9 27 2 35 C5 41 9 46 14 50 C20 49 26 46 29 42 Z M11.6 37 a2.4 2.4 0 1 0 4.8 0 a2.4 2.4 0 1 0 -4.8 0 Z" }
    }
    ShapePath {
      strokeWidth: -1
      fillColor: moth.color
      PathSvg { path: "M35 44 C41 47 46 50 47 55 C42 57 37 55 34 50 Z M29 44 C23 47 18 50 17 55 C22 57 27 55 30 50 Z" }
    }
    ShapePath {
      strokeWidth: -1
      fillColor: moth.color
      PathSvg { path: "M32 22 C35.6 22 36.1 28 35.9 35 C35.7 44 34.1 54 32 57 C29.9 54 28.3 44 28.1 35 C27.9 28 28.4 22 32 22 Z M28.6 19.5 a3.4 3.4 0 1 0 6.8 0 a3.4 3.4 0 1 0 -6.8 0 Z" }
    }
    ShapePath {
      strokeWidth: -1
      fillColor: moth.color
      PathSvg { path: "M33.6 17.2 C36.5 12 41 8.6 47 7.6 C45.2 12 40 15.6 35 18.8 Z M30.4 17.2 C27.5 12 23 8.6 17 7.6 C18.8 12 24 15.6 29 18.8 Z" }
    }
  }
}
