> RC6 · [راهنمای RC6](RC6-OPERATIONS.md) · [دستور ایجنت بعدی](NEXT-AGENT.md) · [مراحل باز](REMAINING-STAGES.md)

# هستهٔ Phase و دفتر مشاهدات — نسخهٔ 0.11

Phase مستقل از اجرای سفارش است. محاسبات حجم، TP و توقف‌ها از منطق Legacy جدا شده‌اند. دفتر اختیاری، نتایج بسته‌شدهٔ اعلام‌شده توسط اپراتور را ثبت می‌کند. این دفتر به حساب یا رسید Broker متصل نیست؛ broker_verified=false و observation_source=operator دارد. entry_allowed در Preview فقط ارزیابی سیاست فاز است، نه مجوز یا تأیید اجرای سفارش. Backend MT5 هم این دفتر را به حساب متصل تبدیل نمی‌کند. نوع حساب شرط استفاده نیست.

## دو پروفایل صریح

| profile | سقف پیش‌فرض | تغییر حجم |
|---|---|---|
| five-pairs | پنج جفت در هر سه فاز | کوچک‌کردن هر دو حجم در هر سه فاز |
| legacy-selected | یک جفت در فاز ۱؛ پنج جفت در فاز ۲ و ۳ | مطابق AccountPhase.size_entry در فازهای ۲ و ۳؛ حجم ثابت فاز ۱ |

profile در تنظیمات اجباری است. تفاوت از مرجع واقعی می‌آید: شبیه‌ساز اولیه سقف پنج داشت، اما AccountPhase مسیر فاز ۱ را پس از نخستین جفت می‌بندد. five-pairs با سقف پنج موردنظر، کنترل حجم بر مبنای سرمایهٔ جاری را به فاز ۱ نیز اعمال می‌کند؛ شبیه‌سازی قدیمی با حجم ثابت نیست. max_pairs قابل تغییر صریح است؛ در نتیجه نام پروفایل، سیاست پیش‌فرض را مشخص می‌کند نه تضمین تطبیق با تمام تنظیمات Legacy.

## تنظیمات نمونه

```json
{
  "schema_version": "1.0",
  "run_id": "phase1-run-001",
  "profile": "five-pairs",
  "day": "2026-12-23",
  "base_balance": "6000",
  "personal_base": "200",
  "currency": "USD",
  "symbol": "XAUUSD",
  "prop": {"volume":"0.8","stop_cash":"120","minimum":"0.01","step":"0.01","maximum":"100"},
  "personal": {"volume":"0.10","minimum":"0.01","step":"0.01","maximum":"100"}
}
```

همهٔ این اعداد نمونه‌اند و صحت اتصال یا مشخصات Broker را اثبات نمی‌کنند. stop_cash برآورد زیان در حجم اولیهٔ Prop است؛ Broker adapter باید آن را از مشخصات واقعی بگیرد. volume، minimum، step و maximum صریح و روی شبکهٔ حجم با مبدأ صفر هستند. شبکهٔ با مبدأ متفاوت در این نسخه رد می‌شود. هیچ اندازهٔ قرارداد یا قیمت طلا در این محاسبات فرض نشده است.

پیش‌فرض هدف‌ها ۸/۵/۶٪، هزینهٔ قبلی ۵۰/۱۱۰/۱۷۷٫۵ و سهم فرضی ۰/۰/۸۰٪ است. نسبت‌های اطلاعاتی اولیهٔ Personal برابر ۱۲٫۵/۲۲٫۵/۳۳٫۷۵٪ هستند؛ حجم واقعی دو حساب از تنظیمات صریح بالا گرفته می‌شود. مقادیر با phase defaults دیده می‌شوند. تنظیمات اختیاری target_percent، trade_risk_percent، daily_loss_percent، total_loss_percent، daily_max_losses، max_pairs، previous_cost، payout_percent و guard_margin هستند. پیش‌فرض‌ها به‌ترتیب هدف فاز، ۲، ۵، ۱۰، ۲، سقف پروفایل، هزینهٔ فاز، سهم فاز و ۵ هستند.

