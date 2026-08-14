import asyncio

import requests
from apify import Actor

from pa_scraper.fetch import fetch_search_page
from pa_scraper.browser import crawl_many


def _run_fast_targets(targets: list[tuple[str, str, str]]) -> list[list]:
    """One shared requests.Session for the whole batch instead of one
    connection per search."""
    session = requests.Session()
    results = []
    for rubro, ciudad, provincia in targets:
        try:
            businesses, total = fetch_search_page(rubro, ciudad, provincia, session=session)
            Actor.log.info(f"'{rubro}' en {ciudad}, {provincia} -> {len(businesses)} (total sitio: {total})")
            results.append(businesses)
        except Exception as exc:
            Actor.log.exception(f"Fallo la busqueda '{rubro}' en {ciudad}: {exc}")
            results.append([])
    return results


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

        valid_targets = []
        for t in targets:
            rubro, ciudad, provincia = t.get("rubro"), t.get("ciudad"), t.get("provincia")
            if rubro and ciudad and provincia:
                valid_targets.append((rubro, ciudad, provincia))
            else:
                Actor.log.warning(f"Salteando target incompleto: {t}")

        if not valid_targets:
            Actor.log.error(
                "No se especificaron busquedas. Completa 'targets' (lista) o "
                "rubro/ciudad/provincia (busqueda simple)."
            )
            await Actor.fail(status_message="Sin busquedas para correr")
            return

        # One Chromium launch / one HTTP session for the whole batch, not one
        # per search — launching a browser per target alone adds 1-2s+ and
        # real memory for every extra item.
        if use_browser:
            Actor.log.info(f"Corriendo {len(valid_targets)} busquedas con Playwright (max_pages={max_pages})")
            all_results = await asyncio.to_thread(crawl_many, valid_targets, max_pages)
        else:
            Actor.log.info(f"Corriendo {len(valid_targets)} busquedas (modo rapido)")
            all_results = await asyncio.to_thread(_run_fast_targets, valid_targets)

        total_pushed = 0
        for businesses in all_results:
            for b in businesses:
                await Actor.push_data(b.to_dict())
            total_pushed += len(businesses)
        Actor.log.info(f"Total: {total_pushed} empresas guardadas")


if __name__ == "__main__":
    asyncio.run(main())
