# ImPI

**Impor Package Index** —— Impor (I++) 的包仓库。

```
impor install calc
```

装完在任何目录 `import calc` 就能用。

## 用起来

把下面两行写进 `~/.impor/registry.txt`（Windows 是 `C:\Users\<你>\.impor\registry.txt`）：

```
https://raw.githubusercontent.com/Everett131113/ImPI/main
https://cdn.jsdelivr.net/gh/Everett131113/ImPI@main
```

两行是镜像，前一个连不上会自动试下一个。然后：

```
impor install <包名>     # 从仓库装到全局库
impor installed          # 看装了哪些
impor uninstall <包名>   # 卸载
```

## 里面有什么

| 包 | 说明 |
|---|---|
| `calc` | 四则运算 + 幂，最小可用范例，想学怎么写库就看它 |

`index.json` 是全部包的名单，每个 `<包名>-<版本>.zip` 是包本体。

## 想投自己的包

看 [CONTRIBUTING.md](CONTRIBUTING.md)。最短的路径：

1. fork 这个仓库
2. `python tools/submit.py <你的包目录> --repo <clone 下来的目录>`
3. 开 PR

不想碰 git 也行，[开一个投包 Issue](../../issues/new/choose)，把 zip 拖进去。

## 规则

装上就能在任何目录 `import`，等于在别人电脑上执行代码。所以每个包都会过审：入口能 import、没有干坏事的代码、版本号合规。

MIT License
