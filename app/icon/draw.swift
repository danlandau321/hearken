import Foundation
import CoreGraphics
import ImageIO
import UniformTypeIdentifiers

let S: CGFloat = 1024
let cs = CGColorSpaceCreateDeviceRGB()
let ctx = CGContext(data: nil, width: Int(S), height: Int(S), bitsPerComponent: 8, bytesPerRow: 0,
                    space: cs, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
func rgb(_ hex: UInt32, _ a: CGFloat = 1) -> CGColor {
    CGColor(red: CGFloat((hex >> 16) & 255) / 255, green: CGFloat((hex >> 8) & 255) / 255,
            blue: CGFloat(hex & 255) / 255, alpha: a)
}
func gradient(_ colors: [CGColor], _ stops: [CGFloat]) -> CGGradient {
    CGGradient(colorsSpace: cs, colors: colors as CFArray, locations: stops)!
}

// Background: rounded square, midnight blue to violet.
let tile = CGRect(x: 100, y: 100, width: 824, height: 824)
let tilePath = CGPath(roundedRect: tile, cornerWidth: 186, cornerHeight: 186, transform: nil)
ctx.saveGState()
ctx.setShadow(offset: CGSize(width: 0, height: -12), blur: 28, color: rgb(0x000000, 0.35))
ctx.addPath(tilePath); ctx.setFillColor(rgb(0x141A45)); ctx.fillPath()
ctx.restoreGState()
ctx.saveGState()
ctx.addPath(tilePath); ctx.clip()
ctx.drawLinearGradient(gradient([rgb(0x4A3FC4), rgb(0x232A78), rgb(0x0E1338)], [0, 0.55, 1]),
                       start: CGPoint(x: 250, y: 924), end: CGPoint(x: 780, y: 100), options: [])
// soft glow behind the sound bars
ctx.drawRadialGradient(gradient([rgb(0xFFC860, 0.30), rgb(0xFFC860, 0)], [0, 1]),
                       startCenter: CGPoint(x: 512, y: 640), startRadius: 0,
                       endCenter: CGPoint(x: 512, y: 640), endRadius: 330, options: [])
ctx.restoreGState()

// Sound bars rising out of the book.
let heights: [CGFloat] = [110, 230, 330, 230, 110]
let barW: CGFloat = 58, gap: CGFloat = 36, midY: CGFloat = 668
var x = 512 - (5 * barW + 4 * gap) / 2
for h in heights {
    let r = CGRect(x: x, y: midY - h / 2, width: barW, height: h)
    ctx.saveGState()
    ctx.addPath(CGPath(roundedRect: r, cornerWidth: barW / 2, cornerHeight: barW / 2, transform: nil))
    ctx.clip()
    ctx.drawLinearGradient(gradient([rgb(0xFFE08A), rgb(0xFFA940)], [0, 1]),
                           start: CGPoint(x: 0, y: midY + 165), end: CGPoint(x: 0, y: midY - 165), options: [])
    ctx.restoreGState()
    x += barW + gap
}

// Open book.
func page(_ dir: CGFloat) -> CGPath {
    let p = CGMutablePath()
    func pt(_ dx: CGFloat, _ y: CGFloat) -> CGPoint { CGPoint(x: 512 + dir * dx, y: y) }
    p.move(to: pt(0, 262))
    p.addLine(to: pt(0, 428))
    p.addCurve(to: pt(300, 452), control1: pt(80, 478), control2: pt(205, 482))
    p.addLine(to: pt(300, 292))
    p.addCurve(to: pt(0, 262), control1: pt(205, 320), control2: pt(80, 314))
    p.closeSubpath()
    return p
}
ctx.saveGState()
ctx.setShadow(offset: CGSize(width: 0, height: -14), blur: 30, color: rgb(0x000000, 0.45))
ctx.addPath(page(-1)); ctx.addPath(page(1)); ctx.setFillColor(rgb(0xFFFFFF)); ctx.fillPath()
ctx.restoreGState()
for (dir, top, bottom) in [(CGFloat(-1), UInt32(0xFFFFFF), UInt32(0xE3E6FA)), (CGFloat(1), UInt32(0xF4F5FF), UInt32(0xCFD4F3))] {
    ctx.saveGState()
    ctx.addPath(page(dir)); ctx.clip()
    ctx.drawLinearGradient(gradient([rgb(top), rgb(bottom)], [0, 1]),
                           start: CGPoint(x: 512 + dir * 300, y: 470), end: CGPoint(x: 512, y: 270), options: [])
    ctx.restoreGState()
}

let img = ctx.makeImage()!
let out = URL(fileURLWithPath: CommandLine.arguments[1])
let dest = CGImageDestinationCreateWithURL(out as CFURL, UTType.png.identifier as CFString, 1, nil)!
CGImageDestinationAddImage(dest, img, nil)
CGImageDestinationFinalize(dest)
