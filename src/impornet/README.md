# ImporNet · 网络能力的统一入口（第四大库）

> **最低本体版本 5.18.16-beta** —— 同目录 `MIN_IMPOR` 写死了这条，`tools\BigLibCheck.ps1` 会拿本体 VERSION 比；低于它没验过

> 版本 1.1.0 ｜ 与语言本体同级的一级库（根目录同辈）｜ 不实现协议，只负责让协议**可用**

## 一句话定位

ImporNet 不是第十三份 HTTP 实现。协议层早就写在语言本体里了（`impor/std/socket`、
`httpd`、`http`），ImporNet 负责的是 std 没人负责的三件事：**后端自举、统一返回形状、
失败可见**。另有一条自己的直连通道：**不依赖任何 DLL 的原始 TCP**，给本机/内网和回环
测试用（不吃系统代理，也不依赖 WinHTTP 会话）。

## 它为什么存在（实测依据，不是设计口号）

在总仓里按 `import std.` 扫了 apps、examples、Igame、ImporWorkAI、ImporOS 共 293 个
`.impor` 文件，只有 **5 个文件**引用了 std，且只用到 `std.process`（3 次）和
`std.text`（2 次）。82 个 std 模块里，网络那几个从来没被真正当库用过。

原因在这一行：

```
C:\Users\41482\AppData\Local\Programs\Impor\   只有 bin\ 和 runtime\
```

**已安装的运行时里没有 `bindings\*.dll`**。于是：

| 能力 | 缺失时的实际表现 | 是否报错 |
| --- | --- | --- |
| `std.http` 客户端 | 静默退到 `curl` 子进程 | 不报 |
| `std.socket` 服务端 | `ready()` 为 false，`serve()` 返回 0 | 只打印一行 |
| `sock.bytelen("中文")` | 退化成字符数，返回 2 而不是 6 | 不报（`Content-Length` 因此算错） |

