import asyncio

from apify import Actor

from pa_scraper.fetch import fetch_search_page
from pa_scraper.browser import crawl_all_pages


async def main():
    async with Actor:
        actor_input = await Actor.get_input() or {}
        targets = actor_input.get("targets") or []
        use_browser = bool(actor_input.get("useBrowser", False))
        max_pages = int(actor_input.get("maxPages", 5))

        if not targets:
            single = {
                "rubro": actor_input.get("rubro"),
                "ciudad": actor_input.get("ciudad"),
                "provincia": actor_input.get("provincia"),
            }
            if all(single.values()):
                targets = [single]

        if not targets:
            Actor.log.error(
                "No se especificaron busquedas. Completa 'targets' (lista) o "
                "rubro/ciudad/provincia (busqueda simple)."
            )
            await Actor.fail(status_message="Sin busquedas para correr")
            return

        for t in targets:
            rubro, ciudad, provincia = t.get("rubro"), t.get("ciudad"), t.get("provincia")
            if not (rubro and ciudad and provincia):
                Actor.log.warning(f"Salteando target incompleto: {t}")
                continue

            Actor.log.info(f"Buscando '{rubro}' en {ciudad}, {provincia} (browser={use_browser})")
            try:
                if use_browser:
                    businesses = await asyncio.to_thread(
                        crawl_all_pages, rubro, ciudad, provincia, max_pages
                    )
                else:
                    businesses, total = await asyncio.to_thread(
                        fetch_search_page, rubro, ciudad, provincia
                    )
                    Actor.log.info(f"Total reportado por el sitio: {total}")

                for b in businesses:
                    await Actor.push_data(b.to_dict())
                Actor.log.info(f"  -> {len(businesses)} empresas guardadas")
            except Exception as exc:
                Actor.log.exception(f"Fallo la busqueda '{rubro}' en {ciudad}: {exc}")


if __name__ == "__main__":
    asyncio.run(main())
