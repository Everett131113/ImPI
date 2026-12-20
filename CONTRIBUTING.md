# 往 ImPI 投包

ImPI 是 Impor 的包仓库。任何人的库都能进来，但每一条都要过审 —— 因为包装上之后，别人在任何目录 `import` 它，等于在别人电脑上跑你的代码。

## 什么样算合格的包

一个最小可用的库就三个文件：

```
mylib/
├── impor.toml
├── mylib.impor
└── README.md
```

`impor.toml` 必须是**标准格式**，要有 `[project]` 段：

```toml
[project]
name = "mylib"
version = "1.0.0"
entry = "mylib.impor"
description = "一句话说明这个库干什么"
```

> 老的扁平格式（顶层直接写 `name = "..."`，没有 `[project]`）会被包管理器直接拒绝。

`mylib.impor`：

```impor
def hello(name)
    return "你好, " + name

export hello
```

> Impor 用缩进分块，**没有花括号、没有冒号**；函数用 `def`（不是 `fun`），末尾要 `export` 出去，否则 `import` 不到。

**六条硬要求：**

1. 入口文件真的存在，别人 `import <包名>` 能跑通
2. 函数用 `def name(参数)` + 缩进函数体，结尾 `export name`
3. 变量要写 `var x = 1`，不能直接 `x = 1`（否则报 `E1008 Impor has no implicit globals`）
4. 包名只能小写字母、数字、下划线，且不能和已有包重名
5. `description` 一句话说清这个包解决什么问题——空着投稿工具直接拒，因为索引和包列表都读它
6. 有 `README.md`，里面有一段能直接粘过去跑的示例

前四条是最容易踩的。有投稿第一次就写成 `fun hello(name) { ... }`，装上了但一 import 就报 `E1008`。

想照着抄，看仓库里的 `calc` 包就知道了。

---

## 方式一：提 PR（推荐）

```bash
# 1. fork 后 clone
git clone https://github.com/<你的用户名>/ImPI.git
cd ImPI

# 2. 打包并自动更新 index.json
python tools/submit.py <你的包目录> --repo .

# 3. 提交
git add .
git commit -m "add mylib 1.0.0"
git push
```

然后在 GitHub 上开 PR。

`submit.py` 会做四件事：按仓库规则确定性打包（同内容永远同一个 sha256）、算哈希、把条目写进 `index.json`、把源码展开到 `src/<包名>/`。

最后那件是为了让你被审得清楚：zip 在 GitHub 上是 binary，点不开；有了 `src/`，审核者在 PR 里看到的就是一行行代码，能直接指出第几行有问题。它只用 Python 标准库，**不需要装 Impor**。

如果它提示"已存在"，说明版本号撞了，改个版本号再来。

---

## 方式二：开 Issue（不碰 git 也能投）

[点这里开一个投包 Issue](../../issues/new/choose)，按模板填：包名、版本、说明、入口文件，最后把打包好的 `.zip` 直接拖进输入框。

我审核后会跑脚本合并进去。

打包方法：在你的包目录里执行

```bash
python tools/submit.py <包目录>
```

它会在 `dist/` 里生成 zip，并打印正确的 `index.json` 条目。

---

## 方式三：邮件

不想用 GitHub 也行，把 zip + 上面那段 `index.json` 条目发到 GitHub 主页上的邮箱。合并后会在 Issue 里回复你。

---

## 我会看什么

我会**真的跑一遍**，不是看看就过：

| 检查 | 说明 |
|---|---|
| 源码能直接读 | PR 里必须能在 `src/<包名>/` 看到代码。只有 zip 的退回去补，否则只能靠简介猜 |
| `import <包名>` 能用 | 装到全局库，在空目录里 import，看有没有输出 |
| 没有恶意行为 | 读用户私密文件、偷偷联网上传、删东西 —— 有就直接拒 |
| 版本号合规 | 同一个版本号不能覆盖已发布的内容 |
| 描述和代码一致 | 不只看措辞，对照代码；写「全能工具包」实际只有一行加法的，算没说清楚 |
| README 里有能跑的示例 | 不是「用法见上」，而是复制过去就能出结果的一段 |
| 包名不撞车 | 撞了就换前缀，比如 `你的名字_mylib` |

按三问判断，缺哪条就退哪条：

1. **解决什么问题**（`description`）
2. **别人怎么用**（README 里的示例）
3. **哪里验证过**（跑过什么、结果是什么，不是「应该能跑」）

## 为什么必须审核

PyPI 也审，理由一样：包管理器是"别人一句话就在你机器上执行代码"的通道。这个仓库现在只有我一个维护者，所以审核慢一点，但每个包都会实际跑。

## 被拒了怎么办

会告诉你缺的是三问里的哪一条，而不是只说「不行」。最常见的是 `impor.toml` 格式不对、入口文件名和包名对不上、`description` 空着、或者只交了 zip 没交 `src/` —— 改完重投就行，不用换包名。
