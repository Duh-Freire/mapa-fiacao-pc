"""Gerador mínimo de PDF (só stdlib) para os testes do extrator. Não é um teste: o nome não casa com test*.py.

`Construtor` monta objetos à mão e escreve o arquivo de três jeitos:
- `gerar()`: xref em tabela clássica;
- `gerar(objstm=True)`: objetos não-stream dentro de um /ObjStm e xref stream (com predictor PNG Up);
- `gerar(xref_quebrada=True)`: xref clássica com `startxref` errado, para testar a reconstrução.

Qualquer um deles aceita `cifra=Cifra(modo)` para escrever um PDF criptografado (Standard Security Handler, senha de
usuário vazia): "rc4-40" (V1 R2), "rc4-128" (V2 R3), "aes-128" (V4 R4, AESV2) e "aes-256" (V5 R6, AESV3).
A cifragem vive só aqui (RC4 e AES escritos "à mão", de forma independente do leitor, para que os testes não
validem o leitor contra ele mesmo); a única peça emprestada do leitor é a cifragem AES-128-CBC dentro do hash
iterativo do Algoritmo 2.B, que custaria segundos com o AES didático abaixo (ela é conferida com vetores FIPS-197).

`pagina_simples()` monta um PDF de uma página já com fontes (WinAnsi e Type0 com ToUnicode).
"""
import hashlib
import re
import struct
import zlib

ALFABETO = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_ "

# ---------------------------------------------------------------------- criptografia (só para gerar PDFs de teste)

PREENCHIMENTO = bytes.fromhex("28BF4E5E4E758A4164004E56FFFA01082E2E00B6D0683E802F0CA9FE6453697A")


def rc4_didatico(chave, dados):
    s = list(range(256))
    j = 0
    for i in range(256):
        j = (j + s[i] + chave[i % len(chave)]) % 256
        s[i], s[j] = s[j], s[i]
    i = j = 0
    saida = bytearray()
    for b in dados:
        i = (i + 1) % 256
        j = (j + s[i]) % 256
        s[i], s[j] = s[j], s[i]
        saida.append(b ^ s[(s[i] + s[j]) % 256])
    return bytes(saida)


def _xtime(a):
    a <<= 1
    return (a ^ 0x11B) if a & 0x100 else a


def _gmul(a, b):
    r = 0
    while b:
        if b & 1:
            r ^= a
        a = _xtime(a)
        b >>= 1
    return r


_SB = []


def _sbox():
    """S-box pela definição (inverso multiplicativo por busca + transformação afim), sem copiar tabela."""
    if not _SB:
        for x in range(256):
            inv = 0 if x == 0 else next(y for y in range(1, 256) if _gmul(x, y) == 1)
            b = inv
            for k in range(1, 5):
                b ^= ((inv << k) | (inv >> (8 - k))) & 0xFF
            _SB.append(b ^ 0x63)
    return _SB


def aes_cifrar_bloco(chave, bloco):
    """AES (FIPS-197) de um bloco de 16 bytes, byte a byte; chaves de 16, 24 ou 32 bytes."""
    sb = _sbox()
    nk = len(chave) // 4
    nr = nk + 6
    w = [list(chave[4 * i:4 * i + 4]) for i in range(nk)]
    rc = 1
    for i in range(nk, 4 * (nr + 1)):
        t = list(w[i - 1])
        if i % nk == 0:
            t = [sb[b] for b in t[1:] + t[:1]]
            t[0] ^= rc
            rc = _xtime(rc)
        elif nk > 6 and i % nk == 4:
            t = [sb[b] for b in t]
        w.append([a ^ b for a, b in zip(w[i - nk], t)])
    rk = [sum(w[4 * r:4 * r + 4], []) for r in range(nr + 1)]
    s = [a ^ b for a, b in zip(bloco, rk[0])]
    for rodada in range(1, nr + 1):
        s = [sb[b] for b in s]
        s = [s[((c + r) % 4) * 4 + r] for c in range(4) for r in range(4)]      # ShiftRows (estado por colunas)
        if rodada != nr:
            novo = []
            for c in range(4):
                a0, a1, a2, a3 = s[4 * c:4 * c + 4]
                novo += [_gmul(a0, 2) ^ _gmul(a1, 3) ^ a2 ^ a3, a0 ^ _gmul(a1, 2) ^ _gmul(a2, 3) ^ a3,
                         a0 ^ a1 ^ _gmul(a2, 2) ^ _gmul(a3, 3), _gmul(a0, 3) ^ a1 ^ a2 ^ _gmul(a3, 2)]
            s = novo
        s = [a ^ b for a, b in zip(s, rk[rodada])]
    return bytes(s)


