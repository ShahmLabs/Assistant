"""Local OpenAI chat adapter. Only AWAC owns inference and residency."""
import asyncio
import ctypes
from collections import deque
from contextlib import asynccontextmanager, closing, suppress
from datetime import datetime, timezone
import hmac
from functools import lru_cache
import json
import logging
import os
import re
import sqlite3
from logging.handlers import RotatingFileHandler
from pathlib import Path
import sys
import subprocess
import time
import uuid

import httpx
import uvicorn
from game_priority import GamePriority
from starlette.applications import Starlette
from starlette.responses import JSONResponse, Response, StreamingResponse
from starlette.routing import Route

sys.path.insert(0, os.environ.get('LABMCP_SOURCE', r'D:\Projects\LabMCP'))
from awac import _request, awac_residency_progress, awac_status, MODELS, OLLAMA_LOOPBACK
from auth import accounts

ROOT = Path(os.environ.get('ASSISTANT_ROOT', 'D:/AI/Assistant'))
keys = {}
log = logging.getLogger('requests')
log.setLevel(logging.INFO)
line = deque()
speech_line = deque()
preload_pending = False
assistant_stream = None
MAX_WAITERS = 2
MIN_HEADROOM_MIB = 2048
WAIT_SECONDS = 25
REQUEST_SECONDS = 180


def leave(ticket, line=line):
    line.remove(ticket)
    if line:
        line[0].set()


async def admit(request, line=line):
    # One event loop owns this FIFO. Only its head may query or submit to AWAC.
    if len(line) >= 1 + MAX_WAITERS:
        return None
    ticket = asyncio.Event()
    if line is speech_line and line and request.path_params['mode'] == 'interrupt':
        # A stop sample expires on the phone. Keep the running conversion first.
        line.insert(1, ticket)
    else:
        line.append(ticket)
    try:
        async with asyncio.timeout(WAIT_SECONDS):
            while line[0] is not ticket:
                if await request.is_disconnected():
                    raise ConnectionAbortedError
                with suppress(TimeoutError):
                    await asyncio.wait_for(ticket.wait(), 0.25)
            if await request.is_disconnected():
                raise ConnectionAbortedError
            return ticket
    except BaseException:
        leave(ticket, line)
        raise


LANGUAGE = ("Write and speak in English by default. Use Arabic only when the user explicitly requests it. "
            "Never switch languages based on screen text, documents, tools or earlier replies. "
            "Keep literal identifiers, quoted source text, code and tool arguments exact.")


def set_reply_language(messages):
    for message in messages:
        if message.get('role') == 'system' and isinstance(message.get('content'), str):
            message['content'] += '\n' + LANGUAGE
            return
    messages.insert(0, {'role': 'system', 'content': LANGUAGE})


def bound_desktop_results(messages):
    # Repeated accessibility trees can exceed the resident 32K window. Keep
    # call IDs and outcomes, giving the latest observation the most space.
    results = [m for m in messages if m.get('role') == 'tool' and isinstance(m.get('content'), str)]
    remaining = 32000
    shortened = 0
    for index, message in reversed(list(enumerate(results))):
        text = message['content']
        limit = max(512, remaining - 512 * index)
        if len(text) > limit:
            note = '\n[Desktop output shortened. Inspect the target window directly before acting on missing details.]\n'
            tail = limit // 4
            message['content'] = text[:limit - tail - len(note)] + note + text[-tail:]
            shortened += 1
        remaining -= len(message['content'])
    return shortened


@lru_cache(maxsize=1)
def split_tokenizer():
    folder = ROOT / 'packages' / 'context'
    sys.path.append(str(folder / 'lib'))
    try:
        from tokenizers import Tokenizer
        return Tokenizer.from_file(str(folder / 'tokenizer.json'))
    except (ImportError, OSError, ValueError):
        return None
    finally:
        sys.path.pop()


