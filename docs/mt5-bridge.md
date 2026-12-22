# اتصال MT5 در نسخهٔ 0.4

نوع حساب را کاربر انتخاب می‌کند. Worker برای Demo، Real و Contest مسیر یکسانی دارد و trade_mode را فقط به‌عنوان اطلاعات برمی‌گرداند. کنترل login/server، مجوز Terminal و مجوز Broker حفظ شده است. اجباری برای ارائهٔ حساب Demo یا آزمون فقط‌خواندنی پیش از معامله وجود ندارد.

## تنظیم اتصال

پیش‌نیاز، Windows Python دارای بستهٔ MetaTrader5 در محیط Windows یا Wine و یک Terminal نصب‌شده است. نصب این اجزا و تخصیص سرویس‌های VPS در این تغییر انجام نشده است. command آرایهٔ فرمان اجرا است و از Shell عبور نمی‌کند. محیط Wine از متغیرهای محیطی فرایند، از جمله WINEPREFIX، استفاده می‌کند.

فایل تنظیمات محلی نمونه به این صورت است. اطلاعات را با حساب انتخابی خودتان جایگزین کنید. فایل تنظیمات شخصی را Commit نکنید.

```json
{
  "risk_percent": 2,
  "command": ["wine", "C:\\Python311\\python.exe"],
  "accounts": {
    "USER_ACCOUNT": {
      "terminal": "C:\\Accounts\\Slot01\\terminal64.exe",
      "login": "12345678",
      "server": "YourBroker-Server",
      "password_env": "MT5_USER_PASSWORD"
    }
  }
}
```

رمز از متغیر محیطی نام‌برده دریافت می‌شود و از طریق stdin به Worker می‌رود. در آرگومان فرایند، تنظیمات Bridge یا Ledger ذخیره نمی‌شود.

```bash
read -r -s -p 'MT5 password: ' MT5_USER_PASSWORD
export MT5_USER_PASSWORD
./trade --backend mt5 --bridge-config /path/to/bridge.json mt5 status --account USER_ACCOUNT
./trade --backend mt5 --bridge-config /path/to/bridge.json mt5 show --account USER_ACCOUNT
./trade --backend mt5 --bridge-config /path/to/bridge.json mt5 exposure --account USER_ACCOUNT
```

برای اجراهای مربوط به یک مجموعهٔ Terminalها، یک HOME مشترک با --home مشخص کنید تا قفل بین فرایندها و رسیدهای درخواست مشترک باشند. مسیر Terminal برای هر حساب یکتا است. چند سرویس با HOME متفاوت را به یک Terminal مشترک متصل نکنید.

## محدودهٔ انتقال

Transport و Worker از Ref `b0eaf0228d95330513a1efb48c1dd5ec208d8881` مخزن trading-2sides منتقل شده‌اند. محدودیت‌های Demo در account() و serve() حذف شده‌اند. منطق موجود محاسبه SL/TP، تأیید Receipt و تطبیق تاریخچه حفظ شده است. کد Legacy هنوز شاخه‌های تخصصی Two Sides را دارد و تمام قابلیت‌های آن یک API عمومی محسوب نمی‌شوند.

Bridge.request رابط داخلی Transport است. برای open و close شناسهٔ درخواست لازم دارد و قبل از I/O رزرو پایدار می‌نویسد. CLI ورود/خروج از BrokerExecutor و BrokerRisk عبور می‌کند. بودجه برابر risk_percent درصد از مقدار کمتر Balance و Equity است و زیان در ارز حساب با order_calc_profit برآورد می‌شود. risk_percent یک تنظیم صریح کاربر است و برای ورود باید تعیین شود. مقدار ۲ در نمونه فقط نمونهٔ تنظیم است. خروج به این تنظیم وابسته نیست. مسیر Simulator قبلی همچنان فعال است.

Worker در طول عمر یک Bridge بین درخواست‌ها استفادهٔ مجدد می‌شود. CLI یک‌باره پس از فرمان Worker را می‌بندد. درخواست نامعلوم پس از Restart نیز دوباره ارسال نمی‌شود. نبود نتیجهٔ قطعی به‌عنوان filled گزارش نمی‌شود.

تست‌ها از MetaTrader5 ساختگی و subprocess محلی استفاده می‌کنند. اجرای واقعی Wine/MT5 و معامله در حساب کاربر انجام نشده است. این محدودیت شواهد آزمون است و محدودیت نوع حساب در محصول ایجاد نمی‌کند.


