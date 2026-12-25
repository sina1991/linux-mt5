## A2-0012 — مرز ماژول‌های Simulation و Stress

**A2-0026 — v2.0.0 Stable Core:** مرجع اجرایی نامزد `307f41b444d21fe5f189ccdb297b4179bd75e906` (develop/v1.0.1) با CI موفق Simulator contracts `51702064669` و اسناد `51702064741` اعتبارسنجی شد. مالک گزارش نصب کامل تک‌فرمانی روی Ubuntu خام و reboot تازه (boot `e95fc416-e4d4-47c2-b028-22e886eeb1cb`) را ارائه کرد: هر دو ناظر active، احراز هویت DEMO مستقل، `persistent_worker_live`، `stale=false`، `dry_run=true`، `trading_authorized=false`. آزمون audit قیمت `QUOTE_STALE` داد؛ وضعیت حساب جداگانه موفق بود. UTC/offset مستقل و اجرای سفارش هنوز تأیید نشده‌اند. نسخه 2.0.0 فقط شماره نسخه، ادغام launcher و مستندات این مبنا را تثبیت می‌کند؛ runtime معاملاتی تغییر نکرده است. شاهد VPS برای SHA نامزد است، نه نصب جداگانه SHA انتشار. Tag v1.0.0 بدون تغییر می‌ماند.


> سوابق مأموریت‌های قبلی در ادامه تاریخی‌اند؛ وضعیت جاری در A2-0026 مشخص است.

**A2-0020 / v1.0.1 — Fresh Installation:** مرجع پایدار مدیریت v1.0.0 در SHA `f63751e78f150879a6e5803e00bc8ba016f66a47` ثابت است. شاخه توسعه `develop/v1.0.1` برای نصب تک‌فرمانی، WineHQ 11، حساب‌های متنی با رمزگذاری و هماهنگی cold boot است. A2 مسئول توسعه، CI و انتشار؛ مالک پروژه مسئول اجرای نصب روی VPS و ارسال شواهد است. هیچ Tag پایدار قبل از تأیید VPS/reboot ساخته نمی‌شود. [راهنمای نصب](FRESH-INSTALL.md). مطالب مأموریت‌های قبلی شواهد تاریخی هستند.

مسیر bootstrap در install.sh و scripts/fresh_install.sh از runtime.provision مستقل است. account_book.py فقط control plane ادمین را صدا می‌زند؛ watchdog_systemd.py فقط read-only CLI و systemctl ثابت را صدا می‌زند. Wine daemon مشترک در سرویس user مستقل است.


`units/simulation.py` مسیر فرمان؛ `units/simulation_policy.py` انتخاب schema و dispatch سیاست؛ `units/market_simulation.py` مدل خالص قیمت/کندل، spread، slippage، fill/recovery و PnL فرضی؛ `units/simulation_store.py` SQLite مستقل؛ `units/simulation_report.py` گزارش فقط‌خواندنی است. مسیر قیمت‌محور پیش از ساخت Trading Store و Bridge فراخوانی می‌شود و هیچ دستور سفارش/Terminal ندارد.

`benchmarks/pair_latency.py` تأخیر اجرای ترتیبی جفت با دو leg موازی را می‌سنجد؛ `benchmarks/pair_concurrency.py` چند Pair مستقل را با حساب‌های موقت SIM هم‌زمان dispatch و بسته می‌کند. این دو ابزار هیچ وابستگی یا ارتباطی با broker runtime ندارند.

# نقشهٔ مسئولیت ماژول‌ها

**A2-0008 / 10.1.12 / Stage 8 — Coordinated Deployment:** با تأیید A1، Time Manager در SHA `07f7ce844eae6226fd8d1835de88eefe39edbd9d` به‌صورت Fast-forward در `feat/rc9-2-project-standard` ادغام شد. توسعهٔ نصب هماهنگ فقط در `feat/coordinated-deployment` است و ادغام/استقرار آن هنوز مجاز نیست. [قرارداد مهاجرت و اجرای A3](COORDINATED-DEPLOYMENT.md)؛ نصب SHA-pinned، backup، journal و gateهای برگشت. هیچ وضعیت CI یا Broker متصل بدون شاهد اعلام نشود. مطالب تاریخی A2-0007 دربارهٔ ممنوعیت ادغام با این تصمیم A1 جایگزین شده‌اند.