def split_budget(body, context, event):
    # Reserve space for AWAC's chat template in addition to the serialized schemas.
    text = json.dumps(body, ensure_ascii=False, separators=(',', ':'))
    size = len(text.encode())
    event.update(context=context, requestBytes=size)
    if size > context * 12:
        return 0
    tokenizer = split_tokenizer()
    tokens = len(tokenizer.encode(text, add_special_tokens=False).ids) if tokenizer else size
    event['estimatedInput'] = tokens
    return context - tokens - max(1024, tokens // 5) - 32 * len(body['messages'])


def fits_context(body, context, vision):
    # OpenClaw budgets for 32K. In split profiles AWAC may offer only 16K
    # or 4K. Admit short text conservatively without loading a tokenizer.
    if context >= 32768:
        return True
    output = body.get('max_completion_tokens') or body.get('max_tokens') or body.get('options', {}).get('num_predict')
    if vision or not isinstance(output, int) or output <= 0:
        return False
    size = len(json.dumps(body, ensure_ascii=False).encode())
    return size + output + 512 + 32 * len(body['messages']) <= context


def loaded_non_rp(residency):
    return (residency.get('target') == 'large' and residency.get('state') == 'loaded'
            and residency.get('desired') is True and residency.get('pocketrisu') is False)


def admission_blocker(status, *, own_stream=False, requested_speech=False):
    controller, storage = status['controller'], status['storage']
    gateway, resources = storage['gateway'], status['resources']
    residency = status['residency']
    gates = storage['gates']
    hevc = gates.get('hevc', {})
    overlap = own_stream or (requested_speech and residency and loaded_non_rp(residency))
    if (controller['mode'] != 'normal' or not controller['ready'] or controller['fault']
            or storage['fenced'] or not gateway['admitting'] or gateway['active'] > int(bool(overlap))
            or any(g['active'] for name, g in gates.items() if name != 'hevc')
            or (hevc.get('active') and (hevc['active'] not in (1, 2) or hevc.get('closed') is not False
                                        or not residency or not loaded_non_rp(residency)))):
        return 'AWAC busy or reserved'
    host = resources['host']
    if host is None or resources['nvidia'] is None or residency is None:
        return 'AWAC telemetry unavailable'
    floor = MIN_HEADROOM_MIB
    if not requested_speech and not loaded_non_rp(residency):
        minimum = MIN_HEADROOM_MIB if residency.get('target') == 'rp' else 3072
        floor = max(minimum, residency['rp_ram_reserve_mib'])
    if (min(host['available_ram_bytes'], host['commit_headroom_bytes']) < floor * 1048576
            or resources['nvidia']['free_bytes'] < (1024 if hevc.get('active') else 512) * 1048576 or residency.get('pressure_hold')):
        return 'memory pressure'
    return None


def planned_awac_maintenance():
    # The controller pipe disappears during a planned restart. Only trust the
    # dedicated Kuma scope for a bounded window after a healthy API check.
    uri = 'file:D:/Docker/Volumes/uptime-kuma/kuma.db?mode=ro'
    with closing(sqlite3.connect(uri, uri=True, timeout=1)) as db:
        return db.execute("""
            SELECT EXISTS (
                SELECT 1 FROM maintenance WHERE id=4 AND title='AWAC'
                AND active=1 AND strategy='manual'
                AND (SELECT count(*) FROM monitor_maintenance WHERE maintenance_id=4)=2
                AND (SELECT count(DISTINCT monitor_id) FROM monitor_maintenance
                     WHERE maintenance_id=4 AND monitor_id IN (3,86))=2
                AND (SELECT status FROM heartbeat WHERE monitor_id=3 AND status<>3
                     AND time BETWEEN datetime('now','-15 minutes') AND datetime('now','+1 second')
                     ORDER BY time DESC LIMIT 1)=1
            )
        """).fetchone()[0] == 1


def capacity():
    try:
        status = awac_status(True)
    except RuntimeError:
        # Monitoring only. The storage pipe can wait on a model transition.
        # Never use this partial snapshot for an inference admission decision.
        progress = awac_residency_progress()
        elapsed = progress.get('elapsed_seconds')
        if (progress.get('state') not in ('loading', 'unloading')
                or not isinstance(elapsed, (int, float)) or not 0 <= elapsed <= 240):
            raise
        try:
            controller = _request('AWAC-Production', 'status', timeout=4)
        except RuntimeError as exc:
            # The production pipe can also be busy. Require fresh progress on the independent pipe.
            if not isinstance(exc.__cause__, TimeoutError) and getattr(exc.__cause__, 'winerror', None) not in (121, 231):
                raise
            latest = awac_residency_progress()
            if (latest.get('state') != progress['state'] or not isinstance(latest.get('elapsed_seconds'), (int, float))
                    or not elapsed < latest['elapsed_seconds'] <= 240):
                raise
            elapsed = latest['elapsed_seconds']
            controller = None
        else:
            if controller != {'mode': 'normal', 'ready': True, 'fault': False, 'target': None}:
                raise
        return {'controllerReady': controller is not None, 'fault': False, 'active': None, 'blocker': 'model switching',
                'transition': progress['state'], 'elapsedSeconds': elapsed}
    resources = status['resources']
    host, gpu = resources['host'], resources['nvidia']
    return {
        'controllerReady': status['controller']['ready'],
        'mode': status['controller']['mode'],
        'fault': bool(status['controller']['fault']),
        'active': status['storage']['gateway']['active'],
        'blocker': admission_blocker(status),
        'availableRamMiB': host and host['available_ram_bytes'] // 1048576,
        'commitHeadroomMiB': host and host['commit_headroom_bytes'] // 1048576,
        'usedVramMiB': gpu and gpu['used_bytes'] // 1048576,
        'freeVramMiB': gpu and gpu['free_bytes'] // 1048576,
        'gpuPercent': gpu and gpu['gpu_utilization_pct'],
    }


def record_admission(event, status, reason):
    storage = status.get('storage', {})
    gates = storage.get('gates', {})
    resources = status['resources']
    host, gpu = resources['host'], resources['nvidia']
    def mib(source, key):
        value = (source or {}).get(key)
        return value // 1048576 if isinstance(value, (int, float)) else None

    sample = dict(gates=[name for name in ('hevc', 'photoprism', 'whisper') if gates.get(name, {}).get('active')],
                  active=storage.get('gateway', {}).get('active'),
                  rp=(status['residency'] or {}).get('pocketrisu'),
                  ramMiB=mib(host, 'available_ram_bytes'),
                  commitMiB=mib(host, 'commit_headroom_bytes'),
                  vramMiB=mib(gpu, 'free_bytes'))
    if reason:
        sample['blocked'] = reason
    event.setdefault('admission', []).append(sample)


def choose(body, event):
    status = awac_status(True)
    blocker = admission_blocker(status)
    record_admission(event, status, blocker)
    if blocker:
        return None, blocker
    residency = status['residency']
    need = {'completion'}
    if body.get('tools'):
        need.add('tools')
    if any(m.get('images') or (isinstance(m.get('content'), list) and any(
            p.get('type') == 'image_url' for p in m['content'])) for m in body['messages']):
        need.add('vision')
    # These are local metadata reads for an already resident model.
    with httpx.Client(base_url=OLLAMA_LOOPBACK, trust_env=False, timeout=httpx.Timeout(4, connect=2)) as client:
        def resident():
            status = client.get('/api/ps').raise_for_status().json()
            return {m['name']: m for m in status['models']}, status.get('awac_resident_epoch') is True
        body.pop('awac_resident_epoch', None)
        models, guarded = resident()
        encoding = status['storage']['gates'].get('hevc', {}).get('active')
        if encoding and not guarded:
            return None, 'AWAC busy or reserved'
        def strength(row):
            size = (row.get('details') or {}).get('parameter_size', '')
            match = re.fullmatch(r'(\d+(?:\.\d+)?)B', size, re.I)
            if match:
                return float(match[1])
            return {MODELS['27b']: 27, MODELS['4b']: 4}.get(row['name'], 0)

        for row in sorted(models.values(), key=strength, reverse=True):
            name = row['name']
            if game_mode and name != MODELS['4b']:
                continue
            if encoding and name != MODELS['27b']:
                continue
            if name != MODELS['4b']:
                if residency['state'] != 'loaded' or not residency['desired']:
                    continue
                if name == MODELS['27b'] and residency.get('pocketrisu'):
                    continue
                if name not in MODELS.values() and (not guarded or not strength(row)):
                    continue
                expiry = datetime.fromisoformat(row['expires_at'])
                if (expiry - datetime.now(timezone.utc)).total_seconds() < REQUEST_SECONDS:
                    continue
            candidate = body
            context = row['context_length']
            if not fits_context(body, context, 'vision' in need):
                # Native chat reserves the configured maximum even for short tool calls.
                # Bound only this request. Never drop messages, policies or schemas.
                if name != MODELS['4b'] or 'vision' in need or not event.get('native'):
                    continue
                requested = body.get('options', {}).get('num_predict')
                if requested is not None and (type(requested) is not int or not 0 < requested < context):
                    continue
                available = split_budget(body, context, event)
                if available < min(requested or 512, 512):
                    continue
                candidate = {**body, 'options': {**body.get('options', {}),
                                                 'num_predict': min(available, requested or 8192)}}
            info = client.post('/api/show', json={'model': name}).raise_for_status().json()
            if not need.issubset(info['capabilities']):
                continue
            current, supported = resident()
            if current.get(name) == row and supported == guarded:
                if candidate is not body:
                    body['options'] = candidate['options']
                    event['outputBudget'] = body['options']['num_predict']
                if guarded:
                    body['awac_resident_epoch'] = row['residency_epoch']
                return row, None
    return None, 'no compatible resident model with sufficient context and lease time'


def galaxy_reply(body):
    # Return ordinary tool calls. OpenClaw still authorizes and runs every action.
    if body.get('tool_choice') or not any(
            isinstance(t, dict) and (t.get('function') or {}).get('name') == 'galaxy_control'
            for t in body.get('tools') or []):
        return
    messages = body['messages']
    start = next((i for i in reversed(range(len(messages))) if messages[i].get('role') == 'user'), None)
    if start is None:
        return
    user = messages[start]
    steps = messages[start+1:]
    if steps:
        last = steps[-1]
        if last.get('role') != 'tool' or last.get('tool_name') != 'galaxy_control':
            return
        try:
            content = last.get('content')
            result = json.loads(content.removeprefix('[tool error] ') if isinstance(content, str) else content)
        except (ValueError, TypeError):
            return 'Galaxy control stopped. I couldn’t verify the last action.'
        if not isinstance(result, dict):
            return
        state = result.get('state')
        if result.get('error') == 'Use a signed-in OpenClaw chat.':
            return 'Galaxy control requires a signed-in owner chat. No action was sent to your phone.'
        if state == 'locked':
            return 'Unlock your Galaxy first.'
        if state == 'wrong_app' or 'Wrong foreground app' in str(result.get('error', '')):
            return 'The requested app isn’t in front on your Galaxy. I stopped before sending input.'
        if result.get('status') == 'error' or result.get('retry') is False or state in (
                'failed', 'unavailable', 'unconfirmed', 'out_of_bounds'):
            return 'Galaxy control couldn’t verify the last step. I stopped without retrying it.'
        if len(steps) >= 4 and steps[-3].get('role') == 'tool' and steps[-3].get('tool_name') == 'galaxy_control':
            calls = steps[-2].get('tool_calls') or []
            prior = steps[-4].get('tool_calls') or []
            if (len(calls) == len(prior) == 1 and calls[0].get('function') == prior[0].get('function')
                    and state in ('ready', 'controls', 'found', 'not_found', 'ambiguous')
                    and last.get('content') == steps[-3].get('content')):
                return 'The same Galaxy check returned no new information. I stopped there.'
    text = user.get('content')
    if user.get('images') or not isinstance(text, str):
        return
    match = re.fullmatch(
        r'(?:please )?(?:open|launch|start) (?:the |my )?(?:samsung )?calculator(?: app)? '
        r'on (?:my |the )?(?:phone|galaxy|android)(?: and|,| then)? (?:do|calculate|enter|compute) '
        r'([0-9]+(?: *[+*/×÷−-] *[0-9]+)+)[.!?]?', text.strip(), re.I)
    if not match:
        return
    expression = match[1].translate(str.maketrans('×÷−', '*/-', ' '))
    if len(expression) > 32:
        return
    package = 'com.sec.android.app.popupcalculator'
    if not steps:
        return {'action': 'open', 'package': package}
    calls = steps[-2].get('tool_calls') if len(steps) >= 2 else None
    if not calls or len(calls) != 1 or calls[0].get('function', {}).get('name') != 'galaxy_control':
        return
    action = calls[0]['function']['arguments']
    if (len(steps) == 2 and action == {'action': 'open', 'package': package}
            and state == 'verified' and result.get('foreground') == package):
        return {'action': 'calculate', 'package': package, 'expression': expression}
    if (action == {'action': 'calculate', 'package': package, 'expression': expression}
            and state == 'verified' and re.fullmatch(r'[-−]?[0-9]+(?:[,.][0-9]+)*', str(result.get('display', '')))):
        return 'Your Galaxy calculator shows ' + str(result['display']) + '.'
    return 'I couldn’t verify the calculation on your Galaxy.'


def omit_inactive_voice_tools(body):
    # turns.mjs blocks every action for this two-message voice prompt.
    messages = body['messages']
    if (isinstance(body.get('tools'), list) and len(messages) == 2
            and messages[0].get('role') == 'system'
            and messages[1].get('role') == 'user'
            and isinstance(messages[0].get('content'), str)
            and messages[0]['content'].startswith('Answer directly without using tools or taking actions. ')):
        return len(body.pop('tools'))
    # The Side button adds this hint only after resolving installed launcher packages.
    # Keep discovery available. A search or other non-phone tool restores the full
    # catalog on the next model call, without changing gateway authorization.
    tools = body.get('tools')
    if not isinstance(tools, list) or body.get('tool_choice') or not any(
            m.get('role') == 'system' and isinstance(m.get('content'), str)
            and ' Installed app packages matching the request: ' in m['content'] for m in messages):
        return 0
    for message in messages:
        calls = message.get('tool_calls') or []
        if not isinstance(calls, list):
            return 0
        for call in calls:
            fn = call.get('function') if isinstance(call, dict) else None
            if not isinstance(fn, dict) or fn.get('name') != 'galaxy_control':
                return 0
    keep = {'galaxy_control', 'tool_search', 'tool_describe', 'dispatch_action'}
    if not all(isinstance(t, dict) and isinstance(t.get('function'), dict)
               and isinstance(t['function'].get('name'), str) for t in tools):
        return 0
    if keep.issubset(t['function'].get('name') for t in tools):
        body['tools'] = [t for t in tools if t['function'].get('name') in keep]
        return len(tools) - len(body['tools'])
    return 0


async def bounded_voice_list(first, chunks, limit):
    # Publish complete names, then close the upstream stream at the requested count.
    buffer = first
    pending = ''
    seen = set()
    while buffer:
        lines = buffer.split(b'\n')
        buffer = lines.pop()
        for line in lines:
            if not line.strip():
                continue
            frame = json.loads(line)
            if frame.get('error'):
                yield line + b'\n'
                return
            message = frame.setdefault('message', {'role': 'assistant'})
            items = re.split(r'[,\n]', pending + message.get('content', ''))
            pending = '' if frame.get('done') else items.pop()
            text = ''
            for item in items:
                name = re.sub(r'^\d+[.)]\s*', '', item.strip()).rstrip('.')
                if not name or name.casefold() in seen:
                    continue
                text += (', ' if seen else '') + name
                seen.add(name.casefold())
                if len(seen) == limit:
                    frame.update(done=True, done_reason='stop')
                    break
            if text or frame.get('done'):
                message['content'] = text
                yield json.dumps(frame).encode() + b'\n'
            if frame.get('done'):
                return
        chunk = await anext(chunks, None)
        if chunk is None:
            if not buffer:
                return
            chunk = b'\n'
        buffer += chunk


def record_inference_metrics(event, tail):
    # Native streams end in a JSON record with timings in nanoseconds.
    try:
        result = json.loads(tail.rstrip().rsplit(b'\n', 1)[-1])
    except (ValueError, RecursionError):
        return
    if not isinstance(result, dict) or result.get('done') is not True:
        return
    for key, label in [('load_duration', 'loadMs'), ('prompt_eval_duration', 'promptMs'),
                       ('eval_duration', 'generationMs'), ('prompt_eval_count', 'inputTokens'),
                       ('eval_count', 'outputTokens')]:
        value = result.get(key)
        if type(value) is int and 0 <= value < 2**63:
            event[label] = round(value / 1_000_000) if label.endswith('Ms') else value


async def chat(request):
    global assistant_stream
    owner = next((k for k, v in keys.items()
                  if hmac.compare_digest(request.headers.get('authorization', '').encode(), v.encode())), None)
    native = request.url.path == '/api/chat'
    if not owner or (native and owner != 'assistant'):
        return JSONResponse({'error': {'message': 'unauthorized'}}, 401)
    start = time.monotonic()
    event = dict(id=uuid.uuid4().hex, owner=owner, time=time.time())
    def finish(result):
        event.update(result=result, ms=round((time.monotonic()-start)*1000))
        log.info(json.dumps(event))
    def fail(msg, code=503):
        finish(msg)
        return JSONResponse({'error': {'message': msg, 'id': event['id']}}, code)
    try:
        body = await request.json()
        if (body.get('model') != 'assistant' or not isinstance(body.get('messages'), list)
                or not all(isinstance(m, dict) for m in body['messages'])):
            return fail('invalid request', 400)
        if native:
            body.pop('keep_alive', None)  # Runner lifetime belongs to AWAC.
            body.pop('truncate', None)
            body.pop('shift', None)
            if not isinstance(body.get('think'), bool):
                body['think'] = False
            if not isinstance(body.get('options', {}), dict):
                return fail('invalid options', 400)
            event['native'] = True
            limit = body.get('options', {}).pop('voice_list_limit', None)
            if limit is not None and (type(limit) is not int or not 1 <= limit <= 999):
                return fail('invalid voice list size', 400)
            if omitted := omit_inactive_voice_tools(body):
                event['inactiveVoiceTools'] = omitted
            reply = galaxy_reply(body)
            if reply:
                message = {'role': 'assistant', 'content': reply if isinstance(reply, str) else ''}
                if isinstance(reply, dict):
                    message['tool_calls'] = [{'function': {'name': 'galaxy_control', 'arguments': reply}}]
                event['local'] = 'galaxy'
                finish('ok')
                frame = dict(model='assistant', created_at=datetime.now(timezone.utc).isoformat(),
                             message=message, done=True, done_reason='stop')
                if body.get('stream', True):
                    return Response(json.dumps(frame)+'\n', media_type='application/x-ndjson')
                return JSONResponse(frame)
        set_reply_language(body['messages'])
        if owner == 'desktop':
            event['shortenedResults'] = bound_desktop_results(body['messages'])
    except (ValueError, AttributeError):
        return fail('invalid JSON', 400)
    try:
        ticket = await admit(request)
    except TimeoutError:
        return fail('assistant queue timeout', 429)
    except ConnectionAbortedError:
        return fail('cancelled in queue', 499)
    if ticket is None:
        return fail('assistant busy', 429)
    event.update(queueMs=round((time.monotonic()-start)*1000))
    client = httpx.AsyncClient(trust_env=False, timeout=160)
    async def release():
        try:
            await client.aclose()
        finally:
            leave(ticket)
    streaming = False
    try:
        # Only retry preflight. Never replay a submitted inference request.
        deadline = min(start + WAIT_SECONDS, time.monotonic() + 5)
        for attempt in range(7):
            row, reason = await asyncio.to_thread(choose, body, event)
            if row or reason != 'AWAC busy or reserved' or time.monotonic() >= deadline or attempt == 6:
                break
            if event['admission'][-1]['active'] != 1:
                break
            await asyncio.sleep(0.2)
            if await request.is_disconnected():
                return fail('cancelled', 499)
        if not row:
            return fail(reason)
        event['preflightMs'] = round((time.monotonic()-start)*1000) - event['queueMs']
        body['model'] = row['name']
        event.update(model=row['name'], epoch=row['residency_epoch'], guarded='awac_resident_epoch' in body)
        for field in ('store', 'metadata', 'user', 'service_tier', 'reasoning_effort'):
            body.pop(field, None)
        if await request.is_disconnected():
            return fail('cancelled', 499)
        upstream = client.build_request('POST', OLLAMA_LOOPBACK + request.url.path,
            json=body, headers={'X-Request-ID': event['id'], 'X-Owner': owner})
        # Non-streaming clients may disconnect before AWAC sends the first byte.
        async def receive_start():
            # Commit downstream headers only after data arrives. Non-streaming
            # replies must finish before we can report a successful request.
            async with asyncio.timeout(REQUEST_SECONDS - (time.monotonic() - start)):
                response = await client.send(upstream, stream=bool(body.get('stream', native)))
                if response.status_code != 200:
                    return response, None, None
                chunks = response.aiter_bytes()
                first = await anext(chunks, None)
                if not first:
                    raise httpx.RemoteProtocolError('empty AWAC response')
                event['firstByteMs'] = round((time.monotonic()-start)*1000)
                return response, chunks, first

        if native:
            assistant_stream = ticket
        pending = asyncio.create_task(receive_start())
        try:
            while not pending.done():
                await asyncio.wait([pending], timeout=0.25)
                if await request.is_disconnected():
                    return fail('cancelled', 499)
            response, chunks, first = pending.result()
        except (TimeoutError, httpx.TimeoutException):
            return fail('AWAC response timed out', 504)
        except httpx.TransportError:
            return fail('AWAC connection failed', 502)
        finally:
            if not pending.done():
                pending.cancel()
                with suppress(asyncio.CancelledError):
                    await pending
        if response.status_code != 200:
            # Record only categories, never upstream text which can quote private input.
            event.update(status=response.status_code, requestBytes=len(upstream.content),
                         messages=len(body['messages']), tools=len(body.get('tools') or []))
            if response.status_code == 400:
                error = (await response.aread()).lower()
                event['hints'] = [key for key in ('context', 'token', 'too long', 'exceed', 'image',
                    'tool', 'template', 'role', 'unsupported', 'invalid', 'max_tokens', 'temperature',
                    'json', 'parameter', 'prompt', 'input', 'content') if key.encode() in error]
            return fail('AWAC rejected request', response.status_code)
        async def relay():
            async with asyncio.timeout(REQUEST_SECONDS - (time.monotonic() - start)):
                if native and limit and body.get('stream'):
                    async for chunk in bounded_voice_list(first, chunks, limit):
                        yield chunk
                    await response.aclose()
                    event['listLimit'] = limit
                    return
                tail = first[-4096:] if native else b''
                yield first
                async for chunk in chunks:
                    if native:
                        tail = (tail + chunk[-4096:])[-4096:]
                    yield chunk
                if native:
                    record_inference_metrics(event, tail)

        class Relay(StreamingResponse):
            # Also release when downstream disconnects before the first body chunk.
            async def __call__(self, scope, receive, send):
                global assistant_stream
                result = 'cancelled'
                try:
                    await super().__call__(scope, receive, send)
                    if response.is_closed:
                        result = 'ok'
                finally:
                    assistant_stream = None
                    finish(result)
                    try:
                        await response.aclose()
                    finally:
                        await release()

        outgoing = Relay(relay(), media_type=response.headers['content-type'],
                         headers={'X-Request-ID': event['id']})
        streaming = True
        return outgoing
    except Exception as exc:
        return fail(type(exc).__name__)
    finally:
        if not streaming:
            if assistant_stream is ticket:
                assistant_stream = None
            await release()


# The existing admission queue serializes access to a single, pipe-only CPU worker.
speech_worker = None
speech_expiry = None
standby_ready = (None, 0)
playback_until = 0
# Leave more than the measured ~1.3 GiB working set between eviction and preloading.
PRELOAD_MARGIN_MIB = 2560
STANDBY_RETAIN_MIB = 6144
STANDBY_LOAD_MIB = 8192 + PRELOAD_MARGIN_MIB
speech_modes = {'speak': b'S', 'transcribe': b'T', 'listen': b'P', 'listen-start': b'R', 'interrupt': b'I', 'audio': b'A', 'warm': b'W', 'prime': b'K', 'standby': b'B'}


class MemoryStatus(ctypes.Structure):
    _fields_ = [('length', ctypes.c_uint32), ('load', ctypes.c_uint32)] + [
        (name, ctypes.c_uint64) for name in (
            'total', 'available', 'commit_limit', 'commit_available', 'virtual', 'virtual_available', 'extended')]


def idle_headroom_mib():
    memory = MemoryStatus(ctypes.sizeof(MemoryStatus))
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)):
        return 0
    return min(memory.available, memory.commit_available) >> 20


