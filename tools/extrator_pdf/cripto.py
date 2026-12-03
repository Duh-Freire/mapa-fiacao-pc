"""Criptografia de PDF (Standard Security Handler) só com a biblioteca padrão.

- RC4 (40 a 128 bits) e AES (128 e 256 bits, modo CBC) em Python puro;
- chave de arquivo: Algoritmo 2 do ISO 32000-1 (R2 a R4), Algoritmo 2.A/2.B do ISO 32000-2 (R6) e a variante
  simples da extensão Adobe (R5, SHA-256);
- chave por objeto: Algoritmo 1 (MD5, com "sAlT" para AESV2); AESV3 usa a chave de arquivo direto.

Só a senha de usuário vazia é tentada (manual público de fabricante: abre sem senha e só tem restrições de dono).
Senha exigida levanta `PdfComSenha`.

O AES é decifrado com tabelas de 32 bits (T-tables) e rodadas desenroladas: o corpo da função de cada tamanho de chave
é gerado uma vez na importação. A cifragem (CBC, sem preenchimento) existe porque o Algoritmo 2.B a usa no hash.
"""
import hashlib
import struct
from functools import lru_cache

from .erros import ErroCriptografia, PdfComSenha


# ---------------------------------------------------------------- RC4

def rc4(chave: bytes, dados: bytes) -> bytes:
    s = list(range(256))
    j = 0
    n = len(chave)
    for i in range(256):
        j = (j + s[i] + chave[i % n]) & 255
        s[i], s[j] = s[j], s[i]
    i = j = 0
    saida = bytearray(len(dados))
    for k, b in enumerate(dados):
        i = (i + 1) & 255
        si = s[i]
        j = (j + si) & 255
        sj = s[j]
        s[i], s[j] = sj, si
        saida[k] = b ^ s[(si + sj) & 255]
    return bytes(saida)


# ---------------------------------------------------------------- AES: tabelas

def _construir_tabelas():
    exp, log = [0] * 255, [0] * 256
    x = 1
    for i in range(255):                      # 3 é gerador de GF(2^8)
        exp[i], log[x] = x, i
        x ^= ((x << 1) & 0xFF) ^ (0x1B if x & 0x80 else 0)

    def gmul(a, b):
        return 0 if (a == 0 or b == 0) else exp[(log[a] + log[b]) % 255]

    def rotl8(v, n):
        return ((v << n) | (v >> (8 - n))) & 0xFF

    sbox = [0] * 256
    for a in range(256):
        b = 0 if a == 0 else exp[(255 - log[a]) % 255]
        sbox[a] = b ^ rotl8(b, 1) ^ rotl8(b, 2) ^ rotl8(b, 3) ^ rotl8(b, 4) ^ 0x63
    inv = [0] * 256
    for a, s in enumerate(sbox):
        inv[s] = a

    def ror(w, n):
        return ((w >> n) | (w << (32 - n))) & 0xFFFFFFFF

    te0 = [(gmul(s, 2) << 24) | (s << 16) | (s << 8) | gmul(s, 3) for s in sbox]
    td0 = [(gmul(s, 14) << 24) | (gmul(s, 9) << 16) | (gmul(s, 13) << 8) | gmul(s, 11) for s in inv]
    te = [te0] + [[ror(w, 8 * k) for w in te0] for k in (1, 2, 3)]
    td = [td0] + [[ror(w, 8 * k) for w in td0] for k in (1, 2, 3)]
    return sbox, inv, te, td


_SBOX, _INV, _TE, _TD = _construir_tabelas()


def _expandir(chave: bytes):
    """Escalonamento de chave: lista de 4*(nr+1) palavras de 32 bits (ordem de cifragem)."""
    if len(chave) not in (16, 24, 32):
        raise ErroCriptografia("chave AES com %d bytes (esperado 16, 24 ou 32)" % len(chave))
    nk = len(chave) // 4
    nr = nk + 6
    w = list(struct.unpack(">%dI" % nk, chave))
    rcon = 1
    sb = _SBOX
    for i in range(nk, 4 * (nr + 1)):
        t = w[i - 1]
        if i % nk == 0:
            t = ((t << 8) | (t >> 24)) & 0xFFFFFFFF
            t = (sb[t >> 24] << 24) | (sb[(t >> 16) & 255] << 16) | (sb[(t >> 8) & 255] << 8) | sb[t & 255]
            t ^= rcon << 24
            rcon = ((rcon << 1) ^ (0x11B if rcon & 0x80 else 0)) & 0xFF
        elif nk > 6 and i % nk == 4:
            t = (sb[t >> 24] << 24) | (sb[(t >> 16) & 255] << 16) | (sb[(t >> 8) & 255] << 8) | sb[t & 255]
        w.append(w[i - nk] ^ t)
    return w


