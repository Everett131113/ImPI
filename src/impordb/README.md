# ImporDB · 第五大库（数据层）

> **最低本体版本 5.18.16-beta** —— 同目录 `MIN_IMPOR` 写死了这条，`tools\BigLibCheck.ps1` 会拿本体 VERSION 比；低于它没验过

> 版本 **0.1.1-beta** ｜ 与语言本体同级的一级库（总仓根目录同辈）
> **不发明数据格式，只让数据可查。**

---

## 一句话定位

四大库合起来能"算"，但都不负责"记住"：

| 库 | 负责 |
|---|---|
| ImporNet | 出了机器的门（对外通信） |
| Igame | 人的眼耳手（呈现、输入、声音） |
| ImporOS | 机器本身（文件、进程、内存、shell） |
| ImporML（目录 `ImporWorkAI`） | 机器学习内核：张量、自动求导、层、优化器、训练 |
| **ImporDB** | **程序关掉之后仍然存在、而且能被查的那一层** |

---

## 为什么它该存在：同一件事被手写了五遍

| 位置 | 体积 | 它自己造的那套持久化 |
|---|---|---|
| `Igame\isave.impor` | 10.0 KB | 纯 Impor 文本 KV，ini 风格，`.tmp` 改名 |
| `Igame\irank.impor` | 3.8 KB | 排行榜自己的记录格式 |
| `Igame\isetting.impor` | 5.8 KB | 设置又来一套 |
| `Igame\isync.impor` | 1.8 KB | 同步再一层 |
| `std\store.impor` | 2.7 KB | 标准库里还有个更小的 |
| `ImporOS` | — | 自己的 VFS + `/proc` |

`isave.impor` 的注释写着"写盘先落 `.tmp` 再改名"，但 `write_all()` 实际是直接 `filewrite` 覆盖主档 —— 承诺和实现对不上。ImporDB 把这个承诺真正做出来了。

**判据：你不需要劝任何人用 ImporDB，他们已经在手写了。**

---

## 文件长什么样（可人工 diff）

```
data/players.idb        ← 主档
data/players.idb.bak    ← 上一好档
```

主档一行一条记录，整行 JSON：

```
{"k":"p1","v":{"hp":100,"name":"陈屿","alive":true}}
{"k":"n1","v":42}
{"k":"l1","v":[1,2,3]}
```

为什么不是 `key = value`：值是**原样往返**的。数字还是数字、列表还是列表、布尔还是布尔，调用方不用"读出时再转型"（这正是 `isave` 里 `get_int/get_float/get_bool` 存在的原因）。

---

## 原子落盘（三步）

```
1. 全量写   <表>.idb.tmp
2. 现有档抄到 <表>.idb.bak      ← 只用普通覆盖写，不承担正确性
3. filemv(tmp → 主档)          ← 单次改名切换（实测 filemv 会覆盖目标）
```

崩溃点分析：崩在 1、2 或 3 之前，主档都没动；`filemv` 本身是原子的。**不存在"写到一半"的主档。**

**但两个运行时的 `filemv` 不一样（0.1.1 修）**：

| 运行时 | `filemv(tmp → 已存在的主档)` | 本库的行为 |
|---|---|---|
| C 后端 5.18（native，ImporOS 走这条） | 覆盖成功 | `auto` 模式，三步原子落盘 |
| 解释器 5.17.4（Igame 游戏走这条） | 抛 `WinError 183 当文件已存在时，无法创建该文件` | 第一次撞上就把 `_MODE` 记成 `direct`，之后直接写主档 |

`direct` 模式下的安全性：主档被覆盖前刚把旧档抄进了 `.bak`，而读档遇到坏档会回退 `.bak`。所以最坏情况是"本次写坏 → 退回上一次好档"，不会两代一起丢。

> 内建没有删除文件，所以撞上 183 的那一次会把 `.idb.tmp` 清成 0 字节。之后 direct 模式不再写 tmp，目录里就只剩 `.idb` 和 `.idb.bak`。

