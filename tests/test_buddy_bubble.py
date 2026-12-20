"""The buddy's speech bubble: typing pace, how long it stays, where it sits (a real Swift harness) and its panel."""
from pathlib import Path
import unittest

from tests import run_swift

ROOT = Path(__file__).resolve().parents[1]
SWIFT = (ROOT / 'Clover.swift').read_text()


class BubbleTests(unittest.TestCase):
    def test_pace_stay_and_placement(self):
        pure = SWIFT[SWIFT.index('enum BubbleText {'):SWIFT.index('final class BubbleView')]
        out = run_swift(self, 'import AppKit\n' + pure + r'''
precondition(abs(BubbleText.typeInterval(10) - 0.022) < 1e-9, "22 ms a letter")
precondition(BubbleText.typeInterval(200) * 200 <= 0.9 + 1e-9, "typing caps at 0.9 s")
precondition(abs(BubbleText.stay("Clicking Send") - 3.08) < 1e-9, "3 s plus 0.04 s a word")
precondition(BubbleText.maxWidth == 240 && BubbleText.lines == 4)
let screen = CGRect(x: 0, y: 0, width: 1440, height: 900), size = CGSize(width: 200, height: 40)
let mid = BubbleText.frame(size, beside: CGRect(x: 600, y: 400, width: 42, height: 42), in: screen)
precondition(mid.minX >= 642 && abs(mid.midY - 421) < 0.01, "right of the buddy, centred on it")
let edge = BubbleText.frame(size, beside: CGRect(x: 1380, y: 400, width: 42, height: 42), in: screen)
precondition(edge.maxX <= 1380, "flips to the left near the right edge")
let low = BubbleText.frame(size, beside: CGRect(x: 600, y: 0, width: 42, height: 42), in: screen)
precondition(screen.contains(low), "stays on screen")
print("ok")
''')
        self.assertEqual(out.strip(), 'ok')

    def test_panel_is_click_through_everywhere_and_out_of_captures(self):
        bubble = SWIFT[SWIFT.index('final class BuddyBubble {'):SWIFT.index('extension Buddy {')]
        self.assertIn('panel.ignoresMouseEvents = true', bubble)
        self.assertIn('.canJoinAllSpaces', bubble)
        self.assertIn('sharingType(hidden: true', bubble)
        app = SWIFT[SWIFT.index('final class App: NSObject'):SWIFT.index('// MARK: - Agent panels')]
        step = app.split('    func handsStep(', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('Hands.stepFile', step)   # the words come from the private file, not the notification
        self.assertIn('buddy.say(words)', step)


if __name__ == '__main__':
    unittest.main()
