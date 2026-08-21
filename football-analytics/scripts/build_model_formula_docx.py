#!/usr/bin/env python3
"""Build the editable Word formula handbook for the football research project."""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT = PROJECT_ROOT / "outputs" / "reports" / "football_model_formula_handbook.docx"

INK = "172B3A"
BLUE = "1F5A7A"
LIGHT_BLUE = "E8F1F5"
LIGHT_GRAY = "F3F5F7"
MID_GRAY = "5D6870"
GREEN = "2D6A4F"
AMBER = "8A5A00"
RED = "9B2C2C"
BODY_FONT = "华文黑体"
MATH_FONT = "Arial Unicode MS"


FORMULA_SECTIONS = [
    (
        "一、空间控制与运动场",
        "这一组公式描述球员对空间的相对影响或到达分配。输出是实验性标量场或运动趋势场，不是控球率、进球概率或真实流体流场。",
        [
            ("S1", "Interaction Field v1：单球员高斯影响", [
                "Iᵢ(g) = exp{−(1/2)[rᵢ(g)]^(q/2)}",
                "rᵢ(g) = ‖g − xᵢ‖² / σᵢ²",
                "σᵢ = R₀[1 + wᵥ min(‖vᵢ‖/vₘₐₓ, 1)]",
            ], "xᵢ 为球员位置，g 为网格点，R₀ 为基础影响半径。存在可靠朝向时，沿运动方向放大平行标准差。", "保留对照"),
            ("S2", "Interaction Field v1：队级优势", [
                "H(g) = Σᵢ∈Home Iᵢ(g),    A(g) = Σⱼ∈Away Iⱼ(g)",
                "Adv₁(g) = [H(g) − A(g)] / [H(g) + A(g) + ε]",
            ], "Adv₁(g) ∈ [−1,1]。正值表示主队相对影响更大，负值表示客队相对影响更大。", "保留对照"),
            ("S3", "Pitch Control v2：球员到达时间", [
                "tᵢ(g) = τᵢ + d(xᵢ,g) / sᵢ",
                "wᵢ(g) = exp[−λtᵢ(g)]",
                "Pᵢ(g) = wᵢ(g) / Σⱼ wⱼ(g)",
            ], "τᵢ 为反应时间，sᵢ 为有效速度，λ 为 softmax 尖锐程度。每个网格点满足 ΣᵢPᵢ(g)=1。", "当前主模型"),
            ("S4", "Pitch Control v2：队级场面控制力", [
                "Pᴴ(g) = Σᵢ∈Home Pᵢ(g),    Pᴬ(g) = Σᵢ∈Away Pᵢ(g)",
                "Adv₂(g) = Pᴴ(g) − Pᴬ(g)",
            ], "Adv₂(g) ∈ [−1,1]。默认 τ=0.4 s、s=6.0 m/s、λ=1.8，单人影响距离超过 25 m 时截断。", "当前主模型"),
            ("S5", "距离加权运动向量场", [
                "wᵢ(g) = exp{−(1/2)[d(xᵢ,g)/R]^q}",
                "U(g) = Σᵢwᵢ(g)vᵢₓ / Σᵢwᵢ(g)",
                "V(g) = Σᵢwᵢ(g)vᵢᵧ / Σᵢwᵢ(g)",
            ], "U、V 是邻近球员速度的加权平均，用于显示运动趋势。它不是物理流体的速度场。", "描述性模型"),
        ],
    ),
    (
        "二、防守交互作用与位移预测",
        "Phase 2 将六类局部作用代理组合为速度修正，再预测防守球员未来位置。所有作用项是对空间约束和行为倾向的数学表达。",
        [
            ("D1", "统一距离衰减", ["G(d;s) = 1 / (1 + d/s)"], "d 为距离，s 为作用尺度。Phase 2 当前尺度分别为：球/持球人 18 m、威胁对手 13 m、队友 5 m、球门侧 18 m、阵型恢复 25 m。", "基础函数"),
            ("D2", "防守位移统一模型", [
                "Δv̂ᵢ = Σₖ βₖ,ᵣ,ₛ Fᵢₖ",
                "x̂ᵢ(t+Δt) = xᵢ(t) + [vᵢ(t) + Δv̂ᵢ]Δt",
            ], "r 表示位置组，s 表示防守状态。系数由训练比赛拟合；位置组×状态样本不足时回退到位置组系数。", "当前主模型框架"),
            ("D3", "岭回归系数估计", ["β̂ = (XᵀX + αI)⁻¹Xᵀy"], "x、y 两个坐标方向的样本纵向堆叠，无截距。Phase 2 默认 α=10。", "估计方法"),
            ("D4", "速度阻尼", ["Fᵈᵃᵐᵖᵢ = −vᵢ"], "表示保持当前速度并非无成本，速度变化存在衰减倾向。", "Phase 1/2 共用"),
            ("D5", "持球人组合吸引", [
                "Fᶜᵃʳʳⁱᵉʳᵢ = 0.6G(dᵢᵦ;sᵦ)u(xᵦ−xᵢ)",
                "                 + 0.4G(dᵢ𝒸;sᵦ)u(x𝒸−xᵢ)",
            ], "b 为足球位置，c 为距球最近的进攻球员。0.6/0.4 是当前透明规则权重。", "Phase 2 作用代理"),
            ("D6", "威胁对手牵制", [
                "qᵢⱼ = G(dᵢⱼ;sₒ){0.35 + 0.20G(dⱼᵦ;15) + 0.20G(dⱼg;30)",
                "       + 0.15 min[aᵢⱼ/2.5,1] + 0.10𝟙ⱼ}",
                "aᵢⱼ = 1/(0.4 + dᵢⱼ/6)",
                "F_opponent,i = Σ_{j∈Top3} q̃_ij G(d_ij;s_o) u(x_j−x_i)",
            ], "综合对手与后卫、球和本方球门的距离及到达代理，选取得分最高的三名对手。q̃ 为 Top3 内归一化权重。", "Phase 2 作用代理"),
            ("D7", "队友间距排斥", [
                "Fᵐᵃᵗᵉᵢ = [1/min(nₘ−1,3)] Σₘ≠ᵢ u(xᵢ−xₘ)G(dᵢₘ;sₘ)²",
            ], "距离越近，分离倾向越强；分母限制多人同时贡献导致的幅度膨胀。", "Phase 2 作用代理"),
            ("D8", "球门侧保护", [
                "xᶜᵒᵛᵉʳ = xᵍᵒᵃˡ + 0.62(xᵈᵃⁿᵍᵉʳ − xᵍᵒᵃˡ)",
                "Fᵍᵒᵃˡᵢ = G(d(xᵢ,xᶜᵒᵛᵉʳ);sᵍ)u(xᶜᵒᵛᵉʳ−xᵢ)",
            ], "保护点位于本方球门与当前最高威胁对手之间。消融结果显示该类结构项贡献较明显。", "Phase 2 作用代理"),
            ("D9", "阵型位置恢复", [
                "xᶠᵒʳᵐᵢ = [ρᵣL, median(yₘₐₜₑₛ)]",
                "Fᶠᵒʳᵐᵢ = G(d(xᵢ,xᶠᵒʳᵐᵢ);sᶠ)u(xᶠᵒʳᵐᵢ−xᵢ)",
            ], "ρᵣ 为位置组的纵深先验；左右攻守方向进行镜像。", "Phase 2 作用代理"),
            ("D10", "状态门控系数", [
                "βₖ,ᵣ,ₛ = βₖ(position group=r, defensive state=s)",
                "s ∈ {高位压迫，中低位防守，防守转换，禁区防守}",
            ], "严格因果版本只使用当前和过去信息。当前结果表示小幅预测改善，不构成战术因果证明。", "严格因果 Phase 2"),
            ("D11", "Phase 1 历史对照", [
                "Δv̂ᵢ = β₁(−vᵢ)+β₂Fᵇᵃˡˡ+β₃Fⁿᵉᵃʳᵉˢᵗ ᵒᵖᵖ",
                "       +β₄Fⁿᵉᵃʳᵉˢᵗ ᵐᵃᵗᵉ+β₅Fᶜᵒᵛᵉʳ+β₆Fᵍᵒᵃˡ⁻ᵃⁿᶜʰᵒʳ",
            ], "Phase 1 未通过预设验证门槛。项目保留其公式和失败结果作为研究证据，不将其作为当前主模型。", "失败对照"),
        ],
    ),
    (
        "三、轨迹预测基线与足球触球重置",
        "轨迹评价始终使用未经球场裁剪的原始预测坐标。边界裁剪只用于网页显示，不能用于降低误差。",
        [
            ("T1", "静止预测", ["x̂(t+Δt) = x(t)"], "未来位置保持在预测起点。", "最低基线"),
            ("T2", "Constant Velocity", ["x̂(t+Δt) = x(t) + v̂ₜΔt"], "v̂ₜ 由起点前 0.2 秒真实历史位置拟合。", "当前默认轨迹基线"),
            ("T3", "最近一秒线性拟合", ["x̂(t+Δt) = x(t) + v̂₁ₛΔt"], "使用过去一秒全部有效位置拟合恒定速度，作为更平滑的对照。", "辅助基线"),
            ("T4", "Constant Acceleration", [
                "vᵀ = clip‖·‖≤vₘₐₓ(v + aΔt)",
                "x̂(t+Δt) = x(t) + (1/2)(v + vᵀ)Δt",
            ], "速度和加速度均按二维向量模长裁剪。CA 未稳定优于 CV，因此目前不替代 CV。", "辅助基线"),
            ("T5", "严格因果速度 OLS", [
                "v̂ = [nΣₖtₖxₖ − (Σₖtₖ)(Σₖxₖ)] / [nΣₖtₖ² − (Σₖtₖ)²]",
            ], "x、y 坐标分别拟合；时间在每个比赛阶段内中心化，只使用 [t−h,t] 的有效历史观测。", "因果状态估计"),
            ("T6", "足球在线 CV", ["b̂(t+Δt) = b(t) + v̂ᵦ(t)Δt"], "只使用预测起点及以前的足球位置，可作为在线基线。", "在线基线"),
            ("T7", "已观测触球条件重置", [
                "b̂(T) = b(t*) + v̂ᵦ(t*)[T−t*]",
                "t* = max{tₖ : t < tₖ ≤ T, tₖ 为已观测触球}",
            ], "使用预测窗口中已经发生的未来触球，因此只是回顾性条件诊断上界，不能称为在线预测。", "回顾性诊断"),
        ],
    ),
    (
        "四、经验不确定性与评价指标",
        "经验范围来自训练比赛的真实预测残差分位数，不使用未经数据标定的固定半径，也不称为参数化置信区间。",
        [
            ("E1", "经验预测半径", [
                "r_q(Δt) = Quantile_q({‖x̂ₙ(T)−xₙ(T)‖}ₙ∈Train)",
                "q ∈ {0.50, 0.80, 0.95}",
            ], "每一折仅使用训练比赛残差估计半径，再到完整留出比赛验证。", "经验标定"),
            ("E2", "留出覆盖率", ["Coverage_q = (1/N)Σₙ 𝟙[eₙ ≤ r_q]"], "80% 半径只有在留出覆盖率位于 75%–85% 时才标注为“80%经验预测范围”。", "验证门槛"),
            ("E3", "ADE", ["ADE = (1/NT)ΣₙΣₜ ‖x̂ₙₜ−xₙₜ‖"], "整条轨迹所有评价时点的平均欧氏误差。", "评价指标"),
            ("E4", "FDE", ["FDE = (1/N)Σₙ ‖x̂ₙT−xₙT‖"], "最终预测点平均欧氏误差。", "评价指标"),
            ("E5", "终点 RMSE", ["RMSE = √[(1/N)Σₙ eₙT²]"], "对较大的终点误差更敏感。", "主要评价指标"),
            ("E6", "方向角度误差", [
                "θₙ = arccos[(Δx̂ₙ·Δxₙ)/(‖Δx̂ₙ‖‖Δxₙ‖)]",
            ], "只对预测和真实位移均非退化的样本计算。", "评价指标"),
            ("E7", "速度 MAE", [
                "MAEᵥ = (1/N)Σₙ |‖Δx̂ₙ‖/Δt − ‖Δxₙ‖/Δt|",
            ], "比较预测与真实的平均移动速度。", "评价指标"),
            ("E8", "轨迹失效率", ["MissRate = (1/N)Σₙ 𝟙[eₙT > c]"], "球员阈值 c=2 m，足球阈值 c=5 m；只看最终点。", "评价指标"),
            ("E9", "时间步超阈率", ["StepExceed = (1/NT)ΣₙΣₜ 𝟙[eₙₜ > c]"], "统计所有评价时间步，不与轨迹失效率混用。", "评价指标"),
            ("E10", "相对改善", [
                "Improvement = (RMSEᶜⱽ − RMSEᵐᵒᵈᵉˡ) / RMSEᶜⱽ",
            ], "只有在相同留出样本和相同信息集下才可解释。", "模型比较"),
        ],
    ),
    (
        "五、盯人网络与网络结构",
        "盯人网络从微观位移模型上升到中观关系和宏观结构。所有边均是距离与运动方向规则构造的空间行为代理。",
        [
            ("N1", "瞬时盯防代理边", [
                "Aᵢⱼ(t) = 𝟙[dᵢⱼ≤R, θᵢⱼ≤Θ, ‖vᵢ‖≥vₘᵢₙ, ‖vⱼ‖≥vₘᵢₙ]",
                "θᵢⱼ = arccos[(vᵢ·vⱼ)/(‖vᵢ‖‖vⱼ‖)]",
            ], "默认 R=5 m、Θ=30°、vₘᵢₙ=0.5 m/s。低速组合的方向不可稳定识别，因此明确排除并计数。", "描述性代理"),
            ("N2", "累计盯防时长", ["Tᵢⱼ = Σₜ Aᵢⱼ(t)Δtₜ"], "离散快照上的累计时间近似，不是人工盯防真值。", "网络权重"),
            ("N3", "目标分配比例", ["pᵢⱼ = Tᵢⱼ / ΣₖTᵢₖ"], "表示防守者 i 的代理关系时间在不同进攻者之间的分配。", "网络分布"),
            ("N4", "归一化目标熵", ["Hᵢ = −Σⱼpᵢⱼ ln pᵢⱼ / ln Nₒₚₚ"], "高熵表示目标分布更分散，不表示防守表现更好。", "宏观指标"),
            ("N5", "目标分配相似度", [
                "Sₐᵦ = (Tₐ·Tᵦ)/(‖Tₐ‖‖Tᵦ‖)",
            ], "Tₐ、Tᵦ 是两名防守球员对所有进攻者的累计时长向量。", "中观指标"),
            ("N6", "协同盯防时长", [
                "Cₐᵦ,ⱼ = Σₜ 𝟙[j = primaryₐ(t) = primaryᵦ(t)]Δtₜ",
            ], "两名防守者同时把同一进攻者标为主要目标的累计时间近似。", "中观指标"),
        ],
    ),
    (
        "六、规则化研究索引与补位模型",
        "这一组公式用于研究片段排序或数据缺失处理，不应与预测概率、真实位置重建混淆。",
        [
            ("R1", "关键时刻规则评分", [
                "Score(e) = Σₖwₖ𝟙ₖ(e) + 20·xG(e)",
                "           + 𝟙[ΔIF(e)≥0.08]·min{10, 40ΔIF(e)}",
            ], "固定分项包括：进球50、射门10、失误后15秒内形成射门25、渐进传球12、进入进攻三区10、控球链最终射门8、定位球4。", "规则排序，不是预测概率"),
            ("R2", "场面控制力变化", [
                "ΔIF(e) = mean_g |Advₜ(g) − Advₜ₋₁(g)|",
            ], "只有相邻观测场维度一致时才计算。它反映空间分配变化，不等同于 xT 或进球威胁变化。", "描述性分项"),
            ("R3", "L1 角色结构补位", [
                "B̂ = (ZᵀZ + λI)⁻¹ZᵀO",
                "x̂ʳᵒˡᵉ = centroidᵛⁱˢⁱᵇˡᵉ + zB̂",
            ], "只用 SkillCorner 中 is_detected=true 的遮罩样本学习角色偏移。所有补位必须标记 imputed=true。", "战术合理性估计"),
        ],
    ),
]


