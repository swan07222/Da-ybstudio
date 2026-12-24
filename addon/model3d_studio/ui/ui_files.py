"""ui.py's File menu and the page shown while no file is open: open one, or go on with a recent one. Also the parts later steps share:
the reviewer's notes and adding or removing a person."""

from __future__ import annotations

import os
from pathlib import Path

import bpy
from bpy.props import StringProperty
from bpy_extras.io_utils import ExportHelper, ImportHelper

from .. import files, flow, look, model, texts
from ..icons import sign
from ..texts import Told, pick, t
from .. import ui

RECENT = 8  # files listed on the start page until all are asked for


# ---------- File ----------


def free(operator):
    """A file can be opened or saved now; else the grey button says why"""
    if flow.can_change():
        return True
    operator.poll_message_set(t('step_wait_busy'))
    return False


class M3DS_OT_open(Told, bpy.types.Operator, ImportHelper):
    """Open a file to fix; the file itself is never changed"""

    bl_idname, bl_label, bl_options = 'm3ds.open', 'Open', {'INTERNAL'}
    tip = 'open_tip'
    filter_glob: StringProperty(default=';'.join('*' + x for x in files.OPENS), options={'HIDDEN'})

    @classmethod
    def poll(cls, context):
        return free(cls)

    def execute(self, context):
        flow.open_path(self.filepath)
        return {'FINISHED'}


class M3DS_OT_video(Told, bpy.types.Operator, ImportHelper):
    """The original video: of the file being opened, or of the open shot when it has none"""

    bl_idname, bl_label, bl_options = 'm3ds.original', 'Original video', {'INTERNAL'}
    tip = 'add_video_tip'
    filter_glob: StringProperty(default='*.mp4;*.mov;*.mkv;*.avi;*.m4v', options={'HIDDEN'})
    target: StringProperty(
        options={'HIDDEN', 'SKIP_SAVE'}
    )  # 'shot': the open shot, also while another file is asked about

    @classmethod
    def poll(cls, context):
        return free(cls)

    def execute(self, context):
        asked = model.now.asks_video if self.target != 'shot' else ''
        if asked:
            flow.open_path(asked, video=self.filepath)
        else:
            flow.add_video(self.filepath)
        return {'FINISHED'}


class M3DS_OT_export(Told, bpy.types.Operator, ExportHelper):
    """Save the open shot's work as a file of its own"""

    bl_idname, bl_label, bl_options = 'm3ds.export', 'Export', {'INTERNAL'}
    tip = 'export_tip'
    filename_ext = '.blend'
    kind: StringProperty(default='.blend', options={'HIDDEN'})
    filter_glob: StringProperty(default='*.blend', options={'HIDDEN'})

    @classmethod
    def poll(cls, context):
        if flow.job is None:
            cls.poll_message_set(t('step_wait_open'))
            return False
        return free(cls)

    def invoke(self, context, event):
        self.filename_ext, self.filter_glob = self.kind, '*' + self.kind
        source = files.source_of(flow.job)
        folder = source.parent if source and source.parent.is_dir() else Path.home() / 'Documents'
        self.filepath = str(folder / f'{files.safe_name(flow.job.title)}-fixed{self.kind}')
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def check(self, context):
        fixed = str(Path(self.filepath).with_suffix(self.kind)) if Path(self.filepath).name else self.filepath
        changed, self.filepath = fixed != self.filepath, fixed
        return changed

    def execute(self, context):
        flow.export(self.filepath)
        return {'FINISHED'}


class M3DS_MT_file(bpy.types.Menu):
    bl_idname, bl_label = 'M3DS_MT_file', 'File'

    def draw(self, context):
        layout = self.layout
        layout.operator_context = 'INVOKE_DEFAULT'
        layout.operator('m3ds.open', text=t('open_file'), icon='FILE_FOLDER', translate=False)
        recent = layout.row()
        recent.enabled = flow.can_change()
        recent.operator('m3ds.step', text=t('recent'), icon='RECOVER_LAST', translate=False).n = 1
        layout.separator()
        save = layout.row()
        save.enabled = flow.job is not None and flow.can_change()
        save.operator('m3ds.do', text=t('save_now'), icon='FILE_TICK', translate=False).what = 'save'
        close = layout.row()
        close.enabled = save.enabled
        close.operator('m3ds.do', text=t('close_file'), icon='X', translate=False).what = 'close_file'
        layout.separator()
        for kind in ('.blend', '.fbx', *(('.ma', '.mb') if has_maya() else ())):
            layout.operator('m3ds.export', text=t('export' + kind.replace('.', '_')), translate=False).kind = kind


_maya = []


def has_maya():
    if not _maya:
        _maya.append(files.mayapy() is not None)
    return _maya[0]


CLASSES = (M3DS_OT_open, M3DS_OT_video, M3DS_OT_export, M3DS_MT_file)


