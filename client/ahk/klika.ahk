; client/ahk/klika.ahk
; KLIKA panel launcher for managed PCs where the unsigned native client cannot run.
; Needs AutoHotkey v2 and Microsoft Edge. Not tested on a real Windows host.
; Login: this script never touches the device token. The first time, type the token into
; the panel login form; the HttpOnly cookie then stays in the dedicated Edge profile
; (%APPDATA%\klika-edge), so later runs are already signed in.
#Requires AutoHotkey v2.0
#SingleInstance Force
CoordMode "Mouse", "Screen"

PanelW := 420
PanelH := 640
ShortcutPath := A_Startup "\KLIKA.lnk"

A_IconTip := "KLIKA"
A_TrayMenu.Delete()
A_TrayMenu.Add("Open KLIKA", (*) => Trigger(false))
A_TrayMenu.Add("Start with Windows", ToggleStartup)
A_TrayMenu.Add("Exit", (*) => ExitApp())
if FileExist(ShortcutPath)
    A_TrayMenu.Check("Start with Windows")

; Win+Y: the vkE8 key press masks the Win key so the Start menu does not open on release.
$#y:: {
    Send "{Blind}{vkE8}"
    Trigger()
}
^!y:: Trigger()
XButton1:: Trigger()

ToggleStartup(*) {
    if FileExist(ShortcutPath) {
        FileDelete ShortcutPath
        A_TrayMenu.Uncheck("Start with Windows")
    } else {
        FileCreateShortcut A_ScriptFullPath, ShortcutPath, A_ScriptDir
        A_TrayMenu.Check("Start with Windows")
    }
}

Trigger(capture := true) {
    selection := ""
    if capture {
        saved := ClipboardAll()
        try {
            A_Clipboard := ""
            ; Wait for the trigger modifiers to go up, otherwise Win/Alt turn Ctrl+C into another chord.
            KeyWait "LWin", "T0.6"
            KeyWait "RWin", "T0.6"
            KeyWait "LAlt", "T0.6"
            KeyWait "RAlt", "T0.6"
            Send "^c"
            if ClipWait(0.4)
                selection := A_Clipboard
        } finally {
            A_Clipboard := saved
        }
        ; Cap: the text goes on the Edge command line URL-encoded. Worst case is 9 characters
        ; per 3-byte character (27000 for 3000), still under the 32767 command line limit.
        selection := SubStr(selection, 1, 3000)
    }
    OpenPanel(selection)
}

OpenPanel(selection) {
    url := ReadBaseUrl()
    if SubStr(url, 1, 8) != "https://" {
        MsgBox "KLIKA: set an https url in klika.ini (url=https://...) or the KLIKA_URL variable.", "KLIKA", 0x10
        return
    }
    if selection != ""
        url .= "/?text=" UrlEncode(selection)

    MouseGetPos &mx, &my
    PlacePanel(mx, my, &x, &y)

    while WinExist("KLIKA ahk_exe msedge.exe") {   ; title match is "starts with" by default
        WinClose
        if !WinWaitClose(, , 1)
            break
    }
    cmd := '"' . FindEdge() . '" --app="' . url . '"'
    cmd .= ' --user-data-dir="' . A_AppData . '\klika-edge"'
    cmd .= ' --window-size=' . PanelW . ',' . PanelH . ' --window-position=' . x . ',' . y
    Run(cmd)
}

ReadBaseUrl() {
    url := IniRead(A_ScriptDir "\klika.ini", "klika", "url", "")
    if url = ""
        url := EnvGet("KLIKA_URL")
    return RTrim(Trim(url), "/")
}

FindEdge() {
    for root in [A_ProgramFiles, A_ProgramFiles " (x86)"] {
        path := root "\Microsoft\Edge\Application\msedge.exe"
        if FileExist(path)
            return path
    }
    return "msedge"
}

; Panel top-left near the cursor, kept inside the work area of the monitor under the cursor.
PlacePanel(mx, my, &x, &y) {
    MonitorGetWorkArea(MonitorGetPrimary(), &left, &top, &right, &bottom)
    Loop MonitorGetCount() {
        MonitorGetWorkArea(A_Index, &l, &t, &r, &b)
        if mx >= l && mx < r && my >= t && my < b {
            left := l, top := t, right := r, bottom := b
            break
        }
    }
    x := Max(left, Min(mx + 12, right - PanelW))
    y := Max(top, Min(my + 12, bottom - PanelH))
}

UrlEncode(str) {
    buf := Buffer(StrPut(str, "UTF-8"))
    StrPut(str, buf, "UTF-8")
    out := ""
    Loop buf.Size - 1 {   ; last byte is the terminating zero
        b := NumGet(buf, A_Index - 1, "UChar")
        if (b >= 0x30 && b <= 0x39) || (b >= 0x41 && b <= 0x5A) || (b >= 0x61 && b <= 0x7A)
            || b = 0x2D || b = 0x2E || b = 0x5F || b = 0x7E
            out .= Chr(b)
        else
            out .= "%" Format("{:02X}", b)
    }
    return out
}
