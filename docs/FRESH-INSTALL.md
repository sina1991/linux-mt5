# نصب کامل تک‌فرمانی Linux-MT5 v1.0.1

نسخه مرجع v1.0.0 روی `f63751e78f150879a6e5803e00bc8ba016f66a47` بدون تغییر می‌ماند. نسخه 1.0.1 کاندیدای مدیریت DEMO است؛ تأیید VPS و reboot از CI جدا هستند.

## نصب روی Ubuntu خام

Ubuntu 24.04 amd64، systemd فعال، دسترسی root و ترمینال SSH تعاملی لازم است. پس از تأیید و انتشار تگ:

```bash
sudo -i bash -c 'bash <(curl -fsSL https://raw.githubusercontent.com/sina1991/linux-mt5/v1.0.1/install.sh)'
```

برای نامزد پیش از انتشار، به جای تگ در URL از SHA کامل تحویل استفاده کنید و بعد از پرانتز `--fresh SHA` بدهید. اسکریپت همان revision را در checkout اختصاصی root-owned دریافت می‌کند. اجرای `bash install.sh` داخل checkout همچنان نصب CLI کاربر است، نه نصب کامل سرور.

این نصب یک‌بار ورودی تعاملی می‌گیرد: رمز Linux برای linux-mt5 و اطلاعات دو حساب DEMO. در صورت تمایل رمز انتخابی خود را در prompt وارد کنید؛ رمز ثابت عمومی در مخزن قرار نمی‌گیرد. ورود SSH موجود و سیاست SSH تغییر نمی‌کنند. کلید عمومی root روی کاربر تازه کپی می‌شود، اگر مقصد از قبل وجود نداشته باشد.

WineHQ stable 11.0.0.0~noble-1، Python Windows 3.11.9، NumPy 1.26.4 و MetaTrader5 5.0.6231 استفاده می‌شوند. هش دو installer برابر بایت‌هایی است که در نصب دستی کاربر مشاهده شده بودند؛ این هش‌ها تأیید مستقل امضای سازنده نیستند. در صورت تغییر vendor bootstrapper نصب متوقف می‌شود. نصب MT5 با /auto در prefix آزمایشی و سپس ساخت دو slot مستقل از فایل‌های exe/dll انجام می‌شود. Xvfb فقط محلی است؛ VNC یا انتقال از VPS قبلی نیاز نیست. Wine daemon قبل از شروع ترمینال‌ها در سرویس مستقل warm می‌شود. START/STOP تحت قفل مشترک Wine انجام می‌شوند.

## حساب‌های قابل انتخاب

`sudo mt5-account book list` فهرست شماره‌های ثبت‌شده را نمایش می‌دهد.

```bash
sudo mt5-account book add
sudo cat /etc/linux-mt5/account-book/account-1.txt
sudoedit /etc/linux-mt5/account-book/account-1.txt
sudo mt5-account book password 1
sudo mt5-account book select 1 prop
```

فایل هر شماره:

```text
Name     : Example
Type     : Forex Hedged USD
Server   : MetaQuotes-Demo
Login    : 12345678
Password : [encrypted]
Role     : Prop
```

Role می‌تواند Prop، Personal یا Reserve باشد. Password فیلد نمایشی است؛ رمز را در فایل ننویسید. رمز MASTER با prompt مخفی وارد و با کلید میزبان encrypt می‌شود، ciphertext و binding در پوشه secrets با مجوز root-only قرار می‌گیرند. تغییر Login/Server نیازمند رمز دوباره است. حساب Reserve تا زمان انتخاب در یکی از دو slot ذخیره‌شده اما تأییدنشده است. برای انتخاب Personal دستور `sudo mt5-account book select 2 personal` استفاده شود. انتخاب همان هویت در دو نقش رد می‌شود.

ثبت واقعی همراه با Balance فقط پس از تطبیق هویت DEMO و دریافت status زنده اعلام می‌شود. تغییر هویت نقش فعال نیازمند تأیید توقف نویسندگان خارجی، خاموش بودن writerهای محلی، exposure صفر مستقل و ledger بدون تاریخچه سفارش است. تغییر چند فایل اتمیک نیست؛ در صورت وقفه قبل از تطبیق، فایل selection pending مانع ادامه کورکورانه می‌شود. اگر اتصال حساب جدید ناموفق بود، رمز یا همان مشخصات را اصلاح و همان شماره را انتخاب کنید. هیچ رسید نامعلوم یا account history پاک نمی‌شود.

## خروجی پایانی و تأیید reboot

نصب پس از دریافت حساب‌ها clear می‌کند، SHA، نسخه Wine/CLI، doctor، هش adapter، managed ownership، balance، exposure، observer/watchdog/terminal enablement و Time Manager را نشان می‌دهد. خطای quote stale به دلیل تعطیلی بازار دیگر مانع خواندن exposure نیست. گیت UTC و offset دستکاری نمی‌شود؛ مقدار اولیه 120 برای حساب تازه است، offset صریح سابق حفظ می‌شود. ریسک و اجرای سفارش عمداً فعال نمی‌شوند.

پس از PASS نصب، با مجوز کاربر یک reboot واقعی اجرا کرده و پس از اتصال مجدد:

```bash
sudo mt5-account status prop
sudo mt5-account status personal
sudo mt5-account exposure prop
sudo mt5-account exposure personal
sudo -iu linux-mt5 bash -c 'export PATH="$HOME/.local/bin:$PATH"; eval "$(mt5-admin env)"; mt5-admin doctor; trade --backend mt5 mt5 terminal status PROP; trade --backend mt5 mt5 terminal status PERSONAL'
```

با نشست SSH خود linux-mt5 تایمرها را نیز بررسی کنید. Watchdog فقط با رسید معتبر همان boot و intent مجاز از START helper استفاده می‌کند و محدودیت سه تلاش در 300 ثانیه را حفظ می‌کند. هر receipt نامعلوم نیازمند بررسی اپراتور است، نه reset خودکار.

اجرای دوباره همان SHA برای نصب ناقص/سالم فقط در مسیر fresh marker مجاز است. برای نصب‌های قبلی بدون marker از Coordinated Deployment استفاده کنید. ارتقای موجود و rollback روی VPS در این مأموریت تأیید نشده‌اند. نسخه پایدار پس از تأیید مستقل نصب خام و reboot.
