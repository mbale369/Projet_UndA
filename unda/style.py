"""System appearance with explicit graphite and light overrides."""
from gi.repository import Gio, Gtk
from .preferences import current

# GTK can keep a dark notebook stack, even when the dialog background is light.
# Define both sides of each foreground/background pair, including nested nodes.
LIGHT=b"""
#unda-dialog, #unda-dialog > box, #unda-body {background-color:#dfe2e0; background-image:none;}
#unda-dialog #message, #unda-dialog #title, #unda-dialog checkbutton label {color:#17242c;}
#unda-dialog #fine {color:#273b46;}

window,dialog,headerbar,actionbar,notebook header {
    background:#cbd1d3; color:#17242c; border-color:#839197; box-shadow:none;
}
notebook,notebook stack,notebook stack > grid,viewport,list,row,treeview,
menu,menuitem,popover,popover.background,infobar {
    background:#dfe2e0; color:#17242c; border-color:#879498;
}
window > scrolledwindow > viewport {background:transparent;}
label,headerbar label,notebook tab label,dialog label,checkbutton label,
combobox cellview,combobox arrow,spinbutton button,button image,menuitem label {
    color:#17242c; text-shadow:none; -gtk-icon-shadow:none; opacity:1;
}
#badge {color:#193e5e; font-size:13px;}
#warning {color:#522905; font-size:16px;}
#fine {color:#273b46; font-size:15px;}
#panel {background:#dfe2e0; border-color:#94a1a5;}
notebook header tabs tab {background:transparent; box-shadow:none;}
notebook header tabs tab:checked {background:#dfe2e0; box-shadow:inset 0 -3px #204f70;}
notebook header tabs tab:checked label {color:#183951; font-weight:bold;}
button,combobox button,spinbutton,entry,spinbutton button {
    background:#e7e9e6; color:#17242c; border:1px solid #63747b;
    box-shadow:none; text-shadow:none; caret-color:#17242c;
}
entry placeholder,entry:disabled,spinbutton:disabled {color:#384b55; opacity:1;}
button:hover,combobox button:hover,spinbutton button:hover,menuitem:hover,
row:hover,notebook header tabs tab:hover {background:#c6d7df; color:#17242c;}
button:active,combobox button:checked,row:selected,row:selected:hover,
treeview:selected,menuitem:selected,menuitem:disabled {background:#b6cdd8; color:#14232c;}
row:selected label,row:selected #fine,row:selected #badge,menuitem:hover label {color:#14232c;}
button:focus,entry:focus,spinbutton:focus,combobox button:focus,checkbutton:focus,
row:focus,notebook tab:focus {
    outline:2px solid #174d72; outline-offset:2px; border-color:#174d72;
}
checkbutton check {background:#e7e9e6; border:1px solid #546873; color:#17242c;}
checkbutton check:checked,selection {background:#214d6c; color:#f4f6f4;}
#drop {background:#d1dee3; border:1px dashed #3d5d6c;}
#drop:hover {background:#c2d5dd;}
#drop:focus {border-color:#174d72; box-shadow:0 0 0 2px #a86d25;}
#status {color:#183951;}
#port_note {color:#273b46;}
#action {background:#224b69; border-color:#173c56;}
#action:hover {background:#173b57;}
#action:active {background:#122f46;}
#action label {color:#f4f6f4;}
button:disabled,#action:disabled,combobox button:disabled {
    background:#cbd1d3; opacity:1; border-color:#7a8a90; border-style:dashed;
}
button:disabled label,#action:disabled label,button:disabled image {
    color:#394c55; opacity:1;
}
tooltip,tooltip.background {background:#233843;}
tooltip label {color:#f4f6f4;}
"""

def desktop():
    source=Gio.SettingsSchemaSource.get_default()
    schema=source.lookup('org.gnome.desktop.interface',True) if source else None
    if schema and schema.has_key('color-scheme'):
        return Gio.Settings.new('org.gnome.desktop.interface')


def light(gtk,system):
    if current['theme']!='system':
        return current['theme']=='light'
    if system:
        scheme=system.get_string('color-scheme')
        if scheme in ('prefer-light','prefer-dark'):
            return scheme=='prefer-light'
    name=gtk.get_property('gtk-theme-name').lower()
    return not ('dark' in name or gtk.get_property('gtk-application-prefer-dark-theme'))