def set_cell_shading(cell, fill: str) -> None:
    """Apply a deterministic cell background fill."""
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_width(cell, width_dxa: int) -> None:
    """Set one fixed table-cell width in DXA."""
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_w = tc_pr.find(qn("w:tcW"))
    if tc_w is None:
        tc_w = OxmlElement("w:tcW")
        tc_pr.append(tc_w)
    tc_w.set(qn("w:w"), str(width_dxa))
    tc_w.set(qn("w:type"), "dxa")


def set_cell_margins(cell, *, top: int = 80, start: int = 100, bottom: int = 80, end: int = 100) -> None:
    """Set explicit Word table-cell margins in twips."""
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_mar = tc_pr.find(qn("w:tcMar"))
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for edge, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{edge}"))
        if node is None:
            node = OxmlElement(f"w:{edge}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def repeat_table_header(row) -> None:
    """Repeat the first table row when a table spans multiple pages."""
    tr_pr = row._tr.get_or_add_trPr()
    header = OxmlElement("w:tblHeader")
    header.set(qn("w:val"), "true")
    tr_pr.append(header)


def set_table_geometry(table, widths: list[int], indent: int = 120) -> None:
    """Apply explicit fixed-DXA geometry to a Word table."""
    table.autofit = False
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    tbl_pr = table._tbl.tblPr
    tbl_w = tbl_pr.find(qn("w:tblW"))
    if tbl_w is None:
        tbl_w = OxmlElement("w:tblW")
        tbl_pr.append(tbl_w)
    tbl_w.set(qn("w:w"), str(sum(widths)))
    tbl_w.set(qn("w:type"), "dxa")
    tbl_ind = tbl_pr.find(qn("w:tblInd"))
    if tbl_ind is None:
        tbl_ind = OxmlElement("w:tblInd")
        tbl_pr.append(tbl_ind)
    tbl_ind.set(qn("w:w"), str(indent))
    tbl_ind.set(qn("w:type"), "dxa")
    grid = table._tbl.tblGrid
    for child in list(grid):
        grid.remove(child)
    for width in widths:
        col = OxmlElement("w:gridCol")
        col.set(qn("w:w"), str(width))
        grid.append(col)
    for row in table.rows:
        for index, cell in enumerate(row.cells):
            set_cell_width(cell, widths[index])
            set_cell_margins(cell)
    repeat_table_header(table.rows[0])


def set_run_font(run, name: str, size: float, *, bold: bool = False, color: str = INK) -> None:
    """Apply Latin and East Asian font metadata to one run."""
    run.font.name = name
    run._element.get_or_add_rPr().rFonts.set(qn("w:ascii"), name)
    run._element.get_or_add_rPr().rFonts.set(qn("w:hAnsi"), name)
    run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), BODY_FONT)
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = RGBColor.from_string(color)


