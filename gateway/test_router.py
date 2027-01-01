"""Policy checks using recorded AWAC response shapes without loading weights."""
import asyncio
import sqlite3
import unittest
from unittest.mock import AsyncMock, Mock, patch

import httpx

import router


class GamePriorityTests(unittest.TestCase):
    def test_restore_owned_priorities_after_restart_and_ignore_reused_pid(self):
        import tempfile
        from pathlib import Path
        import game_priority as gp
        levels = {1: 5, 2: 3, 3: 5, 4: 5, 5: 5, 6: 5}
        births = {pid: str(pid) for pid in levels}

        def priority(handle, value=None):
            if value is not None:
                levels[handle] = value
            return levels[handle]

        def times(handle):
            return {'CreationTime': Mock(isoformat=lambda: births[handle])}

        rows = [(1, 1, 'Opera.exe', None), (1, 2, 'ChatGPT.exe', None),
                (1, 3, 'opencode-cli.exe', None), (2, 4, 'Opera.exe', None),
                (1, 5, 'llama-server.exe', None)]
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(gp.win32ts, 'ProcessIdToSessionId', return_value=1), \
                patch.object(gp.win32gui, 'GetForegroundWindow', return_value=1), \
                patch.object(gp.win32process, 'GetWindowThreadProcessId', return_value=(1, 42)) as focus, \
                patch.object(gp.win32api, 'OpenProcess', side_effect=lambda _, __, pid: pid), \
                patch.object(gp.win32process, 'GetProcessTimes', side_effect=times), \
                patch.object(gp, 'memory_priority', side_effect=priority):
            policy = gp.GamePriority(Path(folder))
            self.assertEqual(policy.games([(1, 42, 'Client-Win64-Shipping.exe', None),
                                           (2, 7, 'Client-Win64-Shipping.exe', None)]), {42})
            policy.update(rows, {42})
            self.assertEqual(levels, {1: 3, 2: 3, 3: 3, 4: 5, 5: 5, 6: 5})
            focus.return_value = (1, 7)
            policy.update(rows, {42})
            self.assertEqual((levels[1], levels[2], levels[3]), (5, 3, 5))
            focus.return_value = (1, 42)
            policy.update(rows, {42})
            rows.append((1, 6, 'ChatGPT.exe', None))
            policy.update(rows, {42})
            self.assertEqual(levels[6], 3)
            births[1] = 'replacement'
            levels[3] = 2
            gp.GamePriority(Path(folder)).update(rows, set())
            self.assertEqual(levels, {1: 3, 2: 3, 3: 2, 4: 5, 5: 5, 6: 5})
            self.assertFalse(policy.path.exists())


class SubtitleTests(unittest.TestCase):
    def test_resume_only_the_sweep_stopped_for_awac(self):
        import tempfile
        from pathlib import Path
        task = dict(Key='WhisperSubsGenerator', Id='subs', State='Idle')
        with tempfile.TemporaryDirectory() as folder, patch.object(router, 'ROOT', Path(folder)), \
                patch.object(router.accounts, 'http'), patch.object(router.accounts, 'authenticated_request') as request:
            (Path(folder) / 'state').mkdir()
            request.return_value.raise_for_status.return_value.json.return_value = [
                dict(Key='Other', Id='other', State='Running'), task]
            router.sync_subtitles(True)
            router.sync_subtitles(False)
            task['State'] = 'Running'
            router.sync_subtitles(True)
            task['State'] = 'Idle'
            router.sync_subtitles(True)
            router.sync_subtitles(False)
            router.sync_subtitles(False)
            writes = [c.args[2:4] for c in request.call_args_list if c.args[2] != 'GET']
            self.assertEqual(writes, [('DELETE', 'ScheduledTasks/Running/subs'), ('POST', 'ScheduledTasks/Running/subs')])


class GameWatcherTests(unittest.IsolatedAsyncioTestCase):
    async def test_router_only_monitors_its_local_workloads(self):
        before = asyncio.all_tasks()
        ready = asyncio.Event()
        with patch.object(router, 'watch_game', ready.wait), patch.object(router, 'watch_whisper', ready.wait):
            async with router.lifespan(None):
                started = asyncio.all_tasks() - before
                self.assertEqual(len(started), 2)
            self.assertTrue(all(task.cancelled() for task in started))

    async def test_large_profile_holds_subtitles_until_worker_recovery(self):
        large = dict(state='loaded', profile='large')
        normal = dict(state='unloaded', profile='normal')
        with patch.object(router, 'awac_residency_progress', side_effect=[large, large, normal, normal]), \
                patch.object(router, 'WHISPER_PAUSE') as receipt, patch.object(router, 'run_game_task') as run, \
                patch.object(router, 'sync_subtitles') as sync, \
                patch.object(asyncio, 'sleep', side_effect=[None, None, None, asyncio.CancelledError]):
            receipt.exists.side_effect = [False, True, True, False]
            with self.assertRaises(asyncio.CancelledError):
                await router.watch_whisper()
            self.assertEqual(run.call_count, 2)
            self.assertEqual([c.args[0] for c in sync.call_args_list], [True, True, True, False])

    async def test_gpu_recovery_survives_subtitle_outage(self):
        profiles = [
            dict(state='loading', profile='normal', target='large'),
            dict(state='recovering', profile='normal', target='large'),
            dict(state='unloaded', profile='normal', pressure_hold=True, context=131072),
            dict(state='loaded', profile='large'),
            dict(state='unloaded', profile='normal'),
            dict(state='loading', profile='normal', target='rp'),
        ]
        reported = []

        def unavailable(paused):
            reported.append(router.large_model)
            raise TimeoutError

        with patch.object(router, 'awac_residency_progress', side_effect=profiles), \
                patch.object(router, 'game_mode', False), patch.object(router, 'log'), \
                patch.object(router, 'large_model', None), patch.object(router, 'last_model_probe', 0), \
                patch.object(router, 'WHISPER_PAUSE') as receipt, patch.object(router, 'run_game_task') as run, \
                patch.object(router, 'sync_subtitles', side_effect=unavailable) as sync, \
                patch.object(asyncio, 'sleep', side_effect=[None] * 5 + [asyncio.CancelledError]):
            receipt.exists.side_effect = [False, True, True, True, True, False]
            with self.assertRaises(asyncio.CancelledError):
                await router.watch_whisper()
            self.assertEqual(run.call_count, 2)
            self.assertEqual([c.args[0] for c in sync.call_args_list], [True] * 5 + [False])
            self.assertEqual(reported, [True] * 4 + [False, False])

    async def test_missing_pause_receipt_retries_with_backoff(self):
        profile = dict(state='loaded', profile='large')
        with patch.object(router, 'awac_residency_progress', return_value=profile), \
                patch.object(router, 'WHISPER_PAUSE') as receipt, patch.object(router, 'run_game_task') as run, \
                patch.object(router, 'sync_subtitles'), patch.object(router, 'time') as clock, \
                patch.object(asyncio, 'sleep', side_effect=[None, None, asyncio.CancelledError]):
            clock.monotonic.side_effect = [0, 0, 10, 10, 100, 100, 100]
            receipt.exists.return_value = False
            with self.assertRaises(asyncio.CancelledError):
                await router.watch_whisper()
            self.assertEqual(run.call_count, 2)

    async def test_restore_read_failure_does_not_kill_watcher(self):
        import win32ts
        for failure, expected in [(PermissionError(), 'residency-load-qwen4'), (UnicodeError(), None)]:
            with (
                self.subTest(failure=failure),
                patch.object(router, 'ROOT') as root,
                patch.object(router, 'WHISPER_PAUSE') as pause,
                patch.object(router, 'GamePriority') as policy,
                patch.object(router, 'game_mode', False),
                patch.object(router, 'gaming_step', return_value=expected or 'normal') as step,
                patch.object(win32ts, 'WTSEnumerateProcesses', return_value=[]),
                patch.object(asyncio, 'sleep', side_effect=[None, asyncio.CancelledError]),
            ):
                (root / 'state' / 'gaming-restore.txt').read_text.side_effect = [failure, expected]
                policy.return_value.games.return_value = {42}
                pause.exists.return_value = True
                with self.assertRaises(asyncio.CancelledError):
                    await router.watch_game()
                self.assertEqual(policy.return_value.update.call_count, 2)
                step.assert_called_once_with(True, expected)

    async def test_launch_pause_then_exit_restore(self):
        import win32ts
        game = [(1, 42, 'Client-Win64-Shipping.exe', None)]
        with patch.object(router, 'ROOT') as root, patch.object(router, 'WHISPER_PAUSE') as pause, \
                patch.object(router, 'GamePriority') as policy, \
                patch.object(router, 'game_mode', False), \
                patch.object(router, 'gaming_step', return_value='normal') as step, \
                patch.object(router, 'awac_residency_progress', return_value={'state': 'unloaded'}), \
                patch.object(router, 'run_game_task') as task, \
                patch.object(win32ts, 'WTSEnumerateProcesses', side_effect=[game, game, []]), \
                patch.object(asyncio, 'sleep', side_effect=[None, None, asyncio.CancelledError]):
            (root / 'state' / 'gaming-restore.txt').read_text.side_effect = FileNotFoundError
            policy.return_value.games.side_effect = [{42}, {42}, set()]
            pause.exists.side_effect = [False, True, True]
            with self.assertRaises(asyncio.CancelledError):
                await router.watch_game()
            self.assertEqual([c.args[1] for c in policy.return_value.update.call_args_list],
                             [{42}, {42}, set()])
            self.assertEqual(task.call_count, 2)
            step.assert_called_once_with(True, None)


