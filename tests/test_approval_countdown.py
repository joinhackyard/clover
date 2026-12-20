"""The optional countdown on Allow cards: off by default, timing out denies, hovering holds it, early clicks are ignored."""
from pathlib import Path
import sys
import unittest

from tests import test_box_page

ROOT = Path(__file__).resolve().parents[1]
SWIFT = (ROOT / 'Clover.swift').read_text()
PAGE = (ROOT / 'ui/ui.html').read_text()
SETTINGS = (ROOT / 'ui/settings.html').read_text()


class CountdownWiringTests(unittest.TestCase):
    def test_pref_defaults_off_and_reaches_the_card(self):
        self.assertIn('"approvalCountdown": "off"', SWIFT)
        self.assertIn("approvalCountdown: 'off'", SETTINGS)
        self.assertIn('data-k="approvalCountdown"', SETTINGS)
        self.assertIn('App.approvalCountdown(Prefs.str("approvalCountdown"))]', SWIFT)
        clamp = SWIFT.split('static func approvalCountdown(_ choice: String) -> Int {', 1)[1].split('\n', 1)[0]
        self.assertIn('min(10, max(1, $0))', clamp)   # 1 to 10 s; anything else is no countdown

    def test_card_rules(self):
        ask = PAGE[PAGE.index('    ask([q, cmd, retry, details, wait]) {'):PAGE.index('    improve() {')]
        self.assertIn('timed = !retry && wait >= 1 && wait <= 10', ask)   # never on a Retry card
        self.assertIn('performance.now() - shown < 500', ask)
        self.assertIn("post({ allow: false })", ask.split('const tick', 1)[1])   # running out is Don't Allow
        self.assertIn("'mouseenter', () => { held = true", ask)


@unittest.skipUnless(sys.platform == 'darwin', 'macOS WebKit page check')
class CountdownPageTests(unittest.TestCase):
    render = test_box_page.BoxPageTests.render   # the box page in a real WKWebView

    def test_countdown_denies_on_timeout_and_hover_holds_it(self):
        got = self.render(r"""
const sleep = ms => new Promise(r => setTimeout(r, ms));
ui.listen(); ui.words('Send it'); ui.think();
ui.ask(['Send this?', 'echo preview', '', '', 0]);
const off = !document.querySelector('.ok .cd');
ui.ask(['Send this?', 'echo preview', '', '', 1]);
const card = document.querySelector('.ok'), ring = !!card.querySelector('.cd');
card.dispatchEvent(new MouseEvent('mouseenter')); await sleep(1300);
const held = card.isConnected && !card.classList.contains('gone');
card.dispatchEvent(new MouseEvent('mouseleave')); await sleep(2200);
return {off, ring, held, gone: card.classList.contains('gone') || !card.isConnected};
""")
        result = got['result']
        self.assertEqual([result['off'], result['ring'], result['held'], result['gone']], [True, True, True, True])
        self.assertIn({'allow': False}, got['posts'])


if __name__ == '__main__':
    unittest.main()
