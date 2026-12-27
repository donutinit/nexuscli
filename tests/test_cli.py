"""El CLI de Nexus de punta a punta contra el servidor falso."""

import io
import json
import sys
from datetime import datetime

import httpx
import pytest

from nexuscli import cli, texto
from nexuscli.client import NexusError
from nexuscli.store import Visto

CURSO = {"CursoId": 100001, "Nombre": "Semiótica de la imagen | AGO26 | 201", "FechaFin": "2027-06-18T23:59:00"}


def _tarea(**kw):
    return {"TipoElementoId": 1, "ElementoId": 5001, "EtapaId": 10, "Posicion": 1, "Nombre": "Ensayo", "Valor": 5.0,
            "FechaInicio": "2026-10-01T00:00:00", "FechaFin": "2026-10-20T23:59:00", "EnEquipo": False, **kw}


@pytest.fixture
def nexus(fake, client, monkeypatch, tmp_path):
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "conf"))
    monkeypatch.setattr(texto, "ahora", lambda: datetime(2026, 10, 8, 10, 30))

    def cliente(pacer=None, verbose=False):
        client.verbose = verbose
        return client

    monkeypatch.setattr(cli, "Client", cliente)
    fake.on("Curso/ConsultarCarpetaCursos", {"Carpetas": [{"Cursos": [CURSO]}],
                                             "Paginacion": {"RegistrosPagina": 10, "RegistrosTotales": 1}})
    fake.on("Estructura/ConsultarEstructura", {"Estructura": {"Etapas": [{"EtapaId": 10, "Posicion": 1}]}})
    fake.on("Portafolio/ConsultarPortafolio", {"ElementosEvaluables": [_tarea()]})
    fake.on("Aviso/ConsultarAvisos", {"Avisos": []})
    return fake


def test_api_con_cuerpo_y_json(nexus, capsys):
    nexus.on("Curso/ConsultarDetalleCurso", {"Curso": {"CursoId": 100001}})
    cli.main(["api", "Curso/ConsultarDetalleCurso", '{"CursoId": 100001}', "--json"])
    assert json.loads(capsys.readouterr().out) == {"Curso": {"CursoId": 100001}}
    assert json.loads(nexus.calls("Curso/ConsultarDetalleCurso")[0].content) == {"CursoId": 100001}


def test_verbose_no_ensucia_el_json(nexus, capsys):
    cli.main(["tareas", "--json", "-v"])
    salida = capsys.readouterr()
    assert json.loads(salida.out)[0]["id"] == 5001
    assert "POST Portafolio/ConsultarPortafolio" in salida.err


def test_tarea_sin_valor_ni_fechas(nexus, capsys, monkeypatch):
    nexus.on("Portafolio/ConsultarPortafolio", {"ElementosEvaluables": [
        _tarea(Valor=None, FechaInicio=None, FechaFin=None, Calificacion={"Valor": 90})]})
    nexus.on("Estructura/ConsultarDetalleEvidencia", {"Evidencia": {}})
    monkeypatch.setattr(texto, "ahora", lambda: datetime(2028, 2, 29, 10, 0))  # 9999 no es bisiesto
    for comando in (["tareas"], ["tarea", "1.1"], ["calificaciones"], ["novedades", "--sin-foro", "--todo"]):
        cli.main(comando)
        assert "Ensayo" in capsys.readouterr().out