class MaintenanceTests(unittest.TestCase):
    def test_only_recent_healthy_awac_scope_is_planned(self):
        for change in ('', 'UPDATE maintenance SET active=0',
                       'UPDATE monitor_maintenance SET monitor_id=118 WHERE monitor_id=86',
                       'UPDATE heartbeat SET status=0 WHERE status=1',
                       "UPDATE heartbeat SET time=datetime('now','-16 minutes') WHERE status=1"):
            with self.subTest(change=change):
                db = sqlite3.connect(':memory:')
                db.executescript("""
                    CREATE TABLE maintenance(id,title,active,strategy);
                    CREATE TABLE monitor_maintenance(maintenance_id,monitor_id);
                    CREATE TABLE heartbeat(monitor_id,time,status);
                    INSERT INTO maintenance VALUES(4,'AWAC',1,'manual');
                    INSERT INTO monitor_maintenance VALUES(4,3),(4,86);
                    INSERT INTO heartbeat VALUES(3,datetime('now','-1 minute'),1),(3,datetime('now'),3);
                """)
                if change:
                    db.execute(change)
                with patch.object(router.sqlite3, 'connect', return_value=db):
                    self.assertEqual(router.planned_awac_maintenance(), not change)


class AdmissionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.enterContext(patch.dict(router.keys, {'assistant': 'Bearer fixture', 'desktop': 'Bearer desktop-fixture'}))
        self.capacity = {
            'residency': {'rp_ram_reserve_mib': 3222},
            'resources': {'host': {'available_ram_bytes': 8 << 30, 'commit_headroom_bytes': 10 << 30},
                          'nvidia': {'gpu_utilization_pct': 0}}
        }

    async def test_wake_list_stops_stream_after_complete_distinct_items(self):
        async def chunks():
            yield b'ge":{"content":"Paris, paris, New"}}\n{"message":{"content":" York, Rome"}}\n'
            self.fail('read after requested item count')

        out = [router.json.loads(line) async for line in router.bounded_voice_list(b'{"messa', chunks(), 2)]
        self.assertEqual(''.join(x['message']['content'] for x in out), 'Paris, New York')
        self.assertTrue(out[-1]['done'])

    def test_only_numeric_inference_metrics_are_recorded(self):
        event = {}
        router.record_inference_metrics(event, b'partial\n{"done":true,"message":"private","load_duration":9000000,'
                                               b'"prompt_eval_count":133,"eval_duration":"private"}\n')
        self.assertEqual(event, {'loadMs': 9, 'inputTokens': 133})
        for tail in (b'bad', b'\xff', b'{"done":false,"load_duration":0}', b'[]'):
            router.record_inference_metrics(event, tail)
        self.assertEqual(event, {'loadMs': 9, 'inputTokens': 133})

    def test_galaxy_calculator_requires_explicit_request_and_verified_results(self):
        user = {'role': 'user', 'content': 'Open calculator on my phone and do 10 × 25'}
        messages = [user]
        body = {'messages': messages, 'tools': [{'function': {'name': 'galaxy_control'}}]}
        self.assertIsNone(router.galaxy_reply(dict(body, tools=[])))
        for text in ('Do not '+user['content'], user['content']+' and send it', 'Calculate 10 × 25'):
            self.assertIsNone(router.galaxy_reply(dict(body, messages=[dict(user, content=text)])))
        package = 'com.sec.android.app.popupcalculator'
        def step(args, result):
            messages.extend([{'role': 'assistant', 'tool_calls': [{'function': {
                'name': 'galaxy_control', 'arguments': args}}]},
                {'role': 'tool', 'tool_name': 'galaxy_control', 'content': result}])
        opening = router.galaxy_reply(body)
        self.assertEqual(opening, {'action': 'open', 'package': package})
        step(opening, '{"state":"failed","retry":false}')
        self.assertIsInstance(router.galaxy_reply(body), str)
        messages[-1]['content'] = '[tool error] {"status":"error","error":"Use a signed-in OpenClaw chat."}'
        self.assertIn('signed-in owner', router.galaxy_reply(body))
        messages[-1]['content'] = '{"state":"verified","foreground":"other.app"}'
        self.assertIsInstance(router.galaxy_reply(body), str)
        messages[-1]['content'] = '{"state":"verified","foreground":"'+package+'"}'
        calculation = router.galaxy_reply(body)
        self.assertEqual(calculation, {'action': 'calculate', 'package': package, 'expression': '10*25'})
        step(calculation, '{"state":"verified","display":"250"}')
        self.assertIn('250', router.galaxy_reply(body))
        user['content'] = 'Check my phone'
        messages[-1]['content'] = '{"status":"error","error":"Wrong foreground app."}'
        self.assertIn('stopped', router.galaxy_reply(body))
        messages[:] = [user]
        step({'action': 'status'}, '{"state":"ready"}')
        self.assertIsNone(router.galaxy_reply(body))
        step({'action': 'status'}, '{"state":"ready"}')
        self.assertIn('stopped', router.galaxy_reply(body))

    def test_only_direct_voice_omits_tools(self):
        system = {'role': 'system', 'content': 'Answer directly without using tools or taking actions. Answer directly for speech.'}
        user = {'role': 'user', 'content': 'Count to ten'}
        tools = [{'type': 'function'}]
        for messages in ([user], [system, user, user], [dict(system, content='Agent'), user],
                         [dict(system, content=[system['content']]), user], [system, dict(user, role='tool')]):
            body = dict(messages=messages, tools=tools)
            self.assertEqual(router.omit_inactive_voice_tools(body), 0)
            self.assertIs(body['tools'], tools)
        body = dict(messages=[system, user], tools=tools)
        self.assertEqual(router.omit_inactive_voice_tools(body), 1)
        self.assertNotIn('tools', body)

    def test_phone_schema_selection_keeps_discovery_and_expands_after_search(self):
        hint = 'Galaxy. Installed app packages matching the request: example.app.'
        user = {'role': 'user', 'content': hint}
        messages = [{'role': 'system', 'content': hint}, user]
        tools = [{'function': {'name': name}} for name in (
            'galaxy_control', 'tool_search', 'tool_describe', 'dispatch_action', 'exec', 'read')]
        def call(tool):
            return {'role': 'assistant', 'tool_calls': [tool]}
        for live in (messages, messages + [call(tools[0])]):
            body = dict(messages=live, tools=tools)
            self.assertEqual(router.omit_inactive_voice_tools(body), 2)
            self.assertEqual(body['tools'], tools[:4])
        for body in (dict(messages=[user], tools=tools), dict(messages=messages, tools=tools[1:]),
                     dict(messages=messages, tools=tools, tool_choice='required'),
                     dict(messages=messages + [call(tools[1])], tools=tools)):
            self.assertEqual(router.omit_inactive_voice_tools(body), 0)

    @patch.object(router, 'game_mode', True)
    async def test_gaming_skips_voice_preload_and_releases_idle_cache(self):
        with patch.object(router, 'awac_status') as status, patch.object(router, 'unload_speech') as unload:
            for mode in ('standby', 'warm', 'prime'):
                request = AsyncMock(headers={'authorization': router.keys['assistant']}, path_params={'mode': mode})
                async def body():
                    yield b'1'
                request.stream = body
                self.assertEqual((await router.speech(request)).status_code, 204)
            status.assert_not_called()
            router.check_speech_cache(router.time.monotonic())
            unload.assert_called_once()

    async def test_idle_speech_cache_adapts_to_pressure(self):
        worker = Mock(returncode=None)
        with patch.object(router, 'speech_worker', worker), patch.object(router, 'speech_expiry', None), \
                patch.object(router, 'idle_headroom_mib', return_value=9000) as room:
            router.check_speech_cache(router.time.monotonic() - 120)
            self.assertFalse(worker.kill.called)
            router.speech_expiry.cancel()
            room.return_value = 2048
            router.check_speech_cache(router.time.monotonic())
            self.assertFalse(worker.kill.called)
            router.speech_expiry.cancel()
            room.return_value = 2047
            router.check_speech_cache(router.time.monotonic())
            worker.stdin.close.assert_called_once()
            worker.kill.assert_called_once()
            self.assertIsNone(router.speech_worker)

    async def test_wait_for_coding_before_single_submission(self):
        app = router.Starlette(routes=[router.Route('/api/chat', router.chat, methods=['POST'])])
        response = Mock(return_value=httpx.Response(200, json={'done': True}))
        upstream = httpx.AsyncClient(transport=httpx.MockTransport(response))
        calls = []

        def choose(body, event):
            calls.append(True)
            if len(calls) == 1:
                event['admission'] = [{'active': 1}]
                return None, 'AWAC busy or reserved'
            return {'name': router.MODELS['27b'], 'residency_epoch': 7}, None

        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://local',
                                     headers={'Authorization': router.keys['assistant']}) as client:
            with patch.object(router, 'choose', choose), patch.object(router, 'log'), patch.object(
                    router.httpx, 'AsyncClient', return_value=upstream):
                result = await client.post('/api/chat', json={'model': 'assistant', 'stream': False,
                                           'messages': [{'role': 'user', 'content': 'Test'}]})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(len(calls), 2)
        response.assert_called_once()
        self.assertFalse(router.line)

    async def test_upstream_drop_before_first_chunk_and_partial_nonstream(self):
        class Dropped(httpx.AsyncByteStream):
            async def __aiter__(self):
                if partial:
                    yield b'{"message":'
                raise httpx.RemoteProtocolError('private upstream detail')

        app = router.Starlette(routes=[router.Route('/api/chat', router.chat, methods=['POST'])])
        row = {'name': router.MODELS['4b'], 'residency_epoch': 7}
        body = {'model': 'assistant', 'messages': [{'role': 'user', 'content': 'Test'}]}
        headers = {'Authorization': router.keys['assistant']}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://local',
                                     headers=headers) as client:
            for partial in (False, True):
                payload = dict(body, stream=not partial)
                replies = iter([httpx.Response(200, stream=Dropped(), headers={'content-type': 'application/json'}),
                                httpx.Response(200, json={'done': True})])
                transport = httpx.MockTransport(lambda _: next(replies))
                upstream = httpx.AsyncClient(transport=transport)
                recovery = httpx.AsyncClient(transport=transport)
                with patch.object(router, 'choose', return_value=(row, None)), patch.object(
                        router.httpx, 'AsyncClient', side_effect=[upstream, recovery]), patch.object(router, 'log'):
                    failed = await client.post('/api/chat', json=payload)
                    self.assertEqual(failed.status_code, 502)
                    self.assertNotIn('private', failed.text)
                    self.assertTrue(failed.json()['error']['id'])
                    self.assertFalse(router.line)
                    ok = await client.post('/api/chat', json=payload)
                    self.assertEqual(ok.json(), {'done': True})
                    self.assertFalse(router.line)

    async def test_speech_releases_inference_after_admission(self):
        app = router.Starlette(routes=[router.Route('/v1/speech/{mode}', router.speech, methods=['POST'])])
        entered, finish = asyncio.Event(), asyncio.Event()

        async def synthesize(mode, data):
            entered.set()
            await finish.wait()
            return b'audio'

        with patch.object(router, 'log'), patch.object(router, 'awac_status', return_value=self.capacity), \
                patch.object(router, 'admission_blocker', return_value=None), \
                patch.object(router, 'convert_speech', side_effect=synthesize):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://local',
                                         headers={'Authorization': router.keys['assistant']}) as client:
                job = asyncio.create_task(client.post('/v1/speech/audio', content=b'example'))
                try:
                    await asyncio.wait_for(entered.wait(), 3)
                    self.assertFalse(router.line)
                    self.assertEqual(len(router.speech_line), 1)
                finally:
                    finish.set()
                    response = await job
                self.assertEqual(response.status_code, 200)
                self.assertFalse(router.speech_line)

    async def test_phone_heartbeat_does_not_renew_or_reload_under_pressure(self):
        request = AsyncMock(headers={'authorization': router.keys['assistant']},
                            path_params={'mode': 'standby'})

        async def body():
            yield b'1'

        request.stream = body
        for worker, room in ((Mock(returncode=None), 6143), (None, 10751)):
            with patch.object(router, 'speech_worker', worker), patch.object(
                    router, 'idle_headroom_mib', return_value=room), patch.object(router, 'awac_status') as probe:
                self.assertEqual((await router.speech(request)).status_code, 204)
                probe.assert_not_called()

    async def test_repeated_standby_does_not_poll_or_renew_an_already_primed_worker(self):
        request = AsyncMock(headers={'authorization': router.keys['assistant']},
                            path_params={'mode': 'standby'})
        async def body():
            yield b'1'
        request.stream = body
        request.is_disconnected.return_value = False
        worker = Mock(returncode=None)
        with patch.object(router, 'log'), patch.object(router, 'speech_worker', worker), \
                patch.object(router, 'idle_headroom_mib', return_value=12000), \
                patch.object(router, 'awac_status', return_value=self.capacity) as probe, \
                patch.object(router, 'admission_blocker', return_value=None), \
                patch.object(router, 'convert_speech', return_value=b'ready') as convert:
            self.assertEqual((await router.speech(request)).status_code, 200)
            self.assertEqual((await router.speech(request)).status_code, 204)
            probe.assert_called_once()
            convert.assert_awaited_once()
            with patch.object(router, 'standby_ready', (worker, 0)):
                self.assertEqual((await router.speech(request)).status_code, 200)
            with patch.object(router, 'speech_worker', Mock(returncode=None)):
                self.assertEqual((await router.speech(request)).status_code, 200)

    async def test_standby_can_retain_but_not_reload_at_six_gib(self):
        app = router.Starlette(routes=[router.Route('/v1/speech/{mode}', router.speech, methods=['POST'])])
        host = self.capacity['resources']['host']
        with patch.object(router, 'log'), patch.object(router, 'idle_headroom_mib', return_value=6144), \
                patch.object(router, 'awac_status', return_value=self.capacity), \
                patch.object(router, 'admission_blocker', return_value=None), \
                patch.object(router, 'convert_speech', return_value=b'ready') as convert:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://local',
                                         headers={'Authorization': router.keys['assistant']}) as client:
                async def poll():
                    return (await client.post('/v1/speech/standby', content=b'1')).status_code
                with patch.object(router, 'speech_worker', Mock(returncode=None)):
                    self.assertEqual(await poll(), 200)
                    with patch.dict(host, commit_headroom_bytes=6143 << 20):
                        self.assertEqual(await poll(), 204)
                self.assertEqual(await poll(), 204)
                convert.assert_awaited_once()

    @patch.object(router, 'idle_headroom_mib', lambda: 12000)
    async def test_preloads_yield_to_foreground_during_telemetry(self):
        for mode in ('standby', 'warm', 'prime'):
            with self.subTest(mode=mode):
                await self.check_preload(mode)

    async def check_preload(self, mode):
        request = AsyncMock(headers={'authorization': router.keys['assistant']},
                            path_params={'mode': mode})
        async def body():
            yield b'1'
        request.stream = body
        started = asyncio.Event()
        resume = asyncio.Event()

        async def probe(*args):
            started.set()
            await resume.wait()
            return self.capacity

        with patch.object(router.asyncio, 'to_thread', side_effect=probe) as status:
            standby = asyncio.create_task(router.speech(request))
            await asyncio.wait_for(started.wait(), 2)
            self.assertFalse(router.line)
            self.assertFalse(router.speech_line)
            self.assertEqual((await router.speech(request)).status_code, 204)
            self.assertEqual(status.call_count, 1)
            foreground = AsyncMock()
            foreground.is_disconnected.return_value = False
            ticket = await router.admit(foreground)
            try:
                resume.set()
                self.assertEqual((await standby).status_code, 204)
                self.assertFalse(router.preload_pending)
            finally:
                router.leave(ticket)

    @patch.object(router, 'idle_headroom_mib', lambda: 12000)
    async def test_standby_skips_pressure_and_unrelated_load(self):
        app = router.Starlette(routes=[router.Route('/v1/speech/{mode}', router.speech, methods=['POST'])])
        resources = self.capacity['resources']
        resources['nvidia']['gpu_utilization_pct'] = 80
        with patch.object(router, 'log'), patch.object(router, 'awac_status', return_value=self.capacity), \
                patch.object(router, 'admission_blocker', return_value=None) as guard, \
                patch.object(router, 'convert_speech', return_value=b'ready') as convert:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://local',
                                         headers={'Authorization': router.keys['assistant']}) as client:
                async def standby():
                    return (await client.post('/v1/speech/standby',content=b'1')).status_code
                self.assertEqual(await standby(), 204)
                with patch.dict(resources, {'nvidia': None}):
                    self.assertEqual(await standby(), 204)
                    self.assertEqual((await client.post('/v1/speech/listen', content=b'pcm')).status_code, 503)
                resources['nvidia']['gpu_utilization_pct'] = None
                self.assertEqual(await standby(), 204)
                resources['nvidia']['gpu_utilization_pct'] = 0
                resources['host']['available_ram_bytes'] = 5 * 1024**3
                self.assertEqual(await standby(), 204)
                resources['host']['available_ram_bytes'] = 8 * 1024**3
                resources['host']['commit_headroom_bytes'] = 4 << 30
                self.assertEqual(await standby(), 204)
                resources['host']['commit_headroom_bytes'] = 10 << 30
                self.capacity['residency']['rp_ram_reserve_mib'] = 6000
                self.assertEqual(await standby(), 204)
                self.capacity['residency']['rp_ram_reserve_mib'] = 3222
                resources['host']['commit_headroom_bytes'] = 4200 << 20
                self.assertEqual(await standby(), 204)
                resources['host']['commit_headroom_bytes'] = 12 << 30
                resources['host']['available_ram_bytes'] = 10751 << 20
                self.assertEqual(await standby(), 204)
                resources['host']['available_ram_bytes'] = 10752 << 20
                guard.return_value = 'reserved'
                self.assertEqual(await standby(), 204)
                convert.assert_not_awaited()
                guard.return_value = None
                with patch.object(router, 'idle_headroom_mib', side_effect=[12000, 10751]):
                    self.assertEqual(await standby(), 204)
                with patch.object(router, 'idle_headroom_mib', return_value=1024):
                    for mode in ('prime', 'warm'):
                        self.assertEqual((await client.post('/v1/speech/' + mode, content=b'1')).status_code, 204)
                convert.assert_not_awaited()
                with patch.object(router, 'large_model', True), \
                        patch.object(router, 'last_model_probe', router.time.monotonic()):
                    with patch.object(router, 'awac_status', return_value=self.capacity) as probe:
                        self.assertEqual(await standby(), 204)
                        with patch.object(router, 'speech_worker', Mock(returncode=None)):
                            self.assertEqual(await standby(), 204)
                        probe.assert_not_called()
                    self.assertEqual((await client.post('/v1/speech/warm', content=b'1')).status_code, 200)
                    convert.reset_mock()
                    with patch.object(router, 'last_model_probe', router.time.monotonic() - 31):
                        self.assertEqual(await standby(), 200)
                convert.assert_awaited_once()
                with patch.dict(self.capacity['residency'], target='large', state='loaded',
                                desired=True, pocketrisu=False):
                    self.assertEqual(await standby(), 204)
                    resources['host']['commit_headroom_bytes'] = 5 << 30
                    self.assertEqual(await standby(), 204)
                    self.assertEqual((await client.post('/v1/speech/warm', content=b'1')).status_code, 200)
                    self.capacity['residency']['pocketrisu'] = True
                    self.assertEqual((await client.post('/v1/speech/warm', content=b'1')).status_code, 204)
                    self.capacity['residency']['pocketrisu'] = False
                    resources['host']['commit_headroom_bytes'] = 4 << 30
                    self.assertEqual((await client.post('/v1/speech/warm', content=b'1')).status_code, 204)
        self.assertFalse(router.speech_line)
        self.assertFalse(router.line)

    async def test_speech_rechecks_transient_busy_without_replaying_audio(self):
        app = router.Starlette(routes=[router.Route('/v1/speech/{mode}', router.speech, methods=['POST'])])
        busy = 'AWAC busy or reserved'
        with patch.object(router, 'log'), patch.object(router, 'awac_status', return_value=self.capacity), \
                patch.object(router, 'unload_speech') as unload, patch.object(router, 'admission_blocker', side_effect=[busy, None, busy, busy, busy, 'memory pressure']), \
                patch.object(router, 'convert_speech', return_value=b'pcm') as convert:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://local',
                                         headers={'Authorization': router.keys['assistant']}) as client:
                self.assertEqual((await client.post('/v1/speech/audio', content=b'phrase')).status_code, 200)
                self.assertEqual((await client.post('/v1/speech/audio', content=b'next')).status_code, 503)
                unload.assert_not_called()
                self.assertEqual((await client.post('/v1/speech/audio', content=b'pressure')).status_code, 503)
                unload.assert_called_once()
                convert.assert_awaited_once_with('audio', b'phrase')

    async def test_side_button_speech_during_native_stream(self):
        app = router.Starlette(routes=[router.Route('/v1/speech/{mode}', router.speech, methods=['POST'])])
        ticket = asyncio.Event()
        router.line.append(ticket)
        self.addCleanup(router.line.remove, ticket)
        with patch.object(router, 'assistant_stream', ticket), \
                patch.object(router, 'log'), patch.object(router, 'awac_status', return_value=self.capacity), \
                patch.object(router, 'admission_blocker', return_value=None) as guard, \
                patch.object(router, 'convert_speech', return_value=b'Stop.'):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://local',
                                         headers={'Authorization': router.keys['assistant']}) as client:
                response = await asyncio.wait_for(client.post('/v1/speech/listen', content=bytes(2860 * 48)), 2)
            self.assertEqual(response.text, 'Stop.')
            guard.assert_called_once_with(self.capacity, own_stream=True, requested_speech=True)
            self.assertEqual(list(router.line), [ticket])

    async def test_cancel_synthesis_drains_worker_before_reuse(self):
        worker = Mock(returncode=None)
        cancelled = asyncio.Event()
        drained = []
        worker.stdin.write.side_effect = lambda _: cancelled.set()

        async def synthesize(mode, data):
            await cancelled.wait()
            drained.append(len(router.speech_line))
            return b''

        async def body():
            yield b'cancel this phrase'

        request = Mock(path_params={'mode': 'audio'}, headers={'authorization': router.keys['assistant']})
        request.stream = body
        request.is_disconnected = AsyncMock(side_effect=[False, False, True])
        with patch.object(router, 'log'), patch.object(router, 'speech_worker', worker), \
                patch.object(router, 'awac_status', return_value=self.capacity), \
                patch.object(router, 'admission_blocker', return_value=None), \
                patch.object(router, 'convert_speech', side_effect=synthesize):
            response = await router.speech(request)
        self.assertEqual(response.status_code, 499)
        self.assertEqual(drained, [1])
        worker.stdin.write.assert_called_once_with(b'X' + bytes(4))
        self.assertFalse(router.speech_line)

    async def test_active_cpu_playback_preserves_stop_during_model_contention(self):
        app = router.Starlette(routes=[router.Route('/v1/speech/{mode}', router.speech, methods=['POST'])])
        with patch.object(router, 'log'), patch.object(router, 'speech_worker', Mock(returncode=None)), \
                patch.object(router, 'playback_until', 0, create=True), patch.object(router, 'unload_speech'), \
                patch.object(router, 'idle_headroom_mib', return_value=2400) as headroom, \
                patch.object(router, 'awac_status', return_value=self.capacity) as status, \
                patch.object(router, 'admission_blocker', return_value=None) as guard, \
                patch.object(router, 'convert_speech', return_value=b'ok'):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://local',
                                         headers={'Authorization': router.keys['assistant']}) as client:
                async def send(mode):
                    return (await client.post('/v1/speech/'+mode, content=b'clip')).status_code
                self.assertEqual(await send('audio'), 200)
                guard.return_value = 'AWAC busy or reserved'
                self.assertEqual(await send('interrupt'), 200)
                self.assertEqual(await send('audio'), 200)
                self.assertEqual(status.call_count, 1)
                headroom.return_value = 2047
                self.assertEqual(await send('interrupt'), 503)
                router.playback_until = 0
                headroom.return_value = 2400
                self.assertEqual(await send('interrupt'), 200)
                self.assertEqual(router.playback_until, 0)
                self.assertEqual(status.call_count, 1)
                router.speech_worker = None
                self.assertEqual(await send('interrupt'), 503)
                self.assertGreater(status.call_count, 1)

    async def test_stop_precedes_next_phrase_but_not_active_audio(self):
        line = router.speech_line
        audio = AsyncMock(path_params={'mode': 'audio'})
        stop = AsyncMock(path_params={'mode': 'interrupt'})
        audio.is_disconnected.return_value = stop.is_disconnected.return_value = False
        head = await router.admit(audio, line)
        next_audio = asyncio.create_task(router.admit(audio, line))
        interrupt = asyncio.create_task(router.admit(stop, line))
        await asyncio.sleep(0)
        self.assertIs(line[0], head)
        router.leave(head, line)
        done, _ = await asyncio.wait([next_audio, interrupt], return_when=asyncio.FIRST_COMPLETED)
        first = done.pop()
        router.leave(await first, line)
        router.leave(await (next_audio if first is interrupt else interrupt), line)
        self.assertIs(first, interrupt)

    async def test_expired_stop_drains_before_reusing_speech_pipe(self):
        drained = []
        async def recognize(mode, data):
            await asyncio.sleep(0.35)
            drained.append(len(router.speech_line))
            return b'Stop'

        async def body():
            yield bytes(16000)

        request = Mock(path_params={'mode': 'interrupt'}, headers={'authorization': router.keys['assistant']})
        request.stream = body
        request.is_disconnected = AsyncMock(side_effect=[False, False, True])
        with patch.object(router, 'log'), patch.object(router, 'awac_status', return_value=self.capacity), \
                patch.object(router, 'admission_blocker', return_value=None), \
                patch.object(router, 'convert_speech', side_effect=recognize):
            response = await router.speech(request)
        self.assertEqual(response.status_code, 499)
        self.assertEqual(drained, [1])
        self.assertFalse(router.speech_line)

    async def test_fifo_limit_and_cancel(self):
        request = AsyncMock()
        request.is_disconnected.return_value = False
        head = await router.admit(request)
        second = asyncio.create_task(router.admit(request))
        third = asyncio.create_task(router.admit(request))
        await asyncio.sleep(0)
        self.assertIsNone(await router.admit(request))
        third.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await third
        self.assertFalse(second.done())
        router.leave(head)
        router.leave(await second)
        self.assertFalse(router.line)

    async def test_abandoned_and_expired_waiters(self):
        request = AsyncMock()
        request.is_disconnected.return_value = False
        head = await router.admit(request)
        with patch.object(router, 'WAIT_SECONDS', 0.01), self.assertRaises(TimeoutError):
            await router.admit(request)
        request.is_disconnected.return_value = True
        with self.assertRaises(ConnectionAbortedError):
            await router.admit(request)
        self.assertEqual(list(router.line), [head])
        router.leave(head)


