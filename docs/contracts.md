> RC6 · [RC8 · اندازه‌گیری تأخیر](RC8-LATENCY.md) · [RC7 · راهنمای معاملهٔ دستی](RC7-MANUAL.md) · [راهنمای RC6](RC6-OPERATIONS.md) · [دستور ایجنت بعدی](NEXT-AGENT.md) · [مراحل باز](REMAINING-STAGES.md)

**A2-0026 — v2.0.0 Stable Core:** مرجع اجرایی نامزد `307f41b444d21fe5f189ccdb297b4179bd75e906` (develop/v1.0.1) با CI موفق Simulator contracts `51702064669` و اسناد `51702064741` اعتبارسنجی شد. مالک گزارش نصب کامل تک‌فرمانی روی Ubuntu خام و reboot تازه (boot `e95fc416-e4d4-47c2-b028-22e886eeb1cb`) را ارائه کرد: هر دو ناظر active، احراز هویت DEMO مستقل، `persistent_worker_live`، `stale=false`، `dry_run=true`، `trading_authorized=false`. آزمون audit قیمت `QUOTE_STALE` داد؛ وضعیت حساب جداگانه موفق بود. UTC/offset مستقل و اجرای سفارش هنوز تأیید نشده‌اند. نسخه 2.0.0 فقط شماره نسخه، ادغام launcher و مستندات این مبنا را تثبیت می‌کند؛ runtime معاملاتی تغییر نکرده است. شاهد VPS برای SHA نامزد است، نه نصب جداگانه SHA انتشار. Tag v1.0.0 بدون تغییر می‌ماند.


> سوابق مأموریت‌های قبلی در ادامه تاریخی‌اند؛ وضعیت جاری در A2-0026 مشخص است.

**A2-0020 / v1.0.1 — Fresh Installation:** مرجع پایدار مدیریت v1.0.0 در SHA `f63751e78f150879a6e5803e00bc8ba016f66a47` ثابت است. شاخه توسعه `develop/v1.0.1` برای نصب تک‌فرمانی، WineHQ 11، حساب‌های متنی با رمزگذاری و هماهنگی cold boot است. A2 مسئول توسعه، CI و انتشار؛ مالک پروژه مسئول اجرای نصب روی VPS و ارسال شواهد است. هیچ Tag پایدار قبل از تأیید VPS/reboot ساخته نمی‌شود. [راهنمای نصب](FRESH-INSTALL.md). مطالب مأموریت‌های قبلی شواهد تاریخی هستند.


**A2-0007:** history_source و manual_history_offset_minutes مستقل از tick؛ wire open بدون time_guard رد می‌شود، و time_blocked/submitted=false رسید قطعی no-send است.

[مرحلهٔ ۶، Replay آفلاین سه فاز](THREE-PHASE-SIMULATION.md) تحویل جزئی است؛ مدل قیمت، اجرای دوطرفهٔ مستقل و تأیید کامل مرحله باز است. هیچ ارتباطی با Broker ندارد.

> در RC4 [انتخاب مستقل حالت حساب‌ها](account-dry-run.md) به phase chain اضافه شد. رفتار قدیمی در غیاب --account-modes و --paper-only حفظ می‌شود.

> به‌روزرسانی RC2 — [گزارش مستقل و زنجیرهٔ آزمایشی](chain-tracking.md) اضافه شد. توضیحات قدیمی دربارهٔ نبود اتصال فاز به Pair مربوط به نسخه‌های قبلی است. تأیید عملی روی دمو باقی است.

# قرارداد v1.0

**A2-0007:** [Time Manager](TIME-MANAGER.md) روی شاخهٔ مستقل؛ ورود جدید نیازمند UTC evidence و offset validation تازه است. شواهد عملی A3 و مجوز ادغام/استقرار هنوز بازند. `tick_offset_minutes` همچنان integer دقیقه از -840 تا +840؛ صفر صریح حفظ می‌شود. UTC native و broker-shifted و normalized UTC قراردادهای مجزا هستند. time_guard در identity گذراست نه کلید receipt. `time_blocked, submitted=false` فقط در مسیر معلوم قبل از send معتبر است.
**A2-0006:** [Terminal Desired State](TERMINAL-DESIRED-STATE.md) در شاخهٔ مستقل توسعه یافته؛ ادغام در توسعه انجام شد و استقرار مجاز نیست. وضعیت مطلوب و policy هر مسیر از ownership و وضعیت واقعی جداست.


