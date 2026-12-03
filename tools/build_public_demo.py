#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Build and verify the complete, self-contained offline replay Pages site."""
from __future__ import annotations

import argparse
import hashlib
import html
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from demo.generate import deny_network, generate_sync

SITE = "https://astrbot-resource-monitor.cbnv.me/"
DOCS = "https://docs.cbnv.me/astrbot-resource-monitor/"
REPOSITORY = "https://github.com/CyberNova2333/astrbot-resource-monitor"
CNAME = "astrbot-resource-monitor.cbnv.me\n"
CSP = "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'none'; font-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'"
LICENSES = ("LICENSE", "LICENSE-ADDITIONAL_TERMS-zh-CN.md",
            "LICENSE-ADDITIONAL_TERMS-en.md", "IMPLEMENTATION-GUIDE.zh-en.md",
            "ASSETS_LICENSES.md")
SOURCE_INPUTS = ("demo/generate.py", "demo/app.js", "demo/style.css", "demo/redirect.js",
                 "demo/favicon.svg", "tools/build_public_demo.py",
                 "watch/probes.py", "watch/state.py", "watch/render.py", "watch/models.py",
                 "watch/http.py", "watch/discovery.py", "watch/sources.py",
                 "watch/scheduler.py", "watch/store.py")

def encoded(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()

def sha(data):
    return hashlib.sha256(data).hexdigest()

def bi(zh, en=None):
    if isinstance(zh, dict):
        zh, en = zh["zh"], zh["en"]
    return '<span class="zh">' + html.escape(zh) + '</span><span class="en">' + html.escape(en or "") + '</span>'

def pretty(value):
    return html.escape(encoded(value).decode().rstrip())

def header(title, canonical, lang="zh-CN", script="/assets/app.js"):
    return f"""<!doctype html>
<html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{html.escape(CSP, quote=True)}">
<meta name="referrer" content="no-referrer"><meta name="color-scheme" content="light dark">
<title>{html.escape(title)}</title><meta name="description" content="Original fixed samples computed by the real Python probes, alert state and renderer. Offline playback; no monitoring or notifications.">
<link rel="canonical" href="{html.escape(canonical, quote=True)}"><link rel="icon" href="/assets/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="/assets/style.css"><script src="{script}" defer></script></head>"""

def page(data, info, lang="zh-CN"):
    scenarios = data["scenarios"]
    nav = "".join(f'<a class="scenario-link" href="#scenario-{s["id"]}" data-select-scenario="{s["id"]}"><span class="num">0{i+1} /</span><strong>{bi(s["title"])}</strong><small>{bi(s["summary"])}</small></a>' for i, s in enumerate(scenarios))
    sections = []
    for s in scenarios:
        timeline = "".join(f'<button type="button" data-select-step="{st["id"]}" aria-pressed="false"><span class="step-number">0{st["id"]+1}</span>{bi(st["title"])}</button>' for st in s["steps"])
        steps = []
        for st in s["steps"]:
            stats = "".join(f'<div class="stat {extra}"><strong>{st["counts"][key]}</strong>{bi(zh,en)}</div>' for key,zh,en,extra in
                (("pass","本轮正常","Passing",""),("fail","本轮失败","Failing","bad"),("unknown","本轮未判定","Unknown",""),("firing","已确认故障","Active alerts","bad")))
            rows = []
            for r in st["results"]:
                status = "unknown" if r["unknown"] else "pass" if r["ok"] else "failure"
                label = {"unknown":bi("未判定","UNKNOWN"),"pass":bi("正常","PASS"),"failure":bi("失败","FAIL")}[status]
                rows.append(f'<li class="result {status}"><span class="status">{label}</span><div><strong>{html.escape(r["probe"])}</strong><div class="detail">{html.escape(r["detail"])}</div></div></li>')
            messages = "".join(f'<pre class="message">{html.escape(m)}</pre>' for m in st["messages"]) or '<div class="empty-message">' + bi("本轮没有生成通知。", "No notification was generated this round.") + "</div>"
            steps.append(f"""<section class="step" data-step="{st['id']}">
<div class="step-top"><h3>{st['id']+1:02d} · {bi(st['title'])}</h3><span class="clock">{st['at']} UTC · {bi('固定时钟','FIXED CLOCK')}</span></div>
<div class="stats">{stats}</div><p class="reason">{bi(st['reason'])}</p>
<ul class="result-list">{''.join(rows)}</ul>
<div class="message-head">{bi('真实渲染器输出','REAL RENDERER OUTPUT')}<span class="tag">{bi('只展示 · 未发送','DISPLAY ONLY · NOT SENT')}</span></div>
{messages}<p class="raw-note">{bi('判据与消息保留 Python 核心原文；没有翻译或改写探测结论。','Checks and messages retain the original Python output; probe conclusions are not translated or rewritten.')}</p>
<details class="audit"><summary>{bi('查看固定输入与请求','Inspect fixed inputs and requests')}</summary><pre>{pretty(st['inputs'])}</pre></details>
<details class="audit"><summary>{bi('查看告警状态与窗口','Inspect alert state and windows')}</summary><pre>{pretty(st['state'])}</pre></details>
<details class="audit"><summary>{bi('查看完整状态消息','Inspect the complete status message')}</summary><pre>{html.escape(st['statusText'])}</pre></details>
</section>""")
        sections.append(f'<section class="scenario" id="scenario-{s["id"]}" data-scenario-panel="{s["id"]}"><h2>{bi(s["title"])}</h2><p class="scenario-summary">{bi(s["summary"])}</p><div class="timeline js-only">{"".join(timeline)}</div>{"".join(steps)}</section>')
    embedded = encoded(data).decode().replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    canonical = SITE + ("replay/en/" if lang == "en" else "")
    return header("AstrBot Resource Monitor · Offline replay", canonical, lang) + f"""
<body><a class="skip" href="#workbench">{bi('跳至回放','Skip to replay')}</a><div class="shell">
<header class="topbar"><a class="brand" href="{canonical}"><svg aria-hidden="true" viewBox="0 0 40 40"><rect width="40" height="40" rx="7" fill="#166b6a"/><path d="M7 21h7l4-9 6 17 4-8h5" fill="none" stroke="#f6f5ef" stroke-width="2.5"/></svg><span>AstrBot Resource Monitor<small>RESOURCE LINE INSPECTOR</small></span></a>
<nav class="nav" aria-label="Links"><a id="docs-link" href="{DOCS + ('en/' if lang == 'en' else '')}docs/">{bi('使用文档','Docs')}</a><a href="{REPOSITORY}/tree/{info['sourceCommit']}">{bi('源码','Source')}</a><button id="language" type="button" class="js-only">English</button><a class="no-js" href="{'/' if lang == 'en' else '/replay/en/'}">{'简体中文' if lang == 'en' else 'English'}</a></nav></header>
<div class="intro"><div><div class="eyebrow">{bi('离线回放实验台','OFFLINE REPLAY WORKBENCH')}</div><h1>{bi('看清一次告警如何产生。','Follow an alert, one check at a time.')}</h1><p>{bi('换一个场景，走过每轮判据。看见错误如何被确认、抑制与恢复。','Choose a scenario and inspect each round. See how failures are confirmed, suppressed and recovered.')}</p></div><div class="edition">PYTHON CORE / FIXED SAMPLES<br>{info['sourceCommit'][:12]}</div></div>
<div class="boundary"><strong>{bi('演示模式 / 样例数据','DEMO MODE / SAMPLE DATA')}</strong>{bi('结果由真实 Python 核心在构建时生成。本页仅回放，不访问样例线路，不实时监控，不发送任何通知。','Results were generated by the real Python core at build time. This page only replays them: no sample endpoint requests, live monitoring or notifications.')}</div>
<noscript><div class="no-js-banner">{bi('JavaScript 已禁用：以下保留全部四个场景与每一步输入、状态和消息；播放按钮需要 JavaScript。','JavaScript is disabled: all four scenarios, inputs, states and messages remain readable below. Playback controls require JavaScript.')}</div></noscript>
<main class="workbench" id="workbench"><aside><p class="section-label">{bi('选择一个固定场景','CHOOSE A FIXED SCENARIO')}</p><nav class="scenario-nav" aria-label="Scenarios">{nav}</nav><div class="aside-note">{bi('原创样例 40 字节 · 3 个分块<br>2/3 失败窗口 · 连续 2 轮恢复<br>所有时间均为固定 UTC 样例。','Original 40-byte sample · 3 chunks<br>2-of-3 failure window · 2 successes to recover<br>All timestamps use a fixed UTC sample clock.').replace('&lt;br&gt;','<br>')}</div></aside>
<div class="workspace"><div class="controls js-only"><button id="previous" type="button">{bi('上一步','Previous')}</button><button id="play" type="button" aria-pressed="false">{bi('播放','Play')}</button><button id="next" type="button">{bi('下一步','Next')}</button><button id="reset" type="button">{bi('重置','Reset')}</button><span id="announcement" role="status" aria-live="polite"></span></div>{''.join(sections)}</div></main>
<footer class="foot"><p>{bi('这是资源下载线路检查插件的有限回放，不是主机性能面板。真实 AstrBot 宿主、DNS/TLS、通知送达与持久化需在部署环境另行验收。','A finite replay of a resource download line checker, not a host performance dashboard. The real AstrBot host, DNS/TLS, delivery and persistence require separate deployment verification.')}</p><div class="foot-links"><a href="/replay-data.json">{bi('样例与结果 JSON','Sample and result JSON')}</a><a href="/demo-info.json">{bi('构建回执','Build receipt')}</a><a href="/asset-manifest.json">{bi('文件摘要','File digests')}</a><a href="/licenses/">{bi('完整许可与署名','Licenses and credits')}</a></div></footer></div>
<script id="replay-data" type="application/json">{embedded}</script></body></html>
"""

def redirect(target):
    return header("Documentation moved · 文档已迁移", target, script="/assets/redirect.js") + f'<body><main class="shell"><h1>文档已迁移 / Documentation moved</h1><p><a id="fallback" href="{html.escape(target,quote=True)}">前往对应文档 / Open the matching documentation</a></p><p>JavaScript disabled: use the link above. Query and fragment forwarding requires JavaScript.</p></main></body></html>\n'

def documentation_routes():
    routes = {}
    docs_root = ROOT / "docs-site"
    for path in sorted(docs_root.rglob("*.md")):
        rel = path.relative_to(docs_root)
        if any(part.startswith(".") or part in {"node_modules", "public"} for part in rel.parts):
            continue
        if rel.as_posix() == "index.md":
            continue  # Root is now the Demo; its Docs link remains prominent.
        stem = rel.with_suffix("").as_posix()
        if stem.endswith("/index"):
            route = stem[:-5]  # trailing slash
            routes[route + "index.html"] = DOCS + route
        else:
            routes[stem + ".html"] = DOCS + stem
            routes[stem + "/index.html"] = DOCS + stem
    return routes

def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()

def build(output, source, review=False):
    if not re.fullmatch(r"[0-9a-f]{40}", source) or source != git("rev-parse", "HEAD"):
        raise ValueError("Source must be the exact checked-out commit")
    dirty = bool(git("status", "--porcelain", "--untracked-files=all"))
    if dirty and not review:
        raise ValueError("Release export requires a clean committed checkout")
    output = output.resolve()
    if output == ROOT or ROOT in output.parents or output.exists():
        raise ValueError("Output must be a new directory outside the source checkout")
    data = generate_sync()
    data_bytes = encoded(data)
    info = {"schema": 1, "project": "astrbot-resource-monitor", "mode": "offline-replay",
            "sourceCommit": source, "publicUrl": SITE, "repository": REPOSITORY,
            "sourceUrl": REPOSITORY + "/tree/" + source, "testBuild": bool(review or dirty),
            "scenarios": len(data["scenarios"]), "steps": sum(len(s["steps"]) for s in data["scenarios"]),
            "replaySha256": sha(data_bytes), "networkMonitoring": False,
            "notificationDelivery": False, "browserState": "current-page-only",
            "sourceFiles": {name: sha((ROOT/name).read_bytes()) for name in SOURCE_INPUTS}}
    output.mkdir(parents=True)
    def write(name, content):
        p = output/name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(content.encode() if isinstance(content,str) else content)
    write("replay-data.json", data_bytes)
    write("demo-info.json", encoded(info))
    write("index.html", page(data, info))
    write("replay/en/index.html", page(data, info, "en"))
    for name in ("app.js", "style.css", "redirect.js", "favicon.svg"):
        write("assets/"+name, (ROOT/"demo"/name).read_bytes())
    write("CNAME", CNAME)
    write(".nojekyll", "")
    for name in LICENSES:
        write("licenses/"+name, (ROOT/name).read_bytes())
    license_links = "".join(f'<li><a href="{name}">{name}</a></li>' for name in LICENSES)
    write("licenses/index.html", header("Licenses and credits", SITE+"licenses/") +
          '<body><main class="shell"><h1>许可与署名 / Licenses and credits</h1><p>CyberNova · AstrBot Resource Monitor</p>'
          '<p>Original replay code, fixed samples and interface: AGPL-3.0-only with the project Additional Terms. No third-party runtime JavaScript, fonts, Python packages or binary assets are bundled in this replay site. Python runs only during the build.</p>'
          f'<p><a href="{info["sourceUrl"]}">Exact corresponding source / 对应源码</a></p><ul>{license_links}</ul><p><a href="/">Back to replay / 返回回放</a></p></main></body></html>')
    # License page has no replay controls; do not load the replay controller.
    p = output/"licenses/index.html"
    p.write_text(p.read_text().replace('<script src="/assets/app.js" defer></script>', ""))
    routes = documentation_routes()
    for name,target in routes.items():
        write(name, redirect(target))
    write("docs-redirects.json", encoded({"schema":1,"routes":routes}))
    write("404.html", header("Page not found", SITE, script="/assets/redirect.js") +
          '<body><main class="shell"><h1>未找到页面 / Page not found</h1><p><a href="/">离线回放 / Offline replay</a></p>'
          f'<p><a href="{DOCS}">中央文档 / Central documentation</a></p></main></body></html>')
    # Unknown paths must remain a real 404; they are not silently mapped to docs.
    p = output/"404.html"
    p.write_text(p.read_text().replace('<script src="/assets/redirect.js" defer></script>', ""))
    manifest = {"schema":1,"sourceCommit":source,"publicUrl":SITE,"files":[
        {"path":p.relative_to(output).as_posix(),"bytes":p.stat().st_size,"sha256":sha(p.read_bytes())}
        for p in sorted(output.rglob("*")) if p.is_file()]}
    write("asset-manifest.json", encoded(manifest))
    return verify(output,source,allow_review=review)

def verify(output, source, allow_review=False):
    output = output.resolve()
    if any(p.is_symlink() for p in output.rglob("*")):
        raise ValueError("Symlinks are not publishable")
    manifest = json.loads((output/"asset-manifest.json").read_bytes())
    if manifest.get("schema") != 1 or manifest.get("sourceCommit") != source or manifest.get("publicUrl") != SITE:
        raise ValueError("Manifest identity mismatch")
    expected = set()
    for item in manifest["files"]:
        rel = PurePosixPath(item["path"])
        if rel.is_absolute() or ".." in rel.parts or rel.as_posix() != item["path"] or item["path"] in expected:
            raise ValueError("Unsafe or duplicate manifest path")
        expected.add(item["path"])
        data = (output/item["path"]).read_bytes()
        if len(data) != item["bytes"] or sha(data) != item["sha256"]:
            raise ValueError("Asset byte/hash mismatch: " + item["path"])
    actual = {p.relative_to(output).as_posix() for p in output.rglob("*") if p.is_file()} - {"asset-manifest.json"}
    allowed = {"index.html", "replay/en/index.html", "replay-data.json", "demo-info.json", "CNAME", ".nojekyll", "licenses/index.html", "docs-redirects.json", "404.html"}
    allowed.update("assets/" + name for name in ("app.js", "style.css", "redirect.js", "favicon.svg"))
    allowed.update("licenses/" + name for name in LICENSES)
    allowed.update(documentation_routes())
    if actual != expected or actual != allowed:
        raise ValueError("Manifest must cover exactly the approved complete site")
    info = json.loads((output/"demo-info.json").read_bytes())
    if (info.get("sourceCommit") != source or info.get("publicUrl") != SITE
            or info.get("mode") != "offline-replay" or info.get("networkMonitoring") is not False
            or info.get("notificationDelivery") is not False
            or info.get("browserState") != "current-page-only"
            or type(info.get("testBuild")) is not bool
            or (info["testBuild"] and not allow_review)):
        raise ValueError("Demo identity/boundary mismatch")
    if (output/"CNAME").read_text() != CNAME:
        raise ValueError("CNAME differs from the approved site")
    data_bytes = (output/"replay-data.json").read_bytes()
    if sha(data_bytes) != info.get("replaySha256") or data_bytes != encoded(generate_sync()):
        raise ValueError("Replay does not match real deterministic Python results")
    if info.get("sourceFiles") != {name:sha((ROOT/name).read_bytes()) for name in SOURCE_INPUTS}:
        raise ValueError("Source input digest mismatch")
    for name in LICENSES:
        if (output/"licenses"/name).read_bytes() != (ROOT/name).read_bytes():
            raise ValueError("License bytes changed")
    routes = documentation_routes()
    if json.loads((output/"docs-redirects.json").read_bytes()) != {"schema":1,"routes":routes}:
        raise ValueError("Documentation route map changed")
    # Exact generated HTML also verifies canonical, static fallback and CSP.
    data = json.loads(data_bytes)
    for name,expected_html in (("index.html",page(data,info)),("replay/en/index.html",page(data,info,"en"))):
        if (output/name).read_text() != expected_html:
            raise ValueError("Replay HTML differs from fixed input")
    for name,target in routes.items():
        if (output/name).read_text() != redirect(target):
            raise ValueError("Redirect target/CSP changed")
    for name in ("app.js","style.css","redirect.js","favicon.svg"):
        if (output/"assets"/name).read_bytes() != (ROOT/"demo"/name).read_bytes():
            raise ValueError("Runtime asset differs from source")
    return {"ok":True,"sourceCommit":source,"testBuild":info["testBuild"],
            "files":len(actual)+1,"scenarios":info["scenarios"],"steps":info["steps"],
            "manifestSha256":sha((output/"asset-manifest.json").read_bytes()),
            "replaySha256":info["replaySha256"],"redirects":len(routes)}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("build","verify"))
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--source-commit",required=True)
    parser.add_argument("--review",action="store_true",help="Mark/allow an unpublished dirty review build")
    args=parser.parse_args()
    sys.addaudithook(deny_network)
    result=build(args.output,args.source_commit,args.review) if args.action=="build" else verify(args.output,args.source_commit,args.review)
    print(json.dumps(result,ensure_ascii=False,sort_keys=True))

if __name__=="__main__":
    main()
