const $ = (id) => document.getElementById(id);
let modelSha = null;
let reviewWarnings = [];
let hasDraft = false;
let draftSourceText = "";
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
  return blockEditor.add(block, expanded);
}

function getDraft() {
  return {
    subject: $("subject").value,
    preheader: $("preheader").value,
    brand: $("brand").value,
    unsubscribe_url: $("unsubscribe").value || null,
    blocks: blockEditor.blocks(),
    source_text: draftSourceText,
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
      if (file.size > 16000000) throw new Error("Файл слишком большой.");
      const text = await file.text();
      if (/\.json$/i.test(file.name)) {
        const parsed = JSON.parse(text);
        const result = await api("/api/import-draft", parsed.draft || parsed);
        await loadDraft(result);
      } else if (
        /^\s*(?:<!doctype|<html|<table|<body)/i.test(text) ||
        /\.html?$/i.test(file.name)
      ) {
        if (text.length > 1500000) throw new Error("HTML больше 1,5 МБ.");
        await loadDraft(
          await api("/api/import-html", {
            html: text,
          }),
        );
      } else {
        if (text.length > 20000)
          throw new Error("Допускается до 20 000 символов исходного текста.");
        $("source").value = text;
        updateSourceCount();
        toast("Исходный текст загружен");
      }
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
      });
      modelSha = result.model_sha256;
      draftSourceText = result.draft.source_text || $("source").value;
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

$("add").onclick = () => openLibrary();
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

const blockEditor = new MailBlocksEditor({
  change: invalidate,
  count: updateCount,
  expand: expandBlock,
  message,
  toast,
  labels: () =>
    [...$("block-template").content.querySelectorAll(".block-type option")].map(
      (o) => [o.value, o.textContent],
    ),
  insert: openLibrary,
});
let insertAfter = null;
let catalogEntries = [];
let chosenCatalogId = null;
let catalogPreviewSequence = 0;
function openLibrary(item = null) {
  insertAfter = item;
  $("insert-location").textContent = item
    ? "После выбранного блока"
    : "В конец письма";
  $("library-dialog").showModal();
}
function newBlock() {
  return {
    type: "heading",
    text: "Заголовок письма",
    confidence: null,
    source_index: null,
    style: {
      heading_level: "title",
      align: "left",
      padding_top: 25,
      padding_bottom: 0,
      padding_x: 25,
    },
  };
}
async function loadDraft(result) {
  clearTimeout(renderTimer);
  ++renderSequence;
  modelSha = result.model_sha256 || null;
  reviewWarnings = (result.warnings || []).filter(
    (t) => !t.startsWith("Ссылка отписки"),
  );
  const d = result.draft;
  draftSourceText = d.source_text || "";
  if (draftSourceText) {
    $("source").value = draftSourceText;
    updateSourceCount();
  }
  $("blocks").replaceChildren();
  d.blocks.forEach((b, i) => addBlock(b, i === 0));
  $("subject").value = d.subject;
  $("preheader").value = d.preheader || "";
  $("brand").value = d.brand;
  $("unsubscribe").value = d.unsubscribe_url || "";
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
  blockEditor.refresh();
}
$("close-library").onclick = () => $("library-dialog").close();
$("library-dialog").addEventListener("click", (event) => {
  if (event.target === $("library-dialog")) $("library-dialog").close();
});
$("new-draft").onclick = () =>
  guarded(async () => loadDraft(await api("/api/new-draft", {})));
$("reference").onclick = () =>
  guarded(async () => {
    $("reference").disabled = true;
    try {
      const response = await fetch("/api/reference");
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail);
      await loadDraft(data);
      await showTab("preview");
    } finally {
      $("reference").disabled = false;
    }
  });
$("import-email").onclick = () => $("file").click();
for (const kind of ["zip", "eml"]) {
  $(kind).onclick = () =>
    guarded(async () => {
      await renderPreview();
      const response = await fetch("/api/export/" + kind, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(getDraft()),
      });
      if (!response.ok) {
        const error = await response.json();
        throw new Error(
          typeof error.detail === "string"
            ? error.detail
            : "Проверьте поля письма",
        );
      }
      download(
        await response.blob(),
        "newsletter." + kind,
        kind === "zip" ? "application/zip" : "message/rfc822",
      );
    });
}

