# MapMaker · 地形渲染与地图设计

**从一份数字高程模型（DEM），到一张可以在 Illustrator 里继续编辑的立体地图。**

MapMaker 把高程变成山体，把颜色贴图铺在山体表面。用户选好相机、光线和构图，Agent 就能按同一镜头投影河流和地名点位。即使采用鱼眼视角，河道也可以保留为连续、分组的矢量线，方便在 Illustrator 中调整。

**[下载 Windows x64 完整版 · 2.6.3](https://github.com/EruiHAN/MapMaker/releases/download/v2.6.3/MapMaker-2.6.3-Windows-x64.zip)**　·　[只下载 Codex Skill](https://github.com/EruiHAN/MapMaker/releases/download/v2.6.3/MapMaker-Atlas-Skill.zip)　·　[查看源码](Source/src)　·　[版本与校验值](https://github.com/EruiHAN/MapMaker/releases/tag/v2.6.3)

## 第一次使用

| 想做什么 | 从哪里开始 |
| --- | --- |
| 先看地形效果 | 完整解压 Windows 版，保留 `_internal` 文件夹，双击 `MapMaker.exe`，载入「合成山地示例」。 |
| 让 Agent 协助制图 | 完整版已包含 Skill。双击 `Install-Skill.cmd`，重启 Codex，在项目目录中使用 `$mapmaker-atlas`。 |
| 已有软件，只装 Skill | 下载独立 Skill 包并解压，运行同名安装程序。遇到已有版本时安装程序会保留原件。 |
| 修改软件或复现构建 | 参考 [Windows 构建说明](Source/构建说明.txt)。GitHub 自动提供的 Source code 压缩包用于开发。 |

在 Codex 中告诉 Agent 软件解压位置，再发送下面这段话。

```text
$mapmaker-atlas 帮我做一张阴山地形图，用于杂志跨页。
先给我看带主要河流和地名的范围小样，等我确认后再调色。
我负责镜头和 Illustrator 样式板，请保留各级水系和点位的可编辑图层。
```

## 01　地图如何从地形数据变成版面

![ArcGIS Pro 整理数据，MapMaker 生成三维底图，Illustrator 完成图层和标注，最后在 InDesign 中试排。](docs/system.svg)

**ArcGIS Pro** 整理地理数据。DEM 决定山体高度，纯色贴图决定地表颜色，河道和地名点位另存为带坐标的矢量数据。分开保存后，修改河流粗细或地名字体就不需要重渲染山体。

**MapMaker** 负责画面。用户可以调节山脊、细分、圆滑、灯光和鱼眼镜头，锁定输出相机后自由查看细节。确认画面时，一起保留渲染底图、对应的 DEM、有效相机参数、地形设置和输出尺寸。

**Illustrator** 负责读图体验。把河道、点位和文字按类别分层，调整字形、描边与留白。杂志供稿可按编辑部要求逐图导出独立 PDF，在 InDesign 中按最终印刷尺寸核对字号、线宽和颜色。

## 02　用户和 Agent 分别做什么

![用户确定范围、配色和镜头，按需授权 Agent 接手调试 MapMaker 参数。Agent 准备地理数据并投影 SVG。用户同步设计样式板，双方合成、精修后交付。](docs/collaboration.svg)

**用户掌握视觉决策，Agent 处理数据和重复工作。** 可以从零开始，也可以把已确认的镜头或样式板直接交给 Agent，从相应阶段继续。

### 可选 · 让 AI 接手调试 MapMaker 参数

构图满意了，但雪顶太亮、山谷太暗，或者山脊显得太薄？可以先锁定相机，再让 Agent 根据预览调整参数。

1. 在 MapMaker 的「输出」页选择「完整渲染」，点击顶部的 **「允许接手」**。只想调整局部时，用「框选区域」圈出目标。
2. 在同一台电脑的 Codex 中告诉 Agent 软件位置和期望效果。

   > 请接手 MapMaker，把框里的山谷提亮半档，保留山脊和雪顶的亮度，先让我看调整前后的差别。

3. 使用 **「按住对比」** 查看上一笔调整。不满意时点「撤销接手调整」，满意后点「停止接手」，再保存工程和预设。

接手默认关闭。按钮仅开启临时的本机控制通道，具体要求在 Codex 中提出。Agent 可调整已有灯光、曝光、阴影补光、局部明暗、山体圆滑和山脊丰厚度等参数。相机、文件打开和导出由用户控制。使用随附的 [控制脚本](control.py) 需要 Python 3，详见 [本机接手说明](接手说明.txt)。

### 镜头确认后的并行工作

镜头定稿后，Agent 生成透视水系和分类点位 SVG，用户同时在空白 Illustrator 画板上为每一类文字、定位符号和河流画一个范例。两份成果齐备后再合成。用户手动精修后，出图以最新确认的 AI 文件为准，保留人工调整。

[阅读完整 Skill](skills/mapmaker-atlas/SKILL.md)　·　[地理数据与相机交接](skills/mapmaker-atlas/references/terrain.md)　·　[项目交接模板](skills/mapmaker-atlas/assets/handoff.md)

## 03　水系和标注怎样对齐透视底图

![底图和两类 SVG 统一画幅，经 Python 解析属性和空间关系，按项目用 Illustrator JSX 复制样式、避让、核验并生成可编辑工程。](docs/annotation.svg)

**为什么河流有透视又不会被山挡断？** 工具把河线和点位映射到同一张地形网格上，再按定稿镜头计算画面坐标。计算时保留高程和透视，绘制矢量时跳过山体遮挡，只裁去画幅外的部分。原始河道若有缺段，仍需回到地理数据中核实修复。

**怎样复制双层文字？** 例如一条河名由上层青色字和底层白描边字组成。Agent 按样式板复制完整编组，同步替换两层名称，检查基线、白边的圆角连接和各层偏移。排版默认优先保留市名，其次是水系、景区和山峰。密集位置先挪字，再考虑引线。

| 已随软件提供 | 按具体项目处理 |
| --- | --- |
| `--atlas-grid` 提取匹配的 OpenGL 地形投影网格。 | 准备真实地理数据，核对坐标、汇流口和定稿场景。 |
| `--atlas-svg` 将归一化坐标转换成分组水系、点位 SVG 和核对表。 | Agent 根据图层与样式板编写或调整 Illustrator JSX 和 Python 排版脚本，复核冲突并输出 AI 工程。 |

流程图中的 JSX 排版和印前步骤需要相应软件、权限和项目文件。当前发布包没有通用的一键排版插件。仅凭一张截图无法准确恢复相机和地理坐标。

[投影命令与输入格式](skills/mapmaker-atlas/references/projection.md)　·　[标注与印前规范](skills/mapmaker-atlas/references/artwork.md)　·　[网格提取源码](skills/mapmaker-atlas/scripts/capture_grid.py)　·　[SVG 投影源码](skills/mapmaker-atlas/scripts/project_svg.py)

## 运行环境与资料

- **桌面版** 需要 Windows x64 和支持 OpenGL 3.3 的显卡驱动。预览和高清重绘可独立使用。合成 DEM 仅作演示，不能用于实际地理分析。
- **Cycles 独立渲染** 另需 Blender。可将环境变量 `MAPMAKER_BLENDER` 指向 `blender.exe` 并重启软件。建议使用兼容的 Blender 4.2。
- **协作制图** 按需自备 Codex、ArcGIS Pro、Illustrator、InDesign、数据和相应授权。手动安装 Skill 时，将 `skills/mapmaker-atlas` 复制到用户主目录的 `.codex/skills` 或自定义 `CODEX_HOME` 下的 `skills` 目录。
- **本机接手** 由用户主动开启，仅开放支持的控制项。详见 [接手说明](接手说明.txt) 和 [软件操作说明](新版操作说明.txt)。

开屏动画改编自 Bencho 的 ASCII wake，见 [该组件的 MIT 许可](Source/Bencho-MIT.txt)。第三方组件各自适用其许可。
