# CImpor —— Impor 的第六个大库

> **最低本体版本 5.18.16-beta** —— 同目录 `MIN_IMPOR` 写死了这条，`tools\BigLibCheck.ps1` 会拿本体 VERSION 比；低于它没验过

**Impor 的语法，C 的脚底。**

脚本顶层写一行 `import cimpor`，执行引擎就从 IR 解释器换成 CImpor：整段代码编成原生 C 产物直接跑，13 个通道直接落到 CRT / Win32，不经 Python、不经任何中间层。

## 它是什么 / 不是什么

| 是 | 不是 |
|---|---|
| Impor 的执行引擎换挡指令 | 另起一套解释器 |
| 编成原生产物直接跑 | 调 C 编译器当外挂的包装脚本 |
| 承接不了就报编译错误 | 悄悄退回解释器 |

两个契约（写在 `impor/cli.py` 的 `_cimpor_switch` 里，别改回去）：

1. **切换不受 `IMPOR_RUN_NATIVE=0` 影响** —— 写了 `import cimpor` 就一定走原生。
2. **绝不静默回退** —— 脚本落在 C 后端子集之外时，直接报编译错误并返回退出码 2。回退等于"切换"没发生，却让人以为在跑原生代码。

## 用法

```impor
import cimpor

print(cimpor.getcwd())
print(cimpor.env("OS"))
print(cimpor.read("a.txt"))
```

两条链路都能跑（输出逐字一致）：

```
:: 自举编译器链路（在 Impor_Master_Files 根下）
About_Impor\Impor 5.18.0\impor\imporc.exe run CImpor\demo_cimpor.impor

:: Python 链路
cd "About_Impor\Impor 5.18.0"
python -m impor run ..\..\CImpor\demo_cimpor.impor
```

写 `import cimpor` 之后，`impor run` 会打一行切换提示；设 `IMPOR_CIMPOR_QUIET=1` 可静音。

## 十三个通道

| 通道 | 返回 | 说明 |
|---|---|---|
| `cimpor.system(cmd)` | 整数 | 跑系统命令，返回退出码 |
| `cimpor.env(name)` | 字符串 | 读环境变量，没有则空串 |
| `cimpor.getcwd()` | 字符串 | 当前工作目录 |
| `cimpor.setcwd(path)` | 布尔 | 切换工作目录 |
| `cimpor.exists(path)` | 布尔 | 路径是否存在 |
| `cimpor.read(path)` | 字符串 | 整份读成字符串（UTF-8） |
| `cimpor.write(path, text)` | 整数 | 写文件，返回写入字节数 |
| `cimpor.dirs(path)` | 数组 | 目录项名字（不排序） |
| `cimpor.mkdir(path)` | 布尔 | 建目录（逐级建，已存在算成功）；失败抛 `IOError` |
| `cimpor.move(old, new)` | 布尔 | 移动/重命名，覆盖已存在目标，跨盘自动退化；失败抛 `IOError` |
| `cimpor.append(path, text)` | 整数 | 追加写入，返回**新增**字节数；失败抛 `IOError` |
| `cimpor.size(path)` | 整数 | 文件字节数；不存在抛 `IOError`（不是返回 0） |
| `cimpor.exit(n)` | — | 立即结束进程（削前缀后直接命中内建 `exit`） |

后四个（`mkdir` / `move` / `append` / `size`）于 2027-01-01 补，专门对着内建那条坑来：内建 `filemkdir` / `filemv` / `fileappend` 失败时走 `rt_abort` → `exit(1)`，外面的 `try/catch` **永远接不到**；通道版一律 `rt_throw` 抛 `IOError`，能 `catch`。`size` 也刻意和 `filesize` 不同：`filesize` 对不存在的文件返回 0，`size` 抛错——落盘代码靠"0 字节"和"文件不在"分不了，会静默写坏档。

解释器侧在 `impor/builtins.py` 的 `builtin_c*` 里用 `os` 直调；C 侧在 `impor/c_runtime.c` 的 `rt_c*` 里用 CRT / Win32。两边同名、同参、同返回。

**加一个通道要同步五处**（2027-01-01 补四个通道时逐处踩过，漏一处就在某条链上炸）：

