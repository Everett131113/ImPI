# CImpor 变更记录

CImpor 的门面有三份，**它们必须导出一套同名的十三个通道 + version + channels**：

| 文件 | 谁在读 |
| --- | --- |
| `About_Impor\Impor 5.18.0\cimpor.impor` | 外部 `import cimpor` 真正命中的那一份（语言本体根在搜索链上排在 pkg 之前） |
| `CImpor\CImpor.impor` | 库那一份，带完整说明 |
| `CImpor\__pkg__.impor` | 包管理器认的入口 |

版本号单一来源：`CImpor\VERSION`。校验：

```
powershell -ExecutionPolicy Bypass -File ..\tools\BigLibCheck.ps1 -Lib cimpor
```

## 0.2.0（2027-01-01）

**补四个落盘通道：`mkdir` / `move` / `append` / `size`，通道数 9 → 13。**

为什么补：内建的 `filemkdir` / `filemv` / `fileappend` 失败时走 `rt_abort` → `exit(1)`，外面的 `try/catch` 永远接不到——那正是「崩了不能收尾」。这四个走通道，失败一律 `rt_throw` 抛 `IOError`。`size` 也和 `filesize` 划清界线：后者对不存在的文件返回 0，前者抛错，因为落盘代码靠「0 字节」和「文件不在」分不了，会静默写坏档。

实现落点（五处同步，漏一处就有链路炸）：

- `impor\c_runtime.c`：`rt_cappend` / `rt_cmkdir`（逐级建、已存在算成功、跳过盘符前缀 `C:`）/ `rt_cmv`（`MOVEFILE_REPLACE_EXISTING | MOVEFILE_COPY_ALLOWED`，跨盘自动退化成复制+删除）/ `rt_csize`；`rt_builtin` 按名分派表加 4 行
- `impor\ctrans.py`：`BUILTINS` 加 4 条映射 —— **这条漏了最坑：Python 原生档只报「C backend rejected the generated C」，不给任何线索**
- `impor\cli.py`：`_CIMPOR_CALL_ALIAS` 加 4 条（`mkdir→cmkdir` 等），否则 `cimpor.xxx()` 削不掉前缀、属性调用被 C 后端拒绝
- `impor\builtins.py` + `impor\builtin_manifest.py`：`builtin_cappend` / `cmkdir` / `cmv` / `csize` 实现 + 注册 + 名字集
- `impor\runtime.py`：同名 Python 版四个函数
- 三份门面（本体根 `cimpor.impor`、`CImpor.impor`、`__pkg__.impor`）加 4 个摊平函数与 export，`channels()` 改为 13 项
- `VERSION` / `impor.toml` → `0.2.0`

验证（新探针 `_probe_4ch.impor`，12 项，退出码 = 硬失败数）：

| 链路 | 结果 |
|---|---|
| `imporc run`（tcc 档，根下跑，命中本体门面） | 12 / 12，exit 0 |
| 在 `CImpor` 目录内跑（命中库里那份门面） | 12 / 12，exit 0 |
| 同一份生成的 C 用 gcc -O2 编 | 12 / 12，exit 0，与 tcc 档输出逐字一致 |
| `python -m impor run` 原生档（须先 `cd About_Impor\Impor 5.18.0`） | 12 / 12，exit 0 |

回归没动：`selftest_cimpor.impor` 仍 15 / 15、`demo_cimpor.impor` 仍正常出 `3999998000000`、`bench\failpath_cases.impor`（既有 6 条失败路径）仍 6 / 6。

已知限制（这轮定位出来，没修）：`version()` / `channels()` 在 Python 原生档不可用——Python 侧剥掉 `import cimpor` 却不内联门面，那两个函数在生成的 C 里根本不存在；自举编译器会内联门面，所以同一行在 `imporc` 上照跑。要彻底修，得把两者也做成内建（`cversion` / `cchannels`）。

## 0.1.0（2026-12-31）

- **本体门面补 `version()` / `channels()`**。库那一份早就有，本体那一份没有 —— 而外部 `import cimpor` 命中的恰好是本体那份（`ghome` 根在搜索链上排在 `~/.impor/pkg` 之前），所以从任何外部项目调 `cimpor.version()` 一律 E1006。现在三份都能报版本、都能列出九个通道。
- 补 `CImpor\VERSION`
- 纳入 `tools\BigLibCheck.ps1` 的体检项（三份门面的版本字面量必须一致；**不要求逐字节镜像**，三份的文件头注释本来就不同）

## 为什么不在 `~/.impor/pkg` 里注册 CImpor

注册了也没用：`ghome` 根（`About_Impor\Impor 5.18.0`）在模块搜索链上排在 `~/.impor/pkg` **之前**，而 `cimpor.impor` 就在 ghome 根上，Windows 大小写不敏感 —— 名字永远被它接走。要改这个优先级得动编译器的搜索顺序，不是加个 junction 能解决的。

## 0.1.0 补记（2026-12-31 晚，第一轮回审后）

- **进官方源了**：`cimpor@0.1.0` 作为第 23 个包发布（`dist\registry\cimpor\cimpor-0.1.0.zip`，5 个文件 8.1KB：门面 + VERSION + README + CHANGELOG + toml）。上一轮把它判成「不收录」是错的 —— 遮蔽只发生在「用同一个自带门面的 SDK 跑」时，装进别的工程 `lib\` 或给不含门面的精简 runtime 用时，包里这份就是唯一提供 9 个通道的那份。
- 包里携带的门面**直接用语言本体根那一份** `About_Impor\Impor 5.18.0\cimpor.impor`（它就是外部 `import cimpor` 真正命中的文件），落进包时名字改成精确的小写 `cimpor.impor`。`CImpor\CImpor.impor` 是同一套名字的目录内副本，不进包。
- `impor.toml` 的 `entry` 从 `__pkg__.impor` 改成 `cimpor.impor`：pkg 管理器把 `__pkg__.impor` 当入口时在 5.17 里会解析成空表（E1006），这也是安装后 `version()` 拿不到的一个潜在来源。
- 仍然**不注册到 `~/.impor/pkg`**：`ghome` 根排在 pkg 之前，注册了也永远命中本体那份，属于设计选择，不是遗漏。
- `tools\BigLibCheck.ps1` 里它的「源」一栏已从「不收录」改成「已收录」，`-Import` 全绿。