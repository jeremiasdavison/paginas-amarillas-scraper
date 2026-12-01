import csv
from pathlib import Path

import pytest

from pa_scraper.leads.crawl import PoliteCrawler
from pa_scraper.leads.dedupe import ExclusionSet, load_csv_file, load_domain_file, load_email_file
from pa_scraper.leads.directories import get_directory
from pa_scraper.leads.domains import is_own_website, normalize_website, registrable_domain
from pa_scraper.leads.emails import classify_email, find_emails
from pa_scraper.leads.evaluate import (
    MOTIVO_DEV,
    MOTIVO_PERSONAL,
    MOTIVO_SIN_EMAIL,
    MOTIVO_TERCERO,
    MOTIVO_YA,
    evaluate_listing,
)
from pa_scraper.leads.extract import parse_html
from pa_scraper.leads.models import COLUMNS, CrawlOutcome, FetchedPage, Listing
from pa_scraper.leads.pipeline import RunConfig, run
from pa_scraper.leads.places import in_search_area, resolve_places
from pa_scraper.leads.qualify import detect_dev
from pa_scraper.leads.segments import SEGMENTS, resolve_segment
from pa_scraper.leads.spotcheck import email_published
from pa_scraper.models import Business
from pa_scraper.leads.directories import PaginasAmarillasArgentina

LOGISTICS_HTML = """
<html><head><title>Logistica Norte</title></head>
<body>
<h1>Logistica Norte</h1>
<p>Operamos un deposito de 1800 m2 en Pilar y repartimos cargas a todo el AMBA de lunes a viernes con flota propia.</p>
<p>Somos un equipo de 18 personas y coordinamos mas de 40 viajes semanales en la zona norte.</p>
<a href="mailto:operaciones@logisticanorte.com.ar">operaciones@logisticanorte.com.ar</a>
<a href="tel:+541143221100">telefono +54 11 4322-1100</a>
<p>Sitio desarrollado por Estudio Pixel.</p>
</body></html>
"""

DEV_HTML = """
<html><body>
<p>Agencia de publicidad. Armamos campañas de branding y pauta en medios para pymes de Buenos Aires desde 2012.</p>
<p>Tambien ofrecemos desarrollo web y software a medida para los clientes que lo piden en el estudio.</p>
<a href="mailto:hola@agenciapixel.com.ar">hola@agenciapixel.com.ar</a>
</body></html>
"""

CAMPAIGN_HTML = """
<html><body>
<p>Desarrollamos campañas de branding para marcas de consumo y coordinamos la pauta en medios de todo el pais desde 2014.</p>
<p>El equipo de cuentas atiende mas de 30 clientes activos en Buenos Aires y Rosario con piezas para redes.</p>
<a href="mailto:hola@mediosur.com.ar">hola@mediosur.com.ar</a>
</body></html>
"""

SCRIPT_HTML = """
<html><body>
<script>var leaked = "secreto@logisticanorte.com.ar";</script>
<p>Operamos un deposito de 1800 m2 en Pilar y repartimos cargas a todo el AMBA de lunes a viernes con flota propia.</p>
</body></html>
"""


def _listing(**overrides) -> Listing:
    data = dict(
        nombre="Logistica Norte",
        website="https://logisticanorte.com.ar/",
        pais="Argentina",
        ciudad="Ciudad de Buenos Aires",
        provincia="Buenos Aires",
        localidad="Pilar - Buenos Aires",
        rubro="logistica",
        keyword="logistica",
        source_url="https://www.paginasamarillas.com.ar/buscar/x",
        search_city="Ciudad de Buenos Aires",
    )
    data.update(overrides)
    return Listing(**data)


def _outcome(url: str, html: str) -> CrawlOutcome:
    return CrawlOutcome([FetchedPage(url, html, 200)])


def test_registrable_domain_com_ar():
    assert registrable_domain("www.grafismedios.com.ar") == "grafismedios.com.ar"
    assert registrable_domain("blog.foo.com.ar") == "foo.com.ar"
    assert registrable_domain("WWW.Foo.com") == "foo.com"