def paragraph_border_and_fill(paragraph, fill: str = LIGHT_BLUE) -> None:
    """Give a formula paragraph a restrained mathematical callout treatment."""
    p_pr = paragraph._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    p_pr.append(shd)
    borders = OxmlElement("w:pBdr")
    for edge in ("top", "left", "bottom", "right"):
        node = OxmlElement(f"w:{edge}")
        node.set(qn("w:val"), "single")
        node.set(qn("w:sz"), "4")
        node.set(qn("w:space"), "5")
        node.set(qn("w:color"), "C9D8E0")
        borders.append(node)
    p_pr.append(borders)


def add_equation(doc: Document, formula: str, number: str) -> None:
    """Insert one editable mathematical expression with a right-aligned number."""
    paragraph = doc.add_paragraph(style="Formula")
    paragraph.paragraph_format.tab_stops.add_tab_stop(Inches(6.15), WD_TAB_ALIGNMENT.RIGHT)
    paragraph_border_and_fill(paragraph)
    formula_run = paragraph.add_run(formula)
    set_run_font(formula_run, MATH_FONT, 10.0, color=INK)
    number_run = paragraph.add_run(f"\t({number})")
    set_run_font(number_run, MATH_FONT, 9.5, color=MID_GRAY)


def add_status_pill(paragraph, status: str) -> None:
    """Append a compact text status with evidence-aware color."""
    color = GREEN if "主模型" in status or "当前" in status else RED if "失败" in status else AMBER
    run = paragraph.add_run(f"  {status}")
    set_run_font(run, BODY_FONT, 9, bold=True, color=color)


