# -*- coding: utf-8 -*-
"""
Genera las paginas HTML estaticas de arqtwan.com a partir de data/content.js.

Uso (desde la raiz del proyecto):
    python tools/build_pages.py

Genera:
    index.html
    servicios/<slug>.html   (una por servicio)
    proyectos.html
    contacto.html
    privacidad.html
    404.html

Cualquier cambio manual en esos HTML se pierde al volver a ejecutar el
script: edita data/content.js o este generador.
"""

import argparse
import hashlib
import html
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA_FILE = ROOT / "data" / "content.js"
GUIDES_FILE = ROOT / "data" / "guides.json"
OUT_DIR = None

BRAND_FALLBACK = "Arqtwan"


def seo_override(data, key, slug=None):
    """Devuelve (titulo, descripcion) definidos en data['seo'], o (None, None)."""
    seo = data.get("seo") or {}
    node = seo.get(key) or {}
    if slug is not None:
        node = (node or {}).get(slug) or {}
    if not isinstance(node, dict):
        return None, None
    return (node.get("title") or None), (node.get("description") or None)


def seo_for(data, key, title, description, slug=None):
    """Aplica los textos SEO editables sobre los valores por defecto."""
    custom_title, custom_description = seo_override(data, key, slug)
    return (custom_title or title), (custom_description or description)


def load_content():
    raw = DATA_FILE.read_text(encoding="utf-8")
    raw = re.sub(r"^[\s\S]*?window\.ARQTWAN\s*=\s*", "", raw)
    raw = re.sub(r";\s*$", "", raw.strip())
    return json.loads(raw)


def load_guides():
    """Guias informativas. Viven aparte de content.js para no cargarlas en el navegador."""
    if not GUIDES_FILE.exists():
        return []
    return json.loads(GUIDES_FILE.read_text(encoding="utf-8"))


def esc(value):
    return html.escape(str(value), quote=True)


def abs_url(site, path=""):
    base = (site.get("url") or "https://arqtwan.com").rstrip("/")
    if path and re.match(r"^https?://", path):
        return path
    return base + "/" + path.lstrip("/") if path else base + "/"


def wa_link(site, message=""):
    phone = re.sub(r"[^\d]", "", site.get("whatsapp", ""))
    from urllib.parse import quote

    return "https://wa.me/%s?text=%s" % (phone, quote(message))


# ---------------------------------------------------------------
# Mensajes iniciales de WhatsApp
# ---------------------------------------------------------------
# El mensaje se abre ya escrito en el chat: el cliente solo confirma o
# completa los datos, y la asesora comercial recibe el caso calificado.
# El destino es siempre site["whatsapp"] (un unico numero en el sitio).
# Se pueden sobrescribir desde data/content.js con site["waMessage"]
# (mensaje general) o services[].waMessage (mensaje por servicio).

WA_GENERAL = (
    "Hola Arqtwan, quiero cotizar un proyecto.\n"
    "- Necesito: licencia de construcción / ampliación / segundo piso / "
    "legalización / diseño / obra / remodelación\n"
    "- Ubicación del predio (barrio o municipio): \n"
    "- Área aproximada: ___ m²"
)

WA_LICENCIAS = (
    "Hola Arqtwan, necesito una licencia de construcción.\n"
    "Mi caso es (escribo el número):\n"
    "1) Obra nueva\n"
    "2) Ampliación\n"
    "3) Segundo piso\n"
    "4) Legalización\n"
    "- Ubicación del predio (barrio o municipio): \n"
    "- Área aproximada: ___ m²\n"
    "- ¿Ya tienes planos o una licencia anterior?: "
)

WA_SERVICIOS = {
    "redes": (
        "Hola Arqtwan, necesito ayuda con tuberías o redes de agua y desagüe.\n"
        "- Ubicación: \n"
        "- Tipo de inmueble (casa, conjunto, colegio, obra nueva): \n"
        "- Qué está pasando o qué necesito: \n"
        "- Puedo enviar fotos: sí / no"
    ),
    "arquitectura": (
        "Hola Arqtwan, necesito diseño arquitectónico.\n"
        "- Ubicación y área del predio: \n"
        "- Uso (vivienda, comercio u otro): \n"
        "- Etapa actual (idea, lote, planos, licencia): "
    ),
    "construccion": (
        "Hola Arqtwan, quiero construir.\n"
        "- Ubicación: \n"
        "- Área a construir: ___ m²\n"
        "- ¿Ya tienes licencia y planos aprobados?: \n"
        "- Etapa actual de la obra: "
    ),
    "remodelacion": (
        "Hola Arqtwan, quiero remodelar.\n"
        "- Ubicación: \n"
        "- Qué quieres cambiar: \n"
        "- ¿La intervención toca estructura, fachada o redes?: \n"
        "- ¿El inmueble es propio o en arriendo?: "
    ),
    "ampliacion": (
        "Hola Arqtwan, quiero ampliar o hacer un segundo piso.\n"
        "- Ubicación del predio: \n"
        "- Área a ampliar: ___ m²\n"
        "- ¿Ya tienes planos o estudio estructural?: \n"
        "- ¿La licencia anterior permite el segundo piso?: "
    ),
    "comercial": (
        "Hola Arqtwan, necesito adecuar un local u oficina.\n"
        "- Ubicación: \n"
        "- Área: ___ m²\n"
        "- Uso que tendrá el local: \n"
        "- Fecha en la que quieres abrir: "
    ),
    "administracion": (
        "Hola Arqtwan, necesito administración de obra.\n"
        "- Ubicación: \n"
        "- Etapa actual de la obra: \n"
        "- Área y presupuesto aproximado: "
    ),
}


def wa_text(site, slug=None, service=None):
    """Mensaje inicial segun la pagina que ve el cliente."""
    if service and service.get("waMessage"):
        return service["waMessage"]
    if not slug and site.get("waMessage"):
        return site["waMessage"]
    if slug == "licencias":
        return WA_LICENCIAS
    return WA_SERVICIOS.get(slug or "", WA_GENERAL)


def wa_attr(text):
    """Texto para el atributo data-wa: escapado y en una sola linea."""
    return esc(text).replace("\n", "&#10;")


def wa_anchor(site, message, classes, origin, label):
    """Enlace de WhatsApp con href real, util incluso sin JavaScript."""
    return (
        '<a class="{classes}" href="{href}" data-wa="{msg}" '
        'data-wa-origen="{origin}" target="_blank" rel="noopener">{label}</a>'
    ).format(
        classes=classes,
        href=esc(wa_link(site, message)),
        msg=wa_attr(message),
        origin=esc(origin),
        label=label,
    )


def jsonld_block(data):
    return (
        '<script type="application/ld+json">\n'
        + json.dumps(data, ensure_ascii=False, indent=2)
        + "\n</script>"
    )


def head(ctx):
    """ctx: dict con title, description, path, rel, jsonld, og_type, image"""
    site = ctx["site"]
    rel = ctx["rel"]
    url = abs_url(site, ctx["path"])
    image = abs_url(site, ctx.get("image") or site.get("ogImage", "assets/img/og-arqtwan.jpg"))
    title = ctx["title"]
    desc = ctx["description"]
    image_width = ctx.get("image_width", 1200)
    image_height = ctx.get("image_height", 630)
    preload = ctx.get("preload_image")
    preload_html = (
        '<link rel="preload" as="image" href="{rel}{small}" media="(max-width: 760px)" fetchpriority="high">\n'
        '<link rel="preload" as="image" href="{rel}{src}" media="(min-width: 760.02px)" fetchpriority="high">'.format(
            rel=rel, src=esc(preload), small=esc(ctx.get("preload_mobile") or preload)
        )
        if preload
        else ""
    )

    return """<!DOCTYPE html>
<html lang="es-CO" class="no-js">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{desc}">
<link rel="canonical" href="{url}">
{preload}
<meta name="google-site-verification" content="o0HdO8HkEtZiGqGIS2KYd91j7IE8fGOWgMSSIqJjJbg">
<meta name="robots" content="{robots}">
<meta name="theme-color" content="#071C27">
<meta name="author" content="Arqtwan">
<meta property="og:type" content="{og_type}">
<meta property="og:site_name" content="Arqtwan">
<meta property="og:locale" content="es_CO">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{desc}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{image}">
<meta property="og:image:type" content="image/jpeg">
<meta property="og:image:width" content="{image_width}">
<meta property="og:image:height" content="{image_height}">
<meta property="og:image:alt" content="Arqtwan · arquitectura, ingeniería y construcción">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{title}">
<meta name="twitter:description" content="{desc}">
<meta name="twitter:image" content="{image}">
<link rel="icon" href="{rel}favicon.ico" sizes="any">
<link rel="icon" type="image/png" sizes="32x32" href="{rel}assets/icons/favicon-32.png">
<link rel="apple-touch-icon" href="{rel}assets/icons/apple-touch-icon.png">
<link rel="manifest" href="{rel}site.webmanifest">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Montserrat:wght@500;600;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="{rel}styles.css">
{jsonld}
</head>
""".format(
        title=esc(title),
        desc=esc(desc),
        url=esc(url),
        image=esc(image),
        image_width=image_width,
        image_height=image_height,
        preload=preload_html,
        og_type=ctx.get("og_type", "website"),
        robots=ctx.get("robots", "index, follow, max-image-preview:large"),
        rel=rel,
        jsonld=jsonld_block(ctx["jsonld"]) if ctx.get("jsonld") else "",
    )

def brand_mark(rel, size=38):
    return (
        '<img class="brand-mark" src="{rel}assets/icons/brand-mark-96.png" alt="" '
        'width="{s}" height="{s}" decoding="async">'
    ).format(rel=rel, s=size)


def project_link(ctx, markup):
    """Enlaces a Proyectos: solo aparecen cuando hay obras publicadas."""
    return markup.format(rel=ctx["rel"]) if ctx.get("projects") else ""


def header(ctx):
    rel = ctx["rel"]
    services = ctx["services"]
    current = ctx.get("current", "")

    def curr(key):
        return ' aria-current="page"' if current == key else ""

    submenu = "\n".join(
        '          <li><a href="{rel}servicios/{slug}.html">{name}<small>{short}</small></a></li>'.format(
            rel=rel,
            slug=s["slug"],
            name=esc(s["name"]),
            short=esc(shorten(s.get("short", ""), 62)),
        )
        for s in services
    )

    local_links = "\n".join(
        '          <li><a href="{rel}zonas/{slug}.html">{name}<small>{short}</small></a></li>'.format(
            rel=rel, slug=z["slug"], name=esc(z["name"]), short=esc(z.get("place", ""))
        )
        for z in ctx.get("zones") or []
    )
    local_links += "".join(
        '\n          <li><a href="{rel}guias/{slug}.html">{name}<small>Guía</small></a></li>'.format(
            rel=rel, slug=g["slug"], name=esc(g["name"])
        )
        for g in ctx.get("guides") or []
    )

    return """<header class="site-header" data-header>
  <div class="header-inner">
    <a class="brand" href="{rel}index.html" aria-label="Arqtwan · inicio">
      {mark}
      <span class="brand-text"><strong>Arqtwan</strong><span>Arquitectura · Ingeniería</span></span>
    </a>
    <button class="nav-toggle" type="button" data-nav-toggle aria-expanded="false" aria-controls="site-nav" aria-label="Abrir menú de navegación"><span></span></button>
    <nav class="nav" id="site-nav" data-nav aria-label="Navegación principal">
      <ul class="nav-list">
        <li><a class="nav-link" href="{rel}index.html"{c_home}>Inicio</a></li>
        <li class="nav-item--menu" data-submenu>
          <button class="nav-link nav-toggle-menu" type="button" aria-expanded="false" aria-controls="menu-servicios">Servicios</button>
          <ul class="nav-submenu" id="menu-servicios">
{submenu}
          </ul>
        </li>
        <li class="nav-item--menu" data-submenu>
          <button class="nav-link nav-toggle-menu" type="button" aria-expanded="false" aria-controls="menu-zonas">Visitas y guías</button>
          <ul class="nav-submenu" id="menu-zonas">
          <li><a href="{rel}visita.html">Visita en sitio<small>Revisamos tu predio contigo</small></a></li>
          <li><a href="{rel}diagnostico.html">Diagnóstico rápido<small>5 preguntas, sin registro</small></a></li>
{local_links}
          </ul>
        </li>
        <li><a class="nav-link" href="{rel}empresas.html"{c_emp}>Empresas</a></li>
{nav_proy}        <li><a class="nav-link" href="{rel}contacto.html"{c_cont}>Contacto</a></li>
      </ul>
    </nav>
    <div class="header-actions">
      <a class="btn btn--primary btn--sm header-cta" href="{rel}contacto.html">Cotizar proyecto</a>
    </div>
  </div>
</header>
""".format(
        rel=rel,
        mark=brand_mark(rel),
        submenu=submenu,
        local_links=local_links,
        c_home=curr("home"),
        c_emp=curr("empresas"),
        nav_proy=project_link(
            ctx,
            '        <li><a class="nav-link" href="{rel}proyectos.html"'
            + curr("proyectos")
            + ">Proyectos</a></li>\n",
        ),
        c_cont=curr("contacto"),
    )



