"""Capture only our own diagnostic Tk window into a PNG; never the desktop."""
import ctypes as c
from ctypes import wintypes as w
import struct
import zlib


def capture(root,path):
    root.update_idletasks()
    user,gdi=c.windll.user32,c.windll.gdi32
    ptr=c.c_void_p
    def fn(lib,name,result,*types):
        f=getattr(lib,name)
        f.restype=result
        f.argtypes=types
        return f
    ancestor=fn(user,"GetAncestor",ptr,ptr,w.UINT)
    rect=fn(user,"GetWindowRect",w.BOOL,ptr,c.POINTER(w.RECT))
    getdc=fn(user,"GetWindowDC",ptr,ptr)
    release=fn(user,"ReleaseDC",c.c_int,ptr,ptr)
    printwindow=fn(user,"PrintWindow",w.BOOL,ptr,ptr,w.UINT)
    memdc=fn(gdi,"CreateCompatibleDC",ptr,ptr)
    bitmap=fn(gdi,"CreateCompatibleBitmap",ptr,ptr,c.c_int,c.c_int)
    select=fn(gdi,"SelectObject",ptr,ptr,ptr)
    deleteobj=fn(gdi,"DeleteObject",w.BOOL,ptr)
    deletedc=fn(gdi,"DeleteDC",w.BOOL,ptr)
    getbits=fn(gdi,"GetDIBits",c.c_int,ptr,ptr,w.UINT,w.UINT,ptr,ptr,w.UINT)
    hwnd=ancestor(root.winfo_id(),2)
    bounds=w.RECT()
    if not hwnd or not rect(hwnd,c.byref(bounds)):
        raise RuntimeError("No preview window")
    width,height=bounds.right-bounds.left,bounds.bottom-bounds.top
    if not 0<width<=4096 or not 0<height<=4096:
        raise RuntimeError("Invalid preview size")
    source=getdc(hwnd)
    dest=memdc(source)
    bmp=bitmap(source,width,height)
    if not source or not dest or not bmp:
        raise RuntimeError("Cannot allocate preview capture")
    previous=select(dest,bmp)
    try:
        if not printwindow(hwnd,dest,2):
            raise RuntimeError("Cannot capture preview window")
        select(dest,previous)
        pixels=c.create_string_buffer(width*height*4)
        # Top-down, uncompressed 32-bit BGRA bitmap.
        info=c.create_string_buffer(struct.pack("<IiiHHIIiiII",40,width,-height,1,32,0,
                                                 width*height*4,0,0,0,0))
        if getbits(dest,bmp,0,height,pixels,info,0)!=height:
            raise RuntimeError("Cannot read preview pixels")
        raw=pixels.raw
        rows=[]
        for i in range(height):
            line=raw[i*width*4:(i+1)*width*4]
            rgb=bytearray(width*3)
            rgb[0::3]=line[2::4]
            rgb[1::3]=line[1::4]
            rgb[2::3]=line[0::4]
            rows.append(b"\0"+rgb)
        def chunk(kind,data):
            return struct.pack(">I",len(data))+kind+data+struct.pack(">I",zlib.crc32(kind+data)&0xffffffff)
        png=b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",width,height,8,2,0,0,0))
        png+=chunk(b"IDAT",zlib.compress(b"".join(rows),6))+chunk(b"IEND",b"")
        with path.open("xb") as out:
            out.write(png)
    finally:
        select(dest,previous)
        deleteobj(bmp)
        deletedc(dest)
        release(hwnd,source)
