const $ = (id) => document.getElementById(id);
let modelSha = null;
let reviewWarnings = [];
const example = `Открытая лекция: как устроено машинное обучение

Друзья! Приглашаем вас на встречу о машинном обучении. Поговорим о том, как из данных получить работающий сервис.

Лекция состоится 15 декабря в 18:00 МСК, аудитория 204. Продолжительность — 90 минут. Это демонстрационный пример.

В программе:
- Подготовка данных
- Обучение и оценка модели
- Запуск приложения

Зарегистрируйтесь на встречу: https://example.org/lecture

Вы получили это письмо, потому что подписаны на новости факультета. Контакт редакции: editor@example.org.`;
function message(texts) {
  $("messages").replaceChildren(...texts.map((text) => {
    const p = document.createElement("p"); p.textContent = text; return p;
  }));
}
async function api(url, data) {
  const response = await fetch(url, {method: "POST", headers: {"Content-Type":"application/json"}, body: JSON.stringify(data)});
  const result = await response.json();
  if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : "Проверьте заполненные поля и длину текста.");
  return result;
}
function addBlock(block) {
  const item = $("block-template").content.firstElementChild.cloneNode(true);
  item.querySelector(".block-type").value = block.type;
  item.querySelector(".block-text").value = block.text;
  item.dataset.confidence = block.confidence ?? "";
  item.dataset.sourceIndex = block.source_index ?? "";
  item.querySelector(".confidence").textContent = block.confidence == null ? "Добавлен вручную" : `Оценка модели: ${Math.round(block.confidence * 100)}%`;
  item.querySelector(".remove").onclick = () => {
    if ($("blocks").children.length === 1) return message(["В письме должен остаться хотя бы один блок."]);
    item.remove(); updateCount(); invalidate();
  };
  item.querySelector(".up").onclick = () => {if (item.previousElementSibling) {item.before(item.previousElementSibling); invalidate();}};
  item.querySelector(".down").onclick = () => {if (item.nextElementSibling) {item.after(item.nextElementSibling); invalidate();}};
  item.addEventListener("input", () => {item.dataset.confidence = ""; item.querySelector(".confidence").textContent = "Изменён вручную"; invalidate();});
  $("blocks").append(item); updateCount();
}
function updateCount() {$("block-count").textContent = `${$("blocks").children.length} блоков`;}
function invalidate() {$("preview-section").hidden = true;}
function getDraft() {
  return {subject: $("subject").value, preheader: $("preheader").value, brand: $("brand").value,
    theme: $("theme").value, unsubscribe_url: $("unsubscribe").value || null,
    blocks: [...$("blocks").children].map((item) => ({type: item.querySelector(".block-type").value,
      text: item.querySelector(".block-text").value,
      confidence: item.dataset.confidence === "" ? null : Number(item.dataset.confidence),
      source_index: item.dataset.sourceIndex === "" ? null : Number(item.dataset.sourceIndex)}))};
}
function download(content, name, mime) {
  const url = URL.createObjectURL(new Blob([content], {type: mime}));
  const a = document.createElement("a"); a.href = url; a.download = name; a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
async function guarded(action) {try {await action();} catch (error) {message([error.message]);}}
async function preview() {
  const result = await api("/api/render", getDraft());
  $("frame").srcdoc = result.html; $("preview-section").hidden = false;
  message([...reviewWarnings, ...result.warnings]);
  return result;
}
$("example").onclick = () => {$("source").value = example; updateSourceCount();};
function updateSourceCount() {$("count").textContent = `${$("source").value.length} / 20 000`;}
$("source").addEventListener("input", updateSourceCount);
$("file").onchange = () => guarded(async () => {
  const file = $("file").files[0]; if (!file) return;
  if (file.size > 100000) throw new Error("Файл слишком большой; максимум 100 КБ.");
  const text = await file.text(); if (text.length > 20000) throw new Error("Допускается до 20 000 символов.");
  $("source").value = text; updateSourceCount();
});
$("compose").onclick = () => guarded(async () => {
  $("compose").disabled = true;
  try {
    const result = await api("/api/compose", {source: $("source").value, brand: $("brand").value, theme: $("theme").value});
    modelSha = result.model_sha256;
    reviewWarnings = result.warnings.filter(text => !text.startsWith("Ссылка отписки"));
    $("blocks").replaceChildren();
    result.draft.blocks.forEach(addBlock); $("subject").value = result.draft.subject;
    $("preheader").value = result.draft.preheader; $("unsubscribe").value = "";
    $("empty").hidden = true; $("editor").hidden = false;
    await preview();
  } finally {$("compose").disabled = false;}
});
$("add").onclick = () => {if ($("blocks").children.length >= 100) return message(["Максимум 100 блоков."]); addBlock({type:"details",text:"Новый текстовый блок"}); invalidate();};
$("editor").addEventListener("input", invalidate);
$("preview").onclick = () => guarded(preview);
$("html").onclick = () => guarded(async () => download((await preview()).html, "newsletter.html", "text/html;charset=utf-8"));
$("text").onclick = () => guarded(async () => download((await preview()).text, "newsletter.txt", "text/plain;charset=utf-8"));
$("json").onclick = () => guarded(async () => {const draft = getDraft(); await api("/api/render", draft); download(JSON.stringify({draft,model_sha256:modelSha},null,2), "newsletter.json", "application/json;charset=utf-8");});
fetch("/health").then(r => r.json()).then(data => {$("status").textContent = data.model_loaded ? "Учебная модель · локальный запуск" : "Модель ещё не обучена";}).catch(() => {$("status").textContent = "Сервис недоступен";});
