# آزمون مرحله‌ای ارتقای Linux-MT5 روی VPS

[013 Desktop — بررسی حساب واقعی، قرارداد و پذیرش](DASHBOARD-013.md)؛ نامزد مستقل، بدون تغییر مسیرهای قبلی یا موتور.

گام 27-15: ابتدا plan و بررسی سه مسیر نامزد در [راهنمای 27-15](DASHBOARD-27-15.md)؛ یک smoke خواندنی، بدون اجرای موتور.

برای ارتقای جدید از [راهنمای هماهنگ](COORDINATED-DEPLOYMENT.md) و [وضعیت پروژه](PROJECT_STATE.md) استفاده کنید. مراحل زیر مربوط به بررسی نسخه‌های قبلی هستند.

## نسخه و حدود اجرا

- [ابزار](../scripts/vps_check.py) به checkout قبلی `/opt/linux-mt5/review-c46dd87fcfdf0699dd61b5c4df9cf742bd16417c` وابسته است. SHA ابزار از SHA هدف استقرار مستقل است. checkout را با HEAD عوض نکنید و ابزار را داخل آن ننویسید.
- هر بار فقط یک گام انتخاب می‌شود. در گام‌های قبلی و بعدی وضعیت مطلوب سرویس‌ها فرق دارد. برای مثال اجرای دسته‌ای تمام گام‌ها روی میزبان زنده معتبر نیست. [تست آفلاین](../tests/test_vps_check.py) مسیر هر ۲۱ انتخاب را با دادهٔ آزمایشی پوشش می‌دهد.
- فقط مالک روی VPS اجرا می‌کند. خواندن زنده از سوکت موجود با عملیات exposure است. ناظر خاموش باعث شروع Worker موقت نمی‌شود. نتیجهٔ زنده حداکثر ۵ ثانیه پس از مشاهده اعتبار دارد. probe_ms زمان یک درخواست محلی همراه با خواندن پروفایل است. این عدد معیار سرعت ارسال معامله نیست.
- برنامه هیچ فرمان توقف، شروع، سفارش، مهاجرت، تغییر Journal، تولید شاهد، بازیابی، نصب یا Reboot ندارد. برای مقایسهٔ staging، خروجی renderer در پوشهٔ موقت خصوصی ساخته و پاک می‌شود. اجرای تست به‌تنهایی مجوز عملیاتی نمی‌دهد.

## کپی گزارش برای مالک

روش پیشنهادی برای استفادهٔ روزمره، [گزارش‌گیر Bash](../scripts/vps_report.sh) و در ویندوز [تابع PowerShell](../scripts/vps_report.ps1) است. نسخهٔ ابزار آزمون روی 6d0ac5e3773bc3a03a9d1b90e154dcccc21bec3d پین شده است و محتوا پیش از هر اجرا تطبیق داده می‌شود. کلید یا رمز را وارد متن فرمان نکنید.

روی VPS در Bash کاربر root با curl و دسترسی به raw.githubusercontent.com، یک بار SHA کامل کامیت حاوی گزارش‌گیر را وارد کنید. اگر فایل مقصد از قبل موجود باشد، آن را بازنویسی نمی‌کند. برای گام ۲.۳ با دو ناظر فعال و Watchdogهای متوقف، نتیجهٔ مطلوب REVIEW است. روی Termius درخواست کپی OSC 52 ارسال می‌شود. در صورت عدم پشتیبانی یا ندادن مجوز از روش PowerShell استفاده کنید.

```bash
clear
(
  set -euo pipefail
  umask 077
  test "$(id -u)" -eq 0
  read -rp 'Verified report commit SHA: ' ref
  [[ "$ref" =~ ^[0-9a-f]{40}$ ]]
  tmp="$(mktemp /root/.mt5-report.XXXXXXXX)"
  trap 'rm -f -- "$tmp"' EXIT
  curl -q -fsSL --proto '=https' --proto-redir '=https' "https://raw.githubusercontent.com/sina1991/linux-mt5/$ref/scripts/vps_report.sh" -o "$tmp"
  printf '%s  %s\n' 042340c498b9ca72a7e64984d2c3785575e7fadd6185ebf2daa2458c0e17add2 "$tmp" | sha256sum -c -
  ln -T "$tmp" /root/mt5-report.sh
  bash /root/mt5-report.sh 2.3
)
printf '\a'
printf '\a'
printf '\a'
```

- در Bash سرور، دستور روزمرهٔ `bash /root/mt5-report.sh 2.3` همان بررسی را تکرار می‌کند. فقط وقتی پیش‌نیازهای آن برقرارند اجرا شود. برای آخرین گزارش بدون اجرای تست از `bash /root/mt5-report.sh last` استفاده کنید. در نسخه‌های سازگار با OSC 52 کلیپ‌بورد محلی با متن گزارش جایگزین می‌شود. قبل از ارسال، UTC، شماره گام و متن را بازبینی کنید.
- در PowerShell **محلی** ویندوز با OpenSSH، پس از راه‌اندازی گزارش‌گیر روی VPS، فایل ps1 را از کامیت تأییدشده دانلود و خروجی `Get-FileHash .\vps_report.ps1 -Algorithm SHA256` را با `6d28229ac9786d436d952948f29cd22786b5bab1a017c41a9189809a97b519c2` مقایسه کنید. در مسیر فایل با `. .\vps_report.ps1` تابع را برای همان نشست بارگذاری کنید. اگر سیاست اجرای سیستم اجازه نمی‌دهد، آن را تغییر ندهید. با نام میزبان تعریف‌شده در تنظیمات SSH خود، فرمان `Copy-Mt5VpsReport 2.3 -Destination mt5-vps` یا `Copy-Mt5VpsReport last -Destination mt5-vps` را اجرا کنید. mt5-vps صرفاً نمونه است. تابع از ssh.exe -T و Set-Clipboard استفاده می‌کند و بازخوانی کلیپ‌بورد را کنترل می‌کند. در نشست SSH باز، فرمان Bash را اجرا کنید.
- برای گام‌های ۹ و ۱۰ در Bash از `--before HEX16` و در PowerShell از `-Before HEX16` استفاده کنید. گزینهٔ شاهد به‌ترتیب `--evidence` و `-Evidence` است.
- مسیر گزارش‌ها `/root/linux-mt5-reports` با دسترسی 0700 است. هر گزارش یک فایل مستقل 0600 دارد. `last.txt` آخرین گزارش کامل است. اجرای last برچسب تاریخی اضافه می‌کند و هیچ API حسابی را فراخوانی نمی‌کند. خطاهای دسترسی، انتقال و اجرای ناقص با گزارش قبلی جایگزین نمی‌شوند. فقط stdout کنترل‌شدهٔ ابزار کپی می‌شود. پیام خام stderr و لاگ خصوصی در گزارش نیستند.
- کد صفر گزارش‌گیر به‌معنی تحویل گزارش است. تصمیم عملیاتی از خط RESULT خوانده می‌شود. PASS، REVIEW و BLOCKED هر سه قابل کپی هستند. در نبود پیام موفق یا در صورت مشاهدهٔ تاریخ اشتباه، محتوای پیشین کلیپ‌بورد را ارسال نکنید.
- آزمون آفلاین، انتقال متنی و TTY، بازیابی تاریخی، رد آرگومان و hash نامعتبر، و در صورت دسترس بودن pwsh، SSH و کلیپ‌بورد شبیه‌سازی‌شده را می‌سنجد. کارکرد کلیپ‌بورد واقعی دستگاه به آزمون مالک نیاز دارد.

