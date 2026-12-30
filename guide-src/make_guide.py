"""Make the guide: python guide-src/make_guide.py [SCREENS --tools zh=DIR en=DIR --ux zh=DIR en=DIR]
SCREENS: the folder tests/screens.py wrote; --tools: the folders of `tests/use.py OUT --tools --lang L`;
--ux: the folders of `tests/use.py OUT --stop work --lang L` (the practice shot). Without them only the text is made again, with
the pictures that are there.
Refresh the desktop examples separately with npm run test:ui -- --pictures.
Writes guide/guide-zh.html, guide/guide-en.html and guide/pics/*.jpg. The pages use nothing from the internet. Pictures are of
the practice shot only, never of a real one. Words in quotes are names on the screen: tests/test_guide.py looks them up."""

import argparse
import html
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / 'guide'

# (picture: ('screens' or 'tools', name with {L} for the language), zh, en); a None picture is text only
SECTIONS = [
    (
        '开始之前',
        'Before you start',
        [
            (
                None,
                '安装 Ybtianke Studio。这台电脑还没有 Blender 5.3 时，点“下载 Blender 5.3”：浏览器会从 blender.org 下载它的安装程序（约 380 MB），装好后 Studio 会自己找到它。Blender 装在别的位置时，点“选择 blender.exe”。修改和检查不需要互联网，只有这次下载和自动更新会用到。',
                'Install Ybtianke Studio. If Blender 5.3 is not on this PC yet, press “Get Blender 5.3”: your browser downloads its installer from blender.org (about 380 MB), and Studio finds it by itself once it is installed. If Blender is somewhere else, press “Choose blender.exe”. Fixing and checking work offline; only this download and automatic updates use the internet.',
            ),
            (
                ('window', 'studio'),
                '从开始菜单打开 Ybtianke Studio。这个窗口管理你的文件和工作区；修改在 Blender 里进行，由 Studio 打开。“等你处理”列出接下来要做的，例如退回来的、可以提交的、已完成还没有导出的，点一下就到那里。第一次打开时 Studio 要做准备，请等它完成。',
                'Open Ybtianke Studio from the Start menu. Manage files and tasks here. Studio opens Blender for editing. “Waiting for you” lists what to do next, such as work that was returned, is ready to submit, or is finished and not exported; click a line to go there. Setup may take a moment the first time.',
            ),
            (
                None,
                '你的镜头放在文档里的 Ybtianke Studio 文件夹，请至少留出 5 GB 空间。这个文件夹最好不要放在 OneDrive 里：同步会锁住文件。可以在“文件 > 设置…”里点“移动文件夹…”换到别的磁盘；旧文件夹会留着，确认没问题后再自己删除。如果你也用 Ybtianke 桌面应用，请不要移动。',
                'Your shots are kept in the Ybtianke Studio folder in Documents. Keep at least 5 GB free. That folder is better not in OneDrive, because syncing locks files. In “File > Settings…”, “Move the folder…” puts it on another disk; the old folder is left for you to delete once all is well. If you also use the Ybtianke desktop app, do not move it.',
            ),
            (
                None,
                '第一次使用？做“五分钟练习”：改好一个悬空的人，再检查。练习不会影响真正的镜头。',
                'Try the “Five-minute practice” to correct a floating pose and check the sample shot. Your own shots stay untouched.',
            ),
            (
                None,
                'Studio 窗口和 Blender 都有中文和英文：点上方的地球图标换语言。窗口的“设置”里可以调整文字大小，也可以按 Ctrl 加 + 或 − 放大、缩小，按 Ctrl 加 0 回到正常大小。窗口上方的太阳或月亮图标可以换成浅色或深色，Blender 会一起变；“设置”里还可以选“跟随 Windows”。',
                'The Studio window and Blender both work in Chinese and English: click the globe at the top. “Settings” in the window has the text size; Ctrl with + or − also makes the words larger or smaller, and Ctrl with 0 brings back the normal size. The sun or moon at the top of the window switches between light and dark, for Blender too; “Settings” also has “Same as Windows”.',
            ),
        ],
    ),
    (
        '打开文件',
        'Open a file',
        [
            (
                None,
                '在 Studio 窗口点“打开文件”，选择 Blender（.blend）、FBX 或 Maya（.ma、.mb）文件或镜头 ZIP。也可以在 Windows 里右键点文件，选“用 Ybtianke Studio 打开”（Windows 11 在“显示更多选项”里）。原文件不会被改动：你改的是副本。',
                'Press “Open file” in the Studio window and choose a Blender (.blend), FBX or Maya (.ma, .mb) file or a shot ZIP. You can also right-click the file in Windows and choose “Open with Ybtianke Studio” (on Windows 11 under “Show more options”). Studio creates a working copy and keeps your original intact.',
            ),
            (
                ('screens', '{L}-1-choose'),
                '在 Blender 里也可以用“文件”菜单打开、导出和关闭文件，“最近的文件”列在右边。右边顶部的提示栏会提示下一步操作，或显示当前工具名称。',
                'In Blender, the “File” menu opens, exports and closes files too, and “Recent files” are on the right. The bar at the top of the side panel shows the next step or the name of the current tool.',
            ),
            (
                None,
                'Studio 会在文件旁边找原片视频（.mp4、.mov、.mkv、.avi、.m4v）。名字不一样时，它只会问你是不是那一个，不会自己决定。没有原片也可以修改和导出，但不能做最终检查，会显示“未检查”。以后可以点“添加原片视频…”补上。手机拍的竖屏视频常常是横着存的；Studio 会用一份转正的副本，你的文件没有改动。',
                'Studio looks for the original video beside the file (.mp4, .mov, .mkv, .avi, .m4v). If its name is different, Studio only asks whether it is the right one and never decides by itself. Without a video you can still fix and export, but there is no final check and the work shows as “Not checked”. Add it later with “Add the original video…”. Phones often store an upright video sideways; Studio then uses an upright copy, and your file is not changed.',
            ),
            (
                ('window', 'library'),
                '按 Ctrl+F 搜索文件或任务，输入名称即可筛选。使用“排序”调整顺序。双击一行就能打开。“更多”菜单里可以更换原片或移除镜头。没有通过检查的镜头，列表里会写出先改什么；在 Blender 里检查时，这里会显示进度。',
                'Press Ctrl+F to find files or tasks by name. Use “Sort” to change their order. Double-click a line to open it. Open “More” to replace an existing video or remove a shot. A shot that did not pass says what to fix first, and one that is being checked in Blender shows how far it is.',
            ),
            (
                None,
                '同一个文件再打开一次时，Studio 会问你：接着做，还是另外新建一份。原来的工作不会丢。',
                'If Studio recognizes a file, choose whether to resume your edits or start a new copy. Studio keeps your earlier work.',
            ),
            (
                None,
                '同一镜头来了另一个版本时，列表里会显示。点“备份并换用”后，你原来的镜头会留一份备份，可以恢复。',
                'When another version of a shot comes, the list shows it. “Back up mine and use it” keeps your present shot as a copy that you can restore.',
            ),
            (
                None,
                '直接打开 .ma 和 .mb 需要这台电脑装有 Maya。没有 Maya 时，请在 Maya 里导出 FBX，再打开 FBX。骨架、动作、网格和相机会保留；Maya 自己的控制器、约束和材质不一定能保留。',
                "Opening .ma and .mb directly needs Maya on this PC. Without it, export FBX from Maya and open that. Skeletons, motion, meshes and cameras come across; Maya's own controls, constraints and materials may not.",
            ),
        ],
    ),
    (
        '1 识别',
        '1 Identify',
        [
            (
                ('screens', '{L}-2-question'),
                '工具自动检查画面尺寸和速度、原片、相机、地面和人物。描边的人是谁？在下面写出他在原片里的样子，例如：穿红大衣的男人。',
                'Studio checks the resolution, frame rate, video, camera, floor and people automatically. Who is the outlined person? Describe them as seen in the video, for example: man in the red coat.',
            ),
            (
                ('screens', '{L}-2-answered'),
                '每个人都写好后，点“保存并查找问题”。',
                'When everyone has a name, press “Save and find problems”.',
            ),
        ],
    ),
    (
        '要改的地方',
        'What to fix',
        [
            (
                ('ux', '3-found-first'),
                '镜头大部分已经做好，所以工具先在几秒钟内找出还要改的地方。每个问题一张卡片：突出显示的按钮是安全的修改，会先给你预览。“带我去看”跳到那一帧并靠近一些，整个人仍在画面里，问题的位置会闪黄色的圈；“看整个画面”可以缩回。卡片里还列出有问题的帧，点数字就跳过去。',
                'Each problem has a card. Press the highlighted button to preview a fix. “Show me” goes to the frame and moves closer, with the whole person still in view; a yellow ring marks the place. “Whole picture” goes back. The card also lists the frames with the problem: click a number to go to that frame.',
            ),
            (
                None,
                '改过以后点“查找问题”再找一次。它不渲染画面，也不生成 ZIP，所以很快；它不能代替最终检查。',
                'After each change, press “Find problems” to scan the shot again. You still need to run the final check before submitting.',
            ),
            (
                ('screens', '{L}-7-asked-problem'),
                '返修的镜头，“审核员的要求”里每条要求占一行。写了帧数的，点一下就跳到那些帧；没写的，可以自己关联几帧。做好一条勾一条。没有打勾的要求算还没做完，最终检查和提交之前，Studio 会先问你。',
                'If a reviewer sent the shot back, “What the reviewer asked for” has a row for each request. When it names frames, one click goes there; when it does not, you can link the frames yourself. Tick a request when it is done. Requests without a tick count as work left, and Studio asks about them before the final check and before you submit.',
            ),
            (
                None,
                '工作区的任务，右边最上面的“要做”写着负责人要你做什么、截止日期，以及是否优先。',
                'For a task of a workspace, “To do” at the top of the right side shows what the owner wrote, the due date and whether it is urgent.',
            ),
            (
                None,
                '去上一个或下一个问题帧的快捷键，在“帮助”的“设置”里打开。',
                'Keys for the previous and next problem frame are turned on in “Help” under “Settings”.',
            ),
        ],
    ),
    (
        '2 修改',
        '2 Fix',
        [
            (
                ('ux', '3-work'),
                '先选择要修改的内容。点“人物”调整姿势，点“场景”移动物体，点“相机”调整取景。时间线上标出了需要检查的帧。',
                'Choose “People” to adjust a pose, “Room” to move objects or “Camera” to change the framing. The timeline highlights the frames to check.',
            ),
            (
                ('ux', '3-guided-preview'),
                '每个自动修改都先预览。时间线上标出要改的整段。点第一帧、问题帧或最后一帧，在同一帧切换“改之前”和“改之后”。满意就点“保留并重新检查”，不满意点“不要”。',
                'Automatic fixes start with a preview. Check the highlighted frames on the timeline and switch between “Before” and “After”. Choose “Keep and recheck” to apply the change or “Do not keep it” to discard it.',
            ),
            (
                ('ux', '3-side-by-side'),
                '上方“并排对比”：左边是原片，右边是相机画面，始终是同一帧。拖动时间线或播放，就能逐帧对比。再点一次回到一个画面。',
                '“Side by side” at the top: the original video on the left, the camera view on the right, always on the same frame. Drag the timeline or play to compare frame by frame. Press it again for one view.',
            ),
            (
                ('ux', '3-free-camera'),
                '“自由查看”可以从旁边看场景。黄色的锥形是相机：尖端是相机所在的位置，开口朝向它拍的方向，虚线是它的移动路线。点“回到相机画面”返回。',
                '“Free view” shows the scene from the side. The yellow pyramid is the camera: the tip is where it stands, the open end points where it looks, and the dashed line is its path. “Back to camera view” returns.',
            ),
            (
                ('tools', '02-dragged'),
                '需要自己动手时，在问题卡上点“手动修改”。在画面里拖动蓝色圆圈，让人物的姿势和原片一样，然后点“保存这个姿势”。鼠标靠近时，手肘和膝盖也会出现圆圈。时间线上的菱形是保存过的姿势；上下键跳到下一个。Ctrl+Z 撤销。',
                'To work by hand, press “Edit manually” on the problem card. Drag the blue circles until the pose matches the video, then press “Save this pose”. Elbows and knees show a circle when the mouse comes near. The diamonds on the timeline are saved poses; Up and Down jump between them. Ctrl+Z undoes.',
            ),
            (
                ('tools', '04-pose-sit'),
                '“常用姿势”里有站、坐、走、跑等现成的姿势，选一个再拖动圆圈改细节。',
                '“Ready poses” has stand, sit, walk, run and more. Pick one, then drag the circles for the details.',
            ),
            (
                ('tools', '06-preview'),
                '“更多工具”里还有去掉抖动、固定脚、沿线行走等。“从”和“到”旁边的“用这一帧”会填上画面上的这一帧。“保持姿势”保持的是画面上的姿势。它们也先预览，只改说明里写的帧。对照原片，再点“保留”或“不要”。',
                'Open “More tools” to remove jitter, hold a foot still or walk along a line. “Use this frame” beside “From” and “To” fills in the frame you see in the picture. “Hold pose” keeps the pose in the picture. The preview shows which frames will change. Compare with the video, then press “Keep it” or “Do not keep it”.',
            ),
            (
                ('screens', '{L}-5-clip'),
                '身体穿进桌子、墙或别人时，在问题卡上点“把穿模移开”。这里写着哪几帧穿模、最深几厘米。东西不动时点“把东西移开”；否则在这些帧把人物移开，前后几帧会慢慢过渡，不会跳。',
                'If a body goes into a table, a wall or another person, press “Fix clipping” on the problem card. The page says on which frames and how deep. If the object is stationary, press “Move object aside”; otherwise move the person out on these frames, which eases in and out so nothing jumps.',
            ),
            (
                ('screens', '{L}-5-place'),
                '人物位置和原片对不上时，打开“叠加原片”，点“点原片里人物的脚”，再点原片里两脚中间的地面。也可以用箭头一点点移动。选“整个镜头”或“从这一帧开始”。',
                'If a person is not where the video shows them, turn on “Video overlay”, press “Click the feet in the video” and click the floor between the feet. The arrows nudge the person too. Choose “Whole shot” or “From this frame on”.',
            ),
            (
                ('tools', '08-room'),
                '在“场景”里可以添加物体：选一个，再点地面放下。“做一个房间”可以一次做好地面和墙。点画面里已有的物体，可以移动、转动、复制或删除它；由几个部件组成的，会一起动。',
                'Under “Room”, choose an object and click the floor to place it. “Make a room” makes the floor and walls at once. Click a thing in the picture to move, turn, copy or remove it; one made of several parts goes as one.',
            ),
            (
                ('screens', '{L}-5-models'),
                '“现成模型”按类别分好，从家具、厨房餐具到街道和车辆，每个都写了大小（米）。也可以搜索。点名字，再点地面或桌面放下，不会悬空。用圆圈移动、转动、放大缩小。自己的模型放在“我的模型”里；删掉的模型会先移到 models/.trash。',
                '“Ready-made models” is sorted by kind, from furniture and kitchen to street and vehicles, each with its size in metres. You can search too. Click a name, then the floor or a table top: it stands on it, never in the air. Use the circles to move, turn and scale it. Your own models are under “My models”; one you remove goes to models/.trash first.',
            ),
            (
                ('tools', '09-lines'),
                '在“相机”里“用线对齐”：把黄线、蓝线和圆点拖到原片里对应的位置，再点“预览相机匹配”。先看开头、中间和结尾，再决定保留。',
                'Under “Camera”, “Match with lines”: drag the yellow and blue lines and the dots onto the matching places in the video, then press “Preview camera match”. Look at the start, middle and end before you keep it.',
            ),
            (
                ('ux', 'tools-wipe'),
                '在“相机”的“高级工具”里，“左右分开对比这一帧”用一条分界线比较模型和原片的边缘。关掉它再换到别的帧。',
                'Under “Camera”, in “Advanced tools”, “Split this frame: scene and video” compares the outlines on both sides of a divider. Turn it off before you go to another frame.',
            ),
            (
                ('ux', 'tools-neighbors'),
                '“显示前后两个姿势”用橙色和绿色轮廓显示前一个和后一个保存过的姿势。手肘或膝盖弯错方向时，勾选“调整弯曲方向”。',
                '“Show the poses before and after” outlines the previous and next saved poses in orange and green. If an elbow or knee bends the wrong way, select “Adjust bend”.',
            ),
            (
                ('ux', 'tools-precision'),
                '“精调”“接触”“时间”和“对齐与切镜”平时是隐藏的：在“帮助”的“设置”里，把“精确工具”改为“显示”，它们就在“高级工具”里。如果拖动不够准确，用“精调”。选好部位和方向，输入厘米数，再点加号或减号。需要保持不动的手脚可以先固定：画面会标出固定的位置，工具上方有解除固定的按钮。',
                '“Fine moves”, “Contact”, “Timing” and “Camera and cuts” are hidden at first. In “Help”, open “Settings” and set “Tools for exact work” to “Show”; they are then in “Advanced tools”. For small corrections, use “Fine moves”. Select a body part and direction, enter a distance in centimetres and press plus or minus. Pin any hands or feet that should stay still first: the picture marks the place, and a button above the tools unpins them.',
            ),
            (
                ('ux', 'tools-contact'),
                '用“接触”测量脚与地面的间隙，也可以让手脚跟着物体移动。',
                'Use “Contact” to measure the gap under the feet or keep a hand or foot on a moving object.',
            ),
            (
                ('ux', 'tools-time'),
                '如果动作过早或过晚，先保护时间正确的姿势，再用“时间”把其他姿势移到与原片相同的时刻。',
                'If an action happens too early or too late, protect the poses that already match. Use “Timing” to move the others to the right moment in the video.',
            ),
            (
                ('ux', 'tools-framing'),
                '打开“对齐与切镜”检查切镜。调整场景时可以锁定相机，保持取景不变。',
                'Open “Camera and cuts” to review cuts. Lock the camera to keep the framing steady while you edit the scene.',
            ),
            (
                None,
                '动作分析会标出脚滑动、穿入地面、松手，以及手、胸或胯可能穿入物体的区间。结果只是估计，请对照原片，改完再分析一次。',
                'Inspect motion marks where a foot slides or sinks, a hand lets go, or a hand, the chest or the hips may be inside an object. These are estimates: compare with the video, and scan again after a change.',
            ),
            (
                ('tools', '10-earlier'),
                '工作会自动保存。“更早的保存”保留最近 10 次、今天每小时一次和之前每天一次。选一个就能回去；现在的工作会先存好，不会丢。“立即备份”马上存一份。',
                'Studio saves your work automatically. “Earlier saves” keeps the last 10, one for each hour of the last day and one for each day before. Choose one to go back; the work as it is now is saved first, so nothing is lost. “Back up now” makes one at once.',
            ),
        ],
    ),
    (
        '3 完成',
        '3 Finish',
        [
            (
                None,
                '改好后点“最终检查”。检查前，工具会请你对照原片看几个姿势，并先写明要看几个。有些问题只有眼睛能看出来：高分不能证明人物和原片对齐。',
                'When it is fixed, press “Final check”. Before it, the tool asks you to compare some poses with the video and says how many. Only your eyes can judge this: a high score does not prove that people line up with the video.',
            ),
            (
                ('tools', '14-compare-over'),
                '每个姿势可以重叠、并排或只看线条来比较，然后点“一样，下一处”。不一样时，点不一样的地方：“人物”“物体”或“相机”；改好后点继续对照的按钮，从剩下的姿势接着看。“停止对照，返回”可以随时停下，已经回答的会保留。每个姿势都回答后，结果里写明你对照过几个姿势，不再请你对照。',
                'Compare each pose over the video, beside it, or as lines, then press “It matches, go on”. If it is not the same, press what differs: “Person”, “Object” or “Camera”. After the change, the button to go on comparing takes you to the poses that are left. “Stop and go back” stops at any time; your answers are kept. When every pose has an answer, the result says how many you compared and no longer asks.',
            ),
            (
                ('screens', '{L}-4-checking'),
                '检查会渲染每一帧，需要几分钟。可以随时点“取消”，你的工作不会丢。',
                'The check draws every frame and takes a few minutes. You can press “Cancel” at any time; your work is safe.',
            ),
            (
                ('screens', '{L}-4-problem'),
                '没有通过时，每个问题是一张卡片：哪里不对、为什么、在第几帧。用法和修改时的卡片一样。',
                'If it does not pass, each problem is a card: what is wrong, why it matters, and where. The cards work like the ones in Fix.',
            ),
            (
                ('screens', '{L}-4-how-to'),
                '“怎么改”给出几步做法。改完后点“再做一次最终检查”。通过后又改了，也要重新检查。',
                '“How to” gives short steps. After fixing, press “Final check again”. If you change the work after a pass, check it again too.',
            ),
            (
                None,
                '通过后，点“显示 ZIP”打开检查通过的 ZIP 所在的文件夹（finished）。要存成 Blender、FBX 或 Maya 文件，打开“导出为文件”。存成 .ma 和 .mb 需要这台电脑装有 Maya。',
                'After it passes, “Show the ZIP” opens the folder with the checked ZIP (finished). To save a Blender, FBX or Maya file, open “Export as a file”. Saving .ma and .mb needs Maya on this PC.',
            ),
            (
                None,
                '工作区的任务：点“完成并提交”。见下面的“工作区”。',
                'For a task of a workspace, press “Finish and submit”. See “Workspace” below.',
            ),
            (
                None,
                '要做下一个，用“关闭这个文件”或“打开另一个文件”。你的工作会先保存。要一次导出全部已完成的，请在 Studio 窗口点“导出全部已完成的”。Studio 会记住哪些导出过，可以只导出新的。从窗口导出时，通过最终检查的文件名以 -fixed 结尾，没有通过的以 -edited 结尾；在 Blender 里还没有保存的改动不会被导出，Studio 会请你先保存。',
                'For the next one, use “Close this file” or “Open another file”; your work is saved first. To export everything finished at once, press “Export all finished” in the Studio window. Studio remembers what was exported before and can export only what is new. A file exported from the window gets a name that ends in -fixed when it passed the final check, and in -edited when it did not. Changes that are not saved in Blender yet are never left out silently: Studio asks you to save them first.',
            ),
        ],
    ),
    (
        '工作区',
        'Workspace',
        [
            (
                ('window', 'workspace'),
                '工作区让同一个局域网里的人一起分任务，不需要互联网。在 Studio 窗口点“创建工作区”，写上你的名字。你就是负责人：点“复制邀请”，把它粘贴到聊天或邮件里发给大家。然后点“添加任务”，添加 Blender、FBX、Maya 文件或镜头 ZIP；ZIP 里的每个镜头都是一个任务。整个文件夹可以用“工作区 > 从文件夹添加任务…”，也可以直接拖进窗口。',
                'A workspace lets your team share tasks on the same local network. Select “Create workspace” and enter your name. Press “Copy invitation” and paste it into a chat or an email to your team. Then select “Add tasks” to choose Blender, FBX or Maya files or shot ZIPs; every shot in a ZIP becomes a task. For a whole folder use “Workspace > Add tasks from a folder…”, or drop it on the window.',
            ),
            (
                None,
                '其他人点“加入工作区”，选择找到的工作区并输入加入码。找不到时，输入负责人窗口里显示的地址。第一次使用时，负责人电脑上的 Windows 防火墙会询问，请选择允许；可能需要管理员。',
                "The others press “Join workspace”, pick the workspace that was found and type the join code. If it is not found, type the address shown in the owner's window. The first time, Windows Firewall asks on the owner's PC: choose Allow. It may need an administrator.",
            ),
            (
                None,
                '文件和加入码在网络上都是加密的，没有加入码的电脑看不到内容，冒充负责人的电脑也得不到加入码。请只把加入码告诉一起工作的人。',
                'Files and messages are encrypted on the network. A PC without the join code cannot read them, and a PC that pretends to be the owner does not learn the code. Give the join code only to the people you work with.',
            ),
            (
                None,
                '负责人可以在“编辑任务…”里写上要做什么、把任务留给一个人、写上截止日期、标为优先或改标题。成员在列表和 Blender 里都能看到要做什么。没有留给别人的任务，谁都可以点“领取”。领取后任务只属于你，文件会下载到你的电脑；下载中断时，点“重新下载”，会从断开的地方继续。',
                'In “Edit task…” the owner can write what to do, reserve a task for one member, set a deadline, mark it as urgent or edit its title. Members see what to do in the list and in Blender. Select “Claim” on an available task to download it and start work. If the download breaks off, press “Download again”: it goes on from where it stopped.',
            ),
            (
                None,
                '在 Blender 里改好并通过最终检查后，点“完成并提交”。作品由 Studio 窗口发送，请让它开着。Blender 会显示进度：等待 Studio 窗口发送、正在发送、还没有发出、已提交给负责人，或没有提交成功。有没保存的改动时不能提交，请先保存。退回来的作品没有改过时，Studio 会先问你是不是真的要原样再提交。提交以后，你仍然可以点“打开查看”看它（不能改），也可以导出。',
                'Save your changes and pass the final check in Blender, then press “Finish and submit”. Keep the Studio window open while it sends your work. Blender displays the submission status. If returned work was not changed since, Studio asks before it is submitted again. After that, “Open to look” still shows your work, without changing it, and you can export it.',
            ),
            (
                None,
                '负责人的电脑连不上时，作品留在你的电脑里，连上后自动发送。一个任务发送失败，不会挡住其他任务。没有连接时你仍然可以看到自己的任务并继续修改。',
                "Keep editing while offline. Studio stores submissions locally and retries when the owner reconnects. If one submission fails, the rest can still go through.",
            ),
            (
                None,
                '别人的电脑说通过了，只是那台电脑说的。负责人的电脑会自己看一遍文件是否完整、是不是这个镜头，空闲时还会把收到的作品一个一个重新做一次最终检查（可以在“设置”里关掉）；点“在这台电脑上再检查”可以马上做。负责人点“看对比视频”，然后点“接受”，或写上要改的地方点“退回”：一行写一条；写上是第几帧，例如第 12 到 20 帧，对方在 Blender 里点一下就能跳到那里。再次提交时，你上次的要求会显示在旁边。每个任务都有记录：谁在什么时候领取、提交、退回。负责人也可以看到谁在线、在做什么，并点“释放”把任务让给别人。最后点“导出全部已完成的”。',
                'That work passed is only what the other PC says. The owner’s PC looks by itself whether the file is whole and of the right shot, and does the final check on submitted work once more, one after another, when nothing else runs there (“Settings” can switch this off); “Check again on this PC” does it at once. As the owner, select “Watch comparison” to review a submission. Select “Accept” to approve it, or write revision notes and select “Return”: one request per line. Say which frames, for example frame 12 to 20, and one click in Blender goes there. When the work comes back, your earlier requests stand beside it. Task history shows who claimed, submitted or returned work. Use “Release task” to make it available again. To export approved shots, select “Export all finished”.',
            ),
            (
                None,
                '工作区只在负责人的 Studio 开着时才能领取和提交，所以那台电脑在工作区打开时不会自动睡眠。移除一个人以后，加入码会更换；那个人会看到通知，拿到新的加入码才能再加入。成员离开时连不上负责人的电脑也没关系：连上后 Studio 会告诉它，任务就会让给别人。在工作区里，你自己的文件仍在“我的文件”里。',
                "Tasks can be claimed and submitted only while the owner's Studio is open, so that PC does not go to sleep by itself while the workspace is open. Removing a member changes the join code; that person is told, and needs the new code to join again. A member can leave while the owner’s PC cannot be reached: Studio tells it as soon as it can, and the tasks are then free for others. Your own files stay under “My files” in a workspace too.",
            ),
            (
                None,
                '负责人请定期备份：“工作区 > 备份工作区…”把任务、作品和记录存到你选的文件夹，例如移动硬盘。电脑坏了或要换电脑时，在新的电脑上用“工作区 > 从备份打开工作区…”接着做，成员不用重新加入。备份里有加入码和成员的钥匙，请不要交给别人；同一个工作区不要在两台电脑上同时打开。',
                'As the owner, back up now and then: “Workspace > Back up workspace…” saves the tasks, the work and the history in a folder you choose, for example on an external disk. If the PC breaks or you change to another, “Workspace > Open a workspace from a backup…” goes on with it there, and nobody has to join again. The backup holds the join code and the members’ keys, so give it to nobody, and never have the same workspace open on two PCs.',
            ),
        ],
    ),
    (
        '磁盘空间',
        'Disk space',
        [
            (
                None,
                '窗口里的“帮助 > 磁盘空间…”显示每个镜头多大、留着哪些旧的备份。可以恢复一份备份，或永久删除它（会先问你），也可以清理中断的导入留下的文件。',
                '“Help > Disk space…” in the window shows how big each shot is and which earlier copies are kept. You can restore a copy, delete it for good (it asks first), or clear what a cut-off import left behind.',
            ),
            (
                None,
                '从列表里移走一个镜头时，它会存到 jobs/.previous，可以恢复。只有在磁盘空间里删除备份才是真的删除。',
                'A shot you remove from the list goes to jobs/.previous and can be restored. Only deleting the copy under Disk space really removes it.',
            ),
        ],
    ),
    (
        '帮助',
        'Help',
        [
            (
                ('screens', '{L}-6-help'),
                '在“帮助”里可以打开使用指南、再做一次练习，或“生成求助文件”发给分发人员。文件含设置、镜头信息、人物名称、备注、检查结果和日志；原片与工程要另行勾选。发送前请检查内容。“设置”里可以调整文字大小，也可以选深色或浅色。操作计时默认关闭，只在本机记录。',
                'Open “Help” for this guide, the practice, or “Make help file” to send to your coordinator. That ZIP holds settings, shot details, names of people, notes, results and logs; the video and your work are optional. Look through it before you share it. “Settings” has the text size and the dark or light colours. Edit timing is off by default and stays on this PC.',
            ),
            (
                ('screens', '{L}-6-update'),
                '电脑能上网时，Studio 会自动更新：新版本在后台下载，关闭 Studio 时安装；也可以点“立即重启并更新”。Blender 会继续开着，里面的工作不受影响；保存并关闭 Blender 后，更新才会完成。镜头和设置会保留。新版本会在大约一天内陆续到达各台电脑；在 Studio 窗口的“帮助”菜单里点“检查更新”可以马上取得。“设置”里的“自动更新 Studio”可以关掉。不能上网也可以更新：分发人员给你新的安装程序时，关闭 Blender 再运行它；镜头和设置会保留。给你的是 studio-update 开头的 ZIP 时，把它放进 Ybtianke Studio 文件夹，再点“安装更新”。签名不对的更新不会被安装。',
                'With an internet connection Studio updates itself: a new version is downloaded in the background and installed when you close Studio, or at once with “Restart and update”. Blender stays open with your work in it; the update is finished after you save and close Blender. Shots and settings are kept. A new version reaches the PCs one after another over about a day; “Check for updates” in the “Help” menu of the Studio window fetches it at once. “Update Studio automatically” in “Settings” can be switched off. Updating also works without internet. If your coordinator gives you a new installer, close Blender and run it; shots and settings are kept. If it is a ZIP that starts with studio-update, put it into the Ybtianke Studio folder and press “Install the update”. An update without a good signature is refused.',
            ),
            (
                None,
                '更新后不合适，可以在 Studio 窗口的“帮助”菜单里回到之前的版本，Blender 打不开时也可以；Studio 不会马上又换成新的那个，想用时可以在同一个地方换回来。更新或回退后 Blender 会关闭，请从 Studio 窗口重新打开镜头。',
                'If a new version does not suit you, the “Help” menu of the Studio window goes back to the version before, also when Blender does not open. Studio does not put the new one back by itself; the same place changes to it again. After an update or going back, Blender closes: open the shot again from the Studio window.',
            ),
        ],
    ),
    (
        '常见问题',
        'When something goes wrong',
        [
            (
                None,
                'Blender 打不开，或意外关闭：已保存的工作还在，请再打开一次。还是不行，点“检查这台电脑”，它会说该怎么做。',
                'Blender does not open, or closes unexpectedly: saved work is kept, so open it again. If that fails, use “Check this PC”; it says what to do.',
            ),
            (
                None,
                '“工具还不能使用”：按屏幕上写的做，例如腾出磁盘空间，或把 Studio 文件夹移到路径更短的地方。',
                '“The tool cannot be used yet”: do what the screen says, for example free disk space, or move the Studio folder to a shorter path.',
            ),
            (
                None,
                '检查被中断：断电或关掉工具时检查没有完成。工作还在，再检查一次即可。',
                'If a power loss or shutdown interrupted the check, open your saved shot and run the check again.',
            ),
            (
                None,
                '备份失败：先腾出磁盘空间，再到“更早的保存”点“立即备份”。',
                'A backup failed: free disk space, then press “Back up now” under “Earlier saves”.',
            ),
            (
                None,
                '太久了：打开、导出和传送都可以点“取消”，不会留下做了一半的文件。',
                'It takes too long: opening, exporting and sending can all be stopped with “Cancel”. No half-made file is left.',
            ),
            (
                None,
                '这个镜头需要更新的工具：向分发人员要新的安装程序或更新文件。',
                'This shot needs a newer tool: ask your coordinator for the new installer or an update file.',
            ),
            (
                None,
                '快捷键（可以不用）：空格 播放，左右键或 Alt+滚轮 一帧，Shift+左右键 第一帧或最后一帧，上下键 下一个姿势，N 下一个问题，V 原片叠加，Ctrl+Z 撤销，Ctrl+S 保存，H 显示全部快捷键。',
                'Keys (optional): Space play, Left/Right or Alt+wheel one frame, Shift+Left/Right first or last frame, Up/Down next pose, N next problem, V video overlay, Ctrl+Z undo, Ctrl+S save, H all the keys.',
            ),
        ],
    ),
]