def check_speech_cache(idle_since):
    global speech_expiry
    # This timer exists only between worker requests. A new conversion cancels it.
    headroom = idle_headroom_mib()
    ttl = 300 if headroom >= STANDBY_RETAIN_MIB else 90
    if (game_mode and not speech_line and time.monotonic() >= playback_until
            or headroom < MIN_HEADROOM_MIB or time.monotonic() - idle_since >= ttl):
        unload_speech()
        return
    speech_expiry = asyncio.get_running_loop().call_later(5, check_speech_cache, idle_since)


def unload_speech():
    global speech_worker, speech_expiry, playback_until, standby_ready
    standby_ready = (None, 0)
    playback_until = 0
    if speech_expiry:
        speech_expiry.cancel()
        speech_expiry = None
    if speech_worker and speech_worker.returncode is None:
        speech_worker.stdin.close()  # Release the child interpreter behind the Windows venv launcher.
        with suppress(ProcessLookupError):
            speech_worker.kill()
    speech_worker = None


async def convert_speech(mode, data, *, reuse_only=False):
    global speech_worker, speech_expiry
    if speech_expiry:
        speech_expiry.cancel()
    if not speech_worker or speech_worker.returncode is not None:
        if reuse_only:
            raise ConnectionAbortedError('Speech worker exited')
        speech_worker = await asyncio.create_subprocess_exec(
            ROOT / 'packages/speech/venv/Scripts/python.exe', '-B', Path(__file__).parent.parent / 'voice/synthesize.py',
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS)
    worker = speech_worker
    try:
        worker.stdin.write(speech_modes[mode] + len(data).to_bytes(4, 'little') + data)
        await worker.stdin.drain()
        size = int.from_bytes(await worker.stdout.readexactly(4), 'little')
        output = await worker.stdout.readexactly(size)
    except BaseException:
        unload_speech()
        raise
    speech_expiry = asyncio.get_running_loop().call_later(5, check_speech_cache, time.monotonic())
    return output


