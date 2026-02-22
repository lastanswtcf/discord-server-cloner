import requests
import time
import sys
import io
import base64

token = "discord token"
headers = {
    "Authorization": token,
    "Content-Type": "application/json",
    "User-Agent": "Mozilla/5.0"
}

base_url = "https://discord.com/api/v10"

def col(text, code):
    codes = {
        "red":     "\x1b[31m",
        "green":   "\x1b[32m",
        "yellow":  "\x1b[33m",
        "cyan":    "\x1b[36m",
        "magenta": "\x1b[35m",
        "gray":    "\x1b[90m",
        "white":   "\x1b[97m",
        "reset":   "\x1b[0m"
    }
    return f"{codes.get(code, '')}{text}{codes['reset']}"

def ok(msg):   print(col(f"  ok  ", "green") + f"  {msg}")
def fail(msg): print(col(f" fail ", "red") + f"  {msg}")
def warn(msg): print(col(f" warn ", "yellow") + f"  {msg}")
def info(msg): print(col(f" .... ", "gray") + f"  {msg}")
def step(msg): print(col(f"\n > {msg}", "cyan"))
def pause(ms=300):
    time.sleep(ms / 1000)

def getreq(path):
    r = requests.get(base_url + path, headers=headers)
    if r.status_code == 429:
        retry = r.json().get("retry_after", 2)
        warn(f"being rate limited, cooling down for {round(float(retry), 1)}s...")
        time.sleep(float(retry) + 0.5)
        return getreq(path)
    if not r.ok:
        return None
    return r.json()

def postreq(path, data):
    r = requests.post(base_url + path, json=data, headers=headers)
    if r.status_code == 429:
        retry = r.json().get("retry_after", 2)
        warn(f"being rate limited, cooling down for {round(float(retry), 1)}s...")
        time.sleep(float(retry) + 0.5)
        return postreq(path, data)
    return r.json() if r.ok else None

def patchreq(path, data):
    r = requests.patch(base_url + path, json=data, headers=headers)
    if r.status_code == 429:
        retry = r.json().get("retry_after", 2)
        warn(f"being rate limited, cooling down for {round(float(retry), 1)}s...")
        time.sleep(float(retry) + 0.5)
        return patchreq(path, data)
    return r

def deletereq(path):
    r = requests.delete(base_url + path, headers=headers)
    if r.status_code == 429:
        retry = r.json().get("retry_after", 2)
        warn(f"being rate limited, cooling down for {round(float(retry), 1)}s...")
        time.sleep(float(retry) + 0.5)
        return deletereq(path)
    return r

def dlimage(url):
    try:
        r = requests.get(url, timeout=12)
        if r.ok:
            mime = r.headers.get("content-type", "image/png").split(";")[0]
            b64 = base64.b64encode(r.content).decode()
            return f"data:{mime};base64,{b64}"
    except Exception as e:
        warn(f"couldn't grab image — {e}")
    return None

def getchannels(gid):  return getreq(f"/guilds/{gid}/channels") or []
def getroles(gid):     return getreq(f"/guilds/{gid}/roles") or []
def getemojis(gid):    return getreq(f"/guilds/{gid}/emojis") or []
def getstickers(gid):  return getreq(f"/guilds/{gid}/stickers") or []
def getguild(gid):
    g = getreq(f"/guilds/{gid}?with_counts=true")
    if not g or "id" not in g:
        return None
    return g

def clearserv(gid):
    step("wiping target server clean...")
    channels = getchannels(gid)
    if channels:
        info(f"found {len(channels)} channels to delete")
        for ch in channels:
            r = deletereq(f"/channels/{ch['id']}")
            if r.ok:
                ok(f"deleted #{ch.get('name','?')}")
            else:
                warn(f"couldn't delete #{ch.get('name','?')}, skipping")
            pause(200)

    roles = [r for r in getroles(gid) if r["name"] != "@everyone" and not r.get("managed")]
    if roles:
        info(f"found {len(roles)} roles to delete")
        for role in roles:
            r = deletereq(f"/guilds/{gid}/roles/{role['id']}")
            if r.ok:
                ok(f"deleted role: {role['name']}")
            else:
                warn(f"couldn't delete role: {role['name']}, skipping")
            pause(200)

    emojis = getemojis(gid)
    if emojis:
        info(f"found {len(emojis)} emojis to delete")
        for emoji in emojis:
            r = deletereq(f"/guilds/{gid}/emojis/{emoji['id']}")
            if r.ok:
                ok(f"deleted emoji: {emoji['name']}")
            else:
                warn(f"couldn't delete emoji: {emoji['name']}, skipping")
            pause(400)

    info("target server is now empty")

