from pathlib import Path

from domain.models.perfil_aula import (
    DesgloseDiversidad,
    PerfilAula,
    detectar_posible_dato_personal,
)
from infrastructure.persistence.perfiles_aula_repo import PerfilesAulaRepository
from interface.presets_musica_3eso import aplicar_modo_sin_pantallas


def test_perfil_aula_genera_resumen_anonimizado_y_detecta_neae():
    perfil = PerfilAula(
        id_perfil="3eso_b",
        nombre_grupo="3º ESO B",
        nombre_centro="IES Villa de Madrid",
        num_alumnos=24,
        instrumental_disponible=["Instrumental Orff", "Ukeleles"],
        diversidad=DesgloseDiversidad(
            dea_dislexia=2,
            tdah=1,
            conservatorio_aacc=1,
            alta_diversidad_cultural=True,
        ),
    )

    resumen = perfil.generar_perfil_anonimizado()
    assert "24 alumnos de 3º ESO" in resumen
    assert "2 con DEA/dislexia" in resumen
    assert "1 con TDAH" in resumen
    assert "alta diversidad cultural" in resumen
    assert perfil.diversidad.tiene_neae() is True


def test_detector_privacidad_alerta_datos_personales_y_permite_perfil_agregado():
    assert detectar_posible_dato_personal("28 alumnos; 2 con DEA y 1 de Conservatorio.") == []
    assert len(detectar_posible_dato_personal("Escribir a alumno@gmail.com")) == 1
    assert len(detectar_posible_dato_personal("El alumno Carlos tiene dislexia")) == 1
    assert len(detectar_posible_dato_personal("DNI 12345678A")) == 1


def test_repositorio_perfiles_guarda_lista_y_elimina(tmp_path: Path):
    repo = PerfilesAulaRepository(tmp_path)
    perfil = repo.perfil_por_defecto()

    repo.guardar(perfil)
    cargados = repo.listar()
    assert len(cargados) == 1
    assert cargados[0].nombre_grupo == perfil.nombre_grupo

    assert repo.eliminar(perfil.id_perfil) is True
    assert repo.listar() == []


def test_modo_sin_pantallas_filtra_equipos_digitales_y_anade_instruccion():
    inventario = ["Instrumental Orff", "Equipos corporativos con software de audio"]
    inv_filtrado, tema = aplicar_modo_sin_pantallas(inventario, "Barroco", sin_pantallas=True)

    assert "Equipos corporativos con software de audio" not in inv_filtrado
    assert "Instrumental Orff" in inv_filtrado
    assert "MODO SIN PANTALLAS" in tema