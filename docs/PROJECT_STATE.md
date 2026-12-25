**A2-0012 — implementation and CI verified:** schema 2.0 price-driven three-phase simulation, independent dry-run mode matrix, spread/slippage/commission/swap, partial/unknown/recovery fail-closed states, JSON/CSV reporting, and 1k/10k sequential plus concurrent Pair stress harnesses are implemented in `feat/final-validation`. CI evidence (2026-12-24): source SHA `4145e356934b676d0d3a69d7329f7ffda55aaa18`; [Simulator contracts run 51604396773](https://github.com/sina1991/linux-mt5/actions/runs/51604396773) and [documentation run 51604396880](https://github.com/sina1991/linux-mt5/actions/runs/51604396880) succeeded. The suite passed 486 tests on each of Python 3.11, 3.12 and 3.13, plus 45 account-adapter tests per version, Ubuntu deployment/systemd verification, Windows process checks, handbook and file-index checks, and all four 1k/10k latency/concurrency stress steps. Warm Pair latency wall time: 1k 15.864 s, 10k 175.705 s; 10k entry-to-end p50/p95/p99 2.317/30.674/143.888 ms. Concurrent Pair run (8 slots): 1k 14.832 s / 67.42 pairs/s; 10k 218.054 s / 45.86 pairs/s, end-to-end p50/p95/p99 27.747/346.757/855.467 ms, peak RSS 51,056 KiB. Simulator-only measurements; not MT5/VPS/broker latency or throughput. Live VPS helper start/stop and encrypted credential delivery remain unverified; no independent UTC sample/offset witness was collected from VPS. A1/A3 approval and live checks remain before release. No merge/deploy/release and no broker order.

**A2-0026 — v2.0.0 Stable Core:** مرجع اجرایی نامزد `307f41b444d21fe5f189ccdb297b4179bd75e906` (develop/v1.0.1) با CI موفق Simulator contracts `51702064669` و اسناد `51702064741` اعتبارسنجی شد. مالک گزارش نصب کامل تک‌فرمانی روی Ubuntu خام و reboot تازه (boot `e95fc416-e4d4-47c2-b028-22e886eeb1cb`) را ارائه کرد: هر دو ناظر active، احراز هویت DEMO مستقل، `persistent_worker_live`، `stale=false`، `dry_run=true`، `trading_authorized=false`. آزمون audit قیمت `QUOTE_STALE` داد؛ وضعیت حساب جداگانه موفق بود. UTC/offset مستقل و اجرای سفارش هنوز تأیید نشده‌اند. نسخه 2.0.0 فقط شماره نسخه، ادغام launcher و مستندات این مبنا را تثبیت می‌کند؛ runtime معاملاتی تغییر نکرده است. شاهد VPS برای SHA نامزد است، نه نصب جداگانه SHA انتشار. Tag v1.0.0 بدون تغییر می‌ماند.

**نقشه توسعه مصوب:** v2.0.0 هسته مدیریت پایدار؛ `develop/v2.1` برای CLI واحد `mt5` و مدیریت مستقل حساب، مدل، استراتژی، وضعیت و گزارش با قراردادهای نسخه‌دار؛ v2.1.0 پس از CI و آزمون عملی؛ `develop/v2.2` پس از آن برای داشبورد سبک مبتنی بر همان Core، بدون Web/VNC در مسیر اجرا. مرز هر ماژول، Worker مستقل هر حساب، قفل و رسید پایدار، کنترل ریسک و زمان و fail-closed حفظ می‌شوند. تاخیر داخلی از شبکه/بروکر جدا با P50/P95/P99/Max و CPU/RSS سنجیده شود؛ هیچ ادعای latency واقعی سفارش بدون شاهد.


> سوابق مأموریت‌های قبلی در ادامه تاریخی‌اند؛ وضعیت جاری در A2-0026 مشخص است.

**A2-0025 — رفع توقف راه‌اندازی پس از reboot:** در میزبان آزمون، Wine و Python آماده بودند اما هر دو START helper با TERMINAL_BUSY خارج شدند و رسید جاری بدون پردازه باقی ماند. کنترل status خواندنی پس از START اکنون در بازه محدود به قفل فرصت می‌دهد؛ شروع و بازیابی mutation تکرار نمی‌شوند. Watchdog اکنون missing معتبر با exit 3 را می‌پذیرد و واحد activating را inactive تلقی نمی‌کند. آزمون واقعی reboot اصلاح هنوز باز است.

**A2-0024 — ادامه ثبت حساب:** در آزمون زنده SHA `b559490160ed3063bc0f1b51e31e80774b8c4204` نصب Wine11، Python و دو slot انجام شد. نخستین اتصال PROP هنگام نصب ناموفق و سپس با هویت صحیح احراز شد. تلاش ادامه خطای BRIDGE_CONFIG داد؛ دو مسیر محیط CLI متغیرهای Bridge و State را نداشتند. اصلاح محیط، انتظار محدود اتصال با گزارش علت مجاز و ادامه دو رکورد اولیه بدون ورودی مجدد اضافه شد. PERSONAL، اجرای کامل نصب اصلاح‌شده و reboot هنوز تأیید نشده‌اند.

**A2-0023 — فرم اولیه و نصب کم‌صدا:** تمام ورودی‌های Linux و دو فایل Nano قبل از نصب سنگین دریافت می‌شوند؛ نام Unicode، رمز و Login اعتبارسنجی می‌شوند؛ رمز فقط در /run و سپس ciphertext نگهداری می‌شود. انتخاب حساب بدون prompt دیرهنگام، درصد پیشرفت مرحله‌ای و log خصوصی اضافه شد. شواهد VPS واقعی همچنان بازند.


**A2-0022 — نصب یک‌فرمانی:** تلاش 824f666 در mt5-vendor-setup با کد 1 متوقف شد، با وجود WINDOWS_OK. بررسی PE چهار فایل مستقل از exit code، استفاده از استخراج معتبر قبلی و ادامه pre-account همان VPS اضافه شد. دستور عمومی main/install.sh بدون پارامتر است؛ SHA در launcher پین می‌شود. اجرای عملی روی VPS هنوز تأیید نشده است.


**A2-0021 — اصلاح Provision:** نخستین آزمون VPS نامزد a69964d پس از نصب وابستگی‌ها و CLI، در Provision متوقف شد. Wine 9 فقط برای استخراج MT5 در prefix ایزوله و WineHQ 11 برای محیط اصلی استفاده می‌شود؛ ادامه نصب نیمه‌تمام تنها قبل از ایجاد حساب‌ها و حالت پروژه مجاز است. علت دقیق خروج Wine و نتیجه اجرای اصلاح روی VPS هنوز تأیید نشده است.


**A2-0020 / v1.0.1 — Fresh Installation:** مرجع پایدار مدیریت v1.0.0 در SHA `f63751e78f150879a6e5803e00bc8ba016f66a47` ثابت است. شاخه توسعه `develop/v1.0.1` برای نصب تک‌فرمانی، WineHQ 11، حساب‌های متنی با رمزگذاری و هماهنگی cold boot است. A2 مسئول توسعه، CI و انتشار؛ مالک پروژه مسئول اجرای نصب روی VPS و ارسال شواهد است. هیچ Tag پایدار قبل از تأیید VPS/reboot ساخته نمی‌شود. [راهنمای نصب](FRESH-INSTALL.md). مطالب مأموریت‌های قبلی شواهد تاریخی هستند.


**A2-0011 — RC9 Migration Compatibility:** کنترل LoadState/ActiveState watchdog اختیاری، target مطلق معتبر enablement، backup preflight پیش از توقف، inventory رسید RC9 قدیمی و recovery محافظت‌شدهٔ receipts. سند A3-0012 خام در دسترس این مأموریت نبود؛ تست‌های آفلاین و CI باید جداگانه گزارش شوند. Time Manager، حساب‌ها، credential و chain تغییر نکردند. [راهنما](COORDINATED-DEPLOYMENT.md).

**A2-0010 — Final Deployment Compatibility:** مجاز کردن template instance links برای PROP و PERSONAL و watchdog timers با کنترل سخت‌گیرانهٔ مقصد و حفظ enablement؛ اتصال evidence مهرشده به boot واقعی و یک پنجرهٔ maintenance محدود، و revalidation زیر lock قبل از quiesce. تست‌های رگرسیون و راهنمای A3 به‌روزرسانی شد. وضعیت CI بر مبنای workflow SHA نهایی گزارش می‌شود؛ بدون VPS deployment یا معامله. [راهنما](COORDINATED-DEPLOYMENT.md).

**A2-0009 — Final Deployment Fixes (development branch only):** اصلاح snapshot برای systemd enablement symlink، کنترل فایل‌های نصب‌شده در مقابل SHA سورس، بررسی user systemd bus، و حفظ شاهد exposure جمع‌آوری‌شده قبل از quiesce. Time Manager موجود بدون ایجاد معماری جدید یا تغییر خودکار offset نگه داشته شد. وضعیت اجرای CI و SHA نهایی باید از GitHub Actions واقعی خوانده شود. هیچ merge، VPS deployment، release یا trade انجام نشده است. [راهنمای مهاجرت](COORDINATED-DEPLOYMENT.md).

# وضعیت توسعه

**A2-0008 / 10.1.12 / Stage 8 — Coordinated Deployment:** با تأیید A1، Time Manager در SHA `07f7ce844eae6226fd8d1835de88eefe39edbd9d` به‌صورت Fast-forward در `feat/rc9-2-project-standard` ادغام شد. توسعهٔ نصب هماهنگ فقط در `feat/coordinated-deployment` است و ادغام/استقرار آن هنوز مجاز نیست. [قرارداد مهاجرت و اجرای A3](COORDINATED-DEPLOYMENT.md)؛ نصب SHA-pinned، backup، journal و gateهای برگشت. هیچ وضعیت CI یا Broker متصل بدون شاهد اعلام نشود. مطالب تاریخی A2-0007 دربارهٔ ممنوعیت ادغام با این تصمیم A1 جایگزین شده‌اند.


**A2-0007 / 10.1.11 — Time Manager:** توسعه روی شاخهٔ مستقل `feat/time-manager`؛ [راهنمای زمان](TIME-MANAGER.md). قرارداد tick_offset_minutes مستقل هر حساب، مشاهده UTC با شاهد مستقل و TTL، نمونه‌های advancing tick و کنترل fail-closed ورود جدید اضافه شده‌اند. عدد 120 فقط نامزد تنظیم اولیه است؛ UTC مطلق VPS و قرارداد timestamp واقعی Broker هنوز به تأیید A3 نیاز دارند. ادغام و استقرار غیرمجاز؛ Stage 6 ناقص و A2-0006 با تأیید A1 در شاخهٔ توسعه به صورت fast-forward تا `bc0937141aee15b5476fe5b75e11d390b8a49662` ادغام شد.
**A2-0006 — Terminal Desired State:** شاخهٔ مستقل `feat/terminal-desired-state` دارای سیاست مستقل enabled، desired_running، autostart، watchdog_recovery و hold محدود به Boot ID در کنار receipt هویت فرایند است. توقف CLI پیش‌فرض دائمی است؛ توقف موقت و ExecStop سرویس قصد دائمی را تغییر نمی‌دهند. بدون سیاست صریح راه‌اندازی خودکار یا اتصال ناظر مجاز نیست. [راهنما](TERMINAL-DESIRED-STATE.md). ادغام انجام شد. استقرار به مجوز A1 و اعتبارسنجی زنده A3 نیاز دارد؛ Stage 6 و Clock Health خارج از دامنه‌اند.


**A2-0005 / 10.1.2-D — وضعیت مصوب A1:** توسعهٔ Startup Coordination با Fast-forward به `feat/rc9-2-project-standard` پذیرفته شد (مبنای تاییدشده: `b041d7c464e3ad166a042a2fa73d9bbca1742ca5`). اعتبارسنجی آفلاین در [CI استاندارد 51423901587](https://github.com/sina1991/linux-mt5/actions/runs/51423901587) و [تولید مستندات 51423901478](https://github.com/sina1991/linux-mt5/actions/runs/51423901478) موفق بود: 407 آزمون در هر نسخه Python 3.11–3.13، شامل 22 تست Startup و اجرای مجموعهٔ 43 تست آداپتور. تأیید زنده VPS توسط A3 هنوز باز است و استقرار مجاز نیست. Stage 6 شبیه‌سازی ناقص و متوقف است؛ Clock Health صرفاً برنامه‌ریزی شده و آغاز توسعهٔ آن یا ادامهٔ Stage 6 نیازمند مأموریت جداگانه است. این وضعیت بر یادداشت‌های تاریخی مراحل B/C مقدم است.


A2-0004: CI استاندارد در d3310a1 (51422482285) سبز بود. پوشش تکمیلی reconnect، watchdog هنگام ایجاد، timeout و سنجش قفل در SHA بعدی باید جداگانه اعتبارسنجی شود؛ A3 و تصمیم رفتار توقف در reboot هنوز بازند.

**A2-0004 / 10.1.2-C:** کنترل PID گرم بدون enumeration کامل، احراز دوباره در نسل اتصال جدید، و حفظ receipt نامعلوم. تأیید CI و آزمون زنده A3 مستقل‌اند.

[مرحلهٔ 10.1.2-B — هماهنگی شروع ترمینال](STARTUP-COORDINATION.md): تحویل میانی A2-0003 روی fix/rc9-startup-coordination؛ تأیید CI و آزمون زنده A3 جداگانه لازم است. مرحله ۶ حفظ شده و ناقص است.

[مرحلهٔ ۶، Replay آفلاین سه فاز](THREE-PHASE-SIMULATION.md) تحویل جزئی است؛ مدل قیمت، اجرای دوطرفهٔ مستقل و تأیید کامل مرحله باز است. هیچ ارتباطی با Broker ندارد.

[مرحلهٔ ۵، کلیدهای ناظر و مقایسهٔ نصب](RC9-ACCOUNTS.md) در آزمون آفلاین بررسی شد. پیش از نصب روی VPS از install.py check استفاده کنید. گزارش رونویسی ۲۰۲۶/۱۲/۲۳ ساعت ۱۶:۴۲ UTC مربوط به 52c02d2 است. دو ترمینال managed و دو ناظر فعال بودند. تایمر اختصاصی نصب نبود. اتصال بروکر در آن مشاهده کنترل نشد.


[مرحلهٔ ۴، پایش مستقل ترمینال](terminal-lifecycle.md) در آزمون آفلاین تأیید شد. تایمرها پیش‌فرض خاموش‌اند. پیش از فعال‌سازی، وضعیت سرویس‌های کاربر و مالکیت هر دو نقش را روی VPS بررسی کنید.


[مرحلهٔ ۳، آزمون زمان ورود و خروج](RC8-LATENCY.md) در شبیه‌ساز اجرا شد. اعتبارسنجی روی MT5 و بررسی تأخیرهای نادر روی VPS باز است.


[بررسی تسویه و پایان زنجیرهٔ ناموفق، بخش ۷](RC6-OPERATIONS.md) با phase resolve اضافه شد. فقط رد قطعی دوطرفه یا جبران تأییدشده با رد قطعی طرف مقابل قابل بایگانی است. آزمون روی بروکر باز است.


آزمون قطع فرایند در چهار نقطه، بازیابی اجرای چندبخشی و حفظ رزرو تا تسویه در [راهنمای بازیابی](RC6-OPERATIONS.md) ثبت شده‌اند. آزمون متصل سفارش و تسویهٔ دستی مغایرت باز است.


- مخزن sina1991/linux-mt5 و شاخه feat/rc9-2-project-standard. نسخهٔ CLI برابر 1.0.0rc9 است. RC9.2 نام مرحلهٔ ادغام است.
- مبنای انتشار قبلی و هستهٔ گزارش‌شده روی VPS برابر 52c02d2ab6d36076816bcf5736c52be42e89f439 و مرجع کد ادغام [49606bf](https://github.com/sina1991/linux-mt5/commit/49606bf5fe49f5e2a1fc92d9f97001432ddfe2b2) است. SHA جاری از git rev-parse HEAD و [تاریخچهٔ شاخه](https://github.com/sina1991/linux-mt5/commits/feat/rc9-2-project-standard) خوانده شود.
- روی VPS در RC9.1 دو اتصال دمو، احراز مجدد Worker و preflight گزارش شد. برای شواهد [حساب‌ها](RC9-ACCOUNTS.md) و [تأخیر](RC8-LATENCY.md) را بخوانید. هیچ سفارش آزمایشی تأیید نشده است.
- نسخهٔ شاخه هنوز روی میزبان نصب نشده است. وضعیت active/exited ترمینال به تنهایی سلامت نیست. مشکل NTP و پایداری پس از reboot بازند. [کارها](TASKS.md)