## ورود، خروج و بررسی ریسک

نماد، حجم و حدود زیر نمونهٔ قالب فرمان هستند. اجرای واقعی فرمان entry بدون --dry-run سفارش به Broker ارسال می‌کند.

```bash
./trade --backend mt5 --bridge-config /path/to/bridge.json mt5 entry \
  --account USER_ACCOUNT --side buy --symbol YOUR_SYMBOL --volume 0.10 \
  --sl 50 --tp 100 --unit cash --request-id user-entry-001 --dry-run
```

برای ارسال همان دستور گزینهٔ --dry-run حذف می‌شود. برای بررسی مستقل، همین گزینه‌ها را با risk check به‌جای mt5 entry اجرا کنید. در واحد cash، مقدار برحسب ارز حساب است. price قیمت مطلق و distance فاصلهٔ قیمت است. فاصله بر اساس قیمت جاری محاسبه و با تعداد رقم نماد گرد می‌شود و Tick grid Broker دوباره بررسی می‌شود.

```bash
./trade --backend mt5 --bridge-config /path/to/bridge.json mt5 close POSITION_TICKET \
  --account USER_ACCOUNT --request-id user-close-001
./trade --backend mt5 --bridge-config /path/to/bridge.json mt5 reconcile user-entry-001
```

در این مرحله Executor مطابق محدودیت انتقال‌یافتهٔ Legacy فقط یک موقعیت باز و بدون Pending order را در حساب می‌پذیرد. خروج عمومی فقط Ticket دارای رسید ورود تأییدشدهٔ همین سامانه را می‌بندد. این محدودیت‌ها به نوع حساب ارتباطی ندارند. مدیریت موقعیت‌های واردشده از بیرون و چند موقعیت هم‌زمان در این مرحله اضافه نشده است.

پیش از I/O، درخواست در broker_jobs رزرو می‌شود و پیش از ارسال Broker در broker_requests نیز Reservation نوشته می‌شود. اگر نتیجه نامشخص باشد، ورود/خروج جدید روی همان حساب تا تعیین تکلیف متوقف می‌شود. Reconcile فقط شواهد را می‌خواند و در صورت وجود رسید قطعی ذخیره‌شدهٔ Transport آن را بازیابی می‌کند. نتیجهٔ فاقد شواهد قطعی در Review باقی می‌ماند و هرگز خودکار دوباره ارسال نمی‌شود. ابزار رفع دستی Review هنوز اضافه نشده است.

انقضای فرمان برای ورود جدید بررسی می‌شود. تکرار request_id قبلی نتیجهٔ قبلی را حتی پس از انقضا بازمی‌گرداند. اختلاف account، نماد، حجم یا حدود موجب REQUEST_CONFLICT می‌شود. تغییر تخصیص هویت پس از ورود، خروج روی حساب جدید را مجاز نمی‌کند.

برای Broker با ساعت متفاوت، tick_offset_minutes را در تنظیم همان حساب مشخص کنید. این مقدار باید با ساعت واقعی Tick سازگار باشد. پیش‌فرض UTC است و حدس خودکار Offset انجام نمی‌شود.


## مدیریت تنظیمات از CLI

افزودن و ویرایش حساب‌ها و ثبت Terminal از CLI در [راهنمای حساب‌ها](broker-accounts.md) آمده است. فایل‌های تنظیمات قبلی بدون تغییر قالب قابل استفاده‌اند. accounts می‌تواند شامل حساب با terminal=null باشد. Bridge برای چنین حسابی تا زمان تخصیص Terminal خطای روشن می‌دهد.

Bridge در طول عمر اتصال قفل اشتراکی فایل تنظیمات را نگه می‌دارد. ویرایش CLI قفل انحصاری لازم دارد و در صورت فعالیت هم‌زمان با CONFIG_BUSY پاسخ می‌دهد. مسیر اجرایی پس از تخصیص از همان تنظیمات به‌روز استفاده می‌کند. مسیرهای Windows برای تشخیص تخصیص تکراری Normalize می‌شوند.

چرخهٔ start/status/stop/restart و مدیریت مالکیت فرایند از نسخهٔ 0.5 در [راهنمای Terminal](terminal-lifecycle.md) مستند شده است.