`OrderIntent`: schema_version، request_id، account_id، symbol، side، volume، sl، tp، unit، expires_at.

- Decimalها رشته‌اند؛ NaN، Infinity، مقدار صفر و منفی رد می‌شوند.
- expires_at زمان Unix است. پیش‌فرض CLI برابر اکنون +۹۰ ثانیه؛ تکرار با شناسهٔ قبلی از زمان ذخیره‌شده استفاده می‌کند.
- request_id در Ledger سراسری همین HOME یکتا است. همان payload رسید قبلی را می‌دهد؛ تغییر payload، حساب، fault یا pair_id خطای REQUEST_CONFLICT است.
- عملیات close شناسهٔ مستقل دارد و به account و ticket مشخص متصل است.
- Schema پاسخ: `{schema_version, ok, backend, data}` یا `{schema_version, ok:false, error:{code,message}}`.
- ok=true فقط یعنی فرمان پردازش شده؛ filled/closed/unknown/rejected/partial/review را از data.status بخوانید. کد خروج ۳ وضعیت نیازمند رسیدگی است.
- --dry-run هیچ درخواست، پوزیشن یا رویداد معاملاتی نمی‌نویسد؛ بازشدن اولیهٔ DB می‌تواند Schema را ایجاد کند. خروجی رسید موجود هنگام تکرار ID با dry-run نیز فقط خواندن رسید است.

## Faultهای Simulator

`--fault reject`: رد قطعی، بدون پوزیشن. `timeout`: نتیجه نامعلوم بدون پوزیشن مشاهده‌شده. `lost-response`: پوزیشن ایجاد شده ولی پاسخ نامعلوم. `partial`: نصف حجم اجرا می‌شود، بدون تکمیل خودکار. fault جزئی از هویت درخواست است.

```bash
./trade mt5 entry --account PROP --side buy --volume .10 --sl 50 --tp 100 \
  --unit cash --request-id lost-001 --fault lost-response
./trade mt5 reconcile lost-001
```

## تراکنش و قطع ارتباط

Simulator سفارش و رسید را در یک تراکنش SQLite ثبت می‌کند. این تضمین به Broker خارجی تعمیم داده نمی‌شود. Pair ابتدا Reservation پایدار می‌نویسد، سپس Prop را اجرا می‌کند و تنها پس از filled شدن Prop، Personal را ارسال می‌کند. نتیجهٔ نامعلوم یا اجرای جزئی به Review می‌رود. Pair ناتمام با status=opening در فراخوانی بعد به Review می‌رود و خودکار Replay نمی‌شود.

اجرای جفت اتمیک نیست. شکست Personal می‌تواند Prop را باز باقی بگذارد. هر دو حساب تا پایان بررسی رزرو می‌مانند. close روی Pair نامعلوم، نبود پوزیشن را به‌عنوان اثبات نبود اجرا قبول نمی‌کند؛ Review باقی می‌ماند. رفع دستی Review براساس شواهد قطعی در این MVP هنوز پیاده نشده است.

## شرط Adapter واقعی بعدی

۱. هویت و مجوز Terminal و حساب را پیش از اجرا بخواند.
۲. Reservation را پیش از I/O جداگانه Commit کند.
۳. زمان‌سنج داخلی monotonic و زمان تطبیق Broker با مبنای مشترک باشند.
۴. پاسخ نامعلوم موجب ارسال مجدد نشود.
۵. برای نتیجه به رسید Broker، Position ID، History و حجم واقعی تکیه کند.
۶. نوع حساب انتخاب کاربر است. Demo، Real و Contest به‌تنهایی مجوز یا مانع اجرا نیستند. هویت و مجوزهای Broker بررسی شوند.

Dry-run اتصال Broker یا صحت اجرای واقعی را اثبات نمی‌کند. request_id بدون Ledger و Reconciliation تضمین exactly-once نیست.


## قرارداد مدیریت حساب در نسخهٔ 0.4

ثبت حساب فقط متادیتا را ذخیره می‌کند و تأیید اتصال محسوب نمی‌شود. نتیجهٔ account verify از هویت مشاهده‌شدهٔ Broker استفاده می‌کند. تغییر هویت، حذف حساب و تغییر/لغو تخصیص نیاز به نبود درخواست نامشخص و نبود موقعیت/Pending order دارند. تغییر مرجع متغیر رمز بدون تغییر هویت برای بازیابی اتصال ممکن است. داده‌های شناسایی یا رمز حساب با رویدادهای مدیریت حساب ثبت نمی‌شوند.

