INVENTARIO_BASE_MUSICA: list[str] = [
    "Instrumental Orff",
    "Pequeña percusión",
    "Flautas dulces soprano",
    "Ukeleles",
    "Teclado eléctrico del aula",
    "Percusión corporal",
    "Equipos corporativos con software de audio",
    "Pizarra digital corporativa",
    "Equipo de sonido del aula",
]

RECURSOS_DIGITALES_ALUMNADO: set[str] = {
    "Equipos corporativos con software de audio",
}

ATAJOS_TEMARIO_3ESO: dict[str, str] = {
    "Personalizado (escribir desde cero)": "",
    "Tema 1 · Edad Media (Canto gregoriano y trovadores)": (
        "Diseñar una Situación de Aprendizaje sobre la música en la Edad Media "
        "(monodia religiosa, canto gregoriano, trovadores, juglares y origen de la polifonía). "
        "Referentes: Cantigas de Santa María de Alfonso X el Sabio y danzas medievales. "
        "Reto práctico viable en 50 minutos."
    ),
    "Tema 2 · Renacimiento (Polifonía y patrimonio español)": (
        "Diseñar una Situación de Aprendizaje sobre el Renacimiento musical (humanismo, "
        "polifonía vocal religiosa y profana, villancicos, romances y danzas de corte). "
        "Referentes: Juan del Encina (Más vale trocar), Tomás Luis de Victoria y pavanas/gallardas."
    ),
    "Tema 3 · Barroco (Afectos, contrastes y orquesta)": (
        "Diseñar una Situación de Aprendizaje sobre el Barroco musical (Teoría de los Afectos, "
        "bajo continuo, contrastes dinámicos y nacimiento de la orquesta). Referentes: "
        "Canon en Re mayor de Pachelbel, Minueto de los Reales Fuegos Artificiales de Händel, "
        "Vivaldi y la compositora Barbara Strozzi."
    ),
    "Tema 4 · Clasicismo (Equilibrio, forma sonata y ópera)": (
        "Diseñar una Situación de Aprendizaje sobre el Clasicismo musical (melodía acompañada, "
        "forma sonata, sinfonía y claridad estructural). Referentes: W. A. Mozart, J. Haydn, "
        "L. van Beethoven y la música instrumental/zarzuela en España."
    ),
    "Tema 5 · Romanticismo y Nacionalismos (Chopin, Liszt, Wagner, Albéniz)": (
        "Diseñar una Situación de Aprendizaje sobre el Romanticismo musical (expresión de "
        "sentimientos, música programática y leitmotiv, nacionalismos europeos y español, y "
        "zarzuela romántica madrileña). Referentes: Wagner (La cabalgata de las Valquirias), "
        "Chopin (Polonesas/Mazurcas), Liszt (Rapsodias húngaras), Albéniz (El Corpus en Sevilla / "
        "La Tarara) y Federico Chueca."
    ),
    "Tema 6 · Siglo XX y Vanguardias (Impresionismo y experimentación)": (
        "Diseñar una Situación de Aprendizaje sobre la música del siglo XX (Impresionismo, "
        "Expresionismo, música concreta y exploración tímbrica no convencional). Referentes: "
        "Debussy, Ravel, John Cage y paisajes sonoros en el aula."
    ),
}


def aplicar_modo_sin_pantallas(
    instrumental: list[str],
    idea_o_tema: str,
    sin_pantallas: bool,
) -> tuple[list[str], str]:
    """Aplica el enfoque 'Papel primero / 100% acústico' (art. 4.7 Decreto 64/2025)."""
    if not sin_pantallas:
        return instrumental, idea_o_tema

    filtrado = [item for item in instrumental if item not in RECURSOS_DIGITALES_ALUMNADO]
    if not filtrado:
        filtrado = ["Percusión corporal", "Pequeña percusión"]

    instruccion = (
        "\n\n[MODO SIN PANTALLAS / PAPEL PRIMERO]: Priorizar práctica acústica, vocal, "
        "instrumental y trabajo en papel. No emplear ordenadores ni software de audio por parte "
        "del alumnado; el producto final debe ser una interpretación acústica en directo."
    )
    return filtrado, f"{idea_o_tema.strip()}{instruccion}"