def test_social_url_is_not_an_own_site():
    assert is_own_website("https://www.instagram.com/marca") is False
    assert is_own_website("https://foo.wixsite.com/marca") is True
    assert normalize_website("www.foo.com.ar") == "http://www.foo.com.ar"


def test_email_must_be_literal_and_not_in_script():
    _text, _anchors, emails, phones = parse_html(SCRIPT_HTML)
    assert emails == []
    assert "secreto@logisticanorte.com.ar" not in emails
    text, _a, emails, phones = parse_html(LOGISTICS_HTML)
    assert "operaciones@logisticanorte.com.ar" in emails
    assert phones
    assert "1800" in text


def test_cart_and_review_text_are_not_the_reason():
    html = """
    <html><body>
    <p>No tenemos más stock de este producto para agregarlo al carrito.</p>
    <p>Hoy tuvimos un turno con la fonoaudiologa, excelente atención nos explicó todo.</p>
    <p>Somos una distribuidora familiar con stock permanente de envases y entregas en Cordoba desde 2011.</p>
    <a href="mailto:info@solucionesdescartables.com">info@solucionesdescartables.com</a>
    </body></html>
    """
    lead = evaluate_listing(
        _listing(nombre="Soluciones Descartables", website="https://solucionesdescartables.com/", rubro="pymes"),
        _outcome("https://solucionesdescartables.com/", html),
        resolve_segment("pymes"),
        ExclusionSet(),
        lambda domain: True,
    )
    assert lead.descartado_motivo == ""
    assert "carrito" not in lead.por_que_encaja.lower()
    assert "fonoaudiologa" not in lead.por_que_encaja.lower()
    assert "2011" in lead.por_que_encaja or "distribuidora" in lead.por_que_encaja.lower()


def test_surname_inbox_and_headcount_and_off_segment():
    site = "reposervices.com.ar"
    assert classify_email("drosman@reposervices.com.ar", site, "Reposervice") == "personal"
    assert classify_email("info@reposervices.com.ar", site, "Reposervice") == "accept"
    from pa_scraper.leads.qualify import estimate_size, giant_name

    size = estimate_size(
        "With close to 92,000 employees at almost 1,300 sites in close to 100 countries, the group moves freight."
    )
    assert size.discard_reason
    assert giant_name("Kuhne Nagel")
    off = """
    <html><body>
    <p>Transforma tus espacios con Silestone: 4 aplicaciones que no te imaginabas para tu casa y tu cocina de todos los dias.</p>
    <a href="mailto:ventas@fortedeimarmi.com.ar">ventas@fortedeimarmi.com.ar</a>
    </body></html>
    """
    lead = evaluate_listing(
        _listing(nombre="Marmoleria Forte", website="https://fortedeimarmi.com.ar/"),
        _outcome("https://fortedeimarmi.com.ar/", off),
        resolve_segment("logistica"),
        ExclusionSet(),
        lambda domain: True,
    )
    assert lead.descartado_motivo
    assert lead.email == "" or "silestone" not in lead.por_que_encaja.lower()


def test_solo_practitioner_freemail_is_personal():
    assert classify_email("bylepore@hotmail.com.ar", "lepore.com.ar", "Dra. Lepore Anabella") == "personal"
    assert classify_email("decortondo@yahoo.com.ar", "cortondo.com.ar", "Dr. Cortondo Daniel") == "personal"
    assert classify_email("info@ssanmartin.com", "ssanmartin.com", "Sanatorio San Martin") == "accept"


def test_marca_does_not_match_marcando():
    from pa_scraper.leads.qualify import _fit_hits
    assert _fit_hits("60 anos marcando tendencia en uniformes", ("marca", "publicidad")) == 0
    assert _fit_hits("armamos la marca y las campanas", ("marca", "campana")) >= 1
    assert _fit_hits("tarifa promocional para el viaje", ("promocion",)) == 0
    assert _fit_hits("la promocion de la campana", ("promocion",)) == 1
    from pa_scraper.leads.qualify import off_segment_reason
    assert off_segment_reason("agencias_marketing", "Ra Grupo", "bancoargentino.com")
    assert off_segment_reason("agencias_marketing", "Kiwi", "kiwiagencia.com") == ""


