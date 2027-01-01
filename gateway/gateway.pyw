"""Run the gateway without a console and bind its lifetime to the scheduled task."""
import os
from pathlib import Path
import subprocess
import sys

import win32api
import win32job
from node_runtime import gateway_node
from startup_limit import check_restarts

root = Path(os.environ.get('ASSISTANT_ROOT', 'D:/AI/Assistant'))
check_restarts('Gateway', root / 'logs')
state = root / 'state'
job = win32job.CreateJobObject(None, f"OpenClaw-{os.getpid()}")
kind = win32job.JobObjectExtendedLimitInformation
limits = win32job.QueryInformationJobObject(job, kind)
limits['BasicLimitInformation']['LimitFlags'] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
win32job.SetInformationJobObject(job, kind, limits)
win32job.AssignProcessToJobObject(job, win32api.GetCurrentProcess())
env = dict(os.environ, OPENCLAW_HOME=str(root), OPENCLAW_STATE_DIR=str(state),
           OPENCLAW_GATEWAY_TOKEN=(state / 'gateway.key').read_text().strip(),
           AWAC_ASSISTANT_KEY=(state / 'assistant.key').read_text().strip())
skills = root / 'packages/skills'
env['PATH'] = os.pathsep.join([str(skills / 'bin'), str(skills / 'python/Scripts'),
                              env['PATH'], str(skills / 'node_modules/.bin'),
                              r'D:\AI\OpenCode\Runtime\node_modules\.bin',
                              str(Path(env['LOCALAPPDATA']) / 'Programs/Obsidian')])
command = [gateway_node(root / 'packages/HomeLink'), '--memory-saver-mode',
           root / 'runtime/node_modules/openclaw/openclaw.mjs', 'gateway', 'run']
# OpenClaw keeps its own rotating file logs.
sys.exit(subprocess.call(command, env=env, cwd=root, creationflags=subprocess.CREATE_NO_WINDOW,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