`std.httpd` 的 28 项端到端验收在仓库里是通过的，但在**装好的 runtime 上跑不起来**——
因为那份 DLL 只在 `About_Impor\Impor 5.18.0\bindings\` 里，没随安装包发出去。

## 两条客户端通道（关键设计）

| 通道 | 模块 | 依赖 | 能力 | 适用 |
| --- | --- | --- | --- | --- |
| 系统栈 | `client` | `impor_bind_http.dll`（WinHTTP） | http + **https**、域名、重定向、TLS 校验 | 外网 API |
| 直连 | `direct` | **无**（ffi 直连 `ws2_32.dll`） | http、点分 IP、不经过任何代理 | 本机/内网、回环测试 |

WinHTTP 走系统代理设置，装了代理类软件的机器上自动探测不一定放行 `127.0.0.1`，那类
环境里回环自测走 `direct`。反过来，`direct` 没有 TLS、不做 DNS，外网还得走 `client`。
（本机 2026-12-27 实测没有代理：`netsh winhttp show proxy` = Direct access、
注册表 `ProxyEnable=0`、`http_proxy` 为空——`client` 直连回环是通的。）

## 安装：放在哪才算「大库」

**注意：`import <名>` 的搜索根里没有 `lib\`。** 自举编译器 `mi_read_module` 的顺序是
脚本目录 → cwd → `cwd\impor\` → `..\impor\` → `exe目录\impor\` → `ghome\impor\` →
`ghome\lib\`（stdlib 专用）→ `ghome\` → `impor_modules\` → **`~/.impor/pkg\`** → `lib\`。

实测：从 `%TEMP%` 里 `import argkit`（装在 `Impor 5.18.0\lib\argkit`）也是 E1015，
把本库 junction 到 `Impor 5.18.0\lib\ImporNet` 同样 E1015。**对任意项目生效的全局落点只有
`%USERPROFILE%\.impor\pkg\`**（以及项目内 `impor_modules\`）。

```powershell
pwsh -File install_to_pkg.ps1          # 建 junction → %USERPROFILE%\.impor\pkg\ImporNet
pwsh -File install_to_pkg.ps1 -Copy    # 改成复制
pwsh -File install_to_pkg.ps1 -Remove
```

消费者项目还要自带 `.impor\ffi_allow.json`（照抄 `ffi_allow.example.json`），
否则编译期直接 E1099「不在 FFI 允许清单内」，跟路径对不对无关。

## 结构

```
ImporNet\
  impor.toml               项目声明
  __pkg__.impor            门面（pkg 管理器/目录形态认这个）
  ImporNet.impor           门面（`import ImporNet` 认 lib\<名>\<名>.impor 形态）
                           两个文件内容必须一致，见「踩坑 6」
  backend.impor            DLL 定位与配置：ensure/report/describe/healthy/set_dlls
  client.impor             系统栈客户端：fetch/get/post_json/put_json/retry/text
  direct.impor             直连客户端：parse_url/byte_len/request/get/post/post_json（零 DLL）
  srv.impor                app/get/post/mw_add/logging/cors/recover/start/halt/json_body/ok_json
                           （0.2.0 前叫 server.impor；`def use` 是保留字，见踩坑 7）
  netq.impor               离线队列：enqueue/enqueue_json/queued/size/drain/clear_all/info
                           落盘在 ImporDB（本库的第一个库依赖），见「离线队列」
  _consumer.impor          外部消费者样例（可在任意目录跑）
  _selftest_queue.impor    离线队列自测（15/15）
  _queue_demo.impor        离线队列闭环：失败留 → 恢复后发出 → 行消失
  _netserver.impor         自测服务端（18080）
  _selftest_direct.impor   直连契约自测（10/10）
  _selftest.impor          系统栈契约自测（14/14，需先起 _netserver__run.exe）
  _hello.impor             示例服务（8081）
  ws.impor                 WebSocket 客户端 + 服务端（1.1.0 新增，零 C 绑定，只用 ws2_32）
  _wsserver.py             对照用的 Python 最小 WS 回显服务（9001，仅自测用）
  _ws_echo.impor           纯 Impor 的 WS 回显服务（9002，阻塞式单线程）
  _selftest_ws.impor       客户端对 Python 服务端自测（12/12）
  _selftest_wssrv.impor    客户端对纯 Impor 服务端自测（12/12）
  _selftest_facade.impor   门面通路自测（import ImporNet as net → net.ws_*）
  _ws_load_server.impor    压测服务端（9003，4 worker / backlog 64 / idle 2000ms）
  _ws_overflow_server.impor 过载观察服务端（9004，1 worker / backlog 2 / idle 800ms）
  _selftest_wsload.impor   并发压测客户端（800 帧 + 100 二进制 + 过载观察）
  _t_conn.impor            探针：建连接耗时（单 worker 对比）
  _t_accept.impor          探针：accept_key(sha1+base64) 与 FFI 字节操作的单项耗时
  install_to_pkg.ps1       装到全局包缓存
  ffi_allow.example.json   消费者要抄的 FFI 清单
  .impor\ffi_allow.json    本库自测用的清单
  bindings\                随库自带两个 DLL：socket 10.7 KB、http 122 KB
```

## 用法

门面只导出**函数**（不 re-export 模块对象，原因见踩坑 5），名字带前缀避免与子模块同名（踩坑 6）：

```impor
import ImporNet as net

def main() {
    net.boot()                                   // 自举后端 → 幂等
    print(net.backend_desc())                    // 人读状态，缺哪层说清楚
    print(to_str(net.backend_ok()))               // 两层都就绪？

    var r = net.http_get("https://example.com/")          // 系统栈，支持 https
    var l = net.direct_post("http://127.0.0.1:8080/echo", {"a": 1})  // 直连，不吃代理
    var n = net.direct_get("http://127.0.0.1:8080/no-such")          // 404 也是正常返回
    print(to_str(net.url_parse("http://h:1/a?b=1")["port"]))
    print(to_str(net.bytes_of("中文")))            // 6，不是 2
    return 0
}