def aes_cbc_cifrar_didatico(chave, iv, dados):
    """CBC sem preenchimento (múltiplo de 16 bytes)."""
    saida, ant = bytearray(), iv
    for i in range(0, len(dados), 16):
        ant = aes_cifrar_bloco(chave, bytes(a ^ b for a, b in zip(dados[i:i + 16], ant)))
        saida += ant
    return bytes(saida)


def _hash_r6(senha, sal):
    """Algoritmo 2.B (ISO 32000-2). A cifragem AES-128-CBC de cada rodada vem do leitor (ver docstring do módulo)."""
    from tools.extrator_pdf.cripto import aes_cbc_cifrar
    k = hashlib.sha256(senha + sal).digest()
    n = 0
    while True:
        e = aes_cbc_cifrar(k[:16], k[16:32], (senha + k) * 64)
        k = (hashlib.sha256, hashlib.sha384, hashlib.sha512)[int.from_bytes(e[:16], "big") % 3](e).digest()
        n += 1
        if n >= 64 and e[-1] <= n - 32:
            return k[:32]


_cache_r6 = {}


class Cifra:
    """Parâmetros de criptografia de um PDF de teste (senha de usuário vazia) e as funções que cifram objetos."""
    MODOS = ("rc4-40", "rc4-128", "aes-128", "aes-256")

    def __init__(self, modo, cifrar_metadados=True, permissoes=-1340):
        assert modo in self.MODOS
        self.modo = modo
        self.cifrar_metadados = cifrar_metadados
        self.p = permissoes
        self.id0 = hashlib.md5(b"id-do-arquivo-de-teste").digest()
        self.id1 = hashlib.md5(b"id-do-arquivo-de-teste-2").digest()
        self.v, self.r = {"rc4-40": (1, 2), "rc4-128": (2, 3), "aes-128": (4, 4), "aes-256": (5, 6)}[modo]
        self.n = {"rc4-40": 5, "rc4-128": 16, "aes-128": 16, "aes-256": 32}[modo]
        if self.r == 6:
            self._chave_r6()
        else:
            self._chave_r2_r4()

    # -- chave de arquivo e valores /O /U
    def _chave_r2_r4(self):
        self.o = hashlib.sha256(b"senha de dono").digest()
        h = hashlib.md5(PREENCHIMENTO + self.o + struct.pack("<I", self.p & 0xFFFFFFFF) + self.id0
                        + (b"\xff\xff\xff\xff" if self.r >= 4 and not self.cifrar_metadados else b""))
        d = h.digest()
        if self.r >= 3:
            for _ in range(50):
                d = hashlib.md5(d[:self.n]).digest()
        self.chave = d[:self.n]
        if self.r == 2:
            self.u = rc4_didatico(self.chave, PREENCHIMENTO)
        else:
            x = rc4_didatico(self.chave, hashlib.md5(PREENCHIMENTO + self.id0).digest())
            for i in range(1, 20):
                x = rc4_didatico(bytes(b ^ i for b in self.chave), x)
            self.u = x + bytes(16)               # 16 bytes arbitrários completam o /U

    def _chave_r6(self):
        vs, ks = b"valsalt1", b"keysalt2"
        if (vs, ks) not in _cache_r6:
            _cache_r6[(vs, ks)] = (_hash_r6(b"", vs), _hash_r6(b"", ks))
        hv, hk = _cache_r6[(vs, ks)]
        self.chave = hashlib.sha256(b"chave de arquivo AES-256").digest()
        self.u = hv + vs + ks
        self.ue = aes_cbc_cifrar_didatico(hk, bytes(16), self.chave)
        self.o = hashlib.sha384(b"dono").digest()
        self.oe = hashlib.sha256(b"dono-e").digest()
        perms = (struct.pack("<I", self.p & 0xFFFFFFFF) + b"\xff\xff\xff\xff"
                 + (b"T" if self.cifrar_metadados else b"F") + b"adb" + b"abcd")
        self.perms = aes_cifrar_bloco(self.chave, perms)

    def dicionario(self) -> bytes:
        """Corpo do objeto /Encrypt (strings em hexadecimal)."""
        def hx(b):
            return "<%s>" % b.hex()
        d = "<< /Filter /Standard /V %d /R %d /P %d /O %s /U %s" % (self.v, self.r, self.p, hx(self.o), hx(self.u))
        if self.v == 2:
            d += " /Length 128"
        elif self.v == 4:
            d += " /Length 128 /CF << /StdCF << /AuthEvent /DocOpen /CFM /AESV2 /Length 16 >> >> /StmF /StdCF /StrF /StdCF"
        elif self.v == 5:
            d += (" /Length 256 /OE %s /UE %s /Perms %s /CF << /StdCF << /AuthEvent /DocOpen /CFM /AESV3 /Length 32 >> >>"
                  " /StmF /StdCF /StrF /StdCF" % (hx(self.oe), hx(self.ue), hx(self.perms)))
        if self.v >= 4 and not self.cifrar_metadados:
            d += " /EncryptMetadata false"
        return (d + " >>").encode("latin-1")

    # -- cifragem de strings e fluxos
    def _chave_obj(self, num, ger):
        if self.v == 5:
            return self.chave
        d = self.chave + struct.pack("<I", num)[:3] + struct.pack("<I", ger)[:2] + (b"sAlT" if self.v == 4 else b"")
        return hashlib.md5(d).digest()[:min(len(self.chave) + 5, 16)]

    def cifrar(self, num, ger, dados: bytes) -> bytes:
        k = self._chave_obj(num, ger)
        if self.v < 4:
            return rc4_didatico(k, dados)
        iv = hashlib.md5(b"iv%d" % num).digest()
        pad = 16 - len(dados) % 16
        return iv + aes_cbc_cifrar_didatico(k, iv, dados + bytes([pad]) * pad)

    def cifrar_strings(self, num, ger, corpo: bytes) -> bytes:
        """Troca cada `(texto)` simples do corpo de um objeto por `<hex>` com o texto cifrado."""
        return re.sub(rb"\(([^()\\]*)\)", lambda m: b"<" + self.cifrar(num, ger, m.group(1)).hex().encode() + b">", corpo)


