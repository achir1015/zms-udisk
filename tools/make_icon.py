"""產生程式圖示（網址列小圖示、建立捷徑、安裝檔、手機主畫面都用這一組）：

* icons/icon-512.png、icon-192.png、maskable-512.png、apple-touch-icon.png、favicon-32.png
* favicon.ico（網頁）、packaging/icon.ico（Windows 執行檔與捷徑，含 16～256）

資料助秘系列的深藍到紫色圓角方塊；中間是一支隨身碟（金屬接頭＋白色機身＋USB 標籤），
右下角綠色防駭盾牌＋鎖頭徽章，上方小字「行動碟管家」，左下角「資料助秘」標籤。字型 tools/fonts/NotoSansTC-VF.ttf（思源黑體，OFL）。
用法：python tools/make_icon.py
"""
import os

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = 1024


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def font(size, weight="Black"):
    for p in (os.path.join(HERE, "tools", "fonts", "NotoSansTC-VF.ttf"), r"C:\Windows\Fonts\msjhbd.ttc"):
        try:
            f = ImageFont.truetype(p, size)
            try:
                f.set_variation_by_name(weight)
            except Exception:
                pass
            return f
        except Exception:
            continue
    return ImageFont.load_default()


def keycap(img, x, y, w, ch, size, top=(255, 255, 255), side=(150, 165, 190), ink=(22, 70, 140)):
    """立體鍵帽：底部側面（厚度）＋頂面漸層＋文字。"""
    depth = int(w * 0.13)
    r = int(w * 0.2)
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([x + 10, y + depth + 24, x + w + 10, y + w + depth + 24], radius=r, fill=(0, 0, 0, 130))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(18)))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([x, y + depth, x + w, y + w + depth], radius=r, fill=side + (255,))
    face = Image.new("RGBA", (w, w))
    fd = ImageDraw.Draw(face)
    for yy in range(w):
        fd.line([(0, yy), (w, yy)], fill=lerp(top, lerp(top, (205, 214, 228), 0.9), yy / w) + (255,))
    m = Image.new("L", (w, w), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, w - 1], radius=r, fill=255)
    img.paste(face, (x, y), m)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([x + 6, y + 6, x + w - 6, y + w * 0.45], radius=r - 6, outline=(255, 255, 255, 120), width=4)
    d.text((x + w / 2, y + w / 2 + 4), ch, font=font(size), fill=ink + (255,), anchor="mm")


