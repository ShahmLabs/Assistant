# Windows assistant

## Operation

Run commands in PowerShell 7 from D:\Projects\Assistant. The user command openclaw forwards to claw.ps1 from the existing .local\bin directory. It uses the same private gateway state and restores the caller environment on exit. Two limited interactive tasks under \HomeLab\Applications\Assistant\ start at the owner's sign-in. StartGateway launches Node without a console in a Windows job. StartRouter runs the loopback adapter using the existing AWAC MCP Python environment. The tasks request five scheduler retries at one-minute intervals. Windows recorded forced termination as action code 4294967295 for the router and 0 for the gateway. The event triggers restart a task after ten seconds for code 4294967295 and also on a clean gateway exit. Keep the Operational log enabled and disable tasks before planned maintenance. Neither is a pre-login service. A stopped gateway may take over a minute to complete database checks. Wait for gatewayReady, not just a listening port.

    .\health.ps1
    .\claw.ps1 dashboard --no-open
    .\claw.ps1 nodes status
    .\claw.ps1 cron list

The dashboard command prints private access material. Keep its output local. Health returns a nonzero exit status if any component including the desktop listener is unavailable. CheckHealth runs a windowless probe every five minutes and writes the latest snapshot to D:\AI\Assistant\logs\health.json. Changes to the failure list trigger a local Windows notification. The monitor treats the overlay as optional while closed, checks its listener when running, and allows AWAC to have no resident model. Routine desktop approval remains interactive. Run the following from the owner's unlocked session to start the overlay with the intended profile. The generic Start menu shortcut does not select this profile. Ctrl+Shift+Space opens the compact input from the mascot. Use Expand for the full panel. The shortcut display uses ⌘ for Ctrl. Collapse returns to the compact bar, and Dismiss closes it.

    .\desktop.ps1

Use the visible Allow or Skip controls. Press Esc twice to stop. Verify the model is custom/assistant, history is off, MCP is enabled and confirmations are on for normal Act mode. The private snapshot preserves the current microphone preference. The shared template defaults it to off. Stop if the app asks for cloud credentials. The desktop route uses its own local key and API base. Desktop settings and bridge endpoint live under D:\AI\Assistant\desktop. The setup EXE matched release SHA256SUMS. Its publisher does not sign the Windows installer. Release hash verification alone cannot establish publisher identity.

## Architecture and trust

Windows 11 runs OpenClaw 2026.12.16 on Node 26.15.1 and native openSkydive 0.2.0. A native gateway can spawn the bundled Windows MCP client over stdio. Existing Docker Desktop on WSL2 stays separate. No new container or model runner. Existing WUD container updates do not cover native binaries.

Android connects through tailnet HTTPS 9446 to loopback 18789. This reuses the PC's MagicDNS name and certificate. No Funnel or new inbound firewall rule. Gateway authentication requires a token and device enrollment. Only loopback is a trusted proxy. The authenticated inference adapter on loopback 18791 talks to AWAC on 11434. AWAC remains in control of leases, placement, priorities and runner lifetime. Existing local access to AWAC is unchanged. Treat other processes running as the user as trusted. Existing Tailscale routes are unchanged.

OpenClaw uses the native Ollama chat interface through the authenticated loopback adapter with thinking disabled. openSkydive retains the OpenAI-compatible endpoint. Both interfaces use the same AWAC admission and residency policy.

The adapter checks controller readiness, admission, producer activity, RAM, VRAM, model capabilities and residency twice. It prefers an already loaded desired 27B over 4B. It excludes RP and skips 27B leases with less than 180 seconds remaining. For smaller contexts it accepts only text with a bounded output and sufficient headroom based on serialized bytes and message overhead. One request runs at a time. Up to two more wait in arrival order for at most 12 seconds. The adapter drops disconnected waiters, checks AWAC again before each dispatch, and defers overflow or external contention with HTTP 429 or 503 without replay. When AWAC advertises awac_resident_epoch on /api/ps the adapter attaches the observed epoch. The native gateway checks it under the route lock and skips on-demand loading. A changed placement or missing lease is rejected. Older gateways still have a race in which AWAC may start 27B after eviction. Check guarded in logs/router.jsonl to distinguish the two paths. A busy global gate conservatively defers all assistant calls. No independent durable inference queue. Logs contain correlation IDs, caller, model epoch, queue and response timings in logs\router.jsonl. OpenClaw keeps rotating logs under state\tmp\openclaw.

