"""The buddy flies to what Clover is about to touch: the arc's shape and timing (a real Swift harness) and its wiring."""
from pathlib import Path
import unittest

from tests import run_swift

ROOT = Path(__file__).resolve().parents[1]
SWIFT = (ROOT / 'Clover.swift').read_text()


class FlightPathTests(unittest.TestCase):
    def test_arc_timing_tilt_and_swell(self):
        pure = SWIFT[SWIFT.index('struct BuddyFlight {'):SWIFT.index("// The flight's wake")]
        out = run_swift(self, 'import AppKit\n' + pure + r'''
func near(_ a: CGFloat, _ b: CGFloat, _ e: CGFloat = 0.001) -> Bool { abs(a - b) < e }
precondition(near(BuddyFlight.duration(100), 0.55) && near(BuddyFlight.duration(900), 1) && near(BuddyFlight.duration(5000), 1.2), "clamped 0.55 to 1.2 s")
precondition(near(BuddyFlight.ease(0), 0) && near(BuddyFlight.ease(0.5), 0.5) && near(BuddyFlight.ease(1), 1) && BuddyFlight.ease(0.1) < 0.1, "easeInOutCubic")
let f = BuddyFlight(from: CGPoint(x: 0, y: 0), to: CGPoint(x: 400, y: 0))
precondition(f.point(0) == f.from && near(f.point(1).x, 400) && near(f.point(1).y, 0), "starts and lands exactly")
precondition(near(f.control.y, 88), "lift is 0.22 x distance under 110 pt: \(f.control.y)")
precondition(f.point(0.5).y > 30, "arcs upward mid-flight")
let far = BuddyFlight(from: CGPoint(x: 0, y: 0), to: CGPoint(x: 2000, y: 300))
precondition(near(far.control.y - 150, 110), "lift caps at 110 pt")
precondition(near(f.tilt(0), 0) && near(f.tilt(1), 0), "upright at both ends")
var most: CGFloat = 0
for i in 0...100 { most = max(most, abs(f.tilt(CGFloat(i) / 100))) }
precondition(most <= 40 * .pi / 180 + 0.0001 && most > 20 * .pi / 180, "leans up to 40 degrees: \(most)")
precondition(f.tilt(0.5) < 0, "heading right it leans right (clockwise)")
precondition(BuddyFlight(from: CGPoint(x: 400, y: 0), to: .zero).tilt(0.5) > 0, "heading left it leans left")
precondition(near(f.scale(0), 1) && near(f.scale(1), 1) && f.scale(0.5) > 1.1, "swells a little at the top")
print("ok")
''')
        self.assertEqual(out.strip(), 'ok')


class FlightWiringTests(unittest.TestCase):
    def test_buddy_flies_with_a_trail_and_a_landing_ring(self):
        buddy = SWIFT[SWIFT.index('final class Buddy: NSObject'):SWIFT.index('// MARK: end Buddy')]
        self.assertIn('flight = BuddyFlight(from:', buddy)
        self.assertIn('wakeView.dots.count > 10', buddy)   # about ten fading dots
        self.assertIn('wakeView.ripple = (f.to, 0)', buddy)
        self.assertIn('wake.ignoresMouseEvents = true', buddy)
        self.assertIn('applySharing(wake)', buddy)
        still = buddy.split('} else if still {', 1)[1].split('} else {', 1)[0]
        self.assertIn('flight = nil', still)   # Reduce Motion: a fade, never a flight
        self.assertIn('func aim(at spot: CGPoint, stay: TimeInterval)', buddy)

    def test_hands_announce_main_ask_steps_and_wait_only_for_the_flight(self):
        hands = SWIFT[SWIFT.index('enum Hands {'):SWIFT.index('// MARK: - End Hands')]
        announce = hands.split('    static func announce(', 1)[1].split('\n    }\n', 1)[0]
        for guard in ('env["CLOVER_AGENT"] == nil', 'Prefs.bool("buddy")', '!Prefs.bool("paused")', 'accessibilityDisplayShouldReduceMotion'):
            self.assertIn(guard, announce)
        self.assertIn('BuddyFlight.duration(', announce)   # never waits longer than the flight
        self.assertIn('"clover.hands"', announce)
        self.assertIn('mask(', announce)   # step labels never carry a card or code number
        post = announce.split('var info: [String: Any] =', 1)[1].split('\n', 1)[0]
        self.assertNotIn('label', post)   # distributed notifications are visible to every process: no words on them
        self.assertIn('writeStep(', announce)
        write = hands.split('    static func writeStep(', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('0o600', write)
        cli = hands.split('    static func cli(', 1)[1]
        for verb in ('"Clicking"', '"Typing in"', '"Dragging"', '"Scrolling"', '"Pressing"'):
            self.assertIn(verb, cli)
        app = SWIFT[SWIFT.index('final class App: NSObject'):SWIFT.index('// MARK: - Agent panels')]
        self.assertIn('forName: .init("clover.hands")', app)
        self.assertIn('buddy.aim(at:', app)


if __name__ == '__main__':
    unittest.main()
