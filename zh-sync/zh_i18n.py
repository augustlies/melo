#!/usr/bin/env python3
"""Keep Melo's Chinese resources (values-zh-rCN, values-zh-rTW) complete and current.

English (app/src/main/res/values/*strings*.xml) is the source of truth. For each Chinese
locale this tool finds keys that are missing, or whose English text changed since they were
translated (tracked in zh-sync/state.json), asks the translator (Codex CLI) to translate only
those, validates every answer (placeholders, escaping, XML, banned words) and rewrites the
Chinese files so they mirror the English files: same file names, same key order, no keys that
English no longer has.

Commands:
  status            print what needs translating; exit 0
  sync              translate what is needed, write files, update state; exit 0 if every
                    translatable key now has a valid Chinese entry, 3 if some are still missing
  check             validate the Chinese files as they are (no translation); exit 1 on errors
  bootstrap REF     (one-off) mark current Chinese entries as translated from the English
                    text at git REF, so later English edits are detected as stale

No API key is read or printed here: the translator subprocess gets XINGCHI_API_KEY from the
environment of whoever runs this script.
"""
import concurrent.futures as cf
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "app/src/main/res"
EN_DIR = RES / "values"
HERE = ROOT / "zh-sync"
STATE_FILE = HERE / "state.json"
LOCALES = ["zh-rCN", "zh-rTW"]  # zh-rCN first: zh-rTW uses it as a reference
BATCH = int(os.environ.get("ZH_SYNC_BATCH", "60"))
PARALLEL = min(8, int(os.environ.get("ZH_SYNC_PARALLEL", "8")))
HEADER = '<?xml version="1.0" encoding="utf-8"?>\n<resources xmlns:tools="http://schemas.android.com/tools">\n'

BANNED = {
    "zh-rCN": ["图书馆", "洗牌", "收音机", "无线电"],
    "zh-rTW": ["圖書館", "洗牌", "收音機", "無線電", "視頻", "軟件", "默認", "網絡", "賬號", "賬户",
               "登錄", "屏幕", "緩存", "菜單", "歌單", "自定義", "加載", "服務器"],
}
# Characters that only exist in Simplified Chinese; none may appear in zh-rTW.
SIMPLIFIED_ONLY = set("们这为说时对发会来过还没让请从开关设选择单载输网络户录击则长东车门问间见视频软认数据缓储页显")

ELEM = re.compile(
    r'<!--.*?-->|<(string-array|plurals|string)\b([^>]*?)(?:/>|>(.*?)</\1\s*>)', re.S)
NAME = re.compile(r'\bname="([^"]+)"')
PH = re.compile(r'%(?:\d+\$)?[-#+ 0,(]*\d*(?:\.\d+)?[a-zA-Z%]')
ITEM_OTHER = re.compile(r'<item\s+quantity="other"\s*>(.*?)</item>', re.S)


def parse(text):
    """Top-level resource elements: name -> dict(kind, attrs, inner, raw), in file order."""
    out = {}
    for m in ELEM.finditer(text):
        if m.group(1) is None:
            continue
        kind, attrs, inner = m.group(1), m.group(2), m.group(3) or ""
        n = NAME.search(attrs)
        if not n:
            continue
        out[n.group(1)] = {"kind": kind, "attrs": attrs, "inner": inner, "raw": m.group(0)}
    return out


def en_files():
    return sorted(p for p in EN_DIR.glob("*strings*.xml"))


def is_copied_array(e):
    """string-arrays of references or opaque data (font certificates) are copied, not translated."""
    if e["kind"] != "string-array":
        return False
    items = re.findall(r"<item>(.*?)</item>", e["inner"], re.S)
    return bool(items) and all(i.strip().startswith("@") or re.fullmatch(r"[A-Za-z0-9+/=\s]+", i) for i in items)


def english():
    """file -> ordered {name: entry} of English entries that belong in a translation."""
    res = {}
    for f in en_files():
        ents = parse(f.read_text(encoding="utf-8"))
        res[f.name] = {k: v for k, v in ents.items() if 'translatable="false"' not in v["attrs"]}
    return res


def en_text(e):
    if e["kind"] == "plurals":
        m = ITEM_OTHER.search(e["inner"])
        return (m.group(1) if m else e["inner"]).strip()
    return e["inner"].strip()