هر فاز پایه و هزینهٔ مستقل دارد؛ سود، مانده یا هزینه به فاز بعد خودکار منتقل نمی‌شود. مدل مالی روی دقت دو رقم اعشار طراحی شده است. قبل از اتصال خودکار به حساب با دقت متفاوت، Adapter مالی باید تطبیق یابد.

## محاسبات

```text
funds = min(initial phase balance, current balance, observed equity)
trade_budget = floor_to_cent(funds * trade_risk_percent / 100)
prop_volume = floor_to_grid(initial_prop_volume * min(1, trade_budget / initial_stop_cash))
prop_sl_cash = ceil_to_cent(initial_stop_cash * prop_volume / initial_prop_volume)
personal_volume = floor_to_grid(initial_personal_volume * prop_volume / initial_prop_volume)
target_balance = round_to_cent(initial_balance * (1 + target_percent / 100))
prop_tp_cash = target_balance - current_balance
personal_expected_loss = round_to_cent(prop_tp_cash * personal_volume / prop_volume)
personal_guard_loss = personal_expected_loss + guard_margin
```

در legacy-selected فاز ۱، حجم ثابت است و اگر SL از بودجه بیشتر شود ورود مجاز شمرده نمی‌شود. حجم‌ها هرگز از مقدار اولیه بزرگ‌تر نمی‌شوند؛ کم‌ترشدن از حداقل یکی از Brokerها، Preview را مسدود می‌کند. اندازهٔ SL رو به بالا و حجم رو به پایین گرد می‌شود. rounding معمول پول، Decimal با ROUND_HALF_EVEN است؛ در مرزهای خاص اعشاری ممکن است با round روی float قدیمی تفاوت داشته باشد. تست تطبیقی حجم و داده‌های سنتی مرجع، جداگانه اجرا شده‌اند.

TP فاصله تا هدف باقی‌مانده است. هزینهٔ آینده، Spread، Slippage یا Fee در آن پیش‌بینی نمی‌شود؛ ممکن است سود خالص پس از اجرای واقعی به هدف نرسد. بنابراین ثبت سود مثبت به‌تنهایی فاز را Pass نمی‌کند. نتیجهٔ واقعی بسته‌شده باید مانده را به هدف برساند. در RC6 خروجی quote حدود اولیهٔ شخصی را می‌دهد. سیاست اجرایی نهایی از payload جفت خوانده می‌شود.

ورود پیشنهادی اگر SL از بودجهٔ باقی‌ماندهٔ روز یا کل فاز بیشتر شود، مسدود است. مقایسهٔ برآورد با سقف، برابری را می‌پذیرد؛ زیان تحقق‌یافته در خود سقف، نقض حد و وضعیت failed ایجاد می‌کند. هیچ‌یک تضمین سقف واقعی زیان در Gap نیست.

## وضعیت و حدود

| وضعیت | معیار دفتر بسته‌شده |
|---|---|
| active | هدف یا حد توقف فعال نشده است |
| passed | Balance به هدف رسیده و Personal تمام نشده است |
| failed | زیان روز به ۵٪ یا زیان کل به ۱۰٪ پایهٔ فاز رسیده، یا Balance پایان یافته است |
| exhausted | موجودی Personal صفر یا منفی شده است |
| ended | سقف تعداد جفت‌ها تمام شده است |
| day_limit | شمارندهٔ زیان روز به حد رسیده است |

حدود درصد و شمارنده قابل‌تنظیم‌اند. حد روزانهٔ این دفتر بر **PnL بسته‌شدهٔ همان روز نسبت به پایهٔ فاز** است. DailyGate Broker در واحد Risk، مبنای روزانه و Equity متفاوت و مستقلی دارد. این دو مدل نباید معادل فرض شوند. Preview برای اندازهٔ معامله Equity ورودی را می‌خواند، اما این دفتر پایش پیوستهٔ افت شناور یا تأیید مقررات Prop firm نیست.

project_cash_net تغییر Personal منهای هزینهٔ قبلی است. hypothetical_payout فقط در passed از سهم تنظیم‌شده محاسبه می‌شود و دریافت پول را اثبات نمی‌کند. جمع آن‌ها در project_net_with_hypothetical_payout جدا گزارش می‌شود.

