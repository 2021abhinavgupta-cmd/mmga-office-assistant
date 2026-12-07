"""Draw the "Your eye" images of the content test (frontend/taste/*.jpg).

    python scripts/make_taste_images.py

Each image is an HTML mockup of a made-up brand built on public-domain photos
(scripts/taste_src/, see SOURCES.txt there), screenshotted with Chrome and
cropped. The options of one question are different approaches to the same brief,
visibly distinct at thumbnail size. Every option is properly designed: a wrong one is
wrong only in what it chooses to say, never because it looks cheap. File names are random: a candidate
can read them, so they must not say which option is the better one (that key is
in backend/content_test_key.py::T_KEY).
"""
import pathlib
import subprocess
import tempfile

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "frontend" / "taste"
SRC = ROOT / "scripts" / "taste_src"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

BASE_CSS = "*{margin:0;padding:0;box-sizing:border-box;font-family:'Segoe UI',system-ui,sans-serif}body{background:#fff}"


def url(name):
    return (SRC / f"{name}.jpg").as_uri()


def photo(name, pos="50% 50%", filt="none"):
    return (f'<div class="cell"><div style="position:absolute;inset:0;background:url({url(name)}) {pos}/cover;'
            f'filter:{filt}"></div></div>')


def tile(msg, bg, fg, size=17, font="Georgia,serif", extra="font-weight:700"):
    return (f'<div class="cell" style="background:{bg};display:flex;align-items:center;justify-content:center;'
            f'text-align:center;padding:8px"><span style="color:{fg};font-size:{size}px;line-height:1.3;'
            f'font-family:{font};{extra}">{msg}</span></div>')


# ── the Instagram app, shared by every Instagram mockup ──
IG_CSS = """body{width:390px;height:844px;overflow:hidden;position:relative;color:#000;font-size:14px}
body *{font-family:-apple-system,'Segoe UI',Roboto,sans-serif}svg{display:block;fill:none;stroke:#000;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
.bar{display:flex;align-items:center;gap:18px;height:48px;padding:0 14px}.bar b{font-size:19px;margin-right:auto}
.head{display:flex;align-items:center;padding:4px 14px 0}.story{width:92px;height:92px;border-radius:50%;padding:3px;background:linear-gradient(45deg,#feda75,#fa7e1e,#d62976,#962fbf)}
.story i{display:block;width:100%;height:100%;border-radius:50%;border:3px solid #fff}
.st{flex:1;text-align:center;font-size:13.5px}.st b{display:block;font-size:17px}
.bio{padding:8px 14px 0;line-height:1.34}.bio .cat{color:#737373}.bio .link{color:#00376b;display:flex;gap:5px;align-items:center;font-weight:600}
.by{display:flex;align-items:center;gap:8px;padding:9px 14px 0;font-size:12px;line-height:1.3}
.by .faces{display:flex}.by .faces i{width:26px;height:26px;border-radius:50%;border:2px solid #fff;margin-right:-9px}.by .faces{padding-right:9px}
.btns{display:flex;gap:6px;padding:11px 14px 0}.btns b{flex:1;text-align:center;background:#efefef;border-radius:8px;padding:6px 0;font-size:13.5px}
.btns b.add{flex:0 0 34px;display:flex;justify-content:center;align-items:center}
.hls{display:flex;gap:13px;padding:13px 14px 8px}.hl{text-align:center;font-size:12px;width:66px}
.ring{width:66px;height:66px;border-radius:50%;border:1.5px solid #dbdbdb;padding:3px;margin-bottom:4px}.ring i{display:block;width:100%;height:100%;border-radius:50%}
.tabs{display:flex;height:42px;border-top:1px solid #efefef}.tabs span{flex:1;display:flex;justify-content:center;align-items:center}.tabs span:first-child{border-bottom:1.5px solid #000}
.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:2px}.cell{position:relative;aspect-ratio:4/5;overflow:hidden}
.mark{position:absolute;top:7px;right:7px}.mark svg{stroke:#fff;filter:drop-shadow(0 0 2px #0007)}
.views{position:absolute;left:7px;bottom:6px;color:#fff;font-size:12px;font-weight:600;text-shadow:0 0 4px #0009}
.nav{position:absolute;left:0;right:0;bottom:0;height:52px;background:#fff;border-top:1px solid #efefef;display:flex;justify-content:space-around;align-items:center}
.nav i{width:26px;height:26px;border-radius:50%;border:2px solid #000}"""


def icon(d, size=24):
    return f'<svg width="{size}" height="{size}" viewBox="0 0 24 24">{d}</svg>'


BACK = '<path d="M15 4l-8 8 8 8"/>'
BELL = '<path d="M6 16V10a6 6 0 0112 0v6l2 2H4zM10 21h4"/>'
DOTS = '<path d="M5 12h.01M12 12h.01M19 12h.01" stroke-width="3.2"/>'
CHAIN = '<path d="M10 14a4 4 0 006 0l3-3a4 4 0 00-6-6l-1 1M14 10a4 4 0 00-6 0l-3 3a4 4 0 006 6l1-1"/>'
GRIDI = '<path d="M3 3h18v18H3zM9 3v18M15 3v18M3 9h18M3 15h18"/>'
REELI = '<rect x="3" y="3" width="18" height="18" rx="4"/><path d="M3 8h18M8 3l3 5M14 3l3 5M10 12l5 3-5 3z"/>'
TAGI = '<path d="M4 5h5l3-3 3 3h5v16H4z"/><circle cx="12" cy="11" r="3"/><path d="M7 21c1-5 9-5 10 0"/>'
HOMEI = '<path d="M3 11l9-8 9 8v10h-6v-6H9v6H3z"/>'
FINDI = '<circle cx="11" cy="11" r="7"/><path d="M16 16l5 5"/>'
PLUSI = '<rect x="3" y="3" width="18" height="18" rx="5"/><path d="M12 8v8M8 12h8"/>'
PERSON = '<circle cx="10" cy="8" r="4"/><path d="M3 20c1-7 13-7 14 0M19 8v6M16 11h6"/>'
CAROUSEL = '<rect x="3" y="7" width="14" height="14" rx="2"/><path d="M8 3h11a2 2 0 012 2v11"/>'


def img(name, pos="50% 50%", size="cover"):
    return f"url({url(name)}) {pos}/{size} no-repeat"


