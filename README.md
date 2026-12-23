# MapMaker 2.6.3

在 Windows 上用 DEM 和颜色贴图制作地形图。支持自由观察与锁定镜头、鱼眼投影、灯光、山体细分与圆滑、分块导出。配套的 Codex 技能可按定稿镜头投影水系与点位，并继续完成标注与交稿准备。

## 开始使用

1. 使用发布包 MapMaker-2.6.3-Windows-x64.zip，先完整解压到有写入权限的文件夹。保留 _internal 子目录。GitHub 的 Source code 包只含源码。
2. 双击 MapMaker.exe，先加载合成山地示例。内置示例为数学合成数据，坐标仅用于软件自测。正式项目请加载自己的 DEM 与贴图。
3. 如果使用 Codex，双击 Install-Skill.cmd，完成后重新启动 Codex。已有同名技能时安装程序保留原件。若手动安装，将 skills/mapmaker-atlas 整个文件夹放入 CODEX_HOME 下的 skills，默认位置为用户主目录的 .codex/skills。
4. 在 Codex 打开项目目录，输入下方示例并告诉它 MapMaker 解压目录。

> $mapmaker-atlas 我要做一张地形图，先核对范围和资料，再让我看小样。我负责定色、镜头和 Illustrator 样式。

## 运行条件

Windows x64 和支持 OpenGL 3.3 的显卡与驱动。标准预览与高清重绘可独立运行。Cycles 另需 Blender，可将 MAPMAKER_BLENDER 环境变量指向 blender.exe，再重启。程序也会查找同级 Blender 子目录、Program Files 中的常规安装和 PATH。优先使用兼容的 Blender 4.2。

Codex、ArcGIS Pro、Illustrator、InDesign、Blender 和项目数据均未随包分发。按需安装并使用自己的账户与许可。Skill 是协作规则和工具集。具体制图仍需相应的数据、软件与本机操作权限。允许接手仅在用户主动开启后生效，详细范围见接手说明。

## 技术资料

- [操作说明](新版操作说明.txt) 与 [本机接手](接手说明.txt)
- [技能工作流程](skills/mapmaker-atlas/SKILL.md) 与 [透视投影输入格式](skills/mapmaker-atlas/references/projection.md)
- [源码构建](Source/构建说明.txt)。在 Windows x64 的 Python 3.12 环境按说明构建。开发测试请用独立目录。

发布版支持 --check 离屏自测、--atlas-grid 和 --atlas-svg。后两个命令面向 Codex 和脚本调用。需要对应定稿的场景参数、地理配准和矢量数据。不能从一张图片推算出准确的相机和水系。

## 组件

开屏动画改编自 Bencho 的 ASCII wake，见 [MIT 声明](Source/Bencho-MIT.txt)。其他组件按各自的许可使用。
