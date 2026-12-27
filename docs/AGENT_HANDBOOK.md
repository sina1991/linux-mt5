# دفترچه توسعه و تحویل Linux MT5

[نامزد داشبورد 27-15](DASHBOARD-27-15.md): چهار مسیر رابط روی یک قرارداد عملیاتی و مجوزهای موجود.

For each step ship an offline regression, a sanitized owner-side check, its expected output and a documented stop condition. [راهنمای آزمون VPS](VPS-STEP-CHECKS.md)

Cold MT5 startup now records the process only after one terminal from the new Windows job remains stable. Existing, ambiguous and unrelated processes require review. VPS reboot acceptance is pending.

Guarded terminal release and start are available through the runtime CLI and local management dashboard. See [Dashboard](DASHBOARD.md). VPS acceptance pending.

Shared Login 42 · Fresh interactive installs use one mt5-linux identity selected by the root-owned /etc/30na-mt5-linux marker. Existing hosts retain linux-mt5. Both verified live balances are required. VPS acceptance pending.

[Fresh final verification recovery](FRESH-FINAL-VERIFICATION.md) — Owner observed TERMINAL_BUSY at final verification of 82dd673 on 26 Dec 2026; both accounts subsequently authenticated and empty via the live observer. Verified-only recovery and bounded busy retry added. Completion and reboot evidence pending.

**2.3.0a1 · develop/v2.3** — [30nA shared login](SHARED-LOGIN.md) adds optional owner-only read access via a systemd socket. Local access remains independent. VPS acceptance pending. Release information below applies to 2.2.0.

> مرجع تخصصی؛ برای شروع کار ابتدا [AGENTS.md](../AGENTS.md)، [وضعیت](PROJECT_STATE.md)، [دستور ایجنت](NEXT-AGENT.md) و [نقشه ماژول‌ها](MODULES.md) را بخوانید. این دفترچه را کامل بارگذاری نکنید: با فهرست فصل‌ها یا `rg -n` بخش مرتبط را بیابید. فصل ۱۲ فهرست خودکار API از سورس است؛ شماره خطوط و امضاها راهنما هستند، نه جایگزین خواندن تابع و تست هدف.

