# 变更记录

## 0.4.0 — 2027-01-01（M2.5：接 IR）

从"手调发射器排程序"变成"能吃 imporc 已解析的 IR、并且排出来的 PE 真能跑"。

- 新增 `impe_asm.impor`：**IR 前端 / 编码器**。吃 imporc 那套 `asm { }` 的 asm 行
  （`reg` / `imm` / `mem` / `ind` 四类操作数，`mov/add/sub/cmp/xor/and/or/shl/shr/imul/inc/dec/jmp/jcc/nop/ret`），
  自己排序言与收尾、自己回填 rel32、自己按名字记槽，输出机器码。
  **不重写 parser、不碰 .impor 源码**——仓库里唯一"已定义、已解析、已能编码"的 IR 形态就是 asm 行。
- 新增 `ircheck_impe.impor`：与 imporc 逐字节对拍。48 行语料经 imporc 编出 191 字节（含 4 字节收尾），
  去掉收尾 187 字节，ImPE 编同一批 → **187 字节逐字节全等，0 处差异**，4/4 通过。
- 新增 `samples_asm.impor` + 重写 `demo_asm.impor`：三段 asm 块（槽+后向条件跳 / imul 循环 / 位运算+`[reg]` 读回），
  881 字节机器码 → 8704 字节 PE，输出 `5050 / 3628800 / 427`，退出码 0，输出恰好 70 字节。
- **栈对齐自愈**（这一轮真正解决的那个崩溃）：入口处 `rsp%16==8`，Win64 要求进 `call` 是 `0`。
  新增 `PAR` 记账（`op_begin_n` 减 `8+frame`、`op_end` 还原）、`par_pad_open()` / `par_pad_close()`
  在所有 `call` 点（`gen_flush` / `gen_write_off` / `op_print_strvar` / `op_call` / `op_exit`）自动补撤 8 字节，
  外加 `op_entry()` 给"不打算写序言"的程序开场。**M0–M2 的字节流一个字节没变，44 项照样全绿。**
- 自测从 44 项扩到 60 项：新增 IR 层 14 项 + 能力清单 2 项，其中三条是回归护栏——asm 序言字节、
  `49 89 E2`（`mov r10,rsp`）、"不写序言的程序退出码也必须是 0"。

两次崩溃的教训（都写进 README 与自测）：

1. `mov r10, rsp` 的编码连错两版：`49 89 E0` 是 `mov r8,rsp`（r10 一直是垃圾，一碰槽就崩），
   `4C 89 D4` 是 `mov rsp,r10`（把栈指针写坏，连空块都崩）。正确是 `49 89 E2`。
   `89` 的方向是"目标在 r/m 字段"，抄反就等于把寄存器写反。
2. `test rdx,rdx` 那类"输出全对、退出码 `0xC0000005`"的怪事，根因是栈没对齐而不是数据算错。

另外记一条 imporc 的 bug（**故意不复制**）：`mi_ax_slot` 用 `",名字="` 查表，第一笔登记没有前导逗号，
导致第一个被登记的变量第二次出现时会被重新分到下一个槽。ImPE 改为按名字查全表，同名永远同槽。

## 0.3.0 — 2027-01-01（M2）

从"算得对的 exe"变成"符合 Impor 语义、还认识字符串的 exe"。

- 新增地板除法：`gen_floor_fix()` 是 idiv 之后的符号修正段（`test rdx,rdx` → 同号跳过 → `dec rax` / `add rdx,rcx`），
  `op_div_slot` / `op_div_int` 走它，`op_idiv_slot` 保留 C 的截断语义只作对照。
- 新增地板取模：`op_mod_slot` / `op_mod_int`，修完商再把余数搬回 `rax`，结果与除数同号。
- 新增字符串变量：`op_str_at(offslot,lenslot,s)` 用 `lea rax,[rip+disp]` 现取实地址、长度存"不含换行"，
  `op_str_len` / `op_str_copy` / `op_print_strvar`（写 长度+1 字节）。
- 新增字符串相等：`op_str_eq` 先比长度再逐字节，是本库第一条"在生成代码里跑循环"的算子（80 字节）。
- 新增 `samples_impe.impor`：那个"一个 exe 跑十一件事"的程序搬到库里，`demo` 与自测共用一份，不再两处各写一遍。
- 自测从 30 项扩到 44 项，新增 39 字节 / 80 字节的发射长度护栏、`48 85 D2` 回归护栏，
  并把判据从"含某个数字"改成"错开取值 + 钉住输出总字节数"。

实测：`demo_impe.exe` = 2145 字节机器码 + 8704 字节 PE，跑出
`5050 / 3628800 / 55 / -24 / 20 / -19 / 7 / ImPE M2 / ImPE M2 / 4321 / 4320`，
退出码 0，输出恰好 55 字节。