### اصلاح گزارش‌گیر اولیه در گام ۲.۳

در Termius با کاربر root روی همان VPS، فقط اگر هر دو ناظر هنوز فعال و Watchdogها متوقف هستند، این بلوک نسخهٔ اولیه را با کنترل hash اصلاح می‌کند. نسخهٔ اصلاح‌شده بدون تغییر دوباره بررسی می‌شود. در صورت تفاوت محلی فایل، توقف کنید. انتظار می‌رود گزارش از بررسی Ledger عبور کند و در صورت سلامت شرایط، نتیجهٔ REVIEW بدهد. در صورت خطای قبل از ایجاد گزارش، گزارش last قدیمی است.

```bash
clear
(
  set -euo pipefail
  umask 077
  cd /root
  f=mt5-report.sh
  old=46252f003b04dfb146f13b172c37f75ef418115556a5b348987272687809b62b
  new=042340c498b9ca72a7e64984d2c3785575e7fadd6185ebf2daa2458c0e17add2
  [[ $EUID == 0 && -f $f && ! -L $f ]] || { echo REPORT_UNTRUSTED; exit 1; }
  export PATH=/usr/sbin:/usr/bin:/sbin:/bin
  command -v runuser >/dev/null || { echo RUNUSER_MISSING; exit 1; }
  if printf '%s  %s\n' "$old" "$f" | sha256sum -c --status; then
    tmp=$(mktemp /root/.mt5-fix.XXXXXXXX)
    trap 'rm -f -- "$tmp"' EXIT
    sed 's|^export PATH=/usr/bin:/bin$|export PATH=/usr/sbin:/usr/bin:/sbin:/bin|' "$f" >"$tmp"
    printf '%s  %s\n' "$new" "$tmp" | sha256sum -c -
    bash -n "$tmp"
    mv -T "$tmp" "$f"
  fi
  printf '%s  %s\n' "$new" "$f" | sha256sum -c -
  bash "$f" 2.3
)
printf '\a'
printf '\a'
printf '\a'
```

## اجرای مستقیم ابزار بدون گزارش‌گیر

در Bash کاربر root روی VPS با Python 3.11 یا جدیدتر، پس از انتخاب کامیت تأییدشدهٔ ابزار، فایل را مستقل دانلود کنید. فقط SHA کامل عمومی را در اعلان وارد کنید. خروجی مطلوب تطبیق SHA256 و راهنمای گزینه‌هاست. فایل موجود جایگزین نمی‌شود.

```bash
clear
(
  set -euo pipefail
  umask 077
  test "$(id -u)" -eq 0
  read -rp 'Verified tool commit SHA: ' ref
  [[ "$ref" =~ ^[0-9a-f]{40}$ ]]
  target=/root/mt5-vps-check-7e209920.py
  tmp="$(mktemp /root/.mt5-check.XXXXXXXX)"
  trap 'rm -f -- "$tmp"' EXIT
  curl -fsSL --proto '=https' --proto-redir '=https' "https://raw.githubusercontent.com/sina1991/linux-mt5/$ref/scripts/vps_check.py" -o "$tmp"
  printf '%s  %s\n' 7e209920f0b77caa6111ae9bf2f8e53982e8b658bdfe735694bb003645c9bf35 "$tmp" | sha256sum -c -
  ln -T "$tmp" "$target"
  /usr/bin/python3 -I -B "$target" --help
)
printf '\a'
printf '\a'
printf '\a'
```

روی همان VPS با فایل تطبیق‌داده‌شده، تا وقتی هر دو ناظر فعال و تایمرها متوقف هستند، گام ۲.۳ را بررسی کنید. در صورت سلامت بررسی‌های ماشینی، نتیجهٔ مورد انتظار REVIEW برای روش دریافت شاهد مستقل و توقف نویسندگان خارجی است. در دفعات بعد فقط شماره را مطابق جدول تغییر دهید. برای گام ۹ و ۱۰ گزینهٔ --before را هم اضافه کنید.

```bash
clear
/usr/bin/python3 -I -B /root/mt5-vps-check-7e209920.py 2.3
printf '\a'
printf '\a'
printf '\a'
```

## آزمون‌های هر گام

شماره ستون اول آرگومان دقیق ابزار است. همهٔ گام‌ها Checkout، ترتیب Journal، نبود inflight، Profile Execution، Ledger، پروفایل‌ها، وجود credential رمزگذاری‌شده و سه نویسندهٔ شناخته‌شده را بررسی می‌کنند. در هر گام مغایرت با شرایط جدول به بررسی نیاز دارد.

