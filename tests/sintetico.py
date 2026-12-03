"""Builds sintéticos para os testes do layout (critério B3): placas esquemáticas com 4 a 14 conectores e gabinetes com
montagens variadas, sorteados com semente fixa. Todos válidos no schema e na integridade; nenhum número aqui é de uma peça
real (as fontes são `teste_sintetico`). Apoio dos testes: o nome não casa com test*.py.
"""
import random

import base

FONTE_MEDIDA = {"id": "sint-medida", "tipo": "teste_sintetico", "descricao": "Medida sintética de teste (não vale para PC real)",
                "url": None, "pagina": None, "data_acesso": "2026-11-27"}
LOCAIS = ("frente", "topo", "traseira", "shroud")
LOCAIS_NOVOS = ("lateral", "inferior")             # sorteados à parte (outra semente): os sorteios antigos continuam os mesmos


def _porta(id_, nome, papel, tipo, protocolo="nenhum", **extra):
    p = base.porta(id_, papel=papel, tipo=tipo, protocolo=protocolo, **extra)
    p["nome"] = nome
    return p


_PAGINAS: dict = {}


def pagina_sintetica(semente: int):
    """pagina.gerar_com_info do sorteio `semente`, gerada uma vez por processo (vários testes usam as mesmas 20)."""
    if semente not in _PAGINAS:
        from fiacao.layout import pagina
        _PAGINAS[semente] = pagina.gerar_com_info(build_sintetico(semente))
    return _PAGINAS[semente]


