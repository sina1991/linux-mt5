# مدیریت زمان مستقل حساب‌ها — 10.1.11

در `develop/v2.3` ثبت شاهد مستقل UTC برای ورود اختیاری شده است. اعتبارسنجی تازهٔ زمان تیک و کنترل‌های مجوز معامله همچنان الزامی‌اند.

## معماری و قرارداد
`time_policy.py` توابع خالص برای timestamp، health، offset و samples؛ همان کد در Worker ویندوز تعبیه می‌شود. `clock_observation.py` wall/monotonic/boot تزریق‌پذیر. `time_manager.py` متادیتای اتمیک و نمونه‌های SQLite در broker store. هیچ ساعت سراسری mutable و هیچ شبکه یا نیاز به NTP package وجود ندارد. CLI time فرمان عملیاتی مستقل از هشت واحد معاملاتی است. Linux پیش از رزرو BrokerExecutor و قبل از درخواست open در Bridge بررسی می‌کند. Worker قبل از prepare و قبل از order_send دوباره زمان و quote را بررسی می‌کند؛ wire open بدون time_guard پیش از initialize با TIME_GUARD_MISSING رد می‌شود. Pair هر دو leg اجرایی را پیش از رزرو بررسی می‌کند، با gate مستقل lane و Worker برای race. گواهی گذرا در identity است نه payload canonical؛ replay و reconciliation بدون ارسال مجدد حفظ می‌شوند. time_blocked/submitted=false فقط شاهد no-send از قبل از dispatch است؛ timeout همچنان unknown.

## ممیزی منبع
| مسیر | واحد/قرارداد | استفاده/محدودیت |
|---|---|---|
| Host time.time/time.time_ns | Unix wall epoch s/ns | UTC ادعایی؛ audit timestamps، expiry، session/news/day؛ مبنای محاسبهٔ سن تیک و زمان نشست، با فرض ساعت میزبان همگام |
| Worker time.time | wall epoch s | مقایسه Tick و deadline؛ تطبیق Wine با Linux در A3 |
| Worker tick.time / time_msc | raw s / ms | utc_epoch یا broker_shifted با offset صریح همان حساب؛ 120 دقیقه فقط نامزد |
| configuration / paper_mark / quote | raw tick، قیمت | compatibility قبلی؛ فقط entry واقعی نیازمند cache و final guard |
| copy_rates_from_pos M1 | epoch s | قرارداد UTC native API؛ هیچ tick offset؛ bar بسته، alignment و freshness بررسی می‌شوند؛ قرارداد واقعی A3 |
| legacy_signals / strategy_engine | UTC epoch s | confirmed_at و expires_at؛ دقیقهٔ بسته، source و session بدون تغییر؛ historical override فقط generate |
| legacy_m1 trading_session | IANA London/New_York به UTC | DST از zoneinfo؛ نه offset Broker |
| chain_policy news | UTC epoch s | تقویم و lead موجود؛ ورود Chain نیازمند اعتبارسنجی تیک در Coordinator؛ مسیر pending/reconcile/exit بدون gate |
| daily.py / daily_math.py | UTC epoch s و raw deal ms با فرض UTC API | timezone/reset_hour IANA و بازه half-open؛ tick offset به history منتقل نمی‌شود؛ ورود دارای daily rules نیازمند history_source=utc_epoch صریح پس از تطبیق A3 |
| manual.py / manual_read | plan host ms؛ position/deal raw ms | manual_history_offset_minutes مستقل (مهاجرت از snapshot offset قدیمی)؛ normalized once؛ matching/financial logic حفظ؛ tick validation به معنی تأیید history نیست |
| worker.status/recover_acknowledged | deal/position raw ms، sent_ms host wall | شناسه و ترتیب نسبی تاریخچه؛ timestamp به صورت خودکار جابه‌جا نمی‌شود؛ بازه fallback موجود؛ شواهد نامعلوم review |
| audit/monitor/ledger | host wall epoch s | برچسب زمان مشاهده، نه اثبات UTC؛ داده تاریخی بازنویسی نمی‌شود |
| transport/startup/monitor polling/latency | monotonic s/ns | deadline، backoff، elapsed؛ بدون offset |
| recovery.py | monotonic + Boot ID | بعد از reboot fallback wall برای دفتر قدیمی؛ محدودیت موجود |
| watchdog.py | monotonic s + Boot ID | بودجه persisted همان بوت؛ در migration/reboot شمار قدیمی محافظه‌کارانه تا پنجره جدید نگه‌داری؛ wall فقط audit/compatibility |
| simulation | زمان سناریو/ورودی | مستقل از ساعت زنده؛ پول و تاریخچه مصنوعی به broker منتقل نمی‌شوند |

