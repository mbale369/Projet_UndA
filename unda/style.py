"""X-Ray Black 3.0 for GTK 3: one stylesheet, two token sets.

Stable legend, always paired with a sign or a word:
amber = action, jade = measured, engraved or ready, copper = problem, titanium = structure.
On the board: amethyst = turnover holes, sapphire = drilled, ivory = cut out.
"""
import os
from string import Template
from gi.repository import Gio
from .preferences import current

# The theme of the PC must never show through: a dark sidebar under dark text
# made the file chooser unreadable. UndA starts from Adwaita, built into GTK 3,
# in the variant of its own palette. GTK_THEME would win over it.
FORCED=os.environ.pop('GTK_THEME','')
BASE='Adwaita'

DARK=dict(bg='#101011',glow='#2b2b2d',surface='#1b1b1d',alt='#232325',raised='#2c2c2e',border='#3a3a3c',
    control='#7c7c7a',text='#e8e6df',muted='#b9b9b5',titanium='#adb8c1',strong='#f2f5f7',
    action='#d8a45d',hover='#e6b878',ink='#1a1206',ok='#7fcdb5',warn='#e9bd80',bad='#eba891',
    plate='#a6b0ab',shade='#000000',flip='#b9a6e6',drill='#86b4f6')
LIGHT=dict(bg='#efede7',glow='#fbfaf7',surface='#fbfaf7',alt='#f3f1eb',raised='#e6e3db',border='#d3d0c7',
    control='#7d7a72',text='#1b1b1d',muted='#4c4b46',titanium='#56616a',strong='#1b1b1d',
    action='#744709',hover='#5f3a08',ink='#fffaf0',ok='#165443',warn='#6b400a',bad='#823018',
    plate='#8d9893',shade='#3c3424',flip='#5a3f9c',drill='#1d5299')

