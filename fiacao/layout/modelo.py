"""Cena: o build arrumado para o desenho (sem nenhuma coordenada de desenho e sem nenhum dado de um PC específico).

`montar_cena(build)` lê o build (schema 1.0 a 1.2) e devolve a lista de itens numerados (cabos, portas livres úteis,
ligações soltas), os encaixes sem cabo (placa de vídeo no slot), os fans com sentido do ar, os conectores da placa e os
avisos de dado que falta (`SEM_POSICAO`...). A numeração segue uma ordem fixa por categoria (docs/INTEGRACAO_LAYOUT.md,
seção 3): motores, LEDs (cadeias e portas livres), Molex/SATA, 24 pinos, CPU, PCIe, painel frontal, o resto.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .. import i18n, normas, rules
from ..i18n import tr
from ..util import canonicalizar

# ---------------------------------------------------------------- tabelas fixas (por tipo de porta, não por modelo)

CLASSE_POR_TIPO = {
    "fan_4pin_pwm": "pwm", "fan_3pin_dc": "dc", "argb_3pin_5v": "argb", "rgb_4pin_12v": "rgb",
    "molex_4pin": "molex", "sata_power": "molex",
    "atx_24pin": "pwr", "eps_cpu_8pin": "pwr", "atx12v_4pin": "pwr", "pcie_8pin": "pwr", "pcie_6pin": "pwr", "pcie_slot_x16": "pwr",
    "f_panel": "fp", "usb3_19pin": "fp", "usb2_9pin": "fp", "audio_hd": "fp", "botao_2pin": "fp",
    "outro": "outro",
}
CAMADA_POR_CLASSE = {"pwm": "energia", "dc": "energia", "molex": "energia", "pwr": "energia", "outro": "energia",
                     "argb": "led", "rgb": "led", "fp": "led", "free": "led", "danger": "led"}
RANK_TIPO = {
    "fan_4pin_pwm": 0, "fan_3pin_dc": 0, "argb_3pin_5v": 1, "rgb_4pin_12v": 2, "molex_4pin": 3, "sata_power": 3,
    "atx_24pin": 4, "eps_cpu_8pin": 5, "atx12v_4pin": 5, "pcie_8pin": 6, "pcie_6pin": 6, "pcie_slot_x16": 6,
    "f_panel": 7, "usb3_19pin": 7, "usb2_9pin": 7, "audio_hd": 7, "botao_2pin": 7, "outro": 8,
}
RANK_LIVRE = 1.5
RANK_SOLTO = 9
ROTULO_TIPO = {
    "fan_4pin_pwm": "Fan de 4 pinos (PWM)", "fan_3pin_dc": "Fan de 3 pinos (DC)", "argb_3pin_5v": "ARGB de 3 pinos",
    "rgb_4pin_12v": "RGB de 4 pinos", "sata_power": "Energia SATA", "botao_2pin": "Botão de 2 pinos",
    "molex_4pin": "Molex de 4 pinos", "atx_24pin": "24 pinos", "eps_cpu_8pin": "CPU 4+4 pinos", "atx12v_4pin": "CPU 4 pinos",
    "pcie_8pin": "PCIe 6+2 (8 pinos)", "pcie_6pin": "PCIe 6 pinos", "pcie_slot_x16": "slot PCIe x16", "f_panel": "painel frontal",
    "usb3_19pin": "USB 3.0 (19 pinos)", "usb2_9pin": "USB 2.0 (9 pinos)", "audio_hd": "áudio HD", "outro": "conector",
}
LUZ_POR_ILUMINACAO = {"argb": "argb", "rgb_fixo": "rgb"}


def rotulo_tipo(tipo, padrao=None) -> str:
    """Rótulo do tipo de porta no idioma atual (ROTULO_TIPO é o texto-fonte em pt-BR)."""
    v = ROTULO_TIPO.get(tipo, padrao)
    return tr(v) if isinstance(v, str) and v else v


tr_dado = i18n.tr_dado     # textos dos dados: ver fiacao.i18n.tr_dado
TIPO_SLOT = "pcie_slot_x16"


def citacao_fonte(fontes: dict, fonte_id) -> str | None:
    """Como citar uma fonte num texto curto: 'manual p. 14', 'exemplo.com', 'padrão de mercado'."""
    from urllib.parse import urlsplit
    s = fontes.get(fonte_id) if fonte_id else None
    if not s:
        return None
    if s.get("pagina") and s["tipo"] in ("manual", "pesquisa_fabricante", "pagina_fabricante"):
        return tr("manual p. {pagina}", pagina=s["pagina"])
    if s.get("url"):
        host = urlsplit(s["url"]).netloc.removeprefix("www.")
        if host:
            return host
    if s["tipo"] == "padrao_industria":
        return tr("padrão de mercado")
    if s["tipo"] == "observacao_usuario":
        return tr("observação do usuário")
    return tr("fonte {id}", id=s["id"])


def fmt_mm(v) -> str:
    """Número no idioma atual, sem zeros à direita: 269 -> '269', 24.4 -> '24,4' (pt-BR) ou '24.4' (inglês)."""
    from ..i18n import decimal_sep
    v = float(v)
    s = f"{v:.1f}".rstrip("0").rstrip(".") if v != int(v) else str(int(v))
    return s.replace(".", decimal_sep())


def nome_curto(comp: dict) -> str:
    return tr_dado(comp.get("nome_curto") or comp.get("nome") or comp["modelo"])


def nome_maiusculo(comp: dict) -> str:
    n = nome_curto(comp)
    return n[:1].upper() + n[1:]


def marca_modelo(comp: dict) -> str:
    return f"{comp['marca']} {comp['modelo']}"


@dataclass
class Fan:
    id: str
    rotulo: str
    comp: dict
    mid: str                    # id da montagem do gabinete
    local: str                  # frente | topo | traseira | shroud | lateral | inferior
    sentido: str | None         # entrada | saida
    tamanho: float | None       # mm (None = sem medida: desenhado tracejado)
    espessura: float | None
    luz: str | None             # argb | rgb
    no_radiador: bool
    retirado: bool


@dataclass
class Item:
    n: object                   # número (int) ou None
    id: str                     # cabo7, livre5, solto12
    tipo: str                   # cabo | livre | solto
    classe: str
    camadas: tuple
    conexoes: list = field(default_factory=list)
    cadeia: dict | None = None
    tipo_porta: str = ""        # tipo do plugue de origem
    destino: tuple | None = None        # (comp, porta) onde o cabo termina (placa, placa de vídeo, fonte...)
    alvo_placa: tuple | None = None     # (comp, porta) da placa-mãe, se o cabo termina nela
    origem: str = ""            # id do componente de onde o cabo sai (primeiro da cadeia)
    cabo: str = ""
    de: str = ""
    para: str = ""
    status: str = "pendente"


@dataclass
class Encaixe:
    comp: str                   # placa de vídeo
    slot: tuple                 # (placa-mãe, porta do slot)
    conexao: dict


@dataclass
class Conector:
    ref: tuple
    nome: str
    x: float | None             # mm a partir do canto superior esquerdo da placa; None = sem posição
    y: float | None
    esquematico: bool = False   # posição gerada pelo motor (placa sem desenho), não a real


class Cena:
    def __init__(self, build: dict):
        b = normas.efetivo(canonicalizar(build))   # valores fixados pela norma do conector entram no desenho
        self.build = b
        self.comps = {c["id"]: c for c in b["components"]}
        self.idx = rules.Indice(b)
        self.portas = {(c["id"], p["id"]): p for c in b["components"] for p in c["portas"]}
        self.fontes = {s["id"]: s for s in b["sources"]}
        self.avisos: list[dict] = []

        por_tipo = lambda t: [c for c in b["components"] if c["tipo"] == t]  # noqa: E731
        self.placa = (por_tipo("placa_mae") or [None])[0]
        self.gab = (por_tipo("gabinete") or [None])[0]
        self.psus = por_tipo("fonte")
        self.gpus = por_tipo("placa_video")
        self.bombas = por_tipo("bomba")
        self.coolers = por_tipo("cooler_ar")          # air cooler de torre (sobre o socket, como a bomba)
        self.montagem = b.get("montagem")
        self.mont_gab = {m["id"]: m for m in (self.gab or {}).get("montagens") or []}
        self.arquitetura = (self.gab or {}).get("arquitetura") or "convencional"      # convencional | camara_dupla
        rad = (self.montagem or {}).get("radiador")
        self.decisao = rad
        self.radiador = self.comps.get(rad.get("componente")) if rad and rad.get("componente") else None
        self.fans = self._fans()
        self.encaixes: list[Encaixe] = []
        self.itens: list[Item] = []
        self.perigos: list[tuple] = []
        self.conectores: dict[tuple, Conector] = {}
        self._montar_itens()
        self._conectores()

    # ------------------------------------------------------------ fans
    def _fans(self) -> list[Fan]:
        out = []
        for f in (self.montagem or {}).get("fans") or []:
            comp = self.comps.get(f["componente"])
            m = self.mont_gab.get(f["montagem"])
            if comp is None or m is None:
                continue
            tam = f.get("tamanho_mm") or comp.get("tamanho_mm")
            dim = comp.get("dimensoes_mm") or {}
            out.append(Fan(f["id"], f.get("rotulo") or nome_curto(comp), comp, f["montagem"], m["local"], f.get("sentido"),
                           float(tam) if tam else None, float(dim["profundidade"]) if dim.get("profundidade") else None,
                           LUZ_POR_ILUMINACAO.get(comp.get("iluminacao")), bool(f.get("no_radiador")), bool(f.get("retirado"))))
        return out

    # ------------------------------------------------------------ itens numerados
    def _classe(self, tipo: str) -> str:
        return CLASSE_POR_TIPO.get(tipo, "outro")

    def _ref(self, r) -> tuple:
        return (r["componente"], r["porta"])

    def _montar_itens(self) -> None:
        b = self.build
        cxs = sorted(b["connections"], key=lambda x: x["id"])
        em_cadeia: set[str] = set()
        cadeias: list[tuple[dict, list[dict]]] = []
        for ch in sorted(b["chains"], key=lambda x: x["id"]):
            elos = []
            saida = self._ref(ch["saida"])
            tipo_saida = (self.portas.get(saida) or {}).get("tipo")
            anterior = None
            for j, dev in enumerate(ch["dispositivos"]):
                # elo = ligação do mesmo tipo de conector da saída (duas peças podem ter mais de uma ligação entre si)
                cand = [cx for cx in cxs if cx["origem"]["componente"] == dev and cx["destino"] is not None
                        and cx["id"] not in em_cadeia
                        and (self.portas.get(self._ref(cx["origem"])) or {}).get("tipo") == tipo_saida
                        and ((self._ref(cx["destino"]) == saida) if j == 0 else cx["destino"]["componente"] == anterior)]
                if not cand:
                    break
                elos.append(cand[0])
                em_cadeia.add(cand[0]["id"])
                anterior = dev
            if elos:
                cadeias.append((ch, elos))

        brutos: list[tuple[float, int, Item]] = []
        ordem = 0

        def novo(rank, item):
            nonlocal ordem
            brutos.append((rank, ordem, item))
            ordem += 1

        for ch, elos in cadeias:
            primeiro = elos[0]
            o = self._ref(primeiro["origem"])
            tipo = self.portas[o]["tipo"] if o in self.portas else "outro"
            classe = self._classe(tipo)
            it = Item(None, "", "cabo", classe, (CAMADA_POR_CLASSE[classe],), conexoes=elos, cadeia=ch, tipo_porta=tipo,
                      destino=self._ref(primeiro["destino"]), origem=primeiro["origem"]["componente"],
                      status=self._status(elos))
            novo(RANK_TIPO.get(tipo, 8), it)
        slots_vistos = set()
        for cx in cxs:
            if cx["id"] in em_cadeia:
                continue
            o = self._ref(cx["origem"])
            po = self.portas.get(o)
            if po is None:
                continue
            tipo = po["tipo"]
            d = self._ref(cx["destino"]) if cx["destino"] is not None else None
            if d is not None and tipo == TIPO_SLOT and self.portas.get(d, {}).get("tipo") == TIPO_SLOT:
                self.encaixes.append(Encaixe(o[0], d, cx))
                slots_vistos.add(cx["id"])
                continue
            classe = self._classe(tipo)
            if d is None:
                it = Item(None, "", "solto", classe, (), conexoes=[cx], tipo_porta=tipo, origem=o[0], status=cx["status"])
                novo(RANK_SOLTO, it)
                continue
            camadas = {CAMADA_POR_CLASSE[classe]}
            if classe == "molex" and self._alimenta_led(o[0], d[0]):
                camadas = {"energia", "led"}      # o mesmo cabo alimenta o motor e o LED fixo
            it = Item(None, "", "cabo", classe, tuple(sorted(camadas)), conexoes=[cx], tipo_porta=tipo, destino=d,
                      origem=o[0], status=cx["status"])
            novo(RANK_TIPO.get(tipo, 8), it)

        # ARGB livre (porta de teste) e RGB 12 V sem uso (risco) da placa-mãe
        placa = self.placa
        usadas = set(self.idx.por_destino)
        if placa is not None:
            tem_argb = any(it.classe == "argb" for _, _, it in brutos)
            for p in sorted(placa["portas"], key=lambda x: x["id"]):
                ref = (placa["id"], p["id"])
                if p["papel"] != "header" or ref in usadas:
                    continue
                if p["tipo"] == "argb_3pin_5v":
                    novo(RANK_LIVRE, Item(None, "", "livre", "free", ("led",), tipo_porta=p["tipo"], destino=ref, alvo_placa=ref))
                elif p["tipo"] == "rgb_4pin_12v" and tem_argb:
                    self.perigos.append(ref)

        brutos.sort(key=lambda t: (t[0], t[1]))
        for n, (_, _, it) in enumerate(brutos, 1):
            it.n = n
            it.id = {"cabo": f"cabo{n}", "livre": f"livre{n}", "solto": f"solto{n}"}[it.tipo]
            if it.tipo == "cabo" and it.destino is not None and it.destino[0] == (placa or {}).get("id"):
                it.alvo_placa = it.destino
            self._textos(it)
        self.itens = [it for _, _, it in brutos]

    def _status(self, elos) -> str:
        sts = {c["status"] for c in elos}
        return "pendente" if "pendente" in sts else ("feito" if sts == {"feito"} else sorted(sts)[0])

    def _alimenta_led(self, a: str, b: str) -> bool:
        for cid in (a, b):
            c = self.comps.get(cid)
            if c and c["tipo"] not in ("fonte", "placa_mae") and c.get("iluminacao") in LUZ_POR_ILUMINACAO:
                return True
        return False

    # ------------------------------------------------------------ textos da tabela
    def _rotulo_comp(self, cid: str) -> str:
        c = self.comps.get(cid)
        if c is None:
            return cid
        if c["tipo"] == "gabinete":
            return tr("Painel do {nome}", nome=nome_curto(c))
        return nome_maiusculo(c)

    def _para_texto(self, ref: tuple) -> str:
        p = self.portas.get(ref)
        base = tr_dado(p["nome"]) if p else f"{ref[0]}.{ref[1]}"
        c = self.comps.get(ref[0])
        if c and c["tipo"] == "placa_video":
            enc = next((e for e in self.encaixes if e.comp == c["id"]), None)
            slot = tr_dado(self.portas[enc.slot]["nome"]) if enc else None
            return marca_modelo(c) + (tr(" no {slot}", slot=slot) if slot else "")
        return base

    def _textos(self, it: Item) -> None:
        if it.tipo == "livre":
            it.cabo, it.de, it.para = "—", "—", tr("{nome} livre, porta de teste", nome=self.portas[it.destino]["nome"])
            it.status = "livre"
            return
        cx = it.conexoes[0]
        if it.cadeia is not None:
            nomes = [nome_curto(self.comps[d]) for d in it.cadeia["dispositivos"] if d in self.comps]
            p0 = self.portas[self._ref(cx["origem"])]
            tens = rules._verificado(p0["tensao_v"])
            cit = citacao_fonte(self.fontes, p0["tensao_v"]["fonte"]) if tens else None
            extra = f"{rules.fmt_decimal(rules.para_decimal(p0['tensao_v']['valor']))} V" + (f", {cit}" if cit else "") if tens else ""
            rot = ROTULO_TIPO.get(it.tipo_porta, "").replace(" de 3 pinos", "")
            rot = tr(rot) if rot else rot
            it.cabo = (tr("{rot} em cadeia (3 pinos{extra})", rot=rot, extra=f", {extra}" if extra else "")
                       if it.tipo_porta == "argb_3pin_5v" else tr("{rot} em cadeia", rot=rot))
            it.de = " → ".join(nomes)
            it.para = self._para_texto(it.destino)
            return
        it.cabo = cx["cabo"]
        it.de = self._rotulo_comp(cx["origem"]["componente"])
        it.para = tr("— (solto de propósito)") if cx["destino"] is None else self._para_texto(self._ref(cx["destino"]))

    # ------------------------------------------------------------ conectores da placa
    def _conectores(self) -> None:
        placa = self.placa
        if placa is None:
            return
        for p in placa["portas"]:
            co = p.get("coordenadas")
            ref = (placa["id"], p["id"])
            self.conectores[ref] = Conector(ref, p["nome"], co["x"] if co else None, co["y"] if co else None)

    @property
    def placa_tem_arte(self) -> bool:
        return bool(self.placa and self.placa.get("ilustracao"))

    def precisa_de_posicao(self) -> list[tuple]:
        """Portas da placa que o desenho usa (cabos, livres, risco, slot da placa de vídeo)."""
        refs = []
        for it in self.itens:
            if it.alvo_placa is not None:
                refs.append(it.alvo_placa)
        refs += self.perigos
        refs += [e.slot for e in self.encaixes if self.placa and e.slot[0] == self.placa["id"]]
        vistos, out = set(), []
        for r in refs:
            if r not in vistos and r in self.conectores:
                vistos.add(r)
                out.append(r)
        return out

    def tem_posicao(self, ref) -> bool:
        c = self.conectores.get(ref)
        return c is not None and c.x is not None

    def avisar(self, codigo: str, mensagem: str, refs=()) -> None:
        a = {"codigo": codigo, "mensagem": mensagem, "refs": list(refs)}
        if a not in self.avisos:
            self.avisos.append(a)

    def conferir_posicoes(self) -> None:
        """Placa com desenho: porta usada sem coordenada vira só linha de tabela, com aviso SEM_POSICAO."""
        if self.placa is None:
            return
        for ref in self.precisa_de_posicao():
            if not self.tem_posicao(ref) and self.placa_tem_arte:
                nome = self.portas[ref]["nome"]
                self.avisar("SEM_POSICAO", tr("{nome} não tem coordenada no catálogo: fica só na tabela, sem marca no desenho da placa.", nome=nome), [f"{ref[0]}.{ref[1]}"])