main()
```

| 门面函数 | 转发到 | 说明 |
| --- | --- | --- |
| `version()` | — | `"1.1.1"` |
| `boot()` | `backend.ensure()` | 自举，返回报告 |
| `backend_desc()` / `backend_ok()` / `backend_report()` | `backend.*` | 状态三连 |
| `http_get(url)` / `http_post(url, data)` | `client.get/post_json` | WinHTTP，可 https |
| `direct_get(url)` / `direct_post(url, data)` | `direct.get/post_json` | 零 DLL，明文 |
| `url_parse(url)` / `bytes_of(s)` | `direct.*` | 纯函数，不联网 |
| `queue_open(dir)` | `netq.open_q` | 打开队列库（默认 `netqueue/`） |
| `queue_put(m, url, hdr, body)` / `queue_put_json(url, v)` | `netq.enqueue*` | 入队，返回 id |
| `queue_list()` / `queue_size()` / `queue_info()` | `netq.*` | 看队列 |
| `queue_drain(limit)` | `netq.drain` | 补发；limit 限"尝试"条数 |
| `queue_open_auto(dir, limit)` | `netq.open_q_auto` | 打开并**立刻**补发一次（1.1.1；启动时想联网就发用这个） |
| `queue_clear()` | `netq.clear_all` | 全丢 |
| `http_get_q(url)` / `http_post_q(url, data)` | `client.* + netq.enqueue` | 直发，失败自动入队 |
| `ws_connect(url)` / `ws_recv(h)` | `ws.connect/recv` | WebSocket 握手与收消息 |
| `ws_send(h, t)` / `ws_send_bin(h, [..])` / `ws_close(h)` | `ws.send_text/send_bin/close_conn` | 发文本 / 发字节 / 关闭 |
| `ws_serve(host, port, workers, handler)` | `ws.serve` | 起 WS 服务（阻塞，workers ≤ 8） |

要用服务端就 `import srv`（同目录裸 import 即可，`srv.app()/get()/mw_add()/start()` 一比一转发 `std.httpd`）。

### 离线队列（0.2.0 新增）

`client.retry()` 重试完就丢 —— 断网时那条请求凭空消失。`netq` 把"要发但没发出去"的请求写进 ImporDB 的 `net_queue` 表，进程关了也不丢，下次能连上再补发。

```impor
import ImporNet as net

net.queue_open("netqueue")          // 库文件：netqueue/net_queue.idb
var r = net.http_get_q("https://api.example.com/sync")   // 直发；失败自动入队
// …之后某次启动：
print(to_str(net.queue_drain(0)))   // {"sent":1,"tried":1,"left":0,"total":1}
```

1.1.1 加了一个显式开关：`net.queue_open_auto("netqueue", 0)` —— 打开队列并**立刻**补发一次，
返回 `{"opened":…, "drain":{sent,tried,left,total}}`。**不设成默认**：库不替调用方决定
什么时候联网（刚开机、在地铁里、用户正在付钱，都不该突然发请求）。实测 4/4（`_t_qauto.impor`）。

边界（故意不扩）：只存一次性文本请求（method/url/headers/body），不存流式/二进制；不做定时唤醒，什么时候补发由调用方定；失败只累计 `tries` 和 `last` 原因，不自动放弃。

实测闭环（`_queue_demo.impor`，2026-12-27）：

```
第一次 drain：{"sent":0,"tried":1,"left":1,"total":1}
失败后仍留 1 条，last=发送失败（12029）   ← 目标端口没人听
第二次 drain：{"sent":1,"tried":1,"left":0,"total":1}   ← 服务端起来后补发成功
成功后剩 0 条
```

### WebSocket（1.1.0 新增）

RFC 6455 的客户端和服务端都在 `ws.impor` 一个文件里，**零 C 绑定、零外部依赖**——直接用 `ws2_32.dll` 的 socket/connect/bind/listen/accept/send/recv，SHA1 和 base64 自带（`std` 只有 sha256，握手只认 SHA1）。

```impor
import ws

// 客户端
var h = ws.connect("ws://127.0.0.1:9002/chat")
if !h["ok"] { print(h["error"]) }
ws.send_text(h, "你好")
var m = ws.recv(h)          // {"op":1,"text":"回声：你好","bytes":[…],"code":0,"closed":false}
ws.close_conn(h)

