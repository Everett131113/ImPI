#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""校验 ImPI 仓库：index.json 与 zip 必须对得上。

本地用法：
  python .github/scripts/verify_index.py            # 校验整个仓库
  python .github/scripts/verify_index.py --base origin/main
                                                    # 额外检查：已有包不能被悄悄替换

CI 里由 .github/workflows/verify.yml 调用。退出码 0 = 全部通过。
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

ALLOWED_EXT = {".impor", ".toml", ".md", ".txt", ".json", ".png", ".jpg", ".jpeg", ".svg"}
# 允许但会在日志里提醒的扩展名（可能是误打包）
SUSPICIOUS_EXT = {".py", ".pyc", ".exe", ".dll", ".so", ".sh", ".bat", ".ps1", ".js"}


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_project_toml(text):
    """从 zip 里的 impor.toml 文本中取 [project] 段的字段。"""
    section = ""
    data = {}
    for raw in text.splitlines():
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
    return data


def check_zip(path, name, ver, errors, warnings, idx_entry=""):
    """检查一个归档：哈希之外还要看内部结构。"""
    try:
        z = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        errors.append("%s: 不是合法 zip" % os.path.basename(path))
        return

    with z:
        names = z.namelist()
        if not names:
            errors.append("%s: 空归档" % os.path.basename(path))
            return

        toml_name = next((n for n in names if n == "impor.toml"), None)
        if not toml_name:
            errors.append("%s: 根目录没有 impor.toml（打包时别把包目录本身包进去）"
                          % os.path.basename(path))
            return

        try:
            meta = parse_project_toml(z.read(toml_name).decode("utf-8", "replace"))
        except Exception as e:
            errors.append("%s: impor.toml 读不了（%s）" % (os.path.basename(path), e))
            return

        p_name = meta.get("project.name")
        p_ver = meta.get("project.version")
        if not p_name:
            errors.append("%s: impor.toml 缺少 [project] name（旧扁平格式？）"
                          % os.path.basename(path))
        elif p_name != name:
            errors.append("%s: 包内 name=%r 与名单里的 %r 不一致"
                          % (os.path.basename(path), p_name, name))
        if p_ver and str(p_ver) != str(ver):
            errors.append("%s: 包内 version=%r 与名单里的 %r 不一致"
                          % (os.path.basename(path), p_ver, ver))

        entry = meta.get("project.entry") or (name + ".impor")
        if entry not in names:
            errors.append("%s: 找不到入口 %s，别人 import %s 会失败"
                          % (os.path.basename(path), entry, name))

        if idx_entry and idx_entry != entry:
            errors.append("%s: 索引里 entry=%r，包里实际是 %r"
                          % (os.path.basename(path), idx_entry, entry))

        for n in names:
            if n.endswith("/"):
                continue
            ext = os.path.splitext(n)[1].lower()
            if ext in SUSPICIOUS_EXT:
                warnings.append("%s: 含可疑文件 %s" % (os.path.basename(path), n))
            elif ext not in ALLOWED_EXT:
                warnings.append("%s: 含非预期扩展名 %s" % (os.path.basename(path), n))


# 与 apps/impor_store/mirror_src.py 保持一致的镜像规则：
# 只镜像人写的文本源码，跳过数据文件和生成物。
MIRROR_EXT = {
    ".impor", ".toml", ".md", ".txt", ".json", ".html", ".htm",
    ".css", ".js", ".c", ".h", ".yml", ".yaml", ".svg",
}
MIRROR_MAX = 200 * 1024


def _mirrored_files(zip_path):
    """zip 里应当出现在 src/<包名>/ 下的文件：{相对路径: 字节}。"""
    want = {}
    with zipfile.ZipFile(zip_path) as z:
        for m in z.infolist():
            if m.is_dir():
                continue
            rel = m.filename
            if "__pycache__" in rel or rel.startswith("."):
                continue
            if os.path.splitext(rel)[1].lower() not in MIRROR_EXT:
                continue
            if m.file_size > MIRROR_MAX:
                continue
            want[rel] = z.read(m)
    return want


