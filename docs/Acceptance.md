# Acceptance report, 21–23 December 2026

## Galaxy recovery, second boot on 23 December

**Passed with USB attached for observation.** Both Termux copies matched the updated script in 080cbde. The second physical reboot started at 00:40:19. Tailscale started at 00:41:23. Termux:Boot and Galaxy Recovery received their broadcasts at 00:42:24. Termux started at 00:42:25, encrypted Wireless debugging was active by 00:42:33 and the paired node reconnected at 00:42:36. Android reported NodeForegroundService alongside the notification listener. No app launch, scheduled job or debugging toggle was triggered manually after this reboot. The first unlock was manual. The assistant app appeared on screen.

## Galaxy recovery, 23 December at 00:37

**Automatic recovery failed on the first physical reboot.** The wireless reboot began at 00:25:49. After One UI optimized apps and the owner unlocked the phone, USB diagnostics confirmed a new boot and validated Wi-Fi. Android started OpenClaw’s notification listener at 00:28:59 and the Galaxy Recovery and Termux boot receivers around 00:30:10. Tailscale was offline. The Termux job was waiting and the OpenClaw node service was absent.

With approval, Tailscale became the Always-on VPN with lockdown off. A Wi-Fi debugging trust prompt appeared and wireless debugging returned. The owner approved battery exemptions for Termux and Termux:Boot. Android marked the job ready but kept batching it. Manually running the ready job started the Python controller and ADB. The controller checks only the OpenClaw process, which already existed for notifications. Opening OpenClaw manually started NodeForegroundService and restored the gateway connection at 00:35:23. Power saving stayed on. The second boot above tested the updated configuration.

## Galaxy navigation, 23 December

**Two consecutive voice endpoint runs passed after 5322aea.** At 01:16:06 and 01:17:15 the same synthetic speech sample asked OpenClaw to open YouTube, go to Shorts, scroll down three times and open comments. Each run started from Home on the physical Galaxy over Wi-Fi. OpenClaw selected Shorts, requested three gestures and tapped Comments. Android showed three distinct input processes per run moving from y=1755 to y=585. A separate UI hierarchy check confirmed the Shorts player and comment controls both times. The runs took 53 and 55 seconds. A redundant status check in the second run supplied an extra field and succeeded on retry. Nothing was typed or posted. This tested the actual speech gateway and phone controls. It excluded microphone capture, speaker verification and audible playback.

The agent selected the wrong raw direction in both runs. The controller translated the single spoken scroll into finger motion before dispatch, checked for a prior tap in the requested app and limited the gesture count. The tap check cannot independently identify a tab. Mixed gestures remain model-directed. To roll back this guard revert 5322aea and reload the idle gateway.

The first spoken attempts exposed two problems. The gateway rejected the tool schema override from f5720d0, superseded by 163b1c9. Android also failed to launch nested activities. Commit fde6c87 delegates launcher resolution to Android. After a signed-in chat run supplied both a label and coordinates, 7e39f81 added a fresh label check before accepting those taps.

At 01:01 OpenClaw swiped before entering Shorts and failed to open Comments. At 01:03 the signed-in Android chat retry explicitly requested the steps in order. OpenClaw opened YouTube, tapped Shorts, completed three upward gestures and tapped Comments. A separate wireless UI check confirmed the Shorts player and comment controls. The run took about 52 seconds, including about 27 seconds finding and tapping Comments. No comment was entered or posted.

At 01:04 a synthetic recording of the original request reached the Side button endpoint. The transcript was accurate but the agent skipped tab selection. Commit 1e8333f instructs the agent to enter named tabs before scrolling. Intermediate runs encountered a reconnect delay and memory pressure. No admission limits changed. At 01:08 and 01:09 the agent selected Shorts and opened Comments but swiped down rather than up. An experimental direction hint led to repeated sideways gestures in another run. Two incomplete typing requests were rejected before dispatch. The run was aborted and the experimental change removed. The voice test failed despite agent success messages. Synthetic speech exercised transcription and the actual gateway and device, excluding the physical microphone and speaker matching.

## Voice and tool startup, 22 December at 23:51

The spoken YouTube request at 23:42 stopped before launch. Android returned unavailable and then reported the Home launcher. A combined error message led the model to claim the phone was locked. Commit cad4963 checks foreground status separately and verifies compound launches. A local 4B replay with simulated tool results selected open, Shorts, three upward swipes and Comments. This replay sent no phone input. A fresh spoken run on the Galaxy is still required.

OpenClaw recorded 4.468 seconds preparing MCP tools and served a pinned older Galaxy schema. The first inference used 5,242 input tokens and reached its first byte in 2.145 seconds. Commit f5720d0 updates stale label and count fields on voice requests. The 43 targeted Galaxy and voice tests passed. Revert the voice commit and reload the idle gateway to undo the schema change.

In the dedicated Obsidian environment, importing FastMCP took 4.10 seconds before bytecode warm-up and 0.62–0.69 seconds afterward. A fresh SDK client initialized the server and listed all four tools in 0.83 seconds. This measures isolated server startup. The full gateway also starts other tools.

## Latest checks, 22 December at 23:42

- The Galaxy owner confirmed a spoken interruption and rejection of another speaker. The earlier calculator run acknowledged the request and returned 23. These are individual successes. Group speech and noisy-room accuracy remain unmeasured.
- A live WhatsApp lookup resolved Search without a tap. In a separate operator-driven wireless test, YouTube opened, Shorts was selected, three upward swipes were dispatched and the Comments panel appeared. No text was entered or posted. The local toolbar reader identified the unlabeled icon twice before tapping. The final check for a moving toolbar was added afterward. The 40 targeted Galaxy and voice checks passed. A full spoken multi-step replay and Galaxy startup after reboot remain separate checks.
- Android estimated 2.55 mAh for Wake Speaker, 1.99 for OpenClaw, 2.03 for Termux and 0.047 for Galaxy Recovery over 3 h 17 min on battery. The screen was on for 78% of that interval. These UID estimates exclude shared system costs and cannot establish idle endurance.
- Eight five-minute samples from 23:05 through 23:40 showed 5,336–10,229 MiB available on Windows, 3,361–4,235 MiB in the compression working set and 3,213–3,713 MiB in WSL. All 38 containers were running at the follow-up check. The last sample showed 4B at 262144 with no configuration drift. Post-optimization WuWa frame timing, overlay transitions in the game and hands-off desktop input still require live checks.
- A clean offline Node install passed configuration validation. The production audit reported zero vulnerabilities after dropping the Bun-only npm dependency and resolving linkedom to htmlparser2 12 and domutils 4.1.2. No global npm changes. The two retired mail skills are absent. The CLI reported 32 ready and 25 disabled.
- For rollback, stop the idle StartGateway task and preserve the live runtime. Restore the matching runtime and source manifests together from the pre-change backup and Git revision. Restart the task and verify readiness, the paired node and the audit. Older backups contain the retired skills and flagged packages. To roll back only toolbar vision, revert 7536c26 and reload the idle gateway.

## Earlier measurements, starting 21 December

Partial deployment on Windows 11 Pro, RTX 3090 24 GiB. Local tests and a paired Galaxy over Tailscale. No PC reboot, forced model swap or failure injection into AWAC. The network test interrupted only the assistant's Tailscale Serve route.

| Check | Observation |
| --- | --- |
| Default inference | OpenClaw responded through AWAC using qwen3.5:4b-q4_K_M. Runtime metadata identifies Q8_0 weights. The standalone controller now has 262144 tokens. The OpenClaw client budget is 32768. No additional model server. |
| Memory | Initial conversation took 5.98 s. First post-restart recall was irrelevant. Two subsequent recall attempts across restarts returned the original phrase. Conversation persistence confirmed. In a separate session, authenticated memory_search and memory_get calls both returned HTTP 200 and found the requested folder preference from a new workspace note. Search reported provider none. This verifies local keyword retrieval only. |
| Session goals | A single local message produced FIRST and then SECOND on an automatic continuation. The goal stayed active. After pause and a gateway restart (26.691 s to a new ready listener), the goal ID, paused state, both replies and continuation count survived. The Galaxy reconnected. Explicit resume with a verification note led to get_goal, update_goal and confirmed completion. Three repeated two-reply tests still left active goals. Direct tool exposure enabled a model status check and goal update without a shell attempt in the last test. The model claimed two turns even though it completed the checks within one. Verify stored status and turn counts independently. All seven temporary sessions were removed. See evidence/goal-checks.json, goal-restart.json, goal-persist.json and goal-resumed.json. |
| Proactive and scheduled | One-minute isolated automation returned SCHEDULE OK in 6.755 s. Removed test job. Real two-hour idle check with explicitly empty scratch finished in 32 ms without inference. The separate phone delivery check received an acknowledgement from the Galaxy. Later quiet checks did not send a duplicate. |
| Browser | Managed Windows headless shell rejected. Full Chromium build 1248 opened example.com, returned an accessibility snapshot and stopped. A subsequent agent run opened the Example Domain tab in 14.595 s. The agent called the title a heading, which the snapshot did not establish. |
| MCP | The owner started the native app after automatic review blocked the launch. OpenClaw delegated a complete read-only Calculator task via run_task in 25.448 s. The result was display value 0. After restoring the server entry, the authenticated gateway returned idle for skydive__task_status over HTTP 200. Direct MCP inspection separately found the same value and five named controls, plus a PNG of the Calculator window in 4.599 s. The image was not retained. |
| Windows driver | In an isolated test with global input disabled, UI Automation toggled a covered checkbox once. The covering window received zero inputs. Ten further toggles each took one attempt, with a median of 820.83 ms. The minimized image-click case reported another window owned mouse capture and made no change. The source-built keyboard fixture reported a held key or mouse button and sent no input. See evidence/desktop-fixtures.json. |
| Live desktop input | The owner authorized a hands-off test. Windows launched Calculator. The authenticated MCP bridge used Auto. Two early attempts without a window reference returned no input context. A third rejected the uppercase modifier. After clearing the display, window-directed keys 6, shift+= and 2 gave expression 6 + and display 2. A deliberate visual fallback test clicked the Equals button at (279,503) in the observed 386×572 image. Both the accessibility tree and the screenshot showed 6 + 2 = 8. The two input steps took 4768 ms together, excluding setup and initial observation. See evidence/calculator-live.json and evidence/calc-window-check.png. |
| Abandoned step sessions | Installed bridge revision 520d3ed expired an idle dry session after 120.88 seconds. Its status became failed. A fresh begin and finish completed immediately afterward. No desktop input was issued. The driven step deadline is 170 seconds including approval. The driving, session, gate and window frame suites passed 335 checks with one skip, including expiry and late approval rejection. See evidence/desktop-expiry.json. |
| Window capture | The installed driver captured distinct red and blue test windows. One UI Automation invocation turned the blue window green. When the fixture minimized and restored itself, the next capture showed its new magenta surface. The image resized from 410 × 271 to 950 × 391 with the fixture. A separate screenshot-selected button click returned no effect because another window owned mouse capture. This verifies capture refresh only for window changes initiated by the fixture. See evidence/window-preview.json. |
| Compact prompt | In Chromium, clicking the Auto title and typing replaced it in place. The bar remained 54 px high. Clicking away preserved the draft. Clearing it and clicking away restored the title. |
| Desktop concurrency | Two independent MCP clients requested Dry Run sessions in the installed app. The second received a busy error, and the first retained its task ID. After the first finished, the second began a new task with a distinct ID and finished. No input was issued. Elapsed time was 497 ms. See evidence/desktop-ownership.json. |
| Desktop safety | A dry MCP task went from working to stopped in 342 ms and task_status confirmed the same stopped task. No desktop input was issued during that test. With the launcher environment, the bundled doctor reported the optional locator disabled and AWAC returned a chat response in 641 ms on the desktop route. The relaunched app owned its loopback listener and the parent key environment stayed unchanged. Input paused inspection. A second concurrent begin was refused as busy. The first approval attempt timed out. The owner later supplied a screenshot showing 7 + 2 = 9 in Calculator. A separate live test launched Windows Calculator and discovered the Three, Plus, Four and Equals buttons in its accessibility tree. The owner approved the four element clicks. A fresh tree read returned Display is 7. The session took 17.888 seconds including approval. A separate keyboard and image-click test timed out. After cancellation, an independent read still showed 7. The follow-up keyboard test failed with no delivered input context even when reusing the app handle. The driver reported no effect. With the explicit Calculator window reference, the input request reached approval. The test client stopped it at 93 seconds without approval. A fresh read confirmed 7. See evidence/desktop-input.json. Typing, physical pointer routing, window changes and visual fallback actions remain unverified. A fresh MCP client can report idle while the app is busy. |
| Routing policy | Ten offline regression tests cover native image and token handling, 27B preference, expired leases, split-context limits, capability fallback, workload deferral, queue limits, cancellation and interrupted upstream replies. They do not exercise a real 27B transition. |
| Vision | An actual 128 px icon sent via the desktop API credential returned HTTP 200 and a color answer in 21.12 s. A subsequent 386 by 572 Calculator capture took 4.724 seconds. With only that image and a location question, AWAC returned the two symbols = and + in the correct order. Total elapsed time was 29.680 seconds. The screenshot was not saved. |
| Availability | Both limited tasks running after migration and both listener processes have zero main window handles. Gateway ready after database startup inspection. Restarting the task was treated as unexpected termination. The original task left a forcibly terminated router offline for 85.4 s. With the final event trigger a new listener recovered automatically in 13.7 s. The gateway stayed ready and the AWAC epoch remained 682. The first gateway kill returned status 0 and required manual recovery. After correcting the trigger the gateway listened at 27 s, became ready at 35 s and recalled the original test phrase. Logon after reboot remains untested. |
| Tailscale reconnection | Disabling the HTTPS 9446 route stopped new connections but left the existing Galaxy socket connected. For a fresh connection test, the idle gateway restarted while that route was unavailable. Once the local gateway was ready it reported one paired Android node and zero connected. Restoring the route after 38.3 seconds restored the original Serve configuration exactly. The Galaxy connected 5.23 seconds later without reapproval. A device.status request returned in 48 ms. The first reminder check during restart could not retrieve history. The next monitor run reported quiet. See evidence/serve-interruption.json and evidence/serve-reconnect.json. No tailnet-wide outage or phone radio change was forced. |
| Android | Version 2026.12.100 first used limited access. After resetting the Galaxy pairing with owner approval, the same device obtained operator.admin. Both approval queues were empty. Both roles reconnected using device tokens. A Windows gateway invocation of device.status passed. The phone acknowledged a system notification request in 2.775 s including CLI startup. The owner confirmed mobile connectivity and use. Screen delivery and client rendering time remain unmeasured. |
| Access | Existing five Serve TCP entries unchanged. HTTPS health passed at the MagicDNS address from the PC. An unauthenticated WebSocket connection returned NOT_PAIRED / DEVICE_IDENTITY_REQUIRED. Unauthorized local inference returned 401. |
| Adapter recovery | An isolated transport test dropped a stream before the first chunk and interrupted a buffered reply. Each returned 502 and released the queue. In production an unsupported sampling option returned a structured 400. Both native and desktop clients then received complete streaming and buffered responses at the same epoch (684). A repeated cancellation check measured 336 ms to idle. See evidence/route-recovery.json and evidence/native-cancel-retest.json. A stream interrupted after bytes are sent can still end abruptly. These tests did not crash a model process. |
| Contention | Two overlapping requests completed with HTTP 200. The second waited 3529 ms and both used epoch 682. A disconnected waiter left after 258 ms without being sent to AWAC. The fourth request got 429 and health returned to zero waiting. All ten routing tests passed, including queue timeout and cancellation. An earlier active disconnect also released the adapter slot. On the native chat route a queued client disconnected after 258 ms while streaming continued. After disconnecting the stream, the adapter and AWAC reported idle within 256 ms. A follow-up request succeeded in 545 ms at the same residency epoch (684). See evidence/native-cancel.json. GPU execution was not independently traced. The later OpenCode test below covered 27B contention. A model crash and HEVC or RP priority conflicts remain untested. |
| Overlay | Single-bar release da1aeed was replaced by 8d1b4aa. The installed bridge completed a dry begin and finish. Chromium verified title click, inline typing and the inset output. The focused bridge suite passed 313 tests with one dependency-related skip. Local Auto skipped both a routine click confirmation and a simulated send confirmation. A separate gate test allowed repeated input takeover. Remote Auto selection was rejected. Ten native shortcut tests passed. No live Auto write was attempted. Its loopback listener returned after restart. Three native hide-policy tests passed, including loss of focus, minimized windows and closure of the last matching window. Pinning and running tasks override per-app rules while fullscreen suppression remains active. With the earlier saved ChatGPT rule and a real ChatGPT window present, Windows reported the bar, mascot, ink and all four ring windows hidden. The bridge still owned its listener. The actual ChatGPT window was not minimized during the live check. The owner later removed the ChatGPT rule. TypeScript and 662 web UI tests passed, including microphone shutdown on collapse or loss of focus. Windows microphone capture remains untested. Chromium showed the full reply, hid it after five seconds and showed the mascot at ten seconds. After correcting early hover initialization, both demo and installed builds started. Live MCP begin and finish completed without actions. The revised mascot has a fixed top-left destination and inset edges. Collapse was tested to keep the ready bar visible. The new build returned eight MCP tools and an idle status. All 665 UI tests and three native visibility tests passed. A second Chromium window switched the idle launcher to a 536 by 5 pixel strip. Hover opened the compact prompt without requesting focus. The strip returned after five seconds and pinning kept the prompt open. Windows reported the live 536 by 5 window at x=692, y=0 on a 1920-wide display. This matches the compact popup width and centers it flush with the top edge. Native Settings appearance, console suppression, in-game fullscreen, right-click menus, scaling and post-install typing remain unverified. |
| Obsidian | Both MCP servers passed doctor. A direct MCP client listed the three Obsidian tools and searched the vault. Two notes were visible. A temporary vault verified creation, reading, search, overwrite rejection, traversal rejection and private directory rejection. The offline-only CLI probe refused while the gateway was online. A live agent session exposed the note tools and returned zero matches and a normal Markdown link in 7.177 s. Native Android rendering remains unverified. |
| Local voice | Talk catalog reports speech and transcription ready. A talk.speak call produced a 102100-byte RIFF response. The gateway reports awac-voice ready for realtime relay. An isolated synthetic voice turn returned 126920 audio bytes. The Galaxy advertises voiceWake. Gateway CLI generated a 106946-byte WAV with the local Windows voice. OpenClaw transcribed it correctly. A second two-sentence sample verified the recognizer did not stop at the first pause. No microphone capture or phone playback test. |
| Security | OpenClaw audit reported 0 critical, 0 warning and 1 informational finding. npm audit still reported 3 high and 14 moderate after compatible remediation. High findings include bundled npm, tar and undici. The separate skills npm environment reported zero findings. See evidence/dependency-status.json. No forced downgrade. This is not a comprehensive injection, privilege or dependency assessment. |
| Recovery | Local backup verified. A later configuration-only restore matched the live configuration byte for byte. Browser cache databases were archived as opaque files without individual SQLite integrity checks. Private data and keys excluded from handoff. Restored 307 entries to a separate staging folder. The SQLite inventory and agent database integrity check passed, and the restored workspace instructions matched. No reboot test. |