// 服务端（阻塞式；workers 上限 8）
def echo(h, m) {
    ws.send_text(h, m["text"])
    return true              // 返回 false 就结束这条连接
}
ws.serve("127.0.0.1", 9002, 1, echo)
```

| 能力 | 状态 |
| --- | --- |
| 握手（校验 `Sec-WebSocket-Accept`） | 通 |
| 文本帧 / 二进制帧收发 | 通 |
| 3 档长度（7 位 / 16 位 / 64 位） | 通 |
| 客户端掩码 / 服务端不掩码 | 通 |
| ping→自动回 pong、close 带状态码 | 通 |
| 分片 continuation 重组 | 通 |
| 并发服务（`workers` 个线程，各自 accept） | 通（4 worker × 4 连接，800/800 帧正确） |
| 连接排队与闲置踢出 | 走内核 `backlog`，用户态不拒；`idle_ms` 超时关连接 |

边界（写清楚，别让调用方猜）：只做 `ws://`，没有 TLS 所以没有 `wss://`；host 必须是点分 IP 字面量（不做 DNS）；二进制帧的 `text` 字段恒为空串——**不能拿 `text` 读二进制**（早期版本硬解会抛 E1005，踩坑 15）。

### 返回形状（两条通道一致）

| 字段 | 含义 |
| --- | --- |
| `ok` | 2xx / 3xx 为 true |
| `status` | HTTP 状态码，0 = 根本没拿到响应 |
| `body` | 响应体文本 |
| `json` | 2xx 时自动解析，失败为 nil |
| `error` | 后端错误文本（空 = 无错） |
| `ms` | 往返耗时（口径见已知问题 6） |
| `backend` | true = 真拿到后端 |

## 验收结果（2026-12-27 本机实测）

**A. 外部消费者全通（库能成立的关键一条）**