PAGE = """<!DOCTYPE html>
<html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
* {{ box-sizing: border-box; }}
body {{ font: 16px/1.65 "Segoe UI", "Microsoft YaHei UI", sans-serif; margin: 0; background: #121212; color: #e8e8e8; }}
main {{ max-width: 1320px; margin: auto; padding: 32px 4vw 80px; display: grid; grid-template-columns: 232px minmax(0, 1fr); gap: 32px 4vw; }}
header {{ grid-column: 1/-1; border-bottom: 1px solid #3a3a3a; display: flex; align-items: baseline; gap: 12px; flex-wrap: wrap; padding-bottom: 18px; }}
h1, h2 {{ line-height: 1.3; color: #fff; }}
h1 {{ font-size: 28px; margin: 0 auto 0 0; }}
header span {{ font-size: 14px; color: #b8b8b8; }}
nav {{ position: sticky; top: 22px; align-self: start; max-height: calc(100vh - 44px); overflow: auto; padding: 4px; }}
a {{ color: #d6d6d6; text-underline-offset: 4px; }}
nav a {{ display: block; text-decoration: none; border-radius: 7px; padding: 7px 12px; font-size: 15px; }}
nav a:hover, nav a:focus-visible {{ background: #333; color: white; }}
h2 {{ font-size: 23px; margin: 48px 0 16px; scroll-margin-top: 24px; padding-left: 12px; border-left: 3px solid #d6d6d6; }}
article h2:first-child {{ margin-top: 5px; }}
figure {{ margin: 22px 0 32px; border: 1px solid #3a3a3a; border-radius: 12px; overflow: hidden; background: #1c1c1c; }}
figure a {{ display: block; cursor: zoom-in; }}
figure a:focus-visible {{ outline: 3px solid #d6d6d6; outline-offset: -3px; }}
img {{ width: 100%; height: auto; display: block; }}
figcaption {{ padding: 14px 20px; }}
p {{ margin: 12px 0; max-width: 76ch; }}
@media (max-width: 840px) {{
    main {{ display: block; padding-top: 22px; }}
    nav {{ position: static; max-height: none; display: flex; flex-wrap: wrap; gap: 4px; margin: 16px 0 28px; }}
    nav a {{ padding: 5px 9px; background: #262626; }}
}}
@media print {{
    body, figure {{ background: white; color: black; }}
    h1, h2, header span {{ color: black; }}
    main {{ display: block; padding: 0; }}
    nav, .other {{ display: none; }}
    figure {{ break-inside: avoid; }}
}}
</style></head><body><main>
<header><h1>{title}</h1><span>{version}</span>{others}</header>
<nav>{nav}</nav>
<article>{body}</article>
</main></body></html>
"""