async def speech_response(request, mode, data, event):
    task = convert_speech(mode, data, reuse_only=True) if event.get('playback') else convert_speech(mode, data)
    work = asyncio.create_task(task)
    try:
        async with asyncio.timeout(50):
            while not work.done():
                await asyncio.wait([work], timeout=0.25)
                if await request.is_disconnected():
                    event['result'] = 'cancelled'
                    if mode in ('audio', 'speak') and not work.done() and speech_worker:
                        # Consume this phrase's reply before releasing the pipe to the next turn.
                        speech_worker.stdin.write(b'X' + bytes(4))
                        await asyncio.wait([work], timeout=0.65)
                    elif mode == 'interrupt' and not work.done():
                        # Drain the stale recognition frame instead of killing both speech engines.
                        await asyncio.wait([work], timeout=1.0)
                    return Response(status_code=499)
            output = work.result()
    finally:
        if not work.done():
            work.cancel()
        await asyncio.gather(work, return_exceptions=True)
    if not output or (mode == 'speak' and not output.startswith(b'RIFF')):
        return Response(status_code=502)
    event['result'] = 'ok'
    mime = {'speak': 'audio/wav', 'audio': 'application/octet-stream'}.get(mode, 'text/plain')
    return Response(output, media_type=mime)


async def speech(request):
    global playback_until, preload_pending, standby_ready
    if not hmac.compare_digest(request.headers.get('authorization', '').encode(), keys['assistant'].encode()):
        return Response(status_code=401)
    mode = request.path_params['mode']
    if mode not in speech_modes:
        return Response(status_code=404)
    limit = {'transcribe': 3841024, 'listen': 1440960, 'interrupt': 64000}.get(mode, 16000)
    data = bytearray()
    async for part in request.stream():
        if len(data) + len(part) > limit:
            return Response(status_code=413)
        data.extend(part)
    if not data or (mode == 'transcribe' and not data.startswith(b'RIFF')):
        return Response(status_code=400)
    preloading = mode in ('standby', 'warm', 'prime')
    if game_mode and preloading:
        return Response(status_code=204)
    if mode == 'standby':
        # Phone heartbeats are not voice activity. Let the idle timer expire
        # under pressure and reserve space for a cold load before polling AWAC.
        cached = speech_worker is not None and speech_worker.returncode is None
        if idle_headroom_mib() < (STANDBY_RETAIN_MIB if cached else STANDBY_LOAD_MIB):
            return Response(status_code=204)
        # Coalesce phone heartbeats within the five-minute warm TTL. A skipped
        # heartbeat never extends the idle deadline or authorizes a conversion.
        if cached and speech_worker is standby_ready[0] and time.monotonic() < standby_ready[1]:
            return Response(status_code=204)
    stream = assistant_stream if mode == 'prime' else None
    if preloading:
        # Speculative work must never hold either queue while checking capacity.
        if (line and not stream) or speech_line or preload_pending:
            return Response(status_code=204)
        preload_pending = True
        try:
            preload_status = await asyncio.to_thread(awac_status, True)
        except (OSError, RuntimeError, TimeoutError):
            return Response(status_code=204)
        finally:
            preload_pending = False
        if (line and not stream) or speech_line or (stream is not None and stream is not assistant_stream):
            return Response(status_code=204)
    try:
        ticket = await admit(request, speech_line)
    except (TimeoutError, ConnectionAbortedError):
        return Response(status_code=429)
    if ticket is None:
        return Response(status_code=429)
    start = time.monotonic()
    event = dict(owner='speech', operation=mode, id=uuid.uuid4().hex, time=time.time(), result='failed')
    try:
        # Continue a recently admitted CPU reply without queuing behind the next GPU request.
        # Buffered phone playback can outlast the synthesis window. A stop check
        # uses only the resident CPU worker and cannot start one or extend audio admission.
        if ((mode == 'interrupt' or (mode == 'audio' and start < playback_until))
                and speech_worker is not None and speech_worker.returncode is None):
            if idle_headroom_mib() < MIN_HEADROOM_MIB:
                unload_speech()
                event['result'] = 'memory pressure'
                return Response(status_code=503)
            event.update(warm=True, playback=True)
            return await speech_response(request, mode, data, event)
        # A spoken stop must be recognized before the ongoing answer finishes.
        if mode in ('listen', 'listen-start', 'interrupt', 'audio', 'transcribe'):
            stream = assistant_stream
        try:
            gate = None if stream or preloading else await admit(request)
        except (TimeoutError, ConnectionAbortedError):
            return Response(status_code=429)
        if gate is None and not stream and not preloading:
            return Response(status_code=429)
        try:
            # AWAC can still be releasing the last model stream when the next phrase arrives.
            for attempt in range(3):
                if preloading:
                    if game_mode or (line and not stream) or len(speech_line) > 1:
                        return Response(status_code=204)
                    status = preload_status
                else:
                    status = await asyncio.to_thread(awac_status, True)
                reason = admission_blocker(status, own_stream=stream is not None and stream is assistant_stream,
                                           requested_speech=not preloading)
                if reason or mode != 'standby':
                    record_admission(event, status, reason)
                if reason != 'AWAC busy or reserved' or mode not in ('audio', 'listen') or attempt == 2:
                    break
                if await request.is_disconnected():
                    event['result'] = 'cancelled'
                    return Response(status_code=499)
                event['admissionRetries'] = attempt + 1
                await asyncio.sleep(0.12)
            resources = status['resources']
            host = resources['host']
            if host is None or resources['nvidia'] is None or status['residency'] is None:
                event['result'] = 'AWAC telemetry unavailable'
                return Response(status_code=204 if preloading else 503)
            available = min(host['available_ram_bytes'], host['commit_headroom_bytes']) >> 20
            warm = speech_worker is not None and speech_worker.returncode is None
            if preloading:
                utilization = resources['nvidia']['gpu_utilization_pct']
                residency = status['residency']
                # A resident non-RP model already paid its loading cost.
                threshold = MIN_HEADROOM_MIB if loaded_non_rp(residency) else max(4096, residency['rp_ram_reserve_mib'] + 768)
                if not warm:
                    threshold += PRELOAD_MARGIN_MIB
                if mode == 'standby':
                    # The worker can expire while the telemetry request is in flight.
                    threshold = max(threshold, STANDBY_RETAIN_MIB if warm else STANDBY_LOAD_MIB)
                if available < MIN_HEADROOM_MIB:
                    unload_speech()
                if (reason or available < threshold
                        or (mode == 'standby' and (utilization is None or utilization >= 70))):
                    event['result'] = reason or 'preload deferred'
                    return Response(status_code=204)
        finally:
            if gate:
                leave(gate)
        if reason:
            # A busy gateway should not evict a healthy idle CPU recognizer.
            if reason != 'AWAC busy or reserved' or available < MIN_HEADROOM_MIB:
                unload_speech()
            event['result'] = reason
            return Response(status_code=503)
        event['warm'] = warm
        result = await speech_response(request, mode, data, event)
        if mode == 'standby' and result.status_code == 200:
            standby_ready = (speech_worker, time.monotonic() + 150)
        if mode == 'audio' and result.status_code == 200:
            playback_until = time.monotonic() + 12
        return result
    except (OSError, TimeoutError, asyncio.IncompleteReadError):
        return Response(status_code=503)
    finally:
        leave(ticket, speech_line)
        event.update(ms=round((time.monotonic()-start)*1000))
        log.info(json.dumps(event))


