> RC6 · [RC8 · اندازه‌گیری تأخیر](RC8-LATENCY.md) · [RC7 · راهنمای معاملهٔ دستی](RC7-MANUAL.md) · [راهنمای RC6](RC6-OPERATIONS.md) · [دستور ایجنت بعدی](NEXT-AGENT.md) · [مراحل باز](REMAINING-STAGES.md)

**A2-0026 — v2.0.0 Stable Core:** مرجع اجرایی نامزد `307f41b444d21fe5f189ccdb297b4179bd75e906` (develop/v1.0.1) با CI موفق Simulator contracts `51702064669` و اسناد `51702064741` اعتبارسنجی شد. مالک گزارش نصب کامل تک‌فرمانی روی Ubuntu خام و reboot تازه (boot `e95fc416-e4d4-47c2-b028-22e886eeb1cb`) را ارائه کرد: هر دو ناظر active، احراز هویت DEMO مستقل، `persistent_worker_live`، `stale=false`، `dry_run=true`، `trading_authorized=false`. آزمون audit قیمت `QUOTE_STALE` داد؛ وضعیت حساب جداگانه موفق بود. UTC/offset مستقل و اجرای سفارش هنوز تأیید نشده‌اند. نسخه 2.0.0 فقط شماره نسخه، ادغام launcher و مستندات این مبنا را تثبیت می‌کند؛ runtime معاملاتی تغییر نکرده است. شاهد VPS برای SHA نامزد است، نه نصب جداگانه SHA انتشار. Tag v1.0.0 بدون تغییر می‌ماند.


> سوابق مأموریت‌های قبلی در ادامه تاریخی‌اند؛ وضعیت جاری در A2-0026 مشخص است.

**A2-0020 / v1.0.1 — Fresh Installation:** مرجع پایدار مدیریت v1.0.0 در SHA `f63751e78f150879a6e5803e00bc8ba016f66a47` ثابت است. شاخه توسعه `develop/v1.0.1` برای نصب تک‌فرمانی، WineHQ 11، حساب‌های متنی با رمزگذاری و هماهنگی cold boot است. A2 مسئول توسعه، CI و انتشار؛ مالک پروژه مسئول اجرای نصب روی VPS و ارسال شواهد است. هیچ Tag پایدار قبل از تأیید VPS/reboot ساخته نمی‌شود. [راهنمای نصب](FRESH-INSTALL.md). مطالب مأموریت‌های قبلی شواهد تاریخی هستند.

مسیر bootstrap در install.sh و scripts/fresh_install.sh از runtime.provision مستقل است. account_book.py فقط control plane ادمین را صدا می‌زند؛ watchdog_systemd.py فقط read-only CLI و systemctl ثابت را صدا می‌زند. Wine daemon مشترک در سرویس user مستقل است.


**A2-0004 / 10.1.2-C:** کنترل PID گرم بدون enumeration کامل، احراز دوباره در نسل اتصال جدید، و حفظ receipt نامعلوم. تأیید CI و آزمون زنده A3 مستقل‌اند.

[مرحلهٔ 10.1.2-B — هماهنگی شروع ترمینال](STARTUP-COORDINATION.md): تحویل میانی A2-0003 روی fix/rc9-startup-coordination؛ تأیید CI و آزمون زنده A3 جداگانه لازم است. مرحله ۶ حفظ شده و ناقص است.

[مرحلهٔ ۶، Replay آفلاین سه فاز](THREE-PHASE-SIMULATION.md) تحویل جزئی است؛ مدل قیمت، اجرای دوطرفهٔ مستقل و تأیید کامل مرحله باز است. هیچ ارتباطی با Broker ندارد.

CLI → simulation → simulation_policy (phase_policy)، simulation_store (SQLite مستقل)، simulation_report (خواندنی). هیچ وابستگی Bridge یا Store عملیاتی ندارد؛ مشاهدهٔ بسته‌شدهٔ مصنوعی به Ledger معاملاتی منتقل نمی‌شود.