读档时只有**读坏了**才回退到 `.bak`：解析抛异常（`bad<0`），或整份文件全是坏行（`rows` 空且 `bad>0`）。
空表是合法状态 —— 不能因为"主档 0 行"就去 bak 把删掉的数据复活（这是 0.1.0 自测抓出来的第一个真 bug，见 `_selftest.impor` 里 `drop 落盘后重读 0 行`）。

---

## 六个动词

```impor
import ImporDB as idb

var h = idb.open_db("data")              // 库 = 目录
var t = idb.open_table(h, "players")     // 表 = 文件

idb.put_row(t, "p1", {"hp": 100})        // 写
idb.get_row(t, "p1", none)["hp"]         // 读（缺省回落值）
idb.del_row(t, "p1")                     // 删（不存在返回 false）
idb.find_eq(t, "hp", 100)                // 按字段等值查 → [{k,v}]
idb.flush(t)                             // 一次落盘 = 一次事务
```

配套：`put_many`（批量后只 flush 一次）、`reload`（丢内存重读）、`integrity`（体检）、`row_keys` / `row_count` / `all_rows`、`drop`（清空）、`flush_all`、`table_names`。

---

## 边界（明确不做，不是待办）

- 不实现 SQL 方言、没有查询表达式，只有按字段等值过滤
- 不做网络、不做复制同步（那是 ImporNet 的事）
- 不保证多进程并发写：**同一张表只允许一个写者**
- 不建索引：按「几千行」设计，不按「几百万行」
- 值不能是 `none`（`none` 表示"键不存在"，两者不能混）
- 内建没有删文件函数，所以 `drop` 是"清空 + 落盘"，不删 `.idb`

---

## 三条已实测的硬约束（别改，会静默错）

**① 模块里不能定义名为 `keys` 的函数**
一旦出现 `def keys(...)`，本文件里**所有** `d.keys()` 都会被解析成自己的 `imx_ImporDB_keys`，运行期报 `E1006`。所以叫 `row_keys` / `row_count`。

**② 包入口不能 `import` 兄弟模块再转发**
`__pkg__.impor` 里 `import impordb` 后写 `impordb.version()`，生成的 C 里 `g_impordb` **只有声明没有赋值**，调用时报"模块没有属性"。
`import impordb as core` 同理（别名也不生成赋值）。

**③ 包入口不能 `export <子模块名>`**
会走 `mi_attrs_cls` 抛 `E1002: len 需要字符串、数组或字典`（`_pkg__` 想 re-export 模块当值时）。

**结论**：当前 Impor 版本下，包入口只能靠**复制**，不能靠转发。所以 `__pkg__.impor` 是 `ImporDB.impor` 的字节副本，改一个必须同步另一个。

**附**：Windows 大小写不敏感 —— `ImporDB.impor` 与 `impordb.impor` 是**同一个文件**，不能拿两个名字做"实现 + 门面"分离。

---

## 自测

```bat
cd /d C:\Users\41482\Desktop\Impor_Master_Files\ImporDB
"C:\Users\41482\Desktop\Impor_Master_Files\About_Impor\Impor 5.18.0\impor_native.exe" run _selftest.impor
```

当前：**47 项全绿**（类型往返 / 边界拒绝 / 覆盖与删除 / 原子落盘 / 磁盘往返 / .bak 备份 / 等值过滤 / 坏行容错 / 体检 / 批量写）。

**两个运行时都要跑（0.1.1 起是硬要求）**：

```bat
:: C 后端（native）
"C:\Users\41482\Desktop\Impor_Master_Files\About_Impor\Impor 5.18.0\impor_native.exe" run _selftest.impor
:: 解释器（Igame 游戏实际用的就是这个）
py -3.11 -X utf8 "C:\Users\41482\Desktop\Impor_Master_Files\ImporWorkAI\Impor 5.17.0\Impor.py" run _selftest.impor
```

