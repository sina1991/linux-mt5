# مدیریت زمان مستقل حساب‌ها — 10.1.11

A2-0007، شاخه `feat/time-manager` بر مبنای `1979cb37698f4338aa5798927d43e78bbaf7f871`. توسعه با Desired State در `bc09371` به این شاخه وارد شد. ادغام معکوس منتظر A1 است و عملیات VPS مجاز نیست.

## معماری و قرارداد
`time_policy.py` توابع خالص برای timestamp، health، offset و samples؛ همان کد در Worker ویندوز تعبیه می‌شود. `clock_observation.py` wall/monotonic/boot تزریق‌پذیر. `time_manager.py` متادیتای اتمیک و شواهد SQLite در broker store. هیچ ساعت سراسری mutable و هیچ شبکه یا نیاز به NTP package وجود ندارد. CLI time فرمان عملیاتی مستقل از هشت واحد معاملاتی است. Linux پیش از رزرو BrokerExecutor و قبل از درخواست open در Bridge بررسی می‌کند. Worker قبل از prepare و قبل از order_send دوباره زمان و quote را بررسی می‌کند؛ wire open بدون گواهی پیش از initialize رد می‌شود. Pair هر دو leg اجرایی را پیش از رزرو بررسی می‌کند، با gate مستقل lane و Worker برای race. گواهی گذرا در identity است نه payload canonical؛ replay و reconciliation بدون ارسال مجدد حفظ می‌شوند. time_blocked/submitted=false فقط شاهد no-send از قبل از dispatch است؛ timeout همچنان unknown.

## ممیزی منبع
| مسیر | واحد/قرارداد | استفاده/محدودیت |
|---|---|---|
| Host time.time/time.time_ns | Unix wall epoch s/ns | UTC ادعایی؛ audit timestamps، expiry، session/news/day؛ صحت مطلق فقط با شاهد مستقل |
| Worker time.time | wall epoch s | مقایسه Tick و deadline؛ تطبیق Wine با Linux در A3 |
| Worker tick.time / time_msc | raw s / ms | utc_epoch یا broker_shifted با offset صریح همان حساب؛ 120 دقیقه فقط نامزد |
| configuration / paper_mark / quote | raw tick، قیمت | compatibility قبلی؛ فقط entry واقعی نیازمند cache و final guard |
| copy_rates_from_pos M1 | epoch s | قرارداد UTC native API؛ هیچ tick offset؛ bar بسته، alignment و freshness بررسی می‌شوند؛ قرارداد واقعی A3 |
| legacy_signals / strategy_engine | UTC epoch s | confirmed_at و expires_at؛ دقیقهٔ بسته، source و session بدون تغییر؛ historical override فقط generate |
| legacy_m1 trading_session | IANA London/New_York به UTC | DST از zoneinfo؛ نه offset Broker |
| chain_policy news | UTC epoch s | تقویم و lead موجود؛ ورود Chain نیازمند health؛ مسیر pending/reconcile/exit بدون gate |
| daily.py / daily_math.py | UTC epoch s و raw deal ms با فرض UTC API | timezone/reset_hour IANA و بازه half-open؛ tick offset به history منتقل نمی‌شود؛ ورود دارای daily rules نیازمند history_source=utc_epoch صریح پس از تطبیق A3 |
| manual.py / manual_read | plan host ms؛ position/deal raw ms | manual_history_offset_minutes مستقل (مهاجرت از snapshot offset قدیمی)؛ normalized once؛ matching/financial logic حفظ؛ tick validation به معنی تأیید history نیست |
| worker.status/recover_acknowledged | deal/position raw ms، sent_ms host wall | شناسه و ترتیب نسبی تاریخچه؛ timestamp به صورت خودکار جابه‌جا نمی‌شود؛ بازه fallback موجود؛ شواهد نامعلوم review |
| audit/monitor/ledger | host wall epoch s | برچسب زمان مشاهده، نه اثبات UTC؛ داده تاریخی بازنویسی نمی‌شود |
| transport/startup/monitor polling/latency | monotonic s/ns | deadline، backoff، elapsed؛ بدون offset |
| recovery.py | monotonic + Boot ID | بعد از reboot fallback wall برای دفتر قدیمی؛ محدودیت موجود |
| watchdog.py | monotonic s + Boot ID | بودجه persisted همان بوت؛ در migration/reboot شمار قدیمی محافظه‌کارانه تا پنجره جدید نگه‌داری؛ wall فقط audit/compatibility |
| simulation | زمان سناریو/ورودی | مستقل؛ هیچ نیاز به شاهد UTC زنده؛ پول و تاریخچه مصنوعی به broker منتقل نمی‌شوند |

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

