# W3 · ImporLM-mini 训练落成

W3 的第 2 件事（在 Impor 里真正训一个模型）跑通了。不是调 API、不是套 numpy，
是用 Impor 自己写的 ImporML 自动求导，在 Impor 编出来的独立 exe 里完成了训练、存盘和续写。

## 结论先行

| 项 | 值 |
|---|---|
| 规模 | d=32 / 2 层 / 4×FFN / 上下文 32 / 字节级词表 256 |
| 参数 | 35 个 Tensor（Embedding + 2×(4 组注意力 + 2 组 FFN + 2 个 LayerNorm) + 输出投影） |
| 语料 | 仓里 8 个 `.impor` 源码的 ASCII 字节，29218 字节 |
| 训练 | 2000 步，**385 秒**，0.19 秒/步 |
| 收敛 | loss **5.464 → 1.107**（后半程稳定在 1.0–1.5） |
| 产物 | `imporml_mini.iwa` 864 KB 权重；`lm.exe` 1.74 MB（训练+评估+续写）；`lm_complete.exe` 1.77 MB（加载权重做补全） |

2000 步末段的 loss：

```
step 1400  1.887       step 1600  2.637
step 1500  1.029       step 1700  1.565
step 1800  1.111       step 1900  1.018
末步       1.107
```

对数词表上限是 ln(256)=5.545，所以这一步是真的从「什么都不懂」训到了「学会了字节分布」。

## 继续写出来的东西

前缀取自语料里的一段真实代码 `red, labels, classes)` + 换行 + `    var pr`，温度 0.8 采样 64 字节：

```
es += os(us)
             tat = 0
          raref [i
      rarap
```

单词是拼的（`os(us)`、`raref`），但**形态是对的**：缩进层级、`+=`、`= 0` 赋值、`[i` 索引、
括号闭合、换行节奏都出来了。这是 d=32 两层容量的天花板——它学到了「Impor 代码长什么样」，
还没到「单词是什么」。

## 两个时间数字，说明为什么必须上 C 后端

| 运行方式 | 每步耗时 | 2000 步 |
|---|---|---|
| `impor run`（解释器） | 142 秒 | 约 79 小时 |
| `lm.exe`（C 后端 + gcc -O3） | 0.19 秒 | 385 秒 |

**差 470 倍。** 这正是 W3 第 1 件事（把 C 后端缺口补齐、让 ImporML 脱离解释器）的直接回报：
同一个 `import imporml as ai`，编成 exe 之后就从一个跑不动的玩具变成能干活的训练器。

`build` 本身 125 秒，其中 gcc -O3 占 120 秒、转译只要 3 秒。

## 模型结构

ImporML 自带的层里，注意力**没有 causal mask**（`iwa_layer` 注释明写「无 mask」）。字符级
语言模型必须只能看到前面的字节，否则在预测下一个字节时会直接看到答案。所以这一层是自己拼的：

```
q,k,v = linear(x, W)                       ← iwa_nn 的 linear
s     = scale(matmul(q, transpose(k)), 1/√d)
m     = add(s, mask)                        ← mask: 上三角填 -1e9，req=false 常量
p     = softmax_t(m)                        ← 按行 softmax
ctx   = matmul(p, v)
out   = linear(ctx, W_o)
```

整条链都可微，反向由 `iwa_core` 的 `bw_matmul` / `bw_softmax` / `bw_linear` / `bw_add` /
`bw_scale` / `bw_transpose` 走通，不需要手写梯度。

训练闭环：`forward → softmax_xent(logits, next_bytes) → backward() → opt.step() → opt.zero_grad()`。
`Adam.step()` **不会自动清梯度**，`zero_grad()` 必须显式调。

## 想放大，只改这几个常量

```impor
var DIM = 32        // 128
var LAYERS = 2      // 4
var TL = 32         // 256
var STEPS = 2000    // 按需
```