[مرحلهٔ ۵، کلیدهای ناظر و مقایسهٔ نصب](RC9-ACCOUNTS.md) در آزمون آفلاین بررسی شد. پیش از نصب روی VPS از install.py check استفاده کنید.

در deploy/accounts، manager.main به switches.control نقش و حالت را می‌دهد. inspect_service فقط LoadState، ActiveState و UnitFileState را می‌خواند. کنترل تحت config_lock انجام می‌شود. نصب‌کننده با compare_files فقط مقصدهای render را گزارش می‌کند. test_switches.py و test_install.py مستقل از بروکرند.


[مرحلهٔ ۴، پایش مستقل ترمینال](terminal-lifecycle.md) در آزمون آفلاین تأیید شد. تایمرها پیش‌فرض خاموش‌اند. پیش از فعال‌سازی، وضعیت سرویس‌های کاربر و مالکیت هر دو نقش را روی VPS بررسی کنید.

CLI → bridge/watchdog.py → Terminals.inspect و start_locked. قفل‌ها و هویت در bridge/terminals.py و بودجهٔ تلاش در Store نگهداری می‌شوند. ops/services.py فایل timer را هم نصب می‌کند. ObserverBridge در deploy/accounts/credential_run.py پیش از هر درخواست خواندنی، قصد توقف را زیر قفل بررسی می‌کند. آزمون‌های test_watchdog.py به Worker ساختگی محدودند.


[بررسی تسویه و پایان زنجیرهٔ ناموفق، بخش ۷](RC6-OPERATIONS.md) با phase resolve اضافه شد. فقط رد قطعی دوطرفه یا جبران تأییدشده با رد قطعی طرف مقابل قابل بایگانی است. آزمون روی بروکر باز است.

CLI → units/resolution.py → Chain و Lane. تابع receipt رسید دو لایه را تطبیق می‌دهد. review قفل جفت را نگه می‌دارد و فقط status، probe و exposure می‌خواند. در ثبت صریح، state و نسل توقف داخل تراکنش دوباره بررسی می‌شوند. tracking گزارش resolution را مستقل از settlement نمایش می‌دهد. تست‌ها در tests/test_resolution.py هستند.


[ادغام ابزار حساب‌ها](RC9-ACCOUNTS.md) — شاهد دو دمو مربوط به RC9.1 میزبان است. نصب مجدد، تست متصل RC9.2 و تأیید چهار مسیر سفارش بازند.

> در RC4 [انتخاب مستقل حالت حساب‌ها](account-dry-run.md) به phase chain اضافه شد. رفتار قدیمی در غیاب --account-modes و --paper-only حفظ می‌شود.

> به‌روزرسانی RC2 — [گزارش مستقل و زنجیرهٔ آزمایشی](chain-tracking.md) اضافه شد. توضیحات قدیمی دربارهٔ نبود اتصال فاز به Pair مربوط به نسخه‌های قبلی است. تأیید عملی روی دمو باقی است.

# معماری و مرز واحدها

**A2-0007:** [Time Manager](TIME-MANAGER.md) روی شاخهٔ مستقل؛ ورود جدید نیازمند UTC evidence و offset validation تازه است. شواهد عملی A3 و مجوز ادغام/استقرار هنوز بازند. `bridge/time_policy.py` مستقل از I/O، `clock_observation.py` تزریق wall/monotonic/boot، `time_manager.py` تنظیم و cache SQLite، Bridge/Worker مصرف‌کننده در مرز dispatch؛ Chain فقط قبل از تصمیم ورود جدید.
**A2-0006:** [Terminal Desired State](TERMINAL-DESIRED-STATE.md) در شاخهٔ مستقل توسعه یافته؛ ادغام در توسعه انجام شد و استقرار مجاز نیست. وضعیت مطلوب و policy هر مسیر از ownership و وضعیت واقعی جداست. `bridge/terminal_policy.py` منطق خالص، `bridge/desired_state.py` ذخیرهٔ SQLite، `Terminals` هماهنگی زیر قفل همان مسیر؛ startup و watchdog مصرف‌کنندهٔ سیاست هستند.