def footer(ctx):
    site = ctx["site"]
    rel = ctx["rel"]
    phone = site.get("whatsappDisplay", "")
    wa_msg = ctx.get("wa_message") or wa_text(site)
    href = wa_link(site, wa_msg)

    service_links = "\n".join(
        '          <li><a href="{rel}servicios/{slug}.html">{name}</a></li>'.format(
            rel=rel, slug=s["slug"], name=esc(s["name"])
        )
        for s in ctx["services"]
    )
    zone_links = "\n".join(
        '          <li><a href="{rel}zonas/{slug}.html">{name}</a></li>'.format(
            rel=rel, slug=z["slug"], name=esc(z["name"])
        )
        for z in ctx.get("zones") or []
    )

    return """<footer class="site-footer">
  <div class="container">
    <div class="footer-top">
      <div class="footer-brand">
        <a class="brand" href="{rel}index.html" aria-label="Arqtwan · inicio">
          {mark}
          <span class="brand-text"><strong>Arqtwan</strong><span>Arquitectura · Ingeniería</span></span>
        </a>
        <p>Diseño arquitectónico, ingeniería y construcción con criterio técnico. Acompañamos proyectos de vivienda, comercio y obra en Colombia.</p>
      </div>
      <div>
        <h2 class="footer-title">Servicios</h2>
        <ul class="footer-links">
{services}
        </ul>
      </div>
      <div>
        <h2 class="footer-title">Sitio</h2>
        <ul class="footer-links">
          <li><a href="{rel}index.html">Inicio</a></li>
          <li><a href="{rel}visita.html">Visita en sitio</a></li>
          <li><a href="{rel}diagnostico.html">Diagnóstico rápido</a></li>
          <li><a href="{rel}empresas.html">Empresas y aliados</a></li>
{foot_proy}          <li><a href="{rel}contacto.html">Contacto</a></li>
{zonas}
          <li><a href="{rel}privacidad.html">Política de privacidad</a></li>
        </ul>
      </div>
      <div>
        <h2 class="footer-title">Contacto</h2>
        <ul class="footer-contact">
          <li><strong>WhatsApp</strong><a href="{wa}" data-wa="{wa_msg}" data-wa-origen="footer" target="_blank" rel="noopener">{phone}</a></li>
          {address}
          <li><strong>Horario</strong>{hours}</li>
          <li><strong>Cobertura</strong>{area}</li>
        </ul>
      </div>
    </div>
    <div class="footer-bottom">
      <p>© <span data-year>2026</span> Arqtwan. Todos los derechos reservados.</p>
      <div class="footer-legal">
        <a href="{rel}privacidad.html">Privacidad</a>
        <span>Proyectos en Colombia</span>
      </div>
    </div>
  </div>
</footer>
""".format(
        foot_proy=project_link(
            ctx, '          <li><a href="{rel}proyectos.html">Proyectos</a></li>\n'
        ),
        rel=rel,
        mark=brand_mark(rel, 40),
        services=service_links,
        zonas=zone_links,
        wa=esc(href),
        wa_msg=wa_attr(wa_msg),
        phone=esc(phone),
        address=address_item(site, "Oficina"),
        hours=esc(site.get("hours", "")),
        area=esc(site.get("serviceArea", "")),
    )


def floats(ctx):
    wa_msg = ctx.get("wa_message") or wa_text(ctx["site"])
    wa_href = wa_link(ctx["site"], wa_msg)
    return """
<a class="wa-float" data-wa="{wa_msg}" data-wa-origen="flotante" href="{wa}" target="_blank" rel="noopener" aria-label="Escribir a Arqtwan por WhatsApp">
  <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path fill="currentColor" d="M12.04 2C6.58 2 2.13 6.45 2.13 11.91c0 1.75.46 3.45 1.32 4.95L2 22l5.25-1.38c1.45.79 3.08 1.21 4.79 1.21 5.46 0 9.91-4.45 9.91-9.91C21.95 6.45 17.5 2 12.04 2zm0 18.15c-1.48 0-2.93-.4-4.2-1.15l-.3-.18-3.12.82.83-3.04-.2-.31a8.26 8.26 0 0 1-1.26-4.38c0-4.54 3.7-8.24 8.25-8.24 4.54 0 8.24 3.7 8.24 8.24 0 4.55-3.7 8.24-8.24 8.24zm4.52-6.16c-.25-.12-1.47-.72-1.7-.8-.23-.09-.4-.13-.56.12-.17.25-.64.8-.79.97-.15.17-.29.19-.54.06-.25-.12-1.05-.39-2-1.23-.74-.66-1.24-1.47-1.38-1.72-.15-.25-.02-.39.11-.51.11-.11.25-.29.37-.44.12-.15.17-.25.25-.42.08-.17.04-.31-.02-.44-.06-.12-.56-1.35-.77-1.85-.2-.48-.41-.42-.56-.43h-.48c-.17 0-.44.06-.67.31-.23.25-.87.85-.87 2.07 0 1.22.89 2.4 1.01 2.57.12.17 1.75 2.67 4.23 3.74.59.26 1.05.41 1.41.52.59.19 1.13.16 1.56.1.48-.07 1.47-.6 1.68-1.18.21-.58.21-1.07.15-1.18-.06-.11-.23-.17-.48-.29z"/></svg>
  <span>WhatsApp</span>
</a>
<button class="back-to-top" data-back-top type="button" aria-label="Volver al inicio de la página"></button>
""".format(wa=esc(wa_href), wa_msg=wa_attr(wa_msg))


def page(ctx, body, page_class=""):
    rel = ctx["rel"]
    return (
        head(ctx)
        + '<body class="has-float{pc}">\n'.format(
            pc=(" " + page_class) if page_class else ""
        )
        + '<a class="skip-link" href="#main">Saltar al contenido</a>\n'
        + header(ctx)
        + '<main id="main">\n'
        + body
        + "\n</main>\n"
        + footer(ctx)
        + floats(ctx)
        + '\n<script src="{rel}data/content.js" defer></script>\n'.format(rel=rel)
        + '<script src="{rel}script.js" defer></script>\n'.format(rel=rel)
        + "</body>\n</html>\n"
    )


def shorten(text, limit=90):
    text = re.sub(r"\s+", " ", str(text)).strip()
    if len(text) <= limit:
        return text
    cut = text[: limit - 1]
    if " " in cut.strip():
        cut = cut[: cut.rstrip().rfind(" ")]
    return cut.rstrip(" ,;:.-") + "…"


def service_cards(rel, services, limit=None, wide_first=False):
    cards = []
    for i, s in enumerate(services if limit is None else services[:limit], start=1):
        cls = "service-card reveal" + (" service-card--wide" if wide_first and i == 1 else "")
        url = "{rel}servicios/{slug}.html".format(rel=rel, slug=s["slug"])
        cards.append(
            """      <article class="{cls}" style="--reveal-delay:{delay}ms">
        <a class="service-card__media" href="{url}" tabindex="-1" aria-hidden="true">
          <span class="service-card__index">{idx:02d}</span>
          <img src="{rel}{plate}" alt="" loading="lazy" width="800" height="500" decoding="async">
        </a>
        <div class="service-card__body">
          <h3><a href="{url}">{name}</a></h3>
          <p class="service-card__text">{short}</p>
          <a class="link-arrow service-card__link" href="{url}">Ver servicio</a>
        </div>
      </article>""".format(
                cls=cls,
                delay=min(i - 1, 5) * 60,
                url=url,
                idx=i,
                rel=rel,
                plate=esc(s.get("plate", "")),
                name=esc(s["name"]),
                short=esc(s.get("short", "")),
            )
        )
    return "\n".join(cards)


def hero_home(ctx):
    site = ctx["site"]
    rel = ctx["rel"]
    years = esc(site.get("experienceYears", "10"))
    hero = site.get("hero") or {}
    kicker = esc(hero.get("kicker") or "Arquitectura · Ingeniería · Construcción")
    title = esc(hero.get("title") or "Proyectos que se construyen con criterio técnico")
    em = esc(hero.get("titleEm") or "criterio técnico")
    if em and em in title:
        title = title.replace(em, "<em>" + em + "</em>", 1)
    lede = esc(
        hero.get("lede")
        or "Diseñamos, tramitamos y construimos con un solo equipo. Revisamos la norma "
        "antes de dibujar, calculamos antes de comprar material y documentamos cada "
        "decisión para que tu obra avance sin sorpresas evitables."
    )
    return """<section class="hero" aria-labelledby="hero-title">
  <div class="hero__media">
    <picture>
      <source media="(max-width: 760px)" srcset="{rel}assets/img/hero-mobile.jpg" width="576" height="960">
      <img src="{rel}assets/img/hero-poster.jpg" width="1600" height="900" alt="" fetchpriority="high">
    </picture>
    <video class="hero__video" muted loop playsinline preload="none" aria-hidden="true" tabindex="-1" data-hero-video data-src="{rel}assets/video/hero.mp4" data-src-mobile="{rel}assets/video/hero-mobile.mp4"></video>
  </div>
  <div class="hero__scrim"></div>
  <div class="hero__grain"></div>
  <div class="hero__inner">
    <p class="hero__kicker"><span></span>{kicker}</p>
    <h1 class="hero__title" id="hero-title">{title}</h1>
    <p class="hero__lede">{lede}</p>
    <div class="hero__actions">
      <a class="btn btn--primary" href="{rel}visita.html">Pedir una visita</a>
      {wa_hero}
    </div>
    <div class="hero__meta">
      <span>{years} años de experiencia</span>
      <span>{area}</span>
      <span>{hours}</span>
    </div>
  </div>
</section>""".format(
        rel=rel,
        kicker=kicker,
        title=title,
        lede=lede,
        wa_hero=wa_anchor(site, wa_text(site), "btn btn--ghost", "hero", "Escribir por WhatsApp"),
        years=years,
        area=esc(site.get("serviceArea", "Atención en Colombia")),
        hours=esc(site.get("hours", "")),
    )


def services_section(ctx, title=None, lede=None):
    rel = ctx["rel"]
    title = title or "Servicios para cada etapa del proyecto"
    lede = lede or (
        "Desde la consulta de viabilidad hasta la entrega de obra. Puedes contratar un "
        "servicio puntual o el acompañamiento completo."
    )
    return """<section class="section" id="servicios" aria-labelledby="servicios-title">
  <div class="container">
    <div class="section-head">
      <p class="eyebrow">Servicios</p>
      <h2 id="servicios-title">{title}</h2>
      <p class="section-lede">{lede}</p>
    </div>
    <div class="service-grid">
{cards}
    </div>
{proy}  </div>
</section>""".format(
        title=esc(title), lede=esc(lede), cards=service_cards(rel, ctx["services"]), rel=rel,
        proy=project_link(
            ctx,
            '    <p class="mt-2"><a class="link-arrow" href="{rel}proyectos.html">Ver proyectos</a></p>\n',
        ),
    )


HOME_MAIN_SERVICES = ("licencias", "ampliacion", "redes")


def home_services_section(ctx):
    """Portada: tres servicios de vivienda en grande y el resto como lista."""
    rel = ctx["rel"]
    by_slug = {s["slug"]: s for s in ctx["services"]}
    main = [by_slug[slug] for slug in HOME_MAIN_SERVICES if slug in by_slug]
    others = [s for s in ctx["services"] if s["slug"] not in HOME_MAIN_SERVICES]
    rows = "\n".join(
        '      <a class="service-index__row" href="{rel}servicios/{slug}.html">'
        "<span>{idx:02d}</span><div><strong>{name}</strong>"
        "<small>{short}</small></div></a>".format(
            rel=rel, slug=s["slug"], idx=i, name=esc(s["name"]), short=esc(s.get("short", ""))
        )
        for i, s in enumerate(others, start=len(main) + 1)
    )
    return """<section class="section section--paper" id="servicios" aria-labelledby="servicios-title">
  <div class="container">
    <div class="section-head">
      <p class="eyebrow">Servicios</p>
      <h2 id="servicios-title">Servicios para tu casa</h2>
      <p class="section-lede">Puedes contratar solo una parte o dejarnos todo el proceso. Trabajamos con profesionales habilitados y contratistas aliados.</p>
    </div>
    <div class="service-grid">
{cards}
    </div>
    <h3 class="mt-2">También hacemos</h3>
    <div class="service-index mt-2">
{rows}
    </div>
{proy}  </div>
</section>""".format(
        cards=service_cards(rel, main),
        rows=rows,
        proy=project_link(
            ctx,
            '    <p class="mt-2"><a class="link-arrow" href="{rel}proyectos.html">Ver proyectos</a></p>\n',
        ),
    )


def process_section(ctx, steps=None, title="Cómo trabajamos"):
    steps = steps or [
        {
            "title": "Diagnóstico",
            "text": "Revisamos el predio, la norma aplicable y tu objetivo real de inversión.",
        },
        {
            "title": "Propuesta",
            "text": "Definimos alcance, entregables, tiempos y costo antes de empezar.",
        },
        {
            "title": "Desarrollo",
            "text": "Producimos planos, memorias, presupuesto y el expediente que haga falta.",
        },
        {
            "title": "Obra y cierre",
            "text": "Acompañamos la ejecución, resolvemos imprevistos y documentamos la entrega.",
        },
    ]
    cells = "\n".join(
        '      <div class="process__step reveal"><h3>{t}</h3><p>{x}</p></div>'.format(
            t=esc(s["title"]), x=esc(s["text"])
        )
        for s in steps
    )
    return """<section class="section section--ink" aria-labelledby="proceso-title">
  <div class="container">
    <div class="section-head">
      <p class="eyebrow">Proceso</p>
      <h2 id="proceso-title">{title}</h2>
      <p class="section-lede">Un método de trabajo simple, con hitos verificables y sin promesas que no podamos sostener.</p>
    </div>
    <div class="process">
{cells}
    </div>
  </div>
</section>""".format(title=esc(title), cells=cells)


