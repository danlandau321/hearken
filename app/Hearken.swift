// Hearken: the window in front of the `listen` tool.
// Build with ./build.sh (swiftc, no Xcode project needed).
import SwiftUI
import AppKit
import UniformTypeIdentifiers

// ---- Wording you may want to change -------------------------------------
let tagline = "Turns Bible Student documents into audio you can listen to."
let readable = ["pdf", "docx", "doc", "rtf", "txt"]
let footerLine = "Questions or problems? Contact Dan at dan@danlandau.net."
// --------------------------------------------------------------------------

let violet = Color(red: 0.29, green: 0.25, blue: 0.77)
let midnight = Color(red: 0.06, green: 0.08, blue: 0.24)
let gold = Color(red: 1.0, green: 0.78, blue: 0.36)

final class Job: ObservableObject {
    @Published var pdf: URL?
    @Published var link = ""
    @Published var pages = ""
    @Published var running = false
    @Published var progress: Double = 0
    @Published var status = ""
    @Published var failed = false
    @Published var result: URL?
    private var process: Process?
    private var log = ""

    var sourceText: String? {
        let l = link.trimmingCharacters(in: .whitespacesAndNewlines)
        if !l.isEmpty { return l }
        return pdf?.path
    }

    func choose() {
        let panel = NSOpenPanel()
        panel.allowedContentTypes = readable.compactMap { UTType(filenameExtension: $0) }
        panel.allowsMultipleSelection = false
        if panel.runModal() == .OK, let url = panel.url { take(url) }
    }

    func take(_ url: URL) {
        guard readable.contains(url.pathExtension.lowercased()) else {
            status = "\(url.lastPathComponent) is not a PDF or Word document."; failed = true; return
        }
        pdf = url; link = ""; status = ""; failed = false; result = nil
    }

    func start() {
        guard var source = sourceText, !running else { return }
        if !link.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
            && !source.lowercased().hasPrefix("http") {
            // Not a web address: treat it as the location of a file on this Mac.
            if source.hasPrefix("file://"), let u = URL(string: source) { source = u.path }
            source = source.trimmingCharacters(in: CharacterSet(charactersIn: "\"'"))
            source = NSString(string: source).expandingTildeInPath.replacingOccurrences(of: "\\ ", with: " ")
            guard FileManager.default.fileExists(atPath: source) else {
                status = "That isn't a web address (URL) or a file on this Mac."; failed = true; return
            }
        }
        running = true; failed = false; result = nil; progress = 0; log = ""
        status = "Reading the document…"

        let home = FileManager.default.homeDirectoryForCurrentUser.path
        let p = Process()
        p.executableURL = URL(fileURLWithPath: home + "/listen/listen")
        var args = [source, "--out", home + "/Desktop"]
        let pg = pages.trimmingCharacters(in: .whitespaces)
        if !pg.isEmpty { args += ["--pages", pg] }
        p.arguments = args
        var env = ProcessInfo.processInfo.environment
        env["PATH"] = "/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin"
        p.environment = env
        let pipe = Pipe()
        p.standardOutput = pipe
        p.standardError = pipe
        pipe.fileHandleForReading.readabilityHandler = { [weak self] h in
            let data = h.availableData
            guard !data.isEmpty, let text = String(data: data, encoding: .utf8) else { return }
            DispatchQueue.main.async { self?.absorb(text) }
        }
        p.terminationHandler = { [weak self] proc in
            let stopped = proc.terminationReason == .uncaughtSignal
            DispatchQueue.main.async { self?.finished(stopped ? -1 : proc.terminationStatus) }
        }
        do { try p.run(); process = p } catch {
            running = false; failed = true
            status = "Couldn't start the listen tool (expected in ~/listen)."
        }
    }

    func cancel() { process?.terminate() }

    private func absorb(_ text: String) {
        log += text
        let lines = log.split(whereSeparator: { $0 == "\n" || $0 == "\r" })
        guard let last = lines.last.map(String.init) else { return }
        if last.contains("speaking:"), let r = last.range(of: #"(\d+)%"#, options: .regularExpression) {
            progress = (Double(last[r].dropLast()) ?? 0) / 100
            if let m = last.range(of: #"about\s+[\d.]+ min left"#, options: .regularExpression) {
                status = "Speaking… " + last[m]
            } else { status = "Speaking…" }
        } else if last.contains("words") {
            status = "Loading the voice…"
        }
    }