۸ واحد، ۱۴ مسئولیت ماژولی. در v0.1 مرزها در Package و CLI مستقل‌اند؛ سرویس‌های شبکه‌ای جدا ایجاد نشده‌اند. هیچ واحدی برای فراخوانی واحد دیگر Shell اجرا نمی‌کند.

| واحد | مسئولیت‌های ماژولی | وضعیت فعلی |
|---|---|---|
| MT5 | Terminal Manager، Trade Executor، Position Manager | Simulator، Bridge اجرایی Broker و چرخهٔ فرایند Terminal |
| Account | Account Manager، Terminal Assignment، Account Monitor | مدیریت حساب، تخصیص Broker، Status و پایش دوره‌ای از CLI |
| Strategy | Strategy Engine | Registry نسخه‌دار، Plan و Runner مستقل؛ Signal ورودی صریح |
| Risk & Rules | Risk Manager، Personal Guard | دروازهٔ ورود Simulator و BrokerRisk؛ Guard دوره‌ای خروج حساب در MT5 |
| Phase | Phase Manager | چرخهٔ پایهٔ پایدار |
| Trade Coordination | Pair Coordinator | ورود ترتیبی V1 و ورود موازی با ناظر مستقل V2 |
| Data | Data Storage، Event Logger | SQLite، تراکنش، رویداد و تنظیمات اتمیک |
| Interface | Dashboard | Snapshot JSON |

```mermaid
flowchart TD
  CLI[trade CLI] --> Account[Account Unit]
  CLI --> Strategy[Strategy Unit]
  CLI --> Phase[Phase Unit]
  CLI --> Pair[Pair Coordinator]
  CLI --> Risk[Risk Unit]
  CLI --> MT5[MT5 Unit]
  CLI --> Data[Data Unit]
  CLI --> Dashboard[Interface Unit]
  Strategy -. Signal contract .-> Pair
  Phase -. Phase state contract .-> Pair
  Pair --> MT5
  MT5 --> Risk
  MT5 --> Account
  MT5 --> Simulator
  Simulator --> TerminalA[Sim Terminal A]
  Simulator --> TerminalB[Sim Terminal B]
  Account --> Data
  Pair --> Data
  MT5 --> Data
  Dashboard --> Data
```

خط‌چین‌ها قراردادهای اتصال آینده هستند؛ Signal و Phase در v0.1 به‌طور خودکار Pair را Trigger نمی‌کنند. Risk در خود مسیر اجرا بررسی می‌شود، از جمله اجرای مستقیم CLI. منطق Pair داخل MT5 نیست. نگهداری فرایند فیزیکی Terminal با MT5 و مالکیت رابطهٔ حساب/Terminal با Account است.

Store یک زیرساخت مشترک در همین فرایند است؛ SQL ماژول‌ها در این مرحله روی SQLite مشترک اجرا می‌شود. تفکیک Repository/Service و ذخیره‌سازی مستقل نیاز به مهاجرت و قرارداد جدید دارد و انجام نشده است. Account/Pair برای محافظت از تخصیص‌ها به State ذخیره‌شده وابسته‌اند.

Worker و Transport موجود به Package bridge منتقل شده‌اند. Bridge برای هر Terminal اتصال ماندگار، قفل و رسید پایدار دارد. CLI وضعیت، موقعیت‌ها و Exposure را به آن مسیریابی می‌کند. مسیر عمومی اجرای OrderIntent روی Broker به BrokerExecutor متصل است و BrokerRisk با زیان برآوردی تابع order_calc_profit و بودجهٔ حساب کار می‌کند. نوع حساب ورودی اطلاعاتی است و شرط Demo در مسیر Worker حذف شده است.

