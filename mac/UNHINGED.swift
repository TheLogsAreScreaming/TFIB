// The Mac app: starts the bot, shows its panel in a real window, and stops the bot on quit.
import Cocoa
import WebKit

let home = NSHomeDirectory() + "/.local/share/unhinged"

func bot(_ command: String...) -> (ok: Bool, output: String) {
    let process = Process(), pipe = Pipe()
    process.executableURL = URL(fileURLWithPath: home + "/venv/bin/unhinged")
    process.arguments = ["-c", home + "/config.toml"] + command
    process.standardOutput = pipe
    process.standardError = pipe
    do { try process.run() } catch { return (false, "The bot is not installed. Run install-mac.sh again.") }
    let data = pipe.fileHandleForReading.readDataToEndOfFile()
    process.waitUntilExit()
    let text = String(decoding: data, as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines)
    return (process.terminationStatus == 0, text)
}

/// `unhinged --icon file.png` draws the app icon, used by the installer.
func drawIcon(to path: String) {
    let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: 1024, pixelsHigh: 1024, bitsPerSample: 8,
                               samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
                               colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
    NSColor(red: 0.10, green: 0.11, blue: 0.13, alpha: 1).setFill()
    NSBezierPath(roundedRect: NSRect(x: 100, y: 100, width: 824, height: 824), xRadius: 185, yRadius: 185).fill()
    let face = NSAttributedString(string: "🤪", attributes: [.font: NSFont.systemFont(ofSize: 560)])
    face.draw(at: NSPoint(x: 512 - face.size().width / 2, y: 512 - face.size().height / 2))
    try! rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: path))
}

final class App: NSObject, NSApplicationDelegate, WKUIDelegate, WKNavigationDelegate, WKScriptMessageHandler {
    var window: NSWindow!, web: WKWebView!

    func applicationDidFinishLaunching(_: Notification) {
        buildMenu()
        let settings = WKWebViewConfiguration()
        settings.userContentController.add(self, name: "app")
        web = WKWebView(frame: .zero, configuration: settings)
        web.uiDelegate = self
        web.navigationDelegate = self
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1100, height: 800),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        window.title = "UNHINGED"
        window.contentView = web
        window.appearance = NSAppearance(named: .darkAqua)
        window.backgroundColor = .black
        window.titlebarAppearsTransparent = true
        web.underPageBackgroundColor = .black
        window.contentMinSize = NSSize(width: 380, height: 480)
        window.isReleasedWhenClosed = false
        window.center()
        window.setFrameAutosaveName("main")
        start()
    }

    /// Start the bot if it is not running, then load its panel.
    @objc func start() {
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        DispatchQueue.global().async {
            let result = bot("open", "--print")
            DispatchQueue.main.async {
                let last = result.output.components(separatedBy: "\n").last ?? ""
                if result.ok, let url = URL(string: last) {
                    self.web.load(URLRequest(url: url))
                    self.web.reload()       // the same address with a new #token would not load again by itself
                } else {
                    self.ask("UNHINGED could not start", result.output, buttons: ["OK"]) { _ in }
                }
            }
        }
    }

    // Closing the window keeps the bot running; the Dock icon brings it back. Quitting stops the bot.
    func applicationShouldHandleReopen(_: NSApplication, hasVisibleWindows visible: Bool) -> Bool {
        if !visible { start() }
        return true
    }

    func applicationWillTerminate(_: Notification) { _ = bot("stop") }

    func userContentController(_: WKUserContentController, didReceive message: WKScriptMessage) {
        if message.body as? String == "quit" { NSApp.terminate(nil) }
    }

    // The panel's own confirm() boxes, shown as normal Mac sheets.
    func webView(_: WKWebView, runJavaScriptConfirmPanelWithMessage message: String,
                 initiatedByFrame _: WKFrameInfo, completionHandler: @escaping (Bool) -> Void) {
        ask(message, "", buttons: ["OK", "Cancel"], then: completionHandler)
    }

    // Anything that is not the panel opens in the browser.
    func webView(_: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard let url = action.request.url, action.navigationType == .linkActivated, url.host != web.url?.host else {
            return decisionHandler(.allow)
        }
        NSWorkspace.shared.open(url)
        decisionHandler(.cancel)
    }

    func ask(_ title: String, _ detail: String, buttons: [String], then: @escaping (Bool) -> Void) {
        let alert = NSAlert()
        alert.messageText = title
        alert.informativeText = detail
        buttons.forEach { alert.addButton(withTitle: $0) }
        alert.beginSheetModal(for: window) { then($0 == .alertFirstButtonReturn) }
    }

    func buildMenu() {
        let bar = NSMenu()
        func menu(_ title: String, _ items: [(String, Selector, String)]) {
            let holder = NSMenuItem(), menu = NSMenu(title: title)
            items.forEach { menu.addItem(withTitle: $0.0, action: $0.1, keyEquivalent: $0.2) }
            holder.submenu = menu
            bar.addItem(holder)
        }
        menu("UNHINGED", [("Hide UNHINGED", #selector(NSApplication.hide(_:)), "h"),
                          ("Quit UNHINGED and Stop Bot", #selector(NSApplication.terminate(_:)), "q")])
        menu("Edit", [("Undo", Selector(("undo:")), "z"), ("Cut", #selector(NSText.cut(_:)), "x"),
                      ("Copy", #selector(NSText.copy(_:)), "c"), ("Paste", #selector(NSText.paste(_:)), "v"),
                      ("Select All", #selector(NSText.selectAll(_:)), "a")])
        menu("Window", [("Show UNHINGED", #selector(App.start), "r"),
                        ("Minimize", #selector(NSWindow.performMiniaturize(_:)), "m"),
                        ("Close", #selector(NSWindow.performClose(_:)), "w")])
        NSApp.mainMenu = bar
    }
}

if CommandLine.arguments.count == 3, CommandLine.arguments[1] == "--icon" {
    drawIcon(to: CommandLine.arguments[2])
} else {
    let delegate = App()
    NSApplication.shared.delegate = delegate
    NSApp.setActivationPolicy(.regular)
    NSApp.run()
}