    private func finished(_ code: Int32) {
        running = false; process = nil
        let lines = log.split(whereSeparator: { $0 == "\n" || $0 == "\r" }).map(String.init)
        if code == 0, let saved = lines.last(where: { $0.hasPrefix("Saved ") || $0.hasPrefix("Replaced ") }) {
            let path = saved.replacingOccurrences(of: #"^(Saved|Replaced) "#, with: "", options: .regularExpression)
            result = URL(fileURLWithPath: path)
            progress = 1
            let detail = lines.last(where: { $0.contains("minutes of audio") })?
                .trimmingCharacters(in: .whitespaces).components(separatedBy: ",").first ?? ""
            status = "Done. " + detail + " — saved to your Desktop."
            NSSound(named: "Glass")?.play()
        } else if code == -1 {
            status = "Stopped."
        } else {
            failed = true
            status = lines.last(where: { !$0.trimmingCharacters(in: .whitespaces).isEmpty && !$0.contains("speaking:") })
                ?? "Something went wrong."
        }
    }
}

/// "Play in Music" -- names whichever app this Mac opens MP3s with.
func playLabel(for file: URL) -> String {
    guard let app = NSWorkspace.shared.urlForApplication(toOpen: file) else { return "Play" }
    let name = FileManager.default.displayName(atPath: app.path).replacingOccurrences(of: ".app", with: "")
    // Apple's own apps are just "Music", "Books"...: say whose they are.
    let id = Bundle(url: app)?.bundleIdentifier ?? ""
    let apple = ["com.apple.Music", "com.apple.iBooksX", "com.apple.podcasts", "com.apple.TV"]
    return "Play in " + (apple.contains(id) ? "Apple " + name : name)
}

struct Field: View {
    let prompt: String
    @Binding var text: String
    var body: some View {
        TextField("", text: $text, prompt: Text(prompt).foregroundColor(.white.opacity(0.45)))
            .textFieldStyle(.plain)
            .foregroundColor(.white)
            .padding(.horizontal, 12).padding(.vertical, 9)
            .background(RoundedRectangle(cornerRadius: 9).fill(Color.white.opacity(0.10)))
            .overlay(RoundedRectangle(cornerRadius: 9).stroke(Color.white.opacity(0.18)))
    }
}

struct ContentView: View {
    @ObservedObject var job: Job
    @State private var hovering = false

