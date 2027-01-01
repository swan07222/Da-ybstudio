# Ybtianke Offline Studio

A portable Windows tool for offline taskers: a Blender add-on in a bundled Blender 5.3 that turns a starter .blend into a checked
ZIP, using the client's packer and checker unchanged. The spec is [docs/spec/build-prompt.md](docs/spec/build-prompt.md).

The Ybtianke desktop app lives in its own repository, [Da-desktop-app](https://github.com/swan07222/Da-desktop-app). Its installer
carries the build made here, and looks for this folder next to its own (or in `YBSTUDIO_DIR`). The client's skills are read from
`../website/tools` ([pins.json](pins.json)).

## Folders

- `addon/model3d_studio/`: the Blender add-on. The modules at the top level are what Studio is without a screen (shots, checks, storage,
  updates, the help file) and mostly need no Blender; `studio.py`, the window and the desktop app use them too.
  - `flow/`: what happens when: opening, preparing, saving and closing a shot, and the work that runs beside the window.
  - `work/`: the tools used on an open shot: poses, room, camera, fixes with a preview, looking for problems.
  - `scene/`: measuring and changing the people, things and camera of a shot. `picture/`: what is drawn and dragged in the 3D view.
  - `ui/`: the panels and buttons. `texts/`: every word on the screen, Chinese and English (problem cards: `cards.json`).
  - `in_blender/`: programs that run in a Blender (or Maya) of their own, for converting and rendering.
- `app/`: the Ybtianke Studio window (Electron). `main/` is the main process, with one file in `main/handlers/` for each subject the page
  asks about; `studio/` the Studio folder, Blender and `studio.py`; `workspace/` the shared workspace; `window/` the page itself;
  `common/` what they share.
- `template/`: the Blender app template that starts the add-on. `shared/packcheck.py`: pack and check. `studio.py`: the commands without panels.
- `library/`, `guide/`: made by `library-src/` and `guide-src/`. `docs/`: the spec, the registers and the field checks.
- `tests/`: `test_*.py` and `*.test.js`. A `*_in_blender.py` is run inside Blender by the test or program its first line names; what these
  share is in `blender_side.py`, and `blender_runs.py` starts the ones without a window.

## The Studio app

`app/` is Ybtianke Studio's own window (Electron). It opens Blender and Maya files, starts Blender to fix them, exports the result
and holds the local workspace. By itself it uses the internet for one thing only, looking for its own new version, and that can be
switched off. Blender is **not** inside: **Get Blender 5.3** opens the installer on blender.org in the browser, and Studio finds Blender in
its usual place (or choose `blender.exe` in the window). The fixing itself still happens in Blender through the `model3d_studio` add-on,
which Studio starts with its own settings and never installs into your Blender. Closing Studio leaves Blender open with the work in it
(`app/studio/running.js` starts it on its own); Studio finds it again when it starts.

- **The list** says what to do next: **Waiting for you** at the side (returned, ready to submit, to be looked at, finished and not exported),
  what to fix first in a shot that did not pass, and which shot is open in Blender and how far its check is. The heartbeat
  `tmp/studio-status.json` tells the window; `app/main/watch.js` passes changes on.
- **Settings** (File > Settings, Ctrl+,): text size (also Ctrl with +, − and 0), language, automatic updates, checking submitted work by
  itself, and where the Studio folder is. They are kept in `app/settings/window.json`.
- **Files.** File > Open, or right-click a `.blend`, `.fbx`, `.ma` or `.mb` in Windows and choose **Open with Ybtianke Studio** (Windows 11:
  under *Show more options*; written by `app/installer.nsh`). The file is copied into `jobs/` as a shot and never changed itself. The
  original video (`.mp4`, `.mov`, `.mkv`, `.avi`, `.m4v`) is looked for beside it. One with another name is only offered, never taken
  silently; without a video the work can be exported but shows as **Not checked**. The video can be changed later. A file that was
  opened before, also from another place, asks whether to go on or to start a new copy. Files dropped on an owner's window can be opened
  or added as tasks: it asks.
- **Sideways videos.** Phones store an upright video lying down, with a mark to turn it. The checker reads the picture as it is stored, so
  Studio makes an upright copy (`setup_scene.turned`, `files.take_video`) and says so, in the window and on **Prepare**. The person's file is
  not changed. A sideways video inside a shot ZIP stays as it is: the ZIP is the client's. **Prepare** says that the coordinator has to know.
- **Export** as `.blend` or FBX, and as `.ma`/`.mb` when Maya is on this PC (`in_blender/maya_convert.py`, run with its `mayapy`).
  Without Maya use FBX both ways. Skeletons, motion, meshes and cameras come across; Maya controls, constraints and materials may not.
  The name ends in `-fixed` when the work passed the final check, else in `-edited`. A shot with changes not saved in Blender is not
  exported: it asks to save them first. What was exported is remembered, so **Export all finished** can take only what is new.
- **Workspace** (`app/workspace/`). One PC is the owner and keeps the tasks in `workspace/`; the others search the
  local network (UDP 47809) or type its address, and join with the code (TCP 47810 to 47819); **Copy invitation** puts both on the
  clipboard. Tasks are made from files, shot ZIPs (every shot in one is a task) and folders. The owner's PC alone decides who has a
  task, and can keep one for a member, with what to do, a due date, an urgent mark and another title. Members work on a copy on their own
  PC and submit the checked ZIP; when the owner cannot be reached it waits and is sent later, and one that fails holds up no other. The
  owner accepts it or returns it with notes, and exports everything accepted. Each task keeps its history.
  - The owner's PC does the final check on submitted work once more by itself, one after another with low priority, while nothing the person
    started is in the way (`session.checkNext`). A submission that was not touched since its return asks before it is sent again.
  - The PCs may have different versions of Studio: what a newer one sends besides is optional and an older one ignores it (`protocol.js`).
  - **Workspace > Back up workspace** copies `workspace/` to a folder of choice (`app/workspace/backup.js`), and **Open a workspace from a
    backup** goes on with it on this PC; the one that was there is kept as `workspace-before…`. A backup holds the join code and keys.
  - The traffic is encrypted (TLS with a key made from the join code, then with each member's own key). A PC that only pretends to be the
    owner's is not told the code or any key; from what a joining PC sends it could only try to guess the code, which would take years of
    computing. Whoever has the join code can join, so give it only to the people you work with; when it may have become known, remove a
    member, which makes a new one.
  - A download that broke goes on where it stopped with **Download again**. The owner's PC is kept awake while the workspace is open.
  - In Blender a task shows what to do, its due date and the urgent mark at the top (`work/workspace.json`). Submitted work opens read only
    (`look` in `open.json` and `studio-status.json`). The taskbar button blinks when a shot the window asked for is open and Blender is behind.
  - Submitting from Blender: the window sends the work and writes `work/submit-result.json` (sending, waiting, sent or failed), which
    Blender shows. Work with unsaved changes is refused.
- A shot that comes again with other files is listed as another version. **Back up mine and use it** moves the present
  shot to `jobs/.previous`. Shots linked to a task are updated in the desktop app.
- **Help > Disk space** shows the size of each shot and the kept copies, restores or deletes a copy and clears what killed
  imports left. A shot removed from the list goes to `jobs/.previous`; only deleting a kept copy is for good.
- **Where things are.** The Studio folder is `Documents\Ybtianke Studio` (`jobs/`, `finished/`, `models/`, `workspace/`) and can be moved with
  File > Settings > Move the folder; not into OneDrive, which locks files while it syncs, and not when the desktop app is used too, which
  looks only in Documents. Big temporary files go to `%LOCALAPPDATA%\Ybtianke Studio\tmp`. A model removed from "My models" goes to
  `models/.trash`.
- **Automatic updates** (`app/studio/release.js`, `app/main/update.js`). 15 seconds after the start and every 4 hours Studio reads the notice at
  `updates` in [package.json](package.json), fetches a newer installer in the background and runs it silently when the window is closed, or
  at once with **Restart and update**. While Blender is open the new tool files wait until it is closed. A notice can name the hours over which the version reaches the PCs, each at its own time
  (`turnOf`), so a mistake can be put right before everyone has it; **Help > Check for updates** does not wait. File > Settings switches
  automatic updates off. The notice must be
  signed with the key of the offline updates, and the file must match it, before anything is run. A download goes on where it broke; an
  installer that changed nothing twice is not run again by itself; installers that did their work are deleted; a version for another Blender is only told of. Nothing about the person
  or their shots is sent, but the server sees the PC's network address, as with any download. Blender itself still never goes online.
- **Help > Go back to …** changes to the version in `app/previous` and forth again (`setup.goBack`), also when the tool here cannot start.
  It writes `app/settings/stay.json`, so the window does not put the same version in again. After an update or going back Blender closes and
  the shot is opened again from the window.
- **Check this PC** and **Make help file** work without opening Blender. When it starts, Studio puts back tool files that are
  missing or have another size or time than the installer's; a file damaged without a change of either is found only by **Check this PC**.
- **Three programs change the tool's folder.** `app/studio/setup.js` puts in the version the installer brought, or repairs the same one;
  `addon/model3d_studio/update.py` (with `recovery.py`) installs a signed update from Blender; and the desktop app, where it is used, puts in
  the version its own installer brought (`backend/studio/install.js` in Da-desktop-app). They share the layout: the version before is
  in `app/previous`, and `app/settings` and `app/previous` are never replaced. `.update-journal` belongs to `update.py`, and `setup.js` lets
  its `recover.py` finish first; `.update-old-previous` belongs to `setup.js`. The desktop app has the swap done by `update.py` itself and
  keeps a copy of it, with the same journal, only for a Studio that cannot; it also writes `settings/bundled.json` and reads `stay.json`.
  Change the names in all three, and run `test_update.py`, `app.test.js` and the desktop app's tests.
- Studio has no USB hand-in any more. `upload.py` keeps those functions only for the desktop app, which still uses them.

```powershell
npm.cmd ci
npm.cmd run dist        # dist/setup/Ybtianke-Studio-Setup-<version>.exe
npm.cmd run test:packaged   # the built Studio really opens and shows its window
npm.cmd run test:app    # the window's logic and the workspace
```

### Publishing a new version

```powershell
npm.cmd run release -- -Try                                               # build and run every test; nothing is committed or published
npm.cmd run release                                                       # the next version
npm.cmd run release -- -Version 0.9.0 -NotesEn "New tools" -NotesZh "新工具"   # or a version of your choice
```

[release.ps1](release.ps1) publishes Studio on ybtianke.com, as the desktop and mobile apps are: it raises the version, commits **everything**
in this folder, builds the installer and the tool with a Blender of its own, and runs every test on them, also opening the built Studio to
see that its window is not empty. New files that git does not know yet are not taken silently: it names them and stops before anything is
changed, until they are removed, ignored or allowed with `-IncludeNew`. The commit is made before the tests, because the build records the
commit it was made from, so a run that fails leaves a "Release" commit here, not on GitHub. Only when all of them pass it signs `studio-release.json` with the update key, pushes `main`, copies both
to the server (with the key in `../website/scripts`) and publishes them with the site's `app-release.js`. The version gets a git tag once it
is out. A run that failed can be repeated. The Studios with automatic updates take it one after another over a day (`-Hours 48` for longer,
`-Hours 0` for all at their next look, which is within 4 hours); to stop a bad version, publish a newer one. Studios 0.8.6 and 0.8.7 do not
know these hours yet: whatever they find next, all of them take within 6 hours (up to 0.8.9 they look that often). Studios older than 0.8.6 need the new installer by hand once,
from the site's download page. Release with this command, not with `release-all.ps1 -Only studio` of the website: that one puts the installer
on the download page without the signed notice, so installed Studios do not hear of it.

### Signing the installer

The installer is **not signed**: there is no code signing certificate here, so Windows SmartScreen warns and names no publisher. With a
certificate in a `.pfx` file, give it to electron-builder in the environment of that one build; nothing in the project has to change:

```powershell
$env:CSC_LINK = 'D:\safe\ybtianke.pfx'    # or the file as base64
$env:CSC_KEY_PASSWORD = Read-Host 'Certificate password'
npm.cmd run dist
Remove-Item Env:CSC_LINK, Env:CSC_KEY_PASSWORD
Get-AuthenticodeSignature dist\setup\*.exe    # Status must be Valid
```

Never commit the certificate or its password. This is another key than the one for offline updates below.

Raise `bundleRevision` in [package.json](package.json) for every build that changes the tool under the same version, or PCs that
already have that version keep their old files. The older portable folder with Blender inside is still built by
`python build.py --zip`, which the tests use.

## Studio 0.8.4

- **Frames with a problem** are listed, folded, in the card of the problem. Enable Alt+Shift+Left/Right or Alt+Shift+J/K in Help → Settings to go through all of them. Each request of the reviewer has a tick and, when it names frames or a time, a **Go to** button; the chain button links other frames. Batch floor previews require independent standard rigs and a shot without cuts.
- **People → Advanced → Inspect motion** measures the chosen frame range. Peak foot clearance, near-floor movement, penetration, wrist and body acceleration, distance to a selected mesh and frame evaluation time are advisory. Select a suggested range to jump and set the editing interval. Review up to six intervals per scan. Compare the flagged frames with the original and rescan after edits.
  - Sliding requires two consecutive steps above 1 cm per frame within 2 cm of the same support. The scan compensates for rigid platform movement. It flags foot penetration beyond 1 cm.
  - Select a solid mesh for hand, chest and hip probes. A release means a hand moved beyond 5 cm after two frames within 2 cm. These estimates sample rig points and assume outward-facing surfaces. Check the video for intentional releases and occlusion.
- **Camera → Framing** highlights a possible mismatch when removing one unique landmark would make the others agree. Remove individual points and review the fit before applying it.
- Saving a rewritten scene withdraws its previous approval. A save without changes can skip writing. Run Final check before delivery. Desktop handoff marks use the approved ZIP digest.
- **Earlier saves → Back up now** retries a snapshot. New snapshots have a SHA-256 file beside each save. Keep these together when copying jobs. A damaged snapshot with a mismatched digest is refused before replacement. Older saves without a digest still open.

## Build

    python build.py [--zip] [--update]

- Inputs and their hashes are in `pins.json`; a wrong hash stops the build. Nothing is downloaded.
- `shared/packcheck.py` is the pack-and-check module (first written for the website's packing kit).
- `--zip` writes `dist/<version>/Ybtianke-Offline-Studio-<version>.zip` (about 490 MB), the folder taskers get.
- `--update` writes `dist/<version>/studio-update-<version>.zip` (a few MB): the add-on, skills, guide and other small parts, never Blender
  or FFmpeg. It is signed with `private/studio-signing/update-key.secret` (outside this repository).

The version is in `package.json`.

## Signing key for offline updates

`E:\Developing\Model3D\private\studio-signing\update-key.secret` (Ed25519, hex; or set `MODEL3D_UPDATE_KEY`) signs updates. It is not committed and never goes into the tool; the tool holds only the
public half (`PUBLIC_KEY` in `addon/model3d_studio/update.py`). Keep a copy somewhere safe: without it, tools already handed out
can take no more updates and taskers need the whole new ZIP. If it leaks, anyone could make an update the tool accepts.

An update is accepted only when the signature is good, every file has the signed hash, it is for the same Blender and FFmpeg, and
it is newer. The version before stays in `app/previous` ("Go back" under Help, or `studio.bat go-back`). 0.5.0 is the first
version that can take updates. The original 0.5.0 updater does not accept the new library folder.

## Moving to 0.7.0

Extract the full ZIP into a new folder. Close Blender and keep the previous installation as a backup.
Use the full 0.7.0 ZIP for the new launcher and recovery support. Copy jobs (including work), models and finished into the new installation. Leave app/settings in the old folder. Opening a migrated job preserves its working scene and notes and repeats preparation. Previous check records are backed up in work/imported-state.json. Run a fresh full check
for older results before uploading. Identify → Fix → Finish separates the quick check and previews
from the final render and ZIP verification. When a returned shot conflicts with local work, back up the entire
existing shot folder outside jobs before importing the replacement.

## Repair and handoff

See the [140-item implementation register](docs/recommendations.md) and [field checks](docs/field-checks.md).
In Identify, inspect preparation warnings before changing a pose. In Fix, expand Precision, Contact, Timing
or Framing as needed. Use the selected frame range, review both boundaries and discard unwanted previews.
The Windows file lock protects supplied files during editing. A native save over a protected path can fail.
Keep changes in the working copy. An automatic check cannot confirm visual alignment.

Use the following coordinator commands from the extracted installation. Save the shot and close Studio first.

    studio.bat queue PACKAGE
    studio.bat run-queue
    studio.bat review-sheet PACKAGE
    studio.bat handoff

Queue captures a prepared job's saved revision and hashes of both inputs. Requeue to replace a stale entry.
One worker processes the local queue. Missing, busy or changed jobs stay queued. A completed check with
findings leaves the queue for manual work. Check the visual review in Studio before submitting a queued ZIP.
The printable HTML compares the previous automatic repair with the current save at the last marked repair frame.
Without that backup it compares the starter with the saved work. It contains local images and notes.
Only verified client archives appear in handoff/verified.csv. Superseded ZIPs move to jobs/PACKAGE/work/archive.
Local upload marks do not confirm website acceptance.

Optional editing time in Help starts disabled each session. The local summary in app/settings/effort.json
counts consecutive interactions within 30 seconds and resets across background work. Delete that file with Studio
closed to clear the history. No telemetry is sent.

## Ready-made models

`library/` (248 grey models on eleven shelves, from furniture and things held in the hand to street, shop and building parts, with a picture and the size
in metres of each) is made by

    dist/<version>/Ybtianke-Offline-Studio/app/blender/blender.exe -b --factory-startup --python library-src/make_library.py

Every model is built there from simple solids, so nothing of anyone else is redistributed, and each must be a closed mesh (the
script stops otherwise): the client's checker only sees clipping inside closed pieces. In Fix → Room → Ready-made models a
tasker places one with a click on the floor or on what is under the mouse (on a 5 cm grid; Shift places freely), then moves,
turns, scales (the round handle at the top corner) or stretches it with the handles. "My models" holds their own: a .blend, .obj, .fbx, .glb, .gltf or .stl file is read in a scene of
its own (scripts never run) and only one plain grey mesh is kept, in `models/` beside `jobs/`. It never goes into a release.

On the first start (no `practised` in `app/settings/studio.json`) the guided practice opens by itself; `use.py OUT --stop first`
tests that. The UI walkthroughs use a temporary installation with fresh settings and a sample job.

## Clipping, floating and a person out of place

`addon/model3d_studio/scene/contact_fixes.py` has the fixes for the client's three most common complaints. Each is a preview like
the other fixes; nothing is kept until the tasker presses Keep, and Ctrl+Z undoes it.

- Clipping (`penetration`): Fix → People → Body inside a thing measures, frame by frame, how deep the body is inside the thing
  (closed pieces only; when there are none, the page says that it could not be measured) and shows the deepest frame. "Move the thing out" moves a thing that stands still,
  with what touches it, the shortest way along the floor so that no frame clips. "Move the person out on these frames" moves the
  person only where they clip, easing in and out. A hand or foot can be moved alone; with two people the other one moves.
- Floating: "Put feet on floor" is the blue button of the card and finds the surface under the feet (a step, a chair seat).
  A thing in the air (`object_floating`) goes down onto what is under it with "Put it on the surface".
- Out of place (`alignment_iou`): Fix → People → Move person on floor, with the video over the model: "Click the feet in the
  video", the arrows or the big circle move the person along the floor for the whole shot or from this frame on.

`tests/test_contact.py` makes each fault, fixes it and runs the client's checker before and after.

## What the tools in Blender keep to

Each of these was broken once and has a test in a real Blender (`test_measured`, `test_by_hand`, `test_room_by_hand`, `test_panels`).

- **Only the frames that were named change.** A saved pose leaves the movement between the other poses as it was (`pose_keys.py`; bones that
  turn by Euler angles are changed to quaternions when the shot is prepared). Smoothing stops at a camera cut. A walk ends there, and the
  poses after it only move along, up to the next cut. Nothing is kept on a frame outside the shot.
- **The floor** under somebody is the nearest level surface that faces up, not the underside of a slab (`ground.py`). Where the floor ends,
  the last correction goes on, up to a cut, so that nobody jumps, and the card says on how many frames. With several people, whoever needs
  nothing is left alone.
- **What Studio says is what it did:** the largest move, not one of several; "could not be measured" for a model that is not closed. A camera
  jump is spread until the checker lets it pass.
- **Ctrl+Z takes back the last edit and only that.** Left, Right and the ruler of the timeline make no step; a camera number is a step at once.
- **A preview that is not kept** gives From, To and the playhead back.
- **A change is made on the frame that was in the picture when it began:** taking a circle stops whatever plays. A circle that may not be taken
  says why.
- **The circles leave the person to be seen:** somebody who is small in the picture has smaller ones (`picture_gizmos._size`), which are still
  taken from 12 px away. An elbow or a knee has a circle only near the mouse, or when it or its hand or foot is the chosen part.
- **The list of keys is there whenever it is asked for** (Keys, or H): in a narrow picture its long lines are broken, in a low one the last
  rows are left out. It never covers its own button (`picture_draw._draw_legend`).
- **The video beside the camera view keeps its size** over a save and an undo; Blender itself would show it in its full size, or not at all
  (`look.hold_video`, `look.link_video`). With camera cuts it stands behind every camera the cuts name (`flow.video_cameras`).
- **A pinned hand or foot stays in one place** on every frame until it is let go. The picture marks the place, with a line to it where the hand
  or foot is elsewhere, and its button stands over the tools. It can be turned, not dragged.
- **With camera cuts, choosing a camera counts up to the next cut** (its marker names the camera from then on). The other cuts keep theirs.
- **What stands on what is measured once** for all things together (`props.Standing`), however many there are.
- **A tool works on what was chosen.** The object of a problem is used only by the buttons of its card. The problem that was open stays the one
  worked on (`model.in_hand`) in the picture, the ranges and the keys.
- **A thing made of parts is one thing:** what hangs on a common object moves, turns, stands, is copied and removed with it (`scene_tools.things`).
  It has the name a person would use, from the library or from the words of its name in the file (`work.thing_names`).
- **The circles of a thing and of a whole person stay in reach:** in a near shot the foot of the one and the feet of the other are often below
  the picture. While something of them is in sight, these circles wait at the edge of the view, with a line towards their own spot
  (`picture_gizmos._in_reach`). A drag there is as if that spot itself were held, and a thing keeps its height, because what is under it outside
  the view nobody sees.
- **What a person or a camera hangs on is no thing of the room** (`scene_tools.holders`): it is not chosen, moved or removed. Files from other
  programs often have everything under one object.
- **A reviewer's requests are work.** They count in what is left, and Studio asks before Final check and before submitting while one is open.
- **What must be fixed is a problem;** everything else is a suggestion, a note or something to look at, and is not counted.

## Guide

`guide/` (HTML in both languages, with pictures of the practice shot) is made by

    python tests/screens.py OUT
    python tests/use.py T_L --tools --lang L          for L in zh, en
    python tests/use.py U_L --stop work --lang L      for L in zh, en
    python guide-src/make_guide.py OUT --tools zh=T_zh en=T_en --ux zh=U_zh en=U_en

After a change of the words only, or of the version, `python guide-src/make_guide.py` makes the pages again with the pictures that are
there. `tests/test_guide.py` fails when the guide names a button that is not on the screen, uses a retired name or is not made again.

## Tests

    python tests/run.py [--full]          unit tests in the built folder's Python (--full adds real checks, about 15 minutes)
    python tests/use.py OUT [--tools]     the tool used as a tasker does, in real Blender (--stop first: a new PC; --stop files: the File menu)
    python tests/screens.py OUT           pictures of every page

GitHub runs the parts that need no Blender (`.github/workflows/check.yml`): ruff, the window and workspace tests, and the text, card and
guide tests. Everything else needs the built folder and is run here.