def draw(size_px=S, maskable=False, tag=True):
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    grad = Image.new("RGBA", (S, S))
    gd = ImageDraw.Draw(grad)
    for y in range(S):
        gd.line([(0, y), (S, y)], fill=lerp((27, 63, 139), (109, 75, 216), y / S) + (255,))
    mask = Image.new("L", (S, S), 0)
    if maskable:
        ImageDraw.Draw(mask).rectangle([0, 0, S, S], fill=255)
    else:
        ImageDraw.Draw(mask).rounded_rectangle([40, 40, S - 40, S - 40], radius=220, fill=255)
    img.paste(grad, (0, 0), mask)
    gloss = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(gloss).ellipse([-200, -560, S + 200, 380], fill=(255, 255, 255, 30))
    img = Image.alpha_composite(img, Image.composite(gloss, Image.new("RGBA", (S, S)), mask))
    k = 0.8 if maskable else 1.0

    def T(v):
        return int(S / 2 + (v - S / 2) * k)
    # 隨身碟：上方金屬接頭（兩個小方孔）＋白色機身＋藍色標籤區＋指示燈
    bx0, bw = T(330), int(300 * k)
    cy0 = T(150)                              # 接頭上緣
    con_h, body_h = int(170 * k), int(520 * k)
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([bx0 + 14, cy0 + con_h + 30, bx0 + bw + 14, cy0 + con_h + body_h + 30], radius=int(60 * k), fill=(0, 0, 0, 150))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(24)))
    d = ImageDraw.Draw(img)
    cx0, cw = bx0 + int(45 * k), bw - int(90 * k)
    d.rounded_rectangle([cx0, cy0, cx0 + cw, cy0 + con_h + int(30 * k)], radius=int(16 * k), fill=(214, 222, 233, 255), outline=(160, 172, 190, 255), width=int(6 * k))
    for i in (0, 1):
        hx = cx0 + int(cw * (0.28 + 0.44 * i))
        d.rectangle([hx - int(20 * k), cy0 + int(45 * k), hx + int(20 * k), cy0 + int(85 * k)], fill=(71, 85, 105, 255))
    by0 = cy0 + con_h
    d.rounded_rectangle([bx0, by0, bx0 + bw, by0 + body_h], radius=int(60 * k), fill=(255, 255, 255, 255))
    d.rounded_rectangle([bx0 + int(40 * k), by0 + int(70 * k), bx0 + bw - int(40 * k), by0 + int(330 * k)], radius=int(28 * k), fill=(37, 99, 235, 255))
    d.text((bx0 + bw / 2, by0 + int(200 * k)), "USB", font=font(int(84 * k)), fill=(255, 255, 255, 255), anchor="mm")
    d.ellipse([bx0 + bw / 2 - int(18 * k), by0 + body_h - int(95 * k), bx0 + bw / 2 + int(18 * k), by0 + body_h - int(59 * k)], fill=(34, 197, 94, 255))
    # 防駭盾牌＋鎖頭徽章（右下）
    cx, cy, r = T(735), T(675), int(165 * k)
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([cx - r + 8, cy - r + 18, cx + r + 8, cy + r + 18], fill=(0, 0, 0, 130))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(16)))
    d = ImageDraw.Draw(img)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(22, 163, 74, 255), outline=(255, 255, 255, 255), width=int(14 * k))
    sw, st_ = int(92 * k), int(108 * k)
    d.polygon([(cx, cy - st_), (cx + sw, cy - st_ + int(32 * k)), (cx + sw, cy + int(14 * k)), (cx, cy + st_), (cx - sw, cy + int(14 * k)), (cx - sw, cy - st_ + int(32 * k))], fill=(255, 255, 255, 255))
    lw, lh = int(76 * k), int(56 * k)
    ly = cy - int(2 * k)
    d.arc([cx - int(28 * k), ly - int(62 * k), cx + int(28 * k), ly + int(6 * k)], 180, 360, fill=(22, 163, 74, 255), width=int(13 * k))
    d.line([(cx - int(28 * k), ly - int(28 * k)), (cx - int(28 * k), ly)], fill=(22, 163, 74, 255), width=int(13 * k))
    d.line([(cx + int(28 * k), ly - int(28 * k)), (cx + int(28 * k), ly)], fill=(22, 163, 74, 255), width=int(13 * k))
    d.rounded_rectangle([cx - lw // 2, ly, cx + lw // 2, ly + lh], radius=int(10 * k), fill=(22, 163, 74, 255))
    d.ellipse([cx - int(9 * k), ly + int(16 * k), cx + int(9 * k), ly + int(34 * k)], fill=(255, 255, 255, 255))
    if not maskable:
        d.text((S / 2, 105), "行動碟管家", font=font(72, "Bold"), fill=(255, 255, 255, 235), anchor="mm")
    if tag:
        d.rounded_rectangle([T(90), T(836), T(460), T(944)], radius=int(40 * k), fill=(255, 255, 255, 240))
        d.text((T(275), T(890)), "資料助秘", font=font(int(82 * k)), fill=(22, 70, 140, 255), anchor="mm")
    return img.resize((size_px, size_px), Image.LANCZOS)


def main():
    icons = os.path.join(HERE, "icons")
    os.makedirs(icons, exist_ok=True)
    os.makedirs(os.path.join(HERE, "packaging"), exist_ok=True)
    big = draw(1024)
    big.resize((512, 512), Image.LANCZOS).save(os.path.join(icons, "icon-512.png"))
    big.resize((192, 192), Image.LANCZOS).save(os.path.join(icons, "icon-192.png"))
    draw(512, maskable=True).save(os.path.join(icons, "maskable-512.png"))
    a = Image.new("RGBA", (180, 180), (22, 70, 140, 255))
    a.alpha_composite(big.resize((180, 180), Image.LANCZOS))
    a.convert("RGB").save(os.path.join(icons, "apple-touch-icon.png"))
    small = draw(1024, tag=False)                 # 小尺寸不放「資料助秘」字（太小看不清）
    small.resize((32, 32), Image.LANCZOS).save(os.path.join(icons, "favicon-32.png"))
    ico_big = [big.resize((s, s), Image.LANCZOS) for s in (256, 128, 64, 48)]
    ico_small = [small.resize((s, s), Image.LANCZOS) for s in (32, 24, 16)]
    ico_big[0].save(os.path.join(HERE, "packaging", "icon.ico"), sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (24, 24), (16, 16)],
                    append_images=ico_big[1:] + ico_small)
    small.resize((48, 48), Image.LANCZOS).save(os.path.join(HERE, "favicon.ico"), sizes=[(16, 16), (32, 32), (48, 48)])
    # 手機 App：iOS 圖示不可透明（底色填滿）、Android 各密度、iPhone 線上安裝頁
    def opaque(n):
        bg = Image.new("RGBA", (n, n), (22, 70, 140, 255))
        bg.alpha_composite(big.resize((n, n), Image.LANCZOS))
        return bg.convert("RGB")
    ios_set = os.path.join(HERE, "apps", "ios", "ZMSUDisk", "Assets.xcassets", "AppIcon.appiconset")
    if os.path.isdir(ios_set):
        opaque(1024).save(os.path.join(ios_set, "icon-1024.png"))
    for d, n in (("mdpi", 48), ("hdpi", 72), ("xhdpi", 96), ("xxhdpi", 144), ("xxxhdpi", 192)):
        out = os.path.join(HERE, "apps", "android", "res", "mipmap-" + d)
        if os.path.isdir(out):
            big.resize((n, n), Image.LANCZOS).save(os.path.join(out, "ic_launcher.png"))
    page = os.path.join(HERE, "ios")
    os.makedirs(page, exist_ok=True)
    for n in (57, 180, 512):
        opaque(n).save(os.path.join(page, "icon-%d.png" % n))
    print("完成")


if __name__ == "__main__":
    main()