def cloneroles(src_gid, dst_gid):
    step("copying roles...")
    roles = getroles(src_gid)
    rolemap = {}
    sorted_roles = sorted(
        [r for r in roles if r["name"] != "@everyone"],
        key=lambda x: x["position"]
    )

    info(f"got {len(sorted_roles)} roles to copy")
    for role in sorted_roles:
        payload = {
            "name":        role["name"],
            "permissions": role["permissions"],
            "color":       role["color"],
            "hoist":       role["hoist"],
            "mentionable": role["mentionable"]
        }
        res = postreq(f"/guilds/{dst_gid}/roles", payload)
        if res and "id" in res:
            rolemap[role["id"]] = res["id"]
            ok(f"role created: {role['name']}")
        else:
            warn(f"failed to make role: {role['name']}")
        pause(300)
    info(f"done with roles — {len(rolemap)}/{len(sorted_roles)} worked")
    return rolemap

def clonechans(src_gid, dst_gid, rolemap):
    step("copying categories and channels...")
    channels = getchannels(src_gid)
    catmap = {}
    def mapoverwrites(overwrites):
        result = []
        for ow in overwrites:
            mapped_id = rolemap.get(ow["id"], ow["id"]) if ow["type"] == 0 else ow["id"]
            result.append({
                "id":    mapped_id,
                "type":  ow["type"],
                "allow": ow["allow"],
                "deny":  ow["deny"]
            })
        return result
    cats = sorted([c for c in channels if c["type"] == 4], key=lambda x: x["position"])
    info(f"found {len(cats)} categories")
    for cat in cats:
        payload = {
            "name":                  cat["name"],
            "type":                  4,
            "position":              cat["position"],
            "permission_overwrites": mapoverwrites(cat.get("permission_overwrites", []))
        }
        res = postreq(f"/guilds/{dst_gid}/channels", payload)
        if res and "id" in res:
            catmap[cat["id"]] = res["id"]
            ok(f"category: {cat['name']}")
        else:
            warn(f"couldn't make category: {cat['name']}")
        pause(300)

    type_names = {0: "text", 2: "voice", 5: "announcement", 13: "stage", 15: "forum"}
    chans = sorted([c for c in channels if c["type"] in type_names], key=lambda x: x["position"])
    info(f"found {len(chans)} channels")
    for ch in chans:
        payload = {
            "name":                  ch["name"],
            "type":                  ch["type"],
            "position":              ch["position"],
            "permission_overwrites": mapoverwrites(ch.get("permission_overwrites", []))
        }

        if ch.get("parent_id") and ch["parent_id"] in catmap:
            payload["parent_id"] = catmap[ch["parent_id"]]

        if ch["type"] in (0, 5):
            payload["topic"]               = ch.get("topic") or ""
            payload["nsfw"]                = ch.get("nsfw", False)
            payload["rate_limit_per_user"] = ch.get("rate_limit_per_user", 0)
        elif ch["type"] == 2:
            payload["bitrate"]    = ch.get("bitrate", 64000)
            payload["user_limit"] = ch.get("user_limit", 0)

        res = postreq(f"/guilds/{dst_gid}/channels", payload)
        if res and "id" in res:
            ok(f"{type_names.get(ch['type'], 'channel')}: #{ch['name']}")
        else:
            warn(f"couldn't make channel: {ch['name']}")
        pause(250)