def faq_section(ctx, items, title="Preguntas frecuentes", lede=None, section_class="section"):
    lede = lede or "Respuestas directas a lo que más nos preguntan antes de contratar."
    rows = "\n".join(
        """      <details class="faq__item">
        <summary>{q}</summary>
        <div class="faq__answer"><p>{a}</p></div>
      </details>""".format(q=esc(item["q"]), a=esc(item["a"]))
        for item in items
    )
    return """<section class="{sc}" aria-labelledby="faq-title">
  <div class="container container--narrow">
    <div class="section-head">
      <p class="eyebrow">Dudas frecuentes</p>
      <h2 id="faq-title">{title}</h2>
      <p class="section-lede">{lede}</p>
    </div>
    <div class="faq" data-faq>
{rows}
    </div>
    <p class="mt-2"><a class="link-arrow" href="{rel}contacto.html">Hacer otra pregunta</a></p>
  </div>
</section>""".format(
        sc=section_class, title=esc(title), lede=esc(lede), rows=rows, rel=ctx["rel"]
    )


def quote_url(ctx, city="", service=""):
    """Enlace al formulario con ciudad y servicio ya elegidos."""
    from urllib.parse import urlencode

    query = urlencode({k: v for k, v in (("ciudad", city), ("servicio", service)) if v})
    return ctx["rel"] + "contacto.html" + ("?" + query if query else "") + "#formulario"


def cta_band(ctx, title="¿Tienes un predio, un plano o una idea?", text=None, slug=None,
             form_href=None):
    rel = ctx["rel"]
    site = ctx["site"]
    text = text or (
        "Cuéntanos en qué etapa estás y te decimos qué conviene revisar primero, "
        "sin compromiso y sin tecnicismos innecesarios."
    )
    wa_label = "Cotizar por WhatsApp" if slug == "licencias" else "WhatsApp"
    wa_btn = wa_anchor(
        site,
        ctx.get("wa_message") or wa_text(site, slug),
        "btn btn--light",
        "cta",
        wa_label,
    )
    return """<section class="cta-band" aria-labelledby="cta-title">
  <div class="container">
    <div class="cta-band__inner">
      <div class="reveal">
        <h2 id="cta-title">{title}</h2>
        <p>{text}</p>
      </div>
      <div class="cta-band__actions reveal">
        <a class="btn btn--primary" href="{form_href}">Cotizar proyecto</a>
        {wa_btn}
      </div>
    </div>
  </div>
</section>""".format(
        title=esc(title),
        text=esc(text),
        form_href=esc(form_href or rel + "contacto.html"),
        wa_btn=wa_btn,
    )


def quote_form(ctx, dark=False):
    rel = ctx["rel"]
    options = "\n".join(
        '            <option value="{n}">{n}</option>'.format(n=esc(s["name"]))
        for s in ctx["services"]
    )
    card_cls = "form-card form-card--dark" if dark else "form-card"
    return """<form class="{card}" data-quote-form>
  <div class="form">
    <div class="form__row">
      <div class="field">
        <label for="qf-nombre">Nombre <span class="req">*</span></label>
        <input class="input" id="qf-nombre" name="nombre" type="text" autocomplete="name" required>
      </div>
      <div class="field">
        <label for="qf-telefono">Teléfono / WhatsApp <span class="req">*</span></label>
        <input class="input" id="qf-telefono" name="telefono" type="tel" inputmode="tel" autocomplete="tel" required>
      </div>
    </div>
    <div class="form__row">
      <div class="field">
        <label for="qf-ciudad">Ciudad o municipio</label>
        <input class="input" id="qf-ciudad" name="ciudad" type="text" autocomplete="address-level2">
      </div>
      <div class="field">
        <label for="qf-servicio">Servicio de interés</label>
        <select class="select" id="qf-servicio" name="servicio">
          <option value="">Aún no lo sé</option>
{options}
        </select>
      </div>
    </div>
    <div class="field">
      <label for="qf-mensaje">Cuéntanos del proyecto</label>
      <textarea class="textarea" id="qf-mensaje" name="mensaje" placeholder="Tipo de trámite (licencia nueva, ampliación, segundo piso, legalización, diseño u obra), área aproximada, etapa actual y ubicación…"></textarea>
    </div>
    <div class="field">
      <label for="qf-acepto" style="text-transform:none;letter-spacing:0;font-family:var(--font-body);font-size:0.82rem;font-weight:400;color:var(--text-soft)">
        <input type="checkbox" id="qf-acepto" name="acepto" required>
        Acepto que mis datos se usen únicamente para responder esta solicitud. <a href="{rel}privacidad.html">Política de privacidad</a>.
      </label>
    </div>
    <button class="btn btn--primary btn--block" type="submit">Enviar por WhatsApp</button>
    <p class="form__status" data-form-status role="status" aria-live="polite"></p>
    <a class="link-arrow" data-form-fallback href="#" hidden>Abrir WhatsApp manualmente</a>
    <p class="form__note">Al enviar se abre WhatsApp con tu solicitud escrita. No guardamos tus datos en este sitio ni usamos el formulario para enviar correos automáticos.</p>
  </div>
</form>""".format(
        card=card_cls, options=options, rel=rel
    )


HOME_FAQ = [
    {
        "q": "¿Trabajan en cualquier ciudad de Colombia?",
        "a": "Atendemos proyectos en distintas regiones del país y coordinamos visitas según la ubicación. Cuéntanos dónde está el predio y confirmamos la viabilidad de acompañarte antes de cualquier compromiso.",
    },
    {
        "q": "¿Puedo contratar solo el diseño y construir por mi cuenta?",
        "a": "Sí. Puedes contratar el alcance que necesites: diseño, trámite, presupuesto o acompañamiento de obra. Si decides construir con otro equipo, entregamos la documentación ordenada para que la obra pueda ejecutarse sin interpretaciones.",
    },
    {
        "q": "¿Cuánto cuesta un proyecto?",
        "a": "Depende del alcance, el área, la complejidad estructural y el estado del expediente. Después de revisar tu caso entregamos una propuesta con entregables y valores definidos, sin costos escondidos.",
    },
    {
        "q": "¿Garantizan la aprobación de una licencia?",
        "a": "No. La decisión es de la autoridad competente y depende de la norma, del predio y del expediente. Nuestro trabajo es reducir el riesgo técnico y documental, responder requerimientos y acompañarte hasta la decisión.",
    },
    {
        "q": "¿Cómo se manejan los pagos y los tiempos?",
        "a": "Trabajamos con pagos por etapas asociados a entregables verificables. Los tiempos se definen en la propuesta según el alcance y los plazos de las autoridades cuando hay trámite de por medio.",
    },
]


def short_form(ctx, city, service=""):
    """Formulario corto para paginas locales: la ciudad ya se conoce."""
    options = "\n".join(
        '          <option value="{n}"{sel}>{n}</option>'.format(
            n=esc(s["name"]), sel=" selected" if s["slug"] == service else ""
        )
        for s in ctx["services"]
    )
    return """<form class="form-card" data-quote-form>
  <div class="form">
    <input type="hidden" name="ciudad" value="{city}">
    <div class="form__row">
      <div class="field">
        <label for="qf-nombre">Nombre <span class="req">*</span></label>
        <input class="input" id="qf-nombre" name="nombre" type="text" autocomplete="name" required>
      </div>
      <div class="field">
        <label for="qf-telefono">WhatsApp <span class="req">*</span></label>
        <input class="input" id="qf-telefono" name="telefono" type="tel" inputmode="tel" autocomplete="tel" required>
      </div>
    </div>
    <div class="field">
      <label for="qf-servicio">¿Qué necesitas?</label>
      <select class="select" id="qf-servicio" name="servicio">
          <option value="">Aún no lo sé</option>
{options}
      </select>
    </div>
    <div class="field">
      <label for="qf-mensaje">Barrio y qué quieres hacer</label>
      <textarea class="textarea" id="qf-mensaje" name="mensaje" placeholder="Ejemplo: casa de un piso, quiero construir el segundo, unos 60 m²"></textarea>
    </div>
    <div class="field field--consent">
      <label for="qf-acepto">
        <input type="checkbox" id="qf-acepto" name="acepto" required>
        Acepto que mis datos se usen únicamente para responder esta solicitud. <a href="{rel}privacidad.html">Política de privacidad</a>.
      </label>
    </div>
    <button class="btn btn--primary btn--block" type="submit">Enviar por WhatsApp</button>
    <p class="form__status" data-form-status role="status" aria-live="polite"></p>
    <a class="link-arrow" data-form-fallback href="#" hidden>Abrir WhatsApp manualmente</a>
    <p class="form__note">Se abre WhatsApp con tu solicitud escrita y tú decides enviarla. Este sitio no guarda tus datos.</p>
  </div>
</form>""".format(city=esc(city), options=options, rel=ctx["rel"])


def local_form_section(ctx, city, service=""):
    return """<section class="section section--paper" aria-labelledby="cotiza-title">
  <div class="container">
    <div class="split">
      <div class="reveal">
        <p class="eyebrow">Cotización en {city}</p>
        <h2 id="cotiza-title">Cuéntanos de tu predio en {city}</h2>
        <p class="section-lede">Con el barrio y lo que quieres hacer ya podemos decirte qué revisar primero.</p>
        <ul class="checklist mt-2">
          <li>Respuesta por WhatsApp en horario hábil, normalmente el mismo día.</li>
          <li>Si tu caso todavía no es viable, te lo decimos antes de cobrarte un diseño.</li>
          <li>Propuesta con alcance, entregables y valores por escrito.</li>
        </ul>
        <p class="mt-2">¿Prefieres escribir directo? Envía fotos de la fachada y de la cubierta: ayudan mucho.</p>
        {wa}
      </div>
      <div class="reveal" id="cotizar">
        {form}
      </div>
    </div>
  </div>
</section>""".format(
        city=esc(city),
        wa=wa_anchor(
            ctx["site"],
            ctx.get("wa_message") or wa_text(ctx["site"]),
            "btn btn--wa",
            "formulario-local",
            "Escribir por WhatsApp",
        ),
        form=short_form(ctx, city, service),
    )


def zone_guides(ctx, z):
    """Guias de la zona. Kennedy usa la de Bosa: es la misma norma de Bogota."""
    own = [g for g in ctx["guides"] if g["zone"] == z["slug"]]
    if own or z["slug"] != "kennedy":
        return own
    return [
        dict(
            g,
            card="Mi casa en Kennedy no tiene licencia",
            cardText="La norma es la misma de Bosa: mira la fecha que decide tu caso.",
        )
        for g in ctx["guides"]
        if g["slug"] == "casa-sin-licencia-bosa"
    ]


def guides_section(ctx, guides, eyebrow, title, lede="", paper=False):
    if not guides:
        return ""
    rows = "\n".join(
        '      <a class="service-index__row service-index__row--case" href="{rel}guias/{slug}.html">'
        "<span>{idx:02d}</span><div><strong>{card}</strong>"
        "<small>{text}</small></div></a>".format(
            rel=ctx["rel"],
            slug=g["slug"],
            idx=i,
            card=esc(g["card"]),
            text=esc(g["cardText"]),
        )
        for i, g in enumerate(guides, start=1)
    )
    return """<section class="section{cls}" aria-labelledby="guias-title">
  <div class="container">
    <div class="section-head">
      <p class="eyebrow">{eyebrow}</p>
      <h2 id="guias-title">{title}</h2>{lede}
    </div>
    <div class="service-index">
{rows}
    </div>
  </div>
</section>""".format(
        cls=" section--paper" if paper else "",
        eyebrow=esc(eyebrow),
        title=esc(title),
        lede='\n      <p class="section-lede">{0}</p>'.format(esc(lede)) if lede else "",
        rows=rows,
    )


GUIDES_DATE = "2026-12-22"

GUIDE_SOURCES = {
    "acuerdo29": (
        "Alcaldía de Soacha: Acuerdo 29 de 2026, Plan de Ordenamiento Territorial",
        "https://www.alcaldiasoacha.gov.co/Transparencia/POT%20Propuesta%20Actualizacin/POT%20Propuesta%20Actualizaci%C3%B3n/Acuerdo%2029%20de%202026%20POT-Soacha/ACUERDO%20No.%200029%20DE%202026%20POT%20SOACHA.pdf",
    ),
    "decreto1448": (
        "Ministerio de Vivienda: Decreto 1448 de 2026",
        "https://minvivienda.gov.co/sites/default/files/normativa/decreto-no.-1448-del-28-de-septiembre-de-2026.pdf",
    ),
    "decreto1077": (
        "Decreto 1077 de 2015: trámite y plazos de licencias",
        "https://www.cancilleria.gov.co/sites/default/files/Normograma/docs/decreto_1077_2015_pr032.htm",
    ),
    "minvivienda": (
        "Ministerio de Vivienda: concepto sobre reconocimiento de edificaciones",
        "https://www.minvivienda.gov.co/sites/default/files/conceptos_juridicos/2022ee0076569_td.pdf",
    ),
    "decreto1333": (
        "Decreto 1333 de 2020: reconocimiento de edificaciones",
        "https://www.funcionpublica.gov.co/eva/gestornormativo/norma.php?i=143009",
    ),
    "pot_bogota": (
        "Decreto 555 de 2021, POT de Bogotá: artículos 336 y 590",
        "https://compilacionjuridica.shd.gov.co/compilacion/docs/d_alcabog_0555_2021.htm",
    ),
    "cvp": (
        "Alcaldía de Bogotá: reconocimiento gratuito con la Caja de la Vivienda Popular",
        "https://bogota.gov.co/mi-ciudad/habitat/2026-12/familias-bogotanas-reciben-el-reconocimiento-oficial-de-sus-viviendas",
    ),
    "circular48": (
        "Secretaría Distrital de Planeación: Circular 48 de 2023",
        "https://www.sdp.gov.co/sites/default/files/circular_48_2023.pdf",
    ),
    "curaduria1": ("Curaduría Urbana 1 de Soacha", "https://curaduria1soacha.com/tramites/"),
    "curaduria2": ("Curaduría Urbana 2 de Soacha", "https://cu2soacha.com/"),
}


