#!/usr/bin/env python3
"""
屏幕原位翻译 — 极简版
打开 → 拖拽选区域 → 译文覆盖原位置 → 实时更新
右键切换语言  |  Esc 关闭  |  滚轮调透明度  |  P/📌 折叠到图标
"""
import os, sys, hashlib, threading
import tkinter as tk
import Vision, Quartz
from Foundation import NSURL
import requests

PROXY = 'http://127.0.0.1:7897'
POLL_MS = 1500

LANG_LIST = [
    ('auto', 'zh-CN'), ('en', 'zh-CN'), ('ja', 'zh-CN'),
    ('ko', 'zh-CN'), ('zh-CN','en'), ('fr', 'zh-CN'),
]

class MinimalTranslator:
    def __init__(self):
        self.rect = None
        self.lang_idx = 0
        self.sl, self.tl = LANG_LIST[0]
        self.last_hash = ''
        self.running = True
        self.alpha = 0.85
        self.root = None
        self.label = None
        self._pinned = False
        self._saved_geo = None

    def run(self):
        self._select()
        if not self.rect: return
        self._overlay()
        self._poll()
        self.root.mainloop()

    def _select(self):
        r = tk.Tk()
        r.attributes('-fullscreen', True)
        r.attributes('-topmost', True)
        r.attributes('-alpha', 0.65)
        r.configure(bg='#000000')
        sw, sh = r.winfo_screenwidth(), r.winfo_screenheight()
        c = tk.Canvas(r, highlightthickness=0, cursor='crosshair', bg='#000000')
        c.pack(fill=tk.BOTH, expand=True)
        c.create_rectangle(0, sh-45, sw, sh, fill='#161b22', outline='')
        c.create_text(sw//2, sh-26, text='拖拽框选翻译区域',
                      fill='#58a6ff', font=('Helvetica', 15, 'bold'))
        c.create_text(sw//2, sh-8, text='Esc 取消',
                      fill='#666', font=('Helvetica', 10))

        rid, sx, sy = [None], [0], [0]
        def down(e):
            sx[0], sy[0] = e.x, e.y
            if rid[0]: c.delete(rid[0])
            rid[0] = c.create_rectangle(sx[0], sy[0], e.x, e.y,
                                        outline='#58a6ff', width=2, fill='')
        def drag(e):
            if rid[0]: c.coords(rid[0], sx[0], sy[0], e.x, e.y)
        def up(e):
            x1, y1 = min(sx[0], e.x), min(sy[0], e.y)
            x2, y2 = max(sx[0], e.x), max(sy[0], e.y)
            if x2-x1 >= 6 and y2-y1 >= 6:
                self.rect = (x1, y1, x2-x1, y2-y1)
            r.destroy()

        c.bind('<ButtonPress-1>', down)
        c.bind('<B1-Motion>', drag)
        c.bind('<ButtonRelease-1>', up)
        r.bind('<Escape>', lambda e: r.destroy())
        r.mainloop()

    def _overlay(self):
        x, y, w, h = self.rect
        w, h = max(w, 120), max(h, 30)
        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.attributes('-topmost', True)
        self.root.attributes('-alpha', self.alpha)
        self.root.configure(bg='#0d1117')

        self.label = tk.Label(self.root, text='…', fg='#e6edf3', bg='#0d1117',
                              font=('Helvetica', 13), anchor='nw', justify=tk.LEFT,
                              wraplength=w-8, padx=4, pady=4)
        self.label.pack(fill=tk.BOTH, expand=True)

        self.pin_btn = tk.Label(self.root, text='📌', fg='#555', bg='#0d1117',
                                font=('Helvetica', 10), cursor='hand2')
        self.pin_btn.place(relx=1.0, rely=0.0, x=-4, y=2, anchor='ne')
        self.pin_btn.bind('<Button-1>', lambda e: self._toggle_pin())
        self.root.bind('<KeyPress-p>', lambda e: self._toggle_pin())
        self.root.bind('<KeyPress-P>', lambda e: self._toggle_pin())

        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        if x+w > sw: x = max(0, sw-w)
        if y+h > sh: y = max(0, sh-h)
        self.root.geometry(f'{w}x{h}+{x}+{y}')

        def start(e): self.root._dx, self.root._dy = e.x, e.y
        def move(e):
            self.root.geometry(
                f'+{self.root.winfo_x()+(e.x-self.root._dx)}'
                f'+{self.root.winfo_y()+(e.y-self.root._dy)}')
        self.root.bind('<ButtonPress-1>', start)
        self.root.bind('<B1-Motion>', move)

        def switch_lang(e):
            self.lang_idx = (self.lang_idx + 1) % len(LANG_LIST)
            self.sl, self.tl = LANG_LIST[self.lang_idx]
            self.last_hash = ''
        self.root.bind('<Button-2>', switch_lang)
        self.root.bind('<Button-3>', switch_lang)
        self.root.bind('<Escape>', lambda e: self._quit())

        def scroll(e):
            d = 0.05 if e.delta > 0 else -0.05
            self.alpha = max(0.3, min(1.0, self.alpha + d))
            self.root.attributes('-alpha', self.alpha)
        self.root.bind('<MouseWheel>', scroll)

    def _toggle_pin(self):
        self._pinned = not self._pinned
        if self._pinned:
            self._saved_geo = self.root.geometry()
            self.pin_btn.config(fg='#58a6ff', text='📍')
            self.label.pack_forget()
            self.root.geometry('28x28')
        else:
            self.pin_btn.config(fg='#555', text='📌')
            self.label.pack(fill=tk.BOTH, expand=True)
            self.root.geometry(self._saved_geo)

    def _poll(self):
        if not self.running: return
        threading.Thread(target=self._tick, daemon=True).start()
        self.root.after(POLL_MS, self._poll)

    def _tick(self):
        try:
            x, y, w, h = self.rect
            did = Quartz.CGMainDisplayID()
            full = Quartz.CGDisplayCreateImage(did)
            if not full: return
            s = Quartz.CGImageGetWidth(full) / Quartz.CGDisplayPixelsWide(did)
            crop = Quartz.CGImageCreateWithImageInRect(
                full, Quartz.CGRectMake(x*s, y*s, w*s, h*s))
            if not crop: return
            path = '/tmp/hermes_live.png'
            u = Quartz.CFURLCreateWithFileSystemPath(
                None, path, Quartz.kCFURLPOSIXPathStyle, False)
            dd = Quartz.CGImageDestinationCreateWithURL(u, 'public.png', 1, None)
            if not dd: return
            Quartz.CGImageDestinationAddImage(dd, crop, None)
            Quartz.CGImageDestinationFinalize(dd)
            text = self._ocr(path)
            if not text or not text.strip():
                self._empty_count = getattr(self, '_empty_count', 0) + 1
                if self._empty_count >= 2 and self.last_hash:
                    self.last_hash = ''
                    self.root.after(0, lambda: self.label.config(text=''))
                return
            self._empty_count = 0
            hh = hashlib.md5(text.encode()).hexdigest()
            if hh == self.last_hash: return
            self.last_hash = hh
            trans = self._translate(text)
            self.root.after(0, lambda: self.label.config(text=trans[:500]))
        except:
            pass

    def _ocr(self, path):
        ns = NSURL.fileURLWithPath_(path)
        src = Quartz.CGImageSourceCreateWithURL(ns, None)
        if not src: return ''
        cg = Quartz.CGImageSourceCreateImageAtIndex(src, 0, None)
        if not cg: return ''
        h = Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(cg, None)
        r = Vision.VNRecognizeTextRequest.alloc().init()
        r.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
        r.setRecognitionLanguages_(['zh-Hans','zh-Hant','en','ja','ko','fr','de','es'])
        r.setUsesLanguageCorrection_(True)
        h.performRequests_error_([r], None)
        res = r.results()
        if not res: return ''
        obs = [(o.boundingBox().origin.y, o.boundingBox().origin.x,
                o.topCandidates_(1)[0].string()) for o in res]
        obs.sort(key=lambda o: (-o[0], o[1]))
        lines, cur = [], [obs[0]]
        for o in obs[1:]:
            if abs(o[0]-cur[-1][0]) < 0.015: cur.append(o)
            else:
                cur.sort(key=lambda x: x[1])
                lines.append(' '.join(x[2] for x in cur))
                cur = [o]
        if cur:
            cur.sort(key=lambda x: x[1])
            lines.append(' '.join(x[2] for x in cur))
        return '\n'.join(lines)

    def _translate(self, text):
        try:
            resp = requests.get(
                'https://translate.googleapis.com/translate_a/single',
                params={'client':'gtx','sl':self.sl,'tl':self.tl,'dt':'t','q':text},
                proxies={'http':PROXY,'https':PROXY}, timeout=8)
            if resp.status_code == 200:
                return ''.join(s[0] for s in resp.json()[0] if s[0])
            return f'HTTP {resp.status_code}'
        except:
            return '…'

    def _quit(self):
        self.running = False
        self.root.destroy()

if __name__ == '__main__':
    MinimalTranslator().run()
