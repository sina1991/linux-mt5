# سیگنال‌های Legacy — نسخهٔ 0.10

مرجع: مخزن [trading-2sides](https://github.com/sina1991/trading-2sides)، شاخهٔ ثبت‌شدهٔ `feat/persistent-mt5-v040`، Commit ثابت `b0eaf0228d95330513a1efb48c1dd5ec208d8881`. این مرجع، Commit در حال اجرای VPS را اثبات نمی‌کند.

## رفتار منتقل‌شده

| بخش مرجع | رفتار فعلی |
|---|---|
| lab/immediate.py: parse/is_spike/build | اعتبارسنجی کندل M1، تشخیص Immediate و Spike |
| lab/feeds.py: signal | تأیید رویداد و پنجرهٔ تازگی یک‌دقیقه‌ای |
| lab/broker.py: Direct.step/enter | Prop خلاف Immediate و هم‌جهت Spike؛ Personal مخالف Prop |
| lab/phase_policy.py: trading_session | روز کاری، ۰۸:۰۰ London تا ۱۷:۰۰ New York با DST |

Immediate به سه کندل بسته و متوالی نیاز دارد: شکاف بین اول و سوم و Spike هم‌جهت در کندل وسط. Spike به یک کندل بسته نیاز دارد. حداقل نسبت بدنه به ارتفاع ۰٫۶ و نسبت قرارگیری Close در جهت حرکت به ارتفاع ۰٫۷۵ است؛ مقایسه و محاسبات float همان مرجع حفظ شده‌اند. سیگنال در ابتدای دقیقهٔ بعد تأیید و تا پیش از دقیقهٔ بعد از آن معتبر است.

Prop در Immediate خلاف جهت شکاف و در Spike هم‌جهت Spike وارد می‌شود. در Legacy این نتیجه از دو مرحلهٔ معکوس‌کردن جهت در step و enter به دست می‌آید؛ تست جدید متدهای اصلی را با Adapter بدون I/O اجرا می‌کند و فقط بر توضیح یا نام الگوریتم تکیه نمی‌کند.

## فرمان‌های مستقل

```bash
trade strategy generate --input m1-snapshot.json
trade strategy generate --input m1-snapshot.json --now 1798027205
trade --backend mt5 --bridge-config bridge.json strategy run-generated \
  --input m1-snapshot.json --dry-run
trade --backend mt5 --bridge-config bridge.json strategy run-generated \
  --input m1-snapshot.json
```

generate هیچ Store، Bridge، اتصال داده یا سفارش ایجاد نمی‌کند. now فقط برای بررسی Snapshot تاریخی است. run-generated چنین گزینه‌ای ندارد و با ساعت جاری اعتبارسنجی می‌کند. دستور عادی آن، انتخاب صریح اجرای سیگنال فعلی است؛ dry-run شرط استفاده از اجرای عادی نیست.

هر فرمان یک Snapshot را پردازش می‌کند؛ حلقهٔ دریافت داده یا سرویس دائمی راه‌اندازی نمی‌شود. نتیجهٔ آماده از همان StrategyRunner و Risk/DailyGate فعلی عبور می‌کند. نوع حساب انتخاب کاربر است.

## نمونهٔ Snapshot ساختگی

این داده فقط برای بررسی تاریخی فرمان generate با زمان نمونهٔ بالا است؛ دادهٔ بازار متصل نیست:

```json
{
  "schema_version": "1.0",
  "strategy": "immediate",
  "scope": "phase1-run-001",
  "symbol": "XAUUSD",
  "armed_at": 1798027140,
  "order": {
    "account_id": "PROP", "symbol": "XAUUSD",
    "volume": "0.10", "sl": "50", "tp": "100", "unit": "cash"
  },
  "bars": [
    {"openTime":"2026-12-23T11:57:00Z","isOpen":false,"open":2000,"high":2001,"low":1999,"close":2000.5},
    {"openTime":"2026-12-23T11:58:00Z","isOpen":false,"open":2000,"high":2005,"low":1999,"close":2004},
    {"openTime":"2026-12-23T11:59:00Z","isOpen":false,"open":2004,"high":2006,"low":2003,"close":2005}
  ]
}
```

strategy برابر immediate یا spike است. scope شناسهٔ اجرای مستقل است؛ آن را در تکرار همان اجرا تغییر ندهید. armed_at زمان فعال‌شدن اجراست؛ سیگنال باید پس از آن تأیید شده باشد. این دو فیلد جایگزین کامل State فاز نیستند. bars حداکثر ۳۱ کندل دارد؛ فقط آخرین کندل می‌تواند باز باشد. زمان ISO باید منطقهٔ زمانی داشته و روی مرز دقیقه باشد. ترتیب ورودی مرتب می‌شود، اما زمان تکراری، کندل آینده، قیمت نامعتبر و شکاف در کندل‌های اخیر قابل استفاده نیستند.

در این Adapter نماد داده و سفارش صریحاً XAUUSD است. نگاشت به Aliasهای Broker نیاز به Adapter جدا دارد. حجم، SL، TP و واحد از قالب سفارش کاربر می‌آیند؛ side و expires_at را الگوریتم تعیین می‌کند. برای Plan دوحسابی، personal_account را در ریشه اضافه کنید. محدودیت‌های Pair فعلی دربارهٔ حجم و Bracket یکسان و نپذیرفتن price همچنان برقرارند.

## خروجی و رسید

| status | معنی |
|---|---|
| signal | سیگنال تازه و پس از armed_at؛ request و plan موجودند |
| hold | نبود الگو، خارج Session یا سیگنال پیش از فعال‌شدن |
| waiting | Snapshot هنوز قابل استفاده نیست؛ reason همان کد FeedPending مرجع است |

hold و waiting هیچ دستور ورود تولید نمی‌کنند. request آمادهٔ signal، ورودی استاندارد strategy run نیز هست؛ فقط همان بخش request را از Envelope استخراج کنید. expires_at همیشه confirmed_at +۶۰ است و با تکرار تولید تمدید نمی‌شود. خروجی status در run-generated پس از اجرای واقعی، وضعیت Runner مانند filled/review/rejected است.

شناسهٔ سیگنال از نسخهٔ مرجع، الگوریتم، نماد، scope و زمان تأیید ساخته می‌شود. source شامل جهت، armed_at و اثر انگشت کندل‌های بستهٔ مرتبط است و در Plan/رسید حفظ می‌شود. تغییر کندل باز جاری یا تاریخچهٔ نامرتبط، سیگنال تازه نمی‌سازد؛ اصلاح کندل بستهٔ همان سیگنال می‌تواند REQUEST_CONFLICT ایجاد کند و سفارش دیگری نمی‌فرستد. Snapshot خام را برای ممیزی نگه دارید؛ Hash جای آن یا تأیید اصالت منبع داده را نمی‌گیرد.

strategy run برای request دارای source، جهت، شناسه، انقضا، تازگی و Session را پیش از Dispatch دوباره بررسی می‌کند. Snapshot تاریخی منقضی یا Snapshot آیندهٔ ساخته‌شده با now پژوهشی، اجازهٔ ورود با ساعت جاری نمی‌دهد. Replay رسید قبلی پس از انقضا همچنان بدون ارسال جدید ممکن است.

## شواهد و حدود انتقال

فایل‌های مرجع در tests/fixtures/legacy با Git Blob SHA ثابت نگه داشته و صحت آن‌ها تست می‌شود. Detector روی الگوهای صعودی/نزولی و ۵۰۰ نمونهٔ تصادفی با کد اصلی مقایسه شده است. تازگی، Session در DST، جهت واقعی متدهای Broker و اتصال به Risk/DailyGate با Adapter ساختگی تست شده‌اند. هیچ تستی به Broker یا منبع آنلاین وصل نشده است.

انتقال سیگنال در نسخهٔ 0.10 شامل HTTP client قدیمی biquote/HPR، دریافت آنلاین کندل، دفتر فاز یا هماهنگی جفت Broker نبود. محاسبات حجم/TP و دفتر فاز در نسخهٔ 0.11 جداگانه اضافه شده‌اند؛ [راهنمای Phase](phase-policy.md) مرز اتصال را توضیح می‌دهد. دریافت آنلاین داده، خروج دنبال‌کننده و هماهنگی جفت Broker هنوز باقی است. Simulator فعلی فقط EURUSD با قیمت ثابت را اجرا می‌کند؛ Snapshot طلا در generate قابل بررسی است، ولی اجرای XAUUSD در Simulator رد می‌شود. اجرای تک‌حساب MT5 در تست‌ها با Broker ساختگی بررسی شده است؛ اجرای جفت MT5 همچنان پیش از ارسال رد می‌شود.

مرجع حساب/فاز فعلی، رفتار تک‌جفت برای Phase 1 و ورود دستی و رفتار چندجلسه‌ای برای Phaseهای 2/3 دارد؛ این با سقف کلی پنج پوزیشن در شبیه‌ساز اولیه یکسان نیست. این تفاوت در انتقال بعدی Phase باید صریح حل شود و در این نسخه به‌صورت ضمنی اعمال نشده است.
