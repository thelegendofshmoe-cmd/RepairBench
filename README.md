# RepairBench

Offline repair guide search for the workbench. Search for a device or part, then follow the disassembly and
reassembly steps with big photos, the tools and parts lists, and a link back to the guide on iFixit.
It runs on the workbench computer and works with no internet once the guides file is downloaded.

**On your phone, with no computer:** open <https://thelegendofshmoe-cmd.github.io/RepairBench/> in Chrome. See
[On your phone](#on-your-phone).

The guides come from [iFixit](https://www.ifixit.com). Kiwix, iFixit's partner for offline copies, packs them into a
single file: about 4 GB for English, last updated December 2026.

## Setup (Windows)

1. Install Python 3.11 or newer from <https://www.python.org/downloads/>. Tick **Add python.exe to PATH** in the installer.
2. Download this repo (green **Code** button, then **Download ZIP**) and unzip it somewhere, like `C:\RepairBench`.
3. Double-click **start_repairbench.bat**. The first start installs the one package it needs (`libzim`).
   A browser tab opens at <http://localhost:8765>. If Windows won't let it use port 8765, it picks the next free port,
   says which in the black window, and keeps using that one.
4. On the **Setup** page, press **Download the guides**. It's about 4 GB. You can pause, close RepairBench, or lose
   the connection, and it picks up where it left off next time.

Leave the black window open while you use RepairBench. Closing it stops RepairBench.

On Linux or macOS, run `./start_repairbench.sh` instead.

## Using it

- **Search:** type the device and the job, like `ps5 stick drift`, `MacBook Air battery` or `ribbon cable`, or tap
  one of the quick picks under the search box. Common bench shorthand like PS5, MBP and Joy-Con gets spelled out to
  match iFixit's titles. The filters above the results narrow them to guides, teardowns, a difficulty or your saved
  guides.
- **Home screen:** shows **Keep going** (guides you're partway through, with how far you got), **Saved guides**,
  **Opened lately** and **Finished**.
- **Guide view:** opens on an overview with the cover photo, difficulty, time, a progress bar and one big button to
  start or pick up where you left off. Right under it, **What you'll need for this job** lists the guide's tools and
  parts, so you can get them all out before step 1. Ticking them off is optional. Jot screw sizes or part numbers in
  **My notes**; it saves as you go. Steps show one at a time, big. **Next** marks a step done, and **Back**, the arrow
  keys, the space bar or a swipe move between steps. The list button at the top jumps to any step and shows which are
  done. Click a photo to fill the screen.
- **Your own photos and the screw map:** every step has **Add photo** (and the overview has one for "before you
  start"). On a phone it opens the camera. Tap your photo to open it full screen, then tap where each screw came out:
  a numbered pin drops there, and you can write what it was ("6.5 mm Phillips, black"). The small copy under the step
  shows the pins, so putting it back together is easy.
- **Put it back together:** once you've taken something apart, this goes through the guide's steps in reverse, last one
  first. Each step shows your own photos big, with every screw pin and what you wrote on it, and you tick a pin off as
  its screw goes back in. The guide's cautions stay on top. The step's own words still describe taking it apart, and
  the page says so. If you stopped partway, it can undo just the steps you did. It ends with a last check, which counts
  the pins you haven't ticked. It's on the guide's overview, at the end of the guide and in the options, and the home
  screen keeps your place.
- **Your own guides:** press **Write your own guide** on the home screen for a repair iFixit doesn't cover: a title,
  difficulty, tools, parts, and steps with photos and warnings. What you type is kept on that device until you save.
  Your guides come up in search with the rest, marked **My guide**, and everything else works on them too: progress,
  photos and pins, kid mode, reading out loud, Ask Buddy. **Edit this guide** is in the guide's options. If you move
  steps around, your progress and photos move with them.
- **Parts to buy** (the cart at the top of the home screen): one list of the parts you still need for every guide
  you're partway through. Two guides that need the same part share one line. Tick a part when you have it, there or in
  its guide, and share or copy the list to take to the store. To plan ahead, press **Add parts to my list** in a guide
  you haven't started.
- **Ask Buddy:** when Buddy is linked (see the Photo button below), the overview and every step have **Ask Buddy**.
  Type a question, or tap one of the suggestions, and Buddy answers on the workbench computer with that step's text in
  front of him. He waits his turn behind anything else he's doing. He can be wrong, so go by the guide when they differ.
- **Options (⋮ at the top):** all steps on one page, bigger or smaller text, **Keep the screen on** while a guide is
  open, **Read each step out loud**, **Hands-free** (say "next", "back", "repeat" or "stop"), kid mode, the original
  page and the guide on iFixit. Keeping the screen on and hands-free work on the workbench computer and on the secure
  `https://` address. Hands-free uses Chrome's speech service, so on Android it needs an internet connection; reading
  out loud doesn't.
- **Save** (the star) keeps a guide on the home screen. On the secure `https://` address it also keeps the guide and
  its photos on that phone, so it opens with no signal (the home screen marks it **No signal OK**). Removing the star
  frees that space again.
- **Repair log** (the page button at the top of the home screen): every guide you've worked on, with how far you got,
  your notes and your photos with their pins.
- **Every device sees the same:** progress, saved guides, ticks, notes and your photos are kept on the workbench
  computer (in `data/bench/`, which updates never touch), so you can start on the phone and carry on at the tower.
  Each device keeps its own copy too and sends its changes once it can reach the workbench computer again. If the
  same thing changed in two places, the newest change wins. Any device that can open RepairBench can change these,
  the same as it can use the Photo button; settings still change only on the workbench computer.
- **Original page** opens the guide as iFixit laid it out, including device pages with all their guides.

## Backups

Every night at 3, RepairBench copies your progress, notes, photos, repair log and own guides. If the computer was off
or asleep then, it does it a few minutes after it's back. A night when nothing changed makes no new copy. It keeps the
newest 14 copies, and one for each of the last 6 months. The guides file isn't copied, since it can be downloaded again.

**Copies start out in `data/backups`, on the same drive as the originals.** That helps when something gets deleted or
changed by mistake, but not when the drive dies. On Setup, under **Backups**, pick a folder on another drive or a USB
stick, or one that OneDrive or a similar app copies to the cloud. Two drive letters can still be two parts of one disk.
If a backup doesn't work, like when that drive isn't plugged in, the home screen says so and RepairBench tries again
every hour.

**To put a copy back,** open Setup on the workbench computer and press **Put back** next to it. Your things go back to how
they were then, anything you added since stays, and what's there now is copied first, so you can undo it. Your other
devices pick it up the next time they open RepairBench. On a new computer, install RepairBench, pick the same backup
folder on Setup, and the copies in it show up there.

## Newer guides

Kiwix puts out a new file from time to time. Once a month RepairBench checks Kiwix's list and, if there's a newer
file, shows **Download the newer file** on Setup. It never downloads on its own. When the new file is in,
RepairBench switches to it, and Setup offers to delete the older one.

## Letting Buddy (or another computer) search

On Setup, turn on **Share with other computers at home**, then restart RepairBench. Windows may ask whether to allow
it on your network: pick **Private networks**. Other computers can then use the read-only API at
`http://<workbench computer's address>:8765` (or the port Setup shows). Changes such as downloads and settings are only accepted on the
workbench computer itself. If RepairBench runs on the same computer as Buddy, Buddy's setting can simply be
`http://localhost:8765`.

### Over Tailscale

RepairBench listens on every network the computer is on once sharing is turned on, so a laptop or phone on the same
tailnet can open it from anywhere at the computer's Tailscale address (`100.x.x.x`) or its MagicDNS name (like
`http://buddy-tower:8765`). Setup and the startup window show the Tailscale address when Tailscale is running.
Tailscale marks its own network as private in Windows, so the **Private networks** answer above covers it. If the page
doesn't open over Tailscale, check that Tailscale is connected on both devices and that Windows Defender Firewall allows
Python on private networks.

| Call | What it gives |
| --- | --- |
| `GET /api/status` | whether a guides file is loaded, its date and size |
| `GET /api/search?q=ps5+controller&limit=5` | matching guides, yours first: title, path, difficulty, time, step count |
| `GET /api/guide?path=<path>` | one guide as JSON: tools, parts, and each step's text and photos |
| `GET /api/guide?path=<path>&format=text` | the same guide as plain text, for an assistant to read |

## The Photo button: what part is this?

When [Buddy](https://github.com/thelegendofshmoe-cmd/buddy) runs on the same computer, the search page gets a
**Photo** button. On a phone it opens the camera. Take a picture of a part or a device (with its label showing, if it
has one) and Buddy says what it is; the guides for it show underneath, with the searches it used as chips you can tap.

- Buddy links up by himself: he tells RepairBench his address on this computer and a key, and RepairBench only takes
  that from this computer. Setup shows whether it's linked.
- The photo goes to Buddy on this computer only and waits its turn behind whatever else he's doing. His picture model
  looks at it, and his optional label reader reads printed model numbers. Nothing is sent anywhere else.
- RepairBench searches its own offline file with Buddy's words, so the guides never go through an AI model and nothing
  learns from them (iFixit's terms don't allow AI training on their guides).
- Other computers can use the Photo button once sharing is on, the same as search. It changes nothing on this computer.

## Kid mode

Tap **Kid mode** at the top of the search page or a guide (tap it again, or **Grown-up view**, to go back). It works the
same on the workbench computer and on a phone. Kid mode shows:

- a "get ready" screen with a tools checklist to tick off, the new parts, and a reminder to keep a screw cup;
- one step per screen with big text, a progress bar, and the last photo fading into the new one;
- small moving icons for what the step asks for: unscrew, pry, unplug, peel, warm up, solder, lift out, clean, put back;
- a screw cup counter that adds up the screws each step takes out;
- a badge at the end, saved on that device, plus "Halfway there!" along the way.

**Get a grown-up** cards show on steps that mention lithium batteries being pried or removed, wall power (power
supplies, mains), parts that hold a charge (microwaves, CRTs, capacitors), heat (soldering, heat guns, iOpeners) and
sharp things (blades, picks, glass). iFixit's own cautions are shown too. Nothing is hidden or locked. The cards come
from the words in each guide, so they can miss something: they're a reminder, not a safety check.

## On your phone

The phone version needs no computer. The ways under it show the workbench computer's RepairBench on the phone, with
Buddy's buttons and shared progress, and need that computer on.

### The phone version: no computer needed

Open <https://thelegendofshmoe-cmd.github.io/RepairBench/> on an Android phone, in Chrome.

1. Tap the **⋮** menu, then **Add to Home screen**, then **Install**. Open RepairBench from its new icon.
2. Tap the gear, then **Download the guides**. It's about 4.3 GB, one time, so use Wi-Fi and leave the page open with the
   phone plugged in. If it stops, press **Carry on** and it picks up where it was.

After that it works with no signal. Search, the step view, your notes, photos, screw pins, kid mode, putting it back
together, your own guides, the parts list and the repair log all run on the phone.

- **What stays on the computer:** the **Photo** button and **Ask Buddy** (Buddy runs there), sharing progress between
  devices by itself, and the nightly backups.
- **Your progress, notes and photos stay on the phone.** Clearing Chrome's data for `thelegendofshmoe-cmd.github.io`
  erases them and the guides, along with what your other apps at that address keep. On the phone's Setup, **Save a
  copy** puts them all in one ZIP file, and **Open a copy** brings one in.
- **Bringing over what's on the computer:** zip RepairBench's `backups` folder (in `data`, unless you picked another),
  send it to the phone and press **Open a copy**. The other way round, unzip a copy from the phone into that folder, and
  the computer's Setup offers **Put back**.
- **Already have the guides file?** Setup can copy it in instead of downloading it: the same `ifixit_en_all_....zim` as
  in the computer's `data` folder.
- It updates itself from this repo, and offers newer guides when Kiwix has them. It never downloads guides by itself.

The app is in `docs/`, made from the computer version's own pages by `python phone/build.py`. Run that after changing
anything in `repairbench/static` or `phone`. The guides themselves aren't in this repo; each phone gets them from Kiwix.

### The workbench computer's RepairBench, on the phone

**As an installed app (best):** if Buddy runs on the same computer, press **Set up the secure address** on Buddy's
RepairBench card. Buddy asks Tailscale to give RepairBench an `https://` address on your tower's Tailscale name, like
`https://tower.tail1234.ts.net:8443/`. Open that on the phone in Chrome, tap the **⋮** menu, then **Install app**.
Chrome only installs web apps from an `https://` address, which is why the plain `http://` addresses below only make
a shortcut. Sharing with other computers at home doesn't need to be on for this.

**Reading from the computer that runs RepairBench:** on Setup, turn on **Share with other computers at home** and
restart RepairBench. On the phone, open the address Setup shows under **Use it on your phone** in Chrome: the home one
(like `http://192.168.1.50:8765`) on the home Wi-Fi, or the Tailscale one from anywhere Tailscale is on. Tap the **⋮** menu, then **Add to Home screen**. RepairBench then
has its own icon on the phone. The pages fit a phone screen, guides open one step at a time, and you swipe left or
right to move between steps. The workbench computer has to be on and running RepairBench, and settings can only be
changed on the workbench computer itself.

**In the Kiwix app instead:** install **Kiwix** from Google Play and give it the same guides file
(`ifixit_en_all_....zim` from RepairBench's `data` folder, about 4 GB, so it needs that much free space on the phone
or its SD card). Copy it over with a USB cable into the phone's `Android/media/org.kiwix.kiwixmobile/` folder, or pick
it with Kiwix's own file button and let Kiwix move it there. Kiwix shows iFixit's guides as they are on iFixit, without
RepairBench's step view.

## Automatic updates

RepairBench keeps its own code up to date from its GitHub repo. If the repo is public, that needs nothing from you.
If it's private, it needs a read-only GitHub token, saved once on this computer:

1. On GitHub, open **Settings > Developer settings > Personal access tokens > Fine-grained tokens** and press
   **Generate new token**.
2. Give it a name like "RepairBench updates" and pick the longest expiration offered.
3. Under **Repository access**, pick **Only select repositories** and choose **RepairBench**.
4. Under **Permissions > Repository permissions**, set **Contents** to **Read-only**. Leave everything else as it is.
5. Press **Generate token** and copy it.
6. Open RepairBench's **Setup** page, open **GitHub token (only if the repo is private)**, paste it and press **Save token**.

The token is kept in `.updates/token.json` in the RepairBench folder and is only sent to api.github.com. Don't paste
it anywhere else.

RepairBench checks a minute after it starts and then every 6 hours. When there's a new version it
downloads it, runs the tests on that copy first, and only installs it if they pass. It never changes `data/` (your
guides file and settings), `.venv/` or the token, and it leaves the `.bat` start files alone. Setup then shows
**Restart RepairBench now**. If the new version can't start, the previous one is put back by itself.

If you use a token and it expires, Setup says so: make a new one the same way and paste it in.

## Tests

Double-click `run_tests.bat` (after the first start), or run `python -m unittest discover -s tests`. The tests build
a tiny sample file, so they don't need the 4 GB download. The ones that compare the phone version with the computer
version also need Node 22 or newer, and are skipped without it.

## License of the guides

iFixit's guides are shared under [CC BY-NC-SA 3.0](https://www.ifixit.com/Info/Licensing): fine for personal,
non-commercial use with credit to iFixit and a link to each guide. RepairBench shows that credit on every page and
links each guide to its page on iFixit. iFixit's terms don't allow using the guides to train AI models, and
RepairBench doesn't. An assistant reading a guide to answer your question is a different thing from training.
