# Translation review: Dari and Pashto

**For:** a native Dari speaker and a native Pashto speaker who know how Afghan schools talk
(ideally someone from the school office and a teacher).
**Purpose:** every Dari (fa) and Pashto (ps) text in the application was written during
development and checked for meaning, but the strings below were flagged as uncertain when they
were written: a word the school may say differently, a loanword, a guess at word order, or a
term that must match official documents. Please confirm or correct each one.

## How to review

- Each item gives the **key** (where the text lives), the **current text** in Dari and Pashto,
  and the **question**. The texts are in `frontend/src/i18n/locales/fa/` and `.../ps/`, one
  file per area: the part before `:` in the key is the file name (`common:nav.payroll` is
  `nav` → `payroll` in `common.json`).
- Answer in the "Decision" column of a copy of this file, or edit the JSON files directly
  (keep `{{…}}` placeholders exactly as they are; they are replaced by names, numbers or dates).
- Texts not listed here may still be improved; note anything else you see.
- The current texts were read from the files on 2026-12-08. The list was compiled from the
  "Translations to review" section of every task's handoff (P0-05 to P9-03); tasks with no
  flagged strings are not listed.

## 1. Terms used across the whole application (please decide first)

These words appear on many screens. One decision each keeps the application consistent.

| # | English | Current Dari | Current Pashto | Question |
|---|---|---|---|---|
| 1.1 | Teacher | both **معلم** (12 places, e.g. the role name) and **استاد** (28 places, e.g. attendance, announcements) | ښوونکی / ښوونکي (consistent) | Which one should Dari use everywhere? |
| 1.2 | Mark sheet | both **شُقه** (17 places: exams, results, reports) and **ورق** / ورق نمره (7 places: dashboard, settings) | د نمرو پاڼه | Is شُقه the word teachers use? Then ورق should change, or the other way round. |
| 1.3 | Invoice | صورت‌حساب | بل | Is this the school's usual word for a monthly fee bill? |
| 1.4 | Section (class) | شعبه | څانګه | Confirm; the app often writes "Grade 7 A" as "صنف ۷ A". |
| 1.5 | Grade | صنف | ټولګی | Some Pashto-speaking schools say صنف. |
| 1.6 | Shift | نوبت | نوبت | Confirm. |
| 1.7 | Term | دوره | دوره | Schools may prefer نیم‌سال or another word. |
| 1.8 | Midterm / Final exam | `exams:kind.midterm` is **چهارنیم‌ونیم**, which looks like a typo (perhaps چهارونیم‌ماهه, as in the settings); `final` is سالانه | نیم کلنۍ / کلنۍ (settings use څلورنیمو میاشتو) | **Please correct the Dari midterm name**, and make the exam and settings names agree in both languages. |
| 1.9 | Report card | اطلاعیه (also شُقهٔ نتیجه on the reports page) | اطلاعیه | Which word is printed on the school's report cards? |
| 1.10 | Dashboard | داشبورد | ډشبورډ | Loanword; is there a preferred local term? |
| 1.11 | Weekday names in Pashto | — | شنبه … جمعه (Dari-style) | Are these right for Pashto, or use Pashto forms? |

## 2. Sign-in, users and roles

| Key | Dari | Pashto | Question |
|---|---|---|---|
| `auth:login.title`, `auth:login.submit` | ورود | ننوتل | "Sign in". |
| `auth:login.username` / `password` | نام کاربری / رمز عبور | کارن نوم / پټنوم | Common in Afghan software; confirm. |
| `auth:login.errors.locked` | تلاش‌های ناموفق زیاد شد. بعد از ساعت {{time}} دوباره کوشش کنید. | ډېرې ناکامې هڅې وشوې. له {{time}} وروسته بیا هڅه وکړئ. | Natural? |
| `auth:login.errors.rateLimited` | تلاش‌های ورود بسیار زیاد بوده است. چند دقیقه صبر کنید و دوباره کوشش کنید. | د ننوتلو ډېرې هڅې شوې دي. څو دقیقې صبر وکړئ او بیا هڅه وکړئ. | New wording. |
| `errors:rate_limited` | تلاش‌های زیاد. چند دقیقه صبر کنید و دوباره کوشش کنید. | ډېرې هڅې. څو دقیقې صبر وکړئ او بیا هڅه وکړئ. | New wording. |
| `auth:userMenu.signOut` | خروج | وتل | "Sign out". |
| `auth:profile.languageNotSet` | تعیین نشده | نه دی ټاکل شوی | Confirm. |
| `auth:loading` | در حال بارگذاری… | پورته کېږي… | Pashto: "being loaded up"; a better word for "loading"? |
| `errors:not_authenticated` | لطفاً وارد سیستم شوید. | مهرباني وکړئ سیستم ته ننوځئ. | Confirm. |
| `common:roles.*` | مدیر سیستم / مسئول ثبت / محاسب / معلم | د سیستم مدیر / د ثبت مسؤل / محاسب / ښوونکی | Role names shown on users and the profile. See 1.1. |
| `users:title`, `users:form.email` | کاربران / ایمیل | کارنان / برېښنالیک | Pashto words; confirm. |

