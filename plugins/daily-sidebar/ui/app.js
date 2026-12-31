const find = selector => document.querySelector(selector);
const query = find("#query"), all = find("#all"), refresh = find("#refresh");
const days = find("#days"), notice = find("#notice");
const snapshot = JSON.parse(find("#snapshot").textContent);
const PREVIEW_LIMIT = 3;
const expandedDates = new Set();
let bridge, tree, selected, opening = false;

function element(tag, className, text) {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (text != null) el.textContent = text;
  return el;
}
function icon(id, className) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  const use = document.createElementNS(ns, "use");
  use.setAttribute("href", "#" + id);
  svg.setAttribute("aria-hidden", "true");
  if (className) svg.classList.add(className);
  svg.append(use);
  return svg;
}
function threadRow(thread) {
  const row = element("a", "row");
  row.title = thread.project + " · " + thread.title;
  row.append(icon("thread"), element("span", "title", thread.title),
    element("span", "project", thread.project), element("time", "", thread.time));
  if (thread.id === selected) row.setAttribute("aria-current", "true");
  if (!/^[a-f0-9-]{36}$/i.test(thread.id)) return row;
  row.href = "codex://threads/" + thread.id;
  row.onclick = async event => {
    if (!snapshot) event.preventDefault();
    if (opening) return;
    if (!snapshot) {
      opening = true;
      notice.textContent = "";
      const result = await bridge.call("open_daily_thread", {threadId:thread.id});
      opening = false;
      if (!result) return;
    }
    selected = thread.id;
    days.querySelector("[aria-current]")?.removeAttribute("aria-current");
    row.setAttribute("aria-current", "true");
  };
  return row;
}
// 项目名只用于行内标签和搜索。旧快照中没有 rank，按已有的时间字段兼容。
function matchingThreads(day, term) {
  const matches = text => text.toLocaleLowerCase().includes(term);
  return day.projects.flatMap(project => {
    const rows = matches(project.name) ? project.threads : project.threads.filter(t => matches(t.title));
    return rows.map(thread => ({...thread, project:project.name}));
  }).sort((a, b) => a.rank && b.rank ? a.rank - b.rank : b.time.localeCompare(a.time));
}
function updateButton() {
  const buttons = days.querySelectorAll(".day-toggle");
  all.disabled = !buttons.length;
  all.textContent = all.disabled || days.querySelector('.day-toggle[aria-expanded="false"]')
    ? "全部展开" : "全部收起";
}
function renderDay(day, term) {
  const rows = matchingThreads(day, term);
  const section = element("section");
  const heading = element("h2");
  const label = element("span", "day-label", day.name);
  const [,month,dayNum] = day.date.split("-");
  const date = element("time", "", Number(month) + "月" + Number(dayNum) + "日");
  date.dateTime = day.date;
  const count = element("span", "count", rows.length + " 条会话");
  const list = element("div", "items");
  list.id = "items-" + day.date;
  section.append(heading, list);

  if (rows.length <= PREVIEW_LIMIT) {
    heading.append(label, date, count);
    list.append(...rows.map(threadRow));
    if (!rows.length) list.append(element("p", "empty", term ? "没有匹配的会话" : "暂无会话"));
    return section;
  }

  const toggle = element("button", "day-toggle");
  const action = element("span", "action");
  toggle.type = "button";
  toggle.setAttribute("aria-controls", list.id);
  toggle.append(label, date, count, action, icon("arrow", "chevron"));
  heading.append(toggle);
  function display(expanded) {
    toggle.setAttribute("aria-expanded", String(expanded));
    action.textContent = expanded ? "收起" : "展开";
    toggle.setAttribute("aria-label", expanded
      ? day.name + "，收起后显示前 " + PREVIEW_LIMIT + " 条" : day.name + "，展开全部 " + rows.length + " 条");
    const visible = expanded ? rows : rows.slice(0, PREVIEW_LIMIT);
    list.replaceChildren(...visible.map(threadRow));
  }
  toggle.onclick = () => {
    const expand = !expandedDates.has(day.date);
    if (expand) expandedDates.add(day.date);
    else expandedDates.delete(day.date);
    display(expand);
    updateButton();
  };
  display(expandedDates.has(day.date));
  return section;
}
function render() {
  if (!tree) return;
  const term = query.value.trim().toLocaleLowerCase();
  days.replaceChildren(...tree.days.map(day => renderDay(day, term)));
  updateButton();
}
function showError(text) {
  notice.textContent = text;
}
function load(result) {
  if (!result) return;
  if (result.isError) return showError(result.content?.[0]?.text || "无法读取会话。");
  const next = result._meta?.tree;
  if (!next?.days) return showError("未收到列表，请点刷新重试。");
  notice.textContent = "";
  tree = next;
  render();
}
query.oninput = render;
all.onclick = () => {
  const collapsed = days.querySelectorAll('.day-toggle[aria-expanded="false"]');
  const targets = collapsed.length ? collapsed : days.querySelectorAll(".day-toggle");
  for (const toggle of targets) toggle.click();
};
refresh.onclick = async () => {
  if (snapshot) return location.reload();
  refresh.disabled = true;
  load(await bridge.call("read_daily_tree"));
  refresh.disabled = false;
};
if (snapshot) {
  load({_meta:{tree:snapshot}});
  refresh.title = "重新载入本地列表";
  const today = new Date().toLocaleDateString("sv-SE");
  if (tree.days[0].date !== today) showError("这是之前保存的列表，请在 Codex 中刷新两日会话。");
} else {
  bridge = createBridge(load, showError);
  bridge.connect().then(() => {
    setTimeout(() => { if (!tree && !refresh.disabled) refresh.click(); }, 500);
  }).catch(error => showError(error.message));
}
