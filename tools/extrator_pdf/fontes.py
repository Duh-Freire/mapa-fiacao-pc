"""Fontes do PDF: decodificação de texto (ToUnicode, Encoding/Differences, WinAnsi) e larguras de glifo.

Suporta fontes simples (Type1, TrueType, Type3) e Type0/CID com códigos de 1 a 4 bytes (a largura do
código vem de `codespacerange` do ToUnicode ou 2 bytes por padrão). CMaps predefinidos além de
Identity-H/V não são carregados: nesse caso usa 2 bytes e o ToUnicode, se houver.
"""
import re
import unicodedata

from .leitor import Fluxo, Nome, ErroPdf

# ---------------------------------------------------------------- nomes de glifo -> Unicode

_BASICOS = {
    "space": " ", "exclam": "!", "quotedbl": '"', "numbersign": "#", "dollar": "$", "percent": "%",
    "ampersand": "&", "quotesingle": "'", "parenleft": "(", "parenright": ")", "asterisk": "*",
    "plus": "+", "comma": ",", "hyphen": "-", "minus": "−", "period": ".", "slash": "/",
    "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6",
    "seven": "7", "eight": "8", "nine": "9", "colon": ":", "semicolon": ";", "less": "<",
    "equal": "=", "greater": ">", "question": "?", "at": "@", "bracketleft": "[",
    "backslash": "\\", "bracketright": "]", "asciicircum": "^", "underscore": "_", "grave": "`",
    "braceleft": "{", "bar": "|", "braceright": "}", "asciitilde": "~", "bullet": "•",
    "endash": "–", "emdash": "—", "quoteleft": "‘", "quoteright": "’",
    "quotedblleft": "“", "quotedblright": "”", "quotesinglbase": "‚",
    "quotedblbase": "„", "ellipsis": "…", "degree": "°", "multiply": "×",
    "divide": "÷", "copyright": "©", "registered": "®", "trademark": "™",
    "section": "§", "paragraph": "¶", "plusminus": "±", "mu": "µ",
    "germandbls": "ß", "fi": "ﬁ", "fl": "ﬂ", "AE": "Æ", "ae": "æ",
    "OE": "Œ", "oe": "œ", "Oslash": "Ø", "oslash": "ø", "nbspace": " ",
    "periodcentered": "·", "guillemotleft": "«", "guillemotright": "»",
    "exclamdown": "¡", "questiondown": "¿", "cent": "¢", "sterling": "£",
    "yen": "¥", "currency": "¤", "Euro": "€", "ordfeminine": "ª",
    "ordmasculine": "º", "onequarter": "¼", "onehalf": "½", "threequarters": "¾",
    "dagger": "†", "daggerdbl": "‡", "perthousand": "‰", "tilde": "˜",
    "circumflex": "ˆ", "dotlessi": "ı", "Eth": "Ð", "eth": "ð",
    "Thorn": "Þ", "thorn": "þ", "brokenbar": "¦", "logicalnot": "¬",
    "macron": "¯", "acute": "´", "cedilla": "¸", "dieresis": "¨",
}
_ACENTOS = {"acute": "ACUTE", "grave": "GRAVE", "circumflex": "CIRCUMFLEX", "tilde": "TILDE",
            "dieresis": "DIAERESIS", "ring": "RING ABOVE", "cedilla": "CEDILLA", "caron": "CARON",
            "ogonek": "OGONEK", "macron": "MACRON", "breve": "BREVE", "stroke": "STROKE"}
_cache_glifos = {}


def glifo_para_unicode(nome: str) -> str:
    """Nome de glifo (lista Adobe, parcial) para texto. Desconhecido vira U+FFFD."""
    r = _cache_glifos.get(nome)
    if r is not None:
        return r
    r = _resolver_glifo(nome)
    _cache_glifos[nome] = r
    return r


