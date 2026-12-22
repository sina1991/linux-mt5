# اتصال MT5 در نسخهٔ 0.2

نوع حساب را کاربر انتخاب می‌کند. Worker برای Demo، Real و Contest مسیر یکسانی دارد و trade_mode را فقط به‌عنوان اطلاعات برمی‌گرداند. کنترل login/server، مجوز Terminal و مجوز Broker حفظ شده است. اجباری برای ارائهٔ حساب Demo یا آزمون فقط‌خواندنی پیش از معامله وجود ندارد.

## تنظیم اتصال

پیش‌نیاز، Windows Python دارای بستهٔ MetaTrader5 در محیط Windows یا Wine و یک Terminal نصب‌شده است. نصب این اجزا و تخصیص سرویس‌های VPS در این تغییر انجام نشده است. command آرایهٔ فرمان اجرا است و از Shell عبور نمی‌کند. محیط Wine از متغیرهای محیطی فرایند، از جمله WINEPREFIX، استفاده می‌کند.

فایل تنظیمات محلی نمونه به این صورت است. اطلاعات را با حساب انتخابی خودتان جایگزین کنید. فایل تنظیمات شخصی را Commit نکنید.

```json
{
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

Bridge.request رابط داخلی Transport است. برای open و close شناسهٔ درخواست لازم دارد و قبل از I/O رزرو پایدار می‌نویسد. این رابط جایگزین Executor عمومی و Risk نیست. مسیر عمومی CLI ورود/خروج روی Broker در این نسخه هنوز متصل نشده و با خطای روشن پاسخ می‌دهد. مسیر Simulator قبلی همچنان فعال است.

Worker در طول عمر یک Bridge بین درخواست‌ها استفادهٔ مجدد می‌شود. CLI یک‌باره پس از فرمان Worker را می‌بندد. درخواست نامعلوم پس از Restart نیز دوباره ارسال نمی‌شود. نبود نتیجهٔ قطعی به‌عنوان filled گزارش نمی‌شود.

تست‌ها از MetaTrader5 ساختگی و subprocess محلی استفاده می‌کنند. اجرای واقعی Wine/MT5 و معامله در حساب کاربر انجام نشده است. این محدودیت شواهد آزمون است و محدودیت نوع حساب در محصول ایجاد نمی‌کند.