## شواهد UTC و سلامت ساعت
`time attest` یک measurement مستقل و همزمان UTC با uncertainty شامل resolution/roundtrip/collection delay و provenance اپراتور را ثبت می‌کند. این دستور ساعت OS را تنظیم نمی‌کند. اگر مرجع خارجی قابل اعتماد نیست، نباید attest کرد؛ واردکردن خروجی همان ساعت محلی، شاهد مستقل نیست. htpdate فعال یا systemd status به معنی صحت مطلق نیست. حالت healthy مشروط به صحت شاهد ارائه‌شده است، نه تأیید مستقل سرویس ما.
- unknown: بدون شاهد معتبر همان Boot.
- degraded: uncertainty بیش از آستانه.
- unsafe: error+uncertainty بیش از حد یا discontinuity wall نسبت به monotonic.
- stale: TTL تمام شده.
- healthy: شاهد فعلی، error/uncertainty داخل آستانه و بدون step مشاهده‌شده.
Clock step مشاهده‌شده evidence را revoke می‌کند؛ بازگشت wall به مقدار قبلی آن را معتبر نمی‌کند. Reboot نیازمند evidence جدید است. ثبت مجدد UTC evidence نمونه‌های offset مربوط به شاهد قبلی را نامعتبر می‌کند.

پیش‌فرض‌های موقت و قابل تنظیم در top-level clock_policy: evidence_ttl=300s، offset_ttl=180s، max_clock_error=1s، max_uncertainty=.5s، max_step=.5s، max_tick_age=15s، max_future=2s، max_roundtrip=2s، min_samples=3، min_span=10s. TTL با monotonic و Boot ID، نه wall. حدود سخت policy در کد محدود شده‌اند. هیچ network request در dispatch. اپراتور یا observer مستقل باید شواهد را به‌صورت منظم refresh کند؛ این تحویل daemon external-time ندارد. سیستم بدون evidence مجاز به diagnostics، simulator، خروج و reconcile است ولی new entry مسدود.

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
همان HOME و bridge-config محیط عملیاتی مجاز. `show`، `suggest` و `status` cache را می‌خوانند (discontinuity مشاهده‌شده evidence را revoke می‌کند). validate فقط به terminal managed جاری attach و یک tick را بدون سفارش می‌خواند، raw/normalized و raw/adjusted age و reason را برمی‌گرداند حتی در نبود UTC evidence. برای مجوز ورود باید ساعت healthy و حداقل سه tick متمایز و صعودی با span ده ثانیه و age معتبر تحت همان config/account/symbol/boot باشند. duplicate، timestamp missing/invalid، stale/future یا mismatch شواهد را محدود یا نامعتبر می‌کند. پیشنهاد offset تنها از سری advancing و candidate سازگار؛ تغییر 60 دقیقه‌ای فقط possible seasonal change نه اثبات DST. `--automatic-detection on` پیشنهاد را در show نشان می‌دهد؛ suggest صریح همیشه قابل درخواست است. هیچ auto mutation. `--validation off` گزارش تشخیصی را ممکن ولی new entry را غیرمجاز می‌کند. برای نماد دیگر evidence مستقل لازم است.

```bash
# فقط پس از اندازه گیری مستقل و همزمان با uncertainty معلوم:
trade --backend mt5 time attest --reference-utc "$REFERENCE_UTC_SECONDS" --uncertainty "$MEASURED_UNCERTAINTY_SECONDS" --source "$INDEPENDENT_REFERENCE_DESCRIPTION"
```
متغیرها placeholder هستند؛ از date محلی برای reference استفاده نکنید. اگر نمونه به دلیل تاخیر فرمان معتبر نیست، وضعیت unsafe/degraded درست است. ثبت نمونه‌ها را خارج از hot path انجام دهید؛ یک tick یا نمایش ساعت Broker اثبات مطلق UTC نیست.

## A3 و محدودیت
پس از مجوز جداگانه A1 و checkout پین‌شده، backup SQLite، metadata و adapter، ثبت dry_run و process ownership؛ هیچ تغییر ساعت OS یا sync service انجام نشود. ابتدا بدون اتصال: `date -u`، `cat /proc/sys/kernel/random/boot_id`، `timedatectl status`، در صورت موجودبودن `systemctl status htpdate --no-pager` و `trade --backend mt5 time status`. شواهد تاریخی Ubuntu 24.04.5/KVM/htpdate 2.1.0 و عدم دسترسی NTP، دلیل healthy نیستند. مرجع مستقل در صورت دسترس با uncertainty و زمان capture ثبت و attest شود؛ اگر دسترس نیست entries را blocked نگه دارید. با مجوز read-only، هر دو managed terminal و XAUUSD tick، time/time_msc، normalized UTC، age و latency جدا ثبت شوند. حداقل سه مشاهده در span کافی، خارج از تعطیلی بازار؛ اختلاف UTC-native یا offset 120/180/0 را با نمایش Broker و convention M1، position، deal history و DST تطبیق دهید. بدون سفارش. هنگام مشاهده seasonal mismatch، فقط پیشنهاد؛ تغییر صریح پس از رفع رزرو و review. برای تغییر host clock، به جای دستکاری OS در VPS، تست آفلاین تزریق ساعت کافی است. در reboot مجاز A3، invalid شدن evidence را بررسی کنید. benchmark آفلاین gate در CI با TIME_GATE_BENCH، 500 نمونه؛ مقایسه حقیقی Wine/MT5 هنوز انجام نشده.