| گام | زمان اجرا و معیار بررسی خودکار | شاهد تکمیلی یا تصمیم |
|---|---|---|
| 1 | پیش از ارتقا، هر دو ناظر، هویت و مالکیت، صفر پوزیشن و سفارش، هشت فایل ایمنی نسخهٔ جاری | CI دقیق، توقف فعالیت دستی و مجوز پنجره با مالک است. وضعیت واحدها را مستقل بخوانید. |
| 2.1 | بعد از توقف موقت تایمرها، هر دو inactive و enabled، سرویس Watchdog غیرفعال و ناظرها running | اگر Watchdog در حال اجراست به پایان طبیعی آن فرصت دهید. |
| 2.2 | تطبیق adapter و دو STOP helper، بررسی دوبارهٔ دو سوکت و dry_run و خاموش بودن مجوز | failed بودن PERSONAL را با بسته شدن واقعی اشتباه نگیرید. |
| 2.3 | با ناظرهای فعال، تکرار آزمون زنده و بررسی اولیهٔ Rollback | REVIEW تا تعیین مسیر شاهد مستقل. بدون آن توقف نکنید. |
| 2.4 | فقط پس از توقف مجاز ناظرها، ناظرها inactive و تایمرها متوقف | REVIEW، مسیر مستقل مشاهدهٔ Broker باید قبلاً تأیید شده باشد. |
| 2.5 | بعد از توقف مجاز، واحدهای ترمینال و START بدون فعالیت و receipt هر دو مسیر stopped | REVIEW، موجودی واقعی فرایندهای Windows و شاهد معتبر جدا کنترل شوند. |
| 3.1 | بعد از staged، تطبیق همهٔ فایل‌های staging با renderer و نبود Backup قبلی | REVIEW، بدون اتلاف زمان شاهد تازه باید زیر قفل تأیید شود. |
| 3.2 | بعد از quiesced، مهر همان SHA و boot و پنجره، ناظرها و تایمرها متوقف | مهر فقط وضعیت لحظهٔ قرنطینه را گواهی می‌کند. |
| 4 | بعد از backed_up، مسیرها، وجود هر دو پروفایل و ciphertext، hashها، لینک‌ها، پایگاه‌ها و هشت فایل ایمنی | قابلیت اجرای واقعی Rollback جداگانه بررسی می‌شود. |
| 5.1 | بعد از cli_installed، تطبیق CLI و گیت‌های نسخهٔ previous | ناسازگاری فایل ایمنی مانع ادامه است. |
| 5.2 | بعد از adapter_installed، تطبیق Adapter و CLI | در اختلاف، نام گام و کد را گزارش کنید. |
| 5.3 | بعد از units_installed، تطبیق واحدهای کاربر، Adapter و CLI | پیش از ادامه خطای bus یا unit را بررسی کنید. |
| 6.1 | بعد از migrated، مقایسهٔ receiptها با Backup و بررسی Desired State | تغییر receipt یا فقدان سیاست مانع است. |
| 6.2 | بعد از verified، بررسی تجمعی محتوا و مهاجرت | سرویس‌ها هنوز باید خاموش باشند. |
| 6.3 | بعد از complete، Journal نه‌مرحله‌ای، SHA و نسخه و fingerprintهای manifest | آزمون را پیش از بازگرداندن ترمینال‌ها انجام دهید. |
| 7.1 | بعد از بازگشت PROP و ناظرش، PERSONAL هنوز خاموش، آزمون زنده فقط PROP | قبل از شروع هر نقش، hold و قصد مالک جدا بررسی شود. |
| 7.2 | بعد از بازگشت PERSONAL و ناظرش، هر دو فعال و تایمرها هنوز متوقف، حساب‌های متمایز | دو اتصال سالم و inventory بدون تکرار الزامی است. |
| 7 | بعد از بازگرداندن Watchdogها، هر دو timer فعال و enabled، ناظرها و START سالم | وضعیت failed یا مجوز مبهم را پیگیری کنید. |
| 8 | قبل از Reboot، کنترل CLI، ساعت، سوکت داشبورد و probe زنده | boot_hash را نگه دارید. ورود مالک، رد کاربر غیرمجاز، حفاظت POST، دسترسی وب و HPR را طبق [ورود مشترک](SHARED-LOGIN.md) جدا بررسی کنید. |
| 9 | پس از Reboot مجاز و قبل از دخالت دستی، تست ۸ با آرگومان `9 --before HEX16` و تفاوت شناسهٔ بوت | به جای HEX16 خروجی گام ۸ را وارد کنید. تغییر بوت به‌تنهایی بازیابی خودکار را اثبات نمی‌کند. |
| 10 | پس از تکمیل پذیرش، تکرار بررسی‌ها با `10 --before HEX16` و همان مرجع پیش از Reboot | REVIEW تا ثبت شواهد دستی، CI دقیق، مستندات، تصمیم مالک و مجوز مستقل انتشار. |

## تشخیص و گزارش خطا

- PASS با کد خروج برنامه ۰ یعنی بررسی‌های تعریف‌شده برای همان گام موفق شده‌اند. REVIEW با کد ۳ نیازمند بررسی مستقل است. BLOCKED با کد ۲ یعنی توقف پیشروی. در ترمینال RESULT را بخوانید، چون آخرین printf وضعیت خروج شل را عوض می‌کند.
- `INFLIGHT_REVIEW_NO_REPLAY`، `STEP_JOURNAL_MISMATCH` یا `JOURNAL_CHANGED` یعنی مرحلهٔ واقعی را با گزارش خواندنی [Coordinator](COORDINATED-DEPLOYMENT.md) بررسی کنید. تکرار خودکار عملیات، حذف فایل‌ها و ویرایش دستی SQLite ممنوع است.
- `_STALE`، `_IDENTITY_UNVERIFIED`، `_OWNERSHIP_UNVERIFIED`، `_PROTECTION_UNVERIFIED` و `_EXPOSURE_NOT_CLEAR` به ترتیب تازگی، اتصال و تطبیق حساب، مالکیت، حفاظت و نبود exposure را زیر سؤال می‌برند. مشاهدهٔ قبلی را جایگزین نکنید.
- در ۲.۳ و ۳.۱ گزینهٔ اختیاری `--evidence` فقط فایل خصوصی از قبل موجود در `/run/linux-mt5-approved-exposure.json` را با validate_exposure نامزد بررسی می‌کند. قالب و عمر حداکثر ۶۰ ثانیه از مشاهدهٔ واقعی سنجیده می‌شود. اصالت و استقلال مبدأ بر عهدهٔ مالک است. نوشتن شاهد، تازه‌سازی زمان، دور زدن بررسی یا انتظار برای پاسخ چت در این بازه مجاز نیست. در نبود مسیر معتبر پیشروی متوقف می‌ماند.
- `BACKUP_INCOMPLETE`، `BACKUP_CHECKSUM_MISMATCH`، `ROLLBACK_SAFETY_GATES_INCOMPATIBLE` یا وجود Ledger مربوط به profile-local نیازمند طرح بازگشت سازگار است. هیچ پشتیبان یا قفلی را پاک نکنید.
- `CLOCK_EVIDENCE_MISSING` و `CLOCK_BLOCKED` مانع پذیرش کامل ساعت هستند. گیت زمان را دور نزنید. `CHECK_FAILED_*` نوع خطای خواندن محلی را بدون پیام خام نشان می‌دهد.
- فقط خروجی خلاصهٔ ابزار را ارسال کنید. نام کاربری، شماره حساب، موجودی، IP، token، credential، JSON اصلی یا متن کامل لاگ را منتشر نکنید. هر ثبت دیباگ باید تاریخ UTC، SHA، گام، انتظار، مشاهده، کد، اصلاح مجاز، نتیجهٔ تست مجدد و گام باز را از هم جدا کند.

## قاعدهٔ توسعه

برای هر تغییر بعدی، تست مثبت، خطای متناظر، آزمون سازگار با وضعیت واقعی VPS و خروجی امن را همراه پیاده‌سازی تحویل دهید. در صورت تغییر قرارداد یا SHA، ابزار پین‌شده و checksum را بازبینی کنید. در محیط توسعه با Python 3.11 یا جدیدتر و ریشهٔ مخزن، آزمون زیر بدون سرویس واقعی باید موفق شود.

```bash
clear
PYTHONPATH=src python3 -B -m unittest discover -s tests -p test_vps_check.py -v
printf '\a'
printf '\a'
printf '\a'
```

## Step 2.4