The earlier openSkydive build (SHA-256 B49B9A05A2C3B2F1784CCE80F606CE9DF5EA61E422BF85FBAE7B54E3D7C3EB09) triggered Defender Trojan:Win32/Bearfoos.A!ml. The installed file matched the staged and compiled copies. The detection remains unresolved. The previous da1aeed build had SHA-256 E447A7154DF733DBD37A7A78489464ABB278AC6B1ED224A521BA4A562F438CF4. The earlier e86eb89 foreground fullscreen build has SHA-256 5A929B688F9C93BBDCE9413F976F02C3C85C58A74E00435F98C5D042C86F2F6B. The five Rust visibility tests passed, including the background game and foreground mail case. The release binary matched both the deployed copy and rollback installer input. Before the native hide fix a focused 1920 by 1080 test form left the 536 by 5 strip visible twice. After the fix Windows reported no visible strip for each fullscreen pass and a visible strip for both windowed passes. Maximized ChatGPT at 1920 by 1032 also retained the strip. WuWa closed before the test. The owner requested no further Defender changes. An Allow rule for this threat ID was present at deployment, so the absence of alerts does not clear either build.

## Recovery package verification

The 16:39 private settings backup restored one configuration file identical to the live file. All 16 companion files and the separate 15-entry wake list matched their sources. The d708b21 desktop binary SHA-256 was 2F18D238E8D0C4C86D6ADA885A94F9824A18ED5C5728DEAED14A34328F8E9429. The updated overlay patch recreated that commit's tree. The rollback installer now covers remote_control.py. Both versions matched the corresponding source after newline normalization. Preflight checked seven files without interrupting the app. Access rules on the snapshot were checked for grants outside the owner, Administrators and SYSTEM. The shared archive excludes the private snapshot. The runtime lockfile passed an offline npm installation dry run without executing scripts. Applying both source patches and the three vendor patches to temporary Git indexes recreated the exact overlay and driver trees. See evidence/config-restore.json and evidence/patch-restore.json. This did not build fresh binaries or test a Windows reboot.

## Dependency checks