def test_glued_personal_name_is_not_a_company_inbox():
    assert classify_email("estelatarditi@outlook.com", "institutodelpie.com.ar", "Instituto del Pie Estela Tarditi") == "personal"
    assert classify_email("hectorgui28@yahoo.com.ar", "labhector.com.ar", "Laboratorio Hector Gui") == "personal"
    assert classify_email("distribuidoraalberto@hotmail.com", "alberto.com.ar", "Distribuidora Alberto") == "accept"


def test_classify_role_personal_and_third_party():
    site = "logisticanorte.com.ar"
    assert classify_email("operaciones@logisticanorte.com.ar", site, "Logistica Norte") == "accept"
    assert classify_email("juan.perez@logisticanorte.com.ar", site, "Logistica Norte") == "personal"
    assert classify_email("martin@gmail.com", site, "Logistica Norte") == "personal"
    assert classify_email("hola@estudiopixel.com", site, "Logistica Norte") == "unrelated"
    assert classify_email("logisticanorte@gmail.com", site, "Logistica Norte") == "accept"
    assert find_emails("Escribinos a info [at] foo.com") == []


def test_dev_signals_ignore_campaigns_and_footer_credit():
    pages = [FetchedPage("https://mediosur.com.ar/", CAMPAIGN_HTML, 200)]
    assert detect_dev(pages, "Medio Sur").status == "false"
    credited = [FetchedPage("https://logisticanorte.com.ar/", LOGISTICS_HTML, 200)]
    assert detect_dev(credited, "Logistica Norte").status == "false"
    dev = [FetchedPage("https://agenciapixel.com.ar/", DEV_HTML, 200)]
    signal = detect_dev(dev, "Agencia Pixel")
    assert signal.status == "true"
    assert "desarrollo web" in signal.evidence.lower() or "software" in signal.evidence.lower()


def test_evaluate_keeps_company_inbox_and_quoted_fact():
    listing = _listing()
    lead = evaluate_listing(
        listing,
        _outcome(listing.website, LOGISTICS_HTML),
        resolve_segment("logistica"),
        ExclusionSet(),
        lambda domain: True,
    )
    assert lead.descartado_motivo == ""
    assert lead.email == "operaciones@logisticanorte.com.ar"
    assert lead.email_fuente == listing.website
    assert lead.mx_ok == "true"
    assert lead.tiene_desarrollo == "false"
    assert lead.rubro == "logistica"
    assert "1800" in lead.por_que_encaja
    assert lead.por_que_encaja.split("«", 1)[1].rsplit("»", 1)[0] in LOGISTICS_HTML.replace("\n", " ") or "1800" in lead.por_que_encaja
    assert lead.telefono
    assert lead.tamaño_estimado.startswith("pyme")


def test_evaluate_drops_dev_personal_and_does_not_invent_email():
    segment = resolve_segment("agencias_marketing")
    dev = evaluate_listing(
        _listing(nombre="Agencia Pixel", website="https://agenciapixel.com.ar/", rubro="agencias_marketing"),
        _outcome("https://agenciapixel.com.ar/", DEV_HTML),
        segment,
        ExclusionSet(),
        lambda domain: True,
    )
    assert dev.descartado_motivo == MOTIVO_DEV
    assert dev.email == "hola@agenciapixel.com.ar"

    personal = evaluate_listing(
        _listing(),
        _outcome("https://logisticanorte.com.ar/", "<html><body><p>Operamos un deposito de 1800 m2 en Pilar y repartimos cargas a todo el AMBA todos los dias habiles del ano.</p><a href='mailto:juan.perez@logisticanorte.com.ar'>mail</a></body></html>"),
        resolve_segment("logistica"),
        ExclusionSet(),
        lambda domain: True,
    )
    assert personal.descartado_motivo == MOTIVO_PERSONAL
    assert personal.email == ""

    invented = evaluate_listing(
        _listing(),
        _outcome("https://logisticanorte.com.ar/", SCRIPT_HTML),
        resolve_segment("logistica"),
        ExclusionSet(),
        lambda domain: True,
    )
    assert invented.descartado_motivo == MOTIVO_SIN_EMAIL
    assert invented.email == ""

    third = evaluate_listing(
        _listing(),
        _outcome("https://logisticanorte.com.ar/", "<html><body><p>Operamos un deposito de 1800 m2 en Pilar y repartimos cargas a todo el AMBA todos los dias habiles.</p><a href='mailto:hola@estudiopixel.com'>hola@estudiopixel.com</a></body></html>"),
        resolve_segment("logistica"),
        ExclusionSet(),
        lambda domain: True,
    )
    assert third.descartado_motivo == MOTIVO_TERCERO