در Termius با کاربر root روی همان VPS و در پنجرهٔ مصوب، بعد از احراز دسترسی زنده، هویت و صفر بودن پوزیشن‌ها و سفارش‌های هر دو حساب در دستگاه دیگر و اطمینان از توقف فعالیت‌های خارجی، فقط یک بار اجرا کنید. گزارش‌گیر اصلاح‌شده باید نصب باشد. آزمون ۲.۳ با دو ناظر فعال دوباره اجرا می‌شود. فقط در صورت مشاهدهٔ همان REVIEW و احراز شروط دستی، دو ناظر متوقف می‌شوند. انتظار می‌رود stop_rc=0، هر دو observer=inactive و REVIEW=OBSERVERS_OFF_VERIFY_INDEPENDENT_BROKER_ACCESS ثبت شود. این فرمان به ترمینال‌ها دستور توقف نمی‌دهد. در صورت خطا، قطع ارتباط یا توقف ناقص، تکرار ممنوع است. تنها وضعیت را با `bash /root/mt5-report.sh 2.4` بخوانید. گزارش ترکیبی با پیشوند observer-stop در پوشهٔ خصوصی گزارش‌ها ذخیره می‌شود. last فقط آخرین آزمون را دارد. تأیید مستقل جدید در زمان مهر لازم است.

```bash
clear
(
  set -euo pipefail
  umask 077
  export PATH=/usr/sbin:/usr/bin:/sbin:/bin
  f=/root/mt5-report.sh
  [[ $EUID == 0 && -f $f && ! -L $f ]] || exit 1
  printf '%s  %s\n' 042340c498b9ca72a7e64984d2c3785575e7fadd6185ebf2daa2458c0e17add2 "$f" | sha256sum -c -
  units=(linux-mt5-account-prop.service linux-mt5-account-personal.service)
  for u in "${units[@]}"; do
    [[ -z $(systemctl show "$u" -p DropInPaths --value) &&
       $(systemctl show "$u" -p NeedDaemonReload --value) == no &&
       $(systemctl show "$u" -p FragmentPath --value) == "/etc/systemd/system/$u" ]] ||
      { echo OBSERVER_UNIT_REVIEW; exit 1; }
  done
  pre=$(bash "$f" 2.3)
  if [[ $(grep -c '^REVIEW=' <<<"$pre") != 1 ]] ||
     ! grep -Fxq 'REVIEW=INDEPENDENT_EVIDENCE_ROUTE_AND_EXTERNAL_WRITERS' <<<"$pre" ||
     ! grep -Fxq 'RESULT=REVIEW authorization=NONE' <<<"$pre"; then
    printf '%s\n' "$pre"
    printf '\033]52;c;%s\a' "$(printf '%s\n' "$pre" | base64 -w0)"
    exit 1
  fi
  rc=0
  systemctl stop "${units[@]}" 2>/dev/null || rc=$?
  post=$(bash "$f" 2.4) || post=POSTCHECK_UNAVAILABLE
  log=$(mktemp /root/linux-mt5-reports/observer-stop.XXXXXXXX)
  printf 'stop_rc=%s\n%s\n' "$rc" "$post" >"$log"
  cat "$log"
  printf '\033]52;c;%s\a' "$(base64 -w0 "$log")"
)
printf '\a'
printf '\a'
printf '\a'
```

## Step 2.5

[ابزار توقف](../scripts/vps_stop.py) مستقل از گزارش‌گیر خواندنی است. بدون آرگومان فقط وضعیت را بررسی می‌کند. گزینهٔ `--approved-stop` فقط برای مالک در پنجرهٔ مصوب با توقف نویسندگان و مشاهدهٔ زندهٔ مستقل هویت و صفر بودن پوزیشن‌ها و سفارش‌های هر دو حساب است. اگر وضعیت تغییر کرد، اجرا نکنید. این مشاهده جایگزین شاهد تازهٔ مرحلهٔ ۳ نیست.

در Termius کاربر root از کامیت تأییدشدهٔ ابزار، فایل scripts/vps_stop.py را با hash زیر در مسیر خصوصی قرار دهید. با وجود دو ناظر خاموش، هر دو Watchdog متوقف، PROP فعال و PERSONAL در وضعیت failed، پس از کنترل پیش‌نیازهای بالا فقط یک بار اجرا کنید. نتیجهٔ مورد انتظار EMPTY_BOTH همراه REVIEW است. نتیجهٔ دیگری نیازمند بازبینی است.

```bash
clear
(
  set -euo pipefail
  umask 077
  cd /root
  read -rp 'Verified tool commit SHA: ' ref
  [[ "$ref" =~ ^[0-9a-f]{40}$ ]]
  tmp=$(mktemp /root/.stop-check.XXXXXXXX)
  trap 'rm -f -- "$tmp"' EXIT
  curl -q -fsSL --proto '=https' --proto-redir '=https' "https://raw.githubusercontent.com/sina1991/linux-mt5/$ref/scripts/vps_stop.py" -o "$tmp"
  printf '%s  %s\n' 56d72afeeefecebf61f569c81d244915c06d66adbb47dd20fa4c88f75e4bd04d "$tmp" | sha256sum -c -
  ln -T "$tmp" /root/mt5-stop-25.py
  /usr/bin/python3 -I -B /root/mt5-stop-25.py --approved-stop
)
printf '\a'
printf '\a'
printf '\a'
```

- پیش از اقدام، بررسی ۲.۴، تطبیق helper و template، وضعیت دقیق واحدها و یک فرایند managed برای هر حساب در همین boot لازم است. در صورت ابهام عملیات متوقف می‌شود. در حالت معمول، PERSONAL با واحد اعتبارنامه‌دار STOP متوقف می‌شود. فرمان systemctl start در این نقطه فقط helper توقف را فراخوانی می‌کند. واحد کاربری failed نمی‌تواند ExecStop مورد انتظار را تضمین کند. هیچ reset یا adopt اجرا نمی‌شود.
- پس از تأیید inventory خالی و receipt توقف PERSONAL، پیش‌نیازها دوباره بررسی می‌شوند. برای PROP از CLI رسمی mt5 terminal stop و ExecStop استفاده می‌شود. هر دو مسیر از بررسی exposure و نگهداری قصد راه‌اندازی در همان boot استفاده می‌کنند. نبود یا ابهام شاهد، timeout یا stop_pending مانع تکرار خودکار است.
- قبل از اولین اقدام یک پوشهٔ اختصاصی attempt-2.5 با پسوند SHA ایجاد می‌شود. آن را پاک نکنید. در خطا یا قطع، توقف را دوباره اجرا نکنید. فقط `/usr/bin/python3 -I -B /root/mt5-stop-25.py` بدون گزینه برای بررسی وضعیت استفاده شود. نتیجهٔ ترکیبی خصوصی زیر /root/linux-mt5-reports با پیشوند stop-2.5 ذخیره و با OSC 52 ارسال می‌شود. فرمان last گزارش‌گیر عمومی ممکن است مربوط به آزمون قبلی باشد.
- این ابزار به Journal چیزی اضافه نمی‌کند و فرمان advance یا Reboot ندارد. پیش از ورود به ۳.۱ مجوز مستقل استقرار لازم است.

### وضعیت پس از توقف موفق ۲.۵

