const $ = (id) => document.getElementById(id);
let modelSha = null;
let reviewWarnings = [];
let hasDraft = false;
let selectedTab = "blocks";
let blockSequence = 0;
let renderSequence = 0;
let renderTimer;
let toastTimer;
let lastSignature = null;
let cachedRender = null;

const blockIcons = {
  heading: "text-h-one",
  intro: "chat-text",
  details: "text-align-left",
  list: "list-bullets",
  cta: "cursor-click",
  footer: "envelope-simple",
};
const example = `Открытая лекция: как устроено машинное обучение

Друзья! Приглашаем вас на встречу о машинном обучении. Поговорим о том, как из данных получить работающий сервис.

Лекция состоится 15 декабря в 18:00 МСК, аудитория 204. Продолжительность — 90 минут. Это демонстрационный пример.

В программе:
- Подготовка данных
- Обучение и оценка модели
- Запуск приложения

Зарегистрируйтесь на встречу: https://example.org/lecture

Вы получили это письмо, потому что подписаны на новости факультета. Контакт редакции: editor@example.org.`;

function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.classList.add("icon");
  svg.setAttribute("aria-hidden", "true");
  const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
  use.setAttribute("href", "/static/icons.svg#" + name);
  svg.append(use);
  return svg;
}

function message(texts, level = "review") {
  const messages = $("messages");
  messages.hidden = texts.length === 0;
  messages.dataset.level = level;
  const body = document.createElement("div");
  for (const text of texts) {
    const p = document.createElement("p");
    p.textContent = text;
    body.append(p);
  }
  messages.replaceChildren(icon("warning-circle"), body);
}

function toast(text) {
  clearTimeout(toastTimer);
  $("toast").querySelector("span").textContent = text;
  $("toast").hidden = false;
  toastTimer = setTimeout(() => {
    $("toast").hidden = true;
  }, 3500);
}

async function guarded(action) {
  try {
    await action();
  } catch (error) {
    message(
      [error.message || "Не удалось выполнить действие. Попробуйте ещё раз."],
      "error",
    );
  }
}

async function api(url, data) {
  let response;
  try {
    response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    });
  } catch {
    throw new Error("Сервис недоступен. Проверьте, что приложение запущено.");
  }
  const result = await response.json();
  if (!response.ok) {
    throw new Error(
      typeof result.detail === "string"
        ? result.detail
        : "Проверьте заполненные поля и длину текста.",
    );
  }
  return result;
}

function expandBlock(item, expanded) {
  item.classList.toggle("is-expanded", expanded);
  item.querySelector(".block-content").hidden = !expanded;
  item
    .querySelector(".block-toggle")
    .setAttribute("aria-expanded", String(expanded));
  const button = item.querySelector(".expand-block");
  button.setAttribute("aria-expanded", String(expanded));
  button.setAttribute(
    "aria-label",
    expanded ? "Свернуть блок" : "Развернуть блок",
  );
}

function updateBlockSummary(item) {
  const select = item.querySelector(".block-type");
  item.querySelector(".block-title").textContent =
    select.selectedOptions[0].textContent;
  item
    .querySelector(".block-type-icon use")
    .setAttribute("href", "/static/icons.svg#" + blockIcons[select.value]);
  const text = item.querySelector(".block-text").value;
  item.querySelector(".block-excerpt").textContent =
    text.replace(/\s+/g, " ").trim() || "Добавьте текст блока";
  item.dataset.type = select.value;
}

function updateCount() {
  const items = [...$("blocks").children];
  const count = items.length;
  const ending =
    count % 10 === 1 && count % 100 !== 11
      ? "блок"
      : count % 10 >= 2 &&
          count % 10 <= 4 &&
          !(count % 100 >= 12 && count % 100 <= 14)
        ? "блока"
        : "блоков";
  $("block-count").textContent = count ? count + " " + ending : "Нет блоков";
  items.forEach((item, index) => {
    item.querySelector(".block-index").textContent = String(index + 1).padStart(
      2,
      "0",
    );
    item.querySelector(".up").disabled = index === 0;
    item.querySelector(".down").disabled = index === items.length - 1;
  });
}

function invalidate() {
  lastSignature = null;
  $("draft-status").textContent = "Правки внесены";
  $("preview-status").textContent = "Есть изменения";
  clearTimeout(renderTimer);
  if (selectedTab === "preview") {
    renderTimer = setTimeout(() => guarded(() => renderPreview()), 350);
  }
}