ثبت Terminal به معنی ثبت مسیر نصب موجود است. حذف ثبت Terminal فایل یا فرایند سیستم را حذف نمی‌کند. خطاهای CONFIG_BUSY و CONFIG_CHANGED از بازنویسی تنظیمات در حال استفاده یا تغییرات بیرونی جلوگیری می‌کنند.


## چرخهٔ فرایند Terminal در نسخهٔ 0.5

قفل فرایند با قفل درخواست اجرایی مشترک است. سابقهٔ مالکیت شامل PID، Creation time، مسیر executable و اثر انگشت runtime است. stop/restart فقط فرایند تحت مدیریت با هویت تطبیق‌یافته را هدف می‌گیرد. force فقط شیوهٔ پایان همان فرایند را تغییر می‌دهد و هویت را دور نمی‌زند. skip-exposure-check فقط بررسی Exposure راه دور را با انتخاب صریح کاربر کنار می‌گذارد و درخواست نامشخص محلی را مجاز نمی‌کند. هیچ‌یک از فرمان‌های lifecycle پوزیشن Broker را نمی‌بندد.

stop_pending یا unknown موفقیت قطعی نیستند و کد خروج ۳ دارند. restart پس از توقف ناقص، فرایند جدید نمی‌سازد. آغاز نامشخص بدون فرایند مشاهده‌شده به شروع مجدد خودکار منجر نمی‌شود و با reset صریح قابل بازیابی است.


## قرارداد پایش حساب در نسخهٔ 0.6

account watch به‌ازای هر چرخه یک JSON object در خط مستقل و با flush می‌نویسد. count تعداد چرخه‌ها است و count=0 اجرا را تا توقف اپراتور ادامه می‌دهد. status حساب connected، unavailable، paused یا not_checked است. checked_at زمان آخرین بررسی، last_success_at زمان آخرین دادهٔ موفق و data آخرین Balance/Equity/مجوزها را نگه می‌دارند. unavailable یا paused همیشه stale هستند. خاموش‌بودن مجوز معامله، به‌تنهایی قطع اتصال محسوب نمی‌شود.

Cache تنها برای هویت و تخصیص جاری قابل خواندن است. account last اتصال Broker برقرار نمی‌کند و from_cache=true دارد. وضعیت توقف ثبت‌شده در lifecycle حتی پیش از چرخهٔ بعدی Monitor در Cache به paused تبدیل می‌شود. کلاینت باید stale، age_seconds و checked_at را برای نمایش وضعیت بخواند. دادهٔ قدیمی ممکن است همچنان در data موجود باشد.

watch در پایان تعداد چرخهٔ محدود، کد ۰ برای آخرین چرخهٔ آماده و تازه و ۳ برای دادهٔ stale یا حساب‌های unavailable/paused برمی‌گرداند. خطای تنظیمات چرخه ok=false است و با Backoff تلاش می‌شود. خطای ورودی یا ذخیره‌سازی پایان‌دهنده کد ۲ دارد. SIGINT و SIGTERM بعد از cleanup به‌ترتیب کد ۱۳۰ و ۱۴۳ دارند.

## قرارداد Guard در نسخهٔ 0.7

`risk guard-watch` فقط روی MT5 و با حداقل یک آستانهٔ مثبت در ارز حساب کار می‌کند. مقدار تصمیم، Profit به‌اضافهٔ Swap پوزیشن است و Commission/Fee تاریخی را شامل نمی‌شود. حدود زیان و سود شامل برابری‌اند. خروج فقط برای پوزیشن با رسید ورود تحت مدیریت، هویت و مشخصات تطبیق‌یافته مجاز است. بررسی نهایی آستانه در Worker انجام می‌شود.

خروجی JSON Lines با event=risk.guard است. حالت‌های idle/watching/blocked/paused/skipped/closed/review در [راهنمای Guard](risk-guard.md) تعریف شده‌اند. `submitted=null` ارسال قطعی را اثبات نمی‌کند. پاسخ guard_skipped همراه submitted=false فقط در عملیات close دارای guard_limits، به skipped پایدار تبدیل می‌شود. سایر پاسخ‌های تأییدنشده همچنان review هستند. شناسهٔ هر تلاش جدید مستقل است؛ وجود درخواست review/unknown، تلاش جدید را مسدود می‌کند.