## مدیریت Broker در نسخهٔ 0.4

BrokerAccounts مالک متادیتای حساب و رابطهٔ تخصیص است. Settings فایل JSON نسخه‌های قبلی را با قفل مشترک/انحصاری و نوشتن اتمیک مدیریت می‌کند. رمز فقط مرجع محیطی دارد. Terminal Registry نام را به مسیر نصب موجود مرتبط می‌کند. چرخهٔ فرایند Terminal در MT5 Unit پیاده شده است. وضعیت و توقف از PID، زمان ایجاد، مسیر executable و runtime استفاده می‌کنند.

```mermaid
flowchart TD
  CLI[trade account / mt5 terminal] --> Accounts[BrokerAccounts]
  Accounts --> Settings[Settings / atomic JSON]
  Accounts --> Exposure[Bridge exposure / probe]
  Accounts --> Ledger[Broker request ledger]
  Execution[BrokerExecutor] --> SharedConfig[Shared configuration lock]
  SharedConfig --> Settings
  Execution --> Risk[BrokerRisk]
  Execution --> Bridge[Persistent Bridge]
  Bridge --> Worker[Windows Python Worker]
  Worker --> Terminal[Assigned MT5 Terminal]
```

فهرست حساب‌ها و Terminalها متادیتا را می‌خواند. بررسی اتصال و Exposure از Bridge مشترک استفاده می‌کند. تغییر متادیتا هنگام وجود درخواست نامشخص، موقعیت باز یا Pending order رد می‌شود. Status پایش یک‌باره است. Monitor دوره‌ای با خروجی JSON Lines و Snapshot پایدار اضافه شده است.


## چرخهٔ Terminal در نسخهٔ 0.5

Terminals در سمت Linux مالکیت و وضعیت عملیات را در terminal_processes ذخیره می‌کند. عملیات Win32 از همان Windows Python پیکربندی‌شده عبور می‌کند. WindowsProcesses فرایند را بر اساس مسیر دقیق پیدا می‌کند و پیش از توقف، PID و Creation time را دوباره از Handle بررسی می‌کند. همهٔ عملیات lifecycle با قفل Executor و Terminal هماهنگ‌اند. Status به معنی زنده‌بودن فرایند است و تأیید اتصال Broker محسوب نمی‌شود.

شروع یا توقف بی‌پاسخ، نتیجهٔ قطعی گزارش نمی‌شود. شروع تکراری در حضور فرایند جدیدی ایجاد نمی‌کند و مالکیت فرایند موجود را خودکار تغییر نمی‌دهد. adopt انتخاب صریح برای مدیریت فرایند مشاهده‌شده است. reset فقط پس از مشاهدهٔ فهرست خالی فرایندها، وضعیت مالکیت را پاک می‌کند و Ledger معاملات را تغییر نمی‌دهد.


## پایش حساب در نسخهٔ 0.6

Monitor چرخهٔ خواندن حساب‌ها را در Account Unit اجرا می‌کند. Snapshotهای اخیر در monitor_samples ذخیره می‌شوند. هر حساب برنامهٔ تلاش مجدد مستقلی دارد. خطا دادهٔ موفق قبلی را با دادهٔ جدید جایگزین نمی‌کند و stale=true برمی‌گرداند. تغییر هویت، تخصیص، مرجع رمز یا runtime موجب استفاده‌نشدن از Cache قبلی می‌شود.

Workerهای سالم بین چرخه‌ها استفادهٔ مجدد می‌شوند. قفل فایل تنظیمات فقط هنگام بررسی هر چرخه نگه داشته می‌شود و در فاصلهٔ انتظار آزاد است. پایش روی همان قفل Executor، قصد start/stop را دوباره بررسی می‌کند تا stop هم‌زمان با initialize خنثی نشود. توقف ثبت‌شده، نتیجهٔ شروع نامشخص و توقف ناقص پایش را paused می‌کنند. start یا adopt صریح می‌تواند پایش را از چرخهٔ بعدی ادامه دهد. هیچ مسیر سفارش در Monitor فراخوانی نمی‌شود.