def build_sintetico(semente: int, n_conectores: int | None = None) -> dict:
    """Um PC inventado: placa sem desenho com `n_conectores` portas usadas, gabinete com montagens sorteadas, fonte,
    fans (alguns em radiador), bomba, painel frontal e uma placa de vídeo."""
    rng = random.Random(semente)
    n = n_conectores or rng.randint(4, 14)

    # ---- gabinete
    prof, alt, larg = rng.choice((330, 370, 420, 460, 500)), rng.choice((400, 440, 480, 520, 560)), rng.choice((200, 210, 230, 250))
    mont = []
    for local in LOCAIS:
        if local != "frente" and rng.random() < .15:
            continue
        m = {"id": local, "local": local, "quantidade": rng.randint(1, 3), "tamanhos_fan": rng.choice(([120], [120, 140], [140])),
             "fonte": "sint-medida"}
        if local in ("topo", "frente") and rng.random() < .6:
            m["radiador"] = rng.choice(([120, 240], [240, 280], [360]))
        mont.append(m)
    painel = [("painel_f_panel", "F_PANEL", "f_panel", "contato"), ("painel_usb3", "USB 3.0", "usb3_19pin", "usb"),
              ("painel_usb2", "USB 2.0", "usb2_9pin", "usb"), ("painel_audio", "HD AUDIO", "audio_hd", "audio")]
    painel = painel[:rng.randint(2, 4)]
    gab = base.componente("gab", [_porta(i, nome, "plugue", t, pr) for i, nome, t, pr in painel], tipo="gabinete", catalogo="encontrado")
    gab.update({"nome": "Gabinete sintético", "nome_curto": "gabinete", "dimensoes_mm": {"largura": larg, "altura": alt, "profundidade": prof, "fonte": "sint-medida"},
                "montagens": mont, "gpu_max_mm": {"valor": rng.choice((280, 320, 360)), "fonte": "sint-medida"},
                "painel_frontal": {"portas": [p[0] for p in painel], "fonte": "sint-medida"}})

    # ---- placa esquemática: n portas usadas (fans, ARGB, RGB 12 V, energia, painel)
    pool = [("fan_4pin_pwm", "FAN{}", "pwm"), ("fan_4pin_pwm", "FAN{}", "pwm"), ("argb_3pin_5v", "ARGB{}", "argb"),
            ("rgb_4pin_12v", "RGB{}", "rgb_12v"), ("fan_3pin_dc", "PUMP{}", "dc")]
    portas_placa = [_porta("atx", "ATX", "header", "atx_24pin", "energia"), _porta("eps", "EPS", "header", "eps_cpu_8pin", "energia")]
    for i, (_i, nome, tipo_p, pr) in enumerate(painel):
        portas_placa.append(_porta(f"p{i}", f"JP{i}", "header", tipo_p, pr))
    resto = max(0, n - len(portas_placa))
    for i in range(resto):
        tipo, nome, pr = pool[rng.randrange(len(pool))] if i > 1 else pool[0]
        portas_placa.append(_porta(f"c{i}", nome.format(i + 1), "header", tipo, pr, tensao=base.verificado(5 if tipo.startswith("argb") else 12, "sint-medida")))
    form = rng.choice(("ATX", "mATX", "ITX"))
    # gabinete plausível: altura que comporta a placa, o shroud e o topo (combinação impossível tem teste próprio)
    gab["dimensoes_mm"]["altura"] = max(gab["dimensoes_mm"]["altura"], {"ATX": 244, "mATX": 244, "ITX": 170}[form] + 200)
    tem_dim = rng.random() < .6
    placa = base.componente("mb", portas_placa, tipo="placa_mae", catalogo="encontrado")
    placa.update({"nome": "Placa sintética", "nome_curto": "placa-mãe", "form_factor": form})
    if tem_dim:
        placa["dimensoes_mm"] = {"largura": {"ATX": 305, "mATX": 244, "ITX": 170}[form], "altura": {"ATX": 244, "mATX": 244, "ITX": 170}[form], "fonte": "sint-medida"}

    # ---- fonte
    fonte = base.componente("psu", [_porta("atx24", "24 pinos", "plugue", "atx_24pin", "energia"), _porta("eps", "CPU 4+4", "plugue", "eps_cpu_8pin", "energia"),
                                    _porta("pcie1", "PCIe 6+2", "plugue", "pcie_8pin", "energia"), _porta("molex1", "Molex 1", "header", "molex_4pin", "dc")],
                            tipo="fonte", catalogo="encontrado")
    fonte.update({"nome": "Fonte sintética", "nome_curto": "fonte", "potencia_w": {"valor": 650, "fonte": "sint-medida"}, "modular": rng.random() < .5})
    if rng.random() < .7:
        fonte["dimensoes_mm"] = {"largura": 150, "altura": 86, "profundidade": 140, "fonte": "sint-medida"}

    comps = [placa, gab, fonte]
    cx = []
    n_cx = [0]

    def liga(origem, destino, cabo, status="pendente"):
        n_cx[0] += 1
        cx.append(base.conexao(f"lig-{n_cx[0]:03d}", origem, destino, status=status, cabo=cabo))

    # ---- painel e energia
    for i, (pid, nome, t, pr) in enumerate(painel):
        liga(("gab", pid), ("mb", f"p{i}"), nome)
    liga(("psu", "atx24"), ("mb", "atx"), "24 pinos")
    liga(("psu", "eps"), ("mb", "eps"), "CPU 4+4")

    # ---- fans: um componente por fan, ligados nos headers de fan da placa
    fans_mont = []
    headers_fan = [p for p in portas_placa if p["tipo"] in ("fan_4pin_pwm", "fan_3pin_dc")]
    headers_argb = [p for p in portas_placa if p["tipo"] == "argb_3pin_5v"]
    k_fan = 0
    for m in mont:
        if m["local"] == "shroud":
            continue
        for j in range(rng.randint(1, m["quantidade"])):
            k_fan += 1
            cid = f"fan{k_fan}"
            tam = m["tamanhos_fan"][0]
            fan = base.componente(cid, [_porta("motor", "Motor (4 pinos)", "plugue", "fan_4pin_pwm", "pwm"),
                                        _porta("argb", "ARGB (3 pinos)", "plugue", "argb_3pin_5v", "argb", chaveado=False),
                                        _porta("argb_p", "ARGB passagem", "passagem", "argb_3pin_5v", "argb", chaveado=False)], tipo="fan", catalogo="encontrado")
            fan.update({"nome": f"Fan {k_fan}", "nome_curto": f"F{k_fan}", "iluminacao": rng.choice(("argb", "rgb_fixo", "nenhuma"))})
            comps.append(fan)
            fans_mont.append({"id": f"m{k_fan}", "componente": cid, "rotulo": f"F{k_fan}", "montagem": m["id"], "sentido": rng.choice(("entrada", "saida")),
                              "tamanho_mm": tam, "fonte": "sint-medida", "no_radiador": bool(m.get("radiador") and j < 2 and rng.random() < .5)})
            if headers_fan:
                h = headers_fan.pop(0)
                liga((cid, "motor"), ("mb", h["id"]), f"Motor do fan {k_fan}")
    if headers_argb and comps:
        alvo = headers_argb[0]
        elos = [c["id"] for c in comps if c["tipo"] == "fan"][:3]
        if elos:
            liga((elos[0], "argb"), ("mb", alvo["id"]), "ARGB do primeiro fan")
            for a, b_ in zip(elos[1:], elos):
                liga((a, "argb"), (b_, "argb_p"), "ARGB em cadeia")
    # ---- bomba (se sobrar header)
    if rng.random() < .6:
        bomba = base.componente("bomba", [_porta("motor", "Energia (3 pinos)", "plugue", "fan_3pin_dc", "dc")], tipo="bomba", catalogo="encontrado")
        bomba.update({"nome": "Bomba sintética", "nome_curto": "bomba", "iluminacao": "argb"})
        comps.append(bomba)
        if headers_fan:
            liga(("bomba", "motor"), ("mb", headers_fan.pop(0)["id"]), "Energia da bomba")
    # ---- placa de vídeo (só se há slot na placa)
    if rng.random() < .5:
        slot = _porta("slot", "PCIEX16", "header", "pcie_slot_x16", "nenhum")
        placa["portas"].append(slot)
        gpu = base.componente("gpu", [_porta("slot", "Encaixe PCIe x16", "plugue", "pcie_slot_x16"), _porta("pwr", "Energia 8 pinos", "header", "pcie_8pin", "energia")],
                              tipo="placa_video", catalogo="encontrado")
        gpu.update({"nome": "Placa de vídeo sintética", "nome_curto": "placa de vídeo", "dimensoes_mm": {"largura": rng.choice((240, 269, 300)), "altura": 130, "profundidade": 40, "fonte": "sint-medida"},
                    "potencia_recomendada_w": {"valor": 500, "fonte": "sint-medida"}})
        comps.append(gpu)
        liga(("gpu", "slot"), ("mb", "slot"), "Encaixe no slot")
        liga(("psu", "pcie1"), ("gpu", "pwr"), "PCIe 6+2")
    # ---- arquitetura e montagens `lateral`/`inferior` (sorteio próprio: não mexe nos sorteios acima)
    rng2 = random.Random(semente + 100_000)
    if rng2.random() < .4:                             # câmara dupla: fonte atrás da bandeja, sem shroud
        gab["arquitetura"], gab["arquitetura_fonte"] = "camara_dupla", "sint-medida"
        mont[:] = [m for m in mont if m["local"] != "shroud"]
    cam = gab.get("arquitetura") == "camara_dupla"
    for local in LOCAIS_NOVOS:
        if rng2.random() < .55:
            tam = rng2.choice((120, 140))
            cabem = int((prof - 22) // tam) if cam else int((prof - 176) // tam)       # fans do piso: ao lado da fonte, se ela estiver no piso
            qtd = max(1, min(rng2.randint(1, 3), cabem if local == "inferior" else 3))
            m = {"id": local, "local": local, "quantidade": qtd, "tamanhos_fan": [tam], "fonte": "sint-medida", "radiador": rng2.choice(([], [240]))}
            mont.append(m)
            for j in range(rng2.randint(1, qtd)):
                k_fan += 1
                cid = f"fan{k_fan}"
                fan = base.componente(cid, [_porta("motor", "Motor (4 pinos)", "plugue", "fan_4pin_pwm", "pwm"),
                                            _porta("argb", "ARGB (3 pinos)", "plugue", "argb_3pin_5v", "argb", chaveado=False)], tipo="fan", catalogo="encontrado")
                fan.update({"nome": f"Fan {k_fan}", "nome_curto": f"F{k_fan}", "iluminacao": rng2.choice(("argb", "rgb_fixo", "nenhuma"))})
                comps.append(fan)
                fans_mont.append({"id": f"m{k_fan}", "componente": cid, "rotulo": f"F{k_fan}", "montagem": local, "sentido": rng2.choice(("entrada", "saida")),
                                  "tamanho_mm": tam, "fonte": "sint-medida", "no_radiador": False})
                if headers_fan and rng2.random() < .5:
                    liga((cid, "motor"), ("mb", headers_fan.pop(0)["id"]), f"Motor do fan {k_fan}")
    montagem = {"fans": fans_mont}
    b = {"schema_version": "1.2", "build": {"id": f"sint-{semente}", "nome": f"Sintético {semente}", "data": "2026-11-27"},
         "sources": [dict(FONTE_MEDIDA), dict(base.FONTE_PADRAO)], "components": comps, "connections": cx, "chains": [], "bios_rules": [], "montagem": montagem}
    # cadeia ARGB declarada, se houve elos
    argb = [c for c in cx if c["cabo"] in ("ARGB do primeiro fan", "ARGB em cadeia")]
    if len(argb) >= 1:
        devs = [c["origem"]["componente"] for c in argb]
        b["chains"] = [{"id": "ch-argb", "saida": argb[0]["destino"], "dispositivos": devs}]
    return b
