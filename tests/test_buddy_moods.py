"""Buddy outcome moods: done, error and waiting badges, the shake and breathing rules, and where they are wired."""
from pathlib import Path
import unittest

from tests import run_swift

ROOT = Path(__file__).resolve().parents[1]
SWIFT = (ROOT / 'Clover.swift').read_text()


class OutcomeMoodTests(unittest.TestCase):
    def test_badges_shake_and_breathing(self):
        pure = SWIFT[SWIFT.index('enum BuddyMood: Equatable'):SWIFT.index('enum BuddyPlace {')]
        out = run_swift(self, 'import AppKit\n' + pure + r'''
precondition(BuddyOutcome.badge(.done)!.g > 0.6 && BuddyOutcome.badge(.error)!.r > 0.8 && BuddyOutcome.badge(.waiting)!.r > 0.9)
precondition(BuddyOutcome.badge(.idle) == nil && BuddyOutcome.badge(.thinking) == nil)
precondition(BuddyOutcome.shake(0) == 0 && BuddyOutcome.shake(0.5) == 0 && abs(BuddyOutcome.shake(0.05)) > 1, "a brief shake that dies away")
precondition(BuddyOutcome.lasts == 4)
precondition(!BuddyOutcome.breathes(.idle, stillFor: 1, reduceMotion: false) && BuddyOutcome.breathes(.idle, stillFor: 2.5, reduceMotion: false))
precondition(!BuddyOutcome.breathes(.idle, stillFor: 9, reduceMotion: true) && !BuddyOutcome.breathes(.thinking, stillFor: 9, reduceMotion: false))
print("ok")
''')
        self.assertEqual(out.strip(), 'ok')

    def test_moods_are_wired_to_outcomes_and_approvals(self):
        mood = SWIFT.split('buddy.mood = {', 1)[1].split('\n        }\n', 1)[0]
        self.assertIn('if busy && !askFile.isEmpty { return (.waiting, nil) }', mood)
        self.assertLess(mood.index('.waiting'), mood.index('.thinking'))
        spawn = SWIFT.split('func spawn()', 1)[1].split('func unwarm()', 1)[0]
        self.assertIn('self.buddy.flash(.done)', spawn)
        self.assertIn('self.buddy.flash(.error)', spawn)
        buddy = SWIFT[SWIFT.index('final class Buddy: NSObject'):SWIFT.index('// MARK: end Buddy')]
        self.assertIn('BuddyOutcome.lasts', buddy)   # outcomes return to idle by themselves
        self.assertIn('view.breathe(BuddyOutcome.breathes(', buddy)


if __name__ == '__main__':
    unittest.main()
