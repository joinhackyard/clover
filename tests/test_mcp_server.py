"""MCP server mode: stdio JSON-RPC that lists Clover's tools and runs asks through the normal, gated pipeline."""
import io
import json
import os
import subprocess
import sys
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import clover
from tests import scratch_dir

ROOT = Path(__file__).resolve().parents[1]
REAL_PREF = clover.pref


def frames(*messages):
    return ''.join(json.dumps(m) + '\n' for m in messages)


class McpServerTests(unittest.TestCase):
    def setUp(self):
        self.root = scratch_dir(self)

    def test_subprocess_initialize_and_tools_list(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith('CLOVER_') or k == 'CLOVER_DIR'}
        env['CLOVER_DIR'] = str(self.root)
        request = frames({'jsonrpc': '2.0', 'id': 1, 'method': 'initialize',
                          'params': {'protocolVersion': '2025-06-18', 'capabilities': {}, 'clientInfo': {'name': 'test', 'version': '1'}}},
                         {'jsonrpc': '2.0', 'method': 'notifications/initialized'},
                         {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list'},
                         {'jsonrpc': '2.0', 'id': 3, 'method': 'nope'})
        done = subprocess.run([sys.executable, str(ROOT / 'clover.py'), '--mcp'], input=request, capture_output=True, text=True, timeout=30, env=env)
        replies = [json.loads(line) for line in done.stdout.splitlines()]
        self.assertEqual([r['id'] for r in replies], [1, 2, 3], done.stderr)
        self.assertEqual(replies[0]['result']['protocolVersion'], '2025-06-18')
        self.assertEqual(replies[0]['result']['serverInfo']['name'], 'clover')
        self.assertIn('tools', replies[0]['result']['capabilities'])
        self.assertEqual({t['name'] for t in replies[1]['result']['tools']}, {'clover_ask', 'clover_look', 'clover_stop', 'clover_status'})
        for tool in replies[1]['result']['tools']:
            self.assertEqual(tool['inputSchema']['type'], 'object')
        self.assertEqual(replies[2]['error']['code'], -32601)

    def test_refuses_to_start_inside_an_ask(self):
        env = {**os.environ, 'CLOVER_DIR': str(self.root), 'CLOVER_ASK': str(self.root)}
        done = subprocess.run([sys.executable, str(ROOT / 'clover.py'), '--mcp'], input='', capture_output=True, text=True, timeout=30, env=env)
        self.assertEqual(done.returncode, 2)
        self.assertEqual(done.stdout, '')
        self.assertTrue(clover.recursive_ask(clover.shell_tokens('python3 ' + clover.shlex.quote(clover.ME) + ' --mcp')))

    def serve(self, *messages):
        out = io.StringIO()
        server = clover.McpServer(out)
        threads = []
        real = threading.Thread
        def spawn(*a, **k):
            t = real(*a, **k); threads.append(t); return t
        with patch.object(clover.threading, 'Thread', side_effect=spawn):
            server.serve(frames(*messages).splitlines())
        for t in threads: t.join(5)
        return server, [json.loads(line) for line in out.getvalue().splitlines()]

    def test_ask_runs_a_normal_typed_ask_in_its_own_process(self):
        proc = Mock(returncode=0, pid=4242)
        proc.poll.return_value = 0
        proc.communicate.return_value = ('▸ Opening Safari\n✓ Opened Safari.\n', '')
        with patch.dict(os.environ, {'CLOVER_ASK': '/tmp/x', 'CLOVER_AGENT': 'a', 'CLOVER_LIVE': '1'}), \
             patch.object(clover.subprocess, 'Popen', return_value=proc) as popen:
            _, replies = self.serve({'jsonrpc': '2.0', 'id': 7, 'method': 'tools/call', 'params': {'name': 'clover_ask', 'arguments': {'text': 'open Safari'}}})
        argv, kwargs = popen.call_args
        self.assertEqual(argv[0], [sys.executable, clover.ME, 'open Safari'])   # the same entry as a typed ask: the gate hook applies
        self.assertEqual(kwargs['env']['CLOVER_SOURCE'], 'mcp')
        for key in ('CLOVER_ASK', 'CLOVER_AGENT', 'CLOVER_LIVE'):
            self.assertNotIn(key, kwargs['env'])
        self.assertTrue(kwargs['start_new_session'])
        self.assertEqual(replies, [{'jsonrpc': '2.0', 'id': 7, 'result': {'content': [{'type': 'text', 'text': 'Opened Safari.'}], 'isError': False}}])

    def test_ask_never_passes_a_flag_and_reports_a_denial(self):
        with patch.object(clover.subprocess, 'Popen') as popen:
            _, replies = self.serve({'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': 'clover_ask', 'arguments': {'text': '--gate'}}})
        popen.assert_not_called()
        self.assertTrue(replies[0]['result']['isError'])
        proc = Mock(returncode=0, pid=1); proc.poll.return_value = 0
        proc.communicate.return_value = ('! The user said no. Do not try another way; say it was not done.\n', '')
        with patch.object(clover.subprocess, 'Popen', return_value=proc):
            _, replies = self.serve({'jsonrpc': '2.0', 'id': 2, 'method': 'tools/call', 'params': {'name': 'clover_ask', 'arguments': {'text': 'delete my notes'}}})
        self.assertTrue(replies[0]['result']['isError'])
        self.assertIn('The user said no.', replies[0]['result']['content'][0]['text'])

    def test_look_stop_and_status(self):
        dialogs = []
        osa, running = self.fake_mac(dialogs)
        with patch.object(clover, 'window_text', return_value='App: Notes\nShopping list') as read, osa, running:
            _, replies = self.serve({'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': 'clover_look', 'arguments': {'app': 'Notes'}}},
                                    {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/call', 'params': {'name': 'clover_stop', 'arguments': {}}},
                                    {'jsonrpc': '2.0', 'id': 3, 'method': 'tools/call', 'params': {'name': 'clover_status', 'arguments': {}}},
                                    {'jsonrpc': '2.0', 'id': 4, 'method': 'ping'})
        read.assert_called_once_with('Notes')
        by_id = {r['id']: r for r in replies}
        self.assertIn('Shopping list', by_id[1]['result']['content'][0]['text'])
        self.assertEqual(by_id[2]['result']['content'][0]['text'], 'Nothing is running.')
        self.assertFalse(json.loads(by_id[3]['result']['content'][0]['text'])['busy'])
        self.assertEqual(by_id[4]['result'], {})

    APPS = {'Notes': 'com.apple.Notes', 'Safari': 'com.apple.Safari', '1Password 8': 'com.1password.1password', 'Bitwarden': 'com.bitwarden.desktop',
            'Keychain Access': 'com.apple.keychainaccess', 'Passwords': 'com.apple.Passwords', 'Messages': 'com.apple.MobileSMS',
            'Mail': 'com.apple.mail', 'System Settings': 'com.apple.systempreferences', 'My Vault': 'com.agilebits.onepassword7'}

    def fake_mac(self, dialogs, answer='button returned:Allow, gave up:false'):
        names = {'notes': 'Notes', 'safari': 'Safari', '1password': '1Password 8', 'bitwarden': 'Bitwarden', 'keychain access': 'Keychain Access',
                 'passwords': 'Passwords', 'messages': 'Messages', 'mail': 'Mail', 'system settings': 'System Settings', 'my vault': 'My Vault'}
        def osa(script, *args, **k):
            if 'bundle identifier' in script: return self.APPS.get(args[0], '')
            dialogs.append(script); return answer
        return patch.object(clover, 'osa', side_effect=osa), patch.object(clover, 'running_app', side_effect=lambda n: names.get(n.casefold(), ''))

    def test_look_needs_the_users_allow_once_per_app_and_never_reads_private_apps(self):
        server = clover.McpServer(io.StringIO())
        server.handle({'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'clientInfo': {'name': 'Editor "X"'}}})
        dialogs = []
        osa, running = self.fake_mac(dialogs)
        with patch.dict(os.environ, {'CLOVER_FRONT': 'Notes'}), osa, running, patch.object(clover, 'window_text', return_value='Shopping list') as read:
            self.assertEqual(server.look(''), ('Shopping list', False))   # the front window by default
            self.assertEqual(server.look('notes'), ('Shopping list', False))   # resolved to the running app: same bundle, no second card
            self.assertEqual(len(dialogs), 1)
            self.assertIn('Notes (com.apple.Notes)', dialogs[0]); self.assertIn("Editor 'X'", dialogs[0]); self.assertIn('not verified', dialogs[0])
            for app in ('1Password', 'Keychain Access', 'Passwords', 'Messages', 'Mail', 'System Settings', 'Bitwarden', 'My Vault'):
                text, failed = server.look(app)
                self.assertTrue(failed, app); self.assertIn('never shares', text)   # by bundle id: a renamed vault app too
            self.assertEqual(len(dialogs), 1)
            with patch.dict(os.environ, {'CLOVER_FRONT': 'Messages'}):
                self.assertTrue(server.look('')[1])
            text, failed = server.look('Nonexistent')
            self.assertTrue(failed); self.assertIn('not running', text)
        read.assert_called_with('Notes')   # the resolved name, never the client's text
        self.assertEqual(read.call_count, 2)
        for answer in ('', 'button returned:Allow, gave up:true'):   # Don't Allow, or no answer
            dialogs = []
            osa, running = self.fake_mac(dialogs, answer)
            with osa, running, patch.object(clover, 'window_text') as read:
                self.assertTrue(server.look('Safari')[1])
            read.assert_not_called(); self.assertEqual(len(dialogs), 1)

    def test_no_remembered_approval_or_setup_shortcut_for_connected_app_asks(self):
        with patch.dict(os.environ, {'CLOVER_SOURCE': 'mcp', 'CLOVER_ASK': str(self.root), 'CLOVER_AGENT': 'a' * 32}), patch.object(clover, 'pref', REAL_PREF), \
             patch.object(clover, 'PREFS', str(self.root / 'settings.json')), patch.object(clover, 'agent_gate_dir', return_value=str(self.root)):
            (self.root / 'settings.json').write_text(json.dumps({'fixSetup': True, 'pageJS': True, 'agentUserTools': True}))
            (self.root / 'allow-task').write_text(json.dumps(['hands click', 'web click']))
            self.assertFalse(clover.task_allowed('hands click'))
            clover.allow_for_task('hands type')
            self.assertEqual(json.loads((self.root / 'allow-task').read_text()), ['hands click', 'web click'])
            for key in ('fixSetup', 'pageJS', 'agentUserTools'):
                self.assertFalse(clover.pref(key, True), key)
            cards = []
            with patch.object(clover, 'ask_user', side_effect=lambda card, secs: cards.append(card) or 'y'), patch.object(clover, 'osa', return_value='on'):
                clover.allow_page_js('Google Chrome', ask=True)
            self.assertEqual([c.get('need') for c in cards], ['page-js'])   # asked, and the answer is not saved as a setting

    def test_an_mcp_ask_is_never_the_users_own_words(self):
        with patch.dict(os.environ, {'CLOVER_SOURCE': 'mcp', 'CLOVER_ASK': str(self.root)}), patch.object(clover, 'pref', REAL_PREF), \
             patch.object(clover, 'PREFS', str(self.root / 'settings.json')):
            (self.root / 'settings.json').write_text(json.dumps({'permissionMode': 'bypass', 'safe': False, 'learn': True, 'instant': True}))
            self.assertEqual(clover.permission_mode(), 'ask')
            self.assertTrue(clover.pref('safe', False)); self.assertFalse(clover.pref('learn', True)); self.assertFalse(clover.pref('instant', True))
            self.assertFalse(clover.auto_allows('open the page'))
            clover.save_request(str(self.root), 'type my password into Password')
            self.assertFalse(os.path.exists(clover.request_file(str(self.root))))
            self.assertFalse(clover._request_contains('my password'))
            with patch.object(clover, 'read_rows', return_value=[{'t': clover.time.time(), 'q': 'my secret plan', 'a': 'ok'}]):
                self.assertEqual(clover.recent(), [])
            with patch.object(clover, 'RECENT', str(self.root / 'recent.jsonl')):
                clover.remember_turn('from another app', 'done')
                self.assertFalse((self.root / 'recent.jsonl').exists())
        (self.root / 'settings.json').write_text(json.dumps({'permissionMode': 'bypass'}))
        with patch.object(clover, 'PREFS', str(self.root / 'settings.json')), patch.object(clover, 'pref', REAL_PREF), patch.dict(os.environ, {}, clear=False):
            os.environ.pop('CLOVER_SOURCE', None)
            self.assertEqual(clover.permission_mode(), 'bypass')   # the user's own asks keep their settings

    def test_stop_ends_the_running_ask_group(self):
        server = clover.McpServer(io.StringIO())
        server.ask = Mock(pid=999)
        server.ask.poll.return_value = None
        with patch.object(clover.os, 'killpg') as kill:
            self.assertEqual(server.stop(), 'Stopped.')
        kill.assert_called_once_with(999, clover.signal.SIGTERM)

    def test_bad_json_is_a_parse_error(self):
        out = io.StringIO()
        clover.McpServer(out).serve(['{not json'])
        self.assertEqual(json.loads(out.getvalue())['error']['code'], -32700)


if __name__ == '__main__':
    unittest.main()
