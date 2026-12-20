#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ImPI 投稿工具：把一个包目录变成可以直接 PR 的产物。

投稿人不需要装 Impor，只要有 Python 3 就能用。打包规则和 pkgmgr 完全一致
（固定时间戳、排序、排除缓存），所以同内容必然算出同一个 sha256 —— 这是
审核时能对上的前提。

用法：
  python tools/submit.py <包目录>                      # 只打包，打印 sha256
  python tools/submit.py <包目录> --repo <ImPI 克隆目录>  # 打包 + 写入 + 更新 index.json
"""
import argparse
import hashlib
import json
import os
import sys
import zipfile

# 与 impor/pkgmgr.py 的 _zip_pkg_dir 保持一致
SKIP_DIRS = {".git", "__pycache__", ".impor", ".pytest_cache", "dist", "node_modules"}
SKIP_EXT = (".pyc", ".pyo", ".zip")

# 与 verify_index.py、mirror_src.py 保持一致的镜像规则
MIRROR_EXT = {
    ".impor", ".toml", ".md", ".txt", ".json", ".html", ".htm",
    ".css", ".js", ".c", ".h", ".yml", ".yaml", ".svg",
}
MIRROR_MAX = 200 * 1024


def read_project(pkg_dir):
    """极简 impor.toml 读取：只认 [project] 段里的 name/version/entry/description。"""
    path = os.path.join(pkg_dir, "impor.toml")
    if not os.path.isfile(path):
        raise SystemExit("这个目录没有 impor.toml，不是 Impor 包：%s" % pkg_dir)
    with open(path, "r", encoding="utf-8") as f:
        lines = f.readlines()

    section = ""
    data = {}
    for raw in lines:
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip()
            continue
        if "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
            v = v[1:-1]
        data["%s.%s" % (section, k) if section else k] = v

    name = data.get("project.name") or data.get("name")
    ver = data.get("project.version") or data.get("version")
    if not name:
        raise SystemExit("impor.toml 里缺少 [project] name（旧扁平格式请先改成标准格式）")
    if not ver:
        raise SystemExit("impor.toml 里缺少 [project] version")
    return {
        "name": name,
        "version": ver,
        "entry": data.get("project.entry") or data.get("entry") or "",
        "description": data.get("project.description") or data.get("description") or "",
    }


def pack(pkg_dir, zip_path):
    """确定性打包：同一份内容永远得到同一个 sha256。"""
    os.makedirs(os.path.dirname(os.path.abspath(zip_path)) or ".", exist_ok=True)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for root, dirs, files in os.walk(pkg_dir):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith("."))
            for fn in sorted(files):
                if fn.endswith(SKIP_EXT) or fn.startswith("."):
                    continue
                fp = os.path.join(root, fn)
                rel = os.path.relpath(fp, pkg_dir).replace(os.sep, "/")
                info = zipfile.ZipInfo(rel, date_time=(1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o644 << 16
                with open(fp, "rb") as f:
                    z.writestr(info, f.read())
    h = hashlib.sha256()
    with open(zip_path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def self_check(pkg_dir, meta):
    """提交前自检。拦的是真实踩过的坑，不是空泛的规范。

    返回 (errors, warnings)：errors 会直接阻止打包，warnings 只提醒。
    """
    errors = []
    warns = []
    name = meta["name"]

    entry = meta["entry"] or (name + ".impor")
    entry_path = os.path.join(pkg_dir, entry)
    if not os.path.isfile(entry_path):
        errors.append("找不到入口文件 %s" % entry)
        return errors, warns

    with open(entry_path, "r", encoding="utf-8", errors="replace") as f:
        src = f.read()

    # fun 不是 Impor 的关键字；写成 fun 的包装得上但一 import 就报 E1008
    for lineno, line in enumerate(src.splitlines(), 1):
        if line.strip().startswith("fun "):
            errors.append("%s 第 %d 行用了 `fun`，Impor 的函数定义是 `def`（没有花括号和冒号）"
                          % (entry, lineno))

    if "export" not in src:
        warns.append("%s 里没有 export，别人 import 后可能拿不到任何函数" % entry)

    # 索引要能直接渲染成包列表，说明是硬要求：空着就没人知道这包干什么。
    desc = " ".join((meta.get("description") or "").split())
    if not desc:
        errors.append("impor.toml 的 [project] 里没写 description。索引和包列表都读它，"
                      "空着等于让人靠猜。")
    elif len(desc) < 6:
        errors.append("description 太短（%r）。一句话说清这个包解决什么问题。" % desc)

    if not os.path.isfile(os.path.join(pkg_dir, "README.md")):
        errors.append("没有 README.md。审核者要靠它判断这个包干什么、怎么用、验证过什么。")

    # 编译产物不是源码。留着会把 zip 撑大、把 diff 淹掉，而且它们每次编译都变，
    # 同一个包两次打包 sha256 就不一样了，审核时根本对不上。
    junk = []
    for root, dirs, files in os.walk(pkg_dir):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for fn in files:
            low = fn.lower()
            if "__run_exe_" in low or low.endswith((".exe", ".obj", ".pdb", ".lib", ".o", ".imgsrc")):
                junk.append(os.path.relpath(os.path.join(root, fn), pkg_dir).replace(os.sep, "/"))
    if junk:
        more = "" if len(junk) <= 6 else " 等 %d 个" % len(junk)
        errors.append("目录里有编译产物，删掉再投：%s%s。它们是本机跑出来的中间文件，"
                      "不属于这个包，留着同一个包每次打包的 sha256 都会变。"
                      % (", ".join(sorted(junk)[:6]), more))

    if "{" in src and "}" in src:
        warns.append("%s 里有花括号，Impor 用缩进分块，确认不是别的语言贴错了" % entry)

    # 包名和目录里的文件名对不上（别人 import <name> 会找不到）
    if not os.path.isfile(os.path.join(pkg_dir, name + ".impor")) and meta["entry"]:
        warns.append("包目录里没有 %s.impor，安装时会把 %s 复制成 %s.impor"
                     % (name, meta["entry"], name))

    readme_path = os.path.join(pkg_dir, "README.md")
    if os.path.isfile(readme_path):
        with open(readme_path, "r", encoding="utf-8", errors="replace") as f:
            readme = f.read()
        if "```" not in readme and "    " not in readme:
            warns.append("README.md 里没有代码示例。别人拿到手不知道怎么用，"
                         "审核时也只能靠猜")

    return errors, warns


def mirror_src(pkg_dir, repo_dir, name):
    """把源码展开到 <repo>/src/<包名>/，让审核者能在网页上直接读到代码。

    zip 在 GitHub 上是 binary，PR 里只会显示一行文件名。没有这份镜像，
    审核者只能靠简介猜，等于没有审核。这里写的字节必须和 zip 里完全一致，
    verify_index.py 会逐字节比对。
    """
    dst_root = os.path.join(repo_dir, "src", name)
    written = 0
    for root, dirs, files in os.walk(pkg_dir):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith("."))
        for fn in sorted(files):
            if fn.endswith(SKIP_EXT) or fn.startswith("."):
                continue
            ext = os.path.splitext(fn)[1].lower()
            if ext not in MIRROR_EXT:
                continue
            fp = os.path.join(root, fn)
            if os.path.getsize(fp) > MIRROR_MAX:
                print("提醒: %s 超过 %d KB，不进源码镜像（大多是生成物）"
                      % (fn, MIRROR_MAX // 1024))
                continue
            rel = os.path.relpath(fp, pkg_dir).replace(os.sep, "/")
            out = os.path.join(dst_root, rel.replace("/", os.sep))
            os.makedirs(os.path.dirname(out) or dst_root, exist_ok=True)
            with open(fp, "rb") as f:
                data = f.read()
            with open(out, "wb") as f:
                f.write(data)
            written += 1
    print("源码镜像: src/%s/ 共 %d 个文件" % (name, written))
    return written


def main():
    ap = argparse.ArgumentParser(description="把包目录打包成 ImPI 可接受的产物")
    ap.add_argument("pkg_dir", help="包目录（含 impor.toml）")
    ap.add_argument("--repo", help="ImPI 仓库克隆目录；给了就直接写进去并更新 index.json")
    ap.add_argument("--force", action="store_true", help="覆盖已存在的同名版本")
    args = ap.parse_args()

    pkg_dir = os.path.abspath(args.pkg_dir)
    meta = read_project(pkg_dir)
    name, ver = meta["name"], meta["version"]

    errors, warns = self_check(pkg_dir, meta)
    for w in warns:
        print("提醒: %s" % w)
    if errors:
        for e in errors:
            print("错误: %s" % e)
        print("\n自检没通过，先改掉再打包。")
        return 2

    zip_name = "%s-%s.zip" % (name, ver)
    out = os.path.join(args.repo, zip_name) if args.repo else os.path.join(pkg_dir, "dist", zip_name)

    if os.path.exists(out) and not args.force and args.repo:
        raise SystemExit("%s 已存在；换版本号，或加 --force" % zip_name)

    sha = pack(pkg_dir, out)
    print("包名: %s" % name)
    print("版本: %s" % ver)
    print("归档: %s" % out)
    print("sha256: %s" % sha)

    if not args.repo:
        entry_preview = {
            "url": zip_name,
            "sha256": sha,
            "description": meta.get("description") or "<一句话说清这个包解决什么问题>",
            "entry": meta.get("entry") or (name + ".impor"),
            "module": name,
        }
        print("\n下一步：把 %s 放进 ImPI 仓库根目录，然后在 index.json 里加这一条：" % zip_name)
        print(json.dumps({"packages": {name: {ver: entry_preview}}},
                         ensure_ascii=False, indent=2))
        return 0

    # 更新 index.json
    idx_path = os.path.join(args.repo, "index.json")
    index = {"packages": {}}
    if os.path.isfile(idx_path):
        with open(idx_path, "r", encoding="utf-8") as f:
            index = json.load(f)
    packages = index.setdefault("packages", {})
    versions = packages.setdefault(name, {})
    if ver in versions and not args.force:
        raise SystemExit("index.json 里已经有 %s %s；换版本号，或加 --force" % (name, ver))
    # 只写 url/sha256 的话，索引里没有任何可读信息，列表页和搜索都生成不出来。
    # description / entry 是给人看的，也是静态页渲染所需的全部内容。
    versions[ver] = {
        "url": zip_name,
        "sha256": sha,
        "description": meta.get("description", ""),
        "entry": meta.get("entry") or (name + ".impor"),
        "module": name,
    }
    with open(idx_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(index, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")
    print("已写入 index.json，当前共 %d 个包" % len(packages))

    mirror_src(pkg_dir, args.repo, name)

    print("\n下一步：")
    print("  cd %s" % args.repo)
    print("  git add %s index.json src/%s/" % (zip_name, name))
    print('  git commit -m "add %s %s"' % (name, ver))
    print("  git push  # 然后在 GitHub 上开 PR")
    print("\n开 PR 后，审核者会直接在网页上看 src/%s/ 里的每一行代码。" % name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