class Construtor:
    def __init__(self):
        self.objs = {}      # num -> ("obj", bytes) | ("stream", dic_bytes, dados_bytes)
        self._prox = 1
        self.sem_cifra = set()      # fluxos que ficam em claro mesmo num PDF cifrado (/Crypt /Identity)
        self.metadados = set()      # fluxos /Type /Metadata (em claro quando /EncryptMetadata false)

    def novo(self):
        n = self._prox
        self._prox += 1
        return n

    def obj(self, corpo, num=None):
        num = num or self.novo()
        self.objs[num] = ("obj", corpo.encode("latin-1") if isinstance(corpo, str) else corpo)
        return num

    def fluxo(self, dados, dic_extra="", comprimir=True, num=None, filtro=None):
        num = num or self.novo()
        if filtro == "hex":
            bruto = dados.hex().encode() + b">"
            dic = "/Filter /ASCIIHexDecode "
        elif filtro == "a85":
            import base64
            bruto = base64.a85encode(dados, adobe=True)
            dic = "/Filter /ASCII85Decode "
        elif filtro == "crypt_identity":
            # filtro Crypt com /Identity: os bytes (Flate) ficam em claro num PDF cifrado
            bruto = zlib.compress(dados)
            dic = "/Filter [/Crypt /FlateDecode] /DecodeParms [<< /Type /CryptFilterDecodeParms /Name /Identity >> null] "
            self.sem_cifra.add(num)
        elif comprimir:
            bruto = zlib.compress(dados)
            dic = "/Filter /FlateDecode "
        else:
            bruto, dic = dados, ""
        dic += dic_extra
        if "/Type /Metadata" in dic:
            self.metadados.add(num)
        self.objs[num] = ("stream", dic.encode("latin-1"), bruto)    # o /Length é escrito em `gerar`
        return num

    # ------------------------------------------------------------------
    def gerar(self, raiz, objstm=False, xref_quebrada=False, cifra=None):
        saida = bytearray(b"%PDF-1.5\n%\xe2\xe3\xcf\xd3\n")
        offsets = {}
        comprimidos = {}
        enc_num = None
        if cifra is not None:
            enc_num = self._prox          # o /Encrypt é um objeto à parte, nunca dentro do ObjStm
            self._prox += 1
        meta_claro = self.metadados if (cifra is not None and not cifra.cifrar_metadados) else set()
        if objstm:
            nums = sorted(n for n, o in self.objs.items() if o[0] == "obj")
            if nums:
                ostm = self._prox
                self._prox += 1
                corpo, idx = bytearray(), []
                for n in nums:
                    idx.append((n, len(corpo)))
                    corpo += self.objs[n][1] + b"\n"
                cab = " ".join("%d %d" % p for p in idx).encode() + b"\n"
                dados = zlib.compress(bytes(cab) + bytes(corpo))
                self.objs[ostm] = ("stream", ("/Type /ObjStm /N %d /First %d /Filter /FlateDecode"
                                              % (len(nums), len(cab))).encode(), dados)
                for k, n in enumerate(nums):
                    comprimidos[n] = (ostm, k)
                    del self.objs[n]
        for n in sorted(self.objs):
            offsets[n] = len(saida)
            o = self.objs[n]
            saida += b"%d 0 obj\n" % n
            if o[0] == "obj":
                corpo = o[1] if cifra is None else cifra.cifrar_strings(n, 0, o[1])
                saida += corpo + b"\nendobj\n"
            else:
                dados = o[2]
                if cifra is not None and n not in self.sem_cifra and n not in meta_claro:
                    dados = cifra.cifrar(n, 0, dados)
                saida += b"<< " + o[1] + b" /Length %d >>\nstream\n" % len(dados) + dados + b"\nendstream\nendobj\n"
        if cifra is not None:
            offsets[enc_num] = len(saida)
            saida += b"%d 0 obj\n" % enc_num + cifra.dicionario() + b"\nendobj\n"
        extra = b""
        if cifra is not None:
            extra = b" /Encrypt %d 0 R /ID [<%s> <%s>]" % (enc_num, cifra.id0.hex().encode(), cifra.id1.hex().encode())
        tamanho = self._prox
        if objstm:
            xnum = tamanho
            tamanho += 1
            xoff = len(saida)
            linhas = []
            for n in range(tamanho):
                if n == 0:
                    linhas.append(bytes([0]) + (0).to_bytes(4, "big") + (65535).to_bytes(2, "big"))
                elif n in comprimidos:
                    linhas.append(bytes([2]) + comprimidos[n][0].to_bytes(4, "big") + comprimidos[n][1].to_bytes(2, "big"))
                elif n == xnum:
                    linhas.append(bytes([1]) + xoff.to_bytes(4, "big") + (0).to_bytes(2, "big"))
                elif n in offsets:
                    linhas.append(bytes([1]) + offsets[n].to_bytes(4, "big") + (0).to_bytes(2, "big"))
                else:
                    linhas.append(bytes([0]) + (0).to_bytes(4, "big") + (0).to_bytes(2, "big"))
            # predictor PNG "Up" (tipo 2)
            ant = bytes(7)
            cod = bytearray()
            for lin in linhas:
                cod.append(2)
                cod += bytes((a - b) & 255 for a, b in zip(lin, ant))
                ant = lin
            dados = zlib.compress(bytes(cod))
            saida += (b"%d 0 obj\n<< /Type /XRef /Size %d /W [1 4 2] /Root %d 0 R%s /Filter /FlateDecode "
                      b"/DecodeParms << /Predictor 12 /Columns 7 >> /Length %d >>\nstream\n"
                      % (xnum, tamanho, raiz, extra, len(dados))) + dados + b"\nendstream\nendobj\n"
            saida += b"startxref\n%d\n%%%%EOF\n" % xoff
        else:
            xoff = len(saida)
            saida += b"xref\n0 %d\n" % tamanho
            saida += b"0000000000 65535 f \n"
            for n in range(1, tamanho):
                if n in offsets:
                    saida += b"%010d 00000 n \n" % offsets[n]
                else:
                    saida += b"0000000000 00000 f \n"
            saida += b"trailer\n<< /Size %d /Root %d 0 R%s >>\nstartxref\n%d\n%%%%EOF\n" % (
                tamanho, raiz, extra, xoff + (7 if xref_quebrada else 0))
            if xref_quebrada:
                # desloca todos os offsets: a tabela fica inútil
                pass
        return bytes(saida)