def add_formula_card(doc: Document, code: str, title: str, equations: list[str], explanation: str, status: str) -> None:
    """Add one formula heading, editable equations, and concise interpretation."""
    heading = doc.add_paragraph(style="Formula Title")
    code_run = heading.add_run(f"{code}  ")
    set_run_font(code_run, "Arial", 10.5, bold=True, color=BLUE)
    title_run = heading.add_run(title)
    set_run_font(title_run, BODY_FONT, 11.5, bold=True, color=INK)
    add_status_pill(heading, status)
    for line_index, equation in enumerate(equations, start=1):
        suffix = code if len(equations) == 1 else f"{code}.{line_index}"
        add_equation(doc, equation, suffix)
    paragraph = doc.add_paragraph(style="Formula Note")
    paragraph.add_run(explanation)


def add_page_field(paragraph) -> None:
    """Insert an updating PAGE field into a footer paragraph."""
    run = paragraph.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instruction = OxmlElement("w:instrText")
    instruction.set(qn("xml:space"), "preserve")
    instruction.text = " PAGE "
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    value = OxmlElement("w:t")
    value.text = "1"
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run._r.extend([begin, instruction, separate, value, end])


def configure_styles(doc: Document) -> None:
    """Resolve the compact-reference-guide preset into explicit Word styles."""
    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = BODY_FONT
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), BODY_FONT)
    normal.font.size = Pt(10.5)
    normal.font.color.rgb = RGBColor.from_string(INK)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.25
    list_bullet = styles["List Bullet"]
    list_bullet.font.name = BODY_FONT
    list_bullet._element.rPr.rFonts.set(qn("w:eastAsia"), BODY_FONT)
    list_bullet.font.size = Pt(10.5)
    list_bullet.font.color.rgb = RGBColor.from_string(INK)
    list_bullet.paragraph_format.left_indent = Inches(0.375)
    list_bullet.paragraph_format.first_line_indent = Inches(-0.188)
    list_bullet.paragraph_format.space_after = Pt(4)
    list_bullet.paragraph_format.line_spacing = 1.25
    for name, size, before, after, color in (
        ("Title", 28, 0, 8, INK),
        ("Subtitle", 13, 0, 12, MID_GRAY),
        ("Heading 1", 17, 18, 10, BLUE),
        ("Heading 2", 13.5, 14, 7, BLUE),
        ("Heading 3", 11.5, 10, 5, INK),
    ):
        style = styles[name]
        style.font.name = BODY_FONT
        style._element.rPr.rFonts.set(qn("w:eastAsia"), BODY_FONT)
        style.font.size = Pt(size)
        style.font.bold = name != "Subtitle"
        style.font.color.rgb = RGBColor.from_string(color)
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)
        style.paragraph_format.keep_with_next = True
    formula_title = styles.add_style("Formula Title", WD_STYLE_TYPE.PARAGRAPH)
    formula_title.base_style = normal
    formula_title.paragraph_format.space_before = Pt(8)
    formula_title.paragraph_format.space_after = Pt(3)
    formula_title.paragraph_format.keep_with_next = True
    formula = styles.add_style("Formula", WD_STYLE_TYPE.PARAGRAPH)
    formula.base_style = normal
    formula.font.name = MATH_FONT
    formula.font.size = Pt(11)
    formula.paragraph_format.left_indent = Inches(0.08)
    formula.paragraph_format.right_indent = Inches(0.08)
    formula.paragraph_format.space_before = Pt(2)
    formula.paragraph_format.space_after = Pt(3)
    formula.paragraph_format.line_spacing = 1.15
    formula.paragraph_format.keep_together = True
    formula.paragraph_format.keep_with_next = True
    note = styles.add_style("Formula Note", WD_STYLE_TYPE.PARAGRAPH)
    note.base_style = normal
    note.font.size = Pt(9.5)
    note.font.color.rgb = RGBColor.from_string(MID_GRAY)
    note.paragraph_format.left_indent = Inches(0.08)
    note.paragraph_format.right_indent = Inches(0.08)
    note.paragraph_format.space_after = Pt(8)
    note.paragraph_format.keep_together = True