async def health(request):
    return JSONResponse({'status': 'busy' if line else 'up', 'gaming': game_mode, 'waiting': max(0, len(line)-1),
                         'speech': 'busy' if speech_line else 'up', 'speechWaiting': max(0, len(speech_line)-1),
                         'speechCached': speech_worker is not None and speech_worker.returncode is None,
                         'speechFloorMiB': MIN_HEADROOM_MIB})


def restore_action(profile):
    if profile['target'] == 'rp' and profile.get('draft') in range(5):
        draft = profile['draft']
        return 'residency-load-rp' + (f'-mtp{draft}' if draft else '')
    if profile['target'] == 'large' and profile['context'] in (65536, 131072):
        return f"residency-load-{profile['context']//1024}k"


UPDATE_LOCK = Path(r'D:\Docker\Maintenance\WUD-Custom-Updates\managed-update.lock')


def gaming_step(playing, saved):
    previous = saved
    status = awac_status(True)
    blocker = admission_blocker(status, requested_speech=True)
    profile = status['residency']
    if (not profile or not profile.get('can_change') or profile.get('pressure_hold')
            or (blocker and not (playing and blocker == 'memory pressure'))
            or any(g['active'] for g in status['storage']['gates'].values())):
        return saved
    if playing:
        if profile['state'] == 'unloaded':
            return saved or 'normal'
        if profile['state'] != 'loaded':
            return saved
        saved = saved or restore_action(profile)
        if not saved:
            return None
        action = 'residency-unload'
    else:
        # A new user-selected profile supersedes our saved choice.
        if profile['state'] == 'loaded' or saved == 'normal':
            return None
        if profile['state'] != 'unloaded' or not saved:
            return saved
        host = status['resources']['host']
        restore_mib = 2048 if saved.startswith('residency-load-rp') else 6144
        if min(host['available_ram_bytes'], host['commit_headroom_bytes']) < restore_mib * 1048576:
            return saved
        action = saved
    # Avoid queueing a switch behind WUD. AWAC still acquires the real exclusive lock.
    try:
        with UPDATE_LOCK.open('rb'):
            pass
    except PermissionError:
        return previous
    result = _request('AWAC-Production', action, timeout=10)
    if not result.get('accepted'):
        raise RuntimeError('AWAC declined gaming transition')
    log.info(json.dumps(dict(time=time.time(), gaming=playing, action=action, restore=saved)))
    return saved