## Guard خروج در نسخهٔ 0.7

Guard در Risk & Rules، فرایند CLI مستقل `risk guard-watch` دارد. ورودی آن حساب و آستانه‌های صریح زیان/سود است. Guard از Ledger ورودهای تأییدشده و مشاهدهٔ تازهٔ Worker استفاده می‌کند و برای خروج، BrokerExecutor.close را فراخوانی می‌کند. مسیر خروج از بررسی ریسک ورود مستقل است. Worker آستانه را دوباره پیش از ارسال خروج بررسی می‌کند. Cache واحد Account در این تصمیم دخالت ندارد.

Monitor فقط خواندنی باقی است. Guard از همان قرارداد قصد start/stop، قفل Executor و رسیدهای پایدار استفاده می‌کند. خروج نامشخص حلقه را متوقف می‌کند و خودکار تکرار نمی‌شود. Guard نقش Prop/Personal را تحمیل نمی‌کند و بر حساب دیگری اثر نمی‌گذارد. مدیریت روز معاملاتی و قوانین کامل Two Sides هنوز پیاده نشده‌اند.

## قوانین روزانه در نسخهٔ 0.8

DailyGate در Risk & Rules، Policy هر حساب را از Settings می‌خواند. عملیات risk_day در Worker، History و Equity تازه را جمع‌آوری می‌کند. daily_math محاسبات مستقل از Linux/Windows دارد و همراه Worker در Windows Python بارگذاری می‌شود. مرجع مالی و Latch روز در Data Store، بر اساس login/server و بازهٔ روز ذخیره می‌شوند. BrokerExecutor هم بررسی میزبان و هم بررسی نهایی Worker را به مسیر ورود متصل می‌کند. مسیر Close و Guard از این Gate عبور نمی‌کنند. مدل مبتنی بر Balance آغاز روز است؛ قواعد اختصاصی Prop firm و Phase به‌طور ضمنی فرض نمی‌شوند.

## Strategy در نسخهٔ 0.9

StrategyEngine مالک Registry و تولید StrategyPlan است. StrategyRunner مالک رسید مستقل سیگنال و Dispatch است؛ عملیات معاملاتی را به Executor موجود تفویض می‌کند. Single روی هر دو Backend اجرا می‌شود و Pair فقط در Simulator به هماهنگ‌کنندهٔ موجود می‌رسد. Data Store جدول strategy_runs را کنار Ledger همان Backend نگه می‌دارد. Evaluate مستقل از Store/Bridge است. این موتور دریافت سیگنال صریح را پیاده می‌کند؛ تولید سیگنال بازار و انتقال کامل الگوریتم Legacy باقی است.

## انتقال سیگنال Legacy در نسخهٔ 0.10

legacy_m1 توابع خالص parse/build/signal و Session مرجع را نگه می‌دارد. legacy_signals یک Snapshot ورودی و قالب سفارش را به درخواست استاندارد Strategy تبدیل می‌کند. generate مستقل از Data Store و Bridge است؛ run-generated خروجی را به StrategyRunner می‌دهد. source در رسید حفظ و پیش از Dispatch از نظر جهت، تازگی و Session دوباره بررسی می‌شود. Data feed آنلاین و سیاست حجم/TP فاز در این لایه ادغام نشده‌اند.

## هستهٔ Phase در نسخهٔ 0.11

phase_policy محاسبات خالص حجم، TP، حد توقف و گزارش نقدی/فرضی را نگه می‌دارد. Phase دفتر اختیاری اپراتور را با Configure، Record تراکنشی، Next day و Archive در Data Store مدیریت می‌کند. تنظیمات قبلی بدون Configure حفظ می‌شوند. Evaluate مستقل از Store/Bridge است و Preview دستور معامله نمی‌سازد. این دفتر به هویت حساب یا رسید Broker متصل نشده و broker_verified=false دارد؛ Pair Coordinator آینده باید نتایج قطعی و تخصیص حساب را به آن متصل کند.

