# Igame 变更记录

版本号单一来源：库根 `VERSION`。改版本必须三处同改（`VERSION` / `impor.toml` 的 `version` / `Igame.impor` 里 `version()` 的返回值），改完跑：

```
powershell -ExecutionPolicy Bypass -File ..\..\About_Impor\tools\BigLibCheck.ps1 -Lib igame
```

## 0.9.0（2027-01-01）

**收口定版，没有新增功能**。能力在 0.1.0 之前就到位了，这次是把「已经能跑的东西」收干净并给出可复现的门禁数字。

- **v1 tkinter 三库归档**。`g3d` / `gphys` / `gaudio` 连同三个演示（`demo3d` / `demophys` / `demoaudio`）和混音探针 `_probe_mix` 移入 `_Archive\v1_tkinter后端\`，代码一字未改，在归档目录内仍可直接跑。依据：`依赖收口清单.md` 的盘点显示 31 款活动游戏入口里 `import math` / `import sys` 各 0 处，无一款引用这三库；且它们底层还借 Python 的 `tkinter / wave / winsound`，已被 v2 原生层的 `igfx / iwav / isnd / imath` 取代。`gnet` 不归档（`isession.impor` 还在用这条链）；`isave_old` 不归档（`ImporDB` 登记为对照基线，且是 `save/igame.ini` 的回退实现）。
- **库门面清单同步收缩**。`modules()` 从 31 项降到 28 项，不再列出已归档的三库；`__pkg__.impor` 按规矩与 `Igame.impor` 逐字节镜像。
- **修掉自检里一条化石断言**。`主存档备份已生成` 原本查 `save/igame.bak.ini` —— 那是 ini 时代的残留文件，`isave` 迁到 ImporDB 后现行代码只维护 `save/isave.idb.bak`，不再生成它。结果是：干净目录里必红、换个 cwd 也可能红（旧断言是相对路径，写入与断言落在同一目录只是碰巧对上）。改查 `.idb.bak` 后，写入与断言始终同目录，实测在空临时目录里也能 95/95。
- **回归矩阵两条目录门禁改指**。原本盯 `demo/demoaudio.impor` 与 `tests/_probe_mix.impor`，随归档改盯 `demo/demognet.impor` 与 `tests/_gnet_loopback.impor`，项数不变（170 项）。
- **门禁实测（cwd = `Big_warehouse\Igame`，解释器入口 `python -m impor run`）**：`_engine_selftest.impor` **95/95**（9.4 s）、`_regression_matrix.impor` **170/170**（1.4 s）、`tests\_gnet_loopback.impor` **9/9**（31.3 s），三道均退出码 0。
- **库契面体检**：`BigLibCheck.ps1 -Lib igame` 全 OK（VERSION / impor.toml / 门面 version() / 双门面镜像 / `~\.impor\pkg` junction / 官方源收录）。顺带修了该脚本在四层重构后全线失效的问题（大库已搬到 `Big_warehouse\`，脚本还按根目录找，六库共报 30 处不一致）。
- **已收录官方源**：`dist\registry` 的 `igame` 条目由 `0.1.0` 换成 `0.9.0`（包 `igame-0.9.0.zip`，42 文件、125.4 KB、sha `ca313e0136c49835a5952c8069af43933480eb31f934e8e6570dd637c01bde66`），`index.txt` / `index.json` / `names.txt` 三份同步。`index.json` 顶层是 `packages` 容器，按块切片修改，diff 实测只有 igame 一处。包描述里的模块数从 32 改到 28，与门面 `modules()` 对齐。
- **已知未尽（不装成已完成）**：`gnet` 壳未退役（分帧 / 多席位仍在 `isession→gnet→inet` 这条链上）；`local_ip()` 仍回落 `127.0.0.1`（缺 hostent 裸内存读原语），跨机实机联调没做。

## 0.1.0（2026-12-31）

- **`import Igame` 的含义改了**。`__pkg__.impor` 原来是 `import launcher; launcher.play()` —— 一 import 就开游戏大厅，等于产品层吃掉了库层：任何想拿引擎的调用方都会被拉进 GUI。现在 `__pkg__.impor` 与新增的 `Igame.impor` 都是库门面（`version()` / `modules()` / `hosts()`）。
  游戏大厅仍然进得去：`launcher.impor` 与 `玩《游戏大厅》.bat` 走的是原来那条路，产品入口没丢。
- 补 `VERSION` 文件（0.1.0），`impor.toml` 补 `description` / `tags`
- `[dependencies]` 首次声明真实消费：`impordb`（isave）、`impornet`（netglue）、`imporml`（train_xq）
- 新增 `install_to_pkg.ps1`：把 `~\.impor\pkg\Igame` 指向 Igame 库根
- 门面**不 import 那 31 个引擎模块**：不带别名的 `import igfx` + `export igfx` 会被自举编译器在 mi_attrs_cls 抛 E1002；带别名虽可编，但会让任何只想拿版本号的调用方都编译整个引擎。引擎模块按名 import（`import igfx` / `import imath` / `import isave`），与 `games\` 里既有写法一致。
- `hosts()` 把 Windows 平台层的三个 dll（`zxwin64.dll` / `zxciv64.dll` / `zxsky64.dll`）列成清单，缺了引擎起不来就能一眼看出缺哪层
- 纳入 `tools\BigLibCheck.ps1` 的体检项

## 0.1.0 之前

引擎 31 个模块（igfx / g3d / imath / gphys / icollide / iaudio / iwav / iscene / isave / isession / inet / gnet …）+ `games\` 下 66 个游戏，历史细节见 `README.md` 与 `依赖收口清单.md`。

## 对外使用须知

装成包、被别人 import 时才会暴露的坑（auto-ns 转发名 E1006、一个文件里同时 import 多库时 X.version() 可能 E1006、impor run 偶发 remove 失败）统一记在 _Docs_and_Reports\六大库契面补齐-20261231.md 第 4 节。