PyPI release metadata covered all 18 pinned speech packages, 13 selected desktop packages and 9 selected adapter packages. Only Pillow 12.3.0 and mcp 1.26.0 returned advisory records in that sample. See evidence/python-audit.json. The desktop driver requires Pillow below 13 and the shared AWAC project pins mcp 1.26.0. No shared packages were replaced. The [Pillow PDF advisory](https://github.com/advisories/GHSA-p4wg-p73j-c528) concerns PDF parsing, while the inspected desktop path decodes screenshots. The [MCP task advisory](https://github.com/advisories/GHSA-hvrp-rf83-w775) concerns experimental task handlers. The inspected Obsidian server uses stdio without those handlers. These examples do not establish whether every advisory is reachable.

## Live coding workload and model handoff

Before the coding evaluation AWAC reported Normal, no active gateway or producer jobs and standalone 4B at epoch 684. Its supported load operation selected 27B at 131072 tokens on CUDA and compact 4B at 4096 on Vulkan, epoch 686. The assistant adapter selected 27B in 1233 ms. During OpenCode generation AWAC reported one active request, 86% GPU utilization and 22917 MiB used VRAM. The adapter returned a structured 503 in 311 ms without submitting competing inference. After OpenCode finished it answered on 27B in 1081 ms at the same epoch. Both requests had content. See evidence/stronger-idle.json, stronger-busy.json and stronger-after-idle.json.

Once the gateway and producer gates were idle, AWAC unloaded the evaluation model. During the transition the compact runner reported epoch 687. Only the 32768-token CUDA 4B remained at epoch 688. The first buffered request took 26788 ms and the repeat took 773 ms at the same epoch. These are elapsed times for a short reply, not streaming token measurements. See evidence/standalone-restored-idle.json and standalone-warm-idle.json. No administrator action or controller deployment was involved.

## AWAC maintenance

A gateway renewal fault stopped the 256K worker at 16:15:12 on 21 December. The controller recorded a timeout on the challenge request and automatically restored the same context at 16:16:24, epoch 696. The health monitor reported AWAC unavailable and Kuma acknowledged the recovery heartbeat. No new wake transcript was present for the reported listening failure at inspection. The outage alone cannot establish whether the phone was capturing speech.

At 16:17:13 an isolated chat.send request occupied the live router. chat.abort returned the exact run ID, the router logged cancellation at 334 ms total request time and both queues were empty within 378 ms of requesting cancellation. Chat history contained only the user entry before the isolated session was deleted. This verifies gateway cancellation. Phone interruption and physical Stop remain separate tests.

At 15:42 local time the corrected gaming release restored a single 262144-token worker at epoch 695 using 11150.16 MiB VRAM. Controller startup records show 65.85 seconds from worker start to readiness. An earlier attempt without warm-up failed the mandatory native buffer check. Warm-up is restored for both sizes. All three installed modules matched the reviewed patch. Five targeted tests passed. The older residency suite had the same 21 unsuccessful tests out of 25 on both baseline and candidate. A physical game launch, 32768-token allocation and return to 262144 still need live timing.

A real low-memory startup failure exercised the scheduled recovery path on 21 December. AWAC stopped worker 17448 at 14:04:36. Task Scheduler started RecoverController at 14:05:03 and StartController at 14:05:05. AWAC restored 128K worker 18608 at 14:07:04, 147.92 seconds after the stop. It stopped that worker before the planned 256K switch. The new worker 24460 matched the only live llama-server process at verification. No overlapping loads appeared in these controller records. This covers a startup failure, not a crash during generation. See evidence/awac-recovery.json.

CheckHealth observed AWAC available at 05:25, unavailable at 05:30 and available at 05:35. The gateway, Tailscale endpoint and Galaxy were online at each sample. See evidence/maintenance-health.json.

The native gateway and relay tests passed. The HomeLab installer verified the relay, saved protected originals and deployed epoch validation and 128K at epoch 689. The first 256K attempt timed out during startup and restored 128K. A later maintenance request timed out during the Kuma login. Recovery encountered less than 1 GiB of available physical memory during gameplay and compilation. The watchdog restored 128K. The next upgrade passed with an extended startup deadline. A monitoring integrity warning predates these changes.

On December 21 at 14:13 the controller was Normal and admitting. Standalone 4B used 262144 tokens with Q8_0 K/V caches at epoch 693. The runner reported 11150.16 MiB or 45.37% of 24576 MiB before and after the long request. Host usage including WuWa reached 17328 MiB at the final health check. Compact, Intel and roleplay arguments retained 4096, 16384 and 16384 tokens. No 27B handoff was forced during gameplay.

A stale epoch returned HTTP 503 MODEL_NOT_RESIDENT. The current epoch returned OK in 26.49 s cold and 0.10 s on repeat. The model recovered ORCHID from the start of a 136045-token synthetic prompt in 52.79 s without truncation. The full 262144 tokens were not tested. The assistant router returned OK in 513 ms with guarded true at the same epoch. All 23 WUD package hashes matched. See evidence/awac-live.json.

## OpenCode

The managed OpenCode profile uses high reasoning by default. An isolated CLI against a loopback test provider omitted the default variant until the model body was also configured. After that fix the captured default request used high and explicit medium, low, auto, xhigh and ultra each reached the provider unchanged. See evidence/opencode-default.json. A private catalog test matched 32768, 65536, 196608, 262144 and 131072 limits through simulated AWAC changes. This verifies configuration and request behavior. Existing session overrides may differ.

A separate isolated OpenCode CLI used real AWAC 27B with tools disabled to review a Python revision-grouping function. It identified the actual output, expected output, whitespace, case and tie bugs, and correct comparison in 63.91 s. Markdown fences violated the raw JSON requirement. With the updated profile instructions included, the same task took 47.53 s and passed all five checks, including parsing the whole response and matching the field set. See evidence/opencode-review.json and opencode-review-strict.json. This is one repeated task with different instruction context. It does not establish a general quality or speed improvement.

## Talk performance

The Galaxy received two consecutive counting answers. The requests were for ten and twenty. The first synthesis took 29.87 seconds on a cold worker during a build and delayed the next model call by 6.25 seconds. The updated adapter loads Parakeet on demand and separates chat from CPU speech after admission. A concurrent live test completed chat in 733 ms while Kokoro took 2168 ms to prepare. All 11 router tests passed. An isolated reply test verified preheating, stale answer suppression and delivery of the next answer.

After these changes, the 16:09:59 Galaxy wake test returned the first model byte in 1143 ms and completed inference in 1767 ms. The first synthesized phrase finished about 3.53 s after the recorded request. The owner confirmed fast background playback but voice interruption failed on 1.1. A synthetic Talk test using Kokoro and Parakeet stopped on a short command after noise with no follow-up model turn. That test does not prove physical interruption. Version 1.2 adds adjustable on-device detection and microphone status. APK signing and HTTPS download hash checks passed. Android 15 emulator installation and launch passed for 1.0, the upgrade to 1.1, and a clean 1.2 installation. The 1.2 screen showed Low, Normal and High with Normal selected. See evidence/speaker-ui.png. The emulator ran without audio and cannot validate physical interruption.

Enabling skill lookup and reads reduced the skill directory from 2662 to 551 characters. The same isolated counting prompt went from 9222 to 8850 input tokens. The search and read test returned the requested weather skill name. Model timing varies with cache reuse. First byte measurements exclude Android recognition and playback.

The Galaxy displayed the Sky blue 42 test notification. In a separate background Voice Wake test, the phone recognized the command and received a notification without spoken output. The gateway recorded a regular external user message at 15:43:41.476 and saved one answer at 15:43:49.685 local time. The 4B request used 15433 input tokens and 60 output tokens at epoch 695. Router telemetry recorded 23 ms queued, 3954 ms to first byte and 7621 ms for the request. The 8209 ms chat interval excludes wake detection and notification delivery. There was no playback to interrupt.

With Parakeet and Kokoro, cold worker preparation took 4825 ms. Warm synthetic recognition took 460–666 ms. Playback ignored a 200 ms burst and stopped for sustained speech. The final server test delivered 197 audio chunks with a largest gap of 63 ms. Android playback and ambient noise remain unverified.

On one short prompt, native model time to visible text was 103–131 ms versus 937–1527 ms previously. In two synthetic gateway turns the first audio arrived after 4745 ms and 2795 ms from clip submission, excluding phone transport and initial worker preparation. These measurements include the agent call.

A Talk reply was previously saved twice by agent consult and the relay. Three identical pairs occurred 98–402 ms apart. A new isolated gateway test returned one user question and one assistant answer through chat.history, live captions and 38912 audio bytes. The cold end-to-end test took 7442 ms to first audio. After reducing test audio amplitude by a factor of 46, the old detector ignored the sentence. The updated relay recognized the exact synthetic sentence and completed playback. Three list items following an introduction produced three measured pauses in both PCM and WAV output. The interruption test ignored quiet and short bursts and canceled on sustained input.

In a separate quiet synthetic test the warm relay transcribed the exact sentence in 412 ms. A direct native chat call took 852 ms. First audio arrived at 2948 ms and the largest gap across 54 chunks was 62 ms. This check replaced agent consultation with the native model call, excluding tool overhead, phone transport and the 5234 ms cold start. See evidence/voice-with-model.json.

## Inbox access

The runtime inspection reported inbox-review loaded with the before_tool_call hook at priority 50. Direct policy checks passed for read access, guarded clicks, typing, Enter, blocking script execution, unrelated navigation and normal handling of the separate default profile. The visible profile loaded the WhatsApp chat list and Outlook message list. Search and compose controls were present on both. The generic Gmail homepage offered enrollment on another account. After sign-in, the configured account matched both the Gmail title and account control. Inbox, search and compose were present. After a plugin reload, a live gateway browser tool request for the generic homepage selected the intended mailbox. No message was opened for this test. A direct gateway browser click required approval and unrelated navigation was blocked. An isolated gateway hover request for a nonexistent target failed closed without an approval route. A connected operator client advertising plugin-approvals received the request for its exact session and denied it. The gateway confirmed the tool did not run. Approval delivery to Android itself is unverified. No messages sent.

The isolated browser stopped normally and the gateway restarted. Reopening all three homepages via the gateway browser tool restored Outlook, the configured Gmail account and WhatsApp Web with search and compose controls. No daily sign-in is scheduled. Long-term session lifetime depends on each provider.

A second test used the headless inbox profile. WhatsApp initially returned an update screen. With the managed Chromium Windows user agent, the gateway opened all three services headlessly. Each returned search and compose controls. Gmail matched the selected account. The browser process had no visible main window. See evidence/background-inbox.json.

An idle headless inbox used 1641 MiB of private memory across 21 processes. The normal idle check preserved a recently active session. A shortened 20-second cutoff exercised the stop path. The browser exited and port 18801 closed. The next gateway calls started it headlessly and all three services still had authenticated controls. See inbox-memory.json, inbox-cleanup.json and inbox-reopened.json. The regular five-minute monitor then closed the profile at 17 minutes 2 seconds idle, after its 15-minute threshold. A prior sample counted 21 processes, 1709 MiB of private memory and no visible windows. The scheduled task returned 0. The profile process and port 18801 were gone. See evidence/inbox-scheduled.json.

The current idle threshold is two minutes for each managed headless profile. At 06:25 both newly started profiles stayed open. At 06:27 the manual monitor run closed only the idle general browser. The scheduled 06:30 run closed the inbox 217 seconds after its last use. Neither profile process nor listening port remained. See evidence/browser-policy.json. This limits idle lifetime. Active site memory demand can still be substantial.

## Skill availability

Nine of eleven missing entries passed the live gateway requirements check on Windows. The incompatible model-usage and things-mac skills were then disabled. The live skills.status response confirmed both flags and showed no other enabled ineligible skills. See evidence/disabled-skills.json. This did not verify provider credentials or a running Obsidian CLI.

## Desktop request sizing

A desktop request failed with HTTP 400 after eight messages, three tools and 132155 bytes. A synthetic accessibility tree of similar size (132317 bytes upstream) reproduced HTTP 400. Smaller trees passed. The adapter now shortens large desktop tool outputs, preserving instructions, call IDs and the beginning and end of each result. The same synthetic request returned HTTP 200 with 12287 prompt tokens on the same model epoch. Discovery read timeout increased from four seconds to twelve. The original Outlook request was not retained or replayed.

## Neural voice update

In the earlier voice setup the gateway restarted and returned a 131116-byte RIFF file through talk.speak. Its hash matched the adapter sample. Synthetic audio for “Thanks OpenCode. Could you open my project?” transcribed exactly. Synthesis took 4586 ms and transcription took 3956 ms including process startup. A simulated microphone interruption during real synthesis stopped delivery after one chunk and emitted barge-in and cancelled. An unauthenticated speech request returned HTTP 401. Physical playback, echo rejection and microphone accuracy remain unverified.

## Phone notification diagnosis

All 19 repeated Nine replies in the affected session immediately followed forwarded phone events. Eleven followed posted events and eight followed removals. Earlier speech checks used an arithmetic question in this session. The transcript was preserved. In an isolated CLI test the model initially produced NO_REPLY, but automatic continuation retried and produced text. Workspace instructions alone do not guarantee silence. Disable Forward Notification Events on the Galaxy to stop the events at the source. Use an isolated test session for future checks.

## Measurements

Point samples include unrelated activity. Working sets sum matching process RSS and can double-count shared pages. Browser closed for idle and text inference samples. The existing 4B runner stayed at residency epoch 682 in all observations, with no observed reload. AWAC already kept this model resident before installation.

| Sample | Host RAM used MiB | Assistant working sets MiB | VRAM used MiB | CPU | GPU |
| --- | ---: | ---: | ---: | ---: | ---: |
| Before | 21672 | 0 | 9648 | 8% | 21% |
| Idle | 25947 | 1186 | 9829 | 11% | 4% |
| Generating | 26247 | 1305 | 9857 | 36% | 89% |

Streaming first model token including reasoning took 0.780 s. The 512-token cap was reached in 4.961 s without a visible text delta, about 122 generated tokens/s after the first token. The later 900-token nonstreaming request took 8.061 s. Across 27 health samples from 03:02 to 05:05 on 21 December, 4B residency epoch 682 changed to 683 once. The last 21 samples shared epoch 683. Sampling cannot exclude intermediate loads or establish what caused the transition. Android tailnet ping took 10 ms. Three device.status round trips took 51, 18 and 22 ms over an established gateway connection. Matching the paired phone to its session gave 1439–11422 ms from stored user text to saved assistant reply for three chat turns. The two latest Talk transcripts took 7884 and 1887 ms to a saved reply. These server measurements exclude recognition, playback and screen rendering. See evidence/phone-latency.json.

## Streaming and desktop mode

The 16:36 gateway test used synthetic PCM in a disposable realtime Talk session. The gateway returned the user transcript at 613 ms, audio at 3478 ms and the final answer caption at 5027 ms. The earlier run took 6334 ms to first audio. These timings exclude phone and network latency. A separate synthesized stop clip cancelled Talk. An isolated wake session streamed a prefix before the saved response, spoke only the remaining suffix, and rejected a superseded answer. The Galaxy still needs a physical check. A read-only node status request in an isolated chat produced a progress message before the tool result and a single final answer.

The installed openSkydive build d708b21 started an authenticated bridge task as Auto when asked for Dry Run. Without the override credential the same test stayed in Dry Run. Both ended without input. The desktop router passed 37 focused tests and type checking. The AWAC adapter passed 11 tests.

## Talk cancellation on the live gateway

Isolated gateway-relay sessions used synthetic speech with a long answer. Before the fix, spoken Stop could queue behind active inference. The relay continued sending audio for more than four seconds until the test closed it. Short PCM recognition now overlaps the assistant's own active stream. Two repetitions cleared playback 1420 and 1325 ms after Stop audio began. Neither delivered a later audio frame. Both router records showed cancelled inference at epoch 696. The second request produced its first audio in 3414 ms.

A separate cancelOutput call during playback was acknowledged in 64 ms. Both queues were idle by 621 ms. The same speech worker survived cancellation and the next clip was transcribed as Stop. The earlier pre-playback test returned applied in 61 ms, with no audio and both queues idle by 248 ms. All 13 adapter tests and three voice tests passed. See evidence/talk-cancellation.json. These tests exclude the Galaxy microphone, real-world echo, Android output buffering and background Wake Speaker. The Windows restart remains deferred.

## Wake Speaker 1.3

The 1.2 microphone monitor could exit after six consecutive muted reads, about 120 ms at 16 kHz and 320 samples per read. The 1.3 monitor checks every eight reads throughout playback, discards muted frames and recalibrates on recovery. No additional permissions. The offline release build succeeded and the signature matched 1.2. On an Android 15 emulator, 1.2 installed and launched, then 1.3 upgraded in place and opened in 1413 ms. The Enable speaker and Interruption sensitivity controls were present. The private HTTPS download returned the identical signed APK. See evidence/speaker-1.3.json. The emulator had audio disabled, so this test covers installation and launch only.

## Galaxy wake diagnostics

The Galaxy reported OpenClaw 2026.12.100, English (UK), voiceWake capability, a granted microphone and Wake Speaker waiting for replies. The app inventory confirms Wake Speaker is installed but does not report its version. The gateway had 15 configured aliases. At 17:16 the most recent voice.transcript request across all sessions was 16:19:51 local time. The failed attempts produced no gateway transcript. This does not distinguish unavailable audio from a recognition miss. The device reported SMS, photo and call-log permissions denied. Notification access, notification listener, location, camera, motion, contacts and calendar were granted. No permission settings changed during this check.

## Voice latency and Wake Speaker 1.4

The 17:20 Galaxy wake turn had 12,771 input tokens. The first model byte took 3754 ms. Cold speech preparation ran in parallel for 6100 ms. Both chunks finished on the PC, with first synthesis complete about 8.8 seconds after the voice transcript. The phone reported a cutoff. There is no record of what stopped playback on that device.

A synthetic Talk replay using the local clock produced one assistant transcript at 583 ms and audio at 1445 ms. A long spoken list on the full agent path returned first audio at 7208 ms. With direct AWAC streaming the same prompt returned first audio at 2049 ms and its final transcript at 2705 ms. The adapter recorded first byte at 521 ms, first synthesis start at 650 ms and generation complete at 2064 ms. These measurements begin at relay audio input and exclude opening the connection, phone capture and playback. The warm worker used about 1.3 GiB RAM. The gateway now advertises 22 wake aliases. This cannot change on-device microphone quality.

The signed 1.4 release upgraded from 1.3 and opened on the API 35 emulator. Its private HTTPS download matched the local artifact. The interrupt endpoint returned 403 for an invalid credential and 413 for an oversized clip. Noise, “Asia” and “please continue” returned 204. Clean and noisy “stop” and “cancel” returned 200. The Talk bridge ignored 600 ms of noise and cleared playback 1387 ms after a synthesized stop command began. These were synthetic inputs. See evidence/speaker-1.4.json and evidence/interrupt-samples.json.

At 17:39:41 local on December 21 the Galaxy wake transcript arrived. The 4B model received 12,838 input tokens. Its first byte took 1822 ms from adapter entry. Synthesis started 2278 ms after the transcript, about 400 ms before generation ended. First audio was ready on the PC at 3301 ms. Four interruption checks took 275 to 354 ms each. The owner confirmed background playback stopped on spoken command. This timing excludes phone capture, delivery and playback. The separate Android chat Stop test was deferred.

The router subsequently began omitting inactive tool definitions from direct voice prompts where the gateway already blocks actions. A live PC stream using the months prompt with one synthetic unused tool returned January through December with 47 input tokens, 874 ms to first byte and 1078 ms total. This isolates the model path. Post-change Galaxy timing and wake accuracy across different noise levels remain unmeasured.

## Adaptive speech memory

The live router reported the speech cache ready with a 4096 MiB floor and both queues empty. The interpreter working set was 1,210,007,552 bytes, plus a 12,111,872-byte Windows launcher. A warm-up that loaded weights alone left first synthesis at 2246 ms and repeat at 599 ms. With one silent synthesis during standby, cold preparation took 5197 ms and renewal 310 ms. Subsequent synthesis of the same short word took 742 and 738 ms. Recognition returned the expected word twice. These are individual router observations, excluding Android and language generation. See evidence/adaptive-speech.json.

All 15 router tests passed. Simulated inputs covered release under pressure, retention at 120 seconds with available memory, denied preload with low commit headroom or a larger RP reservation, and GPU activity. The live PC was not forced into memory exhaustion.

## Talk recovery and selective context

At 17:44 the Galaxy transcript correctly contained “List one hundred cities.” A synthesis request returned AWAC busy near model completion. The next recognition request failed. A separate silent PCM probe reproduced HTTP 502 before the fix and returned HTTP 200 with empty text afterward. The router now rechecks transient admission twice before failing, without replaying synthesis. A persistent reservation still blocks work.

An isolated gateway Talk session received synthetic audio of the same question. The user transcript arrived at 620 ms, first audio at 1941 ms and final assistant text at 3623 ms. The 100 distinct names included Sacramento, Kansas City and Mesa at positions 33–35. The relay delivered 77.93 seconds of audio and audioDone at 80508 ms, with one user and one assistant entry. This verifies the PC relay, not physical playback on Android.

An isolated live chat returned Zorimvale, recalled Zorimvale on request, then returned 26 to an unrelated arithmetic question. Input tokens were 8927, 8997 and 8931 respectively including policy and tools. First model bytes took 697, 10240 and 529 ms. Context selection does not guarantee low latency. All 17 router tests and 7 JavaScript voice tests passed.

## Follow-up latency investigation

The slow 10240 ms turn spent 0 ms in the adapter queue and used the same 4B residency epoch as both neighbors. No finer model timing was recorded at the time. The adapter now records numeric counts and durations from completed native streams when available. Two repeats of the same three-turn gateway test yielded 890/623/612 ms and 754/408/433 ms to first byte. Both follow-ups recalled the town with 8997 input tokens, 106/97 ms prompt evaluation and 38/42 ms generation. The outlier remains unexplained. These are adapter measurements, excluding Android and gateway overhead. See evidence/context-timing.json. All 18 router tests passed.

During deployment the first scheduled router launch after an explicit stop exited with Task Scheduler result 2147942403. A manual start of the same scheduled task succeeded. Automatic recovery for that exit was not measured.

## Wake Speaker 1.5 and Talk interruption

The Android 15 emulator accepted the signed 1.4 to 1.5 upgrade. The update button rendered and offered retry without Tailscale. The PC received version code 6 over private HTTPS and verified the download SHA-256 BF51DAB8EAA89309D6AB3E6D09B078F5951E19CE5880A289913C38ACD1B56F7E. The Galaxy download and update check still need confirmation. See evidence/speaker-1.5.png.

Android wake sent “listening 100 cities” and realtime Talk sent “List me a hundred cities.” The direct route now handles both. Eight explicit Hey forms replaced eight speculative aliases within the 32-entry limit. A synthetic Talk test retained playback through a tone and accepted a quiet stop. An isolated gateway replay correctly transcribed “List me a hundred cities” at 684 ms, streamed audio at 2243 ms and cleared playback 363 ms after the quiet stop clip was submitted. Both inference and synthesis cancelled. The phone may withhold audio during playback if echo cancellation is unavailable. Greedy and beam decoding produced identical transcriptions on four filtered noisy samples. This does not establish accuracy on the owner's voice.

## Wake routing and longer output

The Galaxy request at 18:09:45 was correctly transcribed. The gateway recorded a compaction attempt 21.5 seconds into the turn. A generic greeting arrived after 24.7 seconds. Speech was denied under memory pressure while the Android emulator was running. Automatic compaction is now disabled and a regression test covers the timestamp and sender header added to wake transcripts.

The gateway confirmed the 8192 token setting. A direct Talk replay and two isolated gateway runs with voice provenance each returned 100 distinct names. The latter took 15787 ms after startup and 6533 ms warm, including gateway setup and finalization. The adapter saw first bytes at 627 and 684 ms and ended the streams after 5952 and 5725 ms. These are not phone playback timings. The locally terminated streams omit upstream token accounting. The gateway may report an estimate. All 19 router tests and 8 voice tests passed. The Galaxy reconnected and returned device.status.

The Android 15 emulator reached the private update endpoint using Tailscale DNS through the host. Version code 6 reported up to date. An isolated test package with code 5 showed the confirmation for an available update. See evidence/speaker-current.png and evidence/speaker-update-offer.png. No update was installed on the Galaxy by this test.

## Long answer verification

A live isolated OpenClaw request on the resident 4B produced 2860 tokens and 11699 characters, all 260 requested rows with zero mismatches. The adapter recorded 949 ms to first byte and 25178 ms total. The test client's wait request timed out, but the saved turn ended normally. The default chat.history projection returned 8018 characters including a truncation notice. With maxChars 32768 the complete answer matched the compressed SQLite event. A memory-only replay using this event and a synthetic wake question recovered all 260 rows through the revised speaker reader. The actual typed turn was correctly excluded and the test session was removed. This does not verify physical audio playback. The voice plugin reloaded without a gateway restart and the Galaxy connection timestamp stayed unchanged.

A capacity check with 8192 requested output tokens admitted short text at 16K, 32K and 256K. A 4K context cannot fit that budget. The 16K split also deferred a 9000-byte input under conservative accounting. No gaming or model profile change was made for this test.

## Physical wake comparison

On December 21 the owner reported no response to “Hey OpenClaw, list the months in order” or “ChatGPT, what time is it?” from Home. Neither attempt produced a gateway user turn. The node remained connected with microphone permission granted. In the foreground test the owner reported that Jarvis worked with the microphone indicator visible. The gateway received one wake transcript at 18:42:42.855 local and saved a completed reply 1257 ms later. This excludes recognition and playback time. The foreground test changed both the keyword and the app state, so it does not isolate either cause.

The owner reported 13.8% under OpenClaw Node for 69 minutes. Android reported the whole phone at 60% at 18:45:26, unplugged, power saving enabled and thermal state nominal. This is a reference reading only. The node does not expose per-app energy counters or whether the wake switch is enabled. Compare equal idle intervals with the same connection, power mode and speaker settings, changing only wake listening. Do not use a Talk or chat test interval as an idle measurement.

## Remaining dependencies

The Galaxy now has full gateway access. A separate node request matched the phone and was approved. The Galaxy reported cellular transport over the private connection. The owner confirmed foreground Talk playback and background audio with Wake Speaker. The owner confirmed spoken interruption on Wake Speaker 1.4. Physical in-app interruption after the Talk fix, phone-initiated chat cancellation and Android approval delivery remain unverified. The PC uses Kokoro and Parakeet for gateway audio. The Galaxy acknowledged system.notify and the owner confirmed seeing the Sky blue 42 notification. The owner deferred the Windows restart. Task recovery across a full boot and sign-in is unverified. Kuma Push monitor 118 recorded the AWAC outage at 15:40:55 and the healthy recovery at 15:42:15. Both entries were verified in Opera GX. The push endpoint is excluded from the handoff. No external notification destination was enabled. The independent CheckHealth task recorded a gateway outage and subsequent recovery. The 14:00:47 sample exposed a missed AWAC outage when the controller was unready without a fault flag. The revised check classified that sample as unavailable and the 13:45:44 sample as admitting. It also distinguished a healthy reservation from missing capacity telemetry. Both notification runs returned success. Whether Windows displayed the notifications was not independently confirmed. WUD monitors containers and these processes are native. Use health.ps1 for local checks. Review the model handoff limitation and desktop startup procedure in README.md before relying on unattended work.

## Galaxy control via Termux

On 2026-12-21, installed Termux and verified Python 3.14.11, ADB and Tailscale HTTPS connectivity on the Galaxy A54. Matched the installed client SHA-256 to the source and removed the USB transfer tunnel. Android paired the on-device ADB client. OpenClaw reported the skill eligible, and hot reload succeeded. An unauthenticated session request returned 403. Local checks rejected malformed commands, delegated/background invocation, locked input and Termux typing.

Authenticated gateway tool calls using the main and Galaxy session keys returned live foreground packages and 1080×2340. Opened Samsung Calculator and verified its package, issued Home from the other session, then verified the launcher. These calls used HTTPS polling and on-device loopback ADB. No USB commands drove the test. Model selection of the skill from natural language, network changes, gestures, typing and long idle survival remain unverified.

### Background mode and Side button

Termux:Boot is installed with the matching F-Droid signer, launched and registered for BOOT_COMPLETED. The running controller and interactive shell were separate children of the Termux service. With Settings in front, status reached the controller. With the Galaxy locked, status returned locked. Android app operations showed no active OpenClaw microphone capture at idle. OpenClaw Talk and Wake Speaker 1.7 built offline, passed APK verification and installed. Cold boot, connection-port recovery and physical double-press listening still need device checks.

### Side button follow-up

Samsung reports local.assistant.talk/.Talk as the double-press target. The original ASSIST intent opened the composer without recording. Replaced it with the signature-protected one-shot listener in Wake Speaker. The phone owner confirmed background playback, but “Hey, open WhatsApp” was transcribed as a greeting. Version 1.9 preserves the start of the clip, waits for microphone frames before the Listening cue and uses Android voice communication processing. The gateway normalizes explicit app commands, leaving greetings alone. Nine voice tests passed. Missing authorization returned 403, malformed audio returned 400 and a synthetic time query returned 202 with a spoken response. The controller still answered after closing the shell.

### Overlay timing · 22 December 2026

Installed a45d39a with adjustable hover and idle timers. The restore patch includes 24d4d3d for Windows bridge-exit testing. Verified patch replay against 7312caf, executable identity and the live loopback listener after restart. Roll back by quitting the idle app and copying D:/AI/Assistant/backups/overlay-before-sliders-20261222.exe to both openSkydive/openskydive.exe and packages/overlay-ready/openskydive.exe under D:/AI/Assistant, then run desktop.ps1.

TypeScript and 669 frontend tests passed. Rust passed 317 tests and Clippy. The Windows Python bridge suite passed 2303, skipped 215 and failed 19 (18 fixture symlink privilege errors and one Linux clock API). All 11 Linux driver packaging tests passed inside Linux after three Windows failures. Live external-model demos were excluded.

### Runtime checks · 22 December 2026

- The Galaxy Termux session reconnected on trusted Wi-Fi after its local ADB client disconnected. Calculator, typing, taps and a swipe worked. Android's TLS listener also accepts LAN connections and still requires pairing. Tailnet TCP policy restricts incoming connections to the owner PC. Cellular-only ADB remains unsupported. No plaintext debug port was enabled.
- Side-button time and month answers played fully. Wake Speaker 1.13 keeps Listening visible through capture and lowers playback during a possible stop. The latest physical interruption and in-app cancellation remain pending. Continuous wake is off. Twelve Galaxy and voice tests passed.
- MonitorRemote 1.1 showed current power and Android delivered a state notification. The independent watchdog recovered the host on demand. Background jobs run at nominal 15-minute intervals, subject to Android scheduling. The update endpoint delivered a matching APK. Installation of a subsequent release remains untested. The handoff excludes the private MonitorRemote APK.
- The OpenRGB controller acknowledged display off in 80 ms and on in 79 ms. Timings end at SDK acknowledgment. No optical measurement was made. The login delay and later USB reapply are unchanged.
- Obsidian search and read passed. The incompatible model-usage and things-mac skills remain disabled. Five simulated AWAC gaming checks passed. Live WuWa, frame times and Windows reboot are deferred.
- The new gateway audit returned 0 critical, 0 warnings and 1 informational result. The separate skills npm audit returned zero. The gateway runtime npm audit now reports 5 high and 13 moderate findings. Both 2026.12.16 and 2026.12.17 pin npm 12.2.1 and parse5 8.0.1. npm reported bundled dependencies and refused a remote fetch during an isolated lockfile trial. No runtime downgrade or forced dependency replacement was performed.
- AWAC accepted the exact reviewed Kuma collector at startup and rejected a substituted hash in the staged gate test. All 23 WUD package pins verified. After maintenance the live 4B model reported 262144 tokens at epoch 699 and 11150 MiB VRAM. Health passed for the gateway, private route, router and desktop listener. The coordinated rollback set is under the protected controller's state/native-residency/rollback/assistant-monitor-v1. Restore the gate, launcher, two WUD scripts and package manifest together under AWAC Maintenance with the WUD locks held. Never restore the launcher alone.

### Side button follow-up · 22 December 2026

Version 1.14 installed on the Galaxy with the existing signer. A synthetic replay of the owner's longer polite launch request reached the authenticated button route, selected WhatsApp from 69 launcher entries using a 136-token prompt, and returned HTTP 202 after 4.44 seconds. USB independently confirmed com.whatsapp foreground. Earlier versions fell through to a gateway session lacking the Android tool identity. The old 503 followed a 12-second queue wait during prompt processing. All 19 router and 15 voice/Galaxy checks passed, including a 2.86-second clip, Markdown speech formatting and cancellation of a pending Talk consult. On-device presentation and replacement playback still need human confirmation.

Both skills.status and skills check reported 33 eligible, 26 disabled, none missing. The authorized headless inbox check found WhatsApp chat controls and Outlook application controls. Gmail redirected to accounts.google.com, so authentication was not confirmed. The inbox listener subsequently closed. No messages were sent.

The owner confirmed the 1.14 phone test worked. The interrupted audio stream was cancelled and the next request was accepted in 690 ms. Version 1.15 moved all three indicator states down 16 dp. The release build, original signer, USB installation and tailnet APK version header (16) passed. Final physical position awaits visual confirmation. Polite request prefixes now normalize before short-context selection.

### Galaxy follow-ups and credential rotation · 22 December 2026

- Reproduced the gap between gateway readiness and Termux reconnect. After recovery an authenticated synthesized request brought WhatsApp to the foreground from OpenClaw, independently checked over USB. A second restart and replay took 7.89 s including reconnection. The phone correctly reported WhatsApp already in front. The spoken follow-up “And why is that?” referred to the observed app state and acknowledged the unknown cause. The follow-up used 119 model input tokens and 627 ms to first model byte. This excludes transcription, gateway overhead and synthesis. Seventeen Galaxy and voice checks passed. The exact original Android failure code was not retained.
- MonitorRemote 1.2 (code 3) installed over USB with notifications still allowed. Both the private HTTPS and loopback routes returned 401 with the retired key and 200 with the new key. The served APK matched the signed release. The watchdog restarted the host without changing monitor power. Keep the retired credential invalid during any application rollback.
- Restricted MonitorRemote project and runtime trees to the owner, Administrators and SYSTEM. No unexpected access grants among 1459 objects at verification. Removed broad group write access from the two OpenRGB startup files and the AWAC MCP tree. Rechecked 2286 objects, validated OpenRGB compilation and verified live health. The original access descriptors are stored locally in D:/AI/Assistant/backups/monitorremote-dacl-before-20261222.json and assistant-entrypoint-acls-20261222.json. They contain the former permissive grants. If a service needs access, restore only the specific service identity. These machine-specific backups are excluded from the handoff.

### Independent restart checks · 22 December 2026

The Windows scheduler restarted the idle inference router after exit 4294967295 in 15.3 seconds, then restarted the gateway after exit 0 in 36.3 seconds. Times include detection and readiness polling. Each surviving service retained its PID and answered its health probe. MonitorRemote kept the same PID and returned the expected unauthenticated 401 through Serve. AWAC retained epoch 699 throughout. Serve returned 502 while its gateway backend was down. Recovery returned HTTP 200, with one Android node connected. No Windows reboot was performed.

Twenty-one router and restart tests passed. The burst limit used simulated event batches to avoid intentionally exhausting the live restart allowance. Both services also read real Task Scheduler events during recovery. The bound covers matching event-trigger exit codes. Ordinary retry settings remain in Task Scheduler. Missing event history is logged and permits normal startup.

### Galaxy cancellation · 22 December 2026

The owner confirmed spoken Stop on both the Side button and in-app Talk, plus cancellation while streaming typed chat. Wake Speaker reported PC confirmation and the server cancelled the next synthesis job. Chat generation ended as cancelled after 2.004 seconds. In-app Talk took 337 ms to transcribe and 765 ms to first model byte. The first PCM chunk completed about 1.94 seconds from server-side transcription start, excluding capture and phone playback. No reboot was needed.

The earlier Side button request took about 10 seconds from transcription start to model dispatch. Self-contained questions now skip app inventory lookup. Device actions retain live app discovery. Eighteen voice and Galaxy checks passed. Roll back the lookup change by reverting the speaker module change and restarting StartGateway.

### Cellular handoff and voice recognition · 22 December 2026

During the USB-observed switch to cellular, Wi-Fi and Wireless debugging both reported off. The paired OpenClaw node stayed connected. The owner verified Monitor Remote. Side button speech reached the PC over the network, but “List twenty countries” arrived as “Less twenty countries.” The full request used 8,474 tokens and incorrectly assumed a previous count. The first audio chunk completed about 10.8 seconds after transcription started. Skipping app discovery alone did not resolve cold dispatch latency.

The short voice parser now treats a misheard list verb with a numbered plural topic as a list request, subject to the same private-data, follow-up and action exclusions. Replaying the transcript through the local speech answer path produced twenty distinct countries with first streamed text in 651 ms. This excludes Android, gateway dispatch, STT and playback. Nineteen voice and Galaxy checks passed. To undo the parser change restore the previous voice/turns.mjs and restart StartGateway.

Wi-Fi returned but Wireless debugging stayed off. The authorized USB connection re-enabled it, preserving pairing. ADB remains dependent on enabled Wireless debugging and discovery on trusted Wi-Fi. Mobile voice and monitor connectivity do not imply mobile ADB availability.

### Unplugged Galaxy checks · 22 December 2026

With USB disconnected the owner confirmed the spoken list succeeded and the saved reply contained 20 countries. After Wi-Fi rejoined, Windows advertised both the stale debugging port and a numbered duplicate with a different port. Only the duplicate accepted a TCP connection on the configured Galaxy tailnet address. The new resolver selected that port. Termux reconnected on its own and returned ready. No pairing code was required.

An unplugged voice launch then returned unavailable. In this Termux client that result precedes execution. A separate authorized OpenClaw control call opened Calculator over Wi-Fi with USB disconnected and a subsequent foreground check verified the package. The gateway now allows one retry only for that pre-execution result after a fresh ready screen check. Ambiguous and dispatched actions remain single-attempt. Nineteen Galaxy and voice tests passed, including duplicate records, ambiguous launches and lock transitions.

### Wake Speaker 1.18 · 22 December 2026

On the Galaxy the original Side button activity left Android without a focused window for 10.5 seconds. The focusable 1.16 build opened Calculator unplugged but blocked other interactions. Version 1.18 (code 19) moves the indicator into a small non-focusable service overlay. The owner confirmed the solid pill, swiping beneath it and Calculator launch. A live window trace showed Home and then Calculator retaining focus while the overlay was displayed, and Calculator still focused afterward. The release passed Gradle assembly and signature verification, installed successfully and the private update endpoint advertised code 19.

Tap the pill to dismiss the indicator only. Disable Appear on top for Wake Speaker to remove it entirely. Voice still uses the Side button. To restore a prior build without erasing pairing, rebuild the desired revision with a higher version code and the same private signing identity.

### Single Wake Speaker app · 22 December 2026

Version 1.22 (code 23) installed over the existing app. Android registered the Speak shortcut. Samsung persisted .Listen for double press and resolved the launcher to .Main. The owner confirmed the Side button pill and spoken reply. The microphone capture, upload and playback were observed. The original launcher APK matched the saved rollback copy. Removed local.assistant.talk for user 0 with data retained. Rechecked the Samsung binding and launched .Main successfully. The private download matched the signed release. Reboot persistence remains untested.

### Side button dispatch · 22 December 2026

The gateway now loads its RPC module alongside transcription. It still checks the paired node after transcription, before any action. Side button turns skip the redundant speech-worker prime. Other gateway voice transcripts retain it. In separate fresh Node processes using the live local speech worker, the same synthesized list request and the real paired-node check, the first sample went from 1,481 ms sequential to 1,079 ms overlapped. Warm samples ranged from 295 to 452 ms with no demonstrated gain. This excludes chat generation and playback. After gateway restart the live button route rejected invalid authorization (403) and returned 204 for two silent PCM clips (268 and 276 ms). All 19 voice and Galaxy checks passed. Revert the speaker.mjs change and restart StartGateway to restore sequential loading.

### Resource admission · 22 December 2026

With a copy of the live AWAC status, the old chat guard admitted work with just 1 GiB of Windows commit capacity available. An absent GPU sample raised TypeError. Inference now reserves the configured RP margin against both commit headroom and physical RAM. Missing host or GPU readings defer work and surface as a telemetry fault. Missing GPU utilization alone skips standby preloading. After the planned router reload, the gateway process was unchanged and the Galaxy was connected. A live list probe returned 20 countries at the same 262144-token epoch 699. The 22 router and recovery checks included simulated RP and HEVC contention. This does not establish behavior under simultaneous live encoding and RP. Roll back router.py and health.ps1 together, then restart StartRouter while idle.

### Runtime dependency audit · 22 December 2026

A fresh production audit found 7 high and 13 moderate findings. Normal npm installation with registry overrides for parse5 8.1.1 and npm 12.2.3 succeeded with scripts off and the existing remote-fetch policy unchanged. A separate offline npm ci reproduced the install. All package changes were within those two dependency trees. Four HTML examples matched the original parser for both documents and fragments. The OpenClaw version stayed at 2026.12.16.

The live and clean npm audit reports matched exactly, with 0 critical, 4 high and 12 moderate findings. The high findings cover npm, init-package-json, promzard and tar. Bundled dependencies remain subject to the npm release, and the separate OpenClaw minimatch pin remains on major version 10. No forced downgrade or manual edit of bundled code was applied. The separate skills audit reported zero findings. OpenClaw security audit reported one informational item, zero warnings and zero critical findings. The gateway, private route, router and Android connection recovered. Skills check showed 33 ready, 26 disabled and no missing requirements. See evidence/dependency-status.json and the README rollback procedure.

### Obsidian connector · 22 December 2026

The note server moved from the shared MCP 1.26.0 environment to a dedicated MCP 1.30.0 installation. Hash-checked sync installed 30 pinned packages. An offline dry run found no drift and uv pip check passed. Release-specific PyPI metadata returned no advisories or yanked versions for those 30 packages at review time. See evidence/obsidian-packages.json. Other AWAC consumers still use the shared environment.

A direct stdio client listed three tools and searched and read the mounted vault. A temporary vault passed creation, overwrite refusal, traversal, hidden path and reserved name checks. The gateway accepted just the Obsidian command path and logged a hot reload with the same process ID. The CLI probe requires exclusive state ownership, so it ran against an isolated configuration containing only the deployed connector. It found all three note tools with no diagnostics. Android presentation remains a separate physical check.

### Overnight read-only checks · 22 December 2026

All 23 WUD files matched PackageHashes.json and update-policy.json matched the V19 baseline. The three gaming modules matched the installed AWAC source byte for byte. The 27 gaming, routing and startup-limit regression checks passed. The live health snapshot reported one standalone 4B at 262144 tokens, epoch 703. No active game was used.

The gateway, inference adapter, AWAC, Kuma collector, Monitor Remote and OpenRGB SDK listeners were loopback only. The two Tailscale HTTPS routes on 9444 and 9446 listened on the PC tailnet addresses. No managed browser listener was present on 18800 or 18801. Allow entries for the assistant state, desktop profile, isolated note environment, runtime, handoff, Monitor Remote release directory and both monitor key paths were limited to the owner, Administrators and SYSTEM. These checks cover the listed Windows resources only.

The live openSkydive idle window measured 536 by 5 pixels at (692, 0). The floating view, settings view, window effects and overlay state suites passed 228 tests. These are simulated UI interactions. On 22 December the first 1920x1080 WuWa sample still showed the notch. It was hidden 531 ms later and in all 39 subsequent fullscreen samples including the return from maximized Opera, where it was visible. Peak sampled aggregate VRAM during fullscreen was 21,571 MiB. AWAC reported large 131072 with compact 4B before and after, so standalone 4B scaling remains unverified. PresentMon recorded 328 intervals before the first switch (first 5.82 seconds, median 16.64 ms, p95 17.12 ms, maximum 399.41 ms). This short launch sample cannot establish sustained gameplay performance or attribute the stall. Local evidence includes wuwa-20261222-172247.csv and wuwa-1724-frames.csv.

### WuWa launch with standalone 4B on 22 December

The game started at 18:33:50. AWAC stopped the 262144-token worker at 18:33:52.384 and started the 32768-token runner at 18:33:53.221. It reported ready at 18:34:54.696 and the model API returned 32768 at 18:34:57.871. CUDA KV allocation fell from 4352 to 544 MiB. The switch took about 68 seconds from launch to API visibility.

The owner identified the five-minute PresentMon capture starting at 18:35:24 as loading, shader compilation or updating. The 15512 foreground presentation intervals averaged 57.98 FPS with a median of 16.65 ms and p99 of 22.00 ms. Three exceeded 100 ms (6015, 1541 and 1367 ms). All three occurred with the same 32K worker. Of 302 model samples, 299 returned 32768 at epoch 710 and three were unavailable outside those stalls. Sampled total VRAM peaked at 10569 MiB. This run does not measure the initial model reload, prove a cause for the stalls or establish gameplay performance.

Local evidence under D:/AI/Assistant/evidence includes wuwa-20261222-183405.csv and wuwa-1835-{frames,focus}.csv. Align PresentMon time with the observed process start by subtracting three hours. Keep only intervals whose endpoint was bracketed by two foreground samples at most two seconds apart.

### WuWa gameplay on 22 December

The five-minute gameplay capture in D:/AI/Assistant/evidence/wuwa-1903-{frames,focus,ram}.csv recorded 17,444 presents. Apply the same clock correction as above, split foreground runs on loss of focus or gaps over two seconds and exclude one second at each end. The 11,456 complete intervals retained covered 194.77 seconds at 58.82 FPS with p99 24.46 ms. Fourteen exceeded 100 ms. The longest was 580.82 ms at 19:07:25 with a 570 ms display gap.

All populated context samples showed 32,768. AWAC stopped its worker following a gateway timeout at 19:05:17 and recovery failed the 1 GiB physical RAM check. Three intervals over 100 ms preceded shutdown and eleven followed. RAM sampling began at 19:05:24 and reached 40 MiB available while the game was in the background. The later foreground stalls overlapped heavy page reads and two zero-idle disk samples. The capture cannot establish a single cause. AWAC still returned HTTP 502 immediately after capture.

On the deployed Monitor Remote, the owner confirmed that mouse movement after app Off left the display dark. The first implementation missed a delayed case-button wake. After 70b9ada the owner confirmed two short case presses worked without assistance. OpenRGB reported the off and on profiles 35 and 48 ms after queueing. Panel status then settled to on. This measures the controller queue to SDK response, excluding the time before queueing. Other programs requesting Windows display-off can trigger the same toggle.

OpenCode's isolated 27B high-effort run read the two authorized files and answered all six structured fields correctly. During the run a competing assistant request deferred with HTTP 503 in 339 ms. Following e4dd048 the denied-read trial returned after three denied reads instead of continuing past eleven. Output still contained a Markdown fence and the model attempted the parent directory. This trial does not establish reliable strict output after denial. The classifier suite passed 53 tests.

The heartbeat change in ecaac44 passed seven isolated cases with four local alert transitions. These exercised a corrupt previous snapshot, failed delivery, rejection, an invalid or missing endpoint, partial recovery and full recovery. The tests replaced networking and notification delivery. The scheduled check at 05:35:44 recorded a real acknowledgment with no component failures.

### Unplugged measurement and contention · 22 December 2026

With continuous listening disabled and power saving enabled, Galaxy device.status returned 100%, 98%, 94%, 91% and 88% at roughly 15-minute intervals between 04:55:10 and 05:55:12. All five samples reported unplugged. The owner used the phone for display tests during the interval. This is a whole-device drop of 12 percentage points over one hour of mixed use. It cannot establish either app's contribution or a steady idle rate. The local sample log is evidence/battery-samples-20261222.jsonl.

At 05:55:44, AWAC reported a 131072-token 27B and compact 4096-token 4B at epoch 705. Only 2658 MiB RAM and 1897 MiB VRAM were available. The assistant deferred admission for memory pressure and released the speech cache. The private gateway route, desktop listener and Kuma heartbeat remained available. One earlier guarded request at this epoch spent 9642 ms on 9045 input tokens and returned its first byte at 10272 ms. This is evidence of real contention and degraded latency. It does not identify the competing workload as RP or HEVC.

The staged Wake Speaker reply handler held an idle authenticated request for 45053 ms and returned 204. A synthetic transcript inserted at second 28 of another request produced one audio write and HTTP 200 after 28084 ms in the isolated handler with stub synthesis. Nineteen voice and Galaxy tests passed. The new interval implies about 80 instead of 144 idle requests per hour, before connection overhead. The live gateway was left running on its previous code. Confirm activation on the next planned gateway load before a battery comparison. For rollback restore the 25000 ms initial deadline in voice/speaker.mjs.

### Provider retry budget · 22 December 2026

Two live OpenClaw runs ended with server_error and seven retries each while AWAC was reserved or under pressure. The 06:00:44 snapshot showed chat admission restored at epoch 705, with 3904 MiB available RAM. Standby speech loading still deferred under its separate memory guard.

With retry.provider.maxRetries set to two, the installed OpenClaw embedded CLI in an isolated state directory made exactly three calls to a loopback Ollama test endpoint returning HTTP 503. It surfaced the failure 2974 ms after the first request. With the same setting and one 503 followed by a successful response, the second call came after 1260 ms and the CLI returned the expected reply. The settings loader read two from the deployed main agent directory. No live failure was induced. The running gateway's cached sessions may retain their previous policy.

### Cold speech startup · 22 December 2026

Four fresh CPU worker processes ran in candidate, baseline, baseline, candidate order with files already cached. Using the same 1.19-second synthetic request, recognition averaged 3396 ms before and 2457 ms after overlapping model loading. Time through the first short synthesized reply averaged 3870 ms before and 2893 ms after. Outputs matched, including PCM comparisons. Repeated standby, warm-up, silent interruption, cancellation and synthesis after cancellation passed. These measurements exclude model generation, gateway processing and the phone.

The live authenticated router loaded the new worker on demand. Cold recognition took 3305 ms, short PCM synthesis 863 ms, repeat recognition 266 ms and a negative interruption check 230 ms. One subsequent synthesis request returned 503 under memory pressure. After headroom recovered, the router recognized five synthetic phrases, including “Hey, open WhatsApp”, “Stop” and “Cancel”, in clean audio and with 12 and 5 dB white-noise SNR. All 15 results matched after case, punctuation and number normalization. No device action or audible playback occurred. The owner's voice and room noise still require a separate check. See evidence/speech-startup-20261222.json.

For rollback restore voice/synthesize.py from the prior commit and allow the idle worker to exit. The next admitted speech request starts the previous version. AWAC admission thresholds and reservation checks were unchanged.

### Opera and inbox routing · 22 December 2026

The existing Browse extension reported a compatible connection. Windows identified Opera GX as the client connected to the loopback relay. An agent-created background tab fetched the local gateway health endpoint. The extension read a successful live status from its snapshot and closed the test tab. No account page was opened. Opera and the separate OpenClaw browser profiles do not share proof of authentication.

Before the fix, direct navigation without the inbox profile passed through, and a node-targeted request could receive the configured Gmail account selector. The inbox hook now requires the dedicated profile for direct navigation to those hosts, rejects node and sandbox targets and explicitly selects the host. Three policy tests passed, including the URL aliases, approval requirements and unrelated browser requests. The gateway loaded inbox-review generation 3 without a restart. The headless profile configuration and local account selector matched the intended student account. Live sign-in is still unverified. To roll back restore the previous inbox/index.mjs and run ./claw.ps1 plugins reload inbox-review when the browser is idle.

### Live speaker interval and skills · 22 December 2026

OpenClaw reloaded awac-voice alone at generation 4. One outstanding reply request failed as the previous instance was retired at 06:13:15. The authenticated companion reached the new handler at 06:13:20, followed by two standby requests 45.15 and 45.07 seconds apart. The router deferred preloading under its memory guard. The gateway process stayed up, the unauthorized reply probe returned 403 and one Android node remained connected. This verifies the new polling interval. It does not measure battery savings. The live skills inventory and CLI agreed on 60 entries with 26 disabled and no enabled entries missing requirements. Both model-usage and things-mac remained disabled.

### Windows image dependency check · 22 December 2026

The installed bridge and an isolated Pillow 13.0.0 wheel each failed the same two tests before the fixture correction. The expected click picked up the installed driver's quick option before pytest disabled it. Source dbde39a now checks the plain command directly. No driver, approval or runtime behavior changed.

With plugin autoload disabled, the embedded Python 3.12 interpreter ran pytest with pytest_asyncio and -m 'not live' over pixels, appearance, color_block, screen_stream, watch_area, watch_click, screen_text, screen and plan_region. Both installed Pillow 12.3.0 and isolated 13.0.0 returned 222 passed, 77 skipped and 523 warnings each. Skips covered macOS, POSIX shared memory and optional OCR. These targeted tests exclude live input and the other CI suites. Replaying the desktop patch against 7312caf in a temporary Git index reproduced the source tree exactly.

Keep the installed dependency unchanged pending a supported fix. Version 13 exceeds both package bounds and still has the [ImageMath advisory](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9). No direct ImageMath import was found in the reviewed desktop sources. Indirect exposure remains unverified.

### Wake Speaker 1.23 outage recovery · 22 December 2026

The Galaxy reported 82% unplugged with power saving at 06:22:21, down from 88% at 05:55:12. The interval crossed the gateway poll change and preceded this APK. It cannot isolate app usage or prove battery savings.

The old reply listener waited five seconds after every connection failure. An isolated Java run of the updated listener with simulated connections recorded delays of 5, 10, 20, 40, 60 and 60 seconds. HTTP 204 and 200 reset the delay, a semaphore release interrupted the wait and HTTP 403 stopped the service. No recorded speech was replayed. Gradle :app:assembleRelease passed offline. The new APK matched the existing signing certificate and requested permissions. The private Tailscale endpoint advertised code 24 and served the exact signed APK by SHA-256. The Galaxy still needs installation and a physical reconnection test.

### Wireless Android updates and speech tests · 22 December 2026

Encrypted ADB over the Galaxy tailnet address matched the existing serial binding. Installed Wake Speaker 1.23 (24) and Monitor Remote 1.3 (4) in place. Both installed base APK hashes matched their signed releases. Android retained both notification grants, Wake Speaker microphone and overlay access and Samsung's Listen binding. A cold Monitor Remote launch showed Display on and PC connected. Job 9444 was periodic and persisted. The phone remained unplugged.

Before installation the Galaxy reported 82% at 06:22 and 71% at 12:19. Android estimated 1.78 mAh for OpenClaw, 0.115 mAh for Wake Speaker, 5.05 mAh for Monitor Remote, 3.14 mAh for Tailscale and 1.78 mAh for Termux over 7h26m since 04:54, including 5h55m screen off. These UID estimates span mixed use, exclude some shared costs and cannot measure the new versions in isolation.

The first WhatsApp request was transcribed as “Hey, open what's up.” The general agent returned NO_REPLY. The new voice matcher checks a unique installed label with a doubled letter or vowel variation only on explicit standalone launch requests. AWAC still decides intent. A second attempt during port changes reported no Termux listener. Once the paired loopback transport recovered, three gateway status checks succeeded. The 12:30 voice retry produced the launch confirmation and an independent foreground check verified WhatsApp. Recognition took 328 ms, model selection 1137 ms over 152 input tokens and speech synthesis 1103 ms. This excludes device launch and transport.

The first counting test showed repeated failed interruption checks. The router now prioritizes queued interrupts and drains abandoned recognition replies for up to a second. The new 2 GiB explicit speech floor leaves the chat reserve and background cold preload threshold unchanged. The live worker transcribed its own synthesized Stop with a 1105 MiB working set and 1879 MiB private commitment alongside the 27B and 4B deployment. This sample does not establish peak usage across all requests. Tests passed for 25 router and startup checks and 20 voice and Galaxy checks. Restore router.py from 88f1f45 and restart StartRouter while idle to roll back both router changes. Restore voice/speaker.mjs from the parent of 88f1f45 and reload awac-voice to roll back matching.

With the router changes the Galaxy received five HTTP 204 stop decisions and one 200. The owner reported a missed command at five and successful interruption after repeating at twenty. No raw stop audio was retained. Version 1.24 (25) extends the pause boundary to 200 ms and keeps one queued clip during an in-flight check. The capture loop retained both halves of a simulated word through a 140 ms internal pause and a 1.6 s backlog. The offline build and signature comparison passed. Both the installed Galaxy APK and the Tailscale download matched the new signed file. The Samsung shortcut, overlay, microphone and notification permissions persisted. A subsequent synthetic speech probe returned 503 under real contention, with available RAM sampled at 1358 MiB.

### Speech and 27B memory sharing · 22 December 2026

A one-time WSL clean page cache release coincided with available Windows RAM rising from 2772 to 3106 MiB. No persistent WSL or container settings changed. Limiting NumPy's OpenBLAS pool in the speech process and shrinking ONNX's CPU arena between phrases reduced private committed memory after two repeated test phrases from 2078 to 1110 MiB. The physical working set fell from 1306 to 1133 MiB. A seven-phrase run held steady at 1110 MiB private after each phrase and transcribed synthetic Stop correctly. With the embedded desktop Python, a separate 128-square matrix test returned the same answer with private commitment falling from 788 to 49 MiB. The desktop.ps1 setting takes effect at next launch.

After the router restart, synthesis and transcription succeeded with 1105 MiB private commitment. Available Windows RAM was 2985 MiB and commit headroom was 3393 MiB. The resident 27B returned HTTP 200 at unchanged epoch 705 with first byte at 1063 ms for a 19-token prompt while speech stayed loaded. The 31 router, startup and simulated gaming checks passed. To roll back restore voice/synthesize.py, desktop.ps1 and router.py from ac7a51b and restart StartRouter when idle. Neither AWAC's configuration nor its active model lease changed.

### Side button streaming and playback contention · 22 December 2026

The 12:40 counting request took 315 ms to transcribe. The phone received acceptance after 614 ms from upload start. The request remained in flight without an answer until a targeted cancellation at 12:43:46. After retained work settled, the live gateway reloaded awac-voice generation 6. On the next physical count request, transcription took 622 ms, the resident 27B returned its first token in 858 ms and the first audio conversion took 919 ms. The interval from transcription start to first generated audio was 2665 ms. The owner heard playback stop at nine after asking at seven, but a competing request blocked interruption recognition and further synthesis. This does not establish spoken cancellation.

After separating already admitted CPU playback from the model queue, the live router recognized a synthetic 16 kHz Stop clip in 38 ms. The 32 Python and 21 JavaScript checks included pressure, expiry, cancellation and streaming. To roll back the playback window restore router.py from e32a0c3 while the router is idle and restart StartRouter. For the Side button route restore voice/speaker.mjs from c2e35ee and reload awac-voice with no active turns.

### Side button queue and wireless recovery, 22 December

A list request with a spoken hesitation took 435 ms to transcribe. The full agent path then waited roughly 50 seconds before an 8,475-token request with 9,145 ms to first token. The active plugin now normalizes isolated hesitation sounds after list, name and count. Replaying the transcript against the resident 27B reached the first phrase in 1,176 ms and generated the first audio in 4,251 ms. Synthesis alone took 3,071 ms on this run. No handset playback time is included.

The gateway accepted two independent sessions and allowlist-only execution without restarting. Host commands outside the saved policy fail immediately. Existing send confirmations and Android pairing remain unchanged. The Galaxy returned a ready Termux status after Wireless debugging was re-enabled and its authenticated TLS endpoint rediscovered.

### Speech warm-up and speaker echo, 22 December

The same request reached first audio in 1,808 ms with the updated router and a preloaded worker. First token took 772 ms. A Galaxy request then took 496 ms to transcribe, 829 ms to first token and 832 ms for its first audio conversion. The owner confirmed quicker speech but the phone received negative interruption decisions.

Mixing synthetic playback into a spoken Stop reproduced the missed command. The updated live worker recognized Stop at five playback gains from zero to twice the reference level with delayed, filtered playback. Playback alone returned silence. The six local interruption requests took 56 to 72 ms each. The owner confirmed physical interruption on the Galaxy at 13:10. The phone recorded two negative decisions then HTTP 200 and Stop confirmed by PC. The last check took 56 ms on the worker. The router cancelled the next audio conversion. On that request, transcription took 282 ms, first token took 905 ms, and the PC completed first audio 2.17 seconds after transcription started. To roll back, revert ba2eeb4 for echo filtering or e803f55 for admission behavior, then restart StartRouter while idle.

### Galaxy Recovery 1.0, 22 December

Built and signed a separate 25,279-byte APK for Android 16. Verified its v3 signature and matched the installed APK hash over the paired TLS connection. The Galaxy granted secure settings and notification access to the helper. Termux did not have the secure-settings grant. The foreground notification showed one action. Only the helper can start its private recovery service.

At 13:16:00 the original connection dropped. At 13:16:22 discovery reported both the old and replacement ports. OpenClaw returned a ready 1080 by 2340 status by 13:16:34 before the PC ADB client attached. The new connection passed the paired serial check. The switch was on and Galaxy Recovery was running. This verifies recovery for that transition. At 13:17:09 the connection dropped again. The owner confirmed leaving home. OpenClaw reported cellular service at 13:18:52. The authenticated node answered device status, the PC received speech standby, and Monitor Remote returned off from its authenticated host endpoint. Native wireless ADB is unavailable on cellular. No display or power action was sent. Reboot startup remains untested.

### Wake Speaker 1.25

The gateway reloaded awac-voice generation 8. The 22 targeted Node checks passed. Android release assembly and lint passed with seven warnings on backup configuration and translatable text. Version 26 matched the existing signing certificate and requested permissions. The private download returned the exact signed APK. The connected Galaxy reported Calculator as enabled and launchable over the remote node connection. The 1.24 APK is retained in the private backup directory. To withdraw the update, restore that APK and publish code 25. For an installed 1.25 client, publish a newly signed build with a higher version code instead of removing application data.

### Side button launch and voice match, 22 December

The owner confirmed the requested launch worked away from home but reported a slow recording endpoint. The updated detector passed standalone JVM checks for silence, pauses, clicks and steady background noise. No original microphone audio was available for replay.

An API 35 emulator enrolled a synthetic voice with three distinct phrases, accepted two new commands from that voice and rejected both other test voices. A clip with a speaker change was rejected and deleting the profile succeeded. Short checks took 36 to 55 ms on the emulator. This does not measure accuracy on the owner's voice or simultaneous speakers.

Wake Speaker 1.26 (27) built with zero lint errors and 16 warnings, including ABI, localization, dependency path and backup warnings. The private updater served the signed 45,344,304-byte ARM64 package with the existing certificate and permissions. No test audio or profile is in the APK. To withdraw the update, restore the private 1.25 backup and publish code 26. To disable matching on an updated phone, use Delete voice profile.

### OpenCode scoped reviews, 22 December

The local OpenCode profile references the workspace autoclassifier directly. Commits bb9bedf and 3258ff5 exclude unrelated vault context on restricted or named-file reviews, omit an unavailable read tool, and recognize an explicitly requested all-null JSON response for inaccessible sources. All 71 classifier and recovery checks passed. The shared service was left running. The following runs used a fresh isolated CLI process with the configured high-effort 27B.

Before the handoff correction, two denied reads produced the requested six nulls followed by an extra explanation. Afterward, the same request produced exactly two denied reads and one JSON response with six nulls. In a separate isolated profile granting reads only for the two fixture paths, the CLI read both files once and returned one JSON object. All six values matched the source, including the 900-second window, sixth matching event, exit code 75, Gateway-only zero exits, unavailable event log behavior and the exact test name. Shared user permissions were unchanged.

The 13:31 live OpenClaw security audit returned zero critical findings, zero warnings and one informational attack surface summary. This does not cover dependency advisories.

### Scheduled configuration integrity, 22 December

On PowerShell 7.6.11 the deployed health command exited zero. A separate disposable fixture matched the baseline, then detected an added allowlist entry, malformed retry settings, an empty runtime manifest and a missing lockfile. The existing CheckHealth task ran at 13:40 and recorded no drift, no failures and a Kuma acknowledgment. No live outage or configuration change was induced.

The gateway reported 34 eligible skills and 26 disabled, with no other states. The CLI also counted zero missing requirements but logged a passive refresh warning on exit. The skills production npm audit counted zero findings. OpenClaw runtime npm audit still reported four high and twelve moderate findings. Registry metadata for 2026.12.17 retained the same pins for npm and minimatch. No forced package change was applied.

### Recovery and monitoring checks, 22 December

MonitorRemote commit 501aebf validates the local /status response used by Android and checks the same route over Tailscale without sending credentials to the proxy. Thirteen isolated response checks passed. The live scheduled task returned ready and reachable with exit zero, the same host process and no restart. A separate authorized read reported display off. No power commands were sent.

On the API 35 test emulator, a debug build of Galaxy Recovery with synthetic enabled preferences and no matching VPN started its foreground service after reboot. Wireless debugging stayed off. After tapping Pause recovery in the app and rebooting a second time the preference remained false, the service was absent and debugging remained off. This verifies the receiver and opt-out paths on the emulator only. Samsung startup, Termux, Tailscale, Monitor Remote and the official node still need a physical reboot test.

During the second emulator boot the host had 5,290 MiB available RAM but only 1,868 MiB of commit headroom. Speech preloading deferred. The emulator and the idle build daemon were closed. Commit headroom recovered to 7,129 MiB and the next standby request warmed the CPU worker successfully. Use --no-daemon on one-off Android builds when sharing the PC with resident models.

### Galaxy, notes and overlay · 22 December 2026, afternoon

The signed Wake Speaker 1.27 upgrade kept the sample dialog open during capture. Version 1.28 installed over it with the same signer and permissions. The release build reported no lint errors and 16 warnings. Candidate stop checks previously reduced volume to 22% and then restored it. They now leave gain alone. Enrollment with the owner's own voice and subjective volume consistency require confirmation.

Galaxy Recovery 1.1 restarted itself after the signed update. The paired Galaxy remained on the same Wi-Fi when Wireless debugging was turned off during a controlled test. Discovery found the new encrypted port after 5.88 seconds. The verified Windows client reconnected, then the Termux status tool returned ready. The signed release hash matched the installed helper. Pause before intentionally disabling debugging. To restore previous behavior, rebuild the preceding helper with a higher version code and the same signer.

The original voice request was transcribed correctly and ended with an acknowledgment without any action. Follow-up testing exposed a missing session grant and an invented package. The authenticated Side button path now passes only matches from the launchable app inventory. A run must match both the session and the active request ID. The physical Galaxy opened Calculator, entered the requested expression and returned a verified display of 20. The owner confirmed completion. In the warm synthetic replay at 17:16, transcription took 358 ms and the first acknowledgment took another 619 ms to synthesize. The first actual model token took 9575 ms on 8608 input tokens. A Galaxy progress notice appeared after the first tool call. The last assistant answer matched the display and the final audio was generated. This does not measure network transit or the moment playback started.

A live chat selected a note and a short follow-up requested a clickable link. The next action used the previously identified path. An independent replay with only the filename resolved the nested note in a single tool call. The owner repeated the request in OpenClaw on the Galaxy and confirmed the PC-hosted note opened. A jsdom check loaded the private HTTPS viewer and verified its inert text against the PC file. Malformed and unknown tickets returned 404. An expired test ticket returned 410. To withdraw the feature, revert the viewer and link tool together, restore workspace instructions, and reload awac-voice while idle.

The Windows process was running without a bar window. After installing openSkydive 005cb60 the 536 by 5 topmost notch survived WM_CLOSE. Quit remains available in the tray. The initiating cause of the original missing window was not observed. The local release build, 669 interface tests, 317 Rust tests and Clippy passed. The broader Windows run had 2303 bridge passes, 215 skips and 19 failures involving a missing monotonic clock constant or symlink privilege. The build scripts reported 159 tests with 29 skips and three Linux driver failures. No external model demos or WuWa run. To roll back, quit from the tray, restore backups/openskydive-before-close-guard.exe to both the installed and overlay-ready executable paths, then use desktop.ps1.

### Inbox retirement and Opera verification, 22 December 2026

The dedicated headless browser returned Microsoft's sign-in page, Google's account chooser with both accounts signed out and WhatsApp Web's QR login screen. No messages were sent. OpenClaw deleted the inbox profile and the dedicated integration was removed. The private Google CLI, its archive and the account selector were removed. Both packaged mail skill directories were removed. The live inventory showed 32 eligible skills and 25 disabled. Check again after runtime upgrades. General browser activity still updates the cleanup marker. The before and after hooks passed local activity checks. The general managed browser was stopped. Opera's paired extension opened the example domain, reported Opera and the correct page title, then closed the test tab with zero agent tabs left. No ordinary Opera sign-ins were changed.

### WSL and controller recovery, 22 December 2026

Before maintenance, the gateway and all three workload gates reported zero active work. The network watchdog restarted Docker during the first stop, leaving the VM at 10240 MiB. Using the existing engine-recovery.pause mechanism during the second stop allowed WSL to exit. The pause was released after Docker startup. Hyper-V reported 9216 MiB guest-visible memory, and all 38 container names matched the preflight inventory. The controller's runtime recovery rejected maintenance mode and exited. The scheduled watchdog started a fresh controller at 20:51:12. The normal-mode request restored all producer gates and CUDA 4B at 262144 tokens, epoch 712, by 20:54:00. The model start to ready interval was about 59 seconds. This timing measures a maintenance transition. Compression was about 1.2 GiB after startup with about 4 GiB available. Simultaneous workload capacity remains unverified.

Rollback for WSL uses D:/AI/Assistant/backups/wsl-before-ram-v1.ini. Compare it against the current user .wslconfig and restore the previous memory and reclaim settings during an idle maintenance window. Stop Docker Desktop normally with the network watchdog's maintenance pause held, check for other running distributions before stopping WSL, then start Docker and release the pause. Verify controller mode, model, container inventory and health checks. Never restore the retired inbox profile or account selector as part of memory rollback.

### Post-maintenance checks, 22 December 2026

- AWAC startup now waits up to 60 seconds for the exclusive WUD lock. Five isolated lock checks passed, including delayed acquisition and timeout. The live worker loaded in 58.7 seconds. The 4B model reported 262144 tokens, inference admitted requests and Kuma acknowledged the check. No live lock timeout was induced.
- All 38 containers were running. The Memory Compression working set fell from about 4.5 GiB before maintenance to 1.4 GiB afterward. This snapshot cannot establish long-term savings. The pressure task checks idle containers below 4 GiB available and limits reclamation to inactive file cache. Live inspection selected none with adequate free memory. A simultaneous workload test is still pending.
- The Side button now skips app lookup for unrelated questions, negated launches and explicit PC targets. Empty matches no longer add Galaxy instructions. All 28 voice and Galaxy tests passed and the gateway loaded the voice plugin without restarting.
- For rollback, restore the cache task script from the Assistant backups file cache-pressure-v2.ps1 while the task is idle. For AWAC, use the protected assistant-recovery-v1 rollback set in maintenance with idle inference. Restore the matching launcher and modules together, verify hashes and recheck normal admission and model context. For voice, revert e4be592 and reload awac-voice when idle.

### Follow-up measurements, 22 December 2026

At 21:07 the private working sets were 7915 MiB for WSL, 129 MiB for Python and 168 MiB for PowerShell 7. Several Python pairs were virtual environment launchers and their workers. The OpenCode watcher had one live PowerShell instance. Linux reported about 3.8 GiB available inside WSL, including reclaimable memory. This is not additional free Windows RAM. The compression working set rebounded to 2265 MiB, so the post-restart reduction is not a steady baseline.

The OpenCode context verifier ran the installed CLI against a temporary copy of the active profile with an isolated status provider. The same process observed 32K, 64K, 192K, 256K and 128K in 1.04–1.54 seconds each. An unverified runner caused no write. A damaged profile recovered. This tests profile synchronization, not GPU model switching.

The voice plugin passed 29 voice and Galaxy tests and reloaded as generation 5. A new unrelated why question no longer brings back the previous device command. The previous prompt report listed 8885 tool schema characters and 569 skill prompt characters. The installed catalog keeps core coding tools directly visible. A local 4B probe with only shared instructions and a fixed short query used 607 tokens instead of 837. Both replies matched. Cache warmth differed, so these timings cannot establish a latency improvement. For rollback restore workspace/AGENTS.md from the parent of 4de0d02 to both the repository and active workspace after checking local edits. Revert 567b795 separately and reload awac-voice if required.

The owner confirmed Voice match is on. Physical rejection and timing remain to be tested. The live gateway security audit reported one informational finding, no warnings and no critical findings. Assistant key ACLs listed only the owner, Administrators and SYSTEM. Ports 18789, 18791, 28894 and 11434 listened on loopback. The Tailscale Serve configuration showed no enabled Funnel. The npm dependency audit is separate and still open.

### Mixed-load acceptance, 22 December 2026

AWAC switched from CUDA 4B at 256K to 27B at 128K in about 42 seconds. OpenCode, AWAC and the resident model agreed on 131072. The full status pipe timed out during the change, while the dedicated progress endpoint remained responsive. A ten-second synthetic 1080p NVENC HEVC job held a real hevc-validation ticket. A coding request via the local inference API returned x * x while the assistant failed with HTTP 503. After the router change the same two probes returned 200 in 0.31 and 0.76 seconds. A longer coding probe then overlapped the assistant's first check. It finished in 0.87 seconds. The assistant waited and returned the correct answer in 1.78 seconds while the encoder remained active. All encoders exited 0 and all tickets were released. This tests coding inference, not a full IDE agent run.

The return to 4B took about 71 seconds. Epoch 717 reported 262144 on CUDA0. The first request exceeded an 18-second client timeout. Runner logs show 26.4 seconds evaluating the first 16 tokens. The following streaming check returned OK within 0.77 seconds. All 38 containers remained up after the test. These checks do not prove immunity to sustained overload.

To roll back the overlap policy revert this change, verify both queues are idle and restart only the Assistant StartRouter scheduled task. Confirm health on loopback port 18791 and run test_router and test_startup_limit.

### OpenClaw direct matcher update, 22 December 2026

The pinned OpenClaw runtime now overrides its direct minimatch 10.2.6 dependency with 11.0.21. The only new dependency is @isaacs/nonrecursive-glob-match 1.1.9. A clean staged npm ci with install scripts disabled passed. Both the staged and deployed packages passed 915 comparisons and assertions on path matching and literal escaping. The active configuration validated, the gateway became ready, the paired Galaxy reconnected and the tailnet endpoint answered. The OpenClaw security audit returned zero warnings and no critical findings.

The npm audit still counts four high and twelve moderate findings. The direct minimatch path is absent from the audit, but npm 12.2.3 bundles a separate affected copy. Do not replace files inside npm by hand. Recheck bundled glob, minimatch, promzard and tar on the next compatible npm release.

For rollback when idle, stop StartGateway in the Assistant task folder. Restore minimatch into runtime/node_modules, package.json and package-lock.json into runtime and .package-lock.json into runtime/node_modules from the before-minimatch-11 backup. Revert the corresponding repository package files. Start the gateway and verify configuration, readiness, Galaxy connectivity and inference. Rollback restores the old direct dependency finding.

### Standalone 4B CUDA cache, 22 December 2026

The reviewed cache release was installed after idle checks and a protected backup. A second maintenance cycle stopped the first process and loaded a new one. Both used CUDA0 and 262144 tokens. The same local streaming request used 16 input tokens, returned OK and completed with HTTP 200 both times.

| Measurement | Empty cache (718) | Reused cache (719) |
|---|---:|---:|
| Controller start of model load to worker ready | 60.57 s | 6.84 s |
| Controller start of model load to residency restored | 63.46 s | 9.66 s |
| First prompt evaluation | 26.177 s | 0.282 s |
| First visible token from client request | 26.775 s | 0.680 s |

These are separate process starts on the same Windows boot. The full second maintenance cycle took about 111 seconds including service pauses and restores. The cache held 23 files totaling 20,416,312 bytes after each request. OpenClaw, the tailnet endpoint and all 38 containers returned healthy. See the standalone CUDA cache section of README.md for rollback using assistant-cache-v1. A new GPU driver or an empty cache may require another cold start.

## Galaxy voice and power check, December 22

The unplugged Galaxy fell from 89% to 76% over 60 minutes of mixed use with power saving enabled. This measures the entire phone. In a separate 89-minute since-charge window, Android attributed 12 percentage points to screen-on use and one to screen-off use. OpenClaw and Wake Speaker were estimated at 0.57 and 0.30 mAh respectively. This was not an idle endurance test.

A wireless Side button request produced a verified 19 and steady volume. The first calculator attempt rejected spaces around the operator and the period between two commands prevented early acknowledgement. The updated adapter accepts spaces around operators, recognizes sentence breaks and waits for the final result instead of reading intermediate model attempts during compound actions.

Active speech RMS spread across 12 synthetic phrases decreased from 2.8 to 0.64 dB. The updated echo filter recognized Stop at nine simulated playback gains from 0 to 1 and ignored playback alone. These are synthetic tests. For rollback of these voice changes restore the router, voice and Galaxy source files from 1e83e62 and restart the idle StartRouter and StartGateway tasks. This preserves the standalone CUDA cache.

### Side button tool selection

The Galaxy Calculator prompt report listed 16 tools with 8,885 schema characters and 561 skill prompt characters. For matched app requests the router now includes Galaxy control and three discovery tools. Other tools return after a non-Galaxy call. The full gateway authorization policy still applies.

A paired local 4B probe with the observed tool names, real Galaxy schema and synthetic parameters for the other tools fell from 2,117 to 851 input tokens. Both requests selected Galaxy status without executing it. This is a schema comparison only. Real device latency also includes gateway preparation, speech, app discovery and execution. To roll back this filter revert ddd9e69 and restart the idle StartRouter task.

### Container pressure checks after the 9 GiB WSL change

At 22:09 Windows reported about 7.1 GiB available. Private working sets were 5,233 MiB for WSL, 2,398 MiB for Memory Compression, 1,070 MiB for the warm CPU speech worker and 28 MiB for the OpenCode PowerShell watcher. The WSL kernel reported 8.72 GiB usable, 3.67 GiB available and zero recent memory stall averages. Shared working sets must not be added together. These observations are workload dependent.

All 38 containers were sampled individually. The 10 background candidates now require two clean samples with stable file refault and major fault counts. The task reduces the remaining per-container allowance when host pressure eases. Read-only inspection found all six counters on all ten candidates and requested zero reclaim with 7,972 MiB available. Simulated pressure verified the gaming cap, shrinking allowance, disk activity and fault guards. This does not measure savings during gameplay.

For rollback while ReleaseCacheMemory is idle, restore D:/AI/Assistant/backups/cache-pressure-before-refault.ps1 to the current user's LocalAppData/AWAC/MemoryPressure/Invoke-AwacMemoryRelief.ps1. Verify the restored file with -Inspect.

### Access and overlay recheck, December 22 at 22:16

The production npm audit still reports four high and twelve moderate findings. The affected glob, minimatch, promzard and tar paths are all inside npm 12.2.3, the registry's latest npm at check time. The proposed automatic change would downgrade OpenClaw to 2026.9.6. No downgrade was applied.

The local file permissions check covered 45 selected key, certificate and configuration files under the Assistant state, desktop and packages trees. No allow entries outside the owner, Administrators and SYSTEM were observed. The gateway, router, OpenCode and inference listeners were loopback only. Tailscale Serve had zero enabled Funnel entries. Unauthenticated voice reply, button, interrupt and Termux session requests returned 403. The speech endpoint returned 401 and note lookup without a ticket returned 404. These checks do not establish the full tailnet policy.

The running openSkydive process had one visible topmost Tauri window at (692, 0) measuring 536 by 5. The five focused interface suites passed 164 tests. Five native policy tests passed in the existing debug test binary. They cover minimized windows, pin and task priority, focus transitions and monitor coverage. A physical WuWa session and a new hands-off input run remain separate checks.

### Galaxy control after the gateway reload

Three consecutive authenticated status calls against the old bridge returned ready, HTTP 500 and HTTP 500. The updated bridge waits up to 1.5 seconds before submission for Termux to renew its poll. A cancellation while waiting sends nothing. The 30 Galaxy and voice checks passed, including rejection of duplicate results.

After the gateway restart the Galaxy node reconnected before Termux. One early status request failed. Termux recovered automatically about 15 seconds after observed gateway readiness. Five consecutive status requests then returned ready. These were read-only checks without screen inputs. They do not establish recovery after a phone reboot or network change. To roll back revert 0231958 and restart the idle StartGateway task.

### Speech standby overhead

After one successful standby on the live router, three consecutive duplicate requests returned 204 in 14 to 26 ms without another AWAC poll. A regular synthesis produced a 24 kHz WAV with 30,720 frames and the next heartbeat was skipped. The scheduled health task exited 0, showed speech cached and reported an acknowledged Kuma push. All 35 router and startup checks passed. To roll back revert 66f03bf and restart StartRouter while idle.

### Galaxy startup prerequisites and speech comparison

Android reported boot receivers for Termux:Boot, Galaxy Recovery and Tailscale. Recovery had its settings grant and Wireless debugging was enabled. OpenClaw 2026.12.100 had no boot receiver. The Termux client can launch it only after connection when the phone is unlocked on Home. Wake Speaker 1.28 starts its listener from the Side button. At inspection both microphone operations were idle and all five foreground services were running. The temporary Windows ADB connection was disconnected. This does not confirm behavior after a reboot.

A CPU-only Parakeet comparison used nine phrases in three synthetic voices at 24 kHz. After ignoring punctuation, case, spacing and the spelling of twenty, the current recognizer matched 27/27 clean, 27/27 with simulated fan noise, 24/27 with muffling plus noise and 27/27 with hum. Spectral subtraction reduced the total from 105 to 103 of 108. A separate conditional low-pass trial tied the baseline. Neither filter was deployed. Synthetic results do not measure congested speech or speaker rejection on the owner's phone. No phone audio was collected.

### Voice replay, Galaxy app discovery and early audio

A synthetic Calculator request came back from the live recognizer as two comma-separated instructions. It previously skipped acknowledgment. The corrected request selected one installed target and stayed on the multi-step path in three replays. The plugin called the live gateway for the paired node and its app inventory. No launcher, chat submission or phone playback was requested. From the start of PC transcription, the first acknowledgment clip was ready in 1.02 to 1.33 seconds. App lookup alone took 4.03 seconds on the first trial, 186 ms on a later fresh trial and 1 ms on a cache hit. For a separate twenty-country request, the first PCM clip was ready at 1.65 seconds, before the complete text at 1.84 seconds.

The gateway keeps only launchable app labels and package identifiers for up to ten minutes in memory. A miss can refresh the list after one minute. Switching devices requires a new lookup. All 34 Galaxy and voice tests passed. For rollback revert c7fb2a7 and restart the idle StartGateway task. A physical test is still needed to check the time heard at the phone.

### December 22 follow-up

The owner heard the early acknowledgment and confirmed 14 + 9 displayed and spoke 23. Two invalid typing attempts preceded the verified result. The later WhatsApp test opened the requested app but the conversation still had the earlier tool schema. Its guessed tap was blocked. The original conversation remains intact. The fresh Side button conversation still needs a live lookup and interruption check.

The echo test recognized Stop at six offsets in synthetic reflected playback. This does not establish recognition in an actual room. The voice and Galaxy suite passed 38 tests after the context and launcher changes. For a matched rollback of the gateway and router, restore the voice, galaxy and router sources from f9759f2 together with its workspace skill and restart only idle services.

At 23:02 Windows had 8,191 MiB available. The private working sets for Memory Compression and WSL were 4,747 and 3,586 MiB. At 23:04 Windows had 9,307 MiB available, and WSL reported a five-minute memory stall average of 0.00%. The health history now records total working sets in workingSetMiB alongside available RAM and model context. Missing processes yield null. These values overlap system memory accounting and must not be added to the Windows total. Restore health.ps1 from fde4a71 to remove those fields.

### Voice match comparison, December 22 at 23:08

The PC test verified the WeSpeaker model against the asset inside Wake Speaker 1.28. It used sherpa-onnx 2.0.4 on Windows with the app's normalization, three enrollment prompts, two-second windows and 1.5-second hop. Android uses 1.12.23. The owner's profile and microphone were never read.

Kokoro generated the same three new requests in six voices (af_heart, am_michael, af_bella, am_adam, bf_emma and bm_george). Each request was compared with its own profile and all five others. Noise was Gaussian relative to whole-clip RMS. The counts below are repeated comparisons of the same voices.

| Input | Matching rejected at 0.40 | Other accepted at 0.40 | Matching rejected at 0.58 | Other accepted at 0.58 |
| --- | --- | --- | --- | --- |
| Clean | 0/18 | 6/90 | 0/18 | 3/90 |
| 20 dB SNR | 0/18 | 6/90 | 0/18 | 1/90 |
| 10 dB SNR | 0/18 | 4/90 | 6/18 | 0/90 |

At 0.40 the filter also accepted 4 of 30 clean requests with a speaker switch between sentences. Keep the current threshold pending a real Galaxy test. Compare the same harmless question spoken by the owner and a second consenting speaker, both in quiet and with ordinary room noise. Check the app's rejection status and confirm rejected requests produce no listen request at the router. Test interruption separately, since anyone may stop playback. Voice match alone cannot authorize a sensitive action.

### openSkydive idle rendering, December 26

With the same 536 × 5 edge strip visible, the WebView2 GPU process averaged
3.56% summed Windows GPU engine utilization over five one-second samples before
the change. After the Tauri production build, all 17 idle samples in three
batches measured zero. The last two batches confirmed 14 engine counters.
These are process measurements. They do not establish AWAC lease eligibility.

The bar was visible, the local desktop listener belonged to the restarted app,
and the production, staged and installed executable hashes matched. Rebuild
with `npm run tauri -- build --no-bundle` so the frontend is embedded. The
restore patch reproduced source tree `35a5186e52c49e21fa04a079340927f813200f60`
from `7312caf`. The previous binary is in `backups/overlay-pre-idle-005cb60.exe`.

### Home Link 2.1 on the Galaxy A54, December 30

The Android 16 owner profile upgraded in place from Wake Speaker 1.33 (34)
to Home Link 2.1 (36). Both installed APKs matched their release files. The
package, signing certificate, first install time and existing microphone and
notification permissions were preserved. After enabling voice in the foreground,
the app showed “Waiting for wake replies” without another playback key entry.

The standalone relay was stopped with its own toggle before Home Link requested
Nearby Devices access. With that permission granted, the speaker and relay
reported foreground ID 1 and Android listed one Home Link notification, including
after leaving both activities. The old relay stayed stopped. The separate
Monitor Remote notification with ID 2 was a display change alert.

The old relay reported a Bluetooth timeout. The new one reached Tailscale and
reported pairing pending. Verify the physical Bluetooth link before retiring the
old app. The authenticated PC display status and phone update endpoints returned
200. Phone display pairing, voice playback and a complete reboot remain untested.
At this stage the standalone Galaxy recovery and startup handlers were still
installed and Home Link had no secure settings grant.

### Home Link 2.1.2 relay update, December 30

The original installed relay had a configured device address. The combined 2.1 release used a placeholder. The corrected build drew the original target from private build settings. The old placeholder failed the Gradle configuration check. Release and debug builds succeeded, with 0 errors and 29 warnings in release lint.

On the Galaxy, upgrading from build 37 to 38 restarted the enabled relay before any Home Link activity opened. The pairing warning cleared. The relay reported Tailscale ready and attempted the Bluetooth connection. A live Bluetooth session remains unconfirmed. Voice returned to waiting for wake replies, and both foreground services still shared notification 1. The old relay stayed off. The private PC feed advertised version 38 and served the same APK bytes installed on the phone.

### Home Link 2.1.2 recovery and desktop activation, December 30

The installed Galaxy A54 owner-profile APK matched the signed build 38 before
the approved WRITE_SECURE_SETTINGS grant. Android confirmed the grant. The
combined Galaxy Recovery screen showed Watching before the standalone watcher
was paused with its own control. A second check showed the speaker, relay and
recovery running under Home Link. All three used foreground ID 1 and Android
listed one Home Link notification. The standalone recovery service was absent.
This verifies service startup and notification sharing. Recovery across a
reboot, display pairing and the physical Bluetooth link still need separate
verification.

The limited StartRouter and StartGateway tasks started Assistant.Router.exe
and HomeLink.Gateway.exe from the protected installation. The old launchers
exited. Gateway readiness passed, the router reported both queues idle and
the Assistant health task returned 0. The loopback and private HTTPS update
routes both advertised version 38 on HEAD. Both full GET responses matched
the installed APK's SHA-256.
