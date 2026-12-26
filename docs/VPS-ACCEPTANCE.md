# پذیرش عملیاتی ۲٫۲ — اجرای مالک

[Fresh final verification recovery](FRESH-FINAL-VERIFICATION.md) — Owner observed TERMINAL_BUSY at final verification of 82dd673 on 26 Dec 2026; both accounts subsequently authenticated and empty via the live observer. Verified-only recovery and bounded busy retry added. Owner verified recovery completion and post-reboot account readiness on 82dd673 (26 Dec 2026 UTC); observer auto-restarts PROP=2/PERSONAL=1. Remaining VPS gates pending.

[v2.2.0 software distribution](RELEASE-2.2.md) · VPS acceptance pending. Public main remains on v2.1.0. Use the tagged installer for this version.

مبنای توسعه مأموریت ۰۲ روی 1ffab10ef27a32ea26bcbba7c3685ae4ba00bf5e با [CI](https://github.com/sina1991/linux-mt5/actions/runs/51858423207) و [اجرای دوم](https://github.com/sina1991/linux-mt5/actions/runs/51858423190) موفق بود. برای نامزد جدید SHA کامل گزارش تحویل و هر دو اجرای سبز همان SHA را کنترل کنید. تمام ردیف‌های VPS فعلاً بدون شاهد هستند. دستورات در Bash تعاملی root اجرا می‌شوند. در خطا متوقف شوید. از ارسال رمز، توکن، Login، IP، لاگ خام، اطلاعات حساب یا فایل‌های خصوصی خودداری کنید. هیچ مرحله‌ای نیاز به فعال‌سازی معامله ندارد.

## ۱. شناسایی میزبان

```bash
id -u
. /etc/os-release
echo "$ID $VERSION_ID $(uname -m) $(cat /proc/1/comm)"
df -h /
free -h
command -v curl
sha256sum /proc/sys/kernel/random/boot_id | cut -c1-16
timedatectl show -p NTP -p NTPSynchronized
for p in /etc/linux-mt5 /var/lib/linux-mt5-{fresh,deployment} /usr/local/sbin/mt5-account /home/linux-mt5/.local/opt/linux-mt5/current; do
  if [[ -e "$p" || -L "$p" ]]; then echo "Found $p"; fi
done
if id linux-mt5 >/dev/null 2>&1; then runuser -u linux-mt5 -- /home/linux-mt5/.local/bin/mt5 --version; fi
systemctl show linux-mt5-account-{prop,personal}.service -p Id -p LoadState -p ActiveState -p UnitFileState
```

## ۲. فقط روی Ubuntu 24.04 amd64 خام با systemd و curl

بلوک واحد نصب تعاملی. در صورت وجود حتی نصب ناقص به بررسی میزبان برگردید. رمز محلی و دو حساب متمایز را مطابق [نصب](FRESH-INSTALL.md) فقط روی سرور وارد کنید. نصب عمومی main همچنان نسخه پایدار است.

```bash
(
  set -euo pipefail
  read -rp 'Candidate SHA: ' sha
  [[ $EUID == 0 && $sha =~ ^[0-9a-f]{40}$ ]]
  if id linux-mt5 &>/dev/null; then exit 2; fi
  for p in /etc/linux-mt5 /var/lib/linux-mt5-{fresh,deployment} /usr/local/sbin/mt5-account /home/linux-mt5; do [[ ! -e $p && ! -L $p ]]; done
  f=$(mktemp)
  trap 'rm -f -- "$f"' EXIT
  curl -fsSL "https://raw.githubusercontent.com/sina1991/linux-mt5/$sha/install.sh" -o "$f"
  printf '%s  %s\n' 300d2e7417e8fd5f3841a8363834dce042fa546d75730e797f99489fbe2156bb "$f" | sha256sum -c -
  bash "$f" --fresh "$sha"
)
```

## ۳. مسیر مستقل ارتقا و بازگشت

روی میزبان آزمون جداگانه با نصب پایدار تأییدشده 042c35494ca90f6589c9ea0465ab0731dc3f2a3f شروع کنید. نسخه CLI، کد نصب‌شده، وضعیت سرویس‌ها، تیک و مالکیت، offset، تنظیمات و تعداد حساب و Slot را محلی ثبت کنید. marker نصب اولیه به‌تنهایی نسخه جاری را ثابت نمی‌کند. از داده‌ها و کلید میزبان نسخه محافظت‌شده بگیرید. ابتدا فقط plan را اجرا کنید.

```bash
(
  set -euo pipefail
  read -rp 'Candidate SHA: ' sha
  [[ $sha =~ ^[0-9a-f]{40}$ ]]
  umask 022
  src=/opt/linux-mt5/$sha
  mkdir -p /opt/linux-mt5
  mkdir "$src"
  git -C "$src" init -q
  git -C "$src" fetch --depth 1 https://github.com/sina1991/linux-mt5.git "$sha"
  git -C "$src" checkout --detach FETCH_HEAD
  [[ $(git -C "$src" rev-parse HEAD) == "$sha" && -z $(git -C "$src" status --porcelain) ]]
  PYTHONPATH="$src/src" python3 -B -m linux_mt5.ops.coordinated plan --source "$src" --sha "$sha"
)
```

پس از بررسی plan، طبق [مراحل هماهنگ](COORDINATED-DEPLOYMENT.md) با ADMIN_CHECKOUT برابر مسیر بالا و APPROVED_SHA برابر SHA بررسی‌شده ادامه دهید. نویسنده‌ها خاموش، رسید نامعلوم صفر، شاهد مستقل تازهٔ هویت و نبود exposure برای هر دو نقش لازم است. اگر ناظر خاموش است و شاهد تازه ندارید توقف کنید. هر بار یک advance و ثبت مرحله تا complete. در وقفه ابتدا recover و بررسی journal، بدون تکرار خودکار. پس از health و بخش ۴، پیش از هر تغییر حساب یا اجرای زنجیره، داشبورد را ببندید و مجوز اختیاری catalogue را بردارید. با شاهد تازه و سازگاری ledger از rollback همان checkout و backup استفاده کنید. در صورت منع بازگشت، ledger را پاک نکنید. نسخه پایدار، وضعیت هر دو اتصال، صحت رمزگشایی توسط سرویس، policy و شمارش‌های اولیه را دوباره مقایسه کنید. rollback کد، پایگاه داده را به عقب نمی‌برد. ابزار بخش ۴ مخصوص نامزد است.

## ۴. سلامت نامزد پیش و پس از reboot

```bash
(
  set -euo pipefail
  read -rp 'Candidate SHA: ' sha
  [[ $sha =~ ^[0-9a-f]{40}$ ]]
  cd "/opt/linux-mt5/$sha"
  [[ $(git rev-parse HEAD) == "$sha" && -z $(git status --porcelain --untracked-files=no) ]]
  bash scripts/vps_acceptance.sh
)
```

دو حساب متمایز، مالکیت معتبر، هر چهار شمارش صفر و سرویس‌های مورد انتظار را بررسی کنید. این نمونه‌ها هم‌زمان نیستند و مجوز تغییر یا مدرک deployment تولید نمی‌کنند. پیش از reboot دسترسی کنسول بازیابی، نبود پردازه معاملاتی، نبود رسید باز و exposure صفر را مستقل تأیید کنید. فقط در پنجره نگهداری و پس از بررسی خروجی اجرا کنید.

```bash
systemctl reboot
```

پس از اتصال مجدد بلوک سلامت را تکرار کنید. تغییر boot_hash، رسید مالکیت جدید، رعایت autostart و توقف دستی، نبود افزایش restart، وضعیت تایمرها و انقضای مجوز قبلی را ثبت کنید. اگر حساب عمداً متوقف بوده آن را خودکار روشن نکنید.

## ۵. CLI و مرورگر

خروجی کامل فقط محلی بماند. خطاها و unavailable را جدا ثبت کنید.

```bash
uid=$(id -u linux-mt5) && runuser -u linux-mt5 -- env XDG_RUNTIME_DIR="/run/user/$uid" DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$uid/bus" bash -c '
cd "$HOME" || exit 1
export PATH="$HOME/.local/bin:$PATH"
mt5 status --json
mt5 terminal status
mt5 watchdog status
mt5 time status
mt5 time diagnose
mt5 account list
mt5 model list
mt5 profile list --json
mt5 risk status
mt5 report list'
```

```bash
uid=$(id -u linux-mt5) && runuser -u linux-mt5 -- env XDG_RUNTIME_DIR="/run/user/$uid" DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$uid/bus" bash -c '
cd "$HOME" || exit 1
export PYTHONPATH="$HOME/.local/opt/linux-mt5/current/src"
exec python3 -B -m linux_mt5.dashboard --port 8765'
```

روی رایانه مالک در ترمینال جدا VPS_HOST را جایگزین کنید. لینک محلی چاپ‌شده حاوی توکن خصوصی است.

```bash
ssh -N -L 8765:127.0.0.1:8765 root@VPS_HOST
```

روی سرور در نشست دوم اتصال فقط loopback و رد درخواست بدون توکن را بررسی کنید.

```bash
ss -ltn 'sport = :8765'
curl -sS -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8765/api/status
```

| تب | شاهد لازم |
|---|---|
| Overview | Blue و Yellow، فازهای ۱ تا ۳، مشاهده بدون تغییر active phase، اسلات مستقل |
| Accounts | Catalogue، تطابق نقش‌ها و Positions & Orders با مشاهده مستقل، خرابی ارتباط نباید صفر نمایش دهد |
| Strategies | Catalogue، Models، Risk Manager، تطابق حدود هر فاز با policy ذخیره‌شده |
| History & Reports | زمان، تعداد و نتیجه با CLI تطبیق داده شود، نبود داده آزمون گزارش واقعی را باز می‌گذارد |
| Time Manager | UTC مستقل، offset هر نقش شامل صفر، تیک پیش‌رونده هر نماد، منع ورود با داده کهنه |
| Performance | واحد، تعداد نمونه و منبع را ثبت کنید |
| Services | وضعیت واقعی هر دو manager و watchdog و رخدادها |
| General Settings | پایداری تنظیمات نمایشی پس از reload و غیرفعال بودن نوشتن بدون دسترسی |

آزمون نوشتن را جداگانه طبق [مجوز محدود داشبورد](DASHBOARD.md) فقط روی حساب رزرو بلااستفاده و فاز آزاد انجام دهید. افزودن، ویرایش، تخصیص، قفل، رد تغییر در قفل، بازکردن قفل دستی، پاک کردن تخصیص و حذف حساب آزمون را با بازخوانی مستقل ثبت کنید. قفل زنجیره، انتخاب‌های فعال و ریسک را تغییر ندهید. صحت دسترسی sudo محدود، مالکیت root و نبود دسترسی دیگران به فایل‌های cred، حذف فرم موقت و نبود رمز در لاگ را محلی بررسی کنید. مجوز موقت را حذف و رد دسترسی را بازبینی کنید.

## ۶. اندازه‌گیری فقط‌خواندنی

```bash
(
  set -euo pipefail
  read -rp 'Candidate SHA: ' sha
  [[ $sha =~ ^[0-9a-f]{40}$ ]]
  cd "/opt/linux-mt5/$sha"
  for role in prop personal; do
    systemctl is-active --quiet "linux-mt5-account-$role.service"
    runuser -u linux-mt5 -- env PYTHONPATH="$PWD/src" python3 -B benchmarks/management_read.py --mode observer-live --role "$role" --count 30 --interval 1.25
  done
  systemctl show linux-mt5-account-{prop,personal}.service -p Id -p CPUUsageNSec -p MemoryCurrent
)
```

برای هر نقش attempts، successes، errors و P50/P95/P99/Max بر حسب ms و CPU و RSS کلاینت را ثبت کنید. با ۳۰ نمونه P99 همان Max است. مصرف سرویس را از اختلاف CPUUsageNSec در فاصله زمانی معلوم و MemoryCurrent بر حسب بایت گزارش کنید. Dispatch skew فقط از زمان‌های ارسال دو سمت یک جفت ثبت‌شده با ساعت مشترک قابل محاسبه است. قدر مطلق اختلاف را برای هر جفت بگیرید و تعداد و صدک‌ها را جدا بنویسید. در نبود رکورد معتبر «اندازه‌گیری نشد» ثبت کنید. سفارش جدید نسازید.

برای هر مرحله تاریخ UTC، SHA، هش کوتاه boot، اقدام، خروجی پالایش‌شده، نتیجه و مانع را ثبت کنید. نتیجه آفلاین، CI و VPS سه ردیف مجزا دارند. در صورت اصلاح کد، نامزد جدید و آزمون‌های وابسته را دوباره بررسی کنید.
