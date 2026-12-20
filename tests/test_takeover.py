"""User takeover: while hands act for an ask, the user's own input stops it. Move detection (a real Swift harness) and wiring."""
from pathlib import Path
import unittest

from tests import run_swift

ROOT = Path(__file__).resolve().parents[1]
SWIFT = (ROOT / 'Clover.swift').read_text()


class TakeoverTests(unittest.TestCase):
    def test_substantial_moves_only(self):
        pure = SWIFT[SWIFT.index('struct TakeoverMoves {'):SWIFT.index('// Esc twice within a second')]
        out = run_swift(self, 'import Foundation\nimport CoreGraphics\n' + pure + r'''
var m = TakeoverMoves()
precondition(!m.move(dx: 30, dy: 0, at: 1) && !m.move(dx: 30, dy: 0, at: 1.05), "two moves are not enough")
precondition(m.move(dx: 30, dy: 0, at: 1.1), "three quick moves travelling 90 pt")
var small = TakeoverMoves()
for i in 0..<10 { precondition(!small.move(dx: 2, dy: 1, at: 2 + Double(i) * 0.02), "a nudge is not a takeover") }
var slow = TakeoverMoves()
precondition(!slow.move(dx: 40, dy: 0, at: 0) && !slow.move(dx: 40, dy: 0, at: 0.3) && !slow.move(dx: 40, dy: 0, at: 0.6), "spread over more than a quarter second")
print("ok")
''')
        self.assertEqual(out.strip(), 'ok')

    def test_wired_only_while_hands_act_and_ignores_clovers_events(self):
        app = SWIFT[SWIFT.index('final class App: NSObject'):SWIFT.index('// MARK: - Agent panels')]
        user = app.split('    func userInput(', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('guard busy, Date() < handsUntil, !CloverInput.ours(e)', user)
        self.assertIn('e.keyCode != 53', user)
        take = app.split('    func takeover() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('hush()', take)
        self.assertIn('you took over', take)
        self.assertIn('.scrollWheel, .mouseMoved', app)
        hands = SWIFT[SWIFT.index('enum Hands {'):SWIFT.index('// MARK: - End Hands')]
        self.assertIn('{"phase":"end"}', hands.split('    static func cli(', 1)[1].split('do {', 1)[0])


if __name__ == '__main__':
    unittest.main()
