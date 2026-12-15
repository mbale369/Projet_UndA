"""System appearance with explicit graphite and light overrides."""
from gi.repository import Gio, Gtk
from .preferences import current

LIGHT=b"""
headerbar {background:#edf2f8;}
window,dialog {background:linear-gradient(to bottom right,#f7f9fc,#e9eff6);color:#182430;}
label,#action label {color:#172334;}
#badge {color:#215590;}
#warning {color:#784100;}
#fine {color:#40556a;}
#panel {background:linear-gradient(to bottom right,#ffffff,#f0f5fb);border-color:#bdccda;}
button,combobox button,menu,menuitem,list,row,treeview,entry,spinbutton {background:#ffffff;border-color:#becddb;color:#172334;}
button:hover,menuitem:hover,row:selected {background:#e0edff;}
button:focus {border-color:#175db4;}
#drop {border-color:#3169a4;}
#action {background:linear-gradient(#2464ad,#184e90);border-color:#164681;}
#action label {color:#ffffff;}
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