اگر نتیجهٔ ترکیبی EMPTY_BOTH همراه با دو رسید STOPPED و REVIEW بود، عملیات توقف پایان یافته است. از فرمان توقف دوباره استفاده نکنید. پیش از هر تغییر جدید مجوز مالک برای همان دامنه و وضعیت فعلی را بررسی کنید. دستور مشاهدهٔ ابزار بدون --approved-stop فرایندها و رسیدها را دوباره بررسی می‌کند.

- ۳.۱ فقط پس از مجوز صریح و تأیید وضعیت فعلی، با Journal خالی و بدون inflight انجام می‌شود. در این نقطه فقط staged مجاز است. آزمون ۳.۱ را پس از ثبت مرحله اجرا کنید. هنوز از مالک شاهد زمان‌دار نگیرید.
- در ۳.۲ بررسی مستقل و زندهٔ هر دو حساب از دستگاه دیگر لازم است. هویت و اتصال و صفر بودن پوزیشن‌ها و سفارش‌ها را برای هر دو نقش کنترل کنید. زمان قدیمی‌ترین نمونهٔ واقعی را مبنا قرار دهید. مهلت ۶۰ ثانیه تا کنترل زیر قفل پس از backup_preflight ادامه دارد. در این فاصله منتظر پیام چت نمانید. زمان را از روی دادهٔ قدیمی بازنویسی نکنید. اگر نمونه منقضی شد، وضعیت Journal را بررسی کنید و پیش از اقدام بعدی شاهد تازه بگیرید.
- بعد از ثبت quiesced و کنترل مهر، ۴ با مجوز مربوطه snapshot واقعی را می‌سازد. موفقیت backup_preflight به معنی وجود پشتیبان نیست. نصب CLI در ۵.۱ و Reboot مجوز جداگانه می‌خواهند.

## Step 3.1 — staged only

مالک مراحل ۳ و ۴ را تأیید کرد. ابزار [staged](../scripts/vps_stage.py) با کنترل hash ابزار قبلی توقف و همان checkout پین‌شده، وضعیت فعلی را می‌سنجد. به‌صورت پیش‌فرض فقط بررسی است. گزینهٔ --approved-stage تحت مجوز ثبت‌شده فقط یک advance انجام می‌دهد. اجرای هم‌زمان هر فرمان Coordinator دیگر ممنوع است. قبل از advance یک marker ایجاد می‌شود؛ آن را پاک نکنید. اگر قطع یا خطا رخ داد، گزینهٔ اجرایی را تکرار نکنید. حالت بدون گزینه تنها Journal و نتیجهٔ staging را بررسی می‌کند.

در Termius روی VPS و با کاربر root، فایل را از کامیت تأییدشدهٔ ابزار دریافت کنید. دو ترمینال و ناظر و Watchdog باید متوقف مانده باشند. انتظار `stage_verified=YES journal_steps=1/9 evidence=NOT_WRITTEN` و REVIEW است. گزارش در پوشهٔ خصوصی با پیشوند stage-3.1 ذخیره و با OSC 52 ارسال می‌شود. در این گام شاهد زمان‌دار دریافت نمی‌شود.

```bash
clear
(
  set -euo pipefail
  umask 077
  read -rp 'Verified tool commit SHA: ' ref
  [[ "$ref" =~ ^[0-9a-f]{40}$ ]]
  tmp=$(mktemp /root/.stage-check.XXXXXXXX)
  trap 'rm -f -- "$tmp"' EXIT
  curl -q -fsSL --proto '=https' --proto-redir '=https' "https://raw.githubusercontent.com/sina1991/linux-mt5/$ref/scripts/vps_stage.py" -o "$tmp"
  printf '%s  %s\n' 1b68443ccfdfecee689a2e02334d1424371c889367866cf6d0edc01dc8623717 "$tmp" | sha256sum -c -
  ln -T "$tmp" /root/mt5-stage-31.py
  /usr/bin/python3 -I -B /root/mt5-stage-31.py --approved-stage
)
printf '\a'
printf '\a'
printf '\a'
```

## Step 3.2 and 4 — fresh independent evidence and backup

مالک ۳ و ۴ را مجاز دانست و ۳.۱ موفق شد. [ابزار](../scripts/vps_backup.py) با کنترل hash ابزار قبلی و همان SHA نامزد، وضعیت جاری، inventory، مرحلهٔ staged و پیش‌نیازهای Backup را دوباره بررسی می‌کند. هیچ دستور Coordinator هم‌زمان مجاز نیست. در حالت --approved-quiesce-backup بعد از پیش‌بررسی، از کاربر در ترمینال مستقل تأیید می‌گیرد.

قبل از READY دستگاه جداگانه را آماده کنید. بعد از هر پرسش همان حساب را تازه مشاهده کنید و هویت، اتصال و خالی بودن Positions و Orders را بررسی کنید. فقط اگر همهٔ موارد درست هستند YES وارد کنید. فعالیت نویسنده‌های دستی و خارجی باید متوقف مانده باشد. اگر وضعیت مبهم است NO وارد کنید. ساعت شروع مشاهده قبل از دریافت هر دو نمونه به عنوان کران محافظه‌کارانه captured_at ثبت می‌شود؛ زمان تأیید هر نقش جدا ثبت می‌شود. همهٔ نمونه‌ها پس از آن شروع شده‌اند و TTL زیر قفل با همان کران زودتر از زمان واقعی هر نمونه سنجیده می‌شود. زمانی از نمونهٔ گذشته جایگزین نمی‌شود. شاهد attestation مالک است و اثبات رمزنگاری‌شدهٔ Broker نیست. CLOCK_EVIDENCE_MISSING برای معاملات دور زده نمی‌شود.

پس از مهر quiesced و موفقیت آزمون ۳.۲، با مجوز ثبت‌شده فقط backed_up اجرا و تست ۴ شامل hash، لینک‌ها، DB و سازگاری Rollback انجام می‌شود. هیچ نصب یا Reboot وجود ندارد. در صورت خطا، قطع ارتباط، انقضا یا inflight فرمان تغییردهنده را تکرار نکنید. برای مشاهده از همان ابزار بدون گزینه استفاده کنید. نتیجهٔ مطلوب backup_verified=YES و journal_steps=3/9 است. گزارش و فایل شاهد خصوصی در پوشهٔ گزارش‌ها ثبت می‌شوند.

```bash
clear
(
  set -euo pipefail
  umask 077
  read -rp 'Verified tool commit SHA: ' ref
  [[ "$ref" =~ ^[0-9a-f]{40}$ ]]
  tmp=$(mktemp /root/.backup-check.XXXXXXXX)
  trap 'rm -f -- "$tmp"' EXIT
  curl -q -fsSL --proto '=https' --proto-redir '=https' "https://raw.githubusercontent.com/sina1991/linux-mt5/$ref/scripts/vps_backup.py" -o "$tmp"
  printf '%s  %s\n' 755fc5430802dd4fb99d20c7c8e74c7b355fdac4002708482b4abc38499b1c11 "$tmp" | sha256sum -c -
  ln -T "$tmp" /root/mt5-backup-34.py
  /usr/bin/python3 -I -B /root/mt5-backup-34.py --approved-quiesce-backup
)
printf '\a'
printf '\a'
printf '\a'
```