从 `%TEMP%\impornet_probe\`（与库无任何目录关系，靠 `~/.impor/pkg` 解析）跑：

| 用例 | 结果 |
| --- | --- |
| `import ImporNet as net` | 编译通过（此前 E1015，根因见「安装」） |
| `net.version()` | `1.1.0` |
| `net.boot()` | `http=True`、`socket=True`，两个 DLL 从 `<pkg>\ImporNet\bindings\` 真加载 |
| `net.direct_get("…:18080/")` | `ok=True status=200 len=29` |
| `net.direct_get("…/nope")` | `status=404` |
| `net.direct_post("…/echo", {"b":"中文"})` | 200，`{"got":{"b":"中文"},"path":"/echo","method":"POST"}` |
| `net.url_parse` / `net.bytes_of("中文")` | `127.0.0.1 / 8080 / /a/b?c=1`、`6` |

**B. 直连后端契约：10 / 10 通过**（GET 200、POST 中文回显、查询串、404、死端口 status=0 不崩）

**C. 系统栈（`client` + WinHTTP 绑定）契约：14 / 14 通过**（2026-12-27 修完踩坑 12、13 后）
——先起 `_netserver__run.exe`（监听 18080），再跑 `_selftest.impor`：
GET / 200、POST /echo 200 且中文回显、/ok 200、`/form?q=hello&name=x` 整包与单值都对、未注册路由 404。

**D. 离线队列：15 / 15 通过**，闭环见「离线队列」一节。

**E. WebSocket：客户端 12/12、服务端 12/12 通过**（2026-12-27）

| 对端 | 用例 | 结果 |
| --- | --- | --- |
| Python 最小服务（`_wsserver.py` 9001） | 握手、文本回显、二进制 6 字节、300 字长消息、ping→pong、close | 12/12 |
| 纯 Impor 服务（`_ws_echo.impor` 9002） | 同上 + 客户端自算 accept 与响应头一致 + 断线后再连一条 | 12/12 |

解释器路径（`IMPOR_RUN_NATIVE=0`）与默认（原生）路径各跑一遍，都是 12/12；服务端进程零报错。

**F. 并发压测：900 帧全对、零错误**（2026-12-27，`_ws_load_server.impor` 9003 四 worker + `_selftest_wsload.impor`）

| 指标 | 实测值 | 说明 |
| --- | --- | --- |
| 单条连接握手 | 153–250 ms | 主要花在纯 Impor 的 SHA1（见已知问题 9） |
| 4 条连接连着建 | 累计 756 ms | 优化前 2723 ms（当时逐字节收响应头 + `pow2` 循环） |
| 往返 | 800 / 800 帧内容正确，0 错 | 4 连接 × 200 轮，每轮 4 条轮流发 |
| 吞吐 | 133 次/秒，最慢单次 14 ms | 客户端是**单线程串行轮转**，不是并发客户端 |
| 二进制 | 100 次 / 454 ms（4.5 ms 一次） | 5 字节二进制帧 |
| 过载观察（9004：1 worker / backlog 2 / idle 800 ms） | 4 条连接全部握手成功 | 本机 `backlog=2` 没把第 3/4 条拒掉，内核仍在排队接纳 |

自己复跑：先起 `_ws_load_server.impor`（9003）、`_ws_overflow_server.impor`（9004），再 `impor run _selftest_wsload.impor`。

**G. 后端一致性契约：20 / 20 通过**（2026-12-27，1.1.1）

`_selftest_contract.impor`：**同一组请求分别走 `client`（WinHTTP）与 `direct`（零 DLL）**，
比 status 与 body **逐字节**，不是比长度、不是比包含。

| 组 | 断言 | 结果 |
| --- | --- | --- |
| GET /、GET /ok、GET /form?q=hello&name=x、GET 未注册 404 | 每组「client 状态正确 + direct 状态正确 + body 逐字节一致」 | 12 / 12 |
| POST /echo `{"b":"中文"}` | 两边 200 且 body 一致（此处能验到 Content-Length 是按字节算的） | 3 / 3 |
| 死端口 18099 | 两边 `status == 0`、`ok == false`、都带 `error`（只比语义，不比错误文案） | 5 / 5 |

解释器路径与原生路径各跑一遍，都是 20/20。这条契约是"一张 API、两个后端"不变成
"两个库用同一个名字"的唯一证据——只有它能把「改了 A 没改 B」当场抓住。

## 已知问题（写清楚，不装没这回事）

1. **`client` 在装了代理类软件的机器上可能把回环也送进代理**：WinHTTP 走系统代理设置，
   自动探测对 `127.0.0.1` 不一定放行，那类环境用 `direct`。**本机不是这种情况**——
   2026-12-27 实测 `netsh winhttp show proxy` 为 Direct access、`ProxyEnable=0`、环境变量为空，
   `client` 直连回环是通的。早先记的「被代理卡死」是误诊，真凶是踩坑 12、13，
   `_selftest.impor` 现在是 14/14。
2. **无 TLS 服务端**：`std.httpd` 只跑明文，要 https 得前置 nginx 反代。
3. **二进制响应发不出去**：Impor 字符串装不下 NUL，图片/压缩包会被截断（两条通道都一样）。
4. **`direct` 不支持域名与 https**：只吃点分 IP + 明文 http。
5. **单进程 8 监听 / 64 连接**（绑定层上限）。
6. **`ms` 字段量级失真**：`std.time.ms()` 底层 `clock()` 实际返回秒，回环一次会打印成
   `0.04` 这种数。字段保留，但别拿它做性能结论。
7. **WS 不能挂在 `std.httpd` 的同一个端口上**：`std.httpd` 走 `std.socket` → `impor_bind_socket.dll`，
   `accept` 交回来的是 DLL 内部的槽位号（1..64）而不是真 `SOCKET`，Impor 层拿不到句柄，
   做不了「读到头 → 101 → 把同一条连接交给 WS」的切换。所以 WS 服务端在 `ws.impor` 里独立监听
   一个端口（`std.socket.recv` 又只交 UTF-8 文本，二进制帧在那边本来也活不下去）。
   要共端口得给绑定层加 `impor_socket_raw(conn)` 与字节级 recv/send。
8. **解释器下 `thread_spawn` 不适合并发跑业务代码**：`std.thread` 自己注明"裸并发改同一容器
   属于未定义行为"，实测同一进程里一边 `thr.spawn` 起 accept 循环、一边主线程跑客户端，
   会在堆上崩掉（退出码 0xC0000374）。所以 `ws.serve_async` 只用于同进程快速自测，
   自测正式跑法是双进程（`_ws_echo.impor` + `_selftest_wssrv.impor`）。
9. **握手慢在纯 Impor 的 SHA1**：`accept_key` 单次 **96 ms**（原生）/ 97 ms（解释器），
   优化前是 242 / 303 ms。`_rotl` 原来每步两次 `pow2()` 循环连乘，改成 2 的幂查表后砍掉 60%；
   剩下的是 Impor 运行时每次基本操作的固定开销（一条 60 字节 key 要跑 2 个 512 位块、160 步压缩）。
   所以**建一条连接约 0.2 s**，服务端每连接只算一次（响应头与 `h["accept"]` 共用，别算两遍）。
   要再快只有把 SHA1 挪到 FFI（`bcrypt.dll` 的 `BCryptHash`），留作后续优化。
10. **`ffi_alloc/ffi_free` 不是线程安全的**：4 线程各 2 万次 alloc/free 直接让进程消失
   （`_t_ffiheap.impor` 可复现，报的还是含糊的 E1099），而 `ffi_call` 本身安全。
   所以多 worker 下每个 worker 必须有自己的 arena（`_make_worker` 里预分配 1 MB），
   热路径一律不碰分配器；4 worker ≈ 4 MB 常驻。
11. **`backlog` 别当成硬上限**：本机 4 条连接连 `backlog=2` 的 1 worker 服务都全握手成功，
   内核仍在排队接纳。想真的拒，只能在用户态判断——而忙着的 worker 根本不在 `accept` 上，
   拿不到排队连接，所以**"超上限就拒绝"做不成**，别在文档里许这个诺。

## 踩坑记录（十九条，都会复发）

1. **同名导出会炸**：模块里 `export def serve` 而它 import 的 `std.httpd` 也有 `serve` 时，
   原生后端把 `web.serve(...)` 误解析成 `imx_server_serve`，报 E1006。
   所以本库用 `start / halt / served_count`，backend 用 `set_dlls` 而不是 `configure`。
2. **原生后端不读 `impor.toml` 的 `module_search_paths`**（自举编译器注释里写明了）。
3. **`ffi_open` 按脚本目录解析，`fileexists` 按进程 cwd 解析**，不一致就「检查通过、加载失败」。
   本库不预检，直接逐个 `configure` 看 `ready()`。
4. **`Content-Length` 必须按字节**：`len()` 是字符数，`{"b":"中文"}` 会算出 14 而实际 18 字节，
   服务端按 14 收就截断，JSON 直接坏。`direct` 里用 `byte_len()` 自己算 UTF-8 字节数。
5. **入口里不能写 `export backend`（模块当值 re-export）**：自举编译器在 `mi_attrs_cls`
   抛 `E1002 TypeError: len 需要字符串、数组或字典`，栈是
   `mi_attrs_cls ← mi_attrs_plus ← mi_bind_module_imports ← mi_expand_imports`。只能导出函数门面。
6. **门面函数名不能与子模块函数同名**：门面里 `def describe(){ return backend.describe() }`
   会被内联成自己调自己，报 `E1006 模块没有属性 imx_ImporNet_describe`。故一律加前缀。
   （附带发现：`pkg` 装的包若含 `__pkg__.impor`，`import <名>` 优先命中它而不是 `<名>.impor`，
   两个入口必须同步，否则改了 A 却加载 B、现象像是「改了没用」。）
7. **库自己找 bindings DLL 不能只靠 `exedir()`**：包被装到 `~/.impor/pkg` 后消费者在别处，
   exedir 指不到库目录。`backend._prefixes()` 已加 `<home>/.impor/pkg/ImporNet/bindings/`、
   `impor_modules/ImporNet/bindings/`、`lib/ImporNet/bindings/` 三个落点。
8. **三级导入曾经直接崩编译器（已修，2026-12-26）**：`脚本 → 包装模块 → 库 → 子模块` 这种四层
   结构会触发 `E1002 len 需要字符串`（栈落在 `mi_attrs_cls ← mi_attrs_plus ← mi_bind_module_imports`），
   真因是自举编译器递归内联时把「主脚本目录」当搜索基准。修在 `bootstrap\imporc.impor`，
   详见 `docs\修复-模块导入与点号改写_20261226.md`。**用旧编译器时，任何库都无法被二次封装。**
9. **`模块.成员` 里的成员名会被错误加前缀（已修）**：模块里 `def connect` 且调用 `inet.connect`
   时，生成 `inet.imx_gnet_connect` → 运行时 E1006。这也是本库门面函数必须避开
   `describe / version / get / post` 这类子模块同名函数的根本原因（修完后不再必须，但保持不变更稳）。
10. **`use` 是保留字，不能当函数名**（2026-12-27 实测）：`def use(a, mw)` 直接
    `E2002 期望ID，得到 'use'`。而 `import server` 时报错位置会串到 import 那一行，
    看着像"模块名 `server` 不合法"，真凶是它内部的 `def use`——所以 `server.impor`
    从 0.1.0 起其实**从来没被解释器 import 成功过**（一直用预编译的 `_netserver__run.exe`
    兜着，没人发现）。已改名 `srv.impor` + `def use → mw_add`。字典键 `"use"` 没问题。
11. **解释器 5.17.4 没有 `getenv` 内建**（native/C 后端有）：`backend._prefixes()` 原来直接
    `getenv("USERPROFILE","")`，解释器一 import 就在第 29 行 `E1008 变量 getenv 未定义`。
    已包一层 `_env()` 用 `try` 兜底。又一个「只在 native 验、解释器当消费者就炸」的例子。
12. **绑定层不补 `Content-Length`，POST 直接 87**（2026-12-27）：`impor_bind_http.dll` 调
    `WinHttpSendRequest` 时不自己算长度，**带 body 却没这个头就回 `87 ERROR_INVALID_PARAMETER`**，
    而 GET（无 body）一切正常——表症是「服务端不理 POST」，很容易误判成路由或防火墙。
    已由 `client.fetch` 代补，字节数按 UTF-8 算（`len("中文")` 是 2，要的是 6）。
    实测：同一 URL，`headers=""` → 87；`headers="Content-Length: 1\r\n"` → 送到服务端吃 400。
13. **`std.http` 的 `_safe_url` 曾把 `&` 当 shell 注入拦掉，任何多参数 URL 都用不了**：
    它按 `" ' & | ; < > \` $ 空格 CR LF` 一律拒收，于是 `GET /form?q=hello&name=x` 直接返回
    「只接受 http:// 或 https:// 的普通 URL」，status=0。而 curl 兜底路径把 URL 放进双引号，
    cmd 不会把引号内的 `&` 当命令分隔符，真正危险的是 `"`（能提前闭合引号），本来就已拦。
    已放行 `&`，四处同步：`Impor 5.17.0\impor\std\http.impor`、它的 `dist\_pyz_src` 副本、
    `About_Impor\Impor 5.18.0\impor\std\http.impor`、以及两份 dist 发行包副本。
