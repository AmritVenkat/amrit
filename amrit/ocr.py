"""Text in a window's picture, with where each line is, read by Windows' own OCR.

Used only inside `ui_worker`, a short-lived process. The picture stays in memory: it goes to
the Windows OCR engine through a pipe and is never written to disk, logged or sent anywhere.
No model and no extra download: PowerShell 5.1 can call the engine that ships with Windows.
"""

from __future__ import annotations

import base64
import ctypes
import io
import json
import subprocess
from ctypes import wintypes

# reads one base64 PNG line, writes {"lines": [[text, x, y, w, h], ...]}
_SCRIPT = r"""
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.Encoding]::UTF8
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null=[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
$null=[Windows.Graphics.Imaging.BitmapDecoder,Windows.Foundation,ContentType=WindowsRuntime]
$null=[Windows.Storage.Streams.InMemoryRandomAccessStream,Windows.Foundation,ContentType=WindowsRuntime]
$as=([System.WindowsRuntimeSystemExtensions].GetMethods()|?{$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'})[0]
function Wait-Op($op,$t){$k=$as.MakeGenericMethod($t).Invoke($null,@($op));$k.Wait();$k.Result}
$b=[Convert]::FromBase64String([Console]::In.ReadLine())
$s=New-Object Windows.Storage.Streams.InMemoryRandomAccessStream
$o=[System.IO.WindowsRuntimeStreamExtensions]::AsStreamForWrite($s)
$o.Write($b,0,$b.Length);$o.Flush();$s.Seek(0)
$d=Wait-Op ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($s)) ([Windows.Graphics.Imaging.BitmapDecoder])
$i=Wait-Op ($d.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$e=[Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if(-not $e){throw 'no language'}
$r=Wait-Op ($e.RecognizeAsync($i)) ([Windows.Media.Ocr.OcrResult])
$l=@(foreach($n in $r.Lines){,@(@(foreach($w in $n.Words){,@($w.Text,[int]$w.BoundingRect.X,[int]$w.BoundingRect.Y,[int]$w.BoundingRect.Width,[int]$w.BoundingRect.Height)}))})
ConvertTo-Json -Compress -Depth 6 @{lines=$l}
"""


class _Info(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("width", wintypes.LONG), ("height", wintypes.LONG),
                ("planes", wintypes.WORD), ("bits", wintypes.WORD), ("compression", wintypes.DWORD),
                ("rest", wintypes.DWORD * 5), ("colors", wintypes.DWORD * 3)]


def picture(hwnd) -> tuple[bytes, int, int]:
    """(PNG, left, top) of one window, even when another window covers it."""
    from PIL import Image

    u, g, p = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32"), ctypes.c_void_p
    for fn in (u.GetWindowDC, g.CreateCompatibleDC):
        fn.restype, fn.argtypes = p, [p]
    g.CreateDIBSection.restype = p
    g.CreateDIBSection.argtypes = [p, p, wintypes.UINT, ctypes.POINTER(p), p, wintypes.DWORD]
    g.SelectObject.restype, g.SelectObject.argtypes = p, [p, p]
    g.DeleteObject.argtypes = g.DeleteDC.argtypes = [p]
    u.ReleaseDC.argtypes = [p, p]
    u.PrintWindow.argtypes = [p, p, wintypes.UINT]
    r = wintypes.RECT()
    u.GetWindowRect(p(hwnd), ctypes.byref(r))
    w, h = r.right - r.left, r.bottom - r.top
    if not (0 < w <= 8000 and 0 < h <= 8000):
        raise OSError("the window has no size")
    dc = u.GetWindowDC(p(hwnd))
    mem = g.CreateCompatibleDC(dc)
    bits = p()
    info = _Info(size=40, width=w, height=-h, planes=1, bits=32)
    bmp = g.CreateDIBSection(dc, ctypes.byref(info), 0, ctypes.byref(bits), None, 0)
    old = g.SelectObject(mem, bmp)
    try:
        if not u.PrintWindow(p(hwnd), mem, 2):          # PW_RENDERFULLCONTENT
            raise OSError("the window would not show its picture")
        img = Image.frombuffer("RGB", (w, h), ctypes.string_at(bits, w * h * 4), "raw", "BGRX", 0, 1)
    finally:
        g.SelectObject(mem, old)
        g.DeleteObject(bmp)
        g.DeleteDC(mem)
        u.ReleaseDC(p(hwnd), dc)
    out = io.BytesIO()
    img.convert("L").save(out, "PNG", compress_level=1)
    return out.getvalue(), r.left, r.top


def read(png: bytes) -> list[list[list]]:
    """Lines of words, each word [text, x, y, width, height] in picture pixels."""
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand",
                        base64.b64encode(_SCRIPT.encode("utf-16-le")).decode()],
                       input=base64.b64encode(png) + b"\n", capture_output=True, timeout=30,
                       creationflags=0x08000000)
    if r.returncode or not r.stdout.strip():
        raise OSError("Windows could not read the picture")
    return [line for line in json.loads(r.stdout.decode("utf-8"))["lines"] if line]


def text_of(line: list[list]) -> str:
    return " ".join(str(w[0]) for w in line)


def find(lines: list[list[list]], label: str) -> list[tuple[int, int]]:
    """Centres of every place these exact words stand together on one line."""
    def norm(s):
        return "".join(c for c in str(s).lower() if c.isalnum())

    want = [norm(w) for w in label.split() if norm(w)]
    out = []
    for line in lines:
        have = [norm(w[0]) for w in line]
        for i in range(len(line) - len(want) + 1) if want else ():
            if have[i:i + len(want)] == want:
                a, b = line[i], line[i + len(want) - 1]
                out.append(((a[1] + b[1] + b[3]) // 2, (a[2] + b[2] + b[4]) // 2))
    return out