def digest(e):
    return hashlib.sha1((e["kind"] + "\0" + e["inner"].strip()).encode()).hexdigest()[:16]


def load_locale(loc):
    d = RES / f"values-{loc}"
    ents = {}
    if d.is_dir():
        for f in sorted(d.glob("*.xml")):
            ents.update(parse(f.read_text(encoding="utf-8")))
    return ents


def load_state():
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {loc: {} for loc in LOCALES}


def save_state(st):
    STATE_FILE.write_text(json.dumps(st, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def needs(loc, en, zh, st):
    """Keys of loc that must be (re)translated, in English order."""
    out = []
    for fname, ents in en.items():
        for k, e in ents.items():
            if is_copied_array(e):
                continue
            if k not in zh or st.get(loc, {}).get(k) != digest(e):
                out.append((fname, k))
    return out


# ---------------------------------------------------------------- validation
def placeholders(s):
    return sorted(PH.findall(s))


def fix_escapes(s):
    # Unescaped ASCII quotes break or silently alter Android strings; escape them.
    s = re.sub(r"(?<!\\)'", r"\\'", s)
    s = re.sub(r'(?<!\\)"', r'\\"', s)
    return s


def validate(loc, en_e, zh_e):
    """Return list of problems for one translated element (empty = ok)."""
    errs = []
    if zh_e["kind"] != en_e["kind"]:
        return [f"kind {zh_e['kind']} != {en_e['kind']}"]
    try:
        ET.fromstring('<resources xmlns:tools="http://schemas.android.com/tools" '
                      'xmlns:xliff="urn:oasis:names:tc:xliff:document:1.2">' + zh_e["raw"] + "</resources>")
    except ET.ParseError as ex:
        errs.append(f"xml: {ex}")
    if zh_e["kind"] == "plurals":
        m = ITEM_OTHER.search(zh_e["inner"])
        if not m or not m.group(1).strip():
            errs.append("plurals without other item")
            txt = ""
        else:
            txt = m.group(1)
    elif zh_e["kind"] == "string-array":
        txt = zh_e["inner"]
        if len(re.findall(r"<item", txt)) != len(re.findall(r"<item", en_e["inner"])):
            errs.append("string-array item count")
    else:
        txt = zh_e["inner"]
    src = en_text(en_e) if en_e["kind"] != "string-array" else en_e["inner"]
    if placeholders(txt) != placeholders(src):
        errs.append(f"placeholders {placeholders(txt)} != {placeholders(src)}")
    if src.strip() and not txt.strip():
        errs.append("empty")
    if re.search(r"(?<!\\)'", txt) or re.search(r'(?<!\\)"', txt):
        errs.append("unescaped quote")
    if re.search(r"&(?!amp;|lt;|gt;|quot;|apos;|#)", txt):
        errs.append("bare &")
    if "TODO" in txt or txt.strip() in ("...", "…"):
        errs.append("placeholder text")
    plain = re.sub(r"<[^>]+>", "", txt)
    for w in BANNED[loc]:
        if w in plain:
            errs.append(f"banned word {w}")
    if loc == "zh-rTW":
        bad = sorted(set(plain) & SIMPLIFIED_ONLY)
        if bad:
            errs.append("simplified chars " + "".join(bad))
    return errs


def clean_raw(e):
    """Normalise a translated element: escaped quotes, no translatable attr, 4-space indent."""
    raw = e["raw"].strip()
    if e["kind"] == "string":
        raw = f'<string{e["attrs"]}>{fix_escapes(e["inner"])}</string>'
    elif e["kind"] == "plurals":
        m = ITEM_OTHER.search(e["inner"])
        if m:
            raw = (f'<plurals{e["attrs"]}>\n        <item quantity="other">{fix_escapes(m.group(1).strip())}</item>\n'
                   f'    </plurals>')
    out = parse(raw)
    return next(iter(out.values())) if out else e


# ---------------------------------------------------------------- translator
def codex_home():
    home = Path(os.environ.get("ZH_SYNC_CODEX_HOME", Path.home() / ".cache/melo-zh-sync/codex-home"))
    home.mkdir(parents=True, exist_ok=True)
    shutil.copy(HERE / "codex-config.toml", home / "config.toml")
    return home


def run_codex(prompt, tag, logdir):
    if not os.environ.get("XINGCHI_API_KEY"):
        raise SystemExit("XINGCHI_API_KEY is not set (the wrapper script provides it)")
    env = dict(os.environ, CODEX_HOME=str(codex_home()))
    wd = Path(tempfile.mkdtemp(prefix="zhsync-wd-"))
    out = logdir / f"{tag}.out.txt"
    pf = logdir / f"{tag}.prompt.md"
    # Resuming in the same log dir: an identical prompt that already has an answer is not re-sent.
    if pf.exists() and pf.read_text(encoding="utf-8") == prompt and out.exists() and out.stat().st_size:
        shutil.rmtree(wd, ignore_errors=True)
        return out.read_text(encoding="utf-8")
    pf.write_text(prompt, encoding="utf-8")
    cmd = ["codex", "exec", "--skip-git-repo-check", "-s", "read-only", "-C", str(wd), "-o", str(out), "-"]
    with open(logdir / f"{tag}.err", "w") as err:
        r = subprocess.run(cmd, input=prompt, text=True, env=env, stdout=subprocess.DEVNULL, stderr=err,
                           timeout=int(os.environ.get("ZH_SYNC_TIMEOUT", "900")))
    shutil.rmtree(wd, ignore_errors=True)
    with open(logdir / "calls.log", "a") as f:
        f.write(f"{tag} rc={r.returncode}\n")
    return out.read_text(encoding="utf-8") if out.exists() else ""


def build_prompt(loc, items, en_by_key, ref):
    header = (HERE / f"prompt-{loc}.md").read_text(encoding="utf-8").rstrip()
    lines, cur = [], None
    for fname, k in items:
        if fname != cur:
            lines.append(f"<!-- FILE {fname} -->")
            cur = fname
        lines.append("    " + en_by_key[k]["raw"].strip())
    p = header + "\n\n<INPUT>\n" + "\n".join(lines) + "\n</INPUT>\n"
    if loc == "zh-rTW":
        refs = [ref[k]["raw"].strip() for _, k in items if k in ref]
        if refs:
            p += "\n<ZH_CN_REFERENCE>\n" + "\n".join(refs) + "\n</ZH_CN_REFERENCE>\n"
    return p


def translate(loc, items, en_by_key, ref, logdir):
    """Translate items; returns {key: entry} of validated translations and {key: errors}."""
    good, bad = {}, {}
    todo = list(items)
    for attempt in (1, 2):
        if not todo:
            break
        batches = [todo[i:i + BATCH] for i in range(0, len(todo), BATCH)]
        with cf.ThreadPoolExecutor(min(PARALLEL, len(batches))) as ex:
            futs = {ex.submit(run_codex, build_prompt(loc, b, en_by_key, ref), f"{loc}-a{attempt}-b{i}", logdir): b
                    for i, b in enumerate(batches)}
            for fu in cf.as_completed(futs):
                b = futs[fu]
                try:
                    got = parse(fu.result())
                except Exception as ex2:  # timeout etc.
                    got = {}
                    print(f"  batch failed: {ex2}", file=sys.stderr)
                for _, k in b:
                    if k not in got:
                        bad[k] = ["missing in output"]
                        continue
                    e = clean_raw(got[k])
                    errs = validate(loc, en_by_key[k], e)
                    if errs:
                        bad[k] = errs
                    else:
                        good[k] = e
                        bad.pop(k, None)
        todo = [(f, k) for f, k in todo if k not in good]
    return good, {k: v for k, v in bad.items() if k not in good}


# ---------------------------------------------------------------- writing
def write_locale(loc, en, zh):
    d = RES / f"values-{loc}"
    d.mkdir(exist_ok=True)
    wanted = set()
    for fname, ents in en.items():
        body = []
        for k, e in ents.items():
            if is_copied_array(e):
                body.append("    " + e["raw"].strip())
            elif k in zh:
                body.append("    " + zh[k]["raw"].strip())
        if not body:
            continue
        wanted.add(fname)
        (d / fname).write_text(HEADER + "\n".join(body) + "\n</resources>\n", encoding="utf-8")
    for f in d.glob("*.xml"):
        if f.name not in wanted:
            f.unlink()


def prune_other_locales(flat):
    """Drop keys English no longer has from every other translation (lint: ExtraTranslation).

    Upstream keeps its own languages complete, so in practice this only touches the community
    languages carried over from upstream PR #16, which nobody updates when upstream renames keys."""
    removed = 0
    for d in sorted(RES.glob("values-*")):
        if d.name[len("values-"):] in LOCALES or not d.is_dir():
            continue
        for f in d.glob("*strings*.xml"):
            text = f.read_text(encoding="utf-8")
            new = text
            for k, e in parse(text).items():
                if k not in flat:
                    new = re.sub(r"\n[ \t]*" + re.escape(e["raw"]), "", new, count=1)
                    removed += 1
            if new != text:
                f.write_text(new, encoding="utf-8")
    if removed:
        print(f"removed {removed} obsolete entries from other languages")


def counts(en, zh):
    total = sum(len(v) for v in en.values())
    have = sum(1 for ents in en.values() for k, e in ents.items() if is_copied_array(e) or k in zh)
    return have, total


def cmd_status():
    en, st = english(), load_state()
    flat = {k: e for ents in en.values() for k, e in ents.items()}
    for loc in LOCALES:
        zh = load_locale(loc)
        n = needs(loc, en, zh, st)
        extra = [k for k in zh if k not in flat]
        miss = sum(1 for _, k in n if k not in zh)
        have, total = counts(en, {k: v for k, v in zh.items() if k in flat})
        print(f"{loc}: {have}/{total} present; to translate {len(n)} (missing {miss}, stale {len(n) - miss}); obsolete {len(extra)}")
    return 0


def cmd_sync():
    en, st = english(), load_state()
    flat = {k: e for ents in en.values() for k, e in ents.items()}
    logdir = Path(os.environ.get("ZH_SYNC_LOGDIR", tempfile.mkdtemp(prefix="zhsync-log-")))
    logdir.mkdir(parents=True, exist_ok=True)
    rc = 0
    for loc in LOCALES:
        zh = {k: v for k, v in load_locale(loc).items() if k in flat}
        st.setdefault(loc, {})
        st[loc] = {k: v for k, v in st[loc].items() if k in flat}
        n = needs(loc, en, zh, st)
        if n:
            ref = load_locale("zh-rCN") if loc == "zh-rTW" else {}
            print(f"{loc}: translating {len(n)} entries in {-(-len(n) // BATCH)} batch(es)")
            good, bad = translate(loc, n, flat, ref, logdir)
            for k, e in good.items():
                zh[k] = e
                st[loc][k] = digest(flat[k])
            if bad:
                rc = 3
                print(f"{loc}: {len(bad)} entries still untranslated (English fallback):")
                for k, errs in list(bad.items())[:40]:
                    print(f"   {k}: {'; '.join(errs)}")
        write_locale(loc, en, zh)
        have, total = counts(en, zh)
        print(f"{loc}: {have}/{total} entries")
        if have != total:
            rc = 3
    prune_other_locales(flat)
    save_state(st)
    return rc


def cmd_check():
    en = english()
    flat = {k: e for ents in en.values() for k, e in ents.items()}
    nerr = 0
    for loc in LOCALES:
        zh = load_locale(loc)
        for k, e in zh.items():
            if k not in flat:
                print(f"{loc}: obsolete key {k}")
                nerr += 1
                continue
            if is_copied_array(flat[k]):
                continue
            for err in validate(loc, flat[k], e):
                print(f"{loc}: {k}: {err}")
                nerr += 1
        have, total = counts(en, zh)
        print(f"{loc}: {have}/{total} entries")
    return 1 if nerr else 0


def cmd_bootstrap(ref):
    st = load_state()
    for loc in LOCALES:
        st.setdefault(loc, {})
        zh = load_locale(loc)
        for f in en_files():
            try:
                old = subprocess.run(["git", "show", f"{ref}:{f.relative_to(ROOT)}"], cwd=ROOT,
                                     capture_output=True, text=True, check=True).stdout
            except subprocess.CalledProcessError:
                continue
            for k, e in parse(old).items():
                if k in zh:
                    st[loc][k] = digest(e)
    save_state(st)
    return cmd_status()


if __name__ == "__main__":
    a = sys.argv[1:] or ["status"]
    sys.exit({"status": cmd_status, "sync": cmd_sync, "check": cmd_check}.get(a[0], lambda: None)()
             if a[0] != "bootstrap" else cmd_bootstrap(a[1]))
