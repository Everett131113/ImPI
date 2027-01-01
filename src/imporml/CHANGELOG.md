# ImporML 变更记录

库身在 `ImporWorkAI\lib\`（`ImporWorkAI` 是产品线目录名，库名是 ImporML）。

版本号单一来源：`lib\VERSION`。改版本必须三处同改（`lib\VERSION` / `lib\impor.toml` 的 `version` / `lib\imporml.impor` 里 `version()` 的行），改完跑：

```
powershell -ExecutionPolicy Bypass -File ..\..\tools\BigLibCheck.ps1 -Lib imporml
```

## 0.9.0（2026-12-31）

- **首次给这个库定义版本号**。此前 `lib\` 里没有任何版本声明，外部 import 只能"看代码猜"，`ai.version()` 直接 E1006。0.9.0 是这次的起点，不是对历史进度的重新命名 —— 要改直接改 `VERSION`（三处同改）。
- `imporml.impor` / `imporworkai.impor` 末尾加手写段：`version()` 与 `modules()`（14 个子模块名），放在 `// ===== END auto-ns =====` 之后，生成器 `tools\gen_ai_ns.py` 重跑时不会覆盖
- 新增 `lib\impor.toml`（name/version/description/tags/entry=`imporml.impor`）与 `lib\VERSION`
- **故意不放 `lib\__pkg__.impor`**：pkg 目录下 `__pkg__.impor` 的命中优先级高于 `<名>.impor`，放一份「转发」会让本目录里 `import imporml` 指回自己。理由写在 `impor.toml` 注释里
- 旧名镜像 `imporworkai.impor` 与 `imporml.impor` 保持逐字节一致（由 `gen_ai_ns.py` 同步）
- 纳入 `tools\BigLibCheck.ps1` 的体检项

## 已知问题（外部调用转发名会 E1006）

从**别的目录** `import imporml as ai` 之后：

- `ai.version()` / `ai.modules()` ✓
- `ai.core.tensor(...)` / `ai.nn.*` 这种走子模块的 ✓
- `ai.zeros(...)` / `ai.tensor(...)` 这种走 auto-ns 转发名的 ✗ —— 报 `AttributeError: 模块没有属性 imx_imporml_zeros [E1006]`

原因是自举编译器把门面里的转发 def 内联进调用方时，生成的符号名与定义名对不上（多一层 `imx_imporml_` 前缀）。库内目录里跑 demo 不受影响，所以这个坑只在「当包给别人用」时暴露。在编译器修好之前，外部调用请走 `ai.core.xxx` / `ai.nn.xxx` 路径。

## 对外使用须知

装成包、被别人 import 时才会暴露的坑（auto-ns 转发名 E1006、一个文件里同时 import 多库时 X.version() 可能 E1006、impor run 偶发 remove 失败）统一记在 _Docs_and_Reports\六大库契面补齐-20261231.md 第 4 节。
