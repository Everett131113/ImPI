# ImPE x64 —— 第七个大库：Impor 自己的 PE 生成后端

**一句话定位：给 `.impor` 一条不经 tcc / gcc / 汇编器 / 链接器的落地路径。**

现在 `impor build` 的路是「`.impor` → C → tcc → exe」，最后那一步的第三方编译器是发布包里唯一一个不为 Impor 所写的可执行文件（`impor\tcc\win64\tcc.exe` 加 `libtcc.dll`）。ImPE 要做的是把这条路改成「`.impor` → 机器码 → PE」，让第三方编译器从"必须"降级为"可选兜底"。

名字：`ImPE` = Impor + PE，`x64` 指目标架构。导入名是小写的 `impe`。

---

## 当前版本 0.4.0（M2 + IR 层）

| 层 | 状态 |
|---|---|
| 字节层（`by` / `put16/32/64` / `padto` / `fix32/64` / `em32`） | ✅ 含 little-endian 回填 |
| 字符串常量池（自动补换行、同串去重） | ✅ |
| PE32+ 写出（DOS 头 + COFF + 可选头 + 一节 + 导入表） | ✅ 产物能跑 |
| 导入表（kernel32: `GetStdHandle` / `WriteFile` / `ExitProcess`） | ✅ |
| 整数 / 字符串输出（自己算十进制，无 libc、无 msvcrt） | ✅ |
| `exit(code)` | ✅ |
| 栈帧 + 局部变量（slot 从 rbp 往下 8 字节一个） | ✅ M1 |
| 整数 `add/sub/mul` + 常量加减 | ✅ M1 |
| 比较分支（`je/jne/jl/jle/jg/jge/jmp`，前向/后向后回填） | ✅ M1 |
| `def` 调用（最多 6 个实参，自定调用约定，支持递归） | ✅ M1 |
| **地板除 `op_div_slot` / `op_div_int`** | ✅ M2，与 Impor 的 `div()` 逐例相符 |
| **地板取模 `op_mod_slot` / `op_mod_int`** | ✅ M2，`(-700)%30=20`、`701%(-30)=-19` |
| **字符串变量（地址+长度双槽）**：`op_str_at` / `op_str_len` / `op_str_copy` / `op_print_strvar` | ✅ M2 |
| **字符串相等** `op_str_eq`（先比长度再逐字节，生成代码里跑循环） | ✅ M2 |
| **`impe_asm`：吃 imporc 的 asm 行 IR，编码出与 imporc 逐字节相同的机器码** | ✅ 0.4.0 |
| **栈对齐自愈**：每个 `call` 点按 `PAR` 自动补/撤 8 字节 | ✅ 0.4.0 |
| 浮点 / SSE2 | ❌ M3 |
| 列表、堆、GC、字符串拼接 | ❌ M4 |
| `.impor` 源码前端（词法/语法） | ❌ 不做：直接吃 imporc 的 IR，不自己写 parser |
| DLL 导出、ELF64 | ❌ V2 |

**能力边界是写死的**：`impe.features()` 与 `impe.unsupported()` 各返回一张清单，自测对着核。承接不了就明确拒绝，不静默降级、不写坏文件。

### 两个语义坑，先记住

- **Impor 的 `/` 是真除法（出浮点）**，`div(a,b)` 才是地板除。本库现在没有浮点，所以 `op_div_*` 对应的是 `div()`；`op_idiv_slot` 保留 C 的截断语义只作对照，别在生产里用。
- **`%` 跟 Impor 一致**：结果与除数同号。`-7 % 3` 是 `2` 不是 `-1`。生成代码里靠 idiv 之后那段"商减一、余数加除数"的符号修正实现，修正段是 `test rdx,rdx` → `jz` → 同号跳过 → `dec rax` / `add rdx,rcx`。

### IR 层：吃 imporc 已经解析好的东西（0.4.0）

接 IR 这件事在仓库里只有一种形态是"已经定义、已经解析、已经能编码"的，就是 **`asm { }` 块里的 asm 行**：`imporc.impor` 里 `mi_ax_parse → mi_ax_emit → mi_ax_lines` 把两个操作数一条指令的行编成字节数组。所以 `impe_asm.impor` 直接照这套口径做，**不重写 parser、也不碰 .impor 源码**。

对拍不是"看着像"：`ircheck_impe.impor` 里放了一段 48 行 asm 语料，先用 imporc 编成 `_ab1[]`（191 字节，含 4 字节收尾），去掉收尾得 187 字节，再由 ImPE 编同一批行，**187 字节逐字节 0 差异**，4/4 通过。