# Themes such as Yaru-dark style nested nodes themselves. Every foreground is
# therefore paired with its background, on the node that paints it.
CSS=Template("""
window,dialog,messagedialog {background-color:$bg; background-image:radial-gradient(ellipse at top left,$glow,$bg 72%); color:$text;}
scrolledwindow,viewport,stack,.plain {background:transparent; border:none;}
decoration {border-radius:12px 12px 0 0;}
headerbar,actionbar {background:$surface; color:$text; border-color:$border; box-shadow:none;}
label {color:$text; font-size:15px; text-shadow:none; opacity:1;}
#brand {font-size:25px; font-weight:bold;}
#badge {color:$muted; font-size:13px; font-weight:bold;}
#title {color:$strong; font-size:20px; font-weight:bold;}
#fine,#port_note {color:$muted; font-size:14px;}
#step {color:$strong; font-size:15px; font-weight:bold;}
#warning {color:$warn; font-size:14px;}
#status {color:$text; font-size:15px;}
.ok label,label.ok {color:$ok;} .warn label,label.warn {color:$warn;} .bad label,label.bad {color:$bad;}
#fine.ok {color:$ok;} #fine.warn {color:$warn;} #fine.bad {color:$bad;}

#panel,.card {background-color:$surface; background-image:linear-gradient(150deg,$alt,$surface 46%); border:1px solid $border; border-radius:14px; padding:16px;}
.card.tight {padding:9px 12px;}
#tabs > header tab {padding:7px 10px;} .segments button {padding:7px 9px;}
#files row {padding:3px 8px;}
#files {border:1px solid $border; border-radius:9px;}
#badge.bad {color:$bad;}
.pill {background:$surface; border:1px solid $border; border-radius:16px; padding:5px 13px;}
.notice {background:$surface; border:1px solid $border; border-left:4px solid $titanium; border-radius:10px; padding:10px 14px;}
.notice.ok {border-left-color:$ok;} .notice.warn {border-left-color:$action;} .notice.bad {border-left-color:$bad;}

button,combobox button,menubutton button {background:$surface; background-image:none; color:$text; border:1px solid $control; border-radius:9px; padding:8px 14px; min-height:22px; box-shadow:none; text-shadow:none; -gtk-icon-shadow:none;}
button label,combobox cellview,combobox arrow,button image {color:$text;}
button:hover,combobox button:hover {background:$raised;}
button:active,combobox button:checked {background:$border;}
button:disabled,button:disabled label,button:disabled image {color:$muted; opacity:1;}
button:disabled {background:$surface; border:1px dashed $control;}
button:focus,entry:focus,spinbutton:focus,combobox button:focus,switch:focus,row:focus,notebook tab:focus {outline:2px solid $action; outline-offset:2px;}
#ghost {background:transparent; border-color:transparent;} #ghost:hover {background:$raised;}
#action {background:$action; border-color:$action;} #action label {color:$ink; font-weight:bold;}
#action:hover {background:$hover; border-color:$hover;}
#action:disabled {background:$surface; border:1px dashed $control;} #action:disabled label {color:$muted;}
#stop {background:$bad; border-color:$bad;} #stop label {color:$ink; font-weight:bold;} #stop:hover {background:$text;}
#stop:disabled {background:$surface; border:1px dashed $control;} #stop:disabled label {color:$muted;}
#axis {padding:3px; min-width:56px; min-height:40px;} #axis label {font-size:14px; font-weight:bold;}
#figure {color:$strong; font-size:23px; font-weight:bold;} #small {padding:4px 10px;}
#console,#console text {font-family:monospace; font-size:13px; background:$bg; color:$text;}
#drop {background:$alt; border:1px dashed $control; padding:12px;} #drop:hover {background:$raised; border-color:$action;}
.segments button {border-radius:0; margin:0;} .segments button:first-child {border-radius:9px 0 0 9px;}
.segments button:last-child {border-radius:0 9px 9px 0;} .segments button:only-child {border-radius:9px;}
.segments button:checked {background:$raised; border-color:$action; box-shadow:inset 0 -3px $action;}
.segments button:checked label {color:$strong; font-weight:bold;}

entry,spinbutton,spinbutton entry {background:$bg; color:$text; border:1px solid $control; border-radius:9px; box-shadow:none; text-shadow:none; caret-color:$text; min-height:36px;}
spinbutton entry {border:none;} entry {padding:0 11px;}
spinbutton button {background:$surface; border:none; border-left:1px solid $border; border-radius:0; padding:0 12px;}
entry selection,label selection {background:$action; color:$ink;}
switch {background:$raised; border:1px solid $control; border-radius:16px; color:$text; font-size:12px;}
switch slider {background:$titanium; border:1px solid $control; border-radius:50%; min-width:22px; min-height:22px; box-shadow:none;}
switch:checked {background:$action; border-color:$action; color:$ink;} switch:checked slider {background:$surface; border-color:$action;}
switch image {color:inherit;} switch:focus {box-shadow:none;}
progressbar trough {background:$raised; border:none; border-radius:6px; min-height:7px;}
progressbar progress {background:$ok; border:none; border-radius:6px; min-height:7px;}

notebook,notebook > stack,notebook > stack > * {background:transparent; border:none;}
notebook > header {background:transparent; border:none; border-bottom:1px solid $border; padding:0;}
notebook > header tab {background:transparent; border:none; box-shadow:none; padding:9px 14px;}
notebook > header tab label {color:$muted; font-weight:normal;}
notebook > header tab:hover {background:$raised;}
notebook > header tab:checked {box-shadow:inset 0 -3px $action;}
notebook > header tab:checked label {color:$strong; font-weight:bold;}
list,row {background:transparent; color:$text;}
row {border-bottom:1px solid $border; padding:4px;} row:hover {background:$alt;}
row:selected,row:selected:hover {background:$raised; box-shadow:inset 3px 0 $action;} row:selected label {color:$strong;}
menu,popover,popover.background,.context-menu {background:$surface; color:$text; border:1px solid $border;}
menuitem {background:transparent; color:$text; padding:8px 12px;} menuitem label {color:$text;}
menuitem:hover {background:$raised;} menuitem:hover label {color:$strong;}
treeview,textview,textview text {background:$surface; color:$text;}
scrollbar {background:transparent; border:none;} scrollbar slider {background:$control; border-radius:6px; min-width:6px; min-height:6px;}
placessidebar,placessidebar > viewport,placessidebar list,.sidebar {background:$alt; color:$text; border-color:$border;}
placessidebar row label,placessidebar row image {color:$text;} placessidebar row:selected label {color:$strong;}
filechooser,filechooser stack,filechooser box,filechooser paned,.path-bar,pathbar {background-color:transparent; color:$text;}
filechooser #pathbarbox,filechooser actionbar {background:$surface; border-color:$border;}
filechooser .dialog-action-box,.dialog-action-area {background:transparent;}
treeview header button,treeview.view header button {background:$alt; color:$text; border-radius:0; border-width:0 1px 1px 0; border-color:$border;}
treeview.view:selected,treeview.view:selected:focus,textview text selection {background:$action; color:$ink;}
paned > separator,separator {background:$border;} infobar,infobar > revealer > box {background:$raised; color:$text;}
checkbutton check,radiobutton radio,check,radio {background:$surface; color:$ink; border:1px solid $control;}
check:checked,radio:checked {background:$action; color:$ink; border-color:$action;}
image,spinner {color:$text; -gtk-icon-shadow:none;} link,button.link label {color:$action;}
tooltip,tooltip.background {background:$raised; border:1px solid $border;} tooltip label {color:$text;}
""")


def tokens(is_light):
    return LIGHT if is_light else DARK


def css(is_light):
    return CSS.substitute(tokens(is_light)).encode()


def desktop():
    source=Gio.SettingsSchemaSource.get_default()
    schema=source.lookup('org.gnome.desktop.interface',True) if source else None
    if schema and schema.has_key('color-scheme'):
        return Gio.Settings.new('org.gnome.desktop.interface')


class PcTheme:
    """Light or dark choice of the PC, read before UndA puts its own base in place."""

    def __init__(self,gtk):
        self.gtk=gtk
        self.read()

    def read(self):
        for name in ('gtk-theme-name','gtk-application-prefer-dark-theme'):
            self.gtk.reset_property(name)
        self.name=FORCED or self.gtk.get_property('gtk-theme-name') or ''
        self.dark=bool(self.gtk.get_property('gtk-application-prefer-dark-theme'))

    def apply(self,is_light):
        """Same base everywhere, in the variant of the palette."""
        for name,value in (('gtk-theme-name',BASE),('gtk-application-prefer-dark-theme',not is_light)):
            if self.gtk.get_property(name)!=value:self.gtk.set_property(name,value)


def light(pc,system):
    if current['theme']!='system':
        return current['theme']=='light'
    if system:
        scheme=system.get_string('color-scheme')
        if scheme in ('prefer-light','prefer-dark'):
            return scheme=='prefer-light'
    return not ('dark' in pc.name.lower() or pc.dark)