def guide_body(ctx, g, zone):
    rel = ctx["rel"]
    site = ctx["site"]
    name = zone["name"]
    actions = wa_anchor(
        site, g["waMessage"], "btn btn--primary", "guia-" + g["slug"], "Consultar mi caso"
    ) + (
        '\n          <a class="btn btn--ghost" href="{0}visita.html?ciudad={1}#cotizar">'
        "Pedir una visita</a>"
    ).format(rel, esc(name))
    hero = page_hero(
        ctx,
        [
            ("Inicio", rel + "index.html"),
            (name, rel + "zonas/" + zone["slug"] + ".html"),
            (g["name"], ""),
        ],
        "Guía para propietarios · " + name,
        g["h1"],
        g["lede"],
        actions=actions,
    )
    blocks = [
        zone_block_section({"slug": "guia"}, i, block)
        for i, block in enumerate(g["blocks"], start=1)
    ]
    sources = "\n".join(
        '        <li><a href="{0}" target="_blank" rel="noopener">{1}</a></li>'.format(
            esc(GUIDE_SOURCES[key][1]), esc(GUIDE_SOURCES[key][0])
        )
        for key in g["sources"]
    )
    import datetime

    note = """<section class="section" aria-labelledby="fuentes-title">
  <div class="container container--narrow">
    <div class="prose">
      <h2 id="fuentes-title">Fuentes y alcance de esta guía</h2>
      <ul class="source-list">
{sources}
      </ul>
      <p class="plate-note">Revisada el {date}. Es información general: la norma aplicable a tu predio se confirma con su ubicación exacta y la decisión corresponde a la autoridad competente.</p>
    </div>
  </div>
</section>""".format(
        sources=sources, date=fecha_larga(datetime.date.fromisoformat(GUIDES_DATE))
    )
    others = [x for x in ctx["guides"] if x["slug"] != g["slug"] and x["zone"] == g["zone"]]
    return "\n\n".join(
        [hero]
        + blocks
        + [
            visit_section(ctx, name, paper=len(blocks) % 2 == 1),
            local_form_section(ctx, name, g["service"]),
            faq_section(ctx, g["faq"]),
            guides_section(ctx, others, "Seguir leyendo", "Otras guías para " + name),
            note,
        ]
    )


def form_section(ctx):
    return """<section class="section section--paper" id="cotizar" aria-labelledby="cotiza-title">
  <div class="container">
    <div class="split">
      <div class="reveal">
        <p class="eyebrow">Cotización</p>
        <h2 id="cotiza-title">Cuéntanos qué tienes en mente</h2>
        <p class="section-lede">Con unos datos básicos podemos decirte qué revisar primero y qué tipo de acompañamiento necesita tu proyecto.</p>
        <ul class="checklist mt-2">
          <li>Respuesta por WhatsApp, sin formularios eternos.</li>
          <li>Un primer diagnóstico honesto: si no somos la mejor opción, lo decimos.</li>
          <li>Propuesta con alcance, entregables y valores por escrito.</li>
        </ul>
      </div>
      <div class="reveal">
        {form}
      </div>
    </div>
  </div>
</section>""".format(form=quote_form(ctx))


def home_body(ctx):
    parts = [
        hero_home(ctx),
        visit_section(ctx),
        home_services_section(ctx),
        guides_section(
            ctx,
            ctx["guides"],
            "Guías para propietarios",
            "¿Tu casa está en Soacha o en Bosa?",
            "Empieza por la pregunta que más se parece a tu caso. Soacha estrenó plan de ordenamiento en 2026.",
        ),
        zones_section(ctx),
        process_section(ctx),
        faq_section(ctx, HOME_FAQ),
        form_section(ctx),
    ]
    return "\n\n".join(parts)


def page_hero(ctx, crumbs, eyebrow, title, lede, media=None, actions=""):
    rel = ctx["rel"]
    crumb_html = "\n".join(
        '          <li><a href="{url}">{label}</a></li>'.format(url=c[1], label=esc(c[0]))
        for c in crumbs[:-1]
    )
    crumb_html += '\n          <li aria-current="page">{label}</li>'.format(
        label=esc(crumbs[-1][0])
    )
    media_html = (
        '        <div class="page-hero__media reveal">\n'
        '          <img src="{rel}{src}" alt="{alt}" width="1200" height="900" decoding="async">\n'
        "        </div>".format(rel=rel, src=esc(media["src"]), alt=esc(media["alt"]))
        if media
        else ""
    )
    return """<section class="page-hero" aria-labelledby="page-title">
  <div class="container">
    <nav aria-label="Ruta de navegación">
      <ol class="breadcrumbs">
{crumb_block}
      </ol>
    </nav>
    <div class="page-hero__grid">
      <div>
        <p class="eyebrow">{eyebrow}</p>
        <h1 id="page-title">{title}</h1>
        <p class="page-hero__lede">{lede}</p>
        <div class="page-hero__actions">
{actions}
        </div>
      </div>
{media}
    </div>
  </div>
</section>""".format(
        crumb_block=crumb_html,
        eyebrow=esc(eyebrow),
        title=esc(title),
        lede=esc(lede),
        actions=actions.strip(),
        media=media_html,
    )


def service_index(ctx, current=None, title="Servicios relacionados"):
    rows = []
    for i, s in enumerate(ctx["services"], start=1):
        if current and s["slug"] == current:
            continue
        rows.append(
            '      <a class="service-index__row" href="{rel}servicios/{slug}.html">'
            "<span>{idx:02d}</span><div><strong>{name}</strong>"
            "<small>{short}</small></div></a>".format(
                rel=ctx["rel"],
                slug=s["slug"],
                idx=i,
                name=esc(s["name"]),
                short=esc(s.get("short", "")),
            )
        )
    return """<section class="section" aria-labelledby="otros-title">
  <div class="container">
    <div class="section-head">
      <p class="eyebrow">Seguir explorando</p>
      <h2 id="otros-title">{title}</h2>
    </div>
    <div class="service-index">
{rows}
    </div>
  </div>
</section>""".format(title=esc(title), rows="\n".join(rows))


def zones_section(ctx, lede=None, title="Dónde atendemos", service=None):
    """Bloque de cobertura local: enlaza las paginas de zona desde inicio y servicios."""
    zones = ctx.get("zones") or []
    if not zones:
        return ""
    rel = ctx["rel"]
    if lede is None:
        if service:
            lede = (
                "Revisamos casos de {0} en predios de Soacha, Bosa y Kennedy, y atendemos proyectos "
                "en Bogotá y otras zonas del país según la logística de cada obra.".format(
                    str(service).lower()
                )
            )
        else:
            lede = (
                "Priorizamos Soacha (Cundinamarca), Bosa y Kennedy (Bogotá D.C.). Si tu predio está "
                "en otra zona de Bogotá o del país, escríbenos y confirmamos la viabilidad "
                "de acompañarte."
            )
    rows = "\n".join(
        '      <a class="service-index__row" href="{rel}zonas/{slug}.html">'
        "<span>{idx:02d}</span><div><strong>{name}</strong>"
        "<small>{short}</small></div></a>".format(
            rel=rel,
            slug=z["slug"],
            idx=i,
            name=esc(z["name"]),
            short=esc(shorten(z.get("summary", ""), 92)),
        )
        for i, z in enumerate(zones, start=1)
    )
    return """<section class="section section--paper" aria-labelledby="zonas-title">
  <div class="container">
    <div class="section-head">
      <p class="eyebrow">Cobertura</p>
      <h2 id="zonas-title">{title}</h2>
      <p class="section-lede">{lede}</p>
    </div>
    <div class="service-index">
{rows}
    </div>
  </div>
</section>""".format(title=esc(title), lede=esc(lede), rows=rows)


def zone_block_section(z, index, block):
    sid = "zona-{0}-{1}".format(z["slug"], index)
    items = block.get("items") or []
    list_html = ""
    if items:
        list_html = '\n        <ul class="checklist mt-2">\n{0}\n        </ul>'.format(
            "\n".join("          <li>{0}</li>".format(esc(i)) for i in items)
        )
    cls = "section section--paper" if index % 2 == 0 else "section"
    return """<section class="{cls}" aria-labelledby="{sid}">
  <div class="container container--narrow">
    <div class="prose reveal">
      <h2 id="{sid}">{title}</h2>
      <p>{text}</p>{list_html}
    </div>
  </div>
</section>""".format(
        cls=cls,
        sid=sid,
        title=esc(block["title"]),
        text=esc(block.get("text", "")),
        list_html=list_html,
    )


def zone_related(ctx, z):
    rel = ctx["rel"]
    lookup = {s["slug"]: s for s in ctx["services"]}
    rows = []
    for i, slug in enumerate(z.get("links") or [], start=1):
        s = lookup.get(slug)
        if not s:
            continue
        rows.append(
            '      <a class="service-index__row" href="{rel}servicios/{slug}.html">'
            "<span>{idx:02d}</span><div><strong>{name}</strong>"
            "<small>{short}</small></div></a>".format(
                rel=rel,
                slug=s["slug"],
                idx=i,
                name=esc(s["name"]),
                short=esc(s.get("short", "")),
            )
        )
    zmap = {x["slug"]: x for x in ctx.get("zones") or []}
    neighbours = [zmap[key] for key in (z.get("nearby") or []) if key in zmap]
    nearby = ""
    if neighbours:
        nearby = '    <p class="mt-2">Zona vecina con normativa propia: {0}</p>'.format(
            ", ".join(
                '<a href="{rel}zonas/{slug}.html">{name}</a>'.format(
                    rel=rel, slug=n["slug"], name=esc(n["name"])
                )
                for n in neighbours
            )
        )
    return """<section class="section" aria-labelledby="zona-servicios-title">
  <div class="container">
    <div class="section-head">
      <p class="eyebrow">Servicios relacionados</p>
      <h2 id="zona-servicios-title">Qué puedes contratar en {name}</h2>
    </div>
    <div class="service-index">
{rows}
    </div>
{nearby}
  </div>
</section>""".format(name=esc(z["name"]), rows="\n".join(rows), nearby=nearby)


def zone_body(ctx, z):
    rel = ctx["rel"]
    name = z["name"]
    actions = wa_anchor(
        ctx["site"],
        z.get("waMessage") or wa_text(ctx["site"]),
        "btn btn--primary",
        "zona-" + z["slug"],
        "Cotizar por WhatsApp",
    ) + '\n          <a class="btn btn--ghost" href="#cotizar">Usar el formulario</a>'

    hero = page_hero(
        ctx,
        [("Inicio", rel + "index.html"), (name, "")],
        z.get("kicker", "Cobertura"),
        z["h1"],
        z.get("lede", ""),
        media={"src": z.get("plate", ""), "alt": z.get("alt", "")},
        actions=actions,
    )

    paragraphs = "\n".join(
        "      <p>{0}</p>".format(esc(p)) for p in z.get("intro") or []
    )
    intro = """<section class="section" aria-labelledby="zona-contexto-title">
  <div class="container container--narrow">
    <div class="prose reveal">
      <p class="eyebrow">Contexto local</p>
      <h2 id="zona-contexto-title">{title}</h2>
{paragraphs}
      <p class="plate-note">{note}</p>
    </div>
  </div>
</section>""".format(
        title=esc(z.get("introTitle") or "Antes de proyectar en {0}".format(name)),
        paragraphs=paragraphs,
        note=esc(z.get("note", "")),
    )

    blocks = "\n\n".join(
        zone_block_section(z, i, block)
        for i, block in enumerate(z.get("blocks") or [], start=1)
    )

    parts = [
        hero,
        guides_section(
            ctx,
            zone_guides(ctx, z),
            "Empieza aquí",
            "¿Cuál se parece a tu caso?",
            "Respuestas claras con la norma vigente en " + name + ".",
            paper=True,
        ),
        intro,
    ]
    if blocks:
        parts.append(blocks)
    parts.append(visit_section(ctx, name))
    parts.append(zone_related(ctx, z))
    if z.get("faq"):
        parts.append(
            faq_section(
                ctx,
                z["faq"],
                "Preguntas sobre proyectos en " + name,
                lede="Dudas concretas de quienes construyen, amplían o tramitan en la zona.",
            )
        )
    parts.append(local_form_section(ctx, name))
    return "\n\n".join(parts)