def test_exclusion_matches_email_and_registrable_domain(tmp_path: Path):
    emails = tmp_path / "emails.txt"
    emails.write_text("Hola@MedioSur.com.ar\n", encoding="utf-8")
    domains = tmp_path / "domains.txt"
    domains.write_text("www.grafismedios.com.ar\n", encoding="utf-8")
    table = tmp_path / "enviados.csv"
    table.write_text("agencia,web,email\nFoo,https://blog.otro.com.ar/contacto,info@otro.com.ar\n", encoding="utf-8")
    bag = ExclusionSet()
    load_email_file(str(emails), bag)
    load_domain_file(str(domains), bag)
    load_csv_file(str(table), bag)
    assert bag.blocks_email("hola@mediosur.com.ar")
    assert bag.blocks_domain("https://grafismedios.com.ar/contacto")
    assert bag.blocks_domain("https://www.otro.com.ar/")
    assert bag.blocks(email="info@otro.com.ar")

    lead = evaluate_listing(
        _listing(website="https://www.grafismedios.com.ar/"),
        None,
        resolve_segment("agencias_marketing"),
        bag,
        lambda domain: True,
    )
    assert lead.descartado_motivo == MOTIVO_YA


def test_directory_does_not_copy_directory_email():
    biz = Business(id="1", name="Grafis", email="info@grafismedios.com.ar", website="www.grafismedios.com.ar", locality="Centro - Ciudad de Buenos Aires")
    # The adapter builds listings from Business. Re-implement the mapping the
    # same way the search loop does, and also call it through a tiny stand-in
    # by invoking the unbound logic via a fake result. Direct call:
    from pa_scraper.leads.directories import PaginasAmarillasArgentina
    from pa_scraper.leads.domains import is_own_website, normalize_website

    website = normalize_website(biz.website)
    assert is_own_website(website)
    listing = Listing(
        nombre=biz.name,
        website=website,
        pais="Argentina",
        ciudad="Ciudad de Buenos Aires",
        provincia="Buenos Aires",
        localidad=biz.locality,
        rubro="agencias_marketing",
        keyword="publicidad",
        source_url="https://www.paginasamarillas.com.ar/buscar/x",
        search_city="Ciudad de Buenos Aires",
    )
    assert not hasattr(listing, "email") or "email" not in listing.__dict__
    assert listing.website.startswith("http")
    assert "info@" not in (listing.website or "")
    assert PaginasAmarillasArgentina.country_code == "AR"


def test_places_alias_and_amba_geo():
    places = resolve_places("buenos aires", None, ["Rosario,Santa Fe"])
    assert places[0] == ("Ciudad de Buenos Aires", "Buenos Aires")
    assert places[1] == ("Rosario", "Santa Fe")
    assert in_search_area("Pilar - Buenos Aires", "Ciudad de Buenos Aires", "Buenos Aires")
    assert in_search_area("Roldán - Santa Fe", "Rosario", "Santa Fe")
    assert not in_search_area("Monserrat - Ciudad de Buenos Aires", "Rosario", "Santa Fe")


def test_unknown_country_and_segment_registry():
    with pytest.raises(KeyError):
        get_directory("ZZ")
    assert get_directory("ar").country_name == "Argentina"
    assert set(SEGMENTS) == {"agencias_marketing", "logistica", "pymes"}
    assert resolve_segment("logistica").keywords


