# 三门峡外高整合包 · 0.1.0 预览版

当前版本仅开放校园室外参观，暂无独立玩法。无需安装生化模式。GitHub 仅提供源码和构建说明，完整整合包发布后可在 [Steam 创意工坊](https://steamcommunity.com/sharedfiles/filedetails/?id=3867707715) 订阅。

订阅并启用后重启游戏。进入房间，在课前打开 **设置 → 三门峡外高 → 前往三门峡外高**。从行政楼前的升旗广场出发，可步行参观教学区、连廊下方、餐厅和公寓周边及运动场。室内和楼上走廊暂未开放。

同一页可返回出发位置，准备上课时会自动结束参观。传送只影响自己。联机时房主和客机都需要启用同一版本。仅提供电影画质，需要支持 BC6H、BC7 和 BC5 的显卡。

## 从源码构建

Git 仓库仅包含源码、资源生成脚本和工程配置。先按仓库根目录说明设置 `Directory.Build.props` 中的游戏路径。直接运行 `dotnet build Sanmenxia/Sanmenxia.csproj` 可以检查代码，缺少生成资源时会跳过游戏目录部署。

完整构建使用 Windows、.NET SDK、游戏本体、Blender 4.5 LTS、Python 及系统字体 `simkai.ttf` 和 `STXINGKA.TTF`。在仓库根目录执行以下 PowerShell 命令，将第一行替换为本机 Blender 路径。生成脚本会覆盖同名模型与烘焙输出。

```powershell
$blender = 'C:\Program Files\Blender Foundation\Blender 4.5\blender.exe'
python -m pip install numpy scipy numba texture2ddecoder
python -m pip install --target Tools/out/smxlibs ispc_texcomp==1.0.1
& $blender -b --factory-startup --python-exit-code 1 --python Tools/smx_campus.py -- --cover-only
python Tools/smx_look.py
foreach ($step in 'smx_cubemap', 'smx_gi', 'smx_landscape') {
    & $blender -b --factory-startup --disable-autoexec MapModels/Sanmenxia/Sanmenxia.blend --python-exit-code 1 --python "Tools/$step.py"
    if ($LASTEXITCODE) { throw "$step failed" }
}
python Tools/smx_radiance.py
python Tools/verify_smx.py
dotnet build Sanmenxia/Sanmenxia.csproj -c Release
python Tools/verify_smx.py Sanmenxia/bin/Release/netstandard2.1/Sanmenxia.dll
```

工程会嵌入 `Sanmenxia/Maps/` 下的四份生成资源和一张封面。构建时优先选用本地游戏截图 `MapModels/Sanmenxia/Unity/行政楼.png`，没有截图时使用脚本渲染的 `升旗广场.png`。发布版使用游戏截图，因此从源码重新生成的封面可能不同。

校园布局参考 [DriverAkarin 的公开航拍](https://www.bilibili.com/video/BV1wv4y167fT/) 和校园照片，建筑细节与绿化经过简化。
