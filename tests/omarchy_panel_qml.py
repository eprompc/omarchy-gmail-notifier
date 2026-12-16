"""Exercise the plugin with tagged Omarchy base components in offscreen Qt."""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('QT_QUICK_BACKEND', 'software')

from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = Path(sys.argv[1])

# Keep the host classes under test verbatim. Substitute the Wayland surface,
# theme and Quickshell IPC so the test runs without a desktop session.
SHIMS = {
    'Quickshell': {'Placeholder': 'QtObject {}'},
    'Quickshell/Io': {
        'FileView': '''QtObject {
          property string path
          property bool printErrors
          property bool watchChanges
          signal fileChanged()
          signal loaded()
          function reload() {}
          function text() { return "" }
        }''',
        'Process': '''QtObject {
          property var command
          property bool running
          property bool stdinEnabled
          property QtObject stdout
          signal exited()
          function write(value) {}
        }''',
        'SplitParser': 'QtObject { signal read(string data) }',
    },
    'qs/Commons': {
        'Style': '''QtObject {
          property var font: ({family: "sans-serif", body: 14, bodySmall: 13, caption: 12})
          property var bar: ({sizeHorizontal: 32, iconCanvas: 18})
          property int cornerRadius: 4
          property int normalBorderWidth: 1
          function space(value) { return value }
          function duration(value) { return value }
        }''',
        'Color': '''QtObject {
          property color foreground: "white"
          property color background: "#111111"
          property color accent: "cyan"
          property color urgent: "red"
          property color muted: "gray"
          property string currentThemePath: ""
        }''',
        'Border': '''QtObject {
          function color(spec) { return spec }
          function flat(color, size) { return color }
        }''',
        'I18n': '''QtObject {
          property string language: "en"
          function formatNumber(value) { return String(value) }
        }''',
        'Translations': '''QtObject {
          property url directory
          function t(key, fallback) { return fallback }
          function tn(key, value) { return "%1 %2 unread" }
        }''',
    },
    'qs/Ui': {
        'ShellIpc': 'QtObject { property string target; property bool enabled }',
        'PanelKeyCatcher': 'Item { signal closeRequested(); signal tabRequested(int direction) }',
        'KeyboardPanel': '''Item {
          property Item anchorItem
          property var owner
          property QtObject bar
          property bool open
          property Item focusTarget
          property int contentWidth
          property int contentHeight
          property color borderSpec: "cyan"
          function fittedContentWidth(value) { return value }
          function fittedContentHeight(value) { return value }
        }''',
        'WidgetButton': '''Item {
          property QtObject bar
          property real horizontalMargin
          property real scaledHorizontalMargin: horizontalMargin
          property string text
          property bool labelVisible
          property bool hasVisualContent
          property real fixedWidth
          property real fixedHeight
          property string tooltipText
          property color foreground: bar ? bar.barForeground : "white"
          property color activeColor: bar ? bar.urgent : "cyan"
          property string fontFamily: "sans-serif"
          property int fontSize: 14
          implicitWidth: fixedWidth > 0 ? fixedWidth : bar.barSize
          implicitHeight: fixedHeight > 0 ? fixedHeight : bar.barSize
          width: implicitWidth
          height: implicitHeight
          signal pressed(int button)
        }''',
        'Button': '''Item {
          property string text
          property string iconText
          property bool iconSpinning
          property bool leftAlign
          property bool bordered
          property bool focusable
          property color accent
          property color foreground
          property var borderSpec
          property int fontSize
          property int horizontalPadding
          property int verticalPadding
          signal clicked()
        }''',
        'ToggleSwitch': 'Item { property bool checked; signal toggled() }',
    },
}