粗估：单步耗时大致随 `LAYERS × (TL²·DIM + TL·DIM²)` 走。d=64 / 2 层 / T=96 大约是现在的
6–8 倍（每步 1.2–1.5 秒）；再往上到 d=128 / 4 层 / T=256 就是每步数十秒的量级，
在本机（Ryzen 5 7520U、无 CUDA）不适合一次会话跑完，得靠后台挂或者分片。

语料也可以换：改 `main()` 里的 `files` 列表即可，`CORPUS_LIMIT` 是总字节上限。

## 这一轮踩到的坑（都会再咬人，记下来）

**1. `core.uniform` / `core.zeros` 产出的 Tensor 是 `req=false` 的常量**

ImporML 的口径是：**只有 `xavier` / `zero_param` / `param` 造出来的才是可训练参数**。
用 `uniform` 造权重时整张网络的权重全是常量，反向传播不会给它们梯度。

症状很有误导性：`loss.backward()` 正常返回，`opt.step()` 里 `p.grad[i]` 抛
`IndexError: list index out of range`，而 traceback 会指到调用栈上层的另一个函数去
（我因此先怀疑过 `add` 的反向和 Adam 的实现，都白查了）。真正的信号是打点打出来的
`grad 长度 = 0`——不是 `None`，是**空数组**。

**2. `arrinsert` / `arrremove` 返回新数组，`arrappend` / `arrpop` 原地修改**

```impor
arrinsert(a, 0, 9)        // 丢弃返回值 → 静默 no-op
set a = arrinsert(a, 0, 9) // 正确
arrappend(a, 9)            // 原地生效
```

这个坑的杀伤力在：`while len(ctx) < TL → arrinsert(ctx, 0, 32)` 会变成**死循环**。
而且解释器和 C 后端行为完全一致，不是后端 bug，是纯不可变语义。
（口径探针：`w3_arr_semantics.impor`）

**3. 打印字节要用 `chr`，但 `chr` 给的是 Unicode 码点，不是 UTF-8 字节**

`chr(200)` 是 `È`（U+00C8），不是某个字节。用字节写中文 UTF-8 会直接拼出乱码。
所以这个模型的语料只取 ASCII（`b < 128`）——中文在 UTF-8 里是多字节，拆成单字节既不是
完整字符、又白占词表；而这个模型要学的是关键字、缩进、括号，ASCII 已经够了。

## 复现

```powershell
$py = "D:\编程软件\python3.11\python.exe"
$m  = "C:\Users\41482\Desktop\Impor_Master_Files\About_Impor\Impor 5.18.0"
$env:PYTHONPATH = $m; $env:PYTHONIOENCODING = "utf-8"; $env:IMPOR_RUN_NATIVE = "0"; $env:IMPOR_LANG = "zh"
Set-Location "C:\Users\41482\Desktop\Impor_Master_Files\ImporWorkAI\lib"

# 编成独立 exe（约 125 秒，gcc -O3 占大头）
& $py -m impor build .\imporml_lm.impor -o lm.exe --no-cache

# 训练 + 存盘 + 续写（约 385 秒）
.\lm.exe
```

想直接看解释器版本（会很慢，142 秒/步，只适合改代码时冒烟）：

```powershell
& $py -m impor run .\imporml_lm.impor
```

## 局限（照实写）

- **容量**：d=32 两层，续写只到「形态对、词不对」，这是规模决定的，不是 bug。
- **抖动**：每步只取一个样本、lr 固定无衰减，loss 在 1.0–3.3 之间跳；要看趋势别看单点。
- **没有验证集**：这份训练本身就是过拟合演示——864 KB 权重对 29 KB 语料，明显在记忆。
  要评估泛化，得切 held-out 段并加一段只在验证集上前向的日志。
- 位置编码只用了 sin 一路（没有 cos 配对），够用，但不是标准写法。

---