function catalogElement(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text) node.textContent = text;
  return node;
}
function drawCatalog() {
  const search = $("catalog-search").value.toLocaleLowerCase("ru");
  const category = $("catalog-category").value;
  $("dialog-library").replaceChildren();
  const matches = catalogEntries.filter(
    (e) =>
      (!category || e.category === category) &&
      (!search ||
        (e.name + " " + e.category).toLocaleLowerCase("ru").includes(search)),
  );
  for (const entry of matches) {
    const row = catalogElement("button", "catalog-entry");
    row.classList.toggle("selected", entry.id === chosenCatalogId);
    row.dataset.catalogId = entry.id;
    const number = catalogElement(
      "span",
      "catalog-number",
      String(entry.order).padStart(2, "0"),
    );
    const copy = catalogElement("span", "catalog-entry-copy");
    copy.append(
      catalogElement("strong", "", entry.name),
      catalogElement("small", "", entry.category),
    );
    row.append(number, copy);
    row.onclick = () => guarded(() => selectCatalog(entry));
    $("dialog-library").append(row);
  }
  if (!matches.length)
    $("dialog-library").append(
      catalogElement("p", "field-help", "Блоки не найдены."),
    );
}
async function selectCatalog(entry) {
  chosenCatalogId = entry.id;
  drawCatalog();
  $("catalog-title").textContent = entry.name;
  $("insert-catalog").disabled = true;
  const sequence = ++catalogPreviewSequence;
  const result = await api("/api/render", {
    subject: entry.name,
    brand: "Школа дизайна НИУ ВШЭ",
    blocks: [entry.block],
  });
  if (sequence !== catalogPreviewSequence) return;
  $("catalog-frame").srcdoc = result.html;
  $("insert-catalog").disabled = false;
}
$("catalog-search").oninput = drawCatalog;
$("catalog-category").onchange = drawCatalog;
$("open-catalog").onclick = () => openLibrary();
$("insert-catalog").onclick = () =>
  guarded(async () => {
    const entry = catalogEntries.find((e) => e.id === chosenCatalogId);
    if (!entry) return;
    const after = insertAfter;
    $("library-dialog").close();
    const block = structuredClone(entry.block);
    if (!hasDraft) await loadDraft(await api("/api/new-draft", {}));
    {
      const shellCategory = ["Шапки", "Подвалы"].includes(entry.category);
      if (shellCategory) {
        const ids = new Set(
          catalogEntries
            .filter((e) => e.category === entry.category)
            .map((e) => e.id),
        );
        for (const existing of [...$("blocks").children]) {
          if (
            ids.has(existing.blockData.catalog_id) ||
            (entry.category === "Шапки" && existing.blockData.type === "banner")
          )
            existing.remove();
        }
      }
      if ($("blocks").children.length >= 150)
        throw new Error("Максимум 150 блоков.");
      const item = addBlock(block, true);
      if (entry.category === "Шапки") $("blocks").prepend(item);
      else if (entry.category === "Подвалы") $("blocks").append(item);
      else if (
        after?.isConnected &&
        !/^shd-0(?:2[5-9]|3[0-6])$/.test(after.blockData.catalog_id || "")
      )
        after.after(item);
      else {
        const footer = [...$("blocks").children].find((node) =>
          /^shd-0(?:2[5-9]|3[0-6])$/.test(node.blockData.catalog_id || ""),
        );
        if (footer) footer.before(item);
      }
      updateCount();
      invalidate();
      await showTab("blocks");
      item.scrollIntoView({ block: "start" });
    }
  });
fetch("/api/catalog")
  .then((r) => r.json())
  .then((data) => {
    if (!Array.isArray(data.entries)) throw new Error("Каталог недоступен");
    catalogEntries = data.entries;
    $("catalog-count").textContent = String(data.count);
    const categories = [...new Set(catalogEntries.map((e) => e.category))];
    for (const category of categories) {
      $("catalog-category").append(new Option(category, category));
      const button = catalogElement(
        "button",
        "library-item",
        category +
          " · " +
          catalogEntries.filter((e) => e.category === category).length,
      );
      button.onclick = () => {
        $("catalog-category").value = category;
        $("catalog-search").value = "";
        drawCatalog();
        openLibrary();
      };
      $("block-library").append(button);
    }
    drawCatalog();
  })
  .catch((error) => message([error.message], "error"));
