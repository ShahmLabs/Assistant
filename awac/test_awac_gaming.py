"""Regression checks for AWAC's standalone 4B gaming profile. Uses no GPU."""
from contextlib import nullcontext
import os
from pathlib import Path
import sys
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, ThreadingMock, patch

root = Path(r'C:\Program Files\AWAC')
sys.path[:0] = [os.environ.get('AWAC_TEST_CODE', str(root / 'state/native-residency/code-direct-27b-v1')), str(root)]
import residency_runtime as runtime
from residency_requests import LargePressureHold, ResidencyRequests
from runner_profile import runner_arguments


class GamingTests(unittest.TestCase):
    def setUp(self):
        self.profile = {'profile': 'normal', 'placements': {'rtx-4b': {'pid': 1}}}
        r = self.r = runtime.NativeResidencyRuntime.__new__(runtime.NativeResidencyRuntime)
        r.journal = Mock()
        r.journal.active.return_value = self.profile
        r.journal.commit.return_value = self.profile
        r.journal.begin_replacement.return_value = 2
        r.control = SimpleNamespace(gate=SimpleNamespace(active=0, cv=threading.Condition()))
        r.endpoints = SimpleNamespace(control=r.control, endpoints={'rtx-4b': SimpleNamespace(context=262144)},
                                      wait_drained=Mock(return_value=True))
        self.runner = Mock()
        self.runner.exited.return_value = False
        self.runner.start.side_effect = lambda name, context: (SimpleNamespace(context=context), {}, None)
        r.runners = {'rtx-4b': self.runner}
        r.settings = {'rtx-4b': {'context': 262144}}
        r.solo_context, r.game_until = 262144, 0
        r.game_override, r.game_lock = None, threading.Lock()
        r.transition_scope = nullcontext
        r.pressure_probe = lambda: (6000, 14000)
        r.verify_release = lambda *args: True
        r.free_vram = lambda: 8192
        r._allowed = lambda: True
        r.renewal = Mock(fault=False)
        r.renewal.client.command.return_value = {'admitting': True}
        r.requests = ResidencyRequests(r._handoff, r._allowed)
        self.addCleanup(r.requests.executor.shutdown)
        self.reclaim = ThreadingMock(timeout=2)
        self.enterContext(patch('residency_requests.request_cache_relief', self.reclaim))

    def sample(self, ram, now, vram=3618, commit=6093):
        q = self.r.requests
        q.state, q.context = 'loaded', 131072
        return q.observe_pressure(ram, vram, commit=commit, large_alive=True, now=now,
                                  resident_vram=20 << 30, reserve=1024, large_busy=True)

    def test_reclaim_once_per_host_pressure_episode(self):
        with patch.object(self.r.requests, '_queue_locked') as queue:
            self.sample(3500, 0, vram=400)
            self.reclaim.assert_not_called()
            self.sample(950, 10)
            self.reclaim.wait_until_called()
            self.sample(480, 20)
            self.sample(2100, 30)
            self.reclaim.assert_called_once_with('27B memory pressure')
            self.reclaim.reset_mock()
            self.sample(460, 40)
            self.reclaim.wait_until_called()
            queue.assert_not_called()
            self.sample(450, 50)
            queue.assert_called_once_with(False, None)

    def test_transient_ram_dip_during_generation(self):
        q = self.r.requests
        with patch.object(q, '_queue_locked') as queue:
            self.sample(486, 0)
            self.sample(3500, 10)
            self.sample(486, 20)
            queue.assert_not_called()
            self.sample(470, 30)
            queue.assert_called_once_with(False, None)
            q.incident = SimpleNamespace(failure={'reason': 'memory_pressure'})
            self.assertIn('system RAM 470 MiB', q.status()['blocker'])

    def test_host_pressure_does_not_reload_on_reclaimed_memory(self):
        q = self.r.requests
        with patch.object(q, '_queue_locked') as queue:
            self.sample(2989, 0, commit=1257)
            queue.assert_called_once_with(False, None)
            q.state = 'unloaded'
            for now in range(10, 121, 10):
                q.observe_pressure(8192, 21000, commit=35000, large_alive=False, now=now,
                                   resident_vram=4 << 30, reserve=1024)
            self.assertFalse(q.pressure_held)
            self.assertEqual(queue.call_count, 1)
            q.request(True)
            queue.assert_called_with(True, None)

    def test_gpu_only_pressure_still_recovers_with_headroom(self):
        q = self.r.requests
        with patch.object(q, '_queue_locked') as queue:
            self.sample(8192, 0, vram=200)
            q.state = 'unloaded'
            for now in range(10, 101, 10):
                q.observe_pressure(8192, 21000, commit=35000, large_alive=False, now=now,
                                   resident_vram=4 << 30, reserve=1024)
            queue.assert_called_with(True, 131072, pressure_retry_vram=20 << 30)

    def test_emergency_still_unloads_immediately(self):
        q = self.r.requests
        for ram, vram, commit in [(200, 3618, 6093), (486, 3618, 1024), (4000, 200, 6093)]:
            q.pressure_held = False
            with patch.object(q, '_queue_locked') as queue:
                self.sample(ram, 0, vram, commit)
                queue.assert_called_once_with(False, None)

    def test_override_is_scoped_and_does_not_trigger_reload(self):
        r = self.r
        with patch.object(runtime, 'game_running', return_value={(12, 'Mycelarium')}) as running:
            self.assertTrue(r._game_blocks_load())
            self.assertTrue(r.command('residency-game-allow')['accepted'])
            self.assertFalse(r._game_blocks_load())
            self.assertEqual(r._solo_target(), 32768)
            r.command('residency-game-protect')
            self.assertTrue(r._game_blocks_load())
            r.command('residency-game-allow')
            running.return_value = {(13, 'Mycelarium')}
            self.assertTrue(r._game_blocks_load())
            running.return_value = {(14, 'Client-Win64-Shipping')}
            with self.assertRaises(RuntimeError):
                r.command('residency-game-allow')
            self.assertTrue(r._game_blocks_load())
            self.runner.stop.assert_not_called()

    def test_round_trip(self):
        r = self.r
        with patch.object(runtime, 'game_running', return_value={(12, 'Mycelarium')}):
            r.control.gate.active = 1
            self.assertIsNone(r.poll())
            r.control.gate.active = 0
            r.poll().result(5)
            self.assertEqual(r.endpoints.endpoints['rtx-4b'].context, 32768)
            self.assertIsNone(r.poll())
        with patch.object(runtime, 'game_running', return_value=False):
            self.assertIsNone(r.poll())
            r.game_until = 0
            r.pressure_probe = lambda: (5500, 1200)
            self.assertIsNone(r.poll())
            r.pressure_probe = lambda: (6000, 14000)
            r.poll().result(5)
            self.assertEqual(r.endpoints.endpoints['rtx-4b'].context, 262144)
            self.assertIsNone(r.poll())
        self.assertEqual(self.runner.stop.call_count, 2)
        self.assertEqual(r.journal.begin_replacement.call_count, 2)
        self.assertEqual(r.renewal.client.commit_residency.call_count, 2)

    def test_exited_worker_is_replaced_without_a_game_change(self):
        self.runner.exited.return_value = True
        with patch.object(runtime, 'game_running', return_value=False):
            pending = self.r.poll()
            self.assertIsNotNone(pending)
            pending.result(5)
        self.runner.start.assert_called_once_with('rtx-4b', context=262144)
        self.r.journal.begin_replacement.assert_called_once()

    def test_request_arriving_before_route_withdrawal_defers_resize(self):
        r = self.r

        def admitted(_):
            r.control.gate.active = 1
            return {'admitting': True}

        r.renewal.client.command.side_effect = admitted
        with patch.object(runtime, 'game_running', return_value={(12, 'Mycelarium')}):
            r.poll().result(5)
        self.runner.stop.assert_not_called()
        self.assertEqual(r.endpoints.endpoints['rtx-4b'].context, 262144)

    def test_profiles_and_unknown_state(self):
        with patch.object(runtime, 'game_running', return_value=None):
            self.assertEqual(self.r._solo_target(), 262144)
        with patch.object(runtime, 'game_running', return_value={(12, 'Mycelarium')}):
            self.r.requests.desired = True
            self.assertIsNone(self.r.poll())
            self.runner.stop.assert_not_called()

    def test_game_blocks_gateway_operator_and_pressure_reload(self):
        q = self.r.requests
        q.configure_context = Mock()
        q.gaming = lambda: True
        for load in (lambda: q.request(True), q.request_rp, lambda: q.command('residency-load-128k')):
            with self.assertRaisesRegex(LargePressureHold, 'Game Mode'):
                load()
        self.assertIsNone(q.request(False))
        q.pressure_held = True
        q.pressure_context = 131072
        q.pressure_vram = 10 << 30
        for now in range(0, 121, 10):
            self.assertIsNone(q.observe_pressure(20000, 21000, commit=20000, large_alive=False,
                                                now=now, resident_vram=2 << 30, reserve=1024))
        self.assertTrue(q.pressure_held)
        self.assertIsNone(q.future)

    def test_unload_starts_small_context_directly(self):
        r = self.r
        r._configure_large_context = Mock()
        r.owner_sid = 'test'
        r.journal.active.return_value = {'profile': 'large'}
        with patch.object(runtime, 'game_running', return_value={(12, 'Mycelarium')}), patch.object(runtime, 'handoff_profile'):
            r._handoff('normal', Mock())
        self.assertEqual(r.settings['rtx-4b']['context'], 32768)

    def test_arguments(self):
        def arguments(context):
            return runner_arguments('rtx-4b', 'D:/test/server.exe', 'D:/test/weights', 'D:/test/projector',
                                    12345, 'D:/test/key', context, 'q8_0', device='CUDA0',
                                    microbatch=512, load_mode='dio', warmup=True)
        for size, cache in [(32768, '256'), (262144, '2048')]:
            args = arguments(size)
            self.assertNotIn('--no-warmup', args)
            self.assertEqual(args[args.index('--cache-ram') + 1], cache)
            self.assertEqual(args[args.index('-c') + 1], str(size))
        with self.assertRaises(ValueError):
            arguments(65536)


if __name__ == '__main__':
    unittest.main()
