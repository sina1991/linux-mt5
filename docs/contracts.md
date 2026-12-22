# قرارداد v1.0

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
