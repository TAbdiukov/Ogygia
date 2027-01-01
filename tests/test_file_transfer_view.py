"""Truthful host-only transfer presentation and SDL event ownership."""
from dataclasses import replace

import pytest

from phoneemu.file_transfer_view import TransferView
from phoneemu.menu_bar import DESTRUCTIVE_BUTTON_FILL
from ot756.window import OT756_WINDOW
from test_ot756_text_host import ui, post, queued  # noqa: F401


def progress(**changes):
    value = dict(filename='Actraiser.JAR', size=97609, stage='sending', accepted=32768,
                 verified=0, durable=False, java=True, java_install_requested=False,
                 installed=False, active=True)
    value.update(changes)
    return value


def update(ui, **changes):
    value = progress()
    value.update(changes)
    ui.set_file_transfer(value)
    ui.present()
    return ui.file_transfer_panel


def click(ui, point):
    post(ui, ui.pg.MOUSEBUTTONDOWN, button=1, pos=point)
    post(ui, ui.pg.MOUSEBUTTONUP, button=1, pos=point)
    assert ui.pump()


def test_acceptance_and_full_byte_readback_do_not_claim_durability_or_eof():
    value = progress()
    value.update(accepted=97609, verified=97609, stage='verifying')
    view = TransferView.from_progress(value)
    assert view.fraction == 1
    assert not view.durable and not view.verification_complete
    assert dict((name, state) for name, _, state in view.steps)['verifying'] == 'active'
    assert 'Saved' not in view.title and 'Installed' not in view.title


def test_java_queue_acceptance_waits_for_original_installation_completion():
    value = progress()
    value.update(stage='installing', accepted=97609, verified=97609, durable=True,
                 java_install_requested=True, active=False)
    view = TransferView.from_progress(value)
    assert view.title == 'Waiting for installation on the phone'
    assert view.compact_status == 'Install pending'
    assert view.steps[-1] == ('installing', 'Install', 'active')
    assert all(state == 'done' for _, _, state in view.steps[:-1])
    value['installed'] = True
    installed = TransferView.from_progress(value)
    assert installed.title == 'Installed on the phone' and installed.steps[-1][-1] == 'done'
    assert installed.compact_status == 'Installed'


def test_post_install_native_readback_stays_active_until_final_idle():
    view = TransferView.from_progress(progress(stage='verifying', accepted=97609, verified=32768,
        durable=True, java_install_requested=True, installation_accepted=True,
        completed=['sending', 'cleanup', 'verifying']))
    assert view.title == 'Finishing installation' and view.compact_status == 'Finishing install'
    assert 0 < view.fraction < 1 and not view.installed
    states = dict((name, state) for name, _, state in view.steps)
    assert states['verifying'] == states['installing'] == 'active'


def test_installer_rejection_marks_install_step_after_the_verified_request():
    view = TransferView.from_progress(progress(stage='error', active=False, accepted=97609,
        verified=97609, java_install_requested=True, rejected=True, error='Firmware reason 4'))
    assert all(state == 'done' for _, _, state in view.steps[:-1])
    assert view.steps[-1] == ('installing', 'Install', 'error')


def test_progress_snapshot_is_copied_and_irrelevant_tick_updates_do_not_redraw(ui):
    value = progress()
    value['completed'] = ['sending']
    ui.set_file_transfer(value)
    value['accepted'] = 1
    value['completed'].append('installing')
    assert ui.file_transfer_panel.progress.accepted == 32768
    assert ui.file_transfer_panel.progress.completed == ('sending',)
    ui.dirty = False
    same = progress()
    same.update(completed=['sending'], quanta=100)
    ui.set_file_transfer(same)
    assert not ui.dirty


def test_cleanup_shows_storage_commits_in_open_and_compact_views(ui):
    panel = update(ui, stage='cleanup', storage_commits=0)
    assert panel.progress.storage_status == '0 storage commits'
    ui.dismiss_file_transfer()
    update(ui, stage='cleanup', storage_commits=1280)
    assert not panel.visible
    assert panel.progress.compact_status == '1,280+ storage commits'
    assert not panel.progress.durable and panel.progress.verified == 0
    update(ui, stage='verifying', storage_commits=1280)
    assert panel.progress.storage_status is None


def test_ot756_java_transfer_has_queue_step_and_shows_estimated_storage_progress(ui):
    panel = update(ui, stage='queue', accepted=0, queue_check=True, queue_length=42, finalize_step=True)
    assert len(panel.progress.steps) == 6
    assert panel.progress.steps[0] == ('queue', 'Queue', 'active')
    assert panel.progress.compact_status == 'Queue 42'
    update(ui, stage='waiting', accepted=0, queue_check=True, queue_length=0, completed=['queue'])
    assert panel.progress.steps[:2] == (('queue', 'Queue', 'done'), ('sending', 'Send', 'active'))
    update(ui, stage='cleanup', queue_check=True, queue_length=7, completed=['queue'],
           storage_commits=256, storage_phase='Reclaiming', storage_percent=72)
    assert panel.progress.fraction == .72
    assert panel.progress.storage_status == 'Reclaiming · ~72% · 256+ storage commits'
    ui.dismiss_file_transfer()
    assert panel.progress.compact_status == 'Reclaiming · ~72% · 256+ storage commits'
    assert panel.progress.queue_status == 'Queue 7'


def test_final_drain_keeps_storage_and_verify_checked(ui):
    panel = update(ui, stage='finalizing', accepted=97609, verified=97609, queue_check=True,
                   queue_length=2, verification_complete=True, finalize_step=True,
                   completed=['queue', 'sending', 'cleanup', 'verifying'])
    view = panel.progress
    assert view.title == 'Finalizing storage' and view.durable is False
    assert all(state == 'done' for _, _, state in view.steps[:4])
    assert view.steps[-2:] == (('finalizing', 'Commit', 'active'), ('installing', 'Install', 'pending'))


