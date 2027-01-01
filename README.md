# ImPI

**Impor Package Index** —— Impor (I++) 的包仓库。

在线看全部包（带搜索和详情）：**https://everett131113.github.io/ImPI/**

```
impor install impor_httpd
```

装完在任何目录 `import impor_httpd` 就能用。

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

装的包如果自己声明了依赖，会连带装好，递归往下走，已经装上的跳过：

```
impor install igame
已安装 igame 0.9.0
装依赖 impordb 0.1.1-beta
装依赖 impornet 1.1.1
依赖 impordb 已就位（0.1.1-beta）
装依赖 imporml 0.9.0
```

依赖写在包自己的 `impor.toml` 的 `[dependencies]` 里，索引不用管。

## 里面有什么

31 个包（24 个小工具 + 7 个大引擎），全部是能跑起来的东西，不是语法样例。装完都能直接 `import` 调用。

### 服务器与后端

| 包 | 说明 |
|---|---|
| `impor_httpd` | 完整的静态 HTTP 服务器，从 `listen` 到路由到文件，全在 `.impor` 里 |
| `impor_httpbin` | HTTP bin 参考应用，路由与响应构造复用 `std/http` |
| `impor_binhttp` | 用 winsock 裸 `send` 发图片和任意二进制，验证传输层不被 NUL 截断 |
| `impor_registry` | 用 Impor 自己写的包源服务端，把 `index.json` 和归档下载两条协议都实现了 |
| `impor_supervise` | 探活、卡死判定、退避重启、优雅停机，给长跑进程当那根绳 |

### 页面与交互

| 包 | 说明 |
|---|---|
| `impor_browser_dom` | 从 Impor 读回页面 DOM 状态，并持续接收页面事件 |
| `impor_wasm_dom` | 由 `.impor` 直接生成带 import 节的 WASM，能进出 DOM |
| `impor_frontend` | 状态写 localStorage 并在启动时恢复，多输入框批量读回 |
| `impor_todo` | 表单提交、列表渲染、局部刷新、删除同步的完整闭环 |
| `impor_ui` | UI 组件演示，控件与布局怎么摆 |

### 构建与工具

| 包 | 说明 |
|---|---|
| `impor_ssg` | 把 `content/*.md` 加模板渲染成 `_site/*.html` 的静态站点生成器 |
| `impor_studio` | 一个 exe 里跑完数据库、聚合和网页，双击就能用 |
| `impor_action` | 扫描目录里的 `.impor` 统计行数，编译成独立 exe 当 CI 检查 |
| `impor_bench` | 基准与压测脚本组，量语言和运行时的真实耗时 |

### 数据与报表

| 包 | 说明 |
|---|---|
| `impor_sqlite_report` | CSV → SQLite（Windows 自带 `winsqlite3.dll`）→ 按区域聚合 → HTML 报表 |
| `inspection_report` | 读 CSV 检测数据生成单文件 HTML 报告，可直接打印成 PDF |
| `device_log_cleaner` | 把 PLC / HMI / 变频器各不相同的日志统一成可排序、可过滤的 CSV |
| `site_checklist` | 逐项引导填写、自动判定合格与否、出可签字打印的 HTML 记录 |

### 工业现场

| 包 | 说明 |
|---|---|
| `modbus_poll` | 连一台 Modbus TCP 设备读寄存器，打印成表并存 CSV |

### 日常与游戏

| 包 | 说明 |
|---|---|
| `impor_focus` | 25 分钟专注 + 5 分钟休息的计时器，作者每天真在用 |
| `game_2048` | 终端版 2048，含合并、移动与随机生成 |
| `guess` | 猜数字，验证输入输出与分支循环 |
| `snake` | 终端版贪吃蛇，含撞墙判定与计分 |

### 拿来当库用

| 包 | 说明 |
|---|---|
| `calc` | 四则运算 + 幂，最小的「能装、能 import、能被别人用」范例 |
| `textdiff` | 行级文本对比，输出与 `git diff` 同格式 unified diff，带增删统计和相似度 |

