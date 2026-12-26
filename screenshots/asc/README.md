# App Store Connect screenshots

🚫 **NOT used by the website.** Nothing in `../` or any `.html` references these. They live here
only so they survive: they were captured in a session scratch directory that gets cleaned up, and
**App Store Connect keeps no local copy** - the live listing's screenshots exist only in ASC, so
there is nothing on this Mac to diff them against.

| file | size | where it goes |
|---|---|---|
| `ipad-13-home.png` | 2064 x 2752 | ASC, iPad 13-inch display, portrait |
| `mac-home.png` | 2880 x 1800 | ASC, macOS |
| `mac-home-raw-uncomposed.png` | 2382 x 1788 | not for upload - the raw window capture, kept so the Mac shot can be re-composed on a different background without re-running the capture |

**Captured 2026-08-28**, demo data only, per `../README.md`. The iPad capture is natively an
ASC-legal size and was uploaded unmodified. The Mac window is **2382 x 1788**, which is not an ASC
size, so it was scaled to 1620 tall and centred on a `#F2F4F7` canvas; padding it un-scaled would
have left **6px** top and bottom and read as clipped.

⚠️ **These are iPhone-shaped decisions away from the website set.** The site's gallery is
1206 x 2620 iPhone shots and these cannot substitute for them - different device, different aspect
ratio, and `index.html` hard-codes the iPhone dimensions.

---

## `mac-v2/` — restyled 2026-08-31

**Why:** the original `mac-home.png` treatment (window scaled to 1620 tall, centred on `#F2F4F7`)
was a fix for an illegal ASC image size, not a design. Next to competitors in Mac App Store search
results it read as unfinished. **Apple renders the first screenshot inline in search results, so
that image is the ad unit, not detail-page decoration.**

**Treatment:** deep navy gradient (`#061225` to `#0E2C52`) + radial brand glow + soft vignette;
window at 1732 x 1300 centred, two-layer realistic drop shadow, hairline edge highlight; SF Pro
eyebrow (letterspaced, `#7EADEB`) over a single-line SF Pro Semibold headline in white.

**Rebuild:** `python3 screenshots/asc/build-mac-v2.py` (Pillow + numpy, sources from `mac-raw/`).
Headlines live in the `SHOTS` list. The script asserts the headline cannot collide with the window,
and auto-shrinks type to keep every headline on one line so the set reads as a strip.

**Order:** ~~MedXPress leads, not Home~~ - **superseded 2026-09-05 by Ryan's order** (below). The
old rationale (MedXPress is a desktop form, so the desktop set should lead with it) is recorded here
because it was a real argument, not an oversight; it lost to reading the same story on every device.

⚠️ **Copy constraints these headlines respect:** descriptive only, never a fitness or pass/fail
verdict; no em dashes; "pilots" not "airline pilots"; and **nothing promising which documents a
given diagnosis needs** (that claim was retracted from the CACI screen on 8/12 and must not
reappear in marketing).

🚫 The originals in `mac/` and `mac-raw/` are untouched.

## `ipad-v2/` (8) and `iphone-v2/` (7) — 2026-08-31

Same design system as `mac-v2`, so all three platforms match: navy gradient, radial glow, vignette,
two-layer shadow, hairline edge, SF Pro eyebrow over a Semibold headline.

| set | canvas | sources |
|---|---|---|
| `ipad-v2/` | 2064 x 2752 | `asc/ipad/` (already an ASC-legal size) |
| `iphone-v2/` | **1290 x 2796** | `../*.png`, the 1206 x 2620 website set |

⚠️ **The iPhone website captures are 1206 x 2620, which is NOT an ASC-legal size.** They are composed
onto a 1290 x 2796 canvas rather than uploaded directly.
⚠️ **Screen captures have square corners; real devices do not.** Both mobile sets get their corners
rounded before compositing (iPad 92px, iPhone 116px) or the shot reads as a flat rectangle.
🚨 **Device geometry is locked per set to the worst-case headline height** (`fixed_lines`), so one
short headline cannot make its device render larger than the rest. That defect shipped in the first
pass: `07-documents` came out 1056x2296 while the other six were 1017x2210.

**Rebuild:** `python3 screenshots/asc/build-mobile-v2.py`. Same copy constraints as `mac-v2`.

## 2026-08-31 (second pass) — sizes corrected, dead space measured, stale files guarded