def exported_line(layout, context, m):
    """Where the last export went, and its folder"""
    if not m.exported:
        return
    ui.heading(layout, t('exported', file=os.path.basename(m.exported)), sign('good'))
    ui.do(layout, 'show_folder', 'exported_folder', icon='FILE_FOLDER')


def show_exported():
    from .. import upload

    if model.now.exported:
        upload.show(model.now.exported)


# ---------- No file open ----------


def start(layout, context, m):
    """Nothing is open: open a file, or go on with a recent one"""
    if m.unfit:
        ui.heading(layout, t('unfit'), sign('bad'))
        for bad in m.unfit:
            box = layout.box()
            ui.paragraph(box, context, pick(bad['text']), inset=20)
            ui.paragraph(box, context, pick(bad['do']), inset=20)
        ui.details(layout, context, m, m.card, '  '.join(b['details'] for b in m.unfit), 'error_details')
        ui.do(layout, 'look_again', 'look_again', main=True)
        ui.do(layout, 'make_help_file', 'help_file')  # what the coordinator needs to see why
        ui.helped(layout, context, m)
        return
    from ..work import desk

    coached = bool(flow.settings().get('coached'))
    if m.first:
        about_studio(layout, context)
        box = layout.box()
        ui.heading(box, t('first_time'))
        ui.paragraph(box, context, t('first_about'), inset=20)
        ui.do(box, 'practice', 'practise', main=True)
        ui.do(box, 'skip', 'skip_practice')
    ready_box(layout, context, m)
    ui.heading(layout, t('open_next' if flow.job else 'no_file'))
    ui.button(layout, 'open_file', 'm3ds.open', main=not m.first, icon='FILE_FOLDER')
    ui.paragraph(layout, context, t('no_file_about'))
    if m.cut:
        ui.paragraph(layout, context, t('cut') + ', '.join(m.cut))
    for bad in m.zips:
        box = layout.box()
        ui.heading(box, t('zip_bad'), sign('bad'))
        ui.paragraph(box, context, f"{bad['name']}: {pick(bad['text'])}", inset=20)
    recent_files(layout, context, m)
    desk.recover(layout, context, m)
    if not m.first and not coached:  # once it was done, the practice is in Help
        layout.separator()
        ui.do(layout, 'practice', 'practise')
        ui.paragraph(layout, context, t('practice_about'))


def recent_files(layout, context, m):
    """The files worked on last, the newest first: a press opens one. More than a few: all of them on a press, or a part of a name"""
    if not m.shots:
        return
    wm = context.window_manager
    ui.heading(layout, t('recent'))
    order, many, find = sorted(range(len(m.shots)), key=lambda i: -m.shots[i].time), len(m.shots) > RECENT, ''
    if many:
        layout.prop(wm, 'm3ds_recent_find', text=t('recent_find'), icon='VIEWZOOM', translate=False)
        find = wm.m3ds_recent_find.strip().casefold()
    order = [i for i in order if find in f'{m.shots[i].title} {m.shots[i].name}'.casefold()]
    if not order:
        ui.paragraph(layout, context, t('recent_none'))
    if not (find or wm.m3ds_recent_all):
        order = order[:RECENT]
    col = layout.column()
    for i in order:
        shot = m.shots[i]
        row = col.row(align=True)
        row.scale_y = ui.BIG
        row.enabled = not shot.problem
        words = [shot.title or shot.name, t(shot.status)] + ([t('fix')] if shot.fix else [])
        row.operator(
            'm3ds.shot', text='   '.join(words), icon_value=sign(ui.STATUS_SIGN[shot.status]), translate=False
        ).n = i
        if shot.problem:
            ui.paragraph(col, context, pick(shot.problem), inset=20)
        elif sent_back(shot) and pick(shot.notes).strip():  # the first words of what the reviewer asked for
            ui.paragraph(col, context, pick(shot.notes).strip().splitlines()[0][:120], inset=20)
    if many and not find:
        shown = wm.m3ds_recent_all
        layout.prop(
            wm,
            'm3ds_recent_all',
            text=t('recent_fewer') if shown else t('recent_all', n=len(m.shots)),
            icon='TRIA_UP' if shown else 'TRIA_DOWN',
            emboss=False,
            translate=False,
        )


def ask_same(layout, context, m):
    """The same file was opened before from another place: go on with that work, or start again"""
    shot = next((s for s in m.shots if s.name == m.asks_same), None)
    ui.heading(layout, t('ask_same'), sign('warn'))
    ui.paragraph(layout, context, t('ask_same_about', shot=(shot and shot.title) or m.asks_same))
    ui.do(layout, 'same_continue', 'same_continue', main=True)
    ui.do(layout, 'same_new', 'same_new')
    ui.do(layout, 'cancel', 'forget_file')


