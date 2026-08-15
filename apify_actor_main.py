import asyncio

import requests
from apify import Actor

from pa_scraper.fetch import fetch_search_page, enrich_with_details
from pa_scraper.browser import crawl_many


def _run_fast_targets(targets: list[tuple[str, str, str]], proxy_urls: list[str | None]) -> list[list]:
    """One shared requests.Session for the whole batch instead of one
    connection per search. proxy_url is re-applied to the session before
    each call, so one search's own retries stay on the same IP while
    different searches can still land on different IPs."""
    session = requests.Session()
    results = []
    for (rubro, ciudad, provincia), proxy_url in zip(targets, proxy_urls):
        try:
            businesses, total = fetch_search_page(rubro, ciudad, provincia, session=session, proxy_url=proxy_url)
            Actor.log.info(f"'{rubro}' en {ciudad}, {provincia} -> {len(businesses)} (total sitio: {total})")
            results.append(businesses)
        except Exception as exc:
            Actor.log.exception(f"Fallo la busqueda '{rubro}' en {ciudad}: {exc}")
            results.append([])
    return results


def _enrich_all(all_results: list[list], proxy_urls: list[str | None]) -> None:
    """Fetches profile details for each search's businesses, reusing that
    search's own proxy URL so the extra requests come from the same IP as the
    search that found them."""
    for businesses, proxy_url in zip(all_results, proxy_urls):
        if businesses:
            enrich_with_details(businesses, proxy_url=proxy_url)


async def main():
    async with Actor:
        actor_input = await Actor.get_input() or {}
        targets = actor_input.get("targets") or []
        use_browser = bool(actor_input.get("useBrowser", False))
        max_pages = int(actor_input.get("maxPages", 5))
        include_details = bool(actor_input.get("includeDetails", False))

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

        # Apify Proxy: one fresh URL per target (same session_id -> same IP
        # across that search's own retries, different id -> different IP
        # between searches). Resolved here, in the async context, because
        # new_url() is async but crawl_many/_run_fast_targets run in a worker
        # thread below.
        #
        # IMPORTANT: Actor.create_proxy_configuration(actor_proxy_input=None)
        # does NOT mean "no proxy" — the SDK falls through to building a
        # default ProxyConfiguration() and calling initialize(), which then
        # fails hard without real Apify credentials (APIFY_TOKEN /
        # APIFY_PROXY_PASSWORD). Explicitly pass {"useApifyProxy": False}
        # when the field is missing so it takes the actual no-proxy path.
        proxy_input = actor_input.get("proxyConfiguration") or {"useApifyProxy": False}
        proxy_config = await Actor.create_proxy_configuration(actor_proxy_input=proxy_input)
        if proxy_config:
            proxy_urls = [
                await proxy_config.new_url(session_id=f"pa_scraper_{i}") for i in range(len(valid_targets))
            ]
            Actor.log.info("Usando Apify Proxy (una IP por busqueda)")
        else:
            proxy_urls = [None] * len(valid_targets)
            Actor.log.info("Sin proxy configurado — todas las busquedas salen desde la IP del Actor")

        # One Chromium launch / one HTTP session for the whole batch, not one
        # per search — launching a browser per target alone adds 1-2s+ and
        # real memory for every extra item.
        if use_browser:
            Actor.log.info(f"Corriendo {len(valid_targets)} busquedas con Playwright (max_pages={max_pages})")
            all_results = await asyncio.to_thread(
                crawl_many, valid_targets, max_pages=max_pages, proxy_urls=proxy_urls
            )
        else:
            Actor.log.info(f"Corriendo {len(valid_targets)} busquedas (modo rapido)")
            all_results = await asyncio.to_thread(_run_fast_targets, valid_targets, proxy_urls)

        if include_details:
            Actor.log.info("Trayendo horarios/rating/keywords (1 request extra por empresa)")
            await asyncio.to_thread(_enrich_all, all_results, proxy_urls)

        total_pushed = 0
        for businesses in all_results:
            for b in businesses:
                await Actor.push_data(b.to_dict())
            total_pushed += len(businesses)
        Actor.log.info(f"Total: {total_pushed} empresas guardadas")


if __name__ == "__main__":
    asyncio.run(main())