def cloneinfo(src, dst_gid):
    step("updating server name, icon, banner...")
    payload = {"name": src["name"]}
    if src.get("icon"):
        ext = "gif" if src["icon"].startswith("a_") else "png"
        url = f"https://cdn.discordapp.com/icons/{src['id']}/{src['icon']}.{ext}?size=1024"
        img = dlimage(url)
        if img:
            payload["icon"] = img
            ok("grabbed server icon")
        else:
            warn("couldn't get the icon, skipping it")
    if src.get("banner"):
        url = f"https://cdn.discordapp.com/banners/{src['id']}/{src['banner']}.png?size=1024"
        img = dlimage(url)
        if img:
            payload["banner"] = img
            ok("grabbed server banner")
    if src.get("splash"):
        url = f"https://cdn.discordapp.com/splashes/{src['id']}/{src['splash']}.png?size=1024"
        img = dlimage(url)
        if img:
            payload["splash"] = img
            ok("grabbed invite splash")
    if src.get("description"):
        payload["description"] = src["description"]
    if src.get("preferred_locale"):
        payload["preferred_locale"] = src["preferred_locale"]
    r = patchreq(f"/guilds/{dst_gid}", payload)
    if r.ok:
        ok(f"server renamed to: {src['name']}")
    else:
        warn("something went wrong updating server info")


def cloneemojis(src_gid, dst_gid):
    step("copying emojis...")
    emojis = getemojis(src_gid)
    if not emojis:
        info("no emojis found in source server")
        return 0
    info(f"found {len(emojis)} emojis")
    done = 0
    for emoji in emojis:
        ext = "gif" if emoji.get("animated") else "png"
        url = f"https://cdn.discordapp.com/emojis/{emoji['id']}.{ext}"
        img = dlimage(url)
        if not img:
            warn(f"skipped {emoji['name']} — couldn't download it")
            continue
        res = postreq(f"/guilds/{dst_gid}/emojis", {"name": emoji["name"], "image": img})
        if res and "id" in res:
            ok(f"emoji: {emoji['name']}")
            done += 1
        else:
            warn(f"failed to upload emoji: {emoji['name']}")
        pause(2000)

    info(f"emojis done — {done}/{len(emojis)}")
    return done

def clonestickers(src_gid, dst_gid):
    step("copying stickers...")
    stickers = getstickers(src_gid)
    if not stickers:
        info("no stickers found in source server")
        return 0
    info(f"found {len(stickers)} stickers")
    done = 0
    fmt_map = {1: "png", 2: "png", 3: None, 4: "gif"}
    for sticker in stickers:
        fmt = fmt_map.get(sticker.get("format_type", 1))
        if fmt is None:
            warn(f"skipped {sticker['name']} — lottie stickers aren't supported")
            continue
        url = f"https://media.discordapp.net/stickers/{sticker['id']}.{fmt}"
        try:
            r = requests.get(url, timeout=12)
            if not r.ok:
                warn(f"couldn't download sticker: {sticker['name']}")
                continue
            no_ct = {k: v for k, v in headers.items() if k != "Content-Type"}
            files = {
                "file": (f"{sticker['name']}.{fmt}", io.BytesIO(r.content), f"image/{fmt}"),
                "name": (None, sticker["name"]),
                "tags": (None, sticker.get("tags", sticker["name"]))
            }
            if sticker.get("description"):
                files["description"] = (None, sticker["description"])
            res = requests.post(base_url + f"/guilds/{dst_gid}/stickers", files=files, headers=no_ct)
            if res.ok:
                ok(f"sticker: {sticker['name']}")
                done += 1
            else:
                warn(f"failed to upload sticker: {sticker['name']}")
        except Exception as e:
            warn(f"error with sticker {sticker['name']}: {e}")
        pause(2000)

    info(f"stickers done — {done}/{len(stickers)}")
    return done