两条都是 `通过 47 / 失败 0`。**只跑 native 会漏掉三个只在解释器下出现的坑**（0.1.1 全部踩过）：

1. `filemv` 不覆盖已存在目标（`WinError 183`）→ 见上面「两个运行时的 filemv 不一样」
2. **解释器没有 `fileappend` 内建**（`E1008 变量 fileappend 未定义`）→ 自测改用 `fileread + filewrite`
3. 同模块内定义与「被调用模块成员」同名的函数，跨模块调用会被劫持
   （`isave` 有 `reload()`，于是 `idb.reload(t)` 被解析成 `imx_isave_reload` → `E1006 模块没有属性`；
   `d.keys()` 撞 `def keys(game)` 同理）。库自身没有这个撞名，使用方需要垫一层转发。

> 跑 `impor run` 时工作目录里必须有 `_build_tmp`（否则 `E1099`），且构建产物路径不能过长（路径超过约 260 字符会报"文件或目录不存在"）。

`_consumer.impor` 是「把 Igame 的 isave 手写存档换成 ImporDB」的真实迁移样例。

---

## 装进全局 pkg（任意项目都能 import）

```powershell
pwsh -File install_to_pkg.ps1          # 建 junction：%USERPROFILE%\.impor\pkg\ImporDB
pwsh -File install_to_pkg.ps1 -Copy    # 复制（跨机器）
pwsh -File install_to_pkg.ps1 -Remove  # 卸载
```

实测：装好后在**任意目录**（与外库无关的项目里）`import ImporDB as idb` 可用，读写正常。

---

## 迁移对照（isave → ImporDB）

| 原来（`Igame\isave.impor`） | 现在 |
|---|---|
| `isave.set_best("lastdef", 120)` / `isave.best("lastdef")` | `idb.put_row(t, "best", 120)` / `idb.get_row(t, "best", 0)` |
| `isave.unlock("lastdef", 3)` | `idb.put_row(t, "unlock", {...})` |
| `isave.save_slot` / `load_slot` / `restore_slot` 三套备份 | `idb.put_row(t, "slot1", {...})` + 库自身 `.bak` |
| `isave.get_int` / `get_float` / `get_bool` | 不需要：类型原样往返 |
| `isave.repair()` | `idb.reload(t)` + `idb.integrity(t)` |

**这张表不是设想，已经落地了**（2026-12-27）：`Igame\isave.impor` 的内部实现换成了 `import ImporDB`，对外 31 个函数签名一字未改，30 多个游戏一行都没动。旧档 `save/igame.ini` 首次打开时自动导入（49 项），原文件保留不动，标记写在 `save/.isave_migrated`。

两个实现位于 `Igame\`，可随时对拍：

- `isave.impor` —— 新版（ImporDB 后端）
- `isave_old.impor` —— 旧版基线（手写 ini），保留只为对照
- `_isave_glue.impor` —— 垫片：`dk(d)` 取键 + `db_reload(t)` 转发（绕开上面第 3 条撞名劫持）

对拍结论：同一串 45 行操作序列，新旧两版在**解释器与 C 后端下输出逐行一致**。

---

## 状态

- 0.1.0-beta：核心可用，47/47 自测通过，外部 pkg 导入已验证
- **0.1.1-beta**：双运行时自测 47/47（native 5.18 + 解释器 5.17.4）；修掉解释器下 `filemv` 不覆盖导致落盘崩溃、`fileappend` 缺失导致的 `E1008`；新增 `direct` 落盘模式。**第一个真实消费者落地**：Igame 的 `isave.impor` 已换成本库（49 行真实存档迁移通过，Igame 引擎自检 95/95、回归矩阵 170/170 全绿）
- 待办（按优先级）：`find_eq` 支持范围比较；表文件按行尾预留 `\n` 以便追加写；把 `Igame\irank.impor` / `isetting.impor` 里重复的持久化也收编到 isave 之上
