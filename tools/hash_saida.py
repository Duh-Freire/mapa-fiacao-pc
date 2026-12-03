"""Hash de todos os mapas em pt-BR (20 sintéticos + exemplos) e o tempo de geração: prova de que uma mudança não
alterou a saída em português. Uso: python tools/hash_saida.py <raiz do projeto>"""
import hashlib, sys, time, os
raiz = sys.argv[1]; os.chdir(raiz); sys.path[:0] = [raiz, os.path.join(raiz, "tests")]
import sintetico
from fiacao.layout import pagina
from fiacao.util import ler_json
casos = [(f"sint-{s}", sintetico.build_sintetico(s)) for s in range(20)]
for f in ["exemplos/teste_e2e/build_aceito.json", "exemplos/teste_e2e_2/build_aceito.json", "exemplos/pc_real/build_aceito.json",
          "exemplos/pc_real/build_preliminar.json", "fixtures/sky_two_aceito.json"]:
    casos.append((f, ler_json(f)))
t = time.perf_counter(); h = hashlib.sha256()
for nome, b in casos:
    h.update(nome.encode()); h.update(pagina.gerar_com_info(b).html.encode("utf-8"))
print(f"{time.perf_counter() - t:.1f}s {h.hexdigest()[:16]}")