app = QGuiApplication([])
with tempfile.TemporaryDirectory() as temporary:
    directory = Path(temporary)
    for module, types in SHIMS.items():
        target = directory / module
        target.mkdir(parents=True, exist_ok=True)
        entries = [f'module {module.replace("/", ".")}']
        for name, body in types.items():
            singleton = module == 'qs/Commons' and name != 'Translations'
            pragma = 'pragma Singleton\n' if singleton else ''
            (target / f'{name}.qml').write_text(f'{pragma}import QtQuick\n{body}\n')
            qualifier = 'singleton ' if singleton else ''
            entries.append(f'{qualifier}{name} 1.0 {name}.qml')
        if module == 'qs/Ui':
            for name in ('Panel', 'PanelController', 'BarWidget'):
                shutil.copyfile(UPSTREAM / f'{name}.qml', target / f'{name}.qml')
                entries.append(f'{name} 1.0 {name}.qml')
        (target / 'qmldir').write_text('\n'.join(entries) + '\n')

    entry = directory / 'Test.qml'
    entry.write_text('''import QtQuick
import %s as Plugin
Plugin.BarWidget {
  bar: QtObject {
    property bool vertical: false
    property int barSize: 32
    property color foreground: "white"
    property color barForeground: "yellow"
    property color urgent: "red"
    property string fontFamily: "sans-serif"
  }

  function prepareLayout() {
    receivePacket(JSON.stringify({type:"state", ok:true, epoch:"test", revision:4,
      accounts:[{id:"mail", email:"mail@example.invalid", initial:"ABCDEFG", unread_count:130, messages:[]}],
      alerts:{mail:{event_id:"alert", expires_at:0, acknowledged:false}}}))
    selectedAccountId = "mail"
    settingsMode = false
  }

  function orientVertically() { bar.vertical = true }

  function checkLayout(vertical) {
    var badge = panelAnchor()
    settingsMode = true
    var envelope = panelAnchor()
    settingsMode = false
    if (badge.foreground !== bar.barForeground || envelope.foreground !== bar.barForeground)
      return "button foreground does not follow the bar"
    if (vertical) {
      if (badge.y < envelope.height || badge.width !== bar.barSize || implicitWidth !== bar.barSize)
        return "vertical badge exceeds the bar width or overlaps the envelope"
    } else if (badge.x < envelope.width || badge.y !== envelope.y || implicitHeight !== bar.barSize) {
      return "horizontal badge does not sit next to the envelope"
    }
    return ""
  }

  function exercise() {
    receivePacket(JSON.stringify({type:"state", ok:true, epoch:"test", revision:1,
      accounts:[{id:"mail", email:"mail@example.invalid", unread_count:1, messages:[]}]}))
    var envelope = panelAnchor()
    if (opened || !envelope) return "unexpected startup state"
    toggle()
    if (!opened || !settingsMode || panelAnchor() !== envelope) return "missing settings anchor"
    closeForPopoutSwitch()
    if (opened || !popoutSwitchClosing) return "missing Omarchy panel handoff"
    selectedAccountId = "mail"
    settingsMode = false
    open()
    if (!opened || panelAnchor() === envelope) return "missing account badge"
    receivePacket(JSON.stringify({type:"state", ok:true, epoch:"test", revision:2,
      accounts:[{id:"mail", email:"mail@example.invalid", unread_count:0, messages:[]}]}))
    if (!opened || settingsMode || panelAnchor() !== envelope) return "lost anchor after refresh"
    receivePacket(JSON.stringify({type:"state", ok:true, epoch:"test", revision:3, accounts:[]}))
    if (!opened || !settingsMode) return "did not return to settings after removal"
    return ""
  }
}''' % json.dumps(ROOT.as_uri()))
    view = QQuickView()
    warnings = []
    view.engine().warnings.connect(lambda errors: warnings.extend(error.toString() for error in errors))
    view.engine().addImportPath(str(directory))
    view.setSource(QUrl.fromLocalFile(str(entry)))
    assert view.status() == QQuickView.Ready, [error.toString() for error in view.errors()]
    view.show()
    widget = view.rootObject()
    failure = widget.exercise()
    assert not failure, failure
    QTest.qWait(20)
    assert not widget.property('popoutSwitchClosing'), 'handoff did not clear on the next Qt turn'
    widget.prepareLayout()
    QTest.qWait(30)
    failure = widget.checkLayout(False)
    assert not failure, failure
    widget.orientVertically()
    QTest.qWait(30)
    failure = widget.checkLayout(True)
    assert not failure, failure
    assert not warnings, '\n'.join(warnings)
    view.close()
print(f'Panel lifecycle, badge anchors and horizontal/vertical layout passed using Omarchy {UPSTREAM.name} base QML.')