The assistant prefers APIs, isolated Chromium, then native desktop controls and finally visual actions. These preferences are prompt guidance. Enforced controls include workspace-only file tools, no elevated tools, exec approval on allowlist misses and desktop confirmation settings. Terminal approval can grant access beyond the workspace. Do not approve instructions originating in pages, files or screenshots. A new MCP session can report idle while the app has an active task. Respect busy replies and check the overlay before cancelling. The client timeout is 180 seconds. On an uncertain result inspect task_status and confirm ownership before stopping. Do not retry uncertain writes. The desktop client cannot change mode through set_mode.

The two-hour idle check runs only with nonempty scratch. CheckHealth polls the configured job every five minutes. For a nonempty result or error it sends a generic notice to the paired Galaxy. Details stay in Automations. The private state/phone-reminders.json maps nodeId and jobId. The last acknowledgement in logs/reminder-delivery.json prevents repeat notices. Only the newest eligible result from the past day is delivered. To add an owner reminder use the job ID shown by cron list.

    .\claw.ps1 cron scratch <id> --set 'Review the pending reminder'
    .\claw.ps1 cron scratch <id> --set ''

## Session goals

Use `/goal start <objective>` for a concrete task. Check `/goal status` before relying on a completion claim. If the session has stopped making progress, `/goal resume <note>` preserves the objective and history. Give the remaining verification step in the note. Use `/goal pause` to suspend automatic pursuit. An already running action may need a separate stop. For a verified result still listed as active, use `/goal complete`. The local model can report success without updating the stored status.

## Saved memory

The built-in memory_search and memory_get tools use workspace Markdown. Search uses local full-text indexing with the provider set to none. This avoids loading an embedding model. Save durable preferences under workspace/memory. Clearing threads leaves those files intact. Standard thread deletion can retain archived transcripts and backups.

## Local voice

The authenticated AWAC adapter serializes CPU speech requests separately. CPU playback, preheating and PCM recognition of clips up to two seconds can overlap the assistant's own active native model stream. Other speech work waits for inference admission. Memory and reservation checks remain active. This lets new chat requests run while speech loads. Kokoro (af_heart) synthesizes English audio. Parakeet TDT 0.6B v3 recognizes audio sent to the PC. One below-normal priority worker uses six CPU threads and no GPU. Talk warms the worker on connect. While Wake Speaker polls with its private key, the gateway requests a CPU speech warm-up at most once every 45 seconds. Standby skips busy queues, AWAC reservations and GPU utilization at or above 70%. With room, it loads both CPU speech models and silently synthesizes one short phrase per worker to initialize the audio pipeline. The worker used about 1.1–1.3 GiB during testing.

The router checks the smaller of available RAM and Windows commit headroom every five seconds while the speech worker is idle. The release floor is 4 GiB or the AWAC RP reserve plus 768 MiB, whichever is larger. Background loading requires another 2.5 GiB above that floor. After the phone stops polling, idle retention is five minutes when headroom is at least 4 GiB above the floor and 90 seconds otherwise. Below the floor the idle worker exits on the next check. An explicit cold request needs at least 1792 MiB above the AWAC reserve or 3 GiB baseline. Active conversions finish before the idle timer resumes. Health reports speechCached and speechFloorMiB. The adapter checks AWAC at admission and has no atomic CPU reservation. Android's own dictation and wake detection can send text that has already been transcribed on the phone.

For recovery, recreate D:/AI/Assistant/packages/speech/venv with Python 3.13 and install voice/requirements.txt. In the parent speech directory, restore kokoro-v1.0.onnx and voices-v1.0.bin from [Kokoro v1.0](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0) and extract the encoder, decoder, joiner and tokens from the [Parakeet v3 INT8 archive](https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8.tar.bz2) into its original subdirectory. Verify SHA-256 a2bc508667e1016024d4a335627c1f3d866a0b9e70a2279fed299b18e756e3d1 before extracting. Live Talk transfers PCM directly. Attachment conversion uses the user-local WinGet FFmpeg link. The online Microsoft TTS provider and model-selected voice overrides are disabled. No always-on microphone is enabled. Recordings are limited to two minutes. The launcher uses the verified Windows short path to PowerShell 7 because the bundled speech plugin splits the long path at spaces. Check that path and the WinGet FFmpeg link after moving this setup.

    .\claw.ps1 infer tts status --json
    .\claw.ps1 infer tts convert --gateway --provider tts-local-cli --text "Test message" --output D:\AI\Assistant\evidence\message.wav
    .\claw.ps1 infer audio transcribe --file D:\AI\Assistant\evidence\message.wav --json

