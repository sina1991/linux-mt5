# قوانین روزانه — نسخهٔ 0.8

**A2-0007:** ورود حساب با daily_rules تنها با history_source=utc_epoch صریح پس از تطبیق A3 مجاز است؛ تاریخچه shifted چندفصلی پشتیبانی نمی‌شود. گزارش موجود بدون تأیید history نباید مبنای ورود شود.

**A2-0007:** [Time Manager](TIME-MANAGER.md) روی شاخهٔ مستقل؛ ورود جدید نیازمند UTC evidence و offset validation تازه است. شواهد عملی A3 و مجوز ادغام/استقرار هنوز بازند. بازه UTC و timezone IANA حفظ شده؛ tick offset به deal history اعمال نمی‌شود. صحت قرارداد تاریخی Broker در A3 بررسی شود.


قوانین برای هر حساب اختیاری و صریح‌اند. نوع حساب شرط اجرا نیست. فرمان‌ها مخصوص Backend MT5 هستند؛ Simulator قیمت ثابت همچنان مدل محدود قبلی را دارد. هیچ تنظیمی روی حساب‌های کاربر یا VPS در توسعهٔ این نسخه اعمال نشده است.

```bash
trade --backend mt5 --bridge-config bridge.json risk daily set \
  --account PROP --max-loss-percent 5 --max-losses 2 \
  --timezone Europe/Berlin --reset-hour 0
trade --backend mt5 --bridge-config bridge.json risk daily show --account PROP
trade --backend mt5 --bridge-config bridge.json risk daily status --account PROP
trade --backend mt5 --bridge-config bridge.json risk daily clear --account PROP
```

اعداد نمونه‌اند، نه محدودیت اجباری. حداقل یکی از درصد زیان و تعداد پوزیشن زیان‌ده لازم است. set جایگزین کل Policy حساب می‌شود. show، set و clear به Broker وصل نمی‌شوند. status دادهٔ تازه می‌خواند و مبنا و عبور مشاهده‌شده را در SQLite ثبت می‌کند؛ سفارش نمی‌فرستد. تغییر تنظیمات با قفل و نوشتن اتمیک انجام می‌شود.

## روز معاملاتی و مبنا

timezone نام IANA است؛ پیش‌فرض UTC. reset-hour از ۰ تا ۲۳ است؛ پیش‌فرض صفر. روز بازهٔ نیمه‌باز `[start, end)` است. تغییر DST رعایت می‌شود و روز لزوماً ۲۴ ساعت نیست. ساعت تکراری، اولین رخداد را انتخاب می‌کند؛ ساعت حذف‌شده با تبدیل منطقهٔ زمانی به جلو منتقل می‌شود. این تنظیم مستقل از tick_offset_minutes قیمت است.

درصد بر مبنای **Balance ابتدای روز** محاسبه می‌شود، نه Equity ابتدای روز یا بیشترین Equity روز. Balance آغاز روز از Balance فعلی منهای مجموع تغییرات مالی History روز بازسازی می‌شود. مرجع ثبت‌شده برای login/server و بازهٔ همان روز نگه داشته می‌شود؛ تغییر Alias یا Terminal آن را پاک نمی‌کند. ناسازگاری History با این مرجع بیش از ۰٫۰۱ واحد ارز حساب، ورود را متوقف می‌کند. این تلورانس ثابت است و ادعای تطبیق با دقت همهٔ ارزها ندارد.

```text
reference_balance = current_balance - sum(day deal profit + commission + swap + fee)
cash_flow = sum(day balance-deal profit)
drawdown = max(0, reference_balance - current_equity + cash_flow)
loss_budget = reference_balance * max_loss_percent / 100
```

واریز و برداشت به‌عنوان سود/زیان معامله محاسبه نمی‌شوند. Equity شامل اثر فعلی موقعیت‌های باز است؛ پوزیشن شب‌مانده نیز بر این مبنا اثر می‌گذارد. برای درصد، مرجع مثبت لازم است؛ حسابی که Balance آغاز روز صفر دارد با واریز همان روز صاحب مرجع درصدی مثبت نمی‌شود. محدودیت شمارنده به‌تنهایی نیاز به مرجع مثبت ندارد.

