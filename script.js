/* =========================================================
   ARQTWAN · Comportamiento del sitio
   Sin dependencias. Todo se inicializa de forma defensiva.
   ========================================================= */
(function () {
  "use strict";

  var doc = document;
  var root = doc.documentElement;
  var content = window.ARQTWAN || {};
  var site = content.site || {};
  var reduceMotion =
    window.matchMedia &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  root.classList.remove("no-js");

  /* ---------- Utilidades ---------- */
  function $(sel, ctx) {
    return (ctx || doc).querySelector(sel);
  }

  function $$(sel, ctx) {
    return Array.prototype.slice.call((ctx || doc).querySelectorAll(sel));
  }

  function on(el, evt, fn, opts) {
    if (el) el.addEventListener(evt, fn, opts || false);
  }

  function waLink(message) {
    var phone = (site.whatsapp || "").replace(/[^\d]/g, "");
    var base = "https://wa.me/" + phone;
    return message ? base + "?text=" + encodeURIComponent(message) : base;
  }

  function track(name, params) {
    try {
      doc.dispatchEvent(
        new CustomEvent("arqtwan:track", {
          detail: { name: name, params: params || {} }
        })
      );
      if (typeof window.gtag === "function") {
        window.gtag("event", name, params || {});
      }
    } catch (err) {
      /* la analitica nunca debe romper la pagina */
    }
  }

  /* ---------- Cabecera ---------- */
  function initHeader() {
    var header = $("[data-header]");
    if (!header) return;

    var onScroll = function () {
      header.classList.toggle("is-scrolled", window.scrollY > 24);
      var top = $("[data-back-top]");
      if (top) top.classList.toggle("is-visible", window.scrollY > 700);
    };

    onScroll();
    on(window, "scroll", onScroll, { passive: true });
  }

  /* ---------- Video de portada ----------
     La imagen de fondo es el primer cuadro del video. El video se
     descarga despues de cargar la pagina, en version liviana para
     celular, y aparece solo cuando ya esta en movimiento. Con
     prefers-reduced-motion o ahorro de datos queda la imagen. */
  function initHeroVideo() {
    var video = $("[data-hero-video]");
    if (!video || reduceMotion) return;
    if (navigator.connection && navigator.connection.saveData) return;

    var small = window.matchMedia && window.matchMedia("(max-width: 760px)").matches;
    var visible = true;

    function play() {
      if (!visible || doc.hidden || !video.paused) return;
      var started = video.play();
      if (started && typeof started.catch === "function") {
        started.catch(function () {
          /* Bloqueado (por ejemplo, ahorro de bateria): se reintenta al tocar. */
        });
      }
    }

    function start() {
      video.muted = true;
      video.src = video.getAttribute(small ? "data-src-mobile" : "data-src");
      play();
      if ("IntersectionObserver" in window) {
        new IntersectionObserver(function (entries) {
          visible = entries[entries.length - 1].isIntersecting;
          if (visible) play();
          else video.pause();
        }).observe(video);
      }
      on(doc, "visibilitychange", play);
      on(doc, "touchend", play, { passive: true });
      on(doc, "click", play);
    }

    on(video, "timeupdate", function () {
      if (video.currentTime > 0) video.classList.add("is-playing");
    });
    on(video, "error", function () {
      video.classList.remove("is-playing");
    });

    if (doc.readyState === "complete") start();
    else on(window, "load", start);
  }

  /* ---------- Navegacion ---------- */
  function initNav() {
    var toggle = $("[data-nav-toggle]");
    var nav = $("[data-nav]");
    if (!toggle || !nav) return;

    function setOpen(open) {
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
      nav.classList.toggle("is-open", open);
      doc.body.classList.toggle("is-locked", open);
    }

    on(toggle, "click", function () {
      setOpen(toggle.getAttribute("aria-expanded") !== "true");
    });

    on(doc, "keydown", function (e) {
      if (e.key === "Escape" && toggle.getAttribute("aria-expanded") === "true") {
        setOpen(false);
        toggle.focus();
      }
    });

    on(window, "resize", function () {
      if (window.innerWidth > 980) setOpen(false);
    });

    $$(".nav a", nav).forEach(function (link) {
      on(link, "click", function () {
        if (window.innerWidth <= 980) setOpen(false);
      });
    });
  }

  /* ---------- Submenu de servicios ---------- */
  function initSubmenus() {
    $$("[data-submenu]").forEach(function (wrap) {
      var button = $("button", wrap);
      if (!button) return;

      function close() {
        wrap.classList.remove("is-open");
        button.setAttribute("aria-expanded", "false");
      }

      on(button, "click", function (e) {
        e.preventDefault();
        var open = wrap.classList.toggle("is-open");
        button.setAttribute("aria-expanded", open ? "true" : "false");
      });

      on(wrap, "mouseenter", function () {
        if (window.innerWidth > 980) {
          wrap.classList.add("is-open");
          button.setAttribute("aria-expanded", "true");
        }
      });

      on(wrap, "mouseleave", function () {
        if (window.innerWidth > 980) close();
      });

      on(doc, "click", function (e) {
        if (!wrap.contains(e.target)) close();
      });

      on(doc, "keydown", function (e) {
        if (e.key === "Escape") close();
      });
    });
  }

  /* ---------- Aparicion al hacer scroll ---------- */
  function initReveal() {
    var items = $$(".reveal");
    if (!items.length) return;

    if (!("IntersectionObserver" in window) || reduceMotion) {
      items.forEach(function (el) {
        el.classList.add("is-visible");
      });
      return;
    }

    var io = new IntersectionObserver(
      function (entries) {
        entries.forEach(function (entry) {
          if (!entry.isIntersecting) return;
          entry.target.classList.add("is-visible");
          io.unobserve(entry.target);
        });
      },
      { rootMargin: "0px 0px -8% 0px", threshold: 0.12 }
    );

    items.forEach(function (el, i) {
      if (!el.style.getPropertyValue("--reveal-delay")) {
        el.style.setProperty("--reveal-delay", Math.min(i, 5) * 70 + "ms");
      }
      io.observe(el);
    });
  }

  /* ---------- Preguntas frecuentes ---------- */
  function initFaq() {
    $$("[data-faq]").forEach(function (group) {
      var items = $$("details", group);
      items.forEach(function (item) {
        on(item, "toggle", function () {
          if (!item.open) return;
          items.forEach(function (other) {
            if (other !== item) other.open = false;
          });
          var summary = $("summary", item);
          if (summary) {
            track("faq_open", { question: summary.textContent.trim().slice(0, 80) });
          }
        });
      });
    });
  }

  /* ---------- Volver arriba ---------- */
  function initBackTop() {
    var button = $("[data-back-top]");
    if (!button) return;
    on(button, "click", function () {
      window.scrollTo({ top: 0, behavior: reduceMotion ? "auto" : "smooth" });
    });
  }

  /* ---------- Enlaces de WhatsApp ---------- */
  function initWhatsApp() {
    $$("[data-wa]").forEach(function (el) {
      var msg = el.getAttribute("data-wa") || "";
      el.setAttribute("href", waLink(msg));
      el.setAttribute("target", "_blank");
      el.setAttribute("rel", "noopener");
      on(el, "click", function () {
        track("whatsapp_click", {
          origen: el.getAttribute("data-wa-origen") || "sitio"
        });
      });
    });
  }

  /* ---------- Footer ---------- */
  function initYear() {
    $$("[data-year]").forEach(function (el) {
      el.textContent = String(new Date().getFullYear());
    });
  }

  /* ---------- Formulario de cotizacion ---------- */
  /* Rellena ciudad y servicio cuando el enlace los trae (?ciudad=…&servicio=…) */
  function prefillForm(form) {
    if (!window.URLSearchParams) return;
    var params = new URLSearchParams(window.location.search);
    var city = form.elements.namedItem("ciudad");
    var service = form.elements.namedItem("servicio");
    if (city && !city.value && params.get("ciudad")) {
      city.value = params.get("ciudad").slice(0, 60);
    }
    if (service && params.get("servicio")) {
      Array.prototype.forEach.call(service.options, function (option) {
        if (option.value === params.get("servicio")) service.value = option.value;
      });
    }
  }

  function initForms() {
    $$("[data-quote-form]").forEach(function (form) {
      var status = $("[data-form-status]", form);
      prefillForm(form);

      function setError(field, hasError) {
        if (!field) return;
        var wrap = field.closest(".field");
        if (wrap) wrap.classList.toggle("has-error", hasError);
        field.setAttribute("aria-invalid", hasError ? "true" : "false");
      }

      function show(kind, message) {
        if (!status) return;
        status.className = "form__status form__status--" + kind + " is-visible";
        status.textContent = message;
      }

      on(form, "submit", function (e) {
        e.preventDefault();

        var name = form.elements.namedItem("nombre");
        var phone = form.elements.namedItem("telefono");
        var service = form.elements.namedItem("servicio");
        var city = form.elements.namedItem("ciudad");
        var message = form.elements.namedItem("mensaje");
        var ok = true;

        if (!name || name.value.trim().length < 2) {
          setError(name, true);
          ok = false;
        } else {
          setError(name, false);
        }

        var digits = phone ? phone.value.replace(/[^\d]/g, "") : "";
        if (digits.length < 7) {
          setError(phone, true);
          ok = false;
        } else {
          setError(phone, false);
        }

        if (!ok) {
          show(
            "error",
            "Revisa tu nombre y un número de teléfono válido para poder responderte."
          );
          track("form_error", { motivo: "validacion" });
          return;
        }

        var lines = [
          form.getAttribute("data-intro") || "Hola Arqtwan, quiero cotizar un proyecto.",
          "",
          "Nombre: " + name.value.trim(),
          "Teléfono: " + phone.value.trim(),
          "Ciudad: " + (city && city.value.trim() ? city.value.trim() : "No indicada")
        ];

        if (service) lines.push("Servicio: " + (service.value || "Por definir"));

        $$("[data-msg]", form).forEach(function (field) {
          if (field.value.trim()) {
            lines.push(field.getAttribute("data-msg") + ": " + field.value.trim());
          }
        });

        if (message && message.value.trim()) {
          lines.push("", "Detalle: " + message.value.trim());
        }

        var url = waLink(lines.join("\n"));
        var link = $("[data-form-fallback]", form);
        if (link) {
          link.href = url;
          link.hidden = false;
        }

        show(
          "ok",
          "Abrimos WhatsApp con tu solicitud lista para enviar. Si no se abre automáticamente, usa el enlace de abajo."
        );

        track("form_submit", {
          servicio: service && service.value ? service.value : "sin_definir",
          ciudad: city && city.value ? city.value : "sin_definir",
          pagina: window.location.pathname,
          tipo: form.getAttribute("data-origen") || "cotizacion"
        });

        window.open(url, "_blank", "noopener");
      });
    });
  }

  /* ---------- Diagnostico rapido ---------- */
  /* Orientacion general. Las reglas de Soacha salen del Acuerdo 29 de 2026
     (arts. 473, 477 y 478), explicadas en data/guides.json. */
  function diagnose(a) {
    var soacha = a.municipio === "soacha";
    var r = { title: "", text: "", list: [], guide: "servicios/licencias.html", guideText: "Ver cómo trabajamos las licencias" };

    if (a.objetivo === "redes") {
      r.title = "Empieza por una revisión de las tuberías";
      r.text = "Reparar o cambiar redes dentro de la casa normalmente no necesita licencia. Lo importante es encontrar el origen antes de romper.";
      r.list = [
        "Toma fotos de las manchas y anota cuándo aparecen.",
        "Cierra todas las llaves y mira si el medidor sigue girando.",
        "Si hay que abrir columnas, vigas o placas, primero se revisa la estructura."
      ];
      r.guide = "servicios/redes.html";
      r.guideText = "Ver redes y tuberías";
      return r;
    }

    if (soacha) {
      r.guide = "guias/pot-soacha-2026.html";
      r.guideText = "Leer la guía del nuevo POT de Soacha";
      if (a.objetivo === "ampliar") {
        r.guide = "guias/segundo-piso-soacha.html";
        r.guideText = "Leer la guía de segundo piso en Soacha";
      } else if (a.objetivo === "reconocer") {
        r.guide = "guias/casa-sin-licencia-soacha.html";
        r.guideText = "Leer la guía de casa sin licencia en Soacha";
      }
    }

    if (a.objetivo === "reconocer" && (a.municipio === "bosa" || a.municipio === "kennedy" || a.municipio === "bogota")) {
      r.guide = "guias/casa-sin-licencia-bosa.html";
      r.guideText = a.municipio === "bosa" ? "Leer la guía de casa sin licencia en Bosa" : "Leer la guía de Bosa: aplica la misma norma de Bogotá";
    }

    if (a.barrio === "no") {
      r.title = "Primero hay que revisar la legalización del barrio";
      r.text = soacha
        ? "En Soacha, un barrio sin legalizar no admite ampliaciones, obra nueva ni reconocimientos. Solo permite reforzamiento estructural, con condiciones."
        : "Sin la legalización del barrio, el trámite de licencia suele quedar bloqueado. Conviene confirmarlo antes de pagar planos.";
      r.list = [
        "Confirma en Planeación si existe una resolución de legalización o un proceso en curso.",
        "No pagues diseños para radicar hasta tener esa respuesta.",
        "Si la casa tiene grietas o fallas, pide una revisión de la estructura."
      ];
      return r;
    }

    if (a.barrio === "nose") {
      r.list.push("Confirma en Planeación si el barrio está legalizado: de eso depende todo lo demás.");
    }

    if (a.objetivo === "reconocer" && a.pisos === "0") {
      r.title = "En un lote vacío no hay construcción por reconocer";
      r.text = "El reconocimiento es para edificaciones que ya existen. Si piensas construir, tu camino es una licencia de obra nueva.";
      r.list.push("Revisa qué uso y cuántos pisos permite la norma del lote.", "Si ya hay algo construido, escríbenos y lo revisamos contigo.");
      r.guide = "servicios/licencias.html";
      r.guideText = "Ver cómo trabajamos las licencias";
      return r;
    }

    if (a.objetivo === "reconocer") {
      if (a.licencia === "si") {
        r.title = "Compara lo construido con tu licencia";
        r.text = "Si la obra coincide con lo aprobado, puede que no necesites reconocimiento. Si construiste de más, hay que revisar esa diferencia.";
        r.list.push("Busca la licencia y los planos aprobados.", "Mide lo construido y compáralo con esos planos.");
      } else {
        r.title = "Tu caso apunta a un reconocimiento";
        r.text = "Es el trámite para poner en regla una construcción que ya existe y se hizo sin licencia. Exige demostrar cómo y cuándo se construyó y revisar su resistencia.";
        r.list.push("Por regla general, la casa debe haberse terminado antes de julio de 2012.");
        if (a.barrio === "si") {
          r.list.push("Si es vivienda de interés social, pregunta primero en la alcaldía: el trámite puede ser gratis.");
        }
        r.list.push("Reúne escritura, predial y recibos o fotos antiguas de la casa.", "Se hace un levantamiento y una revisión de la estructura.");
        if (soacha) r.list.push("El nuevo POT fijó plazos en algunos sectores: conviene revisarlo pronto.");
      }
      return r;
    }

    if (a.objetivo === "nueva") {
      r.title = "Tu caso empieza por la norma del lote";
      r.text = "Antes de diseñar hay que saber qué uso, cuántos pisos y qué ocupación permite el predio. Después vienen los diseños y la licencia.";
      r.list.push(
        "Ten a la mano escritura, certificado de tradición y predial.",
        "Se necesita estudio de suelos para el diseño estructural."
      );
      if (a.pisos !== "0") r.list.push("Si vas a demoler la casa actual, eso también se incluye en el trámite.");
      return r;
    }

    if (a.pisos === "0") {
      r.title = "En un lote, tu caso es de obra nueva";
      r.text = "Como todavía no hay construcción, no se trata de una ampliación. Se revisa la norma del lote y se diseña la casa completa, incluidos los pisos que quieras hacer después.";
      r.list.push("Diseña desde ya la estructura para todos los pisos que piensas construir.");
      return r;
    }

    if (soacha && a.pisos === "4") {
      r.title = "Puede que ya estés en el límite de altura";
      r.text = "En los barrios legalizados con mejoramiento integral, el POT de Soacha permite máximo 4 pisos. Otro piso necesita una revisión muy cuidadosa antes de cualquier gasto.";
    } else if (soacha && a.pisos === "3") {
      r.title = "Un cuarto piso depende del sector";
      r.text = "En Soacha, algunos sectores permiten hasta 4 pisos y en otros la altura básica es de 3. Hay que ubicar tu predio en el mapa del POT.";
    } else {
      r.title = "Ampliar puede ser viable, pero revisa dos cosas";
      r.text = "La norma debe permitir la altura y la estructura actual debe soportar el piso nuevo. Las dos se confirman antes de comprar material.";
    }

    if (a.licencia !== "si") {
      r.list.push("Sin licencia de lo existente, es posible que haya que reconocer la casa y tramitar la ampliación.");
    } else {
      r.list.push("Busca la licencia y los planos: muestran para cuántos pisos se diseñó la casa.");
    }
    r.list.push("Se revisan cimientos, columnas y placa antes de sumar peso.");
    return r;
  }

  function initQuiz() {
    var form = $("[data-quiz]");
    var box = $("[data-quiz-result]");
    if (!form || !box) return;
    var rel = form.getAttribute("data-rel") || "";
    var started = false;

    on(form, "change", function () {
      if (!started) {
        started = true;
        track("diagnostico_inicio");
      }
      /* Una respuesta nueva invalida el resultado anterior */
      box.hidden = true;
      doc.body.classList.remove("has-quiz-result");
    });

    on(form, "submit", function (e) {
      e.preventDefault();
      var answers = {};
      var lines = ["Hola Arqtwan, hice el diagnóstico rápido en la web.", ""];
      $$("fieldset", form).forEach(function (group) {
        var input = $("input:checked", group);
        if (!input) return;
        answers[input.name] = input.value;
        lines.push(
          $("legend", group).textContent.replace(/^\d+\.\s*/, "") +
            " " +
            input.parentNode.textContent.trim()
        );
      });

      var r = diagnose(answers);
      lines.push("", "Resultado: " + r.title, "", "Mi barrio es: ");

      $("[data-quiz-title]", box).textContent = r.title;
      $("[data-quiz-text]", box).textContent = r.text;
      var list = $("[data-quiz-list]", box);
      list.textContent = "";
      r.list.forEach(function (text) {
        var li = doc.createElement("li");
        li.textContent = text;
        list.appendChild(li);
      });

      $("[data-quiz-wa]", box).href = waLink(lines.join("\n"));
      var guide = $("[data-quiz-guide]", box);
      guide.href = rel + r.guide;
      guide.textContent = r.guideText;
      var cities = { soacha: "Soacha", bosa: "Bosa", kennedy: "Kennedy", bogota: "Otra localidad de Bogotá", otro: "Otro municipio" };
      $("[data-quiz-visit]", box).href =
        rel + "visita.html?ciudad=" + encodeURIComponent(cities[answers.municipio] || "") + "#cotizar";

      box.hidden = false;
      doc.body.classList.add("has-quiz-result");
      var title = $("[data-quiz-title]", box);
      title.focus({ preventScroll: true });
      box.scrollIntoView({ block: "start", behavior: reduceMotion ? "auto" : "smooth" });
      track("diagnostico_resultado", { municipio: answers.municipio, objetivo: answers.objetivo, resultado: r.title });
    });

    on($("[data-quiz-wa]", box), "click", function () {
      track("whatsapp_click", { origen: "diagnostico" });
    });
  }

  /* ---------- Proyectos publicados desde el panel ---------- */
  function initProjects() {
    var grid = $("[data-projects]");
    if (!grid) return;

    var items = Array.isArray(content.projects) ? content.projects.slice() : [];
    var empty = $("[data-projects-empty]");
    var note = $("[data-projects-note]");

    if (!items.length) {
      if (empty) empty.hidden = false;
      return;
    }

    if (empty) empty.hidden = true;
    if (note) note.hidden = false;

    /* Las fichas ya vienen renderizadas en el HTML (SEO). Solo se
       reconstruyen si la pagina no las incluye. */
    if (grid.children.length) return;

    grid.innerHTML = items
      .map(function (p, i) {
        var img = p.image || "assets/img/plate-arquitectura.svg";
        var title = p.title || "Proyecto";
        var sub = [p.type, p.location, p.year].filter(Boolean).join(" · ");
        var alt = String(p.alt || title).replace(/"/g, "&quot;");
        var desc = p.description
          ? '<p class="work-card__desc">' +
            String(p.description).replace(/</g, "&lt;") +
            "</p>"
          : "";
        return (
          '<article class="work-card reveal" style="--reveal-delay:' +
          Math.min(i, 5) * 60 +
          'ms">' +
          '<img class="work-card__img" src="' +
          img +
          '" alt="' +
          alt +
          '" loading="lazy" width="640" height="480">' +
          '<div class="work-card__meta"><h3 class="work-card__title">' +
          title +
          '</h3><p class="work-card__sub">' +
          sub +
          "</p>" +
          desc +
          "</div></article>"
        );
      })
      .join("");
  }

  /* ---------- Arranque ---------- */
  function init() {
    initHeader();
    initHeroVideo();
    initNav();
    initSubmenus();
    initReveal();
    initFaq();
    initBackTop();
    initWhatsApp();
    initYear();
    initForms();
    initQuiz();
    initProjects();
  }

  if (doc.readyState === "loading") {
    doc.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }

})();