## 3. Application frame and messages

| Key | Dari | Pashto | Question |
|---|---|---|---|
| `common:shell.collapseSidebar` / `expandSidebar` | جمع کردن / باز کردن نوار کناری | د څنګ پټه راټولول / پراخول | No settled UI term in either language. |
| `common:nav.main` | مینوی اصلی | اصلي مینو | Afghan "مینو" used rather than Iranian "منو". |
| `dashboard:today` | امروز {{date}} است | نن {{date}} ده | Pashto: does "ده" agree with a date? |
| `common:table.range` | {{from}} تا {{to}} از {{total}} | له {{total}} څخه {{from}} تر {{to}} | Pashto word order is a guess ("1 to 25 of 600"). |
| `common:footer.checking` / `version` / `offline` | در حال اتصال به سرور… / نسخهٔ سرور / سرور در دسترس نیست | له سرور سره نښلول کېږي… / د سرور نسخه / سرور د لاسرسي وړ نه دی | Confirm. |
| `errors:network_error` | به سرور وصل شده نمی‌توانیم. اتصال شبکه را بررسی کنید. | سرور ته نشو رسېدلی. د شبکې اړیکه وګورئ. | Dari uses the Afghan "…شده نمی‌توانیم" construction; confirm. |
| `errors:server_unavailable`, `errors:unexpected_response` | سرور پاسخ نمی‌دهد… / سرور یک پاسخ غیرمنتظره فرستاد. | سرور ځواب نه ورکوي… / سرور یو ناڅاپي ځواب راولېږه. | Confirm. |
| `audit:title` | گزارش فعالیت‌ها | د فعالیتونو راپور | "Audit log". |
| `audit:actions.override` / `promote` / `backup` / `download` | تغییر دستی / ارتقا / پشتیبان‌گیری / دانلود | لاسي بدلون / ارتقا / خوندي کاپي / ښکته کول | Audit verbs. |

## 4. School set-up, students and staff

| Key or text | Dari | Pashto | Question |
|---|---|---|---|
| Grade names made by `seed-reference` | صنف ۱ … صنف ۱۲ | ټولګی ۱ … ټولګی ۱۲ | See 1.5. |
| Shift names made by `seed-reference` | صبح / بعد از ظهر | سهار / ماسپښین | Dari morning: صبح or قبل از ظهر? |
| Section groups | مختلط / پسران / دختران | ګډ / هلکان / نجونې | "Mixed / boys / girls". |
| Student gender | پسر / دختر | هلک / نجلۍ | Confirm. |
| Student status | معطل / منفک / تبدیل‌شده | ځنډول شوی / منفک / تبدیل شوی | Suspended / withdrawn / transferred out. |
| Guardian relation "uncle" | کاکا/ماما | تره/ماما | Covers paternal and maternal uncle; acceptable? |
| "Son of" / "daughter of" on documents | فرزند / دختر | د … زوی / د … لور | Dari فرزند means "child of"; is that how certificates say it? |
| Roll number | نمبر | نمبر | Confirm. |
| Document kind "transfer letter" | مکتوب تبدیلی | د تبدیلۍ مکتوب | Confirm. |
| Import / export | واردات / صدور به اکسل | راوړل / اکسل ته ایستل | Confirm. |
| Template | قالب | کالب | Confirm. |
| Curriculum | نصاب تعلیمی | تعلیمي نصاب | Confirm. |
| `staff:type.support` | خدماتی | خدماتي | "Support staff". |
| `staff:status.left` | رفته | تللی | منفک (fa) or وتلی (ps) may read better. |
| `staff:fields.qualification` | تحصیلات | زده کړې | Literally "education". |
| Leaving letter | مکتوب انفکاک | د منفک کېدو مکتوب | Confirm. |
| Certificate texts (enrollment certificate, leaving letter) | default wording in `backend/app/modules/certificates/schemas.py` | same | **Must match the school's official wording**; the school can edit them in *Settings → Certificates*. |

## 5. Timetable, attendance, exams and results

