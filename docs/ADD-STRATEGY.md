# راهنمای افزودن استراتژی به Linux-MT5

## شروع سریع برای ایجنت

پس از خواندن AGENTS.md، برای تغییر محدود به استراتژی از همین صفحه استفاده کن. مسیرها نسبت به ریشهٔ مخزن‌اند. بخش‌های بعد فقط برای سطح مورد نیاز هستند. پروندهٔ Handbook، تاریخچه، اسناد انتشار و کل مخزن را وارد زمینه نکن. فهرست‌ها را با اسکریپت بازسازی کن. هیچ پردازش مدل زبانی در مسیر اجرای استراتژی لازم نیست.

| هدف | فایل‌هایی که باید بررسی شوند |
|---|---|
| تشخیص جهت از کندل | تابع خالص جدید در `src/linux_mt5/units/`، تست هم‌نام در `tests/` |
| نمایش و بررسی سیگنال | `management/strategies.py`، `units/legacy_signals.py` و تست مدیریت |
| اجرای خودکار | علاوه بر بالا، `units/chain.py`، `units/strategy_engine.py` و تست Chain |
| ذخیره در مدل | فقط در صورت نیاز `deploy/accounts/model_book.py` و تست مدل |
| ورودی فراتر از ۳۱ کندل یا نماد جدید | قرارداد داده و خوراک باید جداگانه گسترش یابد. به بخش ۵ برو |

پیشوند مسیرهای کوتاه Python در جدول و ادامه `src/linux_mt5/` است. برای یافتن محل تغییر، فقط همین خروجی کوتاه را بگیر.

```bash
git status --short --branch
git rev-parse HEAD
rg -n 'ALGORITHMS|NAMES =|def (generate|validate_source|info|test|prop_side|signal_id)|spec\[.strategy.\]|validate_source\(' src/linux_mt5/{management/strategies,units/{legacy_signals,chain,strategy_engine}}.py
```

## ۱. مشخصات را قبل از کدنویسی ثبت کن

| فیلد | نمونهٔ آموزشی |
|---|---|
| شناسه و نسخه | `close-break-v1`، نسخهٔ قواعد ۱ |
| نماد، بازه، ورودی | XAUUSD، M1، سه کندل بستهٔ متوالی |
| ورود خرید PROP | بسته‌شدن آخرین کندل بالاتر از بیشینهٔ دو کندل قبلی |
| ورود فروش PROP | بسته‌شدن آخرین کندل پایین‌تر از کمینهٔ دو کندل قبلی |
| تساوی و نبود شکست | بدون سیگنال |
| زمان تأیید | ابتدای دقیقهٔ بعد از کندل تأیید، UTC |
| تکرار | حداکثر یک شناسه در هر دقیقه برای همان نسخه و run |
| اختیار | فقط سیگنال یا اتصال به Chain با تأیید مالک |

این نمونه در محصول ثبت نشده است. طراحی هر استراتژی باید مقدار دوره، حداقل دادهٔ لازم، مقایسهٔ دقیق مرزها، ترتیب سیگنال‌های هم‌زمان، تفسیر جهت و نسخهٔ پارامترها را مشخص کند. حجم، مبلغ ریسک، SL و TP، جهت PERSONAL، شروع فاز، ارسال و خروج به موتور موجود تعلق دارند.

## ۲. تابع تشخیص مستقل

نمونهٔ قابل اجرا برای `units/close_break.py`. خروجی تابع جهت بازار است. قیمت‌های اعشاری با همان قرارداد کندل فعلی خوانده می‌شوند.

```python
from .legacy_m1 import FeedPending, parse

def detect(rows, now):
    if not isinstance(rows, list) or not 3 <= len(rows) <= 31:
        raise FeedPending('M1_INVALID_BATCH')
    try:
        bars = sorted((parse(row) for row in rows), key=lambda b: b['time'])
    except (AttributeError, KeyError, TypeError, ValueError, OverflowError) as exc:
        raise FeedPending('M1_INVALID_BAR') from exc
    end = int(now // 60) * 60
    if len({b['time'] for b in bars}) != len(bars) or bars[-1]['time'] > end:
        raise FeedPending('M1_INCONSISTENT')
    if bars[-1]['is_open']:
        if bars[-1]['time'] != end:
            raise FeedPending('M1_INCONSISTENT')
        bars.pop()
    window = bars[-3:]
    if any(b['is_open'] for b in bars) or [b['time'] for b in window] != [end-180, end-120, end-60]:
        raise FeedPending('M1_PENDING')
    first, second, last = window
    if last['close'] > max(first['high'], second['high']):
        return 'bull', end, window
    if last['close'] < min(first['low'], second['low']):
        return 'bear', end, window
    return None
```

