"""Transcript hygiene: noise tags never reach the AI, and a lone "stop" cancels without an ask."""
import io
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import clover
from tests import scratch_dir


class TranscriptHygieneTests(unittest.TestCase):
    def setUp(self):
        self.root = scratch_dir(self)

    def test_noise_tags_are_removed(self):
        self.assertEqual(clover.clean_transcript('[BLANK_AUDIO] open Safari (coughs)'), 'open Safari')
        self.assertEqual(clover.clean_transcript('[music] ♪ what time is it [ Music ]'), 'what time is it')
        self.assertEqual(clover.clean_transcript('(clears throat) email Sam (laughs)'), 'email Sam')
        self.assertEqual(clover.clean_transcript('*sighs* fine'), 'fine')
        for noise in ('[BLANK_AUDIO]', '(coughs)', '[music]', ' ♪♪ ', '[inaudible] [silence]', '', None):
            self.assertEqual(clover.clean_transcript(noise), '', noise)

    def test_real_brackets_and_words_stay(self):
        for text in ('rename it to [draft] notes', 'add (milk) to my list', 'play some music', 'what is the sound of silence'):
            self.assertEqual(clover.clean_transcript(text), text)

    def test_stop_words_in_three_languages(self):
        for said in ('stop', 'Stop.', 'cancel', 'Never mind', 'forget it', 'Hey Clover, never mind!',
                     'para', '¡Detente!', 'olvídalo', 'cancelar', 'arrête', 'laisse tomber', 'Annuler.', '[BLANK_AUDIO] stop'):
            self.assertTrue(clover.stop_said(said), said)
        for said in ('stop the music', 'cancel my 3pm meeting', 'para mañana', 'forget it ever happened', 'stopwatch'):
            self.assertFalse(clover.stop_said(said), said)

    def main_ask(self, words):
        out, started = io.StringIO(), []
        with patch('sys.argv', ['clover.py', '--wait']), patch('sys.stdin', io.StringIO('TextEdit\t' + words + '\n')), \
             patch.dict(os.environ, {'CLOVER_UI': '1'}), patch.object(clover, 'licensed', return_value=True), \
             patch.object(clover, 'ping'), patch.object(clover, 'wait_commit', return_value=True), \
             patch.object(clover, 'start_ai', return_value=None), \
             patch.object(clover, 'run', side_effect=AssertionError('no AI ask')), \
             patch.object(clover, 'window_summary', return_value={}), patch.object(clover, 'screens', return_value=[]), \
             patch.object(clover, 'selection_context', return_value=''), patch('sys.stdout', out):
            clover.main()
        return out.getvalue()

    def test_a_lone_stop_cancels_without_an_ai_ask(self):
        self.assertIn('Okay, cancelled.', self.main_ask('olvídalo'))
        self.assertIn('Okay, cancelled.', self.main_ask('never mind'))

    def test_noise_only_ends_quietly(self):
        self.assertEqual(self.main_ask('[BLANK_AUDIO] (coughs)').strip(), '')


if __name__ == '__main__':
    unittest.main()