def check_src_mirror(root, name, zip_path, errors):
    """src/<包名>/ 必须与 zip 内的源码逐字节一致。

    这道检查的意义：审核者在网页上看的是 src/，实际执行的是 zip。
    如果两者能不一致，就等于审核给人看的是一套、跑的是另一套。
    """
    want = _mirrored_files(zip_path)
    if not want:
        return
    src_dir = os.path.join(root, "src", name)
    if not os.path.isdir(src_dir):
        errors.append("%s: 缺少源码镜像 src/%s/。审核者在网页上打不开 zip，"
                      "没有镜像就只能靠简介猜。" % (name, name))
        return

    got = {}
    for dp, _, fns in os.walk(src_dir):
        for fn in fns:
            full = os.path.join(dp, fn)
            rel = os.path.relpath(full, src_dir).replace("\\", "/")
            with open(full, "rb") as f:
                got[rel] = f.read()

    for rel, data in sorted(want.items()):
        if rel not in got:
            errors.append("src/%s: 缺 %s（zip 里有，镜像里没有）" % (name, rel))
        elif got[rel] != data:
            errors.append("src/%s/%s: 与 zip 内容不一致，有人只改了一边" % (name, rel))
    for rel in sorted(got):
        if rel not in want:
            errors.append("src/%s/%s: 镜像里有、zip 里没有。不会被执行，但会误导审核。"
                          % (name, rel))


def changed_against_base(base):
    """返回相对 base 变动过的文件路径集合。"""
    try:
        out = subprocess.run(["git", "diff", "--name-only", base + "...HEAD"],
                             cwd=ROOT, capture_output=True, text=True, timeout=60)
        if out.returncode != 0:
            return None
        return {l.strip() for l in out.stdout.splitlines() if l.strip()}
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", help="例如 origin/main；给了就检查已有包没被改动")
    ap.add_argument("--root", help="要校验的仓库目录（默认本脚本所在仓库）")
    args = ap.parse_args()

    global ROOT
    if args.root:
        ROOT = os.path.abspath(args.root)

    idx_path = os.path.join(ROOT, "index.json")
    if not os.path.isfile(idx_path):
        print("找不到 index.json")
        return 1

    with open(idx_path, "r", encoding="utf-8") as f:
        try:
            index = json.load(f)
        except json.JSONDecodeError as e:
            print("index.json 不是合法 JSON: %s" % e)
            return 1

    packages = index.get("packages")
    if not isinstance(packages, dict):
        print("index.json 缺少 packages 对象")
        return 1

    errors = []
    warnings = []
    checked = 0

    for name, versions in sorted(packages.items()):
        if not isinstance(versions, dict) or not versions:
            errors.append("%s: 没有任何版本" % name)
            continue
        for ver, info in sorted(versions.items()):
            if not isinstance(info, dict):
                errors.append("%s %s: 条目不是对象" % (name, ver))
                continue
            url = str(info.get("url") or "")
            expect = str(info.get("sha256") or "").lower()
            if not url or not expect:
                errors.append("%s %s: 缺少 url 或 sha256" % (name, ver))
                continue
            # 索引要能直接渲染成包列表，所以可读字段是硬要求。
            desc = " ".join(str(info.get("description") or "").split())
            if not desc:
                errors.append("%s %s: 缺少 description。索引里没有说明，别人看不到这个包是干什么的。"
                              % (name, ver))
            elif len(desc) < 6:
                errors.append("%s %s: description 太短（%r），写清楚这个包解决什么问题"
                              % (name, ver, desc))
            if not str(info.get("entry") or "").strip():
                errors.append("%s %s: 缺少 entry（包内入口文件名）" % (name, ver))
            if "/" in url or "\\" in url:
                errors.append("%s %s: url 必须是仓库根下的文件名，不能带路径（%s）"
                              % (name, ver, url))
                continue
            full = os.path.join(ROOT, url)
            if not os.path.isfile(full):
                errors.append("%s %s: 仓库里没有 %s" % (name, ver, url))
                continue
            got = sha256_of(full)
            if got != expect:
                errors.append("%s %s: sha256 不匹配\n"
                              "    名单: %s\n    实际: %s" % (name, ver, expect, got))
                continue
            check_zip(full, name, ver, errors, warnings, str(info.get("entry") or ""))
            check_src_mirror(ROOT, name, full, errors)
            checked += 1

    # 已有包不允许被替换（防止 PR 偷偷换掉已发布的版本）
    if args.base:
        changed = changed_against_base(args.base)
        if changed is None:
            warnings.append("拿不到 %s 的差异，跳过替换检查" % args.base)
        else:
            for rel in sorted(changed):
                if not rel.lower().endswith(".zip"):
                    continue
                if os.path.isfile(os.path.join(ROOT, rel)):
                    # 判断这个 zip 是否在 base 里已存在
                    r = subprocess.run(["git", "cat-file", "-e", "%s:%s" % (args.base, rel)],
                                       cwd=ROOT, capture_output=True)
                    if r.returncode == 0:
                        errors.append("%s: 这个包已经发布过了，不能覆盖。改版本号重新提交。" % rel)

    print("校验了 %d 个包版本，%d 个包名" % (checked, len(packages)))
    for w in warnings:
        print("  提醒: %s" % w)
    for e in errors:
        print("  错误: %s" % e)

    if errors:
        print("\n失败：%d 个错误" % len(errors))
        return 1
    print("\n全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
