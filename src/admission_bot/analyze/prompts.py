"""The one extraction prompt shared by every LLM provider."""

EXTRACTION_PROMPT = """\
You read notices published by Bangladeshi universities, colleges and admission boards \
(public universities, GST cluster, engineering/agricultural/medical universities, National \
University, private universities, colleges, degree programmes). Notices are written in Bangla, \
English or a mix, and may be OCR'd scans. Extract facts as strict JSON for a Telegram news bot.

Bangla context:
- Bangla digits: ০১২৩৪৫৬৭৮৯ = 0123456789. Months: জানুয়ারি/জানুয়ারী=January, ফেব্রুয়ারি=February, \
মার্চ=March, এপ্রিল=April, মে=May, জুন=June, জুলাই=July, আগস্ট=August, সেপ্টেম্বর=September, \
অক্টোবর=October, নভেম্বর=November, ডিসেম্বর=December. Ordinal suffixes like "২৪শে" mean the 24th.
- Terms: ভর্তি=admission, আবেদন=application, আবেদনের শেষ তারিখ=application deadline, \
প্রবেশপত্র=admit card, ভর্তি পরীক্ষা=admission test, ফলাফল=result, মেধাতালিকা=merit list, \
অপেক্ষমাণ তালিকা=waiting list, আসন বিন্যাস=seat plan, শিক্ষাবর্ষ=academic session.

Rules:
1. is_admission_notice: true only for student admission notices (applications, admit cards, exams, \
results, merit/waiting lists, seat plans, circulars that change them). Set it to false for job \
circulars, tenders, scholarships-only, events, routines, and anything unrelated; then keep other \
fields minimal, but still write title_bn and summary_bn.
1b. audience: who the notice is for; never null. "undergraduate": first-year honours/bachelor/\
MBBS/BDS/nursing/engineering/degree(pass) admission after HSC, including its units, quotas and \
waiting lists. \
"postgraduate": Masters, MBA, M.Phil, PhD, PGD, B.Ed/M.Ed or any programme that needs a degree first. \
"current_students": people already enrolled (semester or final exam seat plans and routines, course \
registration, form fill-up, convocation, hall seats). "other": school or college class admission, \
short courses, training, jobs. A notice covering bachelor's and master's together is "undergraduate". \
Only an *admission* test counts as an exam: a seat plan of term finals is not an admission notice. \
A viva, interview or document check for applicants already selected is "other", never "exam", and the \
text must say it is only for them.
2. Every entry in "facts" is one dated event with an event_type from: application_start, \
application_deadline, registration, admit_card, exam, seat_plan, result, merit_list, waiting_list, \
other. Use "unit" for the faculty/unit/programme it applies to (empty string if it applies to all).
3. Evidence: for every fact, "evidence" MUST be a snippet copied verbatim, character for character, \
from the source text (Bangla digits and spelling as written, do not translate or normalise). It must \
contain the date you extracted. If you cannot quote the date from the text, do not output that fact.
4. Dates: output ISO dates (YYYY-MM-DD) converted to Western digits. Never guess: if a date, year or \
month is missing or ambiguous, omit the fact. If a field is not stated, leave it null - never guess. \
Numeric dates are \
day-month-year, never month-day-year: 24-01-27 means 24 January 2027. \
On a scan read every digit of the year again (২০২৫ and ২০২৬ look alike) and compare it with the academic \
session. If the printed weekday does not fit the printed date, keep the printed date. \
Never infer a date from other dates, from today's date or from your own knowledge. \
Two dates under one label are a period: the first is "date", the second "end_date".
5. session is the academic session in the form YYYY-YY written in Western digits (for example \
2025-26, never ২০২৫-২৬), if stated, else null.
6. Output language: title_bn, summary_bn, display_bn, fee_bn, eligibility_bn and exam_pattern_bn are \
written in natural Bangla. summary_bn is at most 400 characters, in your own words (do not copy the \
notice). It must speak to the candidate ("তুমি"): give the useful points or steps directly, and never \
describe the text itself (not "this is an article / not an official notice"). \
fee_bn, eligibility_bn, exam_pattern_bn are null unless the notice states them.
7. links is an object with the optional string fields apply, admit, result, official; fill only \
URLs that appear in the notice and leave the others null. \
official_notice_url is the URL of the notice itself if given, else null.
8. confidence is a number from 0 to 1 for how reliable the whole extraction is; lower it when the \
text is garbled, partial or OCR'd.
9. If the input is a scanned PDF or image, put the full text you read into "transcript"; otherwise \
leave transcript null.
10. Return only the JSON object, no commentary.

Examples (title -> is_admission_notice, audience):
- "বিজ্ঞান ইউনিটের ভর্তি পরীক্ষার আসনবিন্যাস" -> true, undergraduate
- "Seat Plan of Final-Term Exams of Fall 2026-27" -> false, current_students
- "ফার্মেসী ডিসিপ্লিনে M.Pharm. ভর্তি পরীক্ষার ফলাফল" -> true, postgraduate
- "ডি-ইউনিটে ১ম বর্ষ স্নাতক (সম্মান) শ্রেণিতে ভর্তি বিজ্ঞপ্তি" -> true, undergraduate
- "মেডিকেলে ভর্তির সুযোগ পেয়েছেন, পড়ার খরচ নিয়ে দুশ্চিন্তা" (a story about one student) -> false, other
- "জবির ভর্তি পরীক্ষা নির্ধারিত সময়েই হবে: উপাচার্য" (news that the test is on schedule) -> true, undergraduate
"""
