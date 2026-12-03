"""Leitor de PDF só com a biblioteca padrão.

Cobre o que os manuais de placa-mãe usam: tabela xref clássica e xref stream, fluxos de objetos
(`/ObjStm`), atualizações incrementais (`/Prev`) e PDF híbrido (`/XRefStm`), filtros Flate (com
predictor PNG/TIFF), ASCIIHex, ASCII85 e RunLength, árvore de páginas com atributos herdados
(`/Resources`, `/MediaBox`, `/Rotate`) e conteúdo em array.

Se a tabela xref estiver quebrada, o documento é reconstruído varrendo os "N G obj" do arquivo.

PDF criptografado (Standard Security Handler: RC4 40-128, AES-128 e AES-256, R2 a R6) abre com a senha de usuário
vazia (ver `cripto`): as strings de cada objeto são decifradas quando o objeto é lido e os fluxos só quando seus
dados são pedidos (`Fluxo.dados`), de modo que o que a página não usa nunca é decifrado. Senha exigida levanta
`PdfComSenha`. Não suporta o filtro LZW (levanta `ErroPdf` com mensagem clara).
"""
import re
import zlib
from collections import namedtuple

from . import cripto
from .erros import ErroCriptografia, ErroPdf, PdfComSenha  # noqa: F401  (reexportados)

ESPACOS = b" \t\r\n\x0c\x00"
_FIM_TOKEN = re.compile(rb"[\s\x00()<>\[\]{}/%]")


class Nome(str):
    """Nome PDF (`/Foo`): é um str sem a barra, mas distinguível de texto."""
    __slots__ = ()


Ref = namedtuple("Ref", "num ger")


class Fluxo:
    """Objeto stream: dicionário + bytes brutos; `dados()` aplica os filtros."""
    __slots__ = ("dic", "bruto", "doc", "ident", "_dec")

    def __init__(self, dic, bruto, doc=None, ident=None):
        self.dic = dic
        self.bruto = bruto        # bytes como estão no arquivo (cifrados, se o PDF for criptografado)
        self.doc = doc
        self.ident = ident        # (num, ger) do objeto indireto, para a chave por objeto
        self._dec = None

    def dados(self) -> bytes:
        if self._dec is None:
            bruto = self.bruto
            if self.doc is not None and self.ident is not None and self.doc.cripto is not None:
                bruto = self.doc.decifrar_fluxo(self)
            self._dec = decodificar_fluxo(self.dic, bruto, self.doc)
        return self._dec

    def get(self, chave, padrao=None):
        v = self.dic.get(chave, padrao)
        return self.doc.resolver(v) if self.doc else v


# ---------------------------------------------------------------- filtros