## CLI و ماندگاری

```bash
trade phase defaults 1
trade phase configure 1 --input phase-config.json
trade phase start 1
trade phase preview 1 --equity 6000
trade phase record 1 --input closed-pair.json
trade phase status 1
trade phase next-day 1 --day 2026-12-24
trade phase stop 1
trade phase archive 1
trade phase history 1
```

next-day فقط برای active/day_limit و روز بعدتر است؛ شمارندهٔ کلی جفت‌ها و PnL کل حفظ می‌شوند و فقط PnL و زیان‌های روز صفر می‌شوند. در پروفایل legacy-selected فاز ۱، ادامه در روز بعد پشتیبانی نمی‌شود. پس از پایان، archive داده‌ها را حفظ می‌کند و مرحلهٔ setup تازه می‌سازد. Run ID استفاده‌شده دوباره قابل استفاده نیست. پیش از فعال‌کردن یک فاز تنظیم‌شدهٔ دیگر، اجرای قبلی باید بایگانی شود. مسیر قدیمی start/stop/resume بدون configure نیز با رفتار پایهٔ قبلی حفظ شده است.

نمونهٔ closed-pair.json، صرفاً اعلام اپراتور است:

```json
{"event_id":"pair-001","day":"2026-12-23","prop_net":"-120","personal_net":"15"}
```

خالص هر حساب باید هزینهٔ واقعی همان نتیجه را در خود داشته باشد؛ دفتر Fee را دوباره کم نمی‌کند. این داده باید نمایندهٔ یک جفت بسته‌شده باشد. خود سیستم فعلاً بسته‌شدن یا تعلق آن به حساب‌ها را بررسی نمی‌کند. تکرار همان event_id در همان Run، همان رسید را می‌دهد و مانده یا شمارنده را دوباره تغییر نمی‌دهد. تغییر محتوا، REQUEST_CONFLICT است. تغییر Run باید صریح باشد؛ رخدادها در Runهای مختلف شناسهٔ مستقل دارند. تنظیمات Run پس از configure قابل ویرایش ضمنی نیستند. Stop، Record و Archive تراکنشی‌اند و داده پس از Restart باقی می‌ماند.

روز، برچسب صریح دفتر است و از ساعت یا روز Broker خودکار استخراج نمی‌شود. ثبت نتیجه روی روز دیگر، قبل از next-day رد می‌شود. برداشت، واریز یا تغییر مالی مستقل از جفت در این دفتر خودکار مدل نشده‌اند.

Backend MT5 دفتر را در Store مربوط به همان Backend ذخیره می‌کند؛ این فرمان‌ها Worker را فراخوانی نمی‌کنند. هیچ Account یا Terminal به این Run تخصیص نمی‌یابد. ثبت نتیجه، Preview یا Archive پوزیشن Broker را تغییر نمی‌دهد. اتصال خودکار به رسیدهای بسته‌شده، هویت حساب و هماهنگ‌کنندهٔ جفت، کار باقی‌ماندهٔ مرحلهٔ ۱۴ است؛ استفاده از دفتر دستی، پیش‌شرط اجباری آن اتصال آینده نیست.

## ارزیابی مستقل

phase evaluate بدون Store یا Bridge اجرا می‌شود:

```bash
trade phase evaluate 1 --input phase-evaluation.json
```

ورودی شامل دو کلید config، همان سند تنظیمات، و snapshot است. snapshot دقیقاً این فیلدها را می‌گیرد:

```json
{"prop_balance":"5880","prop_equity":"5880","personal_balance":"215","phase_pnl":"-120","day_pnl":"-120","count":1,"losses":1}
```

ماندهٔ Prop باید با پایه به‌اضافهٔ phase_pnl سازگار باشد؛ Counterها و مبالغ نامعتبر رد می‌شوند. ارزیابی مستقل وضعیت چرخهٔ start/stop را ندارد؛ preview دفتر، آن چرخه را هم اعمال می‌کند. هیچ خروجی این دو، مجوز گذر از Risk یا تضمین اجرای واقعی نیست.