def _resolver_glifo(nome: str) -> str:
    nome = nome.split(".")[0] if nome != ".notdef" else nome
    if len(nome) == 1:
        return nome
    if nome in _BASICOS:
        return _BASICOS[nome]
    m = re.fullmatch(r"uni((?:[0-9A-Fa-f]{4})+)", nome)
    if m:
        h = m.group(1)
        return "".join(chr(int(h[i:i + 4], 16)) for i in range(0, len(h), 4))
    m = re.fullmatch(r"u([0-9A-Fa-f]{4,6})", nome)
    if m:
        return chr(int(m.group(1), 16))
    m = re.fullmatch(r"([A-Za-z])(acute|grave|circumflex|tilde|dieresis|ring|cedilla|caron|ogonek|macron|breve|stroke)", nome)
    if m:
        caso = "CAPITAL" if m.group(1).isupper() else "SMALL"
        try:
            return unicodedata.lookup("LATIN %s LETTER %s WITH %s" % (caso, m.group(1).upper(), _ACENTOS[m.group(2)]))
        except KeyError:
            pass
    if "_" in nome:
        return "".join(glifo_para_unicode(p) for p in nome.split("_"))
    return "�"


# ---------------------------------------------------------------- codificações base

def _tabela_simples(nome_base: str):
    t = []
    for c in range(256):
        if nome_base == "MacRomanEncoding":
            try:
                t.append(bytes([c]).decode("mac_roman"))
            except UnicodeDecodeError:
                t.append("�")
        elif nome_base == "StandardEncoding":
            if c == 0x27:
                t.append("’")
            elif c == 0x60:
                t.append("‘")
            elif 0x20 <= c < 0x7f:
                t.append(chr(c))
            else:
                t.append("�")
        else:  # WinAnsiEncoding e padrão
            try:
                t.append(bytes([c]).decode("cp1252"))
            except UnicodeDecodeError:
                t.append(chr(c) if c >= 0xa0 or c < 0x80 else "�")
    return t


# ---------------------------------------------------------------- CMap (ToUnicode)

_SEC_CODESPACE = re.compile(r"begincodespacerange(.*?)endcodespacerange", re.S)
_SEC_BFCHAR = re.compile(r"beginbfchar(.*?)endbfchar", re.S)
_SEC_BFRANGE = re.compile(r"beginbfrange(.*?)endbfrange", re.S)
_ITENS = re.compile(r"<([0-9A-Fa-f\s]*)>|(\[)|(\])")


def _hex_para_texto(h: str) -> str:
    h = re.sub(r"\s", "", h)
    if len(h) % 4:
        h = h + "0" * (4 - len(h) % 4) if len(h) > 2 else h.rjust(4, "0")
    b = bytes.fromhex(h)
    return b.decode("utf-16-be", errors="replace")