# 补记：held-out 评估与补全接口（同日第二段）

训练跑通只是「能训」。要判断它到底会不会补，必须把**没参与训练的文件**留出来量。

## 语料划分

| 用途 | 文件 | 字节 |
|---|---|---|
| 训练 | `iwa_util` `iwa_metrics` `iwa_io` `iwa_loss` `iwa_train` `iwa_math` `iwa_nn` `iwa_optim` | 32 457 |
| **留出** | `iwa_export.impor` `iwa_data.impor` | **12 252** |

## 评估口径

一个窗口一次 forward 出 TL=32 个「下一字节」预测，所以 24 个窗口 = 768 个预测样本。
排名不用排序：`rank = 1 + 分数大于 y 的字节个数`。基线是「全猜最常见字节」。

| 集合 | top-1 | top-5 | 样本 |
|---|---|---|---|
| 训练集 | 0.432 | 0.706 | 768 |
| **留出集** | **0.516** | **0.736** | 768 |
| 基线（全猜空格 32） | 0.405 | — | — |

**留出集 0.516 明显高于基线 0.405**，说明模型学到的是局部上下文结构，不是先验分布；
留出集甚至比训练集高，说明 `iwa_export` / `iwa_data` 比 `iwa_nn` 规整得多，训练集里更难的样本拉低了均值。

数字要照实读：这 0.516 里有大量「缩进空格、换行、`+=`」这种强规律字节撑着，
不代表它会拼标识符。

## 补全实测：两种滚法

加载 `.iwa` 权重（不重训），拿留出集 `iwa_data.impor` 第 2000 字节处做补全：

```
上下文：         j += 1
        arrappen
真实后续：d(out, row)
        i += 1
    return out

// one-hot 
def oneho

预测（真值滚）： (prru lera
         r=  l.     efura =rru     ref-irus ef  r lu
逐字节命中：25 / 64

自由续写： = prrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrr
```

两条结论，都直接影响接口设计：

**1. 认词能力到不了标识符。** 上下文是 `arrappen`，真实下一字节是 `d`（拼成 `arrappend`），
模型给的是空格——它判断「这行结束了」。d=32 / 2 层的容量记不住完整单词，只记得住语法骨架。

**2. 贪心自由续写必然塌缩。** 用模型自己的输出往前滚 64 步，结果退化成一串 `r`。
这是自回归的误差累积 + 高频字节吸引子，不是 bug。所以：

> **补全接口不能「一次给 64 字节」。** 要么限制在很短（几个字节 / 一个 token），
> 要么加 top-k 采样 + 置信度阈值 + 「预测不确定就别弹」的退出条件。

## 补全接口的形态

`imporml_lm.impor` 里加了一个 `MODE` 常量切换两种形态（编译期决定）：

```impor
var MODE = "train"     // 训练 + 评估 + 续写
var MODE = "complete"  // 加载 .iwa 权重，只做补全，不重训
```

补全侧用的 API 就两个：

```impor
var model = new MiniLM(VOCAB, DIM, LAYERS, TL)
var ps = model.all_params()
ai.load_into("imporml_mini.iwa", ps)   // 按 all_params() 顺序原地灌权重
```

`load_into(path, params)` 要求参数顺序与保存时一致——保存的就是 `model.all_params()`，天然对齐。
加载本身 7.6 秒里几乎全是进程启动，权重读取可忽略。

## 现在这条线的位置

| 关 | 状态 |
|---|---|
| 数据 + 训练 + 存盘 | ✅ |
| held-out 评估 | ✅ 留出集 top-1 0.516 / top-5 0.736，高于基线 0.405 |
| 补全接口（加载权重、teacher-forcing / 自由续写两种滚法） | ✅ |
| 限长 / top-k / 置信度阈值 | ❌ 下一步 |
| 推理提速（KV cache） | ❌ 现在单次 forward 约 0.06 s（推算） |
| 接 LSP `impor_lsp` | ❌ 完全没接 |

