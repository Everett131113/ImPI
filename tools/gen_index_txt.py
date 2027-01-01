# -*- coding: utf-8 -*-
"""从 index.json 生成 index.txt —— 给 impor 原生 CLI 读的索引。

为什么需要它：
  impor 原生 CLI（impor_cli.impor 编译出的 impor_native.exe）执行
  `impor install <包名>` 时，会依次尝试 <源>/index.txt -> <源>/index.json。
  其中 index.json 的解析是手写的按缩进逐行扫，只认结尾是 "}" 的行，
  而 Python 用 indent=2 输出时每块结尾是 "},"，于是永远解析不出条目，
  回落到 `<源>/<包名>/<包名>.zip` 这条老路径 —— ImPI 的布局是
  `<源>/<包名>-<版本>.zip`，必然 404。结果就是 install 一直失败。

  index.txt 是行式的，解析没有这个坑：一行一个版本，格式
      包名|版本|sha256|文件名
  （文件名相对源根，后面还可以接第 5 列弃用消息、第 6 列依赖、第 7 列标签。）

用法：
    python tools/gen_index_txt.py --write     # 由 index.json 重写 index.txt
    python tools/gen_index_txt.py --check     # 只校验两者是否一致，不一致退出码 1
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
INDEX_JSON = os.path.join(ROOT, "index.json")
INDEX_TXT = os.path.join(ROOT, "index.txt")

HEADER = [
    "# ImPI index.txt -- 一行一个版本：包名|版本|sha256|文件名",
    "# impor 原生 CLI 读这个（impor install <包名>），index.json 供网页用。",
    "# 本文件由 tools/gen_index_txt.py 从 index.json 生成，请勿手改。",
]


def build(idx):
    """index.json 的 dict -> index.txt 的文本。"""
    lines = list(HEADER)
    pkgs = idx.get("packages") or {}
    n = 0
    for name in sorted(pkgs):
        vers = pkgs[name] or {}
        for ver in sorted(vers):
            e = vers[ver] or {}
            url = e.get("url") or ""
            sha = e.get("sha256") or ""
            if not url:
                continue
            row = [name, ver, sha, url]
            dep = e.get("deprecated") or e.get("yanked_message") or ""
            if dep:
                row.append(dep)
            lines.append("|".join(row))
            n += 1
    return "\n".join(lines) + "\n", n


def main(argv):
    write = "--write" in argv
    check = "--check" in argv
    if not (write or check):
        print("用法: gen_index_txt.py --write | --check")
        return 2
    if not os.path.exists(INDEX_JSON):
        print("找不到 index.json：%s" % INDEX_JSON)
        return 2
    with open(INDEX_JSON, encoding="utf-8") as f:
        idx = json.load(f)
    txt, n = build(idx)

    if write:
        with open(INDEX_TXT, "w", encoding="utf-8", newline="\n") as f:
            f.write(txt)
        print("index.txt 已写入：%d 个版本" % n)
        return 0

    # --check
    if not os.path.exists(INDEX_TXT):
        print("index.txt 不存在 —— impor install 会退回单版本路径并 404")
        return 1
    with open(INDEX_TXT, encoding="utf-8") as f:
        cur = f.read()
    if cur.replace("\r\n", "\n") == txt:
        print("index.txt 与 index.json 一致：%d 个版本" % n)
        return 0
    print("index.txt 与 index.json 不一致 —— 跑一次 --write 修好")
    # 指出差在哪，方便排查
    a = [l for l in cur.replace("\r\n", "\n").split("\n") if l and not l.startswith("#")]
    b = [l for l in txt.split("\n") if l and not l.startswith("#")]
    only_a = sorted(set(a) - set(b))[:5]
    only_b = sorted(set(b) - set(a))[:5]
    if only_a:
        print("  只在 index.txt 里：")
        for l in only_a:
            print("    " + l)
    if only_b:
        print("  只在 index.json 里：")
        for l in only_b:
            print("    " + l)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