def test_storage_wait_before_file_open_keeps_send_pending(ui):
    panel = update(ui, stage='waiting', storage_commits=128, accepted=0)
    view = panel.progress
    assert view.title == 'Waiting for phone storage'
    assert view.fraction is None
    assert view.compact_status == '128+ storage commits'
    assert view.steps[0] == ('sending', 'Send', 'pending')


def test_dismiss_and_reopen_controls_never_press_phone_keys_or_cancel(ui):
    panel = update(ui)
    click(ui, panel.dismiss_rect.center)
    assert not panel.visible and not ui.closed
    assert not any(rect.colliderect(panel.reopen_rect) for rect, _, _ in ui.buttons)
    assert ui.machine.contact_calls == [] and ui.take_action() is None
    assert not ui.host_commands and queued(ui) == ''
    ui.set_file_transfer(progress())
    assert not panel.visible
    click(ui, panel.reopen_rect.center)
    assert panel.visible and ui.machine.contact_calls == []
    click(ui, (panel.rect.left+22, panel.rect.top+110))
    assert ui.machine.contact_calls == [] and ui.take_action() is None


@pytest.mark.parametrize('key_name,text', (('K_ESCAPE', ''), ('K_RETURN', ''), ('K_SPACE', ' ')))
def test_dialog_keyboard_controls_consume_keyup_and_text_after_hiding(ui, key_name, text):
    panel = update(ui)
    key = getattr(ui.pg, key_name)
    post(ui, ui.pg.KEYDOWN, key=key, unicode=text)
    if text:
        post(ui, ui.pg.TEXTINPUT, text=text)
    post(ui, ui.pg.KEYUP, key=key)
    assert ui.pump()
    assert not panel.visible and ui.machine.contact_calls == [] and queued(ui) == ''


@pytest.mark.parametrize('keyboard', [False, True], ids=['mouse', 'tab-and-enter'])
def test_cancel_button_routes_one_host_action_and_disabled_cancel_does_nothing(ui, keyboard):
    panel = update(ui, can_cancel=True)
    sample = panel.cancel_rect.left + 8, panel.cancel_rect.centery
    assert ui.screen.get_at(sample) == ui.pg.Color(*DESTRUCTIVE_BUTTON_FILL)
    if keyboard:
        for key in (ui.pg.K_TAB, ui.pg.K_RETURN):
            post(ui, ui.pg.KEYDOWN, key=key)
            post(ui, ui.pg.KEYUP, key=key)
        assert ui.pump()
    else:
        click(ui, panel.cancel_rect.center)
    assert ui.take_action() == 'cancel_file_transfer_requested'
    assert ui.take_action() is None and panel.visible and ui.machine.contact_calls == []

    update(ui, stage='cleanup', cancelling=True, can_cancel=False)
    assert panel.progress.title == 'Cancelling transfer'
    assert ui.screen.get_at(sample) == ui.pg.Color(86, 53, 59)
    click(ui, panel.cancel_rect.center)
    assert ui.take_action() is None
    update(ui, stage='cancelled', active=False)
    assert panel.progress.title == 'Transfer cancelled' and not panel.progress.can_cancel


def test_panel_is_modeless_for_phone_keyboard_and_host_menus(ui):
    panel = update(ui)
    post(ui, ui.pg.KEYDOWN, key=ui.pg.K_UP, scancode=ui.pg.KSCAN_UP, unicode='')
    post(ui, ui.pg.KEYUP, key=ui.pg.K_UP, scancode=ui.pg.KSCAN_UP)
    assert ui.pump()
    assert ui.machine.contact_calls == [('up', True), ('up', False)]
    click(ui, ui.menu_tabs['phone'].center)
    assert ui.menu_open and ui.menu_group == 'phone' and panel.visible


def test_native_rejection_is_clear_reopens_hidden_panel_and_dismisses_without_close(ui):
    panel = update(ui)
    ui.dismiss_file_transfer()
    update(ui, stage='error', rejected=True, active=False,
           error='The phone rejected this application: unsupported profile.', accepted=97609)
    assert panel.visible and panel.progress.title == 'Phone rejected this file'
    assert 'unsupported profile' in panel.progress.description
    assert not panel.progress.installed and not panel.progress.durable
    click(ui, panel.dismiss_rect.center)
    assert not panel.visible and not ui.closed and ui.machine.contact_calls == []


def test_panel_fits_resizes_and_rebind_clears_old_transfer(ui):
    from test_ot756_text_host import host_machine
    panel = update(ui, stage='cleanup', accepted=97609)
    for size in ((620, 510), (1000, 760)):
        ui.resize(size)
        ui.present()
        assert ui.screen.get_rect().contains(panel.rect)
        assert panel.rect.contains(panel.dismiss_rect)
    ui.rebind(host_machine())
    assert panel.progress is None and not panel.visible


def test_file_transfer_remains_opt_in(ui):
    ui.spec = replace(OT756_WINDOW, file_transfer_supported=False)
    ui.set_file_transfer(progress())
    assert ui.file_transfer_panel.progress is None


def test_long_unicode_filename_and_rejection_reason_render_within_card(ui):
    panel = update(ui, filename='Очень длинное имя '+('A'*200)+'.JAR', stage='rejected', active=False,
                   error='Unsupported application manifest. '+('VeryLongWord'*40))
    assert panel.progress.rejected
    ui.present()
    assert ui.screen.get_rect().contains(panel.rect)