`ops/deployment_policy.py` برای گیت‌های فقط‌خواندنی و مهاجرت fail-closed؛ `ops/deployment_journal.py` برای fsync و interruption؛ `ops/coordinated.py` orchestration با مرحله‌بندی صریح؛ `deploy/accounts/install.py` renderer واقعی؛ `ops/snapshot.py` مسیر backup تاریخی که رفتار قبلی‌اش حفظ شده است. این ماژول‌ها به trade execution وابسته نیستند.


**A2-0007:** [Time Manager](TIME-MANAGER.md) روی شاخهٔ مستقل؛ ورود جدید نیازمند UTC evidence و offset validation تازه است. شواهد عملی A3 و مجوز ادغام/استقرار هنوز بازند. `bridge/time_policy.py` مستقل از I/O، `clock_observation.py` تزریق wall/monotonic/boot، `time_manager.py` تنظیم و cache SQLite، Bridge/Worker مصرف‌کننده در مرز dispatch؛ Chain فقط قبل از تصمیم ورود جدید.
**A2-0006:** [Terminal Desired State](TERMINAL-DESIRED-STATE.md) در شاخهٔ مستقل توسعه یافته؛ ادغام در توسعه انجام شد و استقرار مجاز نیست. وضعیت مطلوب و policy هر مسیر از ownership و وضعیت واقعی جداست. `bridge/terminal_policy.py` منطق خالص، `bridge/desired_state.py` ذخیرهٔ SQLite، `Terminals` هماهنگی زیر قفل همان مسیر؛ startup و watchdog مصرف‌کنندهٔ سیاست هستند.


**A2-0004 / 10.1.2-C:** کنترل PID گرم بدون enumeration کامل، احراز دوباره در نسل اتصال جدید، و حفظ receipt نامعلوم. تأیید CI و آزمون زنده A3 مستقل‌اند.

[مرحلهٔ 10.1.2-B — هماهنگی شروع ترمینال](STARTUP-COORDINATION.md): تحویل میانی A2-0003 روی fix/rc9-startup-coordination؛ تأیید CI و آزمون زنده A3 جداگانه لازم است. مرحله ۶ حفظ شده و ناقص است.

[مرحلهٔ ۶، Replay آفلاین سه فاز](THREE-PHASE-SIMULATION.md) تحویل جزئی است؛ مدل قیمت، اجرای دوطرفهٔ مستقل و تأیید کامل مرحله باز است. هیچ ارتباطی با Broker ندارد.

CLI → simulation → simulation_policy (phase_policy)، simulation_store (SQLite مستقل)، simulation_report (خواندنی). هیچ وابستگی Bridge یا Store عملیاتی ندارد؛ مشاهدهٔ بسته‌شدهٔ مصنوعی به Ledger معاملاتی منتقل نمی‌شود.

[مرحلهٔ ۵، کلیدهای ناظر و مقایسهٔ نصب](RC9-ACCOUNTS.md) در آزمون آفلاین بررسی شد. پیش از نصب روی VPS از install.py check استفاده کنید.

در deploy/accounts، manager.main به switches.control نقش و حالت را می‌دهد. inspect_service فقط LoadState، ActiveState و UnitFileState را می‌خواند. کنترل تحت config_lock انجام می‌شود. نصب‌کننده با compare_files فقط مقصدهای render را گزارش می‌کند. test_switches.py و test_install.py مستقل از بروکرند.


[مرحلهٔ ۴، پایش مستقل ترمینال](terminal-lifecycle.md) در آزمون آفلاین تأیید شد. تایمرها پیش‌فرض خاموش‌اند. پیش از فعال‌سازی، وضعیت سرویس‌های کاربر و مالکیت هر دو نقش را روی VPS بررسی کنید.