پس از خروج قطعی، Index ورود closed می‌شود ولی پاسخ اصلی filled تغییر نمی‌کند؛ Replay شناسهٔ ورود همچنان رسید اصلی را می‌دهد. Dry-run نه رسید خروج می‌نویسد و نه Index ورود را تغییر می‌دهد. پیش‌بررسیِ مجوز خاموش هیچ درخواست خروجی رزرو نمی‌کند. مجوزهای Broker داخل Worker مجدداً بررسی می‌شوند.

## قرارداد روزانه در نسخهٔ 0.8

daily_rules در متادیتای هر حساب شامل حداقل یکی از max_loss_percent/max_losses و timezone/reset_hour است. نبود تنظیم، قانون جدیدی تحمیل نمی‌کند. risk daily show/set/clear عملیات متادیتا هستند؛ status مشاهدهٔ تازه و ثبت حالت ریسک دارد. ورود مستقیم و risk check از DailyGate عبور می‌کنند. Dry-run حالت ریسک را نمی‌نویسد.

Worker برای open دارای daily_gate، فقط پیش از ارسال می‌تواند daily_blocked با submitted=false برگرداند. این پاسخ rejected پایدار است. خطا یا Timeout پس از فقدان پاسخ، اثبات ارسال‌نشدن نیست و Review باقی می‌ماند. کلید روز از هویت Broker و بازهٔ UTC محاسبه می‌شود؛ Latch سیاست برای عبور مشاهده‌شده پایدار است. مدل دقیق زیان، شمارش و موارد History پشتیبانی‌نشده در [راهنمای روزانه](daily-risk.md) تعریف شده‌اند.

## قرارداد Strategy در نسخهٔ 0.9

درخواست شامل schema_version، strategy، strategy_version، signal_id و action است؛ entry به order کامل و در two-sides به personal_account نیاز دارد. hold فاقد Order است. StrategyPlan شامل OrderIntentهای نوع‌دار و شناسه‌های پایدار است. Evaluate صرفاً اعتبارسنجی ساختاری است؛ run از Risk واقعی همان Backend عبور می‌کند.

رسید مستقل strategy_runs پیش از Dispatch ثبت می‌شود و ورودی، Plan، Backend و هویت حساب را به سیگنال متصل می‌کند. Replay فقط برای همان محتوا مجاز است و پس از انقضا هم ارسال تازه‌ای نمی‌کند. Reconcile فقط رسید قطعی پایین‌دست را بازیابی می‌کند؛ دادهٔ موقعیت به‌تنهایی unknown را به filled تبدیل نمی‌کند. جزئیات واحدهای SL/TP، وضعیت‌ها و محدودیت Pair در [راهنمای Strategy](strategy-engine.md) ثبت شده‌اند.

## قرارداد سیگنال Legacy در نسخهٔ 0.10

درخواست تولید شامل schema_version، strategy از immediate/spike، scope، symbol، armed_at، bars و order بدون side/expiry است؛ personal_account اختیاری است. Snapshot فعلی XAUUSD و M1 است. request تولیدشده همان قرارداد نسخهٔ ۱ Strategy را با source اختیاری و اعتبارسنجی‌شده گسترش می‌دهد. Plan قدیمی بدون source تغییر نکرده است.

confirmed_at باید مرز دقیقه و پس از armed_at باشد؛ expires_at برابر confirmed_at+۶۰ است. source در Plan و ورودی رسید ذخیره می‌شود. run-generated فقط ساعت جاری دارد؛ زمان پژوهشی تنها در generate مجاز است. hold/waiting فاقد request هستند و باعث Dispatch نمی‌شوند. جزئیات [سیگنال Legacy](legacy-signals.md) مرز انتقال و نگاشت جهت را مشخص می‌کند.

## قرارداد Phase در نسخهٔ 0.11

تنظیمات Run نسخهٔ ۱، profile صریح، run_id، روز، پایه‌های مالی، ارز/نماد و دو شبکهٔ حجم را می‌گیرد. source دفتر operator است. Preview با scope=phase-policy-only و broker_verified=false گزارش می‌شود؛ entry_allowed تنها محاسبهٔ سیاست است و از Risk عبور نمی‌دهد.

