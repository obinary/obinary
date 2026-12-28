"""Redraws the Obinary profile page from settings.txt, the GitHub contribution chart and the YouTube channel."""
import collections, datetime, html, io, json, math, os, re, sys, urllib.request
import uharfbuzz as hb
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE, OUT = f"{ROOT}/scripts", f"{ROOT}/assets"
USER = "obinary"
FEED = "https://www.youtube.com/feeds/videos.xml?playlist_id=UULFihrjDV3N4-yXfbUduGi7rg"   # full videos only, no Shorts
W, G, R = 1000, 16, 22
INK, TILE, WHITE, GREY, VIO, LILAC = "#121212", "#1d1d1d", "#ffffff", "#a3a3a3", "#8340ff", "#b48aff"

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (obinary profile page)"})
    for i in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r: return r.read()
        except Exception as e: err = e
    raise err

def esc(s): return html.escape(s, quote=True)

# ------------------------------------------------------------ settings
def settings():
    s = {"videos": [], "tools": [], "numbers": [], "tech": []}; cur = None
    for n, raw in enumerate(open(f"{ROOT}/settings.txt", encoding="utf-8-sig"), 1):
        line = raw.strip()
        if not line or line.startswith("#"): continue
        if line.startswith("["):
            cur = line.strip("[] ").lower()
            if cur == "tool": s["tools"].append({"buttons": []})
            elif cur not in s: sys.exit(f"settings.txt line {n}: unknown section {line}")
            continue
        if cur == "videos":
            m = re.search(r"(?:v=|youtu\.be/|shorts/|live/|embed/)([\w-]{11})", line)
            if not m: sys.exit(f"settings.txt line {n}: this is not a YouTube video link: {line}")
            s["videos"].append(m.group(1)); continue
        if "=" not in line or cur is None: sys.exit(f"settings.txt line {n}: expected 'name = value', got: {line}")
        k, v = (p.strip() for p in line.split("=", 1))
        if cur == "tool":
            if k.lower() == "button":
                p = [q.strip() for q in v.split("|")]
                if len(p) != 3: sys.exit(f"settings.txt line {n}: a button needs 'small text | name | link'")
                s["tools"][-1]["buttons"].append(p)
            else: s["tools"][-1][k.lower()] = v
        elif cur == "numbers":
            p = [q.strip() for q in v.split("|")]; s["numbers"].append((k, p[0], p[1] if len(p) > 1 else ""))
        else: s["tech"].append((k, v))
    for t in s["tools"]:
        if not t.get("name"): sys.exit("settings.txt: every [tool] needs a 'name ='")
    return s

# ------------------------------------------------------------ drawing
_fonts = {}
def font(w):
    if w not in _fonts:
        face = hb.Face(hb.Blob.from_file_path(f"{HERE}/fonts/geist-{w}.ttf")); _fonts[w] = (hb.Font(face), face.upem)
    return _fonts[w]
def shape(s, size, w):
    f, u = font(w); b = hb.Buffer(); b.add_str(s); b.guess_segment_properties(); hb.shape(f, b, {"kern": True})
    return f, size / u, list(zip(b.glyph_infos, b.glyph_positions))
def width(s, size, w=500): _, k, g = shape(s, size, w); return sum(p.x_advance for _, p in g) * k
def text(s, x, y, size, w=500, fill=WHITE, track=0, anchor="start"):
    """Text as outlines, because images on GitHub cannot load fonts."""
    f, k, gl = shape(s, size, w); adv = sum(p.x_advance * k + track for _, p in gl) - track
    cx = x - {"start": 0, "middle": adv / 2, "end": adv}[anchor]; d = []
    for g, p in gl:
        X = lambda v: f"{cx + v * k:.2f}"; Y = lambda v: f"{y - v * k:.2f}"; q = hb.DrawFuncs()
        q.set_move_to_func(lambda a, b, c: d.append(f"M{X(a)} {Y(b)}")); q.set_line_to_func(lambda a, b, c: d.append(f"L{X(a)} {Y(b)}"))
        q.set_quadratic_to_func(lambda a, b, c, e, z: d.append(f"Q{X(a)} {Y(b)} {X(c)} {Y(e)}"))
        q.set_cubic_to_func(lambda a, b, c, e, m, n, z: d.append(f"C{X(a)} {Y(b)} {X(c)} {Y(e)} {X(m)} {Y(n)}")); q.set_close_path_func(lambda z: d.append("Z"))
        f.draw_glyph(g.codepoint, q, None); cx += p.x_advance * k + track
    return f'<path fill="{fill}" d="{"".join(d)}"/>'
