"""Redraws the Obinary profile page from settings.txt, the GitHub contribution chart and the YouTube channel."""
import collections, datetime, html, io, json, math, os, re, sys, urllib.request
import uharfbuzz as hb
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE, OUT = f"{ROOT}/scripts", f"{ROOT}/assets"
USER = "obinary"
POPULAR = "https://www.youtube.com/feeds/videos.xml?playlist_id=UULPihrjDV3N4-yXfbUduGi7rg"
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
    s = {"videos": [], "tools": [], "numbers": [], "tech": [], "contact": {}}; cur = None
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
        elif cur == "contact": s["contact"][k.lower()] = v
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
def out(name, box, body, css="", defs="", title="", stretch=False):
    css = f"<style>{css}{STILL}</style>" if css else ""; defs = f"<defs>{defs}</defs>" if defs else ""
    open(f"{OUT}/{name}.svg", "w", encoding="utf-8").write(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{box}"{" preserveAspectRatio={0}none{0}".format(chr(34)) if stretch else ""} role="img"><title>{esc(title)}</title>{css}{defs}{body}</svg>\n')
    written.add(f"{name}.svg")

class Cell:
    """One piece of a row. a and b are its start and end as a fraction of the row, so linked pieces line up exactly."""
    def __init__(s, a, b): s.a, s.b, s.x, s.w = a, b, a * (W + G), (b - a) * (W + G) - G
    def box(s, h): return f"{s.a*W:.2f} 0 {(s.b-s.a)*W:.2f} {h+G}"
    def pct(s): return f"{math.floor((s.b - s.a) * 10000 + 1e-6) / 100:g}%"
def img(file, w, alt, link="", tip=""):
    i = f'<img align="top" src="./assets/{file}" width="{w}" alt="{esc(alt)}"' + (f' title="{esc(tip)}"' if tip else "") + ">"
    return f'<a href="{esc(link)}">{i}</a>' if link else i

# One line with an arrow on each side. GitHub allows no scripts, so this uses two <details> with the same name: opening one
# closes the other, in place, without moving the page. The left arrow opens page one, the right arrow opens page two.
ARROW = 4                                                          # width of an arrow, in percent of the page
def tile(name, side, tall, small, tip):
    """An arrow. tall and small are its height compared to its width, on a computer and on a phone."""
    d = "M57 33l-17 17l17 17" if side == "left" else "M43 33l17 17l-17 17"
    for n, r, low in ((name, tall, 97), (f"{name}-s", small, 240)):   # low: empty space below, as tall as the space below a page
        h = round(100 * r, 1)
        out(n, f"0 0 100 {h + low}", panel(0, 0, 100, h, r=30).replace('stroke-width="1.5"', 'stroke-width="3.5"')
            + f'<g transform="translate(0 {h/2-50:.1f})"><circle cx="50" cy="50" r="36" fill="{WHITE}"/><path {stroke(INK, 7)} d="{d}"/></g>', title=tip)
    return (f'<a id="{name}" title="{esc(tip)}"><picture><source media="(max-width: 620px)" srcset="./assets/{name}-s.svg">'
            f'<img align="{side}" src="./assets/{name}.svg" width="{ARROW}%" alt="{esc(tip)}"></picture></a>')
def pages(key, first, second, tall, small, tips):
    left, right = tile(f"{key}-back", "left", tall, small, tips[0]), tile(f"{key}-next", "right", tall, small, tips[1]); out("space", "0 0 100 10", ""); out("space-low", "0 0 1 16", "")
    for n, c in (("dot", "#0d1117"), ("dot-light", "#ffffff")): out(n, "0 0 5 5", f'<rect width="5" height="5" fill="{c}"/>')
    # GitHub adds a small triangle and 16 px under each <details>. The tags make the triangle tiny, the dot hides it,
    # and the two empty pictures keep both pages at the same height, so nothing jumps.
    tags = ("samp", "samp", "sup", "sub", "sub"); empty = lambda f, a: f'<a id="{f}"><img {a} src="./assets/{f}.svg" alt=""></a>'
    wide, low = empty("space", 'align="right" width="92%" height="21"'), empty("space-low", 'align="top" width="1" height="16"')
    dot = '<sup><a id="dot"><picture><source media="(prefers-color-scheme: light)" srcset="./assets/dot-light.svg"><img align="top" src="./assets/dot.svg" width="5" height="5" alt=""></picture></a></sup>'
    return ("<div>" + "".join(f"<{t}>" for t in tags) + f'<details name="{key}"><summary><div>{wide}{right}'
            f'<details name="{key}" open><summary><div>{dot}</div><div>{left}</div></summary><div align="center">{first}</div></details></div></summary>'
            f'<div align="center">{second}</div><div>{low}</div></details><div><br clear="all"></div>' + "".join(f"</{t}>" for t in tags[::-1]) + "</div>")

# ------------------------------------------------------------ title and contact
def profile(contact):
    src = open(f"{HERE}/pictures/profile.svg", encoding="utf-8").read(); cut = 550
    for n, x, w in (("profile-1", 0, cut), ("profile-2", cut, W - cut)):
        open(f"{OUT}/{n}.svg", "w", encoding="utf-8").write(re.sub(r'viewBox="[^"]*"', f'viewBox="{x} 0 {w} 366"', src, count=1))
    link = contact.get("message") or "mailto:" + contact.get("email", "")
    return (f"<p>{img('profile-1.svg', '55%', 'Obinary, Creative Engineer. Code in. Busywork out. Plugins, scripts and software that help motion designers work faster.', f'https://github.com/{USER}?tab=repositories', 'See the projects')}"
            f"{img('profile-2.svg', '45%', 'Open for projects. Send a message.', link, 'Open for projects: send a message')}</p>")
def contact(c):
    cards = []
    if c.get("message"): cards.append(("Send a message", "Instagram DM, for a quick chat", c["message"], '<path d="M17 21a6 6 0 0 1 6-6h14a6 6 0 0 1 6 6v10a6 6 0 0 1-6 6h-8l-8 7v-7.300a6 6 0 0 1-4-5.700zM25 26h.1M30 26h.1M35 26h.1"/>', WHITE, INK))
    if c.get("email"): cards.append(("Send an email", c["email"], f"mailto:{c['email']}?subject=Project%20for%20Obinary", '<rect x="14" y="18" width="32" height="24" rx="5"/><path d="M15 21l15 12l15-12"/>', VIO, WHITE))
    md = ""
    for i, (t, sub, link, ic, bg, fg) in enumerate(cards):
        q = Cell(i / len(cards), (i + 1) / len(cards)); H = 112; x = q.x
        b = panel(x, 0, q.w, H) + f'<g transform="translate({x+24:.2f},26)"><rect width="60" height="60" rx="16" fill="{bg}"/><g {stroke(fg, 3.2)}>{ic}</g></g>' + text(t, x + 106, 52, 28, 600, track=-.5) + text(sub, x + 107, 81, fit(sub, 19, 500, q.w - 180), 500, GREY)
        b += f'<path {stroke(WHITE, 3)} d="M{x+q.w-52:.2f} 65l18-18m-14 0h14v14"/>'
        out(f"contact-{i+1}", q.box(H), b, title=f"{t}: {sub}"); md += img(f"contact-{i+1}.svg", q.pct(), f"{t}: {sub}", link, t)
    return f"<p>{md}</p>"

# ------------------------------------------------------------ numbers
NUM = {"instagram": (WHITE, INK, '<rect x="16" y="16" width="26" height="26" rx="8"/><circle cx="29" cy="29" r="6"/>'),
       "subscribers": (VIO, WHITE, '<circle cx="25" cy="23" r="6.500"/><path d="M13 43c0-7 5-11 12-11s12 4 12 11M37 18a6.500 6.500 0 0 1 0 10M43 42c0-5-1.500-8-5-10"/>'),
       "videos": (WHITE, INK, '<rect x="14" y="17" width="30" height="24" rx="5"/><path d="M26 24v10l8-5z"/>'),
       "top tutorial": ("#2c2c2c", WHITE, '<path d="M20 14h18v9a9 9 0 0 1-18 0zM20 17h-5c0 6 2 8 6 9M38 17h5c0 6-2 8-6 9M29 32v7M22 43h14M25 39h8"/>'),
       "releases": ("#2c2c2c", WHITE, '<path d="M29 14l13 7.500v15L29 44l-13-7.500v-15zM16 21.500l13 7.500l13-7.500M29 29v15"/>')}
def numbers(rows):
    md = ""; n = len(rows)
    for i, (name, val, link) in enumerate(rows):
        if val.lower() == "auto":                                  # most watched video of the channel, straight from YouTube
            e = re.search(r"<entry>.*?</entry>", get(POPULAR).decode(), re.S).group(0); v = int(re.search(r'<media:statistics views="(\d+)"', e).group(1))
            val = f"{v/1e6:.1f}M views" if v >= 1e6 else f"{round(v/1000)}K views" if v >= 1000 else f"{v} views"; link = link or "https://www.youtube.com/watch?v=" + re.search(r"<yt:videoId>([\w-]+)", e).group(1)
        c = Cell(i / n, (i + 1) / n); bg, fg, ic = NUM.get(name.lower(), ("#2c2c2c", WHITE, '<path d="M17 38l8-9l6 5l11-14"/>')); H = 100
        b = panel(c.x, 0, c.w, H) + f'<g transform="translate({c.x+20:.2f},21)"><rect width="58" height="58" rx="15" fill="{bg}"/><g {stroke(fg)}>{ic}</g></g>'
        b += text(name, c.x + 94, 45, fit(name, 20, 500, c.w - 108), 500, GREY) + text(val, c.x + 93, 78, fit(val, 31, 600, c.w - 104), 600, track=-.6)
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

GLYPHS = {"O": "01110 10001 10001 10001 10001 10001 01110", "B": "11110 10001 10001 11110 10001 10001 11110", "I": "111 010 010 010 010 010 111",
          "N": "10001 11001 10101 10101 10011 10001 10001", "A": "01110 10001 10001 11111 10001 10001 10001", "R": "11110 10001 10001 11110 10100 10010 10001", "Y": "10001 10001 01010 00100 00100 00100 00100"}
def snake():
    """Round one: the snake eats the real contribution chart. Round two: it eats the name. Then it starts again."""
    days, total = contributions(); dates = sorted(days); first = datetime.date.fromisoformat(dates[0])
    start = first - datetime.timedelta(days=(first.weekday() + 1) % 7); chart = {}
    for d in dates:
        k = (datetime.date.fromisoformat(d) - start).days
        if days[d]: chart[(k // 7, k % 7)] = days[d]
    N = max(53, (datetime.date.fromisoformat(dates[-1]) - start).days // 7 + 1); cols = []
    for ch in "OBINARY":
        g = GLYPHS[ch].split(); cols += [[g[y][c] == "1" for y in range(7)] for c in range(len(g[0]))] + [[False] * 7]
    off = (N - len(cols) + 1) // 2; name = {(x + off, y): (4, 4, 3, 2)[(x * 7 + y * 5) % 4] for x, c in enumerate(cols) for y in range(7) if c[y]}
    P = 936 / N; cs = P - 3.8; X = lambda x: 32 + x * P; Y = lambda y: 34 + y * P
    SHADE = ["#222222", "#5c5c5c", "#8f8f8f", "#c8c8c8", "#ffffff"]; L, STEP = 5, .07
    def walk(food):
        left = set(food); path = [(i, 3) for i in range(-6, 1)]; ate = {}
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
        return path + [(N + i, 3) for i in range(L + 3)], ate
    REST = 30                                                      # steps between the rounds, while new squares fade in
    rounds = []; t = 0
    for food in (chart, name): path, ate = walk(food); rounds.append((food, path, ate, t)); t += len(path) - 1 + REST
    S = t; T = f"{S*STEP:.2f}s"; pc = lambda i: f"{100*i/S:.3f}%"
    # everything runs on one clock (CSS animations of the same length), so squares and snake can never drift apart
    kf = ""
    for food, path, ate, t0 in rounds:
        for i, (x, y) in enumerate(path):
            if 0 < i < len(path) - 1 and (path[i+1][0] - x, path[i+1][1] - y) == (x - path[i-1][0], y - path[i-1][1]): continue
            kf += f"{pc(t0+i)}{{transform:translate({X(x):.2f}px,{Y(y):.2f}px){';animation-timing-function:step-end' if i == len(path)-1 else ''}}}"
    css = f"@keyframes s{{{kf}100%{{transform:translate({X(-6):.2f}px,{Y(3):.2f}px)}}}}.s{{animation:s {T} linear infinite backwards}}.q{{transform-box:fill-box;transform-origin:center}}"
    sq = lambda x, y, extra: f'<rect x="{X(x):.2f}" y="{Y(y):.2f}" width="{cs:.2f}" height="{cs:.2f}" rx="3.600" {extra}/>'
    b = panel(0, 0, W, 228) + "".join(sq(x, y, f'fill="{SHADE[0]}"') for x in range(N) for y in range(7)); lit = ""; bar = ["0%{transform:scaleX(0)}"]; n = 0
    ON, OFF = "opacity:1;transform:scale(1)", "opacity:0;transform:scale(.3)"
    for r, (food, path, ate, t0) in enumerate(rounds):
        end = t0 + len(path) - 1
        for k, c in enumerate(sorted(ate, key=ate.get)):
            e = t0 + ate[c]; a = (t0 if r else S) - REST + 3 + c[0] * 15 / N      # squares appear softly from left to right
            if r: kfs = f"0%,{pc(a)}{{{OFF}}}{pc(a+9)},{pc(e-.35)}{{{ON}}}{pc(e)},100%{{opacity:0;transform:scale(1)}}"
            else: kfs = f"0%,{pc(e-.35)}{{{ON}}}{pc(e)}{{opacity:0;transform:scale(1)}}{pc(e+.5)},{pc(a)}{{{OFF}}}{pc(a+9)},100%{{{ON}}}"
            css += f"@keyframes c{n}{{{kfs}}}.c{n}{{animation:c{n} {T} linear infinite}}"
            lit += sq(*c, f'class="q c{n}" fill="{SHADE[food[c]]}"'); n += 1
            bar.append(f"{pc(e-.35)}{{transform:scaleX({k/len(ate):.4f})}}{pc(e)}{{transform:scaleX({(k+1)/len(ate):.4f})}}")
        full = 1 if ate else 0; bar.append(f"{pc(end+2)}{{transform:scaleX({full})}}{pc(end+12)}{{transform:scaleX(0)}}")
    css += f"@keyframes b{{{''.join(bar)}100%{{transform:scaleX(0)}}}}.b{{animation:b {T} linear infinite;transform-origin:32px 0}}"; body = ""
    for i in range(L - 1, -1, -1):
        z = cs + (3.4, 2, 0, -2.4, -4.6)[i]; o = (cs - z) / 2
        body += f'<g class="s" style="animation-delay:{i*STEP:.3f}s"><rect x="{o:.2f}" y="{o:.2f}" width="{z:.2f}" height="{z:.2f}" rx="4.500" fill="{"#a06bff" if i == 0 else VIO}"/></g>'
    b += lit + f'<g clip-path="url(#k)">{body}</g><rect x="32" y="180" width="932" height="12" rx="6" fill="{SHADE[0]}"/><g clip-path="url(#p)"><rect class="b" x="32" y="180" width="932" height="12" fill="{VIO}"/></g>'
    alt = f"A snake eats {total} contributions from the last year, then the word Obinary"
    out("snake", f"0 0 {W} {228+G}", b, css, '<clipPath id="k"><rect x="2" y="2" width="996" height="224" rx="20"/></clipPath><clipPath id="p"><rect x="32" y="180" width="932" height="12" rx="6"/></clipPath>', alt)
    return f"<p>{img('snake.svg', '100%', alt, f'https://github.com/{USER}?tab=repositories', 'See the projects')}</p>"

# ------------------------------------------------------------ tools
def is_file(link): return bool(re.search(r"/releases/(latest/)?download/|\.(exe|msi|dmg|pkg|zip|rar|7z|zxp|jsx|jsxbin|ffx|aex|py|js|cube|aep|prfpset|mogrt|blend|atn|psd|deb|appimage)(\?|$)", link, re.I))
def picture(t, wide):
    f = f"{HERE}/pictures/{t.get('picture', '')}{'-wide' if wide else ''}.svg"
    return open(f, encoding="utf-8").read() if t.get("picture") and os.path.exists(f) else None
def letters(name):
    p = re.findall(r"[A-Za-z0-9]+", name) or ["?"]; s = p[0][:2].capitalize() if len(p) == 1 else (p[0][0] + p[1][0]).upper()
    return f'<rect width="166" height="166" rx="16" fill="#fff"/>' + text(s, 83, 110, 74, 600, INK, track=-3, anchor="middle")

TH = 178                                                           # height of a tool bar
def tool_bar(k, t):
    """One bar, 1000 units wide: the tool on the left, its options with their buttons on the right."""
    bs = t["buttons"][:4]; bw = {0: 0, 1: 210, 2: 160, 3: 138, 4: 126}[len(bs)]; x0 = W - 20 - len(bs) * bw; frame = panel(0, 0, W, TH); key = f"tool-{k}"
    b = f'<svg x="24" y="24" width="130" height="130" viewBox="0 0 166 166">{picture(t, False) or letters(t["name"])}</svg>'; lim = x0 - 184 - 14
    b += text(t["name"], 183, 60, fit(t["name"], 36, 600, lim), 600, track=-1); info = t.get("info", "")
    for i, l in enumerate(wrap(t.get("text", ""), 19, 500, lim, 2 if info else 3)): b += text(l, 184, 91 + i * 25, 19, 500, GREY)
    if info: b += f'<circle cx="190" cy="143" r="5.500" fill="{VIO}"/>' + text(info, 204, 149, fit(info, 17.5, 500, lim - 20), 500)
    parts = [(f"{key}", 0, x0, b, t.get("link", ""), f'{t["name"]}. {t.get("text", "")}', f'Open {t["name"]}')]
    for z, (small, big, link) in enumerate(bs):
        x = x0 + z * bw; w = bw - 10; dl = is_file(link); lab = "Download" if dl else "Open"; m = x + w / 2; bg, fg = (WHITE, INK) if dl else ("#333333", WHITE)
        c = f'<rect x="{x:.2f}" y="24" width="{w}" height="130" rx="14" fill="{TILE}"/>' + text(small, m, 52, fit(small, 15.5, 500, w - 16), 500, GREY, anchor="middle") + text(big, m, 84, fit(big, 23, 600, w - 14), 600, track=-.4, anchor="middle")
        lw = width(lab, 14, 600); pw = lw + 37; px0 = m - pw / 2; ax = px0 + pw - 16
        c += f'<rect x="{px0:.2f}" y="105" width="{pw:.2f}" height="32" rx="16" fill="{bg}"/>' + text(lab, px0 + 12, 126, 14, 600, fg)
        c += f'<path {stroke(fg, 2.2)} d="' + (f'M{ax:.2f} 115.500v7.500m-3.300-3.300l3.300 3.300l3.300-3.300M{ax-3.8:.2f} 126.500h7.600' if dl else f'M{ax-3.5:.2f} 125l7.500-7.500m-6.200 0h6.200v6.200') + '"/>'
        parts.append((f"{key}-{z+1}", x - (0 if z else 0), W if z == len(bs) - 1 else x + bw, c, link, f'{lab} {t["name"]}: {small}, {big}', f'{lab} {t["name"]} for {big}'))
    return frame, parts
def tools(ts):
    many = len(ts) > 1; md = []; scale = .84 if many else 1
    for k, t in enumerate(ts, 1):
        frame, parts = tool_bar(k, t); row = ""
        for file, a, z, art, link, alt, tip in parts:
            row += img(f"{file}.svg", f"{math.floor((z - a) * 10 * scale) / 100:g}%", alt, link, tip)
            out(file, f"{a:.2f} 0 {z-a:.2f} {TH+G}", frame + art, title=alt)
        md.append(row)
    if not many: return f"<p>{md[0]}</p>" if md else ""
    tall = TH / W * 84 / ARROW                                     # tool one first, all others behind the right arrow
    return pages("tools", md[0], "<br>".join(md[1:]), tall, tall, ("First tool", "More tools"))

# ------------------------------------------------------------ videos
def videos(chosen):
    feed, dates = [], {}
    try:
        for e in re.findall(r"<entry>.*?</entry>", get(FEED).decode(), re.S):
            v = re.search(r"<yt:videoId>([\w-]+)", e).group(1); feed.append((v, html.unescape(re.search(r"<title>(.*?)</title>", e, re.S).group(1)))); dates[v] = re.search(r"<published>([\d-]{10})", e).group(1)
    except Exception as e: print("YouTube list not available today:", e)
    names = dict(feed); ids = list(dict.fromkeys(chosen + [v for v, _ in feed]))[:6]
    if len(ids) < 3: raise ValueError("fewer than three videos found")
    md, new = [], {}; S = 2.4; CW, H, GAP, WIDE = 222, 210, 12, 85; I = lambda v: round(v * S)
    F = lambda w, z: ImageFont.truetype(f"{HERE}/fonts/geist-{w}.ttf", round(z * S))
    for i, v in enumerate(ids):
        title = names.get(v) or json.loads(get(f"https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v={v}&format=json"))["title"]
        short = re.sub(r"\s+", " ", "".join(ch for ch in title.split(" | ")[0] if ord(ch) < 0x250 or ch in "\u2013\u2014\u2018\u2019\u201c\u201d")).strip() or "Watch the video"
        for q in ("maxresdefault", "hqdefault"):
            try: pic = Image.open(io.BytesIO(get(f"https://i.ytimg.com/vi/{v}/{q}.jpg"))).convert("RGB"); break
            except Exception: pic = None
        if pic is None: raise ValueError(f"no thumbnail for {v}")
        card = Image.new("RGB", (I(CW), I(H)), INK); th = round(I(CW) * 9 / 16); r = pic.width * 9 / 16
        if pic.height > r + 2: pic = pic.crop((0, round((pic.height - r) / 2), pic.width, round((pic.height + r) / 2)))
        card.paste(pic.resize((I(CW), th), Image.LANCZOS), (0, 0)); d = ImageDraw.Draw(card)
        for k, l in enumerate(wrap(short, 14, 600, CW - 26, 2)): d.text((13 * S, th + (24 + k * 18) * S), l, font=F(600, 14), fill=WHITE, anchor="ls")
        when = datetime.date.fromisoformat(dates[v]).strftime("%d %b %Y").lstrip("0") if v in dates else "Watch on YouTube"
        y = (H - 14) * S; d.polygon([(13 * S, y - 9 * S), (13 * S, y), (20.5 * S, y - 4.5 * S)], fill="#a06bff"); d.text((26 * S, y), when, font=F(500, 12), fill=GREY, anchor="ls")
        def save(name, c, r, line, w, h):                          # rounded corners and a thin line, drawn large and made smaller
            Z = 4; big = (c.width * Z, c.height * Z); box = (0, 0, big[0] - 1, big[1] - 1); m = Image.new("L", big, 0); ImageDraw.Draw(m).rounded_rectangle(box, r * Z, fill=255)
            ln = Image.new("L", big, 0); ImageDraw.Draw(ln).rounded_rectangle(box, r * Z, outline=46, width=round(line * Z)); cv = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            c.paste(Image.new("RGB", c.size, WHITE), (0, 0), ln.resize(c.size, Image.LANCZOS)); cv.paste(c, (0, 0), m.resize(c.size, Image.LANCZOS))
            buf = io.BytesIO(); cv.save(buf, "WEBP", quality=88, method=6); new[name] = buf.getvalue()
        g = 0 if i % 3 == 2 else GAP                               # no space after the last card of a line
        save(f"video-{i+1}.webp", card, 16 * S, .7 * S, I(CW + g), I(H))
        save(f"video-{i+1}-s.webp", pic.resize((333, 187), Image.LANCZOS), 24, 2, round((CW + g) * 1.5), 205)      # phones: only the picture
        md.append(f'<a href="https://www.youtube.com/watch?v={v}" title="{esc("Watch: " + title)}"><picture><source media="(max-width: 620px)" srcset="./assets/video-{i+1}-s.webp">'
                  f'<img align="top" src="./assets/video-{i+1}.webp" width="{math.floor((CW + g) / (3 * CW + 2 * GAP) * WIDE * 100) / 100:g}%" alt="{esc(title)}"></picture></a>')
    for f, data in new.items(): open(f"{OUT}/{f}", "wb").write(data)
    one, two = "".join(md[:3]), "".join(md[3:]); k = WIDE / (3 * CW + 2 * GAP) / ARROW
    return pages("videos", one, two, H * k, (205 + 187) / 1.5 * k, ("First videos", "More videos")) if two else f'<div align="center">{one}</div>'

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
    for mark, fn in (("PROFILE", lambda: profile(s["contact"])), ("NUMBERS", lambda: numbers(s["numbers"])), ("SNAKE", snake), ("TOOLS", lambda: tools(s["tools"])), ("VIDEOS", lambda: videos(s["videos"])), ("TECH", lambda: tech(s["tech"])), ("CONTACT", lambda: contact(s["contact"]))):
        try: new = fn()
        except Exception as e: print(f"{mark}: kept as it was, because {e}"); bad = True; continue
        page, n = re.subn(rf"(<!-- {mark} -->).*?(<!-- /{mark} -->)", lambda m: f"{m.group(1)}\n{new}\n{m.group(2)}", page, flags=re.S)
        print(f"{mark}: updated" if n else f"{mark}: the marker is missing in README.md")
    open(path, "w", encoding="utf-8").write(page)
    used = set(re.findall(r"assets/([\w.-]+)", page))
    for f in os.listdir(OUT):                                      # remove drawings that are no longer on the page
        if f not in used and re.match(r"(number|tools?|videos?|profile|tech|stat|btn|nav|header|contact|space|squares|toolbox|stats|dither|halftone|mandala-flip|folder-motion|refracted-glass|modifier-quick-search|lensbar)[\w-]*\.(svg|webp|png)$", f): os.remove(f"{OUT}/{f}")
if __name__ == "__main__": main()
