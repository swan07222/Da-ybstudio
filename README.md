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
and holds the local workspace. It uses the internet for one thing only, looking for its own new version, and that can be switched off. Blender is **not** inside: install Blender 5.3 apart, and
Studio finds it in its usual place (or choose `blender.exe` in the window). The fixing itself still happens in Blender through
the `model3d_studio` add-on, which Studio starts with its own settings and never installs into your Blender.

- **Files.** File > Open, or right-click a `.blend`, `.fbx`, `.ma` or `.mb` in Windows and choose **Open with Ybtianke Studio** (Windows 11:
  under *Show more options*; written by `app/installer.nsh`). The file is copied into `jobs/` as a shot and never changed itself. The
  original video (`.mp4`, `.mov`, `.mkv`, `.avi`, `.m4v`) is looked for beside it. One with another name is only offered, never taken
  silently; without a video the work can be exported but shows as **Not checked**. The video can be changed later. A file that was
  opened before, also from another place, asks whether to go on or to start a new copy.
- **Export** as `.blend` or FBX, and as `.ma`/`.mb` when Maya is on this PC (`in_blender/maya_convert.py`, run with its `mayapy`).
  Without Maya use FBX both ways. Skeletons, motion, meshes and cameras come across; Maya controls, constraints and materials may not.
- **Workspace** (`app/workspace/`). One PC is the owner and keeps the tasks in `workspace/`; the others search the
  local network (UDP 47809) or type its address, and join with the code (TCP 47810 to 47819). The owner's PC alone decides who has a
  task, and can keep one for a member, with a due date, an urgent mark and another title. Members work on a copy on their own PC and
  submit the checked ZIP; when the owner cannot be reached it waits and is sent later, and one that fails holds up no other. The owner
  accepts it or returns it with notes, and exports everything accepted. Each task keeps its history.
  - The traffic is encrypted (TLS with a key made from the join code, then with each member's own key). A PC that only pretends to be the
    owner's learns no code and no key. Whoever has the join code can join, so give it only to the people you work with.
  - A download that broke goes on where it stopped. The owner's PC is kept awake while the workspace is open.
  - Submitting from Blender: the window sends the work and writes `work/submit-result.json` (sending, waiting, sent or failed), which
    Blender shows. Work with unsaved changes is refused.
- A shot that comes again with other files is listed as another version. **Back up mine and use it** moves the present
  shot to `jobs/.previous`. Shots linked to a task are updated in the desktop app.
- **Help > Disk space** shows the size of each shot and the kept copies, restores or deletes a copy and clears what killed
  imports left. A shot removed from the list goes to `jobs/.previous`; only deleting a kept copy is for good.
- **Where things are.** The Studio folder is `Documents\Ybtianke Studio` (`jobs/`, `finished/`, `models/`, `workspace/`) and can be moved with
  Help > Move the Studio folder; not into OneDrive, which locks files while it syncs, and not when the desktop app is used too, which looks only in Documents. Big temporary files go to `%LOCALAPPDATA%\Ybtianke Studio\tmp`. A
  model removed from "My models" goes to `models/.trash`.
- **Automatic updates** (`app/studio/release.js`, `app/main/update.js`). 15 seconds after the start and every 6 hours Studio reads the notice at
  `updates` in [package.json](package.json), fetches a newer installer in the background and runs it silently when the window is closed, or
  at once with **Restart and update**. **Help > Update automatically** switches it off; **Check for updates** looks now. The notice must be
  signed with the key of the offline updates, and the file must match it, before anything is run. A download goes on where it broke; an
  installer that changed nothing twice is not run again by itself; a version for another Blender is only told of. Nothing about the person
  or their shots is sent, but the server sees the PC's network address, as with any download. Blender itself still never goes online.
- Going back a version writes `app/settings/stay.json`, so the window does not put the same version in again. After an update or going
  back Blender closes and the shot is opened again from the window.
- **Check this PC** and **Make help file** work without opening Blender. When it starts, Studio puts back tool files that are
  missing or have another size or time than the installer's; a file damaged without a change of either is found only by **Check this PC**.
- **Two programs change the tool's folder.** `app/studio/setup.js` puts in the version the installer brought, or repairs the same one;
  `addon/model3d_studio/update.py` (with `recovery.py`) installs a signed update from Blender. They share the layout: the version before is
  in `app/previous`, and `app/settings` and `app/previous` are never replaced. `.update-journal` belongs to `update.py`, and `setup.js` lets
  its `recover.py` finish first; `.update-old-previous` belongs to `setup.js`. Change the names in both, and run `test_update.py` and `app.test.js`.
- Studio has no USB hand-in any more. `upload.py` keeps those functions only for the desktop app, which still uses them.

```powershell
npm.cmd ci
npm.cmd run dist        # dist/setup/Ybtianke-Studio-Setup-<version>.exe
npm.cmd run test:packaged   # the built Studio really opens and shows its window
npm.cmd run test:app    # the window's logic and the workspace
```

### Publishing a new version

```powershell
npm.cmd run release                                                       # the next version
npm.cmd run release -- -Version 0.9.0 -NotesEn "New tools" -NotesZh "新工具"   # or a version of your choice
```

[release.ps1](release.ps1) publishes Studio on ybtianke.com, as the desktop and mobile apps are: it raises the version, commits **everything**
in this folder, pushes `main`, builds the installer, opens the built Studio to see that its window is not empty, signs `studio-release.json` with the update key, copies both to the server
(with the key in `../website/scripts`) and publishes them with the site's `app-release.js`. The version gets a git tag once it is out. A run
that failed can be repeated. Every Studio with automatic updates finds it within 6 hours; Studios older than 0.8.6 need the new installer
by hand once, from the site's download page. Release with this command, not with `release-all.ps1 -Only studio` of the website: that one puts
the installer on the download page without the signed notice, so installed Studios do not hear of it.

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

- **QC frames** navigate findings in order. Enable Alt+Shift+Left/Right or Alt+Shift+J/K in Help → Settings. Review notes can link a frame range. Batch floor previews require independent standard rigs and a shot without cuts.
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
  (closed pieces only, as the checker does) and shows the deepest frame. "Move the thing out" moves a thing that stands still,
  with what touches it, the shortest way along the floor so that no frame clips. "Move the person out on these frames" moves the
  person only where they clip, easing in and out. A hand or foot can be moved alone; with two people the other one moves.
- Floating: "Put feet on floor" is the blue button of the card and finds the surface under the feet (a step, a chair seat).
  A thing in the air (`object_floating`) goes down onto what is under it with "Put it on the surface".
- Out of place (`alignment_iou`): Fix → People → Move person on floor, with the video over the model: "Click the feet in the
  video", the arrows or the big circle move the person along the floor for the whole shot or from this frame on.

`tests/test_contact.py` makes each fault, fixes it and runs the client's checker before and after.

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
