# آزمون و معیار پذیرش

A2-0004: CI استاندارد در d3310a1 (51422482285) سبز بود. پوشش تکمیلی reconnect، watchdog هنگام ایجاد، timeout و سنجش قفل در SHA بعدی باید جداگانه اعتبارسنجی شود؛ A3 و تصمیم رفتار توقف در reboot هنوز بازند.

**A2-0004 / 10.1.2-C:** کنترل PID گرم بدون enumeration کامل، احراز دوباره در نسل اتصال جدید، و حفظ receipt نامعلوم. تأیید CI و آزمون زنده A3 مستقل‌اند.

[مرحلهٔ 10.1.2-B — هماهنگی شروع ترمینال](STARTUP-COORDINATION.md): تحویل میانی A2-0003 روی fix/rc9-startup-coordination؛ تأیید CI و آزمون زنده A3 جداگانه لازم است. مرحله ۶ حفظ شده و ناقص است.

[مرحلهٔ ۶، Replay آفلاین سه فاز](THREE-PHASE-SIMULATION.md) تحویل جزئی است؛ مدل قیمت، اجرای دوطرفهٔ مستقل و تأیید کامل مرحله باز است. هیچ ارتباطی با Broker ندارد.

آزمون محدود: `PYTHONPATH=src python3 -m unittest discover -s tests -p test_simulation.py -v`؛ جایگزین رگرسیون کامل نیست.

[مرحلهٔ ۴، پایش مستقل ترمینال](terminal-lifecycle.md) در آزمون آفلاین تأیید شد. تایمرها پیش‌فرض خاموش‌اند. پیش از فعال‌سازی، وضعیت سرویس‌های کاربر و مالکیت هر دو نقش را روی VPS بررسی کنید.


[مرحلهٔ ۳، آزمون زمان ورود و خروج](RC8-LATENCY.md) در شبیه‌ساز اجرا شد. اعتبارسنجی روی MT5 و بررسی تأخیرهای نادر روی VPS باز است.


از ریشهٔ مخزن با Python 3.11 یا جدیدتر اجرا کنید. در تغییر رفتار همیشه رگرسیون کامل را انجام دهید. تست اصلی ناظرها را در فرایند مستقل اجرا می‌کند.

```bash
clear
PYTHONPATH=src python3 -m unittest discover -s deploy/accounts -v
PYTHONPATH=src python3 -m unittest discover -s tests -v
bash -n update.sh
python3 scripts/update_handbook.py --check
python3 scripts/file_index.py --check
git diff --check
```

پس از ویرایش، ابتدا مسیرهای موردنظر را stage کنید. سپس python3 scripts/update_handbook.py و python3 scripts/file_index.py را اجرا و خروجی‌ها را بازبینی و stage کنید. CI کنترل تازگی هر دو نمایه را در مجموعه unittest انجام می‌دهد.

آزمون اختیاری تحویل رمز فقط روی نصب آزمایشی systemd با داده تصادفی است. نیازمند کلید میزبان و کاربر runtime است. روی نسخهٔ نصب شده و بازبینی‌شده اجرا کنید.

```bash
clear
sudo /usr/bin/python3 -I /usr/local/libexec/linux-mt5-accounts/check_systemd_credentials.py
```

برای [بنچمارک](RC8-LATENCY.md) و [دموی مجاز](RC9-DEMO.md) گزارش جداگانه تهیه کنید. وضعیت health شبیه‌ساز تأیید اتصال بروکر نیست.
