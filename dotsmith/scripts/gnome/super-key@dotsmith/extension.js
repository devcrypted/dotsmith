// Super alone opens Launchpad Search instead of the overview (spec 0032). Listening for GNOME's own "Super was tapped"
// signal, not for the key, keeps Super+<key> shortcuts working.
import Gio from 'gi://Gio';
import GObject from 'gi://GObject';
import Shell from 'gi://Shell';

import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

const SEARCH = 'launchpad-search@mateusseiboth.github.io';
const MENU = 'arcmenu@arcmenu.com'; // takes Super itself while it is on
const ACTIVE = 1;
const USUAL = Shell.ActionMode.NORMAL | Shell.ActionMode.OVERVIEW; // where GNOME listens for Super

const running = uuid => {
    const extension = Main.extensionManager.lookup(uuid);
    return extension?.state === ACTIVE ? extension.stateObj : null;
};

export default class SuperKeyExtension extends Extension {
    enable() {
        this._keyboard = new Gio.Settings({schema_id: 'org.gnome.desktop.a11y.keyboard'});
        this._overview = GObject.signal_handler_find(global.display, {signalId: 'overlay-key'});
        if (this._overview)
            global.display.block_signal_handler(this._overview);
        global.display.connectObject('overlay-key', () => this._tapped(), this);
    }

    _tapped() {
        if (this._keyboard.get_boolean('stickykeys-enable') || running(MENU))
            return;
        const bar = running(SEARCH)?.session?.overlay;
        if (Main.overview.visible || typeof bar?.toggle !== 'function') {
            Main.overview.toggle();
            return;
        }
        if (!bar.isOpen && Main.actionMode !== Shell.ActionMode.NORMAL)
            return; // a dialog is open
        // While the bar is open GNOME ignores Super, unless told otherwise.
        Main.wm.allowKeybinding('overlay-key', bar.isOpen ? USUAL : Shell.ActionMode.ALL);
        bar.toggle();
    }

    disable() {
        global.display.disconnectObject(this);
        if (this._overview)
            global.display.unblock_signal_handler(this._overview);
        Main.wm.allowKeybinding('overlay-key', USUAL);
        this._overview = null;
        this._keyboard = null;
    }
}