14. **别把 8 个字节拼成一个 i64 再写进 FFI 缓冲**（2026-12-27，做 WS 帧时踩的）：
    `v = v*256 + b` 循环 8 次，只要首字节 ≥ 0x80，值就 ≥ 2^63，整型当场 `E1012
   OverflowError: outside the signed 64-bit range`——**而这不是数据错误，是每 8 字节里
   一半概率会踩的常态**。Impor 的整数是 int64，不做 C 那种回绕。正解是「逐字节
   `ffi_write_i64(buf, b, k)`」，升序写：第 k 次写会把 k+1..k+7 清零，后一次写再盖回来；
   读侧同理，`ffi_read_i64(buf, off) % 256` 取该位置的字节。
15. **二进制帧不能硬 `utf8_text()`**（同一天，服务端第一次收二进制就崩）：`[0,1,254,255,128,7]`
   不是合法 UTF-8，`utf8_text` 抛 `E1005`，而且是**在服务端进程里崩**，客户端只看到
   "连接被关闭"，现象像是网络问题。已在 `recv_timeout` 里按 opcode 分开：op=1 才解码文本，
   op=2 的 `text` 恒为空、字节只走 `bytes`。
16. **`arrremove(arr, val)` 是按值删，不是按下标删**：`arrremove(h["rbuf"], 0)` 想"弹掉队首"，
   实际删的是列表里第一个 **值等于 0** 的元素（字节流里 0 满地都是），而且删错了还不报错。
   队列位移一律用游标 + 覆盖，别改容器。