# ---------------------------------------------------------------------- fontes e páginas

def cmap_tounicode(codigos, usar_range=True):
    """CMap mapeando `codigo -> caractere` (dict). Sequências consecutivas viram bfrange quando `usar_range`."""
    itens = sorted(codigos.items())
    chars, ranges = [], []
    i = 0
    while i < len(itens):
        j = i
        if usar_range:
            while j + 1 < len(itens) and itens[j + 1][0] == itens[j][0] + 1 and ord(itens[j + 1][1]) == ord(itens[j][1]) + 1:
                j += 1
        if j > i:
            ranges.append("<%04X> <%04X> <%04X>" % (itens[i][0], itens[j][0], ord(itens[i][1])))
        else:
            chars.append("<%04X> <%04X>" % (itens[i][0], ord(itens[i][1])))
        i = j + 1
    txt = ("/CIDInit /ProcSet findresource begin 12 dict begin begincmap\n"
           "1 begincodespacerange <0000> <FFFF> endcodespacerange\n")
    if chars:
        txt += "%d beginbfchar\n%s\nendbfchar\n" % (len(chars), "\n".join(chars))
    if ranges:
        txt += "%d beginbfrange\n%s\nendbfrange\n" % (len(ranges), "\n".join(ranges))
    txt += "endcmap CMapName currentdict /CMap defineresource pop end end\n"
    return txt.encode("latin-1")


