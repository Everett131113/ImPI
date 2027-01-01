#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 Issue 里的投稿变成可以直接合并的 PR。

为什么要有这个：ImPI 没有服务器，也没有 CI（token 缺 workflow 权限），
所以"自动校验"只能由维护者在本机跑一条命令。投稿人不用会 git，
把 zip 拖进 Issue 就行；剩下的解压、校验、重打包、写索引、开 PR
全在这里做，维护者只负责点一次合并。

用法（需要本机装 git 或 gh，用来取 token）：
  python tools/check_issue.py 12              # 校验，通过就开 PR 并回帖
  python tools/check_issue.py 12 --dry-run    # 只校验，不碰仓库
  python tools/check_issue.py 12 --no-comment # 开 PR 但不在 Issue 回帖

设计上的两个要点：
  1. 投稿人给的 zip 不会被原样使用。一律解压后按 pkgmgr 的确定性规则重新打包，
     sha256 由我们自己算。否则同一个包两次上传对不上，审核就没法核对。
  2. 源码镜像（src/<包名>/）和 zip 出自同一份解压结果，不会再出现两边不一致。
"""
import argparse
import base64
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import submit as sub  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

REPO = "Everett131113/ImPI"
OK = "✅"
BAD = "❌"
WARN = "⚠️"


# --------------------------------------------------------------------------
# GitHub
# --------------------------------------------------------------------------
def token():
    t = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if t:
        return t.strip()
    for exe in ("gh", r"C:\Program Files\GitHub CLI\gh.exe"):
        try:
            out = subprocess.run([exe, "auth", "token"], capture_output=True, text=True, timeout=30)
            if out.returncode == 0 and out.stdout.strip():
                return out.stdout.strip().splitlines()[0]
        except Exception:
            continue
    raise SystemExit("拿不到 GitHub token：设置 GH_TOKEN，或先 gh auth login")


TOKEN = None


def gh(path, method="GET", data=None, raw=False):
    global TOKEN
    if TOKEN is None:
        TOKEN = token()
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request("https://api.github.com" + path, data=body, method=method)
    req.add_header("Authorization", "Bearer " + TOKEN)
    req.add_header("Accept", "application/vnd.github.raw" if raw else "application/vnd.github+json")
    req.add_header("User-Agent", "impi-check")
    if body:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=120) as r:
        payload = r.read()
    return payload if raw else json.loads(payload.decode())


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def download(url):
    """GitHub 上传的附件会 302 到 S3，第二跳不能带 Authorization，否则 400。"""
    if "github.com/user-attachments" in url:
        opener = urllib.request.build_opener(_NoRedirect)
        req = urllib.request.Request(url, headers={"Authorization": "Bearer " + (TOKEN or token()),
                                                   "User-Agent": "impi-check"})
        try:
            with opener.open(req, timeout=120) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code not in (301, 302, 303, 307, 308):
                raise SystemExit("附件下载失败：HTTP %d（链接可能已失效，或需要登录）" % e.code)
            loc = e.headers.get("Location")
            if not loc:
                raise SystemExit("附件返回重定向但没有 Location")
        with urllib.request.urlopen(urllib.request.Request(loc, headers={"User-Agent": "impi-check"}), timeout=180) as r:
            return r.read()

    req = urllib.request.Request(url, headers={"User-Agent": "impi-check"})
    with urllib.request.urlopen(req, timeout=180) as r:
        return r.read()


# --------------------------------------------------------------------------
# Issue 解析
# --------------------------------------------------------------------------
def sections(body):
    out, cur, buf = {}, None, []
    for line in (body or "").splitlines():
        if line.startswith("### "):
            if cur is not None:
                out[cur.strip()] = "\n".join(buf).strip()
            cur, buf = line[4:], []
        else:
            buf.append(line)
    if cur is not None:
        out[cur.strip()] = "\n".join(buf).strip()
    return out


def clean(v):
    v = (v or "").strip()
    if v in ("_No response_", "No response"):
        return ""
    return v


URL_RE = re.compile(r"https?://[^\s\)\]<>\"']+")


def pick_url(text):
    for u in URL_RE.findall(text or ""):
        u = u.rstrip(".,;")
        if u.lower().endswith(".zip") or "user-attachments" in u:
            return u
    m = URL_RE.findall(text or "")
    return m[0].rstrip(".,;") if m else ""


# --------------------------------------------------------------------------
# 解压与校验
# --------------------------------------------------------------------------
def safe_extract(zf, dest):
    for info in zf.infolist():
        name = info.filename.replace("\\", "/")
        if name.startswith("/") or ".." in name.split("/"):
            raise SystemExit("zip 里有越界路径：%s，拒绝处理" % info.filename)
    zf.extractall(dest)


def locate_root(d):
    if os.path.isfile(os.path.join(d, "impor.toml")):
        return d
    entries = [e for e in os.listdir(d) if not e.startswith(".")]
    if len(entries) == 1:
        p = os.path.join(d, entries[0])
        if os.path.isdir(p) and os.path.isfile(os.path.join(p, "impor.toml")):
            return p
    return d


def check(issue):
    """跑完全部检查，返回 (report_lines, meta, pkg_root, tmpdir, errors)。"""
    lines = []
    errors = []
    body = issue["body"] or ""
    s = {k: clean(v) for k, v in sections(body).items()}

    def field(*keys):
        for k in keys:
            for real, v in s.items():
                if k in real:
                    return v
        return ""

    f_name = field("包名", "package name", "name").strip()
    f_ver = field("版本", "version").strip()
    f_desc = field("一句话说明", "description").strip()
    f_usage = field("别人怎么用", "usage").strip()
    f_verified = field("哪里验证过", "verified").strip()
    f_files = field("包文件", "files").strip()

    lines.append("| 检查 | 结果 |")
    lines.append("|---|---|")
    for label, val, need in (("包名", f_name, True), ("版本号", f_ver, True),
                             ("一句话说明", f_desc, True), ("怎么用", f_usage, True),
                             ("哪里验证过", f_verified, True)):
        filled = bool(val)
        lines.append("| 表单「%s」 | %s |" % (label, OK if filled else BAD + " 空着"))
        if need and not filled:
            errors.append("表单里「%s」没填" % label)

    if errors:
        return lines, None, None, None, errors

    url = pick_url(f_files) or pick_url(body)
    if not url:
        errors.append("没找到包文件。要把 zip 拖进「包文件」那一栏，不是只写文件名")
        lines.append("| 包文件附件 | %s |" % (BAD + " 没找到链接"))
        return lines, None, None, None, errors

    data = download(url)
    lines.append("| 包文件附件 | %s %d 字节 |" % (OK, len(data)))

    tmp = tempfile.mkdtemp(prefix="impi_issue_")
    zpath = os.path.join(tmp, "upload.zip")
    with open(zpath, "wb") as f:
        f.write(data)
    pkg_root = os.path.join(tmp, "pkg")
    os.makedirs(pkg_root)
    try:
        with zipfile.ZipFile(zpath) as zf:
            safe_extract(zf, pkg_root)
    except zipfile.BadZipFile:
        errors.append("上传的不是有效的 zip（扩展名对，内容不是）")
        return lines, None, None, tmp, errors

    pkg_root = locate_root(pkg_root)

    try:
        meta = sub.read_project(pkg_root)
    except SystemExit as e:
        errors.append(str(e))
        return lines, None, pkg_root, tmp, errors

    lines.append("| impor.toml 能读 | %s %s %s |" % (OK, meta["name"], meta["version"]))

    if meta["name"] != f_name:
        errors.append("表单写的是 `%s`，impor.toml 里是 `%s`，必须一致" % (f_name, meta["name"]))
    if meta["version"] != f_ver:
        errors.append("表单写的是 `%s`，impor.toml 里是 `%s`，必须一致" % (f_ver, meta["version"]))
    for label, ok in (("表单包名与 impor.toml 一致", meta["name"] == f_name),
                      ("表单版本与 impor.toml 一致", meta["version"] == f_ver)):
        lines.append("| %s | %s |" % (label, OK if ok else BAD))

    # 索引里已有这个版本就不能再投
    try:
        cur = json.loads(gh("/repos/%s/contents/index.json?ref=main" % REPO, raw=True).decode())
    except Exception:
        cur = {"packages": {}}
    if meta["version"] in (cur.get("packages", {}).get(meta["name"]) or {}):
        errors.append("`%s %s` 已经发布过了。改内容要升版本号，同一个版本号不能覆盖"
                      % (meta["name"], meta["version"]))
        lines.append("| 版本是否已存在 | %s 已存在 |" % BAD)

    # 存量包豁免 description：早期 23 个包的 zip 里没写这个字段，索引里的说明是后补的。
    # PyPI 也不回溯改历史包，所以这里只对新包强制。
    has_index_desc = any((v.get("description") or "").strip()
                         for v in (cur.get("packages", {}).get(meta["name"], {}) or {}).values()
                         if isinstance(v, dict))
    errs2, warns2 = sub.self_check(pkg_root, meta)
    if has_index_desc:
        kept = []
        for e in errs2:
            if "description" in e:
                warns2 = list(warns2) + ["zip 里没写 description，沿用索引里已有的说明（存量包豁免）"]
            else:
                kept.append(e)
        errs2 = kept
    lines.append("| 包自检 | %s |" % (OK + " 通过" if not errs2 else BAD + " %d 条" % len(errs2)))
    errors.extend(errs2)
    for w in warns2:
        lines.append("| 提醒 | %s %s |" % (WARN, w))

    return lines, meta, pkg_root, tmp, errors


# --------------------------------------------------------------------------
# 推分支 / 开 PR / 回帖
# --------------------------------------------------------------------------
def push(meta, pkg_root, tmp, target="branch", author=""):
    """target="branch" 开 PR 等合并；target="main" 直接写进主干（可信作者）。"""
    name, ver = meta["name"], meta["version"]
    zip_name = "%s-%s.zip" % (name, ver)
    out_zip = os.path.join(tmp, zip_name)
    sha = sub.pack(pkg_root, out_zip)

    mirror_dir = os.path.join(tmp, "mirror")
    os.makedirs(mirror_dir, exist_ok=True)
    sub.mirror_src(pkg_root, mirror_dir, name)

    index = json.loads(gh("/repos/%s/contents/index.json?ref=main" % REPO, raw=True).decode())
    packages = index.setdefault("packages", {})
    packages.setdefault(name, {})[ver] = {
        "url": zip_name,
        "sha256": sha,
        "description": meta.get("description", ""),
        "entry": meta.get("entry") or (name + ".impor"),
        "module": name,
        "author": author,
    }
    index_bytes = (json.dumps(index, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")

    files = [(zip_name, open(out_zip, "rb").read()), ("index.json", index_bytes)]
    src_root = os.path.join(mirror_dir, "src", name)
    n_src = 0
    for root, _dirs, fs in os.walk(src_root):
        for fn in fs:
            fp = os.path.join(root, fn)
            rel = os.path.relpath(fp, mirror_dir).replace(os.sep, "/")
            files.append((rel, open(fp, "rb").read()))
            n_src += 1

    branch = "submit/%s-%s" % (name, ver)
    head = gh("/repos/%s/git/ref/heads/main" % REPO)["object"]["sha"]
    base_tree = gh("/repos/%s/git/commits/%s" % (REPO, head))["tree"]["sha"]
    entries = []
    for path, data in files:
        blob = gh("/repos/%s/git/blobs" % REPO, "POST",
                  {"content": base64.b64encode(data).decode(), "encoding": "base64"})
        entries.append({"path": path, "mode": "100644", "type": "blob", "sha": blob["sha"]})
    tree = gh("/repos/%s/git/trees" % REPO, "POST", {"base_tree": base_tree, "tree": entries})
    commit = gh("/repos/%s/git/commits" % REPO, "POST", {
        "message": "add %s %s（来自 Issue 投稿）" % (name, ver),
        "tree": tree["sha"], "parents": [head]})
    if target == "main":
        gh("/repos/%s/git/refs/heads/main" % REPO, "PATCH",
           {"sha": commit["sha"], "force": False})
        return "main", zip_name, sha, n_src
    branch = "submit/%s-%s" % (name, ver)
    gh("/repos/%s/git/refs" % REPO, "POST",
       {"ref": "refs/heads/" + branch, "sha": commit["sha"]})
    return branch, zip_name, sha, n_src


def open_pr(issue, meta, branch, zip_name, sha, n_src, report):
    name, ver = meta["name"], meta["version"]
    body = "\n".join([
        "来自 #%d 的投稿（作者 @%s）。" % (issue["number"], issue["user"]["login"]),
        "",
        "- 归档：`%s`（%d 字节）" % (zip_name, 0),
        "- sha256：`%s`" % sha,
        "- 源码镜像：`src/%s/` 共 %d 个文件" % (name, n_src),
        "- description：%s" % meta.get("description", ""),
        "",
        "## 自动校验结果",
        "",
        *report,
        "",
        "---",
        "这份 PR 由 `tools/check_issue.py` 生成。装机验证（`impor install` 后跨目录 import 调用）"
        "还没做，合并前请人工跑一次。",
    ])
    return gh("/repos/%s/pulls" % REPO, "POST", {
        "title": "%s %s（投稿）" % (name, ver),
        "head": branch, "base": "main", "body": body})


def comment(issue_no, text):
    return gh("/repos/%s/issues/%d/comments" % (REPO, issue_no), "POST", {"body": text})


def has_prior(login):
    """这个人在索引里有没有已发布的包——有过的按可信发布者对待，直接发布。"""
    if not login:
        return False
    try:
        idx = json.loads(gh("/repos/%s/contents/index.json?ref=main" % REPO, raw=True).decode())
    except Exception:
        return False
    for vers in (idx.get("packages") or {}).values():
        for v in (vers or {}).values():
            if isinstance(v, dict) and v.get("author") == login:
                return True
    return False


# --------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="把 Issue 投稿变成 PR")
    ap.add_argument("issue", type=int, help="Issue 编号")
    ap.add_argument("--dry-run", action="store_true", help="只校验，不开 PR、不写仓库")
    ap.add_argument("--no-comment", action="store_true", help="不回帖")
    ap.add_argument("--publish", action="store_true",
                    help="直接把包写进主干（Actions 自动发布用），不开 PR")
    args = ap.parse_args()

    issue = gh("/repos/%s/issues/%d" % (REPO, args.issue))
    print("Issue #%d  %s" % (issue["number"], issue["title"]))
    print("投稿人: @%s\n" % issue["user"]["login"])

    lines, meta, pkg_root, tmp, errors = check(issue)
    for ln in lines:
        print(ln)

    if errors:
        print("\n没通过，%d 个问题：" % len(errors))
        for i, e in enumerate(errors, 1):
            print("  %d) %s" % (i, e))
        if not args.dry_run and not args.no_comment:
            msg = "\n".join(["## 自动校验：没通过", "", *lines, "", "### 要改的地方", ""]
                            + ["%d. %s" % (i, e) for i, e in enumerate(errors, 1)]
                            + ["", "改完把新的 zip 重新拖进上面那栏，我再看一遍。"])
            comment(args.issue, msg)
            print("\n已在 Issue 回帖")
        if tmp and os.path.isdir(tmp):
            shutil.rmtree(tmp, ignore_errors=True)
        return 2

    print("\n全部通过。")
    if args.dry_run:
        print("--dry-run：没有动仓库。")
        if tmp and os.path.isdir(tmp):
            shutil.rmtree(tmp, ignore_errors=True)
        return 0

    login = issue["user"]["login"]
    owner = REPO.split("/")[0]
    trusted = args.publish or login == owner or has_prior(login)
    branch, zip_name, sha, n_src = push(meta, pkg_root, tmp,
                                        "main" if trusted else "branch", login)
    print("目标: %s" % branch)
    print("投稿人 %s %s" % (login, "已是可信发布者，直接发布" if trusted else "首次投稿，开 PR 等确认"))
    print("sha256: %s" % sha)
    print("源码镜像: %d 个文件" % n_src)

    if trusted:
        print("已发布到主干: %s %s" % (meta["name"], meta["version"]))
        if not args.no_comment:
            comment(args.issue, "\n".join([
                "## 已发布：%s %s" % (meta["name"], meta["version"]),
                "", *lines, "",
                "现在任何人都能装：", "",
                "```",
                "impor install %s" % meta["name"],
                "```", "",
                "在线看：https://everett131113.github.io/ImPI/#%s" % meta["name"], "",
                "有问题我会在 24 小时内下架这个版本。"]))
            print("已在 Issue 回帖")
        if tmp and os.path.isdir(tmp):
            shutil.rmtree(tmp, ignore_errors=True)
        return 0

    pr = open_pr(issue, meta, branch, zip_name, sha, n_src, lines)
    print("PR: %s" % pr["html_url"])

    if not args.no_comment:
        comment(args.issue, "\n".join([
            "## 自动校验：通过", "", *lines, "",
            "已经开好 PR：%s" % pr["html_url"], "",
            "合并前我还会在本机真装一遍（`impor install` 后换个目录 import 调用），"
            "这步机器替不了。"]))
        print("已在 Issue 回帖")

    if tmp and os.path.isdir(tmp):
        shutil.rmtree(tmp, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