Conventionهای تاریخی که A3 هنوز تأیید نکرده، شاهد قطعی broker time نیستند. تبدیل timestamp با `tm_epoch` source و unit مشخص دارد، normalized UTC با offset غیرصفر رد می‌شود. M1 و deal تاریخچه نباید صرفاً به دلیل tick shifted جابه‌جا شوند. Receipt یا ledger گذشته اصلاح خودکار نمی‌شود.

## تنظیم حساب
```json
{
  "tick_offset_minutes": 120,
  "time_manager": {
    "offset_mode": "manual",
    "automatic_detection": false,
    "offset_validation": true,
    "tick_source": "broker_shifted",
    "history_source": "unknown",
    "manual_history_offset_minutes": 120
  }
}
```
قرارداد قدیمی tick_offset_minutes مرجع ذخیره‌سازی است. مقدار صریح 0 بدون جایگزینی حفظ؛ نبود فیلد در legacy به معنای effective 0 و configured=null است، candidate=120 فقط برای بررسی اولیه XAUUSD. -840..+840 دقیقه integer (مثلاً -210، 30، 45، 180). جهت: UTC = raw - offset*60؛ raw tick age=VPS UTC - raw، adjusted age=raw age + offset. UTC-native effective 0، broker_shifted offset صریح؛ normalized UTC دوباره تبدیل نمی‌شود. تغییر فقط metadata اتمیک با revision هر حساب؛ رزرو حل‌نشده و broker jobs فعال یا unknown مانع تغییر هستند. Root profile legacy seed است؛ match_bridge برای offset در حضور time_manager به Bridge رجوع می‌کند، سایر کنترل‌ها ثابت‌اند. هیچ restart یا enable trading. تغییر tick offset، manual history offset قدیمی را freeze می‌کند و آن را خودکار تغییر نمی‌دهد. پس از تطبیق جداگانه position/deal history، تنظیم صریح --manual-history-offset ممکن است. history_source پیش‌فرض unknown است؛ فقط برای حساب دارای daily_rules در ورود جدید، UTC-native بودن history باید پس از بررسی A3 با --history-source utc_epoch تصریح شود. تاریخچه broker-shifted چندفصلی به دلیل نبود mapping معتبر پشتیبانی نشده و باید blocked بماند. این declaration اپراتور است، نه کشف خودکار. گزارش روزانه قدیمی قرارداد UTC را حفظ می‌کند و بدون این شاهد نباید مبنای ورود قرار گیرد.

## نمونه‌های تیک و تشخیص اختیاری UTC

پیش‌فرض هر حساب و نماد سه تیک متمایز و صعودی در بازهٔ حداقل ۱۰ ثانیه است. فقط نمونه‌های همان Boot ID، همان هویت، نماد و revision تنظیمات، با عمر کمتر از ۱۸۰ ثانیه بر اساس monotonic و اختلاف wall/monotonic تا ۰٫۵ ثانیه قابل استفاده‌اند. بازهٔ پیش‌فرض سن تیک از ۲ ثانیه جلوتر تا ۱۵ ثانیه قدیمی‌تر است. تیک ناموجود، نامعتبر، کهنه، آینده یا با offset ناسازگار، اجازهٔ ورود نمی‌دهد. Worker پیش از ارسال از تیک جاری استفاده می‌کند. اعتبارسنجی offset، صحت مطلق ساعت میزبان یا بروکر را ثابت نمی‌کند.

