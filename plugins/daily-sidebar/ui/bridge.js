// 使用 MCP Apps 消息通道。独立的本地页面不向父窗口发送任何会话数据。
function createBridge(onResult, onError) {
  let seq = 0;
  let origin = "*";
  const pending = new Map();
  const post = message => window.parent.postMessage({jsonrpc:"2.0", ...message}, origin);
  function request(method, params) {
    return new Promise((resolve, reject) => {
      const id = ++seq;
      const timer = setTimeout(() => {
        pending.delete(id);
        reject(new Error("连接超时，请重新打开两日会话。"));
      }, 15000);
      pending.set(id, {resolve, reject, timer});
      post({method, params, id});
    });
  }
  function appearance(context = {}) {
    const root = document.documentElement;
    if (context.theme) root.style.colorScheme = context.theme;
    const vars = context.styles?.variables || {};
    for (const key of ["--color-background-primary", "--color-text-primary", "--color-text-secondary"]) {
      if (vars[key]) root.style.setProperty(key, vars[key]);
    }
    const area = context.safeAreaInsets;
    if (area) {
      const values = [area.top,area.right,area.bottom,area.left].map(v => (Number(v) || 0) + "px");
      root.style.setProperty("--insets", values.join(" "));
    }
  }
  let observer;
  function receive(event) {
    const msg = event.data;
    if (event.source !== parent || msg?.jsonrpc !== "2.0") return;
    if (origin !== "*" && event.origin !== origin) return;
    if (msg.method === "ui/notifications/tool-result") onResult(msg.params);
    if (msg.method === "ui/notifications/host-context-changed") appearance(msg.params);
    if (msg.method === "ping" || msg.method === "ui/resource-teardown") {
      post({id:msg.id, result:{}});
      if (msg.method !== "ping") {
        observer?.disconnect();
        window.removeEventListener("message", receive);
        for (const job of pending.values()) clearTimeout(job.timer);
        pending.clear();
      }
    }
    const job = pending.get(msg.id);
    if (msg.method || !job) return;
    if (event.origin && event.origin !== "null") origin = event.origin;
    clearTimeout(job.timer);
    pending.delete(msg.id);
    if (msg.error) job.reject(new Error("操作未完成，请检查插件权限。"));
    else job.resolve(msg.result);
  }
  window.addEventListener("message", receive);
  async function connect() {
    const result = await request("ui/initialize", {
      protocolVersion:"2026-01-26", appInfo:{name:"daily-sidebar",version:"__PLUGIN_VERSION__"}, appCapabilities:{}
    });
    appearance(result.hostContext);
    post({method:"ui/notifications/initialized", params:{}});
    if (result.hostContext?.displayMode === "inline") {
      observer = new ResizeObserver(() => {
        post({method:"ui/notifications/size-changed",params:{height:document.body.offsetHeight}});
      });
      observer.observe(document.body);
    }
  }
  async function call(name, args = {}) {
    try {
      const result = await request("tools/call", {name, arguments:args});
      if (result?.isError) throw new Error(result.content?.[0]?.text || "无法完成操作。");
      return result;
    } catch (error) {
      onError(error.message);
      return null;
    }
  }
  return {connect, call};
}
