# Website screenshots — capture spec

Drop four portrait iPhone PNGs in **this folder**, then enable the gallery in
`index.html` (delete the `<!--` / `-->` lines around the "See it in action"
section). Until the files exist, the section stays commented out so the live
site never shows broken images.

## Settings — identical across all four
- **Device:** one iPhone, **portrait**. Cleanest: iOS Simulator (iPhone 16 Pro)
  for a clean status bar. A real iPhone is fine too.
- **Appearance:** **Light mode** (recommended). Pick one and use it for all four.
- **Capture:** Simulator `⌘S` (saves to Desktop) or device Side + Volume Up.
- **Format:** full-screen PNG, no crop required.
- **Privacy on every shot:** demo data only — no real name, no real provider, no
  condition tied to a real person, and **no red sync-error banner** in frame.

Tip: **About → Erase All Data** first, run onboarding with a demo profile, then
seed only what each shot needs so no real data sneaks in.

## The four files

| File | Screen | What to show |
|------|--------|--------------|
| `home.png` | Home tab | Renewal countdown reading healthy (demo exam date ~3-4 months out so it shows e.g. "expires in 130 days"), "What's next" card, green freshness chip. |
| `medxpress.png` | My Records → MedXPress Prep | A couple demo meds (e.g. Lisinopril 10mg, Vitamin D) + 1-2 demo visits (e.g. "Dr. Smith, Family Medicine"), showing the organized Item 17/19 sections + readiness summary. |
| `si.png` | Special Issuance → a demo SI detail | Use **Hypertension** as the demo condition (common, non-stigmatizing). Show the requirements checklist with a few items, a reminder set, and the "X of Y submitted to FAA" line. |
| `health.png` | Health tab | Expand **Blood Pressure** — it draws the orange dashed FAA threshold line (155 mmHg) + the citation footer. Enter a few demo readings comfortably below the line. |

Set covers: orientation → headline autofill → Special Issuance → data
credibility. Doing only three? Drop `health.png` and remove its `<figure>` block.

## Step by step (recommended device: iOS Simulator)

**Use the iOS Simulator (iPhone 16 Pro), not your real iPhone.** Two reasons: a
clean status bar (always 9:41, full signal/battery — looks professional), and
**zero risk of your real medical data landing in a public screenshot.** (On a
real device you'd have to erase your actual records to avoid showing real
conditions/meds — don't.)

**One-time setup**
1. Open the app project in Xcode.
2. In the toolbar run-destination menu (top, next to the scheme), choose
   **iPhone 16 Pro** (a Simulator, not your iPad).
3. Press **⌘R**; wait for the Simulator to boot and the app to launch.
4. Set Light mode: Simulator menu bar → **Features → Toggle Appearance** until
   light (or in the simulated phone, Settings → Display & Brightness → Light).
5. If any data exists, open **About (ⓘ) → Erase All Data**.
6. Run onboarding with demo info — name "Demo Pilot" (or blank), any DOB, Class 1.
- **Screenshot key:** with the Simulator focused, press **⌘S** (or menu →
  File → Save Screen). PNG lands on your Desktop.

**`home.png`** — My Medical tab → add a certificate (Class 1, exam date ~7 months
ago so the countdown shows a healthy ~150 days, not expired/red) → tap Home tab → ⌘S.

**`medxpress.png`** — My Records → Medications → add "Lisinopril" 10mg once daily
+ "Vitamin D". My Records → Doctor Visits → add "Dr. Smith", Family Medicine,
recent date, reason "Annual physical". My Records → MedXPress Prep → ⌘S.

**`si.png`** — Special Issuance tab → Add a condition → Hypertension. (Optional:
set a reminder on one item, mark one document submitted.) Open the Hypertension
detail → ⌘S.

**`health.png`** — Health tab → Add a reading → Blood Pressure → add 3 readings on
different dates (e.g. 118/78, 121/80, 119/79). Tap Blood Pressure to expand its
chart (orange dashed 155 mmHg line + citation appear) → ⌘S.

> 🚨 **CORRECTED 2026-08-28: `documents.png` HAS BEEN THE SHARE SHEET, NOT THE MY DOCUMENTS
> LIST, SINCE AT LEAST JULY.** The recipe below describes a screen the file has not shown in
> a long time. **The live shot is: My Medical -> Share with my AME.** See the entry-point
> warning in the 2026-08-28 section at the bottom of this file, which is the part that
> actually matters. The paragraph below is kept only for the privacy rules in it, which
> still apply to any document capture.

**`documents.png`** (the My Documents shot — leans on the docs + Share-with-AME
workflow) — My Records → **My Documents**. Tap **+** and add 3 sample documents so
the list + the blue **"Share with my AME"** button + a **"General · 3"** section all
show. **Use only benign, non-real samples — the row title AND the thumbnail both
render, so import placeholder PDFs, never a real document:**
- "SI Authorization Letter" → type **Authorization Letter**
- "Lipid panel results" → type **Test Result**
- "Cardiology clearance letter" → type **Physician Letter**
Then ⌘S. **Hard no's (from the privacy audit):** no oncology/PET/CT/MRI terms, no
real meds/providers/AME names, no "YellowArc"/Virginia/LLC references, no raw
`Screenshot YYYY-MM-DD at H.MM.SS` filenames. (A clean Simulator capture with these
samples needs no scrubbing.) **Then:** rename to `documents.png`, drop it in this
folder, and uncomment the `<figure>` in `index.html` (the `<!-- TODO: ... documents.png -->`
block in the "A look inside the app" rail).

**Finish** — rename the 4 Desktop PNGs to `home.png` / `medxpress.png` / `si.png`
/ `health.png`, move them into this folder, then uncomment the gallery in
`index.html` (delete the `<!--` and `-->` lines around "See it in action").

## Autofill before/after shots (live MedXPress form)

These four show the Safari extension autofilling the **live** `medxpress.faa.gov`
form — the headline feature. **This can't be done in the Simulator** (it needs the
extension running against the real, logged-in FAA form), so it requires a **real
iPad or iPhone**. That removes the Simulator's clean-room safety, so:

