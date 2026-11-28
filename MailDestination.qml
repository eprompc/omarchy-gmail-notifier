import QtQuick
import QtQuick.Controls as Controls
import QtQuick.Dialogs
import qs.Commons
import qs.Ui as Ui
import "FerdiumServices.js" as FerdiumServices

Column {
  id: editor
  required property var panel
  required property string accountId
  property string app: "default"
  property string identifier: ""
  property var choices: []
  property var imported: []
  property var copiedServices: []
  property var accounts: []
  property bool manualServiceId: false
  signal ferdiumServicesCopied(var services)
  property string pasteMessage: ""
  readonly property var selected: choices.find(function(item) { return item.id === app })
  readonly property var detected: selected ? selected.profiles : []
  readonly property var profiles: app === "ferdium" ? FerdiumServices.choices(detected, imported, copiedServices, accounts) : detected
  readonly property var selectedProfile: profiles.find(function(profile) { return profile.id === identifier })
  readonly property var linkedAccounts: selectedProfile && Array.isArray(selectedProfile.linkedAccounts) ? selectedProfile.linkedAccounts : []
  readonly property string profileLabel: app === "ferdium" ? panel.tr("Servicio Gmail", "Gmail service") : panel.tr("Perfil del navegador", "Browser profile")
  readonly property bool valid: app === "default" || (!!selected &&
    (app === "ferdium" ? FerdiumServices.validId(identifier)
      : profiles.some(function(profile) { return profile.id === identifier })))
  spacing: Style.space(8)

  function profileName(profile) {
    if (app !== "ferdium") return profile.label
    var name = profile.isGmail
      ? (profile.label ? "Gmail · " + profile.label : "Gmail")
      : panel.tr("Destino guardado", "Saved destination")
    if (profile.number) name += " #" + profile.number
    if (profile.linkedAccounts.length === 1) name += " — " + profile.linkedAccounts[0]
    if (profile.wasActive) name += " (" + panel.tr("activo al copiar", "active when copied") + ")"
    return name
  }
  function receive(packet) {
    if (Array.isArray(packet.destinations)) choices = packet.destinations
    if (Array.isArray(packet.ferdium_services)) imported = packet.ferdium_services
  }
  function readCopiedServices() {
    reportInput.paste()
    var report = FerdiumServices.fromDebugInfo(reportInput.text)
    reportInput.clear()
    if (!report.valid) {
      pasteMessage = panel.tr("Copia primero la información de depuración desde el menú Ayuda de Ferdium.", "First copy debug information from Ferdium’s Help menu.")
      return
    }
    if (report.services.length === 0) {
      pasteMessage = panel.tr("Ferdium no incluyó servicios de Gmail en el informe copiado.", "Ferdium included no Gmail services in the copied report.")
      return
    }
    pasteMessage = ""
    var active = report.services.filter(function(service) { return service.active })
    ferdiumServicesCopied(report.services)
    if (active.length === 1) identifier = active[0].id
    else if (report.services.length === 1) identifier = report.services[0].id
  }
  Component.onCompleted: {
    var account = panel.account(accountId)
    if (account && account.open_destination && typeof account.open_destination.app === "string") {
      app = account.open_destination.app
      identifier = String(account.open_destination.id || "")
    }
    panel.runAction(["list-destinations"])
  }

  FileDialog {
    id: exportPicker
    title: editor.panel.tr("Elige la exportación de Ferdium", "Choose a Ferdium export")
    nameFilters: ["Ferdium (*.ferdium-data *.json)"]
    onAccepted: editor.panel.runAction(["import-ferdium", String(selectedFile)])
  }
  TextEdit {
    id: reportInput
    visible: false
    textFormat: TextEdit.PlainText
  }

  Ui.Button {
    text: editor.panel.tr("Volver a ajustes", "Back to settings")
    bordered: true
    focusable: true
    onClicked: editor.panel.closeDestinationEditor()
  }
  Text {
    width: parent.width
    text: editor.panel.tr("Abrir correo con", "Open mail with")
    textFormat: Text.PlainText
    color: editor.panel.panelAccent
    font.bold: true
    font.pixelSize: editor.panel.configuredFontSize
  }
  Text {
    width: parent.width
    text: {
      var account = editor.panel.account(editor.accountId)
      return account ? account.email : ""
    }
    textFormat: Text.PlainText
    elide: Text.ElideRight
    color: editor.panel.foreground
  }
  Text {
    width: parent.width
    text: editor.panel.tr("Elige dónde abrir Gmail para esta cuenta. Usa Probar antes de guardar para comprobar que estás en la cuenta correcta.", "Choose where to open Gmail for this account. Use Test before saving to check you’re in the correct account.")
    textFormat: Text.PlainText
    color: editor.panel.foreground
    wrapMode: Text.WordWrap
  }
  Controls.ComboBox {
    width: parent.width
    model: editor.choices.map(function(item) {
      return item.id === "default" ? editor.panel.tr("Navegador predeterminado", "Default browser") : item.label
    })
    currentIndex: editor.choices.findIndex(function(item) { return item.id === editor.app })
    Accessible.name: editor.panel.tr("Aplicación", "Application")
    enabled: !editor.panel.isActionRunning
    onActivated: function(index) {
      editor.app = editor.choices[index].id
      editor.identifier = ""
      editor.manualServiceId = false
    }
  }
  Text {
    visible: editor.choices.length > 0 && !editor.selected
    width: parent.width
    wrapMode: Text.WordWrap
    color: editor.panel.themeRed
    textFormat: Text.PlainText
    text: editor.panel.tr("La aplicación guardada ya no está disponible. Elige otra para cambiarla.", "The saved application is unavailable. Choose another to change it.")
  }
  Controls.ComboBox {
    objectName: "destinationProfile"
    visible: editor.app !== "default" && editor.profiles.length > 0
    width: parent.width
    model: editor.profiles.map(function(profile) { return editor.profileName(profile) })
    currentIndex: editor.profiles.findIndex(function(profile) { return profile.id === editor.identifier })
    Accessible.name: editor.profileLabel
    enabled: !editor.panel.isActionRunning
    onActivated: function(index) {
      editor.identifier = editor.profiles[index].id
    }
  }
  Text {
    visible: !!editor.selected && editor.app !== "default" && editor.app !== "ferdium" && !editor.valid
    width: parent.width
    wrapMode: Text.WordWrap
    color: editor.panel.foreground
    textFormat: Text.PlainText
    text: editor.panel.tr("Selecciona un perfil existente. Si no aparece, abre el navegador con ese perfil y vuelve a detectar.", "Choose an existing profile. If it is missing, open that profile in the browser and scan again.")
  }
  Column {
    visible: editor.app === "ferdium"
    width: parent.width
    spacing: Style.space(6)
    Text {
      visible: editor.profiles.length > 0
      width: parent.width
      wrapMode: Text.WordWrap
      color: editor.panel.foreground
      textFormat: Text.PlainText
      text: editor.panel.tr("Solo se detectan servicios de Gmail. Si varios tienen el mismo nombre, renómbralos en Ferdium y vuelve a detectar. Los números son solo del selector.", "Only Gmail services are detected. If several share a name, rename them in Ferdium and scan again. Numbers only distinguish entries in this list.")
    }
    Text {
      visible: !!editor.selectedProfile && editor.selectedProfile.isGmail === false
      width: parent.width
      wrapMode: Text.WordWrap
      color: editor.panel.foreground
      textFormat: Text.PlainText
      text: editor.panel.tr("Este destino está guardado, pero no se ha identificado como Gmail. Confirma el servicio en Ferdium antes de usarlo.", "This destination is saved, but has not been identified as Gmail. Check the service in Ferdium before using it.")
    }
    Text {
      visible: editor.linkedAccounts.length > 0
      width: parent.width
      wrapMode: Text.WordWrap
      color: editor.panel.panelAccent
      textFormat: Text.PlainText
      text: editor.panel.tr("Vinculado en el plugin a: %1", "Linked in the plugin to: %1").replace("%1", editor.linkedAccounts.join(", "))
    }
    Text {
      width: parent.width
      wrapMode: Text.WordWrap
      color: editor.panel.foreground
      textFormat: Text.PlainText
      text: editor.panel.tr("Para identificar un Gmail desde Ferdium, selecciónalo allí y ve a Ayuda → Copiar información de depuración. Vuelve aquí y pulsa «Leer servicios copiados».", "To identify a Gmail service in Ferdium, select it there and choose Help → Copy Debug Information. Return here and select Read copied services.")
    }
    Text {
      width: parent.width
      wrapMode: Text.WordWrap
      color: editor.panel.foreground
      textFormat: Text.PlainText
      text: editor.panel.tr("La detección automática usa la base local. Si utilizas un servidor de Ferdium, puedes usar la lista copiada. La versión estable 7.2.3 de Ferdium abre la ventana en Linux, pero ignora la selección del servicio.", "Automatic discovery uses the local database. If you use a Ferdium server, you can use the copied list. Ferdium 7.2.3 stable opens the window on Linux but ignores the service selection.")
    }
    Ui.Button {
      width: parent.width
      text: editor.panel.tr("Ver compatibilidad de Ferdium en Linux", "View Ferdium compatibility on Linux")
      bordered: true
      focusable: true
      onClicked: Qt.openUrlExternally("https://github.com/ferdium/ferdium-app/pull/2595")
    }
    Controls.TextField {
      id: serviceInput
      visible: editor.manualServiceId
      width: parent.width
      text: editor.identifier
      placeholderText: editor.panel.tr("Identificador del servicio", "Service ID")
      maximumLength: 36
      selectByMouse: true
      enabled: !editor.panel.isActionRunning
      onTextEdited: editor.identifier = text.trim()
    }
    Ui.Button {
      width: parent.width
      text: editor.manualServiceId ? editor.panel.tr("Ocultar ID", "Hide ID") : editor.panel.tr("Introducir ID manualmente", "Enter ID manually")
      bordered: true
      focusable: true
      enabled: !editor.panel.isActionRunning
      onClicked: editor.manualServiceId = !editor.manualServiceId
    }
    Ui.Button {
      objectName: "readCopiedFerdiumServices"
      width: parent.width
      text: editor.panel.tr("Leer servicios copiados", "Read copied services")
      bordered: true
      focusable: true
      enabled: !editor.panel.isActionRunning
      onClicked: editor.readCopiedServices()
    }
    Text {
      visible: editor.pasteMessage.length > 0
      width: parent.width
      text: editor.pasteMessage
      textFormat: Text.PlainText
      wrapMode: Text.WordWrap
      color: editor.panel.themeRed
    }
    Ui.Button {
      width: parent.width
      text: editor.panel.tr("Importar servicios de Ferdium", "Import Ferdium services")
      bordered: true
      focusable: true
      enabled: !editor.panel.isActionRunning
      onClicked: exportPicker.open()
    }
  }
  Ui.Button {
    width: parent.width
    text: editor.panel.tr("Volver a detectar", "Scan again")
    bordered: true
    focusable: true
    enabled: !editor.panel.isActionRunning
    onClicked: editor.panel.runAction(["list-destinations"])
  }
  Row {
    width: parent.width
    spacing: Style.space(8)
    Ui.Button {
      objectName: "testDestination"
      width: (parent.width - parent.spacing) / 2
      text: editor.panel.tr("Probar", "Test")
      bordered: true
      focusable: true
      enabled: editor.valid && !editor.panel.isActionRunning
      onClicked: editor.panel.runAction(["test-destination", editor.app, editor.identifier])
    }
    Ui.Button {
      objectName: "saveDestination"
      width: (parent.width - parent.spacing) / 2
      text: editor.panel.tr("Guardar destino", "Save destination")
      bordered: true
      focusable: true
      enabled: editor.valid && !editor.panel.isActionRunning
      onClicked: editor.panel.runAction(["set-destination", editor.accountId, editor.app, editor.identifier])
    }
  }
}
