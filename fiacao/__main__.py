"""CLI: python -m fiacao montar | validar | relatorio | aceite | html | pdf | verificar-layout | catalogar | contribuir | acervo.

Códigos de saída: 0 sem ERRO; 1 com ERRO elétrico; 2 entrada inválida (texto, schema ou integridade);
3 (só `aceite`) o responsável ainda não declarou concordância (--concordo), nada foi gravado.
`html` e `pdf`: 1 também se o verificador de layout achar defeito; `pdf` e `verificar-layout`: 2 se não houver navegador
(Edge ou Chrome) ou ele falhar. `verificar-layout`: 0 sem defeitos, 1 com defeitos, 2 sem navegador.
`catalogar`: 0 gravado ou nada a fazer; 1 recusado (sem aceite, hash errado, conflito, fonte não confirmada);
2 build/catálogo inválido ou componente inexistente. Em qualquer erro nada é gravado.
`contribuir` e `acervo`: mesmos códigos (0 ok, 1 recusado, 2 entrada inválida). `contribuir` não usa a rede; `acervo atualizar` só baixa com --confirmar (sem ele, código 3).
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from datetime import date, datetime
from pathlib import Path

from . import acervo, acervo_remoto, aceite, catalog, catalogar, doacao, integrity, qr, regiao, report, rules, schema_validate, text_pipeline
from .layout import pagina, verificador
from .i18n import tr
from .util import canonicalizar, dumps_estavel, escrever_texto, ler_json

SAIDA_OK = 0
SAIDA_ERRO = 1
SAIDA_INVALIDA = 2
SAIDA_SEM_CONCORDANCIA = 3


def _err(msg: str) -> None:
    print(msg, file=sys.stderr)


def _checar_build(build, schema) -> list[str]:
    """Schema e integridade. Devolve linhas de erro (vazio = válido)."""
    erros = [tr("[schema] {e}", e=e) for e in schema_validate.validar(build, schema)]
    if erros:
        return erros  # a integridade assume a estrutura correta
    return [tr("[integridade] {p}", p=p) for p in integrity.verificar(build)]


def _carregar_build(caminho: str, schema):
    try:
        build = ler_json(caminho)
    except FileNotFoundError:
        _err(tr("Arquivo não encontrado: {caminho}", caminho=caminho))
        return None, SAIDA_INVALIDA
    except (ValueError, UnicodeDecodeError) as exc:
        _err(tr("JSON inválido em {caminho}: {exc}", caminho=caminho, exc=exc))
        return None, SAIDA_INVALIDA
    erros = _checar_build(build, schema)
    if erros:
        _err(tr("Entrada inválida ({n} problema(s)):", n=len(erros)))
        for e in erros:
            _err(f"  {e}")
        return None, SAIDA_INVALIDA
    return build, SAIDA_OK


def _papel_folha() -> str:
    """Nome do papel das folhas de desenho no perfil de região atual (A3 ou Tabloid)."""
    return "A3" if regiao.atual().papel.nome_folha == "A3" else "Tabloid"


def _papel_texto() -> str:
    """Nome do papel do relatório no perfil de região atual (A4 ou Letter)."""
    return "A4" if regiao.atual().papel.nome_texto == "A4" else "Letter"


def _resumo_alertas(alertas) -> str:
    c = rules.contar(alertas)
    return f"{c['ERRO']} ERRO, {c['AVISO']} AVISO, {c['INDETERMINADO']} INDETERMINADO"


def cmd_montar(args) -> int:
    try:
        texto = Path(args.entrada).read_bytes().decode("utf-8-sig")
    except FileNotFoundError:
        _err(tr("Arquivo não encontrado: {caminho}", caminho=args.entrada))
        return SAIDA_INVALIDA
    schema = catalog.carregar_schema()
    try:
        if args.catalogo is None:
            cat, avisos = acervo_remoto.carregar_efetivo(schema=schema)
            for a in avisos:
                _err(a)
        else:
            cat = catalog.carregar(args.catalogo, schema)
    except catalog.ErroCatalogo as exc:
        _err(tr("Catálogo inválido:\n{exc}", exc=exc))
        return SAIDA_INVALIDA
    try:
        build = text_pipeline.texto_para_build(texto, cat)
    except text_pipeline.ErroEntrada as exc:
        _err(tr("Entrada de texto inválida:"))
        for e in exc.erros:
            _err(f"  {e}")
        return SAIDA_INVALIDA
    erros = _checar_build(build, schema)
    if erros:
        _err(tr("Build gerado é inválido ({n} problema(s)):", n=len(erros)))
        for e in erros:
            _err(f"  {e}")
        return SAIDA_INVALIDA
    saida = dumps_estavel(build)
    if args.saida:
        escrever_texto(args.saida, saida)
    else:
        sys.stdout.write(saida)
    alertas = rules.avaliar(build)
    destino = args.saida or "stdout"
    _err(tr("Build montado ({destino}): {resumo}.", destino=destino, resumo=_resumo_alertas(alertas)))
    return SAIDA_ERRO if rules.contar(alertas)["ERRO"] else SAIDA_OK


def cmd_validar(args) -> int:
    schema = catalog.carregar_schema()
    build, codigo = _carregar_build(args.build, schema)
    if build is None:
        return codigo
    alertas = rules.avaliar(build)
    print(tr("Schema: válido. Integridade: válida."))
    for a in alertas:
        print(f"  {a['severidade']:<13} {a['codigo']}: {a['mensagem']}")
    print(tr("Alertas: {resumo}.", resumo=_resumo_alertas(alertas)))
    return SAIDA_ERRO if rules.contar(alertas)["ERRO"] else SAIDA_OK


def cmd_relatorio(args) -> int:
    schema = catalog.carregar_schema()
    build, codigo = _carregar_build(args.build, schema)
    if build is None:
        return codigo
    dados = report.montar_dados(canonicalizar(build))
    md = report.para_markdown(dados)
    if args.saida:
        escrever_texto(args.saida, md)
    else:
        sys.stdout.write(md)
    if args.json:
        escrever_texto(args.json, report.para_json(dados))
    r = dados["resumo"]
    _err(tr("Relatório gerado: {erros} ERRO, {avisos} AVISO, {indet} INDETERMINADO, {nv} valores não verificados.",
            erros=r['erros'], avisos=r['avisos'], indet=r['indeterminados'], nv=r['valores_nao_verificados']))
    return SAIDA_ERRO if r["erros"] else SAIDA_OK


def cmd_aceite(args) -> int:
    schema = catalog.carregar_schema()
    build, codigo = _carregar_build(args.build, schema)
    if build is None:
        return codigo
    if not args.responsavel.strip():
        _err(tr("Informe o nome do responsável (--responsavel)."))
        return SAIDA_INVALIDA
    # um aceite anterior vai ser substituído: os alertas são os do build sem ele
    alertas = rules.avaliar(aceite.sem_aceite(build))
    if rules.contar(alertas)["ERRO"]:
        _err(tr("Não dá para aceitar: o mapa tem ERRO. Corrija antes (python -m fiacao validar)."))
        for a in alertas:
            if a["severidade"] == "ERRO":
                _err(f"  {a['codigo']}: {a['mensagem']}")
        return SAIDA_ERRO
    if not args.concordo:
        print(aceite.termo())
        _err(tr("Nada foi gravado. Se o responsável concorda com o termo acima, rode o mesmo comando com --concordo."))
        return SAIDA_SEM_CONCORDANCIA
    data_hora = args.data_hora or datetime.now().astimezone().isoformat(timespec="seconds")
    novo = aceite.criar(build, args.responsavel.strip(), args.papel, data_hora, args.corrigido)
    erros = _checar_build(novo, schema)
    if erros:  # por exemplo, --data-hora fora do formato do schema
        _err(tr("O aceite gerado é inválido:"))
        for e in erros:
            _err(f"  {e}")
        return SAIDA_INVALIDA
    conhecidos = {s["id"] for s in build["sources"]} | {c["id"] for c in build["components"]}
    conhecidos |= {f"{c['id']}.{p['id']}" for c in build["components"] for p in c["portas"]}
    for item in novo["aceite"]["itens_corrigidos"]:
        if item not in conhecidos:
            _err(tr("Aviso: o item corrigido '{item}' não é id de fonte, componente nem componente.porta deste build.", item=item))
    saida = dumps_estavel(novo)
    if args.saida:
        escrever_texto(args.saida, saida)
    else:
        sys.stdout.write(saida)
    a = novo["aceite"]
    _err(tr("Aceite gravado ({destino}): {resp} ({papel}), {nc} confirmado(s), {ncor} corrigido(s), "
            "{nnv} não verificado(s). SHA-256 {sha}.",
            destino=args.saida or 'stdout', resp=a['responsavel'], papel=aceite.ROTULO_PAPEL[a['papel']],
            nc=len(a['itens_confirmados']), ncor=len(a['itens_corrigidos']), nnv=len(a['itens_nao_verificados']),
            sha=a['sha256']))
    return SAIDA_OK


def _gerar_pagina(build, rapido: bool):
    """Página + verificação de layout (rápida sempre; no navegador também, se existir e não for `--rapido`)."""
    res = pagina.gerar_garantido(build, completo=not rapido)
    return res


def _relatar_layout(res, destino: str) -> bool:
    """Escreve no stderr o resumo do layout. Devolve True se sobrou defeito."""
    info = res.info
    formatos = ", ".join(f"{k}: {v['formato']}" for k, v in sorted(info["formatos"].items()))
    _err(tr("Layout ({destino}): {n} folha(s) {papel}, escala do gabinete {escala}; formatos: {formatos}.",
            destino=destino, n=info['folhas'], papel=_papel_folha(), escala=info['escala_gabinete'], formatos=formatos))
    if info["formato_de_seguranca"]:
        _err(tr("  Atenção: algum desenho saiu no formato de segurança (sem linhas, só números junto dos conectores); veja o motivo com --json."))
    ver = info.get("verificador", {})
    if str(ver.get("completo", "")).startswith("nao_rodou"):
        _err(tr("  Verificador completo (navegador) não rodou: {motivo} Só a camada rápida conferiu.", motivo=ver['completo'][10:].strip()))
    for a in info["avisos"]:
        _err(tr("  Aviso {codigo}: {mensagem}", codigo=a['codigo'], mensagem=a['mensagem']))
    if info["defeitos"]:
        _err(tr("  {n} defeito(s) de layout:", n=len(info['defeitos'])))
        for d in info["defeitos"][:20]:
            _err(f"    {d}")
        return True
    return False


def cmd_html(args) -> int:
    schema = catalog.carregar_schema()
    build, codigo = _carregar_build(args.build, schema)
    if build is None:
        return codigo
    res = _gerar_pagina(build, args.rapido)
    if args.saida:
        escrever_texto(args.saida, res.html)
    else:
        sys.stdout.write(res.html)
    if args.json:
        escrever_texto(args.json, json.dumps(res.info, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    alertas = rules.avaliar(canonicalizar(build))
    estado = aceite.estado(build)
    rotulo = tr({"ausente": "sem aceite (NÃO CONFERIDO)", "valido": "com aceite válido", "alterado": "ACEITE COM DADOS ALTERADOS"}[estado])
    _err(tr("HTML gerado ({destino}), {rotulo}: {resumo}.", destino=args.saida or 'stdout', rotulo=rotulo, resumo=_resumo_alertas(alertas)))
    defeito = _relatar_layout(res, args.saida or "stdout")
    return _fim_do_mapa(build, alertas, defeito)


def cmd_pdf(args) -> int:
    """HTML -> PDF pelo navegador sem janela: relatório em A4 (margens da NBR 14724) e as folhas de desenho em A3."""
    schema = catalog.carregar_schema()
    build, codigo = _carregar_build(args.build, schema)
    if build is None:
        return codigo
    try:
        navegadores = verificador.achar_navegadores()
    except verificador.NavegadorIndisponivel as exc:
        _err(tr("Sem navegador para gerar o PDF: {exc}", exc=exc))
        return SAIDA_INVALIDA
    res = _gerar_pagina(build, args.rapido)
    destino = Path(args.saida).resolve()
    destino.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="mapa_pdf_", ignore_cleanup_errors=True) as tmp:
        origem = Path(tmp) / "mapa.html"
        origem.write_text(res.html, encoding="utf-8")
        saida_tmp = Path(tmp) / "mapa.pdf"
        tentativas = [(nav, modo) for nav in navegadores for modo in ("--headless=new", "--headless")]
        for i, (navegador, modo) in enumerate(tentativas):  # o seguinte, se um navegador abrir e não gravar nada
            cmd = [navegador, modo, "--disable-gpu", "--no-first-run", "--disable-extensions", f"--user-data-dir={Path(tmp) / ('perfil%d' % i)}",
                   "--no-pdf-header-footer", "--virtual-time-budget=5000", f"--print-to-pdf={saida_tmp}", origem.as_uri()]
            try:
                subprocess.run(cmd, capture_output=True, timeout=180, cwd=tmp)
            except (OSError, subprocess.TimeoutExpired) as exc:
                _err(tr("O navegador não gerou o PDF: {exc}", exc=exc))
                return SAIDA_INVALIDA
            if saida_tmp.exists() and saida_tmp.stat().st_size > 0:
                break
        if not saida_tmp.exists() or saida_tmp.stat().st_size == 0:
            _err(tr("O navegador abriu, mas não gravou o PDF."))
            return SAIDA_INVALIDA
        destino.write_bytes(saida_tmp.read_bytes())
    alertas = rules.avaliar(canonicalizar(build))
    _err(tr("PDF gerado ({destino}): relatório em {papel_texto} e {n} folha(s) {papel}. {resumo}.", destino=destino,
            papel_texto=_papel_texto(), n=res.info['folhas'], papel=_papel_folha(), resumo=_resumo_alertas(alertas)))
    defeito = _relatar_layout(res, str(destino))
    return _fim_do_mapa(build, alertas, defeito)


def _fim_do_mapa(build, alertas, defeito) -> int:
    """Código de saída do html/pdf; com mapa bom (aceite válido, sem ERRO nem defeito), o aviso de doação, se houver."""
    if rules.contar(alertas)["ERRO"] or defeito:
        return SAIDA_ERRO
    if aceite.estado(build) == aceite.ESTADO_VALIDO:
        for linha in doacao.aviso():
            _err(linha)
    return SAIDA_OK


def cmd_verificar_layout(args) -> int:
    try:
        defeitos = verificador.verificar_html(args.html, com_navegador=not args.so_geometria)
    except FileNotFoundError:
        _err(tr("Arquivo não encontrado: {caminho}", caminho=args.html))
        return SAIDA_INVALIDA
    except verificador.NavegadorIndisponivel as exc:
        _err(tr("Sem navegador: {exc}\nUse --so-geometria para rodar só a camada rápida.", exc=exc))
        return SAIDA_INVALIDA
    except verificador.MedicaoFalhou as exc:
        _err(tr("Falha na medição: {exc}", exc=exc))
        return SAIDA_INVALIDA
    print(verificador.relatorio(defeitos))
    return SAIDA_ERRO if defeitos else SAIDA_OK


def cmd_catalogar(args) -> int:
    schema = catalog.carregar_schema()
    build, codigo = _carregar_build(args.de_build, schema)
    if build is None:
        return codigo
    codigo, saida, erros = catalogar.catalogar(build, args.componente, args.catalogo, args.substituir, schema)
    if codigo == SAIDA_OK and args.catalogo is None:
        # peça gravada pelo próprio usuário: na mescla com o acervo baixado, a cópia dele vale
        comps = {c["id"]: c for c in build["components"]}
        acervo_remoto.registrar_locais(catalog.chave(comps[i]["marca"], comps[i]["modelo"], comps[i]["revisao"])
                                       for i in args.componente)
    for linha in saida:
        print(linha)
    for linha in erros:
        _err(linha)
    return codigo


def _imprimir(codigo, saida, erros) -> int:
    for linha in saida:
        print(linha)
    for linha in erros:
        _err(linha)
    return codigo


def cmd_contribuir(args) -> int:
    schema = catalog.carregar_schema()
    build, codigo = _carregar_build(args.de_build, schema)
    if build is None:
        return codigo
    try:
        pac = acervo.pacote(build, args.componente, args.data or date.today().isoformat())
    except acervo.ErroAcervo as exc:
        return _imprimir(exc.codigo, [], exc.mensagens)
    escrever_texto(args.saida, dumps_estavel(pac))
    return _imprimir(SAIDA_OK, acervo.resumo_pacote(pac) + [tr("Pacote gravado em {arq}.", arq=args.saida)], [])


def _ler_pacote(caminho):
    try:
        return ler_json(caminho), None
    except FileNotFoundError:
        return None, tr("Arquivo não encontrado: {caminho}", caminho=caminho)
    except (ValueError, UnicodeDecodeError) as exc:
        return None, tr("JSON inválido em {caminho}: {exc}", caminho=caminho, exc=exc)


def cmd_doacao(args) -> int:
    """Canais de doação e QR Code do Pix, a pedido (não conta para o aviso a cada 10 mapas)."""
    canais, erros = doacao.ler_config()
    for e in erros:
        _err(e)
    if not doacao.tem_canal(canais):
        print(tr("Nenhum canal de doação configurado (config/doacao.json)."))
        return 3 if not erros else SAIDA_INVALIDA
    for linha in doacao.linhas(canais)[:-1]:
        print(linha)
    if "pix" in canais and not args.sem_qr:
        print()
        print(tr("QR Code do Pix (aponte a câmera do app do banco):"))
        print(qr.texto_terminal(canais["pix_cc"]))
    return SAIDA_OK


def cmd_acervo(args) -> int:
    hoje = args.data or date.today().isoformat()
    if args.acao == "atualizar":
        return _imprimir(*acervo_remoto.atualizar(args.fonte, args.confirmar, hoje))
    if args.acao == "status":
        return _imprimir(*acervo_remoto.status())
    if not args.alvo:
        return _imprimir(SAIDA_INVALIDA, [], [tr("Informe a PASTA das peças do acervo.")])
    if args.acao == "indice":
        return _imprimir(*acervo_remoto.comando_indice(args.alvo, args.versao, args.conferir))
    if args.acao == "validar":
        return _imprimir(*acervo.validar_acervo(args.alvo))
    if args.acao == "curar":
        if not args.peca or not args.revisor:
            return _imprimir(SAIDA_INVALIDA, [], [tr("curar precisa de --peca e --revisor.")])
        return _imprimir(*acervo.curar(args.alvo, args.peca, args.revisor, args.data or date.today().isoformat(), args.adotar))
    pac, erro = _ler_pacote(args.pacote or "")
    if erro:
        return _imprimir(SAIDA_INVALIDA, [], [erro])
    if args.acao == "validar-pacote":
        erros = acervo.validar_pacote(pac)
        return _imprimir(SAIDA_INVALIDA if erros else SAIDA_OK, [] if erros else [tr("Pacote válido.")], erros)
    if args.acao == "analisar":
        return _imprimir(*acervo.analisar(args.alvo, pac))
    return _imprimir(*acervo.incorporar(args.alvo, pac, simular=args.simular))


def construir_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python -m fiacao",
        description=tr("Assistente de fiação para PC (Fase 1). Confira sempre com os manuais antes de ligar."),
    )
    p.add_argument("--regiao", choices=sorted(regiao.PERFIS), default=regiao.PADRAO,
                   help=tr("perfil de região: BR (pt-BR, A4/A3, ABNT; padrão), US (inglês, Letter/Tabloid), INT (inglês, A4/A3)"))
    sub = p.add_subparsers(dest="comando", required=True)

    m = sub.add_parser("montar", help=tr("texto -> build JSON"))
    m.add_argument("entrada", help=tr("arquivo de texto (ex.: fixtures/sky_two.txt)"))
    m.add_argument("-o", "--saida", help=tr("arquivo JSON de saída (padrão: stdout)"))
    m.add_argument("--catalogo", help=tr("diretório do catálogo (padrão: catalog/)"))
    m.set_defaults(func=cmd_montar)

    v = sub.add_parser("validar", help=tr("valida schema, integridade e regras elétricas de um build JSON"))
    v.add_argument("build", help=tr("arquivo build.json"))
    v.set_defaults(func=cmd_validar)

    r = sub.add_parser("relatorio", help=tr("gera o relatório Markdown de um build JSON"))
    r.add_argument("build", help=tr("arquivo build.json"))
    r.add_argument("-o", "--saida", help=tr("arquivo Markdown de saída (padrão: stdout)"))
    r.add_argument("--json", help=tr("grava também o relatório em JSON"))
    r.set_defaults(func=cmd_relatorio)

    a = sub.add_parser(
        "aceite",
        help=tr("registra o termo de conferência (bloco aceite com SHA-256) num build sem ERRO"),
        description=tr("Sem --concordo, só mostra o texto do termo (código 3, nada gravado). Com --concordo, grava o build com o bloco aceite."),
    )
    a.add_argument("build", help=tr("arquivo build.json"))
    a.add_argument("--responsavel", required=True, help=tr("nome de quem confere e assume o termo"))
    a.add_argument("--papel", required=True, choices=aceite.PAPEIS, help=tr("montador ou usuario_final"))
    a.add_argument("--corrigido", nargs="+", default=[], metavar="ID", help=tr("ids dos itens que o responsável corrigiu"))
    a.add_argument("--data-hora", help=tr("AAAA-MM-DDTHH:MM[:SS][fuso] (padrão: agora)"))
    a.add_argument("--concordo", action="store_true", help=tr("o responsável concorda com o termo"))
    a.add_argument("-o", "--saida", help=tr("arquivo JSON de saída (padrão: stdout)"))
    a.set_defaults(func=cmd_aceite)

    h = sub.add_parser(
        "html",
        help=tr("gera o mapa em HTML único (vista lateral em escala, placa com chamadas, folhas A3, tabelas, alertas, checklist)"),
        description=tr("Roda o verificador de layout: a camada rápida sempre e, havendo Edge ou Chrome, a medição no navegador. Defeito de layout: código 1."),
    )
    h.add_argument("build", help=tr("arquivo build.json"))
    h.add_argument("-o", "--saida", help=tr("arquivo HTML de saída (padrão: stdout)"))
    h.add_argument("--rapido", action="store_true", help=tr("só a camada rápida do verificador (sem navegador)"))
    h.add_argument("--json", help=tr("grava o relatório do layout (formato usado por desenho, avisos, defeitos) em JSON"))
    h.set_defaults(func=cmd_html)

    f = sub.add_parser("pdf", help=tr("gera o PDF: relatório em A4 e folhas A3 (precisa de Edge ou Chrome)"))
    f.add_argument("build", help=tr("arquivo build.json"))
    f.add_argument("-o", "--saida", required=True, help=tr("arquivo PDF de saída"))
    f.add_argument("--rapido", action="store_true", help=tr("só a camada rápida do verificador"))
    f.set_defaults(func=cmd_pdf)

    v2 = sub.add_parser(
        "verificar-layout",
        help=tr("confere uma página gerada (camada rápida + medição no navegador)"),
        description=tr("Código 0 sem defeitos, 1 com defeitos, 2 sem navegador ou falha na medição."),
    )
    v2.add_argument("html", help=tr("página gerada (ex.: mapa.html)"))
    v2.add_argument("--so-geometria", action="store_true", help=tr("só a camada rápida (sem navegador)"))
    v2.set_defaults(func=cmd_verificar_layout)

    c = sub.add_parser(
        "catalogar",
        help=tr("grava peças de um build com aceite válido no catálogo (catalog/)"),
        description=tr("Só entra no catálogo o que um responsável assinou: o build precisa ter aceite com SHA-256 que confere. Cada peça leva exatamente as portas e as fontes usadas por elas. Nada é gravado em caso de erro."),
    )
    c.add_argument("--de-build", required=True, metavar="BUILD.json", help=tr("build com aceite válido"))
    c.add_argument("--componente", action="append", required=True, metavar="ID", help=tr("id do componente (repita para vários)"))
    c.add_argument("--substituir", action="store_true", help=tr("troca a entrada existente se o conteúdo for diferente"))
    c.add_argument("--catalogo", help=tr("diretório do catálogo (padrão: catalog/)"))
    c.set_defaults(func=cmd_catalogar)

    k = sub.add_parser(
        "contribuir",
        help=tr("gera o pacote de contribuição ao acervo (só dados das peças) a partir de um build com aceite válido"),
        description=tr("Nada é enviado: grava um arquivo para a pessoa revisar e, se quiser, mandar por pull request ao repositório do acervo. Vai só o que é da peça e o SHA-256 do aceite; nunca nome, build, foto ou arquivo local."),
    )
    k.add_argument("--de-build", required=True, metavar="BUILD.json", help=tr("build com aceite válido"))
    k.add_argument("--componente", action="append", required=True, metavar="ID", help=tr("id do componente (repita para vários)"))
    k.add_argument("-o", "--saida", required=True, help=tr("arquivo JSON do pacote"))
    k.add_argument("--data", help=tr("AAAA-MM-DD (padrão: hoje)"))
    k.set_defaults(func=cmd_contribuir)

    ac = sub.add_parser(
        "acervo",
        help=tr("acervo: atualizar e status (na sua instalação); validar, validar-pacote, incorporar, curar e indice (repositório do acervo)"),
        description=tr("validar PASTA: confere o acervo inteiro. validar-pacote PASTA --pacote P: confere um pacote (CI). incorporar PASTA --pacote P: aplica os níveis de confiança (--simular não grava). curar PASTA --peca ARQ --revisor NOME: revisão do mantenedor (--adotar SHA usa os dados da montagem divergente).")
        + " " + tr("analisar PASTA --pacote P: veredito automático (normas, física e acervo); código 0 aceito, 1 recusado.")
        + " " + tr("indice PASTA --versao V: grava indice.json (--conferir só confere). atualizar [--fonte URL_OU_PASTA]: mostra o plano; com --confirmar, baixa e troca a cópia local (código 3 sem --confirmar). status: versão baixada."),
    )
    ac.add_argument("acao", choices=("validar", "validar-pacote", "analisar", "incorporar", "curar", "indice", "atualizar", "status"))
    ac.add_argument("alvo", metavar="PASTA", nargs="?", help=tr("pasta das peças do acervo (ex.: pecas/ ou catalog/)"))
    ac.add_argument("--fonte", help=tr("atualizar: https://... (onde estão indice.json e pecas/) ou pasta local"))
    ac.add_argument("--confirmar", action="store_true", help=tr("atualizar: baixa de fato (sem isto, só mostra o plano)"))
    ac.add_argument("--versao", help=tr("indice: versão do acervo (ex.: 2026.12.02)"))
    ac.add_argument("--conferir", action="store_true", help=tr("indice: só confere se o indice.json está em dia"))
    ac.add_argument("--pacote", help=tr("pacote de contribuição (validar-pacote, incorporar)"))
    ac.add_argument("--simular", action="store_true", help=tr("incorporar sem gravar (mostra o resultado)"))
    ac.add_argument("--peca", help=tr("arquivo da peça no acervo (curar)"))
    ac.add_argument("--revisor", help=tr("quem revisou (curar); vai para o repositório público: use um apelido"))
    ac.add_argument("--adotar", metavar="SHA", help=tr("curar adotando os dados da montagem divergente com esse SHA-256 (ou prefixo)"))
    ac.add_argument("--data", help=tr("AAAA-MM-DD (padrão: hoje)"))
    ac.set_defaults(func=cmd_acervo)

    d = sub.add_parser("doacao", help=tr("mostra como apoiar o projeto (Pix com QR Code e GitHub Sponsors)"))
    d.add_argument("--sem-qr", action="store_true", help=tr("não desenha o QR Code no terminal"))
    d.set_defaults(func=cmd_doacao)
    return p


def main(argv=None) -> int:
    for fluxo in (sys.stdout, sys.stderr):
        try:
            fluxo.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    # a região vem antes do parser: a ajuda (--help) já sai no idioma dela
    pre = argparse.ArgumentParser(add_help=False)
    pre.add_argument("--regiao")
    conhecido, _ = pre.parse_known_args(argv)
    cod = (conhecido.regiao or "").upper()
    with regiao.usar(cod if cod in regiao.PERFIS else None):
        args = construir_parser().parse_args(argv)
        return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