支持的操作数四种：`reg`（rax..r15，含 32 位别名但一律按 64 位编）、`imm`（可负）、`mem`（变量名 → 槽，地址 `[r10 + 槽号*8]`）、`ind`（`[寄存器]`）。指令覆盖 `nop/ret/jmp/je/jne/jg/jge/jl/jle/inc/dec/mov/add/sub/cmp/xor/and/or/shl/shr/imul`。

```impor
import impe
import impe_asm

impe.reset()
impe.op_print_str("ir loop sum 1..100")          # 先打印标签：print 会冲掉 rax
impe_asm.asm_block(2, ["mov rax, 0", "mov sum, rax",
                       "mov rax, 1", "mov i, rax",
                       "L1:", "mov rax, sum", "add rax, i", "mov sum, rax",
                       "mov rax, i", "inc rax", "mov i, rax",
                       "cmp rax, 101", "jl L1", "mov rax, sum"])
impe.op_print_rax()                               # 5050
impe.op_exit(0)
impe.write_exe("demo_asm.exe")
```

三条照抄 imporc 的口径，容易踩：

1. **写槽只能 `mov 槽, reg`**——IR 里没有 `mem,imm` 这个形态，`mov sum, 0` 会被拒绝并报错。要先 `mov rax, 0` 再 `mov sum, rax`。
2. **槽名全表查重**：同名永远同槽。imporc 那边 `mi_ax_slot` 用 `",名字="` 查表，第一笔登记没有前导逗号，导致**第一个变量第二次出现时会被重新分到下一个槽**（写进槽 0、读到槽 1）。这是 bug，ImPE 故意不学，对拍语料里也让每个 mem 名字只出现一次以保持字节可比。
3. **块里别动 `r10` 和 `rsp`**：`r10` 是槽基址（`asm_begin` 里 `mov r10,rsp` 定的），`rsp` 是帧底。其他寄存器随便动，反正只保证 `rax` 有用。

`asm_block(nslots, lines)` 会自己排序言（`push rbp / mov rbp,rsp / sub rsp,frame / mov r10,rsp`）和收尾（`add rsp,frame / pop rbp`），并回填所有 rel32；返回"错几条"，错因写在 `asm_errors()` 里。`asm_compile(nslots, lines, path)` 一步到位出 exe。

---

## 怎么用

```impor
import impe

impe.reset()
impe.op_begin_n(2)        # 2 个局部变量
impe.op_int(0)
impe.op_set(0)            # slot0 = 0
impe.op_int(1)
impe.op_set(1)            # slot1 = 1
var l_top = impe.label()
impe.op_slot(1)
impe.op_cmp_int(100)
var j_done = impe.op_jg(0)     # 前向跳转：先留空
impe.op_slot(0)
impe.op_add_slot(1)
impe.op_set(0)
impe.op_inc(1)
impe.op_jmp(l_top)             # 后向跳转：目标已知，立即回填
impe.relto(j_done, impe.label())   # 落到这里再回填前向跳转
impe.op_slot(0)
impe.op_print_rax()           # 5050
impe.op_exit(0)
impe.op_end()

impe.write_exe("sum.exe")
```

跑（**先进入本目录**，这样 `import impe` 能命中同目录的 `impe.impor`，产物也不会掉在总仓根上）：

```
cd ImPE
..\About_Impor\Impor 5.18.0\impor.bat run demo_impe.impor
```

`demo_impe.impor` 只负责组装、写出、跑起来；程序本体在 `samples_impe.impor` 里（自测吃同一份，改一处不会两边走样）。一个 exe 里跑十一件事：

| 程序 | 结果 |
|---|---|
| 循环累加 1..100 | `5050` |
| 迭代阶乘 `fact(10)` | `3628800` |
| 递归斐波那契 `fib(10)` | `55` |
| 地板除 `(-700)/30` | `-24` |
| 地板取模 `(-700)%30` | `20` |
| 地板取模 `701%(-30)` | `-19` |
| 字符串变量长度 | `7` |
| 字符串变量本身 | `ImPE M2` |
| 赋值后的副本 | `ImPE M2` |
| 字符串相等（真：1+4320） | `4321` |
| 字符串相等（假：0+4320） | `4320` |

实测：**2145 字节机器码 → 8704 字节 PE**，双击能跑，退出码 0，十一个结果全对，输出恰好 55 字节。中间没有任何 C 编译器、汇编器、链接器。

IR 那条路另有一份演示 `demo_asm.impor`（程序本体在 `samples_asm.impor`）：**881 字节机器码 → 8704 字节 PE**，输出三行 `5050` / `3628800` / `427`，退出码 0，输出恰好 70 字节。