def service_body(ctx, s):
    rel = ctx["rel"]
    name = s["name"]
    mensaje = wa_text(ctx["site"], s["slug"], s)
    origin = "servicio-" + s["slug"]
    form_href = esc(quote_url(ctx, service=name))
    if s["slug"] == "licencias":
        # CTA principal directo a WhatsApp: el cliente llega con el caso escrito
        # y la asesora comercial cierra la cita sin pasos intermedios.
        actions = wa_anchor(
            ctx["site"],
            mensaje,
            "btn btn--primary",
            origin,
            "Cotizar por WhatsApp",
        ) + (
            '\n          <a class="btn btn--ghost" href="{href}">'
            "Usar el formulario</a>"
        ).format(href=form_href)
        block_cta = wa_anchor(
            ctx["site"],
            mensaje,
            "btn btn--primary btn--block mt-2",
            origin + "-entregables",
            "Cotizar mi licencia por WhatsApp",
        )
    else:
        actions = (
            '          <a class="btn btn--primary" href="{href}">'
            "Cotizar este servicio</a>\n          "
        ).format(href=form_href) + wa_anchor(
            ctx["site"], mensaje, "btn btn--ghost", origin, "Preguntar por WhatsApp"
        )
        block_cta = (
            '<a class="btn btn--primary btn--block mt-2" href="{href}">'
            "Solicitar cotización</a>"
        ).format(href=form_href)

    bullets = "\n".join(
        "          <li>{}</li>".format(esc(b)) for b in s.get("bullets", [])
    )
    deliverables = "\n".join(
        "            <li>{}</li>".format(esc(d)) for d in s.get("deliverables", [])
    )

    faq_items = service_faq(s)
    real_photo = bool(s.get("realPhoto"))
    media_alt = (
        "Fotografía de {0} realizada por Arqtwan".format(name)
        if real_photo
        else "Lámina técnica ilustrativa de " + name.lower()
    )
    plate_note = (
        "Fotografía propia de un trabajo ejecutado por Arqtwan."
        if real_photo
        else "La imagen de esta página es una lámina ilustrativa de Arqtwan y no corresponde a un proyecto ejecutado."
    )

    hero = page_hero(
        ctx,
        [
            ("Inicio", rel + "index.html"),
            ("Servicios", rel + "index.html#servicios"),
            (name, ""),
        ],
        "Servicio",
        name,
        s.get("summary", ""),
        media={"src": s.get("plate", ""), "alt": media_alt},
        actions=actions,
    )

    includes = """<section class="section" aria-labelledby="incluye-title">
  <div class="container">
    <div class="split">
      <div class="prose reveal">
        <p class="eyebrow">Alcance</p>
        <h2 id="incluye-title">Qué incluye {name}</h2>
        <p>{short}</p>
        <ul class="checklist mt-2">
{bullets}
        </ul>
        <div class="callout"><strong>Importante:</strong> ningún trámite ni aprobación está garantizado por adelantado. La decisión depende de la autoridad competente; nuestro compromiso es técnico y documental.</div>
        <p class="plate-note">{plate_note}</p>
      </div>
      <div class="reveal">
        <div class="form-card">
          <p class="eyebrow">Entregables</p>
          <h3 class="mt-0">Qué recibes</h3>
          <ul class="checklist">
{deliverables}
          </ul>
          <p class="form__note mt-2">Los entregables finales se ajustan al alcance acordado en la propuesta.</p>
          {block_cta}
        </div>
      </div>
    </div>
  </div>
</section>""".format(
        name=esc(name),
        short=esc(s.get("short", "")),
        bullets=bullets,
        deliverables=deliverables,
        rel=rel,
        plate_note=esc(plate_note),
        block_cta=block_cta,

    )

    return "\n\n".join(
        [
            hero,
            includes,
            visit_section(
                ctx,
                title=VISIT_TITLES.get(s["slug"], "Vamos a tu casa antes de que gastes en planos"),
                paper=True,
            ),
            process_section(ctx, s.get("steps", []), "Cómo se desarrolla"),
            faq_section(ctx, faq_items, "Preguntas sobre " + name.lower().rstrip(".")),
            service_index(ctx, current=s["slug"]),
            zones_section(ctx, service=name),
            cta_band(
                ctx,
                "¿Necesitas {}?".format(name.lower()),
                "Escríbenos con la ubicación del predio y el estado actual del proyecto. "
                "Te decimos con claridad qué se puede hacer y qué hace falta.",
                slug=s["slug"],
                form_href=quote_url(ctx, service=name),
            ),
        ]
    )


def project_cards(rel, projects):
    cards = []
    for i, p in enumerate(projects):
        image = p.get("image") or "assets/img/plate-arquitectura.svg"
        title = esc(p.get("title") or "Proyecto")
        sub = esc(" · ".join([str(x) for x in (p.get("type"), p.get("location"), p.get("year")) if x]))
        alt = esc(p.get("alt") or p.get("title") or "Proyecto de Arqtwan")
        desc = p.get("description") or ""
        desc_html = (
            '\n          <p class="work-card__desc">{0}</p>'.format(esc(desc)) if desc else ""
        )
        cards.append(
            '      <article class="work-card reveal" style="--reveal-delay:{delay}ms">\n'
            '        <img class="work-card__img" src="{rel}{img}" alt="{alt}" loading="lazy" '
            'width="640" height="480" decoding="async">\n'
            '        <div class="work-card__meta">\n'
            '          <h3 class="work-card__title">{title}</h3>\n'
            '          <p class="work-card__sub">{sub}</p>{desc}\n'
            "        </div>\n"
            "      </article>".format(
                delay=min(i, 5) * 60,
                rel=rel,
                img=esc(image),
                alt=alt,
                title=title,
                sub=sub,
                desc=desc_html,
            )
        )
    return "\n".join(cards)


def projects_body(ctx):
    rel = ctx["rel"]
    projects = ctx.get("projects") or []
    cards = project_cards(rel, projects)
    empty_hidden = " hidden" if projects else ""
    note_hidden = "" if projects else " hidden"
    lede = (
        "Trabajos propios, con ubicación, año y el alcance realmente contratado."
        if projects
        else "Cada ficha incluirá tipo de proyecto, ubicación, año y el alcance real contratado."
    )
    hero = page_hero(
        ctx,
        [("Inicio", rel + "index.html"), ("Proyectos", "")],
        "Portafolio",
        "Proyectos",
        "Publicamos únicamente trabajos propios y con autorización. Mientras documentamos los primeros, aquí explicamos qué puedes esperar del acompañamiento de Arqtwan.",
        actions=(
            '          <a class="btn btn--primary" href="{rel}contacto.html">Contar mi proyecto</a>\n'
            '          <a class="btn btn--ghost" href="{rel}index.html#servicios">Ver servicios</a>'
        ).format(rel=rel),
    )

    grid = """<section class="section" aria-labelledby="portafolio-title">
  <div class="container">
    <div class="section-head">
      <p class="eyebrow">Trabajo</p>
      <h2 id="portafolio-title">Proyectos y alcances</h2>
      <p class="section-lede">{lede}</p>
    </div>
    <div class="work-grid" data-projects>
{cards}
    </div>
    <div class="empty-state" data-projects-empty{empty_hidden}>
      <p class="eyebrow">Portafolio en construcción</p>
      <h2 class="mt-0">Todavía no publicamos proyectos</h2>
      <p>Estamos documentando los primeros trabajos con fotos propias, datos verificables y autorización de cada cliente. Preferimos un portafolio vacío a uno con obras que no ejecutamos.</p>
      <p class="mt-2"><a class="btn btn--primary" href="{rel}contacto.html">Hablar de tu proyecto</a></p>
    </div>
    <p class="plate-note" data-projects-note{note_hidden}>Las imágenes y fichas publicadas aquí corresponden a trabajos propios de Arqtwan y se actualizan desde el panel del sitio.</p>
  </div>
</section>""".format(rel=rel, lede=esc(lede), cards=cards, empty_hidden=empty_hidden, note_hidden=note_hidden)

    return "\n\n".join(
        [
            hero,
            grid,
            services_section(
                ctx,
                "Mientras tanto, esto es lo que hacemos",
                "Los servicios que hoy podemos ejecutar y documentar con nuestro equipo y aliados.",
            ),
            cta_band(
                ctx,
                "Tu proyecto puede ser el primero de esta lista",
                "Si estás en etapa de idea, predio o planos, conversemos antes de invertir en decisiones difíciles de revertir.",
            ),
        ]
    )


def contact_body(ctx):
    site = ctx["site"]
    rel = ctx["rel"]
    wa_msg = wa_text(site)
    hero = page_hero(
        ctx,
        [("Inicio", rel + "index.html"), ("Contacto", "")],
        "Contacto",
        "Hablemos de tu proyecto",
        "Cuéntanos en qué etapa estás: idea, predio, planos, licencia o obra en curso. Te respondemos con un diagnóstico inicial y los siguientes pasos concretos.",
        actions=(
            wa_anchor(site, wa_msg, "btn btn--primary", "contacto-hero", "Escribir por WhatsApp")
            + "\n"
            '          <a class="btn btn--ghost" href="#formulario">Usar el formulario</a>'
        ),
    )
    wa_card = wa_anchor(
        site, wa_msg, "btn btn--wa btn--block", "contacto", esc(site.get("whatsappDisplay", ""))
    )

    info = """<section class="section" id="formulario" aria-labelledby="contacto-title">
  <div class="container">
    <div class="split">
      <div class="reveal">
        <p class="eyebrow">Datos de contacto</p>
        <h2 id="contacto-title">Atención directa, sin intermediarios</h2>
        <p class="section-lede">El canal más rápido es WhatsApp. Si prefieres escribir con calma, usa el formulario y llegará la misma información.</p>
        <div class="form-card mt-2">
          <p class="eyebrow">WhatsApp</p>
          <p class="mb-0">{wa_card}</p>
          <ul class="checklist mt-2">
            {address}
            <li><strong>Horario:</strong> {hours}</li>
            <li><strong>Cobertura:</strong> {area}</li>
            <li><strong>Respuesta:</strong> en horario hábil, normalmente el mismo día.</li>
          </ul>
        </div>
        <div class="callout"><strong>Qué ayuda a responder más rápido:</strong> ubicación del predio, área aproximada, uso que quieres darle y si ya tienes planos, escrituras o un trámite radicado.</div>
      </div>
      <div class="reveal">
        {form}
      </div>
    </div>
  </div>
</section>""".format(
        phone=esc(site.get("whatsappDisplay", "")),
        address=address_item(site, "Oficina: "),
        hours=esc(site.get("hours", "")),
        area=esc(site.get("serviceArea", "")),
        form=quote_form(ctx),
        wa_card=wa_card,
    )

    return "\n\n".join(
        [
            hero,
            info,
            cta_band(
                ctx,
                "¿Prefieres que te escribamos nosotros?",
                "Déjanos tu número en el formulario y te contactamos por WhatsApp en horario hábil.",
            ),
        ]
    )


WA_EMPRESAS = (
    "Hola Arqtwan, escribo de una empresa y quiero hablar de un trabajo o una alianza.\n"
    "- Empresa y cargo: \n"
    "- Necesidad (licencias / planos / redes / varias viviendas): \n"
    "- Municipio: \n"
    "- Cantidad de predios o unidades: "
)

EMPRESAS_BLOCKS = [
    {
        "title": "Para quién trabajamos",
        "text": "Nuestra experiencia está en vivienda, y ahí es donde más aportamos a otra empresa:",
        "items": [
            "Constructoras y maestros de obra que necesitan licencias y planos sin ampliar su nómina.",
            "Inmobiliarias con casas que no se pueden vender o financiar por falta de licencia.",
            "Propietarios de lotes que quieren desarrollar varias viviendas.",
            "Administradores de conjuntos con fugas, humedades o redes envejecidas.",
            "Colegios e instituciones con filtraciones o baterías de baños por renovar.",
        ],
    },
    {
        "title": "Qué podemos asumir por ti",
        "text": "Puedes contratar una sola tarea o el paquete completo por predio:",
        "items": [
            "Revisión de viabilidad: norma, legalización del barrio y documentos.",
            "Levantamiento, planos y expediente de licencia o reconocimiento.",
            "Diseño y ejecución de redes de agua y desagüe.",
            "Respuesta técnica a las observaciones de la curaduría.",
        ],
    },
    {
        "title": "Cómo empezamos",
        "text": "Proponemos comenzar con un solo predio como prueba. Así conoces los entregables, los tiempos de respuesta y la forma de trabajo antes de asignar más. Si funciona, acordamos un valor por predio y un orden de entrega para el resto.",
    },
]

EMPRESAS_FAQ = [
    {
        "q": "¿Quién hace el trabajo?",
        "a": "Un equipo de cuatro profesionales, con especialistas en redes y tuberías. En la propuesta indicamos quién responde por cada parte y qué profesional firma cada documento.",
    },
    {
        "q": "¿Pueden manejar varias licencias al mismo tiempo?",
        "a": "Lo definimos según la cantidad y el estado de cada predio. Preferimos acordar entregas por grupos antes que comprometer fechas que dependen de la curaduría.",
    },
    {
        "q": "¿Trabajan como aliados de otra constructora?",
        "a": "Sí. Podemos encargarnos de las licencias o de las redes mientras tu empresa conserva la relación con el cliente. El alcance y las responsabilidades quedan por escrito.",
    },
]


