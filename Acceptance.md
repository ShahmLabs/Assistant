# Acceptance report, 21 December 2026

Partial deployment on Windows 11 Pro, RTX 3090 24 GiB. Host-local tests only. No PC reboot, forced model swap, failure injection into AWAC or interruption of Tailscale or other workloads.

| Check | Observation |
| --- | --- |
| Default inference | OpenClaw responded through AWAC using qwen3.5:4b-q4_K_M. Runtime metadata identifies Q8_0 weights with 32K context. No additional model server. |
| Memory | Initial conversation took 5.98 s. First post-restart recall was irrelevant. Two subsequent recall attempts across restarts returned the original phrase. Conversation persistence confirmed. Semantic recall reliability remains unproven. |
| Proactive and scheduled | One-minute isolated automation returned SCHEDULE OK in 6.755 s. Removed test job. Real two-hour idle check with explicitly empty scratch finished in 32 ms without inference. No phone delivery. |
| Browser | Managed Windows headless shell rejected. Full Chromium build 1248 opened example.com, returned an accessibility snapshot and stopped. A subsequent agent run opened the Example Domain tab in 14.595 s. The agent called the title a heading, which the snapshot did not establish. |
| MCP | The owner started the native app after automatic review blocked the launch. OpenClaw delegated a complete read-only Calculator task via run_task in 25.448 s. The result was display value 0. Direct MCP inspection separately found the same value and five named controls, plus a PNG of the Calculator window in 4.599 s. The image was not retained. |
| Desktop safety | Input paused inspection. A second concurrent begin was refused as busy. The first approval attempt timed out. The owner later supplied a screenshot showing 7 + 2 = 9 in Calculator. Typing, mouse clicks, window changes and visual fallback actions remain unverified. A fresh MCP client can report idle while the app is busy. |
| Routing policy | Four offline regression tests cover 27B preference, expired leases, split-context limits, capability fallback and workload deferral. They do not exercise a real 27B transition. |
| Vision | An actual 128 px icon sent via the desktop API credential returned HTTP 200 and a color answer in 21.12 s. This proves image request processing only. |
| Availability | Both limited tasks running after migration and both listener processes have zero main window handles. Gateway ready after database startup inspection. Restarting the task was treated as unexpected termination. The original task left a forcibly terminated router offline for 85.4 s. With the final event trigger a new listener recovered automatically in 13.7 s. The gateway stayed ready and the AWAC epoch remained 682. The first gateway kill returned status 0 and required manual recovery. After correcting the trigger the gateway listened at 27 s, became ready at 35 s and recalled the original test phrase. Logon after reboot remains untested. |
| Android | Version 2026.12.100 first used limited access. After resetting the Galaxy pairing with owner approval, the same device obtained operator.admin. Both approval queues were empty. Both roles reconnected using device tokens. A Windows gateway invocation of device.status passed. The phone acknowledged a system notification request in 2.775 s including CLI startup. The owner confirmed mobile connectivity and use. Screen delivery and mobile chat latency remain unmeasured. |
| Access | Existing five Serve TCP entries unchanged. HTTPS health passed at the MagicDNS address from the PC. An unauthenticated WebSocket connection returned NOT_PAIRED / DEVICE_IDENTITY_REQUIRED. Unauthorized local inference returned 401. |
| Contention | Overlapping request got 429. Disconnect released the adapter slot and produced a cancellation log. GPU cancellation completion, model failure, priority conflicts, 27B residency and live contention with other workloads were not exercised. |
| Overlay | Single-bar release installed. TypeScript, 656 web UI tests and the native hide-policy test passed. Chromium showed the full reply, hid it after five seconds and showed the mascot at ten seconds. After correcting early hover initialization, both demo and installed builds started. Live MCP begin and finish completed without actions. Live fullscreen, right-click menus, flight, native scaling and post-install real input remain unverified. |
| Obsidian | Both MCP servers passed doctor. A direct MCP client listed the three Obsidian tools and searched the vault. Two notes were visible. A temporary vault verified creation, reading, search, overwrite rejection, traversal rejection and private directory rejection. The offline-only CLI probe refused while the gateway was online. A live agent session exposed the note tools and returned zero matches and a normal Markdown link in 7.177 s. Native Android rendering remains unverified. |
| Local voice | Talk catalog reports speech and transcription ready. A talk.speak call produced a 102100-byte RIFF response. Native split speech is enabled, with no realtime speech-to-speech provider. Gateway CLI generated a 106946-byte WAV with the local Windows voice. OpenClaw transcribed it correctly. A second two-sentence sample verified the recognizer did not stop at the first pause. No microphone capture or phone playback test. |
| Security | OpenClaw audit reported 0 critical, 0 warning and 1 informational finding. npm audit still reported 3 high and 14 moderate after compatible remediation. High findings include bundled npm, tar and undici. No forced downgrade. This is not a comprehensive injection, privilege or dependency assessment. |
| Recovery | Local backup verified. Browser cache databases were archived as opaque files without individual SQLite integrity checks. Private data and keys excluded from handoff. Restored 307 entries to a separate staging folder. The SQLite inventory and agent database integrity check passed, and the restored workspace instructions matched. No reboot test. |

## Measurements

Point samples include unrelated activity. Working sets sum matching process RSS and can double-count shared pages. Browser closed for idle and text inference samples. The existing 4B runner stayed at residency epoch 682 in all observations, with no observed reload. AWAC already kept this model resident before installation.

| Sample | Host RAM used MiB | Assistant working sets MiB | VRAM used MiB | CPU | GPU |
| --- | ---: | ---: | ---: | ---: | ---: |
| Before | 21672 | 0 | 9648 | 8% | 21% |
| Idle | 25947 | 1186 | 9829 | 11% | 4% |
| Generating | 26247 | 1305 | 9857 | 36% | 89% |

Streaming first model token including reasoning took 0.780 s. The 512-token cap was reached in 4.961 s without a visible text delta, about 122 generated tokens/s after the first token. The later 900-token nonstreaming request took 8.061 s. Android tailnet ping took 10 ms. This is network latency only.

## Remaining dependencies

The Galaxy now has full gateway access. A separate node request matched the phone and was approved. Mobile data, push delivery, voice, wake word, permission boundaries and cancellation need physical testing. The PC uses its installed Windows speech engine. Kuma was in manual maintenance and no authorized monitor creation interface was available. No Kuma monitor was created. The independent CheckHealth task recorded a gateway outage and subsequent recovery. Both notification runs returned success. Whether Windows displayed the notifications was not independently confirmed. WUD monitors containers and these processes are native. Use health.ps1 for local checks. Review the model handoff limitation and desktop startup procedure in README.md before relying on unattended work.
