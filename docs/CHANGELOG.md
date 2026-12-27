# تاریخچه تغییرات

## 2.3.0rc1

Full Automatic dashboard, 27-13 themes, phase planning, strategy lessons and session evidence. See [acceptance](DASHBOARD-27-13.md).

**A2-0008 — Coordinated Deployment:** با مجوز A1 Time Manager در SHA `07f7ce844eae6226fd8d1835de88eefe39edbd9d` در development ادغام شد. شاخهٔ deployment مستقل و هنوز بدون مجوز نصب/ادغام است. [راهنما](COORDINATED-DEPLOYMENT.md). آزمون آفلاین جایگزین شواهد A3 نیست.


**A2-0007 / 10.1.11 — Time Manager:** توسعه روی شاخهٔ مستقل `feat/time-manager`؛ [راهنمای زمان](TIME-MANAGER.md). قرارداد tick_offset_minutes مستقل هر حساب، مشاهده UTC با شاهد مستقل و TTL، نمونه‌های advancing tick و کنترل fail-closed ورود جدید اضافه شده‌اند. عدد 120 فقط نامزد تنظیم اولیه است؛ UTC مطلق VPS و قرارداد timestamp واقعی Broker هنوز به تأیید A3 نیاز دارند. ادغام و استقرار غیرمجاز؛ Stage 6 ناقص و A2-0006 با تأیید A1 در شاخهٔ توسعه به صورت fast-forward تا `bc0937141aee15b5476fe5b75e11d390b8a49662` ادغام شد.
**A2-0006 — Terminal Desired State:** شاخهٔ مستقل `feat/terminal-desired-state` دارای سیاست مستقل enabled، desired_running، autostart، watchdog_recovery و hold محدود به Boot ID در کنار receipt هویت فرایند است. توقف CLI پیش‌فرض دائمی است؛ توقف موقت و ExecStop سرویس قصد دائمی را تغییر نمی‌دهند. بدون سیاست صریح راه‌اندازی خودکار یا اتصال ناظر مجاز نیست. [راهنما](TERMINAL-DESIRED-STATE.md). ادغام انجام شد. استقرار به مجوز A1 و اعتبارسنجی زنده A3 نیاز دارد؛ Stage 6 و Clock Health خارج از دامنه‌اند.


**A2-0005 / 10.1.2-D — وضعیت مصوب A1:** توسعهٔ Startup Coordination با Fast-forward به `feat/rc9-2-project-standard` پذیرفته شد (مبنای تاییدشده: `b041d7c464e3ad166a042a2fa73d9bbca1742ca5`). اعتبارسنجی آفلاین در [CI استاندارد 51423901587](https://github.com/sina1991/linux-mt5/actions/runs/51423901587) و [تولید مستندات 51423901478](https://github.com/sina1991/linux-mt5/actions/runs/51423901478) موفق بود: 407 آزمون در هر نسخه Python 3.11–3.13، شامل 22 تست Startup و اجرای مجموعهٔ 43 تست آداپتور. تأیید زنده VPS توسط A3 هنوز باز است و استقرار مجاز نیست. Stage 6 شبیه‌سازی ناقص و متوقف است؛ Clock Health صرفاً برنامه‌ریزی شده و آغاز توسعهٔ آن یا ادامهٔ Stage 6 نیازمند مأموریت جداگانه است. این وضعیت بر یادداشت‌های تاریخی مراحل B/C مقدم است.


**A2-0004 / 10.1.2-C:** کنترل PID گرم بدون enumeration کامل، احراز دوباره در نسل اتصال جدید، و حفظ receipt نامعلوم. تأیید CI و آزمون زنده A3 مستقل‌اند.

[تاریخچهٔ اصلی نسخه‌ها](../CHANGELOG.md) · [وضعیت شاخه و کامیت مرجع](PROJECT_STATE.md)

ورودی هر مرحله در CHANGELOG ریشه نگهداری می‌شود. در تغییر رفتار، روش مهاجرت و محدودیت سازگاری را همراه ورودی ثبت کنید.

A2-0007 — پس از شکست TerminateProcess فقط سیگنال پایان روی همان handle احراز‌شده توقف را تأیید می‌کند.