function addBlock(block, expanded = false) {
  const item = $("block-template").content.firstElementChild.cloneNode(true);
  const number = ++blockSequence;
  item.querySelector(".block-type").value = block.type;
  item.querySelector(".block-text").value = block.text;
  item.dataset.confidence = block.confidence ?? "";
  item.dataset.sourceIndex = block.source_index ?? "";
  const confidence = item.querySelector(".confidence");
  confidence.textContent =
    block.confidence == null
      ? "Вручную"
      : Math.round(block.confidence * 100) + "%";
  confidence.title =
    block.confidence == null
      ? "Блок добавлен вручную"
      : "Некалиброванная оценка модели";
  const contentId = "block-content-" + number;
  item.querySelector(".block-content").id = contentId;
  item.querySelector(".block-toggle").setAttribute("aria-controls", contentId);
  item.querySelector(".expand-block").setAttribute("aria-controls", contentId);
  const type = item.querySelector(".block-type");
  const text = item.querySelector(".block-text");
  type.id = "block-type-" + number;
  text.id = "block-text-" + number;
  item.querySelector(".block-type-label").htmlFor = type.id;
  item.querySelector(".block-text-label").htmlFor = text.id;
  const toggle = () =>
    expandBlock(item, !item.classList.contains("is-expanded"));
  item.querySelector(".block-toggle").onclick = toggle;
  item.querySelector(".expand-block").onclick = toggle;
  item.querySelector(".remove").onclick = () => {
    if ($("blocks").children.length === 1) {
      return message(["В письме должен остаться хотя бы один блок."]);
    }
    item.remove();
    updateCount();
    invalidate();
  };
  item.querySelector(".up").onclick = () => {
    if (item.previousElementSibling) {
      item.previousElementSibling.before(item);
      updateCount();
      invalidate();
    }
  };
  item.querySelector(".down").onclick = () => {
    if (item.nextElementSibling) {
      item.nextElementSibling.after(item);
      updateCount();
      invalidate();
    }
  };
  item.addEventListener("input", () => {
    item.dataset.confidence = "";
    confidence.textContent = "Изменён";
    confidence.title = "Тип или текст изменены вручную";
    updateBlockSummary(item);
    invalidate();
  });
  updateBlockSummary(item);
  expandBlock(item, expanded);
  $("blocks").append(item);
  updateCount();
  return item;
}

function getDraft() {
  return {
    subject: $("subject").value,
    preheader: $("preheader").value,
    brand: $("brand").value,
    theme: $("theme").value,
    unsubscribe_url: $("unsubscribe").value || null,
    blocks: [...$("blocks").children].map((item) => ({
      type: item.querySelector(".block-type").value,
      text: item.querySelector(".block-text").value,
      confidence:
        item.dataset.confidence === "" ? null : Number(item.dataset.confidence),
      source_index:
        item.dataset.sourceIndex === ""
          ? null
          : Number(item.dataset.sourceIndex),
    })),
  };
}

async function renderPreview(force = false) {
  if (!hasDraft) throw new Error("Сначала определите блоки исходного текста.");
  const draft = getDraft();
  const signature = JSON.stringify(draft);
  if (!force && signature === lastSignature && cachedRender)
    return cachedRender;
  const sequence = ++renderSequence;
  $("preview-status").textContent = "Обновляем…";
  $("preview").disabled = true;
  try {
    const result = await api("/api/render", draft);
    if (
      sequence === renderSequence &&
      signature === JSON.stringify(getDraft())
    ) {
      $("frame").srcdoc = result.html;
      $("preview-status").textContent = "Обновлён";
      lastSignature = signature;
      cachedRender = result;
      message([...reviewWarnings, ...result.warnings]);
    }
    return result;
  } catch (error) {
    if (sequence === renderSequence)
      $("preview-status").textContent = "Проверьте поля";
    throw error;
  } finally {
    if (sequence === renderSequence) $("preview").disabled = false;
  }
}

async function showTab(name) {
  if (name === "preview" && !hasDraft) return;
  selectedTab = name;
  for (const key of ["blocks", "preview"]) {
    const selected = name === key;
    $("tab-" + key).setAttribute("aria-selected", String(selected));
    $("tab-" + key).tabIndex = selected ? 0 : -1;
  }
  $("editor-pane").hidden = name !== "blocks";
  $("preview-section").hidden = name !== "preview";
  $("nav-editor").classList.toggle("active", name === "blocks");
  $("nav-preview").classList.toggle("active", name === "preview");
  if (name === "blocks") {
    $("nav-editor").setAttribute("aria-current", "page");
    $("nav-preview").removeAttribute("aria-current");
  } else {
    $("nav-preview").setAttribute("aria-current", "page");
    $("nav-editor").removeAttribute("aria-current");
    await renderPreview();
  }
}

