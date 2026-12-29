"""Check ownership and partial failures without changing Kuma."""
from contextlib import nullcontext
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from deploy_whisper_pause import SOURCE, NEW, project


class MonitorPolicy(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.receipt = Path(temp.name) / 'pause.json'
        self.receipt.write_text('{"worker":"test"}')
        self.active = {110, 111}
        self.calls = []
        ns = {'__name__': 'test_manager'}
        code = SOURCE.read_bytes()
        if hashlib.sha256(code).hexdigest() != NEW:
            code = project(code)
        exec(compile(code, SOURCE.name, 'exec'), ns)
        ns.update(RECEIPT=self.receipt, monitor_state=lambda: self.active.copy())
        self.kuma = ns['kuma']
        self.ns = ns
        self.enterContext(patch('maintenance_exclusion.MutationGate.locked', return_value=nullcontext()))
        self.enterContext(patch('monitoring_production.read_protected', return_value={'kuma': {}}))
        self.rpc = self.enterContext(patch('subprocess.run', side_effect=self.apply))

    def apply(self, *args, **kwargs):
        request = json.loads(kwargs['input'])
        ids = request['ids']
        self.calls.append((request['event'], ids))
        if request['event'] == 'pauseMonitor':
            self.active.difference_update(ids)
        else:
            self.active.update(ids)

    def test_pause_and_resume_only_owned(self):
        self.active.remove(111)
        self.kuma(True)
        self.kuma(True)
        self.assertEqual(self.active, set())
        self.kuma(False)
        self.kuma(False)
        self.assertEqual(self.active, {110})
        self.assertEqual(self.calls, [('pauseMonitor', [110]), ('resumeMonitor', [110])])

    def test_partial_pause(self):
        def partial(*args, **kwargs):
            self.active.remove(110)
            raise RuntimeError('interrupted')
        self.rpc.side_effect = partial
        with self.assertRaises(RuntimeError):
            self.kuma(True)
        self.rpc.side_effect = self.apply
        self.kuma(False)
        self.assertEqual(self.active, {110, 111})
        self.assertEqual(self.calls, [('resumeMonitor', [110])])

    def test_failed_restart_is_visible(self):
        self.kuma(True)
        self.ns['worker'] = lambda: {'Id': 'test', 'State': {'OOMKilled': True}}
        with self.assertRaises(RuntimeError):
            self.ns['restore']('test', None)
        self.assertEqual(self.active, {110, 111})
        self.assertTrue(self.receipt.exists())


if __name__ == '__main__':
    unittest.main()
