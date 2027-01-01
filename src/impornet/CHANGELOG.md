# ImporNet 变更记录

版本号单一来源：本目录 `VERSION`。改版本必须三处同改（`VERSION` / `impor.toml` 的 `version` / `ImporNet.impor` 里 `version()` 的返回值），改完跑：

```
powershell -ExecutionPolicy Bypass -File ..\tools\BigLibCheck.ps1 -Lib impornet
```

## 1.1.1（2026-12-31）

- **版本口径收口**：`impor.toml` 原来写 0.2.0，门面 `version()` 写 1.1.1，两边对不上；现在统一为 1.1.1，并补 `VERSION` 文件作单源
- `impor.toml` 补 `description` / `tags`，`entry` 从 `__pkg__.impor` 改为 `ImporNet.impor`
- `[dependencies]` 首次声明真实依赖：`impordb = "0.1.1-beta"`（离线队列 `netq` 的积压就落在 ImporDB 里）
- 门面头注释加「版本单一来源 + 校验命令」两行；`__pkg__.impor` 与 `ImporNet.impor` 保持逐字节一致
- 纳入 `tools\BigLibCheck.ps1` 的体检项

## 1.1.1 之前（无独立记录）

1.1.0 加 WebSocket（RFC 6455，自包含 ws2_32 + SHA1 + base64）；1.1.1 加 `queue_open_auto`；0.2.0 起离线队列落盘在 ImporDB。更早的后端自举、直连 HTTP、统一返回形状见 `README.md`。

## 对外使用须知

装成包、被别人 import 时才会暴露的坑（auto-ns 转发名 E1006、一个文件里同时 import 多库时 X.version() 可能 E1006、impor run 偶发 remove 失败）统一记在 _Docs_and_Reports\六大库契面补齐-20261231.md 第 4 节。