语义对拍（同一份算式，两边同结果）：`div(-700,30)=-24`、`(-700)%30=20`、`701%(-30)=-19`。
顺带纠正一处口径：**Impor 的 `/` 是真除法（出浮点）**，地板除是 `div()`，本库对齐的是后者。

修掉的一个坑：指令字节表里把 `test rdx,rdx` 的 `0x85` 写成十进制 `85`（＝`0x55`＝`push rbp`），
产物一跑就 `0xC0000005`。现在自测钉住"修正段首三字节必须是 `48 85 D2`"。

## 0.2.0 — 2027-01-01（M1）

从"能吐一个会打印的 exe"变成"能吐一个算得对的 exe"。

- 新增栈帧：`op_begin_n(n)` / `frame_size(n)` / `slot_disp(slot)`，帧大小按 16 对齐。
- 新增局部变量：`op_slot` / `op_set`，slot 从 `[rbp-8*(i+1)]` 取。
- 新增整数算术：`op_int` / `op_add_slot` / `op_sub_slot` / `op_mul_slot` / `op_idiv_slot` / `op_inc` / `op_add_int` / `op_sub_int`。
- 新增比较与分支：`op_cmp_slot` / `op_cmp_int` / `op_jmp` / `op_je` / `op_jne` / `op_jl` / `op_jle` / `op_jg` / `op_jge` / `label` / `jump32`，
  前向跳转传 0 留空、后向跳转立即回填，都用 `relto` 收口。
- 新增函数：`fn_begin` / `fn_pos` / `fn_count` / `op_param` / `op_args_open` / `op_arg_put` / `op_args_close` / `op_call` / `fn_link`，
  最多 6 个实参，支持递归，调用 rel32 在 `fn_link` 时统一回填。
- 新增 `em32`（指令里的 imm32 / disp32）、`args_total`、`op_print_rax`。
- 自测从 20 项扩到 30 项，加了 M1 的三段真结果。

实测：`demo_impe.exe` = 879 字节机器码 + 8704 字节 PE，跑出 `5050` / `3628800` / `55`，退出码 0。

修掉的两处（都是这一轮真踩到的）：

1. 块里 `set` 外层 `var`，C 后端生成错名字（`_f_reg undeclared`，提示 `_b_reg`），
   `op_args_close` 因此编译失败。改成用 `i % 4` / `int(i/4)` 算，不写 `if`。
2. 实参先 `push` 会在递归窗口里把 rsp 弄成 8 字节错位，被调函数里的 `WriteFile` 就在错位上跑。
   改成 `op_args_open` 开对齐暂存区 + `op_arg_put` 落值 + `op_args_close` 统一搬寄存器。

## 0.1.0 — 2027-01-01（M0）

第一个闭环：**自己拼出来的 PE 真的能跑**。

- 新增字节层：`by` / `u32` / `put16` / `put32` / `put64` / `padto` / `put32at`。
- 新增机器码缓冲：`reset` / `code_len` / `em` / `emq` / `here` / `fix32` / `fix64` / `relto`。
- 新增字符串常量池：`chcode` / `addstr` / `strlen_at` / `strpool_len`，同串去重、自动补换行。
- 新增 x64 发射器（M0）：`op_begin` / `op_end` / `gen_udigits` / `gen_sdigits` / `gen_flush` / `gen_printf` / `gen_write_off` / `op_print_int` / `op_print_str` / `op_exit`。
- 新增 PE32+ 组装：`build` / `write_exe`，单 `.text` 节、节 VA 4096、文件 512 + 8192 字节，
  导入 `kernel32.dll` 的 `GetStdHandle` / `WriteFile` / `ExitProcess`。
- 新增能力清单：`features` / `unsupported` / `code_capacity` / `str_capacity`，承接不了就明确拒绝。
- 自测 `selfcheck_impe.impor`：20 项，全部对着具体字节验，最后真跑一次产物核输出。

修掉的三个坑：

1. 模块级全局必须集中声明在文件最前面——函数体里 `set` 一个尚未声明的全局，
   编译期直接 E1008（报错里名字还被加了 `imx_` 前缀）。
2. `fix64` 写负数必须补高 32 位的符号扩展，否则 `-13` 落成 `0xFFFFFFF3`，
   产物打印出 4294967283。
3. 数据目录里的导入表 RVA 在文件偏移 208（88 + 112 + 8），不是 120。

## 未做（写在这里防止误以为做了）

- 没有走 `imporc` 默认路径，`impor build` 行为一点没变。
- 没有前端：本版只吃"手工列的机器码意图"，不吃 `.impor` 源码（M2 的 IR 那一半还没开工）。
- 没有接线发布包：本目录是源码正源，真要发出去还得落一份进 `impor\lib\std\`。
- 没有浮点：`/` 这个真除法本版给不出，只能用 `div()` 对应的 `op_div_*`。
- 没有堆：字符串变量只能指向常量池里的串，不能拼接、不能从运行时造新串。

