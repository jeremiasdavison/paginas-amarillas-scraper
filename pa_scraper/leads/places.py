from .textutil import fold


# City aliases so `--ciudad "buenos aires"` works without a provincia flag.
# The values are the (ciudad, provincia) pair Páginas Amarillas expects.
CITY_ALIASES: dict[str, tuple[str, str]] = {
    "buenos aires": ("Ciudad de Buenos Aires", "Buenos Aires"),
    "caba": ("Ciudad de Buenos Aires", "Buenos Aires"),
    "capital federal": ("Ciudad de Buenos Aires", "Buenos Aires"),
    "ciudad de buenos aires": ("Ciudad de Buenos Aires", "Buenos Aires"),
    "rosario": ("Rosario", "Santa Fe"),
    "cordoba": ("Córdoba", "Córdoba"),
    "mendoza": ("Mendoza", "Mendoza"),
    "la plata": ("La Plata", "Buenos Aires"),
    "mar del plata": ("Mar del Plata", "Buenos Aires"),
    "quilmes": ("Quilmes", "Buenos Aires"),
    "pilar": ("Pilar", "Buenos Aires"),
}


def resolve_places(ciudad: str | None, provincia: str | None, lugares: list[str] | None) -> list[tuple[str, str]]:
    places: list[tuple[str, str]] = []
    if ciudad:
        if provincia:
            places.append((ciudad.strip(), provincia.strip()))
        else:
            alias = CITY_ALIASES.get(fold(ciudad))
            if alias is None:
                known = ", ".join(sorted(CITY_ALIASES))
                raise ValueError(
                    f'Falta --provincia para "{ciudad}". Alias sin provincia: {known}'
                )
            places.append(alias)
    for raw in lugares or []:
        if "," not in raw:
            raise ValueError(f'--lugar tiene que ser "Ciudad,Provincia", recibido: {raw}')
        city, prov = raw.split(",", 1)
        city, prov = city.strip(), prov.strip()
        if not city or not prov:
            raise ValueError(f'--lugar tiene que ser "Ciudad,Provincia", recibido: {raw}')
        places.append((city, prov))
    if not places:
        raise ValueError("Indicá --ciudad o al menos un --lugar")
    unique: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for pair in places:
        if pair not in seen:
            seen.add(pair)
            unique.append(pair)
    return unique


def in_search_area(localidad: str, ciudad: str, provincia: str) -> bool:
    """Keep a hit when its locality is in the searched city or province.

    CABA / Buenos Aires also keeps GBA (AMBA): any locality in Buenos Aires.
    An empty locality is kept — the directory sometimes omits it, and dropping
    the row would hide a company we cannot place rather than a wrong city.
    """
    loc = fold(localidad or "")
    if not loc:
        return True
    city = fold(ciudad)
    prov = fold(provincia)
    if city in {"buenos aires", "ciudad de buenos aires", "caba", "capital federal"}:
        return "buenos aires" in loc
    if city and city in loc:
        return True
    if prov and prov in loc:
        return True
    return False
