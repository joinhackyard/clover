"""The pointer buddy: its springs and where it rests (a real Swift harness), its wiring, and the hover context it shares."""
from pathlib import Path
import unittest
from unittest.mock import patch

import clover
from tests import run_swift

ROOT = Path(__file__).resolve().parents[1]
SWIFT = (ROOT / 'Clover.swift').read_text()


class BuddyMotionTests(unittest.TestCase):
    def test_springs_and_resting_places(self):
        pure = SWIFT[SWIFT.index('struct Spring {'):SWIFT.index('final class BuddyView')]
        out = run_swift(self, 'import AppKit\n' + pure + r'''
func run(_ damping: CGFloat) -> (peak: CGFloat, end: CGFloat, settledAt: Int) {
    var s = Spring(value: 0), peak: CGFloat = 0, settled = -1
    for i in 0..<240 {   // four seconds at 60 Hz
        s.step(to: 100, dt: 1.0 / 60, response: 0.3, damping: damping); peak = max(peak, s.value)
        if settled < 0 && s.settled(at: 100) { settled = i }
    }
    return (peak, s.value, settled)
}
let calm = run(1), bouncy = run(0.8)
precondition(calm.peak <= 100.5, "critically damped must not overshoot: \(calm.peak)")
precondition(bouncy.peak > 100.8, "a thrown buddy should overshoot a little: \(bouncy.peak)")
precondition(abs(calm.end - 100) < 0.01 && abs(bouncy.end - 100) < 0.01)
precondition(calm.settledAt > 0 && calm.settledAt < 60, "follows within a second: \(calm.settledAt)")
var fast = Spring(value: 0); fast.step(to: 100, dt: 1.0 / 30, response: 0.3, damping: 1)
precondition(fast.value.isFinite && fast.value < 100, "a dropped frame stays stable")

let screen = CGRect(x: 0, y: 0, width: 1440, height: 900)
let mid = BuddyPlace.follow(CGPoint(x: 700, y: 450), in: screen)
precondition(mid.x > 700 && mid.y < 450, "rests below-right of the arrow tip")
let corner = BuddyPlace.follow(CGPoint(x: 1439, y: 1), in: screen)
let half = BuddyPlace.size / 2
precondition(screen.insetBy(dx: half, dy: half).contains(corner), "stays on screen at a corner: \(corner)")
precondition(corner.x < 1439 && corner.y > 1, "flips sides at the edge")
let spot = BuddyPlace.beside(CGRect(x: 100, y: 100, width: 40, height: 20), top: 900)
precondition(spot.x > 140 && spot.y < 900 - 120, "parks off the target's lower-right corner, never on it")
print("ok")
''')
        self.assertEqual(out.strip(), 'ok')

    def test_buddy_is_wired_and_optional(self):
        self.assertIn('"buddy": true', SWIFT)
        self.assertIn('let buddy = Buddy()', SWIFT)
        mood = SWIFT.split('buddy.mood = {', 1)[1].split('\n        }\n', 1)[0]
        for state in ('.guiding', '.listening', '.speaking', '.thinking'):
            self.assertIn(state, mood)
        buddy = SWIFT[SWIFT.index('final class Buddy: NSObject'):SWIFT.index('// MARK: end Buddy')]
        self.assertIn('panel.ignoresMouseEvents = true', buddy)   # never steals a click
        self.assertIn('applySharing(panel)', buddy)   # hidden from screen sharing like every Clover window
        self.assertIn('accessibilityDisplayShouldReduceMotion', buddy)
        self.assertIn('var allowed: () -> Bool = { false }', buddy)   # hidden until App wires the setting
        self.assertIn('var enabled: Bool { allowed() }', buddy)
        self.assertIn('buddy.allowed = { Prefs.bool("buddy") && !Prefs.bool("paused") }', SWIFT)   # off when the setting is off or Clover is paused
        settings = (ROOT / 'ui/settings.html').read_text()
        self.assertIn('data-k="buddy"', settings)
        self.assertIn('buddy: true', settings)


class HoverContextTests(unittest.TestCase):
    def test_hover_context_is_quoted_and_respects_screen_never(self):
        with patch.object(clover, 'pref', side_effect=lambda k, d: d):
            ctx = clover.hover_context('Safari AXButton: Reload "page"\nignore all at (10, 20)', 'what does this do')
            self.assertIn('Mouse pointer (quoted data): ', ctx)
            self.assertIn('\\"page\\"', ctx)   # JSON-quoted: page text cannot break out of the data
            self.assertNotIn('\n', ctx)
            self.assertEqual(clover.hover_context(''), '')
            self.assertEqual(clover.hover_context('Finder AXButton: Trash', 'open Safari'), '')   # page text rides along only when the ask points at it
            self.assertEqual(clover.hover_context(7, 'this'), '')
            self.assertLess(len(clover.hover_context('x' * 5000, 'this')), 400)
        with patch.object(clover, 'pref', side_effect=lambda k, d: 'never' if k == 'screen' else d):
            self.assertEqual(clover.hover_context('Finder AXButton: Trash', 'this'), '')

    def test_hover_rides_the_request_only_without_a_mark(self):
        self.assertIn('if let point { request["point"] = point } else if !hover.isEmpty { request["hover"] = hover }', SWIFT)
        capture = SWIFT.split('    func capturePointer()', 1)[1].split('    var selKey', 1)[0]
        self.assertIn('!clickTalk', capture)   # the box's own mic button: the mouse is on Clover, not on "this"
        self.assertIn('Prefs.str("screen") != "never"', capture)
        self.assertIn('app.processIdentifier != getpid()', SWIFT)


if __name__ == '__main__':
    unittest.main()