| 文件 | 改什么 | 漏了会怎样 |
|---|---|---|
| `impor\c_runtime.c` | `rt_c*` 实现 + `rt_builtin` 按名分派表 | 自举链产物里"名字没有实现"，链接期或运行期炸 |
| `impor\ctrans.py` | `BUILTINS` 里 `"cxxx": "rt_cxxx"` | Python 原生档报「C backend rejected the generated C」，一行有用信息都不给 |
| `impor\cli.py` | `_CIMPOR_CALL_ALIAS` 里 `"xxx": "cxxx"` | `cimpor.xxx()` 削不掉前缀，属性调用被 C 后端拒绝 |
| `impor\builtins.py` + `impor\builtin_manifest.py` | `builtin_cxxx` 实现 + 注册 + 名字集 | 解释器档(NameError / 名字未定义) |
| `impor\runtime.py` | 同名 Python 函数 | 另一套 VM 目标下缺失 |

**Python 宿主链必须在 `About_Impor\Impor 5.18.0` 目录下跑**（`cd` 进去再 `python -m impor run ..\..\CImpor\xxx.impor`）。在别处跑，它按相对路径找不到 `impor\c_runtime.c` 模板，会退化成纯解释器，于是 `csystem` / `cwrite` / `cmkdir` 一律 `NameError`——看上去像通道没实现，其实是没换挡。

Windows 上路径一律走 W 系 API + UTF-8↔UTF-16 转码（`GetCurrentDirectoryW` / `GetFileAttributesW` / `SetCurrentDirectoryW` / `FindFirstFileW`），中文目录不会被打成 `Impor????`。

## 实测（2026-12-31，本机 Ryzen 5 7520U / Windows 11；控制台 CPython 3.11.5）

脚本内 `clock()` 计时，避开进程启动底噪；大负载才拉得开 clock 的毫秒分辨率：

| 负载 | IR 解释器 | CImpor 原生 | CPython 3.11 | 对解释器 | 对 CPython |
|---|---|---|---|---|---|
| 8000 万次整数循环（字面量上界） | 约 820 s（100 万 10.24 s 同比例外推） | **37 ms**（0.46 ns/轮） | 16,829 ms | 约 **2 万×** | 约 **450×** |
| 8000 万次整数循环（变量上界） | — | **42 ms**（0.53 ns/轮） | — | — | — |
| 1000 万次函数调用 | — | **178 ms**（17.8 ns/次） | 1,712 ms（171 ns/次） | — | 约 **9.6×** |
| fib(30) 递归（166 万次调用） | — | **22 ms** 净 | 255 ms | — | 约 **11×** |

**别只报一个数**：整数循环快 400 倍以上，是因为循环变量全程留在原生寄存器（`fl_need_wb` 条件回写，不逐圈装箱）；函数调用是 17.8 ns/次，比循环体（0.46 ns/轮）慢近 40 倍，而 CPython 是 171 ns/次——这一段还有约 10 倍空间可挖。fib 只有 11 倍完全是被它拖住：166 万次调用 × 17.8 ns ≈ 30 ms，占了 22 ms 净耗时的全部量级。

**报数必须写口径**（三条，都是实测踩出来的）：

1. 桌面 5.18.16-beta 的 `python -m impor run` **默认就走原生**，不加 `IMPOR_RUN_NATIVE=0` 测出来的"解释器"其实是原生产物，数值会差好几个数量级。
2. 同一个百万次循环，`imporc.exe` 产物（脚本内计时）是 0.0 s（亚毫秒被 clock 抹平），`python -m impor run` 原生路径是 0.008 s —— 两条原生入口速度不同，报数要写明入口；小负载请改用外部计时或把 N 拉大。
3. CPython 版本会变：3.13 的 8000 万循环是 14,554 ms，3.11 是 16,829 ms，别混着比。

## 边界（都不是 bug，是明确的取舍）

- 子集外的语法会让 CImpor 报编译错误而不是回退：跨文件 `import`、属性调用 `a.b()` 等。
  （2027-01-01 复核作废原条目：「嵌套 lambda」与 `map()/filter()` 已实测可用——`add(1)(2)` 出 3、`map(lambda v: v+1, [1,2,3])` 出 `[2, 3, 4]`。）