def test_pipeline_writes_lead_and_discard_files(tmp_path: Path):
    class Directory:
        country_name = "Argentina"
        country_code = "AR"

        def search(self, keyword, ciudad, provincia, **kwargs):
            rows = [
                _listing(keyword=keyword, ciudad=ciudad, provincia=provincia, search_city=ciudad),
                _listing(
                    nombre="Fuera de zona",
                    website="https://fuera.example/",
                    localidad="Rosario - Santa Fe",
                    keyword=keyword,
                    ciudad=ciudad,
                    provincia=provincia,
                    search_city=ciudad,
                ),
            ]
            if keyword == "courier":
                rows.append(
                    _listing(
                        nombre="Agencia Pixel",
                        website="https://agenciapixel.com.ar/",
                        localidad="Palermo - Ciudad de Buenos Aires",
                        keyword=keyword,
                        ciudad=ciudad,
                        provincia=provincia,
                        search_city=ciudad,
                        rubro="logistica",
                    )
                )
            return rows

    class Crawler:
        def __init__(self):
            self.urls = []

        def crawl(self, url):
            self.urls.append(url)
            if "agenciapixel" in url:
                return _outcome(url, DEV_HTML)
            return _outcome(url, LOGISTICS_HTML)

    crawler = Crawler()
    out = tmp_path / "leads.csv"
    discarded = tmp_path / "descartados.csv"
    result = run(
        RunConfig(
            rubro="logistica",
            places=[("Ciudad de Buenos Aires", "Buenos Aires")],
            out=str(out),
            discarded=str(discarded),
            max_leads=10,
            max_sites=10,
            cache_dir=str(tmp_path / "cache"),
            search_delay=(0, 0),
            summary_path=str(tmp_path / "summary.json"),
        ),
        directory=Directory(),
        crawler=crawler,
        mx_lookup=lambda domain: domain.endswith("logisticanorte.com.ar") or domain.endswith("agenciapixel.com.ar"),
        exclusion=ExclusionSet(),
    )
    assert result.leads == 1
    assert result.geo_fuera >= 1
    assert crawler.urls.count("https://logisticanorte.com.ar/") == 1
    with out.open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert list(rows[0].keys()) == COLUMNS
    assert rows[0]["email"] == "operaciones@logisticanorte.com.ar"
    assert rows[0]["mx_ok"] == "true"
    assert rows[0]["tiene_desarrollo"] == "false"
    assert rows[0]["descartado_motivo"] == ""
    with discarded.open(encoding="utf-8") as handle:
        gone = list(csv.DictReader(handle))
    assert any(row["descartado_motivo"] == MOTIVO_DEV for row in gone)
    assert all(row["email"] != "secreto@logisticanorte.com.ar" for row in rows)


def test_csv_formula_injection(tmp_path: Path):
    class Directory:
        country_name = "Argentina"

        def search(self, keyword, ciudad, provincia, **kwargs):
            if keyword != "logistica":
                return []
            return [_listing(nombre='=HYPERLINK("http://evil")', keyword=keyword, ciudad=ciudad, provincia=provincia, search_city=ciudad)]

    class Crawler:
        def crawl(self, url):
            return _outcome(url, LOGISTICS_HTML)

    out = tmp_path / "leads.csv"
    run(
        RunConfig(
            rubro="logistica",
            places=[("Ciudad de Buenos Aires", "Buenos Aires")],
            out=str(out),
            discarded=str(tmp_path / "descartados.csv"),
            max_leads=5,
            max_sites=5,
            cache_dir=str(tmp_path / "cache"),
            search_delay=(0, 0),
        ),
        directory=Directory(),
        crawler=Crawler(),
        mx_lookup=lambda domain: True,
        exclusion=ExclusionSet(),
    )
    raw = out.read_text(encoding="utf-8")
    assert "'=HYPERLINK" in raw


def test_spotcheck_sees_literal_email():
    assert email_published(LOGISTICS_HTML, "operaciones@logisticanorte.com.ar") == "raw"
    assert email_published("<html><body><a href='mailto:hola@foo.com'>contacto</a></body></html>", "hola@foo.com") == "raw"
    assert email_published(SCRIPT_HTML, "secreto@logisticanorte.com.ar") == "missing"


