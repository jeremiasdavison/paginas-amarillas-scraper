from dataclasses import dataclass


@dataclass(frozen=True)
class Segment:
    rubro: str
    description: str
    # Keywords sent to the directory. Each one is a separate search.
    keywords: tuple[str, ...]
    # Folded terms that must show up in a sentence before we treat it as a
    # real, citable reason this company fits the segment.
    fit_terms: tuple[str, ...]


SEGMENTS: dict[str, Segment] = {
    "agencias_marketing": Segment(
        rubro="agencias_marketing",
        description="Agencias chicas o medianas de publicidad, medios o marketing. Se descartan las que venden desarrollo, software o IA.",
        keywords=(
            "agencia de publicidad",
            "publicidad",
            "marketing promocional",
            "agencias de marketing",
            "marketing digital",
            "agencia de medios",
        ),
        fit_terms=(
            "campana", "pauta", "publicidad", "branding", "redes", "medios",
            "contenido", "aviso", "comercial", "evento", "promocion", "marca",
            "clientes", "pieza", "comunicacion",
        ),
    ),
    "logistica": Segment(
        rubro="logistica",
        description="Logistica, depositos, courier, envios y operadores chicos. Sin 3PL multinacionales.",
        keywords=(
            "transporte de cargas",
            "logistica",
            "courier",
            "mensajeria",
            "fletes",
            "distribucion",
        ),
        fit_terms=(
            "deposito", "almacen", "flota", "carga", "envio", "distribucion",
            "reparto", "camion", "logistica", "flete", "picking", "stock",
            "entrega", "metro", "m2", "pallet", "ultima milla", "deposito",
        ),
    ),
    "pymes": Segment(
        rubro="pymes",
        description="Pymes con trabajo operativo repetitivo: distribuidoras, importadores, clinicas y servicios con turnos, presupuestos o facturas.",
        keywords=(
            "distribuidora",
            "mayorista",
            "importadora",
            "clinica",
            "centro medico",
            "clinica odontologica",
        ),
        fit_terms=(
            "distribucion", "mayorista", "catalogo", "stock", "turno",
            "paciente", "consultorio", "presupuesto", "factura", "pedido",
            "importacion", "sucursal", "especialidad", "obra social",
            "repuesto", "atencion", "laboratorio", "odontolog",
        ),
    ),
}


def resolve_segment(rubro: str) -> Segment:
    key = (rubro or "").strip()
    if key in SEGMENTS:
        return SEGMENTS[key]
    # A raw directory keyword still runs, tagged with the text the user passed.
    folded = key
    return Segment(
        rubro=folded,
        description=f"Busqueda literal en el directorio: {folded}",
        keywords=(folded,),
        fit_terms=("servicio", "empresa", "cliente", "ano", "atencion"),
    )
