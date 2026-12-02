import os
import sys
import math
import time
import datetime
import ctypes
from ctypes import wintypes
import win32gui
import win32con
import win32api
from PIL import Image, ImageDraw, ImageFont
import numpy as np

try:
    from lunar_python import Solar
except ImportError:
    Solar = None

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32

class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [
        ('BlendOp', ctypes.c_byte),
        ('BlendFlags', ctypes.c_byte),
        ('SourceConstantAlpha', ctypes.c_byte),
        ('AlphaFormat', ctypes.c_byte)
    ]

class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ('biSize', wintypes.DWORD),
        ('biWidth', wintypes.LONG),
        ('biHeight', wintypes.LONG),
        ('biPlanes', wintypes.WORD),
        ('biBitCount', wintypes.WORD),
        ('biCompression', wintypes.DWORD),
        ('biSizeImage', wintypes.DWORD),
        ('biXPelsPerMeter', wintypes.LONG),
        ('biYPelsPerMeter', wintypes.LONG),
        ('biClrUsed', wintypes.DWORD),
        ('biClrImportant', wintypes.DWORD)
    ]

AC_SRC_OVER = 0x00
AC_SRC_ALPHA = 0x01
ULW_ALPHA = 0x02

class TransparentPetApp:
    def __init__(self):
        self.screen_w = win32api.GetSystemMetrics(win32con.SM_CXSCREEN)
        self.screen_h = win32api.GetSystemMetrics(win32con.SM_CYSCREEN)
        
        self.w = self.screen_w
        self.h = 130
        self.x = 0
        self.y = self.screen_h - self.h - 45 # 悬浮在任务栏上方

        wc = win32gui.WNDCLASS()
        wc.lpfnWndProc = self.wnd_proc
        wc.lpszClassName = 'PureAlphaTransparentWalkerConfirm'
        wc.hInstance = win32api.GetModuleHandle(None)
        win32gui.RegisterClass(wc)

        self.ex_style_normal = win32con.WS_EX_LAYERED | win32con.WS_EX_TRANSPARENT | win32con.WS_EX_TOPMOST | win32con.WS_EX_TOOLWINDOW
        self.ex_style_interactive = win32con.WS_EX_LAYERED | win32con.WS_EX_TOPMOST | win32con.WS_EX_TOOLWINDOW

        self.hwnd = win32gui.CreateWindowEx(
            self.ex_style_normal,
            wc.lpszClassName,
            'DesktopWalkerJumpConfirm',
            win32con.WS_POPUP,
            self.x, self.y, self.w, self.h,
            0, 0, wc.hInstance, None
        )
        win32gui.ShowWindow(self.hwnd, win32con.SW_SHOW)

        try:
            self.font = ImageFont.truetype("msyh.ttc", 12)
            self.font_bold = ImageFont.truetype("msyhbd.ttc", 12)
            self.font_btn = ImageFont.truetype("msyhbd.ttc", 11)
        except:
            self.font = ImageFont.load_default()
            self.font_bold = ImageFont.load_default()
            self.font_btn = ImageFont.load_default()

        self.start_sec = 8 * 3600
        self.end_sec = 19 * 3600
        self.total_sec = self.end_sec - self.start_sec

        self.step = 0.0
        self.last_day_key = ""
        self.cached_lunar_str = "十月十六"

        # 喝水提醒交互状态
        self.is_jumping = False
        self.jump_start_time = 0.0      # 记录跳跃开始时间戳
        self.last_triggered_slot = -1   # 记录当前已触发过的半小时槽位
        self.confirm_btn_rect = None    # 气泡点击范围
        self.current_interactive = False

    def set_window_interactive(self, interactive):
        if self.current_interactive != interactive:
            self.current_interactive = interactive
            new_style = self.ex_style_interactive if interactive else self.ex_style_normal
            win32gui.SetWindowLong(self.hwnd, win32con.GWL_EXSTYLE, new_style)

    def wnd_proc(self, hwnd, msg, wparam, lparam):
        if msg == win32con.WM_LBUTTONDOWN:
            mx = lparam & 0xFFFF
            my = (lparam >> 16) & 0xFFFF
            if self.is_jumping and self.confirm_btn_rect:
                bx1, by1, bx2, by2 = self.confirm_btn_rect
                if bx1 <= mx <= bx2 and by1 <= my <= by2:
                    self.is_jumping = False
                    self.set_window_interactive(False)
            return 0
        elif msg == win32con.WM_DESTROY:
            win32gui.PostQuitMessage(0)
            return 0
        return win32gui.DefWindowProc(hwnd, msg, wparam, lparam)

    def get_lunar_str(self, now):
        day_key = now.strftime("%Y-%m-%d")
        if day_key != self.last_day_key:
            self.last_day_key = day_key
            if Solar:
                try:
                    solar = Solar.fromDate(now)
                    lunar = solar.getLunar()
                    self.cached_lunar_str = f"{lunar.getMonthInChinese()}月{lunar.getDayInChinese()}"
                except:
                    self.cached_lunar_str = "十月十六"
            else:
                self.cached_lunar_str = "十月十六"
        return self.cached_lunar_str

    def draw_frame(self):
        img = Image.new('RGBA', (self.w, self.h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        now = datetime.datetime.now()
        cur_sec = now.hour * 3600 + now.minute * 60 + now.second
        now_ts = time.time()

        # 半小时槽位 (00~29分 为 slot 0, 30~59分 为 slot 1)
        current_slot = now.hour * 2 + (1 if now.minute >= 30 else 0)

        # 1. 触发判断：每到整点（0分）或半点（30分）启动跳跃
        if (now.minute in (0, 30)) and (self.last_triggered_slot != current_slot):
            self.is_jumping = True
            self.jump_start_time = now_ts
            self.last_triggered_slot = current_slot

        # 2. 超时保护：如果持续狂跳超过 15 分钟（900秒）用户都没点（比如人去开会了），体贴的小人自动停下来休息！
        if self.is_jumping and (now_ts - self.jump_start_time >= 15 * 60):
            self.is_jumping = False

        self.set_window_interactive(self.is_jumping)

        margin = 40
        usable_w = self.w - 2 * margin
        if cur_sec <= self.start_sec:
            pct = 0.0
        elif cur_sec >= self.end_sec:
            pct = 1.0
        else:
            pct = (cur_sec - self.start_sec) / self.total_sec

        walker_x = margin + usable_w * pct
        ground_y = self.h - 10

        # 虚线地平线
        for dx in range(margin, self.w - margin, 12):
            draw.line([(dx, ground_y), (dx + 6, ground_y)], fill=(217, 119, 87, 130), width=1)

        body_color = (20, 20, 19, 235)
        clay_color = (217, 119, 87, 255)

        if self.is_jumping:
            # === 疯狂跳跃模式 ===
            self.step += 0.45
            jump_h = abs(math.sin(self.step)) * 36
            current_ground = ground_y - jump_h

            shadow_scale = max(0.3, 1.0 - jump_h / 45)
            draw.ellipse([
                walker_x - 9 * shadow_scale, ground_y - 2,
                walker_x + 9 * shadow_scale, ground_y + 2
            ], fill=(20, 20, 19, int(35 * shadow_scale)))

            head_y = current_ground - 30
            draw.ellipse([walker_x - 4, head_y - 4, walker_x + 4, head_y + 4], fill=body_color)

            torso_top = head_y + 4
            torso_bot = current_ground - 13
            draw.line([(walker_x, torso_top), (walker_x, torso_bot)], fill=body_color, width=2)

            leg_spread = 8 if jump_h > 10 else 4
            draw.line([(walker_x, torso_bot), (walker_x - leg_spread, current_ground)], fill=body_color, width=2)
            draw.line([(walker_x, torso_bot), (walker_x + leg_spread, current_ground)], fill=body_color, width=2)

            arm_wave = math.cos(self.step) * 6
            draw.line([(walker_x, torso_top + 2), (walker_x - 8 + arm_wave, head_y - 4)], fill=body_color, width=2)
            draw.line([(walker_x, torso_top + 2), (walker_x + 8 - arm_wave, head_y - 4)], fill=body_color, width=2)

            bubble_text = "💧 站起来活动，喝口水！"
            btn_text = " [我喝完啦✓] "

            bbox_t = draw.textbbox((0, 0), bubble_text, font=self.font_bold)
            bbox_b = draw.textbbox((0, 0), btn_text, font=self.font_btn)

            tw = (bbox_t[2] - bbox_t[0]) + (bbox_b[2] - bbox_b[0]) + 16
            th = max(bbox_t[3] - bbox_t[1], bbox_b[3] - bbox_b[1]) + 8

            bubble_w = tw + 14
            bubble_h = th + 6
            bx1 = walker_x - bubble_w // 2
            by1 = head_y - 12 - bubble_h
            bx2 = bx1 + bubble_w
            by2 = by1 + bubble_h

            self.confirm_btn_rect = (bx1, by1, bx2, by2)

            draw.rounded_rectangle([bx1, by1, bx2, by2], radius=6, fill=(255, 255, 255, 248), outline=(235, 80, 50, 255), width=2)
            draw.polygon([(walker_x - 3, by2), (walker_x + 3, by2), (walker_x, by2 + 3)], fill=(235, 80, 50, 255))
            
            text_x = bx1 + 8
            text_y = by1 + 4
            draw.text((text_x, text_y), bubble_text, fill=(20, 20, 19, 255), font=self.font_bold)
            
            btn_x = text_x + (bbox_t[2] - bbox_t[0]) + 8
            draw.rounded_rectangle([btn_x - 2, text_y - 1, btn_x + (bbox_b[2] - bbox_b[0]) + 2, text_y + (bbox_b[3] - bbox_b[1]) + 2], radius=4, fill=(235, 80, 50, 230))
            draw.text((btn_x, text_y), btn_text, fill=(255, 255, 255, 255), font=self.font_btn)
        else:
            # === 普通慢走 ===
            self.confirm_btn_rect = None
            self.step += 0.2
            swing = math.sin(self.step) * 6

            draw.ellipse([walker_x - 9, ground_y - 2, walker_x + 9, ground_y + 2], fill=(20, 20, 19, 40))

            head_y = ground_y - 30
            draw.ellipse([walker_x - 4, head_y - 4, walker_x + 4, head_y + 4], fill=body_color)

            torso_top = head_y + 4
            torso_bot = ground_y - 13
            draw.line([(walker_x, torso_top), (walker_x, torso_bot)], fill=body_color, width=2)

            draw.line([(walker_x, torso_bot), (walker_x - swing, ground_y)], fill=body_color, width=2)
            draw.line([(walker_x, torso_bot), (walker_x + swing, ground_y)], fill=body_color, width=2)

            arm_top = torso_top + 3
            draw.line([(walker_x, arm_top), (walker_x + swing, arm_top + 9)], fill=body_color, width=2)
            draw.line([(walker_x, arm_top), (walker_x - swing, arm_top + 9)], fill=body_color, width=2)

            lunar_today = self.get_lunar_str(now)
            time_str = now.strftime("%H:%M:%S")
            bubble_text = f" 农历{lunar_today}  {time_str} "

            bbox = draw.textbbox((0, 0), bubble_text, font=self.font)
            tw = bbox[2] - bbox[0]
            th = bbox[3] - bbox[1]

            bubble_w = tw + 10
            bubble_h = th + 6
            bx1 = walker_x - bubble_w // 2
            by1 = head_y - 10 - bubble_h
            bx2 = bx1 + bubble_w
            by2 = by1 + bubble_h

            draw.rounded_rectangle([bx1, by1, bx2, by2], radius=5, fill=(255, 255, 255, 245), outline=clay_color, width=1)
            draw.polygon([(walker_x - 3, by2), (walker_x + 3, by2), (walker_x, by2 + 3)], fill=clay_color)
            draw.text((bx1 + 5, by1 + 2), bubble_text, fill=(20, 20, 19, 255), font=self.font)

        self.update_layered(img)

    def update_layered(self, pil_img):
        arr = np.array(pil_img, dtype=np.uint16)
        alpha = arr[:, :, 3]
        arr[:, :, 0] = (arr[:, :, 0] * alpha) // 255
        arr[:, :, 1] = (arr[:, :, 1] * alpha) // 255
        arr[:, :, 2] = (arr[:, :, 2] * alpha) // 255
        arr = arr.astype(np.uint8)
        
        bgra = np.empty_like(arr)
        bgra[:, :, 0] = arr[:, :, 2]
        bgra[:, :, 1] = arr[:, :, 1]
        bgra[:, :, 2] = arr[:, :, 0]
        bgra[:, :, 3] = arr[:, :, 3]

        raw_bytes = bgra.tobytes()

        hdc_screen = user32.GetDC(0)
        hdc_mem = gdi32.CreateCompatibleDC(hdc_screen)

        bmi = BITMAPINFOHEADER()
        bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.biWidth = self.w
        bmi.biHeight = -self.h
        bmi.biPlanes = 1
        bmi.biBitCount = 32
        bmi.biCompression = win32con.BI_RGB

        bits_ptr = ctypes.c_void_p()
        hbmp = gdi32.CreateDIBSection(hdc_mem, ctypes.byref(bmi), win32con.DIB_RGB_COLORS, ctypes.byref(bits_ptr), 0, 0)
        ctypes.memmove(bits_ptr, raw_bytes, len(raw_bytes))

        old_bmp = gdi32.SelectObject(hdc_mem, hbmp)

        blend = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)
        pt_dst = wintypes.POINT(self.x, self.y)
        sz = wintypes.SIZE(self.w, self.h)
        pt_src = wintypes.POINT(0, 0)

        user32.UpdateLayeredWindow(
            self.hwnd,
            hdc_screen,
            ctypes.byref(pt_dst),
            ctypes.byref(sz),
            hdc_mem,
            ctypes.byref(pt_src),
            0,
            ctypes.byref(blend),
            ULW_ALPHA
        )

        gdi32.SelectObject(hdc_mem, old_bmp)
        gdi32.DeleteObject(hbmp)
        gdi32.DeleteDC(hdc_mem)
        user32.ReleaseDC(0, hdc_screen)

    def run(self):
        while True:
            win32gui.PumpWaitingMessages()
            self.draw_frame()
            time.sleep(0.04)

if __name__ == '__main__':
    app = TransparentPetApp()
    app.run()