def business_body(ctx):
    rel = ctx["rel"]
    hero = page_hero(
        ctx,
        [("Inicio", rel + "index.html"), ("Empresas", "")],
        "Constructoras · Inmobiliarias · Conjuntos",
        "Licencias y redes para empresas que trabajan con vivienda",
        "Nos encargamos de la parte que frena tus proyectos: licencias de casas, planos y redes de agua y desagüe. Un equipo de cuatro profesionales en Soacha y Bogotá.",
        actions=wa_anchor(
            ctx["site"], WA_EMPRESAS, "btn btn--primary", "empresas", "Hablar de una alianza"
        )
        + '\n          <a class="btn btn--ghost" href="#cotizar">Enviar un caso</a>',
    )
    form = """<section class="section" aria-labelledby="cotiza-title">
  <div class="container">
    <div class="split">
      <div class="reveal">
        <p class="eyebrow">Primer caso</p>
        <h2 id="cotiza-title">Envíanos un predio y empezamos por ahí</h2>
        <p class="section-lede">Cuéntanos la ubicación, qué se quiere hacer y qué documentos existen. Te decimos si es viable y qué haría falta.</p>
      </div>
      <div class="reveal" id="cotizar">
        {form}
      </div>
    </div>
  </div>
</section>""".format(form=quote_form(ctx))
    return "\n\n".join(
        [hero]
        + [
            zone_block_section({"slug": "empresas"}, i, block)
            for i, block in enumerate(EMPRESAS_BLOCKS, start=1)
        ]
        + [
            faq_section(ctx, EMPRESAS_FAQ, "Preguntas de empresas"),
            form,
        ]
    )


WA_VISITA = (
    "Hola Arqtwan, quiero agendar una visita en sitio.\n"
    "- Barrio y municipio: \n"
    "- Qué quiero revisar: \n"
    "- Día y hora que me sirven: "
)

VISITA_BLOCKS = [
    {
        "title": "Qué revisamos en el sitio",
        "text": "Una foto no muestra cómo está apoyada una placa ni por dónde baja un desagüe. En la visita miramos lo que puede cambiar tu presupuesto:",
        "items": [
            "Medidas generales, pisos construidos y linderos visibles.",
            "Señales en columnas, placas, muros y cubierta, a simple vista.",
            "Recorrido probable de tuberías, humedades y desagües.",
            "Acceso de materiales, casas vecinas y condiciones de la vía.",
            "Papeles que ya tienes: escritura, planos, licencia o recibos.",
        ],
    },
    {
        "title": "Qué sabes al terminar",
        "text": "La idea es que puedas decidir el siguiente paso sin gastar de más:",
        "items": [
            "Si tu idea parece viable o qué dato falta para saberlo.",
            "Qué trámite o estudio conviene hacer primero.",
            "Qué documentos debes conseguir.",
            "Qué necesitamos para enviarte una propuesta por escrito.",
        ],
    },
    {
        "title": "Qué no reemplaza",
        "text": "La visita es una revisión visual. No reemplaza un estudio de suelos, un cálculo estructural ni la respuesta de la curaduría. Si tu caso necesita alguno de ellos, te lo decimos.",
    },
]

VISITA_FAQ = [
    {
        "q": "¿La visita tiene costo?",
        "a": "Depende de la ubicación y de lo que haya que revisar. Te confirmamos por WhatsApp si tiene costo y cuánto es antes de agendar. No vamos al predio sin que lo hayas aprobado.",
    },
    {
        "q": "¿A qué zonas van?",
        "a": "Principalmente a Soacha, Bosa y Kennedy, incluidos Tintal y Castilla, y a otras localidades de Bogotá. Si tu predio está en otro municipio, escríbenos y te decimos si podemos ir.",
    },
    {
        "q": "¿Quién debe estar presente?",
        "a": "El propietario o una persona autorizada que conozca la casa y pueda abrir los espacios que se van a revisar.",
    },
    {
        "q": "¿Qué debo tener a la mano?",
        "a": "Lo que tengas: escritura, certificado de tradición, planos, licencia anterior, recibo del predial y fotos de la construcción. Si no tienes nada, también podemos empezar.",
    },
]


def visit_form(ctx):
    return """<form class="form-card" data-quote-form data-intro="Hola Arqtwan, quiero agendar una visita en sitio." data-origen="visita">
  <div class="form">
    <div class="form__row">
      <div class="field">
        <label for="vf-nombre">Nombre <span class="req">*</span></label>
        <input class="input" id="vf-nombre" name="nombre" type="text" autocomplete="name" required>
      </div>
      <div class="field">
        <label for="vf-telefono">WhatsApp <span class="req">*</span></label>
        <input class="input" id="vf-telefono" name="telefono" type="tel" inputmode="tel" autocomplete="tel" required>
      </div>
    </div>
    <div class="form__row">
      <div class="field">
        <label for="vf-ciudad">Municipio o localidad</label>
        <select class="select" id="vf-ciudad" name="ciudad">
          <option value="">Elige una opción</option>
          <option value="Soacha">Soacha</option>
          <option value="Bosa">Bosa</option>
          <option value="Kennedy">Kennedy (Tintal, Castilla y otros)</option>
          <option value="Otra localidad de Bogotá">Otra localidad de Bogotá</option>
          <option value="Otro municipio">Otro municipio</option>
        </select>
      </div>
      <div class="field">
        <label for="vf-barrio">Barrio</label>
        <input class="input" id="vf-barrio" name="barrio" type="text" data-msg="Barrio">
      </div>
    </div>
    <div class="form__row">
      <div class="field">
        <label for="vf-dia">Día que te sirve</label>
        <select class="select" id="vf-dia" name="dia" data-msg="Día">
          <option value="Lo antes posible">Lo antes posible</option>
          <option value="Lunes">Lunes</option>
          <option value="Martes">Martes</option>
          <option value="Miércoles">Miércoles</option>
          <option value="Jueves">Jueves</option>
          <option value="Viernes">Viernes</option>
        </select>
      </div>
      <div class="field">
        <label for="vf-franja">Horario</label>
        <select class="select" id="vf-franja" name="franja" data-msg="Horario">
          <option value="Mañana, de 8 a 12">Mañana, de 8 a 12</option>
          <option value="Tarde, de 12 a 6">Tarde, de 12 a 6</option>
        </select>
      </div>
    </div>
    <div class="field">
      <label for="vf-mensaje">¿Qué quieres revisar?</label>
      <textarea class="textarea" id="vf-mensaje" name="mensaje" placeholder="Ejemplo: quiero saber si la placa aguanta un segundo piso"></textarea>
    </div>
    <div class="field field--consent">
      <label for="vf-acepto">
        <input type="checkbox" id="vf-acepto" name="acepto" required>
        Acepto que mis datos se usen únicamente para responder esta solicitud. <a href="{rel}privacidad.html">Política de privacidad</a>.
      </label>
    </div>
    <button class="btn btn--primary btn--block" type="submit">Pedir visita por WhatsApp</button>
    <p class="form__status" data-form-status role="status" aria-live="polite"></p>
    <a class="link-arrow" data-form-fallback href="#" hidden>Abrir WhatsApp manualmente</a>
    <p class="form__note">Es una solicitud: la visita queda en firme cuando confirmamos fecha, hora y costo por WhatsApp.</p>
  </div>
</form>""".format(rel=ctx["rel"])


def visit_body(ctx):
    rel = ctx["rel"]
    hero = page_hero(
        ctx,
        [("Inicio", rel + "index.html"), ("Visita en sitio", "")],
        "Soacha · Bosa · Kennedy · Bogotá",
        "Visita en sitio: revisamos tu casa contigo",
        "Antes de pagar planos o comprar material, vamos al predio, vemos cómo está construido y te explicamos qué conviene hacer primero.",
        actions='<a class="btn btn--primary" href="#cotizar">Pedir una visita</a>\n          '
        '<a class="btn btn--ghost" href="{0}diagnostico.html">Hacer el diagnóstico rápido</a>'.format(rel),
    )
    form = """<section class="section section--paper" aria-labelledby="visita-form-title">
  <div class="container">
    <div class="split">
      <div class="reveal">
        <p class="eyebrow">Agenda</p>
        <h2 id="visita-form-title">Dinos cuándo te sirve</h2>
        <ul class="checklist mt-2">
          <li>Nos escribes con el barrio y el día que prefieres.</li>
          <li>Confirmamos fecha, hora, alcance y costo antes de ir.</li>
          <li>Revisamos el predio contigo y definimos el siguiente paso.</li>
        </ul>
        <div class="callout"><strong>Un consejo:</strong> envía fotos de la fachada, la placa y la cubierta. A veces resuelven la duda sin necesidad de visita.</div>
      </div>
      <div class="reveal" id="cotizar">
        {form}
      </div>
    </div>
  </div>
</section>""".format(form=visit_form(ctx))
    return "\n\n".join(
        [hero, form]
        + [zone_block_section({"slug": "visita"}, i + 2, b) for i, b in enumerate(VISITA_BLOCKS, start=1)]
        + [faq_section(ctx, VISITA_FAQ, "Preguntas sobre la visita")]
    )


DIAGNOSTICO = [
    ("municipio", "¿Dónde está el predio?", [
        ("soacha", "Soacha"), ("bosa", "Bosa"), ("kennedy", "Kennedy"), ("bogota", "Otra localidad de Bogotá"), ("otro", "Otro municipio")]),
    ("objetivo", "¿Qué quieres hacer?", [
        ("ampliar", "Construir otro piso o ampliar"), ("reconocer", "Poner en regla lo que ya construí"),
        ("nueva", "Construir desde cero"), ("redes", "Arreglar tuberías o humedades")]),
    ("barrio", "¿El barrio está legalizado?", [("si", "Sí"), ("no", "No"), ("nose", "No lo sé")]),
    ("pisos", "¿Cuántos pisos hay hoy?", [
        ("0", "Es un lote"), ("1", "1 piso"), ("2", "2 pisos"), ("3", "3 pisos"), ("4", "4 o más")]),
    ("licencia", "¿La construcción tiene licencia?", [("si", "Sí"), ("no", "No"), ("nose", "No lo sé"), ("lote", "Es un lote")]),
]


def diagnosis_body(ctx):
    rel = ctx["rel"]
    hero = page_hero(
        ctx,
        [("Inicio", rel + "index.html"), ("Diagnóstico rápido", "")],
        "5 preguntas · Sin registro",
        "¿Qué necesita tu casa: licencia, reconocimiento o una visita?",
        "Responde cinco preguntas y te mostramos por dónde empezar. No pedimos tu nombre ni tu teléfono.",
        actions='<a class="btn btn--primary" href="#diagnostico">Empezar</a>',
    )
    groups = "\n".join(
        """      <fieldset class="quiz__group">
        <legend>{n}. {q}</legend>
        <div class="quiz__options">
{opts}
        </div>
      </fieldset>""".format(
            n=n,
            q=esc(q),
            opts="\n".join(
                '          <label class="quiz__option"><input type="radio" name="{k}" value="{v}" required><span>{t}</span></label>'.format(
                    k=k, v=v, t=esc(t)
                )
                for v, t in options
            ),
        )
        for n, (k, q, options) in enumerate(DIAGNOSTICO, start=1)
    )
    quiz = """<section class="section section--paper" id="diagnostico" aria-label="Diagnóstico rápido">
  <div class="container container--narrow">
    <form class="form-card quiz" data-quiz data-rel="{rel}">
{groups}
      <button class="btn btn--primary btn--block" type="submit">Ver por dónde empezar</button>
      <noscript><p class="form__note">Para ver el resultado necesitas activar JavaScript. También puedes escribirnos por WhatsApp.</p></noscript>
    </form>
    <div class="form-card quiz-result" data-quiz-result hidden>
      <p class="eyebrow">Tu punto de partida</p>
      <h2 tabindex="-1" data-quiz-title></h2>
      <p data-quiz-text></p>
      <ul class="checklist mt-2" data-quiz-list></ul>
      <div class="quiz-result__actions">
        <a class="btn btn--wa" data-quiz-wa href="#" target="_blank" rel="noopener">Enviar mi caso por WhatsApp</a>
        <a class="btn btn--primary" data-quiz-visit href="{rel}visita.html#cotizar">Pedir una visita</a>
      </div>
      <p class="mt-2"><a class="link-arrow" data-quiz-guide href="#">Leer la guía</a></p>
      <p class="form__note">Es una orientación general, no un concepto técnico ni jurídico. La respuesta definitiva depende del predio, la norma vigente y la autoridad competente.</p>
    </div>
  </div>
</section>""".format(rel=rel, groups=groups)
    return "\n\n".join([hero, quiz, cta_band(ctx, form_href=rel + "visita.html")])


VISIT_TITLES = {
    "redes": "Vamos a tu casa antes de que rompas",
    "comercial": "Vamos a tu local antes de que inviertas",
    "administracion": "Vamos a tu obra y vemos en qué va",
    "construccion": "Vamos a tu predio antes de que compres material",
    "remodelacion": "Vamos a tu casa antes de que empieces la obra",
    "ampliacion": "Vamos a tu casa antes de que sumes otro piso",
}


