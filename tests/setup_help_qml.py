"""Render the real guide with small host-theme/button shims, without Google or a compositor.

This checks QML bindings, navigation, localization and layout; it is not acceptance
inside Omarchy. All shims match the guide's used public Ui.Button properties.
"""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('QT_QUICK_BACKEND', 'software')
import json
from pathlib import Path
import sys
import tempfile
from PySide6.QtCore import QObject, QUrl, QPoint, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest

ROOT = Path(__file__).resolve().parents[1]
app = QGuiApplication([])
with tempfile.TemporaryDirectory() as temporary:
    folder = Path(temporary)
    commons = folder/'qs/Commons'
    ui = folder/'qs/Ui'
    commons.mkdir(parents=True)
    ui.mkdir(parents=True)
    (commons/'qmldir').write_text('module qs.Commons\nsingleton Style 1.0 Style.qml\nsingleton Color 1.0 Color.qml\nsingleton I18n 1.0 I18n.qml\n')
    (commons/'Style.qml').write_text('''pragma Singleton
import QtQuick
QtObject {
  property var font: ({body:14,bodySmall:13})
  function space(value) { return value }
}''')
    (commons/'Color.qml').write_text('''pragma Singleton
import QtQuick
QtObject { property color foreground: "#e5e7eb"; property color accent: "#8fbcbb" }''')
    (commons/'I18n.qml').write_text('''pragma Singleton
import QtQuick
QtObject { property string language: "es-ES" }''')
    (ui/'qmldir').write_text('module qs.Ui\nButton 1.0 Button.qml\n')
    (ui/'Button.qml').write_text('''import QtQuick
Rectangle {
  id:button
  property string text: ""
  property bool bordered: false
  property bool focusable: false
  property color accent: "#8fbcbb"
  signal clicked()
  implicitWidth: Math.max(70,label.implicitWidth+24)
  implicitHeight: 34
  color: "#20252d"; border.color: accent; border.width: bordered?1:0; radius:4
  opacity: enabled?1:0.4
  Text { id:label; anchors.centerIn:parent; width:Math.max(0,parent.width-24)
    text:button.text; color:"#e5e7eb"; font.pixelSize:14; horizontalAlignment:Text.AlignHCenter
    textFormat:Text.PlainText; fontSizeMode:Text.HorizontalFit; minimumPixelSize:10; elide:Text.ElideRight }
  MouseArea { anchors.fill:parent; onClicked:button.clicked() }
}''')
    wrapper = folder/'Preview.qml'
    wrapper.write_text('''import QtQuick
import %s as Plugin
Rectangle {
  width:408; height:720; color:"#10141c"
  Flickable { id:scroll; objectName:"scroll"; anchors.fill:parent; clip:true
    contentHeight:help.implicitHeight+32
    Plugin.OAuthSetupHelp { id:help; objectName:"guide"; x:16; y:16; width:parent.width-32
      onNavigated: scroll.contentY=0 }
  }
}''' % json.dumps(ROOT.as_uri()))
    view = QQuickView()
    view.setResizeMode(QQuickView.SizeRootObjectToView)
    warnings = []
    view.engine().warnings.connect(lambda errors: warnings.extend(str(e.toString()) for e in errors))
    view.engine().addImportPath(str(folder))
    view.setSource(QUrl.fromLocalFile(str(wrapper)))
    assert view.status() == QQuickView.Ready, [e.toString() for e in view.errors()]
    view.show()
    QTest.qWait(100)
    guide = view.rootObject().findChild(QObject, 'guide')
    scroll = view.rootObject().findChild(QObject, 'scroll')
    check_signals = []
    connect_signals = []
    guide.checkRequested.connect(lambda: check_signals.append(True))
    guide.connectRequested.connect(lambda: connect_signals.append(True))

    def click(name):
        button = guide.findChild(QObject, name)
        assert button and button.isVisible() and button.isEnabled(), name
        point = button.mapToItem(view.rootObject(), button.boundingRect().center())
        scroll.setProperty('contentY', max(0,point.y()-view.height()/2))
        QTest.qWait(5)
        point = button.mapToItem(view.rootObject(), button.boundingRect().center())
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, QPoint(round(point.x()),round(point.y())))
        QTest.qWait(10)

    # Auto locale must follow the host's es-ES without changing plugin settings.
    assert guide.property('help').toVariant()['title'] == 'Configura el acceso con Google'
    for language in ('en','es'):
        for width in (360,448,720):
            view.setWidth(width+32)
            guide.setProperty('language',language)
            guide.setProperty('hasAccounts',False)
            guide.setProperty('stepIndex',0)
            for index in range(8):
                QTest.qWait(5)
                assert guide.property('stepIndex') == index
                assert guide.width() == width
                assert guide.implicitHeight() > 0
                assert guide.property('step').toVariant()['title']
                if index < 7:
                    click('helpNext')
            # Inspect readiness transitions without calling OAuth or a network API.
            for status in ('missing','invalid','unreadable','ready'):
                guide.setProperty('oauthStatus',status)
                guide.setProperty('oauthReady',status=='ready')
                QTest.qWait(5)
            click('helpCheck')
            assert len(connect_signals) == 0
            assert guide.findChild(QObject,'helpConnect').isVisible()
            guide.setProperty('networkBusy',True)
            QTest.qWait(5)
            assert not guide.findChild(QObject,'helpConnect').isEnabled()
            assert guide.findChild(QObject,'helpCheck').isEnabled()
            guide.setProperty('networkBusy',False)
            click('helpPrevious')
            assert guide.property('stepIndex') == 6
            if '--screenshots' in sys.argv and width == 360:
                target=ROOT/'artifacts'
                target.mkdir(exist_ok=True)
                scroll.setProperty('contentY',0)
                QTest.qWait(30)
                assert view.grabWindow().save(str(target/('oauth-help-'+language+'.png')))
            guide.setProperty('stepIndex',7)
            guide.setProperty('hasAccounts',True)
            QTest.qWait(5)
            assert guide.property('stepIndex') == 0
            assert len(guide.property('help').toVariant()['steps']) == 3
            click('helpNext'); click('helpNext')
            assert not guide.findChild(QObject,'helpConnect').isVisible()
    assert len(check_signals) == 6
    assert not connect_signals, 'navigation/check must not silently connect Gmail'
    assert not warnings, '\n'.join(warnings)
    view.close()
    print('Qt guide rendering/navigation passed: EN/ES, auto locale, 360/448/720 widths, setup states and recovery. Host shims used; Omarchy desktop acceptance remains separate.')

    # Load real destination controls in the same desktop-independent Qt host.
    scheme_id = '1d1d4ba7-ab73-4ef5-9d15-a15e3431a931'
    wrapper = folder/'Destinations.qml'
    wrapper.write_text('''import QtQuick
import %s as Plugin
Item {
  id: host
  width: 376; height: 700
  property color panelAccent: "#8fbcbb"
  property color foreground: "#e5e7eb"
  property color themeRed: "#ff7777"
  property int configuredFontSize: 14
  property bool isActionRunning: false
  property string lastAction: ""
  property var savedServices: []
  property var linkedAccounts: []
  function tr(es, en) { return en }
  function account(id) { return {email: "example@invalid.test"} }
  function runAction(args) { lastAction = JSON.stringify(args) }
  function closeDestinationEditor() {}
  Plugin.MailDestination {
    objectName: "destinations"
    width: host.width
    accountId: "test-account"
    panel: host
    copiedServices: host.savedServices
    accounts: host.linkedAccounts
    onFerdiumServicesCopied: function(services) { host.savedServices = services }
  }
}''' % json.dumps(ROOT.as_uri()))
    warnings.clear()
    view = QQuickView()
    view.engine().addImportPath(str(folder))
    view.engine().warnings.connect(lambda errors: warnings.extend(str(e.toString()) for e in errors))
    view.setSource(QUrl.fromLocalFile(str(wrapper)))
    assert view.status() == QQuickView.Ready, [error.toString() for error in view.errors()]
    view.show()
    QTest.qWait(75)
    editor = view.rootObject().findChild(QObject, 'destinations')
    assert editor
    assert json.loads(view.rootObject().property('lastAction')) == ['list-destinations']
    js = view.engine().toScriptValue([
        {'id': 'default', 'label': '', 'profiles': []},
        {'id': 'chromium', 'label': 'Chromium', 'profiles': [{'id': 'Profile 2', 'label': 'Work'}]},
        {'id': 'ferdium', 'label': 'Ferdium', 'profiles': [{'id': scheme_id, 'label': 'Personal'}]},
    ])
    editor.setProperty('choices', js)
    save = editor.findChild(QObject, 'saveDestination')
    test_destination = editor.findChild(QObject, 'testDestination')
    for app_id, identifier in (('chromium', 'Profile 2'), ('ferdium', scheme_id)):
        editor.setProperty('app', app_id)
        editor.setProperty('identifier', 'unavailable')
        QTest.qWait(10)
        assert not save.isEnabled()
        editor.setProperty('identifier', identifier)
        QTest.qWait(10)
        assert save.isEnabled() and test_destination.isEnabled()
        test_destination.clicked.emit()
        assert json.loads(view.rootObject().property('lastAction')) == ['test-destination', app_id, identifier]
        save.clicked.emit()
        assert json.loads(view.rootObject().property('lastAction')) == ['set-destination', 'test-account', app_id, identifier]
    copied = editor.findChild(QObject, 'readCopiedFerdiumServices')
    active = '314f7a42-3f8f-4ef2-a7df-4353cde07b89'
    app.clipboard().setText(json.dumps({'ferdium': {
        'services': [
            {'id': scheme_id, 'recipe': 'gmail', 'isActive': False},
            {'id': active, 'recipe': 'gmail', 'isActive': True},
            {'id': '63bbf817-cefb-44c5-80a1-8f2051db4ec6', 'recipe': 'slack', 'isActive': True},
        ],
        'settings': {'secret': 'synthetic-private-value'},
    }}))
    copied.clicked.emit()
    QTest.qWait(10)
    assert editor.property('identifier') == active
    assert editor.property('pasteMessage') == ''
    imported = view.engine().toScriptValue(editor.property('copiedServices')).toVariant()
    assert len(imported) == 2
    assert {row['id'] for row in imported} == {scheme_id, active}
    assert all(set(row) == {'id', 'active'} for row in imported)
    editor.setProperty('app', 'chromium')
    editor.setProperty('app', 'ferdium')
    profiles = view.engine().toScriptValue(editor.property('profiles')).toVariant()
    assert {row['id'] for row in profiles} == {scheme_id, active}
    view.rootObject().setProperty('linkedAccounts', view.engine().toScriptValue([
        {'email': 'work@example.invalid', 'open_destination': {'app': 'ferdium', 'id': scheme_id}},
        {'email': 'home@example.invalid', 'open_destination': {
            'app': 'ferdium', 'id': 'ad7e2497-08c5-43a8-b2a2-f58504228541',
        }},
    ]))
    profile_combo = editor.findChild(QObject, 'destinationProfile')
    labels = view.engine().toScriptValue(profile_combo.property('model')).toVariant()
    assert labels == [
        'Gmail · Personal — work@example.invalid',
        'Gmail #1 (active when copied)',
        'Saved destination #1 — home@example.invalid',
    ]
    assert json.loads(view.rootObject().property('lastAction')) == ['set-destination', 'test-account', 'ferdium', scheme_id]
    app.clipboard().setText('unrelated clipboard text')
    copied.clicked.emit()
    assert editor.property('pasteMessage')
    assert editor.property('identifier') == active
    app.clipboard().clear()
    assert not warnings, '\n'.join(warnings)
    view.close()
    print('Qt destination editor passed: scan, invalid selection, test, and save for browser and Ferdium.')