@lru_cache(maxsize=256)
def _chaves_cifra(chave: bytes):
    return tuple(_expandir(chave))


@lru_cache(maxsize=256)
def _chaves_decifra(chave: bytes):
    """Escalonamento da 'cifra inversa equivalente': rodadas em ordem inversa e InvMixColumns nas do meio."""
    ek = _expandir(chave)
    nr = len(chave) // 4 + 6
    td0, td1, td2, td3 = _TD
    sb = _SBOX
    dk = []
    for r in range(nr + 1):
        for c in range(4):
            w = ek[4 * (nr - r) + c]
            if 0 < r < nr:
                w = td0[sb[w >> 24]] ^ td1[sb[(w >> 16) & 255]] ^ td2[sb[(w >> 8) & 255]] ^ td3[sb[w & 255]]
            dk.append(w)
    return tuple(dk)


# ---------------------------------------------------------------- AES: corpo gerado (rodadas desenroladas)

def _fonte_cbc(nr: int, decifrar: bool) -> str:
    nw = 4 * (nr + 1)
    L = ["def f(rk, words, iv, T0=T0, T1=T1, T2=T2, T3=T3, S=S):",
         "    %s = rk" % ", ".join("k%d" % i for i in range(nw)),
         "    p0, p1, p2, p3 = iv",
         "    out = []",
         "    ext = out.extend",
         "    it = iter(words)",
         "    for c0, c1, c2, c3 in zip(it, it, it, it):"]
    if decifrar:
        L.append("        s0 = c0 ^ k0; s1 = c1 ^ k1; s2 = c2 ^ k2; s3 = c3 ^ k3")
        ordem = [(0, 3, 2, 1), (1, 0, 3, 2), (2, 1, 0, 3), (3, 2, 1, 0)]
    else:
        L.append("        s0 = c0 ^ p0 ^ k0; s1 = c1 ^ p1 ^ k1; s2 = c2 ^ p2 ^ k2; s3 = c3 ^ p3 ^ k3")
        ordem = [(0, 1, 2, 3), (1, 2, 3, 0), (2, 3, 0, 1), (3, 0, 1, 2)]
    a, b = "s", "t"
    for r in range(1, nr):
        for c, (i0, i1, i2, i3) in enumerate(ordem):
            L.append("        %s%d = T0[%s%d >> 24] ^ T1[(%s%d >> 16) & 255] ^ T2[(%s%d >> 8) & 255] ^ T3[%s%d & 255]"
                     " ^ k%d" % (b, c, a, i0, a, i1, a, i2, a, i3, 4 * r + c))
        a, b = b, a
    for c, (i0, i1, i2, i3) in enumerate(ordem):
        L.append("        o%d = ((S[%s%d >> 24] << 24) | (S[(%s%d >> 16) & 255] << 16) | (S[(%s%d >> 8) & 255] << 8)"
                 " | S[%s%d & 255]) ^ k%d" % (c, a, i0, a, i1, a, i2, a, i3, 4 * nr + c))
    if decifrar:
        L.append("        ext((o0 ^ p0, o1 ^ p1, o2 ^ p2, o3 ^ p3))")
        L.append("        p0 = c0; p1 = c1; p2 = c2; p3 = c3")
    else:
        L.append("        ext((o0, o1, o2, o3))")
        L.append("        p0 = o0; p1 = o1; p2 = o2; p3 = o3")
    L.append("    return out")
    return "\n".join(L)


def _compilar():
    dec, enc = {}, {}
    for nr in (10, 12, 14):
        for decifrar, destino in ((True, dec), (False, enc)):
            ns = {"T0": (_TD if decifrar else _TE)[0], "T1": (_TD if decifrar else _TE)[1],
                  "T2": (_TD if decifrar else _TE)[2], "T3": (_TD if decifrar else _TE)[3],
                  "S": _INV if decifrar else _SBOX}
            exec(_fonte_cbc(nr, decifrar), ns)
            destino[nr] = ns["f"]
    return dec, enc


_DEC, _ENC = _compilar()