## Backup symlink diagnosis — step 3.2 blocked

در ۰۲:۵۱:۲۳ UTC مرحلهٔ ۳.۲ پیش از تولید شاهد و advance با BACKUP_SYMLINK_REJECTED متوقف شد. در Termius با root، ابزار فقط‌خواندنی زیر از همان کد نامزد برای گروه‌بندی symlinkها استفاده می‌کند. ابتدا Journal staged و سرویس‌ها را بررسی می‌کند. هیچ فایل یا پیوند عملیاتی تغییر نمی‌کند. نتیجهٔ مورد انتظار REVIEW با علت هر پیوند ردشده است. نقشهٔ خام مسیرها تنها در فایل خصوصی link-private-map روی VPS ثبت می‌شود. آن را به چت نفرستید. در گزارش عمومی فقط اسامی شناخته‌شدهٔ واحدها و شکل مقصد چاپ می‌شوند.

```bash
clear
(
  set -euo pipefail
  umask 077
  read -rp 'Verified tool commit SHA: ' ref
  [[ "$ref" =~ ^[0-9a-f]{40}$ ]]
  tmp=$(mktemp /root/.links-check.XXXXXXXX)
  trap 'rm -f -- "$tmp"' EXIT
  curl -q -fsSL --proto '=https' --proto-redir '=https' "https://raw.githubusercontent.com/sina1991/linux-mt5/$ref/scripts/vps_links.py" -o "$tmp"
  printf '%s  %s\n' 66ae8835ef9b103d7455d0142b47e6ef15fc42177cd9ec34f43caa4cc6589c90 "$tmp" | sha256sum -c -
  /usr/bin/python3 -I -B "$tmp"
)
printf '\a'
printf '\a'
printf '\a'
```

نتیجهٔ NO_REJECTED_LINK_FOUND نیز نیازمند بازبینی است. از حذف پیوند، دور زدن بررسی یا تکرار خودکار ۳.۲ خودداری کنید. نامزد و Journal فعلی به SHA قبلی پین شده‌اند؛ تغییر سازگاری به تصمیم جداگانه نیاز دارد.


## Approved successor — 2026-12-27 UTC