def visit_section(ctx, city="", title="Vamos a tu casa antes de que gastes en planos", paper=False):
    """Franja con los dos caminos de entrada: diagnóstico y visita."""
    rel = ctx["rel"]
    href = rel + "visita.html" + ("?ciudad=" + city if city else "") + "#cotizar"
    return """<section class="section{paper}" aria-labelledby="visita-title">
  <div class="container">
    <div class="split">
      <div class="reveal">
        <p class="eyebrow">Visita en sitio</p>
        <h2 id="visita-title">{title}</h2>
        <p class="section-lede">Revisamos contigo la estructura a la vista, las tuberías y los papeles, y te decimos qué conviene hacer primero.</p>
        <p class="mt-2"><a class="btn btn--primary" href="{href}">Pedir una visita</a></p>
      </div>
      <div class="form-card reveal">
        <p class="eyebrow">¿Aún no estás seguro?</p>
        <h3>Haz el diagnóstico rápido</h3>
        <p>Cinco preguntas para saber si tu caso empieza por licencia, reconocimiento, legalización del barrio o tuberías. Sin dejar tus datos.</p>
        <a class="link-arrow" href="{rel}diagnostico.html">Hacer el diagnóstico</a>
      </div>
    </div>
  </div>
</section>""".format(
        href=esc(href), rel=rel, title=esc(title), paper=" section--paper" if paper else ""
    )


PRIVACY_SECTIONS = [
    (
        "Quién es el responsable",
        "Este sitio es operado por Arqtwan, estudio de arquitectura, ingeniería y construcción con atención de proyectos en Colombia. Para cualquier asunto relacionado con tus datos puedes escribirnos por WhatsApp al número publicado en el sitio.",
    ),
    (
        "Qué datos tratamos",
        "El formulario de cotización pide nombre, teléfono, ciudad, servicio de interés y una descripción del proyecto. Esos datos no se almacenan en este sitio: al enviar el formulario se genera un mensaje y se abre WhatsApp para que tú decidas enviarlo.",
    ),
    (
        "Para qué los usamos",
        "Usamos la información únicamente para responder tu solicitud, entender el alcance del proyecto y preparar una propuesta. No enviamos publicidad ni boletines a partir de estos datos.",
    ),
    (
        "Con quién se comparten",
        "No vendemos ni cedemos datos personales. El envío del mensaje ocurre dentro de WhatsApp, un servicio de Meta con sus propias políticas. El sitio se aloja en GitHub Pages y utiliza Google Fonts, proveedores que pueden registrar datos técnicos como la dirección IP al servir los archivos.",
    ),
    (
        "Cookies y medición",
        "Este sitio no instala cookies propias de publicidad ni de perfilamiento. Si en el futuro se activa una herramienta de analítica, se actualizará esta política y se informará en el sitio antes de recolectar datos.",
    ),
    (
        "Tus derechos",
        "Puedes solicitar el acceso, la corrección o la eliminación de la información que nos hayas compartido, así como retirar tu autorización. Escríbenos por WhatsApp indicando tu solicitud y la atenderemos en horario hábil.",
    ),
    (
        "Seguridad y conservación",
        "Conservamos la información solo durante el tiempo necesario para atender la solicitud o el proyecto contratado. Los canales de mensajería y el alojamiento aplican sus propias medidas de seguridad.",
    ),
]


def privacy_body(ctx):
    rel = ctx["rel"]
    hero = page_hero(
        ctx,
        [("Inicio", rel + "index.html"), ("Política de privacidad", "")],
        "Legal",
        "Política de privacidad",
        "Qué datos recibe Arqtwan a través de este sitio, para qué los usa y cómo puedes ejercer tus derechos.",
    )

    blocks = "\n".join(
        "      <h2>{t}</h2>\n      <p>{b}</p>".format(t=esc(t), b=esc(b))
        for t, b in PRIVACY_SECTIONS
    )

    body = """<section class="section">
  <div class="container container--narrow">
    <div class="prose">
      <p class="text-mute">Última actualización: {updated}</p>
{blocks}
      <h2>Contacto</h2>
      <p>Si tienes dudas sobre esta política o sobre el tratamiento de tu información, escríbenos por WhatsApp al <a href="{rel}contacto.html">canal de contacto</a> del sitio.</p>
      <div class="callout"><strong>Nota:</strong> esta política describe el funcionamiento actual del sitio. Si se agregan formularios, analítica o pasarelas de pago, se actualizará antes de entrar en operación.</div>
      <p class="mt-2"><a class="link-arrow" href="{rel}index.html">Volver al inicio</a></p>
    </div>
  </div>
</section>""".format(updated=esc(ctx["updated"]), blocks=blocks, rel=rel)

    return hero + "\n\n" + body


def notfound_body(ctx):
    rel = ctx["rel"]
    return """<section class="page-hero" aria-labelledby="page-title">
  <div class="container">
    <nav aria-label="Ruta de navegación">
      <ol class="breadcrumbs">
        <li><a href="{rel}index.html">Inicio</a></li>
        <li aria-current="page">Página no encontrada</li>
      </ol>
    </nav>
    <div class="page-hero__grid">
      <div>
        <p class="eyebrow">Error 404</p>
        <h1 id="page-title">Esta página no existe</h1>
        <p class="page-hero__lede">Puede que el enlace esté mal escrito o que la página se haya movido. Desde aquí puedes volver a lo importante.</p>
        <div class="page-hero__actions">
          <a class="btn btn--primary" href="{rel}index.html">Ir al inicio</a>
          <a class="btn btn--ghost" href="{rel}index.html#servicios">Ver servicios</a>
          <a class="btn btn--ghost" href="{rel}contacto.html">Contacto</a>
        </div>
      </div>
    </div>
  </div>
</section>

<section class="section">
  <div class="container">
    <div class="section-head">
      <p class="eyebrow">Atajos</p>
      <h2>Servicios disponibles</h2>
    </div>
    <div class="service-grid">
{cards}
    </div>
  </div>
</section>""".format(
        rel=rel, cards=service_cards(rel, ctx["services"], limit=3)
    )


def service_faq(s):
    items = list(s.get("faq", []))
    items.append(
        {
            "q": "¿Cómo se define el valor de este servicio?",
            "a": "Después de revisar el predio, el área, el estado de la documentación y el nivel de detalle que necesitas, entregamos una propuesta con alcance, entregables, tiempos y valores. No cotizamos por teléfono un proyecto que todavía no conocemos.",
        }
    )
    return items


def postal_address(site):
    a = site.get("address") or {}
    node = {"@type": "PostalAddress", "addressCountry": "CO"}
    if a.get("street"):
        node.update(
            {
                "streetAddress": a["street"],
                "addressLocality": "Bogotá",
                "addressRegion": "Bogotá D.C.",
                "postalCode": a.get("postalCode", ""),
            }
        )
    return node


def geo_fields(site):
    a = site.get("address") or {}
    if not (a.get("lat") and a.get("lng")):
        return {}
    fields = {"geo": {"@type": "GeoCoordinates", "latitude": a["lat"], "longitude": a["lng"]}}
    if a.get("mapUrl"):
        fields["hasMap"] = a["mapUrl"]
    return fields


def address_text(site):
    a = site.get("address") or {}
    return ", ".join(x for x in (a.get("street"), a.get("area")) if x)


def address_item(site, label):
    """Fila de lista con la dirección y el enlace al mapa; vacía si no hay dirección."""
    text = address_text(site)
    if not text:
        return ""
    url = (site.get("address") or {}).get("mapUrl", "")
    link = (
        ' <a class="map-link" href="{0}" target="_blank" rel="noopener">Cómo llegar</a>'.format(esc(url)) if url else ""
    )
    return "<li><strong>{0}</strong>{1}{2}</li>".format(label, esc(text), link)


def org_node(site, services=None):
    base = (site.get("url") or "https://arqtwan.com").rstrip("/")
    node = {
        "@type": ["ProfessionalService", "LocalBusiness"],
        "@id": base + "/#organization",
        "name": site.get("name", "Arqtwan"),
        "url": base + "/",
        "logo": {
            "@type": "ImageObject",
            "url": base + "/assets/icons/icon-512.png",
            "width": 512,
            "height": 512,
        },
        "image": {
            "@type": "ImageObject",
            "url": base + "/" + site.get("ogImage", "assets/img/og-arqtwan.jpg"),
            "width": 1200,
            "height": 630,
        },
        "telephone": site.get("whatsappDisplay", ""),
        "description": (
            "Estudio de arquitectura e ingeniería en Colombia: licencias de construcción, "
            "diseño arquitectónico, diseño estructural, remodelaciones, ampliaciones, "
            "locales comerciales y administración de obra."
        ),
        "areaServed": [
            {"@type": "Country", "name": "Colombia"},
            {"@type": "City", "name": "Bogotá"},
            {"@type": "AdministrativeArea", "name": "Bosa, Bogotá D.C."},
            {"@type": "AdministrativeArea", "name": "Kennedy, Bogotá D.C."},
            {"@type": "City", "name": "Soacha"},
            {"@type": "AdministrativeArea", "name": "Cundinamarca"},
        ],
        "address": postal_address(site),
        **geo_fields(site),
        "contactPoint": {
            "@type": "ContactPoint",
            "telephone": site.get("whatsappDisplay", ""),
            "contactType": "customer service",
            "areaServed": "CO",
            "availableLanguage": ["es"],
        },
        "openingHoursSpecification": [
            {
                "@type": "OpeningHoursSpecification",
                "dayOfWeek": [
                    "Monday",
                    "Tuesday",
                    "Wednesday",
                    "Thursday",
                    "Friday",
                ],
                "opens": "08:00",
                "closes": "18:00",
            }
        ],
        "priceRange": "$$",
        "knowsLanguage": "es-CO",
        "knowsAbout": [
            "Licencias de construcción",
            "Diseño arquitectónico",
            "Diseño estructural",
            "Planos arquitectónicos",
            "Redes hidráulicas y sanitarias",
            "Reconocimiento de edificación",
            "Legalización de viviendas",
            "Remodelación",
            "Ampliaciones",
            "Adecuaciones comerciales",
            "Administración de obra",
            "Presupuestos de obra",
        ],
    }
    if site.get("tagline"):
        node["slogan"] = site["tagline"]
    if services:
        node["hasOfferCatalog"] = {
            "@type": "OfferCatalog",
            "name": "Servicios de Arqtwan",
            "itemListElement": [
                {
                    "@type": "Offer",
                    "itemOffered": {
                        "@type": "Service",
                        "name": s["name"],
                        "url": base + "/servicios/" + s["slug"] + ".html",
                    },
                }
                for s in services
            ],
        }
    return node


def website_node(site):
    base = (site.get("url") or "https://arqtwan.com").rstrip("/")
    return {
        "@type": "WebSite",
        "@id": base + "/#website",
        "url": base + "/",
        "name": site.get("name", "Arqtwan"),
        "inLanguage": "es-CO",
        "publisher": {"@id": base + "/#organization"},
    }


def faq_node(items):
    return {
        "@type": "FAQPage",
        "mainEntity": [
            {
                "@type": "Question",
                "name": item["q"],
                "acceptedAnswer": {"@type": "Answer", "text": item["a"]},
            }
            for item in items
        ],
    }


def breadcrumb_node(site, pairs):
    base = (site.get("url") or "https://arqtwan.com").rstrip("/")
    return {
        "@type": "BreadcrumbList",
        "itemListElement": [
            {
                "@type": "ListItem",
                "position": i,
                "name": label,
                "item": abs_url(site, url) if url else base + "/",
            }
            for i, (label, url) in enumerate(pairs, start=1)
        ],
    }


def service_node(site, s):
    base = (site.get("url") or "https://arqtwan.com").rstrip("/")
    return {
        "@type": "Service",
        "@id": base + "/servicios/" + s["slug"] + ".html#service",
        "name": s["name"],
        "serviceType": s["name"],
        "description": s.get("summary", s.get("short", "")),
        "url": base + "/servicios/" + s["slug"] + ".html",
        "areaServed": [
            {"@type": "Country", "name": "Colombia"},
            {"@type": "City", "name": "Bogotá"},
            {"@type": "City", "name": "Soacha"},
        ],
        "provider": {"@id": base + "/#organization"},
        "inLanguage": "es-CO",
    }


MESES = [
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
]


def fecha_larga(d):
    return "{d} de {m} de {y}".format(d=d.day, m=MESES[d.month - 1], y=d.year)


def make_ctx(data, path, current, title, description, jsonld=None, image=None,
             og_type="website", robots=None, preload_image=None, preload_mobile=None, wa_message=None):
    import datetime

    today = datetime.date.today()
    return {
        "site": data["site"],
        "services": data["services"],
        "zones": data.get("zones", []),
        "projects": data.get("projects", []),
        "guides": data.get("guides", []),
        "wa_message": wa_message,
        "path": path,
        "rel": "../" * path.count("/"),
        "current": current,
        "title": title,
        "description": description,
        "jsonld": jsonld,
        "image": image,
        "preload_image": preload_image,
        "preload_mobile": preload_mobile,
        "og_type": og_type,
        "robots": robots or "index, follow, max-image-preview:large",
        "updated": fecha_larga(today),
        "updated_iso": today.isoformat(),
    }


LOCAL_FILE = re.compile(
    r'(\b(?:src|href|srcset|poster|data-src|data-src-mobile)=")((?:\./|\.\./)*|/)'
    r'((?:assets/|data/)[^"?#\s]+|styles\.css|script\.js)"'
)
FILE_VERSIONS = {}


