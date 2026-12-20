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
        with patch.object(clover, 'window_text', return_value='App: Notes\nShopping list') as read:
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
