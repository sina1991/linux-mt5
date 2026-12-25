# Linux-MT5 — v2.0.0 Stable Core

پلتفرم ماژولار مدیریت دو ترمینال مستقل MT5 روی Linux، با CLI، Account Book، ناظر مستقل، Watchdog، Time Manager و شبیه‌ساز.

## نصب کامل روی VPS خام

Ubuntu 24.04 LTS (amd64)، systemd و SSH تعاملی با root. تنها دستور نصب (curl باید برای دریافت اولیه موجود باشد):

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/sina1991/linux-mt5/main/install.sh)
```

launcher پایدار به tag `v2.0.0` اشاره می‌کند. ابتدا رمز کاربر `linux-mt5`، سپس دو فرم Nano برای PROP و PERSONAL باز می‌شوند:

```text
Name     : ""
Server   : ""
Login    : ""
Password : ""
```

Ctrl+X، Y، Enter. رمزها رمزگذاری می‌شوند؛ نصب headless، پیش‌نیازها و تأیید اتصال خودکارند، بدون VNC. نصب تازه به معنی مجوز معامله نیست. برای میزبان موجود از [ارتقای هماهنگ](docs/COORDINATED-DEPLOYMENT.md) استفاده کنید؛ اجرای مجدد نصب خام یا تغییر account-book جایگزین ارتقای کنترل‌شده نیست.

## نسخه‌ها و وضعیت

| نسخه | نقش |
| --- | --- |
| [v1.0.0](https://github.com/sina1991/linux-mt5/releases/tag/v1.0.0) | مرجع تاریخی Management Release؛ ثابت |
| v2.0.0 | Stable Core؛ هسته مدیریت DEMO و نصب تک‌فرمانی |
| v2.1.x | CLI واحد `mt5`؛ توسعه بعدی |
| v2.2.x | داشبورد سبک؛ پس از تثبیت CLI |

**A2-0026 — v2.0.0 Stable Core:** مرجع اجرایی نامزد `307f41b444d21fe5f189ccdb297b4179bd75e906` (develop/v1.0.1) با CI موفق Simulator contracts `51702064669` و اسناد `51702064741` اعتبارسنجی شد. مالک گزارش نصب کامل تک‌فرمانی روی Ubuntu خام و reboot تازه (boot `e95fc416-e4d4-47c2-b028-22e886eeb1cb`) را ارائه کرد: هر دو ناظر active، احراز هویت DEMO مستقل، `persistent_worker_live`، `stale=false`، `dry_run=true`، `trading_authorized=false`. آزمون audit قیمت `QUOTE_STALE` داد؛ وضعیت حساب جداگانه موفق بود. UTC/offset مستقل و اجرای سفارش هنوز تأیید نشده‌اند. نسخه 2.0.0 فقط شماره نسخه، ادغام launcher و مستندات این مبنا را تثبیت می‌کند؛ runtime معاملاتی تغییر نکرده است. شاهد VPS برای SHA نامزد است، نه نصب جداگانه SHA انتشار. Tag v1.0.0 بدون تغییر می‌ماند.

**نقشه توسعه مصوب:** v2.0.0 هسته مدیریت پایدار؛ `develop/v2.1` برای CLI واحد `mt5` و مدیریت مستقل حساب، مدل، استراتژی، وضعیت و گزارش با قراردادهای نسخه‌دار؛ v2.1.0 پس از CI و آزمون عملی؛ `develop/v2.2` پس از آن برای داشبورد سبک مبتنی بر همان Core، بدون Web/VNC در مسیر اجرا. مرز هر ماژول، Worker مستقل هر حساب، قفل و رسید پایدار، کنترل ریسک و زمان و fail-closed حفظ می‌شوند. تاخیر داخلی از شبکه/بروکر جدا با P50/P95/P99/Max و CPU/RSS سنجیده شود؛ هیچ ادعای latency واقعی سفارش بدون شاهد.

[راهنمای نصب](docs/FRESH-INSTALL.md) · [دستورهای فعلی و مستندات](docs/AGENT_HANDBOOK.md) · [وضعیت پروژه](docs/PROJECT_STATE.md) · [مراحل بعد](docs/REMAINING-STAGES.md)

مسیرهای محدود `--resume-accounts` و `--repair-boot` فقط برای نصب نیمه‌تمام قدیمی A2-0023 هستند و همان SHA نامزد قبلی را دریافت می‌کنند. برای نصب سالم استفاده نشوند.

## سوابق تاریخی توسعه

مطالب پایین شواهد تاریخی مأموریت‌ها هستند؛ وضعیت فعلی بالا بر آنها مقدم است.

**A2-0025 — رفع توقف راه‌اندازی پس از reboot:** در میزبان آزمون، Wine و Python آماده بودند اما هر دو START helper با TERMINAL_BUSY خارج شدند و رسید جاری بدون پردازه باقی ماند. کنترل status خواندنی پس از START اکنون در بازه محدود به قفل فرصت می‌دهد؛ شروع و بازیابی mutation تکرار نمی‌شوند. Watchdog اکنون missing معتبر با exit 3 را می‌پذیرد و واحد activating را inactive تلقی نمی‌کند. آزمون واقعی reboot اصلاح هنوز باز است.

**A2-0024 — ادامه ثبت حساب:** در آزمون زنده SHA `b559490160ed3063bc0f1b51e31e80774b8c4204` نصب Wine11، Python و دو slot انجام شد. نخستین اتصال PROP هنگام نصب ناموفق و سپس با هویت صحیح احراز شد. تلاش ادامه خطای BRIDGE_CONFIG داد؛ دو مسیر محیط CLI متغیرهای Bridge و State را نداشتند. اصلاح محیط، انتظار محدود اتصال با گزارش علت مجاز و ادامه دو رکورد اولیه بدون ورودی مجدد اضافه شد. PERSONAL، اجرای کامل نصب اصلاح‌شده و reboot هنوز تأیید نشده‌اند.

**A2-0023 — فرم اولیه و نصب کم‌صدا:** تمام ورودی‌های Linux و دو فایل Nano قبل از نصب سنگین دریافت می‌شوند؛ نام Unicode، رمز و Login اعتبارسنجی می‌شوند؛ رمز فقط در /run و سپس ciphertext نگهداری می‌شود. انتخاب حساب بدون prompt دیرهنگام، درصد پیشرفت مرحله‌ای و log خصوصی اضافه شد. شواهد VPS واقعی همچنان بازند.


```bash
bash <(curl -fsSL https://raw.githubusercontent.com/sina1991/linux-mt5/main/install.sh)
```


**A2-0022 — نصب یک‌فرمانی:** تلاش 824f666 در mt5-vendor-setup با کد 1 متوقف شد، با وجود WINDOWS_OK. بررسی PE چهار فایل مستقل از exit code، استفاده از استخراج معتبر قبلی و ادامه pre-account همان VPS اضافه شد. دستور عمومی main/install.sh بدون پارامتر است؛ SHA در launcher پین می‌شود. اجرای عملی روی VPS هنوز تأیید نشده است.


**A2-0021 — اصلاح Provision:** نخستین آزمون VPS نامزد a69964d پس از نصب وابستگی‌ها و CLI، در Provision متوقف شد. Wine 9 فقط برای استخراج MT5 در prefix ایزوله و WineHQ 11 برای محیط اصلی استفاده می‌شود؛ ادامه نصب نیمه‌تمام تنها قبل از ایجاد حساب‌ها و حالت پروژه مجاز است. علت دقیق خروج Wine و نتیجه اجرای اصلاح روی VPS هنوز تأیید نشده است.


**A2-0020 / v1.0.1 — Fresh Installation:** مرجع پایدار مدیریت v1.0.0 در SHA `f63751e78f150879a6e5803e00bc8ba016f66a47` ثابت است. شاخه توسعه `develop/v1.0.1` برای نصب تک‌فرمانی، WineHQ 11، حساب‌های متنی با رمزگذاری و هماهنگی cold boot است. A2 مسئول توسعه، CI و انتشار؛ مالک پروژه مسئول اجرای نصب روی VPS و ارسال شواهد است. هیچ Tag پایدار قبل از تأیید VPS/reboot ساخته نمی‌شود. [راهنمای نصب](docs/FRESH-INSTALL.md). مطالب مأموریت‌های قبلی شواهد تاریخی هستند.


**A2-0012 / Final validation:** شاخهٔ `feat/final-validation` اکنون مدل Replay قیمت‌محور سه‌فاز schema 2.0 و stress harnessهای ۱k/۱۰k برای Pair Simulator را در کنار credential-backed systemd start/stop دارد. این قابلیت‌های جدید صرفاً آفلاین و مصنوعی‌اند؛ CI روی SHA `4145e356934b676d0d3a69d7329f7ffda55aaa18` (run `51604396773`) و تولید مستندات (run `51604396880`) سبز شده‌اند. اعتبارسنجی زندهٔ VPS/UTC و مجوز A1/A3 هنوز شرط انتشار است. هیچ معامله یا استقرار زنده اجرا نشده است.

**A2-0008 / Stage 8:** Time Manager با مجوز A1 در Development ادغام شد (`07f7ce844eae6226fd8d1835de88eefe39edbd9d`). مدیریت نصب هماهنگ، migration و rollback روی شاخهٔ مستقل `feat/coordinated-deployment` در حال آزمون است؛ [راهنما](docs/COORDINATED-DEPLOYMENT.md). هیچ استقرار VPS، ورود معامله یا ادغام شاخهٔ جدید مجاز نیست.


**A2-0007 / 10.1.11 — Time Manager:** توسعه روی شاخهٔ مستقل `feat/time-manager`؛ [راهنمای زمان](docs/TIME-MANAGER.md). قرارداد tick_offset_minutes مستقل هر حساب، مشاهده UTC با شاهد مستقل و TTL، نمونه‌های advancing tick و کنترل fail-closed ورود جدید اضافه شده‌اند. عدد 120 فقط نامزد تنظیم اولیه است؛ UTC مطلق VPS و قرارداد timestamp واقعی Broker هنوز به تأیید A3 نیاز دارند. ادغام و استقرار غیرمجاز؛ Stage 6 ناقص و A2-0006 با تأیید A1 در شاخهٔ توسعه به صورت fast-forward تا `bc0937141aee15b5476fe5b75e11d390b8a49662` ادغام شد.
**A2-0006 — Terminal Desired State:** شاخهٔ مستقل `feat/terminal-desired-state` دارای سیاست مستقل enabled، desired_running، autostart، watchdog_recovery و hold محدود به Boot ID در کنار receipt هویت فرایند است. توقف CLI پیش‌فرض دائمی است؛ توقف موقت و ExecStop سرویس قصد دائمی را تغییر نمی‌دهند. بدون سیاست صریح راه‌اندازی خودکار یا اتصال ناظر مجاز نیست. [راهنما](docs/TERMINAL-DESIRED-STATE.md). ادغام انجام شد. استقرار به مجوز A1 و اعتبارسنجی زنده A3 نیاز دارد؛ Stage 6 و Clock Health خارج از دامنه‌اند.


**A2-0005 / 10.1.2-D — وضعیت مصوب A1:** توسعهٔ Startup Coordination با Fast-forward به `feat/rc9-2-project-standard` پذیرفته شد (مبنای تاییدشده: `b041d7c464e3ad166a042a2fa73d9bbca1742ca5`). اعتبارسنجی آفلاین در [CI استاندارد 51423901587](https://github.com/sina1991/linux-mt5/actions/runs/51423901587) و [تولید مستندات 51423901478](https://github.com/sina1991/linux-mt5/actions/runs/51423901478) موفق بود: 407 آزمون در هر نسخه Python 3.11–3.13، شامل 22 تست Startup و اجرای مجموعهٔ 43 تست آداپتور. تأیید زنده VPS توسط A3 هنوز باز است و استقرار مجاز نیست. Stage 6 شبیه‌سازی ناقص و متوقف است؛ Clock Health صرفاً برنامه‌ریزی شده و آغاز توسعهٔ آن یا ادامهٔ Stage 6 نیازمند مأموریت جداگانه است. این وضعیت بر یادداشت‌های تاریخی مراحل B/C مقدم است.


**A2-0004 / 10.1.2-C:** کنترل PID گرم بدون enumeration کامل، احراز دوباره در نسل اتصال جدید، و حفظ receipt نامعلوم. تأیید CI و آزمون زنده A3 مستقل‌اند.

[مرحلهٔ 10.1.2-B — هماهنگی شروع ترمینال](docs/STARTUP-COORDINATION.md): تحویل میانی A2-0003 روی fix/rc9-startup-coordination؛ تأیید CI و آزمون زنده A3 جداگانه لازم است. مرحله ۶ حفظ شده و ناقص است.

[مرحلهٔ ۶، Replay آفلاین سه فاز](docs/THREE-PHASE-SIMULATION.md) اکنون schema 1.0 و مدل قیمت‌محور schema 2.0 را دارد؛ replay سه‌فاز، spread/slippage، fees، dry-run مستقل PROP/PERSONAL، گزارش و recovery fault cases پیاده‌سازی شده‌اند. همهٔ این مسیرها آفلاین و بدون Broker هستند؛ اعتبارسنجی زندهٔ VPS و مجوز A1/A3 همچنان باز است.

[مرحلهٔ ۵، کلیدهای ناظر و مقایسهٔ نصب](docs/RC9-ACCOUNTS.md) در آزمون آفلاین بررسی شد. پیش از نصب روی VPS از install.py check استفاده کنید.


[مرحلهٔ ۴، پایش مستقل ترمینال](docs/terminal-lifecycle.md) در آزمون آفلاین تأیید شد. تایمرها پیش‌فرض خاموش‌اند. پیش از فعال‌سازی، وضعیت سرویس‌های کاربر و مالکیت هر دو نقش را روی VPS بررسی کنید.


[مرحلهٔ ۳، آزمون زمان ورود و خروج](docs/RC8-LATENCY.md) در شبیه‌ساز اجرا شد. اعتبارسنجی روی MT5 و بررسی تأخیرهای نادر روی VPS باز است.


[بررسی تسویه و پایان زنجیرهٔ ناموفق، بخش ۷](docs/RC6-OPERATIONS.md) با phase resolve اضافه شد. فقط رد قطعی دوطرفه یا جبران تأییدشده با رد قطعی طرف مقابل قابل بایگانی است. آزمون روی بروکر باز است.


آزمون قطع فرایند در چهار نقطه، بازیابی اجرای چندبخشی و حفظ رزرو تا تسویه در [راهنمای بازیابی](docs/RC6-OPERATIONS.md) ثبت شده‌اند. آزمون متصل سفارش و تسویهٔ دستی مغایرت باز است.


[وضعیت](docs/PROJECT_STATE.md) · [دفترچه](docs/AGENT_HANDBOOK.md) · [معماری](docs/ARCHITECTURE.md) · [ماژول‌ها](docs/MODULES.md) · [فایل‌ها](docs/FILE_INDEX.md) · [مراحل](docs/TASKS.md) · [تاریخچه](docs/CHANGELOG.md) · [استقرار](docs/DEPLOYMENT.md) · [تست](docs/TESTING.md)

[ادغام ابزار حساب‌ها](docs/RC9-ACCOUNTS.md) — شاهد دو دمو مربوط به RC9.1 میزبان است. نصب مجدد، تست متصل RC9.2 و تأیید چهار مسیر سفارش بازند.

در استقرار Ubuntu با Wine 9، محدودیت numpy<2 از خطای ucrtbase.crealf جلوگیری می‌کند. ترکیب Windows Python 3.11.9، NumPy 1.26.4 و MetaTrader5 5.0.6231 بدون اتصال حساب import شد.

نصب Ubuntu به Wine32 برای bootstrapper نصب Windows Python نیاز دارد؛ گزینهٔ --ubuntu معماری i386 و wine32:i386 را پیش از ساخت Prefix آماده می‌کند. [جزئیات نصب](docs/ubuntu-operations.md)

[پیش‌بررسی RC9](docs/RC9-DEMO.md) آمادهٔ آزمون است. اتصال دو دمو گزارش شده و آزمون سفارش باز است.


[RC8 · اندازه‌گیری تأخیر](docs/RC8-LATENCY.md) · زمان‌بندی هر طرف، مقایسهٔ اجرای سرد و گرم و گزارش محلی بدون اتصال به ترمینال.

[RC7 · راهنمای معاملهٔ دستی](docs/RC7-MANUAL.md) · مشاهدهٔ اختیاری هر طرف محافظت‌شده، بدون ارسال سفارش و با گزارش سود جداگانه.

[راهنمای RC6](docs/RC6-OPERATIONS.md) · [دستور ایجنت بعدی](docs/NEXT-AGENT.md) · [مراحل باز](docs/REMAINING-STAGES.md)

در جفت‌های جدید V2 با دو حساب اجرایی، SL و TP هر طرف در سفارش خود آن طرف قرار می‌گیرند. در حالت پیش‌فرض independent خروج عادی با SL یا TP به‌تنهایی دستور خروج طرف دیگر نیست. ناظر جفت مسئول تصمیم اضطراری است. آزمون واقعی دو دمو باقی است.

[۷. مراحل پیشنهادی باقی‌مانده برای ایجنت بعدی](docs/REMAINING-STAGES.md) · [نصب و مدیریت Ubuntu در RC5](docs/ubuntu-operations.md)

[تمرین مستقل هر حساب و مقایسه با تیکت دستی](docs/account-dry-run.md)

برای نمایش جهت دستی بدون ارسال سفارش از `trade strategy signal-only --help` استفاده کنید.

نسخهٔ آزمایشی پلتفرم ماژولار CLI برای پروژهٔ Two Sides Trades.

Backend پیش‌فرض Simulator است. Backend مستقل MT5 برای وضعیت، موقعیت‌ها، ورود، خروج و Reconciliation اضافه شده و راهنمای آن در [اتصال MT5](docs/mt5-bridge.md) آمده است. نوع حساب Demo، Real یا Contest انتخاب کاربر است و مانع اجرا نمی‌شود.

فرمان‌های ورود/خروج CLI روی هر دو Backend فعال‌اند. Backend MT5 از تنظیمات risk_percent و مشخصات Broker برای کنترل ریسک استفاده می‌کند. در Backend Simulator فقط سرور ساختگی SIM پذیرفته می‌شود. این محدودیت مدل شبیه‌سازی است و شرط Demo برای Broker نیست.

## گزارش و زنجیره در RC2

[راهنمای phase track و phase chain](docs/chain-tracking.md) · [دفترچهٔ توسعه](docs/AGENT_HANDBOOK.md)

## توسعه نسخه ۱

[راهنمای Release Candidate](docs/release-candidate.md) و [دفترچه جامع ایجنت](docs/AGENT_HANDBOOK.md) نقطه شروع هستند. Pair V2 با سفارش‌های مستقل، اعتبارسنجی موازی، رزرو پایدار و خروج جبرانی اضافه شده است. نسخه هنوز برای دو حساب واقعی تأیید نشده است.

## اجرای سریع

Python 3.11 یا جدیدتر کافی است. اجرای مستقیم از سورس به نصب پکیج نیاز ندارد:

```bash
./trade --help
./trade mt5 health
./trade account health
```

نصب اختیاری CLI در محیط مجازی:

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
trade --help
```

مدیریت حساب و تخصیص Terminal روی Backend MT5 از CLI در دسترس است. [راهنمای حساب‌ها](docs/broker-accounts.md) مراحل راه‌اندازی و فرمان‌ها را توضیح می‌دهد.

فرمان‌های start/status/stop/restart برای فرایند Terminal اضافه شده‌اند. [راهنمای چرخهٔ Terminal](docs/terminal-lifecycle.md) مالکیت فرایند، adopt و رفتار توقف را توضیح می‌دهد.

پایش دوره‌ای با `account watch` و خواندن نتیجهٔ ذخیره‌شده با `account last` اضافه شده‌اند. [راهنمای پایش](docs/account-monitor.md) قرارداد JSON، دادهٔ قدیمی و تلاش مجدد را توضیح می‌دهد.

Guard خودکار با `risk guard-watch` برای Backend MT5 اضافه شده است. این فرایند با آستانه‌های صریح زیان/سود، فقط پوزیشن دارای رسید ورود تأییدشدهٔ همین سیستم را پایش و در صورت رسیدن به آستانه می‌بندد. [راهنمای Guard](docs/risk-guard.md) فرمان‌ها، محاسبهٔ PnL و رفتار قطع ارتباط را توضیح می‌دهد. قوانین روزانهٔ اختیاری هر حساب با `risk daily set/show/status/clear` اضافه شده‌اند؛ [راهنمای قوانین روزانه](docs/daily-risk.md) مبنا و حدود آن را مشخص می‌کند.

موتور پایهٔ Strategy با `strategy list/evaluate/run/status/reconcile` اضافه شده است. ورودی JSON نسخه‌دار از فایل یا stdin، Plan تک‌حساب یا Two Sides می‌سازد. اجرای تک‌حساب به Executor فعلی متصل است؛ اجرای جفت فعلاً در Simulator است. [راهنمای Strategy](docs/strategy-engine.md) قرارداد، رسید و حدود فعلی را توضیح می‌دهد.

الگوریتم‌های Legacy `Immediate` و `Spike` از مرجع ثابت منتقل شده‌اند. `strategy generate` از Snapshot کندل‌های M1 سیگنال و Plan می‌سازد؛ `strategy run-generated` همان خروجی را به Executor موجود می‌رساند. دریافت آنلاین داده و هماهنگی جفت Broker هنوز اضافه نشده‌اند. [راهنمای سیگنال Legacy](docs/legacy-signals.md) قالب داده و شواهد تطبیق را توضیح می‌دهد.

هستهٔ Phase شامل حجم وابسته به بودجه، TP پویا، وضعیت پایان و دفتر مشاهدات پایدار اضافه شده است. `phase evaluate` محاسبهٔ مستقل و `phase configure/record/preview/next-day/archive/history` چرخهٔ دفتر را ارائه می‌کنند. این دفتر سفارش نمی‌فرستد و تأیید Broker نیست؛ [راهنمای Phase](docs/phase-policy.md) قالب و پروفایل‌ها را مشخص می‌کند.

هر هشت واحد از طریق `trade UNIT health` مستقل فراخوانی می‌شوند:
`account`, `mt5`, `strategy`, `risk`, `phase`, `pair`, `data`, `dashboard`.

خروجی فرمان‌ها JSON است. `--json` برای سازگاری پذیرفته می‌شود. راهنمای هر فرمان با `--help` در دسترس است.

## سناریوی کامل شبیه‌سازی

این اعداد فقط Fixture تست هستند. تمام فرمان‌ها از یک مسیر داده استفاده کنند؛ برای تکرار سناریو از مسیر خالی جدید استفاده کنید.

```bash
export LINUX_MT5_HOME="$PWD/.sim-example"
./trade mt5 terminal create T01
./trade mt5 terminal create T02
./trade mt5 terminal start T01
./trade mt5 terminal start T02
./trade account add PROP --login 111111 --server SIM
./trade account add PERSONAL --login 222222 --server SIM
./trade account assign PROP --terminal T01
./trade account assign PERSONAL --terminal T02
./trade account algo PROP enable
./trade account algo PERSONAL enable
./trade account verify PROP
./trade strategy signal --side buy --symbol EURUSD
./trade phase start 1
./trade pair run --account PROP --personal PERSONAL --side buy \
  --symbol EURUSD --volume 0.10 --sl 50 --tp 100 --unit cash \
  --request-id pair-sim-001 --dry-run
./trade pair run --account PROP --personal PERSONAL --side buy \
  --symbol EURUSD --volume 0.10 --sl 50 --tp 100 --unit cash \
  --request-id pair-sim-001
./trade mt5 show --account PROP
./trade pair reconcile pair-sim-001
./trade pair close pair-sim-001
./trade phase stop 1
./trade dashboard show
./trade data events --limit 20
```

## سازگاری با شکل CLI موردنظر سینا

```bash
./trade -account -add PROP -login 111111 -server SIM
./trade -mt5 -terminal -create T01
./trade -mt5 -terminal -assign T01 -account PROP
./trade -mt5 -terminal -start T01
./trade -mt5 -account PROP -algo enable
./trade -mt5 -account PROP -entry buy -symbol EURUSD -volume 0.10 \
  -sl 50 -tp 100 -unit cash --request-id entry-sim-001
./trade -mt5 -account PROP -show
./trade -mt5 -account PROP -close SIM:entry-sim-001 --request-id close-sim-001
```

شکل استاندارد `trade account ...` و شکل سازگار `trade -account ...` به همان کد می‌رسند. سازگاری فقط شامل فرمان‌های بالا و عملیات پیاده‌سازی‌شده است؛ همهٔ فرمان‌های پیشنهادی قبلی هنوز موجود نیستند.

## قابلیت‌ها و حدود Simulator

- نماد EURUSD با قیمت ثابت `1.10000`، ارز حساب USD، اندازهٔ قرارداد 100000 و Tick برابر 0.00001.
- حجم از 0.01 تا 1 لات، با گام 0.01؛ یک موقعیت باز برای هر حساب؛ سقف زیان برآوردی هر ورود ۲٪ Balance شبیه‌سازی‌شده.
- `cash`: مبلغ USD؛ `price`: قیمت مطلق؛ `distance`: فاصلهٔ قیمت، نه pip یا point. این نسخه هر دو SL و TP را در حالت distance پشتیبانی می‌کند.
- قیمت نامنطبق با Tick رد می‌شود؛ قیمت‌ها به‌صورت خاموش گرد نمی‌شوند.
- Equity برابر Balance ثابت است؛ Mark-to-market، Spread، Commission، Swap، Slippage و Margin مدل نشده‌اند. خروج در قیمت ثابت PnL صفر ثبت می‌کند. این موتور Backtest یا ارزیابی سودآوری نیست.
- Phase دارای چرخهٔ پایه و دفتر اختیاری مشاهدات بسته‌شده با هدف‌های ۸/۵/۶، شمارنده و وضعیت پایان است. تغذیهٔ خودکار آن از رسید جفت Broker هنوز اضافه نشده است.
- Strategy دارای سازندهٔ Plan دستی و Two Sides است؛ Immediate/Spike از Snapshot ورودی سیگنال می‌سازند؛ دریافت خودکار دادهٔ آنلاین باقی است. فرمان قدیمی `risk guard` در Simulator فقط تصمیم خروج را ارزیابی می‌کند. حلقهٔ خودکار `risk guard-watch` متعلق به Backend MT5 است و به Fixture قیمت ثابت Simulator تکیه نمی‌کند.
- Pair دو حساب با حجم و مبلغ/فاصلهٔ یکسان و جهت مخالف را اجرا می‌کند. نسبت حجم Personal، سیاست خروج خودکار و رفتار کامل Two Sides هنوز منتقل نشده‌اند. حالت price برای Pair نیاز به دو Bracket جدا دارد و فعلاً رد می‌شود.
- Dashboard در این نسخه Snapshot JSON است، نه Web UI.
- فرمان‌های `connect`, `disconnect`, `modify`, `close-all` و مدیریت رمز عبور برای Backend واقعی هنوز اضافه نشده‌اند.

جزئیات: [معماری](docs/ARCHITECTURE.md)، [قراردادها](docs/contracts.md)، [انتقال زیرساخت موجود](docs/legacy-baseline.md)، [نقشهٔ اجرا](docs/roadmap.md).

## تست

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

تست‌ها روی پوشه‌های موقت اجرا می‌شوند. CI روی Python 3.11/3.12/3.13 و آزمون فرایند Win32 اجرا می‌شود؛ شواهد هر نسخه در [اعتبارسنجی](docs/verification.md) ثبت می‌شوند.

کد خروج `0`: نتیجهٔ عادی؛ `2`: ورودی یا پیش‌شرط نامعتبر؛ `3`: رد/اجرای جزئی/نتیجهٔ نامعلوم/نیازمند بررسی. در حالت ۳، خودکار با شناسهٔ جدید تکرار نکنید؛ ابتدا `reconcile` را بخوانید.
