"""Esc twice stops everything: the double-press timing (a real Swift harness) and how it is wired."""
from pathlib import Path
import unittest

from tests import run_swift

ROOT = Path(__file__).resolve().parents[1]
SWIFT = (ROOT / 'Clover.swift').read_text()


class EscTwiceTests(unittest.TestCase):
    def test_two_presses_inside_a_second(self):
        pure = SWIFT[SWIFT.index('struct EscTaps {'):SWIFT.index('// The box can take typing')]
        out = run_swift(self, 'import Foundation\n' + pure + r'''
var t = EscTaps()
precondition(!t.press(at: 10), "one press is plain Esc")
precondition(t.press(at: 10.6), "a second press inside a second stops everything")
precondition(!t.press(at: 10.9), "the press after a kill starts a new pair")
precondition(!t.press(at: 12.5), "too slow: a new first press")
precondition(!t.press(at: 12.51), "one press heard twice is still one press")
precondition(t.press(at: 13.4))
var slow = EscTaps(); _ = slow.press(at: 0); precondition(!slow.press(at: 1.2))
print("ok")
''')
        self.assertEqual(out.strip(), 'ok')

    def test_wired_from_any_app_and_through_the_cancel_path(self):
        self.assertIn('if hk.id == 2 { if pressed { app.escPressed() } }', SWIFT)
        app = SWIFT[SWIFT.index('final class App: NSObject'):SWIFT.index('// MARK: - Agent panels')]
        monitor = app.split('The kill switch hears Esc', 1)[1].split('func ', 1)[0]
        self.assertIn('addGlobalMonitorForEvents(matching: .keyDown)', monitor)   # works while Clover is not frontmost
        self.assertIn('addLocalMonitorForEvents(matching: .keyDown)', monitor)
        self.assertIn('!CloverInput.ours(e)', monitor)   # a scripted Esc from hands never trips it
        stop = app.split('    func stopEverything() {', 1)[1].split('\n    }\n', 1)[0]
        for call in ('agentsUI.stopAll()', 'hush()', 'shush()', 'drawing.clear()', 'CloverInput.releaseHeld()'):
            self.assertIn(call, stop)

    def test_clover_marks_every_event_it_posts(self):
        hands = SWIFT[SWIFT.index('enum Hands {'):SWIFT.index('// MARK: - End Hands')]
        for fn in ('static func postKey(', 'static func deliver(', 'static func frontMouse(', 'static func frontWheel('):
            body = hands.split(fn, 1)[1].split('\n    static func ', 1)[0]
            self.assertIn('.eventSourceUserData, value: 0x436C_6F76)', body, fn)
        self.assertIn('static let tag: Int64 = 0x436C_6F76', SWIFT)   # the spelled-out mark is the same value
        lines = hands.splitlines() + SWIFT[SWIFT.index('enum CloverInput {'):SWIFT.index('struct EscTaps {')].splitlines()
        for i, line in enumerate(lines):   # every system-wide post from hands is marked on its line or just before it
            if '.post(tap: .cghidEventTap)' in line:
                self.assertTrue(any('mark(' in l or '0x436C_6F76' in l for l in lines[max(0, i - 2):i + 1]), line.strip())


if __name__ == '__main__':
    unittest.main()