> 控制台里中文显示成 `??` 是代码页的事，不是数据错：ImPE 写的是 UTF-8 字节，GBK 代码页看不懂。想看中文先 `chcp 65001`；样例里的标签因此一律用 ASCII，方便自测逐字节核对。

那三个负数不是随手取的：C 的 `/` 和 `%` 会给出 `-23 / -10 / 11`，Impor 的地板语义给出 `-24 / 20 / -19`，差额就是符号修正的量。**同一份算式，ImPE 生成的结果和 `impor run` 跑出来的一模一样**（`div(-700,30)=-24`、`(-700)%30=20`、`701%(-30)=-19`）。

---

## API 三层

- **状态层**：`reset()` / `code_len()` / `em(b)` / `emq(bs)` / `em32(v)` / `here()` / `fix32(pos,v)` / `fix64(pos,v)` / `relto(fieldpos,target)` / `label()`
- **发射层（M0）**：`op_begin()` / `op_begin_n(n)` / `op_end()` / `op_print_int(v)` / `op_print_str(s)` / `op_print_rax()` / `op_exit(code)`，底层还有 `gen_udigits()` / `gen_sdigits()` / `gen_flush()` / `gen_printf()` / `gen_write_off(off,n)`
- **发射层（M1）**：`frame_size(n)` / `slot_disp(slot)` / `op_int(v)` / `op_slot(slot)` / `op_set(slot)` / `op_add_slot` / `op_sub_slot` / `op_mul_slot` / `op_idiv_slot` / `op_inc` / `op_add_int` / `op_sub_int` / `op_cmp_slot` / `op_cmp_int`；分支 `op_jmp/je/jne/jl/jle/jg/jge`（返回 rel32 字段位置）；函数 `fn_begin(name)` / `fn_pos` / `fn_count` / `op_param(i,slot)` / `op_args_open(n)` / `op_arg_put(i)` / `op_args_close(n)` / `op_call(name,n)` / `fn_link()`
- **发射层（M2）**：`gen_floor_fix()` / `op_div_slot` / `op_mod_slot` / `op_div_int` / `op_mod_int`；字符串变量 `op_str_at(offslot,lenslot,s)` / `op_str_len(lenslot,outslot)` / `op_str_copy(四槽)` / `op_str_eq(四槽)` / `op_print_strvar(offslot,lenslot)`
- **栈对齐（0.4.0）**：`par()` 查当前 `rsp` 余数、`par_pad_open()` / `par_pad_close()` 补撤 8 字节、`op_entry()` 抹平入口那 8 字节（不打算写 `op_begin` 的程序用它开场）
- **IR 层（0.4.0，`impe_asm.impor`）**：`asm_begin(nslots)` / `asm_end()` / `asm_block(nslots,lines)` / `asm_compile(nslots,lines,path)` / `asm_errors()` / `asm_slot_count()` / 单行 `asm_aline(line)` / 运算符 `asm_mov` / `asm_alu` / `asm_imul`
- **组装层**：`build()` 返回完整 exe 字节列表，`write_exe(path)` 直接落盘

### 寄存器与栈的约定（别改，指令都是照这个发的）

- 局部变量：slot `i` 在 `[rbp - 8*(i+1)]`
- 表达式结果永远在 `rax`；返回值也在 `rax`
- 实参最多 6 个，先落到 `[rsp+8*i]` 的暂存区，再统一搬进 `rdi/rsi/rdx/rcx/r8/r9`
- **只保证 `rax` 跨调用有效**，其余寄存器（含 `rbx/rdi/rsi`）一律易失——所以本库生成的函数不是 ABI 兼容的 Win64 函数，只能自己调自己
- 字符串变量是**两个槽**：一个存地址（`lea rax,[rip+disp]` 现取的实地址），一个存长度（**不含末尾换行**）。池子里每条都带换行，所以打印时写"长度+1"字节
- `op_str_eq` 内部用 `rsi/rdi/rcx/r8`，是通篇唯一"在生成代码里跑循环"的算子
- **栈对齐**：loader 交给入口点那一刻 `rsp % 16 == 8`（它是 `call` 进来的），而 Win64 要求"进 `call` 那一瞬 `rsp % 16 == 0`"。`PAR` 记这个余数，`op_begin_n` 记 `-8-frame`、`op_end` 直接还原，每个 `call` 点按 `PAR % 16 == 8` 补/撤一句 `sub rsp,8`。所以**不写序言也不会崩**，M0–M2 的字节流也没变一个字

---

## 硬限制（0.4.0）