### 大引擎

跟语言本体同级的一级库，自己带 `impor.toml`，也能被别的包当依赖。

| 包 | 说明 |
|---|---|
| `cimpor` | 执行引擎换挡：`import` 之后整段代码编译成原生 C 产物直接跑，16 个通道落到 CRT / Win32 |
| `igame` | 游戏引擎：图形 / 数学 / 物理 / 音频 / 场景 / 存档 / 联机 28 个模块 |
| `impe` | PE 生成后端：把机器码直接写成 PE32+，带栈帧 / 局部变量 / 四则 / 地板除 |
| `impordb` | 数据层：一库一个目录，一表一个 `.idb`，一行一条 JSON |
| `imporml` | 用 Impor 写的迷你 ML 框架：张量 / 自动求导 / 层 / 优化器 / 训练循环 / 模型导出 |
| `impornet` | 网络层：后端起举、统一返回形状、失败可见；含直连 HTTP、WebSocket 客户端与服务端 |
| `imporos` | 内核层：引导、VFS、进程、系统调用、TUI/GUI、持久化 |

## 仓库结构

```
index.json                        全部包的名单
src/<包名>/                       源码镜像，网页上直接读，不用解压
<包名>-<版本>.zip                 包本体，impor install 下载的就是它
tools/submit.py                   投稿工具
.github/scripts/verify_index.py   校验器，本地也能跑
```

`src/` 里的代码和 zip 里的逐字节一致，校验器会比对。审核看的是 `src/`，实际执行的是 zip，两边不可能对不上——想塞私货，改一边就露馅。

## 审核标准

每个包按三问过：

1. **解决什么问题** —— `description` 里一句话写不出，说明这个包不该存在。
2. **别人怎么用** —— README 里有一段能直接粘过去跑的示例。
3. **哪里验证过** —— 跑过什么输入、得出什么结果，不是「应该能跑」。

三问缺一条就打回，驳回时写「缺第 2 条」，不写「太简陋」。投稿工具会先卡住前两条，省一轮来回。

## 索引长什么样

`index.json` 是全部包的名单，每个 `<包名>-<版本>.zip` 是包本体。一个版本条目：

```json
{
  "url": "impor_httpd-1.0.0.zip",
  "sha256": "72806c32...",
  "description": "从 listen 到路由到静态文件的完整 HTTP 服务器",
  "entry": "server.impor",
  "module": "impor_httpd"
}
```

`description` / `entry` / `module` 是给人看和给页面渲染用的，`pkgmgr` 安装时只读 `url` 和 `sha256`，多出来的字段不影响安装。

## 想投自己的包

**贴上来就算发布**，和 PyPI 一样：

1. [开一个投包 Issue](../../issues/new/choose)，把 `包名-版本.zip` 拖进去，填四栏
2. 发出去这个 Issue，GitHub Actions 会自动跑校验：越界文件、`impor.toml` 字段、包名版本一致性、包自检、版本是否已存在、确定性重打包、生成 `src/` 镜像
3. 通过就直接进主干——几秒后 `impor install 你的包名` 就能装，网页上立刻出现

没有人工排队。第一次投稿的人会先走一次 PR 让我看一眼作者，之后再投就是直发——这是 PyPI 的账号信任模型，不是不设防：ImPI 目前没有恶意代码扫描和事后封禁能力，所以陌生人的第一份代码先确认一次。

会 git 的话也可以走本地路径：`python tools/submit.py <你的包目录> --repo <clone 下来的目录>`，然后开 PR。

`submit.py` 会顺手把源码展开到 `src/<包名>/`，所以 PR 里审核者看到的是一行行代码，不是一个打不开的 zip。

## 规则

装上就能在任何目录 `import`，等于在别人电脑上执行代码。所以每个包都过自动校验：入口能 import、越界文件为零、版本号不重复、`description` 写清楚是干什么的。发现恶意包会被整包下架并封禁作者。

MIT License