- **`version()` / `channels()` 在 Python 原生档拿不到**（2027-01-01 实测定位）：Python 侧 `_cimpor_switch` 把顶层的 `import cimpor` 从语句表里剥掉，却不内联门面模块，于是门面里那两个普通函数在生成的 C 里根本不存在，调一次就「C backend rejected」。自举编译器（`imporc`）会内联门面，同一行照跑。要走原生档又想要版本号，直接读 `CImpor\VERSION` 或调内建；要彻底修，得把 `version` / `channels` 也做成内建（`cversion` / `cchannels`），那是另一件事。
- `--smoke`（解释器的冒烟模式）与 `import cimpor` 互斥，同时用会报用法错误。
- `--max-*`（稳定模式的语句计量）与 `import cimpor` 互斥，同样报用法错误。
- **辅助函数别叫 `check`**：桌面 5.18.16-beta 的 C 后端里 `check` 是内建名，同名自定义函数会被解析成内建，报 `E1006 模块没有属性 getcwd`。
  （2027-01-01 复核作废原条目：「注释里别写 `cimpor.` + 通道名」已不成立——注释里写 `cimpor.getcwd()` 能正常输出。）
- **Windows 文件名不区分大小写**：本目录的 `CImpor.impor` 在"脚本目录优先"的模块搜索里会被当成 `cimpor.impor` 命中。所以它必须和门面导出同一套通道名，否则在本目录里跑 `import cimpor` 会报错。
- **桌面 5.18.16-beta 的 tcc 档：2026-12-31 已修好**。原根因不在 `rt_cdirs`（那条更早就修了），而在 `bootstrap\imporc.impor` 的整数快路径**无条件**生成 GNU 语句表达式 `({ … })` 与 `__builtin_add_overflow`（8 处：5207 / 5209 / 5457 / 5468 / 6324 / 6326 / 6333 / 6335），tcc 全不认。现统一改为调用 runtime 里既有的 `static inline rt_ck_add / rt_ck_sub`（`c_runtime.c` 2674 行起，边界判断与报错文案完全一致），重建 imporc 后新生成的 C 里 `__builtin_add|sub|mul_overflow` 计数为 **0**。
- **tcc 侧另有两处 msvcrt 缺口**（踩到才发现，不是生成器的错）：`log2` 与 `strtoll/strtoull` 在 msvcrt 里没有 C99 名字的导出，链接期报 `undefined symbol`。已在 `c_runtime.c` 加 `#if defined(__TINYC__)` 分支——`log2` 走 `log(d)/ln2`（与同文件 `h_log2` 同口径）、`strtoll/strtoull` 宏到 `_strtoi64/_strtoui64`（Win64 上同宽同语义），gcc/minGW 分支一个字未动。
- **现状（2026-12-31 收口）**：拆掉临时 gcc 链接后，桌面线在只有 tcc 的机器上 `imporc run` selftest **15/15**、demo 正常出结果（`3999998000000`，exit 0）；selftest 四链全绿（`imporc run` / gcc 产物 / tcc 产物 / `python -m impor run` 各 15/15）；demo 的 gcc 与 tcc 两档输出**逐字一致**、exit 0。gcc -O2 的 8000 万循环 A/B 无退化（107.4 → 106.2 ms，含进程启动，仅用于判退化，不能当绝对值）。

## 真实消费者：ImporDB 的落盘路径（2026-12-31）

CImpor 长期只有自己测自己（`selftest` / `demo` / `bench` 全在本库内）。为回答「它能不能被别的库真正用起来」，把 `ImporDB.impor` 的 `flush()` 三步落盘（写 `.tmp` → 抄 `.bak` → 改名切换）原样搬到 ImporDB 目录下做 A/B 探针：

| 探针 | 做什么 | 结果 |
|---|---|---|
| `ImporDB\_consumer_a_builtin.impor` | 全走内建（fileexists / fileread / filewrite / filemv） | 13 / 13，exit 0 |
| `ImporDB\_consumer_cimpor.impor` | 判存在 / 读 / 写 换成 CImpor 通道，建目录与改名仍用内建 | 13 / 13，exit 0 |
| 两版输出对拍 | 逐行比 | **差异 0 行** |
| `python -m impor run` 跑通道版 | 解释器宿主链 | 打印「已切换执行引擎 → 原生通道」，13 / 13，exit 0 |

