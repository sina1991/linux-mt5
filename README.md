# Linux-MT5

[نامزد 27-15 — V3.0.1L / V3.0.1D / V3.0.3-M](docs/DASHBOARD-27-15.md)

[نسخهٔ موقت دو پروفایل 27-11](docs/TEMP-27-11.md)

مدیریت دو ترمینال مستقل PROP و PERSONAL، اجرای زنجیرهٔ سه‌فاز و پایش هر دو سمت در Ubuntu.

| هدف | راهنما |
|---|---|
| وضعیت توسعه و پذیرش | [وضعیت پروژه](docs/PROJECT_STATE.md) |
| سرور خام | [نصب اولیه](docs/FRESH-INSTALL.md) |
| سرور فعال | [ارتقا و بازگشت](docs/COORDINATED-DEPLOYMENT.md) |
| پنل، تمرین بدون معامله و ورود | [Dashboard](docs/DASHBOARD.md) |
| اجرای اتوماتیک | [Full Automatic](docs/PROFILE-EXECUTION.md) |
| خط فرمان | [CLI](docs/CLI-V2-IMPLEMENTATION.md) |
| توسعه و عیب‌یابی | [فهرست همهٔ مستندات](docs/INDEX.md) |

## استفاده فعلی

```bash
trade --version
mt5-admin doctor
sudo mt5-account list
sudo mt5-account status prop
sudo mt5-account status personal
trade --backend mt5 mt5 terminal status PROP
```

از نسخه 2.1.0 فرمان `mt5` در کنار CLIهای قبلی ارائه می‌شود؛ در v2.0.0 وجود ندارد. از `mt5 status` برای نمایش خلاصه، `mt5 status --full` برای حالت کامل و `mt5 time diagnose` برای تفکیک sync میزبان از شاهد UTC استفاده کنید. [فرمان‌ها، محدودیت‌ها و آزمون‌های نامزد](docs/CLI-V2-IMPLEMENTATION.md).

[نصب تازه](docs/FRESH-INSTALL.md) · [ارتقای هماهنگ](docs/COORDINATED-DEPLOYMENT.md) · [راهنمای عملیات](docs/RC9-ACCOUNTS.md) · [تست](docs/TESTING.md)

## توسعه

- شروع ایجنت: [AGENTS.md](AGENTS.md)، [NEXT-AGENT.md](docs/NEXT-AGENT.md)، [PROJECT_STATE.md](docs/PROJECT_STATE.md).
- شاخه `develop/v2.1`: [قرارداد CLI](docs/CLI-V2.md)، [چک‌لیست](docs/TASKS.md) و [نقشه ماژول‌ها](docs/MODULES.md).
- پس از تثبیت 2.1، داشبورد 2.2 با همان Core و API مستقل.
- برای مرجع تخصصی فقط بخش مرتبط [Handbook](docs/AGENT_HANDBOOK.md) را بخوانید؛ [تاریخچه کامل نسخه‌ها](CHANGELOG.md) و [مستندات تاریخی ثابت](https://github.com/sina1991/linux-mt5/tree/v2.0.0) حفظ شده‌اند.

مسیرهای محدود `--resume-accounts` و `--repair-boot` فقط برای نامزد قدیمی نصب نیمه‌تمام هستند؛ برای نصب سالم یا ارتقا استفاده نشوند.