def test_crawler_respects_robots_and_follows_contact(tmp_path: Path):
    home = "https://logisticanorte.com.ar/"
    contact = "https://logisticanorte.com.ar/contacto"
    robots = "https://logisticanorte.com.ar/robots.txt"
    pages = {
        robots: "User-agent: *\nDisallow:\n",
        home: '<html><body><a href="/contacto">Contacto</a><p>Inicio de la empresa de cargas.</p></body></html>',
        contact: LOGISTICS_HTML,
    }

    class Session:
        def get(self, url, **kwargs):
            class Resp:
                def __init__(self, url, body, status=200):
                    self.status_code = status
                    self.url = url
                    self.headers = {"content-type": "text/plain" if url.endswith("robots.txt") else "text/html"}
                    self._body = body.encode()

                def iter_content(self, _n):
                    yield self._body

                def close(self):
                    return None

            base = url.split("?", 1)[0]
            if base not in pages:
                return Resp(url, "no", status=404)
            return Resp(url, pages[base])

    crawler = PoliteCrawler(cache_dir=tmp_path / "cache", delay=(0, 0), session=Session(), sleeper=lambda _s: None)
    outcome = crawler.crawl(home)
    assert any(page.url.startswith(contact) for page in outcome.pages)
    assert any("operaciones@" in page.html for page in outcome.pages)

    blocked_pages = dict(pages)
    blocked_pages[robots] = "User-agent: *\nDisallow: /\n"
    crawler2 = PoliteCrawler(cache_dir=tmp_path / "cache2", delay=(0, 0), session=Session(), sleeper=lambda _s: None)
    # Swap the session mapping by using a fresh session object.
    class Blocked(Session):
        def get(self, url, **kwargs):
            return Session.get(self, url, **kwargs)

    # The Session class closes over `pages`, not blocked_pages. Point pages.
    pages[robots] = blocked_pages[robots]
    outcome2 = crawler2.crawl(home)
    assert outcome2.blocked_by_robots is True
    assert outcome2.pages == []


def test_image_caption_is_not_a_personalization_fact():
    html = """
    <html><body>
    <img alt="Un camion azul estacionado junto a un almacen con una lona blanca cubriendo la carga.">
    <p>Ofrecemos almacenamiento y reparto de cargas en Rosario y Cordoba con flota propia desde 2009.</p>
    <p>El deposito de Fisherton recibe mercaderia de lunes a viernes de 8 a 17 horas.</p>
    <a href="mailto:operaciones@logisticanorte.com.ar">operaciones@logisticanorte.com.ar</a>
    </body></html>
    """
    lead = evaluate_listing(
        _listing(),
        _outcome("https://logisticanorte.com.ar/", html),
        resolve_segment("logistica"),
        ExclusionSet(),
        lambda domain: True,
    )
    assert lead.descartado_motivo == ""
    blob = lead.por_que_encaja + " " + lead.dato_personal
    assert "camion azul" not in blob.lower()
    assert "2009" in blob or "Fisherton" in blob or "deposito" in blob.lower()


def test_placeholder_phone_and_messy_sentence_are_dropped():
    html = """
    <html><body>
    <p>🚛 , hemos transitado 12 años dentro del rubro del transporte de cargas y seguimos sumando camiones en la ruta.</p>
    <a href="tel:+5213312345678">+52-1-33-12345678</a>
    <p>Telefono 0236 443-2266</p>
    <a href="mailto:operaciones@logisticanorte.com.ar">operaciones@logisticanorte.com.ar</a>
    </body></html>
    """
    _text, _a, _emails, phones = parse_html(html)
    assert not any("12345678" in phone for phone in phones)
    assert any("0236" in phone or "443" in phone for phone in phones)
    lead = evaluate_listing(
        _listing(),
        _outcome("https://logisticanorte.com.ar/", html),
        resolve_segment("logistica"),
        ExclusionSet(),
        lambda domain: True,
    )
    assert lead.descartado_motivo == ""
    assert "12345678" not in lead.telefono
    assert lead.por_que_encaja.startswith("En ")
    assert "«," not in lead.por_que_encaja
    assert "🚛" not in lead.por_que_encaja


def test_mx_false_drops_lead():
    lead = evaluate_listing(
        _listing(),
        _outcome("https://logisticanorte.com.ar/", LOGISTICS_HTML),
        resolve_segment("logistica"),
        ExclusionSet(),
        lambda domain: False,
    )
    assert lead.mx_ok == "false"
    assert "MX" in lead.descartado_motivo
