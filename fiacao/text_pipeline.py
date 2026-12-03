"""Texto -> build JSON (etapa 1 do pipeline).

Formato de entrada (uma diretiva por linha; `#` abre comentário de linha inteira):

    build ID "Nome" AAAA-MM-DD
    observacoes "texto livre"
    fonte ID = TIPO | descricao="..." | url=... | pagina=... | data=AAAA-MM-DD [| confirmado_por=usuario | confirmado_em=AAAA-MM-DD]
    componente ID = Marca | Modelo | rev=null | bios=2.D1 | nome="..." | tipo=...
    ligar COMP.PORTA -> COMP.PORTA | cabo="..." | feito [| polaridade_conferida] [| nota="..."] [| id=...]
    ligar COMP.PORTA -> - | cabo="..." | intencionalmente_desconectado
    cadeia ID = COMP.PORTA : disp1, disp2, disp3
    bios COMP | versoes=2.D1 | menu=Menu > Item | config=... | valor=... | pendente [| motivo=...] [| fonte=ID] [| id=...]
    montagem radiador = MONTAGEM | componente=ID | aprovado_por="Nome" | aprovado_em=AAAA-MM-DD
    opcao MONTAGEM | titulo="..." | situacao=recomendada|consta_na_ficha|nao_consta_na_ficha | resumo="..." | ponto="..." (repetível) | fonte=ID | nota_fonte="..."
    fan ID = COMP | rotulo=F1 | montagem=MONTAGEM | sentido=entrada|saida | tamanho=140 | fonte=ID [| no_radiador] [| retirado]

Status de `bios`: `aplicado`, `pendente` ou `conferir_no_primeiro_boot`. `versoes=` é texto livre separado por
vírgula (ex.: `versoes=manual Rev. 1201`). PC desmontado: `bios=desconhecida` no componente.

As diretivas `observacoes`, `fonte` e as chaves `nome=`, `tipo=`, `nota=`, `motivo=`, `fonte=`, `id=`,
`polaridade_conferida` são extensões ao exemplo do DESIGN (que mostra só o essencial).

`confirmado_por=usuario` e `confirmado_em=` (sempre juntos) só servem para registrar que o usuário já confirmou uma
fonte `pesquisa_fabricante` na etapa 3. Fonte declarada aqui nunca sustenta valor elétrico: tensões e correntes
vêm só do catálogo (ou ficam `nao_verificado`).

Revisão: `rev=1.1` casa a entrada de catálogo de revisão 1.1 ou, se não houver, a entrada cujas
`revisao_candidatas` contêm 1.1 (o componente fica com a revisão informada). Com `rev=null`, a entrada de revisão
nula entra com as suas `revisao_candidatas`. `schema_version` sai 1.1 quando o build usa algo da Fase 1b.

Componente fora do catálogo: `catalogo: "nao_encontrado"` e `portas: []`. Nunca se inventa porta.

Layout em escala (schema 1.2): `nome_curto=R1` no componente dá o rótulo do desenho. As diretivas `montagem`, `opcao` e
`fan` gravam o bloco `montagem` (decisão aprovada pelo usuário e o sentido do ar de cada fan). Quando o build usa o
layout (algum componente com ilustração, form factor ou montagens no catálogo, ou do tipo gabinete/placa_video, ou
alguma diretiva acima), os dados de layout do catálogo (medidas com fonte, coordenadas...) vão para o build e o
`schema_version` sai 1.2. Build sem nada disso sai exatamente como antes.
"""

from __future__ import annotations

import copy
import re

from . import curadoria
from .catalog import CAMPOS_LAYOUT, Catalogo, ErroCatalogo, fontes_do_layout, normalizar
from .i18n import tr
from .util import canonicalizar

STATUS = ("feito", "planejada", "pendente", "intencionalmente_desconectado")
STATUS_BIOS = ("aplicado", "pendente", "conferir_no_primeiro_boot")
RE_ID = re.compile(r"^[a-z0-9][a-z0-9_.-]*$")
RE_KV = re.compile(r"^([a-z_]+)\s*=\s*(.*)$", re.S)