سن تیک برابر wall time میزبان منهای زمان تیک MT5 بعد از نرمال‌سازی است. برای broker_shifted، از epoch خام تیک، offset صریح به دقیقه ضرب‌در ۶۰ کم می‌شود. در utc_epoch مقدار مؤثر صفر است. سن تیک شامل فاصلهٔ زمانی از تولید quote و خطای احتمالی ساعت‌هاست. roundtrip اعتبارسنجی و زمان ارسال تا پاسخ یا تأیید اجرا با monotonic یا perf_counter، مستقل از offset و wall سنجیده می‌شوند.

`time attest` و JSON قدیمی clock health برای تشخیص اختیاری حفظ شده‌اند. `CLOCK_EVIDENCE_MISSING` یا انقضای شاهد در `blocking_reason` وضعیت این تشخیص را نشان می‌دهد. برای تصمیم ورود، فیلد `entry_blocking_reason` را بخوانید. فقط اندازه‌گیری مستقل و همزمان UTC با عدم‌قطعیت واقعی را می‌توان attest کرد. ساعت محلی، وضعیت NTP و نمونهٔ قدیمی را به‌عنوان شاهد ثبت نکنید. هیچ استعلام شبکه‌ای ساعت در مسیر ارسال سفارش انجام نمی‌شود.

SQLite نمونه‌ها را در `time:offset:v2:` ذخیره می‌کند. پس از ارتقا، اولین بررسی هر حساب/نماد به نمونه‌های تازه نیاز دارد. رکوردهای `v1` و شاهد اختیاری `time:clock:v1` در جای خود می‌مانند. schema پایگاه، رسیدها، رزروها، offset تنظیم‌شده و قرارداد history تغییر نمی‌کنند. بازگشت هماهنگ به `10a665e` شرط قدیمی UTC را دوباره اعمال می‌کند.

## CLI و اعتبارسنجی
```bash
trade time status  # مشاهده local، بدون ادعای صحت؛ simulator
trade --backend mt5 time status
trade --backend mt5 time show PROP
trade --backend mt5 time show PERSONAL
trade --backend mt5 time offset PROP 120
trade --backend mt5 time offset PERSONAL 180
# فقط بعد از تایید قرارداد UTC native تاریخچه و offset دستی مستقل:
# trade --backend mt5 time offset PROP 120 --history-source utc_epoch --manual-history-offset 0
trade --backend mt5 time validate PROP --symbol XAUUSD
trade --backend mt5 time validate PERSONAL --symbol XAUUSD
trade --backend mt5 time suggest PROP --symbol XAUUSD
```
همان HOME و bridge-config محیط عملیاتی مجاز را به کار ببرید. `validate` فقط از ترمینال managed یک tick می‌خواند. `show`، `suggest` و `status` cache را می‌خوانند. پیشنهاد offset تنها از سری صعودی با candidate سازگار به دست می‌آید. اختلاف ۶۰ دقیقه‌ای می‌تواند نشانهٔ تغییر فصلی باشد. تغییر offset صریح است و دستور `--validation off` ورود جدید را مسدود می‌کند.

## پذیرش عملیاتی

آزمون بدون سفارش در [راهنمای VPS](VPS-STEP-CHECKS.md#time-manager-without-attestation) و پیش‌نیازهای [ارتقا و Rollback](COORDINATED-DEPLOYMENT.md#time-manager-upgrade-and-rollback) آمده‌اند. رفتار پس از پرش ساعت با ساعت تزریقی آزموده می‌شود. اندازه‌گیری latency متصل و اجرای واقعی Rollback روی VPS هنوز ثبت نشده‌اند.

## آزمون
```bash
PYTHONPATH=src python3 -m unittest discover -s tests -p test_time_manager.py -v
PYTHONPATH=src python3 -m unittest discover -s tests -v
python3 scripts/update_handbook.py
python3 scripts/file_index.py
python3 scripts/update_handbook.py --check
python3 scripts/file_index.py --check
```
تست های قدیمی broker ساختگی برای تمرکز بر قرارداد قبلی از fixture صریح tick validation gate استفاده می‌کنند؛ تست جدید TimeManager و Bridge واقعی با Worker ساختگی و ساعت تزریقی را بدون آن mock اجرا می‌کند. CI سبز شاهد آفلاین است، نه UTC مطلق یا اتصال زنده.