game_mode = False
WHISPER_PAUSE = Path(r'C:\ProgramData\HomeLab\AWAC\gaming-whispersubs-pause.json')


def game_display(playing):
    import win32api
    import win32con
    marker = ROOT / 'state' / 'gaming-display.txt'
    if playing:
        device = win32api.GetMonitorInfo(win32api.MonitorFromWindow(0, 1))['Device']
    elif marker.exists():
        device = marker.read_text()
    else:
        return
    mode = win32api.EnumDisplaySettings(device, -1)
    if playing and mode.DisplayFrequency != 100:
        return
    if not playing and mode.DisplayFrequency != 60:
        marker.unlink()
        return
    mode.DisplayFrequency = 60 if playing else 100
    mode.Fields = win32con.DM_DISPLAYFREQUENCY
    if win32api.ChangeDisplaySettingsEx(device, mode, win32con.CDS_TEST) != 0:
        raise RuntimeError('Unsupported refresh rate')
    if playing:
        marker.write_text(device)
    if win32api.ChangeDisplaySettingsEx(device, mode, 0) != 0:
        raise RuntimeError('Refresh rate change failed')
    if not playing:
        marker.unlink()


def run_game_task():
    subprocess.run([r'C:\Windows\System32\schtasks.exe', '/Run', '/TN',
                    r'\HomeLab\Applications\AWAC\ReleaseGamingMemory'],
                   capture_output=True, check=True, timeout=8, creationflags=subprocess.CREATE_NO_WINDOW)