**مبنای ثابت:** v2.0.0 Stable Core. قیود فعلی، شواهد و نسخه‌های بعدی در PROJECT_STATE و CLI-V2 ثبت می‌شوند؛ بر گزارش‌های قدیمی داخل فصل‌ها مقدم‌اند. سوابق قبلی در [تگ ثابت](https://github.com/sina1991/linux-mt5/tree/v2.0.0) و [CHANGELOG](../CHANGELOG.md) محفوظ‌اند. فصل‌های تخصصی و فهرست API در ادامه حفظ شده‌اند.

## فهرست فصل‌ها

1. هدف و مرزهای نسخه
2. قراردادهای مشترک و CLI
3. Data و مدیریت هویت
4. Simulator
5. Bridge و Worker
6. Risk و Guard
7. Strategy و داده M1
8. Phase و الگوریتم زنجیره
9. Pair و بازیابی
10. نصب، عملیات و آزمون
11. انتشار و نگهداری
12. فهرست خودکار فایل‌ها، کلاس‌ها و توابع

## فصل ۱ — هدف و مرجع

پلتفرم Python با هشت واحد مستقل در سطح Package، هدف اجرای مدیریت‌شده MT5 و زنجیره سه فاز است. Backend پیش‌فرض Simulator است. مرجع Legacy مخزن trading-2sides در commit b0eaf0228d95330513a1efb48c1dd5ec208d8881 و مرجع نسخه پایه linux-mt5 در commit 267eac6819a1d48e192fcf5cd2f4a60e4deed588 است. قواعد انتقال و فایل‌های Golden در docs/legacy-baseline.md، docs/legacy-signals.md و tests/fixtures/legacy قرار دارند.

وضعیت واقعی نسخه در docs/PROJECT_STATE.md و docs/TASKS.md نگهداری می‌شود. در این نسخه، Pair V2 با Worker ساختگی آزمایش شده است. اتصال آنلاین تضمین‌شده، خودکارسازی کامل زنجیره و تأیید دو حساب Demo هنوز باز است.

## فصل ۲ — قرارداد و CLI

- v2.1rc2: `management_cli.py` routes standalone `mt5` into `management/` services and fixed root-owned account adapter. Automatic private user-bus discovery, authenticated observer process evidence, explicit guarded wrapper lifecycle and independent offline model replay. No execution imports management. See CLI-V2-IMPLEMENTATION for actual behavior and gaps.

- src/linux_mt5/contracts.py — OrderIntent، schema_version=1.0، شناسه، ارز/مقادیر Decimal، expiry. اعتبارسنجی مرکزی را در همه مسیرها حفظ کنید.
- src/linux_mt5/cli.py — Parser، normalize برای سازگاری دستورات قدیمی، dispatch برای Simulator، broker_dispatch برای MT5، pair_v2_dispatch و main. CLI فقط Router است؛ تصمیم ریسک را وارد آن نکنید.
- src/linux_mt5/__init__.py و pyproject.toml — هر دو نسخه باید یکی باشند. trade و __main__.py ورودی برنامه هستند.

خروجی JSON شامل ok، backend، data یا error است. کد ۰ پردازش موفق، ۲ خطای ورودی/ذخیره‌سازی، ۳ وضعیت نیازمند بررسی. ok=true به‌تنهایی معنای سفارش موفق ندارد. قرارداد کامل در docs/contracts.md.

## فصل ۳ — Data و هویت

- units/data.py — SQLite در HOME؛ WAL، foreign_keys، BEGIN IMMEDIATE، جدول states و events. Broker مسیر HOME/broker دارد و جداول broker_requests، broker_jobs و strategy_runs و جداول پایش و روزانه در زمان نیاز ایجاد می‌شوند.
- units/accounts.py — تعریف، تخصیص، بررسی idle و مجوز شبیه‌ساز.
- bridge/settings.py — تنظیمات JSON اتمیک و قفل فایل Shared/Exclusive، کنترل تکراری نبودن login/server و مسیر Terminal.
- bridge/accounts.py — ثبت حساب Broker، تخصیص و بررسی exposure، جلوگیری از تغییر حساب نامشخص.
- units/interface.py — Snapshot برای رابط JSON.

مهاجرت DB باید با تست نسخه قبلی انجام شود. درخواست‌ها را پاک یا بازفرستادن خودکار نکنید. نام حساب Alias است؛ هویت واقعی login/server/terminal است. رمز فقط مرجع env دارد. از log کردن configuration خام یا credential اجتناب کنید.

## فصل ۴ — Simulator

units/mt5.py اجرا و ثبت اتمیک در SQLite را انجام می‌دهد. units/risk.py اعتبارسنجی حجم، قیمت، SL/TP و بودجه را انجام می‌دهد. Simulator نرخ ثابت EURUSD دارد و خروج سود صفر ثبت می‌کند. faultهای reject، timeout، lost-response و partial برای تست هستند. رفتار این موتور را با واقعیت MT5 تعمیم ندهید. tests/test_platform.py و tests/test_coordinator.py مسیر لازم برای Regression هستند.

## فصل ۵ — MT5 Bridge

[مرحلهٔ ۵، کلیدهای ناظر و مقایسهٔ نصب](RC9-ACCOUNTS.md) در آزمون آفلاین بررسی شد. پیش از نصب روی VPS از install.py check استفاده کنید.

در deploy/accounts، manager.main به switches.control نقش و حالت را می‌دهد. inspect_service فقط LoadState، ActiveState و UnitFileState را می‌خواند. کنترل تحت config_lock انجام می‌شود. نصب‌کننده با compare_files فقط مقصدهای render را گزارش می‌کند. test_switches.py و test_install.py مستقل از بروکرند.


[مرحلهٔ ۴، پایش مستقل ترمینال](terminal-lifecycle.md) در آزمون آفلاین تأیید شد. تایمرها پیش‌فرض خاموش‌اند. پیش از فعال‌سازی، وضعیت سرویس‌های کاربر و مالکیت هر دو نقش را روی VPS بررسی کنید.

CLI → bridge/watchdog.py → Terminals.inspect و start_locked. قفل‌ها و هویت در bridge/terminals.py و بودجهٔ تلاش در Store نگهداری می‌شوند. ops/services.py فایل timer را هم نصب می‌کند. ObserverBridge در deploy/accounts/credential_run.py پیش از هر درخواست خواندنی، قصد توقف را زیر قفل بررسی می‌کند. آزمون‌های test_watchdog.py به Worker ساختگی محدودند.


- bridge/transport.py — TerminalWorker، pipe غیرمسدودکننده، timeout، framing محدود و Process persistent. در خطا worker بسته می‌شود و درخواست mutating خودکار تکرار نمی‌شود.
- bridge/client.py — Bridge، قفل Terminal بین Process/Thread، Store و Ledger پایین‌دست. READS باید read-only بماند؛ MUTATIONS فقط open/close.
- bridge/worker.py — serve اتصال MT5 را برای هویت یکسان گرم نگه می‌دارد. execute یک عملیات را اجرا می‌کند. prepare و resolve_bracket بر اساس قیمت/پول و مشخصات Broker هستند. position/status/confirm_execution تطبیق معامله را انجام می‌دهند. bars_m1 فقط داده بسته را بازمی‌گرداند.
- bridge/executor.py — BrokerExecutor: identity، reserve، entry، close، reconcile و managed. قبل از I/O رسید می‌نویسد. entry از BrokerRisk و DailyGate می‌گذرد. close فقط Ticket تأییدشده را هدف می‌گیرد. Ledger بالا و پایین هرگز نباید با حدس تبدیل به filled شود.
- bridge/terminals.py، lifecycle.py و windows_process.py — start/stop/adopt/reset، مالکیت PID و creation time، توقف آگاهانه از exposure.
- bridge/monitor.py — پایش خواندنی، cache و backoff. docs/mt5-bridge.md، docs/terminal-lifecycle.md و docs/account-monitor.md مدارک عملیات هستند.

## فصل ۶ — Risk و Guard

units/risk.py — بودجه ریسک، بررسی Simulator و BrokerRisk و guard_limits. bridge/daily_math.py — محاسبات history و روز بدون وابستگی به CLI. bridge/daily.py — DailyGate و latch روز. bridge/guard.py — خروج مبتنی بر PnL پوزیشن مدیریت‌شده. ورود و خروج دو مسیر مستقل‌اند؛ بستن نباید با محدودیت ورود مسدود شود. هیچ آستانه‌ای به تنهایی جایگزین شواهد broker نیست. docs/daily-risk.md و docs/risk-guard.md مرجع تعریف سیاست و تست هستند.

## فصل ۷ — Strategy و داده M1
[کنترل و بررسی پروفایل‌های متصل 27-11](TEMP-27-11.md)
تمرین نمودار با [کد سناریو](DASHBOARD.md) فقط طرح سیگنال را در حافظه ارزیابی می‌کند.
برای افزودن استراتژی فقط [راهنمای موضوعی](ADD-STRATEGY.md) و فایل‌های مرتبط را بخوانید.

units/strategy.py — واسط استراتژی پایه. units/strategy_engine.py — registry نسخه‌دار، strict_json، StrategyPlan، StrategyRunner، receipt سیگنال و dispatch به backend. units/legacy_m1.py — Detector و Session. units/legacy_signals.py — ساخت Signal ID، validate_source، generate و prop_side. Immediate خلاف جهت شکاف و Spike هم‌جهت حرکت است. expiry در دقیقه بعد از تأیید است. زمان پژوهشی تنها در generate مجاز است. generate-live داده بسته از Worker می‌گیرد و صرفا تولید سیگنال می‌کند. نسخه ۱ strategy pair به مسیر قدیمی محدود است. برای اتصال آزمایشی از phase chain استفاده کنید.

## فصل ۸ — Phase و زنجیره

units/phase_policy.py توابع خالص defaults، normalize، snapshot، assess، quote را دارد. مقدار پیش‌فرض اهداف ۸/۵/۶ درصد، ریسک معامله ۲ درصد، زیان روز ۵ و زیان کلی ۱۰ درصد است. Target balance از base balance تعیین می‌شود. TP با مانده هدف بعد از زیان واقعی تغییر می‌کند. حجم بر اساس شبکه broker به پایین گرد می‌شود. Guard موقت و نسبت شخصی خروجی policy هستند. units/phase.py دفتر اپراتور، Configure/Record/Next day/Archive را نگه می‌دارد. Ledger فعلی operator و broker_verified=false است. با داده مشاهده‌شده و رسید قطعی Broker اشتباه نشود.

پروفایل five-pairs و legacy-selected سقف ۵ و ۱ را در فاز اول دارند. تصمیم قبلی کاربر مبنی بر چهار معامله و دو معامله روزانه باید طی توسعه قرارداد زنجیره صریح شود. max_pairs قابل تنظیم است؛ daily_max_losses شمارش زیان است. بعد از رسیدن هدف، توقف و عدم شروع خودکار فاز بعد حفظ شود. تغییر سیاست نیاز به Regression علیه Fixtureهای legacy و آزمون slippage دارد. docs/phase-policy.md مرجع جزئیات.

## فصل ۹ — Pair و Recovery
ترکیب داخلی و خارجی از یک Chain و دو رسید مستقل استفاده می‌کند. مجوز هر حساب خارجی تا زمان لغو یا ریبوت معتبر است. کنترل مجوز و بازیابی دو دفتر در [راهنمای عملیات](PROFILE-EXECUTION.md) آمده است.

در اجرای کارگزار، نتیجهٔ نهایی ابتدا در Core ثبت می‌شود. انتشار خصوصی فاز و تأیید دقیق نتیجه پیش از آزادسازی هر دو حساب الزامی است. بازیابی سفارش مبهم را تکرار نمی‌کند. [قرارداد اجرا](PROFILE-EXECUTION.md)


آزمون قطع فرایند در چهار نقطه، بازیابی اجرای چندبخشی و حفظ رزرو تا تسویه در [راهنمای بازیابی](RC6-OPERATIONS.md) ثبت شده‌اند. آزمون متصل سفارش و تسویهٔ دستی مغایرت باز است.

Store.pending_chains از نمایهٔ pending_chains و در نبود JSON از خواندن زنجیره‌ها استفاده می‌کند. check_reservation مالکیت را پس از completed نیز کنترل می‌کند. مسیر بازیابی worker.recover_acknowledged → evidence.recover_entry → BrokerExecutor.save است. برای فیلدهای settlement_pending و entry_deals به [رهگیری](chain-tracking.md) رجوع کنید.


[بررسی تسویه و پایان زنجیرهٔ ناموفق، بخش ۷](RC6-OPERATIONS.md) با phase resolve اضافه شد. فقط رد قطعی دوطرفه یا جبران تأییدشده با رد قطعی طرف مقابل قابل بایگانی است. آزمون روی بروکر باز است.

CLI → units/resolution.py → Chain و Lane. تابع receipt رسید دو لایه را تطبیق می‌دهد. review قفل جفت را نگه می‌دارد و فقط status، probe و exposure می‌خواند. در ثبت صریح، state و نسل توقف داخل تراکنش دوباره بررسی می‌شوند. tracking گزارش resolution را مستقل از settlement نمایش می‌دهد. تست‌ها در tests/test_resolution.py هستند.

### ۹.۱. کنترل حساب و نظارت خارج از حساب‌ها

units/pair.py مسیر V1 ترتیبی است. در V2، Coordinator.run ورودی دو OrderIntent مخالف را اعتبارسنجی می‌کند. مسیرها تعیین، preflight موازی، رزرو تراکنشی و ارسال موازی انجام می‌شوند. هر Lane یک Thread، Store و Worker اختصاصی دارد. کنترلرها به گزارش طرف دیگر یا اختیار تغییر دفتر دسترسی ندارند.

| مسیر زیر src/linux_mt5 | محل تغییر و قرارداد |
|---|---|
| units/leg.py | LegController با entry و observe و exit فقط برای همان order و شناسهٔ خروج ثابت. در حالت محافظت‌شده مسیر اجرایی ندارد |
| units/prop.py و units/paper.py | PropController و مشاهدهٔ فرضی با ورودی قیمت اولیه، نتیجهٔ قبلی همان طرف و پرچم خروج |
| units/personal.py | PersonalController و validate_brackets و chain_order. حدود نقدی و سقف Guard پیش از ارسال بررسی می‌شوند |
| units/phase_policy.py و units/chain_policy.py | quote اندازه‌ها و حدود پیش‌فرض را می‌سازد. pair_orders پیش از ارسال از آن‌ها دو OrderIntent مستقل می‌سازد |
| units/pair_supervisor.py | decide تابع خالص مقایسهٔ دو گزارش است. Decision شامل status، reason، closing و اندیس‌های exits است. notice پیام دستی می‌سازد. ناظر مجوز I/O ندارد |
| units/coordinator.py | inspect ابتدا گزارش دو کنترلر را می‌گیرد. تصمیم جبران قبل از خروج ثبت می‌شود. سپس شواهد جدید خوانده می‌شوند. drain فقط جفت‌های فعال V2 را بررسی می‌کند |
| units/recovery.py | start و elapsed زمان همان بوت و fallback را نگه می‌دارند. record نوبت‌های انجام‌شده و ازدست‌رفته را ثبت می‌کند. delay برای حلقهٔ فعال است |
| units/emergency.py | status و change و allow_entry با کلید safety:emergency و generation. کنترل در رزرو و مرز ارسال نیز انجام می‌شود |
| bridge/evidence.py | transport_receipt تطبیق payload و هویت، rejected رد قطعی و recover_entry بازیابی بر اساس deal مشخص و حجم واقعی |
| bridge/worker.py | prepare حدود هر نقش دارای bracket را در همان درخواست قرار می‌دهد. status حفاظت و تاریخچه را بررسی می‌کند. recover_acknowledged فقط می‌خواند |
| units/tracking.py | تصمیم و دلیل جبران به همراه سیاست خروج و در حالت timeline نوبت‌ها و توقف اضطراری در گزارش محلی |

### ۹.۲. قواعد تغییر و آزمون

[راهنمای اجرایی](RC6-OPERATIONS.md) جدول تصمیم، فرمول، تنظیم personal_brackets، exit_policy، فرمان توقف و محدودیت‌ها را دارد. ترتیب اندیس‌ها همواره پراپ صفر و شخصی یک است. در مسیر display طرف دوم در تصمیم جبران شرکت ندارد. خروج عادی مستقل به مدرک sl یا tp نیاز دارد. تیکت نامشخص، پوزیشن دستی یا سود فرضی مدرک خروج نیست. تکمیل جفت و تسویهٔ فاز دو وضعیت جدا هستند. هرگز روی خروجی completed به‌تنهایی زنجیره را جلو نبرید.

تست‌های tests/test_pair_supervisor.py برای سیاست و تقدم خروج هر طرف و tests/test_recovery.py برای توقف و سناریوهای اختلال هستند. مرزهای import در tests/test_module_boundaries.py بررسی می‌شوند. فهرست وظایف باز در [تحویل ایجنت](NEXT-AGENT.md) ثبت شده است.

## فصل ۱۰ — نصب و آزمون

در Ubuntu 24.04 و Wine 9، install.sh پیش از ساخت Prefix معماری i386 و wine32:i386 را برای bootstrapper نصب Windows Python آماده می‌کند. نبود این بسته در استقرار اولیه باعث خطای syswow64/ntdll و Prefix ناقص شد. تغییر فقط در پیش‌نیازهای نصب است؛ الگوریتم، قراردادهای Bridge و واحدهای معاملاتی تغییر نکرده‌اند.

[راهنمای عملیات RC5](ubuntu-operations.md) مراحل نصب و بازگشت را شرح می‌دهد. install.sh نصب کاربر را به scripts/deploy.py می‌سپارد. این فایل با قفل نصب، آزمون سلامت و تعویض پیوند current نسخه را فعال می‌کند. mt5-admin از ops/admin.py فرمان می‌گیرد. ops/runtime.py فقط برای تنظیم ترمینال‌ها به bridge/settings.py وابسته است. ops/services.py وظیفهٔ ثبت واحدها، کنترل systemd و ساخت نمایشگر را دارد. ops/snapshot.py با API پشتیبان SQLite و manifest بازیابی جداگانه انجام می‌دهد. tests/test_ops.py این مسیرها را آفلاین می‌سنجد. checks/windows_process_check.py بررسی مستقل Windows است. سرویس recovery امکان بستن معامله را دارد و خودکار فعال نمی‌شود.

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 benchmarks/pair_latency.py --mode warm --count 1000 --warmup 10
PYTHONPATH=src python3 benchmarks/pair_concurrency.py --count 1000 --concurrency 8
python3 scripts/update_handbook.py --check
./trade --version
./trade mt5 health
```

Benchmark فقط Simulator است؛ CI برای Pair latency و concurrency هر دو اندازهٔ ۱٬۰۰۰ و ۱۰٬۰۰۰ را اجرا می‌کند و p50/p95/p99/max، throughput، CPU، RSS، WAL/DB و dispatch را گزارش می‌دهد. tests/test_coordinator.py آزمون v2 و parallel fake broker را دارد؛ `tests/test_market_simulation.py` قیمت، چهار dry-run mode، stop-first، fee، partial و unknown را می‌سنجد. اعداد MT5، شبکه و بروکر باید جداگانه روی Demo/VPS اندازه‌گیری شوند.

## فصل ۱۱ — انتشار و نگهداری

برای هر تغییر رفتار، فایل هدف، تست مرتبط، مستند قرارداد، roadmap و CHANGELOG را به‌روز کنید. سپس فصل‌های روایی این دفترچه و فهرست خودکار را به‌روز کنید. دستور regenerate: python3 scripts/update_handbook.py. CI خطای اختلاف فهرست را گزارش می‌کند. شناسه commit، نتیجه تست‌ها، latency و محدودیت‌ها در گزارش انتشار ثبت شوند. پیش از Stable لازم است دو حساب Demo، نصب Wine، شبکه، قطع ارتباط، partial/late fills، سه فاز، خبر و emergency و تکمیل settlement بررسی شوند. هیچ حساب واقعی برای آزمون CI استفاده نشود.

### مرزهای الزامی در تمام وظایف RC2 و بعد از آن

برای نمایش جهت بدون معامله، units/advisory.py فقط روی کندل و زمان تصمیم می‌گیرد. bridge/signal_feed.py فقط bars_m1 را می‌خواند. CLI با strategy signal-only این دو را به هم وصل می‌کند. این مسیر نباید به Executor یا Phase متصل شود. tests/test_advisory.py نبود ارسال و رد --execute را کنترل می‌کند.


هر وظیفه باید مالک مشخص داشته باشد. قواعد زیر برای توسعه، اصلاح، آزمون و به‌روزرسانی اعمال می‌شوند. [راهنمای گزارش و زنجیره](chain-tracking.md) قرارداد ورودی، نحوهٔ پیگیری، زمان خبرها و فرض‌های مالی را شرح می‌دهد.

| فایل زیر units | مسئولیت و محل تغییر | آزمون |
|---|---|---|
| chain.py | هماهنگی دریافت کندل، سیگنال، کنترل مانده و اجرای چرخه با Laneهای ماندگار | test_chain |
| chain_policy.py | محاسبات خالص آستانهٔ اکویتی، بازهٔ خبر و دو سفارش مستقل | test_module_boundaries و test_chain |
| chain_ledger.py | رزرو در تراکنش جفت، شماره در فاز و روز، تطبیق دو مانده و تسویهٔ یک‌باره | test_chain |
| coordinator.py | قفل، اجرای موازی، شواهد و تغییرات timeline | test_coordinator |
| lane.py | مالک thread، اتصال و تطبیق شناسهٔ درخواست با رسید اجرایی | test_coordinator |
| reservations.py | قاعدهٔ مشترک مالکیت حساب بدون وابستگی به هماهنگ‌کننده | test_module_boundaries |
| tracking.py | انتخاب، فیلتر و نمایش سوابق بدون اتصال MT5 | test_chain و test_module_boundaries |
| data.py | report_snapshot برای خواندن هم‌زمان در حالت SQLite mode=ro | test_module_boundaries |

دفتر دستی phase و دفتر chain مستقل‌اند. کلید chain:run_id به جفت pending متصل می‌شود. با رسید قطعی هر دو طرف و تطبیق مانده، settlement و به‌روزرسانی شمارنده در یک تراکنش ثبت می‌شوند. گزارش از همین رکوردها می‌خواند. در تغییرات بعدی هیچ مسیر گزارش‌گیری نباید reconcile را فراخوانی کند، چون آن مسیر می‌تواند خروج بفرستد.

## تنظیم تمرین هر حساب در RC3

[راهنمای کاربری](account-dry-run.md) شامل فرمان‌ها، محدودیت‌ها و معنای فیلدهای مقایسه است. BrokerAccounts.dry_run تنظیم را زیر قفل فایل مدیریت می‌کند. settings.validate مقدار غیر Boolean را رد می‌کند. client.Bridge.request جلوی open و close را قبل از ثبت درخواست می‌گیرد. executor.entry و StrategyRunner پیش از رزرو به بررسی تغییر حالت می‌دهند. Coordinator.run بدون سوئیچ مستقل هر دو را فقط بررسی می‌کند. Preview.check تنها با --save زیر کلید preview:ID طرح را ثبت می‌کند. Preview.compare هویت تخصیص و تیکت باز را کنترل می‌کند. دفتر زنجیره از این داده تغذیه نمی‌شود. تست مستقل tests/test_account_preview.py را هنگام تغییر این مسیر اجرا کنید.

### انتخاب مستقل طرفین در RC4

راهنمای [سوئیچ‌های حساب](account-dry-run.md) قرارداد رفتاری را مشخص می‌کند. units/display_leg.py مسئول انتخاب مسیر و پیام ورود یا خروج دستی است. units/paper.py فقط با خواندن paper_mark سود فرضی را محاسبه می‌کند. bridge/worker.py قیمت خرید و فروش و محاسبهٔ سود را پیاده می‌کند. Coordinator فقط برای اندیس‌های broker درخواست اجرایی می‌فرستد. routing در payload ذخیره می‌شود تا پس از شروع مجدد، watch-v2 نیز همان مسیر را حفظ کند. ChainLedger در حالت paper از paper_net برای زنجیرهٔ فرضی استفاده می‌کند و هیچ رسید بروکر نمی‌سازد. در حالت display سود یا ماندهٔ حساب شخصی در تسویه وارد نمی‌شود. tests/test_chain.py هر چهار حالت و بازیابی، tests/test_live_bars.py محاسبهٔ Bid و Ask و tests/test_module_boundaries.py استقلال ماژول‌ها را می‌سنجد.

### RC7 — مسیر ویرایش مشاهدهٔ دستی

[فرمان‌ها، سناریو و رفع خطا](RC7-MANUAL.md) را قبل از تغییر بخوانید. هر نقش دفتر مستقل دارد. شناسهٔ جفت، run_id، phase و number از رزرو موجود خوانده می‌شوند. هیچ مسیر بازگشتی از پیوند دستی به ناظر جفت، حسابداری فاز یا ارسال سفارش وجود ندارد.

| فایل در src/linux_mt5 | مسئولیت |
|---|---|
| cli.py | ثبت چهار فرمان manual و تکرار اختیاری refresh |
| bridge/client.py و bridge/worker.py | فهرست READS و manual_read برای دریافت quote، positions و history با بررسی هویت پیش و پس از خواندن |
| bridge/manual.py | Manual اعتبارسنجی نقش و dry_run، ثبت طرح، فیلتر، پیوند و بازبینی مستقل هر نقش را هماهنگ می‌کند |
| units/manual_policy.py | candidates، compare و outcome توابع بدون I/O هستند. هویت Deal، جهت، یک سفارش اولیه، حجم خروج و هزینه‌ها را بررسی می‌کنند |
| units/manual_ledger.py | save در یک تراکنش نسخهٔ قبلی و مالک یکتای پوزیشن را کنترل می‌کند. timeline فقط برای تغییر وضعیت، تیکت، ماندهٔ حجم، علت یا سود رشد می‌کند |
| units/tracking.py | track خواندن محلی و فیلتر تمام تیکت‌های ثبت‌شده، render نمایش سطر مستقل MANUAL |

آزمون هدف tests/test_manual.py شامل بازیابی با Bridge تازه، وضعیت جزئی، تعویض تیکت، بستن کامل، تاریخچهٔ ناقص، تعارض هویت، اتصال تکراری، نوشتن هم‌زمان و عدم تغییر دفتر فاز است. برای افزودن عملیات جدید آن را در هر دو فهرست مجاز بررسی کنید. تغییر عملیات هرگز نباید اجرای معامله را به ماژول دستی اضافه کند.


[مرحلهٔ ۳، آزمون زمان ورود و خروج](RC8-LATENCY.md) در شبیه‌ساز اجرا شد. اعتبارسنجی روی MT5 و بررسی تأخیرهای نادر روی VPS باز است.

Lane.observe در شبیه‌ساز با LEFT JOIN وضعیت و رسید را در یک خواندن می‌گیرد. در MT5، BrokerExecutor.reconcile با paired_order ابتدا قفل ترمینال مورد انتظار را می‌گیرد، سپس در _reconcile هویت، حساب، قصد و شناسهٔ جفت را از همان ردیف کنترل می‌کند. مسیر مستقل بدون paired_order حفظ شده است. رسید بسته‌شده همچنان از بروکر استعلام می‌شود. در transport.py برای دو pipe از PollSelector در صورت وجود استفاده می‌شود. exit_probe.py فقط با --diagnose فعال است. worker_roundtrip.py به MT5 وصل نمی‌شود.

### RC8 — مسیر اندازه‌گیری و بهینه‌سازی

[تعریف شاخص‌ها و روش اجرای آزمون](RC8-LATENCY.md) را قبل از تغییر ابزار اندازه‌گیری بخوانید. زمان‌ها فقط برای گزارش هستند. Worker از ساعت خودش فقط مدت تحویل می‌دهد. زمان شروع دو فراخوانی با همان ساعت یکنواخت پردازهٔ هماهنگ‌کننده مقایسه می‌شود.

| فایل | مسئولیت و قرارداد |
|---|---|
| units/data.py | Store.active_pairs با نمایهٔ جزئی unresolved_pairs یا پیمایش سازگار، رزروهای V1 و V2 را برمی‌گرداند. ایجاد نمایه روی دیتابیس قدیمی داده‌ها را حذف نمی‌کند. transaction قفل دو نویسندهٔ همکار را فقط هنگام تراکنش می‌گیرد |
| units/reservations.py، accounts.py، mt5.py، emergency.py | بررسی مالکیت و توقف فقط روی رزروهای حل‌نشده. گزارش تاریخچه همچنان همهٔ جفت‌ها را می‌بیند |
| units/latency.py | measure و ContextVar برای هر عملیات جدا، risk برای زمان تصمیم و worker_call برای انتظار، summarize برای اختلاف شروع و زمان نسبی. ورودی درخواست یا رمز ذخیره نمی‌شود |
| units/coordinator.py، lane.py | ساخت قفل مشترک دو اتصال SQLite و جمع‌آوری timing بعد از اتمام Futureها. زمان‌ها در latency_ms و بیرون payload می‌مانند |
| bridge/client.py، executor.py | اندازه‌گیری مرز Worker پس از رزرو نهایی، نمایهٔ account و state، کنترل دوبارهٔ ریسک. قفل SQLite پیش از I/O آزاد می‌شود |
| bridge/transport.py و worker.py | ذخیرهٔ درون‌پردازه‌ای متن Worker و نسخهٔ کدگذاری‌شده بدون تنظیمات حساب، ثبت زمان قیمت و اعتبارسنجی کندل |
| units/chain.py و cli.py | دریافت هم‌زمان M1 و probe حساب شخصی اجرایی. کنترل هویت و اعتبار سیگنال برقرار است. زمان کار هر دور از فاصلهٔ حلقه کم می‌شود |
| benchmarks/pair_latency.py و ledger_latency.py | سنجش قابل تکرار شبیه‌ساز و آمار فقط‌خواندنی دفتر. tests/test_latency.py انتقال دفتر، rollback، هم‌زمانی، عدم نشت زمان‌ها و صدک‌ها را می‌آزماید |

هنگام افزودن وضعیت تازه، پیش‌فرض مسدودکننده را حفظ کنید. نام وضعیت نهایی تازه باید با ACTIVE و active_pairs و FINAL و آزمون‌های بازگشت همگام شود. در صورت تغییر شرط نمایه، نام آن را نسخه‌دار و مهاجرت را آزمایش کنید. تغییر کد Worker به راه‌اندازی دوبارهٔ پردازهٔ میزبان در زمان امن نیاز دارد.

[گزارش آزمون RC8](RC8-LATENCY.md) در بخش ۵، میانهٔ ورود گرم ۱٫۲۰ میلی‌ثانیه در ۶۰۰ نمونه و ۱٫۵۱ در ۱۰هزار جفت را ثبت کرده است. جهش تطبیق خروج تا ۱۰۱ میلی‌ثانیه در شبیه‌ساز نیازمند بررسی است.

### RC9 — مشاهدهٔ دو حساب

در scripts/rc9_preflight.py تابع main ورودی و خروجی پالایش‌شده، inspect_pair تخصیص مستقل و قفل دو ترمینال و observe هویت، نوع دمو، مجوز، قرارداد، تیک و وضعیت باز را کنترل می‌کند. number مقادیر غیرمتناهی و بولی را رد می‌کند. تست مستقل tests/test_rc9.py است.

[پیش‌بررسی RC9](RC9-DEMO.md) آمادهٔ آزمون است. [اتصال دمو در RC9.1](RC9-ACCOUNTS.md) گزارش شده است. آزمون سفارش باز است.

## A2-0009 — اصلاح نهایی استقرار

مرجع اجرای VPS برای A3، [COORDINATED-DEPLOYMENT.md](COORDINATED-DEPLOYMENT.md) است. snapshot لینک‌های enablement پروژه را بدون تغییر ثبت می‌کند و لینک‌های نامرتبط را قبل از بررسی کنار می‌گذارد؛ installed health فقط پس از تطبیق واقعی CLI/adapter/unit با سورس مثبت می‌شود. پیش از quiesce شاهد مستقل exposure دو حساب ثبت می‌شود و در پنجرهٔ توقف observer به‌صورت hash-pinned نگهداری می‌شود؛ شواهد تازه از observer خاموش جعل نمی‌شوند. Bus کاربر `linux-mt5` پیش از نصب unit بررسی می‌شود؛ rollback مکانیکی به RC9 فاقد Time Manager ناسازگار و ممنوع است. Offset صریح صفر و تنظیمات گذشته حفظ می‌شوند؛ نامزد ۱۲۰ دقیقه پیشنهاد است، نه تغییر خودکار.

<!-- GENERATED INDEX -->

## فصل ۱۲ — فهرست خودکار توابع و کلاس‌ها

هش SHA256 فایل‌ها برای تشخیص تغییر و شماره خطوط برای مراجعه سریع به سورس است.

### `src/linux_mt5/__init__.py`

SHA256: `cf83be78874f910bb3ce1aed91a03777f6725533b38520bc42d162a16dfe9687`

Linux MT5 modular CLI with simulator and configured MT5 worker transport.


### `src/linux_mt5/__main__.py`

SHA256: `935a1c1166b0c1ea35a82256345000bf2c73ded718d77773bc27a71ecce28f7d`


### `src/linux_mt5/bridge/__init__.py`

SHA256: `bdfca9995d05834d6009acbe9699a4efcb853d8d49cca8d99a6341a56e324813`

MT5 Windows Python bridge adapted from the pinned trading-2sides worker.


### `src/linux_mt5/bridge/accounts.py`

SHA256: `92a7e609cf66e97a76bc2435855591fe877136e4117b57d39c6e20c8d0ff5727`

Broker account metadata and exclusive assignment managed through CLI.

- `BrokerAccounts` — L11–185
- `BrokerAccounts.__init__(self, bridge)` — L12–13
- `BrokerAccounts.get(self, alias)` — L15–18
- `BrokerAccounts.list(self)` — L20–21
- `BrokerAccounts._exists(self, table)` — L23–24
- `BrokerAccounts.idle(self, alias)` — L26–44
- `BrokerAccounts._commit(self, kind, alias, change)` — L46–51
- `BrokerAccounts.resolve_terminal(self, value, data=None)` — L53–58
- `BrokerAccounts.add(self, alias, login, server, password_env, terminal=None)` — L60–71
- `BrokerAccounts.dry_run(self, alias, mode)` — L73–86
- `BrokerAccounts.remove(self, alias)` — L88–93
- `BrokerAccounts.assign(self, alias, terminal)` — L95–108
- `BrokerAccounts.unassign(self, alias)` — L110–115
- `BrokerAccounts.edit(self, alias, login=None, server=None, password_env=None)` — L117–135
- `BrokerAccounts.status(self, alias, *, record_event=True, expected_process=None)` — L137–150
- `BrokerAccounts.terminals(self)` — L152–161
- `BrokerAccounts.register_terminal(self, terminal_id, path)` — L163–171
- `BrokerAccounts.remove_terminal(self, terminal_id)` — L173–185

### `src/linux_mt5/bridge/client.py`

SHA256: `b5eb70624e46dafc2e3369d8d41eae3d3077936bfb2a35606a4b1712fc5162c4`

Configured MT5 worker client with exclusive terminal ownership and durable reservations.

- `Bridge` — L21–169
- `Bridge.__init__(self, home, config, worker_factory=TerminalWorker)` — L22–39
- `Bridge.close(self)` — L41–46
- `Bridge.terminal_lock(self, terminal)` — L49–72
- `Bridge.terminal_request(self, terminal, operation, payload=None)` — L74–89
- `Bridge.request(self, account_id, operation, payload=None, *, request_id=None, timeout=25, expected_process=None)` — L91–169

### `src/linux_mt5/bridge/clock_observation.py`

SHA256: `517d46cfc886ba9e4717320fb1c5f1a24bb1232a83cf0cd2589c3a1f8c9c6379`

Injectable wall and monotonic observation; no network or clock service dependency.

- `ClockObservation` — L6–11
- `ClockObservation.__init__(self, wall=None, monotonic=None, boot=None)` — L7–8
- `ClockObservation.observe(self)` — L10–11

### `src/linux_mt5/bridge/daily.py`

SHA256: `62e524fb016bf44d4c719f6bb532f3c1d06e8d3b370c9f90ed83fcb1fd49868d`

Account daily policy, trading-day boundaries and durable observed-breach latch.

- `daily_policy(value)` — L11–30
- `day_window(policy, now=None)` — L33–46
- `DailyGate` — L49–90
- `DailyGate.__init__(self, bridge)` — L50–51
- `DailyGate.keys(self, account, policy, window)` — L53–56
- `DailyGate.evaluate(self, account, policy, observation, *, persist)` — L58–78
- `DailyGate.check(self, account, *, persist=True)` — L80–90

### `src/linux_mt5/bridge/daily_math.py`

SHA256: `f878a5e2f9250f029833482f9975615643ea5adb29bbebbf72842f4032369781`

Standalone daily-risk calculation, also injected into Windows Python.

- `daily_number(value)` — L5–9
- `daily_decision(policy, observation)` — L12–33
- `daily_observe(mt, window)` — L36–110

### `src/linux_mt5/bridge/desired_state.py`

SHA256: `224daec73a0c47222e9e304c284a462b09d319436ebefa538a73ccded17b9bb6`

Persistent per-path desired state using the existing SQLite state ledger.

- `read_desired(store, path, legacy, boot)` — L6–7
- `change_desired(store, path, legacy, boot, action, **options)` — L10–15

### `src/linux_mt5/bridge/errors.py`

SHA256: `d932dbbb21eb8a6649d2196ef106a4ec6ae8c733b5a32d408e30ccbe215756a8`

- `WorkerError` — L1–2 — Bounded worker protocol failure. Contains no request or credentials.

### `src/linux_mt5/bridge/evidence.py`

SHA256: `7e8b04145370338d98700d714ca6dbafc21bbced5e66f09aba397873c2341898`

Read-only validation of transport and delayed MT5 acknowledgements.

- `transport_receipt(store, row, original, execution)` — L7–17
- `time_rejected(result)` — L20–21
- `rejected(result)` — L24–26
- `recover_entry(bridge, account, execution, lower)` — L29–56 — Only an acknowledged order with matching deal, volume and protection can be managed.

### `src/linux_mt5/bridge/executor.py`

SHA256: `1166bc0b018adf3a915498680386218fdb7d4f689d6ee958d998e03d048fa13b`

Public broker execution over the migrated bridge, with policy and durable decisions.

- `BrokerExecutor` — L12–281
- `BrokerExecutor.__init__(self, bridge)` — L13–19
- `BrokerExecutor.identity(self, account)` — L21–25
- `BrokerExecutor.previous(self, request_id, canonical)` — L27–31
- `BrokerExecutor.reserve(self, request_id, account, canonical, *, pair_id=None, entry=False)` — L33–43
- `BrokerExecutor.save(self, request_id, result, execution)` — L45–60
- `BrokerExecutor.entry(self, intent, *, dry_run=False, pair_id=None, owner_run=None)` — L62–155
- `BrokerExecutor.close(self, account, ticket, request_id, *, guard=None)` — L157–191
- `BrokerExecutor.retire(self, request_id)` — L193–196
- `BrokerExecutor.managed(self, account, *, retire_closed=True)` — L198–224
- `BrokerExecutor.reconcile(self, request_id, *, paired_order=None)` — L226–234
- `BrokerExecutor._reconcile(self, request_id, paired_order=None)` — L236–281

### `src/linux_mt5/bridge/guard.py`

SHA256: `039c94bfcc4b6aa058b0d85ff5382cb567409a53ecdc1d786955ff58ef0e0d66`

Explicitly started account-scoped exit guard using fresh managed-position evidence.

- `GuardSignal` — L17–19
- `GuardSignal.__init__(self, number)` — L18–19
- `Guard` — L22–150
- `Guard.__init__(self, home, config, account, *, loss_limit=None, profit_limit=None, interval=1, dry_run=False, bridge_factory=None, sleep=time.sleep)` — L23–32
- `Guard.close(self)` — L34–37
- `Guard.poll(self)` — L39–102
- `Guard.run(self, *, count=0, emit=None)` — L104–150

### `src/linux_mt5/bridge/lifecycle.py`

SHA256: `b0caf6d66c2b8b137fb377acc78acff53757e50a58c829fa96625280eabc1b62`

Read operator process intent without initializing a Terminal.

- `terminal_control(store, settings, entry)` — L9–18

### `src/linux_mt5/bridge/manual.py`

SHA256: `f40ad8074be37cd581b415b9c46fdee29d07264422a6ba89c9fa9febae76a822`

Explicit, read-only broker observation for a protected chain leg.

- `Manual` — L9–113
- `Manual.__init__(self, bridge, pair_id, role)` — L10–32
- `Manual.read(self, op, **extra)` — L34–48
- `Manual.save(self, data)` — L50–52
- `Manual.plan(self)` — L54–72
- `Manual.find(self, volume=None)` — L74–79
- `Manual.link(self, ticket, position_id, volume=None)` — L81–91
- `Manual.observe(self, original)` — L93–98
- `Manual.refresh(self)` — L100–113

### `src/linux_mt5/bridge/monitor.py`

SHA256: `b8fea183836a58f2d26f6f1863ae3e144a34adcb75ef83f630dd65371567c51c`

Read-only account polling with durable samples, identity-aware caching and backoff.

- `identity(entry, runtime)` — L22–25
- `finite_number(value, name)` — L28–35
- `sample_data(result)` — L38–47
- `Samples` — L50–94
- `Samples.__init__(self, store, clock=time.time)` — L51–55
- `Samples.get(self, scope, alias, fingerprint)` — L57–59
- `Samples.put(self, scope, alias, fingerprint, data, error, interval, cap)` — L61–81
- `Samples.view(self, record, alias, freshness, cached, polled=False, next_poll_in=None)` — L83–94
- `MonitorSignal` — L97–99
- `MonitorSignal.__init__(self, number)` — L98–99
- `Monitor` — L102–302
- `Monitor.__init__(self, home, *, backend='mt5', config=None, interval=10, max_backoff=None, freshness=30, bridge_factory=None, clock=time.time, monotonic=time.monotonic, sleep=time.sleep)` — L103–121
- `Monitor.close(self)` — L123–127
- `Monitor.runtime(self, config)` — L129–130
- `Monitor.selection(self, entries, alias, all_accounts)` — L132–137
- `Monitor._pool(self, bridge, runtime)` — L139–149
- `Monitor.control(self, settings, entry)` — L151–152
- `Monitor.poll(self, alias=None, *, all_accounts=False)` — L154–228
- `Monitor.last(self, alias=None, *, all_accounts=False)` — L230–254
- `Monitor.run(self, alias=None, *, all_accounts=False, count=0, emit=None)` — L256–302

### `src/linux_mt5/bridge/preview.py`

SHA256: `f8a97f4c93cfa649f132880a7856b976989683cacdb8e47e6ae6a8bd9f8d5481`

Non-executable snapshots, isolated from trading receipts and phase accounting.

- `Preview` — L8–52
- `Preview.__init__(self, bridge, executor)` — L9–11
- `Preview.check(self, intent, *, save=False)` — L13–22
- `Preview.compare(self, alias, key, ticket)` — L24–52

### `src/linux_mt5/bridge/settings.py`

SHA256: `b047711e8f3a8d56cde3dbe1b5cd8cdc5cb3c3b50909f8afc72cf9d729054917`

Locked, atomic metadata configuration. Password values never belong here.

- `terminal_key(value)` — L16–19
- `runtime_identity(config, config_path)` — L22–24
- `validate(data)` — L27–63
- `initialize(path, command, risk_percent=None)` — L66–90
- `Settings` — L93–142
- `Settings.__init__(self, path)` — L94–105
- `Settings.close(self)` — L107–110
- `Settings.edit(self)` — L113–142

### `src/linux_mt5/bridge/signal_feed.py`

SHA256: `6e4c379ae1ede67ef34349c18381914d29dee416d4e2db32fcf138c978161106`

Read closed M1 bars through one explicitly read-only terminal operation.

- `read_gold(bridge, alias)` — L6–16

### `src/linux_mt5/bridge/startup.py`

SHA256: `b5c8ed3c0272dae570b711bc0869163e4f5ef8280a9884e6bae452708e1c0e78`

Per-terminal startup coordination, boot identity and read-only readiness.

- `boot_identity()` — L12–16
- `startup_wait(default=0)` — L19–25
- `backoff_bounds()` — L28–36
- `coordinated_lock(bridge, path, wait=0)` — L40–61
- `lifecycle_status(record, processes, runtime, boot, uid, managed)` — L64–77
- `ready_terminal(terminals, terminal_id, timeout)` — L81–125
- `managed_attachment(bridge, entry, timeout=0)` — L129–141
- `diagnose_terminal(terminals, terminal_id)` — L144–152

### `src/linux_mt5/bridge/terminal_policy.py`

SHA256: `c1cae65ddabceac1eb1546a35d81619adee7d0c903a005b12114c3c5188d8162`

Pure desired-state policy, independent of process ownership and broker I/O.

- `defaults()` — L7–9
- `validate_policy(value)` — L12–21
- `view(saved, legacy, boot)` — L24–29
- `denied(state, boot, purpose)` — L32–49
- `transition(state, action, boot, switch=None, value=None)` — L52–69

### `src/linux_mt5/bridge/terminals.py`

SHA256: `9137081f32dc34502bbd2fa04cb66852de755c59b05243e39dcb7367868aa69f`

Terminal lifecycle coordinated with execution locks and persisted Windows identity.

- `Terminals` — L16–275
- `Terminals.__init__(self, bridge)` — L17–23
- `Terminals.path(self, terminal_id)` — L25–28
- `Terminals.record(self, path)` — L30–32
- `Terminals.desired(self, path)` — L34–35
- `Terminals.set_desired(self, path, action, **options)` — L37–39
- `Terminals.configure(self, terminal_id, switch, value)` — L41–52
- `Terminals.save(self, path, phase, identity=None, action=None)` — L54–60
- `Terminals.call(self, path, operation, payload=None)` — L62–65
- `Terminals.inspect(self, terminal_id, path)` — L67–87
- `Terminals.status(self, terminal_id)` — L89–92
- `Terminals.event(self, operation, terminal_id)` — L94–96
- `Terminals.start_locked(self, terminal_id, path, *, require_managed=False, purpose='explicit', systemd_restart=False)` — L98–155
- `Terminals.start(self, terminal_id, *, require_managed=False, autostart=False, systemd_restart=False)` — L157–162
- `Terminals.adopt(self, terminal_id)` — L164–173
- `Terminals.reset(self, terminal_id)` — L175–184
- `Terminals.assigned(self, path)` — L186–188
- `Terminals.local_idle(self, path)` — L190–202
- `Terminals.idle(self, path, skip_exposure)` — L204–215
- `Terminals.stop_locked(self, terminal_id, path, force, skip_exposure, mode='persistent')` — L217–255
- `Terminals.stop(self, terminal_id, *, force=False, skip_exposure=False, mode='persistent')` — L257–260
- `Terminals.restart(self, terminal_id, *, force=False, skip_exposure=False)` — L262–275

### `src/linux_mt5/bridge/time_manager.py`

SHA256: `4b4c9c4b237b628397f6ddae1eb3bf8e92e30e02f0bd0cb28a1a018d98e9c27f`

Time evidence cache, per-account configuration and read-only timestamp diagnostics.

- `TimeManager` — L14–168
- `TimeManager.__init__(self, bridge, clock=None)` — L15–18
- `TimeManager.status(self, observation=None)` — L20–28
- `TimeManager.attest(self, reference_utc, uncertainty, source)` — L30–42 — Operator-provided independent UTC measurement, including measurement delay.
- `TimeManager.account(self, alias)` — L44–47
- `TimeManager.key(self, alias, symbol, entry, profile)` — L49–51
- `TimeManager.offset(self, alias, minutes, *, automatic_detection=None, validation=None, history_source=None, manual_history_offset=None)` — L53–87
- `TimeManager.samples(self, alias, symbol, observation)` — L89–96
- `TimeManager.show(self, alias, symbol='XAUUSD')` — L98–116
- `TimeManager.validate(self, alias, symbol='XAUUSD')` — L118–147
- `TimeManager.suggest(self, alias, symbol='XAUUSD')` — L149–154
- `TimeManager.entry_guard(self, alias, symbol)` — L156–168

### `src/linux_mt5/bridge/time_policy.py`

SHA256: `677d0de85d1e7b1548ebd6d68f8275ab67ff1e9c7278061e05de51c199e89572`

Pure timestamp and clock policy; also embedded in the isolated Windows worker.

- `tm_number(value)` — L10–11
- `tm_offset(value)` — L14–17
- `tm_thresholds(overrides=None)` — L20–33
- `tm_profile(entry)` — L36–54
- `tm_epoch(value, unit, source, offset=0)` — L57–69 — Normalize once from an explicitly tagged source; reject wrong unit/era.
- `tm_tick(raw, millis, now, profile, thresholds)` — L72–97
- `tm_clock(evidence, observation, thresholds)` — L100–120
- `tm_samples(samples, thresholds)` — L123–142 — Suggest only after increasing distinct timestamps and sufficient elapsed span.

### `src/linux_mt5/bridge/transport.py`

SHA256: `765b0c85b7344b711c039f7289861a21aa6cdf7f77e50be0db78af0299f3bdbf`

One bounded request stream per terminal. Never replay a failed request.

- `source_text()` — L19–21
- `source_line(source)` — L25–26
- `TerminalWorker` — L29–100
- `TerminalWorker.__init__(self, command)` — L30–34
- `TerminalWorker.close(self)` — L36–47
- `TerminalWorker.call(self, request, timeout=25)` — L49–100

### `src/linux_mt5/bridge/watchdog.py`

SHA256: `01757453f1edfc14d9d1de8b01bda6bee75d23a48fcecbd69ad23a4cf9a0c6e3`

One bounded process check. No account login, orders, adoption or forced stops.

- `check_terminal(terminals, terminal_id, *, recover=False)` — L9–82

### `src/linux_mt5/bridge/windows_process.py`

SHA256: `db135115a1dd7857792b69f5429dd1a2364f577dc3e87bfaa1d3313302acf280`

Windows process lifecycle payload, injected with the MT5 worker under Wine/Windows.

- `process_path(path)` — L10–11
- `settle_launch(path, inventory, is_launch_member, *, clock=time.monotonic, sleep=time.sleep, stable_for=6, timeout=16)` — L14–39 — Select a stable member of this launch before publishing a creation receipt.
- `WindowsProcesses` — L42–236
- `WindowsProcesses.__init__(self)` — L43–63
- `WindowsProcesses.describe(self, handle, pid)` — L65–74
- `WindowsProcesses.read(self, pid)` — L76–90
- `WindowsProcesses.find(self, path)` — L92–121
- `WindowsProcesses._in_job(self, handle, job)` — L123–127
- `WindowsProcesses._launch_member(self, job, expected)` — L129–146
- `WindowsProcesses.start(self, path)` — L148–185
- `WindowsProcesses.stop(self, expected, force, timeout)` — L187–236
- `same_process(actual, expected)` — L239–241
- `terminal_lifecycle(operation, path, payload, api=None)` — L244–266

### `src/linux_mt5/bridge/worker.py`

SHA256: `995f8567be1d322acca3285946cafd7a3794a0b085e07096fc03e1767f5fa6dd`

One isolated MT5 request. All data, including credentials, travels on stdin.

- `daily_functions()` — L15–19
- `check(ok)` — L22–24
- `ValidationError` — L27–28
- `validate(condition, code)` — L31–33
- `account(mt, c, *, probe=False)` — L36–48
- `empty(mt)` — L51–55
- `price_for_cash(mt, kind, p, entry, cash, sign, meta)` — L58–78
- `quote(mt, symbol, report, demo, offset_minutes=None)` — L81–115 — Use UTC by default, or validate an explicitly configured server clock.
- `bracket_values(mt, p, entry, kind, meta)` — L118–135
- `resolve_bracket(mt, p, entry, kind, meta)` — L138–153
- `prepare(mt, p, closing=None, *, report=None, demo=False)` — L156–254
- `position(mt, p)` — L257–277
- `status(mt, p, *, history_window=None)` — L280–336
- `inspect_demo(mt, c)` — L339–346
- `recover_acknowledged(mt, c, p, *, observe_only=False)` — L349–447 — Resolve an acknowledged entry from its exact deal, without submitting orders.
- `confirm_execution(mt, c, p, req, record, closing)` — L450–529
- `configuration_tick(mt, symbol)` — L532–540
- `configuration(mt, a, p, *, require_trade=False)` — L543–598
- `normalized_epoch(value, unit, source, offset=0)` — L601–609
- `manual_epoch_ms(value, offset)` — L612–615
- `manual_read(mt, c, op, p)` — L618–647 — No trading permissions required. Return no credentials, comments or unrelated deals.
- `time_guard_check(mt, symbol, guard, origin)` — L650–664
- `execute(mt, c, op, p)` — L667–972
- `process_identity(terminal, expected=None)` — L975–992
- `verify_live_process(expected)` — L995–1008 — Check only the previously verified PID; never enumerate on a warm request.
- `verify_attachment(mt, terminal, expected, *, warm=False)` — L1011–1020
- `run(mt, terminal, c, op, p)` — L1023–1072
- `process_control(operation, terminal, payload)` — L1075–1079
- `serve()` — L1082–1174

### `src/linux_mt5/cli.py`

SHA256: `df6554ae212ce05f9069babd1d2d8a7ac28826e08b8cad2afce3b2d1effa765a`

One CLI dispatching to eight units; unit-to-unit calls never invoke a shell.

- `Parser` — L23–25
- `Parser.error(self, message)` — L24–25
- `normalize(argv)` — L28–75 — Accept the originally discussed single-dash CLI as a compatibility adapter.
- `order_args(p)` — L78–88
- `parser()` — L91–300
- `intent_from(args, store)` — L303–314
- `strategy_dispatch(args, store, bridge=None)` — L317–328
- `phase_dispatch(args, store)` — L331–341
- `dispatch(args, store)` — L344–395
- `pair_v2_dispatch(args, store, bridge=None)` — L398–439
- `broker_dispatch(args, bridge)` — L442–616
- `signal_only(args, options)` — L619–646
- `main(argv=None)` — L649–770

### `src/linux_mt5/contracts.py`

SHA256: `feb8ac3bec257d0a93ac76d77f30312a5ffa19c94a3117af49d2daad3a9e2e3a`

Versioned domain contracts. No broker or shell dependencies.

- `TradeError` — L10–13
- `TradeError.__init__(self, code, message)` — L11–13
- `require(condition, code, message)` — L16–18
- `identifier(value)` — L21–24
- `positive(value, name)` — L27–33
- `OrderIntent` — L37–67
- `OrderIntent.validate(self, now=None)` — L49–61
- `OrderIntent.payload(self)` — L63–67

### `src/linux_mt5/dashboard/__init__.py`

SHA256: `8936219a4c701efd9db8d1a8d6a3634be8a6a386abaa842b43117ea4ff8f9c8c`

Optional local read-only presentation of existing management services.


### `src/linux_mt5/dashboard/__main__.py`

SHA256: `7977b839cf1cf42c310e439eb41ef7c9b8bb0f9a39619d8ad15fa9bd8aadad86`

Dashboard transport for loopback and the owner-authenticated Shared Login socket.

- `LocalServer` — L27–94
- `LocalServer.__init__(self, port, readers=None, writer=None, *, listener=None, owner=None, shared_origin=None, account_delegates=())` — L28–65
- `LocalServer.read(self, path)` — L67–89
- `LocalServer.get_request(self)` — L91–94
- `Handler` — L97–275
- `Handler.log_message(self, *args)` — L98–99
- `Handler.reply(self, status, content_type, body)` — L101–112
- `Handler.allowed_origin(self, post=False)` — L114–131
- `Handler.authenticated(self)` — L133–138
- `Handler.actor_is_owner(self)` — L140–145
- `Handler.actor_is_account_delegate(self)` — L147–152
- `Handler.actor_can_manage_accounts(self)` — L154–155
- `Handler.delegated_broker_request(request)` — L158–172
- `Handler.delegated_catalogue(data)` — L175–184
- `Handler.do_GET(self)` — L186–229
- `Handler.do_POST(self)` — L231–270
- `Handler.do_PUT(self)` — L272–273
- `main()` — L278–310

### `src/linux_mt5/dashboard/api.py`

SHA256: `376976cf7ebf18e702fc16160ca738e52ff297ed412dbda103a743ca69040031`

Explicit display projections: no credential, identity or execution payloads.

- `fields(value, keys)` — L12–19
- `status()` — L22–44
- `section(read, key, keys)` — L47–51
- `catalogue()` — L54–63
- `risk()` — L66–69 — Only existing configured policy; never evaluate or authorize an entry.
- `account_control(request=None)` — L72–97 — Fixed private socket; no command string, credential or trading payload.
- `account_configuration()` — L100–116
- `account_change(request)` — L122–159
- `exposure()` — L162–190 — On-demand host inventory, independently verified per role and operation.
- `chart()` — L192–211 — Closed candles via the managed observers, independent of entry freshness.

### `src/linux_mt5/dashboard/practice.py`

SHA256: `3f130259567ab96b484345e3c15dff0eaca90afedfa3c02c0d185fef99adfb34`

Reproducible, synthetic M1 practice. Only pure signal evaluation, no dispatch.

- `replay(seed)` — L8–40

### `src/linux_mt5/dashboard/view.py`

SHA256: `f2d0a381cf62bd0642efb5716ab0d329c23d44eb9a060d72f21d4704afdc21e6`

Packaged V39 presentation assets; no executable prototype or broker calls.


### `src/linux_mt5/management/__init__.py`

SHA256: `fa3a64c66b2f261621f598ae9ed9e7197f95f0cb8a27e0c6d55b64bd415f58ee`

Shared management API. No dependency from the trading execution path.


### `src/linux_mt5/management/accounts.py`

SHA256: `181446702cba87169ab8d7994b338a80e304c1c8b8e716b6e973ab4b80962d83`

Read-only warm observer transport and fixed privileged account helper.

- `rpc(role, action)` — L22–43
- `admin(*args, interactive=False)` — L46–62 — Only call the installed root-owned adapter, never a user-controlled script.
- `observe(role, action='status', *, expected=None, transport=None)` — L65–96
- `resolve(ref)` — L99–109
- `account_read(ref, action)` — L112–119
- `list_accounts()` — L121–132
- `catalogue_request(request)` — L135–167 — Fixed root adapter, JSON on stdin only; never prompt or log secrets.
- `catalogue_observed(value)` — L169–207 — Project authenticated host snapshots into role-free route readiness.
- `broker_binding_preflight(value, profile, *, transport=None)` — L209–271 — Fixed, on-demand current exposure evidence for a prepared profile.

### `src/linux_mt5/management/broker_profile_run.py`

SHA256: `ab1cb262516763e7f8b4117a1bf4678bf1605db75f890211137b7949580d78f5`

Pinned broker session and durable Core publication outbox.

- `BrokerProfileRun` — L17–293
- `BrokerProfileRun.__init__(self, bridge, ticket, *, entry_authorized, exposures, local_store=None, feed=None, observer_only=False)` — L18–90
- `BrokerProfileRun._identity(self)` — L92–101
- `BrokerProfileRun._held(self)` — L103–110
- `BrokerProfileRun._idle_jobs(self, alias)` — L112–123
- `BrokerProfileRun._empty(self, observations, state)` — L125–149
- `BrokerProfileRun.step(self, lanes, *, allow_entry=True)` — L151–156
- `BrokerProfileRun.proof(self)` — L158–161 — Read committed broker settlement, with ownership held until publication.
- `BrokerProfileRun._proof(self)` — L163–193
- `BrokerProfileRun.publish(self, durable_publisher)` — L196–214 — Trusted private publisher must persist the exact proof idempotently.
- `BrokerProfileRun.session(self, *, cycles=0, stopping=lambda: False, action='resume', interval=1)` — L216–250 — Keep both lanes warm. Recovery and stop never admit a fresh pair.
- `BrokerProfileRun.resolve_failed(self)` — L252–262
- `BrokerProfileRun.snapshot(self, *, end=False)` — L264–293
- `publication(store, ticket, ack=None, *, local_store=None)` — L296–317
- `_publication(store, ticket, ack=None)` — L320–351 — Recover a committed result or consume the exact root acknowledgment once.

### `src/linux_mt5/management/errors.py`

SHA256: `3af96d3afe9002c9eed90874cf5c3c1b83a8ddd24a8c90ae435258d90d3c7f16`

Stable management error codes, independent of presentation.

- `ManagementError` — L5–8
- `ManagementError.__init__(self, code)` — L6–8
- `require(condition, code)` — L11–13

### `src/linux_mt5/management/models.py`

SHA256: `1a61e373c15c390562848aee010aff73cc424003b52b050219b981942ccf6365`

Model-bound offline replays/preview; no credentials, broker or order client.

- `configured(model)` — L16–17
- `scenario_for(model, value)` — L20–40 — Check explicit replay inputs against the immutable model configuration.
- `preview(model, mode, source, now=None)` — L43–68 — Synchronous preview; creates no replay ledger and no background run.
- `replay_prefix(model)` — L71–78
- `replay_result(model, state)` — L81–84
- `replay(home, model, action, run, source=None)` — L87–99 — Manual bounded replay session: start creates; step/run advance; stop cancels.
- `replays(home, model)` — L102–113
- `ensure_removable(home, model)` — L116–120

### `src/linux_mt5/management/monitoring.py`

SHA256: `6301c5d5cfdfda4165cfba90c7efc9c80841ea340677299228f80c2459f05d2f`

On-demand management telemetry and bounded ledger projections, never dispatch.

- `scalar(value)` — L16–19 — Project scalar fields only; reject nested or non-finite content.
- `project(value, keys)` — L22–23
- `ledger_history(folder, backend)` — L26–78 — Read recent durable pair records, not broker history or a live query.
- `history()` — L81–85 — Keep local and broker ledger records separate; do not attest broker time.
- `latency_summary(values)` — L88–94
- `section_report(section)` — L97–121
- `reports(profile=None)` — L124–133
- `cpu_sample()` — L136–140
- `memory_sample()` — L143–156
- `performance()` — L159–176 — A short on-demand host-wide sample; not per-process or trading latency.
- `service_group(units, user)` — L179–217 — One bounded systemd request per manager; never expose arbitrary fields.
- `services()` — L220–234 — Fixed inventory; no arbitrary unit names or lifecycle mutations.
- `clock()` — L237–238
- `events()` — L241–247 — Only existing redacted journal metadata; permission failure stays explicit.

### `src/linux_mt5/management/phase_progress.py`

SHA256: `0ddcd7116a26cf85ac84d72170a144779490713812470c856e45342bfce8fe00`

Private settlement verifier for the profile publisher (not a CLI/API route).

- `verified_receipt(store, config, context, fingerprint, binding, exposures, *, local=None, observer_only=False)` — L16–92 — Return canonical evidence only for a settled, broker or mixed phase.

### `src/linux_mt5/management/profile_run.py`

SHA256: `62f867ca934f35923a261659f7b6f01d23c109803a1cfd83247481640ed7ca1c`

Pinned Full Automatic run, reusing Chain and Coordinator.

- `ProfileRun` — L20–187
- `ProfileRun.__init__(self, store, ticket)` — L21–50
- `ProfileRun.proof(self)` — L52–97 — Re-read commits and independently validate the final local receipts.
- `ProfileRun.finish(self)` — L99–110 — End a paused, exposure-free executed run without a fabricated pass.
- `ProfileRun.resolve_failed(self)` — L112–157 — Explicitly end a fully resolved rejected local pair, never mark a pass.
- `ProfileRun.run(self, feed, *, cycles=0, interval=1, stopping=lambda: False, close=False)` — L159–187 — One persistent session. Pause blocks entries, never reconciliation.

### `src/linux_mt5/management/strategies.py`

SHA256: `8da21d6e0a67743561f058f310b94832f56f1ae381884959cd7bba6487d65f17`

Discovery and signal-only tests; no execution or account dependencies.

- `info(ref)` — L9–16
- `catalogue()` — L19–20
- `test(ref, path, now=None)` — L23–29

### `src/linux_mt5/management/system.py`

SHA256: `5e05dd80d13acc2b15b58870747a62aab0a75293ed88ea1a390993e364069fbb`

Bounded management queries; no Bridge, Store or order execution client.

- `user_bus_environment()` — L24–41 — Use only the current non-root user's canonical, private runtime bus.
- `systemctl(user, *args, timeout=10)` — L44–50
- `service_state(unit, user=True)` — L53–68
- `terminal_status(snapshots=None)` — L71–88
- `runtime_user()` — L91–95
- `terminal_lifecycle(action, role)` — L98–127 — Use existing credential-backed wrapper; operator quiesces writers first.
- `watchdog_status()` — L130–131
- `time_status()` — L134–143
- `time_diagnose()` — L146–178 — Report host synchronization claims separately from independent evidence.
- `status()` — L181–194
- `lifecycle(action, role)` — L197–203
- `doctor()` — L206–207
- `backup(destination)` — L210–211
- `restore(source, destination)` — L214–215
- `risk_status()` — L218–228
- `reports()` — L231–242
- `simulation(action, ref=None, source=None)` — L245–255
- `logs()` — L258–270

### `src/linux_mt5/management_cli.py`

SHA256: `dd15a6807148915161e9bbe98badabbf935833fdd186ffe5c1a4e64f8be3868a`

Unified CLI v2.1: presentation only; management services remain independent.

- `Parser` — L14–17
- `Parser.error(self, message)` — L15–17
- `command_parser()` — L20–113
- `normalize(argv)` — L116–129
- `dispatch(a)` — L132–206
- `render(data, json_mode)` — L209–227
- `render_status(data, json_mode, full=False)` — L230–245
- `main(argv=None)` — L248–289

### `src/linux_mt5/ops/__init__.py`

SHA256: `87804ad620f4fdb27a4f10bc5f620d50f19418f97378291e89a9cef3615c6282`

Deployment tools independent of broker execution.


### `src/linux_mt5/ops/admin.py`

SHA256: `2e4608f852e719525ac78670c9ac82bbe05dba61d82e92b1d0c014ffa288d0cf`

Administrative command router. Does not instantiate a trading client.

- `main()` — L13–63

### `src/linux_mt5/ops/coordinated.py`

SHA256: `c0deab35829d6148b20cffa6aa69cb54b5f6434bcf679c19bbf029fb8f3831e6`

Coordinated SHA-pinned maintenance; explicit, auditable steps and safe offline plans.

- `fingerprint(path)` — L42–44
- `rollback_code_compatible(prior, source, required)` — L47–52
- `verified_source(path, sha, production=False)` — L55–73
- `backup_database(src, dst)` — L76–88
- `safe_copy(src, dst)` — L91–97
- `render_isolated(source, destination, uid, group, home, display)` — L100–122 — Use actual account adapter renderer and user-unit templates, but never live paths.
- `Coordinator` — L125–983 — One maintenance stage per invocation; interrupted stages never auto-replay.
- `Coordinator.__init__(self, source, sha, root='/', evidence=None)` — L127–164
- `Coordinator.ensure_run_workspace(self)` — L166–179
- `Coordinator.ledgers(self)` — L181–182
- `Coordinator.plan(self)` — L184–201 — Read-only; reports unknown independent broker status as unknown.
- `Coordinator.user_exec(self, *args)` — L203–208 — Run as the runtime user with an explicit, independently addressable systemd bus.
- `Coordinator.user_systemctl(self, *args)` — L210–212 — Use the runtime user's own systemd bus, not root's sudo environment.
- `Coordinator.unit_status(*command, optional_timer=False)` — L215–235 — Inspect LoadState AND ActiveState; transport failures are never absence.
- `Coordinator.service_state(*command)` — L238–239
- `Coordinator.boot_id()` — L242–247 — Kernel boot identity; never substitute a host wall-clock timestamp.
- `Coordinator.seal_maintenance_evidence(self)` — L249–271 — Validate broker observation under the deployment lock, before quiescing.
- `Coordinator.check_maintenance_evidence(self)` — L273–293 — Require one boot and a sealed quiesce stage in the same journal.
- `Coordinator.systemd_enablement_target(item, base)` — L296–324 — Resolve only matching project unit/template links within the same unit folder.
- `Coordinator.profile_maintenance_lock(self)` — L327–343
- `Coordinator.profile_execution_idle(self)` — L345–353
- `Coordinator.backup_preflight(self)` — L355–415 — Read-only backup feasibility checks before any observers are stopped.
- `Coordinator.watchdog_state(self, role)` — L417–420
- `Coordinator.safety(self, *, fresh_rollback_window=False)` — L422–458
- `Coordinator.stage(self)` — L460–473
- `Coordinator.snapshot(self)` — L475–528 — Online SQLite copies after quiesce; protected configs and ciphertext copied.
- `Coordinator.command(self, *args)` — L530–534
- `Coordinator.health(self)` — L536–585 — Compare installed executables, account adapter and unit files against source.
- `Coordinator.advance(self, authorized=False)` — L587–652
- `Coordinator.supersede_staged(self, previous_source, previous_sha, authorized=False)` — L654–699 — Explicitly retire an untouched staging-only run for this reviewed successor.
- `Coordinator.rollback(self, authorized=False, *, fresh_window=False)` — L701–821 — Compatible prior release only; never revert ledgers, profiles or ciphertext.
- `Coordinator.archive_rolled_back(self, baseline_source, baseline_sha, *, authorized=False)` — L823–861 — Preserve the completed rollback before a second installation of this SHA.
- `Coordinator._verify_interrupted(self, step)` — L863–967 — Check evidence of a finished interrupted stage, never execute it again.
- `Coordinator.recovery(self, *, confirm_verified=False, authorized=False)` — L969–983
- `main(argv=None)` — L986–1021

### `src/linux_mt5/ops/deployment_journal.py`

SHA256: `a4de0cb9f68b3d6d6abcc54f27f79fee6e17ef56fa281c1ea545870b356cd4d7`

Durable, fsynced multi-step deployment journal; never describes upgrades as atomic.

- `write(path, document)` — L14–33
- `Journal` — L36–121
- `Journal.__init__(self, path, sha)` — L37–38
- `Journal.read(self)` — L40–57
- `Journal.lock(self)` — L60–69
- `Journal.next(self)` — L71–79
- `Journal.begin(self, step)` — L81–86
- `Journal.complete(self, step)` — L88–94
- `Journal.next_unchecked(value)` — L97–98
- `Journal.abandon_staged(self, successor_sha)` — L100–110 — Mark a verified staging-only run retired; caller holds deployment locks.
- `Journal.recovery(self)` — L112–121

### `src/linux_mt5/ops/deployment_policy.py`

SHA256: `666efa8eef21cc422a39fed0f8aaceb282549ad44972bb58fa311bf421626aba`

Pure fail-closed deployment compatibility and ledger inspection.

- `read_ledger(path)` — L14–75
- `validate_exposure(evidence, sha, now)` — L78–94 — Operator-supplied independent broker observations; not cryptographic proof.
- `legacy_receipt_inventory(db_path)` — L98–119 — Read-only legacy ownership report; missing boot/uid never implies ownership.
- `safe_migration(db_path)` — L122–152 — Persist only missing fail-closed desired states. Never edit lifecycle identity.

### `src/linux_mt5/ops/runtime.py`

SHA256: `abb33e59f34dc8ea0d8935f4f22fd56a2262f7c96b782ed63343714848931299`

Provision a dedicated Wine prefix with separate portable MT5 slots.

- `checked(path, expected)` — L16–21
- `slot_path(name)` — L24–25
- `copy_slots(source, prefix)` — L28–52
- `register(config)` — L55–69
- `provision(args, prefix, config)` — L72–104
- `health(prefix, config)` — L107–126

### `src/linux_mt5/ops/services.py`

SHA256: `4f5ddc57ac9d5d66b803a90f3b8b39d108497d826a6751a20b21a9a96c53ddd9`

User services, never auto-enable order submission.

- `control(action, module)` — L12–15
- `install_units(root, home)` — L18–32
- `display()` — L35–46

### `src/linux_mt5/ops/snapshot.py`

SHA256: `18e1dc3867b5a0534c49ff7b495875841bcadda3f787e5567467340790e74aa0`

Offline recovery bundles. Always restore to a fresh staging directory.

- `digest(path)` — L12–14
- `validate_db(path)` — L17–24
- `database_copy(source, target)` — L27–38
- `bundle(state, config, destination, restore=None)` — L41–86

### `src/linux_mt5/units/__init__.py`

SHA256: `b7283fc619e1f09bc24c80a6b664ba3bb51684d72d011d4f3ef428f0cb69c8fa`

Independently callable domain units sharing typed contracts.


### `src/linux_mt5/units/accounts.py`

SHA256: `d7a5f0623b12e6c3d4ba65b525ce01238aee5524360941cfa341cc5886245cd0`

Identity registry, assignment ownership and simulator account monitoring.

- `Accounts` — L5–76
- `Accounts.__init__(self, store)` — L6–7
- `Accounts.get(self, account)` — L9–12
- `Accounts.list(self)` — L14–15
- `Accounts.add(self, account, login, server)` — L17–26
- `Accounts.idle(self, account)` — L28–33
- `Accounts.remove(self, account)` — L35–43
- `Accounts.assign(self, account, terminal)` — L45–55
- `Accounts.unassign(self, account)` — L57–63
- `Accounts.algo(self, account, enabled)` — L65–70
- `Accounts.status(self, account)` — L72–76

### `src/linux_mt5/units/advisory.py`

SHA256: `bc2ca5e31f7ece0197c28ea4143581ce76e3133521e397e4b50f4cd2176c9f44`

Signal-only domain. No account, ledger, trade request or executor.

- `advise(bars, algorithm, manual, now)` — L7–28

### `src/linux_mt5/units/chain.py`

SHA256: `50aababf05429141ee8b2dea74698209cbb3eb6f48461b6656927c05fa11876b`

Broker-only chain. Commit the pending pair with its reservation and settle once.

- `Chain` — L15–175
- `Chain.__init__(self, bridge, spec, *, account_modes=False, execution=None, owner_run=None, entry_authorized=None)` — L16–49
- `Chain.state(self)` — L51–52
- `Chain.probes(self, lanes)` — L54–56
- `Chain.verify_probes(self, values)` — L58–63
- `Chain.news(self, now, lead)` — L65–66
- `Chain.step(self, lanes, execute=False, *, allow_entry=True)` — L68–175

### `src/linux_mt5/units/chain_ledger.py`

SHA256: `2b867645f420ca5d5353850610ac7d2fb1569160c0c4bfa3a130167628ea6019`

Durable chain accounting. No terminal connection or order submission.

- `ChainLedger` — L10–95
- `ChainLedger.__init__(self, store, spec, config, accounts, binding)` — L11–19
- `ChainLedger.state(self)` — L21–32
- `ChainLedger.settle(self, pair, probes)` — L34–74
- `ChainLedger.snapshot(self, state, probes)` — L76–79
- `ChainLedger.reserve(self, pair, state, request)` — L81–95 — Called inside the pair reservation transaction.

### `src/linux_mt5/units/chain_policy.py`

SHA256: `9573d8a3bbe70f9772d566390a3b48263a83edd0d22a2d1406b4b86f2cd335e7`

Pure chain decisions. No transport, persistence or clock access.

- `equity_breach(config, state, equity)` — L7–12
- `news_blocked(spec, now, lead)` — L15–17
- `pair_orders(request, personal, account, bracket=None)` — L20–27

### `src/linux_mt5/units/coordinator.py`

SHA256: `ed6a64846853389d5f14de2e9c1b5e20ba590be2bcfb8b884947cfce29966b15`

Pair V2 lifecycle, parallel dispatch and compensation.

- `Coordinator` — L17–299 — Explicit independent legs; one coordinator per durable pair ID.
- `Coordinator.__init__(self, store, bridge=None, *, execution=None)` — L19–21
- `Coordinator.lock(self, key)` — L24–31
- `Coordinator.status(self, key)` — L33–36
- `Coordinator.journal(state)` — L39–46
- `Coordinator.save(self, state)` — L48–51
- `Coordinator.identity(self, account)` — L53–60
- `Coordinator.lanes(self)` — L63–76
- `Coordinator.parallel(lanes, operation, arguments)` — L79–81
- `Coordinator.collect(futures)` — L84–91
- `Coordinator.run(self, key, orders, *, dry_run=False, faults=('none', 'none'), lanes=None, on_reserve=None, routing=None, exit_policy=None, owner_run=None, entry_authorized=None)` — L93–211
- `Coordinator.inspect(self, state, orders, lanes)` — L213–263
- `Coordinator.reconcile(self, key, *, close=False, lanes=None)` — L265–284
- `Coordinator.drain(self, stop)` — L286–299 — One pass over V2 only. The persistent drain also covers busy pairs on later checks.

### `src/linux_mt5/units/data.py`

SHA256: `027cb800c66fe058e0391232eeaa103e688ad65fa577d6e795a9b081211a387d`

SQLite state and durable receipts for the simulator, with atomic transactions.

- `encode(value)` — L10–11
- `Store` — L22–110
- `Store.__init__(self, home)` — L23–63
- `Store.pending_chains(self)` — L65–69
- `Store.active_pairs(self)` — L71–75
- `Store.transaction(self)` — L78–82
- `Store._transaction(self)` — L85–92
- `Store.close(self)` — L94–95
- `Store.event(self, kind, payload)` — L97–98
- `Store.state(self, key, default=None)` — L100–102
- `Store.set_state(self, key, value)` — L104–106
- `Store.events(self, limit=100)` — L108–110
- `report_snapshot(home)` — L114–123 — Read the same WAL snapshot for runs and pairs without taking a writer lock.

### `src/linux_mt5/units/display_leg.py`

SHA256: `8e13f859b1ae62fdfdd2a45d8bff95196c3ba797b7a05f5bdd27f087a2f6e56e`

Pure account routing and non-executable follower presentation.

- `modes(config, accounts)` — L5–7
- `verify(config, accounts, routing)` — L10–11
- `suggestion(order, prop)` — L14–23

### `src/linux_mt5/units/emergency.py`

SHA256: `edc159a3f48f5c0232f22314718a434f9b9ce3c4c4857637f97a8971329adb38`

Backend-local persistent entry gate and explicit V2 liquidation intent.

- `status(store)` — L8–9
- `allow_entry(store)` — L12–13
- `change(store, action, reason, generation=None)` — L16–36 — Serialize with entry reservation. Never clear a newer stop or unresolved exposure.

### `src/linux_mt5/units/interface.py`

SHA256: `92ea41e61c6dd00bbee03ab58dd436b88d979f7186d50e5da0c68d39dc20523d`

JSON dashboard snapshot. Web rendering is deliberately a separate later adapter.

- `snapshot(store)` — L7–11

### `src/linux_mt5/units/lane.py`

SHA256: `0b33d56be9f9c997d54c4241c40abd7850964728a89715f16fa0323d86686048`

Thread-local simulator or MT5 execution adapter.

- `Lane` — L11–139 — Single-thread-owned database and persistent terminal worker.
- `Lane.__init__(self, store, bridge)` — L13–22
- `Lane.initialize(self)` — L24–36
- `Lane.call(self, operation, *args)` — L38–39
- `Lane.invoke(self, operation, *args)` — L41–47
- `Lane.read(self, account, operation, payload=None)` — L49–58
- `Lane.entry(self, order, pair_id, dry_run, fault, owner_run=None)` — L60–65
- `Lane.observe(self, order)` — L67–115
- `Lane.exit(self, order, ticket, request_id)` — L117–127
- `Lane.dispose(self)` — L129–133
- `Lane.close(self)` — L135–139

### `src/linux_mt5/units/latency.py`

SHA256: `4abe47e0a13b4ed1e9cbd760758cc8f3e6d66d3ad22f7a9bb87200d24c4faa37`

Per-call timing only. No account data, wall-clock subtraction or execution policy.

- `ms(start)` — L9–10
- `measure(sample, operation, *args)` — L13–21
- `risk(start)` — L24–27
- `worker_call(call, request, timeout)` — L30–46
- `summarize(lanes, indices, origin, prefix='')` — L49–67 — Compare only timestamps taken in the coordinator process.

### `src/linux_mt5/units/leg.py`

SHA256: `7b9f4634eb18dd58edfe47efbdc7636385a968f7a978691ac9c064a204565863`

One-account execution port. No peer observations or authority to select an exit.

- `LegController` — L5–32
- `LegController.__init__(self, lane, order, key, mode)` — L9–13
- `LegController._submit(self, operation, *args)` — L15–17
- `LegController.entry(self, preview, fault='none', *, owner_run=None)` — L19–23
- `LegController.observe(self)` — L25–26
- `LegController.exit(self, evidence)` — L28–32

### `src/linux_mt5/units/legacy_m1.py`

SHA256: `6d85a6b3b5c5f99bd3f6656327de393457eec220a2db8195da3962416dc2bc39`

Closed-M1 signal detector ported from the pinned Two Sides legacy ref.

- `FeedPending` — L9–10 — Retryable absence of a usable market snapshot.
- `FeedRejected` — L13–14 — Feed response that requires operator attention.
- `parse(raw)` — L17–33
- `is_spike(bar, bull)` — L36–40
- `build(rows, now, strategy='immediate')` — L43–79
- `signal(payload, now, strategy='immediate')` — L82–110
- `trading_session(timestamp)` — L118–125

### `src/linux_mt5/units/legacy_signals.py`

SHA256: `7478993d1340644e3d690f37234efd47107f60d8d291c510affd35461d970ffb`

Pure legacy M1 signal-to-request adapter; no data fetching or order I/O.

- `signal_id(algorithm, symbol, scope, stamp)` — L14–15
- `prop_side(algorithm, direction)` — L18–21
- `validate_source(request, *, now=None)` — L24–51
- `generate(spec, *, now=None)` — L54–100

### `src/linux_mt5/units/local_execution.py`

SHA256: `8843963dc715779cd708d003cb86e996aa23a841c71b1a799e6a367e710f5752`

Durable cash accounts on mt5-linux, distinct from broker jobs and paper P&L.

- `LocalExecution` — L22–236
- `LocalExecution.__init__(self, store, accounts, source, risk_percent, *, reservation_store=None, owner=None)` — L23–49
- `LocalExecution.identity(self, account)` — L51–53
- `LocalExecution.update_market(self, value)` — L55–78 — Only the runtime's authenticated feed adapter calls this port.
- `LocalExecution.quote(self)` — L80–84
- `LocalExecution.entry_guard(self)` — L86–93
- `LocalExecution.account(self, account)` — L95–100
- `LocalExecution.idle(self, account)` — L102–103
- `LocalExecution.order_record(self, request_id)` — L105–106
- `LocalExecution.mark(self, record)` — L108–116
- `LocalExecution.probe(self, account)` — L118–128
- `LocalExecution.validate_order(self, order)` — L130–147
- `LocalExecution.entry(self, order, pair_id, preview, fault)` — L149–182
- `LocalExecution.observe(self, order, force=False)` — L184–205
- `LocalExecution.exit(self, order, ticket, request_id)` — L207–211
- `LocalExecution.read(self, account, operation, payload=None)` — L213–223
- `LocalExecution.exposure(self, account)` — L225–230
- `LocalExecution.lanes(self)` — L233–236
- `LocalLane` — L239–253
- `LocalLane.__init__(self, execution)` — L240–242
- `LocalLane.call(self, operation, *args)` — L244–253

### `src/linux_mt5/units/manual_ledger.py`

SHA256: `3f8cfe9249bec35b0ffd1174758f24d143d6ffde5eec22cc0b4cb23c2f37358c`

Manual observations only. Never write pair, chain or execution records.

- `key(pair_id, role)` — L8–9
- `save(store, previous, record)` — L12–37

### `src/linux_mt5/units/manual_policy.py`

SHA256: `c0af5fdefec529af2751287fe24314ddb027c8439693b4a0a729e511e13be079`

Pure manual-trade matching and accounting. No access to trading or phase state.

- `number(value)` — L6–10
- `manual(row)` — L13–15
- `candidates(plan, positions, volume=None)` — L18–23
- `compare(plan, actual)` — L26–29
- `outcome(plan, original, positions, deals)` — L32–65 — Rebuild from the complete history every time. Never sum previous polls.

### `src/linux_mt5/units/market_simulation.py`

SHA256: `e8c7ed50bf15041dccd03527018b511a24d471968f1fa4f36301495548883f59`

Deterministic candle-driven three-phase simulation; no broker or order I/O.

- `_decimal(value, field, *, minimum=None)` — L15–21
- `_market(value)` — L24–38
- `initial(scenario)` — L41–50
- `_snapshot(phase)` — L53–56
- `_approve(state, event)` — L59–87
- `_fill_state(event, role)` — L90–133
- `_bars(value)` — L136–148
- `_format_decimal(value)` — L151–152
- `_ticks(distance, volume, market, rounding)` — L155–158
- `_leg(role, phase, quote, market, event, fill)` — L161–224
- `_record(state, phase, event)` — L227–332
- `advance(state, event)` — L335–362
- `report(state)` — L365–396
- `export_csv(state)` — L399–413

### `src/linux_mt5/units/mixed_execution.py`

SHA256: `ac1e37df6a1878e01ab54df779b5d2653240be06eb070ea3a38cc104f89d7470`

One durable internal cash lane and one authenticated broker lane, in role order.

- `MixedExecution` — L11–71
- `MixedExecution.__init__(self, bridge, local_store, ticket, aliases, feed, permitted)` — L12–26
- `MixedExecution.identity(self, account)` — L28–29
- `MixedExecution.entry_guard(self)` — L31–33
- `MixedExecution.idle(self, account)` — L35–41
- `MixedExecution.refresh(self, pending)` — L43–49
- `MixedExecution.lanes(self)` — L53–58
- `MixedExecution.claim(self)` — L60–71
- `release_cash(store, account, owner, ack)` — L74–85 — Retry after the Core ack commits but before the cash ledger commits.

### `src/linux_mt5/units/mt5.py`

SHA256: `4c390fa66f49ca90b7245dd7a505c31c9d5baeef533889d09901364a7d4bd629`

Terminal and position operations against the persistent simulator only.

- `MT5` — L11–125
- `MT5.__init__(self, store)` — L12–13
- `MT5.terminals(self)` — L15–16
- `MT5.terminal(self, action, terminal)` — L18–38
- `MT5.connected(self, account)` — L40–43
- `MT5.positions(self, account=None, history=False)` — L45–52
- `MT5.execute(self, intent, *, dry_run=False, fault='none', pair_id=None)` — L54–98
- `MT5.close_position(self, account, ticket, request_id)` — L100–117
- `MT5.reconcile(self, request_id)` — L119–125

### `src/linux_mt5/units/pair.py`

SHA256: `77196744cdda1ae3fce302784ae970c496e36ba4b7691d2657caaee75d5c3f74`

Recoverable non-atomic two-account coordinator for the simulator.

- `Pair` — L8–89
- `Pair.__init__(self, store)` — L9–10
- `Pair.status(self, request_id)` — L12–15
- `Pair.run(self, intent, personal, *, fault='none', dry_run=False)` — L17–67
- `Pair.reconcile(self, request_id)` — L69–72
- `Pair.close(self, request_id)` — L74–89

### `src/linux_mt5/units/pair_supervisor.py`

SHA256: `a7fbe653c25c3a0b5372871f39eae92bec26c0a7cbdc47817782114a76a5fccd`

Pure cross-leg decisions. No transport, database, clock or account controller.

- `Decision` — L7–11
- `notice(order, signal, now, closing=False)` — L14–18
- `decide(legs, routing, policy, age, *, closing=False, drain=False)` — L21–54 — Observe both reports, never authorize an exit from an unverified ticket.

### `src/linux_mt5/units/paper.py`

SHA256: `4a2687df74f9b5944b40f29793c0c74ad83360fb48157f6e75f01f580870067d`

Read-only Prop model using sampled executable quotes, never a broker receipt.

- `mark(lane, order, entry=None)` — L6–12
- `observe(lane, order, entry, old, force=False)` — L15–26

### `src/linux_mt5/units/personal.py`

SHA256: `4e7851c48a245f3329292bb4c11c1118e1606d0e91189c3c92ab4bb1cd77d89a`

Personal leg only. No Prop connection, phase storage or broker client.

- `validate_brackets(brackets, limit)` — L9–18 — The schedule is indexed by pair number, not by daily loss count.
- `chain_order(key, account, terms, *, symbol, side, expires_at, bracket=None)` — L21–27 — Build the Personal order before dispatch. No Prop receipt is needed.
- `PersonalController` — L30–33 — Manage a Personal bracket independently. Display mode has no execution lane.

### `src/linux_mt5/units/phase.py`

SHA256: `4c419347688b3b5f4faf6e194ddfe70ac688d5a2b2c99791af2cfb5f1262f9b7`

Persisted phase lifecycle with opt-in operator-observed closed-ledger policies.

- `Phase` — L11–122
- `Phase.__init__(self, store)` — L12–13
- `Phase.status(self, phase)` — L15–17
- `Phase.change(self, phase, action)` — L19–35
- `Phase.configure(self, phase, value)` — L37–53
- `Phase.preview(self, phase, equity)` — L55–64
- `Phase.record(self, phase, value)` — L66–95
- `Phase.next_day(self, phase, day)` — L97–107
- `Phase.archive(self, phase)` — L109–118
- `Phase.history(self, phase)` — L120–122

### `src/linux_mt5/units/phase_policy.py`

SHA256: `aad10c156c377a90087eb51137bd8b6073a6813a395a81be2ddda792a19c24f6`

Pure closed-ledger phase policy and broker-grid sizing; no order transport.

- `number(value, field)` — L13–17
- `cash(value)` — L20–21
- `day(value)` — L24–26
- `defaults(phase)` — L29–35
- `normalize(phase, value)` — L38–79
- `snapshot(config, value)` — L82–94
- `assess(config, observed)` — L97–111
- `quote(config, value)` — L114–157

### `src/linux_mt5/units/prop.py`

SHA256: `64b4f3c9fc3a32e669f3689da52133c681162faaf61f593e091f4d3a72beedff`

Prop order and quote-only Prop simulation. No peer or pair state.

- `PropController` — L7–23
- `PropController.__init__(self, lane, order, key, mode)` — L11–13
- `PropController.paper_entry(self)` — L15–19
- `PropController.paper_status(self, entry, previous, closing)` — L21–23

### `src/linux_mt5/units/recovery.py`

SHA256: `dab48ab8c10026b99170a4b19b61afac046fd800ee9e22c962a39d6aa3a6e0df`

Persisted monotonic reconciliation schedule. Never infer a fill from elapsed time.

- `boot_id()` — L6–10
- `start(state)` — L16–17
- `elapsed(state)` — L20–26
- `record(state, began, statuses)` — L29–42 — Charge a check to its start window, not to the time a slow read returned.
- `delay(state, interval)` — L45–49

### `src/linux_mt5/units/reservations.py`

SHA256: `a4604995dacdc9670002f2ffd60dd53379250bf4a2fa3c338efc7dc19c590253`

Account ownership checks shared by broker entry and pair coordination.

- `check_reservation(store, account, pair_id, *, owner_run=None)` — L7–22

### `src/linux_mt5/units/resolution.py`

SHA256: `59eac41501ec39693eafa3c6e5f46639bf33d0ca4981602493099a948c161031`

Review a failed broker pair and explicitly end its run without fabricating a settlement.

- `proof(condition, code='RESOLUTION_EVIDENCE')` — L10–11
- `receipt(store, pair, index)` — L14–47 — Match the pair observation to both durable entry receipts.
- `verify_close(store, pair, index, request, alias, identity, result, expected)` — L50–68
- `review(chain, key, generation=None)` — L71–76
- `_review(chain, key, generation)` — L79–147 — Only status, probe and exposure reads. Never call execution or compensation.
- `profile_leg(store, pair, index, local)` — L150–202 — Match the failed leg to immutable intent and its own committed evidence.
- `archive_profile(chain, local, verify_empty)` — L205–257 — Explicit owner resolution. No new orders or successful phase credit.

### `src/linux_mt5/units/risk.py`

SHA256: `713999455abe0a845dd42105b2a3c46df411685fa64cea590cf4d3a9c97f7472`

Execution gate and personal guard; this is a deliberately bounded simulator policy.

- `guard_limits(loss_limit=None, profit_limit=None)` — L6–10
- `guard_decision(pnl, limits)` — L13–19
- `Risk` — L26–58
- `Risk.__init__(self, store)` — L27–28
- `Risk.evaluate(self, intent, account)` — L30–53
- `Risk.guard(self, account, pnl, loss_limit)` — L55–58
- `BrokerRisk` — L61–75 — Broker policy uses account currency and observed funds, never simulator fixtures.
- `BrokerRisk.budget(self, account, percent)` — L63–68
- `BrokerRisk.approve(self, report, budget)` — L70–75

### `src/linux_mt5/units/simulation.py`

SHA256: `c0a6ea903dc9a690450daef5e23f44b96eb8cce814fddeca9da110c2b40ac3a3`

Offline closed-pair scenario orchestration. Never opens a trading Store or Bridge.

- `dispatch(home, simulation_id, action, scenario=None)` — L8–43

### `src/linux_mt5/units/simulation_policy.py`

SHA256: `ac7b6876f2dae64e18bdfadd75fef0db9fad786321e38330c879b00d8556625e`

Deterministic replay of explicitly supplied closed-pair observations; no execution.

- `snapshot(phase)` — L8–10
- `initial(scenario)` — L13–23
- `advance(state, event)` — L26–122

### `src/linux_mt5/units/simulation_report.py`

SHA256: `cbc42c6e8097264a8087d39760431d6c9562af26a046a2f5c7cf8dec69cd5eed`

Read-only financial views of synthetic closed-pair replay.

- `report(state)` — L9–38
- `export_csv(state)` — L41–55

### `src/linux_mt5/units/simulation_store.py`

SHA256: `6878a8d84ae300204d6c054c1dbf7f618998fbc915c58022acf44b290eabba13`

Dedicated SQLite storage for synthetic replay, isolated from trading ledgers.

- `database(home, simulation_id, create=False, write=False)` — L12–41
- `encode(value)` — L44–45
- `create_run(home, simulation_id, scenario, state)` — L48–55
- `read_run(db)` — L58–61
- `save_run(db, state)` — L64–65

### `src/linux_mt5/units/strategy.py`

SHA256: `f048e28761742d46ff8bd6eef0e73e1d1f15b692b53f7154e4ca200b38f4d223`

Manual signal source for contract and pipeline testing, not an investment algorithm.

- `Strategy` — L5–9
- `Strategy.signal(self, side, symbol)` — L6–9

### `src/linux_mt5/units/strategy_engine.py`

SHA256: `98701dbb321668ac4935a2f7da1dcc7252d24a7d8008c76ed548895b5f2c73cd`

Versioned strategy plans and durable dispatch through existing execution units.

- `strict_json(text)` — L17–38
- `read_request(path)` — L41–48
- `strategy_key(name, version, signal_id)` — L51–54
- `StrategyPlan` — L58–75
- `StrategyPlan.payload(self)` — L68–75
- `manual_orders(request, request_id)` — L78–80
- `pair_orders(request, request_id)` — L83–90
- `order_from(value, request_id)` — L93–99
- `StrategyEngine` — L102–151
- `StrategyEngine.__init__(self)` — L103–106
- `StrategyEngine.register(self, name, version, mode, builder)` — L108–112
- `StrategyEngine.list(self)` — L114–116
- `StrategyEngine.evaluate(self, request, *, check_expiry=True, now=None)` — L118–151
- `StrategyRunner` — L154–274
- `StrategyRunner.__init__(self, store, *, bridge=None, engine=None)` — L155–160
- `StrategyRunner.row(self, name, version, signal_id)` — L162–165
- `StrategyRunner.status(self, name, version, signal_id)` — L167–168
- `StrategyRunner.identities(self, accounts)` — L170–177
- `StrategyRunner.run(self, request, *, dry_run=False, fault='none')` — L179–230
- `StrategyRunner.reconcile(self, name, version, signal_id)` — L232–274

### `src/linux_mt5/units/tracking.py`

SHA256: `012f28bf644d52547fe2ab5755aebecccfbbe7af7b35a057d496b9d01e108bc0`

Read-only chain reports, derived from the durable pair journal.

- `track(home, *, phase=None, run_id=None, number=None, pair_id=None, account=None, ticket=None, status=None, timeline=False, limit=100, offset=0)` — L9–86
- `render(report)` — L89–118 — Compact terminal view. Retain the full machine-readable contract by default.

### `tests/test_account_monitor.py`

SHA256: `34007c28aa7c807585428910a14dc7ec75732e0dbfcea31d76fe2a755cff536f`

- `Clock` — L18–26
- `Clock.__init__(self)` — L19–21
- `Clock.__call__(self)` — L22–23
- `Clock.sleep(self, seconds)` — L24–26
- `MonitorTests` — L29–459
- `MonitorTests.setUp(self)` — L30–64
- `MonitorTests.seed_terminal(self, name, path)` — L66–76
- `MonitorTests.tearDown(self)` — L78–81
- `MonitorTests.monitor(self, **kwargs)` — L83–87
- `MonitorTests.edit(self, callback)` — L89–94
- `MonitorTests.test_snapshot_contains_metrics_permissions_and_no_credentials(self)` — L96–106
- `MonitorTests.test_cache_survives_restart_and_last_does_not_connect(self)` — L108–120
- `MonitorTests.test_failure_retains_last_success_data_and_marks_it_stale(self)` — L122–135
- `MonitorTests.test_exponential_backoff_caps_and_recovery_resets_failures(self)` — L137–148
- `MonitorTests.test_backoff_does_not_query_before_due(self)` — L150–156
- `MonitorTests.test_idle_workers_are_reused_but_configuration_locks_are_released(self)` — L158–169
- `MonitorTests.test_identity_change_invalidates_cached_balance_and_schedule(self)` — L171–179
- `MonitorTests.test_credential_reference_change_invalidates_verification_cache(self)` — L181–188
- `MonitorTests.test_removed_account_is_not_resurrected_by_cached_observations(self)` — L190–197
- `MonitorTests.test_unassigned_account_is_not_verified(self)` — L199–205
- `MonitorTests.test_runtime_changes_close_worker_and_invalidate_cache(self)` — L207–216
- `MonitorTests.test_all_account_types_and_disabled_trading_are_reported(self)` — L218–227
- `MonitorTests.test_wrong_identity_or_nonfinite_metric_is_not_success(self)` — L229–239
- `MonitorTests.test_finite_stream_has_exact_cycle_count_and_cleans_up(self)` — L241–248
- `MonitorTests.test_interrupt_stops_stream_and_restores_signal_handler(self)` — L250–258
- `MonitorTests.test_sigterm_uses_cleanup_and_exit_143(self)` — L260–266
- `MonitorTests.test_global_configuration_error_is_streamed_with_backoff(self)` — L268–277
- `MonitorTests.test_cli_watch_emits_json_lines_and_last_uses_cache(self)` — L279–295
- `MonitorTests.test_invalid_cli_monitor_options_return_json_errors(self)` — L297–304
- `MonitorTests.test_simulator_watch_has_explicit_simulated_data(self)` — L306–323
- `MonitorTests.test_explicit_terminal_stop_is_respected_without_automatic_relaunch(self)` — L325–349
- `MonitorTests.test_each_account_has_independent_retry_schedule(self)` — L351–373
- `MonitorTests.test_stop_completed_between_scheduling_and_probe_is_not_undone(self)` — L375–394
- `MonitorTests.test_batch_freshness_is_recomputed_after_slow_account_checks(self)` — L396–415
- `MonitorTests.test_clock_rollback_never_marks_old_data_fresh(self)` — L417–423
- `MonitorTests.test_explicit_start_of_existing_unmanaged_process_blocks_monitoring(self)` — L425–440
- `MonitorTests.test_cached_last_reflects_explicit_stop_even_before_next_monitor_cycle(self)` — L442–459

### `tests/test_account_preview.py`

SHA256: `d78f7d84b4489115c13f5e12a1ca4f68cfcfba2825ba20da85ede1e7c1130bac`

- `PreviewTests` — L18–97
- `PreviewTests.test_account_policy_persists_blocks_both_mutations(self)` — L22–42
- `PreviewTests.test_one_protected_account_previews_both_without_reserving(self)` — L44–56
- `PreviewTests.test_saved_snapshot_and_ticket_comparison(self)` — L58–85
- `PreviewTests.test_cli_reopen(self)` — L87–97

### `tests/test_advisory.py`

SHA256: `e1b98bac408b98e5a03bce6f7f7a2cd00afc6978d5fda485e83b8b08d71a1287`

- `AdvisoryTests` — L13–45
- `AdvisoryTests.test_manual_side_and_expiry(self)` — L14–21
- `AdvisoryTests.test_file_never_creates_store_or_accepts_execute(self)` — L23–31
- `AdvisoryTests.test_live_uses_only_read_operation(self)` — L33–45

### `tests/test_bridge.py`

SHA256: `4d8fbd885ac0a105046c9ed38fe39fb30f30223ddeaa18db4aa293cb77f28cf8`

- `FakeWorker` — L19–34
- `FakeWorker.__init__(self, command)` — L24–25
- `FakeWorker.call(self, request, timeout=25)` — L27–31
- `FakeWorker.close(self)` — L33–34
- `BridgeTests` — L37–177
- `BridgeTests.setUp(self)` — L38–54
- `BridgeTests.tearDown(self)` — L56–58
- `BridgeTests.bridge(self)` — L60–61
- `BridgeTests.test_persistent_request_replay_and_credentials_not_in_database(self)` — L63–77
- `BridgeTests.test_timeout_remains_unknown_after_restart_without_resend(self)` — L79–91
- `BridgeTests.test_reservation_survives_interrupted_operation(self)` — L93–107
- `BridgeTests.test_terminal_lock_excludes_another_process_client(self)` — L109–118
- `BridgeTests.test_cli_status_routes_through_configured_bridge(self)` — L120–130
- `BridgeTests.test_all_account_types_pass_identity_checks_in_worker_serve(self)` — L132–145
- `BridgeTests.test_identity_mismatch_and_permissions_remain_enforced(self)` — L147–157
- `BridgeTests.test_real_transport_reuses_process_and_closes_after_timeout(self)` — L159–177

### `tests/test_broker_accounts.py`

SHA256: `b6b59d33cb040c310d087a4e50ef84ac3ce28f1e02a5319ca0d9c49ac53f0de6`

- `AccountTests` — L16–177
- `AccountTests.setUp(self)` — L17–21
- `AccountTests.tearDown(self)` — L23–25
- `AccountTests.assert_code(self, code, function)` — L27–30
- `AccountTests.add(self, alias='SECOND', login='456', terminal=None)` — L32–33
- `AccountTests.test_registration_persists_without_storing_password(self)` — L35–45
- `AccountTests.test_terminal_registry_and_assignment_survive_reload(self)` — L47–57
- `AccountTests.test_existing_unregistered_terminal_appears_in_inventory(self)` — L59–60
- `AccountTests.test_duplicate_identity_and_normalized_terminal_are_rejected_atomically(self)` — L62–69
- `AccountTests.test_open_positions_and_pending_orders_prevent_assignment_or_removal(self)` — L71–78
- `AccountTests.test_unavailable_exposure_prevents_changes(self)` — L80–83
- `AccountTests.test_unresolved_domain_or_transport_request_blocks_reassignment(self)` — L85–92
- `AccountTests.test_edit_credentials_reference_does_not_change_identity_or_send_request(self)` — L94–98
- `AccountTests.test_identity_edit_requires_idle_and_is_persistent(self)` — L100–104
- `AccountTests.test_status_uses_verified_identity_and_observed_balance(self)` — L106–113
- `AccountTests.test_an_active_bridge_prevents_config_mutation(self)` — L115–121
- `AccountTests.test_atomic_write_failure_keeps_original_config(self)` — L123–130
- `AccountTests.test_unassigned_accounts_do_not_require_credentials_for_removal(self)` — L132–136
- `AccountTests.test_unassigned_account_cannot_execute_bridge_request(self)` — L138–140
- `AccountTests.test_config_initialization_is_exclusive_and_complete(self)` — L142–146
- `AccountTests.test_cli_setup_account_and_assignment_in_separate_invocations(self)` — L148–162
- `AccountTests.test_bridge_cannot_open_during_exclusive_metadata_edit(self)` — L164–166
- `AccountTests.test_failed_initial_write_does_not_publish_partial_file(self)` — L168–173
- `AccountTests.test_repeated_assignment_is_idempotent_without_network_check(self)` — L175–177

### `tests/test_broker_executor.py`

SHA256: `9e7fcc96bccf52de1262b5826c68e1554fb29a559606bab9f8d917cc2b803ab3`

- `ExecutionTests` — L14–185
- `ExecutionTests.setUp(self)` — L15–48
- `ExecutionTests.tearDown(self)` — L50–52
- `ExecutionTests.test_broker_entry_uses_actual_account_funds_and_arbitrary_symbol(self)` — L54–61
- `ExecutionTests.test_replay_does_not_send_or_probe_again_even_after_expiry(self)` — L63–68
- `ExecutionTests.test_price_and_distance_are_preserved_for_worker(self)` — L70–76
- `ExecutionTests.test_risk_rejection_prevents_send(self)` — L78–83
- `ExecutionTests.test_failed_send_cannot_retry_with_same_or_different_id(self)` — L85–93
- `ExecutionTests.test_close_only_managed_ticket_and_idempotent(self)` — L95–104
- `ExecutionTests.test_direct_executor_rejects_missing_policy(self)` — L106–110
- `ExecutionTests.test_policy_is_in_account_currency_and_requires_positive_equity(self)` — L112–115
- `ExecutionTests.test_worker_brackets_use_broker_profit_calculation(self)` — L117–134
- `ExecutionTests.test_reservation_exists_before_external_open(self)` — L136–147
- `ExecutionTests.test_cli_executes_entry_and_close_through_native_backend(self)` — L149–165
- `ExecutionTests.test_reconcile_recovers_committed_transport_receipt_after_domain_crash(self)` — L167–176
- `ExecutionTests.test_reassigned_identity_cannot_close_previous_accounts_position(self)` — L178–185

### `tests/test_chain.py`

SHA256: `1180812e31e645c96e6604d8b89013d16a8dae081c1350f1f3b15427eeffb5df`

- `ChainTests` — L16–561
- `ChainTests.setUp(self)` — L17–81
- `ChainTests.step(self)` — L83–84
- `ChainTests.mixed(self, local_side)` — L86–121
- `ChainTests.mixed_pass(self, side)` — L123–149
- `ChainTests.test_internal_prop_broker_personal(self)` — L151–152
- `ChainTests.test_broker_prop_internal_personal(self)` — L154–155
- `ChainTests.failed_mixed(self, fault)` — L157–194
- `ChainTests.test_mixed_account_cannot_be_taken_or_cleared_on_bad_ack(self)` — L196–211
- `ChainTests.test_mixed_local_rejection_closes_only_broker(self)` — L213–229
- `ChainTests.test_partial_fill_compensated_without_topup(self)` — L231–232
- `ChainTests.test_broker_rejection_compensates_internal(self)` — L234–235
- `ChainTests.test_mixed_timeout_does_not_infer_rejection(self)` — L237–250
- `ChainTests.broker_fixture(self)` — L252–268
- `ChainTests.test_broker_session_recover_outbox_and_replay(self)` — L270–296
- `ChainTests.test_broker_lost_ack_never_reenters_on_resume(self)` — L298–308
- `ChainTests.test_stop_does_not_enter_or_publish_a_pass(self)` — L310–316
- `ChainTests.test_pinned_broker_profile_ownership_and_settlement(self)` — L318–389
- `ChainTests.test_slippage_recovery_and_next_target(self)` — L391–409
- `ChainTests.test_unverified_status_never_paired(self)` — L411–415
- `ChainTests.test_freeze(self)` — L417–424
- `ChainTests.test_mismatch_blocks_settlement(self)` — L426–432
- `ChainTests.test_news_and_expired_calendar(self)` — L434–440
- `ChainTests.test_phase_two_and_three_targets(self)` — L442–450
- `ChainTests.test_calendar_close_both_legs(self)` — L452–456
- `ChainTests.test_changed_account_mapping_blocks_replay(self)` — L458–463
- `ChainTests.test_track_pair_number_legs_and_settlement(self)` — L465–484
- `ChainTests.switch(self, prop, personal)` — L486–491
- `ChainTests.test_broker_prop_display_personal(self)` — L493–511
- `ChainTests.test_paper_prop_broker_personal(self)` — L513–524
- `ChainTests.test_both_protected_no_mutation(self)` — L526–536
- `ChainTests.test_both_enabled(self)` — L538–541
- `ChainTests.test_mode_cannot_change_mid_chain(self)` — L543–548
- `ChainTests.test_paper_tracking_keeps_real_net_empty(self)` — L550–561

### `tests/test_coordinated_deployment.py`

SHA256: `cb62708f5c0776d658ac6291ecf5c95c593dd232b56eb5703b94f4f1fe3adce9`

Isolated A2-0011 RC9 migration and deployment regression; no broker orders.

- `CoordinatedDeploymentTests` — L18–820
- `CoordinatedDeploymentTests.setUp(self)` — L19–43
- `CoordinatedDeploymentTests.test_read_only_plan_and_independent_roles(self)` — L45–53
- `CoordinatedDeploymentTests.test_staged_upgrade_preserves_metadata_credentials_and_databases(self)` — L55–73
- `CoordinatedDeploymentTests.test_sequential_upgrade_preserves_previous_journal_manifest_and_backup(self)` — L75–109
- `CoordinatedDeploymentTests.test_incomplete_legacy_journal_blocks_new_SHA_without_mutation(self)` — L111–122
- `CoordinatedDeploymentTests.test_interrupted_step_is_not_replayed(self)` — L124–130
- `CoordinatedDeploymentTests.test_explicit_migration_never_adopts_legacy_pid(self)` — L132–148
- `CoordinatedDeploymentTests.test_unknown_receipt_blocks_plan_and_rollback(self)` — L150–157
- `CoordinatedDeploymentTests.test_evidence_ttl_and_two_roles(self)` — L159–169
- `CoordinatedDeploymentTests.test_interrupted_staging_requires_explicit_verified_recovery(self)` — L172–181
- `CoordinatedDeploymentTests.test_fresh_install_read_only_plan(self)` — L183–189
- `CoordinatedDeploymentTests.test_unknown_legacy_receipt_prevents_migration(self)` — L191–200
- `CoordinatedDeploymentTests.test_completed_compatible_rollback_keeps_receipts_and_secrets(self)` — L202–279
- `CoordinatedDeploymentTests.test_archive_preserves_rolled_back_run_for_same_sha_reinstall(self)` — L281–302
- `CoordinatedDeploymentTests.test_profile_execution_blocks_maintenance(self)` — L304–316
- `CoordinatedDeploymentTests.test_snapshot_preserves_enablement_links_and_skips_unrelated_symlinks(self)` — L318–334
- `CoordinatedDeploymentTests.test_systemd_template_instances_preserved_for_prop_personal_and_watchdogs(self)` — L336–361
- `CoordinatedDeploymentTests.test_template_link_rejects_mismatched_target_escape_and_chain(self)` — L363–386
- `CoordinatedDeploymentTests.test_live_quiesce_seal_rejects_stale_evidence_under_journal_lock(self)` — L388–408
- `CoordinatedDeploymentTests.test_maintenance_evidence_bound_to_boot_window_and_journal(self)` — L410–439
- `CoordinatedDeploymentTests.test_seal_rejects_invalid_exposure_and_preserves_journal(self)` — L441–451
- `CoordinatedDeploymentTests.test_snapshot_rejects_untrusted_app_enablement_link(self)` — L453–459
- `CoordinatedDeploymentTests.test_health_never_claims_local_success_without_installed_files(self)` — L461–465
- `CoordinatedDeploymentTests.test_health_checks_actual_source_and_detects_tampering(self)` — L467–502
- `CoordinatedDeploymentTests.test_units_fail_closed_when_user_systemd_bus_unavailable(self)` — L504–516
- `CoordinatedDeploymentTests.test_user_commands_bind_explicit_runtime_bus(self)` — L518–524
- `CoordinatedDeploymentTests.test_rollback_allows_reviewed_time_files_only_as_a_pair(self)` — L526–548
- `CoordinatedDeploymentTests.test_incompatible_rc9_rollback_is_blocked(self)` — L550–563
- `CoordinatedDeploymentTests.test_watchdog_not_found_requires_successful_systemd_query(self)` — L565–582
- `CoordinatedDeploymentTests.test_quiesce_skips_verified_absent_watchdog_but_stops_loaded_active(self)` — L584–604
- `CoordinatedDeploymentTests.test_bad_preflight_blocks_quiesce_before_journal_and_service_stop(self)` — L606–620
- `CoordinatedDeploymentTests.test_absolute_systemd_template_and_unit_targets_trusted_only_inside_unit_root(self)` — L622–645
- `CoordinatedDeploymentTests.test_absolute_systemd_target_outside_root_or_chained_is_rejected(self)` — L647–665
- `CoordinatedDeploymentTests.test_legacy_rc9_receipt_inventory_and_migration_never_adopt(self)` — L667–691
- `CoordinatedDeploymentTests.test_interrupted_migration_confirms_only_with_original_receipts(self)` — L693–719
- `CoordinatedDeploymentTests.test_rollback_requires_complete_verified_backup(self)` — L721–725
- `CoordinatedDeploymentTests.test_sequential_deployment_seals_run_evidence_recovers_and_preserves_legacy_bytes(self)` — L727–803
- `CoordinatedDeploymentTests.test_snapshot_preserves_shared_login_socket_enablement(self)` — L806–820

### `tests/test_coordinator.py`

SHA256: `8922a3b7ab033d3363b9dff769eb6c67d662cf8c5ed05e792e2913f4b50f1da1`

- `CoordinatorTests` — L9–66
- `CoordinatorTests.orders(self, key='new-pair')` — L13–16
- `CoordinatorTests.test_v2_independent_and_replay(self)` — L18–26
- `CoordinatorTests.test_v2_compensates_either_rejection(self)` — L28–34
- `CoordinatorTests.test_v2_unknown_reserved_then_compensated(self)` — L36–45
- `CoordinatorTests.test_v2_follower_close(self)` — L47–52
- `CoordinatorTests.test_v2_dry_run_no_reservation(self)` — L54–58
- `CoordinatorTests.test_v1_dry_run_does_not_change_opening(self)` — L60–66
- `BrokerCoordinatorTests` — L68–122
- `BrokerCoordinatorTests.test_parallel_fake_broker_and_follower_exit(self)` — L69–122

### `tests/test_crash_windows.py`

SHA256: `dd9e072cd286a436664405e56159ac3d4f10d864a1613f7133506c5db1e6ad34`

Hard process exits against temporary SQLite and an in-memory fake broker.

- `fixture(home)` — L18–22
- `crash(home, stage)` — L25–56
- `CrashWindows` — L59–96
- `CrashWindows.exercise(self, stage)` — L60–84
- `CrashWindows.test_committed_reservation(self)` — L86–87
- `CrashWindows.test_committed_transport_before_open_reply(self)` — L89–90
- `CrashWindows.test_both_entries_before_replies(self)` — L92–93
- `CrashWindows.test_committed_transport_before_close_reply(self)` — L95–96

### `tests/test_daily_risk.py`

SHA256: `7d55efc85edd71768480ccb18e0b261cd5a9e6ed3fd33efb5b9b19011dad8e5c`

- `observation(equity='10000', losses=0, flows='0', reference='10000', window=None)` — L19–21
- `DailyMathTests` — L24–66
- `DailyMathTests.test_exact_drawdown_and_count_limits(self)` — L25–29
- `DailyMathTests.test_funding_does_not_hide_loss_and_withdrawal_is_not_loss(self)` — L31–34
- `DailyMathTests.test_invalid_limits_and_zone(self)` — L36–41
- `DailyMathTests.test_loss_count_does_not_require_positive_percentage_reference(self)` — L43–46
- `DailyMathTests.test_utc_boundary_is_half_open_and_custom_reset(self)` — L48–52
- `DailyMathTests.test_dst_days_have_23_or_25_hours(self)` — L54–58
- `DailyMathTests.test_ambiguous_and_nonexistent_reset_hour(self)` — L60–66
- `HistoryTests` — L69–139
- `HistoryTests.setUp(self)` — L70–77
- `HistoryTests.history(self, *args, **kwargs)` — L78–79
- `HistoryTests.deal(self, ticket, pid=1, entry=1, profit=0, timestamp=150000, **kwargs)` — L80–83
- `HistoryTests.observe(self)` — L84–86
- `HistoryTests.closed(self, pid=1, profit=-10)` — L87–91
- `HistoryTests.test_overnight_closed_loss_counts_all_costs_once(self)` — L92–96
- `HistoryTests.test_deposits_reconstruct_start_balance(self)` — L97–102
- `HistoryTests.test_partial_close_still_open_is_not_counted(self)` — L103–106
- `HistoryTests.test_multiple_partial_exit_deals_count_one_losing_position(self)` — L107–113
- `HistoryTests.test_missing_entry_history_blocks(self)` — L114–117
- `HistoryTests.test_none_history_and_credit_and_unknown_deal_block(self)` — L118–124
- `HistoryTests.test_balance_change_during_snapshot_blocks(self)` — L125–129
- `HistoryTests.test_duplicate_deal_and_position_change_block(self)` — L130–136
- `HistoryTests.test_new_history_during_read_blocks_even_if_balance_is_unchanged(self)` — L137–139
- `GateTests` — L142–238
- `GateTests.setUp(self)` — L143–159
- `GateTests.tearDown(self)` — L160–161
- `GateTests.test_entry_checks_day_and_passes_gate_to_worker(self)` — L162–166
- `GateTests.test_losing_positions_block_direct_entry_without_send(self)` — L167–172
- `GateTests.test_latch_survives_new_gate_and_equity_recovery(self)` — L173–180
- `GateTests.test_dry_run_writes_no_reference_or_latch_or_receipt(self)` — L181–185
- `GateTests.test_missing_history_blocks_and_reference_drift_is_detected(self)` — L186–192
- `GateTests.test_sl_cannot_exceed_remaining_daily_budget(self)` — L193–199
- `GateTests.test_latch_survives_database_and_bridge_reopen(self)` — L200–210
- `GateTests.test_final_worker_rejection_is_known_no_send_and_latches(self)` — L211–218
- `GateTests.test_daily_limit_never_blocks_manual_close(self)` — L219–222
- `GateTests.test_known_daily_rejection_recovers_after_domain_crash(self)` — L223–229
- `GateTests.test_cli_set_show_clear_never_calls_broker(self)` — L230–238
- `FinalGateTests` — L241–314
- `FinalGateTests.test_injected_payload_has_standalone_daily_functions(self)` — L242–248
- `FinalGateTests.test_allowed_entry_reaches_order_send_after_refresh(self)` — L250–263
- `FinalGateTests.test_slow_history_cannot_submit_expired_entry(self)` — L265–278
- `FinalGateTests.test_worker_rechecks_remaining_sl_budget(self)` — L280–292
- `FinalGateTests.test_recheck_blocks_after_prepare_without_order_send(self)` — L294–304
- `FinalGateTests.test_history_failure_before_send_is_known_rejection(self)` — L305–314

### `tests/test_dashboard.py`

SHA256: `b804a41ddbd1fad97d4b1efc405db93ffd1b54856a94ba6baf0c3d2359e09304`

Read-only local HTTP and service-projection contracts.

- `ProjectionTests` — L18–79
- `ProjectionTests.test_exposure_is_scoped_and_unavailable_is_not_empty(self)` — L19–32
- `ProjectionTests.test_chart_keeps_off_session_candles_separate_by_role(self)` — L34–45
- `ProjectionTests.test_status_is_redacted_and_fail_closed(self)` — L47–62
- `ProjectionTests.test_risk_is_configuration_only(self)` — L64–69
- `ProjectionTests.test_catalogue_denial_and_redaction(self)` — L71–79
- `ViewTests` — L82–134
- `ViewTests.test_v39_shell_and_no_prototype_runtime(self)` — L83–106
- `ViewTests.test_candidate_assets_are_external_and_no_fixture_adapter(self)` — L108–123
- `ViewTests.test_js_behavior(self)` — L126–134
- `HTTPTests` — L137–213
- `HTTPTests.setUp(self)` — L138–153
- `HTTPTests.request(self, path, method='GET', headers=None, authenticated=True)` — L155–164
- `HTTPTests.test_loopback_token_origin_read_only_and_throttle(self)` — L166–180
- `HTTPTests.test_practice_replay_is_reproducible_and_read_only(self)` — L182–201
- `HTTPTests.test_assets_and_generic_error(self)` — L203–213
- `AccountHTTPTests` — L216–273
- `AccountHTTPTests.test_terminal_actions_require_confirmation_and_use_existing_guard(self)` — L217–226
- `AccountHTTPTests.test_mutation_auth_origin_and_no_order(self)` — L228–273
- `SharedLoginTests` — L276–354
- `SharedLoginTests.test_owner_only_on_unix_socket(self)` — L277–297
- `SharedLoginTests.test_shared_manager_requires_owner_origin_and_existing_action(self)` — L299–354

### `tests/test_dashboard_013.py`

SHA256: `8b996f5f2972cde4e4c57cd04aa783b60fcc8455810c2378cc419050a37e5c32`

013 account review: static route and boundary regression (no live orders).

- `Review013` — L7–35
- `Review013.test_exact_route_and_external_assets(self)` — L8–20
- `Review013.test_client_write_fence_and_freshness(self)` — L22–35

### `tests/test_dashboard_broker_delegate.py`

SHA256: `568de8e3034eeba612d306016e359e1c22aeed0e670e4e50ea45c34614ad14df`

- `BrokerDelegate` — L7–63
- `BrokerDelegate.test_isolated_actor_scope_and_no_trading(self)` — L8–63

### `tests/test_fresh_install.py`

SHA256: `7bbd7cedd98c2f4f8709546e6e6ebc457bba0e919c6b0e52fc01854f3dcb3d5e`

Fresh bootstrap contracts; real package, Wine and VPS execution is separate.

- `FreshInstallerTests` — L10–376
- `FreshInstallerTests.test_public_shell_entrypoints_parse(self)` — L11–13
- `FreshInstallerTests.test_boot_repair_is_limited_to_known_baseline_and_empty_inventory(self)` — L15–25
- `FreshInstallerTests.test_ref_pin_and_existing_deployment_gate(self)` — L27–34
- `FreshInstallerTests.test_repeat_install_guard(self)` — L36–46
- `FreshInstallerTests.test_checkpoint_exact_sha_and_private_mode(self)` — L48–73
- `FreshInstallerTests.test_fresh_account_checkpoint_resumes_without_reimport(self)` — L75–109
- `FreshInstallerTests.test_headless_installer_and_version_contract(self)` — L111–118
- `FreshInstallerTests.test_final_verification_retries_only_terminal_busy(self)` — L120–154
- `FreshInstallerTests.test_exposure_gate_requires_verified_observation(self)` — L156–166
- `FreshInstallerTests.test_registered_accounts_use_one_final_status_gate(self)` — L168–177
- `FreshInstallerTests.test_release_version_coherence(self)` — L179–193
- `FreshInstallerTests.test_prompts_finish_before_dependencies_and_private_runtime_output(self)` — L195–206
- `FreshInstallerTests.test_progress_and_public_output_are_logged_and_fail_closed(self)` — L208–236
- `FreshInstallerTests.test_verified_summary_displays_live_balance(self)` — L238–252
- `FreshInstallerTests.test_runtime_user_changes_directory_and_clears_root_environment(self)` — L254–274
- `FreshInstallerTests.test_isolated_wine9_setup_before_wine11_runtime(self)` — L276–293
- `FreshInstallerTests.test_extraction_shell_flow_requires_valid_files_not_just_vendor_exit(self)` — L295–344
- `FreshInstallerTests.test_real_pe_validator_rejects_truncated_or_non_pe_file(self)` — L346–364
- `FreshInstallerTests.test_boot_warmup_and_recovery_not_dependent_on_terminal(self)` — L366–376
- `InstalledDashboardTests` — L379–403
- `InstalledDashboardTests.test_isolated_install_update_rollback_and_uninstall(self)` — L380–403

### `tests/test_guard.py`

SHA256: `a68c98915e97a8e546211924846d67a5dd7d185d33d07a69f1617ad78d519e72`

- `GuardTests` — L21–298
- `GuardTests.setUp(self)` — L22–57
- `GuardTests.tearDown(self)` — L59–62
- `GuardTests.guard(self, **kwargs)` — L64–69
- `GuardTests.closes(self)` — L71–72
- `GuardTests.test_loss_and_profit_thresholds_include_swap_and_are_inclusive(self)` — L74–82
- `GuardTests.test_invalid_or_missing_limits_and_nonfinite_pnl_are_rejected(self)` — L84–92
- `GuardTests.test_fresh_observations_and_healthy_worker_reuse(self)` — L94–101
- `GuardTests.test_dry_run_never_creates_close_receipts_or_retires_entries(self)` — L103–113
- `GuardTests.test_confirmed_close_retires_entry_but_preserves_original_receipt(self)` — L115–123
- `GuardTests.test_broker_closed_position_retires_without_close_request(self)` — L125–129
- `GuardTests.test_existing_confirmed_close_receipt_retires_legacy_entry_index(self)` — L131–135
- `GuardTests.test_permissions_can_recover_without_poisoning_close_ledger(self)` — L137–144
- `GuardTests.test_wrong_ticket_does_not_close(self)` — L146–151
- `GuardTests.test_execution_lock_prevents_two_guards_from_closing_together(self)` — L153–160
- `GuardTests.test_configuration_lock_is_released_between_cycles(self)` — L162–172
- `GuardTests.test_interrupted_close_stays_unresolved_after_restart(self)` — L174–190
- `GuardTests.test_confirmed_transport_receipt_recovers_after_domain_crash(self)` — L192–212
- `GuardTests.test_unknown_close_is_not_repeated_after_guard_restart(self)` — L214–221
- `GuardTests.test_known_not_sent_threshold_skip_can_be_checked_again(self)` — L223–230
- `GuardTests.test_wrong_ticket_or_changed_assignment_never_closes(self)` — L232–242
- `GuardTests.test_stopped_terminal_is_not_initialized_and_no_trade_sent(self)` — L244–252
- `GuardTests.test_read_failure_retries_without_closing_from_previous_sample(self)` — L254–263
- `GuardTests.test_review_stops_loop_without_another_close(self)` — L265–270
- `GuardTests.test_json_lines_count_and_cleanup(self)` — L272–279
- `GuardTests.test_sigterm_cleanup_returns_143(self)` — L281–287
- `GuardTests.test_cli_routes_guard_and_preserves_legacy_evaluator(self)` — L289–298
- `WorkerGuardTests` — L301–330
- `WorkerGuardTests.test_threshold_is_rechecked_after_prepare_before_order_send(self)` — L302–309
- `WorkerGuardTests.test_worker_does_not_apply_entry_risk_to_close(self)` — L311–320
- `WorkerGuardTests.test_read_status_permitted_with_trading_disabled_but_close_is_not(self)` — L322–330

### `tests/test_host_accounts.py`

SHA256: `a641dcb6fc588a3cbb5989cfa5336e98dde04bde085528162aeea77f0eb0811c`

Run observer tests in isolation from the trading package.

- `AccountIntegration` — L9–14
- `AccountIntegration.test_adapter_suite(self)` — L10–14

### `tests/test_latency.py`

SHA256: `3ed505375b18cfa7d0bbe840156e53d712dd555647e0e3445370798994d1ffe8`

Hot-path invariants. No absolute timing thresholds on shared CI runners.

- `StorageTests` — L21–84
- `StorageTests.test_existing_database_backfill_and_rollback(self)` — L22–51
- `StorageTests.test_pending_index_migration_and_release(self)` — L53–72
- `StorageTests.test_failure_does_not_leak_context(self)` — L74–81
- `StorageTests.fail_timeout(self)` — L83–84
- `SimulatorTimingTests` — L87–129
- `SimulatorTimingTests.test_single_snapshot_observation(self)` — L92–110
- `SimulatorTimingTests.test_timings_persist_outside_replay_key(self)` — L112–129
- `BridgeTimingTests` — L132–204
- `BridgeTimingTests.test_locked_job_validation_before_broker_read(self)` — L137–155
- `BridgeTimingTests.test_parallel_market_read_and_worker_durations(self)` — L157–190
- `BridgeTimingTests.test_display_and_paper_have_no_execution_timings(self)` — L192–197
- `BridgeTimingTests.test_dry_run_measures_checks_without_creating_pair(self)` — L199–204
- `BenchmarkTests` — L207–243
- `BenchmarkTests.test_opt_in_profile_and_echo(self)` — L208–220
- `BenchmarkTests.test_summary_and_offline_aggregation(self)` — L222–243

### `tests/test_legacy_signals.py`

SHA256: `4675bb4680959e74c75d508ec92c518f40ba666695740df77f01950c585787bb`

- `load(name)` — L33–36
- `rows(algorithm='immediate', bull=True, now=NOW)` — L39–48
- `specification(algorithm='immediate', bull=True, now=NOW)` — L51–54
- `ParityTests` — L57–161
- `ParityTests.setUpClass(cls)` — L59–60
- `ParityTests.test_exact_fixtures_match_pinned_git_blobs(self)` — L62–66
- `ParityTests.test_detector_and_signal_match_for_bull_and_bear(self)` — L68–76
- `ParityTests.test_seeded_random_ohlc_batches_match_reference(self)` — L78–91
- `ParityTests.test_pending_and_malformed_batches_match_legacy_codes(self)` — L93–101
- `ParityTests.test_signal_freshness_is_half_open_one_minute(self)` — L103–107
- `ParityTests.test_session_matches_reference_across_dst_and_weekends(self)` — L109–117
- `ParityTests.legacy_order_sides(self, algorithm, bull)` — L119–153
- `ParityTests.test_prop_direction_matches_actual_legacy_broker_methods(self)` — L155–161
- `GeneratorTests` — L164–224
- `GeneratorTests.test_actionable_source_has_fixed_expiry_and_stable_id(self)` — L165–172
- `GeneratorTests.test_pair_plan_is_opposite_and_keeps_source(self)` — L174–178
- `GeneratorTests.test_unclosed_current_candle_does_not_change_fingerprint(self)` — L180–184
- `GeneratorTests.test_no_pattern_stale_snapshot_and_pre_arm_signal_do_not_enter(self)` — L186–191
- `GeneratorTests.test_closed_session_and_weekend_do_not_enter(self)` — L193–196
- `GeneratorTests.test_source_time_side_hash_and_identity_cannot_be_changed(self)` — L198–206
- `GeneratorTests.test_future_research_clock_cannot_authorize_current_dispatch(self)` — L208–212
- `GeneratorTests.test_unknown_symbol_and_order_fields_are_rejected(self)` — L214–218
- `GeneratorTests.test_generate_cli_is_independent_of_store_and_bridge(self)` — L220–224
- `GeneratedBrokerTests` — L227–292
- `GeneratedBrokerTests.setUp(self)` — L228–230
- `GeneratedBrokerTests.tearDown(self)` — L231–231
- `GeneratedBrokerTests.test_generated_entry_uses_broker_risk_and_replays_once(self)` — L233–243
- `GeneratedBrokerTests.test_generated_entry_cannot_bypass_daily_rules(self)` — L245–249
- `GeneratedBrokerTests.test_revised_closed_candle_conflicts_without_new_order(self)` — L251–259
- `GeneratedBrokerTests.test_future_generated_signal_is_rejected_before_receipt(self)` — L261–266
- `GeneratedBrokerTests.test_native_pair_is_not_silently_dispatched(self)` — L268–273
- `GeneratedBrokerTests.test_run_generated_cli_has_no_historical_clock_override(self)` — L275–283
- `GeneratedBrokerTests.test_waiting_run_generated_does_not_contact_broker(self)` — L285–292
- `SimulatorBoundaryTests` — L295–305
- `SimulatorBoundaryTests.setUp(self)` — L296–296
- `SimulatorBoundaryTests.tearDown(self)` — L297–297
- `SimulatorBoundaryTests.test_gold_signal_does_not_silently_change_simulator_symbol_model(self)` — L299–305

### `tests/test_live_bars.py`

SHA256: `31471716a03aa3aca663f189075424d6d8b78b282595d31302e01bccffbe942b`

- `LiveBarsTests` — L7–39
- `LiveBarsTests.test_closed_m1_read_only_and_validation(self)` — L8–26
- `LiveBarsTests.test_paper_quote_read_only_bid_ask(self)` — L28–39

### `tests/test_management_cli.py`

SHA256: `aec527daa5f04ef9c53400156cfffb04090091367e73b5f3dacfe7af54e387d4`

Offline v2.1 management interface and privilege/fail-closed contracts.

- `InterfaceTests` — L16–177
- `InterfaceTests.invoke(self, *args)` — L17–20
- `InterfaceTests.test_terminal_release_uses_guarded_stop(self)` — L22–27
- `InterfaceTests.test_profile_commands_share_catalogue_revision_and_no_execution(self)` — L29–40
- `InterfaceTests.test_profile_controls_pin_run_and_revision(self)` — L42–55
- `InterfaceTests.test_profile_readiness_uses_authenticated_observation_not_authorization(self)` — L57–78
- `InterfaceTests.test_broker_preflight_fresh_identity_empty_exposure(self)` — L80–108
- `InterfaceTests.test_strategy_catalogue_labels(self)` — L110–117
- `InterfaceTests.test_invalid_args_and_no_order(self)` — L119–126
- `InterfaceTests.test_ref_first_and_role(self)` — L128–132
- `InterfaceTests.test_account_data_requires_authenticated_fresh_status(self)` — L134–147
- `InterfaceTests.test_unknown_not_connected_or_synthetic_balance(self)` — L149–156
- `InterfaceTests.test_lifecycle_routes_only_observer(self)` — L158–163
- `InterfaceTests.test_no_read_mutation(self)` — L165–168
- `InterfaceTests.test_account_admin_fixed_argv(self)` — L170–177

### `tests/test_management_rc2.py`

SHA256: `0cdd17d9adb7c6f0190b840cb1633f12a08a47e5e6c65973e2b7a50e25acbc8c`

Management-only regression for bus discovery, evidence, and offline previews.

- `RC2Tests` — L20–176
- `RC2Tests.test_bus_only_current_uid(self)` — L21–29
- `RC2Tests.test_ownership_requires_fresh_positive_observer_and_unit(self)` — L31–39
- `RC2Tests.test_terminal_mutation_blocked_if_observer_active(self)` — L41–45
- `RC2Tests.test_terminal_start_uses_only_wrapper(self)` — L47–51
- `RC2Tests.test_preview_uses_real_signal_and_matches_model(self)` — L53–62
- `RC2Tests.test_simulation_matches_existing_engine_and_reports_detached(self)` — L64–81
- `RC2Tests.test_persisted_model_start_step_pause_resume_stop_and_reports(self)` — L83–105
- `RC2Tests.test_clock_sync_claim_is_not_attestation(self)` — L107–116
- `RC2Tests.test_clock_unsynchronized_host_report_is_not_attestation(self)` — L118–125
- `RC2Tests.test_clock_query_failure_and_incomplete_output(self)` — L127–138
- `RC2Tests.test_clock_query_timeout_and_unavailable(self)` — L140–146
- `RC2Tests.test_named_model_cli_uses_existing_simulator_and_never_admin_dispatch(self)` — L148–159
- `RC2Tests.test_terminal_requires_explicit_ack(self)` — L161–164
- `RC2Tests.test_compact_text_does_not_repeat_private_login(self)` — L166–176

### `tests/test_manual.py`

SHA256: `b87378c8c68e6ebcd75cd523026c643d16095774fdc2ca1934c8c16faefbe52a`

Read-only manual trade workflows with a fake terminal and real SQLite.

- `ManualTests` — L18–225
- `ManualTests.setUp(self)` — L22–55
- `ManualTests.observer(self, role='personal')` — L57–58
- `ManualTests.plan(self)` — L60–64
- `ManualTests.linked(self)` — L66–68
- `ManualTests.test_partial_ticket_change_restart_and_once(self)` — L70–102
- `ManualTests.test_discovery_filters_and_ambiguity(self)` — L104–117
- `ManualTests.test_duplicate_and_identity(self)` — L119–125
- `ManualTests.test_no_adoption_of_ea_or_mixed_position(self)` — L127–136
- `ManualTests.test_missing_or_inconsistent_history_never_closes(self)` — L138–145
- `ManualTests.test_protected_prop_separate(self)` — L147–155
- `ManualTests.test_unprotected_refused_and_expired_plan(self)` — L157–163
- `ManualTests.test_cli_separate_process_style(self)` — L165–183
- `ManualTests.test_worker_history_read_only(self)` — L185–194
- `ManualTests.test_position_cannot_be_bound_to_second_pair(self)` — L196–204
- `ManualTests.test_concurrent_observer_cannot_overwrite_closure(self)` — L206–214
- `ManualTests.test_read_only_quote_does_not_need_algo_permission(self)` — L216–225

### `tests/test_market_simulation.py`

SHA256: `90872dfc6fce97fefbac997e7fec43e0564c9911c83638082f078ba47896192b`

Price-driven three-phase simulation, execution faults and recovery regression.

- `config(phase=1)` — L15–21
- `approve(phase=1)` — L24–27
- `pair(pair_id='pair-1', **changes)` — L30–36
- `scenario(events)` — L39–40
- `PriceSimulationTests` — L43–186
- `PriceSimulationTests.run_scenario(self, events)` — L44–48
- `PriceSimulationTests.test_three_phase_price_replay_and_exports(self)` — L50–65
- `PriceSimulationTests.test_all_four_independent_dry_run_modes(self)` — L67–79
- `PriceSimulationTests.test_stop_first_and_adverse_slippage(self)` — L81–89
- `PriceSimulationTests.test_partial_fill_is_accounted_without_resubmission(self)` — L91–103
- `PriceSimulationTests.test_unknown_execution_recovers_only_from_receipt(self)` — L105–113
- `PriceSimulationTests.test_unknown_without_receipt_latches_review_and_never_replays(self)` — L115–123
- `PriceSimulationTests.test_asymmetric_rejection_latches_review(self)` — L125–131
- `PriceSimulationTests.test_both_rejected_do_not_change_balances_or_count(self)` — L133–140
- `PriceSimulationTests.test_step_restart_equivalence(self)` — L142–150
- `PriceSimulationTests.test_commission_swap_and_end_of_data_mark(self)` — L153–169
- `PriceSimulationTests.test_unknown_at_end_remains_review_not_exhausted(self)` — L171–176
- `PriceSimulationTests.test_requires_explicit_approval_and_valid_mode_matrix(self)` — L178–186

### `tests/test_module_boundaries.py`

SHA256: `c990ad40974e7e5673b24376b864012f070e313a8eb599365bc88290e1d82008`

Exercise the reporting and policy components independently of the trading runtime.

- `ModuleTests` — L13–79
- `ModuleTests.test_allowed_project_dependencies(self)` — L14–46
- `ModuleTests.test_ops_dependencies(self)` — L48–58
- `ModuleTests.test_tracking_read_only_with_concurrent_writer(self)` — L60–70
- `ModuleTests.test_limits_without_broker(self)` — L72–79
- `PreflightBoundary` — L82–89
- `PreflightBoundary.test_preflight_has_only_observation_calls(self)` — L83–89
- `WatchdogBoundary` — L92–97
- `WatchdogBoundary.test_no_trading_or_forced_stop(self)` — L93–97
- `TimePolicyBoundary` — L100–107
- `TimePolicyBoundary.test_pure_time_policy_has_no_io_dependencies(self)` — L101–107
- `DesiredPolicyBoundary` — L108–115
- `DesiredPolicyBoundary.test_policy_is_independent_of_process_and_storage(self)` — L109–115
- `ManagementBoundary` — L117–170
- `ManagementBoundary.test_no_management_imports_in_execution(self)` — L118–127
- `ManagementBoundary.test_private_broker_profile_port_boundary(self)` — L129–145
- `ManagementBoundary.test_model_replay_direct_dependencies_are_offline(self)` — L147–155
- `ManagementBoundary.test_catalogue_no_runtime_dispatch(self)` — L157–162
- `ManagementBoundary.test_profile_control_no_execution_dependency(self)` — L164–170

### `tests/test_monitoring.py`

SHA256: `e19497557cbbc395334f3b41033db7d0c8e6e2540fa0b9770cc55f8142815218`

Management-only telemetry, scoped ledger reports and staged recovery.

- `MonitoringTests` — L16–123
- `MonitoringTests.setUp(self)` — L17–18
- `MonitoringTests.test_scoped_history_and_reports_no_private_fields(self)` — L20–43
- `MonitoringTests.test_history_bound_missing_and_corrupt(self)` — L45–54
- `MonitoringTests.test_resource_sampling_and_missing(self)` — L56–65
- `MonitoringTests.test_services_fixed_inventory_and_cli(self)` — L67–81
- `MonitoringTests.test_local_ledger_backup_and_staging(self)` — L83–99
- `MonitoringTests.test_http_new_routes_read_only(self)` — L101–123

### `tests/test_ops.py`

SHA256: `1514a049e3c2d7332d47f44c14d15aca01c7efa4d2fc8fcd8b6c8a93a8302755`

- `DeploymentTests` — L14–115
- `DeploymentTests.setUp(self)` — L15–18
- `DeploymentTests.deploy(self, action='install', success=True)` — L20–23
- `DeploymentTests.test_install_upgrade_rollback_uninstall_keeps_state(self)` — L25–40
- `DeploymentTests.test_foreign_binary_protected(self)` — L42–47
- `DeploymentTests.test_snapshot_consistent_wal_restore_and_tamper(self)` — L49–71
- `DeploymentTests.test_clean_slots_no_login_copy_and_repeat(self)` — L73–86
- `DeploymentTests.test_units_do_not_enable_or_start(self)` — L88–96
- `DeploymentTests.test_provision_staged_inputs_and_order(self)` — L98–115

### `tests/test_pair_supervisor.py`

SHA256: `97966e4a9a8eaabbc8acaa11227b1b20648087689f00e3b6c0830ced4f330d1e`

Cross-leg policy, actual worker request construction and independent settlement.

- `PolicyTests` — L13–52
- `PolicyTests.test_symmetric_sl_tp_no_peer_order(self)` — L14–23
- `PolicyTests.test_uncertainty_never_authorizes_unknown_ticket(self)` — L25–31
- `PolicyTests.test_personal_native_request_and_position_protection(self)` — L33–52
- `IndependentChainTests` — L55–177
- `IndependentChainTests.configure(self)` — L59–71
- `IndependentChainTests.test_prop_stops_first_personal_stays_until_own_target(self)` — L73–94
- `IndependentChainTests.test_personal_stops_first_no_prop_close(self)` — L96–105
- `IndependentChainTests.test_invalid_or_over_budget_schedule(self)` — L107–115
- `IndependentChainTests.test_definitive_personal_rejection_immediate_prop_compensation(self)` — L117–147
- `IndependentChainTests.test_late_fill_after_compensation_is_closed_once(self)` — L149–177

### `tests/test_phase_policy.py`

SHA256: `422d9bccad967187105c9a116f811d46bf2e90b9b1bf87528d51dd79e6c4e039`

- `config(phase=1, profile='five-pairs', run_id='run-001')` — L23–27
- `snapshot(balance='6000', equity=None, personal='200', pnl=None, day_pnl='0', count=0, losses=0)` — L30–32
- `original_method(path, class_name, name, namespace)` — L35–40
- `CalculatorTests` — L43–153
- `CalculatorTests.test_default_first_loss_and_phase_targets(self)` — L44–51
- `CalculatorTests.test_after_loss_target_is_remaining_balance_gap(self)` — L53–57
- `CalculatorTests.test_custom_profit_target_preserves_legacy_positive_range(self)` — L59–63
- `CalculatorTests.test_resize_matches_original_account_phase_method(self)` — L65–83
- `CalculatorTests.test_tp_and_personal_guard_match_original_broker_intent(self)` — L85–98
- `CalculatorTests.test_profile_difference_is_explicit(self)` — L100–107
- `CalculatorTests.test_limits_and_personal_exhaustion_are_inclusive(self)` — L109–115
- `CalculatorTests.test_projected_daily_and_total_loss_blocks_before_actual_breach(self)` — L117–121
- `CalculatorTests.test_passed_payout_is_separated_from_cash(self)` — L123–128
- `CalculatorTests.test_invalid_funds_grids_counters_and_precision_are_rejected(self)` — L130–138
- `CalculatorTests.test_low_equity_never_increases_volume_or_uses_minimum_over_budget(self)` — L140–147
- `CalculatorTests.test_pure_cli_does_not_create_store_or_bridge(self)` — L149–153
- `LedgerTests` — L156–265
- `LedgerTests.setUp(self)` — L157–159
- `LedgerTests.tearDown(self)` — L160–160
- `LedgerTests.start(self, phase=1, **kwargs)` — L161–162
- `LedgerTests.record(self, event='pair-1', prop='-120', personal='15', phase=1, day='2026-12-23')` — L163–164
- `LedgerTests.test_configure_replay_and_preview_respect_lifecycle(self)` — L166–173
- `LedgerTests.test_record_replay_survives_restart_without_double_count(self)` — L175–181
- `LedgerTests.test_loss_then_dynamic_target_win_passes_each_phase(self)` — L183–192
- `LedgerTests.test_two_losses_wait_for_explicit_later_day(self)` — L194–201
- `LedgerTests.test_five_pairs_stop_and_single_pair_profile_differs(self)` — L203–208
- `LedgerTests.test_daily_drawdown_and_personal_exhaustion_end_run(self)` — L210–214
- `LedgerTests.test_positive_result_below_target_does_not_claim_pass(self)` — L216–218
- `LedgerTests.test_archive_preserves_history_and_forbids_reusing_run_id(self)` — L220–224
- `LedgerTests.test_configured_run_must_be_archived_before_another_is_active(self)` — L226–230
- `LedgerTests.test_no_trades_or_broker_state_are_written(self)` — L232–236
- `LedgerTests.test_composite_event_names_do_not_collide_across_runs(self)` — L238–242
- `LedgerTests.test_concurrent_record_replay_changes_balances_once(self)` — L244–255
- `LedgerTests.test_cli_independent_configure_record_preview_archive(self)` — L257–265
- `NativeMetadataTests` — L268–282
- `NativeMetadataTests.setUp(self)` — L269–269
- `NativeMetadataTests.tearDown(self)` — L270–270
- `NativeMetadataTests.test_native_phase_book_never_calls_worker_or_changes_simulator_book(self)` — L272–282

### `tests/test_phase_progress.py`

SHA256: `f759e24113d73ef9bf4946416c4cb93a35eeb6202eb61966be1ad032480621f3`

Private state-machine evidence adapter: no real broker or orders.

- `PhaseEvidence` — L13–83
- `PhaseEvidence.setUp(self)` — L14–39
- `PhaseEvidence.verify(self)` — L41–42
- `PhaseEvidence.test_closed_target_and_stable_settlement_id(self)` — L44–49
- `PhaseEvidence.test_reject_pending_wrong_routing_or_unsettled(self)` — L51–59
- `PhaseEvidence.test_reject_stale_open_identity_dry_run_and_balance_mismatch(self)` — L61–75
- `PhaseEvidence.test_policy_rechecked_not_status_only(self)` — L77–83

### `tests/test_platform.py`

SHA256: `cdcd388200513dd61d5710bda0a45290a6dc48dc4297287c2892411398ece65c`

- `PlatformTest` — L23–280
- `PlatformTest.setUp(self)` — L24–35
- `PlatformTest.tearDown(self)` — L37–39
- `PlatformTest.code(self, expected, fn)` — L41–44
- `PlatformTest.test_fill_routes_to_correct_account(self)` — L46–50
- `PlatformTest.test_replay_survives_restart(self)` — L52–59
- `PlatformTest.test_payload_change_is_conflict(self)` — L61–63
- `PlatformTest.test_expired_replay_returns_original_receipt(self)` — L65–68
- `PlatformTest.test_expired_new_request_blocked(self)` — L70–71
- `PlatformTest.test_dry_run_leaves_no_receipt_position_or_event(self)` — L73–78
- `PlatformTest.test_all_bracket_units(self)` — L80–89
- `PlatformTest.test_sell_bracket_correct_side(self)` — L91–94
- `PlatformTest.test_wrong_side_and_tick_grid(self)` — L96–98
- `PlatformTest.test_risk_cannot_be_bypassed_by_executor(self)` — L100–102
- `PlatformTest.test_bad_numeric_values(self)` — L104–106
- `PlatformTest.test_volume_grid(self)` — L108–109
- `PlatformTest.test_offline_and_algo(self)` — L111–115
- `PlatformTest.test_identity_and_assignment_exclusive(self)` — L117–120
- `PlatformTest.test_open_position_blocks_remapping_and_terminal_stop(self)` — L122–126
- `PlatformTest.test_reject_is_durable(self)` — L128–131
- `PlatformTest.test_unknown_does_not_resend(self)` — L133–142
- `PlatformTest.test_partial_fill_remains_visible_without_top_up(self)` — L144–149
- `PlatformTest.test_close_checks_account_and_works_with_algo_disabled(self)` — L151–158
- `PlatformTest.test_pair_opposite_order_and_close(self)` — L160–167
- `PlatformTest.test_pair_preflights_both_accounts(self)` — L169–172
- `PlatformTest.test_pair_second_leg_rejected_keeps_prop_and_locks_assignment(self)` — L174–181
- `PlatformTest.test_pair_unknown_does_not_become_completed_without_evidence(self)` — L183–187
- `PlatformTest.test_interrupted_pair_never_replays(self)` — L189–195
- `PlatformTest.test_interrupted_pair_close_retains_review_without_leg_evidence(self)` — L197–203
- `PlatformTest.test_pair_dry_run_and_conflicting_replay(self)` — L205–211
- `PlatformTest.test_cli_legacy_assignment_and_algo(self)` — L213–220
- `PlatformTest.test_phase_persistence_and_transitions(self)` — L222–229
- `PlatformTest.test_guard_and_dashboard_are_explicit_simulations(self)` — L231–234
- `PlatformTest.test_two_connections_deduplicate_concurrent_execution(self)` — L236–246
- `PlatformTest.test_cli_legacy_and_json_errors(self)` — L248–258
- `PlatformTest.test_cli_eight_units_run_in_separate_processes(self)` — L260–264
- `PlatformTest.test_cli_retry_without_explicit_expiry(self)` — L266–272
- `PlatformTest.test_cli_validation_errors_are_json(self)` — L274–280

### `tests/test_profile_run.py`

SHA256: `ae199ad7c3d3c6cf4c78a80a63b46e13d81b9fd49a8ed5b56780ca9b5f5b1502`

Real SQLite local execution using the existing Chain and fixture market ticks.

- `ProfileRunTests` — L15–145
- `ProfileRunTests.setUp(self)` — L16–34
- `ProfileRunTests.market(self, bid=2000, ask=2000.01, allowed=True)` — L36–45
- `ProfileRunTests.step(self, **kwargs)` — L47–50
- `ProfileRunTests.reopen(self)` — L52–55
- `ProfileRunTests.test_existing_chain_opposite_entry_independent_exit_restart_and_pass(self)` — L57–78
- `ProfileRunTests.test_clock_block_and_pause_no_entries(self)` — L80–88
- `ProfileRunTests.test_pause_drains_pending_pair_without_new_entry(self)` — L90–101
- `ProfileRunTests.test_changed_ticket_and_market_identity(self)` — L103–109
- `ProfileRunTests.test_local_partial_dispatch_no_resend(self)` — L111–133
- `ProfileRunTests.test_invalid_claim_and_balance_mismatch(self)` — L135–145

### `tests/test_rc9.py`

SHA256: `95d10857a73ca3e4b68a1fe4dd941ecd0ea3e45623fa07cfbdbe9629df02277c`

- `DemoTests` — L8–61
- `DemoTests.setUp(self)` — L9–27
- `DemoTests.inspect(self)` — L29–31
- `DemoTests.test_only_reads_and_redaction(self)` — L33–40
- `DemoTests.test_real_or_unknown_stops_at_probe(self)` — L42–47
- `DemoTests.test_bad_evidence(self)` — L49–56
- `DemoTests.test_duplicate(self)` — L58–61

### `tests/test_recovery.py`

SHA256: `f7d3cf904e8c9cebc118ca4796d0f68b28f2bfe457b4cebb3e7e894bd61ed7a8`

Offline faults, real SQLite commits, disjoint personal and prop lanes.

- `RecoveryTests` — L18–125
- `RecoveryTests.test_isolated_personal_port(self)` — L23–36
- `RecoveryTests.test_display_has_no_terminal_capability(self)` — L38–46
- `RecoveryTests.test_six_windows_restart_and_no_resend(self)` — L48–65
- `RecoveryTests.test_blocked_read_records_missed_checks(self)` — L67–74
- `RecoveryTests.test_stop_persists_and_drain_only_targets_v2(self)` — L76–99
- `RecoveryTests.test_crash_after_dispatch_before_pair_receipts(self)` — L101–107
- `RecoveryTests.test_crash_at_reservation_rolls_back(self)` — L109–113
- `RecoveryTests.test_partial_and_lost_response_both_directions(self)` — L115–125
- `ChainStopTests` — L128–156
- `ChainStopTests.test_personal_display_never_touched_on_drain(self)` — L133–143
- `ChainStopTests.test_settlement_interrupted_then_committed_once(self)` — L145–156
- `TransportTests` — L159–272
- `TransportTests.simulate(self, fault)` — L163–187
- `TransportTests.test_definitive_rejection(self)` — L189–193
- `TransportTests.test_worker_disconnect_no_retry(self)` — L195–211
- `TransportTests.test_partial_exact_deal_closes_only_filled_volume(self)` — L213–221
- `TransportTests.test_delay_requires_positive_evidence(self)` — L223–230
- `TransportTests.test_unrelated_protection_keeps_reservation(self)` — L232–238
- `TransportTests.test_mismatched_lower_receipt_ignored(self)` — L240–246
- `TransportTests.test_stop_between_preflight_and_transport(self)` — L248–257
- `TransportTests.test_lost_exit_resolved_by_position_history(self)` — L259–272

### `tests/test_resolution.py`

SHA256: `cce172347632a2e2ca2de8597aae21ae6bb62807a4f223bd4ddd6b5e887347db`

Accounting review over real SQLite and scripted broker responses.

- `ResolutionTests` — L11–110
- `ResolutionTests.prepare(self, reject=('2',))` — L15–36
- `ResolutionTests.halt(self)` — L38–39
- `ResolutionTests.test_preview_archive_and_replay(self)` — L41–60
- `ResolutionTests.test_both_rejected_have_no_profit(self)` — L62–64
- `ResolutionTests.test_reject_stale_generation_and_mismatches(self)` — L66–78
- `ResolutionTests.test_atomic_failure_and_missing_receipt(self)` — L80–88
- `ResolutionTests.test_active_pair_only_reports(self)` — L90–93
- `ResolutionTests.test_missing_exit_proof(self)` — L95–100
- `ResolutionTests.test_cli_preview(self)` — L102–110

### `tests/test_simulation.py`

SHA256: `c0ab443c05e171ca793008ca2c2e95c63931ef061d452c86dc49a129bc0d76cc`

Offline replay regression and restart equivalence without a broker.

- `SimulationTests` — L12–70
- `SimulationTests.test_loss_then_three_phase_pass(self)` — L13–28
- `SimulationTests.test_pause_resume_and_idempotent_create(self)` — L30–44
- `SimulationTests.test_freeze_and_new_accounts(self)` — L46–58
- `SimulationTests.test_daily_limit_and_new_day(self)` — L60–70

### `tests/test_split_recovery.py`

SHA256: `274d2decf86366c42f4e15354f35b7a6ff7f4ef40ed09fbb790084411d67bfd0`

Exact order evidence from fake MT5 history. Never open or close a position.

- `SplitTests` — L11–66
- `SplitTests.setUp(self)` — L12–26
- `SplitTests.observe(self)` — L28–29
- `SplitTests.test_exact_split_closed(self)` — L31–37
- `SplitTests.test_exact_split_live_window(self)` — L39–48
- `SplitTests.test_empty_history_and_missing_ack(self)` — L50–55
- `SplitTests.test_ambiguous_evidence_is_not_a_fill(self)` — L57–66

### `tests/test_staged_supersession.py`

SHA256: `24b00f9f068215013002ad0b64fb3383e6600f2053774dcd9a9e936f054e4e68`

Offline verified staging retirement and successor journal boundaries.

- `Supersession` — L14–74
- `Supersession.setUp(self)` — L15–24
- `Supersession.test_explicit_retirement_preserves_stage(self)` — L26–37
- `Supersession.test_refuse_without_authorization_or_with_artifacts(self)` — L39–48
- `Supersession.test_refuse_inflight_or_later_step(self)` — L50–56
- `Supersession.test_failed_stage_verification_does_not_retire(self)` — L58–62
- `Supersession.test_existing_successor_refused(self)` — L64–67
- `Supersession.test_malformed_abandonment_fails_closed(self)` — L69–74

### `tests/test_standard.py`

SHA256: `955e660939ecf94764a60790880af50436d2c7ca271bc581c78b9787e2407280`

Check project documentation and shell entry points in Git checkouts.

- `Standard` — L11–17
- `Standard.test_inventory(self)` — L12–14
- `Standard.test_shell_syntax(self)` — L16–17

### `tests/test_startup_coordination.py`

SHA256: `22354f731e77cfb252996a6f8c7f038f028ddfdbbe2e8e81841bc8135f037348`

Cross-process startup lock and managed readiness regression tests.

- `InventoryWorker` — L24–53
- `InventoryWorker.__init__(self, command)` — L25–26
- `InventoryWorker.call(self, request, timeout=25)` — L28–50
- `InventoryWorker.close(self)` — L52–53
- `child_wait(home, config, role, started, queue)` — L56–65
- `StartupTests` — L68–359
- `StartupTests.setUp(self)` — L69–78
- `StartupTests.test_monitor_first_cross_process_and_independent_peer(self)` — L80–96
- `StartupTests.test_missing_and_stale_records_block_attachment(self)` — L98–108
- `StartupTests.test_contention_and_no_body_retry(self)` — L110–126
- `StartupTests.test_configurable_backoff(self)` — L128–133
- `StartupTests.test_readiness_timeout_without_record(self)` — L135–147
- `StartupTests.test_uncontended_lock_cost_and_no_nested_flock(self)` — L149–169
- `StartupTests.test_terminal_first_and_missing_binary_peer(self)` — L171–180
- `StartupTests.test_invalid_boot_and_uid(self)` — L182–194
- `StartupTests.test_transport_contention_releases_executor(self)` — L196–207
- `StartupTests.test_adopt_refuses_missing_boot_without_overwriting_record(self)` — L209–217
- `StartupTests.test_duplicate_unmanaged_and_unknown_receipts(self)` — L219–243
- `StartupTests.test_manual_stop_persists_after_reopen(self)` — L245–258
- `StartupTests.test_independent_watchdog_recovery(self)` — L260–270
- `StartupTests.test_parallel_start_and_monitor_with_gate(self)` — L272–298
- `StartupTests.test_reconnect_and_watchdog_during_active_creation(self)` — L300–334
- `StartupTests.test_attachment_serializes_manual_stop_and_watchdog(self)` — L336–359
- `child_gate(home, config, role, action, gate, started, queue)` — L362–381
- `child_blocked_start(home, config, entered, release, queue)` — L384–400
- `child_hold(home, config, entered, release, queue)` — L403–412
- `WorkerStartupTests` — L415–484
- `WorkerStartupTests.setUp(self)` — L416–421
- `WorkerStartupTests.serve(self, count, identities=None)` — L423–429
- `WorkerStartupTests.test_warm_worker_avoids_full_inventory(self)` — L431–437
- `WorkerStartupTests.test_terminal_missing_before_initialize(self)` — L439–444
- `WorkerStartupTests.test_identity_change_during_initialize(self)` — L446–451
- `WorkerStartupTests.test_warm_pid_disappears_no_blind_reconnect(self)` — L453–459
- `WorkerStartupTests.test_worker_reconnects_only_after_new_verified_identity(self)` — L461–474
- `WorkerStartupTests.test_live_process_checks_pid_without_enumeration(self)` — L476–484
- `StopRaceTests` — L486–508
- `StopRaceTests.test_failed_termination_requires_signaled_original_handle(self)` — L487–508

### `tests/test_strategy_engine.py`

SHA256: `f48a84ea7d93dbe84da60d2b7b1f3cfe6d1ede73da38c8affb551f271f0d8206`

- `request(account='PROP', symbol='EURUSD', strategy='manual-entry', signal='signal-001')` — L22–28
- `PlanTests` — L31–99
- `PlanTests.test_manual_plan_is_typed_and_does_not_execute(self)` — L32–37
- `PlanTests.test_pair_plan_matches_opposite_existing_pair_contract(self)` — L39–44
- `PlanTests.test_hold_has_no_orders(self)` — L46–48
- `PlanTests.test_expired_signal_is_not_a_new_plan_but_can_be_parsed_for_receipt(self)` — L50–54
- `PlanTests.test_strict_schema_rejects_credential_and_unknown_fields(self)` — L56–61
- `PlanTests.test_invalid_signal_versions_and_order_values_are_rejected(self)` — L63–69
- `PlanTests.test_pair_rejects_same_account_and_price_brackets(self)` — L71–75
- `PlanTests.test_registry_supports_trusted_python_provider_and_rejects_replacement(self)` — L77–84
- `PlanTests.test_duplicate_keys_nonfinite_and_oversized_input_are_rejected(self)` — L86–90
- `PlanTests.test_cli_evaluate_and_list_work_without_store_or_broker(self)` — L92–99
- `SimulatorRunnerTests` — L102–222
- `SimulatorRunnerTests.setUp(self)` — L103–105
- `SimulatorRunnerTests.tearDown(self)` — L106–106
- `SimulatorRunnerTests.test_single_signal_routes_through_simulator_risk(self)` — L108–112
- `SimulatorRunnerTests.test_replay_survives_restart_and_elapsed_expiry(self)` — L114–122
- `SimulatorRunnerTests.test_signal_conflict_prevents_different_intent(self)` — L124–128
- `SimulatorRunnerTests.test_dry_run_writes_no_signal_receipt_request_or_event(self)` — L130–135
- `SimulatorRunnerTests.test_hold_never_invokes_execution(self)` — L137–141
- `SimulatorRunnerTests.test_unknown_signal_is_not_resent_and_reconcile_does_not_infer_fill(self)` — L143–149
- `SimulatorRunnerTests.test_simulator_pair_uses_existing_coordinator(self)` — L151–157
- `SimulatorRunnerTests.test_interruption_after_lower_fill_needs_explicit_reconcile(self)` — L159–167
- `SimulatorRunnerTests.test_interruption_before_lower_reservation_is_not_resent(self)` — L169–175
- `SimulatorRunnerTests.test_reconcile_cannot_adopt_another_simulator_intent_with_same_id(self)` — L177–182
- `SimulatorRunnerTests.test_new_expired_input_never_reserves(self)` — L184–187
- `SimulatorRunnerTests.test_cli_file_and_status_paths(self)` — L189–194
- `SimulatorRunnerTests.test_strategy_builder_is_called_once_per_new_dispatch(self)` — L196–204
- `SimulatorRunnerTests.test_concurrent_cli_processes_submit_one_order(self)` — L206–216
- `SimulatorRunnerTests.test_cli_malformed_input_is_a_json_error(self)` — L218–222
- `BrokerRunnerTests` — L225–302
- `BrokerRunnerTests.setUp(self)` — L226–229
- `BrokerRunnerTests.tearDown(self)` — L230–230
- `BrokerRunnerTests.test_native_entry_uses_existing_broker_executor_and_receipts(self)` — L232–236
- `BrokerRunnerTests.test_broker_risk_rejection_prevents_strategy_send(self)` — L238–241
- `BrokerRunnerTests.test_daily_rule_is_not_bypassed_by_strategy(self)` — L243–248
- `BrokerRunnerTests.test_native_pair_rejected_before_broker_or_signal_reservation(self)` — L250–255
- `BrokerRunnerTests.test_broker_timeout_and_restart_do_not_resend(self)` — L257–262
- `BrokerRunnerTests.test_identity_change_cannot_replay_or_reconcile_other_account(self)` — L264–269
- `BrokerRunnerTests.test_explicit_reconcile_recovers_after_strategy_process_crash(self)` — L271–279
- `BrokerRunnerTests.test_reconcile_cannot_adopt_another_broker_intent_with_same_id(self)` — L281–288
- `BrokerRunnerTests.test_native_dry_run_has_no_strategy_or_broker_receipts(self)` — L290–293
- `BrokerRunnerTests.test_cli_native_strategy_routes_to_bridge(self)` — L295–302

### `tests/test_systemd_cgroup_ownership.py`

SHA256: `1e78317a6960de1f3f3fdf4f1917248ff059b034bbde846ea2fe95529ba0acfa`

Real systemd cgroup ownership regression; skipped when no suitable manager exists.

- `systemd_run_command(unit, child)` — L13–20 — Build the exact systemd-run argv used by the real cgroup integration test.
- `SystemdCommandConstructionTests` — L23–28
- `SystemdCommandConstructionTests.test_generated_systemd_command_has_executable_and_nul_free_arguments(self)` — L24–28
- `SystemdCgroupOwnershipTests` — L34–88
- `SystemdCgroupOwnershipTests.test_detached_child_survives_helper_exit_and_is_stopped_with_its_unit(self)` — L35–88

### `tests/test_terminal_desired_state.py`

SHA256: `ecedccbeb067e6ce7f73620d8085f2a37869aec2071380c54afe7fb8f54fe443`

Persistent desired state, boot-scoped holds and independent lifecycle concurrency.

- `DesiredStateTests` — L23–194
- `DesiredStateTests.reboot(self)` — L28–33
- `DesiredStateTests.running(self)` — L35–37
- `DesiredStateTests.desired(self)` — L39–40
- `DesiredStateTests.test_persistent_stop_reboot_and_explicit_resume(self)` — L42–59
- `DesiredStateTests.test_temporary_stop_boot_scoped_hold(self)` — L61–72
- `DesiredStateTests.test_shutdown_preserves_intent_and_autostart(self)` — L74–85
- `DesiredStateTests.test_shutdown_preserves_legacy_explicit_stop_record(self)` — L87–94
- `DesiredStateTests.test_reset_requires_explicit_resume_even_when_autostart_on(self)` — L96–106
- `DesiredStateTests.test_autostart_off_and_recovery_independent(self)` — L108–119
- `DesiredStateTests.test_disabled_does_not_stop_a_running_process(self)` — L121–132
- `DesiredStateTests.test_unconfigured_and_legacy_stop_fail_closed(self)` — L134–144
- `DesiredStateTests.test_legacy_running_does_not_authorize_automation(self)` — L146–156
- `DesiredStateTests.test_uncertain_receipt_is_not_cleared_by_resume_or_stop(self)` — L158–172
- `DesiredStateTests.test_exposure_rejection_preserves_intent(self)` — L174–181
- `DesiredStateTests.test_cli_routes_policy_without_launching_on_switch(self)` — L183–194
- `stop_while_locked(home, config, entered, release, queue)` — L197–211
- `DesiredConcurrencyTests` — L214–264
- `DesiredConcurrencyTests.child(self, target)` — L217–230
- `DesiredConcurrencyTests.test_stop_serializes_watchdog_and_keeps_other_role_running(self)` — L232–249
- `DesiredConcurrencyTests.test_resume_serializes_monitor_attachment(self)` — L251–264

### `tests/test_terminal_lifecycle.py`

SHA256: `c354fbc062571463d2ee21da813ba1b10fe155f7d7b03e7c46a7373bd428c0c3`

- `FakeProcesses` — L18–41
- `FakeProcesses.__init__(self)` — L19–23
- `FakeProcesses.find(self, path)` — L25–26
- `FakeProcesses.start(self, path)` — L28–32
- `FakeProcesses.stop(self, expected, force, timeout)` — L34–41
- `LifecycleTests` — L44–247
- `LifecycleTests.setUp(self)` — L45–72
- `LifecycleTests.tearDown(self)` — L74–76
- `LifecycleTests.assert_code(self, code, function)` — L78–81
- `LifecycleTests.test_start_is_idempotent_and_status_tracks_owned_windows_identity(self)` — L83–90
- `LifecycleTests.test_systemd_restart_resumes_boot_scoped_shutdown_hold(self)` — L92–101
- `LifecycleTests.test_systemd_restart_cannot_override_persistent_manual_stop(self)` — L103–111
- `LifecycleTests.test_ownership_survives_cli_process_restart(self)` — L113–119
- `LifecycleTests.test_existing_process_requires_explicit_adoption(self)` — L121–128
- `LifecycleTests.test_reused_pid_or_changed_executable_is_never_stopped(self)` — L130–138
- `LifecycleTests.test_pending_stop_prevents_restart_and_force_is_explicit(self)` — L140–148
- `LifecycleTests.test_positions_or_orders_block_default_stop(self)` — L150–155
- `LifecycleTests.test_explicit_exposure_override_does_not_close_positions(self)` — L157–164
- `LifecycleTests.test_unknown_trade_operation_still_blocks_exposure_override(self)` — L166–171
- `LifecycleTests.test_unknown_start_is_not_replayed_and_can_be_explicitly_adopted(self)` — L173–180
- `LifecycleTests.test_unknown_empty_start_requires_explicit_reset(self)` — L182–190
- `LifecycleTests.test_unassigned_terminal_uses_existing_session_exposure_query(self)` — L192–196
- `LifecycleTests.test_runtime_changes_require_explicit_re_adoption(self)` — L198–203
- `LifecycleTests.test_execution_lock_prevents_concurrent_lifecycle_operation(self)` — L205–212
- `LifecycleTests.test_duplicate_matching_processes_are_not_implicitly_selected(self)` — L214–219
- `LifecycleTests.test_cli_routes_start_status_restart_stop(self)` — L221–231
- `LifecycleTests.test_worker_process_operations_do_not_import_or_initialize_mt5(self)` — L233–240
- `LifecycleTests.test_running_managed_terminal_cannot_be_unregistered(self)` — L242–247
- `StartupReceiptTests` — L250–289
- `StartupReceiptTests.settle(self, samples, membership)` — L251–258
- `StartupReceiptTests.test_registered_launch_child_can_replace_initial_process_before_receipt(self)` — L260–265
- `StartupReceiptTests.test_process_outside_launch_job_cannot_receive_receipt(self)` — L267–270
- `StartupReceiptTests.test_process_that_exits_during_membership_check_restarts_observation(self)` — L272–277
- `StartupReceiptTests.test_duplicate_inventory_fails_closed_even_if_both_are_job_members(self)` — L279–282
- `StartupReceiptTests.test_short_overlap_of_proven_launch_members_can_settle(self)` — L284–289

### `tests/test_time_manager.py`

SHA256: `ced71c9169ec20256d0d38f283e73b90d2e236f9064422a5e5d612d55f48236f`

Deterministic time policy and real Bridge gates with fake broker observations.

- `TimePolicyTests` — L29–93
- `TimePolicyTests.test_offsets_and_legacy_migration(self)` — L30–46
- `TimePolicyTests.test_no_double_normalization_or_unit_confusion(self)` — L48–55
- `TimePolicyTests.test_stale_future_missing_invalid_and_wrong_offset(self)` — L57–64
- `TimePolicyTests.test_seasonal_suggestion_requires_advancing_evidence(self)` — L66–78
- `TimePolicyTests.test_calendar_boundaries_and_manual_multi_deal_timestamps(self)` — L80–93
- `TimeManagerTests` — L96–311
- `TimeManagerTests.setUp(self)` — L97–144
- `TimeManagerTests.advance(self, seconds)` — L146–148
- `TimeManagerTests.attest(self)` — L150–151
- `TimeManagerTests.validate_roles(self, *roles)` — L153–157
- `TimeManagerTests.test_unknown_clock_and_raw_diagnostics_requires_samples_but_allows_close(self)` — L159–168
- `TimeManagerTests.test_reconciliation_without_attestation_or_ticks_keeps_unknown_reserved(self)` — L170–179
- `TimeManagerTests.test_clock_health_steps_staleness_and_reboot(self)` — L181–197
- `TimeManagerTests.test_independent_offsets_entry_guard_no_network_and_replay(self)` — L199–208
- `TimeManagerTests.test_legacy_samples_and_attestation_are_optional(self)` — L210–222
- `TimeManagerTests.test_offset_samples_require_current_boot_and_continuous_wall_clock(self)` — L224–232
- `TimeManagerTests.test_offset_changes_one_account_and_preserves_zero(self)` — L234–244
- `TimeManagerTests.test_suggest_never_mutates_config_and_stale_sample_blocks(self)` — L246–258
- `TimeManagerTests.test_daily_history_requires_separate_confirmed_convention(self)` — L260–274
- `TimeManagerTests.test_executor_missing_samples_does_not_reserve_or_probe(self)` — L276–284
- `TimeManagerTests.test_unvalidated_symbol_and_expired_offset_block(self)` — L286–292
- `TimeManagerTests.test_cli_status_and_offset_are_read_only_to_broker(self)` — L294–301
- `TimeManagerTests.test_offline_gate_cost(self)` — L303–311
- `WorkerTimeTests` — L314–353
- `WorkerTimeTests.test_worker_rechecks_final_tick_and_clock_before_send(self)` — L315–325
- `WorkerTimeTests.test_worker_wire_missing_guard_does_not_initialize(self)` — L327–336
- `WorkerTimeTests.test_worker_missing_guard_never_sends(self)` — L338–343
- `WorkerTimeTests.test_final_guard_known_no_send(self)` — L345–353

### `tests/test_vps_backup.py`

SHA256: `8ae8594f72db7a1e9d36eb72d1882da52d3016d01d4a37bf5e6559b59c7c0268`

Offline attestation, quiesce and backup gates without host or broker actions.

- `BackupTests` — L15–99
- `BackupTests.setUp(self)` — L16–35
- `BackupTests.test_attestation_uses_conservative_start_and_both_roles(self)` — L37–46
- `BackupTests.test_reject_negative_expired_and_wall_jump(self)` — L48–56
- `BackupTests.test_advance_order_and_private_evidence(self)` — L58–68
- `BackupTests.test_expired_evidence_never_dispatches(self)` — L70–73
- `BackupTests.test_quiesce_failure_never_starts_backup(self)` — L75–80
- `BackupTests.test_failed_quiesce_postcheck_blocks_backup(self)` — L82–86
- `BackupTests.test_inspection_no_input_no_mutation(self)` — L88–93
- `BackupTests.test_backup_error_never_reaches_install(self)` — L95–99

### `tests/test_vps_check.py`

SHA256: `e17c1d9a82affc9348bf383df8b1935f9e6ca32a0c95dd95ec90cc21c9ab45d3`

Offline VPS step checks with synthetic observations and no service actions.

- `reply(role='PROP')` — L18–23
- `OwnerTests` — L26–175
- `OwnerTests.test_exact_freshness_boundary(self)` — L27–33
- `OwnerTests.test_exposure_types_and_protection(self)` — L35–47
- `OwnerTests.test_identity_failures(self)` — L49–56
- `OwnerTests.test_no_raw_output(self)` — L58–64
- `OwnerTests.test_journal_no_replay(self)` — L66–72
- `OwnerTests.test_real_policy_evidence(self)` — L74–84
- `OwnerTests.test_paused_watchdog_and_failed_personal(self)` — L86–98
- `OwnerTests.test_coverage_and_no_live_calls_during_upgrade(self)` — L100–129
- `OwnerTests.test_backup_manifest_must_cover_both_roles(self)` — L131–157
- `OwnerTests.test_clock_missing_fails_closed(self)` — L159–166
- `OwnerTests.test_role_specific_rpc_codes_only(self)` — L168–175
- `ClipboardTests` — L178–256
- `ClipboardTests.test_bash_transport_and_replay(self)` — L179–223
- `ClipboardTests.test_powershell_transport_with_mocks(self)` — L225–256

### `tests/test_vps_install.py`

SHA256: `177c357675c81bd23e477ea272f491a116097b11b1bedc40d282d24a0a9c5ffe`

Offline stages 5–6 orchestration: ordered checks, no replay, scoped access.

- `InstallTests` — L17–82
- `InstallTests.setUp(self)` — L18–33
- `InstallTests.invoke(self, approved=True)` — L35–36
- `InstallTests.test_six_steps_each_checked_and_no_activation(self)` — L38–47
- `InstallTests.test_postcheck_failure_stops_next_step(self)` — L49–54
- `InstallTests.test_interruption_never_replays(self)` — L56–62
- `InstallTests.test_preflight_has_no_advance_or_permission_change(self)` — L64–68
- `InstallTests.test_running_terminal_blocks_before_access(self)` — L70–75
- `InstallTests.test_backup_check_failure_blocks_all(self)` — L77–82
- `AccessTests` — L85–124
- `AccessTests.test_untracked_or_writable_or_symlink_rejected(self)` — L86–94
- `AccessTests.test_scoped_group_access_and_clean_recheck(self)` — L96–110
- `AccessTests.test_parent_block_or_no_approval_never_changes_modes(self)` — L112–124

### `tests/test_vps_links.py`

SHA256: `1db282f6fc302f2cdf9d5ad58029109f2b4d5c322c39ee3cf6809e00a89f5d23`

Read-only link diagnosis using the Coordinator's actual policy.

- `LinkTests` — L16–108
- `LinkTests.setUp(self)` — L17–31
- `LinkTests.link(self, folder, name, target)` — L33–37
- `LinkTests.test_exact_systemd_policy_and_redaction(self)` — L39–69
- `LinkTests.test_target_chain_and_missing_are_distinct(self)` — L71–79
- `LinkTests.test_relative_parent_and_absolute_valid_target(self)` — L81–88
- `LinkTests.test_dashboard_socket_narrow_allowlist(self)` — L90–108

### `tests/test_vps_maintenance.py`

SHA256: `d102898725b586c3682bebd3cb8c3991bd41332eda0397043525b6823550c18c`

Simulate maintenance gates for failed PERSONAL wrapper with active helper.

- `MaintenanceTests` — L12–42
- `MaintenanceTests.setUp(self)` — L13–17
- `MaintenanceTests.test_order_and_verify(self)` — L19–22
- `MaintenanceTests.test_uncertain_stop_blocks_prop(self)` — L24–28
- `MaintenanceTests.test_fresh_check_failure_keeps_observers(self)` — L30–37
- `MaintenanceTests.test_default_no_dispatch(self)` — L39–42

### `tests/test_vps_observer_diag.py`

SHA256: `ae1e038cfc0f75d3ade41ff6bf96284cbbca5dd3d30747c4ccc00c6ff1cb4122`

Observer diagnostics reveal only reviewed error codes, never raw log messages.

- `DiagnosticTests` — L12–24
- `DiagnosticTests.test_only_allowlisted_json_codes(self)` — L13–21
- `DiagnosticTests.test_malformed_and_nonobject_logs_do_not_escape(self)` — L23–24

### `tests/test_vps_patch_install.py`

SHA256: `9c8876cf5eb2043645f068a1ad9f747542850f2f9ada7383808d867e3d4d078f`

Verify the second window stops on wrong target, helper mismatch or replay.

- `PatchTests` — L15–52
- `PatchTests.setUp(self)` — L16–29
- `PatchTests.invoke(self)` — L31–32
- `PatchTests.test_six_steps_and_replay_block(self)` — L34–40
- `PatchTests.test_helper_mismatch_blocks_before_units(self)` — L42–46
- `PatchTests.test_wrong_sha_blocks(self)` — L48–52

### `tests/test_vps_patch_start.py`

SHA256: `33e4803c457f374d8be41a738affaf37752cc62f58e28db7f0df225b5c8451b4`

Offline checks for credential delivery and bounded status retries.

- `PatchStartupTests` — L10–51
- `PatchStartupTests.test_delivery_failure_stops_startup(self, run)` — L12–16
- `PatchStartupTests.test_only_read_only_busy_is_retried(self, run, sleep)` — L20–29
- `PatchStartupTests.test_observation_integration_checks_ntp_without_attestation(self)` — L31–42
- `PatchStartupTests.test_running_dashboard_socket_requires_running_service(self)` — L44–51

### `tests/test_vps_postboot.py`

SHA256: `8e6d5a0ddf02ae686bfb55bab0b7e11651f5743822cdbd26edf9c7d44b598a09`

Postboot cookie rotation must never conceal protected file changes.

- `PostbootTests` — L16–47
- `PostbootTests.setUp(self)` — L17–32
- `PostbootTests.test_only_exact_cookie_may_rotate(self)` — L34–39
- `PostbootTests.test_unsafe_cookie_and_failed_display_block(self)` — L41–47

### `tests/test_vps_stage.py`

SHA256: `050dc1df7dfdcc0a0bb49893da7aac98566bed870e2c9a2b08455c521318e21f`

Offline staging-only owner workflow and replay protection.

- `StageTests` — L15–68
- `StageTests.setUp(self)` — L16–28
- `StageTests.status(self, done=False, inflight=None)` — L30–32
- `StageTests.test_only_staging_and_postcheck(self)` — L34–39
- `StageTests.test_no_replay_after_failure(self)` — L41–48
- `StageTests.test_inflight_or_already_staged_blocks(self)` — L50–55
- `StageTests.test_running_terminal_blocks(self)` — L57–62
- `StageTests.test_default_is_read_only(self)` — L64–68

### `tests/test_vps_start.py`

SHA256: `943c4c06fa21c5649b69c77bb6850f25dcd138d000a10773200a620d824f309e`

Offline role startup, cgroup and watchdog sequencing tests.

- `StartTests` — L15–70
- `StartTests.setUp(self)` — L16–30
- `StartTests.invoke(self, approved=True)` — L32–33
- `StartTests.test_order_and_checks(self)` — L35–43
- `StartTests.test_prop_failure_stops_personal_and_timer(self)` — L45–50
- `StartTests.test_no_blind_replay(self)` — L52–58
- `StartTests.test_read_only_default(self)` — L60–64
- `StartTests.test_bad_inventory_blocks_before_start(self)` — L66–70
- `StatusTests` — L73–97
- `StatusTests.test_shutdown_hold_allowed_persistent_stop_refused(self)` — L74–86
- `StatusTests.test_watchdog_fresh_vs_stale(self)` — L88–97

### `tests/test_vps_start_continue.py`

SHA256: `08864c4b052a399f019670b1d1175e9defc99d47e04f8baee9c85cde90ce637a`

Offline continuation gates and bounded passive observer restart observation.

- `ContinueTests` — L15–83
- `ContinueTests.setUp(self)` — L16–30
- `ContinueTests.invoke(self, approved=True)` — L32–33
- `ContinueTests.test_only_personal_and_timers_started(self)` — L35–40
- `ContinueTests.test_prop_fresh_failure_prevents_all_starts(self)` — L42–46
- `ContinueTests.test_marker_blocks_replay_and_default_read_only(self)` — L48–53
- `ContinueTests.test_wait_accepts_only_observed_transient_errors(self)` — L55–62
- `ContinueTests.test_initial_observer_failure_observed_without_second_start(self)` — L64–73
- `ContinueTests.test_unrecovered_observer_blocks_timers(self)` — L75–83

### `tests/test_vps_stop.py`

SHA256: `9426fc12db5ad38a734c5dfa1f8a441f525fb334a8f185b0ae1c3ef4962dde40`

Simulate the two owner stop paths without systemd, MT5 or account access.

- `StopTests` — L15–89
- `StopTests.setUp(self)` — L16–26
- `StopTests.test_owner_order_and_no_replay(self)` — L28–33
- `StopTests.test_inspection_never_stops(self)` — L35–40
- `StopTests.test_unconfirmed_personal_blocks_prop(self)` — L42–46
- `StopTests.test_busy_before_dispatch(self)` — L48–53
- `StopTests.test_stop_commands_and_failure(self)` — L55–64
- `StopTests.test_topology_and_managed_identity(self)` — L66–89

### `tests/test_vps_successor.py`

SHA256: `4b72dc57cce71ac65ca512398ef4818e00e5f3602fecd6964355663fee53f924`

Offline successor orchestration tests; no VPS or broker operations.

- `SuccessorTests` — L15–127
- `SuccessorTests.setUp(self)` — L16–30
- `SuccessorTests.transition(self)` — L32–33
- `SuccessorTests.test_retire_and_stage_only(self)` — L35–40
- `SuccessorTests.test_wrong_inventory_blocks(self)` — L42–47
- `SuccessorTests.test_failed_retirement_no_stage_or_retry(self)` — L49–56
- `SuccessorTests.test_existing_workspace_blocks(self)` — L58–62
- `SuccessorTests.test_wrong_retirement_blocks_stage(self)` — L64–68
- `SuccessorTests.test_inspect_and_backup_dispatch(self)` — L70–80
- `SuccessorTests.test_exact_pinned_helpers(self)` — L82–87
- `SuccessorTests.test_backup_existing_seal_or_marker_blocks(self)` — L89–98
- `SuccessorTests.test_prompt_flushes_pending_input_before_display(self)` — L100–115
- `SuccessorTests.test_prompt_timeout_fails_closed(self)` — L117–127

### `tests/test_vps_tty.py`

SHA256: `3bca88e14065d439a1ab09e846cfeb0d627891bea088c814b6a522dde92a2bf7`

Reproduce queued pasted shell lines consuming interactive VPS confirmations.

- `VpsTtyTests` — L14–53
- `VpsTtyTests.exchange(self, continued)` — L15–47
- `VpsTtyTests.test_separate_pasted_line_consumed_as_attestation(self)` — L49–50
- `VpsTtyTests.test_continued_shell_command_waits_for_owner(self)` — L52–53

### `tests/test_vps_window.py`

SHA256: `125b143035ea95d40ea52848678ecbd52133b53fdac14542a2eecd97037fcf7f`

Admission requires the observed failed wrapper with a healthy START unit.

- `WindowTests` — L12–23
- `WindowTests.test_failed_personal_wrapper_with_active_start(self)` — L13–17
- `WindowTests.test_old_topology_rejected(self)` — L19–23

### `tests/test_watchdog.py`

SHA256: `af0ee3315e84c5a74dfc89fc99a54a1af5784cf224479b325d0f2a6e0733e1e2`

One-terminal recovery with fake Windows inventory and real persistent SQLite.

- `WatchdogTests` — L11–91
- `WatchdogTests.inspect(self, recover=True)` — L15–16
- `WatchdogTests.test_explicit_recovery_only(self)` — L18–28
- `WatchdogTests.test_stop_after_crash_is_sticky(self)` — L30–35
- `WatchdogTests.test_replacement_and_duplicates(self)` — L37–43
- `WatchdogTests.test_lost_start_response(self)` — L45–53
- `WatchdogTests.test_budget_survives_reopen(self)` — L55–66
- `WatchdogTests.test_legacy_recovery_budget_migrates_conservatively(self)` — L68–82
- `WatchdogTests.test_other_executor_owns_lock(self)` — L84–91

### `tests/test_web_account_control.py`

SHA256: `65118e06346a47847bd414b2a7cc80d3ebc9b5d5a63ae130ce2d39ee815a5e5a`

- `request(**changes)` — L18–20
- `Jobs` — L23–111
- `Jobs.test_strict_request(self)` — L24–31
- `Jobs.test_atomic_submission_and_duplicate(self)` — L33–55
- `Jobs.test_preflight_engine_slots_exposure_ownership(self)` — L57–74
- `Jobs.test_release_uses_fixed_units_and_does_not_change_binding(self)` — L76–85
- `Jobs.test_worker_calls_existing_selector_once_and_holds_failed_mutation(self)` — L88–111

### `checks/windows_process_check.py`

SHA256: `b0d9334cf32715b3e7115a26f52fdccb639c13a54bb2f9ef9b8e2d063f0ffc16`

Exercise actual Win32 handles against an executable compiled solely for CI.

- `NativeWindowsTests` — L16–102
- `NativeWindowsTests.setUpClass(cls)` — L18–48
- `NativeWindowsTests.tearDownClass(cls)` — L51–52
- `NativeWindowsTests.setUp(self)` — L54–55
- `NativeWindowsTests.tearDown(self)` — L57–59
- `NativeWindowsTests.test_native_image_creation_time_inventory_and_graceful_stop(self)` — L61–73
- `NativeWindowsTests.test_native_same_launch_replacement_gets_the_receipt(self)` — L75–93
- `NativeWindowsTests.test_native_creation_time_mismatch_prevents_force_stop(self)` — L95–102

### `benchmarks/exit_probe.py`

SHA256: `8e5df8b2a203dd27cec1b9bed5215c1e8e9aa0e188b919930583193ac5bb5d53`

Opt-in attribution for the slowest simulator reconciliation. No broker imports.

- `ExitProbe` — L11–64
- `ExitProbe.__init__(self)` — L12–14
- `ExitProbe.begin(self)` — L16–19
- `ExitProbe.end(self, iteration)` — L21–26
- `ExitProbe.span(self, name, start)` — L28–30
- `ExitProbe.instrument(self)` — L33–64

### `benchmarks/ledger_latency.py`

SHA256: `568c2e6cb2817325cc79101be3f2c4807eb609a7fa70fd98c3e67ca92cef2785`

Aggregate recorded V2 timings from a local read-only snapshot. No MT5 connection.

- `report(home, run_id=None)` — L12–28

### `benchmarks/management_read.py`

SHA256: `905614e0a6cbae88954f46c782df42b19bb7b0cdf1da56480769996c96d8106a`

Measure in-process management adaptation separately from broker and subprocess.

- `run(n, mode)` — L13–28
- `observer_run(n, mode, role, interval)` — L31–51 — Client-side only; no new login, no orders, no service/resource changes.

### `benchmarks/mixed_ownership.py`

SHA256: `cefbbd8d8b83edb8ad0dba83c5aee97503cb667f461857aa15036e988b25e20a`

Measure warm dual-ledger ownership checks without market or trading operations.

- `main()` — L13–37

### `benchmarks/monitoring_read.py`

SHA256: `8fc4645d43ba8dec5a1cde284cb48636c0835068697868d7c29d3d64f28414ef`

Reproducible bounded history/report benchmark on temporary fixture journals.

- `main()` — L13–43

### `benchmarks/pair_concurrency.py`

SHA256: `7defdf029279e7c4f2ab4bd0d375a092bea18a1b8706358410d360faf1935764`

Concurrent simulator Pair V2 stress. No broker, credentials or network access.

- `summary(values)` — L20–23
- `prepare(home, slots)` — L25–43
- `run(count, concurrency)` — L45–121
- `main()` — L123–128

### `benchmarks/pair_latency.py`

SHA256: `06c75cbd8742412c1aac560882e91487d0e7f19cd31fd6ea288b7be0d9512451`

Reproducible simulator measurements. Never instantiate a broker client.

- `summary(samples)` — L26–30
- `run(mode, count, warmup, raw=False, diagnose=False)` — L33–131
- `main()` — L134–144

### `benchmarks/profile_broker_hold.py`

SHA256: `bb6460ac4c0375067663f6e8f77ea150a08b1eae495a33c318897e3890dd7571`

Measure warm read-only broker account ownership checks on a temporary ledger.

- `main()` — L11–38

### `benchmarks/worker_roundtrip.py`

SHA256: `b384bce398d1bf4ae8bb2bafac40cded83186b74bf562cb023a9a60a26c8efc5`

Warm two-pipe round trips to an isolated local echo process. No MT5 runtime.

- `run(count)` — L12–30

### `scripts/deploy.py`

SHA256: `04e1af51d0ed49579c3e2d8dede07763a7aa3fb9beeb06cbf2eb74835ed29e11`

Versioned, offline, user-scoped CLI deployment. No access to trading state.

- `switch(link, target)` — L19–22
- `owned(link)` — L25–31
- `main()` — L34–92

### `scripts/file_index.py`

SHA256: `5886fca91777350ea4ae9e79e1e61298205996f71e292688ccd015965aff03e7`

Generate the tracked file map and check standard documentation.

- `describe(name)` — L12–30
- `main()` — L33–50

### `scripts/rc9_preflight.py`

SHA256: `e2cb62ace4a84ca0f7f061391e4337ad5fed1204a6c6fda51719159445855a3c`

One-shot observation for two authorized demo terminals. No order operations.

- `number(value)` — L14–15
- `observe(bridge, alias, entry, volume)` — L18–59
- `inspect_pair(bridge, aliases, volumes)` — L62–83
- `main()` — L86–102

### `scripts/update_handbook.py`

SHA256: `477e6459a404a20f006b707143bdeafc42303fa1dcada3ead3e44e5de034c07a`

Refresh and verify the source API inventory in the agent handbook.

- `describe(node, prefix='')` — L11–22
- `index()` — L24–46
- `main()` — L48–58

### `scripts/validate_mt5_source.py`

SHA256: `79d39356111a1a160cfe1ade07d372704440f65b408822397e4a41da8e20e409`

Validate the extracted MT5 binaries before a Wine setup prefix is reused.

- `validate_pe(path, require_x64)` — L10–41
- `main()` — L44–58

### `scripts/vps_backup.py`

SHA256: `755fc5430802dd4fb99d20c7c8e74c7b355fdac4002708482b4abc38499b1c11`

Owner steps 3.2 and 4: independent timed attestation, quiesce, verified backup.

- `Halt` — L21–22
- `require(condition, code)` — L25–27
- `load_stage()` — L30–38
- `attestation(sha, ask, clock=time.time, monotonic=time.monotonic)` — L41–61
- `marker(runner, step)` — L64–67
- `save_evidence(evidence)` — L70–76
- `run(stage, approved, ask)` — L79–123
- `main()` — L126–165

### `scripts/vps_check.py`

SHA256: `7e209920f0b77caa6111ae9bf2f8e53982e8b658bdfe735694bb003645c9bf35`

Read-only, step-specific owner checks for the pinned Linux-MT5 upgrade.

- `Blocked` — L27–28
- `check(ok, code)` — L31–33
- `command(*args)` — L36–39
- `trusted(path, directory=False)` — L42–47
- `coordinator()` — L50–64
- `journal(runner, step)` — L67–73
- `local(runner)` — L76–88
- `unit(runner, name, user=False)` — L91–99
- `services(runner, step)` — L102–142
- `helpers(runner)` — L145–161
- `validate(role, p, reply, now)` — L164–185
- `live(roles)` — L188–208
- `rollback_gates(runner, installed)` — L211–222
- `staged(runner)` — L225–245
- `deployment(runner, count)` — L248–284
- `installed(runner)` — L287–294
- `version(runner)` — L297–298
- `integration(runner)` — L301–313
- `boot()` — L316–317
- `evidence(runner)` — L320–328
- `run(step, before, verify_evidence=False)` — L331–385
- `main()` — L388–418

### `scripts/vps_install.py`

SHA256: `58d188d9ba068294e2073281824d5f68b388b09de164e976f1ecd6e81c6fc31c`

Owner-authorized coordinated steps 5–6; verify each stage, never start services.

- `Halt` — L32–33
- `require(condition, code)` — L36–38
- `digest(path)` — L41–43
- `load_successor()` — L46–54
- `source_entry(path, tracked, source)` — L57–64
- `source_paths(runner)` — L67–86
- `runtime_access(runner, entries)` — L89–98
- `source_access(check, runner, approved)` — L101–124
- `baseline(runner)` — L127–131
- `protected(check, runner)` — L134–157
- `inventory(stop, runner)` — L160–162
- `install(check, stop, stage, runner, approved)` — L165–199
- `run(mode)` — L202–213
- `main()` — L216–255

### `scripts/vps_links.py`

SHA256: `66ae8835ef9b103d7455d0142b47e6ef15fc42177cd9ec34f43caa4cc6589c90`

Read-only, redacted diagnostic for the pinned backup symlink rejection.

- `allowed_names(source)` — L21–27
- `lexical_reason(link, base)` — L30–48
- `describe(item, base, names)` — L51–61
- `scan(runner, detail)` — L64–106
- `main()` — L109–145

### `scripts/vps_maintenance.py`

SHA256: `aae53d68cce64a83b31fbc68c6ef7401a79ce7be2e40b816d7354c25c9bbe6cd`

Owner window for 10a665e: pause, stop, stage, attest and verify backup.

- `require(ok, code)` — L19–21
- `load_window()` — L24–33
- `pause(check, runner)` — L36–54
- `stop_both(check, stop, start, runner)` — L57–76
- `execute(approved)` — L79–108
- `main()` — L111–139

### `scripts/vps_observer_diag.py`

SHA256: `71f3f4f1b1cac516501305780508e16174883a4e491b019279370077a4d097ec`

Read-only diagnostic for the approved stage 7.1 PROP observer failure.

- `load_start()` — L45–53
- `journal_codes(raw)` — L56–75
- `observer_state(check, runner)` — L78–89
- `run()` — L92–131
- `main()` — L134–163

### `scripts/vps_patch_install.py`

SHA256: `b040e4e6191f7b436270304a6a7e22bff622b4d3f3d1cbdb46fd9f188707d612`

Coordinated 1f4bb66 to 10a665e installation with explicit ownership-helper verification.

- `require(ok, code)` — L21–23
- `tools()` — L26–42
- `verify_helper(install, runner, installed)` — L45–53
- `advance(install, check, stop, stage, runner)` — L56–81
- `run(mode)` — L84–107
- `main()` — L110–144

### `scripts/vps_patch_start.py`

SHA256: `071f2828936403859471ccddc91d64d3c13d59ad67ae0bf7146c5425fc2176bf`

Owner-authorized sequential terminal, observer and watchdog startup; no reboot or trades.

- `Halt` — L24–25
- `require(ok, code)` — L28–30
- `pinned(name, digest)` — L33–41
- `delivery(role)` — L44–53
- `read_status(args, *pos, **kwargs)` — L56–68
- `start_observer(cont, diag, check, runner, unit)` — L71–81
- `names(role)` — L84–89
- `unit_guard(check, runner, role)` — L92–104
- `status(stop, runner, role, running)` — L107–137
- `command(runner, unit, user, timeout)` — L140–146
- `cgroup(check, runner, role)` — L149–152
- `watchdog_snapshot(check, runner, role)` — L155–164
- `wait_watchdogs(check, runner, before, clock=time.monotonic, sleep=time.sleep)` — L167–182
- `marker(label)` — L185–188
- `run_start(check, stop, stage, install, runner, approved, cont, diag)` — L191–241
- `observation_integration(check, runner)` — L244–252 — Check the installed CLI and host NTP for observation-mode acceptance.
- `dashboard_unit_reader(read_unit)` — L255–270 — Adapt the legacy listening check for an active socket serving requests.
- `run(mode, before)` — L273–291
- `main()` — L294–330

### `scripts/vps_postboot.py`

SHA256: `6d2a43af54494132bdd76a8f3f3565baa903fc560254084cf791685212b505bf`

Read-only postboot protection review for the installed 1f4bb66 deployment.

- `Blocked` — L19–20
- `require(ok, code)` — L23–25
- `display(path, uid, user)` — L28–36
- `compare(runner, digest, files, uid)` — L39–55
- `review()` — L58–86
- `main()` — L89–104

### `scripts/vps_stage.py`

SHA256: `1b68443ccfdfecee689a2e02334d1424371c889367866cf6d0edc01dc8623717`

Owner-authorized step 3.1 only, with private report and post-stage verification.

- `Halt` — L19–20
- `require(ok, code)` — L23–25
- `load_stop()` — L28–36
- `state(runner, expected, next_step)` — L39–43
- `stage(stop, approved)` — L46–70
- `main()` — L73–104

### `scripts/vps_start.py`

SHA256: `e65588a8198d8988242522933beba46638bae12475b0ef6d1cd661155c5357cb`

Owner-authorized sequential terminal, observer and watchdog startup; no reboot or trades.

- `Halt` — L24–25
- `require(ok, code)` — L28–30
- `load_install()` — L33–41
- `names(role)` — L44–49
- `unit_guard(check, runner, role)` — L52–64
- `status(stop, runner, role, running)` — L67–97
- `command(runner, unit, user, timeout)` — L100–106
- `cgroup(check, runner, role)` — L109–112
- `watchdog_snapshot(check, runner, role)` — L115–124
- `wait_watchdogs(check, runner, before, clock=time.monotonic, sleep=time.sleep)` — L127–142
- `marker(label)` — L145–148
- `run_start(check, stop, stage, install, runner, approved)` — L151–199
- `run(mode, before)` — L202–211
- `main()` — L214–250

### `scripts/vps_start_continue.py`

SHA256: `55a8fd76a2f2ae90c39fb9f5c0eb26a027cad7f5f4b57f52f2e37e7cc8b58c22`

Continue approved stage 7 after independently verified PROP observer recovery.

- `Halt` — L23–24
- `require(ok, code)` — L27–29
- `load_diag()` — L32–40
- `attempt_path(label)` — L43–44
- `verified_prop_marker()` — L47–50
- `fresh_errors(diag, unit, since)` — L53–58
- `wait_observer(diag, check, runner, unit, since, clock=time.monotonic, sleep=time.sleep)` — L61–77
- `continue_start(diag, start, install, check, stop, stage, runner, approved)` — L80–131
- `run(approved)` — L134–143
- `main()` — L146–178

### `scripts/vps_stop.py`

SHA256: `56d72afeeefecebf61f569c81d244915c06d66adbb47dd20fa4c88f75e4bd04d`

Owner step 2.5 for the reviewed failed PERSONAL and active PROP topology.

- `Halt` — L21–22
- `require(condition, code)` — L25–27
- `load_checks()` — L30–37
- `runtime(runner, cli, *args)` — L40–56
- `inspect(runner, role)` — L59–73
- `gate(v, runner, pending)` — L76–92
- `stop(runner, role)` — L95–103
- `perform(v, runner, marker)` — L106–117
- `execute(approved)` — L120–130
- `main()` — L133–163

### `scripts/vps_successor.py`

SHA256: `b67d5b291dafb9d352d603b2023f980c76729e1e94b6fba6047c39c0fef51bf7`

Owner-authorized transition to the reviewed dashboard-socket fix; no installation.

- `Halt` — L29–30
- `require(ok, code)` — L33–35
- `source(sha)` — L38–39
- `trusted(path)` — L42–46
- `load(name)` — L49–57
- `helpers()` — L60–67
- `previous(check, runner)` — L70–81
- `retired(old)` — L84–89
- `transition(check, stop, stage, old, runner)` — L92–116
- `run(mode, ask)` — L119–146
- `ask(prompt)` — L149–159
- `main()` — L162–204

### `scripts/vps_time_upgrade.py`

SHA256: `5a1830a39eac8f729435409d5665c97d7dcc1f6c63622d3bb2f01be2a31b503b`

Owner-run quiesce and backup for the pinned Time Manager candidate.

- `checkout(sha)` — L24–25
- `quiesce(candidate, installed, marker)` — L28–78
- `quiesce_and_backup(target=TARGET, baseline_sha=BASELINE, marker=None)` — L81–102
- `rollback_after_reboot(target=TARGET, baseline_sha=BASELINE, *, dashboard=False)` — L105–146
- `restore_dashboard(sha)` — L149–153
- `activate(restored=False, target=TARGET, baseline_sha=BASELINE)` — L156–227
- `activate_restored()` — L230–231
- `reinstall_and_activate(target=TARGET, baseline_sha=BASELINE, *, dashboard=False)` — L234–308
- `backup_dashboard_upgrade()` — L311–322
- `main()` — L325–368

### `scripts/vps_window.py`

SHA256: `cf9a4fcc7d95b293fb661f4647d656ccb3177ed2b63942328d5cb3e0dc4628fc`

Read-only admission checks for the 10a665e maintenance window.

- `require(ok, code)` — L16–18
- `load(name, digest)` — L21–29
- `topology(check, runner, role)` — L32–40
- `review()` — L43–78
- `main()` — L81–103

### `deploy/accounts/account_book.py`

SHA256: `b3cb2b1b000f0c7ecf8b8b187f8f5943fa422207907da918630fa8068e023ca4`

Private editable account catalogue and explicit host role selection.

- `parse(text)` — L18–41 — Read exactly one account; password is always obtained via a hidden prompt.
- `format_record(values)` — L44–45
- `directory()` — L48–55
- `path_for(number)` — L58–60
- `private_read(path, binary=False)` — L63–66
- `records()` — L69–80
- `metadata(value)` — L83–84
- `binding_path(number)` — L87–88
- `cipher_path(number)` — L91–92
- `credential_name(number)` — L95–96
- `capture_password(number, value, admin)` — L99–105
- `role_cipher(number, value, role, admin)` — L108–116
- `add(admin, role=None)` — L119–132
- `next_number(existing)` — L136–144
- `active_roles(items, admin)` — L147–158
- `reference(items, roles, ref)` — L161–177
- `public_record(number, value, roles)` — L180–182
- `form(admin, value)` — L185–196
- `add_form(admin)` — L199–208
- `change_unselected(admin, number, value, items, roles, action)` — L211–245
- `retire(number)` — L248–255
- `parse_initial(text, role)` — L263–284 — Parse the transient Nano form; no password is copied to the catalogue.
- `initial_directory(path)` — L287–292
- `prepare_initial(path, admin)` — L295–328 — Collect both initial accounts on the real TTY and encrypt immediately.
- `import_initial(path, admin)` — L331–364 — Import the two pre-encrypted records without prompting or changing identities.
- `runtime(admin, *args)` — L366–376
- `user_unit(admin, *args)` — L379–381
- `trade(admin, *args)` — L384–388
- `new_profile(number, value, role)` — L391–397
- `allow_identity(admin, profile)` — L400–410
- `verified_status(admin, role)` — L419–443
- `configure_startup_policy(admin, role)` — L446–461 — Retry only the pre-mutation terminal lock rejection for lifecycle intent.
- `select(admin, number, role)` — L463–538
- `run(args, admin)` — L541–652

### `deploy/accounts/audit_adapter.py`

SHA256: `06f339bda8b36b9c4f7136fd4be7a2f13f123562793b23b2728ff5421e5561c0`

Read-only deployment adapter using Bridge's existing worker_factory contract.

- `ReadOnlyAuditWorker` — L82–90
- `ReadOnlyAuditWorker.__init__(self, command)` — L83–85
- `ReadOnlyAuditWorker.call(self, request, timeout=25)` — L87–90

### `deploy/accounts/bridge_admin.py`

SHA256: `514f938c5add128142d22949e0f63af9c07227a06396e542cf45eaa70732c053`

Unprivileged local Bridge metadata adapter; never loads passwords or connects.

- `main()` — L10–42

### `deploy/accounts/catalogue_v2.py`

SHA256: `2d5d5466ee7936cc97b89d2fa3ecdf483c716e6a0768cd9aa18505c9b38d7dbf`

Role-free catalogue and durable planning slots. No runtime switches or orders.

- `state_path()` — L22–23
- `slot_key(profile, phase, side)` — L26–29
- `load()` — L32–63
- `amount(value)` — L66–74
- `referenced(number)` — L77–78
- `persist(admin, state)` — L81–83
- `public(number, value, roles, state)` — L86–96
- `schema(request, keys)` — L99–100
- `items_and_retired()` — L103–106
- `metadata(request, previous=None)` — L109–120
- `write_record(admin, number, value)` — L123–126
- `protected(number, value, roles)` — L129–135
- `revision(request, state)` — L138–140
- `model_choices()` — L143–159 — Keep planning preferences separate from the versioned account ledger.
- `model_reason(model, slots, profile, phase)` — L162–173
- `model_planning(slots)` — L176–185
- `select_model(request, admin, state)` — L188–225
- `engine_control(request, admin, state, plans)` — L228–265 — Confirm an existing owner ticket or drain its exact running session under config_lock.
- `run(request, admin)` — L268–417

### `deploy/accounts/check_systemd_credentials.py`

SHA256: `fb03fc2b884a2ff971fcdf2d8c3b3319e0699a63010c4f605a2bc69a50830327`


### `deploy/accounts/credential_run.py`

SHA256: `a7b768d7de64e7eabed62d89761d3ef30613f243c744d466d0fe143dfd2f623a`

Credential-to-environment adapter. All broker work remains unprivileged/read-only.

- `ObserverBridge` — L22–50
- `ObserverBridge.request(self, account_id, operation, payload=None, **options)` — L27–46
- `ObserverBridge.terminal_request(self, terminal, operation, payload=None)` — L48–50
- `bridge()` — L53–53
- `environment(wait=0)` — L55–72
- `load(p)` — L74–82
- `verify(b, p)` — L84–99
- `run_terminal(role, action)` — L101–143
- `notify_ready(role)` — L146–152
- `stop_start_unit(role)` — L155–169
- `main()` — L172–188
- `dispatch(role, action)` — L191–291

### `deploy/accounts/install.py`

SHA256: `8fd402f00434cb7cb6853951b6c680ecf589ce26ed38744e0ed8920a2319c8eb`

Install the optional root-managed observers from a trusted checkout.

- `render(user, group, uid, home, display)` — L21–49
- `compare_files(files)` — L52–79 — Compare only rendered application files. Never follow a destination symlink.
- `ensure_library_directory(path=LIB)` — L82–99 — Create the root-owned helper payload directory on a fresh host.
- `main()` — L102–157

### `deploy/accounts/live_validate.py`

SHA256: `1a363dfe3ebaff290bcfabc1b94c57335016ca3ac6392b8dc79b59cda3a52dba`

Read-only bounded latency, persistence and credential re-authentication checks.

- `summary(values)` — L6–11
- `benchmark(b, p)` — L13–41

### `deploy/accounts/manager.py`

SHA256: `26f22b18fe485d80638b72dfd73bd83889748d7003118e48e80c82c70b25e3b3`

Administrative RC9.1 control plane. Never runs Wine or imports runtime code as root.

- `atomic(path, data, mode=416, gid=None)` — L14–26
- `save(p)` — L28–28
- `unit(role)` — L30–30
- `active(role)` — L31–31
- `systemctl(action, role)` — L33–38
- `config_lock()` — L41–48
- `decoded(result)` — L50–57
- `local(action, *values)` — L59–60
- `credential_operation(role, action, *values, pair=False)` — L62–74
- `encrypt(p, password)` — L76–81
- `passwords(roles)` — L83–102
- `summary(role)` — L104–107
- `main()` — L109–262

### `deploy/accounts/model_book.py`

SHA256: `8046528ddc91ec6090b5f4d75f98754d888e6a708d4d23b4cffd1b201e9879a8`

Root-owned independent configuration catalogue; no order or runtime dispatch.

- `read()` — L14–21
- `referenced(number)` — L24–25
- `lookup(data, ref)` — L28–36
- `run(args, admin)` — L39–77

### `deploy/accounts/persistent_service.py`

SHA256: `a1e7c71b87d083ead09a986a915705498f409583bd026a9e26709c8c647954e6`

Independent read-only socket service; retains one warm worker per account.

- `AccountService` — L7–103
- `AccountService.__init__(self, role)` — L8–9
- `AccountService.query(self, action)` — L10–100
- `AccountService.close(self)` — L101–103
- `serve(role)` — L105–142

### `deploy/accounts/profile_engine.py`

SHA256: `b6a7812edd5f1a96b03d1634eedb6700e35cb1401e73656e132c3094768fc468`

Owner-only execution fence and trusted runtime publication.

- `path()` — L28–29
- `initial()` — L32–33
- `load()` — L36–64
- `persist(admin, data)` — L67–72
- `protected(profile)` — L75–76
- `control_path(profile)` — L79–81
- `read_control(profile, run_id)` — L84–97
- `ensure_control_directory()` — L100–106
- `open_control(admin, ticket, background=False)` — L109–115
- `marker_revision(marker)` — L118–119
- `request_pause(admin, data, profile=None, expected_run=None, expected_token=None)` — L122–134
- `close_control(profile, marker)` — L137–141
- `public()` — L144–168
- `select_run(data, profile=None)` — L171–176
- `readiness(catalogue, plans, records, roles, admin)` — L179–254 — Read-only mapping of independent slots to existing host identities.
- `broker_accounts(admin, binding, *, entry=True)` — L257–280 — Resolve both locked slots through the authoritative host selection.
- `prepare(admin, catalogue, profile, source, request, *, web_control=False)` — L283–333 — Pin owner-supplied existing Chain config and exact current slot identities.
- `finish(admin, catalogue, data, profile=None)` — L336–368 — Commit a previously persisted, trusted result, idempotently after a crash.
- `record_result(admin, catalogue, data, result, action, profile=None)` — L371–397
- `supervisor_lock(profile)` — L401–415
- `launch(admin, ticket, action, cycles, control=None)` — L418–436
- `service_unit(profile)` — L439–441
- `submit_background(admin, profile, marker, cycles)` — L444–457 — Fixed transient unit, no boot enablement or automatic restart.
- `service_marker(admin, profile, ticket, args)` — L460–468
- `deployment_idle(workspace=Path('/var/lib/linux-mt5-deployment'))` — L471–499
- `ticket_granted(ticket)` — L502–512
- `web_revision(active)` — L515–522
- `web_launch(request, admin)` — L525–558 — Only start an explicitly root-armed ticket, once per revision.
- `run(args, admin)` — L561–655 — Root-only launch/arming operations; explicit web grant is separate.
- `dry_run(admin, role, mode)` — L658–698 — Root-only switch for the selected registered account in profile sessions.

### `deploy/accounts/profile_plan.py`

SHA256: `35e348e7798d61ea28b4c6d53943a2a8d91808359a200ad22cab2e76d10458e4`

Persistent profile/phase planning state, under the catalogue admin lock.

- `path()` — L22–23
- `initial()` — L26–29
- `valid_context(profile, phase)` — L32–33
- `valid_id(value)` — L36–37
- `binding(slots, profile, phase)` — L40–48
- `checked_state(state, slots)` — L51–109 — Reject ambiguous ownership and stale captured assignments on every read.
- `load(slots)` — L112–116
- `persist(admin, state, slots, kind, profile, phase, chain_id=None, **details)` — L119–126
- `slot_protected(state, profile, phase)` — L129–131
- `move(state, slots, chain_id, profile, phase)` — L134–144
- `configure(request, admin, slots, catalogue_revision)` — L147–213 — Public configuration actions only; common catalogue lock held by caller.
- `advance_verified(admin, slots, receipt, verify)` — L216–253 — Private trusted publisher boundary; never exposed in manager HTTP/CLI.

### `deploy/accounts/profile_runtime.py`

SHA256: `fd25ed15584d492857b1bccdd9d4e5588c736693530931ef69ce925f5ca2c7b2`

Unprivileged foreground profile runtime launched once per owner session.

- `control_allows_entry(profile, marker)` — L24–35
- `SupervisorWatch` — L38–57 — Fail closed if the original supervisor exits or cannot be watched.
- `SupervisorWatch.__init__(self, pid)` — L40–49
- `SupervisorWatch.stopped(self)` — L51–52
- `SupervisorWatch.close(self)` — L54–57
- `broker_session(request, stopping)` — L60–64
- `_broker_session(request, stopping, local_store)` — L67–154
- `main()` — L157–207

### `deploy/accounts/profiles.py`

SHA256: `b78065b4d5fed115d98c2661e82b25bb15a4c0143cf403d505c2bc11f2730407`

Root-owned RC9.1 metadata contracts. No broker or credential-value handling.

- `AdminError` — L9–9
- `safe_error(error)` — L11–26 — Export only fixed diagnostic codes; never exception messages or locals.
- `require(ok, code)` — L28–29
- `read_json(path)` — L31–33
- `validate(p, role)` — L35–45
- `profile(role)` — L47–49
- `identity(p)` — L51–51
- `permitted(p)` — L53–58
- `match_bridge(p, data)` — L60–68
- `bridge_entry(p)` — L70–71
- `grant_digest(p)` — L78–81
- `broker_authorized(host)` — L84–96 — Boot-scoped profile permission. Global and observer transports remain protected.

### `deploy/accounts/rpc_client.py`

SHA256: `3676470c74bc84a4ec0ebc19b94d59aa6afac9ec5f3abb484466fe261becc94c`

Local read-only per-account RPC. No credentials in protocol.

- `call(role, action)` — L7–20

### `deploy/accounts/start_preflight.py`

SHA256: `ba1356c08661db5c1226badf3646eeba60e222580c1bdc65aaeaeab0fa7b7bb3`

Fail closed unless the role's START cgroup is ready for a new lifecycle.

- `unit_for(role)` — L7–11
- `check_inactive(role, run=subprocess.run)` — L14–22
- `check_owned(role, run=subprocess.run, sleep=time.sleep, clock=time.monotonic)` — L25–70
- `main(argv=None)` — L73–79

### `deploy/accounts/switches.py`

SHA256: `b9ea342aaad501a0345d410a3233541f2643f220ff57bd3b25cf3f0264e0bb55`

Per-role monitor switches. No authority over trading, credentials or terminals.

- `inspect_service(role, env)` — L7–17
- `control(role, target, mode, admin)` — L20–56 — Runtime and persistent enablement are deliberately separate.

### `deploy/accounts/test_account_book.py`

SHA256: `01879f978fa6cd71a14fc7bf32fffd02d914550c900809774390aaa0055d23ef`

Offline account catalogue contract and protected credential routing.

- `CatalogueTests` — L12–276
- `CatalogueTests.fixture(self)` — L13–15
- `CatalogueTests.test_runtime_commands_use_runtime_home(self)` — L17–24
- `CatalogueTests.test_initial_nano_form_with_unicode_and_colon_password(self)` — L26–40
- `CatalogueTests.test_prepare_nano_in_order_and_remove_plaintext(self)` — L42–73
- `CatalogueTests.test_initial_install_selects_two_roles_without_later_prompt(self)` — L75–89
- `CatalogueTests.test_round_trip(self)` — L91–97
- `CatalogueTests.test_malformed_and_plaintext_rejected(self)` — L99–105
- `CatalogueTests.test_number_path_traversal_rejected(self)` — L107–110
- `CatalogueTests.test_identity_change_requires_new_password(self)` — L112–124
- `CatalogueTests.test_balance_not_accepted_without_live_identity(self)` — L126–132
- `CatalogueTests.test_delayed_first_login_recovers_without_lifecycle_retry(self)` — L134–144
- `CatalogueTests.test_known_identity_or_authentication_failure_never_retried(self)` — L146–153
- `CatalogueTests.test_retry_deadline_never_starts_an_extra_probe(self)` — L155–162
- `CatalogueTests.test_startup_policy_retries_only_lock_rejection(self)` — L164–172
- `CatalogueTests.test_startup_policy_stops_on_unknown_or_exhausted_lock(self)` — L174–182
- `CatalogueTests.test_status_read_retries_terminal_busy(self)` — L184–192
- `CatalogueTests.test_partial_import_never_overwrites_changed_cipher(self)` — L194–213
- `CatalogueTests.test_resume_rejects_changed_prepared_cipher(self)` — L215–233
- `CatalogueTests.test_verify_initial_is_read_only_and_requires_original_bindings(self)` — L235–260
- `CatalogueTests.test_resume_initial_uses_saved_records_without_input(self)` — L262–276

### `deploy/accounts/test_accounts.py`

SHA256: `b5c9d48e4b3bbb60bbfc606f1ab7915f4619168c8f7ae5265a7f819dda4ff3cd`

- `fixture(role='prop', login='1')` — L8–9
- `Contracts` — L11–145
- `Contracts.test_validated_profile_and_projection(self)` — L12–14
- `Contracts.test_disabled_profile_removes_terminal_assignment(self)` — L15–16
- `Contracts.test_profile_rejects_unprotected_or_investor(self)` — L17–20
- `Contracts.test_bridge_drift_fails_closed(self)` — L21–23
- `Contracts.test_explicit_demo_authorization_required(self)` — L24–28
- `Contracts.test_identity_change_invalidates_credential_binding(self)` — L29–32
- `Contracts.test_hidden_input_requires_tty_before_prompt(self)` — L33–36
- `Contracts.test_encryption_uses_stdin_never_argv(self)` — L37–42
- `Contracts.test_encryption_error_is_redacted(self)` — L43–47
- `Contracts.test_atomic_update_preserves_other_account_and_permissions(self)` — L48–54
- `Contracts.test_atomic_rejects_symlink(self)` — L55–59
- `Contracts.test_role_credential_ids_are_distinct(self)` — L60–61
- `Contracts.test_runtime_forbids_root(self)` — L62–64
- `Contracts.test_unloaded_unit_does_not_block_initial_start(self)` — L67–71
- `Contracts.test_native_error_code_is_reported_without_message(self)` — L72–77
- `Contracts.test_os_error_message_is_not_exported(self)` — L78–79
- `Contracts.test_terminal_lifecycle_uses_credential_backed_cli_without_secret_arguments(self)` — L82–109
- `Contracts.test_run_terminal_uses_explicit_managed_start_not_autostart(self)` — L111–121
- `Contracts.test_start_intentional_skip_is_reported_as_failure_not_success(self)` — L123–134
- `Contracts.test_stop_start_unit_is_role_scoped(self)` — L136–145
- `ReadOnlyAuditTests` — L152–213
- `ReadOnlyAuditTests.harness(self, master=True)` — L153–160
- `ReadOnlyAuditTests.test_market_reads_delegate_to_base_worker_without_history(self)` — L161–164
- `ReadOnlyAuditTests.test_probe_forces_explicit_login_and_adds_margin_fields(self)` — L165–168
- `ReadOnlyAuditTests.test_persistent_worker_reuses_authenticated_identity(self)` — L169–172
- `ReadOnlyAuditTests.test_reconnect_generation_requires_explicit_login(self)` — L173–178
- `ReadOnlyAuditTests.test_new_password_forces_new_explicit_login(self)` — L179–181
- `ReadOnlyAuditTests.test_investor_permission_is_rejected(self)` — L182–184
- `ReadOnlyAuditTests.test_login_failure_is_not_cached(self)` — L185–188
- `ReadOnlyAuditTests.test_configuration_adds_tick_and_spread_without_claiming_offset(self)` — L189–191
- `ReadOnlyAuditTests.test_fast_snapshot_avoids_symbol_inventory(self)` — L192–203
- `ReadOnlyAuditTests.test_windows_adapter_rejects_order_operations(self)` — L204–208
- `ReadOnlyAuditTests.test_transport_rejects_orders_before_spawning_worker(self)` — L209–213
- `LifecycleGuard` — L218–250
- `LifecycleGuard.test_observer_respects_manual_stop(self)` — L219–231
- `LifecycleGuard.test_expected_identity_forwarded(self)` — L232–250
- `ProbeDiagnosticTests` — L253–263
- `ProbeDiagnosticTests.test_verify_preserves_only_allowlisted_failure(self)` — L254–263

### `deploy/accounts/test_catalogue_v2.py`

SHA256: `aa97356298472f51d57655e7a4bfb679128dd39a97f5b78883108cab9891e256`

Role-free management fixtures; no broker calls, root access or real credential.

- `CatalogueTest` — L14–177
- `CatalogueTest.setUp(self)` — L15–33
- `CatalogueTest.call(self, action, **kw)` — L35–36
- `CatalogueTest.add(self, login='90001', server='example.invalid', password='private-password')` — L38–40
- `CatalogueTest.slot(self, action, number=None, profile='blue', phase=1, side='prop', revision=None)` — L42–45
- `CatalogueTest.expected(self, n)` — L47–48
- `CatalogueTest.test_profile_model_preference_is_bound_to_matching_slots(self)` — L50–77
- `CatalogueTest.test_external_ciphertext_identity_and_retirement(self)` — L79–101
- `CatalogueTest.test_internal_two_steps_persistence_and_no_broker_binding(self)` — L103–124
- `CatalogueTest.test_slots_revision_and_legacy_protection(self)` — L126–149
- `CatalogueTest.test_migration_existing_profile_identity_preserved(self)` — L151–164
- `CatalogueTest.test_interrupted_registration_never_reuses_id(self)` — L166–168
- `CatalogueTest.test_invalid_operation_and_corrupt_state_fail_closed(self)` — L170–177

### `deploy/accounts/test_install.py`

SHA256: `55871f9c99463364ae5ca968148f9ffdd53ffd8f98cc3655c8022d9a7e2986cf`

- `Installer` — L5–107
- `Installer.test_render(self)` — L6–14
- `Installer.test_startup_settings(self)` — L16–22
- `Installer.test_terminal_lifecycle_uses_fixed_credential_backed_system_units(self)` — L24–55
- `Installer.test_library_directory_created_on_fresh_install(self)` — L57–64
- `Installer.test_private_umask_does_not_hide_helper_parent(self)` — L66–78
- `Installer.test_library_directory_symlink_rejected(self)` — L80–89
- `Installer.test_root_rejected(self)` — L91–93
- `Installer.test_inventory_read_only(self)` — L95–107

### `deploy/accounts/test_model_book.py`

SHA256: `2acfe197429b15fcc0c90b8b9d4289c4a312f4d9783571ea5fdd87db2df09807`

Model configuration and account-reference guards without credentials.

- `ModelTests` — L13–67
- `ModelTests.test_reference_disambiguation(self)` — L14–21
- `ModelTests.test_configuration_only_and_stable_ids(self)` — L23–43
- `ModelTests.test_active_account_guard(self)` — L45–47
- `ModelTests.test_selected_identity_can_only_change_display_name(self)` — L49–67

### `deploy/accounts/test_persistent_service.py`

SHA256: `1e6bd836b21db32bfaf31ae8209abccef29bd014c977ce0b0772753c1e34689b`

- `fixture()` — L9–10
- `ServiceTests` — L12–87
- `ServiceTests.setup_service(self)` — L13–16
- `ServiceTests.test_order_request_rejected_before_bridge(self)` — L17–22
- `ServiceTests.test_binding_drift_rejected_before_query(self)` — L23–27
- `ServiceTests.test_stale_snapshot_fails_explicitly(self)` — L28–31
- `ServiceTests.test_live_query_reuses_worker_and_releases_config(self)` — L32–40
- `ServiceTests.test_observer_reads_orders_without_send(self)` — L41–50
- `ServiceTests.test_engine_market_uses_only_read_operations_and_pending_tick_validation(self)` — L51–72
- `ServiceTests.test_chart_reads_closed_candles_without_requiring_a_current_tick(self)` — L73–84
- `ServiceTests.test_rpc_rejects_order_before_socket(self)` — L86–87

### `deploy/accounts/test_profile_engine.py`

SHA256: `bc1ac3485711e05c260821ce48d8df734b61d2eaa087d7c49bd522e196db83b2`

Owner execution fencing, local runtime settlement and atomic publication.

- `EngineTests` — L17–523
- `EngineTests.setUp(self)` — L18–38
- `EngineTests.action(self, action, **kw)` — L40–42
- `EngineTests.prepare(self)` — L44–45
- `EngineTests.run_to_pass(self)` — L47–69
- `EngineTests.test_pause_control_is_scoped_latched_and_rotated(self)` — L71–99
- `EngineTests.background_fixture(self, prepare=True)` — L101–113
- `EngineTests.test_background_start_pins_config_without_running_inline(self)` — L115–130
- `EngineTests.test_web_launch_requires_root_grant_and_single_revision(self)` — L132–163
- `EngineTests.test_web_launch_never_arms_unapproved_ticket(self)` — L165–172
- `EngineTests.test_background_single_claim_and_dashboard_pause(self)` — L174–208
- `EngineTests.test_background_failed_submit_retains_fence_and_revokes_marker(self)` — L210–219
- `EngineTests.test_background_worker_consumes_and_publishes(self)` — L221–237
- `EngineTests.test_supervisor_exit_stops_entry(self)` — L239–256
- `EngineTests.test_execution_fence_blocks_configuration_and_duplicate_start(self)` — L258–271
- `EngineTests.test_runtime_proof_auto_advances_and_updates_balance(self)` — L273–285
- `EngineTests.test_publication_recovery_after_profile_write(self)` — L287–297
- `EngineTests.test_two_profiles_independent_and_legacy_serialization(self)` — L299–323
- `EngineTests.test_supervisor_per_profile_and_exclusive_maintenance(self)` — L325–342
- `EngineTests.test_credential_runtime_to_core_with_fixture_workers(self)` — L344–400
- `EngineTests.test_broker_root_gate_and_exact_publication_recovery(self)` — L402–448
- `EngineTests.test_scoped_profile_permission_follows_selected_identity(self)` — L450–485
- `EngineTests.test_external_route_stays_blocked(self)` — L487–502
- `EngineTests.test_completed_partial_run_cannot_reset_same_phase(self)` — L504–512
- `EngineTests.test_wrong_result_and_explicit_empty_finish(self)` — L514–523
- `DeploymentSupersessionFenceTests` — L530–561
- `DeploymentSupersessionFenceTests.test_retired_run_requires_completed_exact_successor(self)` — L531–561

### `deploy/accounts/test_profile_plan.py`

SHA256: `16a4fcc1d67b6c8bd755fc982ed342a40b5a0b65de134d158b44954d27dd439c`

Profile/phase management contracts; no service, broker or credentials.

- `ProfileTests` — L11–153
- `ProfileTests.setUp(self)` — L12–18
- `ProfileTests.state(self)` — L20–21
- `ProfileTests.action(self, action, profile='blue', **kwargs)` — L23–26
- `ProfileTests.lock_both(self, profile='blue', phase=1)` — L28–35
- `ProfileTests.test_exact_profiles_and_exclusive_manual_activation(self)` — L37–54
- `ProfileTests.test_prepare_transfer_and_release_account_slots(self)` — L56–86
- `ProfileTests.test_destination_conflict_and_stale_catalogue(self)` — L88–100
- `ProfileTests.test_verified_auto_advance_awaits_slots_and_terminal_completion(self)` — L102–132
- `ProfileTests.test_automatic_move_without_next_slots_is_not_execution_ready(self)` — L134–143
- `ProfileTests.test_changed_bindings_fail_closed_after_restart(self)` — L145–153

### `deploy/accounts/test_start_preflight.py`

SHA256: `fc3ba461597cea8acab440468bc48f074f730b05fd782de86eeb0aededc304b4`

- `StartPreflightTests` — L11–86
- `StartPreflightTests.test_only_known_inactive_role_unit_allows_restart(self)` — L12–21
- `StartPreflightTests.test_owned_accepts_both_named_property_orders(self)` — L23–34
- `StartPreflightTests.test_owned_rejects_missing_duplicate_or_malformed_properties(self)` — L36–53
- `StartPreflightTests.test_owned_requires_helper_exit_and_active_child_cgroup(self)` — L55–60
- `StartPreflightTests.test_owned_delayed_helper_exit(self)` — L62–68
- `StartPreflightTests.test_owned_late_success_rejected(self)` — L70–74
- `StartPreflightTests.test_invalid_role_fails_without_systemctl(self)` — L76–79
- `StartPreflightTests.test_main_requires_exactly_one_inactive_role(self)` — L81–86

### `deploy/accounts/test_switches.py`

SHA256: `fad265d603fb8bcc09c7179012fc648e3678cd1168ec4c995df3a11feec718a5`

No host services or credentials are accessed.

- `SwitchTests` — L10–60
- `SwitchTests.setUp(self)` — L11–19
- `SwitchTests.test_show_without_login(self)` — L21–28
- `SwitchTests.test_runtime_independent(self)` — L30–37
- `SwitchTests.test_boot_only(self)` — L39–43
- `SwitchTests.test_stop_without_profile_or_login(self)` — L45–50
- `SwitchTests.test_invalid_identity_and_failed_state(self)` — L52–60
- `ServiceTests` — L63–70
- `ServiceTests.test_missing_service_is_not_off(self)` — L64–70

### `deploy/accounts/test_watchdog_systemd.py`

SHA256: `f91119ef0a841a8d324505166b8ec831ada0d1fab34e305eee237babc9b31dc8`

Recovery routing remains credential-backed and honours persisted intent.

- `response(data, code=0)` — L11–12
- `unit(state)` — L15–16
- `missing(intent=None)` — L19–22
- `RecoveryRouting` — L25–101
- `RecoveryRouting.test_review_does_not_start(self)` — L26–29
- `RecoveryRouting.test_manual_hold_does_not_start(self)` — L31–35
- `RecoveryRouting.test_recovery_routes_through_correct_helper(self)` — L37–46
- `RecoveryRouting.test_boot_activation_not_mistaken_for_inactive(self)` — L48–52
- `RecoveryRouting.test_exit_three_is_not_accepted_for_arbitrary_output(self)` — L54–59
- `RecoveryRouting.test_busy_read_is_deferred_without_recovery_attempt(self)` — L61–65
- `RecoveryRouting.test_helper_consumes_recovery_budget(self)` — L67–75
- `RecoveryRouting.test_new_boot_requires_persisted_autostart(self)` — L77–84
- `RecoveryRouting.test_final_status_contention_retries_only_read(self)` — L86–93
- `RecoveryRouting.test_busy_mutation_never_retried(self)` — L95–101

### `deploy/accounts/watchdog_systemd.py`

SHA256: `3d79d81c5df26e312ca6421eb9b4961b3acb8449a6f08720fddcd7e90600d742`

Route bounded watchdog recovery through the fixed credential-backed START unit.

- `query(role, action, run=subprocess.run)` — L15–36
- `unit_state(unit, scope, run=subprocess.run)` — L39–50
- `command(role, run=subprocess.run)` — L53–93

### `deploy/accounts/web_account_control.py`

SHA256: `b5660ccd7b3f754ac7fdbf9a5badfc90601587a8a8360df34941b551834186ba`

Fixed, asynchronous broker connection/terminal lifecycle adapter.

- `Blocked` — L27–28
- `need(ok, code)` — L31–33
- `root_path(path)` — L36–39
- `lock()` — L43–49
- `read_job()` — L52–57
- `write_atomic(path, job)` — L60–75
- `receipt_path(request_id)` — L78–84
- `read_receipt(request_id)` — L87–92
- `persist(job)` — L95–99
- `boot()` — L102–103
- `worker_state()` — L106–111
- `validate(request)` — L114–133
- `projection(job)` — L136–145
- `handle(request)` — L148–171
- `get_state(admin, book, unit, user=True)` — L174–184
- `preflight(request, admin, book, engine, catalogue)` — L187–205
- `release(request, admin, book)` — L208–230
- `work()` — L233–275
- `acknowledge()` — L278–295
- `main()` — L298–314
