# مدیریت حساب و تخصیص Terminal

فرمان‌های این راهنما مربوط به Backend MT5 هستند. نوع حساب را کاربر انتخاب می‌کند و در ثبت یا اجرای آن شرط Demo وجود ندارد. این فرمان‌ها روی محیطی اجرا می‌شوند که پلتفرم و فایل تنظیمات متعلق به همان کاربر در آن در دسترس‌اند.

## ایجاد تنظیمات اولیه

برای هر مجموعهٔ Terminal یک HOME مشترک برای Ledger و قفل‌ها انتخاب کنید. تنظیمات و محیط Wine باید با همان مجموعه سازگار باشند. مثال زیر مسیرها را از محیط همان کاربر می‌گیرد.

```bash
export LINUX_MT5_HOME="$HOME/.local/state/linux-mt5"
export LINUX_MT5_BRIDGE_CONFIG="$HOME/.config/linux-mt5/bridge.json"
./trade --backend mt5 account init \
  --command-json '["wine", "C:\\Python311\\python.exe"]' --risk-percent 2
```

init فایل جدید را می‌سازد و فایل موجود را بازنویسی نمی‌کند. command مسیر Windows Python دارای MetaTrader5 است. مقدار risk_percent نمونهٔ تنظیم است و کاربر آن را تعیین می‌کند. فایل‌های تنظیمات نسخه‌های قبلی بدون Migration اجباری قابل استفاده‌اند.

## ثبت Terminal نصب‌شده و افزودن حساب

```bash
./trade --backend mt5 mt5 terminal register T01 \
  --path 'C:\Accounts\Slot01\terminal64.exe'
./trade --backend mt5 account add PROP \
  --login 58585858 --server YOUR_BROKER_SERVER --password-env PROP_PASSWORD
./trade --backend mt5 account assign PROP --terminal T01
```

ثبت Terminal فقط مسیر یک نصب موجود را ثبت می‌کند. terminal register نصب یا کپی فایل انجام نمی‌دهد. راه‌اندازی/توقف فرایند در فرمان‌های جداگانهٔ terminal start/stop پیاده شده و در [راهنمای چرخهٔ Terminal](terminal-lifecycle.md) آمده است. خروجی installation_performed=false همین موضوع را مشخص می‌کند.

حساب را می‌توان از ابتدا با --terminal T01 ثبت کرد. مسیر کامل Terminal نیز به‌جای شناسه پذیرفته می‌شود. حساب بدون Terminal ذخیره می‌شود و تا زمان تخصیص، برای اتصال یا اجرا خطای TERMINAL_NOT_ASSIGNED دریافت می‌کند. Terminal برای یک حساب یکتا است.

## دریافت رمز و بررسی اتصال

```bash
read -r -s -p 'MT5 password: ' PROP_PASSWORD
export PROP_PASSWORD
./trade --backend mt5 account verify PROP
./trade --backend mt5 account status PROP
./trade --backend mt5 account balance PROP
./trade --backend mt5 account equity PROP
```

رمز از متغیر محیطی دریافت می‌شود. account add فقط نام متغیر را ذخیره می‌کند و مقدار رمز را در فایل، Ledger یا Log ثبت نمی‌کند. این نسخه Vault دائمی رمز و گزینهٔ password-prompt برای ذخیرهٔ رمز ندارد. متغیر باید در محیط فرایندهای بعدیِ نیازمند اتصال نیز موجود باشد.

verify و status به Terminal مربوط به حساب متصل می‌شوند. verified=true فقط پس از تطبیق login/server مشاهده‌شده برگردانده می‌شود. وضعیت Balance، Equity، ارز، نوع حساب و مجوزهای گزارش‌شدهٔ MT5 برگردانده می‌شود. account list و show اطلاعات ثبت‌شده را بدون اتصال شبکه می‌خوانند. پایش دوره‌ای با account watch و خواندن Cache با account last در [راهنمای پایش](account-monitor.md) آمده است.

## فهرست، ویرایش و حذف

```bash
./trade --backend mt5 account list
./trade --backend mt5 account show PROP
./trade --backend mt5 mt5 terminal list
./trade --backend mt5 account edit PROP --password-env UPDATED_PROP_PASSWORD
./trade --backend mt5 account edit PROP --login 58585859 --server ANOTHER_SERVER
./trade --backend mt5 account unassign PROP
./trade --backend mt5 account remove PROP
./trade --backend mt5 mt5 terminal remove T01
```

حذف حساب یا تغییر هویت/تخصیص، نبود درخواست نامشخص محلی و نبود موقعیت یا Pending order در حساب قبلی را بررسی می‌کند. اگر حساب قبلی قابل بررسی نباشد، تغییر مخرب متادیتا متوقف می‌شود. تغییر نام متغیر رمز برای بازیابی اتصال، هویت حساب را تغییر نمی‌دهد.

لغو تخصیص و حذف حساب باعث بسته‌شدن معامله یا خاموش‌شدن Terminal نمی‌شود. حذف ثبت Terminal فایل یا فرایند آن را حذف نمی‌کند و برای Terminal تخصیص‌یافته مجاز نیست. Ledger معاملات حذف نمی‌شود. تغییر تخصیص پس از معامله، رسید قبلی را برای حساب جدید قابل استفاده نمی‌کند.

## هم‌زمانی و سازگاری

نوشتن متادیتا اتمیک است. فایل به‌صورت کامل نوشته و fsync می‌شود و سپس جایگزین می‌شود. مجوز فایل نوشته‌شده 0600 است. قفل فایل تنظیمات کنار همان فایل ایجاد می‌شود، بنابراین کاربر اجراکننده برای ایجاد آن و ویرایش CLI به دسترسی مناسب روی پوشهٔ تنظیمات نیاز دارد.

Bridgeهای در حال کار قفل اشتراکی دارند و مدیریت متادیتا قفل انحصاری می‌گیرد. CONFIG_BUSY یعنی یک فرایند دیگر هنوز از تنظیمات استفاده می‌کند. پس از پایان آن عملیات، فرمان مدیریت می‌تواند دوباره اجرا شود. تغییر دستی فایل هنگام کار Bridge با CONFIG_CHANGED تشخیص داده می‌شود و مستلزم بازکردن مجدد اتصال است.

شکل CLI تک‌خطی قبلی نیز قابل استفاده است.

```bash
./trade --backend mt5 -account -add PROP -login 58585858 \
  -server YOUR_BROKER_SERVER -password-env PROP_PASSWORD
./trade --backend mt5 -mt5 -terminal -assign T01 -account PROP
```

تغییر Algo Trading از CLI، نصب خودکار Terminal و Vault رمز همچنان در ادامهٔ توسعه هستند. در این نسخه وضعیت مجوزها خوانده می‌شود و تغییر متادیتا به‌عنوان فعال‌شدن Algo Trading گزارش نمی‌شود.

ثبت Terminal تحت مدیریت در حال اجرا تا توقف آن یا reset وضعیت قدیمیِ تأییدشده حذف نمی‌شود. remove فقط ثبت را حذف می‌کند.