def sync_subtitles(paused):
    resume = ROOT / 'state' / 'whisper-resume.txt'
    if not paused and not resume.exists():
        return
    with accounts.http('jellyfin') as client:
        tasks = accounts.authenticated_request('jellyfin', client, 'GET', 'ScheduledTasks', None, None)
        task = next(t for t in tasks.raise_for_status().json() if t.get('Key') == 'WhisperSubsGenerator')
        path = 'ScheduledTasks/Running/' + task['Id']
        if paused:
            if task['State'] == 'Running':
                accounts.authenticated_request('jellyfin', client, 'DELETE', path, None, None).raise_for_status()
                resume.write_text(task['Id'])
        elif task['Id'] == resume.read_text() and task['State'] in ('Idle', 'Running'):
            if task['State'] == 'Idle':
                accounts.authenticated_request('jellyfin', client, 'POST', path, None, None).raise_for_status()
            resume.unlink()


async def watch_whisper():
    previous = None
    while True:
        try:
            profile = await asyncio.to_thread(awac_residency_progress)
            large = profile['state'] == 'loaded' and profile['profile'] == 'large'
            paused = WHISPER_PAUSE.exists()
            # AWAC removes its receipt only after the worker is healthy and admission is open.
            await asyncio.to_thread(sync_subtitles, large or paused)
            if large != previous and large != paused and not game_mode:
                await asyncio.to_thread(run_game_task)
            previous = large
        except Exception as exc:
            log.warning(json.dumps(dict(time=time.time(), whisperSyncError=type(exc).__name__)))
        await asyncio.sleep(10)