| 项 | 上限 | 出处 |
|---|---|---|
| 机器码 | 6144 字节 | `impe.code_capacity()` |
| 字符串池 | 1000 字节 | `impe.str_capacity()` |
| 单函数实参 | 6 个 | 寄存器个数 |
| 单个函数局部变量 | 14 个（disp8 范围）| `slot_disp` 用 disp32，实际 400+ |
| 文件长度 | 512 + 8192 = 8704 字节 | 单节，VA 4096 |
| asm 块槽数 | 建议 ≤ 32（`frame` 里给槽留 `nslots*8`，其余是 128 字节余量） | `asm_begin` |
| asm 行 | 每块一条指令，`mem` 名字全表唯一认一个槽；`cpuid/rdtsc/syscall/push/pop/lea` 明确不接 | `impe_asm` |
| 除数为 0 | 直接崩（`#DE`） | 没有 trap 例程，`unsupported()` 里挂 `divzero_trap` |

超了不会出坏 exe：`build()` 打印原因并返回空列表，`write_exe()` 拒绝落盘。**宁可失败也不生成半坏的 PE。**

---

## 验收

```
cd ImPE
..\About_Impor\Impor 5.18.0\impor.bat run selfcheck_impe.impor
```

退出码 = 失败项数，0 为全通过（**60 项，当前 60/60**）。分六段：

1. **结构 11 项**：`MZ`、`e_lfanew=64`、`PE 签名`、`Machine=0x8664`、节数 1、`magic=0x20B`、入口 RVA=4096、文件 8704、节名 `.text`、导入表 RVA=11264（文件偏移 208）、`build()` 非空。
2. **字节层 4 项**：`by(-1)=255`、`put32` 小端、`chcode('A')=65`、同串去重复用偏移。
3. **M0 产物 5 项**：写出 8704、退出码 0、输出含 `ImPE x64` / `2027` / `-13`。
4. **M1 4 项**：`frame_size` 对齐、`slot_disp`、`op_int` 发射 10 字节、两函数登记。
5. **M2 22 项**：版本号、`features`/`unsupported` 自洽、`op_div_int` 发射 39 字节、**修正段首三字节必须是 `48 85 D2`**（回归护栏）、`op_str_eq` 发射 80 字节、机器码过 1000、产物 8704 与退出码 0，以及 `5050` / `3628800` / `55` / `-24` / `20` / `-19` / `4321` / `4320` / `ImPE M2` 与"输出总长恰好 55 字节"。
6. **IR 层 14 项**：`asm` 块序言字节、**槽基址必须是 `49 89 E2`**（回归护栏，这一轮为它崩了两次）、`mem,imm` 形态被拒绝并给错因、三段 asm 块 0 条错、机器码过 700、产物 8704 与退出码 0、`5050` / `3628800` / `427`、"输出总长恰好 70 字节"、以及**不写序言的程序退出码也是 0**（栈对齐自愈的护栏）。

---

## 路线

| 档 | 内容 | 状态 |
|---|---|---|
| **M0** | 字节层 + 字符串池 + PE32+ + 整数/字符串输出 + exit | ✅ 0.1.0 |
| **M1** | 栈帧、局部变量、四则、比较分支、`def` 调用（含递归） | ✅ 0.2.0 |
| **M2** | 地板除与 `%`（对齐 Impor 语义）、字符串变量、字符串相等 | ✅ 0.3.0 |
| **M2.5** | 吃 imporc 的 asm 行 IR：编码逐字节一致、能排能跑；栈对齐自愈 | ✅ 0.4.0 |
| M3 | 浮点 SSE2 + `dtoa`/`atod` 机器码例程 | 待做 |
| M4 | 堆容器 + 标记清除 GC + `builtin_rt` 映射、字符串拼接 | 待做 |
| M5 | 行号调试槽、单态化 | 待做 |

设计上不重写已验过的东西：`native64.py`（5,065 行）就是 M3–M5 的设计稿，ImPE 是它的 Impor 版实现。**不是 1:1 翻译**——那边"干净拒绝"的几处（`map()/filter()`、嵌套 lambda、跨文件 import）要在这里用 Impor 的表达方式重想。

---

## 明确不做

- **不做 C 前端**。ImPE 不吃 C，只吃机器码意图。谁要编译 C，那是另一个库的事。
- **不替换 tcc 兜底**。tcc 留着当"没有工具链时的最后一道保险"，同时是第三方对照口径。
- 不追 gcc -O2 的性能。自己写的无优化后端落点就在 tcc 附近。
- V1 不做 DLL（PE 导出表 + 基址重定位），也不做 ELF64。