def add_versions(content):
    """Agrega ?v=<huella> a los archivos locales: si un archivo cambia, cambia su
    direccion y ningun navegador muestra la copia vieja que tenia guardada."""

    def repl(match):
        name = match.group(3)
        if name not in FILE_VERSIONS:
            source = ROOT / name
            FILE_VERSIONS[name] = (
                hashlib.sha256(source.read_bytes()).hexdigest()[:8] if source.is_file() else ""
            )
        version = FILE_VERSIONS[name]
        suffix = "?v=" + version if version else ""
        return match.group(1) + match.group(2) + name + suffix + '"'

    return LOCAL_FILE.sub(repl, content)


def write(path, content):
    if path.endswith(".html"):
        content = add_versions(content)
    target = (OUT_DIR or ROOT) / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8", newline="\n")
    print("  ok  {0}  ({1} KB)".format(path, round(len(content.encode("utf-8")) / 1024, 1)))


def build():
    data = load_content()
    data["guides"] = load_guides()
    site = data["site"]
    services = data["services"]
    base = (site.get("url") or "https://arqtwan.com").rstrip("/")

    print("Generando paginas…")

    phone = re.sub(r"[^\d]", "", site.get("whatsapp", ""))
    if re.fullmatch(r"57\d{10}", phone):
        print("WhatsApp de destino: +{0}".format(phone))
    else:
        print(
            "AVISO: el WhatsApp configurado no tiene el formato 57XXXXXXXXXX: {0}".format(
                phone or "(vacio)"
            )
        )

    home_jsonld = {
        "@context": "https://schema.org",
        "@graph": [org_node(site, services), website_node(site), faq_node(HOME_FAQ)],
    }
    home_title, home_description = seo_for(
        data,
        "home",
        "Licencias y arquitectura en Bogotá, Bosa y Soacha | Arqtwan",
        "Licencias de construcción, diseño arquitectónico y estructural, planos y obra en "
        "Bogotá, Bosa y Soacha. Un solo equipo técnico para tu proyecto.",
    )
    ctx = make_ctx(
        data,
        "",
        "home",
        home_title,
        home_description,
        jsonld=home_jsonld,
        preload_image="assets/img/hero-poster.jpg",
        preload_mobile="assets/img/hero-mobile.jpg",
    )
    write("index.html", page(ctx, home_body(ctx)))

    for s in services:
        path = "servicios/" + s["slug"] + ".html"
        crumbs = [
            ("Inicio", base + "/"),
            ("Servicios", base + "/#servicios"),
            (s["name"], base + "/" + path),
        ]
        jsonld = {
            "@context": "https://schema.org",
            "@graph": [
                service_node(site, s),
                breadcrumb_node(site, crumbs),
                faq_node(service_faq(s)),
            ],
        }
        default_description = shorten(
            (s.get("short", "") + " " + s.get("summary", "")).strip()
            if s.get("short")
            else s.get("summary", ""),
            157,
        )
        service_title, service_description = seo_for(
            data,
            "servicios",
            "{0} en Colombia | Arqtwan".format(s["name"]),
            default_description,
            slug=s["slug"],
        )
        ctx = make_ctx(
            data,
            path,
            "servicios",
            service_title,
            service_description,
            jsonld=jsonld,
        )
        write(path, page(ctx, service_body(ctx, s)))

    for z in data.get("zones", []):
        path = "zonas/" + z["slug"] + ".html"
        crumbs = [("Inicio", base + "/"), (z["name"], base + "/" + path)]
        zone_title, zone_description = seo_for(
            data, "zonas", z["metaTitle"], z["metaDescription"], slug=z["slug"]
        )
        graph = [
            {
                "@type": "WebPage",
                "@id": base + "/" + path + "#page",
                "url": base + "/" + path,
                "name": zone_title,
                "description": zone_description,
                "inLanguage": "es-CO",
                "isPartOf": {"@id": base + "/#website"},
                "about": {"@id": base + "/#organization"},
            },
            breadcrumb_node(site, crumbs),
        ]
        if z.get("faq"):
            graph.append(faq_node(z["faq"]))
        ctx = make_ctx(
            data,
            path,
            "zonas",
            zone_title,
            zone_description,
            jsonld={"@context": "https://schema.org", "@graph": graph},
            wa_message=z.get("waMessage"),
        )
        write(path, page(ctx, zone_body(ctx, z)))

    zones_by_slug = {z["slug"]: z for z in data.get("zones", [])}
    for g in data["guides"]:
        zone = zones_by_slug[g["zone"]]
        path = "guias/" + g["slug"] + ".html"
        crumbs = [
            ("Inicio", base + "/"),
            (zone["name"], base + "/zonas/" + zone["slug"] + ".html"),
            (g["name"], base + "/" + path),
        ]
        ctx = make_ctx(
            data,
            path,
            "guias",
            g["metaTitle"],
            g["metaDescription"],
            jsonld={
                "@context": "https://schema.org",
                "@graph": [
                    {
                        "@type": "Article",
                        "@id": base + "/" + path + "#article",
                        "headline": g["h1"],
                        "description": g["metaDescription"],
                        "mainEntityOfPage": base + "/" + path,
                        "image": abs_url(site, site.get("ogImage", "")),
                        "datePublished": GUIDES_DATE,
                        "dateModified": GUIDES_DATE,
                        "inLanguage": "es-CO",
                        "author": {"@id": base + "/#organization"},
                        "publisher": {"@id": base + "/#organization"},
                        "about": {"@type": "City", "name": zone["name"]},
                    },
                    org_node(site),
                    breadcrumb_node(site, crumbs),
                    faq_node(g["faq"]),
                ],
            },
            og_type="article",
            wa_message=g["waMessage"],
        )
        write(path, page(ctx, guide_body(ctx, g, zone)))

    proyectos_title, proyectos_description = seo_for(
        data,
        "proyectos",
        "Proyectos | Arqtwan arquitectura e ingeniería",
        "Portafolio de Arqtwan: proyectos de arquitectura, ingeniería y construcción "
        "documentados con datos verificables e imágenes propias.",
    )
    ctx = make_ctx(
        data,
        "proyectos.html",
        "proyectos",
        proyectos_title,
        proyectos_description,
        robots=None if data.get("projects") else "noindex, follow",
        jsonld={
            "@context": "https://schema.org",
            "@graph": [
                {
                    "@type": "CollectionPage",
                    "@id": base + "/proyectos.html#page",
                    "url": base + "/proyectos.html",
                    "name": "Proyectos | Arqtwan",
                    "inLanguage": "es-CO",
                    "isPartOf": {"@id": base + "/#website"},
                },
                breadcrumb_node(
                    site, [("Inicio", base + "/"), ("Proyectos", base + "/proyectos.html")]
                ),
            ],
        },
    )
    write("proyectos.html", page(ctx, projects_body(ctx)))


    contacto_title, contacto_description = seo_for(
        data,
        "contacto",
        "Contacto y cotización | Arqtwan",
        "Escríbenos por WhatsApp o usa el formulario para cotizar tu proyecto de "
        "arquitectura, licencias, ingeniería o construcción en Colombia.",
    )
    ctx = make_ctx(
        data,
        "contacto.html",
        "contacto",
        contacto_title,
        contacto_description,
        jsonld={
            "@context": "https://schema.org",
            "@graph": [
                {
                    "@type": "ContactPage",
                    "@id": base + "/contacto.html#page",
                    "url": base + "/contacto.html",
                    "name": "Contacto y cotización | Arqtwan",
                    "inLanguage": "es-CO",
                    "about": {"@id": base + "/#organization"},
                },
                breadcrumb_node(
                    site, [("Inicio", base + "/"), ("Contacto", base + "/contacto.html")]
                ),
            ],
        },
    )
    write("contacto.html", page(ctx, contact_body(ctx)))

    empresas_title, empresas_description = seo_for(
        data,
        "empresas",
        "Licencias y redes para constructoras e inmobiliarias | Arqtwan",
        "Apoyo a constructoras, inmobiliarias y conjuntos en Soacha y Bogotá: licencias de "
        "vivienda, planos y redes de agua y desagüe. Empieza con un predio.",
    )
    ctx = make_ctx(
        data,
        "empresas.html",
        "empresas",
        empresas_title,
        empresas_description,
        jsonld={
            "@context": "https://schema.org",
            "@graph": [
                {
                    "@type": "WebPage",
                    "@id": base + "/empresas.html#page",
                    "url": base + "/empresas.html",
                    "name": empresas_title,
                    "inLanguage": "es-CO",
                    "about": {"@id": base + "/#organization"},
                },
                breadcrumb_node(
                    site, [("Inicio", base + "/"), ("Empresas", base + "/empresas.html")]
                ),
                faq_node(EMPRESAS_FAQ),
            ],
        },
        wa_message=WA_EMPRESAS,
    )
    write("empresas.html", page(ctx, business_body(ctx)))

    for slug, crumb, title, description, body_fn, faq in (
        (
            "visita",
            "Visita en sitio",
            "Visita técnica en Soacha, Bosa y Kennedy | Arqtwan",
            "Pide una visita en sitio en Soacha, Bosa o Kennedy. Revisamos estructura a la vista, "
            "tuberías y papeles antes de que gastes en planos o materiales.",
            visit_body,
            VISITA_FAQ,
        ),
        (
            "diagnostico",
            "Diagnóstico rápido",
            "¿Tu casa necesita licencia? Diagnóstico rápido | Arqtwan",
            "Responde 5 preguntas y descubre si tu casa en Soacha o Bogotá necesita licencia, "
            "reconocimiento o una visita técnica. Sin registro.",
            diagnosis_body,
            None,
        ),
    ):
        seo_title, seo_description = seo_for(data, slug, title, description)
        url = base + "/" + slug + ".html"
        graph = [
            {
                "@type": "WebPage",
                "@id": url + "#page",
                "url": url,
                "name": seo_title,
                "inLanguage": "es-CO",
                "about": {"@id": base + "/#organization"},
            },
            breadcrumb_node(site, [("Inicio", base + "/"), (crumb, url)]),
        ]
        if faq:
            graph.append(faq_node(faq))
        ctx = make_ctx(
            data,
            slug + ".html",
            slug,
            seo_title,
            seo_description,
            jsonld={"@context": "https://schema.org", "@graph": graph},
            wa_message=WA_VISITA,
        )
        write(slug + ".html", page(ctx, body_fn(ctx)))

    privacidad_title, privacidad_description = seo_for(
        data,
        "privacidad",
        "Política de privacidad | Arqtwan",
        "Cómo trata Arqtwan los datos que recibe a través de este sitio: formulario de "
        "cotización, WhatsApp, alojamiento y derechos del titular.",
    )
    ctx = make_ctx(
        data,
        "privacidad.html",
        "privacidad",
        privacidad_title,
        privacidad_description,
        jsonld={
            "@context": "https://schema.org",
            "@graph": [
                {
                    "@type": "WebPage",
                    "@id": base + "/privacidad.html#page",
                    "url": base + "/privacidad.html",
                    "name": "Política de privacidad | Arqtwan",
                    "inLanguage": "es-CO",
                },
                breadcrumb_node(
                    site, [("Inicio", base + "/"), ("Privacidad", base + "/privacidad.html")]
                ),
            ],
        },
    )
    write("privacidad.html", page(ctx, privacy_body(ctx)))

    ctx = make_ctx(
        data,
        "404.html",
        "",
        "Página no encontrada | Arqtwan",
        "La página que buscas no existe. Vuelve al inicio o revisa los servicios de Arqtwan.",
        jsonld=None,
        robots="noindex, follow",
    )
    write("404.html", page(ctx, notfound_body(ctx)))

    write(
        "robots.txt",
        "User-agent: *\nAllow: /\nDisallow: /admin/\n\nSitemap: {0}/sitemap.xml\n".format(base),
    )

    urls = (
        [""]
        + ["zonas/" + z["slug"] + ".html" for z in data.get("zones", [])]
        + ["guias/" + g["slug"] + ".html" for g in data["guides"]]
        + ["visita.html", "diagnostico.html", "empresas.html", "contacto.html", "privacidad.html"]
        + (["proyectos.html"] if data.get("projects") else [])
        + ["servicios/" + s["slug"] + ".html" for s in services]
    )
    entries = "\n".join(
        "  <url>\n    <loc>{0}/{1}</loc>\n    <lastmod>{2}</lastmod>\n"
        "    <changefreq>{3}</changefreq>\n    <priority>{4}</priority>\n  </url>".format(
            base,
            u,
            ctx["updated_iso"],
            "weekly" if u in ("", "proyectos.html") else "monthly",
            "1.0"
            if u == ""
            else (
                "0.9"
                if u.startswith("servicios/")
                else ("0.8" if u.startswith(("zonas/", "guias/")) else "0.7")
            ),
        )
        for u in urls
    )
    write(
        "sitemap.xml",
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + entries
        + "\n</urlset>\n",
    )

    print("Listo.")


def main():
    global OUT_DIR
    parser = argparse.ArgumentParser(description="Genera las paginas HTML del sitio.")
    parser.add_argument(
        "--out",
        metavar="CARPETA",
        help="Carpeta de salida (por defecto, la raiz del proyecto). Se crea si no existe.",
    )
    args = parser.parse_args()
    if args.out:
        OUT_DIR = pathlib.Path(args.out).resolve()
        if not str(OUT_DIR).startswith(str(ROOT)):
            raise SystemExit("La carpeta de salida debe estar dentro del proyecto.")
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        print("Salida: {0}".format(OUT_DIR))
    build()


if __name__ == "__main__":
    main()

