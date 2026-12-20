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


def main():
    ap = argparse.ArgumentParser(description="把包目录打包成 ImPI 可接受的产物")
    ap.add_argument("pkg_dir", help="包目录（含 impor.toml）")
    ap.add_argument("--repo", help="ImPI 仓库克隆目录；给了就直接写进去并更新 index.json")
    ap.add_argument("--force", action="store_true", help="覆盖已存在的同名版本")
    args = ap.parse_args()

    pkg_dir = os.path.abspath(args.pkg_dir)
    meta = read_project(pkg_dir)
    name, ver = meta["name"], meta["version"]

    # 冒烟检查：包里要有能 import 的入口
    entry = meta["entry"] or (name + ".impor")
    if not os.path.isfile(os.path.join(pkg_dir, entry)):
        print("警告：找不到入口 %s，别人 import %s 会失败" % (entry, name))
        print("      包里现有：%s" % ", ".join(sorted(
            f for f in os.listdir(pkg_dir) if os.path.isfile(os.path.join(pkg_dir, f)))))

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
        print("\n下一步：把 %s 放进 ImPI 仓库根目录，然后在 index.json 里加这一条：" % zip_name)
        print(json.dumps({"packages": {name: {ver: {"url": zip_name, "sha256": sha}}}},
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
    versions[ver] = {"url": zip_name, "sha256": sha}
    with open(idx_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(index, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")
    print("已写入 index.json，当前共 %d 个包" % len(packages))
    print("\n下一步：")
    print("  cd %s" % args.repo)
    print("  git add %s index.json" % zip_name)
    print('  git commit -m "add %s %s"' % (name, ver))
    print("  git push  # 然后在 GitHub 上开 PR")
    return 0


if __name__ == "__main__":
    sys.exit(main())