下一关应该是「限长 + 置信度」：把 `GEN_LEN` 降到 1–4 字节、给 top-1 概率设阈值
（低于阈值返回空、不弹提示），这样才可能变成一个不烦人的补全器。
扩容（d=64）排在它之后——先让接口可用，再谈质量。
## 补记三：阈值扫描、延迟实测与 W3 收尾

### 精度—覆盖率曲线（留出集 768 个位置）

每个位置取 top-1 的 softmax 概率，按阈值放行。这就是补全器"敢不敢给建议"的旋钮：

| 阈值 | 覆盖率 | 精度 | 解释 |
|---|---|---|---|
| 0.15 | 0.910 | 0.528 | 几乎每个位置都说话，一半是错 |
| 0.25 | 0.721 | 0.619 | |
| 0.35 | 0.611 | 0.682 | |
| **0.45** | **0.539** | **0.717** | **推荐工作点** |
| 0.55 | 0.483 | 0.763 | |
| 0.70 | 0.392 | 0.814 | 只在很有把握时说话 |

阈值 0.45 时，一半位置沉默、说话时七成对——这是 IDE 行内补全可接受的水准。想更安静就抬到 0.7。

### 延迟

- A 段 64 步 3281–4033 ms，**单步 51–63 ms**（波动来自机器负载）。
- 补 4 字节 ≈ 200–250 ms。行内补全可用，但偏慢；原因是每步都整窗重算，无 KV cache。

### 限长补全实测（阈值 0.45，每处最多 4 字节）

| 真实后续 | 模型输出 |
|---|---|
| `d(out,` | 不给建议 |
| `[]` + 换行 | 不给建议 |
| `arrapp` | 给 4 个空格 ❌ |
| `lasses` | 不给建议 |
| `abels)` | 不给建议 |
| `bset(` | 给 `r` ❌ |

2 次开口、0 次命中。和 72% 精度不矛盾——样本只有 6 个，且这几处都在**没见过的标识符词尾**。这印证了上一节结论：35 万参数的模型学得到语法骨架，学不到标识符。

### 关于关 4「接 impor_lsp」：不做，理由是技术性的

`impor_lsp` 是独立原生线（`launcher\impor_lsp.impor` + `tools\impor_lsp.c`），`lib` 里没有任何补全实现。把 51 ms/步的字节级模型挂进行内补全会直接破坏打字体验，而且它自由续写会塌缩成 `rrrr…`，必须靠"只排序不给新词"来兜底。

**稳定版接入的正确形态**（也是后续该走的路）：

1. **局部规则补全先出候选**（确定性，零延迟）：行尾 `:` 补缩进、`{` 补 `}`、`def ` 补 `name(params)` 骨架、`import ` 从 `impor/pkg` 索引列包名、括号配对提示。
2. **LM 只做 rerank**：候选集限定为"本文件已出现过的标识符"，模型只排序、永不生成新词。这样小模型拼不对标识符的短板被绕开，也不会产出幻觉。
3. LM 延迟压到 10 ms 以内（KV cache / 缩窗口）再考虑接管行内补全。

### W3 四关状态

| 关 | 内容 | 状态 |
|---|---|---|
| ① | 补 C 后端缺口，ImporML 脱离解释器 | ✅ 完整 exe，数值逐字节一致，171 项回归 0 失败 |
| ② | ImporLM-mini 训练 | ✅ d=32/2 层/TL=32，2000 步，留出集 top1 0.516（基线 0.405） |
| ③ | 补全接口 + 阈值 + 延迟 | ✅ 两态 MODE、阈值扫描、限长早停，51–63 ms/步 |
| ④ | 接 impor_lsp | ⏸ 不做（见上），给出 rerank 接入设计 |

源码现为 `MODE = "complete"`（产品态）。要重训：把 `MODE` 改回 `"train"` 再 build。