def _palavras(dados: bytes):
    if len(dados) % 16:
        raise ErroCriptografia("dados AES com %d bytes (não é múltiplo de 16)" % len(dados))
    return struct.unpack(">%dI" % (len(dados) // 4), dados)


def aes_cbc_decifrar(chave: bytes, iv: bytes, dados: bytes) -> bytes:
    """AES-CBC sem remoção de preenchimento. `dados` deve ter múltiplo de 16 bytes."""
    rk = _chaves_decifra(bytes(chave))
    out = _DEC[len(chave) // 4 + 6](rk, _palavras(dados), struct.unpack(">4I", iv))
    return struct.pack(">%dI" % len(out), *out)


def aes_cbc_cifrar(chave: bytes, iv: bytes, dados: bytes) -> bytes:
    """AES-CBC sem preenchimento (usado no hash do Algoritmo 2.B). `dados` com múltiplo de 16 bytes."""
    rk = _chaves_cifra(bytes(chave))
    out = _ENC[len(chave) // 4 + 6](rk, _palavras(dados), struct.unpack(">4I", iv))
    return struct.pack(">%dI" % len(out), *out)


def aes_pdf_decifrar(chave: bytes, dados: bytes) -> bytes:
    """Formato de string/fluxo do PDF: 16 bytes de IV, dados CBC e preenchimento PKCS#5. Tolera truncamento."""
    if len(dados) < 32:
        return b""            # só o IV (ou nada): conteúdo vazio
    corpo = dados[16:len(dados) - (len(dados) % 16)]
    claro = aes_cbc_decifrar(chave, dados[:16], corpo)
    n = claro[-1]
    return claro[:-n] if 1 <= n <= 16 else claro


# ---------------------------------------------------------------- hash do Algoritmo 2.B (R6)

def hash_r6(senha: bytes, sal: bytes, udata: bytes = b"") -> bytes:
    """Algoritmo 2.B do ISO 32000-2: hash iterativo (SHA-256/384/512 + AES-128-CBC)."""
    k = hashlib.sha256(senha + sal + udata).digest()
    i = 0
    while True:
        k1 = (senha + k + udata) * 64
        e = aes_cbc_cifrar(k[:16], k[16:32], k1)
        mod = sum(e[:16]) % 3                 # 256 ≡ 1 (mod 3): a soma dos bytes dá o resto do inteiro de 128 bits
        k = (hashlib.sha256, hashlib.sha384, hashlib.sha512)[mod](e).digest()
        i += 1
        if i >= 64 and e[-1] <= i - 32:
            break
    return k[:32]


# ---------------------------------------------------------------- Standard Security Handler

PREENCHIMENTO = bytes.fromhex("28BF4E5E4E758A4164004E56FFFA01082E2E00B6D0683E802F0CA9FE6453697A")

_METODOS_CFM = {"V2": "rc4", "AESV2": "aesv2", "AESV3": "aesv3", "None": "identity"}


class Criptografia:
    """Estado de decifragem de um PDF: chave de arquivo e método para strings e fluxos."""

    def __init__(self, enc: dict, id0: bytes, resolver=lambda x: x, senha: bytes = b""):
        r = resolver
        enc = {k: r(v) for k, v in enc.items()}
        filtro = enc.get("Filter")
        if filtro != "Standard":
            raise ErroCriptografia("criptografia não suportada: manipulador de segurança %r (só o Standard "
                                   "Security Handler é suportado)" % (str(filtro) if filtro else None))
        try:
            self.v = int(enc.get("V", 0) or 0)
            self.r = int(enc["R"])
        except (KeyError, TypeError, ValueError):
            raise ErroCriptografia("dicionário /Encrypt sem /V ou /R válidos")
        if self.v not in (1, 2, 4, 5):
            raise ErroCriptografia("criptografia não suportada: /V %d (suportados: 1, 2, 4 e 5)" % self.v)
        em = enc.get("EncryptMetadata", True)
        self.cripta_metadados = em is not False
        cfs = {}
        if self.v >= 4:
            cfs = {k: {kk: r(vv) for kk, vv in (r(c) or {}).items()} if isinstance(r(c), dict) else {}
                   for k, c in (r(enc.get("CF")) or {}).items()}
            self._cfs = cfs
            self.metodo_stm = self._metodo_cf(enc.get("StmF"))
            self.metodo_str = self._metodo_cf(enc.get("StrF"))
        else:
            self._cfs = {}
            self.metodo_stm = self.metodo_str = "rc4"
        self.id0 = id0 or b""
        self._calcular_chave(enc, senha)

    # -- método de um filtro de criptografia (/CF)
    def _metodo_cf(self, nome):
        if nome is None or nome == "Identity":
            return "identity"
        cf = self._cfs.get(str(nome))
        if cf is None:
            raise ErroCriptografia("filtro de criptografia %r não definido em /CF" % str(nome))
        cfm = cf.get("CFM")
        cfm = str(cfm) if cfm is not None else "None"
        if cfm not in _METODOS_CFM:
            raise ErroCriptografia("método de criptografia não suportado: /CFM %s" % cfm)
        m = _METODOS_CFM[cfm]
        if self.v == 5 and m in ("rc4", "aesv2"):
            raise ErroCriptografia("/V 5 com /CFM %s é inválido" % cfm)
        if self.v == 4 and m == "aesv3":
            raise ErroCriptografia("/V 4 com /CFM AESV3 é inválido")
        return m

    def metodo_por_nome(self, nome):
        """Método de um filtro nomeado (filtro `Crypt` de um fluxo)."""
        return self._metodo_cf(nome)

    # -- chave de arquivo
    def _calcular_chave(self, enc, senha):
        def baixo(nome, tam=None):
            v = enc.get(nome)
            if not isinstance(v, (bytes, bytearray)):
                raise ErroCriptografia("dicionário /Encrypt sem /%s" % nome)
            return bytes(v[:tam] if tam else v)

        if self.r in (5, 6):
            if self.v != 5:
                raise ErroCriptografia("/R %d exige /V 5" % self.r)
            u = baixo("U", 48)
            ue = baixo("UE", 32)
            if len(u) < 48 or len(ue) < 32:
                raise ErroCriptografia("/U ou /UE curtos demais para /R %d" % self.r)
            h = (lambda s, sal: hashlib.sha256(s + sal).digest()) if self.r == 5 else hash_r6
            if h(senha, u[32:40]) != u[:32]:
                raise PdfComSenha(MSG_SENHA)
            ik = h(senha, u[40:48])
            self.chave = aes_cbc_decifrar(ik, bytes(16), ue)
            return
        if self.r not in (2, 3, 4):
            raise ErroCriptografia("criptografia não suportada: /R %d" % self.r)
        o = baixo("O", 32)
        u = baixo("U", 32)
        p = enc.get("P")
        if not isinstance(p, (int, float)):
            raise ErroCriptografia("dicionário /Encrypt sem /P")
        if self.v == 1:
            n = 5
        elif self.v == 4:
            ln = enc.get("Length")
            n = int(ln) // 8 if isinstance(ln, (int, float)) and 40 <= ln <= 128 and ln % 8 == 0 else 16
        else:
            ln = enc.get("Length", 40)
            n = int(ln) // 8 if isinstance(ln, (int, float)) and 40 <= ln <= 128 else 5
        if self.r == 2:
            n = 5
        # Algoritmo 2
        h = hashlib.md5((senha[:32] + PREENCHIMENTO)[:32])
        h.update(o)
        h.update(struct.pack("<I", int(p) & 0xFFFFFFFF))
        h.update(self.id0)
        if self.r >= 4 and not self.cripta_metadados:
            h.update(b"\xff\xff\xff\xff")
        d = h.digest()
        if self.r >= 3:
            for _ in range(50):
                d = hashlib.md5(d[:n]).digest()
        chave = d[:n]
        # Algoritmos 4/5: confere /U com a senha de usuário vazia
        if self.r == 2:
            ok = rc4(chave, PREENCHIMENTO) == u
        else:
            x = rc4(chave, hashlib.md5(PREENCHIMENTO + self.id0).digest())
            for i in range(1, 20):
                x = rc4(bytes(b ^ i for b in chave), x)
            ok = x == u[:16]
        if not ok:
            raise PdfComSenha(MSG_SENHA)
        self.chave = chave

    # -- decifragem
    def _chave_objeto(self, num, ger, aes):
        if self.v == 5:
            return self.chave
        d = self.chave + struct.pack("<I", num)[:3] + struct.pack("<I", ger)[:2] + (b"sAlT" if aes else b"")
        return hashlib.md5(d).digest()[:min(len(self.chave) + 5, 16)]

    def decifrar(self, dados: bytes, num: int, ger: int, metodo: str) -> bytes:
        if metodo == "identity" or not dados:
            return dados
        if metodo == "rc4":
            return rc4(self._chave_objeto(num, ger, False), dados)
        return aes_pdf_decifrar(self._chave_objeto(num, ger, True), dados)

    def decifrar_string(self, dados: bytes, num: int, ger: int) -> bytes:
        return self.decifrar(dados, num, ger, self.metodo_str)


MSG_SENHA = ("este PDF exige senha para abrir (a senha de usuário vazia não serve): o extrator só lê PDF sem senha "
             "de abertura; baixe uma cópia sem senha ou remova a proteção antes")
