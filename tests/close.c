#include <X11/Xlib.h>
#include <stdlib.h>
int main(int n,char**v){Display*d=XOpenDisplay(NULL);if(!d||n!=2)return 1; XEvent e={0};e.xclient.type=ClientMessage;e.xclient.window=strtol(v[1],0,0);e.xclient.message_type=XInternAtom(d,"WM_PROTOCOLS",False);e.xclient.format=32;e.xclient.data.l[0]=XInternAtom(d,"WM_DELETE_WINDOW",False);XSendEvent(d,e.xclient.window,0,0,&e);XSync(d,0);}