class ErroEntrada(Exception):
    """Entrada de texto inválida; `erros` traz 'linha N: mensagem'."""

    def __init__(self, erros: list[str]):
        super().__init__("\n".join(erros))
        self.erros = erros


def _dividir(texto: str) -> list[str]:
    """Divide por '|' fora de aspas duplas."""
    partes, atual, aspas = [], [], False
    for ch in texto:
        if ch == '"':
            aspas = not aspas
            atual.append(ch)
        elif ch == "|" and not aspas:
            partes.append("".join(atual).strip())
            atual = []
        else:
            atual.append(ch)
    if aspas:
        raise ValueError(tr("aspas não fechadas"))
    partes.append("".join(atual).strip())
    return partes


def _valor(txt: str) -> str:
    txt = txt.strip()
    if len(txt) >= 2 and txt[0] == '"' and txt[-1] == '"':
        return txt[1:-1]
    return txt


def _kv(seg: str):
    m = RE_KV.match(seg)
    return (m.group(1), _valor(m.group(2))) if m else None


def _tokens_aspas(txt: str) -> list[str]:
    """Divide por espaços respeitando aspas: build sky-two "Sky Two" 2026-11-22."""
    return [a or b for a, b in re.findall(r'"([^"]*)"|(\S+)', txt)]


