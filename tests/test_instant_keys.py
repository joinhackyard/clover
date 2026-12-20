"""Instant keys and scrolls: no AI, the right native action, compound asks fall through."""
import json
import os
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import clover
from tests import scratch_dir


class InstantKeysTests(unittest.TestCase):
    def setUp(self):
        self.root = scratch_dir(self)
        p = patch.dict(os.environ, {'CLOVER_FRONT': 'TextEdit'}); p.start(); self.addCleanup(p.stop)

    def command(self, said):
        return clover.hands_command(clover.plain(said))

    def test_scroll_counts_are_notches_and_capped(self):
        self.assertEqual(self.command('scroll down 5'), (['scroll', 'down', '0.75'], None))
        self.assertEqual(self.command('Hey Clover, please scroll up five times'), (['scroll', 'up', '0.75'], None))
        self.assertEqual(self.command('scroll down 99'), (['scroll', 'down', '4.5'], None))   # 30 notches at most
        self.assertEqual(self.command('scroll down'), (['scroll', 'down'], None))   # unchanged: one page
        self.assertIsNone(self.command('scroll down 0'))

    def test_pages_are_capped_at_ten(self):
        self.assertEqual(self.command('page down 3'), (['scroll', 'down', '3'], None))
        self.assertEqual(self.command('page up forty'), None)   # not a number Clover knows: the AI decides
        self.assertEqual(self.command('page up 40'), (['scroll', 'up', '10'], None))

    def test_keys_that_work_anywhere(self):
        for said, key in [('next tab', 'ctrl+tab'), ('previous tab', 'ctrl+shift+tab'), ('zoom in', 'cmd+='), ('zoom out', 'cmd+-'),
                          ('reset zoom', 'cmd+0'), ('undo', 'cmd+z'), ('redo', 'cmd+shift+z')]:
            self.assertEqual(self.command(said), (['press', key], None), said)
            self.assertTrue(clover.hands_valid(['press', key]))

    def test_browser_keys_only_in_a_browser(self):
        for said in ('find', 'go forward', 'reload', 'new tab'):
            self.assertIsNone(self.command(said), said)
        with patch.dict(os.environ, {'CLOVER_FRONT': 'Google Chrome'}):
            for said, key in [('find', 'cmd+f'), ('go forward', 'cmd+]'), ('reload', 'cmd+r'), ('refresh the page', 'cmd+r'), ('new tab', 'cmd+t')]:
                self.assertEqual(self.command(said), (['press', key], None), said)

    def test_compound_asks_fall_through_to_the_ai(self):
        for said in ('scroll down and reload', 'zoom in then undo', 'scroll down after that undo', 'undo with care',
                     'scroll down, then up', 'zoom in. undo', 'scroll down; page up'):
            self.assertTrue(clover.compound_utterance(said), said)
            self.assertIsNone(self.command(said), said)
        self.assertFalse(clover.compound_utterance('Hey Clover, please scroll down.'))
        with patch.object(clover, 'fast_hands') as quick, patch.object(clover, 'skills', return_value={}), patch.object(clover, 'move_target', return_value=None):
            clover.fast('scroll down, then reload')
        quick.assert_not_called()

    def test_again_and_a_little_more_repeat_the_last_scroll_for_15_seconds(self):
        self.assertIsNone(self.command('again'))   # nothing to repeat: the AI hears it
        with patch.object(clover, 'hands_map', return_value={'nodes': []}), patch.object(clover, 'hands', return_value=('Scrolled down', True)) as act:
            self.assertEqual(clover.fast_hands('page down 2'), 'Scrolled down')
            act.assert_called_once_with('scroll', 'down', '2')
            self.assertEqual(self.command('again'), (['scroll', 'down', '2'], None))
            self.assertEqual(self.command('a little more'), (['scroll', 'down', '1.0'], None))
        row = json.loads((self.root / 'last_scroll.json').read_text())
        row['at'] = time.time() - 16
        (self.root / 'last_scroll.json').write_text(json.dumps(row))
        self.assertIsNone(self.command('again'))

    def test_keys_run_through_the_native_helper_without_a_model(self):
        with patch.object(clover, 'hands_map', return_value={'nodes': []}), patch.object(clover, 'hands', return_value=('Pressed "cmd+=" in TextEdit', True)) as act:
            self.assertIn('Pressed', clover.fast('zoom in'))
        act.assert_called_once_with('press', 'cmd+=')


if __name__ == '__main__':
    unittest.main()