| Key or text | Dari | Pashto | Question |
|---|---|---|---|
| `timetable:grid.period`, `common:nav.periods` | ساعت درسی / ساعات درسی | درسي ساعت / درسي ساعتونه | "Period(s)". |
| `timetable:grid.break` | تفریح | تفریح | "Break". |
| `attendance:status.late` | دیر | ناوخته | Dari: تأخیر may read better. |
| `attendance:status.leave` | رخصت | رخصت | Confirm. |
| Pashto attendance letters (`attendance:code.*`) | — | ح غ و ن ر | Present, absent, late (و from ناوخته), sick (ن from ناروغ), leave: my own choice. |
| `attendance:staff.dayOff` | این روز رخصتی هفته است؛ فقط کارمندانی را که کار کرده‌اند ثبت کنید. | دا د اونۍ د رخصتۍ ورځ ده؛ یوازې هغه کارکوونکي ثبت کړئ چې کار یې کړی. | Wording. |
| Day off | رخصتی | رخصتي | Confirm. |
| Exam kinds (`exams:kind.*`) | چهارنیم‌ونیم / سالانه / مشروطی | نیم کلنۍ / کلنۍ / مشروطي | See 1.8. |
| Results outcome (`results:outcome.*`) | کامیاب / مشروط / ناکام / محروم | same | Standard in Afghan schools? |
| `results:applyRetake` | اعمال نتیجه مشروطی | د مشروطي پایله پلي کړئ | Wording. |
| Ranking | درجه‌بندی رقابتی | سیالیزه درجه بندي | "Competition ranking (1, 1, 3)". |
| Promotion actions | تکرار صنف / فراغت | ټولګی تکرار / فراغت | Retain / graduate. |
| "Mark sheets to submit" (dashboard) | ورق‌های نمره برای سپردن | د سپارلو لپاره د نمرو پاڼې | See 1.2. |
| Year status "planning" | در حال برنامه‌ریزی | د پلان کولو په حال کې | Confirm. |

## 6. Fees and finance

| Key or text | Dari | Pashto | Question |
|---|---|---|---|
| Fee types made by `seed-reference` | فیس ماهوار / فیس شمولیت / ترانسپورت / کتاب‌ها / فیس امتحان | میاشتنی فیس / د شمولیت فیس / ټرانسپورټ / کتابونه / د ازموینې فیس | The school's own names? |
| Overdue | معیادگذشته | وخت یې تېر شوی | Confirm. |
| Partly paid | قسماً پرداخت‌شده | یوه برخه تادیه شوې | Confirm. |
| `common:nav.collect` | دریافت پول | د پیسو اخیستل | "Collect a payment". |
| Ledger | دفتر حساب | د حساب کتاب | Confirm. |
| `common:nav.defaulters` | بدهکاران | پوروړي | Confirm. |
| Receipt "received from" | دریافت از | ترلاسه شوې له | Confirm. |
| `common:nav.collections` | دریافت‌ها | ترلاسه شوې پیسې | "Collections" report; close to "Collect a payment" in Dari. |
| `common:nav.incomeExpense` | عاید و مصرف | عاید او لګښت | Confirm. |
| `common:nav.expenses` / `payroll` | مصارف / معاشات | لګښتونه / معاشونه | Confirm. |
| Salary advance / payslip / category | مساعده / فیش معاش / کتگوری | مساعده / د معاش فیش / کټګوري | Confirm. |
| Chart legend "striped bar" | ستون راه‌راه | کرښه لرونکی ستون | Confirm. |

## 7. Announcements, system and backups

| Key | Dari | Pashto | Question |
|---|---|---|---|
| `common:nav.announcements` | اعلانات | خبرتیاوې | Confirm. |
| Audience "teachers" | استادان | ښوونکي | See 1.1. |
| `system:*` (System page) | e.g. پشتیبان‌ها, زمان‌بندی‌شده | e.g. خوندي کاپي ګانې, مهال‌ویش شوې | New in P9-03; "backup" as پشتیبان (fa) and خوندي کاپي (ps). |
| `system:bytes.*` | {{n}} بایت / کیلوبایت / مگابایت / گیگابایت | {{n}} بایټ / کیلوبایټ / میګابایټ / ګیګابایټ | Units; or keep KB/MB in Latin? |
| `errors:backup_running`, `errors:backup_file_missing` | یک پشتیبان در حال گرفتن است… / فایل این پشتیبان دیگر روی سرور نیست. | یوه خوندي کاپي لا اخیستل کېږي… / د دې خوندي کاپي فایل نور په سرور کې نشته. | New wording. |

## 8. Also to translate

- `docs/USER_MANUAL.md` is written in English for translation (short sentences, labels in
  bold exactly as the English screens show them). Translators should use the Dari and Pashto
  screen labels from the JSON files for the bold labels.
- The demo data (`seed-demo`) uses Dari names, subjects and expense categories; no review
  needed unless it is used for training in Pashto.
