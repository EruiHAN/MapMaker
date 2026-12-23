# 将 GIS 线和点投到最终底图

目标是同一镜头、同一 DEM、同一变形和画幅。山背面的线仍然连续保留，不做深度剔除。零高程平面只用于用户明确接受平面近似时。不要从彩色底图描线代替有坐标的几何。

## 一　取得已确认画面的投影网格

在 2.6.3 分享版解压目录中优先使用已打包的命令。两条命令分别等价于下文的 Python 脚本。打包版复用内置渲染器，无需额外源码、Python 或图形库。等待进程结束后检查退出码和输出，失败时核对输入参数。在普通源码环境走下文的 Python 路径。

~~~powershell
$p = Start-Process -FilePath .\MapMaker.exe -ArgumentList '--atlas-grid "job.json" "grid.npy"' -WindowStyle Hidden -Wait -PassThru
if ($p.ExitCode -ne 0) { throw "生成网格失败" }
$p = Start-Process -FilePath .\MapMaker.exe -ArgumentList '--atlas-svg "grid.npy" "uv.json" "svg_v01"' -WindowStyle Hidden -Wait -PassThru
if ($p.ExitCode -ne 0) { throw "投影失败" }
~~~


由助手执行。先在项目下建独立工作目录，记录每图一次运行的输入与输出。以下命令从 Skill 根目录运行，路径换成对应项目的实际路径。不要混用不同图的网格或复用未经核实的旧预设。

内置 [capture_grid.py](../scripts/capture_grid.py) 适配已测试的 MapMaker 2.6.3 非 Geo 模式 OpenGL 路径。需要桌面 OpenGL 3.3、Python 和受信任的匹配源码。只在项目临时目录复制本地 render.py、dataio.py、natural.py、sculpt.py、localtone.py、rounding.py、optics.py，禁止导入来历不明的脚本。不要改安装目录。测试环境为 Python 3.12、numpy 2.3.5、moderngl 5.13.0、glcontext 3.3.0、rasterio 1.5.2、pillow 13.0.0 和 affine。缺包时在隔离环境补齐，不改 Pro 环境。

从实际导出时的 Renderer.load 和 draw 调用记录 DEM、读取上限 cap、质量 quality、画幅 size、完整有效设置 display。优先使用与定稿匹配的导出记录。若缺失，在受信任项目副本里复现该次导出并记录传参，对照定稿后使用。确认已应用相机锁定和导出模式，不能把预设文件中的某组相机字段一律当成最终值。显示参数应包含实际的 yaw、pitch、roll、zoom、px、py、proj、pivot、focal、fish_angle、subdiv、rounding、ridge、displace、grain_seed 等及渲染器其余所需字段。

用 UTF-8 写 job.json，单个对象。以下结构中的空 display 必须替换为完整对象。所有数字都按当前图确定，DEM 路径相对该 JSON 或使用绝对路径。

~~~json
{"dem":"scene/area.tif","size":[4096,3777],"display":{},"cap":4096,"quality":1}
~~~

~~~powershell
python -B -X utf8 .\scripts\capture_grid.py "D:\项目\计算\src" "D:\项目\计算\job.json" "D:\项目\计算\grid.npy"
~~~

脚本校验 render.py 版本，在独立进程复用顶点变换，去掉分块偏移和子像素抖动，读取整个网格的裁剪坐标 X、Y、W。记录网格尺寸和相机参数对应关系。版本校验仅覆盖主渲染文件，还需核对依赖与本次输出。若改版、使用其他渲染器、Geo 或有额外二维变形，先查实际变换并在项目副本适配、验证。不要跳过版本检查硬套。只有截图时可做标明近似的控制点配准，不能承诺精确复刻。

## 二　准备 UV 数据并输出 SVG

1. 将原始矢量重投影到实际使用的 DEM 坐标系。先裁到栅格足迹，拆分多段几何。跨界线要保留交点，不要把一串界外点直接压到边缘。面状湖库若要填充，另处理闭合环、内洞和画幅裁切。内置脚本处理点、折线及水面轮廓，不生成填充面。
2. 正北朝上的栅格按外缘算 u=(x-west)/(east-west)，v=(north-y)/(north-south)。旋转或切变栅格用逆仿射得到像素坐标再除以宽、高。检查源图是否曾重采样、翻转或裁边。仅容许浮点舍入级越界修正。
3. 按下例写 uv.json。示例均为虚拟数据。size 必须与网格对应的完整画幅一致。id 全图唯一，id 与 group 不含空格，name 只放正式名称。分段保留父 ID 对照。width 是预览像素宽度，生产线宽取 Illustrator 范例。水系名称参考点与水系线分开归组。

~~~json
{"size":[4096,3777],"features":[
  {"kind":"point","id":"示例市_001","group":"市","name":"示例市","uv":[0.36,0.45]},
  {"kind":"line","id":"示例河_001","group":"水系03","name":"示例河","width":2.5,"uv":[[0.23,0.39],[0.27,0.42],[0.30,0.49]]}
]}
~~~

~~~powershell
python -B -X utf8 .\scripts\project_svg.py "D:\项目\计算\grid.npy" "D:\项目\计算\uv.json" "D:\项目\计算\投影_v01"
~~~

[project_svg.py](../scripts/project_svg.py) 只需 NumPy。它在穿越网格三角形的边界处细分线段，先插值 X、Y、W 再做透视除法，仅裁画幅。输出目录须为新路径。按输入类型生成 line.svg、point.svg，按类别和对象嵌套编组，audit.csv 留存原名、编号、点坐标及可见性。需要独立文件时按类分别运行，保持同一 viewBox。若成图有外部裁剪、非等比缩放或附加畸变，对 SVG 和核对坐标同步施加相同变换。

## 三　给设计师看得见的核验结果

- 检查编号唯一、各组数量、图外和退化要素、重名、接点、断线、误跨河段。验证主支流关系要追溯数据。原有断河不会因投影自动补齐。不要用近邻直线擅接。
- 叠到底图，另用同镜头水系或点位参考渲染检查中心、边缘、不同高度和典型汇流口。记录控制点样本、最大与典型像素误差，换算到最终毫米并与线宽比较。真实遮挡处看不到对应点时单列。误差系统偏移先查画幅、相机、CRS、贴图和裁切。不要手挪整组掩盖局部变形。
- 比较历史 SVG 只能说明旧成果复现程度。地理准确性、渲染对齐和 Illustrator 置入对齐需分别核实。