def add_cover(doc: Document) -> None:
    """Create an editorial-cover first page for the formula handbook."""
    doc.add_paragraph().paragraph_format.space_after = Pt(70)
    kicker = doc.add_paragraph()
    kicker.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = kicker.add_run("FOOTBALL INTERACTION ANALYTICS PLATFORM")
    set_run_font(run, "Arial", 10, bold=True, color=BLUE)
    title = doc.add_paragraph(style="Title")
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.add_run("足球交互分析平台\n模型数学公式手册")
    subtitle = doc.add_paragraph(style="Subtitle")
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.add_run("空间控制 · 防守交互 · 轨迹预测 · 盯人网络 · 经验标定")
    lead = doc.add_paragraph()
    lead.alignment = WD_ALIGN_PARAGRAPH.CENTER
    lead.paragraph_format.left_indent = Inches(0.7)
    lead.paragraph_format.right_indent = Inches(0.7)
    lead.paragraph_format.space_before = Pt(26)
    lead.paragraph_format.space_after = Pt(18)
    run = lead.add_run(
        "本手册以数学表达统一当前项目已经实现的模型、对照基线和评价指标，"
        "并明确区分预测模型、描述性代理和失败对照。"
    )
    set_run_font(run, BODY_FONT, 11, color=MID_GRAY)
    meta = doc.add_paragraph()
    meta.alignment = WD_ALIGN_PARAGRAPH.CENTER
    meta.paragraph_format.space_before = Pt(70)
    run = meta.add_run("研究版本 v0.3.2  |  更新日期 2026-08-21")
    set_run_font(run, BODY_FONT, 9.5, color=MID_GRAY)
    doc.add_page_break()


