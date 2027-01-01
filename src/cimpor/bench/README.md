# 基准复现

三个负载别混着报，口径见 CImpor\README.md 的实测表。

## 原生
```powershell
$p = "C:\Users\41482\Desktop\Impor_Master_Files\About_Impor\Impor 5.18.0"
& "$p\impor\imporc.exe" build "CImpor\bench\loop.impor" -o "$env:TEMP\loop.exe"
Measure-Command { & "$env:TEMP\loop.exe" }
```

## IR 解释器
```powershell
cd "C:\Users\41482\Desktop\Impor_Master_Files\About_Impor\Impor 5.18.0"
python -m impor ir ..\..\CImpor\bench\loop.impor --run
```

## CPython
```powershell
python "CImpor\bench\loop.py"
```

`Measure-Command` 会把进程启动算进去：本机空产物 55 ms、空 CPython 106 ms，小负载必须扣掉底噪再比。