---

## 接线前必须知道的两件事

1. **发布包里找不到本目录。** `impor run` 只按「脚本目录 / `impor\` / `lib\`」找模块，`impor.toml` 的 `module_search_paths` 两个原生后端都不读（`imporc.impor:9737` 注释写死了）。所以这里是**源码正源**，真接线时发布包里必须落一份到 `impor\lib\std\` 或 `impor\` 下。
2. **现在只旁路，不接线。** `imporc.impor` 的默认路径一行没动，`impor build` 行为与今天完全一样。IR 那一半（0.4.0）已经做完并对拍全绿，但把 ImPE 放进 `imporc` 的默认链上还差两步：用 `asm` 行覆盖足够多语法（浮点、列表、字符串拼接都在 M3/M4），以及自举阶梯第二级（种子 `imporc.exe` 带 ImPE 编出新 `imporc.exe`，此后 tcc 只在构建者机器上出现一次）。

---

## 踩过的坑（写在这里省下一次重踩）

- **指令字节表里混用十进制和十六进制**。M2 第一版把 `test rdx,rdx` 写成 `48 55 D2`：`85` 是指十六进制的 `0x85`，可表里填的是十进制 `85`，落成 `0x55` ＝ `push rbp`。产物一跑就 `0xC0000005`。现在自测里钉了"修正段首三字节必须是 `48 85 D2`"这一条。
- `%` 是截断取模：`-1 % 256` 得 `-1`，写字节前必须过 `by()`。
- 函数实参位置不能放二元算式：`f(256 - off)` 会被当成两个参数，先落局部变量。
- `ord()` 在文件够长时会被 Impor 从符号表里丢掉，所以 `chcode` 用 ASCII 表加 `strfind` 反查。
- 辅助函数别叫 `check`，那是 C 后端内建名，同名自定义函数会报 E1006。
- `var` 只能出现在块首，别在语句中间声明。
- **块里 `set` 外层的 `var`，C 后端会生成错名字**（报 `_f_reg undeclared`，提示 `_b_reg`）。这一轮真踩到：`op_args_close` 里 `if i >= 4 → set reg = i - 4` 直接编译失败。改法是不写 `if`，用 `i % 4` / `int(i/4)` 算出来，`frame_size` 的补齐也用 `(16 - m) % 16` 代掉。
- **实参别直接 `push`**：算第二个实参的窗口里 rsp 会 8 字节错位，那窗口里只要有一次递归调用，被调函数里的 `WriteFile` 就在错位上跑。改成先 `sub rsp` 开对齐暂存区、最后统一搬寄存器。
- 节内所有"指针"填的是 RVA 不是偏移，节 VA 固定 4096，所以 `OFF_*` 一律要 +4096 才是 `RVA_*`。
- 负数写进 8 字节立即数要补高 32 位符号扩展，否则 `-13` 落成 `0xFFFFFFF3`，产物打出 4294967283。
- 别用"输出里含某个数字"当唯一判据：`"20"` 是 `"-20"` 的子串、`"7"` 在 `"3628800"` 里。要么给每个数错开取值（`4321` / `4320`），要么直接钉住输出总字节数。
- **`89` 的方向抄反就等于把寄存器写反**（0.4.0 连踩两次）。`89 /r` 是"目标在 r/m 字段、源在 reg 字段"，所以 `mov r10, rsp` 是 `49 89 E2`（rm 放 r10 → REX.B，reg 放 rsp）。我第一版写成 `49 89 E0`＝`mov r8, rsp`（r10 一直是垃圾，一碰槽就 `0xC0000005`），改第二版又写成 `4C 89 D4`＝`mov rsp, r10`（直接把栈指针写坏，空块也崩）。现在自测钉了这三字节。
- **`call` 前 `rsp` 必须落 0 (mod 16)**。入口那 8 字节余数没抹平的话，`WriteFile` 有时能扛、`ExitProcess` 一定崩——症状是"输出全对、退出码 `0xC0000005`"，最难查。0.4.0 起由 `PAR` 自动补，测的时候用 `op_exit(3)` 这种非零退出码去看，比看输出更可靠。
- **`print` 会冲掉 `rax`**。想"先打印标签、再打印刚才算出来的值"是错的，标签要在计算之前打（样例里都是这个顺序）。
- **调试用 `system()` 跑崩掉的 exe 会卡住**：`0xC0000005` 会拉起 WER 弹窗，`system()` 一直等到弹窗关掉。查这种问题改成在 PowerShell 里 `Start-Process` + `WaitForExit(4000)` + `Kill()`，4 秒拿不到退出码就先杀掉。