async def watch_game():
    global game_mode
    import win32ts
    priority = GamePriority(ROOT / 'state')
    pending = ROOT / 'state' / 'gaming-restore.txt'
    saved = pending.read_text().strip() if pending.exists() else None
    if saved and not re.fullmatch(r'residency-load-(?:rp(?:-mtp[1-4])?|64k|128k)', saved):
        saved = None
    display_state = task_state = None
    next_profile_check = 0
    last_seen = time.monotonic() if saved else float('-inf')
    while True:
        delay = 3
        try:
            processes = win32ts.WTSEnumerateProcesses(None, 1, 0)
            games = priority.games(processes)
            playing = bool(games)
            try:
                priority.update(processes, games)
            except Exception:
                log.exception('WuWa background priority update failed')
            if display_state != playing:
                try:
                    game_display(playing)
                    display_state = playing
                except Exception:
                    log.exception('WuWa refresh rate change failed')
            if playing:
                last_seen = time.monotonic()
            # AWAC already handles solo 4B scaling. Only move an idle large profile.
            game_mode = playing or time.monotonic() - last_seen < 15
            paused = WHISPER_PAUSE.exists()
            if not playing and task_state is not False:
                if paused:
                    await asyncio.to_thread(run_game_task)
                task_state = False
                next_profile_check = 0
            if playing and task_state is not True and not line and not speech_line:
                # Let AWAC finish its 4B handoff before the pause task takes the update lock.
                previous = saved
                saved = await asyncio.to_thread(gaming_step, True, saved)
                if saved and saved != 'normal' and saved != previous:
                    pending.write_text(saved)
                if saved and (paused or (await asyncio.to_thread(awac_residency_progress))['state'] == 'unloaded'):
                    if not paused:
                        await asyncio.to_thread(run_game_task)
                    task_state = True
            if not game_mode and saved and not paused and not line and not speech_line and time.monotonic() >= next_profile_check:
                saved = await asyncio.to_thread(gaming_step, False, saved)
                if saved:
                    next_profile_check = time.monotonic() + 30
                else:
                    pending.unlink(missing_ok=True)
        except Exception as exc:
            log.warning(json.dumps(dict(time=time.time(), gamingError=type(exc).__name__)))
            delay = 15
        await asyncio.sleep(delay)


KUMA_QUERY = """
SELECT m.id FROM monitor m WHERE m.active=1 AND m.type='push'
AND (SELECT status FROM heartbeat WHERE monitor_id=m.id ORDER BY time DESC LIMIT 1) IN (0,2)
"""
KUMA_TASKS = {118: r'\HomeLab\Applications\Assistant\CheckHealth',
              86: r'\HomeLab\AI\Ollama\VerifyInferenceReadiness'}


def recheck_kuma():
    # Query through the container so SQLite shares Kuma's WAL locking environment.
    result = subprocess.run([r'C:\Program Files\Docker\Docker\resources\bin\docker.exe',
                             'exec', 'local-uptime-kuma', 'sqlite3', '-readonly', '/app/data/kuma.db',
                             KUMA_QUERY], capture_output=True, check=True, timeout=8,
                            creationflags=subprocess.CREATE_NO_WINDOW)
    down = {int(row) for row in result.stdout.splitlines()}
    tasks = {task for key, task in KUMA_TASKS.items() if key in down}
    if down.difference(KUMA_TASKS):
        config = Path(r'D:\Docker\Maintenance\Kuma-Collectors\monitors.json')
        if any(int(m['monitor_id']) in down for m in json.loads(config.read_bytes())['monitors']):
            tasks.add(r'\HomeLab\Monitoring\Kuma\CollectHealth')
    # Only the original probes can send a heartbeat. Never replay operational jobs.
    for task in tasks:
        subprocess.run([r'C:\Windows\System32\schtasks.exe', '/Run', '/TN', task],
                       capture_output=True, check=True, timeout=8, creationflags=subprocess.CREATE_NO_WINDOW)


async def watch_kuma():
    while True:
        try:
            await asyncio.to_thread(recheck_kuma)
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
            log.warning(json.dumps(dict(time=time.time(), kumaCheckError=type(exc).__name__)))
        await asyncio.sleep(60)


@asynccontextmanager
async def lifespan(app):
    tasks = [asyncio.create_task(watch()) for watch in (watch_game, watch_kuma, watch_whisper)]
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


if __name__ == '__main__':
    if sys.argv[1:] == ['--awac-maintenance']:
        print(json.dumps(planned_awac_maintenance()))
        sys.exit(0)
    if sys.argv[1:] == ['--status']:
        print(json.dumps(capacity()))
        sys.exit(0)
    from startup_limit import check_restarts
    check_restarts('Router', ROOT / 'logs')
    keys = {owner: 'Bearer ' + (ROOT / 'state' / f'{owner}.key').read_text().strip()
            for owner in ('assistant', 'desktop')}
    log.addHandler(RotatingFileHandler(ROOT / 'logs/router.jsonl', maxBytes=1048576, backupCount=4))
    app = Starlette(lifespan=lifespan, routes=[Route('/v1/chat/completions', chat, methods=['POST']),
                            Route('/api/chat', chat, methods=['POST']),
                            Route('/v1/speech/{mode}', speech, methods=['POST']), Route('/health', health)])
    uvicorn.run(app, host='127.0.0.1', port=18791, access_log=False, proxy_headers=False, log_config=None)