class _Montador:
    def __init__(self, catalogo: Catalogo):
        self.catalogo = catalogo
        self.erros: list[str] = []
        self.build_info: dict | None = None
        self.sources: dict[str, dict] = {}
        self.components: list[dict] = []
        self.connections: list[dict] = []
        self.chains: list[dict] = []
        self.bios_rules: list[dict] = []
        self.sources_texto: list[dict] = []
        self.entradas: dict[str, dict] = {}  # id do componente -> entrada do catálogo
        self.montagem_radiador: dict | None = None
        self.opcoes: list[dict] = []
        self.fans: list[dict] = []
        self.n_lig = 0
        self.n_bios = 0

    def erro(self, linha: int, msg: str) -> None:
        self.erros.append(tr("linha {linha}: {msg}", linha=linha, msg=msg))

    # --- diretivas ---
    def d_build(self, n: int, resto: str) -> None:
        tok = _tokens_aspas(resto)
        if len(tok) != 3:
            return self.erro(n, tr('esperado: build ID "Nome" AAAA-MM-DD'))
        if self.build_info is not None:
            return self.erro(n, tr("diretiva build repetida"))
        self.build_info = {"id": tok[0], "nome": tok[1], "data": tok[2]}

    def d_observacoes(self, n: int, resto: str) -> None:
        if self.build_info is None:
            return self.erro(n, tr("observacoes deve vir depois de build"))
        self.build_info["observacoes"] = _valor(resto)

    def d_fonte(self, n: int, resto: str, segs: list[str]) -> None:
        m = re.match(r"^(\S+)\s*=\s*(\S+)$", segs[0])
        if not m:
            return self.erro(n, tr("esperado: fonte ID = TIPO | descricao=... | data=..."))
        fonte = {"id": m.group(1), "tipo": m.group(2), "descricao": "", "url": None, "pagina": None, "data_acesso": None}
        for s in segs[1:]:
            kv = _kv(s)
            if kv is None or kv[0] not in ("descricao", "url", "pagina", "data", "confirmado_por", "confirmado_em"):
                return self.erro(n, tr("campo inválido em fonte: {s!r}", s=s))
            chave_ = "data_acesso" if kv[0] == "data" else kv[0]
            fonte[chave_] = kv[1]
        if fonte["data_acesso"] is None:
            return self.erro(n, tr("fonte exige data=AAAA-MM-DD"))
        if ("confirmado_por" in fonte) != ("confirmado_em" in fonte):
            return self.erro(n, tr("confirmado_por e confirmado_em vão juntos"))
        if fonte.get("confirmado_por", "usuario") != "usuario":
            return self.erro(n, tr("confirmado_por só aceita: usuario"))
        self.sources_texto.append(fonte)

    def d_componente(self, n: int, segs: list[str]) -> None:
        m = re.match(r"^(\S+)\s*=\s*(.+)$", segs[0])
        if not m or len(segs) < 2:
            return self.erro(n, tr("esperado: componente ID = Marca | Modelo | rev=... [| bios=...]"))
        cid, marca, modelo = m.group(1), _valor(m.group(2)), _valor(segs[1])
        extras: dict[str, str | None] = {}
        for s in segs[2:]:
            kv = _kv(s)
            if kv is None or kv[0] not in ("rev", "bios", "firmware", "nome", "tipo", "nome_curto"):
                return self.erro(n, tr("campo inválido em componente: {s!r}", s=s))
            extras[kv[0]] = kv[1]
        revisao = extras.get("rev")
        if revisao is not None and revisao.lower() == "null":
            revisao = None
        if "bios" in extras and "firmware" in extras:
            return self.erro(n, tr("use bios= ou firmware=, não os dois"))
        firmware = None
        if "bios" in extras:
            firmware = {"tipo": "bios", "versao": extras["bios"]}
        elif "firmware" in extras:
            firmware = {"tipo": "firmware", "versao": extras["firmware"]}
        try:
            entrada = self.catalogo.buscar(marca, modelo, revisao)
        except ErroCatalogo as exc:
            return self.erro(n, str(exc))
        nivel = curadoria.nivel_no_build(entrada)
        if nivel is not None and nivel["nivel"] == "divergente":
            # montagens discordam: as portas do acervo não são usadas (a peça sai como fora do catálogo)
            comp = {
                "id": cid,
                "tipo": entrada["tipo"],
                "nome": extras.get("nome") or entrada["nome"],
                "marca": entrada["marca"],
                "modelo": entrada["modelo"],
                "revisao": revisao if revisao is not None else entrada["revisao"],
                "firmware": firmware,
                "catalogo": "nao_encontrado",
                "portas": [],
                "curadoria": nivel,
            }
            entrada = None
        elif entrada is not None:
            if "tipo" in extras and extras["tipo"] != entrada["tipo"]:
                return self.erro(n, tr("tipo={tipo} conflita com o catálogo ({tipo_cat})", tipo=extras['tipo'], tipo_cat=entrada['tipo']))
            comp = {
                "id": cid,
                "tipo": entrada["tipo"],
                "nome": extras.get("nome") or entrada["nome"],
                "marca": entrada["marca"],
                "modelo": entrada["modelo"],
                "revisao": entrada["revisao"],
                "firmware": firmware,
                "catalogo": "encontrado",
                "portas": copy.deepcopy(entrada["portas"]),
            }
            candidatas = entrada.get("revisao_candidatas")
            if revisao is not None and normalizar(revisao) != normalizar(entrada["revisao"]):
                comp["revisao"] = revisao  # casou por candidata: vale a revisão que o usuário informou
                candidatas = None
            if candidatas:
                comp["revisao_candidatas"] = list(candidatas)
            if nivel is not None:
                comp["curadoria"] = nivel
            for s in entrada["sources"]:
                existente = self.sources.get(s["id"])
                if existente is not None and existente != s:
                    return self.erro(n, tr("fonte '{id}' do catálogo conflita com outra de mesmo id", id=s['id']))
                self.sources[s["id"]] = copy.deepcopy(s)
            self.entradas[cid] = entrada
        else:
            comp = {
                "id": cid,
                "tipo": extras.get("tipo") or "outro",
                "nome": extras.get("nome") or f"{marca} {modelo}",
                "marca": marca,
                "modelo": modelo,
                "revisao": revisao,
                "firmware": firmware,
                "catalogo": "nao_encontrado",
                "portas": [],
            }
        if extras.get("nome_curto"):
            comp["nome_curto"] = extras["nome_curto"]
        self.components.append(comp)

    @staticmethod
    def _ref(txt: str):
        m = re.match(r"^([^.\s]+)\.(\S+)$", txt)
        if not m:
            return None
        return {"componente": m.group(1), "porta": m.group(2)}

    def d_ligar(self, n: int, segs: list[str]) -> None:
        m = re.match(r"^(\S+)\s*->\s*(\S+)$", segs[0])
        if not m:
            return self.erro(n, tr("esperado: ligar COMP.PORTA -> COMP.PORTA | cabo=... | status"))
        origem = self._ref(m.group(1))
        if origem is None:
            return self.erro(n, tr("origem inválida: {ref!r} (use componente.porta)", ref=m.group(1)))
        if m.group(2) == "-":
            destino = None
        else:
            destino = self._ref(m.group(2))
            if destino is None:
                return self.erro(n, tr("destino inválido: {ref!r} (use componente.porta ou -)", ref=m.group(2)))
        cx: dict = {"origem": origem, "destino": destino}
        status = None
        for s in segs[1:]:
            if s in STATUS:
                if status is not None:
                    return self.erro(n, tr("mais de um status na ligação"))
                status = s
            elif s == "polaridade_conferida":
                cx["polaridade_conferida"] = True
            else:
                kv = _kv(s)
                if kv is None or kv[0] not in ("cabo", "nota", "id"):
                    return self.erro(n, tr("campo inválido em ligar: {s!r}", s=s))
                cx[kv[0]] = kv[1]
        if status is None:
            return self.erro(n, tr("ligação sem status ({lista})", lista=', '.join(STATUS)))
        if "cabo" not in cx:
            return self.erro(n, tr('ligação sem cabo="..."'))
        cx["status"] = status
        self.n_lig += 1
        cx.setdefault("id", f"lig-{self.n_lig:03d}")
        self.connections.append(cx)

    def d_cadeia(self, n: int, resto: str) -> None:
        m = re.match(r"^(\S+)\s*=\s*(\S+)\s*:\s*(.+)$", resto)
        if not m:
            return self.erro(n, tr("esperado: cadeia ID = COMP.PORTA : disp1, disp2"))
        saida = self._ref(m.group(2))
        if saida is None:
            return self.erro(n, tr("saída inválida: {ref!r}", ref=m.group(2)))
        devs = [d.strip() for d in m.group(3).split(",")]
        if not all(devs):
            return self.erro(n, tr("lista de dispositivos com item vazio"))
        self.chains.append({"id": m.group(1), "saida": saida, "dispositivos": devs})

    def d_bios(self, n: int, segs: list[str]) -> None:
        comp = segs[0].strip()
        if not comp or " " in comp:
            return self.erro(n, tr("esperado: bios COMPONENTE | versoes=... | menu=... | config=... | valor=... | status"))
        regra: dict = {"componente": comp, "fonte": None}
        status = None
        for s in segs[1:]:
            if s in STATUS_BIOS:
                if status is not None:
                    return self.erro(n, tr("mais de um status na regra de BIOS"))
                status = s
                continue
            kv = _kv(s)
            if kv is None or kv[0] not in ("versoes", "menu", "config", "valor", "motivo", "fonte", "id"):
                return self.erro(n, tr("campo inválido em bios: {s!r}", s=s))
            k, v = kv
            if k == "versoes":
                regra["bios_versoes"] = [x.strip() for x in v.split(",") if x.strip()]
            elif k == "menu":
                regra["caminho_menu"] = [x.strip() for x in v.split(">") if x.strip()]
            elif k == "config":
                regra["configuracao"] = v
            else:
                regra[k] = v
        faltam = [c for c in ("bios_versoes", "caminho_menu", "configuracao", "valor") if not regra.get(c)]
        if faltam or status is None:
            return self.erro(n, tr("bios incompleto: faltam {lista}", lista=", ".join(faltam + ([] if status else ["status"]))))
        regra["status"] = status
        self.n_bios += 1
        regra.setdefault("id", f"bios-{self.n_bios:03d}")
        self.bios_rules.append(regra)

    def d_montagem(self, n: int, segs: list[str]) -> None:
        m = re.match(r"^radiador\s*=\s*(\S+)$", segs[0])
        if not m:
            return self.erro(n, tr("esperado: montagem radiador = MONTAGEM | aprovado_por=... | aprovado_em=AAAA-MM-DD"))
        if self.montagem_radiador is not None:
            return self.erro(n, tr("diretiva montagem repetida"))
        bloco: dict = {"montagem": m.group(1)}
        for s in segs[1:]:
            kv = _kv(s)
            if kv is None or kv[0] not in ("componente", "aprovado_por", "aprovado_em"):
                return self.erro(n, tr("campo inválido em montagem: {s!r}", s=s))
            bloco[kv[0]] = kv[1]
        faltam = [c for c in ("aprovado_por", "aprovado_em") if c not in bloco]
        if faltam:
            return self.erro(n, tr("montagem incompleta: faltam {lista}", lista=", ".join(faltam)))
        self.montagem_radiador = bloco

    def d_opcao(self, n: int, segs: list[str]) -> None:
        if not segs[0] or " " in segs[0]:
            return self.erro(n, tr("esperado: opcao MONTAGEM | titulo=... | situacao=... | ponto=..."))
        op: dict = {"montagem": segs[0]}
        pontos = []
        for s in segs[1:]:
            kv = _kv(s)
            if kv is None or kv[0] not in ("titulo", "situacao", "resumo", "ponto", "fonte", "nota_fonte"):
                return self.erro(n, tr("campo inválido em opcao: {s!r}", s=s))
            if kv[0] == "ponto":
                pontos.append(kv[1])
            else:
                op[kv[0]] = kv[1]
        if pontos:
            op["pontos"] = pontos
        faltam = [c for c in ("titulo", "situacao") if c not in op]
        if faltam:
            return self.erro(n, tr("opcao incompleta: faltam {lista}", lista=", ".join(faltam)))
        self.opcoes.append(op)

    def d_fan(self, n: int, segs: list[str]) -> None:
        m = re.match(r"^(\S+)\s*=\s*(\S+)$", segs[0])
        if not m:
            return self.erro(n, tr("esperado: fan ID = COMPONENTE | rotulo=... | montagem=... | sentido=entrada|saida"))
        fan: dict = {"id": m.group(1), "componente": m.group(2)}
        for s in segs[1:]:
            if s in ("no_radiador", "retirado"):
                fan[s] = True
                continue
            kv = _kv(s)
            if kv is None or kv[0] not in ("rotulo", "montagem", "sentido", "tamanho", "fonte"):
                return self.erro(n, tr("campo inválido em fan: {s!r}", s=s))
            if kv[0] == "tamanho":
                try:
                    fan["tamanho_mm"] = float(kv[1]) if "." in kv[1] else int(kv[1])
                except ValueError:
                    return self.erro(n, tr("tamanho inválido: {v!r}", v=kv[1]))
            else:
                fan[kv[0]] = kv[1]
        if "montagem" not in fan:
            return self.erro(n, tr("fan sem montagem=..."))
        self.fans.append(fan)

    def montar(self, texto: str) -> dict:
        for n, bruta in enumerate(texto.splitlines(), 1):
            linha = bruta.strip()
            if not linha or linha.startswith("#"):
                continue
            m = re.match(r"^(\S+)\s*(.*)$", linha)
            diretiva, resto = m.group(1), m.group(2)
            try:
                segs = _dividir(resto)
            except ValueError as exc:
                self.erro(n, str(exc))
                continue
            if diretiva == "build":
                self.d_build(n, resto)
            elif diretiva == "observacoes":
                self.d_observacoes(n, resto)
            elif diretiva == "fonte":
                self.d_fonte(n, resto, segs)
            elif diretiva == "componente":
                self.d_componente(n, segs)
            elif diretiva == "ligar":
                self.d_ligar(n, segs)
            elif diretiva == "cadeia":
                self.d_cadeia(n, resto)
            elif diretiva == "bios":
                self.d_bios(n, segs)
            elif diretiva == "montagem":
                self.d_montagem(n, segs)
            elif diretiva == "opcao":
                self.d_opcao(n, segs)
            elif diretiva == "fan":
                self.d_fan(n, segs)
            else:
                self.erro(n, tr("diretiva desconhecida: {diretiva!r}", diretiva=diretiva))
        if self.build_info is None:
            self.erros.append(tr('falta a diretiva: build ID "Nome" AAAA-MM-DD'))
        for f in self.sources_texto:
            existente = self.sources.get(f["id"])
            if existente is not None and existente != f:
                self.erros.append(tr("fonte '{id}' definida no texto conflita com a do catálogo", id=f['id']))
            self.sources[f["id"]] = f
        if self.opcoes and self.montagem_radiador is None:
            self.erros.append(tr("há diretiva opcao, mas falta: montagem radiador = MONTAGEM | aprovado_por=... | aprovado_em=..."))
        if self.erros:
            raise ErroEntrada(self.erros)
        build = {
            "schema_version": "1.0",
            "build": self.build_info,
            "sources": list(self.sources.values()),
            "components": self.components,
            "connections": self.connections,
            "chains": self.chains,
            "bios_rules": self.bios_rules,
        }
        if _usa_fase_1b(build):
            build["schema_version"] = "1.1"
        montagem: dict = {}
        if self.montagem_radiador is not None:
            montagem["radiador"] = dict(self.montagem_radiador, opcoes_avaliadas=list(self.opcoes))
        if self.fans:
            montagem["fans"] = list(self.fans)
        if montagem:
            build["montagem"] = montagem
        if self._usa_layout(build):
            for comp in build["components"]:
                entrada = self.entradas.get(comp["id"])
                for campo in CAMPOS_LAYOUT:
                    if entrada is not None and campo in entrada and campo not in comp:
                        comp[campo] = copy.deepcopy(entrada[campo])
            build["schema_version"] = "1.2"
        else:
            self._tirar_fontes_so_de_layout(build)
        return canonicalizar(build)

    def _tirar_fontes_so_de_layout(self, build: dict) -> None:
        """Build sem layout: fonte do catálogo que só sustentaria medida (nunca copiada) não entra na lista de fontes."""
        so_layout: set[str] = set()
        usadas: set[str] = {s["id"] for s in self.sources_texto}
        for entrada in self.entradas.values():
            so_layout |= set(fontes_do_layout({**entrada, "portas": []}))
            usadas |= set(fontes_do_layout({"portas": entrada["portas"]}))
            usadas |= {p[c]["fonte"] for p in entrada["portas"] for c in ("tensao_v", "corrente_max_a", "consumo_a") if p[c]["fonte"]}
        tirar = so_layout - usadas
        if tirar:
            build["sources"] = [s for s in build["sources"] if s["id"] not in tirar]

    def _usa_layout(self, build: dict) -> bool:
        """O build pede o desenho em escala? Sim se há montagem/fan no texto, componente gabinete ou placa de vídeo,
        ou algum componente cujo catálogo tem ilustração, form factor ou montagens."""
        if "montagem" in build:
            return True
        if any(c["tipo"] in ("gabinete", "placa_video") for c in build["components"]):
            return True
        return any(any(k in e for k in ("ilustracao", "form_factor", "montagens")) for e in self.entradas.values())


def _usa_fase_1b(build: dict) -> bool:
    """Algum recurso que só existe no schema 1.1 (fontes da pesquisa, firmware desconhecido...)."""
    if any(
        s["tipo"] in ("pesquisa_fabricante", "foto_usuario") or "confirmado_por" in s for s in build["sources"]
    ):
        return True
    if any(c.get("revisao_candidatas") or (c["firmware"] or {}).get("versao") == "desconhecida" for c in build["components"]):
        return True
    return any(r["status"] == "conferir_no_primeiro_boot" for r in build["bios_rules"])


def texto_para_build(texto: str, catalogo: Catalogo) -> dict:
    """Converte o texto em build (dict), com listas em ordem canônica. Levanta ErroEntrada."""
    return _Montador(catalogo).montar(texto)