class RoutingTests(unittest.TestCase):
    def test_language_preserves_tools(self):
        messages = [{'role': 'system', 'content': 'Desktop'}, {'role': 'tool', 'content': 'literal'}]
        router.set_reply_language(messages)
        self.assertEqual(messages[0]['content'], 'Desktop\n' + router.LANGUAGE)
        self.assertEqual(messages[1]['content'], 'literal')
        router.set_reply_language(messages := [])
        self.assertEqual(messages[0]['role'], 'system')

    @patch('router.log.info', Mock())
    @patch('router.UPDATE_LOCK')
    @patch('router._request', return_value={'accepted': True})
    @patch('router._load_coding_model', return_value={'accepted': True})
    def test_gaming_handoff(self, reserve, request, lock):
        profile = self.status['residency']
        profile.update(can_change=True, target='rp', draft=2)
        with patch.object(router, 'awac_status', return_value=self.status):
            with patch.dict(self.status['storage']['gateway'], active=1):
                self.assertIsNone(router.gaming_step(True, None))
            lock.open.side_effect = PermissionError
            self.assertIsNone(router.gaming_step(True, None))
            request.assert_not_called()
            lock.open.side_effect = None
            saved = router.gaming_step(True, None)
            self.assertEqual(saved, 'residency-load-rp-mtp2')
            request.assert_called_once_with('AWAC-Production', 'residency-unload', timeout=10)
            # A gateway reload during play must not replace the saved RP choice.
            profile.update(target='large', context=131072)
            with patch.dict(self.status['resources']['nvidia'], free_bytes=481 << 20):
                self.assertEqual(router.gaming_step(True, saved), saved)
                self.assertEqual(request.call_count, 2)
                self.assertEqual(router.gaming_step(True, 'normal'), 'normal')
                self.assertEqual(request.call_count, 3)
            profile.update(state='unloaded', target='normal')
            host = self.status['resources']['host']
            for action, floor in [(saved, 2), ('residency-load-rp', 2),
                                  ('residency-load-64k', 6), ('residency-load-128k', 6),
                                  ('residency-load-qwen4-64k', 6), ('residency-load-qwen4', 6)]:
                with self.subTest(action=action):
                    request.reset_mock()
                    reserve.reset_mock()
                    self.assertEqual(router.gaming_step(False, action, paused=True), action)
                    for key in ('available_ram_bytes', 'commit_headroom_bytes'):
                        with patch.dict(host, {key: (floor << 30) - 1}):
                            self.assertEqual(router.gaming_step(False, action), action)
                            request.assert_not_called()
                            reserve.assert_not_called()
                    with patch.dict(host, available_ram_bytes=floor << 30):
                        self.assertEqual(router.gaming_step(False, action), action)
                        if floor == 2:
                            request.assert_called_once_with('AWAC-Production', action, timeout=10)
                            reserve.assert_not_called()
                        else:
                            reserve.assert_called_once_with(action)
                            request.assert_not_called()
            reserve.return_value = {'accepted': False}
            with self.assertRaisesRegex(RuntimeError, 'declined'):
                router.gaming_step(False, 'residency-load-128k')
            request.assert_not_called()
            profile.update(state='loaded', target='large', context=131072)
            self.assertIsNone(router.gaming_step(False, saved, paused=True))
            self.assertEqual(router.restore_action(profile), 'residency-load-128k')
            profile['qwen4'] = True
            self.assertEqual(router.restore_action(profile), 'residency-load-qwen4')
            profile['context'] = 65536
            self.assertEqual(router.restore_action(profile), 'residency-load-qwen4-64k')

    def test_large_trees_preserve_instruction_and_recent_result(self):
        user = 'open Outlook'
        latest = 'current window ' * 1500
        messages = [{'role': 'user', 'content': user},
                    {'role': 'tool', 'tool_call_id': 'first', 'content': 'opened' + 'x' * 100000 + 'end'},
                    {'role': 'tool', 'tool_call_id': 'last', 'content': latest}]
        self.assertEqual(router.bound_desktop_results(messages), 1)
        self.assertEqual(messages[0]['content'], user)
        self.assertEqual(messages[2]['content'], latest)
        self.assertEqual(messages[1]['tool_call_id'], 'first')
        self.assertTrue(messages[1]['content'].startswith('opened'))
        self.assertTrue(messages[1]['content'].endswith('end'))
        self.assertIn('shortened', messages[1]['content'])
        self.assertEqual(sum(len(m['content']) for m in messages[1:]), 32000)

    def setUp(self):
        self.status = {
            'controller': {'mode': 'normal', 'ready': True, 'fault': False},
            'storage': {'fenced': False, 'gateway': {'admitting': True, 'active': 0},
                        'gates': {'hevc': {'active': 0}}},
            'resources': {'host': {'available_ram_bytes': 8 << 30, 'commit_headroom_bytes': 10 << 30},
                          'nvidia': {'free_bytes': 2 << 30, 'used_bytes': 4 << 30, 'gpu_utilization_pct': 0}},
            'residency': {'state': 'loaded', 'desired': True, 'rp_ram_reserve_mib': 3222},
        }
        self.small = {'name': router.MODELS['4b'], 'context_length': 16384}
        self.large = {'name': router.MODELS['27b'], 'context_length': 65536,
                      'expires_at': '9999-12-31T23:59:59Z'}
        self.rows = [self.small, self.large]
        self.body = {'messages': [{'role': 'user', 'content': 'Test'}], 'max_tokens': 512}
        self.capabilities = ['completion', 'tools', 'vision']

    def choose(self, guarded=False, native=False, owner='assistant'):
        def handle(req):
            if req.url.path == '/api/ps':
                return httpx.Response(200, json={'models': self.rows, 'awac_resident_epoch': guarded})
            self.assertEqual(req.url.path, '/api/show')
            caps = self.capabilities if self.large['name'].encode() in req.content else ['completion', 'tools']
            if b'"other"' in req.content:
                caps = ['completion']
            return httpx.Response(200, json={'capabilities': caps})
        client = httpx.Client(base_url=router.OLLAMA_LOOPBACK, transport=httpx.MockTransport(handle))
        with patch.object(router, 'awac_status', return_value=self.status), patch.object(
                router.httpx, 'Client', return_value=client):
            self.event = {'native': native, 'owner': owner}
            return router.choose(self.body, self.event)[0]

    def test_desktop_only_uses_4b(self):
        self.assertEqual(self.choose(owner='desktop'), self.small)
        self.rows = [self.large]
        self.assertIsNone(self.choose(owner='desktop'))
        self.assertEqual(self.choose(), self.large)

    def test_game_mode_prefers_4b_while_large_is_still_resident(self):
        with patch.object(router, 'game_mode', True):
            self.assertEqual(self.choose(), self.small)
        self.assertEqual(self.choose(), self.large)

    def test_prefer_resident_then_fall_back_on_lease_expiry(self):
        self.assertEqual(self.choose(), self.large)
        self.large['expires_at'] = '2000-01-01T00:00:00Z'
        self.assertEqual(self.choose(), self.small)

    def test_epoch_is_selected_by_router_and_only_sent_to_supporting_gateways(self):
        self.body['awac_resident_epoch'] = 1
        self.large['residency_epoch'] = 42
        self.assertEqual(self.choose(guarded=True), self.large)
        self.assertEqual(self.body['awac_resident_epoch'], 42)
        self.assertEqual(self.choose(), self.large)
        self.assertNotIn('awac_resident_epoch', self.body)

    def test_loaded_models_rank_by_size_then_capability(self):
        self.status['residency'].update(target='rp', pocketrisu=True)
        self.rows.remove(self.large)
        medium = dict(self.large, name='other', details={'parameter_size': '12B'}, residency_epoch=27)
        self.rows.append(medium)
        self.assertEqual(self.choose(guarded=True), medium)
        self.assertEqual(self.body['awac_resident_epoch'], 27)
        self.assertEqual(self.choose(), self.small)
        self.body['tools'] = [{'type':'function'}]
        self.small['residency_epoch'] = 27
        self.assertEqual(self.choose(guarded=True), self.small)
        self.body['messages'][0]['images'] = ['image']
        self.assertIsNone(self.choose())

    @patch.object(router, 'split_tokenizer', return_value=None)
    def test_split_budget_preserves_tools_and_request(self, _tokenizer):
        self.rows.remove(self.large)
        tools = [{'type':'function', 'function':{'name':'example', 'description':'x'*9000}}]
        self.body = {'messages':[{'role':'user','content':'Test'}], 'tools':tools,
                     'options':{'num_predict':8192, 'temperature':0}}
        self.assertEqual(self.choose(native=True), self.small)
        self.assertTrue(512 <= self.body['options']['num_predict'] < 8192)
        self.assertIs(self.body['tools'], tools)
        self.assertEqual(self.body['options']['temperature'], 0)
        self.body['messages'][0]['content'] = 'x'*16384
        self.assertIsNone(self.choose(native=True))

    def test_split_profile_context(self):
        self.rows.remove(self.large)
        self.assertEqual(self.choose(), self.small)
        self.body['messages'][0]['content'] = 'x' * 16384
        self.assertIsNone(self.choose())

    def test_capabilities(self):
        self.body['tools'] = [{'type': 'function'}]
        self.capabilities = ['completion']
        self.assertEqual(self.choose(), self.small)
        self.body['messages'][0]['content'] = [{'type': 'image_url'}]
        self.assertIsNone(self.choose())

    def test_native_images_require_vision_and_native_output_counts_toward_context(self):
        self.body = {'messages': [{'role': 'user', 'content': 'Test', 'images': ['image']}],
                     'options': {'num_predict': 512}}
        self.assertEqual(self.choose(), self.large)
        self.capabilities = ['completion']
        self.assertIsNone(self.choose())
        del self.body['messages'][0]['images']
        self.rows.remove(self.large)
        self.assertEqual(self.choose(), self.small)
        self.body['options']['num_predict'] = 16384
        self.assertIsNone(self.choose())

    def test_rp_fixed_floor_only_applies_to_rp(self):
        profile = self.status['residency']
        profile.update(target='rp', rp_ram_reserve_mib=2048)
        host = self.status['resources']['host']
        host['available_ram_bytes'] = 2048 << 20
        self.assertIsNone(router.admission_blocker(self.status))
        with patch.dict(profile, target='normal'):
            self.assertEqual(router.admission_blocker(self.status), 'memory pressure')
        host['available_ram_bytes'] -= 1
        self.assertEqual(router.admission_blocker(self.status), 'memory pressure')

    def test_rp_reserve_includes_commit_and_unavailable_telemetry(self):
        self.status['residency']['pocketrisu'] = True
        self.assertEqual(self.choose(), self.small)
        host = self.status['resources']['host']
        host['commit_headroom_bytes'] = 3221 << 20
        self.assertIsNone(self.choose())
        host['commit_headroom_bytes'] = 3222 << 20
        self.assertEqual(self.choose(), self.small)
        for name in ('host', 'nvidia'):
            with patch.dict(self.status['resources'], {name: None}), patch.object(router, 'awac_status', return_value=self.status):
                self.assertIsNone(self.choose())
                snapshot = router.capacity()
                self.assertTrue(snapshot['controllerReady'])
                self.assertEqual(snapshot['blocker'], 'AWAC telemetry unavailable')

    def test_requested_speech_floor_does_not_lower_model_reserve(self):
        host = self.status['resources']['host']
        for field in ('available_ram_bytes', 'commit_headroom_bytes'):
            with patch.dict(host, {field: 2048 << 20}):
                self.assertIsNone(router.admission_blocker(self.status, requested_speech=True))
                self.assertEqual(router.admission_blocker(self.status), 'memory pressure')
                host[field] -= 1
                self.assertEqual(router.admission_blocker(self.status, requested_speech=True), 'memory pressure')
        self.status['residency']['pressure_hold'] = True
        self.assertEqual(router.admission_blocker(self.status, requested_speech=True), 'memory pressure')

    def test_loaded_non_rp_profile_can_share_two_gib_floor(self):
        profile = self.status['residency']
        profile.update(target='large', pocketrisu=False)
        host = self.status['resources']['host']
        for field in ('available_ram_bytes', 'commit_headroom_bytes'):
            with patch.dict(host, {field: 2048 << 20}):
                self.assertEqual(self.choose(), self.large)
                for changed in [dict(pocketrisu=True), dict(pocketrisu=None), dict(state='loading'),
                                dict(desired=False), dict(target='small'), dict(pressure_hold=True)]:
                    with patch.dict(profile, changed):
                        self.assertIsNone(self.choose())
                host[field] -= 1
                self.assertIsNone(self.choose())

    def test_monitor_requires_advancing_progress_when_status_times_out(self):
        busy = RuntimeError('busy')
        busy.__cause__ = TimeoutError()
        progress = {'state': 'loading', 'elapsed_seconds': 32}
        with patch.object(router, 'awac_status', side_effect=busy), patch.object(
                router, '_request', side_effect=busy), patch.object(router, 'awac_residency_progress') as read:
            read.side_effect = [progress, dict(progress, elapsed_seconds=36)]
            snapshot = router.capacity()
            self.assertEqual(snapshot['blocker'], 'model switching')
            self.assertFalse(snapshot['controllerReady'])
            for elapsed in (32, 241):
                read.side_effect = [progress, dict(progress, elapsed_seconds=elapsed)]
                with self.assertRaises(RuntimeError):
                    router.capacity()

    def test_monitor_distinguishes_a_live_handoff_from_a_dead_pipe(self):
        progress = {'state': 'loading', 'stage': 'load:rtx-27b', 'elapsed_seconds': 31}
        ready = {'mode': 'normal', 'ready': True, 'fault': False, 'target': None}
        with patch.object(router, 'awac_status', side_effect=RuntimeError('busy')), patch.object(
                router, 'awac_residency_progress', return_value=progress), patch.object(
                router, '_request', return_value=ready):
            self.assertEqual(router.capacity()['blocker'], 'model switching')
            for change in [{'state': 'loaded'}, {'elapsed_seconds': 241}, {'elapsed_seconds': None}]:
                with patch.dict(progress, change), self.assertRaises(RuntimeError):
                    router.capacity()
            with patch.dict(ready, fault=True), self.assertRaises(RuntimeError):
                router.capacity()
            with self.assertRaises(RuntimeError):
                router.choose(self.body, {})

    def test_cpu_speech_can_overlap_one_resident_request(self):
        with patch.dict(self.status['storage']['gateway'], active=1):
            self.assertTrue(router.admission_blocker(self.status))
            with patch.dict(self.status['residency'], target='large', pocketrisu=False):
                self.assertIsNone(router.admission_blocker(self.status, requested_speech=True))
                self.status['storage']['gateway']['active'] = 2
                self.assertTrue(router.admission_blocker(self.status, requested_speech=True))

    def test_contention(self):
        self.status['storage']['gateway']['active'] = 1
        self.assertIsNone(self.choose())
        self.assertIsNone(router.admission_blocker(self.status, own_stream=True))
        self.status['storage']['gateway']['active'] = 2
        self.assertTrue(router.admission_blocker(self.status, own_stream=True))
        self.status['storage']['gateway']['active'] = 0
        self.status['storage']['gates']['hevc']['active'] = 1
        self.assertIsNone(self.choose())
        self.assertEqual(self.event['admission'][0]['gates'], ['hevc'])
        self.assertEqual(self.event['admission'][0]['blocked'], 'AWAC busy or reserved')

    def test_hevc_with_resident_large_model(self):
        self.status['residency'].update(target='large', pocketrisu=False)
        gates = self.status['storage']['gates']
        gates['hevc'].update(closed=False, active=1)
        self.large['residency_epoch'] = 9
        self.assertEqual(self.choose(guarded=True), self.large)
        self.assertIsNone(self.choose())
        gates['hevc']['active'] = 2
        self.assertEqual(self.choose(guarded=True), self.large)
        self.assertIsNone(self.choose())
        self.assertIsNone(router.admission_blocker(self.status, requested_speech=True))
        for changes in ({'closed': True}, {'active': 3}):
            with patch.dict(gates['hevc'], changes):
                self.assertIsNone(self.choose(guarded=True))
        with patch.dict(gates, whisper={'active': 1}):
            self.assertIsNone(self.choose(guarded=True))
        with patch.dict(self.status['residency'], pocketrisu=True):
            self.assertIsNone(self.choose(guarded=True))
        with patch.dict(self.status['resources']['nvidia'], free_bytes=900 << 20):
            self.assertIsNone(self.choose(guarded=True))
        with patch.dict(self.status['resources']['host'], available_ram_bytes=2047 << 20):
            self.assertIsNone(self.choose(guarded=True))
