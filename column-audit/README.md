# 固定床吸附与分段收集决策 · 第 4 版

题目作者　刘亦阳

已知活性炭固定床在一种进料量下的出口浓度，换一个进料量后应当何时切换收集阀？本题以 14 条实测曲线校准，在 26 个工况的 29 次实验中检验预测与控制。乙酸乙酯和乙酸丁酯分别测量。后者只有一次外部验证实验。检测误差、响应时间和收集要求均为模拟假设，不能据此指导设备操作。

请先读[题面与评分规则](instruction.md)，再看[参考解与局限](baseline_explanation.md)。公开复现版把原有求解代码、评分代码和数据放在独立目录，统一文档和程序的换行符，另配本地容器入口。未附参赛配置或云端记录。留出观测已随评分程序公开，读过这些观测后的复现不能当作盲测。

## 本地复现

使用 Python 3.10 或更新版本启动 Docker Linux 容器。准备依赖时可联网。以下命令在本目录运行，先取得基础镜像并下载当前容器平台的两个依赖包。若使用离线机器，请预先导入同一基础镜像并准备相同平台的 wheels 目录。

~~~sh
docker pull python:3.12-slim
docker run --rm -v "./wheels:/wheels" python:3.12-slim python -m pip download --only-binary=:all: --no-deps --dest /wheels numpy==2.2.6 scipy==1.15.3
~~~

随后构建与运行时禁用容器网络。求解容器仅读取公开输入和参考实现，评分容器读取输入、答案及评分程序。两个容器各使用 1 个 CPU 和 2 GiB 内存。入口会核对文件摘要并在终端显示分项结果。

~~~sh
docker build --network=none --pull=false -t column-replay:local .
python -B replay.py
python -B replay.py --empty
~~~

参考解预期奖励为 0.869428732236，空提交为 0，满分为 1。奖励衡量本题的求解结果，与比赛对题目质量的评分分开。检验自己的答案可运行 `python -B replay.py --answer answer.json`。自行研究时请把输入文件限制在 `environment/data/`。

## 数据署名与使用范围

Ikuo Ushiki、Daichi Imai（2026），[Mendeley Data 原始工作簿 V1](https://doi.org/10.17632/mwd734n3zv.1)，许可为 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。本版将原工作簿中所需字段转换为 CSV，沿用校准与留出分组，替换实验编号，移除缺失的时间与响应空行。详见[原始数据署名和变更记录](environment/data/ATTRIBUTION.md)。这项许可适用于上述来源的数据，不自动延伸到题面和程序。