def cloneserv(src_gid, dst_gid, do_emojis, do_stickers):
    print()
    info("checking both servers...")
    src = getguild(src_gid)
    if not src:
        fail(f"can't find or access source server (id: {src_gid})")
        fail("make sure you're actually in that server and the id is correct")
        sys.exit(1)
    ok(f"source: {src['name']}  ({src.get('approximate_member_count', '?')} members)")
    dst = getguild(dst_gid)
    if not dst:
        fail(f"can't find or access target server (id: {dst_gid})")
        fail("make sure you're in that server and have admin perms")
        sys.exit(1)
    ok(f"target: {dst['name']}")

    print()
    print(col(f"  everything in \"{dst['name']}\" will be deleted and replaced with \"{src['name']}\"", "red"))
    print(col("  this cannot be undone.", "yellow"))
    print()
    confirm = input(col("  type 'yes' to continue or anything else to cancel: ", "yellow")).strip().lower()
    if confirm != "yes":
        print()
        info("alright, cancelled. nothing was touched.")
        sys.exit(0)

    print()
    clearserv(dst_gid)
    rolemap = cloneroles(src_gid, dst_gid)
    clonechans(src_gid, dst_gid, rolemap)
    cloneinfo(src, dst_gid)
    emoji_count = 0
    sticker_count = 0
    if do_emojis:
        emoji_count = cloneemojis(src_gid, dst_gid)
    if do_stickers:
        sticker_count = clonestickers(src_gid, dst_gid)
    dst_channels = getchannels(dst_gid)
    cats  = sum(1 for ch in dst_channels if ch["type"] == 4)
    chans = sum(1 for ch in dst_channels if ch["type"] != 4)

    print()
    print(col("  ─────────────────────────────────", "gray"))
    print(col("  all done.", "green"))
    print(col("  ─────────────────────────────────", "gray"))
    ok(f"roles:      {len(rolemap)}")
    ok(f"categories: {cats}")
    ok(f"channels:   {chans}")
    if do_emojis:   ok(f"emojis:     {emoji_count}")
    if do_stickers: ok(f"stickers:   {sticker_count}")
    print()

def checklogin():
    r = requests.get(base_url + "/users/@me", headers=headers)
    if not r.ok:
        fail("couldn't log in. your token is probably wrong or expired.")
        fail("open the script, fix the token at the top and try again.")
        sys.exit(1)
    u = r.json()
    tag = f"{u.get('username')}#{u.get('discriminator', '0')}"
    ok(f"logged in as {tag}")
    return u

def main():
    print()
    print(col("  discord server cloner", "white"))
    print(col("  made by github.com/lastanswtcf", "gray"))
    print(col("  ─────────────────────────────────", "gray"))
    print()

    if token in ("YOUR_TOKEN_HERE", "", None):
        fail("you forgot to set your token. open the script and fill it in at the top.")
        sys.exit(1)
    checklogin()
    print()
    print(col("  usage:  clone <source_server_id> <target_server_id>", "gray"))
    print(col("  tip:    right-click a server > copy server id  (needs developer mode)", "gray"))
    print(col("  quit:   type exit", "gray"))
    print()
    while True:
        try:
            cmd = input(col("  >> ", "magenta")).strip()
        except (KeyboardInterrupt, EOFError):
            print()
            info("bye.")
            sys.exit(0)
        if not cmd:
            continue
        if cmd.lower() in ("exit", "quit", "q"):
            info("bye.")
            sys.exit(0)
        parts = cmd.split()
        if parts[0].lower() != "clone":
            warn(f"unknown command '{parts[0]}'. use: clone <source_id> <target_id>")
            continue
        if len(parts) < 3:
            warn("missing arguments. usage: clone <source_server_id> <target_server_id>")
            continue
        src_gid = parts[1]
        dst_gid = parts[2]
        if not src_gid.isdigit() or not dst_gid.isdigit():
            fail("those don't look like valid server ids — they should be all numbers.")
            fail("right-click the server icon > copy server id")
            continue
        if src_gid == dst_gid:
            fail("source and target can't be the same server.")
            continue

        print()
        do_emojis   = input(col("  clone emojis too? (y/n): ", "gray")).strip().lower() in ("y", "yes")
        do_stickers = input(col("  clone stickers too? (y/n): ", "gray")).strip().lower() in ("y", "yes")

        cloneserv(src_gid, dst_gid, do_emojis, do_stickers)

if __name__ == "__main__":
    main()