def post(bg, mark=None, views=None):
    extra = f'<span class="mark">{icon(mark, 18)}</span>' if mark else ""
    extra += f'<span class="views">&#9655; {views}</span>' if views else ""
    return f'<div class="cell" style="background:{bg}">{extra}</div>'


def words(msg, bg, fg):
    return (f'<div class="cell" style="background:{bg};display:flex;align-items:center;justify-content:center;text-align:center">'
            f'<span style="color:{fg};font:italic 400 17px/1.35 Georgia">{msg}</span></div>')


def app_bar(handle):
    return f'<div class="bar">{icon(BACK)}<b>{handle}</b>{icon(BELL)}{icon(DOTS)}</div>'


TABS = f'<div class="tabs"><span>{icon(GRIDI)}</span><span>{icon(REELI)}</span><span>{icon(TAGI)}</span></div>'
NAVBAR = f'<div class="nav">{icon(HOMEI)}{icon(FINDI)}{icon(PLUSI)}{icon(REELI)}<i></i></div>'


def shot(name):
    return f"url({url(name)}) center/cover"


# T1: strength gym. Four different ways to run the same page.
INK, LIME = "#1d1f1c", "#c8f04a"


# The two designed posts of the good gym page. Both use the outline of a weight
# plate as their shared motif. Every element sets its own font, because IG_CSS
# would otherwise override an inherited one.
def plate(size, left, top, colour):
    return "".join(
        f'<i style="position:absolute;left:{left + gap}px;top:{top + gap}px;width:{size - 2 * gap}px;height:{size - 2 * gap}px;'
        f'border-radius:50%;border:1px solid {colour}"></i>' for gap in (0, 9, size // 2 - 13))


def line(top, msg, style):
    return f'<div style="position:absolute;left:0;right:0;top:{top}px;white-space:nowrap;{style}">{msg}</div>'


COND = "font-family:Bahnschrift;font-stretch:condensed;"
SERIF = "font-family:Georgia;font-style:italic;"

OFFER = ('<div class="cell" style="background:linear-gradient(160deg,#2a2f27,#171916 70%)">'
         + plate(150, 44, -52, "#c8f04a40")
         + line(62, "First class", COND + "left:13px;font-weight:600;font-size:25px;line-height:1;color:#f4f1e8")
         + line(90, "free", SERIF + f"left:13px;font-size:34px;line-height:1;color:{LIME}")
         + f'<div style="position:absolute;left:13px;bottom:13px;background:{LIME};color:{INK};border-radius:20px;'
         f'padding:4px 12px 5px;{COND}font-weight:600;font-size:12.5px">Book a slot</div></div>')

QUOTE = ('<div class="cell" style="background:linear-gradient(165deg,#f4efe4,#e6ded0);text-align:center">'
         + plate(112, 8, 22, "#1d1f1c1f")
         + line(17, "\u201cI lifted my first", SERIF + "font-size:13px;color:#3a3d36")
         + line(41, f'40<span style="{COND}font-weight:600;font-size:19px;margin-left:2px">kg.\u201d</span>',
                COND + f"padding-left:9px;font-weight:700;font-size:70px;line-height:1.05;color:{INK}")
         + '<i style="position:absolute;left:54px;bottom:31px;width:22px;height:2px;background:#8aa82a"></i>'
         + line(138, "Neha, member", "font-family:'Segoe UI';font-size:10.5px;color:#6b6d64")
         + '</div>')


def gym(name, bio, link, labels, grid, handle):
    circles = "".join(f'<div class="hl"><div class="ring"><i style="background:{img(n)}"></i></div>{label}</div>'
                      for label, n in zip(labels, ("gym13", "gym06", "gym14", "gym16")))
    return (app_bar(handle)
            + f'<div class="head"><div class="story"><i style="background:{INK};color:{LIME};display:flex;align-items:center;'
            'justify-content:center;font:700 25px Georgia;font-style:normal">IY</i></div>'
            '<div class="st"><b>212</b>posts</div><div class="st"><b>8,431</b>followers</div><div class="st"><b>386</b>following</div></div>'
            f'<div class="bio" style="height:128px"><b>{name}</b><br><span class="cat">Gym/Physical Fitness Center</span><br>{bio}<br>'
            f'<span class="link">{icon(CHAIN, 15)}{link}</span></div>'
            f'<div class="btns"><b style="background:#0095f6;color:#fff">Follow</b><b>Message</b><b>Directions</b></div>'
            f'<div class="hls">{circles}</div>{TABS}<div class="grid">{"".join(grid)}</div>{NAVBAR}')


# clear and useful: people, the offer, proof
gym_best = gym("Iron Yard | Strength gym, Andheri",
               "Beginner strength classes, 8 per batch<br>6 am to 10 pm, Veera Desai Road<br>First class free",
               "ironyard.in/trial", ("Timings", "Coaches", "Prices", "Results"),
               [photo("gym06", "50% 25%"), OFFER, photo("gym16"), photo("gym07"), photo("gym15"), QUOTE], "ironyardfit")

# looks the most premium, says nothing: no area, no timings, no way in
DARK = "grayscale(1) contrast(1.15) brightness(.7)"
gym_mood = gym("IRON YARD", "Built different.<br>Est. 2021", "ironyard.in", ("I", "II", "III", "IV"),
               [photo(n, filt=DARK) for n in ("gym15", "gym14", "gym13", "gym16", "gym18", "gym00")], "ironyard.club")

# designed to the same standard, but it only talks about money
RUST, BONE = "#b8491d", "#f1ebde"


def card(bg, fg, head, foot, size=25, font=COND + "font-weight:700", top=24):
    return (f'<div class="cell" style="background:{bg};color:{fg}">'
            + line(top, head, font + f";left:13px;font-size:{size}px;line-height:1.05")
            + f'<i style="position:absolute;left:13px;bottom:36px;width:20px;height:2px;background:{fg}"></i>'
            + f'<div style="position:absolute;left:13px;right:8px;bottom:13px;font-family:\'Segoe UI\';font-size:10.5px;opacity:.85">{foot}</div></div>')


gym_sale = gym("Iron Yard Gym | Memberships",
               "Our biggest membership offer yet<br>Plans from Rs 999 a month<br>Ends this Sunday",
               "ironyard.in/offer", ("Offers", "Plans", "Combo", "Refer"),
               [card(RUST, BONE, "50% off<br>the annual<br>plan", "Till Sunday"), photo("gym16"),
                card(BONE, INK, "2 months<br>on us", "With the 6 month plan", 28),
                card(INK, BONE, "Founding<br>member<br>price", "40 spots"),
                card(RUST, BONE, "Bring a<br>friend", "You both save 20%", 28), photo("gym07")], "ironyard.offers")

# a motivation page that happens to be a gym
SAGE, ITAL = "#46543f", SERIF + "font-weight:400"
gym_quotes = gym("Iron Yard | Mindset. Discipline.",
                 "Your only limit is you<br>Daily motivation for lifters<br>Tag a friend who needs this",
                 "linktr.ee/ironyard", ("Mindset", "Quotes", "Vibes", "Grind"),
                 [card(INK, BONE, "No pain,<br>no gain.", "Iron Yard", 23, ITAL), photo("gym14"),
                  card(BONE, INK, "Stronger<br>than your<br>excuses.", "Iron Yard", 22, ITAL),
                  card(SAGE, BONE, "Monday<br>is a<br>mindset.", "Iron Yard", 23, ITAL),
                  card(BONE, INK, "Sweat<br>now, shine<br>later.", "Iron Yard", 22, ITAL),
                  photo("gym06", "50% 25%")], "ironyard_daily")

# T6: pet grooming, drawn like the real app. It looks fine at first glance; the
# problems are the ones a content person should catch (see the T6 rubric).
BATH = img("dog01", "18% 100%", "auto 118%")
critique = (
    app_bar('pawsometales') +
    f'<div class="head"><div class="story"><i style="background:{img("dog08", "45% 30%")}"></i></div>'
    '<div class="st"><b>486</b>posts</div><div class="st"><b>6,214</b>followers</div><div class="st"><b>1,907</b>following</div></div>'
    '<div class="bio"><b>Pawsome Tales</b><br><span class="cat">Pet Service</span><br>Where every tail has a story<br>'
    'Pampering your furry babies with love<br>Pet parents since 2019 | DM for slots<br>'
    f'<span class="link">{icon(CHAIN, 15)}linktr.ee/pawsometales</span></div>'
    f'<div class="by"><span class="faces"><i style="background:{img("dog07")}"></i><i style="background:{img("dog12")}"></i></span>'
    '<span>Followed by <b>bruno.the.indie</b>, <b>mumbaipaws</b><br>and <b>14 others</b></span></div>'
    f'<div class="btns"><b>Following</b><b>Message</b><b>Email</b><b class="add">{icon(PERSON, 18)}</b></div>'
    '<div class="hls">' + "".join(
        f'<div class="hl"><div class="ring"><i style="background:{bg}"></i></div>{label}</div>' for label, bg in
        (("Cuties", img("dog11")), ("Love", img("dog16")), ("BTS", BATH), ("Festive", img("dog09")), ("Misc", img("dog12")))) +
    '</div>' +
    TABS +
    '<div class="grid">' + "".join([
        post(img("dog08"), REELI, "1,204"), post(img("dog11"), CAROUSEL), words("Dogs leave<br>paw prints<br>on our hearts", "#f3e9dc", "#5b4636"),
        post(img("dog09")), post(BATH, REELI, "2,870"), post(img("dog07"), CAROUSEL),
        post(img("dog12"), REELI, "986"), words("Happy<br>Friendship<br>Day", "#f6d9d5", "#7a3b45"), post(img("dog16")),
    ]) + '</div>' +
    NAVBAR)

# ── T2: skincare home screens ──
HOME_CSS = """body{width:1000px;height:620px;background:#fbf4ec;color:#2d1d12;overflow:hidden}
nav{display:flex;align-items:center;gap:28px;padding:18px 40px;font-size:18px;height:70px}nav .logo{font:700 28px Georgia;margin-right:auto}
.hero{display:grid;grid-template-columns:54% 46%;height:550px}.copy{padding:110px 36px 0 40px}
h1{font:700 52px/1.12 Georgia;margin-bottom:20px}.copy p{font-size:23px;line-height:1.5;color:#6d5240;margin-bottom:32px}
.btn{display:inline-block;background:#9a4f20;color:#fff;border-radius:10px;padding:17px 34px;font-weight:700;font-size:22px}"""
NAV = '<nav><span class="logo">Dewline</span><span>Shop</span><span>Ingredients</span><span>Cart (0)</span></nav>'
PRICE = "30 ml, Rs 549. Free delivery,<br>30 day returns."

home_best = (NAV + '<div class="hero"><div class="copy"><h1>Vitamin C serum<br>for dull skin.</h1>'
             f'<p>{PRICE}</p><span class="btn">Shop serum</span></div>'
             f'<div style="background:url({url("skin05")}) 50% 20%/cover"></div></div>')

# beautiful campaign page: what is it, what does it cost?
home_mood = (f'<div style="width:1000px;height:620px;position:relative;background:url({url("skin05")}) 50% 22%/cover">'
             '<div style="position:absolute;inset:0;background:#2d1d1255"></div>'
             '<div style="position:absolute;top:30px;width:100%;text-align:center;color:#fff;font:400 26px Georgia;letter-spacing:12px">DEWLINE</div>'
             '<div style="position:absolute;bottom:80px;width:100%;text-align:center;color:#fff;font:italic 400 76px Georgia">Glow, quietly.'
             '<div style="font:400 20px Segoe UI;letter-spacing:5px;margin-top:22px;text-decoration:underline">DISCOVER</div></div></div>')

# as well designed as the good one, but it leads with a sale: what is sold and
# what it costs are never said, and two buttons and a code compete
home_sale = (NAV + '<div style="height:42px;background:#3a2418;color:#f7e9da;text-align:center;font-size:15px;line-height:42px">'
             'Extra 5% off prepaid orders with code GLOW5</div>'
             '<div style="display:grid;grid-template-columns:44% 56%;height:508px">'
             f'<div style="background:url({url("skin05")}) 50% 18%/cover"></div>'
             '<div style="background:#efdccb;padding:78px 40px 0 58px">'
             '<div style="font:italic 400 25px Georgia;color:#9a4f20;margin-bottom:14px">The festive edit</div>'
             '<h1 style="font-size:60px;line-height:1.08">Up to 40% off,<br>this week only.</h1>'
             '<p style="font-size:20px;line-height:1.55;color:#6d5240;margin-bottom:34px">Treat your skin to something special.<br>'
             'Members get early access to every drop.</p>'
             '<span class="btn" style="margin-right:14px">Shop the sale</span>'
             '<span class="btn" style="background:none;color:#9a4f20;box-shadow:inset 0 0 0 2px #9a4f20">Join Glow Club</span>'
             '</div></div>')

WIN_CSS = """.tabrow{display:flex;align-items:flex-end;height:38px;background:#dee1e6;padding:0 10px}
.tab{display:flex;align-items:center;gap:8px;background:#fff;border-radius:9px 9px 0 0;height:31px;padding:0 14px;width:250px;font-size:13px;color:#222}
.tab i{width:13px;height:13px;border-radius:50%;background:#9a4f20}.tab span{margin-right:auto}.win{margin-left:auto;align-self:center;color:#333;font-size:14px;letter-spacing:20px}
.addr{display:flex;align-items:center;gap:16px;height:40px;padding:0 14px;color:#555;font-size:17px;border-bottom:1px solid #ddd;background:#fff}
.pill{flex:1;background:#f1f3f4;border-radius:20px;height:28px;display:flex;align-items:center;gap:8px;padding:0 14px;font-size:13.5px;color:#222}
.page{position:relative;width:1000px;height:620px;overflow:hidden}"""


def browser(page):
    lock = '<svg width="12" height="12" viewBox="0 0 24 24" style="fill:none;stroke:#555;stroke-width:2.4"><rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 018 0v3"/></svg>'
    return ('<div class="tabrow"><div class="tab"><i></i><span>Dewline | Skincare</span>&#215;</div><span class="win">&#8211;&#9633;&#215;</span></div>'
            f'<div class="addr">&#8592; &#8594; &#8635;<div class="pill">{lock}dewline.in</div>&#8942;</div><div class="page">{page}</div>')


# ── T3: travel reel covers (same photo) ──
REEL_CSS = "body{width:405px;height:720px;overflow:hidden}"


def side(d, n):
    return f'<div style="margin-top:18px;text-align:center">{icon(d, 29)}<div style="font-size:12px;font-weight:600;margin-top:3px">{n}</div></div>'


HEART = '<path d="M12 20S3 14.500 3 8.500A4.500 4.500 0 0112 6a4.500 4.500 0 019 2.500C21 14.500 12 20 12 20z"/>'
TALK = '<path d="M21 11.500a8.500 8.500 0 01-12.500 7.500L3 21l2-5.500A8.500 8.500 0 1121 11.500z"/>'
SEND = '<path d="M22 3L2 10l8 3 3 8zM10 13l12-10"/>'
CAMERA = '<path d="M4 8h4l2-3h4l2 3h4v12H4z"/><circle cx="12" cy="13" r="3.500"/>'
REELS_UI = ('<style>.ui svg{stroke:#fff;margin:0 auto}</style><div class="ui" style="position:absolute;inset:0;color:#fff;text-shadow:0 0 5px #000a">'
            f'<div style="position:absolute;top:16px;left:16px;right:16px;display:flex;justify-content:space-between;align-items:center"><b style="font-size:22px">Reels</b><span>{icon(CAMERA, 27)}</span></div>'
            f'<div style="position:absolute;right:10px;bottom:22px">{side(HEART, "12.4K")}{side(TALK, "231")}{side(SEND, "1,087")}{side(DOTS, "")}</div>'
            '<div style="position:absolute;left:16px;bottom:20px;font-size:14px">'
            '<div style="display:flex;align-items:center;gap:9px"><i style="width:32px;height:32px;border-radius:50%;background:#2f6f8f;border:1.5px solid #fff"></i>'
            '<b>weekend.wala</b><b style="border:1px solid #fff;border-radius:7px;padding:2px 10px;font-size:13px">Follow</b></div>'
            '<div style="margin-top:9px">Goa, October trip... more</div><div style="margin-top:6px;font-size:13px">&#9835; weekend.wala &#183; Original audio</div></div></div>')


def reel(inner, shade="linear-gradient(#0000 40%,#000c)"):
    return (f'<div style="width:405px;height:720px;position:relative;background:url({url("goa01")}) 50% 50%/cover">'
            f'<div style="position:absolute;inset:0;background:{shade}"></div>{inner}{REELS_UI}</div>')


def at(top, inner, extra=""):
    return f'<div style="position:absolute;left:22px;right:62px;top:{top}px;color:#fff;{extra}">{inner}</div>'


reel_best = reel(at(392, '<div style="font:800 44px/1.1 Segoe UI">3 days in Goa<br>under<br>Rs 8,000</div>'
                         '<div style="margin-top:14px;font:700 24px Segoe UI;color:#ffd36b">Every bill shown</div>'))
reel_mood = reel(at(330, '<div style="font:italic 400 54px Georgia">goa, slowly.</div>'
                         '<div style="font:400 17px Georgia;letter-spacing:6px;margin-top:14px">A SHORT FILM</div>', "text-align:center"),
                 "linear-gradient(#0000,#0003)")
# well set, but the cover never says what the video gives you
reel_bait = reel(at(372, '<div style="font:italic 400 39px/1.15 Georgia;white-space:nowrap">Nobody tells you<br>this about Goa.</div>'
                         '<div style="display:inline-block;margin-top:20px;border:1.5px solid #fff;border-radius:30px;font:600 17px Segoe UI;padding:8px 20px">Watch till the end</div>'))
# well set too, but it is a whole page to read, not a cover
ITEMS = ("Flights and trains", "Hostel or hotel", "Scooty rent", "Beach shacks", "Night markets", "The full total")
reel_crowded = reel(at(76, '<div style="background:#f7f1e6f2;color:#1d2b2f;border-radius:18px;padding:26px 24px 12px">'
                           '<div style="font:700 31px/1.15 Georgia;margin-bottom:12px">The complete Goa budget guide</div>'
                           + "".join(f'<div style="display:flex;gap:14px;border-top:1px solid #1d2b2f26;padding:12px 0;font:400 18px Segoe UI">'
                                     f'<b style="color:#b8491d;width:12px">{i}</b>{t}</div>' for i, t in enumerate(ITEMS, 1))
                           + '</div>'), "#0003")

# ── T4: headphone Diwali posts ──
POSTER_CSS = "body{width:720px;height:720px;overflow:hidden}"
LAMPS = "".join(f'<i style="position:absolute;bottom:22px;left:{x}px;width:46px;height:20px;border-radius:0 0 60px 60px;background:#d98a2b"></i>'
                f'<i style="position:absolute;bottom:40px;left:{x + 16}px;width:14px;height:26px;border-radius:50% 50% 50% 50%/65% 65% 35% 35%;background:#ffd36b;box-shadow:0 0 26px 8px #ffb34788"></i>'
                for x in (60, 200, 340, 480, 614))
MARK = '<div style="position:absolute;top:34px;width:100%;text-align:center;font:600 28px Georgia;letter-spacing:7px;color:#ffd79a">TONEBOX</div>'

poster_best = (f'<div style="width:720px;height:720px;position:relative;background:url({url("audio03")}) 50% 55%/cover">'
               '<div style="position:absolute;inset:0;background:linear-gradient(#1b0b1ee6,#1b0b1e00 30%,#1b0b1e33 45%,#1b0b1ef5 78%)"></div>' + MARK
               + '<div style="position:absolute;left:0;right:0;bottom:92px;text-align:center;color:#fff4e2">'
               '<div style="font:700 66px/1.1 Georgia">Gift them quiet.</div>'
               '<div style="font:400 30px Georgia;margin-top:14px">Noise cancelling headphones, Rs 1,999</div>'
               '<div style="display:inline-block;margin-top:24px;background:#ffd79a;color:#2a0f24;font:700 27px Segoe UI;padding:13px 34px;border-radius:40px">Order by 25 October</div>'
               f'</div>{LAMPS}</div>')
# a pretty greeting card: no product, price or next step
poster_greeting = ('<div style="width:720px;height:720px;position:relative;background:radial-gradient(circle at 50% 42%,#6b2350,#1b0b1e 72%);text-align:center;color:#ffd79a">'
                   + MARK + '<div style="position:absolute;top:230px;width:100%;font:italic 400 100px/1.15 Georgia">Happy<br>Diwali</div>'
                   '<div style="position:absolute;top:510px;width:100%;font:400 28px Georgia;color:#fff4e2">May your home be full of light.</div>' + LAMPS + '</div>')
# as handsome as the good one, but three offers and a code compete
OFFERS = (("60%", "off, up to"), ("2 + 1", "buy two, get one"), ("Free", "gift box inside"))
poster_sale = ('<div style="width:720px;height:720px;position:relative;background:#0f3a35;text-align:center;color:#f6ecd8">'
               '<div style="position:absolute;top:30px;width:100%;font:600 24px Georgia;letter-spacing:7px;color:#e8b968">TONEBOX</div>'
               '<div style="position:absolute;top:76px;width:100%;font:italic 400 62px Georgia">The Diwali offers</div>'
               f'<div style="position:absolute;left:170px;top:172px;width:380px;height:318px;border-radius:190px 190px 0 0;border:1.5px solid #e8b968;'
               f'box-shadow:0 0 0 10px #0f3a35,0 0 0 11px #e8b96866;background:url({url("audio03")}) 50% 55%/cover"></div>'
               '<div style="position:absolute;left:40px;right:40px;top:524px;display:grid;grid-template-columns:1fr 1fr 1fr">'
               + "".join(f'<div style="border-left:{0 if i == 0 else 1}px solid #e8b96866"><div style="font:700 46px Georgia;color:#e8b968">{big}</div>'
                         f'<div style="font:400 20px Segoe UI;margin-top:4px">{small}</div></div>' for i, (big, small) in enumerate(OFFERS))
               + '</div><div style="position:absolute;bottom:34px;width:100%;font:400 20px Segoe UI;opacity:.85">'
               'Use DIWALI10 at checkout for cashback. Terms apply.</div></div>')


def feed(creative):
    return ('<div style="display:flex;align-items:center;gap:10px;height:56px;padding:0 12px"><i style="width:34px;height:34px;border-radius:50%;'
            'background:#1b0b1e;color:#ffd79a;display:flex;align-items:center;justify-content:center;font:600 15px Georgia;font-style:normal">T</i>'
            f'<b style="margin-right:auto">tonebox.audio</b>{icon(DOTS)}</div>'
            '<div style="width:390px;height:390px;overflow:hidden"><div style="width:720px;height:720px;transform:scale(.5416667);transform-origin:0 0">'
            f'{creative}</div></div>'
            f'<div style="display:flex;gap:15px;padding:11px 12px 7px">{icon(HEART, 26)}{icon(TALK, 26)}{icon(SEND, 26)}'
            '<span style="margin-left:auto"><svg width="26" height="26" viewBox="0 0 24 24"><path d="M6 3h12v18l-6-5-6 5z"/></svg></span></div>'
            '<div style="padding:0 12px;line-height:1.45"><b>1,248 likes</b><br><b>tonebox.audio</b> Diwali is almost here.<br>'
            '<span style="color:#737373">View all 36 comments</span></div>')


# ── T5: "premium, quiet, gift-worthy" candle grids ──
GRID_CSS = """body{width:600px;color:#111}.top{display:flex;gap:14px;align-items:center;padding:14px 16px;font-size:19px}
.av{width:60px;height:60px;border-radius:50%;background:#2f2a25;color:#efe7da;display:flex;align-items:center;justify-content:center;font:400 24px Georgia}
.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:3px}.cell{position:relative;aspect-ratio:1;overflow:hidden}"""
CALM = "saturate(.6) sepia(.18) brightness(.97)"
SPACED = "font-weight:400;letter-spacing:2px"


def small_tile(msg, bg, fg, size, *args, **kwargs):
    return tile(msg, bg, fg, round(size * .68), *args, **kwargs)
SOFT = "font-weight:400;font-style:italic"


def brand(grid):
    return app_bar("noor.candles") + TABS + f'<div class="grid">{"".join(grid)}</div>' + NAVBAR


def calm(name):
    return photo(name, filt=CALM)


def loud(name):
    return photo(name, filt="saturate(1.3) contrast(1.04)")



T_NAME = small_tile("WINTER<br>FIG", "#ece5d8", "#4a4036", 26, extra=SPACED)
T_HAND = small_tile("poured<br>by hand", "#2f2a25", "#d9cdb8", 28, extra=SOFT)
T_MARK = small_tile("NOOR", "#ece5d8", "#4a4036", 32, extra="font-weight:400;letter-spacing:5px")

grid_best = brand([calm("candle06"), T_NAME, calm("candle09"), calm("candle07"), calm("candle08"), T_HAND,
                   T_MARK, calm("candle14"), calm("candle05")])
# both of these are tidy; one is selling and one is playful, neither is quiet
WINE, CREAM = "#5c1d2c", "#f4e8d4"
SERIF_TILE = "font-weight:400"
grid_sale = brand([small_tile("The festive<br>sale", WINE, CREAM, 31, extra=SOFT), loud("candle14"),
                   small_tile("Gift sets<br>from Rs 499", CREAM, WINE, 28, extra=SERIF_TILE), loud("candle07"),
                   small_tile("30% off<br>this week", WINE, CREAM, 31, extra=SERIF_TILE), loud("candle10"),
                   small_tile("Order by<br>20 October", CREAM, WINE, 28, extra=SOFT), loud("candle05"),
                   small_tile("Buy two,<br>third is ours", WINE, CREAM, 28, extra=SERIF_TILE)])
CORAL, BUTTER, TEAL, ROUND = "#ee7a5f", "#f7c95c", "#3d9990", "font-weight:800;letter-spacing:-.5px"
grid_bright = brand([loud("candle11"), small_tile("new<br>drop!", CORAL, "#fff8ec", 36, "Segoe UI", ROUND), loud("candle10"),
                     small_tile("pick your<br>mood", TEAL, "#fff8ec", 29, "Segoe UI", ROUND), loud("candle07"), loud("candle05"),
                     loud("candle14"), small_tile("which one<br>are you?", BUTTER, "#2f2a25", 29, "Segoe UI", ROUND), loud("candle06")])

grid_wordy = brand([calm("candle06"), T_NAME, small_tile("Light a candle,<br>slow down,<br>breathe.", "#d8cfc0", "#4a4036", 23, extra=SOFT),
                    small_tile("The art of<br>quiet gifting", "#2f2a25", "#d9cdb8", 25, extra=SOFT), calm("candle09"), T_HAND,
                    T_MARK, small_tile("\u201cSmells like<br>a memory.\u201d", "#ece5d8", "#4a4036", 24, extra=SOFT),
                    small_tile("Gifting is a<br>love language.", "#d8cfc0", "#4a4036", 23, extra=SOFT)])

# ── T7: a home dog wash on a roadside hoarding, seen for three seconds ──
BOARD_CSS = "body{width:1140px;height:680px;overflow:hidden}"


def hoarding(creative):
    """Print a 1000x500 creative on the billboard of a real roadside photo (board01)."""
    return (f'<div style="width:1140px;height:680px;position:relative;overflow:hidden;'
            f'background:url({url("board01")}) -400px -270px/2048px 1304px no-repeat">'
            '<div style="position:absolute;left:169px;top:73px;width:1000px;height:500px;overflow:hidden;'
            f'transform:scale(.797,.798);transform-origin:0 0">{creative}'
            '<div style="position:absolute;inset:0;background:linear-gradient(105deg,#fff1,#0000 45%,#0002);'
            'box-shadow:inset 0 0 24px #0003"></div></div></div>')


def box(style, msg=""):
    return f'<div style="position:absolute;{style}">{msg}</div>'


def pic(style, name, pos="50% 50%", size="cover"):
    return box(f"{style};background:{img(name, pos, size)}")


def cutout(style, name, pos="50% 100%", size="cover"):
    """A studio dog photo dropped onto a flat colour: its pale backdrop melts into it."""
    return pic(f"{style};mix-blend-mode:multiply;filter:brightness(1.17) contrast(1.06);"
               "-webkit-mask-image:radial-gradient(ellipse 62% 78% at 50% 62%,#000 62%,#0000 82%)", name, pos, size)


def sudsy(style):
    return box(f"{style};font:900 54px/1 'Segoe UI';letter-spacing:-2px",
               'sudsy<span style="display:inline-block;width:19px;height:19px;border-radius:50%;margin-left:5px;'
               'border:5px solid currentColor"></span>')


# one idea, the service and the area, readable from a moving auto
board_best = (box("inset:0;background:#ffd21f")
              + cutout("right:-100px;bottom:0;width:560px;height:500px", "dog09")
              + box("left:52px;top:46px;font:900 112px/1 'Segoe UI';color:#14110a;letter-spacing:-5px",
                    "Dog bath.<br>At your<br>door.")
              + sudsy("left:56px;bottom:38px;color:#14110a")
              + box("left:310px;bottom:46px;font:700 34px 'Segoe UI';color:#14110a", "Andheri to Bandra"))
# a lovely brand film still that never says what is sold
board_mood = (pic("inset:0", "dog11", "50% 38%")
              + box("inset:0;background:linear-gradient(90deg,#14231ccc,#14231c33 48%,#14231c00 65%)")
              + box("left:56px;top:128px;font:italic 400 82px/1.14 Georgia;color:#fbf4e4", "Every tail<br>has a story.")
              + sudsy("left:58px;bottom:40px;color:#fbf4e4"))
# bright and polished, but five prices, an offer and a phone number cannot be read at speed
SERVICES = (("699", "Bath and<br>blow dry"), ("1,199", "Haircut and<br>styling"), ("299", "Nail and<br>ear care"),
            ("899", "Tick and<br>flea wash"), ("1,799", "Full spa<br>day"))
board_menu = (box("inset:0;background:#0d5c4f")
              + box("left:44px;top:34px;font:900 52px/1.2 'Segoe UI';color:#fff;letter-spacing:-2px", "Five ways to a happier dog.")
              + sudsy("right:44px;top:42px;color:#ffd9b0")
              + "".join(box(f"left:{44 + i * 186}px;top:140px;width:168px;height:236px;border-radius:84px 84px 16px 16px;"
                            "background:#fff6e8;text-align:center;color:#0d5c4f",
                            f'<div style="margin-top:62px;font:700 19px Segoe UI">Rs</div>'
                            f'<div style="font:900 46px/1.1 Segoe UI;letter-spacing:-1px">{price}</div>'
                            f'<div style="margin-top:16px;font:600 21px/1.25 Segoe UI">{what}</div>')
                        for i, (price, what) in enumerate(SERVICES))
              + box("left:0;right:0;bottom:0;height:98px;background:#ff8a4c;color:#14110a;text-align:center;"
                    "font:700 24px/1.4 'Segoe UI';padding-top:14px",
                    "10% off your first visit. Call 98200 00000 or book on sudsy.in<br>"
                    "9 am to 7 pm, all days. Andheri, Juhu, Santacruz, Khar and Bandra."))
# a big clever pun that hides the service
board_pun = (box("inset:0;background:#3a4ee0")
             + box("right:-90px;top:-150px;width:640px;height:640px;border-radius:50%;background:#ffd9c2")
             + cutout("right:0;bottom:0;width:520px;height:480px", "dog08")
             + box("left:56px;top:116px;font:italic 900 108px/1 Georgia;color:#fff;letter-spacing:-3px", "Un-fur-<br>gettable.")
             + sudsy("left:60px;bottom:40px;color:#fff"))


# ── T8: four replies to the same complaint ──
SHEET_CSS = "body{width:390px;height:430px;overflow:hidden;color:#000}"


def face(letter, bg, size=34):
    return (f'<i style="flex:0 0 {size}px;height:{size}px;border-radius:50%;background:{bg};color:#fff;display:flex;'
            f'align-items:center;justify-content:center;font:600 {size // 2}px Segoe UI;font-style:normal">{letter}</i>')


def comment(letter, bg, who, msg, indent=0, meta="Reply"):
    return (f'<div style="display:flex;gap:11px;padding:12px 16px 0 {16 + indent}px">{face(letter, bg)}'
            f'<div style="flex:1;font-size:17.5px;line-height:1.4"><b style="font-size:14px">{who}</b>'
            f'<br>{msg}<div style="color:#737373;font-size:12px;font-weight:600;margin-top:6px">{meta}</div></div></div>')


def complaint(reply):
    return ('<div style="text-align:center;font-weight:700;font-size:16px;padding:14px 0 11px;border-bottom:1px solid #efefef">Comments</div>'
            + comment("P", "#7a5ea8", "priya.mehta", "Ordered the Winter Fig set for my mum&#8217;s birthday. "
                      "It arrived cracked. Really disappointed.", meta="2h &#183; 14 likes &#183; Reply")
            + comment("N", "#2f2a25", "noor.candles", reply, indent=45, meta="Now &#183; Reply"))


reply_best = complaint("@priya.mehta I&#8217;m so sorry, and for her birthday too. A new set leaves today, no need to send "
                       "anything back. DM me your order number and I&#8217;ll share tracking by 6 pm.")
reply_formal = complaint("@priya.mehta We regret the inconvenience caused. Kindly email your complaint to our support team "
                         "with your order details. We will revert within 5 to 7 working days.")
reply_policy = complaint("@priya.mehta That&#8217;s unusual, every set is checked before it ships. Transit damage has to be "
                         "reported within 48 hours with an unboxing video. Please DM us.")
reply_cute = complaint("@priya.mehta Oh no, even candles have bad days! Sending you and your mum lots of warmth. "
                       "Slide into our DMs, lovely, and we&#8217;ll make it glow again.")

# ── T9: the follow-up after a free trial class, as the lead receives it ──
CHAT_CSS = "body{width:390px;height:585px;overflow:hidden;background:#efe7dd;color:#111b21}"


def chat(msg):
    return ('<div style="display:flex;align-items:center;gap:11px;height:60px;padding:0 12px;background:#fff">'
            f'{icon(BACK)}<i style="width:40px;height:40px;border-radius:50%;background:{INK};color:{LIME};display:flex;'
            'align-items:center;justify-content:center;font:700 16px Georgia">IY</i>'
            '<div style="line-height:1.25"><b style="font-size:16px">Iron Yard</b><br>'
            '<span style="font-size:12px;color:#667781">Business account</span></div></div>'
            '<div style="width:fit-content;margin:14px auto;background:#fff;border-radius:8px;padding:5px 11px;'
            'font-size:12px;color:#54656f">Today</div>'
            '<div style="margin:0 46px 0 12px;background:#fff;border-radius:0 12px 12px 12px;padding:11px 13px 7px;'
            f'font-size:17.5px;line-height:1.38;box-shadow:0 1px 1px #0002">{msg}'
            '<div style="text-align:right;font-size:11px;color:#667781;margin-top:3px">11:04</div></div>')


chat_best = chat("Hi Rohit, Neha from Iron Yard. You did our 7 am beginner class on Tuesday.<br><br>"
                 "That batch has 2 spots from Monday. Should I hold one for you till Friday?")
chat_offer = chat("<b>The year end offer is here</b><br><br>Flat 40% off every annual plan, two months extra and a free "
                  "shaker.<br><br>Only till Sunday. Reply YES to claim yours.")
chat_push = chat("Hi Rohit, we noticed you haven&#8217;t joined yet.<br><br>Your goals won&#8217;t wait, and every week "
                 "you put it off makes it harder. Don&#8217;t let another month slip by.<br><br>Ready to commit?")
chat_dump = chat("Hello! Thank you for your interest in Iron Yard.<br><br><b>Timings</b><br>6 am to 10 pm, all days<br><br>"
                 "<b>Plans</b><br>Monthly: Rs 1,499<br>Quarterly: Rs 3,999<br>Half yearly: Rs 6,999<br>Annual: Rs 11,999<br><br>"
                 "<b>Includes</b><br>Strength floor, cardio, lockers, one diet consult<br><br>Let us know if you have any queries.")

# ── T10: first slide of a carousel about using too little sunscreen ──
SLIDE_CSS = "body{width:600px;height:600px;overflow:hidden}"


def slide(bg, fg, inner):
    return (f'<div style="width:600px;height:600px;position:relative;overflow:hidden;background:{bg};color:{fg}">{inner}'
            + box("left:44px;top:34px;font:700 24px Georgia", "Dewline")
            + box("right:40px;top:36px;font:600 16px Segoe UI;color:#fff;background:#0006;border-radius:20px;padding:3px 12px 4px", "1/6") + '</div>')


def swipe(msg, bg, fg):
    return box(f"left:44px;bottom:42px;background:{bg};color:{fg};border-radius:40px;padding:13px 26px 15px;font:700 22px Segoe UI",
               msg + " &#8594;")


# photo-led: the reader is called out, with a reason to swipe
slide_best = slide("#c19a6b", "#2b1608",
                   pic("inset:0;transform:scaleX(-1)", "skin05", "-300px 0", "auto 100%")
                   + box("left:44px;top:150px;font:700 51px/1.18 Georgia", "You&#8217;re<br>using half<br>the sunscreen<br>you need.")
                   + swipe("How much is enough", "#2b1608", "#fbeedd"))
# handsome magazine cover, but a syllabus gives no reason to swipe now
slide_course = slide("#2a1a10", "#fdf4e6",
                     pic("inset:0", "skin05", "-250px -170px", "1500px auto")
                     + box("inset:0;background:linear-gradient(#1c100a99,#1c100a00 22%,#1c100a00 45%,#1c100af0 82%)")
                     + box("left:44px;top:330px;font:italic 400 27px Georgia;color:#f5cf9d", "The SPF handbook")
                     + box("left:44px;right:44px;top:370px;font:700 45px/1.15 Georgia", "Everything you need to know about sunscreen")
                     + box("left:44px;bottom:36px;font:600 21px Segoe UI", "A complete guide &#8594;"))
# glossy product shot: it announces the brand's news, not anything for the reader
slide_launch = slide("radial-gradient(circle at 72% 40%,#4f7d73,#1f3a35 70%)", "#f6efe2",
                     box("left:318px;top:500px;width:240px;height:34px;border-radius:50%;background:#0008;filter:blur(14px)")
                     + box("left:352px;top:112px;width:172px;height:358px;border-radius:22px 22px 38px 38px;"
                           "background:linear-gradient(100deg,#d9b98a,#fff3dc 30%,#f3dcb4 62%,#b98f5c);box-shadow:0 24px 40px #0006")
                     + box("left:384px;top:468px;width:108px;height:48px;border-radius:6px 6px 14px 14px;"
                           "background:linear-gradient(100deg,#6b4423,#c99763 35%,#8a5b33 80%)")
                     + box("left:352px;width:172px;top:200px;text-align:center;color:#5a3a1c",
                           '<div style="font:700 27px Georgia">Dewline</div>'
                           '<div style="font:900 62px/1.15 Segoe UI;margin-top:22px">50</div>'
                           '<div style="font:700 15px Segoe UI">SPF, PA++++</div>'
                           '<div style="font:400 15px/1.4 Segoe UI;margin-top:34px">Daily sunscreen<br>50 g</div>')
                     + box("left:44px;top:188px;font:700 56px/1.14 Georgia", "Meet our<br>new<br>SPF 50.")
                     + box("left:44px;top:414px;font:400 22px/1.5 Segoe UI;opacity:.85", "Now live on<br>dewline.in")
                     + swipe("See the range", "#f6efe2", "#1f3a35"))
# a beautiful summer picture that says nothing about sunscreen
slide_mood = slide("#c9803f", "#fff7e8",
                   pic("inset:0", "goa01", "50% 42%")
                   + box("inset:0;background:linear-gradient(#3d1d0b99,#3d1d0b00 30%,#3d1d0b00 55%,#1d0d05cc)")
                   + box("left:44px;bottom:100px;font:italic 400 104px Georgia", "Sun days.")
                   + box("left:50px;bottom:56px;font:400 24px Segoe UI", "A little note on summer skin"))

# One dict per question: file name -> html. Names are random: they must not hint at the answer.
QUESTIONS = [
    {"q7m2": gym_best, "k4x9": gym_mood, "w3e8": gym_sale, "r6u1": gym_quotes},
    {"b5t6": browser(home_best), "h8d3": browser(home_mood), "p2v7": browser(home_sale)},
    {"n2w8": reel_best, "f9r4": reel_mood, "a8k3": reel_bait, "d5n9": reel_crowded},
    {"z6j5": feed(poster_best), "c3p7": feed(poster_greeting), "g1s4": feed(poster_sale)},
    {"m8v2": grid_best, "t4g9": grid_sale, "e7b2": grid_bright, "j9q6": grid_wordy},
    {"y7s3": critique},
    {"v6c2": hoarding(board_best), "s9w4": hoarding(board_mood), "x1d8": hoarding(board_menu), "l3k5": hoarding(board_pun)},
    {"e4n7": reply_best, "u8f2": reply_formal, "k6r9": reply_policy, "p5a3": reply_cute},
    {"r2y8": chat_best, "n7b4": chat_offer, "d9m1": chat_push, "w5t6": chat_dump},
    {"g8h2": slide_best, "j4v7": slide_course, "c6z9": slide_launch, "m1q5": slide_mood},
]
# (css, width, height) per question
SIZES = [(IG_CSS + "body{height:841px}", 390, 841), (HOME_CSS + WIN_CSS + "body{height:698px}", 1000, 698),
         (IG_CSS + "body{height:720px;width:405px}", 405, 720), (IG_CSS + "body{height:566px}", 390, 566),
         (IG_CSS + "body{height:632px}", 390, 632), (IG_CSS, 390, 844),
         (BOARD_CSS, 1140, 680), (SHEET_CSS, 390, 430), (CHAT_CSS, 390, 585), (SLIDE_CSS, 600, 600)]


def main():
    OUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        for pages, (css, w, h) in zip(QUESTIONS, SIZES):
            for name, html in pages.items():
                page = tmp / f"{name}.html"
                page.write_text(f'<!doctype html><meta charset="utf-8"><style>{BASE_CSS}{css}</style>{html}', encoding="utf-8")
                png = tmp / f"{name}.png"
                # headless Chrome has a minimum window size, so shoot larger and crop
                subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--allow-file-access-from-files",
                                f"--window-size={max(w, 600)},{h + 200}", "--virtual-time-budget=6000",
                                f"--screenshot={png}", page.as_uri()], check=True, capture_output=True)
                Image.open(png).convert("RGB").crop((0, 0, w, h)).save(OUT / f"{name}.jpg", quality=88)
                print(name, w, h)

    # one sheet with every question as a row, for review only (not served)
    sheet_dir = ROOT / "docs" / "test-samples"
    sheet_dir.mkdir(parents=True, exist_ok=True)
    rows = [[Image.open(OUT / f"{n}.jpg") for n in pages] for pages in QUESTIONS]
    rows = [[im.resize((round(im.width * 460 / im.height), 460)) for im in r] for r in rows]
    width = max(sum(im.width for im in r) + 20 * (len(r) + 1) for r in rows)
    sheet = Image.new("RGB", (width, 480 * len(rows) + 20), (214, 210, 202))
    for y, r in enumerate(rows):
        x = 20
        for im in r:
            sheet.paste(im, (x, 20 + y * 480))
            x += im.width + 20
    sheet.save(sheet_dir / "all-pairs-medium.jpg", quality=88)


if __name__ == "__main__":
    main()