17. **`wait(秒)` / `args()` 的口径别猜**：`wait(300)` 是**睡 300 秒**不是 300 毫秒（`sleep` 同一实现）；
   `args` 是**函数**不是变量，`len(args)` 直接 `E1002 object of type 'function' has no len()`。
18. **逐字节收响应头会把建连拖到 0.7 秒**（2026-12-27 压测时才看清）：握手响应 129 字节，
   逐字节 `recv(1)` 就是 129 次 FFI 调用 + 129 次 `arrappend`，单条连接 700 ms。改成一次
   `recv(4096)` 整块收、在字节列表里找 `\r\n\r\n`，**多读出来的字节必须留在 `h["rbuf"]`**
   （那已经是 WS 流里的第一帧，丢了就是"握手成功但第一帧消失"）。改完 0.2 s。
19. **`pow2()` 写成循环连乘，会让 SHA1 慢 2.5 倍**：`_rotl` 每步都要两次 2 的幂，
   原来每次 `while i < n { v = v * 2 }`，一条 60 字节 key 单次 `accept_key` 242 ms；
   改成 57 项只读查表后 96 ms。**表是只读的，多线程读安全；别在 worker 里写模块级容器。**

## 已经接上的外部消费者

**A. Igame（本库被别人用）**

`Igame\netglue.impor`（2026-12-26）：Igame 原本只有 `gnet/isession/inet` 的 TCP 行协议，
**完全没有 HTTP 通道**。netglue 通过本库补上 `fetch / push / route / status`，
并按「点分 IP 走直连、域名/https 走系统栈」自动选路。
自检 `Igame\tests\_netglue_selftest.impor`：**11/11 通过**（脚本→netglue→ImporNet→子模块，四层）。