def test_con_json_el_resumen_va_a_stderr_antes_de_confirmar(nexus, capsys, archivo, monkeypatch):
    with pytest.raises(SystemExit, match="Revisa el resumen de arriba"):
        cli.main(["entregar", "1.1", str(archivo), "--json"])
    salida = capsys.readouterr()
    assert salida.out == ""
    assert "Tarea:  1.1 Ensayo" in salida.err and f"Sube:   {archivo.name}" in salida.err
    assert not nexus.calls("Tarea/ActualizarEntregaDocumento")

    nexus.on("Tarea/ActualizarEntregaDocumento", {"Entrega": {"EntregaId": 1}})
    nexus.on("Tarea/ConsultarEntregas", {"Entregas": [{"EntregaId": 1}]})
    cli.main(["entregar", "1.1", str(archivo), "--json", "-y"])
    salida = capsys.readouterr()
    assert json.loads(salida.out)["entregas"] == [{"EntregaId": 1}] and salida.err == ""

    class Terminal(io.StringIO):
        def isatty(self):
            return True

    monkeypatch.setattr(sys, "stdin", Terminal("s\n"))  # `nexuscli entregar ... --json | jq`
    cli.main(["entregar", "1.1", str(archivo), "--json"])
    salida = capsys.readouterr()
    assert json.loads(salida.out)["entregas"] == [{"EntregaId": 1}]
    assert "Tarea:  1.1 Ensayo" in salida.err and "¿Entregar? El profesor lo verá en Nexus. [s/N]" in salida.err


def test_entrega_hecha_aunque_falle_la_comprobacion(nexus, capsys, archivo):
    """Si parece que falló, se repite y queda una entrega doble."""
    def sin_red(_req):
        raise httpx.ReadTimeout("tardó demasiado")

    nexus.on("Tarea/ActualizarEntregaDocumento", {"Entrega": {"EntregaId": 1}})
    nexus.on("Tarea/ConsultarEntregas", sin_red)
    cli.main(["entregar", "1.1", str(archivo), "-y"])
    salida = capsys.readouterr()
    assert "Nexus aceptó la entrega" in salida.err and "antes de repetir" in salida.err
    assert len(nexus.calls("Tarea/ActualizarEntregaDocumento")) == 1


def test_entrega_a_medias_dice_que_ya_se_subio(nexus, capsys, archivo, tmp_path):
    otro = tmp_path / "anexo.pdf"
    otro.write_bytes(b"%PDF anexo")
    respuestas = iter([{"Entrega": {"EntregaId": 1}}, {"Code": 1001, "Message": "No se pudo"}])
    nexus.on("Tarea/ActualizarEntregaDocumento", lambda _req: httpx.Response(200, json=next(respuestas)))
    with pytest.raises(SystemExit):
        cli.main(["entregar", "1.1", str(archivo), str(otro), "-y", "--json"])
    err = capsys.readouterr().err
    assert f"Ya se entregó: {archivo.name}" in err and "No se pudo" in err


def test_novedades_no_se_pierden_si_siase_falla(nexus, client, capsys, monkeypatch):
    from nexuscli import cli_siase
    from nexuscli.siase import SiaseError

    cli.main(["novedades", "--sin-foro"])  # la primera vez solo registra
    nexus.on("Portafolio/ConsultarPortafolio", {"ElementosEvaluables": [_tarea(Calificacion={"Valor": 90})]})

    def caido(_nx, _visto):
        raise SiaseError("error de red con SIASE")

    monkeypatch.setattr(cli_siase, "novedades_siase", caido)
    with pytest.raises(SystemExit):
        cli.main(["novedades", "--sin-foro", "--siase"])
    capsys.readouterr()
    cli.main(["novedades", "--sin-foro"])
    assert "[calificación]" in capsys.readouterr().out
    visto = Visto(client.state / "visto.db")
    assert not visto.vacio()
    visto.close()


def test_descarga_cortada_no_deja_parcial(client, fake, tmp_path):
    class Corte(httpx.SyncByteStream):
        def __iter__(self):
            yield b"%PDF"
            raise httpx.ReadError("conexión cortada")

    fake.on("plataformanexus.uanl.mx/", lambda _req: httpx.Response(200, stream=Corte()))
    with pytest.raises(NexusError, match="conexión cortada"):
        client.descargar("Contenedores F/1/guia.pdf", tmp_path / "bajadas" / "guia.pdf")
    assert list((tmp_path / "bajadas").iterdir()) == []