def add_front_matter(doc: Document) -> None:
    """Add interpretation guidance and a compact symbol table."""
    doc.add_heading("使用说明", level=1)
    paragraph = doc.add_paragraph()
    paragraph.add_run("阅读原则：").bold = True
    paragraph.add_run(
        "所有公式均按当前代码实现口径改写为数学形式。模型帮助描述或预测观测数据，"
        "但不自动证明球员意图、教练指令或战术因果。"
    )
    for text in (
        "当前主模型：Pitch Control v2 与严格因果 Phase 2。",
        "默认轨迹基线：Constant Velocity；CA 尚未稳定优于 CV。",
        "失败对照：Phase 1 保留全部公式与失败结果，不作为成功模型宣传。",
        "描述性代理：运动向量场、盯人网络、关键时刻规则分数。",
        "尚未列入已验证主线：项目自训练 xG、xT、VAEP 和 EPV。",
    ):
        doc.add_paragraph(text, style="List Bullet")
    doc.add_heading("核心符号", level=2)
    rows = [
        ("xᵢ(t)", "球员 i 在时刻 t 的二维位置"),
        ("vᵢ(t), aᵢ(t)", "球员速度与加速度向量"),
        ("g", "球场网格点或网格单元"),
        ("d(a,b)=‖a−b‖₂", "欧氏距离"),
        ("u(z)=z/(‖z‖₂+ε)", "向量 z 的单位方向"),
        ("Fₖ, βₖ", "第 k 个作用向量及其拟合系数"),
        ("Δt", "预测时长"),
        ("ε", "用于数值稳定的小正数"),
    ]
    table = doc.add_table(rows=1, cols=2)
    table.style = "Table Grid"
    table.rows[0].cells[0].text = "符号"
    table.rows[0].cells[1].text = "数学含义"
    set_cell_shading(table.rows[0].cells[0], LIGHT_BLUE)
    set_cell_shading(table.rows[0].cells[1], LIGHT_BLUE)
    for symbol, meaning in rows:
        cells = table.add_row().cells
        cells[0].text = symbol
        cells[1].text = meaning
        cells[0].vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        cells[1].vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    set_table_geometry(table, [2200, 7160])
    doc.add_page_break()