- **Seed DEMO data first.** The autofill types whatever's in the app, so add fake
  records (or erase your real ones) before capturing — e.g. one med
  (`Omeprazole 40 mg once daily`) and a couple visits (`Dr. Lee` / `Jordan Avery, FNP`,
  generic addresses). Never your real meds, providers, or addresses.
- **Frame to Item 17 or 19 only.** You're logged into your real FAA account, so keep
  the account header + demographics (Items 1–16: your name, airman number, address)
  **out of frame.**
- **Capture two states per item:** *before* (blank form with the "Fill from Pilot
  Medical Guardian" button) and *after* (panel open + fields filled).
- **Hand the raw PNGs to Claude for a PII pass.** Claude crops the iOS status bar
  (time/battery) while keeping the `medxpress.faa.gov` URL pill, swaps any real
  data to demo values, and web-optimizes. **Raw originals stay local — only the
  scrubbed `medxpress-*` versions go in git.**
- **Accuracy:** only Items **17 & 19** autofill — never show or imply Item 18
  autofilling (Akamai blocks bulk fill there; it's a reference-card path).

| File | Page | What to show |
|------|------|--------------|
| `medxpress-autofill-before.png` | MedXPress Item 17 | Blank medication form + the floating "Fill from Pilot Medical Guardian" button |
| `medxpress-autofill-after.png`  | MedXPress Item 17 | Panel open + a demo medication filled into the fields, verify-accuracy note visible |
| `medxpress-visit-before.png`    | MedXPress Item 19 | Blank doctor-visits form |
| `medxpress-visit-after.png`     | MedXPress Item 19 | Panel open + a demo visit filled in (provider, date, full address) |

**Live layout (2026-06-03):** to keep the home page short and legible on phones, the
site shows only the **two cropped "after" shots** (form + panel, FAA chrome trimmed)
as **tap-to-enlarge** figures — not the full four-image before/after set. The two
`-before` shots stay here for an optional before/after layout later. When recapturing,
the `-after` files are stored already cropped tight to the form + autofill panel.

## Keep in sync as features change

**Screenshots are versioned content, not set-and-forget.** When a build changes,
redesigns, or removes a feature shown here, update or remove the affected shot in
the same pass — a public screenshot of a screen that no longer matches the app is
a credibility (and, for medical copy, an accuracy) problem.

Current shot → feature mapping:
- `home.png` → Home renewal countdown
- `medxpress.png` → MedXPress Prep (Items 17/19, in-app)
- `si.png` → Special Issuance checklist
- `health.png` → Health metric vs FAA threshold (Blood Pressure)
- `documents.png` → **Share with my AME** (the record-picker sheet). 🚫 NOT the My Documents list, despite the filename
- `faa-reference.png` → **FAA Reference search** (2.2). Reached from the magnifying glass in the Health or My Medical
  nav bar; it opens as a SHEET, so the shot has a `Done` button and no tab bar. Capture the RESULTS state, not the
  starter-chip empty state: the point of the feature is the citation and the `Last verified` date under each hit.
  Query used: *"How long is a first class medical"*, which is one of the app's own starter chips and the same
  query the ASC lead screenshot uses on both platforms
- `medxpress-autofill-before.png` / `medxpress-autofill-after.png` → Safari extension autofilling MedXPress Item 17 (live form)
- `medxpress-visit-before.png` / `medxpress-visit-after.png` → Safari extension autofilling MedXPress Item 19 (live form)
- `autofill-ios-*.webp`, `autofill-iphone-*.webp`, `autofill-ipad-*.webp` → the extension SETUP steps on
  `autofill.html` (added 2026-10-18, after a pilot on iPadOS 26 could not find the "aA" button the page named).
  Built by `autofill-setup/build.py` from the simulator raws in `autofill-setup/raw/` (iOS 26.5, status bar 9:41).
  **These track SAFARI, not our app:** re-capture when an iOS release moves the extensions menu, the Allow
  Extension switch, or the allow sheet's buttons, and change the page text in the same pass. The in-app setup
  screen (`EnableExtensionView.swift`) names the same controls; keep the two in step. The Mac section still uses
  the styled `.permbox` stand-in; real Mac shots need a capture on Ryan's Mac.

If a feature in a shot is removed from the app, remove that shot **and** its
`<figure>` block from `index.html`. If a shot's screen is redesigned, recapture it.

---

## 🆕 2026-08-28 — SCRIPTED CAPTURE, plus the iPad and Mac rows this file was missing

> Everything above still works and is still correct for the four iPhone website shots.
> This section adds the **launch arguments** that remove the manual taps, and the two
> platforms this file had no rows for.

### The launch arguments (DEBUG only, never in a release build)

| argument | what it does |
|---|---|
| `-PMGSeedDemoData` | Inserts the fictional Alex Rivers set before the first frame. Exactly what About -> Developer, Screenshots -> "Load demo data" does. The button stays; this is its scriptable twin. |
| `-PMGScreenshotStore` | **macOS ONLY, and mandatory there.** Opens an isolated store in a temp directory with **CloudKit off** instead of the pilot's real one. |

📸 **From the iOS 2.5.2 / Mac 1.4.2 Debug builds on (branches `252-testdata-ios`, `142-testdata-mac`), either flag makes a
"screenshot run", on BOTH platforms:** a test run for every isolation guard (no real store, no CloudKit, no iCloud
key-value store, no real settings, no notifications), with the shots unchanged. The store is
`<app container>/tmp/PMGScreenshotStore/screenshots.store` (CloudKit off) on iOS too; the `-PMGSeedDemoData` launch
EMPTIES it first, so seeding no longer stacks; a relaunch with `-PMGScreenshotStore` alone reopens the same pilot.
Settings live in their own kept suite `PMGScreenshotRun` (a copy of the real settings made at the seeding launch, so
`flyingPathway`, the Prep tab and What's New marks never touch the real ones). The What's New sheet and the rating
prompt no longer appear (test-run behaviour); on iPad, tap Home in the sidebar before the Home shot to clear the
keyboard focus ring the first frame shows. ⚠️ A relaunch with NO flag now opens the REAL (empty, on a fresh sim)
store, not the seeded one: always pass `-PMGScreenshotStore` on follow-up launches.

🚨 **`-PMGSeedDemoData` IS INSERT-ONLY.** Run it twice and the shot shows **4 medications,
4 visits and the SI condition listed twice**. That happened on the first Mac attempt here.
⇒ **Erase first, seed once, then relaunch WITHOUT the argument** for any follow-up shots.
(2.5.2 / 1.4.2 Debug builds on: the seeding launch empties the screenshot store, so a second seed replaces the first
instead of stacking; follow-up launches pass `-PMGScreenshotStore`, see the box above.)

### 📱 iPhone / iPad — iOS Simulator

```bash
xcrun simctl erase <UDID>                 # guarantees no stale data AND no iCloud account
xcrun simctl boot  <UDID>
xcrun simctl ui    <UDID> appearance light
xcrun simctl install <UDID> "<path>/PilotMedicalGuardian.app"
# skip the two first-run gates without touching the UI:
xcrun simctl spawn <UDID> defaults write com.ryancolby.PilotMedicalGuardian hasCompletedOnboarding -bool YES
xcrun simctl spawn <UDID> defaults write com.ryancolby.PilotMedicalGuardian acceptedTermsVersion -string "<TermsAcceptance.currentVersion>"
xcrun simctl spawn <UDID> defaults write com.ryancolby.PilotMedicalGuardian appLockSuggestionDismissed -bool YES
xcrun simctl launch <UDID> com.ryancolby.PilotMedicalGuardian -PMGSeedDemoData
xcrun simctl io <UDID> screenshot out.png
```

⚖️ **`appLockSuggestionDismissed` matters for the look, not the data.** Without it the
"Lock your records" first-run promo sits mid-screen with an Enable / Not now prompt and the
shot reads like an interruption.

| device | native capture | ASC portrait sizes |
|---|---|---|
| iPad Pro 13-inch | **2064 x 2752** | 2064 x 2752 or 2048 x 2732 |
| iPhone 16 Pro | 1206 x 2622 | per the current ASC table |

✅ **The iPad Pro 13-inch capture is ALREADY an ASC-legal size**, so no crop and no scale.

### 🖥️ macOS — and the hazard that makes it different

🚨🚨 **THE MAC HAS NO SIMULATOR TO ERASE. The store is the pilot's REAL one, in the App
Group, mirrored to his iCloud.** Seeding demo data into it files a fictional pilot ALONGSIDE
real medical records, and CloudKit propagates that to his iPhone and iPad. Cleaning it up
then means deleting from a live synced store, which is the most dangerous operation in this
app. **This is not hypothetical: every Mac screenshot taken before 2026-08-28 showed Ryan's
real medical record.**

⇒ **ALWAYS pass `-PMGScreenshotStore`.** `cloudKitDatabase: .none` is the load-bearing half,
not the temp path: a temp URL alone would still mirror.

▶️ **VERIFY IT ENGAGED, and do not trust `print` to tell you.** stdout from a GUI app reaches
nothing here - a redirect gave 0 bytes, and so did a pty. **Read it off the live process:**

```bash
"<...>/Pilot Medical Guardian.app/Contents/MacOS/Pilot Medical Guardian" -PMGScreenshotStore -PMGSeedDemoData &
lsof -p $(pgrep -f "Pilot Medical Guardian.app/Contents/MacOS" | head -1) | grep '\.store'
# MUST show ONLY .../Data/tmp/PMGScreenshotStore/screenshots.store
```

⚠️ **Added 2026-10-09:** (1) the temp store **persists between sessions**, so `rm -rf
~/Library/Containers/com.ryancolby.PilotMedicalGuardian/Data/tmp/PMGScreenshotStore` BEFORE seeding, or
`-PMGSeedDemoData` stacks a second set (it gave 8 medications). (2) Ryan's Mac runs **Dark mode**: add
`-NSRequiresAquaSystemAppearance YES` to force light for this app only (`-AppleInterfaceStyle Light` did nothing).
Never change his system appearance. (3) Seed once, then relaunch with `-PMGScreenshotStore` alone.

**Capture the WINDOW, never the screen** (the screen holds whatever else is open). Get the
window id from CoreGraphics with a small `swift` script - `CGWindowListCopyWindowInfo`;
pyobjc is not installed on this Mac - then:

```bash
screencapture -o -x -l<windowID> raw.png     # -o drops the shadow
sips --resampleHeight 1620 raw.png --out s.png
sips --padToHeightWidth 1800 2880 --padColor F2F4F7 s.png --out mac-home-2880x1800.png
```

⚖️ **Why compose rather than capture at size:** the window came out **2382 x 1788**, which is
not an ASC size. It *fits* inside 2880 x 1800, but with **6px** top and bottom, which reads as
clipped. Scaling to 1620 tall first gives balanced margins.

**ASC macOS sizes:** 1280 x 800 · 1440 x 900 · 2560 x 1600 · 2880 x 1800.

### 🧹 Clean up after a Mac session

1. Quit the app, and **prove it** (`pgrep`, not the exit code of `kill`).
2. `rm -rf ~/Library/Containers/com.ryancolby.PilotMedicalGuardian/Data/tmp/PMGScreenshotStore`
   and, from 1.4.2 Debug builds, the screenshot settings suite:
   `rm ~/Library/Containers/com.ryancolby.PilotMedicalGuardian/Data/Library/Preferences/PMGScreenshotRun.plist`.
   Still diff a fresh `defaults export` of the real domain: StoreKit writes `SKTransactionUpdatesLastChecked` and
   `SK2PurchaseIntentUpdatesLastChecked` there itself, which no app setting can redirect (restore them as `<real>`).
3. 🚨 **Building `PMGMac` registers its Safari extension system-wide** and can break the one
   Ryan uses. Remove **only** the registrations your build created, attributing by
   **Timestamp**, and leave his alone. Full procedure: `GOTCHAS_MACOS.md §24`.

---

### 🚨 WHEN YOU REPLACE A SCREENSHOT, RE-READ ITS ALT TEXT (added 2026-08-28)

**Caught on the live site, after the refresh had already deployed.** Every image was swapped
correctly and verified byte-for-byte, and `faa-medical-duration.html` still described the new
picture as expiring **November 16, 2026** while the picture said **January 5, 2027**.

⚖️ **The mechanical checks could not see it.** File sizes matched, dimensions matched, all seven
assets returned 200 with the right byte counts, and every image rendered. **Nothing compares a
claim against the picture it describes** - the same blind spot as `GOTCHAS_CONTENT §17`.

⚠️ **It was the worst possible one to miss:** alt text feeds search, and that page carries the
largest share of this site's impressions.

⇒ **After swapping any screenshot, grep its alt text for anything SPECIFIC** - a date, a count, a
name, a value. Generic alt ("the time until the certificate expires") survives a refresh; a
hard-coded date does not. **Of 13 alt strings across the site, exactly one named a date, and that
was the one that broke.**

✅ **RESOLVED the same day** (`765ff3b`, Ryan's call): the alt no longer names a date, and a
sweep of the whole site took date-naming alt strings from 1 to 0. Re-measured 2026-08-28 after
the next refresh: still 0. The generic form survives a recapture; that is the whole point.

---

## 🚨 2026-08-28 (later) — THE ENTRY POINT DECIDES WHAT THE SCREEN SHOWS

The morning refresh captured `documents.png` through the **share button inside the Hypertension
SI detail**. That is a real screen, and it looked fine in isolation. It was also the wrong one:
three of the four record toggles were off, under a caption reading *"Bundle it into one PDF for
your AME."*

**It is not a default and it is not a bug.** `RecordsShareView` takes a `scopedSIProfile`, and
when it is non-nil it deliberately clears the certificate, medications and visits, because a
scoped share is about one condition:

```swift
if let scoped = scopedSIProfile {
    selectedSIIDs = [scoped.id]
    includeCert = false; includeMeds = false; includeVisits = false
} else {
    includeCert = currentCert != nil          // whole-record default: everything on
    includeMeds = !meds.isEmpty
    includeVisits = !visits.isEmpty
}
```

⇒ **Capture this screen from My Medical -> Share with my AME**, never from an SI detail.

**Three signals all said the same thing and none of them was a mechanical check:**
the July shot it replaced had all four on, the iPad shot uploaded to ASC the same morning had
all four on, and only this one did not. **A screenshot that disagrees with its own siblings is
the finding.** Sizes, dimensions, encoding and live byte-for-byte checks all passed.

📌 **The general rule, which is not specific to this screen:** when a view takes a parameter that
changes what it renders, the capture recipe has to name **which entry point**, not just which
screen. `si.png` and `documents.png` are the same `RecordsShareView` reached two ways.

⚖️ Also worth knowing: this screen is **Guardian Pro**, so it needs `compedPro` set. The gallery
does not label it as Pro, which matches what the shot it replaced did.

### 🖥️ And the Mac rule that came out of the same pass

**Do not publish a Mac screenshot you cannot prove is demo data.** The staged
`mac-medxpress.png` from 8/25 showed Atorvastatin 20 mg, Dr. Sarah Chen and Dr. Marcus Webb in
Reno NV. **None of that is in `DemoDataSeeder`**, which is Alex Rivers with Lisinopril, Vitamin
D3 and Dr. Smith, and the 8/28 handoff records that every Mac shot taken before that date showed
Ryan's real medical record. It was replaced rather than published.

⇒ **The check is one grep**: take a distinctive string from the shot and look for it in
`DemoDataSeeder.swift`. If it is not there, the shot is not demo data, whatever the commit
message says. On macOS the safe capture always runs with `-PMGScreenshotStore`.

### 2026-11-11: `documents.png` / `.webp` re-captured for iOS 2.3.8 (AME email field)

2.3.8 (live 11/11) adds "AME email (optional)" and the "Email isn't end-to-end encrypted..." caution under the AME name
on the My AME destination, so the old shot no longer matched the app. Re-captured from the 2.3.8 commit itself
(`b2cd3d31`, temporary detached worktree), on a FRESH iPhone 17 Pro simulator created for the shot and deleted after (the
shared booted simulator was left alone): iOS 27.0, light, status bar `--time 9:41` only, `-PMGSeedDemoData` once plus
`-compedPro YES`, onboarding skipped, My Medical > Share with my AME. AME name left blank: the demo data has no
favorite AME, so no real AME's name or email appears. Native 1206x2622 cropped to 1206x2620, webp q80, cache-buster
`?v=20261111`. Note the demo seed now gives 2 meds and 8 visits (repeat visits), not the 2 and 2 noted above.
