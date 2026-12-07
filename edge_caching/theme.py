"""The look: one dark theme in Dracula's palette, drawn by ttk.

tkinter has no dark mode to turn on. Measured on this host: Tk **8.6**, whose
themes are `clam`, `alt`, `default`, `classic` - all light; the `appearance`
attribute that Tk 9.0 added does nothing on X11, and Tk 9.1's dark mode is
Windows and macOS only. So the palette is the app's to set, and by decision
it is **always dark**: no light fallback, no system probe.

The palette is Dracula's, taken from draculatheme.com's own table, and it is
applied through `clam`'s elements rather than a theme file: the ready-made
tkinter theme packs (sun-valley and its like) carry one PNG per widget state,
and this window draws six kinds of widget only, so stating the colours here
costs less than shipping their assets. The row colours the table already
used survive the change of hue: blue becomes Dracula cyan, green and red
stay what they are.
"""

import tkinter.ttk as ttk

BG = "#282a36"          #: Dracula background: the window, the table body
SURFACE = "#44475a"     #: current line: buttons, the table heading
EDGE = "#6272a4"        #: comments: disabled text, muted parts
TEXT = "#f8f8f2"        #: foreground
ACCENT = "#bd93f9"      #: purple: focus ring, selection
CYAN = "#8be9fd"        #: a row that stays
GREEN = "#50fa7b"       #: a row going in as new
RED = "#ff5555"         #: a row out of the file
AMBER = "#ffb86c"       #: the state after a send, and while a read is running

THEME = "dracula"

#: Styles for the connection label: the state is the colour, too.
LINK_STYLES = {"on": "LinkOn.TLabel", "off": "LinkOff.TLabel",
               "sent": "LinkSent.TLabel", "reading": "LinkReading.TLabel"}


def apply(root, style: ttk.Style | None = None) -> ttk.Style:
    """Install the theme, then hand the style object back to the caller.

    Called once, before any widget is built, so every widget this window
    creates is drawn with it. The classic ``tk`` widgets are not covered by a
    ttk theme, and the file dialogs are made of them, so the palette goes
    through Tk's own option database as well.
    """

    style = style or ttk.Style()
    style.theme_create(THEME, parent="clam")
    style.theme_use(THEME)

    root.tk_setPalette(background=BG, foreground=TEXT, highlightColor=ACCENT,
                       selectBackground=SURFACE, selectForeground=TEXT,
                       activeBackground=SURFACE, activeForeground=TEXT,
                       disabledForeground=EDGE,
                       menuBackground=SURFACE, menuForeground=TEXT,
                       menuActiveBackground=EDGE, menuActiveForeground=TEXT)

    style.configure(".", background=BG, foreground=TEXT, troughcolor=BG,
                    focuscolor=ACCENT, selectbackground=SURFACE,
                    selectforeground=TEXT, borderwidth=1, relief="flat")
    style.map(".", foreground=[("disabled", EDGE)])

    style.configure("TFrame", background=BG)
    style.configure("TLabel", background=BG, foreground=TEXT)
    for state, colour in (("on", GREEN), ("off", RED), ("sent", AMBER),
                          ("reading", AMBER)):
        style.configure(LINK_STYLES[state], background=BG, foreground=colour)

    # A flat button that sinks when pressed; a disabled one drops to the
    # window colour with muted text, which is how the gated buttons read.
    style.configure("TButton", background=SURFACE, foreground=TEXT,
                    padding=(10, 6), relief="flat", borderwidth=1)
    style.map("TButton",
              background=[("disabled", BG), ("pressed", SURFACE),
                          ("active", SURFACE), ("!disabled", SURFACE)],
              foreground=[("disabled", EDGE)],
              relief=[("pressed", "sunken")],
              bordercolor=[("disabled", EDGE), ("!disabled", BG)],
              lightcolor=[("pressed", BG), ("!disabled", SURFACE)],
              darkcolor=[("pressed", BG), ("!disabled", SURFACE)])

    # The table: roomy rows, dark body. Tk's own man page for ttk::treeview
    # gives the heading its own style class, ``Heading``, which clam obeys:
    # the ``Treeheading`` and ``Treecell`` names ttk's themes configure are
    # measured inert on this Tk (8.6), so the heading band goes on Heading.
    style.configure("Treeview", background=BG, fieldbackground=BG,
                    foreground=TEXT, rowheight=22, borderwidth=0)
    # A clicked row is never drawn as selected. In this table the colour of a
    # row IS its meaning (stay, new, out), so the selected state carries the
    # row's own dark background instead of a tint - clam's selection colour,
    # and the EDGE value that used to sit here, both read as a pale band over
    # the row - and gui.py clears the selection on every click, which is what
    # keeps the row's text colour that of its tag rather than this mapping.
    style.map("Treeview", fieldbackground=[("selected", BG)],
              background=[("selected", BG)],
              foreground=[("selected", TEXT)])
    style.configure("Heading", background=SURFACE, foreground=TEXT,
                    borderwidth=0)

    for orient in ("Vertical", "Horizontal"):
        style.configure(f"{orient}.TScrollbar", background=SURFACE,
                        troughcolor=BG, arrowcolor=TEXT, relief="flat",
                        borderwidth=0, gripcount=0, arrowsize=12)
    return style