Record شامل event_id/day/prop_net/personal_net است. کلید رسید از Phase، Run و Event به‌شکل بدون ابهام ساخته می‌شود؛ یک رخداد تکراری مانده یا Counter را دوباره تغییر نمی‌دهد. Next day، شمارندهٔ کلی را صفر نمی‌کند. Archive، Run را حفظ و setup را بازسازی می‌کند و Run ID قدیمی قابل استفادهٔ مجدد نیست. backendها Store مستقل دارند؛ هیچ‌یک از این فرمان‌ها سفارش یا عملیات Terminal انجام نمی‌دهد. جزئیات [Phase](phase-policy.md) تعریف درصدها و تفاوت با DailyGate را مشخص می‌کند.

## Pair V2

قرارداد ورودی شامل request_id، prop و personal است. هر سفارش مستقل از قالب Strategy Order بدون request_id (حجم، نماد، جهت، SL/TP، واحد و انقضا) استفاده می‌کند. وضعیت protocol=2، payload و binding در states با کلید pair:ID نگهداری می‌شوند. مدل قدیمی با فرمان‌های قدیمی سازگار است. جزئیات [RC](release-candidate.md).

## تنظیم تمرین هر حساب در RC3

[راهنمای کاربری](account-dry-run.md) شامل فرمان‌ها، محدودیت‌ها و معنای فیلدهای مقایسه است. BrokerAccounts.dry_run تنظیم را زیر قفل فایل مدیریت می‌کند. settings.validate مقدار غیر Boolean را رد می‌کند. client.Bridge.request جلوی open و close را قبل از ثبت درخواست می‌گیرد. executor.entry و StrategyRunner پیش از رزرو به بررسی تغییر حالت می‌دهند. Coordinator.run با یک حساب محافظت‌شده هر دو طرف را بررسی می‌کند. Preview.check تنها با --save زیر کلید preview:ID طرح را ثبت می‌کند. Preview.compare هویت تخصیص و تیکت باز را کنترل می‌کند. دفتر زنجیره از این داده تغذیه نمی‌شود. تست مستقل tests/test_account_preview.py را هنگام تغییر این مسیر اجرا کنید.

## RC6

- در ورودی pair run-v2 و phase chain فیلد اختیاری exit_policy یکی از independent یا synchronized است. در phase chain آرایهٔ اختیاری personal_brackets به تعداد max_pairs با دو رشتهٔ sl_cash و tp_cash برای هر ردیف پذیرفته می‌شود. جزئیات سازگاری و پیش‌فرض‌ها در [راهنما](RC6-OPERATIONS.md) است.
- decision آخرین تصمیم و close_reason دلیل آغاز جبران است. recovery.checks شامل due، started، ended به ثانیه و outcome و statuses است. observed به معنی تکمیل فراخوانی است. تأیید نهایی هر طرف به رسید نیاز دارد.
- safety-v2 وضعیت را می‌خواند. halt-v2 به reason و drain-v2 و resume-v2 علاوه بر آن به generation فعلی نیاز دارند. تغییر هم‌زمان خطای STOP_CHANGED می‌دهد. ENTRY_HALTED ورود را مسدود می‌کند و STOP_UNRESOLVED از رفع توقف با ماندهٔ باز جلوگیری می‌کند.

## RC7

چهار فرمان mt5 manual-plan، manual-find، manual-link و manual-refresh فقط روی backend متاتریدر، با pair-id و role صریح کار می‌کنند. پرچم‌های submitted و managed همیشه false هستند. مالک یکتا در manual-owner بر اساس سرور، login و شناسهٔ position ساخته می‌شود. داده‌های manual:pair_id:role در states مستقل از pair و chain هستند. net رشتهٔ اعشاری یا null است. تاریخچهٔ دستی در legs[].manual.timeline در حالت --timeline نمایش داده می‌شود. [جزئیات](RC7-MANUAL.md)

## RC8

latency_ms یک نگاشت اختیاری از نام مرحله به عدد میلی‌ثانیه است. دامنهٔ هر شاخص در [راهنما](RC8-LATENCY.md) مشخص شده است. dispatch_ms برای سازگاری حفظ شده است. هیچ‌یک جزو payload سفارش، مجوز ورود یا مبنای تشخیص اجرا نیست. مرحلهٔ انجام‌نشده یا دادهٔ مفقود ممکن است کلید نداشته باشد. نبود مقدار به معنی تأخیر صفر نیست.
