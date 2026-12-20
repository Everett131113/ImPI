# 四则运算库（标准 Impor 库包范例）

这是最小的一个「能装、能 import、能被别人用」的库。

## 结构

```
calc/
  impor.toml    工程清单
  calc.impor    实现（文件名必须和包名一致，import 才找得到）
  README.md
```

## 用

```impor
import calc
print(calc.add(2, 3))
```

## 发布到公共源

```powershell
python -m impor pkg pack calc
```

打出 `dist/calc-1.0.0.zip` 后提交到包仓库即可。
