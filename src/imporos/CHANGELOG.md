# ImporOS 变更记录

版本号单一来源：库根 `VERSION`。改版本必须三处同改（`VERSION` / `impor.toml` 的 `version` / `src\ImporOS.impor` 里 `version()` 的返回值），改完跑：

```
powershell -ExecutionPolicy Bypass -File ..\tools\BigLibCheck.ps1 -Lib imporos
```

## 1.6.0（2026-12-31）

- **补上可被外部 import 的门面 `src\ImporOS.impor`**。此前只有 `__pkg__.impor`，而 `import ImporOS` 找的是 `ImporOS.impor`，所以从任意项目 import 一律 E1015；`__pkg__.impor` 里的 `export kernel` 那种「模块当值 re-export」写法自举编译器也过不了（E1002）。两份门面现在内容一致。
- 门面只导出 `os_boot` / `os_boot_rc` / `version` / `modules`，**不再试图导出 22 个子模块**：一是没有别名的 `export <模块>` 编不过，二是导出全部模块意味着任何想拿版本号的调用方都要编译整个内核。子系统改为按名 `import vfs` / `import tui`（装进 pkg 后从任意项目都能找到）。
- 门面函数加 `os_` 前缀，避开「门面函数名与子模块函数同名 → E1006」这条坑（`kernel` 里有 `boot`）。
- 新增 `install_to_pkg.ps1`：把 `~\.impor\pkg\ImporOS` 指向 `ImporOS\src`（库身在 src，门面必须和 kernel/vfs 同目录）
- `impor.toml` 补 `description` / `tags`，`[dependencies]` 声明 `impordb = "0.1.1-beta"`（kpersist 跨开机记忆层落在 ImporDB 上）
- `sandbox_default = true` 保持不动，并在 toml 里写明理由：ImporOS 只碰自己挂载的 root，不放开真实文件系统
- 纳入 `tools\BigLibCheck.ps1` 的体检项

## 待办

- `src\ImporDB.impor` 是 ImporDB 的只读副本（C 后端搜索根只有脚本目录，找不到 pkg），靠 `同步ImporDB.ps1` 手工同步。等 C 后端能按 pkg 目录找模块，就能撤掉这份副本。

## 对外使用须知

装成包、被别人 import 时才会暴露的坑（auto-ns 转发名 E1006、一个文件里同时 import 多库时 X.version() 可能 E1006、impor run 偶发 remove 失败）统一记在 _Docs_and_Reports\六大库契面补齐-20261231.md 第 4 节。