Rollback: در پنجره مجاز و پس از backup، CLI و adapter هماهنگ rollback شوند. نسخه قبلی gate UTC را ندارد؛ قبل از rollback new entries با Emergency Stop/سیاست موجود مسدود بمانند؛ dry_run تغییر نکند. هیچ receipt، reservation یا historical timestamp پاک نشود. Stage 6 و A2-0006 بدون تغییرند.

## آزمون
```bash
PYTHONPATH=src python3 -m unittest discover -s tests -p test_time_manager.py -v
PYTHONPATH=src python3 -m unittest discover -s tests -v
python3 scripts/update_handbook.py
python3 scripts/file_index.py
python3 scripts/update_handbook.py --check
python3 scripts/file_index.py --check
```
تست های قدیمی broker ساختگی برای تمرکز بر قرارداد قبلی از fixture صریح time evidence gate استفاده می‌کنند؛ تست جدید TimeManager و Bridge واقعی با Worker ساختگی و ساعت تزریقی را بدون آن mock اجرا می‌کند. CI سبز شاهد آفلاین است، نه UTC مطلق یا اتصال زنده.

## A2-0009 — استفادهٔ ساده و بدون تأیید دستی تکراری

پیکربندی دستی PROP و PERSONAL مستقل و پایدار است؛ مقدار صریح `0` و offsetهای قبلی هیچ‌گاه به پیشنهاد `120` بازنویسی نمی‌شوند. `automatic_detection=false` پیش‌فرض است و حتی با فعال‌سازی آن فقط پیشنهاد نشان داده می‌شود. دستورهای `trade ... time status/show/offset/validate/suggest/attest` بدون تغییر باقی می‌مانند. پایش موجود monitor/watchdog می‌تواند برای گزارش clock/tick health استفاده شود، ولی بدون منبع مستقل UTC معتبر حق جعل `attest`، تغییر offset یا مجاز کردن ورود جدید ندارد. هیچ تأیید دستی دوره‌ای برای حفظ مقدار تنظیم‌شده لازم نیست؛ تنها ایجاد شاهد تازهٔ قابل‌اتکا پیش‌نیاز entry است. نصب، diagnostics، simulation و dry-run به شاهد UTC مستقل وابسته نیستند؛ protective exit و reconciliation از gate ورود جدا می‌مانند.


## روش عملی اعتبارسنجی مستقل UTC و offset برای A3

این روش شواهد را ثبت می‌کند؛ ساعت سیستم را تنظیم نمی‌کند و هیچ درخواست شبکه‌ای به مسیر سفارش اضافه نمی‌کند.

1. پیش از هر تغییر، Boot ID و ساعت میزبان را ثبت کنید: cat /proc/sys/kernel/random/boot_id و date -u +%s.%N. خروجی timedatectl و وضعیت سرویس همگام‌سازی فقط شواهد کمکی‌اند، نه مرجع مستقل UTC.
2. هم‌زمان با یک مرجع UTC مستقل از VPS (برای مثال GNSS یا میزبان جداگانه با منبع زمان مستقل) epoch را بخوانید. زمان جمع‌آوری، round-trip، resolution و عدم‌قطعیت مرجع را لحاظ کنید. اگر مرجع مستقل یا عدم‌قطعیت قابل دفاع ندارید، attest نکنید.
3. با مقدار اندازه‌گیری‌شده اجرا کنید: trade time attest --reference-utc UTC_EPOCH --uncertainty SECONDS --source INDEPENDENT_SOURCE_AND_MEASUREMENT. سپس trade time status را بررسی کنید. healthy فقط اعتبار همان شاهد، همان Boot و TTL را نشان می‌دهد؛ به معنی تأیید دائمی ساعت نیست.
4. برای هر حساب جداگانه trade time show PROP --symbol XAUUSD و trade time show PERSONAL --symbol XAUUSD و سپس trade time validate را اجرا کنید. چند tick متوالی باید زمان advancing، spread و age معتبر داشته باشند. raw tick را با قرارداد اعلام‌شده تطبیق دهید؛ UTC = raw - offset_minutes*60 فقط برای منبع broker-shifted است.
5. offset را مستقل و فقط پس از تطبیق منبع همان حساب تنظیم کنید: trade time offset PROP MINUTES و جداگانه برای PERSONAL. مقدار صفر صریح را حفظ کنید. پس از هر تغییر، show/validate هر دو حساب را دوباره بررسی کنید. offset tick را به تاریخچهٔ M1 یا dealها تعمیم ندهید؛ history source و manual history offset مستقل‌اند.
6. تا وقتی evidence همان Boot معتبر و تازه است، attest دستی تکراری لازم نیست. پس از reboot، TTL، clock discontinuity یا evidence revoke شده، gate ورود fail-closed باقی می‌ماند تا شاهد مستقل تازه ارائه شود. Protective exit و reconciliation نباید با این gate مسدود شوند.

نمونه‌ها placeholder هستند؛ هیچ epoch، offset یا خروجی UTC را بدون اندازه‌گیری واقعی وارد نکنید. هیچ network clock query در order execution path مجاز نیست.