def codificar_cid(texto, alfabeto=ALFABETO):
    """Texto -> bytes de 2 bytes por caractere (código = posição no alfabeto + 3, para não coincidir com ASCII)."""
    return b"".join((alfabeto.index(c) + 3).to_bytes(2, "big") for c in texto)


def pagina_simples(conteudo, largura=300, altura=200, rotate=0, objstm=False, extra_recursos="", com_fontes=True,
                   conteudo_em_array=False, formularios=None, xref_quebrada=False, filtro=None, cifra=None,
                   metadados=None):
    """PDF de uma página. Fontes disponíveis no conteúdo:
    /F1 WinAnsi (Widths 600), /F2 Type0 Identity-H com ToUnicode (W 600), /F3 WinAnsi com Differences.
    `formularios`: dict nome -> (bytes_conteudo, matriz_str) para /XObject.
    `cifra`: `Cifra` para escrever o PDF criptografado. `metadados`: bytes XML de um fluxo /Metadata no catálogo."""
    c = Construtor()
    catalogo, pages, pagina = c.novo(), c.novo(), c.novo()
    recursos = []
    if com_fontes:
        f1 = c.obj("<< /Type /Font /Subtype /TrueType /BaseFont /Courier /Encoding /WinAnsiEncoding "
                   "/FirstChar 32 /LastChar 255 /Widths [%s] >>" % " ".join(["600"] * 224))
        cmap = c.fluxo(cmap_tounicode({i + 3: ch for i, ch in enumerate(ALFABETO)}))
        cidf = c.obj("<< /Type /Font /Subtype /CIDFontType2 /BaseFont /Teste /CIDSystemInfo << /Registry (Adobe) "
                     "/Ordering (Identity) /Supplement 0 >> /DW 500 /W [3 [%s]] >>" % " ".join(["600"] * len(ALFABETO)))
        f2 = c.obj("<< /Type /Font /Subtype /Type0 /BaseFont /Teste /Encoding /Identity-H /DescendantFonts [%d 0 R] "
                   "/ToUnicode %d 0 R >>" % (cidf, cmap))
        f3 = c.obj("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding << /Type /Encoding "
                   "/BaseEncoding /WinAnsiEncoding /Differences [65 /Eacute /ccedilla /uni00E3 /bullet] >> "
                   "/FirstChar 32 /LastChar 126 /Widths [%s] >>" % " ".join(["500"] * 95))
        recursos.append("/Font << /F1 %d 0 R /F2 %d 0 R /F3 %d 0 R >>" % (f1, f2, f3))
    if formularios:
        xs = []
        for nome, (dados, matriz) in formularios.items():
            n = c.fluxo(dados, "/Type /XObject /Subtype /Form /BBox [0 0 1000 1000] /Matrix [%s]" % matriz)
            xs.append("/%s %d 0 R" % (nome, n))
        recursos.append("/XObject << %s >>" % " ".join(xs))
    recursos.append(extra_recursos)
    if conteudo_em_array:
        metade = len(conteudo) // 2
        # corta num espaço para não partir um token
        corte = conteudo.find(b" ", metade)
        corte = len(conteudo) if corte < 0 else corte
        p1, p2 = c.fluxo(conteudo[:corte]), c.fluxo(conteudo[corte:])
        cont = "[%d 0 R %d 0 R]" % (p1, p2)
    else:
        cont = "%d 0 R" % c.fluxo(conteudo, filtro=filtro)
    meta = ""
    if metadados is not None:
        meta = " /Metadata %d 0 R" % c.fluxo(metadados, "/Type /Metadata /Subtype /XML", comprimir=False)
    c.obj("<< /Type /Catalog /Pages %d 0 R%s >>" % (pages, meta), catalogo)
    # atributos herdados: Resources, MediaBox e Rotate ficam no nó /Pages
    c.obj("<< /Type /Pages /Kids [%d 0 R] /Count 1 /MediaBox [0 0 %d %d] /Rotate %d /Resources << %s >> >>"
          % (pagina, largura, altura, rotate, " ".join(recursos)), pages)
    c.obj("<< /Type /Page /Parent %d 0 R /Contents %s >>" % (pages, cont), pagina)
    return c.gerar(catalogo, objstm=objstm, xref_quebrada=xref_quebrada, cifra=cifra)
