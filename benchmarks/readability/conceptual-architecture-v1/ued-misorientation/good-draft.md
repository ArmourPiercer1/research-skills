<!-- Reference FIXED draft that realizes expected-conceptual-architecture.json. -->
<!-- Positive fixture for readability.py --conceptual-architecture (WP6): reader map -->
<!-- present, three observable categories signaled with bold lead-ins, routes written -->
<!-- as observable × mechanism, PED as enabler, caveat before ranking, table ≤6 cols. -->

## 研究问题与范围

样品误倾会改变衍射条件，是定量电子衍射与四维 STEM 分析的前置步骤。

## 传统误倾反演方法的概念结构

以下先按图样中携带状态信息的物理 observable 分为三组，再按如何从 observable 求解状态的 inference mechanism 说明各方法路线如何跨这两轴组合。

**菊池带几何** —— 菊池带与带轴的位置编码晶体取向与偏离带轴的倾角。<!-- @claim C-01 @strength strong -->

**斑点/圆盘积分强度** —— 斑点或圆盘的积分强度随倾角与厚度变化，可用于定量反演。<!-- @claim C-02 @strength moderate -->

**圆盘内部强度结构** —— 会聚束圆盘内部的强度分布（CBED/PACBED）对局部倾角与厚度敏感。<!-- @claim C-03 @strength moderate -->

在此之上，各方法沿一条 inference mechanism 从上述 observable 求解状态；同一条 observable 可被不同 mechanism 使用，因此路线是 observable × mechanism 的组合，而非彼此互斥的单一分类。ACOM 在 observable 层利用斑点几何，在 inference 层采用模板/字典匹配得到取向。<!-- @claim C-04 @strength strong --> Correa 等以积分强度的正演残差最小化反演倾角与厚度。<!-- @claim C-05 @strength moderate --> 全图样 IDIC 把整幅灰度图样配准、以 Gauss–Newton 求解倾矢量。<!-- @claim C-06 @strength moderate --> Cattaneo 等则以菊池/TDS 几何做显式几何构造。<!-- @claim C-07 @strength moderate -->

其中 Hough/Radon 只是把带或斑点几何转成可计算量的特征提取算子，本身不构成一条独立反演路线；<!-- @claim C-08 @strength strong --> PED 是降低动力学效应的采集使能条件，属于数据获取层，而非一种 inference mechanism。<!-- @claim C-09 @strength strong -->

需要先说明：下列各路线所用的采集模态、任务目标与误差定义并不相同，其报告的角度误差只能作数量级参照，不构成统一 benchmark。<!-- @claim C-10 @strength moderate --> 在这一前提下，其精度尺度大致如下表。

| 方案 | 精度尺度 | 输出语义 | 主要边界 |
| --- | --- | --- | --- |
| 斑点模板 ACOM | ~1° | orientation/phase | 依赖斑点可分辨 |
| 积分强度正演拟合 | 亚度 | tilt/thickness | 需定量强度 |
| 全图样配准 IDIC | mrad | tilt vector | 需近带轴 |
| 菊池几何显式构造 | ~0.1° | orientation/tilt | 需清晰菊池带 |

四条路线的一个共同点是都不需要训练数据；但它们各自的前提不同——积分强度路线要求定量强度、全图样配准要求近带轴、会聚束路线要求会聚探针条件——不应把这些各自的约束写成传统法的共同要求。