def wrap(s, size, w, limit, lines):
    out, cur = [], ""
    for word in s.split():
        t = (cur + " " + word).strip()
        if cur and width(t, size, w) > limit: out.append(cur); cur = word
        else: cur = t
    out.append(cur)
    if len(out) > lines:
        out = out[:lines]
        while width(out[-1] + "...", size, w) > limit and " " in out[-1]: out[-1] = out[-1].rsplit(" ", 1)[0]
        out[-1] += "..."
    return out
def fit(s, size, w, limit):
    while width(s, size, w) > limit: size -= .5
    return size
def panel(x, y, w, h, fill=INK, r=R):
    return (f'<rect x="{x:.2f}" y="{y}" width="{w:.2f}" height="{h}" rx="{r}" fill="{fill}"/>'
            f'<rect x="{x+.75:.2f}" y="{y+.75}" width="{w-1.5:.2f}" height="{h-1.5}" rx="{r-.75}" fill="none" stroke="#fff" stroke-opacity=".14" stroke-width="1.5"/>')
def stroke(c, w=3): return f'fill="none" stroke="{c}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round"'
STILL = "@media (prefers-reduced-motion:reduce){*{animation-play-state:paused!important}}"
written = set()
def out(name, box, body, css="", defs="", title=""):
    css = f"<style>{css}{STILL}</style>" if css else ""; defs = f"<defs>{defs}</defs>" if defs else ""
    open(f"{OUT}/{name}.svg", "w", encoding="utf-8").write(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{box}" role="img"><title>{esc(title)}</title>{css}{defs}{body}</svg>\n')
    written.add(f"{name}.svg")

class Cell:
    """One piece of a row. a and b are its start and end as a fraction of the row, so linked pieces line up exactly."""
    def __init__(s, a, b): s.a, s.b, s.x, s.w = a, b, a * (W + G), (b - a) * (W + G) - G
    def box(s, h): return f"{s.a*W:.2f} 0 {(s.b-s.a)*W:.2f} {h+G}"
    def pct(s): return f"{math.floor((s.b - s.a) * 10000 + 1e-6) / 100:g}%"
def img(file, w, alt, link="", tip=""):
    i = f'<img align="top" src="./assets/{file}" width="{w}" alt="{esc(alt)}"' + (f' title="{esc(tip)}"' if tip else "") + ">"
    return f'<a href="{esc(link)}">{i}</a>' if link else i

# ------------------------------------------------------------ numbers
NUM = {"instagram": (WHITE, INK, '<rect x="16" y="16" width="26" height="26" rx="8"/><circle cx="29" cy="29" r="6"/>'),
       "subscribers": (VIO, WHITE, '<circle cx="25" cy="23" r="6.500"/><path d="M13 43c0-7 5-11 12-11s12 4 12 11M37 18a6.500 6.500 0 0 1 0 10M43 42c0-5-1.500-8-5-10"/>'),
       "videos": (WHITE, INK, '<rect x="14" y="17" width="30" height="24" rx="5"/><path d="M26 24v10l8-5z"/>'),
       "releases": ("#2c2c2c", WHITE, '<path d="M29 14l13 7.500v15L29 44l-13-7.500v-15zM16 21.500l13 7.500l13-7.500M29 29v15"/>')}
def numbers(rows):
    md = ""; n = len(rows)
    for i, (name, val, link) in enumerate(rows):
        c = Cell(i / n, (i + 1) / n); bg, fg, ic = NUM.get(name.lower(), ("#2c2c2c", WHITE, '<path d="M17 38l8-9l6 5l11-14"/>')); H = 100
        b = panel(c.x, 0, c.w, H) + f'<g transform="translate({c.x+20:.2f},21)"><rect width="58" height="58" rx="15" fill="{bg}"/><g {stroke(fg)}>{ic}</g></g>'
        b += text(name, c.x + 94, 45, fit(name, 20, 500, c.w - 108), 500, GREY) + text(val, c.x + 93, 78, 31, 600, track=-.6)
        out(f"number-{i+1}", c.box(H), b, title=f"{name}: {val}"); md += img(f"number-{i+1}.svg", c.pct(), f"{name}: {val}", link, f"Open {name}")
    return f"<p>{md}</p>"

# ------------------------------------------------------------ the snake eats the contribution chart
def contributions():
    page = get(f"https://github.com/users/{USER}/contributions").decode()
    days = {}
    for td in re.findall(r"<td[^>]*data-date=[^>]*>", page):
        days[re.search(r'data-date="([\d-]+)"', td).group(1)] = int(re.search(r'data-level="(\d)"', td).group(1))
    m = re.search(r"<h2[^>]*>\s*([\d,]+)\s+contribution", page)
    if len(days) < 300 or not m: raise ValueError("the contribution chart could not be read")
    return days, m.group(1)

def snake():
    days, total = contributions(); dates = sorted(days); first = datetime.date.fromisoformat(dates[0])
    start = first - datetime.timedelta(days=(first.weekday() + 1) % 7); cell = {}; months = []
    for d in dates:
        t = datetime.date.fromisoformat(d); k = (t - start).days; cell[(k // 7, k % 7)] = days[d]
        if t.day == 1: months.append((k // 7 + (1 if k % 7 else 0), t.strftime("%b")))
    N = max(x for x, _ in cell) + 1; X0, Y0 = 80, 92; P = (W - 32 - X0) / N; cs = P - 3.6
    X = lambda x: X0 + x * P; Y = lambda y: Y0 + y * P
    SHADE = ["#222222", "#5c5c5c", "#8f8f8f", "#c8c8c8", "#ffffff"]; L, STEP = 5, .075
    food = {c for c, l in cell.items() if l}; left = set(food); path = [(i, 3) for i in range(-6, 1)]; ate = {}
    def bfs(s, goals, block):
        q = collections.deque([s]); prev = {s: None}
        while q:
            c = q.popleft()
            if c in goals:
                o = []
                while c != s: o.append(c); c = prev[c]
                return o[::-1]
            for dx, dy in ((1, 0), (0, 1), (0, -1), (-1, 0)):
                n = (c[0] + dx, c[1] + dy)
                if n not in prev and n not in block and 0 <= n[0] < N and 0 <= n[1] < 7: prev[n] = c; q.append(n)
    if (0, 3) in left: left.remove((0, 3)); ate[(0, 3)] = 6
    while left:
        edge = min(x for x, _ in left); near = {f for f in left if f[0] <= edge + 4}
        for c in bfs(path[-1], near, set(path[-L:-1])) or bfs(path[-1], near, set()):
            path.append(c)
            if c in left: left.remove(c); ate[c] = len(path) - 1
    if path[-1] != (N - 1, 3): path += bfs(path[-1], {(N - 1, 3)}, set(path[-L:-1])) or bfs(path[-1], {(N - 1, 3)}, set())
    path += [(N + i, 3) for i in range(8)]
    S = len(path) - 1 + 16; T = f"{S*STEP:.2f}s"; pc = lambda i: f"{100*i/S:.3f}%"
    # everything below runs on one clock (CSS animations of the same length), so chart and snake can never drift apart
    kf = "".join(f"{pc(i)}{{transform:translate({X(x):.2f}px,{Y(y):.2f}px)}}" for i, (x, y) in enumerate(path)
                 if i in (0, len(path) - 1) or (path[i+1][0] - x, path[i+1][1] - y) != (x - path[i-1][0], y - path[i-1][1]))
    css = f"@keyframes s{{{kf}100%{{transform:translate({X(path[-1][0]):.2f}px,{Y(3):.2f}px)}}}}.s{{animation:s {T} linear infinite backwards}}"
    b = panel(0, 0, W, 262) + text(f"{total} contributions in the last year", 32, 46, 24, 600, track=-.3); lit = bar = ""
    last = -9
    for x, m in months:
        if x - last >= 3 and x < N - 1: b += text(m, X(x), 80, 16.5, 500, GREY); last = x
    for y, d in ((1, "Mon"), (3, "Wed"), (5, "Fri")): b += text(d, 32, Y(y) + cs - 1.5, 16.5, 500, GREY)
    b += text("Less", 830, 45, 17, 500, GREY, anchor="end") + "".join(f'<rect x="{839+i*17}" y="32" width="14" height="14" rx="3.500" fill="{c}"/>' for i, c in enumerate(SHADE)) + text("More", 968, 45, 17, 500, GREY, anchor="end")
    sq = lambda x, y, extra: f'<rect x="{X(x):.2f}" y="{Y(y):.2f}" width="{cs:.2f}" height="{cs:.2f}" rx="3.500" {extra}/>'
    b += "".join(sq(x, y, f'fill="{SHADE[0]}"') for x, y in sorted(cell))
    for k, c in enumerate(sorted(ate, key=ate.get)):
        i = ate[c]
        css += f"@keyframes c{k}{{0%,{pc(i-.35)}{{opacity:1}}{pc(i)},{pc(S-7)}{{opacity:0}}100%{{opacity:1}}}}.c{k}{{animation:c{k} {T} linear infinite}}"
        lit += sq(*c, f'class="c{k}" fill="{SHADE[cell[c]]}"'); bar += f"{pc(i-.35)}{{transform:scaleX({k/len(ate):.4f})}}{pc(i)}{{transform:scaleX({(k+1)/len(ate):.4f})}}"
    css += f"@keyframes b{{0%{{transform:scaleX(0)}}{bar}{pc(S-7)}{{transform:scaleX({1 if ate else 0})}}100%{{transform:scaleX(0)}}}}.b{{animation:b {T} linear infinite;transform-origin:32px 0}}"
    body = ""
    for i in range(L - 1, -1, -1):
        z = cs + (3.4, 2, 0, -2.2, -4.2)[i]; o = (cs - z) / 2
        body += f'<g class="s" style="animation-delay:{i*STEP:.3f}s"><rect x="{o:.2f}" y="{o:.2f}" width="{z:.2f}" height="{z:.2f}" rx="4.500" fill="{"#a06bff" if i == 0 else VIO}"/></g>'
    b += lit + f'<g clip-path="url(#k)">{body}</g><rect x="32" y="228" width="936" height="10" rx="5" fill="{SHADE[0]}"/><g clip-path="url(#p)"><rect class="b" x="32" y="228" width="936" height="10" fill="{VIO}"/></g>'
    out("snake", f"0 0 {W} {262+G}", b, css, f'<clipPath id="k"><rect x="2" y="2" width="996" height="258" rx="20"/></clipPath><clipPath id="p"><rect x="32" y="228" width="936" height="10" rx="5"/></clipPath>',
        f"{total} contributions in the last year, eaten by a snake")
    return f"<p>{img('snake.svg', '100%', f'{total} contributions in the last year, eaten by a snake', f'https://github.com/{USER}?tab=repositories')}</p>"

# ------------------------------------------------------------ tools
def is_file(link): return bool(re.search(r"/releases/(latest/)?download/|\.(exe|msi|dmg|pkg|zip|rar|7z|zxp|jsx|jsxbin|ffx|aex|py|js|cube|aep|prfpset|mogrt|blend|atn|psd|deb|appimage)(\?|$)", link, re.I))
def picture(t, wide):
    f = f"{HERE}/pictures/{t.get('picture', '')}{'-wide' if wide else ''}.svg"
    return open(f, encoding="utf-8").read() if t.get("picture") and os.path.exists(f) else None
def letters(name):
    p = re.findall(r"[A-Za-z0-9]+", name) or ["?"]; s = p[0][:2].capitalize() if len(p) == 1 else (p[0][0] + p[1][0]).upper()
    return f'<rect width="166" height="166" rx="16" fill="#fff"/>' + text(s, 83, 110, 74, 600, INK, track=-3, anchor="middle")

def tool_card(name, t, c, full):
    css = ""; desc = t.get("text", ""); info = t.get("info", "")
    if full:
        H = 300; art = picture(t, True); tx = 44 if art else 268; lim = 370 if art else 660; b = panel(c.x, 0, c.w, H)
        if art: m = re.search(r"<style>(.*?)</style>", art, re.S); css = m.group(1) if m else ""; b += re.sub(r"<style>.*?</style>", "", art, flags=re.S)
        else: b += f'<svg x="44" y="62" width="176" height="176" viewBox="0 0 166 166">{picture(t, False) or letters(t["name"])}</svg>'
        b += text(t["name"], tx - 2, 112, fit(t["name"], 64, 600, lim), 600, track=-2.2)
        for i, l in enumerate(wrap(desc, 23, 500, lim, 3)): b += text(l, tx, 160 + i * 31, 23, 500, GREY)
        if info: b += f'<circle cx="{tx+6}" cy="257" r="6" fill="{VIO}"/>' + text(info, tx + 22, 263, 19, 500)
    else:
        H = 206; x = c.x; b = panel(x, 0, c.w, H) + f'<svg x="{x+20:.2f}" y="20" width="166" height="166" viewBox="0 0 166 166">{picture(t, False) or letters(t["name"])}</svg>'
        b += text(t["name"], x + 208, 58, fit(t["name"], 27, 600, c.w - 224), 600, track=-.5)
        for i, l in enumerate(wrap(desc, 19, 500, c.w - 224, 3 if not info else 2)): b += text(l, x + 208, 91 + i * 26, 19, 500, GREY)
        if info: b += f'<circle cx="{x+214:.2f}" cy="165" r="6" fill="{VIO}"/>' + text(info, x + 230, 171, fit(info, 18.5, 500, c.w - 246), 500)
    out(name, c.box(H), b, css, title=f'{t["name"]}. {desc}')
    return img(f"{name}.svg", c.pct(), f'{t["name"]}. {desc}', t.get("link", ""), f'Open {t["name"]}')

BH = 142
def tool_button(name, t, btn, c):
    small, big, link = btn; dl = is_file(link); x = c.x; lab = "Download" if dl else "Open"
    b = panel(x, 0, c.w, BH) + text(small, x + 22, 36, fit(small, 18.5, 500, c.w - 40), 500, GREY) + text(big, x + 21, 68, fit(big, 27, 600, c.w - 40), 600, track=-.5)
    pw = width(lab, 19, 600) + 62; bg, fg = (WHITE, INK) if dl else ("#2c2c2c", WHITE); ax = x + 22 + pw - 28
    b += f'<rect x="{x+22:.2f}" y="85" width="{pw:.2f}" height="40" rx="20" fill="{bg}"/>' + text(lab, x + 39, 111.5, 19, 600, fg)
    b += f'<path {stroke(fg, 2.6)} d="' + (f'M{ax:.2f} 97v13m-5.500 -5.500l5.500 5.500l5.500 -5.500M{ax-6.5:.2f} 114.500h13' if dl else f'M{ax-5:.2f} 111l10.500 -10.500m-8.500 0h8.500v8.500') + '"/>'
    out(name, c.box(BH), b, title=f'{t["name"]} for {big}: {lab}')
    return img(f"{name}.svg", c.pct(), f'{lab} {t["name"]}: {small}, {big}', link, f'{lab} {t["name"]} ({big})')

def tools(ts):
    md, i = [], 0
    while i < len(ts):
        pair = ts[i:i+2] if len(ts) - i >= 2 else [ts[i]]; k = len(pair)
        md.append("".join(tool_card(f"tool-{i+j+1}", t, Cell(j / k, (j + 1) / k), k == 1) for j, t in enumerate(pair)))
        per = 4 // k; rows = max(math.ceil(len(t["buttons"]) / per) for t in pair)
        for r in range(rows):
            line = ""
            for j, t in enumerate(pair):
                bs = t["buttons"][r*per:(r+1)*per]
                if not bs: 
                    if any(q["buttons"][r*per:] for q in pair[j+1:]):
                        c = Cell(j / k, (j + 1) / k); out("space", f"0 0 {W/k:.2f} {BH+G}", ""); line += img("space.svg", c.pct(), "")
                    continue
                for z, btn in enumerate(bs):
                    a = j / k; s = 1 / k / len(bs); line += tool_button(f"tool-{i+j+1}-{r*per+z+1}", t, btn, Cell(a + z * s, a + (z + 1) * s))
            md.append(line)
        i += k
    return "<p>" + "<br>".join(md) + "</p>"

# ------------------------------------------------------------ videos
def videos(chosen):
    feed, dates = [], {}
    try:
        for e in re.findall(r"<entry>.*?</entry>", get(FEED).decode(), re.S):
            v = re.search(r"<yt:videoId>([\w-]+)", e).group(1); feed.append((v, html.unescape(re.search(r"<title>(.*?)</title>", e, re.S).group(1)))); dates[v] = re.search(r"<published>([\d-]{10})", e).group(1)
    except Exception as e: print("YouTube list not available today:", e)
    names = dict(feed); ids = list(dict.fromkeys(chosen + [v for v, _ in feed]))[:3]
    if len(ids) < 3: raise ValueError("fewer than three videos found")
    md, new = "", {}; S = 2
    F = lambda w, z: ImageFont.truetype(f"{HERE}/fonts/geist-{w}.ttf", round(z * S))
    for i, v in enumerate(ids):
        title = names.get(v) or json.loads(get(f"https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v={v}&format=json"))["title"]
        short = re.sub(r"\s+", " ", "".join(ch for ch in title.split(" | ")[0] if ord(ch) < 0x250 or ch in "\u2013\u2014\u2018\u2019\u201c\u201d")).strip() or "Watch the video"
        for q in ("maxresdefault", "hqdefault"):
            try: pic = Image.open(io.BytesIO(get(f"https://i.ytimg.com/vi/{v}/{q}.jpg"))).convert("RGB"); break
            except Exception: pic = None
        if pic is None: raise ValueError(f"no thumbnail for {v}")
        c = Cell(i / 3, (i + 1) / 3); H = 292; Z = 4                                   # drawn at 4x, saved at 2x for smooth corners
        cv = Image.new("RGBA", (round(W / 3 * S), (H + G) * S), (0, 0, 0, 0)); cw, th = round(c.w * S), round(c.w * S * 9 / 16)
        card = Image.new("RGB", (cw, H * S), INK); r = pic.width * 9 / 16
        if pic.height > r + 2: pic = pic.crop((0, round((pic.height - r) / 2), pic.width, round((pic.height + r) / 2)))
        card.paste(pic.resize((cw, th), Image.LANCZOS), (0, 0)); d = ImageDraw.Draw(card)
        for k, l in enumerate(wrap(short, 20, 600, c.w - 38, 2)): d.text((18 * S, th + (34 + k * 26) * S), l, font=F(600, 20), fill=WHITE, anchor="ls")
        when = datetime.date.fromisoformat(dates[v]).strftime("%d %b %Y").lstrip("0") if v in dates else "Watch on YouTube"
        y = (H - 21) * S; d.polygon([(19 * S, y - 13 * S), (19 * S, y), (30 * S, y - 6.5 * S)], fill="#a06bff"); d.text((38 * S, y), when, font=F(500, 17), fill=GREY, anchor="ls")
        big = (cw * Z // S, H * Z); m = Image.new("L", big, 0); ImageDraw.Draw(m).rounded_rectangle((0, 0, big[0] - 1, big[1] - 1), R * Z, fill=255)
        ln = Image.new("L", big, 0); ImageDraw.Draw(ln).rounded_rectangle((0, 0, big[0] - 1, big[1] - 1), R * Z, outline=46, width=round(1.5 * Z))
        card.paste(Image.new("RGB", card.size, WHITE), (0, 0), ln.resize(card.size, Image.LANCZOS)); cv.paste(card, (round((c.x - c.a * W) * S), 0), m.resize(card.size, Image.LANCZOS))
        buf = io.BytesIO(); cv.save(buf, "WEBP", quality=88, method=6); new[f"video-{i+1}.webp"] = buf.getvalue()
        md += img(f"video-{i+1}.webp", c.pct(), title, f"https://www.youtube.com/watch?v={v}", f"Watch: {title}")
    for f, data in new.items(): open(f"{OUT}/{f}", "wb").write(data)
    return f"<p>{md}</p>"

# ------------------------------------------------------------ tech stack
def tech(rows):
    icons = {k.lower(): v for k, v in json.load(open(f"{HERE}/icons.json", encoding="utf-8")).items()}; EXTRA = {"cavalry": ("Ca", "#4dff79")}
    need = lambda n: 38 + width(n, 22, 600) + 36; lines, cur = [], []
    count = max(1, math.ceil(sum(need(n) + 10 for n, _ in rows) / (W + 10))); goal = sum(need(n) for n, _ in rows) / count
    for n, l in rows:
        if cur and (sum(need(q) for q, _ in cur) + need(n) + 10 * len(cur) > W or (len(lines) < count - 1 and sum(need(q) for q, _ in cur) + need(n) / 2 > goal)): lines.append(cur); cur = []
        cur.append((n, l))
    if cur: lines.append(cur)
    md, k, H, g = [], 0, 62, 10
    for line in lines:
        ws = [need(n) for n, _ in line]; ex = (W + g - sum(w + g for w in ws)) / len(line); ex = min(ex, 90); x = 0; s = ""
        for (n, l), w0 in zip(line, ws):
            w = w0 + ex; k += 1; a, z = x * W / (W + g), (x + w + g) * W / (W + g); tw = 38 + width(n, 22, 600); q = x + (w - tw) / 2
            b = f'<rect x="{x:.2f}" y="0" width="{w:.2f}" height="{H}" rx="14" fill="#1b1b1b"/><rect x="{x+.75:.2f}" y=".75" width="{w-1.5:.2f}" height="{H-1.5}" rx="13.250" fill="none" stroke="#fff" stroke-opacity=".12" stroke-width="1.500"/>'
            ic = icons.get(n.lower())
            if ic: b += f'<path transform="translate({q:.2f} 18) scale(1.0833)" fill="{ic["color"]}" d="{ic["path"]}"/>'
            else:
                t, col = EXTRA.get(n.lower(), (n[:2].capitalize(), WHITE)); b += f'<rect x="{q+1:.2f}" y="19" width="24" height="24" rx="4" fill="{col}"/>' + text(t, q + 13, 36, 14.5, 600, INK, track=-.3, anchor="middle")
            out(f"tech-{k}", f"{a:.2f} 0 {z-a:.2f} {H+g}", b + text(n, q + 38, 39, 22, 600), title=n)
            s += img(f"tech-{k}.svg", f"{math.floor((z-a)/W*10000)/100:g}%", n, l, f"Open {n}"); x += w + g
        md.append(s)
    return "<p>" + "<br>".join(md) + "</p>"

# ------------------------------------------------------------ put it on the page
def main():
    os.makedirs(OUT, exist_ok=True); s = settings(); path = f"{ROOT}/README.md"; page = open(path, encoding="utf-8").read(); bad = False
    for mark, fn in (("NUMBERS", lambda: numbers(s["numbers"])), ("SNAKE", snake), ("TOOLS", lambda: tools(s["tools"])), ("VIDEOS", lambda: videos(s["videos"])), ("TECH", lambda: tech(s["tech"]))):
        try: new = fn()
        except Exception as e: print(f"{mark}: kept as it was, because {e}"); bad = True; continue
        page, n = re.subn(rf"(<!-- {mark} -->).*?(<!-- /{mark} -->)", lambda m: f"{m.group(1)}\n{new}\n{m.group(2)}", page, flags=re.S)
        print(f"{mark}: updated" if n else f"{mark}: the marker is missing in README.md")
    open(path, "w", encoding="utf-8").write(page)
    used = set(re.findall(r"assets/([\w.-]+)", page))
    for f in os.listdir(OUT):                                      # remove drawings that are no longer on the page
        if f not in used and re.match(r"(number|tool|video|tech|stat|btn|nav|header|contact|space|squares|toolbox|stats|dither|halftone|mandala-flip|folder-motion|refracted-glass|modifier-quick-search|lensbar)[\w-]*\.(svg|webp|png)$", f): os.remove(f"{OUT}/{f}")
if __name__ == "__main__": main()
