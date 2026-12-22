# موتور پایهٔ Strategy — نسخهٔ 0.9

Strategy از اجرای MT5 جداست. ورودی صریح JSON را به Plan شامل OrderIntentهای نسخه‌دار تبدیل می‌کند. Registry با دو Provider آغاز می‌شود: manual-entry برای یک حساب و two-sides برای دو حساب با جهت مخالف. این نسخه الگوریتم انتخاب جهت، Indicator، دریافت دادهٔ بازار، Backtest یا تولید خودکار سیگنال ندارد؛ انتقال منطق Legacy هنوز تکمیل نشده است.

## فرمان‌ها

```bash
trade strategy list
trade strategy evaluate --input signal.json
trade strategy run --input signal.json --dry-run
trade strategy run --input signal.json
trade strategy status --signal-id signal-001
trade strategy reconcile --signal-id signal-001
```

فایل یا `--input -` برای stdin پذیرفته می‌شود. list و evaluate هیچ Store یا Bridge ایجاد نمی‌کنند. evaluate صرفاً Plan ساختاری می‌سازد و تأیید Risk نیست. run بدون dry-run فرمان صریح اجرای Plan است. Backend پیش‌فرض Simulator است؛ برای MT5 از تنظیمات عادی استفاده کنید:

```bash
trade --backend mt5 --bridge-config bridge.json strategy run --input signal.json
```

نوع حساب انتخاب کاربر است. این توسعه به حساب کاربر متصل نشده و VPS را تغییر نداده است.

## ورودی نسخه‌دار

```json
{
  "schema_version": "1.0",
  "strategy": "manual-entry",
  "strategy_version": "1.0",
  "signal_id": "signal-001",
  "action": "entry",
  "order": {
    "account_id": "PROP",
    "symbol": "EURUSD",
    "side": "buy",
    "volume": "0.10",
    "sl": "50",
    "tp": "100",
    "unit": "cash",
    "expires_at": 0
  }
}
```

قبل از استفاده، expires_at را به زمان Unix آینده، مثلاً اکنون +۹۰ ثانیه، تغییر دهید؛ صفر عمداً قابل اجرا نیست. اعداد مالی رشته‌اند و به همان قرارداد cash/price/distance می‌رسند. cash در Broker ارز همان حساب است؛ Simulator فقط USD/EURUSD را مدل می‌کند. account_id نام مستعار ثبت‌شده است؛ Login، رمز و مسیر Terminal را در این سند ننویسید. کلیدهای ناشناخته، تکراری، NaN/Infinity، ساختار نامعتبر و ورودی بیش از ۶۴ KiB یا با عمق بیش از ۳۲ سطح رد می‌شوند.

برای hold فقط پنج فیلد مشترک لازم‌اند؛ هیچ Order نباید همراه آن باشد:

```json
{
  "schema_version": "1.0",
  "strategy": "manual-entry",
  "strategy_version": "1.0",
  "signal_id": "hold-001",
  "action": "hold"
}
```

hold هیچ Executor یا Risk معاملاتی را فراخوانی نمی‌کند. run عادی رسید hold را ذخیره می‌کند؛ dry-run رسید جدیدی نمی‌نویسد.

## Plan دوحسابی

برای two-sides، strategy را به `two-sides` تغییر دهید و `personal_account` را در ریشهٔ سند اضافه کنید. Order متعلق به Prop است؛ Personal جهت مخالف دارد. این Adapter به قرارداد Pair فعلی وفادار است: نماد، حجم، واحد، SL، TP و انقضای دو پا یکسان‌اند. واحد price رد می‌شود، زیرا Bracket مطلق مستقل برای دو جهت لازم دارد. نسبت حجم، Bracket مستقل، خروج دنبال‌کننده و قواعد کامل Two Sides هنوز پیاده نشده‌اند.

evaluate می‌تواند Plan دوحسابی تولید کند. run دوحسابی در Simulator، Pair Coordinator موجود را فراخوانی می‌کند. run دوحسابی روی Backend MT5 پیش از رزرو سیگنال یا تماس Broker با BACKEND_OPERATION_UNAVAILABLE رد می‌شود؛ هماهنگی Broker متعلق به مرحلهٔ ۱۴ است. به‌جای این محدودیت دو فرمان ورود مستقل و بدون هماهنگ‌کننده اجرا نشوند.

