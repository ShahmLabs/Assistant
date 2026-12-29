"""Exercise the staged gateway and queue over loopback without starting a model."""
import http.client
from http.server import HTTPServer
import json
import threading
import unittest

from test_native_gateway import NativeResponse
from gateway import Gateway
from native_endpoint import NativeChatEndpoints, NativeEndpoint
from residency_control import MODEL_4B, MODEL_27B, MODEL_QWEN4, MODEL_RP, ResidencyControl
from residency_requests import ResidencyRequests


class CodingModeTests(unittest.TestCase):
    def test_context_change_preserves_qwen4(self):
        selected = []
        def configure(context, *, qwen4=False):
            selected.append((context, qwen4))
            return context

        queue = ResidencyRequests(lambda profile, progress: {'profile': profile}, lambda: True,
                                  configure_context=configure)
        try:
            for action in ('residency-load-qwen4-64k', 'residency-context-128k', 'residency-context-64k'):
                queue.command(action)
                queue.future.result(3)
                self.assertTrue(queue.status()['qwen4'])
            self.assertEqual(selected, [(65536, True), (131072, True), (65536, True)])
        finally:
            queue.close()

    def test_idle_load_and_wrong_model(self):
        for requested, other in ((MODEL_27B, MODEL_QWEN4), (MODEL_QWEN4, MODEL_27B)):
            with self.subTest(requested=requested):
                self.exercise(requested, other)

    def exercise(self, requested, other):
        control = ResidencyControl(b't' * 32)
        runtime = HTTPServer(('127.0.0.1', 0), NativeResponse)
        runtime.requests = []
        endpoint = NativeEndpoint(runtime.server_port, 'e' * 64, 131072)
        active = {'profile': 'normal', 'placements': {'rtx-4b': {'model': MODEL_4B}}}
        selected = []

        def command(action, **fields):
            message = dict(control.challenge(), action=action, **fields)
            return control.execute(message, control.sign(control.key, message))

        def configure(context, *, qwen4=False):
            selected.append(MODEL_QWEN4 if qwen4 else MODEL_27B)
            return context or 131072

        def handoff(profile, progress):
            self.assertEqual(profile, 'large')
            command('handoff_residency', residency_epoch=2, profile='compact')
            command('handoff_residency', residency_epoch=3, profile=profile)
            active.update(profile=profile, placements={'rtx-27b': {'model': selected[-1]}})
            endpoints.endpoints['rtx-27b'] = endpoint
            return active

        queue = ResidencyRequests(handoff, control.permits, configure_context=configure)
        endpoints = NativeChatEndpoints(control, {'rtx-4b': endpoint, 'rtx-4b-small': endpoint},
            large_requested=lambda: active['profile'] == 'large', snapshot=lambda: active,
            requests=queue, large_context=131072)
        gateway = Gateway(control.gate, ('127.0.0.1', 1), native_chat=endpoints, data_key='b' * 64)
        for server in (gateway, runtime):
            threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()

        def chat(model, path='/api/chat'):
            conn = http.client.HTTPConnection(*gateway.server_address, timeout=5)
            try:
                body = dict(model=model, messages=[dict(role='user', content='Hello')], stream=False)
                conn.request('POST', path, json.dumps(body), {'Authorization': 'Bearer ' + 'b' * 64})
                result = conn.getresponse()
                return result.status, json.loads(result.read())
            finally:
                conn.close()

        try:
            command('commit_residency', residency_epoch=1, profile='normal')
            command('open', seconds=8)
            self.assertEqual(chat(requested)[0], 200)
            self.assertEqual(queue.status()['qwen4'], requested == MODEL_QWEN4)
            for model in (other, MODEL_RP):
                for path in ('/api/chat', '/v1/chat/completions', '/api/generate', '/v1/completions'):
                    status, error = chat(model, path)
                    self.assertEqual(status, 409)
                    self.assertEqual(error['code'], 'WRONG_MODEL_LOADED')
                    self.assertIn(requested, error['error'])
                    self.assertIn(model, error['error'])
            self.assertEqual(chat(requested)[0], 200)
            self.assertEqual(chat(MODEL_4B)[0], 200)
            self.assertEqual(len(runtime.requests), 3)
            self.assertEqual(selected, [requested])
            self.assertEqual(queue.status()['state'], 'loaded')
        finally:
            queue.close()
            for server in (gateway, runtime):
                server.shutdown()
                server.server_close()