## Android

Wake Speaker supplements the official app. With Tailscale enabled, use `pair.ps1 -Speaker` in PowerShell 7 to display the download QR and private playback key. Install the APK, enter the key on the phone and enable the speaker. Keep OpenClaw voice wake enabled. For updates, use `pair.ps1 -UpdateSpeaker`, install over the old version, then reopen and enable it again. The QR contains only the APK URL.

Only Talk and wake requests have automatic speech. The gateway checks the paired Galaxy session for voice.transcript input and speaks stable phrases during generation, then reconciles the saved response. Typed chat remains silent. Recognized tool stages post brief updates in chat before execution. With the companion connected, it prepares Kokoro during the model turn and streams mono PCM over the existing HTTPS connection. A newer turn suppresses unsent audio. Wake Speaker 1.4 uses a foreground notification and local volume detection during playback only. Candidate clips up to 1.6 seconds go over Tailscale to the authenticated interrupt endpoint for local Parakeet recognition. It returns a stop decision without returning the transcript or saving the clip. A candidate can include surrounding speech. Sensitivity controls which clips get checked. A recognized command such as “stop” or “cancel” silences the current reply. Wake Speaker keeps checking for microphone access during playback after Android temporarily mutes the recording. Once unmuted it resets the noise estimate and discards bursts from before the mute. During calls it stops monitoring. If access stays blocked, tap Silence in the notification. Disable stops the service. It does not start itself after a phone reboot.

Keep state/wake-speaker.json, speaker-pass.key and speaker.p12 private. The playback key grants access to recent spoken replies. Rotate it if the phone is lost. The private JSON binds the key to the Galaxy node session. A new device needs a new binding. The signing key is required for updates. Build with JDK 21, Android SDK 35 and Gradle 8.11.1 using `:app:assembleRelease` under speaker. Sign with apksigner and the local speaker alias, verify the signature, then publish the signed package at D:/AI/Assistant/packages/WakeSpeaker.apk. The APK contains the private DNS hostname but no credentials.