در `drawdown >= loss_budget` یا `losses >= max_losses` ورود جدید مسدود می‌شود. همچنین زیان برآوردی SL باید از بودجهٔ باقی‌مانده بیشتر نباشد. برآورد SL تضمین هزینهٔ نهایی، Commission آینده، Slippage یا سقف قطعی زیان هنگام Gap نیست.

## شمارش زیان‌ها

تمام حساب، مستقل از Magic یا منبع معامله، بررسی می‌شود. هر Position ID که در این روز کاملاً بسته شده و مجموع Profit/Commission/Swap/Fee تمام طول عمر آن منفی است، یک بار شمرده می‌شود. هزینهٔ ورود شب قبل هم در نتیجهٔ آن پوزیشن منظور می‌شود. خروج جزئی از پوزیشن هنوز باز، یک زیان بسته‌شده شمرده نمی‌شود؛ اثر مالی آن در Drawdown روز وجود دارد. چند Deal خروج برای یک پوزیشن، شمارنده را چند بار افزایش نمی‌دهد.

این Adapter فعلاً Dealهای BUY/SELL با IN/OUT/OUT_BY و BALANCE ساده را می‌پذیرد. BALANCE به‌عنوان واریز/برداشت تفسیر می‌شود؛ اگر Broker اصلاحات دیگری را نیز با این نوع ثبت کند، این مدل نیاز به Adapter اختصاصی دارد. Credit غیرصفر، سایر انواع عملیات مالی از جمله Commission مستقل، Reversal نوع INOUT، تاریخچهٔ ناقص قابل‌تشخیص و حجم ورود/خروج نامتوازن، اجازهٔ ورود نمی‌دهند. مقادیر نامشخص صفر فرض نمی‌شوند.

Broker باید History کامل و زمان‌های معتبر فراهم کند. نبود بخشی از History که API بدون خطا پنهان کند، همیشه از سمت برنامه قابل اثبات نیست. مرجع پایدار، تغییر بعدی مبنا را تشخیص می‌دهد، اما صحت نخستین History را به‌تنهایی اثبات نمی‌کند.

## اتصال به اجرا و ماندگاری

BrokerExecutor برای هر ورود، از جمله CLI مستقیم، DailyGate را پس از Risk پایه اجرا می‌کند. Dry-run و risk check از دادهٔ تازه و محدودیت قبلی استفاده می‌کنند اما مبنا، Latch یا رسید معاملاتی جدید نمی‌نویسند. خواندن داده از Cache مانیتور مجاز نیست.

Worker بلافاصله پیش از ارسال ورود، History و محدودیت را دوباره بررسی می‌کند. پس از این خواندن، قیمت و order_check تازه می‌شوند و انقضا، Exposure، Balance و ریسک دوباره کنترل می‌شوند. رد روزانهٔ قطعی پیش از order_send با submitted=false در Ledger ثبت می‌شود و Unknown محسوب نمی‌شود. پاسخ گم‌شده همچنان Review است و خودکار تکرار نمی‌شود.

عبور مشاهده‌شده برای همان روز و Policy ذخیره می‌شود؛ بازیابی Equity یا Restart آن را پاک نمی‌کند. روز بعد کلید جدا دارد. تغییر صریح Policy یک سیاست جدید است؛ مبنای مالی روز همچنان مشترک می‌ماند. clear اعمال قانون را متوقف می‌کند، ولی سابقه را حذف نمی‌کند؛ بازگرداندن همان Policy، محدودیت ثبت‌شدهٔ همان روز را دوباره اعمال می‌کند.

Latch فقط عبورهایی را ثبت می‌کند که هنگام status یا تلاش ورود مشاهده شده باشند؛ این نسخه پایش پیوستهٔ بیشترین Drawdown روز نیست. برای تطبیق با مقررات یک Prop firm باید مبنا و تعریف زیان آن جداگانه بررسی شوند.

Close و Guard از این محدودیت ورود مستقل‌اند و حتی پس از عبور روزانه می‌توانند خروج بفرستند. قواعد کامل Phase و هماهنگی Two Sides هنوز جداگانه باقی‌اند. تست‌ها با Broker ساختگی اجرا شده‌اند؛ آزمون MT5 متصل انجام نشده است.

مرجع API: [history_deals_get](https://www.mql5.com/en/docs/python_metatrader5/mt5historydealsget_py)، [Deal properties](https://www.mql5.com/en/docs/constants/tradingconstants/dealproperties).