def picture(sources, where, lang):
    kind, name = where
    name = name.format(L=lang)
    target = OUT / 'pics' / f"{lang}-{name.replace(f'{lang}-', '')}.jpg"
    if sources and kind != 'window':
        from PIL import Image

        source = sources[kind if kind == 'screens' else f'{kind}-{lang}'] / (name + '.png')
        Image.open(source).convert('RGB').save(target, quality=80, optimize=True)
    elif not target.is_file():
        raise SystemExit(f'No picture {target}: give the folders with the screenshots.')
    return f'pics/{target.name}'


def page(lang, sources=None):
    """One language as HTML"""

    def words(zh, en):
        return zh if lang == 'zh' else en

    names = {'zh': '中文', 'en': 'English'}
    version = json.loads((HERE.parent / 'package.json').read_text('utf-8'))['version']
    nav, body = [], []
    for n, (zh, en, items) in enumerate(SECTIONS):
        title = html.escape(words(zh, en))
        nav.append(f'<a href="#s{n}">{title}</a>')
        body.append(f'<h2 id="s{n}">{title}</h2>')
        for where, *said in items:
            text = html.escape(words(*said))
            if where:
                src = picture(sources, where, lang)
                width, height = (1180, 680) if where[0] == 'window' else (1366, 768)
                zoom = words('查看大图', 'View full-size screenshot')
                body.append(
                    f'<figure><a href="{src}" title="{zoom}"><img src="{src}" width="{width}" height="{height}" '
                    f'alt="{zoom}" loading="lazy"></a><figcaption>{text}</figcaption></figure>'
                )
            else:
                body.append(f'<p>{text}</p>')
    return PAGE.format(
        lang=lang,
        title=words('Ybtianke Studio 使用指南', 'Ybtianke Studio guide'),
        version=words('工具版本 ', 'Tool version ') + version,
        others=' '.join(f'<a class="other" href="guide-{c}.html">{n}</a>' for c, n in names.items() if c != lang),
        nav=''.join(nav),
        body='\n'.join(body),
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('screens', type=Path, nargs='?')
    ap.add_argument('--tools', nargs=2, default=[])
    ap.add_argument('--ux', nargs=2, default=[])
    ns = ap.parse_args()
    if len({bool(ns.screens), bool(ns.tools), bool(ns.ux)}) > 1:
        ap.error('give SCREENS, --tools and --ux together, or none of them')
    sources = {'screens': ns.screens} if ns.screens else {}
    for kind in ('tools', 'ux'):
        for item in getattr(ns, kind):
            lang, folder = item.split('=', 1)
            sources[f'{kind}-{lang}'] = Path(folder)
    (OUT / 'pics').mkdir(parents=True, exist_ok=True)
    for lang in ('zh', 'en'):
        (OUT / f'guide-{lang}.html').write_text(page(lang, sources), 'utf-8')
    size = sum(p.stat().st_size for p in OUT.rglob('*') if p.is_file())
    print(f'Wrote {OUT} ({size / 1e6:.1f} MB)')


if __name__ == '__main__':
    main()
