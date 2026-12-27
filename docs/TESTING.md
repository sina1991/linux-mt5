## A2-0012 — نتیجهٔ CI و معیار مدل قیمت و stress

Run tests/test_vps_check.py offline and choose one matching checkpoint on the owner VPS. [راهنمای آزمون VPS](VPS-STEP-CHECKS.md)

CI evidence (2026-12-24): source SHA `4145e356934b676d0d3a69d7329f7ffda55aaa18`; [Simulator contracts run 51604396773](https://github.com/sina1991/linux-mt5/actions/runs/51604396773) and [documentation run 51604396880](https://github.com/sina1991/linux-mt5/actions/runs/51604396880) succeeded. The suite passed 486 tests on each of Python 3.11, 3.12 and 3.13, plus 45 account-adapter tests per version, Ubuntu deployment/systemd verification, Windows process checks, handbook and file-index checks, and all four 1k/10k latency/concurrency stress steps. Warm Pair latency wall time: 1k 15.864 s, 10k 175.705 s; 10k entry-to-end p50/p95/p99 2.317/30.674/143.888 ms. Concurrent Pair run (8 slots): 1k 14.832 s / 67.42 pairs/s; 10k 218.054 s / 45.86 pairs/s, end-to-end p50/p95/p99 27.747/346.757/855.467 ms, peak RSS 51,056 KiB. Simulator-only measurements; not MT5/VPS/broker latency or throughput.

آزمون replay بسته و قیمت‌محور:
```bash
PYTHONPATH=src python3 -m unittest discover -s tests -p test_simulation.py -v
PYTHONPATH=src python3 -m unittest discover -s tests -p test_market_simulation.py -v
```

معیارهای schema 2.0: گذر صریح سه فاز، چهار ترکیب مستقل dry-run، spread/slippage، اولویت محافظه‌کارانهٔ SL در کندل مبهم، fill ناقص، unknown با receipt، unknown بدون receipt، reject دوطرفه/یک‌طرفه، restart و عدم resend. unresolved partial/unknown باید در `review` بماند و در ماندهٔ فاز تسویه نشود.

Stress فقط روی Simulator مصنوعی انجام می‌شود. در هر Pair دو leg مستقل PROP/PERSONAL به‌صورت موازی dispatch و سپس بسته می‌شوند. سناریوهای ۱٬۰۰۰ و ۱۰٬۰۰۰ جفت:
```bash
PYTHONPATH=src python3 benchmarks/pair_latency.py --mode warm --count 1000 --warmup 10
PYTHONPATH=src python3 benchmarks/pair_latency.py --mode warm --count 10000 --warmup 10
PYTHONPATH=src python3 benchmarks/pair_concurrency.py --count 1000 --concurrency 8
PYTHONPATH=src python3 benchmarks/pair_concurrency.py --count 10000 --concurrency 8
```

خروجی شامل p50/p95/p99/max، throughput، CPU، RSS، WAL/DB و زمان dispatch موازی است. هر دو harness فقط حساب‌های SIM موقت می‌سازند، خروج دو طرف را تأیید می‌کنند و با صفر position باز پایان می‌یابند؛ این آزمون، latency یا پایداری روی MT5/Wine/VPS نیست.

# آزمون و معیار پذیرش

**A2-0008 — Coordinated Deployment:** با مجوز A1 Time Manager در SHA `07f7ce844eae6226fd8d1835de88eefe39edbd9d` در development ادغام شد. شاخهٔ deployment مستقل و هنوز بدون مجوز نصب/ادغام است. [راهنما](COORDINATED-DEPLOYMENT.md). آزمون آفلاین جایگزین شواهد A3 نیست.


**A2-0007:** [Time Manager](TIME-MANAGER.md) روی شاخهٔ مستقل؛ ورود جدید نیازمند UTC evidence و offset validation تازه است. شواهد عملی A3 و مجوز ادغام/استقرار هنوز بازند. `PYTHONPATH=src python3 -m unittest discover -s tests -p test_time_manager.py -v`؛ ساعت تزریق‌شده و Broker ساختگی، جدا از آزمون VPS. fixtureهای قدیمی برای تست هدف خاص خود از clock gate ساختگی استفاده می‌کنند؛ تست اختصاصی بدون آن mock، gate واقعی را بررسی می‌کند.
**A2-0006:** [Terminal Desired State](TERMINAL-DESIRED-STATE.md) در شاخهٔ مستقل توسعه یافته؛ ادغام در توسعه انجام شد و استقرار مجاز نیست. وضعیت مطلوب و policy هر مسیر از ownership و وضعیت واقعی جداست. آزمون هدفمند: `PYTHONPATH=src python3 -m unittest discover -s tests -p test_terminal_desired_state.py -v`؛ reboot با تغییر Boot ID و بازگشایی SQLite مدل می‌شود و شاهد Wine/VPS نیست.


**A2-0005 / 10.1.2-D — وضعیت مصوب A1:** توسعهٔ Startup Coordination با Fast-forward به `feat/rc9-2-project-standard` پذیرفته شد (مبنای تاییدشده: `b041d7c464e3ad166a042a2fa73d9bbca1742ca5`). اعتبارسنجی آفلاین در [CI استاندارد 51423901587](https://github.com/sina1991/linux-mt5/actions/runs/51423901587) و [تولید مستندات 51423901478](https://github.com/sina1991/linux-mt5/actions/runs/51423901478) موفق بود: 407 آزمون در هر نسخه Python 3.11–3.13، شامل 22 تست Startup و اجرای مجموعهٔ 43 تست آداپتور. تأیید زنده VPS توسط A3 هنوز باز است و استقرار مجاز نیست. Stage 6 شبیه‌سازی ناقص و متوقف است؛ Clock Health صرفاً برنامه‌ریزی شده و آغاز توسعهٔ آن یا ادامهٔ Stage 6 نیازمند مأموریت جداگانه است. این وضعیت بر یادداشت‌های تاریخی مراحل B/C مقدم است.


A2-0004: CI استاندارد در d3310a1 (51422482285) سبز بود. پوشش تکمیلی reconnect، watchdog هنگام ایجاد، timeout و سنجش قفل در SHA بعدی باید جداگانه اعتبارسنجی شود؛ A3 و تصمیم رفتار توقف در reboot هنوز بازند.

**A2-0004 / 10.1.2-C:** کنترل PID گرم بدون enumeration کامل، احراز دوباره در نسل اتصال جدید، و حفظ receipt نامعلوم. تأیید CI و آزمون زنده A3 مستقل‌اند.

[مرحلهٔ 10.1.2-B — هماهنگی شروع ترمینال](STARTUP-COORDINATION.md): تحویل میانی A2-0003 روی fix/rc9-startup-coordination؛ تأیید CI و آزمون زنده A3 جداگانه لازم است. مرحله ۶ حفظ شده و ناقص است.

[مرحلهٔ ۶، Replay آفلاین سه فاز](THREE-PHASE-SIMULATION.md) دارای schema 2.0 قیمت‌محور و مسیرهای مستقل dry-run، گزارش و fault recovery است؛ این مدل فقط دادهٔ مصنوعی مصرف می‌کند و جایگزین آزمون زندهٔ VPS/Broker نیست.

آزمون محدود: `PYTHONPATH=src python3 -m unittest discover -s tests -p test_simulation.py -v`؛ جایگزین رگرسیون کامل نیست.

[مرحلهٔ ۴، پایش مستقل ترمینال](terminal-lifecycle.md) در آزمون آفلاین تأیید شد. تایمرها پیش‌فرض خاموش‌اند. پیش از فعال‌سازی، وضعیت سرویس‌های کاربر و مالکیت هر دو نقش را روی VPS بررسی کنید.


[مرحلهٔ ۳، آزمون زمان ورود و خروج](RC8-LATENCY.md) در شبیه‌ساز اجرا شد. اعتبارسنجی روی MT5 و بررسی تأخیرهای نادر روی VPS باز است.


از ریشهٔ مخزن با Python 3.11 یا جدیدتر اجرا کنید. در تغییر رفتار همیشه رگرسیون کامل را انجام دهید. تست اصلی ناظرها را در فرایند مستقل اجرا می‌کند.

```bash
clear
PYTHONPATH=src python3 -m unittest discover -s deploy/accounts -v
PYTHONPATH=src python3 -m unittest discover -s tests -v
bash -n update.sh
python3 scripts/update_handbook.py --check
python3 scripts/file_index.py --check
git diff --check
```

پس از ویرایش، ابتدا مسیرهای موردنظر را stage کنید. سپس python3 scripts/update_handbook.py و python3 scripts/file_index.py را اجرا و خروجی‌ها را بازبینی و stage کنید. CI کنترل تازگی هر دو نمایه را در مجموعه unittest انجام می‌دهد.

آزمون اختیاری تحویل رمز فقط روی نصب آزمایشی systemd با داده تصادفی است. نیازمند کلید میزبان و کاربر runtime است. روی نسخهٔ نصب شده و بازبینی‌شده اجرا کنید.

```bash
clear
sudo /usr/bin/python3 -I /usr/local/libexec/linux-mt5-accounts/check_systemd_credentials.py
```

برای [بنچمارک](RC8-LATENCY.md) و [دموی مجاز](RC9-DEMO.md) گزارش جداگانه تهیه کنید. وضعیت health شبیه‌ساز تأیید اتصال بروکر نیست.

### VPS clipboard regression

In [run 52044838555](https://github.com/sina1991/linux-mt5/actions/runs/52044838555) the mocked PowerShell copy succeeded but the process exited 1 after the expected incomplete-report exception. The test now explicitly requires that exception, checks that the original clipboard survived, and exits successfully only after both assertions. Check the CI job for the marker `Partial report rejected and clipboard preserved`. This is a mock of SSH and clipboard transport. Real device acceptance remains open.

### Step 2.5 lifecycle

Run tests/test_vps_stop.py in the normal offline suite. Six isolated tests cover default inspection, failed PERSONAL topology and managed identities, owner stop order, exact commands, uncertain results, blocked gates and replay protection. Real Wine inventory, systemd stop and post-stop receipt verification require separate owner evidence. [Owner instructions](VPS-STEP-CHECKS.md#step-25).

### Stage 3.1

Five offline tests in tests/test_vps_stage.py verify one staged advance, rejection of inflight or completed stages, no replay after failure, stopped-inventory gating and inspection mode. No VPS stage result is implied.

### Quiesce and backup

Eight offline tests in tests/test_vps_backup.py cover conservative capture time, both roles, refusal/expiry/clock jump, private evidence, two ordered advances, failed postcheck, read-only inspection and no installation. They use mocked host operations plus the actual exposure validator. No live evidence implied.

### Backup link diagnostic

Three offline tests in tests/test_vps_links.py use the existing Coordinator policy to cover supported relative/absolute enablement links, rejected socket links, outside targets, non-unit links, missing and chained targets, and safe redaction. Tests check that links remain unchanged. No live diagnosis implied.

### Shared Login socket compatibility

Run tests/test_vps_links.py, tests/test_staged_supersession.py, the coordinated deployment snapshot regression, and deployment fence regression in deploy/accounts/test_profile_engine.py. Focused local link and retirement tests passed; the full suites run in exact-SHA CI. No live upgrade implied.


## Approved successor — 2026-12-27 UTC

Owner explicitly approved changing the deployment candidate from `c46dd87fcfdf0699dd61b5c4df9cf742bd16417c` to `1f4bb6644aad9f227a0bd18388c85607c8a96d87` and continuing only stages 3–4 after passing CI. Candidate CI [52047496997](https://github.com/sina1991/linux-mt5/actions/runs/52047496997) completed successfully (Python 3.11/3.12/3.13, pair-stress, Ubuntu, Windows); documentation CI [52047497003](https://github.com/sina1991/linux-mt5/actions/runs/52047497003) succeeded. Installed baseline is still `a6f9e71af14f180d65c3eda0784f8c31a38dba9b` per last operational report. No new VPS result or backup yet. Old candidate has completed only staged; earlier backup preflight rejected the dashboard socket enablement link, before evidence and quiescence. Leave that link intact.

Use [scripts/vps_successor.py](../scripts/vps_successor.py) (SHA256 `cefb4f08abed559c49470a9ddca9f09145253bb9017b5f0ecb7892667823dbb1`) from its reviewed tooling commit, not the deployment candidate. Clone the exact successor SHA to its separate root-owned review directory; keep the old checkout and old staging. Run the pinned helper via Python 3 isolated mode. `--approved-transition` checks both stopped inventories, local safety, rollback files and dashboard socket policy, explicitly retires the old staged journal through the new coordinator API, and stages the new candidate only. Expected: `old_staged_retired=YES`, `stage_verified=YES journal_steps=1/9 evidence=NOT_WRITTEN`, `RESULT=REVIEW authorization=NONE`. No blind replay if interrupted: default mode or `--check 3.1` is read-only. Report is private and emitted to clipboard using OSC 52 when the terminal supports it.

After the staging report is reviewed, `--approved-backup` checks retired journal, new staging, backup preflight and both stopped inventories, requests fresh independent-device evidence within 60 seconds, and submits only quiesced and backed_up. Expected: `backup_verified=YES journal_steps=3/9 installation=NOT_STARTED`. `--check 3.2` and `--check 4` are read-only. Never submit broker data in chat; only the sanitized output. Do not start installation, restore services, reboot, or declare Stable from this approval. Rollback execution remains untested on the VPS.

Offline owner-tool suite: 43 tests, 1 skipped (environment prerequisite), including seven new successor tests; candidate full CI is separate from tooling-only changes.


### 2026-12-27 03:05:43 UTC — repeated attestation cancellation / terminal paste

The second VPS attempt again reached backup preflight PASS then `OWNER_ATTESTATION_CANCELLED`, before evidence or any deployment advance. A probable cause is queued input from the multi-line paste: the separately parsed Bash lines containing trailing bell commands can be consumed by the helper's direct `/dev/tty` read instead of the owner entering READY. This exact mechanism was reproduced locally with a Bash PTY (not yet confirmed on the VPS): separate trailing lines are consumed as attestation; a single continued logical Bash command waits for the owner's READY. Added [PTY regression tests](../tests/test_vps_tty.py); local owner test suite 45 tests, 44 passed and one skipped. Do not remove the independent observations or loosen confirmation requirements. Before a fresh attempt, verify stage 3.1 still returns REVIEW (1/9) and the 3.2 and 4 attempt markers plus the maintenance-evidence seal are absent. Paste the command as a single logical shell command: use line continuations after the initial clear, after the closing subshell, and after the first two bell commands, so all bell commands are parsed before the interactive Python invocation. Type READY and the two YES responses separately only after their prompts and actual live checks. Do not paste responses together. If cancellation persists, stop and diagnose the terminal rather than replaying. No deployment runtime changes; candidate remains pinned.


### Owner TTY diagnostic and successor tool revision

Owner's isolated Termius test returned TTY_INPUT=PASS. The owner answered “no” when asked whether the READY prompt was seen and manually answered. The exact cause of the earlier missing confirmation on the VPS remains unverified. Revised tooling only (candidate SHA remains `1f4bb6644aad9f227a0bd18388c85607c8a96d87`): successor helper validates a real TTY, flushes queued pending input before displaying an explicit OWNER INPUT REQUIRED prompt, waits up to 120 seconds for each response, fails closed on timeout or EOF, and retains the original independent broker two-role 60-second evidence bound. Also verifies staged journal and absence of 3.2 and 4 markers and seal before dispatch. SHA256 of revised `scripts/vps_successor.py`: `b67d5b291dafb9d352d603b2023f980c76729e1e94b6fba6047c39c0fef51bf7`. Download to a new root-owned filename (do not overwrite the old tool). Use one logical terminal command; wait for each prompt and manually type READY or YES only as appropriate. Do not pipe confirmations. No broker or rollout action until the owner actually confirms both fresh independent observations. Local owner-tool suite: 48 tests, 47 pass, one environment skip, including flush ordering, timeout, and marker/seal protection. The revised tool's VPS result and full CI are not yet established.


### Owner approved stages 5–6 (installation, no activation)

Owner gave explicit approval after backup PASS. New tool [scripts/vps_install.py](../scripts/vps_install.py), SHA256 `58d188d9ba068294e2073281824d5f68b388b09de164e976f1ecd6e81c6fc31c`, is tooling-only; candidate remains `1f4bb6644aad9f227a0bd18388c85607c8a96d87` (CI 52047496997 passed), installed baseline last verified a6f9e71. Requires existing root-only revised successor helper `/root/mt5-successor-tty.py` with its exact hash. Before calling advance: verify old retirement, journal 3/9, staged renderer, sealed maintenance evidence same boot and valid window, complete backup hashes and link targets, baseline two source file hashes, protected profile/credential/config/policy bytes, trading authorization OFF and dry-run, both actual terminal inventories empty, service inactivity, dashboard socket and runtime systemd bus. Verify runtime read/traverse permission on the deployment source, which was cloned under umask 077. If access is blocked only within the reviewed source payload, the approved tool grants the dedicated mt5-linux primary group read/traverse on strictly tracked files and required directories, retaining root ownership, no group/other write, no symlinks, no .git or parent changes. Recheck effective access as runtime user, clean exact checkout and SHA. Parent access failure blocks; no blanket chmod/chown.

Download verifier from its tooling commit to a separate private root path, match digest. Default invocation is read-only preflight (no access changes and no advance); `--approved-install` performs only the coordinated steps cli_installed, adapter_installed, units_installed, migrated, verified, complete. Durable attempt markers precede each advance; after each exact stage, verify journal, candidate/backup/receipt checks through the existing pinned checker, protected config bytes and trading flag, dashboard socket and both actual stopped inventories. Failure stops with sanitized code; no automatic recovery, resume, rollback, activation or reboot. `--check 4/5.1/5.2/5.3/6.1/6.2/6.3` read-only (one exact label per invocation). Final expected `installation_verified=YES journal_steps=9/9 services_started=NO reboot=NO`, not Stable; operational startup and clock acceptance separate. Owner may copy sanitized report via OSC52. Offline local owner-tool suite: 57 tests, 56 passed, one environment skip, including new sequence/check/failure/no-replay/permissions tests. Tool CI and VPS result not yet known at publication.


### Owner approved controlled startup stage 7

Owner explicitly authorized starting both terminal units, their read-only observers and existing enabled watchdog timers, not reboot or trade. New [scripts/vps_start.py](../scripts/vps_start.py), SHA256 `e65588a8198d8988242522933beba46638bae12475b0ef6d1cd661155c5357cb`, tooling-only; installed candidate stays `1f4bb6644aad9f227a0bd18388c85607c8a96d87`. Requires the exact previously installed private tools `/root/mt5-install-56.py` and `/root/mt5-successor-tty.py`. Before any start: journal 9/9, verified manifest/backup/seal, complete adapter and user-unit staging comparison, protected configuration, both actual empty inventories/current-boot stopped receipts, unchanged loaded unit content/fragment paths/enablement and no overrides, persisted enabled policy, maintenance shutdown hold or unheld desired-running, watchdog recovery policy ON. Persistent manual stop, uncertain or foreign receipt, or disabled recovery blocks; do not reset/adopt or change policy. Autostart flag is reported but never altered. If OFF, later automatic recovery acceptance requires separate decision. The exact candidate START helper uses credential-backed `--systemd-restart`, not the historical `--autostart` command, and validates cgroup ownership. START is dispatched once only through the user's fixed wrapper, never direct raw Wine or credential handling.

Download from its tooling commit, verify digest, private root file; `--approved-start` runs PROP wrapper → verify owned cgroup and managed receipt → PROP observer → fresh 7.1 broker checks; repeat independently for PERSONAL → fresh 7.2 both-role checks. Only then start existing watchdog timers (not enable/disable), wait up to 105 seconds for new successful cycles for both (not stale systemd timestamps), verify unchanged managed process identities, cgroup ownership, dry-run, trading OFF, fresh zero exposure, dashboard/config. Watchdog adapter's normal authorized service behavior is not replaced with manual recover calls. Per-stage attempt markers prevent blind replay. A failed stage leaves actual services as observed for explicit review, not an automatic stop or rollback. Expected `step=7.3 PASS activation_verified=YES trading=OFF reboot=NO`. Default invocation is read-only preflight; `--check 6.3/7.1/7.2/7/8/9/10` accepts one label per invocation; 9/10 require preboot hash via `--before` and never trigger reboot. Clock and acceptance remain separate. Local owner-tool suite: 64 tests, 63 passed, one environment skip, including sequencing, preflight, persistent stop, no replay, watchdog freshness. New tool CI and VPS results not yet proven.


### VPS operational checkpoint — 2026-12-27 03:24:20 UTC

Stage 7.1 partial activation for installed candidate `1f4bb6644aad9f227a0bd18388c85607c8a96d87`: journal 9/9, manifest/backup/protected config/dry-run/authorization OFF and both pre-start inventories PASS; both persisted policies autostart ON and watchdog recovery ON, maintenance intent PASS. PROP user wrapper start succeeded, credential-backed START cgroup OWNED, one managed process, desired RUNNING, hold OFF. Observer start command then returned SYSTEMD_START_FAILED. Fresh live broker observation has NOT been accepted, and PERSONAL and both watchdog timers were not requested. The observer unit has Restart=on-failure, so its live state may change without owner action; do not assume the previous failed state persists. Do not retry the stage tool, reset/adopt/recover, or start PERSONAL/timers before review. No reboot. Cause not yet verified.

Read-only [scripts/vps_observer_diag.py](../scripts/vps_observer_diag.py), SHA256 `71f3f4f1b1cac516501305780508e16174883a4e491b019279370077a4d097ec`, uses pinned previously installed stage tooling and exact candidate. Reports current unit states, observer result/exit/restart count, only allowlisted application error codes from the current-boot observer journal since stage 7.1 started, cgroup and managed PROP status, stopped PERSONAL, and if observer has already become active, a fresh check for PROP. No raw log messages, credentials, identity details, mutation or automatic start. Two offline tests cover classification of safe/malformed/private log messages; owner tool suite 66 tests, 65 pass and one environment skip. New diagnostic CI and VPS result still pending.


### VPS operational checkpoint — 2026-12-27 03:27:13 UTC

PROP observer now active/running, Result=success, NRestarts=2, two allowlisted MT5_CONNECT errors since stage 7.1, no other classified/unclassified errors. Actual owned START cgroup and one managed process, desired RUNNING, hold OFF, autostart/recovery ON. Fresh PROP live observation PASS, identity and ownership verified, dry-run ON, trading OFF, zero positions/orders. PERSONAL remains stopped with valid maintenance hold; both watchdog timers inactive. Thus stage 7.1 may be accepted without repeating START; initial observer connection failure recovered via the existing service restart policy, deeper cause remains unverified. No evidence yet for PERSONAL.

Under existing stage-7 approval, new [scripts/vps_start_continue.py](../scripts/vps_start_continue.py) SHA256 `55a8fd76a2f2ae90c39fb9f5c0eb26a027cad7f5f4b57f52f2e37e7cc8b58c22` is tooling only, requires pinned prior private diagnostic/start/install/successor tools. Checks complete journal/manifest, fresh PROP and exact previous attempt marker, both remaining markers absent, protected config, unit integrity, managed PROP and stopped PERSONAL. `--approved-continue` starts PERSONAL only, checks ownership before observer, then both accounts before timers. If PERSONAL observer initial start fails, observe existing Restart=on-failure for up to 150 seconds only if fresh journal evidence classifies exclusively MT5_CONNECT, no unknown application errors, no start-limit hit. No second manual start; fail closed if not recovered; no timers until fresh both-role broker check. Verify fresh watchdog cycles and unchanged identities. No reboot, trades, reset/adopt or policy changes. Default mode is read-only. Local owner suite 72 tests, 71 pass, one environment skip. Additional tool CI/VPS outcome pending. Original candidate unchanged.


### Stage 9 follow-up — 2026-12-27 UTC

Postboot owner report confirmed both fresh live checks individually with managed identities, dry-run, trading OFF and zero exposure. Dashboard socket active/listening/enabled. PROTECTED_CONFIG_CHANGED remains open. Both profiles and encrypted credentials matched, one of three runtime configuration files changed. Identify the category and compare with backup locally before any repair. Preserve failed wrapper state. Current installed candidate 1f4bb66 remains under review.

Development change extends the ownership wait from five to fifteen seconds with bounded systemctl queries. It still requires active and MainPID zero. The timing race is plausible, not proven. Eight focused tests passed locally including delayed helper exit and late-success rejection. VPS test after separately approved coordinated deployment requires a fresh reboot with no manual intervention, both wrappers active/exited, helper cgroups active and owned, fresh broker and watchdog verification, protected configuration and clock evidence. Full CI and VPS acceptance pending.
