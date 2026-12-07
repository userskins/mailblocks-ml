/* Typed email blocks and editable slots for imported table layouts. */
window.MailBlocksEditor = class {
  constructor(hooks) {
    this.hooks = hooks;
    this.sequence = 0;
  }
  el(tag, attrs = {}, text = "") {
    const node = document.createElement(tag);
    Object.assign(node, attrs);
    if (text) node.textContent = text;
    return node;
  }
  clean(value, rich = false) {
    const result = DOMPurify.sanitize(value || "", {
      ...(rich
        ? {
            ALLOWED_TAGS: [
              "b",
              "strong",
              "i",
              "em",
              "u",
              "s",
              "span",
              "br",
              "p",
              "div",
              "a",
              "ul",
              "ol",
              "li",
              "sup",
              "sub",
            ],
          }
        : {}),
      FORBID_TAGS: [
        "script",
        "style",
        "iframe",
        "object",
        "embed",
        "form",
        "svg",
        "math",
      ],
      FORBID_ATTR: ["srcset"],
      ADD_ATTR: [
        "target",
        "bgcolor",
        "cellpadding",
        "cellspacing",
        "background",
      ],
    });
    const holder = this.el("template");
    holder.innerHTML = result;
    holder.content.querySelectorAll("[style]").forEach((node) => {
      for (const prop of Array.from(node.style)) {
        if (
          /url\s*\(|expression|behavior|position/i.test(
            node.style.getPropertyValue(prop),
          ) ||
          /^(position|z-index|behavior)$/i.test(prop)
        )
          node.style.removeProperty(prop);
      }
    });
    return holder.innerHTML;
  }
  plain(value) {
    const t = this.el("template");
    t.innerHTML = this.clean(value);
    return t.content.textContent.trim();
  }
  field(parent, label, value, change, type = "text", attrs = {}) {
    const wrap = this.el("label", { className: "block-field" }, label);
    const input = this.el(type === "textarea" ? "textarea" : "input", {
      value: value ?? "",
      ...attrs,
    });
    if (type !== "textarea") input.type = type;
    else input.rows = 3;
    input.addEventListener("input", () => change(input.value));
    wrap.append(input);
    parent.append(wrap);
    return input;
  }
  button(parent, label, action, className = "button secondary") {
    const button = this.el("button", { type: "button", className }, label);
    button.onclick = action;
    parent.append(button);
    return button;
  }
  rich(parent, label, value, change, dark = false) {
    const box = this.el("div", { className: "rich-field" });
    box.append(this.el("div", { className: "rich-label" }, label));
    const toolbar = this.el("div", {
      className: "rich-toolbar",
      role: "toolbar",
    });
    const editor = this.el("div", {
      className: "rich-editor",
      contentEditable: "true",
      role: "textbox",
    });
    editor.setAttribute("aria-label", label);
    editor.setAttribute("aria-multiline", "true");
    editor.innerHTML = this.clean(value, true);
    if (dark) editor.classList.add("rich-on-dark");
    let saved;
    const remember = () => {
      const s = getSelection();
      if (s.rangeCount && editor.contains(s.anchorNode))
        saved = s.getRangeAt(0).cloneRange();
    };
    editor.addEventListener("mouseup", remember);
    editor.addEventListener("keyup", remember);
    const commit = () => change(this.clean(editor.innerHTML, true));
    editor.addEventListener("input", commit);
    const insert = (fragment) => {
      const s = getSelection();
      let r = saved;
      if (!r || !editor.contains(r.commonAncestorContainer)) {
        r = document.createRange();
        r.selectNodeContents(editor);
        r.collapse(false);
      }
      r.deleteContents();
      const last = fragment.lastChild;
      r.insertNode(fragment);
      if (last) {
        r.setStartAfter(last);
        r.collapse(true);
        s.removeAllRanges();
        s.addRange(r);
        saved = r.cloneRange();
      }
      commit();
    };
    editor.addEventListener("paste", (event) => {
      event.preventDefault();
      remember();
      const html = event.clipboardData.getData("text/html");
      const t = this.el("template");
      if (html) t.innerHTML = this.clean(html, true);
      else
        t.content.append(
          document.createTextNode(event.clipboardData.getData("text/plain")),
        );
      insert(t.content);
    });
    const wrapSelection = (tag, style) => {
      remember();
      if (!saved || saved.collapsed) {
        this.hooks.toast("Выделите фрагмент текста для форматирования");
        return;
      }
      const node = this.el(tag);
      if (style) Object.assign(node.style, style);
      node.append(saved.extractContents());
      saved.insertNode(node);
      const r = document.createRange();
      r.selectNodeContents(node);
      getSelection().removeAllRanges();
      getSelection().addRange(r);
      saved = r;
      commit();
    };
    for (const [text, tag, title] of [
      ["Ж", "strong", "Жирный"],
      ["К", "em", "Курсив"],
      ["Ч", "u", "Подчёркнутый"],
    ]) {
      const b = this.button(
        toolbar,
        text,
        () => wrapSelection(tag),
        "format-button",
      );
      b.title = title;
      b.setAttribute("aria-label", title);
      b.onmousedown = (e) => e.preventDefault();
    }
    const highlight = this.button(
      toolbar,
      "Маркер",
      () =>
        wrapSelection("span", { backgroundColor: "#fff0a8", color: "#202020" }),
      "format-button",
    );
    highlight.onmousedown = (e) => e.preventDefault();
    const list = this.button(
      toolbar,
      "Список",
      () => {
        remember();
        const selection =
          saved && !saved.collapsed ? saved.toString() : editor.innerText;
        const ul = document.createElement("ul");
        selection
          .split(/\n+/)
          .filter((t) => t.trim())
          .forEach((t) => {
            const li = document.createElement("li");
            li.textContent = t.replace(/^[-*•]\s*/, "");
            ul.append(li);
          });
        if (saved && !saved.collapsed) {
          const f = document.createDocumentFragment();
          f.append(ul);
          insert(f);
        } else {
          editor.replaceChildren(ul);
          commit();
        }
      },
      "format-button",
    );
    list.onmousedown = (e) => e.preventDefault();
    const color = this.el("input", {
      type: "color",
      value: "#1c52dc",
      title: "Цвет выделенного текста",
    });
    color.setAttribute("aria-label", "Цвет выделенного текста");
    color.onmousedown = remember;
    color.oninput = () => wrapSelection("span", { color: color.value });
    toolbar.append(color);
    const linkRow = this.el("div", {
      className: "rich-link-row",
      hidden: true,
    });
    const link = this.el("input", { type: "url", placeholder: "https://…" });
    link.setAttribute("aria-label", "Адрес ссылки");
    linkRow.append(link);
    const linkButton = this.button(
      toolbar,
      "Ссылка",
      () => {
        remember();
        linkRow.hidden = !linkRow.hidden;
        if (!linkRow.hidden) link.focus();
      },
      "format-button",
    );
    linkButton.onmousedown = (e) => e.preventDefault();
    this.button(
      linkRow,
      "Применить",
      () => {
        if (!/^(https?:\/\/|mailto:|tel:)/i.test(link.value)) {
          this.hooks.toast("Укажите полный адрес ссылки");
          return;
        }
        if (!saved || saved.collapsed) {
          this.hooks.toast("Сначала выделите текст ссылки");
          return;
        }
        const node = this.el("a");
        node.href = link.value;
        node.style.textDecoration = "underline";
        node.append(saved.extractContents());
        saved.insertNode(node);
        linkRow.hidden = true;
        commit();
      },
      "button secondary",
    );
    box.append(toolbar, linkRow, editor);
    parent.append(box);
    return editor;
  }
  imageFields(parent, block, commit) {
    if (block.asset_name)
      parent.append(
        this.el(
          "p",
          { className: "field-help" },
          "Из исходника: " +
            block.asset_name +
            ". Загрузите файл или укажите URL.",
        ),
      );
    const image = this.field(
      parent,
      "Адрес изображения",
      block.image_url,
      (v) => {
        block.image_url = v || null;
        commit();
      },
      "url",
      { placeholder: "https://…" },
    );
    const upload = this.el("input", {
      type: "file",
      accept: "image/png,image/jpeg,image/gif,image/webp",
      hidden: true,
    });
    this.button(
      parent,
      "Загрузить с компьютера",
      () => upload.click(),
      "button secondary image-upload",
    );
    parent.append(upload);
    upload.onchange = async () => {
      const file = upload.files[0];
      if (!file) return;
      if (file.size > 3 * 1024 * 1024) {
        this.hooks.toast("Максимум 3 МБ на изображение");
        return;
      }
      if (
        !["image/png", "image/jpeg", "image/gif", "image/webp"].includes(
          file.type,
        )
      ) {
        this.hooks.toast("Выберите PNG, JPEG, GIF или WebP");
        return;
      }
      const value = await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result);
        reader.onerror = reject;
        reader.readAsDataURL(file);
      });
      block.image_url = value;
      image.value = "";
      image.placeholder = file.name + " (загружено)";
      commit();
    };
    this.field(parent, "Описание изображения (alt)", block.image_alt, (v) => {
      block.image_alt = v;
      commit();
    });
    this.field(
      parent,
      "Ширина изображения, px",
      block.image_width ?? 550,
      (v) => {
        block.image_width = Number(v);
        commit();
      },
      "number",
      { min: 32, max: 800 },
    );
    this.field(
      parent,
      "Ссылка при нажатии",
      block.link_url,
      (v) => {
        block.link_url = v || null;
        commit();
      },
      "url",
      { placeholder: "https://…" },
    );
  }
  styleFields(parent, block, commit) {
    const details = this.el("details", { className: "block-style-settings" });
    details.append(this.el("summary", {}, "Оформление блока"));
    const grid = this.el("div", { className: "style-grid" });
    const s = (block.style ??= {});
    const align = this.el(
      "label",
      { className: "block-field" },
      "Выравнивание",
    );
    const select = this.el("select");
    for (const [v, t] of [
      ["left", "Слева"],
      ["center", "По центру"],
      ["right", "Справа"],
    ])
      select.append(new Option(t, v));
    select.value = s.align || "left";
    select.onchange = () => {
      s.align = select.value;
      commit();
    };
    align.append(select);
    grid.append(align);
    this.field(
      grid,
      "Фон",
      s.background ||
        (block.type === "footer" || block.type === "banner"
          ? "#000001"
          : "#ffffff"),
      (v) => {
        s.background = v;
        commit();
      },
      "color",
    );
    this.field(
      grid,
      "Цвет текста",
      s.color || (block.type === "footer" ? "#fffffe" : "#202020"),
      (v) => {
        s.color = v;
        commit();
      },
      "color",
    );
    if (["heading", "details", "intro", "list", "footer"].includes(block.type))
      this.field(
        grid,
        "Размер текста, px",
        s.font_size || (["heading"].includes(block.type) ? 22 : 16),
        (v) => {
          s.font_size = Number(v) || null;
          commit();
        },
        "number",
        { min: 8, max: 72 },
      );
    for (const [key, label, val] of [
      ["padding_top", "Отступ сверху, px", 15],
      ["padding_bottom", "Отступ снизу, px", 15],
      ["padding_x", "Отступ по краям, px", 25],
    ])
      this.field(
        grid,
        label,
        s[key] ?? val,
        (v) => {
          s[key] = Number(v);
          if (key !== "padding_x") block.spacing_mode = "original";
          commit();
        },
        "number",
        { min: 0, max: 100 },
      );
    if (["button", "cta"].includes(block.type)) {
      this.field(
        grid,
        "Цвет кнопки",
        s.button_background || "#000000",
        (v) => {
          s.button_background = v;
          commit();
        },
        "color",
      );
      this.field(
        grid,
        "Текст кнопки",
        s.button_color || "#ffffff",
        (v) => {
          s.button_color = v;
          commit();
        },
        "color",
      );
      this.field(
        grid,
        "Ширина кнопки, px",
        s.button_width ?? 268,
        (v) => {
          s.button_width = Number(v);
          commit();
        },
        "number",
        { min: 80, max: 700 },
      );
      this.field(
        grid,
        "Скругление, px",
        s.button_radius ?? 0,
        (v) => {
          s.button_radius = Number(v);
          commit();
        },
        "number",
        { min: 0, max: 40 },
      );
    }
    details.append(grid);
    parent.append(details);
  }
  layoutFields(parent, item, block) {
    this.field(parent, "Название блока", block.name, (v) => {
      block.name = v;
      this.changed(item);
    });
    const tabs = this.el("div", { className: "layout-tabs" });
    const fields = this.el("div", { className: "layout-slot-fields" });
    parent.append(tabs, fields);
    const show = (mode) => {
      fields.replaceChildren();
      tabs
        .querySelectorAll("button")
        .forEach((b) =>
          b.classList.toggle("selected", b.dataset.mode === mode),
        );
      const holder = this.el("template");
      holder.innerHTML = this.clean(block.layout_html);
      const save = () => {
        block.layout_html = holder.innerHTML;
        block.text = holder.content.textContent.trim().slice(0, 20000);
        this.changed(item);
      };
      let nodes = [];
      if (mode === "text") {
        nodes = [...holder.content.querySelectorAll("div,p,h1,h2,h3")].filter(
          (n) =>
            n.textContent.trim() && !n.querySelector("div,p,table,h1,h2,h3"),
        );
        nodes.forEach((node, i) =>
          this.rich(
            fields,
            "Текст " + (i + 1),
            node.innerHTML,
            (v) => {
              node.innerHTML = v;
              save();
            },
            /#fff(?:fff|ffe)?\b|color:\s*white/i.test(
              node.getAttribute("style") || "",
            ),
          ),
        );
      } else if (mode === "links") {
        nodes = [...holder.content.querySelectorAll("a")];
        nodes.forEach((node, i) => {
          const group = this.el("div", { className: "slot-group" });
          fields.append(group);
          if (!node.querySelector("img"))
            this.field(
              group,
              "Текст ссылки / кнопки " + (i + 1),
              node.textContent,
              (v) => {
                node.textContent = v;
                save();
              },
            );
          this.field(
            group,
            "Адрес " + (i + 1),
            node.getAttribute("href"),
            (v) => {
              node.setAttribute("href", v);
              save();
            },
            "url",
            { placeholder: "https://…" },
          );
        });
      } else {
        nodes = [...holder.content.querySelectorAll("img")];
        nodes.forEach((node, i) => {
          const group = this.el("div", { className: "slot-group" });
          group.append(this.el("h4", {}, "Изображение " + (i + 1)));
          fields.append(group);
          const obj = {
            image_url: node.getAttribute("src"),
            image_alt: node.getAttribute("alt") || "",
            image_width: Number(node.getAttribute("width")) || 550,
            link_url:
              node.parentElement?.tagName === "A"
                ? node.parentElement.getAttribute("href")
                : null,
          };
          this.imageFields(group, obj, () => {
            if (obj.image_url) node.setAttribute("src", obj.image_url);
            else node.removeAttribute("src");
            node.setAttribute("alt", obj.image_alt);
            node.setAttribute("width", obj.image_width);
            node.style.maxWidth = obj.image_width + "px";
            if (node.parentElement?.tagName === "A") {
              if (obj.link_url)
                node.parentElement.setAttribute("href", obj.link_url);
              else node.parentElement.replaceWith(node);
            } else if (obj.link_url) {
              const a = document.createElement("a");
              a.href = obj.link_url;
              node.replaceWith(a);
              a.append(node);
            }
            save();
          });
        });
      }
      if (!nodes.length)
        fields.append(
          this.el(
            "p",
            { className: "field-help" },
            "В этом блоке нет таких элементов.",
          ),
        );
    };
    for (const [mode, label] of [
      ["text", "Текст и выделения"],
      ["links", "Ссылки и кнопки"],
      ["images", "Изображения"],
    ]) {
      const b = this.button(tabs, label, () => show(mode), "layout-tab");
      b.dataset.mode = mode;
    }
    show(
      block.layout_html.includes("<img") && !block.text.trim()
        ? "images"
        : block.layout_html.includes("<a") && block.text.trim().length < 100
          ? "links"
          : "text",
    );
  }
  buildFields(item) {
    const block = item.blockData;
    const body = item.querySelector(".block-content");
    body.replaceChildren();
    const commit = () => this.changed(item);
    if (block.type === "layout") this.layoutFields(body, item, block);
    else {
      const wrap = this.el("label", { className: "block-field" }, "Тип блока");
      const select = this.el("select", { className: "block-type" });
      for (const [value, label] of this.hooks.labels())
        if (value !== "layout") select.append(new Option(label, value));
      select.value = block.type;
      select.onchange = () => {
        block.type = select.value;
        block.rich_html ??= null;
        this.changed(item);
        this.buildFields(item);
      };
      wrap.append(select);
      body.append(wrap);
      if (["image", "banner"].includes(block.type)) {
        this.imageFields(body, block, commit);
        if (block.type === "banner")
          this.field(
            body,
            "Фоновое изображение шапки (URL)",
            block.background_image_url,
            (v) => {
              block.background_image_url = v || null;
              commit();
            },
            "url",
          );
      } else if (["button", "cta"].includes(block.type)) {
        if (block.link_asset_name)
          body.append(
            this.el(
              "p",
              { className: "field-help" },
              "Нужен публичный адрес файла: " + block.link_asset_name,
            ),
          );
        this.field(
          body,
          "Надпись на кнопке",
          block.button_label || block.text,
          (v) => {
            block.button_label = v;
            if (block.type === "button") block.text = v;
            commit();
          },
        );
        this.field(
          body,
          "Адрес кнопки",
          block.link_url,
          (v) => {
            block.link_url = v || null;
            commit();
          },
          "url",
          { placeholder: "https://…" },
        );
      } else if (block.type === "spacer")
        this.field(
          body,
          "Высота отступа, px",
          block.height ?? 25,
          (v) => {
            block.height = Number(v);
            commit();
          },
          "number",
          { min: 0, max: 150 },
        );
      else if (block.type === "social") {
        block.social_links ??= [];
        block.social_links.forEach((link, index) => {
          const g = this.el("div", { className: "slot-group" });
          body.append(g);
          this.field(g, "Название", link.label, (v) => {
            link.label = v;
            commit();
          });
          this.field(
            g,
            "Ссылка",
            link.url,
            (v) => {
              link.url = v;
              commit();
            },
            "url",
          );
          this.field(
            g,
            "Иконка (URL, необязательно)",
            link.image_url,
            (v) => {
              link.image_url = v || null;
              commit();
            },
            "url",
          );
          this.button(
            g,
            "Удалить ссылку",
            () => {
              block.social_links.splice(index, 1);
              commit();
              this.buildFields(item);
            },
            "text-button",
          );
        });
        this.button(
          body,
          "Добавить соцсеть",
          () => {
            if (block.social_links.length >= 12) return;
            block.social_links.push({
              label: "Название",
              url: "",
              image_url: null,
            });
            this.buildFields(item);
          },
          "button secondary",
        );
      } else if (block.type !== "divider") {
        if (block.type === "heading") {
          const label = this.el(
            "label",
            { className: "block-field" },
            "Вид заголовка",
          );
          const level = this.el("select");
          level.append(
            new Option("Большой заголовок", "title"),
            new Option("Заголовок раздела с линиями", "section"),
          );
          level.value = block.style?.heading_level || "section";
          level.onchange = () => {
            block.style ??= {};
            block.style.heading_level = level.value;
            commit();
          };
          label.append(level);
          body.append(label);
        }
        const plain = this.el("div");
        plain.textContent = block.text;
        this.rich(
          body,
          "Текст блока",
          block.rich_html || plain.innerHTML.replace(/\n/g, "<br>"),
          (v) => {
            block.rich_html = v;
            block.text = this.plain(v);
            commit();
          },
          block.type === "footer",
        );
      }
      this.styleFields(body, block, commit);
    }
    const gapField = this.el(
      "label",
      { className: "block-field" },
      "Расстояние от предыдущего блока",
    );
    const gap = this.el("select", {
      ariaLabel: "Расстояние от предыдущего блока",
    });
    gap.append(new Option("По правилам Школы дизайна", "auto"));
    for (const px of [0, 10, 15, 25, 35])
      gap.append(new Option(px + " px", String(px)));
    gap.append(new Option("Сохранить отступы исходного блока", "original"));
    gap.value =
      block.spacing_mode === "original"
        ? "original"
        : String(block.gap_before_px ?? "auto");
    const adjustableCatalogIds = [
      4, 7, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21,
    ];
    if (
      block.type === "layout" &&
      !adjustableCatalogIds.includes(Number(block.catalog_id?.slice(-3)))
    ) {
      gap.value = "original";
      gap.disabled = true;
      gap.title =
        "Геометрия фирменной шапки, подвала или импортированного HTML сохраняется";
    }
    gap.onchange = () => {
      block.spacing_mode = gap.value === "original" ? "original" : "school";
      block.gap_before_px = ["original", "auto"].includes(gap.value)
        ? null
        : Number(gap.value);
      commit();
    };
    gapField.append(gap);
    body.append(gapField);
    const actions = this.el("div", { className: "block-secondary-actions" });
    this.button(
      actions,
      "Дублировать",
      () => {
        const clone = this.add(structuredClone(block), true);
        item.after(clone);
        this.hooks.count();
        this.hooks.change();
      },
      "text-button",
    );
    this.button(
      actions,
      "Добавить блок после",
      () => this.hooks.insert(item),
      "text-button",
    );
    body.append(actions);
  }
  summary(item) {
    const b = item.blockData;
    const labels = Object.fromEntries(this.hooks.labels());
    item.querySelector(".block-title").textContent =
      b.type === "layout" ? b.name || "Блок из HTML" : labels[b.type];
    item.querySelector(".block-type-icon use").setAttribute(
      "href",
      "/static/icons.svg#" +
        ({
          heading: "text-h-one",
          intro: "chat-text",
          list: "list-bullets",
          button: "cursor-click",
          cta: "cursor-click",
          footer: "envelope-simple",
          image: "file-text",
          banner: "file-text",
          social: "squares-four",
          layout: "squares-four",
        }[b.type] || "text-align-left"),
    );
    item.querySelector(".block-excerpt").textContent = (
      b.button_label ||
      b.text ||
      b.image_alt ||
      {
        image: "Добавьте изображение",
        banner: "Добавьте фирменный баннер",
        divider: "Горизонтальная линия",
        spacer: "Отступ: " + (b.height || 25) + " px",
        social: "Ссылок: " + (b.social_links?.length || 0),
      }[b.type] ||
      "Редактируемый блок"
    ).replace(/\s+/g, " ");
    item.querySelector(".confidence").textContent =
      b.confidence == null ? "Вручную" : Math.round(b.confidence * 100) + "%";
    let preview = item.querySelector(".native-block-preview");
    if (!preview) {
      preview = this.el("div", { className: "native-block-preview" });
      item.querySelector(".block-bar").after(preview);
    }
    preview.replaceChildren();
    preview.hidden = true;
    if (["button", "cta"].includes(b.type)) {
      preview.hidden = false;
      const button = this.el(
        "span",
        { className: "email-button-sample" },
        b.button_label || b.text || "Текст кнопки",
      );
      button.style.backgroundColor = b.style?.button_background || "#000000";
      button.style.color = b.style?.button_color || "#ffffff";
      button.style.borderRadius = (b.style?.button_radius || 0) + "px";
      preview.append(button);
    } else if (
      ["image", "banner"].includes(b.type) &&
      /^(https?:\/\/|data:image\/(png|jpeg|gif|webp);base64,)/i.test(
        b.image_url || "",
      )
    ) {
      preview.hidden = false;
      preview.append(
        this.el("img", {
          src: b.image_url,
          alt: b.image_alt || "Изображение блока",
        }),
      );
    }
  }
  changed(item) {
    item.blockData.confidence = null;
    this.summary(item);
    this.hooks.change();
  }
  add(block, expanded = false) {
    const item = document
      .getElementById("block-template")
      .content.firstElementChild.cloneNode(true);
    item.blockData = structuredClone(block);
    const b = item.blockData;
    b.style ??= {};
    if (b.type === "cta" && !b.link_url) {
      const m = b.text.match(/https?:\/\/[^\s<>"']+/);
      if (m) {
        b.link_url = m[0];
        b.button_label =
          b.text.slice(0, m.index).replace(/[\s:]+$/, "") || "Открыть ссылку";
      }
    }
    const id = "rich-block-" + ++this.sequence;
    item.querySelector(".block-content").id = id;
    for (const q of [".block-toggle", ".expand-block"])
      item.querySelector(q).setAttribute("aria-controls", id);
    const toggle = () =>
      this.hooks.expand(item, !item.classList.contains("is-expanded"));
    item.querySelector(".block-toggle").onclick = toggle;
    item.querySelector(".expand-block").onclick = toggle;
    item.querySelector(".remove").onclick = () => {
      if (document.getElementById("blocks").children.length === 1)
        return this.hooks.message([
          "В письме должен остаться хотя бы один блок.",
        ]);
      item.remove();
      this.hooks.count();
      this.hooks.change();
    };
    item.querySelector(".up").onclick = () => {
      if (item.previousElementSibling) {
        item.previousElementSibling.before(item);
        this.hooks.count();
        this.hooks.change();
      }
    };
    item.querySelector(".down").onclick = () => {
      if (item.nextElementSibling) {
        item.nextElementSibling.after(item);
        this.hooks.count();
        this.hooks.change();
      }
    };
    document.getElementById("blocks").append(item);
    this.buildFields(item);
    this.summary(item);
    this.hooks.expand(item, expanded);
    this.hooks.count();
    return item;
  }
  blocks() {
    return [...document.getElementById("blocks").children].map((item) =>
      structuredClone(item.blockData),
    );
  }
  refresh() {
    document
      .querySelectorAll("#blocks > .block")
      .forEach((item) => this.summary(item));
  }
};