**B. ImporNet 自己也成了别人的消费者（反向的那条边）**

`netq.impor`（2026-12-27）把离线队列落盘到 **ImporDB** 的 `net_queue` 表。
依赖方向固定为 `ImporNet → ImporDB`；ImporDB 出度 0，所以这一层不会成环。
证据：`_selftest_queue.impor` **15/15**，`_queue_demo.impor` 闭环见「离线队列」一节。

顺带把包入口修通了：`import ImporNet` 在解释器下**第一次能跑**（0.2.0），
原因是 0.1.0 的入口带着 `import server` → `def use` → `getenv` 三处硬伤（踩坑 10、11）。


运行约定：`cd ImporNet` 后 `impor run _netserver.impor`（服务端 18080）；外部样例
`impor run _consumer.impor`（需先 `install_to_pkg.ps1` 且项目内有 ffi_allow.json）。

## 下一步（真正的价值不在加功能）

1. ~~接第一个外部消费者~~ **已完成**：Igame netglue 11/11；ImporNet→ImporDB 离线队列 15/15。
   ~~`client` 回环不通~~ **已完成（2026-12-27）**：不是代理，是踩坑 12（缺 `Content-Length`
   → 87）和踩坑 13（`&` 被拦）；`_selftest.impor` 现在 14/14，回环不再必须靠 `direct`。
2. 若拿到绑定层源码 `impor_bind_http.c`：把 `Content-Length` 补在 C 里（现在是上层代补），
   并加一个显式的直连/代理开关，免得再靠「上层猜」。
3. ~~后端一致性契约~~ **已完成（1.1.1，2026-12-27）**：`_selftest_contract.impor` 20/20，
   两条通道比 status 与 body 逐字节（含 404、中文 POST、死端口）。
4. ~~队列补一条「启动时自动 drain」的开关~~ **已完成（1.1.1）**：`queue_open_auto(dir, limit)`
   / `netq.open_q_auto`，显式开关不是默认行为，实测 4/4（`_t_qauto.impor`）。

W2 到此可以定版：**ImporNet 1.1.1** 的能力边界、两条通道的一致性、并发与过载的实测数字
都在上面三张表里，剩下的都是"要更多依赖才能做"的事（绑定层 C 源码、TLS、共端口 raw socket）。