Owner explicitly approved changing the deployment candidate from `c46dd87fcfdf0699dd61b5c4df9cf742bd16417c` to `1f4bb6644aad9f227a0bd18388c85607c8a96d87` and continuing only stages 3–4 after passing CI. Candidate CI [52047496997](https://github.com/sina1991/linux-mt5/actions/runs/52047496997) completed successfully (Python 3.11/3.12/3.13, pair-stress, Ubuntu, Windows); documentation CI [52047497003](https://github.com/sina1991/linux-mt5/actions/runs/52047497003) succeeded. Installed baseline is still `a6f9e71af14f180d65c3eda0784f8c31a38dba9b` per last operational report. No new VPS result or backup yet. Old candidate has completed only staged; earlier backup preflight rejected the dashboard socket enablement link, before evidence and quiescence. Leave that link intact.

Use [scripts/vps_successor.py](../scripts/vps_successor.py) (SHA256 `cefb4f08abed559c49470a9ddca9f09145253bb9017b5f0ecb7892667823dbb1`) from its reviewed tooling commit, not the deployment candidate. Clone the exact successor SHA to its separate root-owned review directory; keep the old checkout and old staging. Run the pinned helper via Python 3 isolated mode. `--approved-transition` checks both stopped inventories, local safety, rollback files and dashboard socket policy, explicitly retires the old staged journal through the new coordinator API, and stages the new candidate only. Expected: `old_staged_retired=YES`, `stage_verified=YES journal_steps=1/9 evidence=NOT_WRITTEN`, `RESULT=REVIEW authorization=NONE`. No blind replay if interrupted: default mode or `--check 3.1` is read-only. Report is private and emitted to clipboard using OSC 52 when the terminal supports it.

After the staging report is reviewed, `--approved-backup` checks retired journal, new staging, backup preflight and both stopped inventories, requests fresh independent-device evidence within 60 seconds, and submits only quiesced and backed_up. Expected: `backup_verified=YES journal_steps=3/9 installation=NOT_STARTED`. `--check 3.2` and `--check 4` are read-only. Never submit broker data in chat; only the sanitized output. Do not start installation, restore services, reboot, or declare Stable from this approval. Rollback execution remains untested on the VPS.

Offline owner-tool suite: 43 tests, 1 skipped (environment prerequisite), including seven new successor tests; candidate full CI is separate from tooling-only changes.


### 2026-12-27 03:05:43 UTC — repeated attestation cancellation / terminal paste

The second VPS attempt again reached backup preflight PASS then `OWNER_ATTESTATION_CANCELLED`, before evidence or any deployment advance. A probable cause is queued input from the multi-line paste: the separately parsed Bash lines containing trailing bell commands can be consumed by the helper's direct `/dev/tty` read instead of the owner entering READY. This exact mechanism was reproduced locally with a Bash PTY (not yet confirmed on the VPS): separate trailing lines are consumed as attestation; a single continued logical Bash command waits for the owner's READY. Added [PTY regression tests](../tests/test_vps_tty.py); local owner test suite 45 tests, 44 passed and one skipped. Do not remove the independent observations or loosen confirmation requirements. Before a fresh attempt, verify stage 3.1 still returns REVIEW (1/9) and the 3.2 and 4 attempt markers plus the maintenance-evidence seal are absent. Paste the command as a single logical shell command: use line continuations after the initial clear, after the closing subshell, and after the first two bell commands, so all bell commands are parsed before the interactive Python invocation. Type READY and the two YES responses separately only after their prompts and actual live checks. Do not paste responses together. If cancellation persists, stop and diagnose the terminal rather than replaying. No deployment runtime changes; candidate remains pinned.


### Owner TTY diagnostic and successor tool revision

Owner's isolated Termius test returned TTY_INPUT=PASS. The owner answered “no” when asked whether the READY prompt was seen and manually answered. The exact cause of the earlier missing confirmation on the VPS remains unverified. Revised tooling only (candidate SHA remains `1f4bb6644aad9f227a0bd18388c85607c8a96d87`): successor helper validates a real TTY, flushes queued pending input before displaying an explicit OWNER INPUT REQUIRED prompt, waits up to 120 seconds for each response, fails closed on timeout or EOF, and retains the original independent broker two-role 60-second evidence bound. Also verifies staged journal and absence of 3.2 and 4 markers and seal before dispatch. SHA256 of revised `scripts/vps_successor.py`: `b67d5b291dafb9d352d603b2023f980c76729e1e94b6fba6047c39c0fef51bf7`. Download to a new root-owned filename (do not overwrite the old tool). Use one logical terminal command; wait for each prompt and manually type READY or YES only as appropriate. Do not pipe confirmations. No broker or rollout action until the owner actually confirms both fresh independent observations. Local owner-tool suite: 48 tests, 47 pass, one environment skip, including flush ordering, timeout, and marker/seal protection. The revised tool's VPS result and full CI are not yet established.


### Owner approved stages 5–6 (installation, no activation)

Owner gave explicit approval after backup PASS. New tool [scripts/vps_install.py](../scripts/vps_install.py), SHA256 `58d188d9ba068294e2073281824d5f68b388b09de164e976f1ecd6e81c6fc31c`, is tooling-only; candidate remains `1f4bb6644aad9f227a0bd18388c85607c8a96d87` (CI 52047496997 passed), installed baseline last verified a6f9e71. Requires existing root-only revised successor helper `/root/mt5-successor-tty.py` with its exact hash. Before calling advance: verify old retirement, journal 3/9, staged renderer, sealed maintenance evidence same boot and valid window, complete backup hashes and link targets, baseline two source file hashes, protected profile/credential/config/policy bytes, trading authorization OFF and dry-run, both actual terminal inventories empty, service inactivity, dashboard socket and runtime systemd bus. Verify runtime read/traverse permission on the deployment source, which was cloned under umask 077. If access is blocked only within the reviewed source payload, the approved tool grants the dedicated mt5-linux primary group read/traverse on strictly tracked files and required directories, retaining root ownership, no group/other write, no symlinks, no .git or parent changes. Recheck effective access as runtime user, clean exact checkout and SHA. Parent access failure blocks; no blanket chmod/chown.

Download verifier from its tooling commit to a separate private root path, match digest. Default invocation is read-only preflight (no access changes and no advance); `--approved-install` performs only the coordinated steps cli_installed, adapter_installed, units_installed, migrated, verified, complete. Durable attempt markers precede each advance; after each exact stage, verify journal, candidate/backup/receipt checks through the existing pinned checker, protected config bytes and trading flag, dashboard socket and both actual stopped inventories. Failure stops with sanitized code; no automatic recovery, resume, rollback, activation or reboot. `--check 4/5.1/5.2/5.3/6.1/6.2/6.3` read-only (one exact label per invocation). Final expected `installation_verified=YES journal_steps=9/9 services_started=NO reboot=NO`, not Stable; operational startup and clock acceptance separate. Owner may copy sanitized report via OSC52. Offline local owner-tool suite: 57 tests, 56 passed, one environment skip, including new sequence/check/failure/no-replay/permissions tests. Tool CI and VPS result not yet known at publication.


### Owner approved controlled startup stage 7

Owner explicitly authorized starting both terminal units, their read-only observers and existing enabled watchdog timers, not reboot or trade. New [scripts/vps_start.py](../scripts/vps_start.py), SHA256 `e65588a8198d8988242522933beba46638bae12475b0ef6d1cd661155c5357cb`, tooling-only; installed candidate stays `1f4bb6644aad9f227a0bd18388c85607c8a96d87`. Requires the exact previously installed private tools `/root/mt5-install-56.py` and `/root/mt5-successor-tty.py`. Before any start: journal 9/9, verified manifest/backup/seal, complete adapter and user-unit staging comparison, protected configuration, both actual empty inventories/current-boot stopped receipts, unchanged loaded unit content/fragment paths/enablement and no overrides, persisted enabled policy, maintenance shutdown hold or unheld desired-running, watchdog recovery policy ON. Persistent manual stop, uncertain or foreign receipt, or disabled recovery blocks; do not reset/adopt or change policy. Autostart flag is reported but never altered. If OFF, later automatic recovery acceptance requires separate decision. The exact candidate START helper uses credential-backed `--systemd-restart`, not the historical `--autostart` command, and validates cgroup ownership. START is dispatched once only through the user's fixed wrapper, never direct raw Wine or credential handling.

Download from its tooling commit, verify digest, private root file; `--approved-start` runs PROP wrapper → verify owned cgroup and managed receipt → PROP observer → fresh 7.1 broker checks; repeat independently for PERSONAL → fresh 7.2 both-role checks. Only then start existing watchdog timers (not enable/disable), wait up to 105 seconds for new successful cycles for both (not stale systemd timestamps), verify unchanged managed process identities, cgroup ownership, dry-run, trading OFF, fresh zero exposure, dashboard/config. Watchdog adapter's normal authorized service behavior is not replaced with manual recover calls. Per-stage attempt markers prevent blind replay. A failed stage leaves actual services as observed for explicit review, not an automatic stop or rollback. Expected `step=7.3 PASS activation_verified=YES trading=OFF reboot=NO`. Default invocation is read-only preflight; `--check 6.3/7.1/7.2/7/8/9/10` accepts one label per invocation; 9/10 require preboot hash via `--before` and never trigger reboot. Clock and acceptance remain separate. Local owner-tool suite: 64 tests, 63 passed, one environment skip, including sequencing, preflight, persistent stop, no replay, watchdog freshness. New tool CI and VPS results not yet proven.


### VPS operational checkpoint — 2026-12-27 03:24:20 UTC

Stage 7.1 partial activation for installed candidate `1f4bb6644aad9f227a0bd18388c85607c8a96d87`: journal 9/9, manifest/backup/protected config/dry-run/authorization OFF and both pre-start inventories PASS; both persisted policies autostart ON and watchdog recovery ON, maintenance intent PASS. PROP user wrapper start succeeded, credential-backed START cgroup OWNED, one managed process, desired RUNNING, hold OFF. Observer start command then returned SYSTEMD_START_FAILED. Fresh live broker observation has NOT been accepted, and PERSONAL and both watchdog timers were not requested. The observer unit has Restart=on-failure, so its live state may change without owner action; do not assume the previous failed state persists. Do not retry the stage tool, reset/adopt/recover, or start PERSONAL/timers before review. No reboot. Cause not yet verified.

Read-only [scripts/vps_observer_diag.py](../scripts/vps_observer_diag.py), SHA256 `71f3f4f1b1cac516501305780508e16174883a4e491b019279370077a4d097ec`, uses pinned previously installed stage tooling and exact candidate. Reports current unit states, observer result/exit/restart count, only allowlisted application error codes from the current-boot observer journal since stage 7.1 started, cgroup and managed PROP status, stopped PERSONAL, and if observer has already become active, a fresh check for PROP. No raw log messages, credentials, identity details, mutation or automatic start. Two offline tests cover classification of safe/malformed/private log messages; owner tool suite 66 tests, 65 pass and one environment skip. New diagnostic CI and VPS result still pending.


### VPS operational checkpoint — 2026-12-27 03:27:13 UTC

PROP observer now active/running, Result=success, NRestarts=2, two allowlisted MT5_CONNECT errors since stage 7.1, no other classified/unclassified errors. Actual owned START cgroup and one managed process, desired RUNNING, hold OFF, autostart/recovery ON. Fresh PROP live observation PASS, identity and ownership verified, dry-run ON, trading OFF, zero positions/orders. PERSONAL remains stopped with valid maintenance hold; both watchdog timers inactive. Thus stage 7.1 may be accepted without repeating START; initial observer connection failure recovered via the existing service restart policy, deeper cause remains unverified. No evidence yet for PERSONAL.

Under existing stage-7 approval, new [scripts/vps_start_continue.py](../scripts/vps_start_continue.py) SHA256 `55a8fd76a2f2ae90c39fb9f5c0eb26a027cad7f5f4b57f52f2e37e7cc8b58c22` is tooling only, requires pinned prior private diagnostic/start/install/successor tools. Checks complete journal/manifest, fresh PROP and exact previous attempt marker, both remaining markers absent, protected config, unit integrity, managed PROP and stopped PERSONAL. `--approved-continue` starts PERSONAL only, checks ownership before observer, then both accounts before timers. If PERSONAL observer initial start fails, observe existing Restart=on-failure for up to 150 seconds only if fresh journal evidence classifies exclusively MT5_CONNECT, no unknown application errors, no start-limit hit. No second manual start; fail closed if not recovered; no timers until fresh both-role broker check. Verify fresh watchdog cycles and unchanged identities. No reboot, trades, reset/adopt or policy changes. Default mode is read-only. Local owner suite 72 tests, 71 pass, one environment skip. Additional tool CI/VPS outcome pending. Original candidate unchanged.


### Observation checklist for 10a665e

Use the revised pinned `scripts/vps_patch_start.py --check 8` for pre-reboot verification. It checks the installed CLI, broker observations, dashboard socket and host NTP synchronization. Independent UTC attestation is outside this checklist for steps 8, 9 and 10. REVIEW requires browser confirmation of Shared Login and the Linux-MT5 dashboard. HPR is outside scope even if legacy report labels mention it. Steps 9 and 10 require the pre-reboot boot reference. Trade-entry policy remains unchanged. Local owner-tool suite: 85 passed and one skipped.


Stage 10 reported DASHBOARD_SOCKET_UNAVAILABLE while the enabled socket and dashboard service were both active/running. The revised checker accepts an active listening socket or an enabled active/running socket paired with an active/running dashboard service. It reports the observed running state explicitly. Local owner-tool suite: 86 passed and one skipped.

## Time Manager without attestation

در Termius روی VPS و با root اجرا کنید. پیش‌نیاز، نصب مجاز و manifest تأییدشدهٔ نامزد، checkout همان SHA در `/opt/linux-mt5-reviewed`، ناظرهای فعال، بازار باز، NTP همگام و سیاست پیش‌فرض نمونه‌گیری است. بررسی با مجوز ورود خاموش، Dry Run فعال و بدون سفارش انجام می‌شود. `engine_market` فقط تیک و کندل می‌خواند و cache اعتبارسنجی را به‌روز می‌کند. در نمونه‌های اولیه `OFFSET_UNVERIFIED` پذیرفتنی است. نتیجهٔ نهایی مورد انتظار برای هر دو نقش `tick_gate=PASS` و `RESULT=PASS trading=OFF` است. در صورت وضعیت نامعلوم، ساعت ناهمگام، تاریخچهٔ تأییدنشده یا ناکافی ماندن نمونه‌ها، آزمون متوقف می‌شود. گزارش تنها وضعیت‌های ثابت را ثبت می‌کند. پذیرش خروج حفاظتی و reconciliation از آزمون آفلاین می‌آید.

```bash
clear
(
  set -eu
  umask 077
  report="$(mktemp /root/linux-mt5-time-check.XXXXXXXX)"
  rc=0
  PYTHONPATH=/opt/linux-mt5-reviewed/src python3 -B - >"$report" 2>/dev/null <<'PY' || rc=$?
import time
from subprocess import check_output
from linux_mt5.management.accounts import admin, observe, rpc

class CheckBlocked(Exception):
    pass

def require(condition, code):
    if not condition:
        raise CheckBlocked(code)

def check():
    require(check_output(['/usr/bin/timedatectl', 'show', '-p', 'NTPSynchronized', '--value'],
                         text=True, timeout=10).strip() == 'yes', 'NTP_UNVERIFIED')
    roles = ('prop', 'personal')
    for role in roles:
        grant = admin('dry-run', role, 'show')
        require(grant.get('entry_permission') is False and grant.get('dry_run') is True,
                'PROFILE_PERMISSION_UNVERIFIED')
        observed = observe(role)
        require(observed.get('terminal_ownership_verified') is True, 'OWNERSHIP_UNVERIFIED')
    pending = set(roles)
    for poll in range(7):
        for role in roles:
            if role not in pending:
                continue
            result = rpc(role, 'engine_market')
            require(result.get('ok') is True and result.get('stale') is False
                    and result.get('trading_authorized') is False
                    and result.get('observed', {}).get('dry_run') is True
                    and result.get('terminal_ownership_verified') is True, 'MARKET_RPC_BLOCKED')
            if result.get('entry_allowed') is True:
                print(f'role={role} tick_gate=PASS', flush=True)
                pending.remove(role)
            else:
                reason = result.get('entry_blocking_reason')
                require(reason == 'OFFSET_UNVERIFIED',
                        reason if reason in ('HISTORY_TIME_UNVERIFIED', 'BARS_UNAVAILABLE',
                                             'OFFSET_VALIDATION_DISABLED') else 'TICK_GATE_BLOCKED')
        if not pending:
            print('RESULT=PASS trading=OFF')
            return
        if poll < 6:
            time.sleep(5)
    raise CheckBlocked('OFFSET_UNVERIFIED')

try:
    check()
except CheckBlocked as error:
    print('RESULT=BLOCKED code=' + str(error))
    raise SystemExit(2)
except Exception:
    print('RESULT=BLOCKED code=READ_CHECK_FAILED')
    raise SystemExit(2)
PY
  if [ "$rc" -ne 0 ] && ! grep -q '^RESULT=BLOCKED ' "$report"; then
    printf 'RESULT=BLOCKED code=CHECK_INTERRUPTED\n' >>"$report"
  fi
  cat "$report"
  if [ -t 1 ]; then
    printf '\033]52;c;%s\a\n' "$(base64 -w0 "$report")"
  fi
)
printf '\a'
printf '\a'
printf '\a'
```

برای بازخوانی آخرین گزارش خصوصی بدون تکرار آزمون، در همان Termius و با root اجرا کنید. خروجی با `REPLAY=YES` مشخص می‌شود.

```bash
clear
(
  report="$(ls -1t /root/linux-mt5-time-check.* 2>/dev/null | sed -n '1p')"
  if [ -n "$report" ] && [ -f "$report" ] && [ ! -L "$report" ]; then
    printf 'REPLAY=YES\n'
    cat "$report"
    if [ -t 1 ]; then
      printf '\033]52;c;%s\a\n' "$( { printf 'REPLAY=YES\n'; cat "$report"; } | base64 -w0 )"
    fi
  else
    printf 'RESULT=BLOCKED code=NO_REPORT\n'
  fi
)
printf '\a'
printf '\a'
printf '\a'
```
