import SwiftUI
import UIKit

/// Covers the window itself so the snapshot also hides any presented sheet.
struct SnapshotPrivacyCover: UIViewRepresentable {
    @Environment(\.scenePhase) private var phase

    func makeUIView(context: Context) -> Anchor { Anchor() }

    func updateUIView(_ view: Anchor, context: Context) {
        view.update(for: phase)
    }

    final class Anchor: UIView {
        private var phase: ScenePhase = .inactive
        private let cover: UILabel = {
            let label = UILabel()
            label.text = "Every Heir"
            label.textAlignment = .center
            label.font = .preferredFont(forTextStyle: .title1)
            label.adjustsFontForContentSizeCategory = true
            label.textColor = UIColor(Palette.ink)
            label.backgroundColor = UIColor(Palette.paper)
            label.isOpaque = true
            label.accessibilityViewIsModal = true
            label.autoresizingMask = [.flexibleWidth, .flexibleHeight]
            return label
        }()

        override func didMoveToWindow() {
            super.didMoveToWindow()
            let notifications = NotificationCenter.default
            notifications.removeObserver(self)
            cover.removeFromSuperview()
            if let scene = window?.windowScene {
                // Cover the window before UIKit takes the snapshot, even if SwiftUI redraws later.
                notifications.addObserver(self, selector: #selector(willDeactivate), name: UIScene.willDeactivateNotification, object: scene)
                notifications.addObserver(self, selector: #selector(didActivate), name: UIScene.didActivateNotification, object: scene)
                phase = scene.activationState == .foregroundActive ? .active : .inactive
            }
            update(for: phase)
        }

        func update(for phase: ScenePhase) {
            self.phase = phase
            guard phase != .active, let window else {
                cover.removeFromSuperview()
                return
            }
            cover.frame = window.bounds
            if cover.superview === window {
                window.bringSubviewToFront(cover)
            } else {
                window.addSubview(cover)
            }
        }

        @objc private func willDeactivate() { update(for: .inactive) }
        @objc private func didActivate() { update(for: .active) }
    }
}