از شبکه، فایل، SQLite، Worker، CLI، Dashboard و تماس با مدل زبانی در تابع تشخیص استفاده نکن. زمان را از فراخواننده دریافت کن. `parse` مقادیر `openTime` دارای منطقهٔ زمانی، `isOpen` بولی و OHLC مثبت و معتبر را می‌پذیرد. کندل جاری نباید در محاسبه حضور داشته باشد.

## ۳. اتصال به قرارداد سیگنال

۱. تشخیص‌گر را در نگاشت جداگانهٔ استراتژی‌های جدید با شناسه، نسخه، حداقل کندل و تبدیل جهت ثبت کن. در نسخهٔ فعلی چنین افزونهٔ خودکاری وجود ندارد. `ALGORITHMS` و `REFERENCE` در `legacy_signals.py` مخصوص Immediate و Spike هستند. قواعد جدید نباید منشأ قدیمی را به خود نسبت دهند. برای اولین مورد جدید، یک رابط مشترک سبک مانند `units/market_signals.py` بساز و برای دو مورد قبلی مستقیماً به توابع موجود واگذار کن.

۲. تابع مشترک `generate(spec, *, now=None)` باید ابتدا ورودی و قالب سفارش را با همان سخت‌گیری `legacy_signals.generate` اعتبارسنجی کند. فیلدهای الزامی عبارت‌اند از `schema_version="1.0"`، `strategy`، `scope`، `symbol`، `armed_at`، `bars` و `order`. تنها فیلد اختیاری فعلی `personal_account` است. قالب order شامل `account_id, symbol, volume, sl, tp, unit` است. مبالغ و حجم رشتهٔ اعشاری‌اند. direction و expiry از ورودی کاربر قبول نشوند.

۳. `FeedPending` به waiting، نبود سیگنال یا بسته بودن سشن به hold و تأیید معتبر به signal تبدیل شود. هر سه خروجی `submitted=False` دارند. برای waiting و hold مقدار request برابر None است. زمان تأیید باید بعد از armed_at باشد. برای M1 بازهٔ معتبر `confirmed_at <= now < confirmed_at + 60` است. قبل از رزرو دوباره زمان جاری، روز و سشن را بررسی کن.

۴. برای سیگنال جدید منشأ مستقل بنویس. فیلدهای source عبارت‌اند از `provider, algorithm, revision, symbol, scope, confirmed_at, armed_at, direction, market_hash`. با `units.data.encode` و SHA-256 فقط پنجرهٔ مؤثر بسته‌شده را برای market_hash خلاصه کن. شناسهٔ پایدار را از نسخهٔ قواعد، الگوریتم، نماد، scope و زمان تأیید بساز. تغییر زمان اجرای پردازنده، دادهٔ کندل باز یا اصلاح قیمت همان دقیقه نباید سفارش دوم بسازد. شناسه‌های قبلی را تغییر نده.

۵. در `validate_source` بر اساس provider به اعتبارسنج همان نسخه برو. فیلد ناشناس، نسخهٔ ناشناخته، جهت ناسازگار، شناسهٔ متفاوت، expiry دستکاری‌شده و زمان نامعتبر را رد کن. `StrategyEngine.evaluate` و `Chain.step` باید همین اعتبارسنج را فراخوانی کنند. بررسی صرف طول هش اثبات منشأ داده نیست.

۶. درخواست حاصل دارای `strategy=manual-entry` برای یک حساب یا `two-sides` برای دو حساب، `strategy_version=1.0`، `action=entry`، `signal_id`، `source` و `order` همراه side و expires_at است. برای دو حساب `personal_account` را هم اضافه کن. در Chain جهت دوم را خود `chain_policy.pair_orders` می‌سازد. افزودن الگوریتم کندلی معمولاً نیازی به Provider جدید در `StrategyEngine.register` ندارد.

## ۴. نمایش، تنظیمات و اجرای خودکار

- در `management/strategies.py` توابع info و test و فهرست NAMES را به رابط مشترک متصل کن. اگر شناسه از قبل به‌عنوان unimplemented وجود دارد، ورودی تکراری نساز. فقط قابلیت پیاده‌شده را اعلام کن. خروجی test نباید request یا plan را برگرداند. `management_cli.py` گزینه‌های معتبر را از NAMES می‌گیرد.
- برای اجرای خودکار، اعتبارسنج نام در سازندهٔ Chain و فراخوانی generate و validate_source را متصل کن. برای مسیرهای جانبی در صورت درخواست، importهای `cli.py`، `bridge/signal_feed.py` و محدودیت‌های `units/advisory.py` را بررسی کن. اضافه‌شدن به فهرست مدیریت به‌تنهایی اجرای خودکار را فعال نمی‌کند.
- برای نسخهٔ نخست مقادیر ثابت و شناسهٔ نسخه‌دار کافی است. اگر پارامتر قابل ویرایش لازم است، نوع، بازه، پیش‌فرض و مقادیر مؤثر را در ورودی، ticket، fingerprint، مسیر Resume و فرم تنظیمات یکسان کن. تغییر تنظیمات وسط run باید رد شود. کلید تازه برای تنظیمات قدیمی بدون مهاجرت وارد fingerprint نکن.
- برای ذخیره در مدل، `STRATEGIES` در model_book.py را هماهنگ کن. برای نمایش داشبورد ابتدا بررسی کن فهرست از API مدیریت خوانده شود. قوانین تشخیص را در JavaScript تکرار نکن.
- Immediate جهت PROP را خلاف حرکت و Spike هم‌جهت حرکت می‌گیرد. مرجع و fixtureهای قبلی ثابت بمانند. استراتژی به نقش، نوع حساب، مجوز ورود، انتقال Blue/Yellow یا دفتر تسویه وابستگی ندارد.

