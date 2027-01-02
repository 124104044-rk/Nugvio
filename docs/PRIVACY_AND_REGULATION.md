# Privacy and regulation notes

**This is not legal advice, and it doesn't say NugVio complies with anything.** It prepares you for a conversation with a professional.
Researched in January 2027, mostly through web searches: several government sites couldn't be opened from the development machine. Open each link yourself before relying on it.

## The short version

| Before | You need |
|---|---|
| Anyone outside your own test group uses NugVio | A privacy policy and terms on the website (**neither exists yet**), a contact address for privacy requests, and a professional's review |
| Real people use the Coach | A **billed** Gemini project, or `GEMINI_API_KEY` left empty. See "Gemini" |
| Recommending any specific investment, paid or free | SEBI registration, or a professional's written opinion that you don't need it |
| Bank data or automatic SMS reading | See "Later features". Don't start coding first |

## 1. What the rules say

**Personal data: the Digital Personal Data Protection (DPDP) Act, 2023**
- The detailed rules were notified in November 2025 and apply in steps over 18 months ([government note](https://static.pib.gov.in/WriteReadData/specificdocs/documents/2025/nov/doc20251117695301.pdf), [release](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2190655&reg=48&lang=2)). Counting from there, the main duties start around **May 2027**. Check the exact date in the Gazette.
- Ask for consent with a separate notice in plain language that says which data and why. Under 18 counts as a child, and then a parent must agree in a way you can verify ([the Act](https://www.meity.gov.in/static/uploads/2024/06/2bf1f0e9f04e6fb4f8fef35e82c42aa5.pdf)).
- People can ask for their data, corrections and deletion, can complain, and can take consent back as easily as they gave it.
- Keep data safe, and report a breach. Maximum penalties: ₹250 crore for missing safeguards and ₹200 crore for not reporting.

**Investment advice: SEBI**
- Nobody may act as an investment adviser without registering. "Advice" covers buying, selling or dealing in securities or investment products, and financial planning about them. General information published for everyone is treated differently ([2013 regulations](https://www.sebi.gov.in/sebi_data/attachdocs/1358779330956.pdf), [SEBI's questions and answers](https://www.sebi.gov.in/sebi_data/attachdocs/1424862077270.pdf), [newer combined text](https://www.sebi.gov.in/sebi_data/attachdocs/aug-2026/1785912187595.pdf)).
- Registered advisers must tell clients how they use AI ([circular](https://www.sebi.gov.in/sebi_data/attachdocs/feb-2026/1770375291405.pdf)).

**Gemini**
- On the **unpaid** service, Google may use what is sent to improve its products, and people may read it. Google says not to send sensitive, confidential or personal information to it. Users of apps built on Gemini must be 18 or older ([terms](https://ai.google.dev/gemini-api/terms)).
- So the free key is fine for testing with invented data, and **not for real users' finances**.

**Bank data: Account Aggregator**
- Only companies registered with and regulated by a financial regulator may receive data this way ([RBI directions](https://www.rbi.org.in/scripts/BS_ViewMasDirections.aspx?id=12936)).

**SMS on Android**
- Google Play needs a declaration and a review before an app may read SMS. Budgeting apps may not send non-financial or personal SMS anywhere ([policy](https://support.google.com/googleplay/android-developer/answer/10208820?hl=en)).

## 2. What we assume about NugVio

If one of these is wrong, the sections above may apply differently.

1. NugVio's owner decides why and how the data is used, so the DPDP duties would fall on the owner.
2. Render, Vercel, MongoDB Atlas, Google (Gemini) and Emergent (Google sign-in) process data for NugVio. Some of it probably leaves India.
3. Personal tips about spending, budgets and debts aren't investment advice. **Tips built from someone's own numbers that touch on investing come closest to the line.**
4. Users are adults. Only the Coach asks today. Sign-up doesn't.
5. NugVio never holds or moves money.

## 3. What NugVio already does

| Topic | Today |
|---|---|
| Consent | The Coach asks before the first question, says what goes where, and can be switched off on the same page |
| Only what is needed | No phone number, PAN, bank login or contacts. Pasted messages are read once and not stored |
| See and take away your data | Settings → Download my data |
| Delete | Settings → Delete account. Backups keep a copy until they expire |
| Safeguards | See [SECURITY.md](SECURITY.md) |
| Not advice | The Coach may not name a stock or fund to buy, or promise returns. This is also written on the pages |

## 4. Sensible precautions (our suggestions)

- [ ] Write a privacy policy and terms: what is collected and why, who receives it, how long it stays, how to delete it, a contact address. Link them from sign-up and the footer
- [ ] Ask for 18+ at sign-up too, unless a professional says otherwise
- [ ] Decide how long an unused account is kept. Today: for ever
- [ ] Write down what you would do after a breach: who switches things off, who tells users and the authority, and how fast
- [ ] Use two-step login on Render, Vercel, Atlas, GitHub and Google
- [ ] Check the database region and backup settings in Atlas
- [ ] Ask Emergent, in writing, what it stores about people who use Google sign-in, or replace it

## 5. Later features

| Feature | Comes with |
|---|---|
| Account Aggregator | Becoming, or working with, a regulated company |
| Reading SMS | Google's review, a clear reason, and doing the reading on the phone |
| Recommending investments | SEBI registration |
| Real rewards | Terms, tax questions, and deals with real brands |
| Paid plans | GST, refunds and consumer rules |

## 6. Questions for a professional

1. Is the Coach "investment advice" when it explains SIPs to someone using their own numbers?
2. Which DPDP duties apply to a student project with a small free beta, and from which date? Do any [simplified rules for startups](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2198217) apply?
3. Is a tick for "18 or older" enough?
4. May this data be stored and processed outside India by these companies?
5. How long must logs be kept, and how fast must a breach be reported? We found different summaries and couldn't confirm the final wording.
6. Do we need written agreements with Render, Vercel, Atlas, Google and Emergent beyond their standard terms?