    var body: some View {
        VStack(spacing: 14) {
            Image(nsImage: NSApp.applicationIconImage)
                .resizable().frame(width: 92, height: 92)
            Text("Hearken")
                .font(.system(size: 34, weight: .bold, design: .serif))
                .foregroundColor(.white)
            Text(tagline)
                .font(.system(size: 13))
                .foregroundColor(.white.opacity(0.75))
                .multilineTextAlignment(.center)

            // Drop zone
            VStack(spacing: 6) {
                Image(systemName: job.pdf == nil ? "arrow.down.doc" : "doc.text.fill")
                    .font(.system(size: 26)).foregroundColor(gold)
                Text(job.pdf?.lastPathComponent ?? "Drop a PDF or Word document here")
                    .font(.system(size: 14, weight: .semibold)).foregroundColor(.white)
                    .lineLimit(1).truncationMode(.middle)
                Button(job.pdf == nil ? "or choose a file…" : "choose a different file…") { job.choose() }
                    .buttonStyle(.plain).font(.system(size: 12))
                    .foregroundColor(gold).disabled(job.running)
            }
            .frame(maxWidth: .infinity).padding(.vertical, 18)
            .background(RoundedRectangle(cornerRadius: 14).fill(Color.white.opacity(hovering ? 0.16 : 0.07)))
            .overlay(RoundedRectangle(cornerRadius: 14)
                .stroke(hovering ? gold : Color.white.opacity(0.35), style: StrokeStyle(lineWidth: 1.5, dash: [6, 5])))
            .onDrop(of: [.fileURL], isTargeted: $hovering) { providers in
                guard !job.running, let item = providers.first else { return false }
                _ = item.loadObject(ofClass: URL.self) { url, _ in
                    if let url = url { DispatchQueue.main.async { job.take(url) } }
                }
                return true
            }
            .padding(.top, 4)

            Field(prompt: "…or paste a web address (URL) or file path", text: $job.link).disabled(job.running)
            VStack(alignment: .leading, spacing: 5) {
                Text("Pages (optional)")
                    .font(.system(size: 12, weight: .semibold)).foregroundColor(.white.opacity(0.85))
                Field(prompt: "Whole document", text: $job.pages).disabled(job.running)
                Text("Leave blank to hear the whole document. To hear only part, type the page numbers printed on the pages, like 3-5. A book's page 3 is often not the file's third page.")
                    .font(.system(size: 11)).foregroundColor(.white.opacity(0.6))
                    .fixedSize(horizontal: false, vertical: true)
            }

            if job.running {
                VStack(spacing: 8) {
                    ProgressView(value: job.progress).tint(gold)
                    HStack {
                        Text(job.status).font(.system(size: 12)).foregroundColor(.white.opacity(0.8))
                        Spacer()
                        Button("Stop") { job.cancel() }.buttonStyle(.plain)
                            .font(.system(size: 12)).foregroundColor(gold)
                    }
                }
            } else {
                Button(action: { job.start() }) {
                    Text("Make Audio")
                        .font(.system(size: 15, weight: .semibold))
                        .foregroundColor(midnight)
                        .frame(maxWidth: .infinity).padding(.vertical, 10)
                        .background(RoundedRectangle(cornerRadius: 10)
                            .fill(gold.opacity(job.sourceText == nil ? 0.35 : 1)))
                }
                .buttonStyle(.plain).disabled(job.sourceText == nil)
                .keyboardShortcut(.defaultAction)

                if !job.status.isEmpty {
                    Text(job.status).font(.system(size: 12))
                        .foregroundColor(job.failed ? Color(red: 1, green: 0.6, blue: 0.55) : .white.opacity(0.85))
                        .multilineTextAlignment(.center).fixedSize(horizontal: false, vertical: true)
                }
                if let mp3 = job.result {
                    HStack(spacing: 18) {
                        Button(playLabel(for: mp3)) { NSWorkspace.shared.open(mp3) }
                        Button("Show in Finder") { NSWorkspace.shared.activateFileViewerSelecting([mp3]) }
                    }
                    .buttonStyle(.plain).font(.system(size: 13, weight: .semibold)).foregroundColor(gold)
                }
            }

            Spacer(minLength: 6)
            Text(footerLine)
            .font(.system(size: 11)).foregroundColor(.white.opacity(0.5))
        }
        .padding(.horizontal, 30).padding(.top, 26).padding(.bottom, 16)
        .frame(width: 420, height: 680)
        .background(LinearGradient(colors: [violet, Color(red: 0.14, green: 0.16, blue: 0.47), midnight],
                                   startPoint: .topLeading, endPoint: .bottomTrailing).ignoresSafeArea())
        .preferredColorScheme(.dark)
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate {
    static let job = Job()

    var window: NSWindow!

    func applicationDidFinishLaunching(_ note: Notification) {
        let w = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 420, height: 680),
                         styleMask: [.titled, .closable, .miniaturizable, .fullSizeContentView],
                         backing: .buffered, defer: false)
        w.title = "Hearken"
        w.titlebarAppearsTransparent = true
        w.titleVisibility = .hidden
        w.isMovableByWindowBackground = true
        w.isReleasedWhenClosed = false
        w.backgroundColor = NSColor(red: 0.29, green: 0.25, blue: 0.77, alpha: 1)
        w.contentView = NSHostingView(rootView: ContentView(job: AppDelegate.job))
        w.center()
        w.makeKeyAndOrderFront(nil)
        window = w
        NSApp.activate(ignoringOtherApps: true)

        // Minimal menu so Quit, Copy and Paste work from the keyboard.
        let menu = NSMenu()
        let appItem = NSMenuItem(); menu.addItem(appItem)
        let appMenu = NSMenu()
        appMenu.addItem(withTitle: "Quit Hearken", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        appItem.submenu = appMenu
        let editItem = NSMenuItem(); menu.addItem(editItem)
        let edit = NSMenu(title: "Edit")
        edit.addItem(withTitle: "Cut", action: #selector(NSText.cut(_:)), keyEquivalent: "x")
        edit.addItem(withTitle: "Copy", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        edit.addItem(withTitle: "Paste", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        edit.addItem(withTitle: "Select All", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        editItem.submenu = edit
        NSApp.mainMenu = menu

        let args = CommandLine.arguments
        // Developer aids: `Hearken --snapshot out.png` saves a picture of the window;
        // add `--run file.pdf 3-5` to make audio first and picture the result.
        if let i = args.firstIndex(of: "--snapshot"), i + 1 < args.count {
            let job = AppDelegate.job
            if let r = args.firstIndex(of: "--run"), r + 2 < args.count {
                job.take(URL(fileURLWithPath: args[r + 1])); job.pages = args[r + 2]; job.start()
            }
            func shoot() {
                if job.running { DispatchQueue.main.asyncAfter(deadline: .now() + 1) { shoot() }; return }
                DispatchQueue.main.asyncAfter(deadline: .now() + 1.0) {
                    FileHandle.standardError.write("status: \(job.status) | windows: \(NSApp.windows.count)\n".data(using: .utf8)!)
                    if let v = (NSApp.delegate as? AppDelegate)?.window?.contentView,
                       let rep = v.bitmapImageRepForCachingDisplay(in: v.bounds) {
                        v.cacheDisplay(in: v.bounds, to: rep)
                        do { try rep.representation(using: .png, properties: [:])?
                            .write(to: URL(fileURLWithPath: args[i + 1])) }
                        catch { FileHandle.standardError.write("write failed: \(error)\n".data(using: .utf8)!) }
                    }
                    NSApp.terminate(nil)
                }
            }
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { shoot() }
        }
    }

    // A PDF dropped on the Dock icon, or "Open With > Hearken".
    func application(_ app: NSApplication, open urls: [URL]) {
        if let url = urls.first, !AppDelegate.job.running { AppDelegate.job.take(url) }
        window?.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
    func applicationWillTerminate(_ note: Notification) { AppDelegate.job.cancel() }
}

@main
enum HearkenMain {
    static func main() {
        let app = NSApplication.shared
        let delegate = AppDelegate()
        app.delegate = delegate
        app.setActivationPolicy(.regular)
        app.run()
    }
}