def add_status_summary(doc: Document) -> None:
    """Add a final model-status matrix and evidence warning."""
    doc.add_heading("七、当前模型使用状态", level=1)
    rows = [
        ("Pitch Control v2", "当前空间控制主模型"),
        ("Interaction Field v1", "保留对照与回归测试"),
        ("严格因果 Phase 2", "当前防守位移主模型；改善小幅且样本有限"),
        ("Phase 1", "未通过门槛的历史失败对照"),
        ("CV", "当前默认轨迹基线"),
        ("CA", "辅助基线；未稳定优于 CV"),
        ("触球重置", "回顾性条件诊断，不是在线预测"),
        ("盯人网络", "中观/宏观结构代理，暂无人工盯防真值"),
        ("关键时刻分数", "透明规则索引，不是预测概率"),
        ("xG", "读取数据源字段，项目未自训练 xG"),
        ("xT / VAEP / EPV", "尚未进入当前验证主线"),
    ]
    table = doc.add_table(rows=1, cols=2)
    table.style = "Table Grid"
    table.rows[0].cells[0].text = "模型或指标"
    table.rows[0].cells[1].text = "当前定位"
    for cell in table.rows[0].cells:
        set_cell_shading(cell, LIGHT_BLUE)
    for model, status in rows:
        cells = table.add_row().cells
        cells[0].text = model
        cells[1].text = status
    set_table_geometry(table, [2800, 6560])
    doc.add_heading("证据边界", level=2)
    warning = doc.add_paragraph()
    paragraph_border_and_fill(warning, "FFF6E5")
    run = warning.add_run(
        "当前结论主要来自三场匿名 Metrica 样例和十场 SkillCorner 广播重建 tracking。"
        "模型可以证明某些代理项有助于拟合或预测观测位移，但不能仅凭轨迹证明球员的真实心理意图、"
        "教练指令或战术因果。跨来源结果必须分开报告。"
    )
    set_run_font(run, BODY_FONT, 10, color=AMBER)


