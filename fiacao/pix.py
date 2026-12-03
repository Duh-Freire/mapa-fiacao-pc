"""Pix "copia e cola" estático (BR Code, padrão EMV do Banco Central), sem valor fixo: quem paga escolhe o valor.

Campos (Manual de Padrões para Iniciação do Pix, BR Code):
00 versão "01" · 26 conta (00 "br.gov.bcb.pix", 01 chave) · 52 "0000" · 53 "986" (real) · 58 "BR" ·
59 nome do recebedor (até 25) · 60 cidade (até 15) · 62/05 identificador "***" · 63 CRC16-CCITT (0xFFFF, 0x1021).
O app do banco de quem paga mostra o nome cadastrado da chave antes de confirmar; os campos 59 e 60 são só rótulo.
"""
import unicodedata

GUI_PIX = "br.gov.bcb.pix"


def _campo(ident: str, valor: str) -> str:
    if len(valor) > 99:
        raise ValueError(f"campo {ident} com {len(valor)} caracteres (máximo 99)")
    return f"{ident}{len(valor):02d}{valor}"


def crc16(texto: str) -> str:
    crc = 0xFFFF
    for byte in texto.encode("utf-8"):
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else (crc << 1)
            crc &= 0xFFFF
    return f"{crc:04X}"


def _limpo(texto: str, maximo: int) -> str:
    """Sem acento e só ASCII imprimível (os leitores de QR dos bancos esperam isso), cortado no máximo do campo."""
    sem = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")
    sem = "".join(c for c in sem if 32 <= ord(c) < 127).strip()
    return sem[:maximo].strip()


def copia_e_cola(chave: str, nome: str, cidade: str, txid: str = "***") -> str:
    nome, cidade = _limpo(nome, 25), _limpo(cidade, 15)
    if not chave or not nome or not cidade:
        raise ValueError("chave, nome e cidade são obrigatórios no BR Code")
    corpo = (_campo("00", "01")
             + _campo("26", _campo("00", GUI_PIX) + _campo("01", chave))
             + _campo("52", "0000") + _campo("53", "986") + _campo("58", "BR")
             + _campo("59", nome) + _campo("60", cidade)
             + _campo("62", _campo("05", txid))
             + "6304")
    return corpo + crc16(corpo)


def campos(payload: str) -> dict[str, str]:
    """Lê o primeiro nível do BR Code (para teste e conferência)."""
    out, i = {}, 0
    while i < len(payload):
        ident, n = payload[i:i + 2], int(payload[i + 2:i + 4])
        out[ident] = payload[i + 4:i + 4 + n]
        i += 4 + n
    return out


def valido(payload: str) -> bool:
    return len(payload) > 8 and payload[-8:-4] == "6304" and crc16(payload[:-4]) == payload[-4:]