## ۵. داده و تست پذیرش

قرارداد فعلی خوراک XAUUSD حداکثر ۳۱ کندل دارد. اگر یک کندل باز هم حاضر باشد، حداکثر ۳۰ کندل بسته تضمین‌پذیر است. برای پنجرهٔ بزرگ‌تر، ابتدا ظرفیت Worker، `deploy/accounts/persistent_service.py`، Chain، محدودیت ورودی JSON و تست زمان را بررسی کن. دادهٔ گمشده را با کپی کندل قبلی پر نکن.

نمونهٔ آزمون فقط برای تابع بخش ۲ بعد از ایجاد فایل آن

```python
from linux_mt5.units.close_break import detect

rows = [dict(openTime=f'2026-12-23T12:0{i}:00Z', isOpen=False,
             open=100, high=h, low=99, close=c)
        for i, (h, c) in enumerate([(101,100), (102,101), (104,103)])]
from datetime import datetime
now = datetime.fromisoformat('2026-12-23T12:03:05+00:00').timestamp()
assert detect(rows, now)[0] == 'bull'
rows[-1]['close'] = 102
assert detect(rows, now) is None
rows[-1].update(low=97, close=98)
assert detect(rows, now)[0] == 'bear'
```

| تست | نتیجهٔ لازم |
|---|---|
| صعود، نزول، تساوی، کندل باز | جهت صحیح، تساوی بدون سیگنال، کندل باز بی‌اثر |
| شکاف، تکرار، آینده، زمان بدون offset، NaN، حجم نامعتبر | توقف امن پیش از رزرو |
| مرز armed_at، انقضا، خبر، سشن بسته، نبود شواهد ساعت | بدون ورود |
| اجرای دوباره، Restart، Timeout | همان شناسه، بدون ارسال مجدد |
| تغییر نسخه، جهت، side یا scope بعد از تولید | رد منشأ ناسازگار |
| چهار ترکیب حساب و هر سه فاز | حفظ همان حجم و حدود ریسک فاز، گزارش مستقل دو سمت |
| Signal-only | بدون اتصال، رزرو، تغییر موجودی یا فاز |

تست هدفمند از ریشهٔ مخزن، همراه با تست فایل جدید

```bash
PYTHONPATH=src:tests python3 -m unittest -q test_close_break test_legacy_signals test_strategy_engine test_chain test_management_cli test_module_boundaries
```

برای مشاهدهٔ قابلیت فعلی بدون ارسال سفارش

```bash
mt5 strategy list --json
mt5 strategy info spike --json
```

پیش از تحویل، فایل‌های جدید را با نام دقیق stage کن، سپس فهرست‌ها و رگرسیون را بررسی کن.

```bash
python3 scripts/update_handbook.py
python3 scripts/file_index.py
python3 scripts/update_handbook.py --check
python3 scripts/file_index.py --check
PYTHONPATH=src python3 -m unittest discover -s tests -q
PYTHONPATH=src python3 -m unittest discover -s deploy/accounts -q
git diff --check
git diff --cached --check
```

در گزارش فقط نام و نسخه، سطح اتصال واقعی، تعداد تست‌ها، اثر تأخیر، SHA و موارد باز را بنویس. برای CI از نتایج همان SHA استفاده کن.

## متن آماده برای واگذاری

> فقط AGENTS.md و docs/ADD-STRATEGY.md و فایل‌های مرتبط با سطح خواسته‌شده را بخوان. استراتژی [نام] نسخهٔ [نسخه] را برای [نماد و تایم‌فریم] با قواعد [خرید، فروش، مرزها و عدم ورود] در سطح [سیگنال یا Full Automatic] اضافه کن. نمونه‌های بخش ۵ را به تست مستقل تبدیل کن. قوانین ریسک، سیاست فاز، مالکیت، مجوز و رسیدها را تغییر نده. هیچ سفارش واقعی نفرست. تست‌ها، مستندات، Commit، Push و CI همان SHA را تکمیل کن.
