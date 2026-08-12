const moments = [
  {time:"78:45", score:113.81, type:"进球", team:"Bayer Leverkusen", player:"Victor Okoh Boniface", reasons:["进球事件","形成射门","数据源 xG 0.94","对手失误后 15 秒内形成射门"], summary:"勒沃库森扳平比分的关键时刻。高分来自进球、射门质量、失误后快速转化和可观测场面控制力变化。"},
  {time:"04:07", score:77.58, type:"进球", team:"Borussia Dortmund", player:"Julian Ryerson", reasons:["进球事件","形成射门","数据源 xG 0.38","可观测场面控制力变化明显"], summary:"多特蒙德开场阶段取得领先。该事件同时具备进球结果、较高机会质量和空间控制变化信号。"},
  {time:"72:56", score:46.64, type:"射门", team:"Bayer Leverkusen", player:"Granit Xhaka", reasons:["形成射门","数据源 xG 0.08","对手失误后 15 秒内形成射门","场面控制力变化"], summary:"一次由对手失误触发的快速射门。建议复盘勒沃库森夺回球权后的推进选择与多特蒙德的保护结构。"},
  {time:"67:39", score:46.18, type:"射门", team:"Borussia Dortmund", player:"Niclas Füllkrug", reasons:["形成射门","数据源 xG 0.06","对手失误后 15 秒内形成射门","场面控制力变化"], summary:"多特蒙德在转换阶段形成射门，但机会质量较低。该片段适合检查线路选择和接球点周围压力。"},
  {time:"46:02", score:45.36, type:"射门", team:"Bayer Leverkusen", player:"Granit Xhaka", reasons:["形成射门","数据源 xG 0.02","对手失误后 15 秒内形成射门","场面控制力变化"], summary:"下半场早段的低 xG 射门。规则评分强调形成过程和空间变化，不代表这次射门本身是高质量机会。"}
];

const figures = [
  {id:"interaction_field", title:"场面控制力分布", caption:"基于 200 个 StatsBomb 360 事件时刻定格画面聚合，只用于定位值得复盘的空间区域。"},
  {id:"event_map", title:"足球场事件图", caption:"展示勒沃库森在所选全场时段内有坐标的持球事件位置。"},
  {id:"touch_heatmap", title:"触球热力图", caption:"以事件中的持球动作作为触球代理，呈现球队主要活动区域。"},
  {id:"pass_network", title:"成功传球网络", caption:"节点为球员平均触球位置，连线表示至少两次成功传球的组合。"},
  {id:"shot_map", title:"双方射门图", caption:"展示双方射门位置、结果及数据源自带的 xG。"}
];

const reasonMap = {
  "进球事件":"事件结果为进球",
  "形成射门":"该事件为真实射门",
  "场面控制力变化":"事件前后可观测影响场变化明显"
};

function selectMoment(index) {
  const moment = moments[index];
  document.querySelectorAll(".moment-button").forEach((button, i) => button.classList.toggle("active", i === index));
  document.getElementById("moment-detail").innerHTML = `
    <p class="eyebrow">${moment.time} · ${moment.type}</p>
    <h3>${moment.player}</h3>
    <p><strong>${moment.team}</strong> · ${moment.score.toFixed(2)} 规则评分</p>
    <div class="reason-list">${moment.reasons.map(reason => `<span>${reason}</span>`).join("")}</div>
    <p>${moment.summary}</p>
    <small>此处展示规则化复盘建议，不构成模型有效性证明。</small>`;
}

function renderMoments() {
  const list = document.getElementById("moment-list");
  list.innerHTML = moments.map((moment, index) => `
    <button class="moment-button${index === 0 ? " active" : ""}" data-index="${index}" role="listitem" aria-label="查看 ${moment.time} ${moment.player} 关键片段">
      <span class="moment-time">${moment.time}</span>
      <span class="moment-main"><strong>${moment.type} · ${moment.player}</strong><span>${moment.team}</span></span>
      <span class="moment-score"><strong>${moment.score.toFixed(1)}</strong><small>规则评分</small></span>
    </button>`).join("");
  list.addEventListener("click", event => {
    const button = event.target.closest(".moment-button");
    if (button) selectMoment(Number(button.dataset.index));
  });
  selectMoment(0);
}

function selectFigure(index) {
  const figure = figures[index];
  document.querySelectorAll(".figure-tabs button").forEach((button, i) => button.classList.toggle("active", i === index));
  const image = document.getElementById("figure-image");
  image.src = `/figures/${figure.id}.png`;
  image.alt = figure.title;
  document.getElementById("figure-title").textContent = figure.title;
  document.getElementById("figure-caption").textContent = figure.caption;
}

function renderFigures() {
  const tabs = document.getElementById("figure-tabs");
  tabs.innerHTML = figures.map((figure, index) => `<button class="${index === 0 ? "active" : ""}" role="tab" data-index="${index}">${figure.title}</button>`).join("");
  tabs.addEventListener("click", event => {
    const button = event.target.closest("button");
    if (button) selectFigure(Number(button.dataset.index));
  });
}

renderMoments();
renderFigures();