🚨 **THE FIRST iPhone SET WAS THE WRONG SIZE.** Built at `1290 x 2796` (iPhone **6.9"**), but the
listing's slot is iPhone **6.5"**, which ASC states must be `1242x2688 / 2688x1242 / 1284x2778 /
2778x1284`. ⇒ **`iphone-v2/` is now `1284 x 2778`**, and **`iphone-69-v2/` keeps `1290 x 2796`** for
the 6.9" slot. **Check which slot ASC is showing before uploading; the error names the sizes.**

📏 **Dead space was MEASURED, not eyeballed.** A first metric counted near-white pixels and was
useless, because a text screen on a white background scores 90%. The working metric is **ink extent**:
the fraction of the frame beyond the last row/column containing local contrast.
- **Trailing right band: 3-10% everywhere. There is no right-side dead space.**
- **Bottom band: `ipad/04-health.png` is 49% empty. Everything else is 5-8%** (normal chrome).
⇒ **`04-health` DROPPED** (its `05-health-bp` sibling shows the same screen populated at 5.8%).
⇒ Fixed safe bottom crops applied: **Mac 6%** (min measured 6.2%), **iPad 5%** (min measured 5.2%).
✅ Verified the Mac crop does **not** cut the "information and record-keeping tool, not medical
advice" line off Home, which sits above the last ink row.

📐 Devices enlarged in frame: Mac window **1732x1300 -> 2019x1424** (side margin 574 -> 430),
iPad **1614x2152 -> 1771x2243**.

🚨 **BOTH SCRIPTS NOW WIPE THEIR OUTPUT DIRECTORY FIRST.** Reordering the set (MedXPress moved to
lead) renamed files, and the old names survived: `mac-v2` held **9** files for a 7-shot set, `ipad-v2`
held **10**, each with a duplicate `01-home`/`02-medxpress-prep` pair from the pre-reorder run **and a
dropped shot still sitting there**. A directory listing looked fine at a glance and would have
uploaded a duplicated set. **A rename is a delete plus a create, and only the create had been running.**

---

## 2026-09-05 - ONE ORDER ON ALL FOUR SETS, AND TWO iPAD SHOTS RE-CAPTURED

**Order set by Ryan:** Home, MedXPress Prep, Item 18, Special Issuance, then certificate / Health /
FAA Reference. **All four sets are now the same seven shots in the same order with the same
headlines**, so a pilot comparing iPhone to iPad to Mac on the listing reads one story rather than
three. `mac-v2/` and the two iPhone sets were re-ordered first; `ipad-v2/` followed.

**`08-share-with-ame` dropped from the iPad set** to match the other three. Nothing is wrong with the
shot; it is the odd one out, and the raw is still in `ipad/`.

🚨 **THE iPAD RAWS WERE CAPTURED FROM THE WRONG PRESENTATION, AND ONLY LOOKING AT THEM CAUGHT IT.**
On iPad, reaching MedXPress Prep or Item 18 **from the Home card** presents a **form sheet**: a small
centred panel over a dimmed Home, roughly a third of the frame. Reaching the same screens from the
**My Records sidebar item** pushes them **full-width**. Same screens, same build, same data - one
renders legibly at listing size and the other does not, and the two most important slots after Home
were the sheet version. ⇒ **On iPad, drive to a screen through the sidebar, not through a Home card,
and look at the composed strip before calling a set done.** The framed set is the instrument here;
a raw that looks fine at full size can still be unreadable at the size Apple renders it.

⚖️ **The sheet is not always the wrong answer: `07-faa-reference` is a sheet and stays one**, because
FAA Reference **is** a search sheet on iPad - the sidebar item presents it. Checked, not assumed.

📐 **`03-medxpress-prep` re-captured** full-width, which also fixed the content: Ryan spec'd this slot
as **meds + visits**, and the Aug 28 raw was scrolled to a position where the **Item 18 block
dominated the frame** - duplicating slot 3. The full-width push fits Item 17 medications **and**
Item 19 visits complete in one viewport, which the sheet could not.

📐 **`09-item18` captured** (new file): 25 of 25 answered, **18h = Yes** with a written explanation,
which surfaces the teal **CACI pathway available** banner.

⚠️ **The container had been seeded twice** (4 medications, 4 visits, duplicate Lisinopril). Uninstall,
reinstall, launch once with `-PMGSeedDemoData` gives the clean `2 medications - 2 visits`. **A demo
seeder is not idempotent; check the counts on Home before capturing anything.**

✅ **The CACI banner in `03-item18` was checked against the 8/12 retraction and is NOT a reprint of it.**
The struck sentence was the paywall's *"walk in knowing exactly which documents your diagnosis needs"*,
retracted because it could not hold across 14 disposition tables that branch by sub-condition. The
banner fires **only on a confident single-worksheet match** and attributes the list to **the FAA's own
worksheet**; the non-confident branch renders the hedged *"N FAA CACI worksheets in this category -
tap to browse"* card instead (seen live on 18i). The split is deliberate, so the constraint above
still holds and this shot does not violate it.

---

## 🚨 WHEN A UI CHANGE MEANS THESE MUST BE RE-TAKEN (standing rule, Ryan 2026-09-05)

> ***"log for any UI changes to screen shot material that they need to be taken again for both iphone sizes,
> the ipad, and mac."*** ⇒ **If a change renders on any screen in the table below, re-capture and rebuild every
> affected set IN THE SAME PASS, and re-upload all four.** The tripwire lives in `CLAUDE.md`; this is the detail.

### The eight slots (order since 2026-11-13), and what is actually IN frame

### 2026-12-26: iOS 2.5.5 (85) / Mac 1.4.5 (50): slot 4 on iPad (the physician letter reads "Every exam")
From `med-link-ios` 4c9a1e9c (Debug, fresh iPad Pro 13" M5 sim on 27.2, `--time 2026-11-13T14:41:00.000Z`, `-PMGSeedDemoData -compedPro YES`,
notifications allowed so "Turn on reminders" is not in frame). Every iPad raw was retaken or read in the code and compared by pixel.
- **Changed, replaced:** iPad slot 4 only (`ipad/06-special-issuance.png` -> `ipad-v2/04-special-issuance.png`): "Annual" is now "Every exam".
- **Unchanged, kept:** iPad 1, 3, 5, 6, 8 (identical, or only the demo dates moved); 2 and 7 (no visible change in the code for this pilot);
  iPhone 6.9 and Duo inner (same screens; slot 4 there does not show the label, the slot 8 FAA text is word for word the live one).
  `build-mobile-v2.py` rebuilt every other file byte for byte.
- **Mac slot 4 not re-taken (Ryan 12/26: "Skip it"):** it still shows "Annual" twice. Re-take it the next time the Mac set is shot.

### 2026-12-04 — iOS 2.5.3 (83) / Mac 1.4.3 (48): slot 8 on iPhone only (FAA summary paragraphs)
From main `1eac8441` (Debug, fresh iPhone 17 sim on 27.2, `--time 9:41`, seeded once). FAA summaries now break into one
sentence per paragraph at display time, so the BP threshold body in iPhone slot 8 is 3 paragraphs; frame aligned to the old
top (title, Summary heading, full body, Source), so "View the FAA source" now sits just below the frame.
- **Changed:** `iphone-new/faa-reference.png` -> `iphone-69-v2/08-faa-reference.png` (uploaded set) and `iphone-v2/08`.
- **Unchanged, kept:** iPad slot 8 (search results sheet; sheet interior pixel-identical on the new build), Duo inner slot 8
  (Common questions list, no summary text), Mac slot 8 (Certificate Duration record, no summary body; not re-shot, Ryan
  12/4: "not much changed"), slot 4 on every set (no open Show more in any frame). Duo outer slot 8 shows the summary but
  is not an uploaded set, so it was not re-shot.

### 2026-11-30 — iOS 2.5.2 (82) / Mac 1.4.2 (47): Mac all 8, slot 3 on the four mobile sets, site hero + two Features images
From main `a7906cf0` / mac-companion `756f57ee` (Debug builds; the Mac one built as 1.4.99 into Xcode's own DerivedData).
- **Mac, all 8 changed:** buttons pass (grey secondary buttons, no icons in push buttons, one blue button per region, "..." on
  buttons that open windows; Prep bottom bar: regular instruction line, grey counts, Fill MedXPress the only blue), no empty
  band under the citation rail, darker CACI teal, demo street "123 Example St" on slot 1. Slot 8 now has the SIDEBAR row
  focused (blue) and the result row grey: with the result list focused its blue row drew the subtitle dark grey on blue and
  hid the icon (app bug, reported to the Hub), so that look was not used.
- **iPhone (6.9 + 6.5), iPad, Duo outer, Duo inner: slot 3 Item 18 changed** (FAA CACI Worksheet card title and icon now
  darker teal; on iPad the rest of the frame is pixel-identical). **Kept 2 and 4 on every set:** no CACI element in frame;
  a fresh capture differs only by date drift (243 days vs 255/251, SI due dates) and, on a fresh simulator, the "Turn on
  reminders" card (notification permission not asked yet; the card dates from 11/13, it is state, not new UI).
- Sims: fresh iPhone 17 (27.2) and iPhone Duo (27.1) created for the pass, iPad Pro 13" M5 `D87AD152` erased; `--time 9:41`
  (iPad `2026-11-13T14:41:00.000Z`), `-PMGSeedDemoData -compedPro YES -PMGHidePCRows YES` once.
- ⚠️ **Duo raws:** `simctl io <udid> screenshot --display=<port UUID>` (find the 1398x2034 outer and 2853x2007 inner ports
  with `simctl io <udid> enumerate`); some ports HANG, so wrap each try in `perl -e 'alarm 12; exec @ARGV' ...`. The
  simulator tool's own screenshot draws the camera cutout: never use it as a raw.
- ⚠️ **Mac capture notes:** the Share window opened in the background is not key; `Window > Share with AME/FAA` did not fix
  it, a background click on its empty title bar while the app was frontmost did. Keyboard focus (list selection blue vs grey)
  can only be moved with the app in the BACKGROUND on the same Space; a full-screen app in front blocks it.
- **Website (same claims, image refresh only):** `mac-medxpress.webp` (Features, from slot 1), the homepage hero
  `devices-home*.webp` (Mac + iPad + iPhone Home, 243 days on all three) and Features `home.webp` (243, to match the hero);
  cache keys `?v=20261130`. Alt text re-read: still accurate.
- **ASC: uploaded 11/30** (Ryan in chat: "You can upload there when done"), via the Media Manager. iOS 2.5.2: slot 3 replaced on
  iPhone with Dynamic Island (large display, `iphone-69-v2`), iPhone Duo (`duo-inner-v2`) and iPad 13" (`ipad-v2`); macOS 1.4.2:
  all 8 replaced. App previews, header asset and every text field untouched; nothing submitted. Old screenshots stay in the
  Asset Library. Media Manager tips: Remove asks for a confirm; an upload lands LAST; reorder with the keyboard (focus the
  tile, Space, one arrow per step with a pause between, Space), mouse drags do not register; the Mac upload field is
  re-created after every file, so look it up again before each upload.

### 2026-11-22 (later) — iOS 2.5.0 / Mac 1.4.0: demo AME renamed; slots 5 and 6 re-taken on all four sets, uploaded to ASC
From `inapp-fill-ios` 0abf287e / `inapp-fill-mac` cbfd1361 (Support; Ryan: "upload them to ASC", confirmed in this session).
The Share placeholder is now "e.g. Dr. Jane Doe, MD" and the demo certificate's AME is "Dr. Doe" (both were a real AME's name).
- **Changed, replaced:** slot 5 (iPhone and Duo inner: the PDF preview's AME line; iPad and Mac: the Share placeholder) and slot
  6 My Medical (AME row) on iPhone 6.9, iPad, Duo inner and Mac. **Unchanged:** slot 4 SI on every set (only a due date moved;
  the SI wording changes are in the antidepressant condition, not the hypertension one in the shot), slot 8 on iPhone
  (pixel-identical); iPad / Duo / Mac slot 8 re-checked on the round 3 final tips.
- Website `documents.webp`/`.png` (the Share sheet) re-encoded, `?v=20261122`.
- ⚠️ Not a screenshot, flagged: the public `ame-sample.pdf` still shows "AME: Dr. Patel".
- ⚠️ Sim state: after the earlier runs the iPhone and Duo sims drew the home-indicator pill in captures; a sim reboot cleared it.
  Check the bottom of a raw before baking.

### 2026-11-22 — In-app fill ("Fill MedXPress"): STAGED on branch `shots-inapp-fill`, NOT uploaded, NOT live (Ryan reviews the art)
Marketing's job (Ryan 11/22 via Support). Builds: `inapp-fill-ios` 81f63c0d and `inapp-fill-mac` 2c2196a3, Debug (the
project-level Debug configuration defines `PMG_INAPP_FILL`), same sims and setup as 11/20 (fresh install, `-PMGSeedDemoData`
once, `-compedPro YES`, `--time`). The FAA web view and the Share with AME screen appear in no shot.
- **Slot 1 MedXPress Prep, re-taken on iPhone, iPad, Duo inner, Mac.** iOS bar: Fill MedXPress (filled), Autofill on a
  PC, More ways to fill. Mac: "Ready to fill MedXPress" replaces the setup card; bar Share with AME/FAA, More Ways to Fill,
  Fill MedXPress (default). iPhone and Duo inner are scrolled so all four form rows (Items 1 to 19) clear the taller bar (the
  intro line sits under the title; on Duo inner the page title scrolls off). Headline unchanged, still true.
- ✅ **"Autofill on a PC" is SHOWN (Ryan 11/22: "Show it").** The live manifest has `windowsSetupLive: true` since 11/14, so
  store pilots see it; the 11/18 and 11/20 Prep shots hid it with `-PMGHidePCRows YES`. 🚫 From now on, capture WITHOUT
  `-PMGHidePCRows` (the flag only made sense before the Windows rows went live). The no-button variants were removed.
- **Also changed by this build, re-taken:** Mac slot 2 Home (toolbar "Fill MedXPress" instead of "Open MedXPress in Safari";
  What's next is now the CACI worksheet step, the autofill step is gone) and iPad slot 2 Home (What's next "Step 2 of 4",
  was "of 5"). iPhone and Duo inner Home don't show What's next: unchanged. Header asset unchanged (its Home prep card is
  identical; the drawn line "MedXPress, filled from your own records." still holds).
- 🔧 **iPad bottom trim 5% to 2%** (`build-mobile-v2.py`): 5% cut the new Prep bar in half. 2% still drops the home
  indicator; all 8 iPad images re-baked from the same raws so every device frame stays 1717 px wide. iPad slot 5 is only
  re-cropped (no new Share capture).
- Duo outer set NOT touched (not uploaded; its slot 1 now shows the old bar).
- Website: `medxpress.webp` and `mac-medxpress.webp` re-encoded, cache keys `?v=20261122`; iPhone alt text now ends "with the
  Fill MedXPress button pinned at the bottom" (it said "Open MedXPress in Safari", already stale since 11/18). Mac alt still
  accurate. Marketing stages the page copy on `inapp-fill-web`; these two index.html lines (624, 648) live here.
- Mac run: window brought forward with Ryan's OK (11/22). Seeder again set real `flyingPathway` = both; restored from a full
  export, diff = none. Extension list = /Applications only.

### 2026-11-20 — iOS re-checked against the review-fix build (`review-fixes-ios` 67eb5c7f, contains next-ios); STAGED, NOT uploaded
📦 **These ARE the release sets for iOS 2.4.2 (77) and Mac 1.3.1 (42).** The bumped tips (iOS `3538ef76` on main, Mac
`e14baed3` on mac-companion) differ from the captured code (67eb5c7f / 161878c0) only in MARKETING_VERSION,
CURRENT_PROJECT_VERSION and the ReleaseNotes version label, none of which appears in any slot (checked with git diff).
Ryan 11/20 thought nothing changed; every slot was captured fresh and compared with the 11/18 shot by two independent
judges per slot (one listing differences, one skeptic; date drift and small scroll offsets ignored). They agreed on all 24.
Same setup as 11/18 (same three sims, fresh install, seeded once, `--time`). Only slots that changed were replaced:
- **iPhone:** changed 1 Prep (new "MedXPress confirmation number" section on top, pushes Item 19 below the footer),
  3 Item 18 (explanation box shows all 4 lines), 4 SI ("Tap a row to set a due date or reminder."), 5 PDF preview (Contents
  order: Item 18 before Visits, W46), 6 My Medical (Next exam "Same as required (Class 1)"), 7 Health (60 to 160 scale, one
  combined BP FAA row, "Show all 4 readings"), 8 FAA Reference (heading "Summary of the FAA source", title "systolic and
  diastolic"). **Kept 2 Home.**
- **iPad:** changed 1 Prep, 2 Home (Explore the app above "How this app protects", Autofill row gone), 3 Item 18 (short intro),
  4 SI (down chevrons, footer), 5 Share sheet (title "Share with AME/FAA", "Preview", new "Special Issuance exam only" row),
  6 My Medical (class privilege rows + ICAO block on the card), 7 Health. **Kept 8 FAA Reference (identical).**
- **Duo inner:** changed 1 Prep, 4 SI, 6 My Medical, 7 Health, 8 FAA Reference (renamed starter question, new footer).
  **Kept 2 Home, 3 Item 18, 5 PDF preview** (the Contents line change is unreadable at this size).
- **Duo outer and header asset:** not touched (Duo outer is not uploaded; Home is unchanged).
- In-app wording on these slots is FINAL: W56, the S15 names and the 5a row were in the 11/19 wording batch Ryan approved
  ("Approve, keep OTC line", FEEDBACK.md 11/19). No re-takes for them.
- ✅ **Slot 8 headline flipped (Ryan 11/20 wording call): "FAA rules in plain words, with the source"**, replacing the
  quoted-words headline that W56 retracted. Changed together: `build-mobile-v2.py`, `build-mac-v2.py`, docs
  `LAUNCH_ASC_DRAFTS.md` table, and the index.html faa-reference alt text. Slot 8 re-baked on iphone-v2, iphone-69-v2,
  ipad-v2, duo-outer-v2, duo-inner-v2 (nothing else changed). `mac-v2/08` still carries the old headline until the Mac pass
  re-runs `build-mac-v2.py`. On iPhone and Duo outer "source" sits alone on line 2, as slots 1 and 7 already do with
  "down" and "threshold" (greedy wrap; balancing is Ryan's style call).
- Website staged (cache keys `?v=20261120`): medxpress, si, health, faa-reference, documents, basicmed. home.webp kept.
- ✅ **Mac set re-captured 11/20 from the final `review-fixes-mac` 161878c0** (Option A sidebar: normal rows; Application
  Details, Doctors and Turn On MedXPress Autofill gone from the sidebar; fit pass: tighter headings, one-line FAA status bar).
  All 8 slots, every raw checked for the active look (red close button). `-PMGStartLeaf item18` no longer exists in this build:
  slot 3 is reached by a sidebar click, then Tab moves focus so 18h draws in active blue (same for the Health metric row).
  slot 8 carries Ryan's new headline. Website `mac-medxpress.webp` re-encoded, cache key `?v=20261120` (the 11/18 miss is
  fixed); its alt text still matches the shot (Items 1 to 16 tab open), so it was not changed. Ryan's OK to bring the window
  forward (asked again 11/20). He went full screen once mid-pass; the window was put back and that slot re-taken.
  ⚠️ **Mac Debug + `-PMGSeedDemoData` writes REAL settings:** the seeder set `flyingPathway` = both and the Prep tab
  click set `medxpressPrepItem` (plus 2 StoreKit timestamps). Restored from a full `defaults export` taken before the run;
  diff = none after. Restore doubles with `defaults write <domain> <key> '<real>N</real>'` (`-float` truncates).
  Do the full export/diff every Mac pass, not just the five Pro/review keys.

### 2026-11-18 — STAGED on branch `shots-next-2x-1x` (NOT uploaded): next iOS 2.x / Mac 1.x polish pass
Builds: `next-ios` a14abea6 and `next-mac` c86f0b66, Debug, from detached worktrees. Same setup as 11/13 (fresh install,
`-PMGSeedDemoData` once, `-compedPro YES -PMGHidePCRows YES`, `--time 9:41`, iPad `2026-11-13T14:41:00.000Z`). Home now reads
255 days (date drift, not a UI change). "Changed" = the screen visibly differs from the 11/13 raw; "kept" = same apart from dates.
- **iPhone (iPhone 17 sim, 27.2):** changed 1 Prep (Item 18/19 icons), 2 Home (prep card icon, one-line counts), 3 Item 18
  (card icons), 4 SI (title truncates, new ... menu), 6 My Medical (darker caption gray only), 7 Health (one-color chart, row
  chevrons). Kept 5 (PDF preview; the PDF builder is untouched) and 8 (pixel-identical once a 33 px scroll offset is aligned).
- **iPad (iPad Pro 13" M5, 27.2): all 8 re-taken.** 7 changed (8500 "Import a saved application" row on Prep, sentence-case
  headings, Share rows reordered, small blue Connect, one-color chart). Slot 8 (FAA search sheet) is unchanged in the app but was
  re-taken so the set matches: the 27.2 runtime draws the app name in the iPad status bar and a full-height sidebar.
- **Duo (iPhone Duo sim E4C2CCC4, 27.1; poses set with the simulator tool, no Device Hub needed):** outer changed 1, 2, 3, 4, 6,
  7 (kept 5 and 8, same views as iPhone). Health now keeps its "Health" title bar while scrolled, so the BP card sits under it.
  **Inner: all 8 new in the 11/13 order** (first complete inner set since 10/16; slot 5 = PDF preview, legible at this width).
- **Mac (Debug, light, screenshot store, `-PMGStartLeaf` + background AX clicks, window brought forward per capture with Ryan's
  OK): all 8 changed.** Sidebar Find an AME icon (7 of 8), redesigned Prep, title-case buttons, "About This Screen",
  "Your authorization", Share window uses checkboxes. 18h row active blue (one Tab moved focus off the sidebar).
- **Header asset** rebuilt from `header/home-255-raw.png` (certificate-only on My Medical): 255 / expires Jul 31, 2027.
- Website images staged on the same branch: home, medxpress, si, health, documents, basicmed, mac-medxpress (cache keys
  `?v=20261118`). faa-reference and renewal-countdown unchanged. Headlines: all 8 still match their screens.

### 2026-11-13 — NEW ORDER, 8 slots: iPhone, iPad and Duo outer re-captured for iOS 2.4.0 (70)
Ryan 11/13 (UX review section 9 item 1): "autofill slot first and a Share with my AME slot 5, same order on every set".
Order: **1 MedXPress Prep · 2 Home · 3 Item 18 · 4 Special Issuance · 5 Share with my AME · 6 My Medical · 7 Health ·
8 FAA Reference** (ASC takes up to 10, so FAA Reference stays). Headlines are word for word the Mac set's (`build-mac-v2.py`);
the two new ones: slot 1 keeps "MEDXPRESS PREP / Your answers ready before you sit down", slot 5 is "SHARE WITH MY AME /
Your records in one PDF for your AME". `build-mobile-v2.py` now has one `SLOTS` list that every set zips against.
- **Build:** ux-fixes `96db082`, Debug, fresh install per sim, `-PMGSeedDemoData` once (Home read 2 medications, 8 visits,
  25 of 25, 260 days), `-compedPro YES -PMGHidePCRows YES`, `--time 9:41` (iPad `2026-11-13T14:41:00.000Z` = Fri Nov 13).
  ⚠️ `-PMGHidePCRows` is read per launch: a relaunch without it brings back "Want to autofill on a PC?" in the Prep bar.
- **iPhone** on the iPhone 17 sim (1206x2622, same as the 17 Pro). Slot 5 = the **Prepared for my AME** PDF preview (demo
  pilot). Its Prep bar reads "Open MedXPress in Safari" (that sim had the extension flag set); iPad and Duo read
  "Turn on MedXPress autofill". Both are real states.
- **iPad** (sidebar): slot 5 is the Share sheet with its record toggles; the PDF preview is a small card there and
  unreadable at listing size. FAA Reference is now a large sheet (search "How long is a first class medical").
  ⚠️ The iPad sim came up LANDSCAPE; the simulator tool's rotate needed several quarter turns before the capture read 2064x2752.
- **Duo outer** re-captured (all 8). 🚫 **Duo INNER NOT re-captured:** the sim boots closed and the open pose is set by hand
  in Device Hub; the inner display times out until it is opened. `duo-inner-v2/` is the OLD 7-shot set in the OLD order and
  the script now skips (does not wipe) any set missing a raw. Do not upload it; re-take after Ryan opens the pose.
- **Fresh-install chrome:** the old What's New sheet, the consent screen, "Lock your records" (Not now), the rating prompt
  and "Tell another pilot" after a PDF preview, and the reminders card on SI (Turn on reminders -> Allow).
- **Header asset** rebuilt from a new medical-only Home (`header/home-260-raw.png`: certificate-only chosen on My Medical, no
  seeder edit). The drawn copy follows the phone: **260 / expires Jul 31, 2027** (was 267 / Jun 30, 2027). Phone kept at the
  10/06 size, so it now ends higher (Home no longer has the logo above the card).
- 🚨 **Both scripts had `BASE` hard-coded to `~/pilot-medical-guardian-content`**, so running them from this worktree read
  and WIPED that checkout's sets. One run did (`ipad-v2/`), restored with `git checkout`. `BASE` is now the script's own folder.
- Sizes: `iphone-69-v2` 1290x2796 (the 6.9" box takes it; 1320x2868 is also legal, not used), `iphone-v2` 1284x2778,
  `ipad-v2` 2064x2752, `duo-outer-v2` 1398x2034; 8 files each.


### 2026-11-09 — Mac (all 7) + Duo slot 2 re-captured for iOS 2.3.7 (67) / Mac 1.2.8 (32)
Ryan: My Records in MedXPress order (Application Details, Medications, Item 18 Answers, Doctor Visits). The Mac sidebar is in
every Mac shot, so all seven `mac-raw/` were re-taken (Debug 1.2.8 (32), `-PMGScreenshotStore -PMGSeedDemoData
-NSRequiresAquaSystemAppearance YES -compedPro YES`, stale temp store deleted first, window brought forward ~1.5 s per
capture with `screencapture -x -o -l`; window now 2278x1784). Demo data now shows 8 visits (seeder change 11/08).
Duo slot 2 (pending since 11/07) captured on PMG-Duo with **`-PMGHidePCRows YES`** (a Debug build shows the Windows /
Send to a computer rows otherwise), Item 17 tab. iPhone/iPad sets unchanged (the iPad sidebar lists tabs only).
⚠️ Known drift: the other six Duo shots (10/16) and iPad shots 1, 3-7 (10/27) still show the pre-11/01 sidebar label
"Share with my AME"; slot 2 now says "Share with AME/FAA".

### 2026-10-27 — iPhone and iPad sets re-captured for iOS 2.3.4 (all seven slots)

The 10/26-27 visual pass (status chips, larger section headers, 42pt countdown), the MedXPress Prep footer's new
**Share with my AME** button, and the SI **Requirements** timeline changed every slot. iPhone 17 Pro and iPad Pro 13"
sims, fresh install of the 2.3.4 build, seeded once (Home read 2 medications, 2 visits, 246 days), Pro via the launch
argument `-compedPro YES` (argument domain, nothing persisted), `--time 9:41` (iPad `2026-10-09T13:41:00.000Z`).
- **Slot 4 framing changed:** iPhone frames the authorization dates + the new Requirements timeline + Notes; iPad is the
  top of the SI screen, which now includes Requirements. Headline unchanged ("See what you sent and what is open").
- **iPhone slot 2:** the taller footer (two buttons) hides the "2 medications recorded" caption; both rows still show.
- **iPad slot 1:** the fifth "Ways PMG protects" row now falls just below the frame (taller section spacing). Kept the
  top-of-Home framing.
- **Fresh-install chrome to clear first:** iPhone shows the old 2.3 What's New sheet; iPad shows the intro, the consent
  screen and the "Lock your records" card (Not now); both ask for notifications on My Medical.
- **Duo outer + inner re-taken the same day** (`duo-outer-v2/`, `duo-inner-v2/`): PMG-Duo, fresh install, seeded once, 9:41.
  Outer and inner Prep slots scroll so both medications clear the two-button footer; both SI slots frame Your
  Authorization + Requirements. ⚠️ Device Hub windows are invisible to the background (AX) tools and its pose
  buttons refused automated clicks ("could not verify which document"), so Ryan set the open pose by hand.
- **Mac re-taken the same day** (`mac-v2/`, Ryan's OK to bring the window forward): `mac-companion` 1.2.4 Debug from a
  worktree, test store DELETED then `-PMGSeedDemoData` once, `-PMGForceLight`, `-compedPro YES` (launch argument),
  `screencapture -l <window> -o` after `open <debug .app>` so every raw is the ACTIVE look (close button reads red).
  The capture caught a real defect: the Prep footer cut "Open MedXPress in Safari" (fixed `mac-companion`, see git log,
  ships after 1.2.4 (19)). Prefs unchanged, store deleted, extension list = baseline.
- **Not done in this pass:** the
  header asset (its own medical-only capture; "267", "Class 1 medical" and the expiry are drawn by
  `build-header-asset.py`, and Home no longer shows "Class 1 medical"), and the website gallery (held until 2.3.4 /
  1.2.4 are live: new UI on the site before release would show features the store build does not have).

⚠️ **ASC can hang on one upload (10/27, Face ID box slot 6):** the file was valid (same format as its siblings). A re-saved copy with identical pixels under a new name went straight through.

### 2026-10-16 — iPhone Duo: two new sets (`duo-outer-v2/`, `duo-inner-v2/`)

ASC's iPhone Duo slot takes **outer 1398x2034** and **inner 2853x2007** (or the rotated sizes), required from April 2027 for
builds on the iOS 27.1 SDK (`APP_STORE_APPROVAL.md` #7). Same seven slots, order and headlines. Raws in `duo-outer/` and
`duo-inner/`, captured on the `PMG-Duo` simulator (iOS 27.1) with `simctl io <udid> screenshot --display=<UUID>`
(`simctl io <udid> enumerate` lists the two framebuffers by size), demo data seeded once, `compedPro` set for the run and
removed after, `--time 9:41`. Poses are set by hand in Xcode 27's Device Hub (it replaced Simulator.app): outer = closed;
inner = fully open and WIDE, which shows the sidebar layout. Inner FAA Reference is a sheet, as on iPad; everything else is
reached through the sidebar. The captures do not draw the outer camera dot, same as iPhone captures omit the Island.
⚠️ The simulator tool's taps are in POINTS of the live display (inner 951x669): divide the 2853-px capture by 3.
`build-mobile-v2.py` builds both; the iPhone and iPad outputs came back byte-identical. 📌 This is now a FIFTH and SIXTH
set: a change to any slot screen re-captures these too.

### 2026-10-14 — slot 3 (Item 18) re-captured on all four sets for iOS 2.3.2 / Mac 1.2.2

18h = Yes now shows a **"1 FAA table for this question / Hypertension FAQs"** card under the CACI banner (FAA disposition
tables, app `6e5f4c0d` / `f13989c2`), so the 10/9 Item 18 raws no longer matched the build. Re-taken with the same framing:
iPhone 17 Pro (`iphone-new/item18.png`, `--time 9:41`), iPad Pro 13" via the sidebar (`asc/ipad/09-item18.png`; the iPad status
bar shows the DATE, so it was pinned with `--time "2026-10-09T13:41:00.000Z"` to keep "Fri Oct 9" like its siblings; a
non-millisecond ISO string is rejected), Mac 1.2.2 Debug (`asc/mac-raw/04-item18.png`, test store seeded once, light mode).
⚠️ **A background Mac window renders INACTIVE** (gray traffic lights, gray progress bar, dimmed sidebar): `screencapture -l`
works off-Space but captured the inactive look, so the window was brought forward for ~2 s (Ryan's OK) and captured active;
the selected 18h row then draws in the active blue. Both scripts re-run: only the three `03-item18.png` outputs changed in the
mobile sets, and `mac-v2/03-item18.png` in the Mac set. Mac settings restored, test store deleted, extension list = baseline.

### 2026-10-09 — end-of-month demo expiry, re-captured (iPad all 7, iPhone 6 of 7)

`DemoDataSeeder` (app `ea7b678d` / `cf59dfc3`) now computes the certificate expiry from a mid-month exam ~4 months back
with `RenewalCalculator`, so the demo reads **Jun 30, 2027** (when run in Oct 2026), matching the header asset. Before,
it stored `days(130)`: a mid-month date on Home, and on the Mac certificate slot "through Jan 5, 2027" beside its own
"Class 1 privileges Jan 31, 2027". The SI authorization now runs 2 years from the exam (it must outlive the certificate,
or Home shows the SI date instead), and the SI item due date sits outside Home's 60-day "SI item due" window (inside it,
the card pushes the fifth "Ways PMG protects" row off the iPad Home slot).
- **iPad, all seven re-taken**: five of the Aug 28 raws carried a green charging battery and cell bars. Slot 4 is now the
  top of the SI screen (Share with my AME, About, Your Authorization, checklist in one frame).
- **iPhone, six re-taken** on the iPhone 17 Pro (the 9/05 iPhone Air sim is gone; `home.png` was already 17 Pro). The
  9/05 raws read 11:52 / 11:58 / 11:59; all seven now read 9:41.
- **iPhone slot 2 changed shape**: the MedXPress confirmation-number section now sits between the autofill rows and Item
  17, so autofill and the medication list no longer fit one frame. Shipped: scrolled to confirmation number + Item 17
  medications + Open MedXPress (Ryan 10/9: "Your call"; kept, since his 9/05 call was to lead with medications. The alternative keeps the autofill rows and loses the medications).
- **Mac, all seven re-taken the same day** (Ryan: "Ok lets do the mac"), in his own account with `-PMGScreenshotStore`
  (`lsof` showed only `tmp/PMGScreenshotStore/screenshots.store`), not a second user account. Three traps, in order:
  ⚠️ **the temp store SURVIVES between sessions** (an earlier session never deleted it), so `-PMGSeedDemoData` stacked a
  second set: 8 medications. Delete `Data/tmp/PMGScreenshotStore` BEFORE seeding, not only after. ⚠️ **His Mac runs Dark
  mode**: `-AppleInterfaceStyle Light` did nothing; **`-NSRequiresAquaSystemAppearance YES`** forced light for this app only
  (never change his system setting). ⚖️ The sidebar now renders `#EDEDED` where the August raws read `#FAFAFA`, active
  window or not, so all seven were re-taken rather than three, or the strip would disagree with itself.
  `compedPro` set for the session (DEBUG-only, `EntitlementManager.compOverride`) and restored to `0`. Safari extension:
  the build's `.appex` displaced the `/Applications` 1.2.1 entry; `pluginkit -r` on ours brought his back and the list
  matched the pre-build baseline exactly; then `lsregister -u` and the build deleted.
- **Website refreshed with it** (Mac shot leads the hero): `hero-mac` / `hero-ipad` / `hero-iphone` / `home` from these
  raws plus a fresh iPhone 17 Pro Home (264), same sizes as before. The Mac hero alt had re-acquired "130 days ...
  January 5, 2027" in the 9/02 redesign; made generic again (the 8/28 rule).

**Ask "does my change render here?" - not "did I touch a screenshot file."**

| # | screen | what is visibly in frame, i.e. what a change would break |
|---|---|---|
| 1 | **MedXPress Prep** | the intro sentence (form order, you submit on the FAA's site) · **The form** list: Items 1 to 16, Item 17, Item 18, Item 19 rows with their subtitles and status chips (`All entered`, `2 listed`, `All answered`, `8 listed`) · iPhone: **Share with my AME** row · the pinned bar: **Open MedXPress in Safari** / **Turn on MedXPress autofill** and **More ways to fill** *(iPad also shows Find an AME, the confirmation-number row and How this works)* |
| 2 | **Home** | days-remaining countdown + class + expiry date · BasicMed course and CMEC cards · the **MedXPress prep** summary line (`N medications - N visits - N of 25 Item 18 answers`) · **What's next** step card · the **"Ways PMG protects your medical"** list, all five rows and their subtitles · the not-advice footer |
| 3 | **Item 18 / Medical History** | the intro card wording · the `N of 25 answered` ring · **Mark all remaining as No** · the lettered question rows and Yes/No controls · the **Explanation** label and field · the teal **CACI pathway available** banner and its sentence |
| 4 | **Special Issuance** (`Hypertension on medication`) | **Share with my AME** button · About rows · **Your Authorization** fields (Status, Path, issued, expires, next documentation due) and their helper line · **Requirements Checklist** rows, their done/not-done state, `What the FAA asks for`, `In your FAA letter?`, Add document, reminder chips |
| 5 | **Share with my AME** | iPhone/Duo: the **Prepared for my AME** PDF preview (pilot name, contents line, certificate, Item 17, Item 18 Yes answers, the not-advice footnote) and **Share to your email app** · iPad: the Share sheet, **My AME / The FAA by mail** selector, AME name/email fields, record toggles with counts |
| 6 | **My Medical** | Certificate / BasicMed / Both selector · `Expires in about N months` · certificate class, exam date, AME, next exam · **Update your certificate** row · privilege-duration rows and their CFR citations *(Mac slot shows these; iPhone shows the upper half)* |
| 7 | **Health** | the Blood Pressure chart, **both AME Guide reference lines and their labels** · the citation footer (`FAA Guide for Aviation Medical Examiners, Item 55`) and its `Citation checked` date · the reading rows |
| 8 | **FAA Reference** | the search field placeholder · **Common questions** list *(iPad/iPhone sheet)* · the FAA Threshold card · the **What the FAA says** quotation · the **Source** block, `Last verified` date and `View the FAA source` link |

⚖️ **THE EYEBROW AND HEADLINE ARE BAKED INTO THE COMPOSED IMAGE.** Renaming a tab, a section or a feature
invalidates the art even when the screen is pixel-identical. **Copy changes count as UI changes here.**

🚨 **Slot 6 and 7 are the FAA-content slots and they age on their own.** A CDN publish can move a quoted
sentence, a threshold or a `Last verified` date **with no build at all** - and the screenshot keeps showing the
old one. ⇒ **A content publish that changes displayed FAA text is a re-capture trigger, same as a UI change.**

### Capture -> output map (one capture can feed two slots)

| capture into | rebuilds | script | canvas |
|---|---|---|---|
| `screenshots/iphone-new/` | **`iphone-v2/` AND `iphone-69-v2/`** | `build-mobile-v2.py` | 1284x2778 and 1290x2796 |
| `asc/ipad/` | `ipad-v2/` | `build-mobile-v2.py` | 2064x2752 |
| `asc/mac-raw/` | `mac-v2/` | `build-mac-v2.py` | 2880x1800 |
| `asc/duo-outer/` | `duo-outer-v2/` | `build-mobile-v2.py` | 1398x2034 |
| `asc/duo-inner/` | `duo-inner-v2/` | `build-mobile-v2.py` | 2853x2007 |

✅ **The two iPhone sizes do NOT need separate captures** - one raw directory, two canvases, one script run.
📌 **2026-10-27: ASC shows TWO iPhone boxes again** on the 2.3.4 page: "iPhone with Dynamic Island (large display)" (takes 1290x2796, upload `iphone-69-v2/`) and "iPhone with Face ID (large display)" (takes 1284x2778, upload `iphone-v2/`; it still held the 9/05 set). Upload both. 📌 ~~But they are separate ASC slots and BOTH must be re-uploaded.~~ **2026-10-14: ASC now has one "iPhone with Dynamic Island (large display)" box (6.5"/6.7"/6.9") taking 1290x2796; it rejects 1284x2778. Upload `iphone-69-v2/` only; the medium-display (6.1"/6.3") box borrows it.**
✅ Both scripts **wipe their output directory first**, because a reorder renames files and stale names survived
a run once and would have shipped a duplicated set.

### The traps that cost time on 2026-09-05, in the order they bite

1. **🚨 On iPad, reach a screen through the SIDEBAR, not a Home card.** The Home card *presents* a form sheet, a
   small centred panel over a dimmed Home taking about a third of the frame; My Records *pushes* the same screen
   full-width. **Same build, same data, one is unreadable at listing size.** ⚖️ Not universal: `07-faa-reference`
   is a sheet because FAA Reference genuinely is one on iPad. **Check which, do not assume.**
2. **🚨 Look at the COMPOSED STRIP before calling a set done.** A raw that looks fine at full size can be
   illegible once framed. The sheet-vs-push defect was invisible in the raws and obvious in the strip.
3. **⚠️ Seed ONCE.** The demo seeder is not idempotent - a double run gave 4 medications and 4 visits with a
   duplicate Lisinopril. **Read the counts off Home before capturing.** Uninstall, reinstall, launch once with
   `-PMGSeedDemoData`. 🚫 Do not pass the flag again on a relaunch. (iOS 2.5.2 / Mac 1.4.2 Debug builds on: the seeding
   launch empties the screenshot store first, so a re-seed replaces rather than stacks; relaunch with
   `-PMGScreenshotStore`, never with no flag, which opens the real store. See `screenshots/README.md`.)
4. **⚠️ Pin the status bar with `--time` ONLY.** Also overriding battery/cellular put a **green charging battery
   in one shot out of seven**. **Crop the status-bar strip and stack it against a sibling** before believing it
   matches. Clear the override when done.
5. **📐 iPhone cannot fit medications AND doctor visits in one frame.** Item 18 sits between Item 17 and Item 19
   and runs ~500pt on its own, against a ~750pt screen. **One or the other.** Current slot 2 leads with
   medications, which was Ryan's call 2026-09-05. Mac and iPad fit both.
