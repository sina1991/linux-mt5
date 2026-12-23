# نصب، به‌روزرسانی و بازگشت

**A2-0004 / 10.1.2-C:** کنترل PID گرم بدون enumeration کامل، احراز دوباره در نسل اتصال جدید، و حفظ receipt نامعلوم. تأیید CI و آزمون زنده A3 مستقل‌اند.

[مرحلهٔ 10.1.2-B — هماهنگی شروع ترمینال](STARTUP-COORDINATION.md): تحویل میانی A2-0003 روی fix/rc9-startup-coordination؛ تأیید CI و آزمون زنده A3 جداگانه لازم است. مرحله ۶ حفظ شده و ناقص است.

[مرحلهٔ ۶، Replay آفلاین سه فاز](THREE-PHASE-SIMULATION.md) تحویل جزئی است؛ مدل قیمت، اجرای دوطرفهٔ مستقل و تأیید کامل مرحله باز است. هیچ ارتباطی با Broker ندارد.

[مرحلهٔ ۵، کلیدهای ناظر و مقایسهٔ نصب](RC9-ACCOUNTS.md) در آزمون آفلاین بررسی شد. پیش از نصب روی VPS از install.py check استفاده کنید.


[راه‌اندازی Ubuntu](ubuntu-operations.md) · [ناظر اختیاری و مهاجرت](RC9-ACCOUNTS.md)

به عنوان کاربر runtime، در checkout موجود و تمیز، وضعیت را ببینید. پیش از نصب در پنجرهٔ نگهداری از نبود عملیات معلق اطمینان حاصل کنید. در صورت تغییر محلی توقف کنید. نام و SHA انتشار قبلی را نگه دارید.

```bash
clear
cd "$HOME/src/linux-mt5" || exit 1
git status --short
git branch --show-current
git rev-parse HEAD
systemctl list-units 'linux-mt5-account-*' --all --no-pager
systemctl --user list-units 'linux-mt5-*' --all --no-pager
```

برای اولین دریافت شاخه در checkout موجود اجرا کنید.

```bash
clear
test -z "$(git status --porcelain)" &&
git fetch origin feat/rc9-2-project-standard &&
git switch feat/rc9-2-project-standard &&
bash update.sh check
```

برای نصب تازه CLI از bash install.sh استفاده کنید. برای ارتقا پس از بازبینی هدف، bash update.sh را اجرا کنید. فقط fast-forward روی شاخهٔ مشخص و origin رسمی مجاز است. انتشار قبلی در previous باقی می‌ماند. CLI با Python استاندارد کار می‌کند. این مرحله schema یا دفتر کاربر را ویرایش نمی‌کند. مهاجرت داده و restart لازم نیست. فرایندهای جاری تا شروع مجدد کد قبلی را دارند. سرویس‌های root و ترمینال‌ها خودکار تغییر نمی‌کنند. برای انتقال سرویس‌های حساب از راهنمای جداگانه استفاده کنید.

```bash
clear
"$HOME/.local/bin/trade" --version
"$HOME/.local/bin/trade" mt5 health
"$HOME/.local/bin/mt5-admin" doctor
```

در صورت خرابی CLI یک بار bash update.sh rollback را اجرا کنید. این فرمان previous را فعال می‌کند و HEAD سورس را تغییر نمی‌دهد. برای بازگشت سورس تمیز به شاخهٔ پیشین git switch release/v1.0.0 را انجام دهید. اگر آزمون پیش از نصب شکست خورد CLI قبلی فعال است و rollback لازم نیست. برای بازیابی دفتر از [رویهٔ عملیاتی](RC6-OPERATIONS.md) استفاده کنید.

## ارتقای دفتر رزرو

پیش از ارتقا در پنجرهٔ نگهداری و پس از بررسی وضعیت سرویس‌ها، با کاربر runtime و تنظیمات همان نصب از دفتر پشتیبان بگیرید.

```bash
clear
"$HOME/.local/bin/mt5-admin" backup "$HOME/mt5-backup-$(date -u +%Y%m%dT%H%M%SZ)"
```

Store در نخستین اتصال، نمایهٔ pending_chains را در SQLite دارای JSON ایجاد می‌کند. ساختار ردیف‌ها تغییر نمی‌کند. نسخه‌های قدیمی حفاظت رزرو پس از جبران را ندارند. هنگام pending از بازگشت به اجرای معامله با نسخه قبلی خودداری کنید. فرایندهای طولانی‌مدت برای دریافت کد تازه نیاز به راه‌اندازی مجدد کنترل‌شده دارند. قبل از آن از نبود سفارش در حال ارسال مطمئن شوید. update.sh این سرویس‌ها را تغییر نمی‌دهد.
