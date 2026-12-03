"""QR Code (ISO/IEC 18004) em modo byte, correção M, versões 1 a 10: o bastante para o Pix copia e cola.

Só biblioteca padrão. Saídas: matriz de booleanos (True = escuro), SVG e texto para terminal.
"""

# versão: (total de codewords, codewords de correção por bloco, número de blocos) para o nível M
_TABELA_M = {1: (26, 10, 1), 2: (44, 16, 1), 3: (70, 26, 1), 4: (100, 18, 2), 5: (134, 24, 2),
             6: (172, 16, 4), 7: (196, 18, 4), 8: (242, 22, 4), 9: (292, 22, 5), 10: (346, 26, 5)}
_ALINHAMENTO = {1: [], 2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30], 6: [6, 34],
                7: [6, 22, 38], 8: [6, 24, 42], 9: [6, 26, 46], 10: [6, 28, 50]}
_BITS_FORMATO_M = 0  # L=1, M=0, Q=3, H=2


def _mul(x: int, y: int) -> int:
    z = 0
    for i in range(7, -1, -1):
        z = (z << 1) ^ ((z >> 7) * 0x11D)
        z ^= ((y >> i) & 1) * x
    return z


def _divisor(grau: int) -> list[int]:
    r = [0] * (grau - 1) + [1]
    raiz = 1
    for _ in range(grau):
        for j in range(grau):
            r[j] = _mul(r[j], raiz)
            if j + 1 < grau:
                r[j] ^= r[j + 1]
        raiz = _mul(raiz, 0x02)
    return r


def _resto(dados: list[int], divisor: list[int]) -> list[int]:
    r = [0] * len(divisor)
    for b in dados:
        fator = b ^ r.pop(0)
        r.append(0)
        for i, coef in enumerate(divisor):
            r[i] ^= _mul(coef, fator)
    return r


def _capacidade_dados(versao: int) -> int:
    total, ecc, blocos = _TABELA_M[versao]
    return total - ecc * blocos


def _versao_para(n_bytes: int) -> int:
    for v in _TABELA_M:
        bits_cont = 8 if v < 10 else 16
        if 4 + bits_cont + 8 * n_bytes <= _capacidade_dados(v) * 8:
            return v
    raise ValueError(f"texto grande demais para o QR ({n_bytes} bytes; máximo da versão 10)")


def _codewords(dados: bytes, versao: int) -> list[int]:
    bits: list[int] = []

    def por(valor, n):
        bits.extend((valor >> i) & 1 for i in range(n - 1, -1, -1))

    por(0b0100, 4)
    por(len(dados), 8 if versao < 10 else 16)
    for b in dados:
        por(b, 8)
    cap = _capacidade_dados(versao) * 8
    por(0, min(4, cap - len(bits)))
    por(0, (-len(bits)) % 8)
    cw = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
    pad = 0xEC
    while len(cw) < cap // 8:
        cw.append(pad)
        pad ^= 0xEC ^ 0x11
    # blocos, correção e intercalação
    total, ecc, nblocos = _TABELA_M[versao]
    curtos = nblocos - total % nblocos
    tam_curto = total // nblocos
    div = _divisor(ecc)
    blocos, k = [], 0
    for i in range(nblocos):
        n = tam_curto - ecc + (0 if i < curtos else 1)
        dat = cw[k:k + n]
        k += n
        correcao = _resto(dat, div)
        if i < curtos:
            dat = dat + [0]
        blocos.append(dat + correcao)
    out = []
    for i in range(len(blocos[0])):
        for j, blk in enumerate(blocos):
            if i != tam_curto - ecc or j >= curtos:
                out.append(blk[i])
    return out