def build_document() -> Path:
    """Create and save the complete formula handbook."""
    document = Document()
    section = document.sections[0]
    section.page_width = Inches(8.5)
    section.page_height = Inches(11)
    section.top_margin = Inches(1)
    section.bottom_margin = Inches(0.85)
    section.left_margin = Inches(1)
    section.right_margin = Inches(1)
    section.header_distance = Inches(0.492)
    section.footer_distance = Inches(0.492)
    section.different_first_page_header_footer = True
    configure_styles(document)
    header = section.header.paragraphs[0]
    header.text = "Football Interaction Analytics Platform  |  模型数学公式手册"
    header.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    for run in header.runs:
        set_run_font(run, BODY_FONT, 8.5, color=MID_GRAY)
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = footer.add_run("第 ")
    set_run_font(run, BODY_FONT, 8.5, color=MID_GRAY)
    add_page_field(footer)
    run = footer.add_run(" 页")
    set_run_font(run, BODY_FONT, 8.5, color=MID_GRAY)
    add_cover(document)
    add_front_matter(document)
    for heading, intro, formulas in FORMULA_SECTIONS:
        document.add_heading(heading, level=1)
        intro_paragraph = document.add_paragraph(intro)
        intro_paragraph.paragraph_format.space_after = Pt(10)
        for code, title, equations, explanation, status in formulas:
            add_formula_card(document, code, title, equations, explanation, status)
    add_status_summary(document)
    core = document.core_properties
    core.title = "足球交互分析平台模型数学公式手册"
    core.subject = "足球空间控制、防守交互、轨迹预测与盯人网络公式"
    core.author = "Football Interaction Analytics Platform"
    core.keywords = "足球数据分析, Pitch Control, Phase 2, 轨迹预测, 盯人网络"
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    document.save(OUTPUT)
    return OUTPUT


if __name__ == "__main__":
    print(build_document())
