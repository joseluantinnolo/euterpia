from pathlib import Path

import pytest

from infrastructure.ingestion.pdf_rag_adapter import LocalPdfRagAdapter


def test_rag_recupera_fragmentos_relevantes_de_musica_3eso():
    rag = LocalPdfRagAdapter(tamano_chunk=250, solapamiento=40)

    rag.indexar_texto(
        "En el Barroco musical destaca el bajo continuo, la teoría de los afectos y compositores "
        "como Antonio Vivaldi, Barbara Strozzi y Johann Sebastian Bach.",
        fuente="temario_3eso.pdf",
        pagina=12,
    )
    rag.indexar_texto(
        "La música en el cine utiliza el leitmotiv para asociar temas musicales a personajes y "
        "los efectos Foley para reforzar la narrativa audiovisual en directo o en estudio.",
        fuente="temario_3eso.pdf",
        pagina=45,
    )

    res_barroco = rag.buscar("teoría de los afectos bajo continuo Barroco", top_k=1)
    assert len(res_barroco) == 1
    assert res_barroco[0].pagina == 12
    assert "Vivaldi" in res_barroco[0].texto

    res_cine = rag.buscar("leitmotiv efectos Foley cine audiovisual", top_k=1)
    assert len(res_cine) == 1
    assert res_cine[0].pagina == 45
    assert "Foley" in res_cine[0].texto


def test_rag_falla_si_pdf_no_existe():
    rag = LocalPdfRagAdapter()
    with pytest.raises(FileNotFoundError):
        rag.indexar_pdf(Path("data/no_existe.pdf"))


def test_rag_valida_parametros_solapamiento():
    with pytest.raises(ValueError, match="solapamiento"):
        LocalPdfRagAdapter(tamano_chunk=100, solapamiento=100)