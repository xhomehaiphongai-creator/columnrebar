# -*- coding: utf-8 -*-

import codecs
import clr
clr.AddReference("System")
clr.AddReference("System.Windows.Forms")
clr.AddReference("System.Drawing")

import System.Windows.Forms as WinForms
import System.Drawing as Drawing
from pyrevit import forms


def write_debug_file(path, lines):
    f = codecs.open(path, "w", "utf-8")
    try:
        f.write("\r\n".join(lines))
    finally:
        f.close()


def show_debug_ui(title, lines, fallback_path=None):
    text = "\r\n".join(lines)

    try:
        form = WinForms.Form()
        form.Text = title
        form.Width = 1200
        form.Height = 900
        form.StartPosition = WinForms.FormStartPosition.CenterScreen
        form.TopMost = True

        tb = WinForms.TextBox()
        tb.Multiline = True
        tb.ReadOnly = True
        tb.ScrollBars = WinForms.ScrollBars.Both
        tb.WordWrap = False
        tb.Dock = WinForms.DockStyle.Fill
        tb.Font = Drawing.Font("Consolas", 10.0)
        tb.Text = text

        form.Controls.Add(tb)
        form.ShowDialog()
        return
    except:
        pass

    msg = text
    if fallback_path:
        msg += "\n\nDebug file: {}".format(fallback_path)

    forms.alert(msg, title=title, warn_icon=False)