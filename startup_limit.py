"""Limit Task Scheduler exit-triggered starts separately for each assistant service."""
from pathlib import Path
import time

import win32evtlog as events


def check_restarts(role, logs):
    # Event triggers can start a new task even after RestartOnFailure is exhausted.
    # Only count the exit codes in register.ps1. Stop-ScheduledTask reports 2147943691.
    exits = "Data[@Name='ResultCode']='4294967295'"
    if role == 'Gateway':
        exits += " or Data[@Name='ResultCode']='0'"
    query = (r"*[System[EventID=201 and TimeCreated[timediff(@SystemTime) <= 900000]] "
             rf"and EventData[Data[@Name='TaskName']='\HomeLab\Applications\Assistant\Start{role}' "
             f"and ({exits})]]")
    remaining = 6
    try:
        handle = events.EvtQuery('Microsoft-Windows-TaskScheduler/Operational',
                                 events.EvtQueryChannelPath | events.EvtQueryReverseDirection, query)
        while remaining:
            batch = events.EvtNext(handle, remaining)
            if not batch:
                return
            remaining -= len(batch)
        reason = 'five exit-triggered restarts exhausted in 15 minutes'
    except events.error as exc:
        # A disabled event channel cannot trigger a restart storm. Still allow logon.
        reason = f'could not read task history ({exc.winerror})'
    try:
        (Path(logs) / f'{role}-startup.log').write_text(f'{time.ctime()} {reason}\n', encoding='utf-8')
    except OSError:
        pass
    if not remaining:
        # Neither event trigger matches this code.
        raise SystemExit(75)