def ask_video(layout, context, m):
    """The file has no original video beside it: give one, or go on without the final check"""
    ui.heading(layout, t('ask_video'), sign('warn'))
    ui.paragraph(layout, context, os.path.basename(m.asks_video))
    ui.paragraph(layout, context, t('ask_video_about'))
    if m.video_guess:  # the only video beside the file: used only when the person says so
        name = os.path.basename(m.video_guess)
        ui.do(layout, 'use_guess', 'use_guess', text=t('use_guess', file=name), main=True, icon='FILE_MOVIE')
    ui.button(layout, 'pick_video', 'm3ds.original', main=not m.video_guess, icon='FILE_MOVIE')
    ui.do(layout, 'without_video', 'without_video')
    ui.do(layout, 'cancel', 'forget_file')


def no_video(layout, context):
    """In place of the final check, for a shot without its original"""
    ui.heading(layout, t('not_checked_tag'), sign('warn'))
    ui.paragraph(layout, context, t('no_video_about'))
    ui.button(layout, 'add_video', 'm3ds.original', icon='FILE_MOVIE', target='shot')


def about_studio(layout, context):
    """What the tool is for, in a line and four pictures: Open, Fix, Check, Export"""
    ui.paragraph(layout, context, t('purpose'))
    grid = layout.grid_flow(
        row_major=True, columns=4 if context.region.width >= look.px(400) else 2, even_columns=True, align=True
    )
    for icon, key in (
        ('FILE_FOLDER', 'strip_open'),
        ('TOOL_SETTINGS', 'strip_fix'),
        ('CHECKMARK', 'strip_check'),
        ('EXPORT', 'strip_send'),
    ):
        grid.label(text=t(key), icon=icon, translate=False)


def ready_box(layout, context, m):
    """After a practice that passed: you are ready, and what is different with a real shot"""
    if m.practice and (m.result or {}).get('outcome') == 'passed':
        box = layout.box()
        ui.heading(box, t('practice_ready_title'), sign('good'))
        ui.paragraph(box, context, t('practice_ready_about'), inset=20)


def sent_back(shot):
    """The shot came back with something to change"""
    return bool(shot and shot.fix and (shot.notes[0] or shot.marks))


def open_shot(m):
    """The open shot's row in the list, with what the reviewer wrote"""
    return next((s for s in m.shots if flow.job and s.name == flow.job.package), None)


def notes_fold(layout, context, m):
    """What the reviewer asked for, closed until opened: while naming people and while changing things by hand"""
    shot = open_shot(m)
    if sent_back(shot):
        box = ui.folded(layout, context.window_manager, 'm3ds_fold_notes', t('notes'))
        if box is not None:
            notes_box(box, context, shot)


def notes_box(layout, context, shot):
    """What the reviewer asked for, when the shot was sent back"""
    if not sent_back(shot):
        return
    box = layout.box()
    ui.heading(box, t('notes'), sign('warn'))
    for line in pick(shot.notes).splitlines():
        ui.paragraph(box, context, line, inset=20)
    if flow.job and shot.job and flow.job.folder == shot.job.folder and m_active():
        from ..work import desk

        desk.review_notes(box, context, shot)
        more = ui.folded(
            box, bpy.context.window_manager, 'm3ds_notes_more', t('more_fold')
        )  # open / done / ask for each note
        if more is not None:
            desk.review_status(more, context, shot)
    elif shot.marks:
        ui.do(box, 'marks', 'marks')


def m_active():
    return model.now.step > 1


def people_tools(layout, context, m):
    """Add or remove a person, folded away: it belongs to naming the people (the buttons are the same as the ones in Fix)"""
    from ..work import desk

    shown = m.drawer == 'add_person'
    zh, en = texts.TEXTS['id_add_remove']
    box = layout.box()
    desk.op(box, 'drawer', zh, en, 'add_person', icon='TRIA_DOWN' if shown else 'TRIA_RIGHT')
    if not shown:
        return
    ui.paragraph(box, context, t('id_add_about'), inset=20)
    ui.button(box, None, 'm3ds.place', icon='ADD', text=t('id_add'), kind='person')
    if m.people:
        who = m.people[min(m.asked, len(m.people) - 1)].name or t('id_this_person')
        ui.paragraph(box, context, t('id_remove_about', who=who), inset=20)
        ui.button(box, None, 'm3ds.do', icon='REMOVE', text=t('id_remove', who=who), what='remove_here')


def remove_here():
    """Remove the person asked about, from Identify; the question goes on with the first person that is left"""
    m = model.now
    if m.peek or m.inspecting or m.progress is not None or m.preview or not m.people:
        return
    before = len(m.people)
    bpy.ops.m3ds.work(what='remove_person')  # the same press as in Fix: same guards, same Undo step
    if len(m.people) == before:
        return
    if m.people:
        flow.ask(0)
    else:
        bpy.context.window_manager.m3ds_who = ''