四个发现，全部实测：

1. **返回值契约不同**：内建 `filewrite` 返回布尔，通道 `cimpor.write` 返回写入字节数。ImporDB 现在靠 `try filewrite(...)` 判成败，换通道后要改成看返回值或继续 catch。
2. **~~通道缺两个落盘必需的原语~~（2027-01-01 已作废）**：当时 CImpor 没有建目录、没有改名，`filemkdir` / `filemv` 必须继续用内建。现在补了 `mkdir` / `move` / `append` / `size` 四个通道，ImporDB 那三步落盘（写 `.tmp` → 抄 `.bak` → 改名切换）可以全程只走通道，不必再掺内建。
3. **失败能不能被接住，两条路完全不同**：内建 `filewrite` 失败走 `rt_abort` → `exit(1)`，`catch` 永远不执行（`_err_a_builtin.impor`：报错后直接退出，一行 CAUGHT/MISSED 都没打印，退出码 1）；通道 `cimpor.write` 失败抛 `IOError`（`rt_throw`），`catch` 能接住（`_err_b_cimpor.impor` 打印 CAUGHT）。**ImporDB 的 `flush()` 里那段 `try/catch → 退回 direct 模式` 在原生链上一直是装饰，只有换成通道才真正成立。**
4. **tcc 档有一个待定位的崩溃**：`_err_b_cimpor.impor` 在 tcc 产物 + stdout 重定向到文件时崩 `0xC0000005`（exit -1073741819，日志 0 字节）；同一份 C 用 gcc -O2 编出来重定向跑正常 `CAUGHT` / exit 0；不 try 的版本（`_err_d_cimpor_notry.impor`）在 tcc 档重定向也正常报错 exit 1。范围已缩到「tcc 产物的异常展开 + stdout 为文件句柄」，不是门面逻辑、也不是通道实现本身。对照 `_err_c_json.impor`（普通 `json_decode` 抛错 + catch + 重定向）在 tcc 档正常，说明不是 try/catch 通病。

## 目录

```
Impor_Master_Files\
├─ About_Impor\Impor 5.18.0\
│  ├─ cimpor.impor          ← 门面真身：import cimpor 命中的就是这份
│  ├─ impor\c_runtime.c     ← C 侧实现 rt_c*（13 个通道）+ 按名分派表
│  ├─ impor\ctrans.py       ← BUILTINS：内建名 → rt_c* 符号（漏登记就「rejected」）
│  ├─ impor\builtins.py     ← 解释器侧实现 builtin_c*
│  └─ impor\cli.py          ← _cimpor_switch：改 AST + 换引擎 + 拒绝回退
└─ CImpor\                  ← 本库
   ├─ CImpor.impor          ← 库本体（导出同一套通道，见上面的大小写坑）
   ├─ __pkg__.impor          ← 包管理器入口，与 CImpor.impor 内容一致
   ├─ impor.toml
   ├─ demo_cimpor.impor     ← 通道样例 + 200 万循环
   ├─ selftest_cimpor.impor ← 15 项自测，退出码 = 失败项数
   └─ _probe_4ch.impor      ← 落盘四件探针 12 项，退出码 = 硬失败数
```

## 自测

```
About_Impor\Impor 5.18.0\impor\imporc.exe run CImpor\selftest_cimpor.impor
```

应得 `通过 15 / 15    失败 0`，退出码 0。

落盘四件（`mkdir` / `move` / `append` / `size`）单独一份探针，12 项，退出码 = 硬失败数：

```
About_Impor\Impor 5.18.0\impor\imporc.exe run CImpor\_probe_4ch.impor
```

2027-01-01 实测四链全绿、输出逐字一致：`imporc run`（tcc 档）、同一份生成 C 的 gcc -O2 档、在 `CImpor` 目录内跑（命中库里那份门面）、`python -m impor run` 原生档（须先 `cd About_Impor\Impor 5.18.0`），各 **12 / 12**。