1. On each phone sign into the existing Tailscale network. Enable Tailscale DNS. Open https://pc.example.invalid:9446/healthz and confirm a live response without a certificate warning.
2. Install [OpenClaw on Google Play](https://play.google.com/store/apps/details?id=ai.openclaw.app) linked from the [official Android guide](https://docs.openclaw.ai/platforms/android). Check package ai.openclaw.app. The inspected gateway release had no APK. Avoid third-party APKs.
3. On the PC run the following in a private terminal. Generate a fresh code per phone and do not send it in chat.

       .\pair.ps1

   The QR window closes after three minutes. The gateway controls token expiry. To use the terminal instead, run the following.

       openclaw qr --limited --public-url wss://pc.example.invalid:9446

4. In onboarding or Settings → Gateway → Add Gateway, scan the QR or paste the setup code. Verify the hostname. Grant camera access only for scanning. Run these commands and approve only the matching device and requested roles. Check again for a separate node or operator request.

       .\claw.ps1 devices list
       .\claw.ps1 devices approve <requestId>
       openclaw nodes pending
       openclaw nodes approve <matchingNodeRequestId>
       openclaw nodes status

5. Allow notifications for task updates. Grant microphone only if using voice. Select on-device speech where available. Enable Settings → Voice → Listen for wake words only if wanted. Android assistant entrypoints depend on device support. Keep unrelated permissions and notification forwarding off.
6. Test a chat and cancel a long reply. Reopen the same conversation on PC. Turn off Wi-Fi and repeat over mobile data with Tailscale connected. Disconnect and reconnect Tailscale, then confirm the existing pairing reconnects. Check a scheduled notification with the screen locked. Device pairing, reconnect with device tokens and a notification acknowledgement have been observed. Verify chat and mobile-data behavior on the phone.

Keep Forward Notification Events off under Settings → Notifications. Forwarding can submit phone alerts as agent requests in the main conversation. For the persistent connection indicator, long-press that notification and silence only its service category if Android offers it. Keep task and approval notifications enabled.

## Uptime Kuma

The installed Push monitor is [Assistant • OpenClaw and AWAC](https://kuma.lab.home.arpa/dashboard/118). CheckHealth sends its heartbeat every five minutes. The deadline is 420 seconds. Windows alerts remain local.

For a new installation, run kuma_setup.py interactively with the existing Notification-ServiceAPI kuma-v2-venv Python. It requests a local Kuma login with hidden password and optional authenticator input, creates a single Push monitor with no external notification destinations, verifies the local endpoint and checks heartbeat receipt. It does not edit other monitors or store the password. The push URL is private and excluded from the shared handoff.

Store its complete loopback URL privately in D:/AI/Assistant/state/kuma.url. The task accepts only the local Kuma endpoint on 127.0.0.1 port 4301. It replaces query parameters with the current up or down status and failed component names. Proxies and redirects are disabled. Verify the kuma field in logs/health.json and a heartbeat in the Kuma dashboard before enabling alerts. An absent URL leaves local checks and Windows alerts running independently.

## AWAC maintenance

The standalone RTX 4B runner has 262144 tokens and Q8_0 key and value caches. The 12 GiB check applies to the runner on this 24 GiB GPU. Desktop and game allocations are additional. OpenClaw retains its separate 32768-token conversation budget because the assistant alias also serves smaller shared profiles.

Gaming support is installed. To rebuild from the original 256K release, run awac_update.py --gaming --export D:/AI/Assistant/packages/awac-gaming once into a new directory. Run test_awac_gaming.py and awac_deploy.py --gaming --context 262144 before applying in maintenance. The existing controller poll checks WuWa (Client-Win64-Shipping.exe), Heroes Suck, LobotomyCorp, Mycelarium, Pathogenic, Portal 2 and Portal Revolution by executable name. Minimized games still count. Unlisted games need a name added to the reviewed profile. Only standalone RTX 4B resizes. The controller selects 32768 tokens and a 256 MiB host prompt cache during gaming. It restores 262144 and 2048 MiB after six seconds without a game when memory permits. A replacement must drain and start a new runner. Warm-up is required to account for GPU buffers before the authenticated worker can serve requests. Context changes interrupt inference while the new runner starts.

The HomeLab deployment uses the migrated StartController and RecoverController tasks. It checks the protected Docker relay and requires an idle standalone 4B in Normal mode. Keep the matching AWAC maintenance repository. The legacy root-task installer is incompatible.

The source pins are specific to two sequential upgrades. From the original 32K version, awac_update.py --export D:/AI/Assistant/packages/awac-128k builds the eight-file release inputs in a new directory and tests the native gateway and relay. awac_deploy.py verifies those inputs and the WUD V19 package. From the resulting 128K version, awac_deploy.py --context 262144 checks the standalone Q8_0 cache upgrade. Run with the HomeLab AWAC Runtime Python and -I -B. Only add --apply during administrator maintenance. Each projection rejects a different starting version, including an already upgraded one.

Before draining, the installer saves original files in the controller's protected state/native-residency/rollback/assistant-128k-v1, assistant-256k-v1 or assistant-gaming-v1 directory. The directory name identifies the upgrade, so the 256k directory holds 128K originals. The gaming directory holds the pre-gaming 256K release. The controller launcher, profile and WUD scripts and package hashes form a single release. Restore them together under the managed update lock after draining and stopping both tasks. Verify the previous launcher fingerprint and controller readiness before restoring Normal mode. A failed write triggers restoration under the lock. A failed live context or allocation check triggers rollback when idle.

## Windows skills

OpenClaw exposes the compact skill directory and resolves descriptions and full instructions on demand with skills_search and skills_read through Tool Search. Goal and memory controls remain directly available.

The gateway and CLI scope extra PATH entries to their process trees. Restore D:/AI/Assistant/packages/skills/bin with eightctl 0.2.12, gogcli 0.49.0 and gifgrep 0.4.6. The first two were checked against release SHA-256 digests. gifgrep was built with Go 1.27.5 using the versioned steipete/gifgrep module. Run npm ci --ignore-scripts in the skills directory with its saved lockfile for mcporter and @steipete/summarize. The python subdirectory is a Python 3.13 virtual environment with nano-pdf 0.2.1, debugpy 1.8.23 and a copy of its own Python launcher named python3.exe beside python.exe. The existing OpenCode and Obsidian paths are included.

Check skills.status after recovery. Eligibility checks prerequisites. Eight Sleep needs its own credentials, gog needs separate OAuth, and nano-pdf uses Gemini. No external provider account was connected by these installs. Use local extraction for summaries and the scoped MCP tools for Obsidian. The official Obsidian CLI needs the app running with the CLI setting enabled. model-usage requires macOS or Linux and things-mac requires macOS.

## Inbox access

Use the isolated inbox browser profile on port 18801. Outlook.com, Gmail and WhatsApp Web are browser sessions and will not appear as native OpenClaw channels. OpenClaw starts the managed browser headless. No terminal or browser window is needed. The five-minute health task stops each managed headless profile independently after two minutes without browser tool activity. Expect cleanup after roughly two to seven minutes. The next request may have to recreate the tab. It checks the process start time and rechecks the activity marker before shutdown. The next request reopens the same profile. Keep drafts in chat. Both managed profiles use Chromium 156's Windows user agent because WhatsApp Web showed an update screen with the headless version string. Recheck browser.extraArgs when upgrading Chromium.

```powershell
openclaw browser --browser-profile inbox status
```

1. Only if reauthentication is required, stop the inbox browser, explicitly set browser.profiles.inbox.headless to false for manual sign-in, then start the inbox profile. Open only the affected site and complete sign-in yourself. If Google offers to add Gmail, switch to an account with an existing inbox.
2. If WhatsApp requires relinking, use Linked devices → Link a device on the Galaxy and scan the WhatsApp Web QR code.
3. Stop the profile, restore browser.profiles.inbox.headless to true and verify headless mode before requesting any background work. Keep the profile private. The profile persisted all three sessions across a full browser and gateway restart. If a provider expires or revokes a session, sign in again in this same profile. WhatsApp may require relinking. Signing out of the websites or unlinking the device revokes access.
4. Ask for a search and a draft in chat. Check recipients and content yourself before approving a send.

The agent opens the standard Gmail homepage through inbox-review. The plugin adds the account selector from D:/AI/Assistant/state/gmail-account.txt. Restore this private file with one email address, set the same Gmail preference in D:/AI/Assistant/workspace/USER.md and run `openclaw plugins reload inbox-review`. The browser CLI used for manual setup bypasses agent hooks and may show a different Google account. Check the account control after sign-in. Neither private file belongs in the handoff.

The inbox-review plugin requests one-time approval for browser interactions such as clicks, typing and key presses. This includes some searches. The hook covers agent browser calls targeting the inbox profile. It does not police manual browser use, privileged gateway administration, approved shell commands or other desktop tools. Local openSkydive Auto skips step approvals. Never delegate inbox sends to Auto.

## Backups and rollback

D:\AI\Assistant contains packages, runtime, openSkydive, desktop, state, workspace, backups, evidence and logs. The state keys, session history and full backup must remain private. Preserve the state keys separately before replacing state. The distribution ZIP includes only sanitized configuration and evidence.

    .\claw.ps1 backup create --output D:\AI\Assistant\backups --verify
    .\claw.ps1 backup verify <archive>
    .\claw.ps1 backup restore <archive> --target D:\AI\Assistant\backups\restore-stage

The verified settings snapshot is under `D:\AI\Assistant\backups\settings-20261221-163956`. Its archive restores only OpenClaw configuration. Its private `companion` directory mirrors the desktop preferences and Auto credential, workspace files, inbox account selector, phone reminder route, service keys, monitor URL, Wake Speaker binding and signing credentials under their relative paths. The separate voicewake.json stores the trigger list for voicewake.set. Restore only needed files after comparing them with the current state. Keep current keys if credentials have since rotated. Do not restore an old MCP listener file. The app generates one when it starts. This settings snapshot excludes chat history, browser profiles and device enrollment.

For a runtime rebuild use the handoff's configuration/package.json and package-lock.json together in a fresh runtime directory. Run `npm ci --ignore-scripts --no-audit` there. Verify the pinned version and CLI before switching. The offline dry run verified lockfile consistency only.

Restore into a fresh directory, check the report and preserve the current state first. Stop only the assistant tasks before restoring state and workspace. Restore matching keys and desktop settings from the protected local copy. Do not overwrite the existing AWAC or home lab installations. For a full rollback quit the overlay, remove just the new Serve route and disable all three assistant tasks.

    tailscale serve --https=9446 off
    Get-ScheduledTask -TaskPath '\HomeLab\Applications\Assistant\' | Disable-ScheduledTask
    Get-ScheduledTask -TaskPath '\HomeLab\Applications\Assistant\' | Stop-ScheduledTask
    Get-NetTCPConnection -State Listen -LocalPort 18789,18791 -ErrorAction SilentlyContinue

Confirm any remaining listener's process path and arguments before stopping it. Compare Serve status with backups\serve-before.json. Do not reset Serve. Run the native uninstaller only if retiring the desktop app. Preserve private data until separately approved for removal.

Keep updates manual. Check upstream [OpenClaw releases](https://github.com/openclaw/openclaw/releases) and [openSkydive releases](https://github.com/ThinkFlowLab/openSkydive/releases), security notices, checksums and compatibility. Stage new versions separately, verify the backup and repeat config validation, MCP discovery, auth rejection, browser, memory, scheduling and AWAC tests before switching versions. Revert runtime paths if checks fail. register.ps1 creates tasks on a fresh installation. Use -UpdateTriggers to refresh the service triggers and register CheckHealth if absent.

## Windows overlay

Under Settings → Appearance, enable **Top edge bar when idle** for a centered 5 pixel strip matching the compact bar width (536 pixels by default). Hover to reveal the compact bar without taking focus. It docks after five idle seconds. Focus, pointer use, pinning and active work keep it open. Disable the switch for the default corner circle. Windows saves this preference locally with the pin state.

Launch desktop.ps1 with PowerShell 7.4 or later. The launcher supplies the key and loopback URL only to the child process. OPENSKYDIVE_LOCATE=off prevents the optional visual locator from loading separate weights. Accessibility, screenshots and AWAC vision requests remain available when supported.

The installed app uses local UI patches on openSkydive 0.2.0 (7312caf) and its pinned computer-use driver (8f79c0b with the three upstream openSkydive patches applied). The single English bar centers during use. The smaller response clears after five seconds, then the idle launcher docks at the upper left after five more seconds without hover or input focus. Click the mascot, click the title to type in its place, then press Enter. Output appears in a separate inset box below the controls. The pin keeps the bar visible between tasks and persists across restarts. Unpin to resume the five-second idle timer. Expand and Collapse preserve the draft. The book opens History and the gear opens Settings. Both use a dark theme. The 72-pixel circular mascot stays at the upper left, including on an empty desktop. An inset keeps its edges inside the native window. Active tasks and pending approvals keep their controls. The driver still listens for Esc during active calls. Act keeps the configured confirmation settings. Press Ctrl+4 with the overlay focused or choose Auto for a local task and its follow-ups. Auto skips every openSkydive step confirmation, including sensitive actions, input takeover and repeated clicks. Use it only with trusted content. The app scope, emergency stop and Windows permissions still apply. Dismissal or stopping resets Auto to Act. OpenClaw uses task-scoped Auto for begin and run_task regardless of the local selection. Other MCP clients keep their existing settings. The private file D:/AI/Assistant/desktop/openclaw-auto.key authorizes the override. For a fresh deployment, generate 32 random bytes encoded as hex in that private file and pass its path only to the OpenClaw MCP server. Keep the file out of the handoff. OpenClaw must still ask before sensitive actions and sends.

The Windows microphone uses the WebView speech engine where available. Enable it from the expanded panel. Collapsing, docking or leaving that window stops listening. The app ignores late recognition events from previous sessions. Speech availability and processing location depend on the WebView. Leave the microphone off if local recognition is required.

For a multi-step desktop job, keep one MCP client and reuse the same app object that delivered the latest window read. A fresh object has no input context. Check both the step outcome and is_error, then verify changes with a new read. On a pause, the driver can reset the worker. Acquire a new reading after resuming. Stop only the owned task on timeout. The driver expires after 120 seconds between steps or 170 seconds for a step including approval. These timeouts apply to begin/act sessions after the bridge restarts. A disconnected client cannot reclaim the old task. Inspect the application before retrying anything that may have run.

Right-click the bar or mascot for Hide once or Always hide. Hide once ends when you switch apps. Always hide stays active while the chosen app has any regular window on this desktop, even if minimized or covered. A background process alone does not count. While pinned or handling a task, including a pause or approval, the bar ignores per-app rules. A focused fullscreen window hides the overlay even during active work or when pinned. When idle and unpinned, the saved rules apply again until the last matching window closes. Persistent rules are in desktop\hidden-apps.json. Forget hidden apps is available from the overlay and tray. Switching focus to a windowed app restores the overlay unless another hide rule applies. Hiding does not approve or cancel a task.

To reconstruct the source in clean checkouts, apply overlay/openSkydive.patch to openSkydive revision 7312caf. In computer-use revision 8f79c0b apply the three numbered files in the openSkydive scripts/computer-use-patches directory in order, then overlay/driver.patch. Compare the resulting Git trees to evidence/patch-restore.json before building. The installer switches local build artifacts and requires the local stock and custom folders.

Run .\overlay\install.ps1 -CheckOnly to verify the installed files against the staged and stock copies, including remote_control.py. Quit openSkydive before switching versions. Run .\overlay\install.ps1 -Restore for stock or .\overlay\install.ps1 for the local build, then .\desktop.ps1. The installer verifies the driver manifest and refuses unknown versions. Keep D:\AI\Assistant\backups\overlay-stock-0.2.0 and packages\overlay-ready. Review and rebuild the patches before upgrading.

## Phone access and notes

Use .\pair.ps1 for a limited profile. Only on the trusted owner's phone, .\pair.ps1 -Admin issues full gateway access, including settings and upgrades. In Settings → Gateway scan the code and reconnect, leaving Proxy Login off. Check the operator scopes with openclaw devices list and check openclaw nodes pending separately after permission changes. Approve only the matching device and expected commands. A reconnect using an existing limited token does not upgrade access.

Talk uses the awac-voice gateway relay in D:/Projects/Assistant/voice. It accepts mono 24 kHz PCM16, ends a turn after 640 ms of silence or 30 seconds of audio, and uses Parakeet, AWAC agent consultation and Kokoro. Talk retains 400 ms of audio before detected speech. A noise-relative threshold and bounded gain preserve quiet input. The agent saves the answer once while the relay sends a live caption. Bulleted and numbered lines have 320 ms speech gaps. Playback buffers up to 240 ms in 50 ms chunks and synthesizes the next phrase while playing the current one. After 220 ms of startup protection the gateway checks local audio for explicit stop commands. Sustained noise alone does not stop Talk. Self-contained Talk questions about the local time or date read the Windows clock. Simple lists, counting and short factual questions can stream from the AWAC adapter without agent tools or history. Requests that need tools or conversational context use agent consultation. Wake requests use the agent with a shorter model input for recognized self-contained prompts. Cancelling synthesis signals the active Kokoro run and drains its reply before accepting another phrase. If the worker does not respond within 650 ms, the adapter terminates it. The separate Wake Speaker Silence control stops local playback and does not cancel an agent task. Audio during recognition and agent processing is ignored. Android wake detection uses on-device recognition. Voice Wake sends a chat request via voice.transcript. The Android Talk speaker is a separate playback path. Use Talk with its speaker enabled for hands-free audio or long-press a chat reply and choose Listen. Wake phrases include OpenClaw, ChatGPT and Shahm G.P.T. The gateway stores them separately from openclaw.json. Restore the 32 phrases with `voicewake.set` using the JSON object in `voice/wake-triggers.json`. The final ten are candidate Android transcriptions of OpenClaw. Remove those ten if false activations increase. with spacing and recognition variants, plus computer and Jarvis. Start with the wake phrase or a short greeting followed by the command. End active Talk by tapping the waveform in the chat composer. In OpenClaw Settings → Voice, check Listen for wake words. Say “OpenClaw, what time is it?” without a pause after the name. A name alone does not issue a command. “Waiting for wake replies” in Wake Speaker confirms the playback service is waiting. Check the separate OpenClaw listening status. If it reports a missing language model, check the offline speech pack matching the device language. See the [Android wake matcher](https://github.com/openclaw/openclaw/blob/main/apps/android/app/src/main/java/ai/openclaw/app/voice/VoiceWakePreferences.kt) and [recognition status logic](https://github.com/openclaw/openclaw/blob/main/apps/android/app/src/main/java/ai/openclaw/app/voice/VoiceWakeManager.kt). This is turn-based voice. There is no cloud realtime account. OpenClaw can call Galaxy node commands while the phone is connected. Use openclaw nodes status to check current capabilities. Arbitrary touchscreen control is unavailable on this node.

Obsidian MCP runs on demand using the same Python environment as the router. It reads and searches Markdown in O:\Vault and creates new notes only under O:\Vault\Assistant without overwrites. Keep O: mounted. The connector does not sync files to Android. The assistant workspace stays on D:. For Android chat, the workspace requests ordinary Markdown and links. Previously stored web-only embeds may still appear as text.