function download(content, name, mime) {
  const url = URL.createObjectURL(new Blob([content], { type: mime }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  toast("Файл " + name + " подготовлен");
}

function updateSourceCount() {
  $("count").textContent =
    $("source").value.length.toLocaleString("ru-RU") + " / 20 000";
}

$("example").onclick = () => {
  $("source").value = example;
  $("source").scrollTop = 0;
  updateSourceCount();
};
$("source").addEventListener("input", updateSourceCount);
$("open-file").onclick = () => $("file").click();
$("file").onchange = () =>
  guarded(async () => {
    const file = $("file").files[0];
    if (!file) return;
    try {
      if (file.size > 100000)
        throw new Error("Файл слишком большой; максимум 100 КБ.");
      const text = await file.text();
      if (text.length > 20000)
        throw new Error("Допускается до 20 000 символов.");
      $("source").value = text;
      updateSourceCount();
      toast("Исходный текст загружен");
    } finally {
      $("file").value = "";
    }
  });

$("compose").onclick = () =>
  guarded(async () => {
    if (!$("source").value.trim())
      throw new Error("Добавьте исходный текст или загрузите пример.");
    clearTimeout(renderTimer);
    $("compose").disabled = true;
    $("compose").setAttribute("aria-busy", "true");
    $("compose-label").textContent = "Определяю блоки…";
    try {
      const result = await api("/api/compose", {
        source: $("source").value,
        brand: $("brand").value,
        theme: $("theme").value,
      });
      modelSha = result.model_sha256;
      reviewWarnings = result.warnings.filter(
        (text) => !text.startsWith("Ссылка отписки"),
      );
      $("blocks").replaceChildren();
      result.draft.blocks.forEach((block, index) =>
        addBlock(block, index === 0),
      );
      $("subject").value = result.draft.subject;
      $("preheader").value = result.draft.preheader;
      $("unsubscribe").value = "";
      $("empty").hidden = true;
      $("editor").hidden = false;
      $("exports").hidden = false;
      $("tab-preview").disabled = false;
      $("nav-preview").disabled = false;
      hasDraft = true;
      lastSignature = null;
      $("draft-status").textContent = "Черновик";
      await showTab("blocks");
      await renderPreview();
    } finally {
      $("compose").disabled = false;
      $("compose").removeAttribute("aria-busy");
      $("compose-label").textContent = "Определить блоки";
    }
  });

$("add").onclick = () => {
  if ($("blocks").children.length >= 100)
    return message(["Максимум 100 блоков."]);
  const item = addBlock(
    { type: "details", text: "Новый текстовый блок" },
    true,
  );
  invalidate();
  item.querySelector(".block-text").focus();
  item.querySelector(".block-text").select();
};
$("editor").addEventListener("input", invalidate);
$("tab-blocks").onclick = () => guarded(() => showTab("blocks"));
$("tab-preview").onclick = () => guarded(() => showTab("preview"));
$("nav-editor").addEventListener("click", () =>
  guarded(() => showTab("blocks")),
);
$("nav-preview").onclick = () =>
  guarded(async () => {
    await showTab("preview");
    $("workspace").scrollIntoView({ block: "start" });
  });
document
  .querySelector('[role="tablist"]')
  .addEventListener("keydown", (event) => {
    const tabs = ["blocks", "preview"]
      .map((name) => $("tab-" + name))
      .filter((tab) => !tab.disabled);
    const current = tabs.indexOf(document.activeElement);
    if (
      current < 0 ||
      !["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)
    )
      return;
    event.preventDefault();
    const index =
      event.key === "Home"
        ? 0
        : event.key === "End"
          ? tabs.length - 1
          : (current + (event.key === "ArrowRight" ? 1 : -1) + tabs.length) %
            tabs.length;
    tabs[index].focus();
    guarded(() => showTab(tabs[index].id.replace("tab-", "")));
  });

$("preview").onclick = () => guarded(() => renderPreview(true));
for (const device of ["desktop", "mobile"]) {
  $("device-" + device).onclick = () => {
    $("preview-canvas").dataset.device = device;
    for (const key of ["desktop", "mobile"]) {
      $("device-" + key).setAttribute("aria-pressed", String(key === device));
    }
  };
}
$("html").onclick = () =>
  guarded(async () =>
    download(
      (await renderPreview()).html,
      "newsletter.html",
      "text/html;charset=utf-8",
    ),
  );
$("text").onclick = () =>
  guarded(async () =>
    download(
      (await renderPreview()).text,
      "newsletter.txt",
      "text/plain;charset=utf-8",
    ),
  );
$("json").onclick = () =>
  guarded(async () => {
    const draft = getDraft();
    await api("/api/render", draft);
    download(
      JSON.stringify({ draft, model_sha256: modelSha }, null, 2),
      "newsletter.json",
      "application/json;charset=utf-8",
    );
  });

function updateColorModeButton() {
  const isDark = document.documentElement.dataset.colorMode !== "light";
  const label = isDark ? "Включить светлую тему" : "Включить тёмную тему";
  $("color-mode").setAttribute("aria-label", label);
  $("color-mode").title = label;
  $("color-mode")
    .querySelector("use")
    .setAttribute("href", "/static/icons.svg#" + (isDark ? "sun" : "moon"));
}
$("color-mode").onclick = () => {
  const mode =
    document.documentElement.dataset.colorMode === "light" ? "dark" : "light";
  document.documentElement.dataset.colorMode = mode;
  try {
    localStorage.setItem("mailblocks-color-mode", mode);
  } catch {
    /* Storage is optional. */
  }
  updateColorModeButton();
};
updateColorModeButton();
fetch("/health")
  .then((response) => response.json())
  .then((data) => {
    $("status").textContent = data.model_loaded
      ? "Модель готова к работе"
      : "Модель ещё не обучена";
    document.querySelector(".model-health").dataset.state = data.model_loaded
      ? "ready"
      : "error";
  })
  .catch(() => {
    $("status").textContent = "Сервис недоступен";
    document.querySelector(".model-health").dataset.state = "error";
  });
