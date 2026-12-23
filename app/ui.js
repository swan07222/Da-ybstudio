'use strict';

const WORDS = {
    zh: {
        guide: '使用指南', open: '打开 Blender 修改', practice: '练习镜头', addFolder: '添加镜头文件夹', addZip: '添加 ZIP',
        jobs: 'jobs 文件夹', finished: '完成的文件夹', choose: '选择 blender.exe', fix: '修改', returned: '返修',
        empty: '还没有镜头。用上面的按钮添加镜头文件夹或 ZIP。', needBlender: '需要安装 Blender 5.3',
        blenderHelp: '请从 Ybtianke 网站或 blender.org 下载并安装 Blender 5.3。装在别的位置时，请在这里选择 blender.exe。',
        wrongBlender: '这个不是 Blender 5.3。', handIn: (d) => `复制到 U 盘 ${d}`, handedIn: '已交付',
        copied: (n) => `复制了 ${n} 个 ZIP。请安全弹出 U 盘。`, added: (a, t, s) => `添加 ${a} 个，已有 ${t} 个，跳过 ${s} 个。`,
        starting: '正在打开 Blender…', asked: 'Blender 已经打开，请看它的窗口。',
        status: { new: '未开始', working: '进行中', problems: '有问题', ready: '已完成', broken: '不能用' }
    },
    en: {
        guide: 'Guide', open: 'Open Blender to fix', practice: 'Practice shot', addFolder: 'Add shot folder', addZip: 'Add ZIP',
        jobs: 'Jobs folder', finished: 'Finished folder', choose: 'Choose blender.exe', fix: 'Fix', returned: 'sent back',
        empty: 'No shots yet. Add a shot folder or a ZIP with the buttons above.', needBlender: 'Blender 5.3 is needed',
        blenderHelp: 'Download and install Blender 5.3 from the Ybtianke website or blender.org. If it is installed somewhere else, choose blender.exe here.',
        wrongBlender: 'That is not Blender 5.3.', handIn: (d) => `Copy to USB ${d}`, handedIn: 'handed in',
        copied: (n) => `${n} ZIP(s) copied. Safely remove the stick.`, added: (a, t, s) => `Added ${a}, already there ${t}, skipped ${s}.`,
        starting: 'Opening Blender…', asked: 'Blender is open already. Look at its window.',
        status: { new: 'New', working: 'Working', problems: 'Problems', ready: 'Ready to hand in', broken: 'Cannot be used' }
    }
};

const $ = (id) => document.getElementById(id);
let t = WORDS.en;
let lang = 'en';
let busy = false;

const notice = (text) => { $('notice').textContent = text || ''; $('notice').hidden = !text; };

function button(label, act, main = false) {
    const b = document.createElement('button');
    b.type = 'button';
    b.textContent = label;
    if (main) b.className = 'main';
    b.addEventListener('click', act);
    return b;
}

/** Run one thing, saying what went wrong in the person's language */
async function run(name, ...args) {
    try {
        const r = await window.studio.do(name, ...args);
        if (r && r.ok === false && (r.zh || r.en)) notice(r[lang]);
        return r;
    } catch (e) {
        notice(e.message);
        return null;
    }
}

async function open(shot) {
    notice(t.starting);
    const r = await run('open', shot);
    if (r === 'asked') notice(t.asked);
}

async function refresh() {
    if (busy) return;
    busy = true;
    const s = await run('state');
    busy = false;
    if (!s) return;
    lang = s.lang;
    t = WORDS[lang];
    document.documentElement.lang = lang === 'zh' ? 'zh-CN' : 'en';
    for (const [id, word] of [['guide', t.guide], ['open', t.open], ['practice', t.practice], ['add-folder', t.addFolder], ['add-zip', t.addZip], ['jobs', t.jobs], ['finished', t.finished], ['choose', t.choose]]) $(id).textContent = word;
    $('blender').hidden = Boolean(s.blender);
    $('blender-title').textContent = t.needBlender;
    $('blender-help').textContent = t.blenderHelp;
    $('shots-part').hidden = !s.blender;
    if (s.trouble) notice(s.trouble[lang]);
    $('shots').replaceChildren(...s.shots.map((shot) => {
        const li = document.createElement('li');
        const name = document.createElement('span');
        name.className = 'name';
        name.textContent = shot.package;
        const what = document.createElement('span');
        what.className = 'what';
        what.textContent = [t.status[shot.status], shot.fix ? t.returned : '', shot.handedIn ? t.handedIn : '', shot[lang]].filter(Boolean).join(' · ');
        li.append(name, what);
        if (shot.status !== 'broken') li.append(button(t.fix, () => open(shot.package)));
        return li;
    }), ...s.errors.map((e) => {
        const li = document.createElement('li');
        li.textContent = `${e.zip}: ${e[lang]}`;
        return li;
    }));
    $('empty').textContent = t.empty;
    $('empty').hidden = s.shots.length + s.errors.length > 0;
    const waiting = s.shots.some((shot) => shot.status === 'ready' && shot.zip && !shot.handedIn);
    $('hand-in').replaceChildren(...(waiting ? s.drives.map((d) => button(t.handIn(d.root), async () => {
        const r = await run('handIn', d.root);
        if (r && r.ok) notice(t.copied(r.done.length));
        refresh();
    }, true)) : []));
}

async function add(kind) {
    const r = await run('add', kind);
    if (r && r.ok) notice(t.added(r.added.length, r.there.length, r.skipped.length));
    refresh();
}

$('guide').addEventListener('click', () => run('guide'));
$('open').addEventListener('click', () => open(''));
$('practice').addEventListener('click', () => open('practice'));
$('add-folder').addEventListener('click', () => add('folder'));
$('add-zip').addEventListener('click', () => add('zip'));
$('jobs').addEventListener('click', () => run('folder', 'jobs'));
$('finished').addEventListener('click', () => run('folder', 'finished'));
$('choose').addEventListener('click', async () => {
    const r = await run('chooseBlender');
    if (r && r.ok === false) notice(t.wrongBlender);
    else if (r && r.ok) notice('');
    refresh();
});
window.studio.onChanged(refresh);
refresh();
