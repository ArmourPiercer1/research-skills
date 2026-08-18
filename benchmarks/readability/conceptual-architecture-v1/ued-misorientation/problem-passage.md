<!-- FROZEN known-bad conceptual-organization fixture (plan doc 20260810 WP0). -->
<!-- This passage is factually plausible but conceptually mis-organized. It is the -->
<!-- regression input for the semantic outline reviewer's Conceptual Coherence checks -->
<!-- (§13) and the conceptual reconstruction probe (§21). DO NOT "fix" it — the point -->
<!-- is that expected-findings.json lists the failures a correct auditor must report. -->

## 传统误倾反演方法综述（未修订，含概念组织缺陷）

传统的样品误倾反演可以从三组物理特征入手：菊池带几何、斑点积分强度，以及圆盘内部的强度结构。这三组特征各自携带取向与倾角信息，是后续反演的基础。

在具体做法上，一大类是特征检测，例如用 Hough 变换或 Radon 变换从图样中找出带或斑点的几何；与特征检测相对的另一大类，则是匹配/配准，也就是把观测图样与模板或正演图样比对。此外还有 ACOM、PED、Gauss–Newton 迭代，以及各种打分策略，共同构成了传统方法的方法谱系。ACOM 究竟属于几何法还是模板法，文献中说法不一。PED 通过进动降低动力学效应，因此也常被归入这一类反演机制。

从输出角度看，这些方法可以分为反演与打分两条路线：反演直接给出取向或倾角，打分则给出一个匹配质量的分数，二者是互斥的选择。

就精度而言，其中一部分方法属于高精度档，可到毫弧度乃至亚度量级，另一部分则停留在约一度的较低精度档。需要说明的是，由于各方法所用的采集模态、任务目标与误差定义并不相同，这些数字其实并不能构成统一的 benchmark。

总体来看，这些传统方法都要求定量的强度信息、近带轴的衍射几何以及特定的会聚束条件，因此在非理想样品上普遍受限。