برای رسید Pair، نام Strategy را صریح بدهید:

```bash
trade strategy status --strategy two-sides --signal-id signal-001
trade strategy reconcile --strategy two-sides --signal-id signal-001
```

## اجرا، هویت و تکرار

شناسهٔ درخواست از نام Strategy، نسخه و signal_id ساخته می‌شود. پاهای Pair پسوندهای prop/personal دارند. یک signal_id در همان Strategy و نسخه نمایندهٔ همان سند و Plan است؛ برای Retry سند اولیه را نگه دارید و expires_at را بازنویسی نکنید. تغییر محتوا، Provider output، Fault تست یا هویت login/server/Terminal حساب، REQUEST_CONFLICT می‌دهد. Signal ID یکسان در Strategy یا نسخهٔ دیگر، شناسهٔ دیگری دارد.

Runner قبل از فراخوانی Executor، رسید پایدار review ذخیره می‌کند. تمام ورودهای تک‌حساب از MT5.execute یا BrokerExecutor.entry می‌گذرند؛ Strategy هیچ order_send مستقلی ندارد. کنترل Risk، DailyGate، حساب، Terminal و رسید سفارش پایین‌دست حفظ می‌شوند.

پاسخ قطعی ذخیره می‌شود. تکرار همان سند، حتی پس از انقضا، رسید قبلی را می‌دهد. قطع فرایند، Timeout یا نتیجهٔ جزئی باعث ارسال دوبارهٔ سیگنال نمی‌شود. اگر فرایند پس از رزرو و پیش از فراخوانی پایین‌دست متوقف شده باشد، رسید review باقی می‌ماند؛ نبود رسید سفارش به‌تنهایی مجوز Retry خودکار نیست.

reconcile فقط شواهد پایین‌دست را می‌خواند و سفارش نمی‌فرستد. پیش از پذیرش رسید، هویت و مشخصات سفارش یا Pair با Plan ذخیره‌شده تطبیق داده می‌شوند؛ برابری Request ID به‌تنهایی کافی نیست. اگر رسید قطعی filled/closed/rejected یا نتیجهٔ قطعی Pair موجود باشد، Review لایهٔ Strategy با آن بازیابی می‌شود. نبود پوزیشن، نتیجهٔ unknown را قطعی نمی‌کند. برای خطای Risk نیز رسید Strategy می‌تواند review بماند؛ reconcile ممکن است رد قطعی ثبت‌شده در Ledger Broker را بازیابی کند. رفع دستی همهٔ Reviewها هنوز ابزار اختصاصی ندارد.

status رسید ذخیره‌شده را می‌خواند و سلامت اتصال یا بازبودن فعلی پوزیشن را تضمین نمی‌کند. plan.execution=false یعنی خود Plan صرفاً داده است؛ نتیجهٔ اجرا را از status و execution پاسخ Runner بخوانید. dry-run جدید هیچ رسید سیگنال، سفارش یا رویداد معاملاتی نمی‌نویسد؛ بازشدن اولیهٔ DB می‌تواند Schema را ایجاد کند. dry-run روی Signal قبلاً اجراشده همان رسید قبلی را می‌خواند.

کد خروج معمول ۰، ورودی/پیش‌شرط نامعتبر ۲ و Review یا رد قطعی ۳ است. `strategy signal` قدیمی با همان رفتار EURUSD و execution=false حفظ شده است.

## توسعهٔ Provider

Registry در API پایتون `StrategyEngine.register(name, version, mode, builder)` قابل توسعه است. Builder کد مورد اعتماد توسعه‌دهنده است؛ CLI فایل پایتون، Module نام‌برده در JSON یا فرمان Shell را بارگذاری نمی‌کند. Builder باید خروجی قطعی، محدود و بدون I/O سفارش داشته باشد و OrderIntentهای مطابق قرارداد برگرداند. نسخهٔ موجود جایگزین نمی‌شود؛ تغییر رفتار باید نسخهٔ جدید داشته باشد. Runner Plan را پیش از Dispatch دوباره تولید نمی‌کند. Providerهای آینده برای دادهٔ بازار و تنظیمات الگوریتم، قرارداد ورودی اختصاصی و تست جدا لازم دارند.