class _Matriz:
    def __init__(self, versao: int):
        self.v = versao
        self.n = versao * 4 + 17
        self.m = [[False] * self.n for _ in range(self.n)]
        self.fixo = [[False] * self.n for _ in range(self.n)]

    def pos(self, x, y, escuro):
        self.m[y][x] = escuro
        self.fixo[y][x] = True

    def funcoes(self):
        n = self.n
        for i in range(n):
            self.pos(6, i, i % 2 == 0)
            self.pos(i, 6, i % 2 == 0)
        for cx, cy in ((3, 3), (n - 4, 3), (3, n - 4)):
            for dy in range(-4, 5):
                for dx in range(-4, 5):
                    x, y = cx + dx, cy + dy
                    if 0 <= x < n and 0 <= y < n:
                        self.pos(x, y, max(abs(dx), abs(dy)) not in (2, 4))
        al = _ALINHAMENTO[self.v]
        for i, a in enumerate(al):
            for j, b in enumerate(al):
                if (i == 0 and j == 0) or (i == 0 and j == len(al) - 1) or (i == len(al) - 1 and j == 0):
                    continue
                for dy in range(-2, 3):
                    for dx in range(-2, 3):
                        self.pos(a + dx, b + dy, max(abs(dx), abs(dy)) != 1)
        self.formato(0)
        self.versao()

    def formato(self, mascara):
        dado = _BITS_FORMATO_M << 3 | mascara
        r = dado
        for _ in range(10):
            r = (r << 1) ^ ((r >> 9) * 0x537)
        bits = (dado << 10 | r) ^ 0x5412
        b = lambda i: (bits >> i) & 1 == 1  # noqa: E731
        n = self.n
        for i in range(6):
            self.pos(8, i, b(i))
        self.pos(8, 7, b(6))
        self.pos(8, 8, b(7))
        self.pos(7, 8, b(8))
        for i in range(9, 15):
            self.pos(14 - i, 8, b(i))
        for i in range(8):
            self.pos(n - 1 - i, 8, b(i))
        for i in range(8, 15):
            self.pos(8, n - 15 + i, b(i))
        self.pos(8, n - 8, True)

    def versao(self):
        if self.v < 7:
            return
        r = self.v
        for _ in range(12):
            r = (r << 1) ^ ((r >> 11) * 0x1F25)
        bits = self.v << 12 | r
        for i in range(18):
            escuro = (bits >> i) & 1 == 1
            a, b = self.n - 11 + i % 3, i // 3
            self.pos(a, b, escuro)
            self.pos(b, a, escuro)

    def dados(self, cw):
        n, i, total = self.n, 0, len(cw) * 8
        direita = n - 1
        while direita >= 1:
            if direita == 6:
                direita = 5
            for vert in range(n):
                for j in range(2):
                    x = direita - j
                    subindo = ((direita + 1) & 2) == 0
                    y = n - 1 - vert if subindo else vert
                    if not self.fixo[y][x] and i < total:
                        self.m[y][x] = (cw[i >> 3] >> (7 - (i & 7))) & 1 == 1
                        i += 1
            direita -= 2

    def mascarar(self, k):
        f = (lambda x, y: (x + y) % 2 == 0, lambda x, y: y % 2 == 0, lambda x, y: x % 3 == 0,
             lambda x, y: (x + y) % 3 == 0, lambda x, y: (x // 3 + y // 2) % 2 == 0,
             lambda x, y: x * y % 2 + x * y % 3 == 0, lambda x, y: (x * y % 2 + x * y % 3) % 2 == 0,
             lambda x, y: ((x + y) % 2 + x * y % 3) % 2 == 0)[k]
        for y in range(self.n):
            for x in range(self.n):
                if not self.fixo[y][x] and f(x, y):
                    self.m[y][x] = not self.m[y][x]

    def penalidade(self) -> int:
        n, m, p = self.n, self.m, 0
        linhas = [m[y] for y in range(n)] + [[m[y][x] for y in range(n)] for x in range(n)]
        padrao = (True, False, True, True, True, False, True)
        for ln in linhas:
            run, cor = 0, None
            for c in ln:
                if c == cor:
                    run += 1
                else:
                    if run >= 5:
                        p += 3 + run - 5
                    run, cor = 1, c
            if run >= 5:
                p += 3 + run - 5
            ext = [False] * 4 + list(ln) + [False] * 4
            for i in range(len(ext) - 6):
                if tuple(ext[i:i + 7]) == padrao:
                    antes = not any(ext[max(0, i - 4):i]) and i >= 4
                    depois = not any(ext[i + 7:i + 11]) and i + 11 <= len(ext)
                    if antes or depois:
                        p += 40
        for y in range(n - 1):
            for x in range(n - 1):
                if m[y][x] == m[y][x + 1] == m[y + 1][x] == m[y + 1][x + 1]:
                    p += 3
        escuros = sum(map(sum, m))
        total = n * n
        p += ((abs(escuros * 20 - total * 10) + total - 1) // total - 1) * 10
        return p


def matriz(texto: str) -> list[list[bool]]:
    dados = texto.encode("utf-8")
    v = _versao_para(len(dados))
    cw = _codewords(dados, v)
    q = _Matriz(v)
    q.funcoes()
    q.dados(cw)
    melhor, menor = 0, None
    for k in range(8):
        q.mascarar(k)
        q.formato(k)
        pen = q.penalidade()
        if menor is None or pen < menor:
            melhor, menor = k, pen
        q.mascarar(k)
    q.mascarar(melhor)
    q.formato(melhor)
    return q.m


def svg(texto: str, modulo: int = 6, margem: int = 4, titulo: str = "QR Code") -> str:
    m = matriz(texto)
    n = len(m) + 2 * margem
    caminho = "".join(f"M{x + margem},{y + margem}h1v1h-1z" for y, ln in enumerate(m) for x, c in enumerate(ln) if c)
    lado = n * modulo
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{lado}" height="{lado}" viewBox="0 0 {n} {n}" '
            f'shape-rendering="crispEdges" role="img" aria-label="{titulo}"><title>{titulo}</title>'
            f'<rect width="{n}" height="{n}" fill="#fff"/><path fill="#000" d="{caminho}"/></svg>\n')


def texto_terminal(texto: str, margem: int = 2) -> str:
    """Dois módulos por caractere (meio-bloco), claro sobre escuro invertido para terminais de fundo escuro."""
    m = matriz(texto)
    n = len(m)
    claro = lambda y, x: not (0 <= y < n and 0 <= x < n and m[y][x])  # noqa: E731
    linhas = []
    for y in range(-margem, n + margem, 2):
        ln = ""
        for x in range(-margem, n + margem):
            a, b = claro(y, x), claro(y + 1, x)
            ln += "█" if a and b else "▀" if a else "▄" if b else " "
        linhas.append(ln)
    return "\n".join(linhas)