## Pair V2 و Release Candidate 1

Coordinator در units/coordinator.py وضعیت جفت مستقل را در states ذخیره می‌کند. Lane مالک thread، Store و Bridge است. preflight و dispatch موازی روی دو Lane انجام می‌شوند. BrokerExecutor همچنان مرجع Risk و رسیدهای کارگزار است. watch-v2 برای خروج دنبال‌کننده و Recovery فراخوانی می‌شود. قرارداد و محدودیت‌ها در [راهنمای RC](release-candidate.md) ثبت شده‌اند.

## تنظیم تمرین هر حساب در RC3

[راهنمای کاربری](account-dry-run.md) شامل فرمان‌ها، محدودیت‌ها و معنای فیلدهای مقایسه است. BrokerAccounts.dry_run تنظیم را زیر قفل فایل مدیریت می‌کند. settings.validate مقدار غیر Boolean را رد می‌کند. client.Bridge.request جلوی open و close را قبل از ثبت درخواست می‌گیرد. executor.entry و StrategyRunner پیش از رزرو به بررسی تغییر حالت می‌دهند. Coordinator.run با یک حساب محافظت‌شده هر دو طرف را بررسی می‌کند. Preview.check تنها با --save زیر کلید preview:ID طرح را ثبت می‌کند. Preview.compare هویت تخصیص و تیکت باز را کنترل می‌کند. دفتر زنجیره از این داده تغذیه نمی‌شود. تست مستقل tests/test_account_preview.py را هنگام تغییر این مسیر اجرا کنید.

## استقرار مستقل RC5

فرمان mt5-admin بیرون از هشت واحد معاملاتی است. ops.admin به runtime، services، snapshot و contracts وابسته است. runtime تنها از bridge.settings تنظیمات می‌گیرد. services و snapshot فقط کتابخانهٔ استاندارد را مصرف می‌کنند. مدیر سرویس، CLI را از طریق فایل واحد systemd اجرا می‌کند. مسیر نصب به اجرای سفارش وابستگی ندارد. [قرارداد عملیات](ubuntu-operations.md)

## مرزهای RC6

PropController و PersonalController فقط از LegController و ابزارهای همان نقش استفاده می‌کنند. تصمیم بین حساب‌ها در pair_supervisor.decide خارج از کنترلرهاست. خروجی Decision در Coordinator به درخواست کنترلر تبدیل می‌شود. کنترلرها به ناظر یا به یکدیگر وابسته نیستند. ناظر اتصال MT5 و دسترسی به دادهٔ پایدار ندارد. [نمودار و مثال‌ها](RC6-OPERATIONS.md)

## RC7

CLI از bridge.manual به manual_policy و manual_ledger متصل است. مجوز خواندن فقط شامل manual_quote، manual_positions و manual_history است. مسیر گزارش مستقل از Bridge با کلید دفتر دستی و snapshot محلی کار می‌کند. هیچ تصمیم جفت یا تسویه‌ای به این دفتر وابسته نیست.

## RC8

زمان‌سنجی در units/latency.py به کتابخانهٔ استاندارد محدود است. لایهٔ پایین فقط مدت را ثبت می‌کند. کنترلرها به آمار یا اجرای طرف دیگر دسترسی ندارند. قفل محلی نویسندگان فقط تراکنش دو Lane همان هماهنگ‌کننده را مرتب می‌کند. قفل فایل، BEGIN IMMEDIATE، WAL و کنترل هویت همچنان برقرارند. مسیر آماری از report_snapshot بدون Worker می‌خواند.

RC9 uses scripts/rc9_preflight.py → Bridge, terminal_control and terminal_key. It only requests probe, configuration and exposure and never authorizes execution.
