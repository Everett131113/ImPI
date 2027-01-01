# ImporDB 变更记录

版本号单一来源：本目录 `VERSION`。改版本必须三处同改（`VERSION` / `impor.toml` 的 `version` / `ImporDB.impor` 里 `version()` 的返回值），改完跑：

```
powershell -ExecutionPolicy Bypass -File ..\tools\BigLibCheck.ps1 -Lib impordb
```

## 0.1.1-beta（2026-12-31）

- 补 `VERSION` 文件，把版本号收成单源；此前 `impor.toml` 已是 0.1.1-beta，但门面头注释还写着 0.1.0-beta，自检日志标题也是 0.1.0-beta
- `impor.toml` 补 `description` / `tags`，并把 `entry` 从 `__pkg__.impor` 改为 `ImporDB.impor`（发布规矩：入口必须是一个能被 import 的文件名，`__pkg__.impor` 当入口在 5.17 里会被解析成空表）
- 头注释加「版本单一来源 + 校验命令」两行
- `__pkg__.impor` 与 `ImporDB.impor` 保持逐字节一致；`ImporOS\src\ImporDB.impor` 那份只读副本用 `同步ImporDB.ps1` 重新同步并通过 `-Check`
- 纳入 `tools\BigLibCheck.ps1` 的体检项（版本三处一致 / 镜像一致 / pkg 已注册 / 外部 import 能打出 0.1.1-beta）

## 0.1.0-beta

- 首个可用版本：一库一目录、一表一个 `.idb`、一行一条 JSON，写入走 `.tmp → 改名` 原子切换，坏行计数跳过，读坏才退上一好档 `.bak`
