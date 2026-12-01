# nexuscli

CLI de Nexus y SIASE de la UANL. El [README](README.md) tiene los comandos y las guías [de Nexus](docs/api.md) y [de SIASE](docs/siase.md) documentan las interfaces.

## Uso y permisos

- Las consultas normales no requieren confirmación. Usa `--json` para leer resultados. `nexuscli api` es para `Consultar*`; usa `--escribir` solo por petición explícita.
- No entregues, borres, publiques, respondas ni envíes mensajes sin una petición explícita. En SIASE aplica lo mismo a `inscribir` y `liberar`: solo para la AFI que se pidió. Usa `-y` solo después de que el usuario apruebe el resumen concreto.
- Solo contesta una evaluación docente si el usuario dio las respuestas y aprobó el resumen. Las demás encuestas, los trámites y las preguntas personales de SIASE se atienden en la web por el usuario.
- Consulta datos personales solo si el usuario los necesita; en `siase datos`, usa `-s` para limitar la sección. No copies datos, recibos, adeudos ni calificaciones a archivos, commits, issues o mensajes. Credenciales, sesiones y descargas se quedan fuera de Git.
- No uses `--pace off` contra un servidor real.

## Cambios y pruebas

- Centraliza los endpoints de Nexus en `src/nexuscli/nexus.py`. Conserva en SIASE las comprobaciones del historial antes y después de inscribir o liberar una AFI: usan la misma petición.
- Prueba sin red con `uv run --frozen pytest`. Usa `tests/siase_falso.py` para parsers. Cambia los cuerpos fijados en `tests/test_payloads.py` solo si cambió el frontend de Nexus.
- Usa datos ficticios en pruebas, ejemplos y capturas. Las notas privadas por máquina quedan fuera de Git.
- Commits en español, en una línea y sin trailers.
