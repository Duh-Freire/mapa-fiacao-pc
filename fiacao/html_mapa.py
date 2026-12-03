"""Mantido por compatibilidade: o mapa em HTML agora vem do motor de layout (`fiacao/layout/pagina.py`).

`gerar(build)` devolve a página completa (tela + folhas A3); `gerar_com_info(build)` devolve também o formato usado
em cada desenho e os defeitos da camada rápida do verificador.
"""

from .layout.pagina import Resultado, gerar, gerar_com_info  # noqa: F401

__all__ = ["gerar", "gerar_com_info", "Resultado"]
