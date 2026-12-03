"""Exceções do extrator de PDF (reexportadas por `leitor`, onde sempre moraram)."""


class ErroPdf(Exception):
    """PDF ilegível ou fora do que o leitor suporta."""


class ErroCriptografia(ErroPdf):
    """PDF criptografado de um jeito que o leitor não suporta (ou dicionário /Encrypt inválido)."""


class PdfComSenha(ErroCriptografia):
    """O PDF exige senha para abrir: o leitor só tenta a senha de usuário vazia."""