def _predictor(dados: bytes, parms: dict) -> bytes:
    pred = int(parms.get("Predictor", 1) or 1)
    if pred <= 1:
        return dados
    cores = int(parms.get("Colors", 1) or 1)
    bpc = int(parms.get("BitsPerComponent", 8) or 8)
    colunas = int(parms.get("Columns", 1) or 1)
    bpp = max(1, cores * bpc // 8)
    linha = (cores * bpc * colunas + 7) // 8
    if pred == 2:  # TIFF (só 8 bits)
        if bpc != 8:
            raise ErroPdf("predictor TIFF com %d bits não suportado" % bpc)
        saida = bytearray(dados)
        for ini in range(0, len(saida) - linha + 1, linha):
            for i in range(ini + bpp, ini + linha):
                saida[i] = (saida[i] + saida[i - bpp]) & 255
        return bytes(saida)
    saida = bytearray()
    anterior = bytearray(linha)
    passo = linha + 1
    for ini in range(0, len(dados) - passo + 1, passo):
        tipo = dados[ini]
        atual = bytearray(dados[ini + 1:ini + passo])
        if tipo == 1:
            for i in range(bpp, linha):
                atual[i] = (atual[i] + atual[i - bpp]) & 255
        elif tipo == 2:
            for i in range(linha):
                atual[i] = (atual[i] + anterior[i]) & 255
        elif tipo == 3:
            for i in range(linha):
                esq = atual[i - bpp] if i >= bpp else 0
                atual[i] = (atual[i] + ((esq + anterior[i]) >> 1)) & 255
        elif tipo == 4:
            for i in range(linha):
                a = atual[i - bpp] if i >= bpp else 0
                b = anterior[i]
                c = anterior[i - bpp] if i >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                atual[i] = (atual[i] + pr) & 255
        saida += atual
        anterior = atual
    return bytes(saida)


def _flate(dados: bytes) -> bytes:
    d = zlib.decompressobj()
    try:
        return d.decompress(dados)
    except zlib.error:
        # fluxo truncado ou com lixo no fim: aproveita o que der
        d = zlib.decompressobj()
        saida = bytearray()
        try:
            for i in range(0, len(dados), 256):
                saida += d.decompress(dados[i:i + 256])
        except zlib.error:
            pass
        if not saida:
            raise ErroPdf("fluxo Flate corrompido")
        return bytes(saida)


def _ascii85(dados: bytes) -> bytes:
    import base64
    dados = dados.strip()
    if dados.startswith(b"<~"):
        dados = dados[2:]
    fim = dados.find(b"~>")
    if fim >= 0:
        dados = dados[:fim]
    return base64.a85decode(dados, ignorechars=b" \t\n\r\x0b\x0c\x00")


def _runlength(dados: bytes) -> bytes:
    saida, i = bytearray(), 0
    while i < len(dados):
        n = dados[i]
        if n == 128:
            break
        if n < 128:
            saida += dados[i + 1:i + 2 + n]
            i += 2 + n
        else:
            saida += dados[i + 1:i + 2] * (257 - n)
            i += 2
    return bytes(saida)


def decodificar_fluxo(dic: dict, bruto: bytes, doc=None) -> bytes:
    res = doc.resolver if doc else (lambda x: x)
    filtros = res(dic.get("Filter", dic.get("F")))
    if filtros is None:
        return bruto
    if not isinstance(filtros, list):
        filtros = [filtros]
    parms = res(dic.get("DecodeParms", dic.get("DP")))
    if not isinstance(parms, list):
        parms = [parms] * len(filtros)
    dados = bruto
    for f, p in zip(filtros, parms):
        f = res(f)
        p = res(p) or {}
        p = {k: res(v) for k, v in p.items()} if isinstance(p, dict) else {}
        if f in ("FlateDecode", "Fl"):
            dados = _predictor(_flate(dados), p)
        elif f in ("ASCIIHexDecode", "AHx"):
            limpo = re.sub(rb"[^0-9A-Fa-f]", b"", dados.split(b">")[0])
            dados = bytes.fromhex((limpo + b"0" * (len(limpo) % 2)).decode())
        elif f in ("ASCII85Decode", "A85"):
            dados = _ascii85(dados)
        elif f in ("RunLengthDecode", "RL"):
            dados = _runlength(dados)
        elif f == "Crypt":
            continue      # a decifragem (ou /Identity) já foi resolvida em `Documento.decifrar_fluxo`
        elif f in ("DCTDecode", "DCT", "JPXDecode", "CCITTFaxDecode", "JBIG2Decode"):
            return dados  # imagem: o conteúdo não é interpretado aqui
        else:
            raise ErroPdf("filtro não suportado: %s" % f)
    return dados


# ---------------------------------------------------------------- analisador de objetos

_NUM = re.compile(rb"[-+]?(?:\d+\.?\d*|\.\d+)$")
_REF = re.compile(rb"[ \t\r\n\x0c\x00]+(\d+)[ \t\r\n\x0c\x00]+R(?![A-Za-z0-9])")
_ESC = {ord("n"): 10, ord("r"): 13, ord("t"): 9, ord("b"): 8, ord("f"): 12,
        ord("("): 40, ord(")"): 41, ord("\\"): 92}


def decodificar_nome(bruto: bytes) -> Nome:
    if b"#" in bruto:
        bruto = re.sub(rb"#([0-9A-Fa-f]{2})", lambda m: bytes([int(m.group(1), 16)]), bruto)
    return Nome(bruto.decode("latin-1"))


class Analisador:
    """Lê objetos PDF (números, nomes, strings, listas, dicionários, referências, streams)."""

    def __init__(self, dados: bytes, pos=0, doc=None):
        self.d = dados
        self.pos = pos
        self.doc = doc

    def pular(self):
        d, n = self.d, len(self.d)
        p = self.pos
        while p < n:
            c = d[p]
            if c in ESPACOS:
                p += 1
            elif c == 0x25:  # %
                while p < n and d[p] not in b"\r\n":
                    p += 1
            else:
                break
        self.pos = p

    def token(self) -> bytes:
        self.pular()
        m = _FIM_TOKEN.search(self.d, self.pos)
        fim = m.start() if m else len(self.d)
        if fim == self.pos:
            fim += 1
        t = self.d[self.pos:fim]
        self.pos = fim
        return t

    def objeto(self):
        self.pular()
        d = self.d
        if self.pos >= len(d):
            raise ErroPdf("fim inesperado")
        c = d[self.pos]
        if c == 0x2F:  # /
            self.pos += 1
            m = _FIM_TOKEN.search(d, self.pos)
            fim = m.start() if m else len(d)
            nome = decodificar_nome(d[self.pos:fim])
            self.pos = fim
            return nome
        if c == 0x28:  # (
            return self._string_literal()
        if c == 0x3C:  # <
            if d[self.pos:self.pos + 2] == b"<<":
                self.pos += 2
                return self._dicionario()
            fim = d.index(b">", self.pos)
            hexa = re.sub(rb"[^0-9A-Fa-f]", b"", d[self.pos + 1:fim])
            self.pos = fim + 1
            if len(hexa) % 2:
                hexa += b"0"
            return bytes.fromhex(hexa.decode())
        if c == 0x5B:  # [
            self.pos += 1
            lista = []
            while True:
                self.pular()
                if self.pos >= len(d):
                    raise ErroPdf("lista sem fim")
                if d[self.pos] == 0x5D:
                    self.pos += 1
                    return lista
                lista.append(self.objeto())
        t = self.token()
        if _NUM.match(t):
            if b"." not in t:
                n = int(t)
                if n >= 0:
                    m = _REF.match(d, self.pos)
                    if m:
                        self.pos = m.end()
                        return Ref(n, int(m.group(1)))
                return n
            return float(t)
        if t == b"true":
            return True
        if t == b"false":
            return False
        if t == b"null":
            return None
        return t  # palavra-chave (obj, endobj, stream, R, ...)

    def _string_literal(self) -> bytes:
        d = self.d
        p = self.pos + 1
        prof = 1
        saida = bytearray()
        n = len(d)
        while p < n:
            c = d[p]
            if c == 0x5C:  # \
                p += 1
                if p >= n:
                    break
                e = d[p]
                if e in _ESC:
                    saida.append(_ESC[e])
                elif 0x30 <= e <= 0x37:
                    v = e - 0x30
                    for _ in range(2):
                        if p + 1 < n and 0x30 <= d[p + 1] <= 0x37:
                            p += 1
                            v = v * 8 + d[p] - 0x30
                        else:
                            break
                    saida.append(v & 255)
                elif e == 0x0D:
                    if p + 1 < n and d[p + 1] == 0x0A:
                        p += 1
                elif e == 0x0A:
                    pass
                else:
                    saida.append(e)
            elif c == 0x28:
                prof += 1
                saida.append(c)
            elif c == 0x29:
                prof -= 1
                if prof == 0:
                    self.pos = p + 1
                    return bytes(saida)
                saida.append(c)
            else:
                saida.append(c)
            p += 1
        raise ErroPdf("string sem fim")

    def _dicionario(self) -> dict:
        d = self.d
        dic = {}
        while True:
            self.pular()
            if self.pos >= len(d):
                raise ErroPdf("dicionário sem fim")
            if d[self.pos:self.pos + 2] == b">>":
                self.pos += 2
                return dic
            chave = self.objeto()
            if not isinstance(chave, Nome):
                raise ErroPdf("chave de dicionário inválida")
            self.pular()
            if d[self.pos:self.pos + 2] == b">>":
                dic[str(chave)] = None
                continue
            dic[str(chave)] = self.objeto()

    def objeto_indireto(self):
        """Lê `N G obj ... endobj` na posição atual. Devolve (num, ger, objeto)."""
        n = self.objeto()
        g = self.objeto()
        kw = self.token()
        if not (isinstance(n, int) and isinstance(g, int) and kw == b"obj"):
            raise ErroPdf("objeto indireto esperado na posição %d" % self.pos)
        obj = self.objeto()
        if isinstance(obj, dict):
            self.pular()
            if self.d[self.pos:self.pos + 6] == b"stream":
                obj = self._fluxo(obj)
                obj.ident = (n, g)
        return n, g, obj

    def _fluxo(self, dic) -> Fluxo:
        d = self.d
        p = self.pos + 6
        if d[p:p + 2] == b"\r\n":
            p += 2
        elif d[p:p + 1] in (b"\n", b"\r"):
            p += 1
        comp = dic.get("Length")
        if isinstance(comp, Ref) and self.doc is not None:
            try:
                comp = self.doc.resolver(comp)
            except ErroPdf:
                comp = None
        fim = None
        if isinstance(comp, int) and comp >= 0 and p + comp <= len(d):
            resto = d[p + comp:p + comp + 32].lstrip(ESPACOS)
            if resto.startswith(b"endstream"):
                fim = p + comp
        if fim is None:
            fim = d.find(b"endstream", p)
            if fim < 0:
                raise ErroPdf("stream sem endstream")
            if d[fim - 2:fim] == b"\r\n":
                fim -= 2
            elif d[fim - 1:fim] in (b"\n", b"\r"):
                fim -= 1
        self.pos = fim
        return Fluxo(dic, d[p:fim], self.doc)


# ---------------------------------------------------------------- documento

class Pagina:
    """Uma página com os atributos herdados já resolvidos."""

    def __init__(self, doc, numero, dic, recursos, mediabox, rotacao):
        self.doc = doc
        self.numero = numero          # 1 = primeira
        self.dic = dic
        self.recursos = recursos      # dicionário (já resolvido; as entradas internas podem ser Ref)
        self.mediabox = mediabox      # [x0, y0, x1, y1] normalizado
        self.rotacao = rotacao        # 0, 90, 180 ou 270

    def conteudo(self) -> bytes:
        c = self.doc.resolver(self.dic.get("Contents"))
        if c is None:
            return b""
        if not isinstance(c, list):
            c = [c]
        partes = []
        for item in c:
            f = self.doc.resolver(item)
            if isinstance(f, Fluxo):
                partes.append(f.dados())
        return b"\n".join(partes)

    @property
    def largura(self):
        x0, y0, x1, y1 = self.mediabox
        return (y1 - y0) if self.rotacao in (90, 270) else (x1 - x0)

    @property
    def altura(self):
        x0, y0, x1, y1 = self.mediabox
        return (x1 - x0) if self.rotacao in (90, 270) else (y1 - y0)

    def matriz_base(self):
        """Matriz do espaço do PDF (y para cima) para o espaço da página exibida
        (pontos, origem no canto superior esquerdo, y para baixo)."""
        x0, y0, x1, y1 = self.mediabox
        w, h = x1 - x0, y1 - y0
        r = self.rotacao
        if r == 90:
            return (0, 1, 1, 0, -y0, -x0)
        if r == 180:
            return (-1, 0, 0, 1, x1, -y0)
        if r == 270:
            return (0, -1, -1, 0, y1, x1)
        return (1, 0, 0, -1, -x0, y1)


class Documento:
    def __init__(self, dados: bytes):
        self.dados = dados
        self.xref = {}
        self.trailer = {}
        self._cache = {}
        self._objstm = {}
        self._em_uso = set()
        self.reconstruido = False
        self.cripto = None            # `cripto.Criptografia` quando o PDF é criptografado
        self._num_encrypt = None      # número do objeto /Encrypt (nunca é decifrado)
        if not dados.lstrip().startswith(b"%PDF"):
            # alguns arquivos têm lixo antes do cabeçalho; só aceita se houver %PDF nos primeiros 1024 bytes
            i = dados[:1024].find(b"%PDF")
            if i < 0:
                raise ErroPdf("não é um PDF (sem cabeçalho %PDF)")
        try:
            self._ler_xref()
            self._iniciar_cripto()
            self._validar_raiz()
        except ErroCriptografia:
            raise
        except (ErroPdf, ValueError, IndexError, KeyError, TypeError):
            self._reconstruir()
            self._validar_raiz()

    @classmethod
    def abrir(cls, caminho):
        with open(caminho, "rb") as f:
            return cls(f.read())

    # -- criptografia
    def _iniciar_cripto(self):
        """Lê o /Encrypt do trailer e prepara a decifragem (antes de qualquer outro objeto ser lido)."""
        self.cripto = None
        self._num_encrypt = None
        ref = self.trailer.get("Encrypt")
        if ref is None:
            return
        if isinstance(ref, Ref):
            self._num_encrypt = ref.num
        # o dicionário /Encrypt é lido sem decifrar (cripto ainda é None)
        self._cache.clear()
        self._objstm.clear()
        enc = self.resolver(ref)
        if not isinstance(enc, dict):
            raise ErroCriptografia("dicionário /Encrypt inválido")
        ident = self.resolver(self.trailer.get("ID"))
        id0 = self.resolver(ident[0]) if isinstance(ident, list) and ident else b""
        self.cripto = cripto.Criptografia(enc, id0 if isinstance(id0, bytes) else b"", self.resolver)
        self._cache.clear()           # nada lido até aqui foi decifrado
        self._objstm.clear()

    def decifrar_fluxo(self, fluxo) -> bytes:
        """Bytes do fluxo já decifrados (ainda filtrados). XRef, /Identity e metadados sem cifra ficam como estão."""
        cr = self.cripto
        num, ger = fluxo.ident
        dic = fluxo.dic
        tipo = self.resolver(dic.get("Type"))
        if tipo == "XRef" or num == self._num_encrypt:
            return fluxo.bruto
        if tipo == "Metadata" and not cr.cripta_metadados:
            return fluxo.bruto
        metodo = cr.metodo_stm
        filtros = self.resolver(dic.get("Filter", dic.get("F")))
        filtros = filtros if isinstance(filtros, list) else [filtros]
        for i, f in enumerate(filtros):
            if self.resolver(f) == "Crypt":
                parms = self.resolver(dic.get("DecodeParms", dic.get("DP")))
                parms = self.resolver(parms[i]) if isinstance(parms, list) and i < len(parms) else parms
                nome = self.resolver(parms.get("Name")) if isinstance(parms, dict) else None
                metodo = cr.metodo_por_nome(nome)
                break
        return cr.decifrar(fluxo.bruto, num, ger, metodo)

    def _decifrar_strings(self, o, num, ger):
        """Decifra as strings de um objeto lido do corpo do arquivo (não de um ObjStm)."""
        if isinstance(o, bytes):
            return self.cripto.decifrar_string(o, num, ger)
        if isinstance(o, list):
            return [self._decifrar_strings(v, num, ger) for v in o]
        if isinstance(o, dict):
            for k, v in o.items():
                if isinstance(v, (bytes, list, dict)):
                    o[k] = self._decifrar_strings(v, num, ger)
            return o
        if isinstance(o, Fluxo):
            self._decifrar_strings(o.dic, num, ger)
        return o

    # -- xref
    def _validar_raiz(self):
        raiz = self.resolver(self.trailer.get("Root"))
        if not isinstance(raiz, dict) or self.resolver(raiz.get("Pages")) is None:
            raise ErroPdf("catálogo do PDF não encontrado")

    def _ler_xref(self):
        fim = self.dados[-2048:]
        i = fim.rfind(b"startxref")
        if i < 0:
            raise ErroPdf("startxref ausente")
        pos = int(Analisador(fim, i + 9).objeto())
        vistos = set()
        primeiro = True
        while pos is not None and pos not in vistos:
            vistos.add(pos)
            a = Analisador(self.dados, pos)
            a.pular()
            if self.dados[a.pos:a.pos + 4] == b"xref":
                a.pos += 4
                self._tabela(a)
                a.pular()
                if a.token() != b"trailer":
                    raise ErroPdf("trailer ausente")
                tr = a.objeto()
                if "XRefStm" in tr:
                    self._xref_stream(int(tr["XRefStm"]), hibrido=True)
            else:
                tr = self._xref_stream(pos)
            for k, v in tr.items():
                if primeiro or k not in self.trailer:
                    self.trailer.setdefault(k, v)
            primeiro = False
            prev = tr.get("Prev")
            pos = int(prev) if isinstance(prev, (int, float)) else None
        if "Root" not in self.trailer:
            raise ErroPdf("Root ausente")

    def _tabela(self, a: Analisador):
        while True:
            a.pular()
            ini = a.pos
            t = a.token()
            if t == b"trailer":
                a.pos = ini
                return
            primeiro_num = int(t)
            qtd = int(a.token())
            for k in range(qtd):
                off = int(a.token())
                ger = int(a.token())
                flag = a.token()
                num = primeiro_num + k
                if flag == b"n":
                    self.xref.setdefault(num, ("n", off, ger))
                else:
                    self.xref.setdefault(num, ("f", 0, ger))

    def _xref_stream(self, pos, hibrido=False) -> dict:
        _, _, f = Analisador(self.dados, pos, self).objeto_indireto()
        if not isinstance(f, Fluxo):
            raise ErroPdf("xref stream inválido")
        dic = f.dic
        w = [int(x) for x in dic["W"]]
        tam = int(dic["Size"])
        indice = dic.get("Index") or [0, tam]
        dados = f.dados()
        larg = sum(w)
        p = 0
        for j in range(0, len(indice), 2):
            ini, qtd = int(indice[j]), int(indice[j + 1])
            for k in range(qtd):
                linha = dados[p:p + larg]
                if len(linha) < larg:
                    break
                p += larg
                campos, q = [], 0
                for largura in w:
                    campos.append(int.from_bytes(linha[q:q + largura], "big"))
                    q += largura
                tipo = campos[0] if w[0] else 1
                num = ini + k
                if tipo == 1:
                    ent = ("n", campos[1], campos[2])
                elif tipo == 2:
                    ent = ("c", campos[1], campos[2])
                else:
                    ent = ("f", 0, 0)
                if hibrido:
                    if self.xref.get(num, ("f",))[0] == "f" and ent[0] != "f":
                        self.xref[num] = ent
                else:
                    self.xref.setdefault(num, ent)
        return dic

    def _reconstruir(self):
        """Varre o arquivo atrás de 'N G obj' quando a xref não presta."""
        self.reconstruido = True
        self.xref, self.trailer = {}, {}
        self._cache, self._objstm = {}, {}
        self.cripto = None
        self._num_encrypt = None
        for m in re.finditer(rb"(?<![0-9])(\d+)[ \t\r\n]+(\d+)[ \t\r\n]+obj(?![a-z])", self.dados):
            self.xref[int(m.group(1))] = ("n", m.start(), int(m.group(2)))
        for m in re.finditer(rb"trailer", self.dados):
            try:
                tr = Analisador(self.dados, m.end()).objeto()
            except (ErroPdf, ValueError):
                continue
            if isinstance(tr, dict):
                for k, v in tr.items():
                    self.trailer[k] = v
        # fluxos de objetos e xref streams: procura entre os objetos (xref streams trazem o /Encrypt, que precisa
        # ser lido antes de abrir qualquer ObjStm)
        objstms = []
        for num in sorted(self.xref):
            ent = self.xref[num]
            if ent[0] != "n":
                continue
            ini = self.dados.find(b"obj", ent[1]) + 3
            cab = self.dados[ini:ini + 400]
            if b"/ObjStm" in cab or b"/XRef" in cab:
                try:
                    obj = self._ler_em(ent[1])
                except (ErroPdf, ValueError, KeyError, IndexError):
                    continue
                if isinstance(obj, Fluxo):
                    tipo = obj.dic.get("Type")
                    if tipo == "XRef":
                        for k, v in obj.dic.items():
                            if k in ("Root", "Info", "Encrypt", "ID"):
                                self.trailer[k] = v
                    elif tipo == "ObjStm":
                        objstms.append((num, obj))
        self._iniciar_cripto()
        for num, obj in objstms:
            for k, (n2, _) in enumerate(self._indice_objstm(num, obj)):
                self.xref.setdefault(n2, ("c", num, k))
        if "Root" not in self.trailer:
            for num in sorted(self.xref):
                try:
                    obj = self.obter(num)
                except (ErroPdf, ValueError, KeyError, IndexError):
                    continue
                if isinstance(obj, dict) and obj.get("Type") == "Catalog":
                    self.trailer["Root"] = Ref(num, 0)
        if "Root" not in self.trailer:
            raise ErroPdf("catálogo do PDF não encontrado")

    # -- objetos
    def _ler_em(self, off):
        n, g, obj = Analisador(self.dados, off, self).objeto_indireto()
        return obj

    def _indice_objstm(self, num, fluxo):
        n = int(fluxo.get("N"))
        dados = fluxo.dados()
        a = Analisador(dados)
        pares = []
        for _ in range(n):
            on = a.objeto()
            of = a.objeto()
            pares.append((int(on), int(of)))
        return pares

    def _carregar_objstm(self, num):
        if num in self._objstm:
            return self._objstm[num]
        fluxo = self.obter(num)
        if not isinstance(fluxo, Fluxo):
            raise ErroPdf("ObjStm %d inválido" % num)
        first = int(fluxo.get("First"))
        dados = fluxo.dados()
        objs = {}
        pares = self._indice_objstm(num, fluxo)
        for k, (n2, off) in enumerate(pares):
            try:
                objs[n2] = Analisador(dados, first + off, self).objeto()
            except (ErroPdf, ValueError):
                continue
        self._objstm[num] = objs
        return objs

    def obter(self, num):
        if num in self._cache:
            return self._cache[num]
        ent = self.xref.get(num)
        if ent is None or ent[0] == "f":
            return None
        if num in self._em_uso:
            raise ErroPdf("referência circular no objeto %d" % num)
        self._em_uso.add(num)
        try:
            if ent[0] == "n":
                try:
                    n, g, obj = Analisador(self.dados, ent[1], self).objeto_indireto()
                    if n != num:
                        raise ErroPdf("xref aponta para outro objeto")
                    if self.cripto is not None and num != self._num_encrypt:
                        obj = self._decifrar_strings(obj, n, g)
                except (ErroPdf, ValueError, IndexError):
                    if self.reconstruido:
                        raise
                    self._em_uso.discard(num)
                    self._reconstruir()
                    return self.obter(num)
            else:
                obj = self._carregar_objstm(ent[1]).get(num)
        finally:
            self._em_uso.discard(num)
        self._cache[num] = obj
        return obj

    def resolver(self, x):
        """Segue referências até um objeto direto."""
        for _ in range(32):
            if isinstance(x, Ref):
                x = self.obter(x.num)
            else:
                return x
        raise ErroPdf("cadeia de referências longa demais")

    def dic(self, x):
        """Resolve e garante um dicionário (Fluxo vira o seu dicionário; resto vira {})."""
        x = self.resolver(x)
        if isinstance(x, Fluxo):
            return x.dic
        return x if isinstance(x, dict) else {}

    # -- páginas
    def paginas(self):
        raiz = self.dic(self.trailer["Root"])
        paginas = []
        visitados = set()

        def descer(no, herdado):
            ref = no if isinstance(no, Ref) else None
            if ref is not None:
                if ref.num in visitados:
                    return
                visitados.add(ref.num)
            d = self.dic(no)
            if not d:
                return
            h = dict(herdado)
            for k in ("Resources", "MediaBox", "CropBox", "Rotate"):
                if k in d:
                    h[k] = d[k]
            filhos = self.resolver(d.get("Kids"))
            tipo = d.get("Type")
            if isinstance(filhos, list) and tipo != "Page":
                for k in filhos:
                    descer(k, h)
            else:
                mb = self.resolver(h.get("MediaBox")) or [0, 0, 612, 792]
                mb = [float(self.resolver(v)) for v in mb[:4]]
                mb = [min(mb[0], mb[2]), min(mb[1], mb[3]), max(mb[0], mb[2]), max(mb[1], mb[3])]
                rot = self.resolver(h.get("Rotate")) or 0
                rot = int(rot) % 360
                if rot not in (0, 90, 180, 270):
                    rot = 0
                rec = self.dic(h.get("Resources"))
                paginas.append(Pagina(self, len(paginas) + 1, d, rec, mb, rot))

        descer(raiz.get("Pages"), {})
        return paginas

    def pagina(self, numero: int) -> Pagina:
        ps = self.paginas()
        if not 1 <= numero <= len(ps):
            raise ErroPdf("página %d fora do intervalo (o PDF tem %d)" % (numero, len(ps)))
        return ps[numero - 1]


# ---------------------------------------------------------------- conteúdo de página

_TOK_CONT = re.compile(
    rb"[\x00\t\n\x0c\r ]+|%[^\r\n]*"
    rb"|(?P<num>[-+]?(?:\d+\.?\d*|\.\d+))(?=[\x00\t\n\x0c\r \[\]()<>/%{}]|$)"
    rb"|(?P<nome>/[^\x00\t\n\x0c\r \[\]()<>/%{}]*)"
    rb"|(?P<op>[A-Za-z'\"*][^\x00\t\n\x0c\r \[\]()<>/%{}]*)"
    rb"|(?P<hex><[0-9A-Fa-f\x00\t\n\x0c\r ]*>)"
    rb"|(?P<dd><<)|(?P<fd>>>)|(?P<ab>\[)|(?P<fb>\])|(?P<str>\()"
    rb"|(?P<lixo>.)", re.S)
_EI = re.compile(rb"[\x00\t\n\x0c\r ]EI(?=[\x00\t\n\x0c\r ]|$)")


def operadores(conteudo: bytes):
    """Gera (operador: bytes, operandos: list) de um content stream.

    Operandos: int/float, Nome, bytes (strings), list, dict. Imagens inline (BI/ID/EI) são puladas.
    """
    pilha = [[]]          # pilha de arrays/dicts abertos
    dict_aberto = []      # marca quais níveis da pilha são `<<`
    n = len(conteudo)
    pos = 0
    match = _TOK_CONT.match
    while pos < n:
        m = match(conteudo, pos)
        pos = m.end()
        k = m.lastgroup
        if k is None:
            continue
        if k == "num":
            t = m.group("num")
            pilha[-1].append(float(t) if (b"." in t) else int(t))
        elif k == "nome":
            pilha[-1].append(decodificar_nome(m.group("nome")[1:]))
        elif k == "op":
            op = m.group("op")
            if len(pilha) == 1:
                if op == b"BI":
                    # pula o dicionário inline e os dados até EI
                    ini = conteudo.find(b"ID", pos)
                    if ini < 0:
                        return
                    e = _EI.search(conteudo, ini + 2)
                    if e is None:
                        return
                    pos = e.end()
                    pilha[0] = []
                    continue
                yield op, pilha[0]
                pilha[0] = []
            else:
                if op in (b"true", b"false"):
                    pilha[-1].append(op == b"true")
                elif op == b"null":
                    pilha[-1].append(None)
        elif k == "hex":
            h = re.sub(rb"[^0-9A-Fa-f]", b"", m.group("hex"))
            if len(h) % 2:
                h += b"0"
            pilha[-1].append(bytes.fromhex(h.decode()))
        elif k == "str":
            a = Analisador(conteudo, pos - 1)
            try:
                s = a._string_literal()
            except ErroPdf:
                return
            pos = a.pos
            pilha[-1].append(s)
        elif k == "ab":
            pilha.append([])
            dict_aberto.append(False)
        elif k == "dd":
            pilha.append([])
            dict_aberto.append(True)
        elif k in ("fb", "fd"):
            if len(pilha) > 1:
                itens = pilha.pop()
                eh_dict = dict_aberto.pop()
                if eh_dict:
                    itens = {str(itens[i]): itens[i + 1] for i in range(0, len(itens) - 1, 2)
                             if isinstance(itens[i], Nome)}
                pilha[-1].append(itens)
        # lixo: ignora
    return
