# Linux-MT5 — v2.1.0 stable / v2.2 dashboard preview

[Mission 03 · owner VPS acceptance](docs/VPS-ACCEPTANCE.md) — Pending host evidence. Candidate installer accepts verified registered MT5 modes 0–2. The audit adapter routes M1 and clock reads to the worker. Dashboard Positions & Orders uses authenticated host snapshots on demand. Coordinated deployment checks packaged web assets.

پلتفرم ماژولار مدیریت دو ترمینال مستقل MT5 روی Linux، با CLI، Account Book، ناظر مستقل، Watchdog، Time Manager و شبیه‌ساز.

[راهنمای افزودن استراتژی](docs/ADD-STRATEGY.md) · [چهار ترکیب حساب و بازیابی](docs/PROFILE-EXECUTION.md)

وضعیت توسعهٔ [اجرای پروفایل](docs/PROFILE-EXECUTION.md) و [کنترل‌های CLI](docs/CLI-V2.md) مستقل از نصب پایدار است. مجوز سفارش کارگزار فعال نشده است.

## نصب کامل روی VPS خام

Ubuntu 24.04 LTS (amd64)، systemd و SSH تعاملی با root. تنها دستور نصب (curl باید برای دریافت اولیه موجود باشد):

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/sina1991/linux-mt5/main/install.sh)
```

نسخه پایدار `v2.1.0` منتشر شده و launcher عمومی همین نسخه را نصب می‌کند. ابتدا رمز کاربر `linux-mt5`، سپس دو فرم Nano برای PROP و PERSONAL باز می‌شوند:

```text
Name     : ""
Server   : ""
Login    : ""
Password : ""
```

Ctrl+X، Y، Enter. رمزها رمزگذاری می‌شوند؛ نصب headless، پیش‌نیازها و تأیید اتصال خودکارند، بدون VNC. نصب تازه به معنی مجوز معامله نیست. برای میزبان موجود از [ارتقای هماهنگ](docs/COORDINATED-DEPLOYMENT.md) استفاده کنید؛ اجرای مجدد نصب خام یا تغییر account-book جایگزین ارتقای کنترل‌شده نیست.

## نسخه‌ها و وضعیت

| نسخه | نقش |
| --- | --- |
| [v1.0.0](https://github.com/sina1991/linux-mt5/releases/tag/v1.0.0) | مرجع تاریخی Management Release؛ ثابت |
| [v2.0.0](https://github.com/sina1991/linux-mt5/releases/tag/v2.0.0) | مرجع Stable Core؛ محفوظ |
| v2.1.0 | CLI واحد `mt5`؛ نسخه مدیریت، وضعیت انتشار در GitHub |
| v2.2.x | داشبورد سبک؛ پس از تثبیت CLI |

**وضعیت:** نامزد rc3 با ارتقای هماهنگ، راه‌اندازی، Rollback به rc2 و اتصال مجدد دو حساب DEMO توسط مالک اعتبارسنجی شده است. این شاهد، نصب خام نسخه نهایی یا اجرای سفارش نیست. شاهد مستقل UTC و اعتبارسنجی offset همچنان باز است. جزئیات دقیق SHA و آزمون‌ها در [وضعیت پروژه](docs/PROJECT_STATE.md).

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

## Dashboard development preview (2.2.0a10)

See [DASHBOARD](docs/DASHBOARD.md). V39 shell, independent account catalogue, saved active phases and cross-profile planning chains. Mission 04 adds a root-owned execution fence and an isolated local cash-account engine using the existing chain policy. Root can explicitly start/resume transient per-profile services and request pause. The authenticated management dashboard can request pause and launch only an explicitly root-armed local ticket; broker dispatch remains blocked. The dashboard remains read-only by default; external/mixed execution is blocked by the existing order policy. Not part of stable installation.

The a10 private broker-only contract adds durable account ownership across pairs, pinned identity and risk, exact settlement receipts and an acknowledged publication fence. Offline fixture verified; no credential-backed launcher or external/mixed dispatch is enabled.