CLI → bridge/watchdog.py → Terminals.inspect و start_locked. قفل‌ها و هویت در bridge/terminals.py و بودجهٔ تلاش در Store نگهداری می‌شوند. ops/services.py فایل timer را هم نصب می‌کند. ObserverBridge در deploy/accounts/credential_run.py پیش از هر درخواست خواندنی، قصد توقف را زیر قفل بررسی می‌کند. آزمون‌های test_watchdog.py به Worker ساختگی محدودند.


[مرحلهٔ ۳، آزمون زمان ورود و خروج](RC8-LATENCY.md) در شبیه‌ساز اجرا شد. اعتبارسنجی روی MT5 و بررسی تأخیرهای نادر روی VPS باز است.

Lane.observe در شبیه‌ساز با LEFT JOIN وضعیت و رسید را در یک خواندن می‌گیرد. در MT5، BrokerExecutor.reconcile با paired_order ابتدا قفل ترمینال مورد انتظار را می‌گیرد، سپس در _reconcile هویت، حساب، قصد و شناسهٔ جفت را از همان ردیف کنترل می‌کند. مسیر مستقل بدون paired_order حفظ شده است. رسید بسته‌شده همچنان از بروکر استعلام می‌شود. در transport.py برای دو pipe از PollSelector در صورت وجود استفاده می‌شود. exit_probe.py فقط با --diagnose فعال است. worker_roundtrip.py به MT5 وصل نمی‌شود.


[بررسی تسویه و پایان زنجیرهٔ ناموفق، بخش ۷](RC6-OPERATIONS.md) با phase resolve اضافه شد. فقط رد قطعی دوطرفه یا جبران تأییدشده با رد قطعی طرف مقابل قابل بایگانی است. آزمون روی بروکر باز است.

CLI → units/resolution.py → Chain و Lane. تابع receipt رسید دو لایه را تطبیق می‌دهد. review قفل جفت را نگه می‌دارد و فقط status، probe و exposure می‌خواند. در ثبت صریح، state و نسل توقف داخل تراکنش دوباره بررسی می‌شوند. tracking گزارش resolution را مستقل از settlement نمایش می‌دهد. تست‌ها در tests/test_resolution.py هستند.


مسیر پایه src/linux_mt5 است. برای اجرای مستقل از ./trade UNIT health و ./trade UNIT --help استفاده کنید. شناسه‌های دقیق واحدها را با ./trade --help ببینید.

| تغییر | نقطهٔ شروع | ورودی و خروجی | آزمون یا مرجع |
|---|---|---|---|
| مسیر درخواست | cli.py و contracts.py | آرگومان به JSON نسخه‌دار | [قراردادها](contracts.md) |
| تنظیم حساب | bridge/accounts.py و settings.py | هویت به تخصیص ترمینال | [حساب](broker-accounts.md) |
| ارتباط | bridge/client.py، transport.py و worker.py | درخواست به پاسخ Worker | [پل](mt5-bridge.md) |
| سیگنال | units/legacy_signals.py و strategy_engine.py | M1 به قصد ورود | [سیگنال](legacy-signals.md) |
| ریسک | units/risk.py و chain_policy.py | قصد و محدودیت به اجازه یا رد | [ریسک](risk-guard.md) |
| زنجیره | units/chain.py و phase_policy.py | فاز و دفتر به گام بعدی | test_chain.py |
| دو مسیر | units/prop.py، personal.py، lane.py و pair_supervisor.py | سفارش مستقل به رسید و تصمیم جفت | test_pair_supervisor.py |
| ذخیره و بازیابی | units/data.py، reservations.py و recovery.py | رسید به وضعیت پایدار | test_recovery.py |
| مشاهده | units/tracking.py و bridge/manual.py | دفتر یا شواهد به گزارش | test_manual.py |
| استقرار | ops، scripts/deploy.py و systemd | build به CLI و واحدها | test_ops.py |
| ناظر مستقل | deploy/accounts | policy و credential به مشاهده RPC | [راهنما](RC9-ACCOUNTS.md) |

[حدود وابستگی](ARCHITECTURE.md) · [نمایه توابع](AGENT_HANDBOOK.md) · [فهرست فایل‌ها](FILE_INDEX.md)
