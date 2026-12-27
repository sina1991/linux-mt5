# Linux-MT5 v2.2.0

**develop/v2.3** — ورود به نمونه‌های تازهٔ تیک نیاز دارد. ثبت دستی شاهد UTC اختیاری است. پذیرش مشاهدهٔ VPS برای `10a665e` ثبت شده و پذیرش نامزد جدید هنوز باز است. [Time Manager](docs/TIME-MANAGER.md)

Coordinated backup now recognizes the exact Shared Login dashboard socket enablement and supports explicit staged-only supersession. [Coordinated deployment](docs/COORDINATED-DEPLOYMENT.md)

Owner VPS checks for stages 1–10 [راهنمای آزمون VPS](docs/VPS-STEP-CHECKS.md)

Cold MT5 startup now records the process only after one terminal from the new Windows job remains stable. Existing, ambiguous and unrelated processes require review. VPS reboot acceptance is pending.

Guarded terminal release and start are available through the runtime CLI and local management dashboard. See [Dashboard](docs/DASHBOARD.md). VPS acceptance pending.

Shared Login 42 · Fresh interactive installs use one mt5-linux identity selected by the root-owned /etc/30na-mt5-linux marker. Existing hosts retain linux-mt5. Both verified live balances are required. VPS acceptance pending.

**VPS acceptance:** Owner reported first-run fresh-install PASS for `9a39757` and post-reboot PASS for both accounts. Boot-time observer retries and independent clock evidence remain open. See [verification evidence](docs/FRESH-FINAL-VERIFICATION.md).

Same-SHA fresh installer recovery: encrypted-only prepared checkpoint, runtime-ready and accounts-ready checkpoints, retained payload/adapter checks and exact saved binding validation; completed hosts remain rejected. Owner recovered 146e498 with 0b1c8eb helper and post-reboot PASS (PROP restarts=1, PERSONAL=2); no orders, clock evidence and full VPS gates pending. New resume path requires live acceptance.

Fresh account activation: owner rebuild of 146e498 reached 85% then TERMINAL_BUSY; PROP later verified/owned, PERSONAL inactive. Bounded retries for the two idempotent startup-policy flags on explicit lock rejection and status reads only; known-SHA final verification recovery extended. Fresh-install/reboot proof for this revision pending.

Fresh installer progress: public package/download output and milestone percentages stream to the terminal and root-only log; account diagnostics remain private, blank Nano forms and verified per-account balance are preserved. Fresh install of this revision and reboot acceptance remain owner tests.

[Fresh final verification recovery](docs/FRESH-FINAL-VERIFICATION.md) — Owner observed TERMINAL_BUSY at final verification of 82dd673 on 26 Dec 2026; both accounts subsequently authenticated and empty via the live observer. Verified-only recovery and bounded busy retry added. Owner verified recovery completion and post-reboot account readiness on 82dd673 (26 Dec 2026 UTC); observer auto-restarts PROP=2/PERSONAL=1. Remaining VPS gates pending.

**2.3.0a1 · develop/v2.3** — [30nA shared login](docs/SHARED-LOGIN.md) adds optional owner-only read access via a systemd socket. Local access remains independent. VPS acceptance pending. Release information below applies to 2.2.0.

[v2.2.0 software distribution](docs/RELEASE-2.2.md) · VPS acceptance pending. Public main remains on v2.1.0. Use the tagged installer for this version.


[Mission 03 · owner VPS acceptance](docs/VPS-ACCEPTANCE.md) — Pending host evidence. Candidate installer accepts verified registered MT5 modes 0–2. The audit adapter routes M1 and clock reads to the worker. Dashboard Positions & Orders uses authenticated host snapshots on demand. Coordinated deployment checks packaged web assets.

پلتفرم ماژولار مدیریت دو ترمینال مستقل MT5 روی Linux، با CLI، Account Book، ناظر مستقل، Watchdog، Time Manager و شبیه‌ساز.

[راهنمای افزودن استراتژی](docs/ADD-STRATEGY.md) · [چهار ترکیب حساب و بازیابی](docs/PROFILE-EXECUTION.md)

وضعیت توسعهٔ [اجرای پروفایل](docs/PROFILE-EXECUTION.md) و [کنترل‌های CLI](docs/CLI-V2.md) مستقل از نصب پایدار است. مجوز سفارش کارگزار فعال نشده است.

## نصب کامل روی VPS خام

Ubuntu 24.04 LTS (amd64)، systemd و SSH تعاملی با root. تنها دستور نصب (curl باید برای دریافت اولیه موجود باشد):

```bash
(
  set -euo pipefail
  f=$(mktemp)
  trap 'rm -f -- "$f"' EXIT
  curl -fsSL https://raw.githubusercontent.com/sina1991/linux-mt5/v2.2.0/install.sh -o "$f"
  printf '%s  %s\n' 300d2e7417e8fd5f3841a8363834dce042fa546d75730e797f99489fbe2156bb "$f" | sha256sum -c -
  bash "$f" --fresh v2.2.0
)
```

دستور بالا نسخه `v2.2.0` را از تگ نصب می‌کند. ابتدا رمز کاربر `linux-mt5`، سپس دو فرم Nano برای PROP و PERSONAL باز می‌شوند:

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

## داشبورد و مجوزها

در نشست کاربر linux-mt5 اجرا کنید.

```bash
~/.local/bin/mt5-dashboard --port 8765
```

[راهنمای دسترسی محلی](docs/DASHBOARD.md) و [اجرای پروفایل](docs/PROFILE-EXECUTION.md) را بخوانید. توکن نشست را منتشر نکنید. فعال‌سازی معامله به حساب انتخاب‌شده و بوت جاری محدود است. قبل از استفاده، پذیرش میزبان را کامل کنید.