class CMap:
    def __init__(self, texto: str):
        self.mapa = {}                # codigo -> texto
        self.comprimentos = set()     # tamanhos de código (bytes) dos codespaceranges
        for sec in _SEC_CODESPACE.findall(texto):
            for m in re.finditer(r"<([0-9A-Fa-f\s]+)>\s*<([0-9A-Fa-f\s]+)>", sec):
                self.comprimentos.add(len(re.sub(r"\s", "", m.group(1))) // 2)
        for sec in _SEC_BFCHAR.findall(texto):
            itens = [m.group(1) for m in _ITENS.finditer(sec) if m.group(1) is not None]
            for i in range(0, len(itens) - 1, 2):
                self.mapa[int(re.sub(r"\s", "", itens[i]) or "0", 16)] = _hex_para_texto(itens[i + 1])
        for sec in _SEC_BFRANGE.findall(texto):
            toks = []
            for m in _ITENS.finditer(sec):
                toks.append(m.group(1) if m.group(1) is not None else ("[" if m.group(2) else "]"))
            i = 0
            while i + 2 < len(toks):
                lo, hi, alvo = toks[i], toks[i + 1], toks[i + 2]
                if lo in ("[", "]") or hi in ("[", "]"):
                    i += 1
                    continue
                lo_i = int(re.sub(r"\s", "", lo) or "0", 16)
                hi_i = int(re.sub(r"\s", "", hi) or "0", 16)
                if alvo == "[":
                    j, k = i + 3, 0
                    while j < len(toks) and toks[j] != "]":
                        if lo_i + k <= hi_i:
                            self.mapa[lo_i + k] = _hex_para_texto(toks[j])
                        k += 1
                        j += 1
                    i = j + 1
                else:
                    base = _hex_para_texto(alvo)
                    if base:
                        for c in range(lo_i, min(hi_i, lo_i + 65535) + 1):
                            self.mapa[c] = base[:-1] + chr(ord(base[-1]) + (c - lo_i))
                    i += 3


# ---------------------------------------------------------------- fonte

class Glifo:
    __slots__ = ("codigo", "texto", "largura", "espaco")

    def __init__(self, codigo, texto, largura, espaco):
        self.codigo = codigo
        self.texto = texto
        self.largura = largura   # em milésimos de em (largura/1000 × tamanho = avanço)
        self.espaco = espaco     # código de 1 byte igual a 32 (recebe Tw)


class Fonte:
    def __init__(self, doc, dic: dict, nome=""):
        self.doc = doc
        self.nome = nome
        self.dic = dic
        self.subtipo = str(doc.resolver(dic.get("Subtype")) or "")
        self.base = str(doc.resolver(dic.get("BaseFont")) or "")
        self.cid = self.subtipo == "Type0"
        self.avisos = []
        self._aviso_sem_tounicode = False
        self.tounicode = None
        tu = doc.resolver(dic.get("ToUnicode"))
        if isinstance(tu, Fluxo):
            try:
                self.tounicode = CMap(tu.dados().decode("latin-1"))
            except (ErroPdf, ValueError):
                self.avisos.append("ToUnicode ilegível")
        self.comprimento = 1
        self.larguras = {}
        self.largura_padrao = 500.0
        self.escala_larg = 1.0
        self.ascendente = None
        self.altura_caps = None
        self._tabela = None
        if self.cid:
            self._iniciar_cid()
        else:
            self._iniciar_simples()
        desc = doc.dic(dic.get("FontDescriptor"))
        if not desc and self.cid:
            desc = doc.dic(self._descendente.get("FontDescriptor")) if hasattr(self, "_descendente") else {}
        if desc:
            for chave, attr in (("CapHeight", "altura_caps"), ("Ascent", "ascendente")):
                v = doc.resolver(desc.get(chave))
                if isinstance(v, (int, float)) and v > 0:
                    setattr(self, attr, float(v))

    # -- fontes simples
    def _iniciar_simples(self):
        d, doc = self.dic, self.doc
        primeiro = doc.resolver(d.get("FirstChar"))
        larg = doc.resolver(d.get("Widths"))
        desc = doc.dic(d.get("FontDescriptor"))
        falta = doc.resolver(desc.get("MissingWidth")) if desc else None
        if self.subtipo == "Type3":
            fm = doc.resolver(d.get("FontMatrix")) or [0.001, 0, 0, 0.001, 0, 0]
            self.escala_larg = float(doc.resolver(fm[0])) * 1000.0
            self.largura_padrao = 0.0
        else:
            self.largura_padrao = float(falta) if isinstance(falta, (int, float)) and falta > 0 else 500.0
        if isinstance(larg, list) and isinstance(primeiro, int):
            for i, w in enumerate(larg):
                w = doc.resolver(w)
                if isinstance(w, (int, float)):
                    self.larguras[primeiro + i] = float(w) * self.escala_larg
        enc = doc.resolver(d.get("Encoding"))
        base = "WinAnsiEncoding"
        dif = {}
        if isinstance(enc, Nome) or isinstance(enc, str):
            base = str(enc)
        elif isinstance(enc, dict):
            b = doc.resolver(enc.get("BaseEncoding"))
            if b:
                base = str(b)
            elif "Symbol" in self.base or "Dingbats" in self.base:
                base = "StandardEncoding"
            lista = doc.resolver(enc.get("Differences")) or []
            codigo = 0
            for item in lista:
                item = doc.resolver(item)
                if isinstance(item, (int, float)):
                    codigo = int(item)
                elif isinstance(item, str):
                    dif[codigo] = glifo_para_unicode(str(item))
                    codigo += 1
        tabela = _tabela_simples(base)
        for c, t in dif.items():
            if 0 <= c < 256:
                tabela[c] = t
        self._tabela = tabela
        self.comprimento = 1

    # -- fontes Type0
    def _iniciar_cid(self):
        d, doc = self.dic, self.doc
        enc = doc.resolver(d.get("Encoding"))
        if isinstance(enc, Fluxo):
            # CMap embutido: lê o codespacerange
            try:
                cm = CMap(enc.dados().decode("latin-1"))
                if cm.comprimentos:
                    self.comprimento = max(cm.comprimentos)
                else:
                    self.comprimento = 2
            except (ErroPdf, ValueError):
                self.comprimento = 2
        else:
            self.comprimento = 2
            if isinstance(enc, str) and not enc.startswith("Identity"):
                self.avisos.append("CMap predefinido %s tratado como 2 bytes" % enc)
        if self.tounicode is not None and self.tounicode.comprimentos and not isinstance(enc, Fluxo):
            if len(self.tounicode.comprimentos) == 1:
                self.comprimento = next(iter(self.tounicode.comprimentos))
        desc = doc.resolver(d.get("DescendantFonts"))
        desc = doc.dic(desc[0]) if isinstance(desc, list) and desc else {}
        self._descendente = desc
        dw = doc.resolver(desc.get("DW"))
        self.largura_padrao = float(dw) if isinstance(dw, (int, float)) else 1000.0
        w = doc.resolver(desc.get("W")) or []
        i = 0
        while i < len(w):
            c1 = doc.resolver(w[i])
            if i + 1 >= len(w):
                break
            seg = doc.resolver(w[i + 1])
            if isinstance(seg, list):
                for k, v in enumerate(seg):
                    v = doc.resolver(v)
                    if isinstance(v, (int, float)):
                        self.larguras[int(c1) + k] = float(v)
                i += 2
            else:
                if i + 2 >= len(w):
                    break
                v = doc.resolver(w[i + 2])
                if isinstance(v, (int, float)) and isinstance(seg, (int, float)):
                    for c in range(int(c1), min(int(seg), int(c1) + 65535) + 1):
                        self.larguras[c] = float(v)
                i += 3

    # -- decodificação
    def decodificar(self, dados: bytes):
        saida = []
        n = self.comprimento
        tu = self.tounicode.mapa if self.tounicode else None
        if n == 1:
            tabela = self._tabela
            for c in dados:
                if tu is not None and c in tu:
                    t = tu[c]
                elif tabela is not None:
                    t = tabela[c]
                else:
                    t = chr(c)
                saida.append(Glifo(c, t, self.larguras.get(c, self.largura_padrao), c == 32))
        else:
            for i in range(0, len(dados) - n + 1, n):
                c = int.from_bytes(dados[i:i + n], "big")
                if tu is not None and c in tu:
                    t = tu[c]
                elif tu is None and n == 2:
                    t = chr(c) if 0x20 <= c < 0xD800 else "�"
                    if not self._aviso_sem_tounicode:
                        self._aviso_sem_tounicode = True
                        self.avisos.append("sem ToUnicode: texto pode estar errado")
                else:
                    t = "�"
                saida.append(Glifo(c, t, self.larguras.get(c, self.largura_padrao), False))
        return saida
