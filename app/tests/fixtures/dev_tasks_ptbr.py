"""30 tarefas de desenvolvimento (DESENVOLVIMENTO, conhecidas pelo implementador; não são holdout).

Cada tarefa: enunciado em PT-BR, código inicial (com defeito ou incompleto), solução de referência e testes ocultos
(unittest, importam `solution`). O executor (app/scripts/dev_task_bench.py) prova que a referência passa e que o
código inicial falha — ou seja, que os testes discriminam — antes de qualquer solucionador ser avaliado.
"""

T = []


def task(id, categoria, enunciado, inicial, referencia, testes):
    T.append({"id": id, "categoria": categoria, "enunciado": enunciado, "inicial": inicial,
              "referencia": referencia, "testes": testes})


task("bug-media-vazia", "bugfix", "media([]) deve devolver 0.0 em vez de quebrar.",
     "def media(xs):\n    return sum(xs) / len(xs)\n",
     "def media(xs):\n    return sum(xs) / len(xs) if xs else 0.0\n",
     "from solution import media\nassert media([]) == 0.0\nassert media([2, 4]) == 3\n")
task("bug-off-by-one", "bugfix", "intervalo(a, b) deve incluir b.",
     "def intervalo(a, b):\n    return list(range(a, b))\n",
     "def intervalo(a, b):\n    return list(range(a, b + 1))\n",
     "from solution import intervalo\nassert intervalo(1, 3) == [1, 2, 3]\nassert intervalo(2, 2) == [2]\n")
task("bug-default-mutavel", "bugfix", "acrescenta(x) não pode compartilhar a lista entre chamadas.",
     "def acrescenta(x, lista=[]):\n    lista.append(x)\n    return lista\n",
     "def acrescenta(x, lista=None):\n    lista = [] if lista is None else lista\n    lista.append(x)\n    return lista\n",
     "from solution import acrescenta\nassert acrescenta(1) == [1]\nassert acrescenta(2) == [2]\n")
task("bug-acentos-slug", "bugfix", "slug('Ação Rápida') deve ser 'acao-rapida'.",
     "def slug(t):\n    return t.lower().replace(' ', '-')\n",
     "import unicodedata\ndef slug(t):\n    t = unicodedata.normalize('NFKD', t)\n    t = ''.join(c for c in t if not unicodedata.combining(c))\n    return '-'.join(t.lower().split())\n",
     "from solution import slug\nassert slug('Ação Rápida') == 'acao-rapida'\nassert slug('  a  b ') == 'a-b'\n")
task("bug-divisao-inteira", "bugfix", "porcentagem(1, 3) deve ser 33.33 (duas casas).",
     "def porcentagem(p, t):\n    return round(p // t * 100, 2)\n",
     "def porcentagem(p, t):\n    return round(p / t * 100, 2) if t else 0.0\n",
     "from solution import porcentagem\nassert porcentagem(1, 3) == 33.33\nassert porcentagem(1, 0) == 0.0\n")
task("bug-comparacao-float", "bugfix", "quase_igual(0.1+0.2, 0.3) deve ser True.",
     "def quase_igual(a, b):\n    return a == b\n",
     "import math\ndef quase_igual(a, b):\n    return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12)\n",
     "from solution import quase_igual\nassert quase_igual(0.1 + 0.2, 0.3)\nassert not quase_igual(1.0, 1.1)\n")
task("bug-data-br", "bugfix", "data_br('2026-12-04') deve ser '04/12/2026'.",
     "def data_br(iso):\n    a, m, d = iso.split('-')\n    return f'{m}/{d}/{a}'\n",
     "def data_br(iso):\n    a, m, d = iso.split('-')\n    return f'{d}/{m}/{a}'\n",
     "from solution import data_br\nassert data_br('2026-12-04') == '04/12/2026'\n")
task("bug-chave-ausente", "bugfix", "preco(tabela, item) devolve None quando o item não existe.",
     "def preco(tabela, item):\n    return tabela[item]\n",
     "def preco(tabela, item):\n    return tabela.get(item)\n",
     "from solution import preco\nassert preco({'a': 1}, 'b') is None\nassert preco({'a': 1}, 'a') == 1\n")
task("feat-moeda-br", "feature", "moeda(1234.5) deve ser 'R$ 1.234,50'.",
     "def moeda(v):\n    raise NotImplementedError\n",
     "def moeda(v):\n    s = f'{abs(v):,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')\n    return ('-' if v < 0 else '') + 'R$ ' + s\n",
     "from solution import moeda\nassert moeda(1234.5) == 'R$ 1.234,50'\nassert moeda(0) == 'R$ 0,00'\nassert moeda(-2) == '-R$ 2,00'\n")
task("feat-cpf-valido", "feature", "cpf_valido(s) confere os dígitos verificadores (aceita pontuação).",
     "def cpf_valido(s):\n    return len(s) == 11\n",
     "def cpf_valido(s):\n    d = [int(c) for c in s if c.isdigit()]\n    if len(d) != 11 or len(set(d)) == 1:\n        return False\n    for n in (9, 10):\n        r = sum(d[i] * (n + 1 - i) for i in range(n)) * 10 % 11 % 10\n        if r != d[n]:\n            return False\n    return True\n",
     "from solution import cpf_valido\nassert cpf_valido('529.982.247-25')\nassert not cpf_valido('529.982.247-24')\nassert not cpf_valido('111.111.111-11')\n")
task("feat-agrupa", "feature", "agrupa(itens, chave) devolve dict chave -> lista, na ordem de chegada.",
     "def agrupa(itens, chave):\n    return {}\n",
     "def agrupa(itens, chave):\n    out = {}\n    for i in itens:\n        out.setdefault(i[chave], []).append(i)\n    return out\n",
     "from solution import agrupa\nr = agrupa([{'t': 'a', 'v': 1}, {'t': 'b', 'v': 2}, {'t': 'a', 'v': 3}], 't')\nassert [x['v'] for x in r['a']] == [1, 3]\nassert list(r) == ['a', 'b']\n")
task("feat-csv-ponto-virgula", "feature", "le_csv(texto) lê CSV com ';' e devolve lista de dicts.",
     "def le_csv(texto):\n    return [l.split(',') for l in texto.splitlines()]\n",
     "import csv, io\ndef le_csv(texto):\n    return list(csv.DictReader(io.StringIO(texto), delimiter=';'))\n",
     "from solution import le_csv\nr = le_csv('nome;idade\\nAna;30\\n')\nassert r == [{'nome': 'Ana', 'idade': '30'}]\n")
task("feat-paginacao", "feature", "pagina(xs, n, tam) devolve a página n (1-based); fora do intervalo -> [].",
     "def pagina(xs, n, tam):\n    return xs[n * tam:(n + 1) * tam]\n",
     "def pagina(xs, n, tam):\n    if n < 1 or tam < 1:\n        return []\n    return xs[(n - 1) * tam:n * tam]\n",
     "from solution import pagina\nassert pagina(list(range(5)), 1, 2) == [0, 1]\nassert pagina(list(range(5)), 3, 2) == [4]\nassert pagina([1], 0, 2) == []\n")
task("feat-retry", "feature", "tenta(f, vezes) chama f até dar certo; relança o último erro.",
     "def tenta(f, vezes):\n    return f()\n",
     "def tenta(f, vezes):\n    erro = None\n    for _ in range(max(1, vezes)):\n        try:\n            return f()\n        except Exception as e:\n            erro = e\n    raise erro\n",
     "from solution import tenta\nn = [0]\ndef f():\n    n[0] += 1\n    if n[0] < 3:\n        raise ValueError('x')\n    return 'ok'\nassert tenta(f, 3) == 'ok'\ntry:\n    tenta(lambda: 1 / 0, 2)\n    raise AssertionError\nexcept ZeroDivisionError:\n    pass\n")
task("feat-palavras-frequentes", "feature", "top_palavras(texto, k) ignora caixa e pontuação; empate por ordem alfabética.",
     "def top_palavras(texto, k):\n    return texto.split()[:k]\n",
     "import re\nfrom collections import Counter\ndef top_palavras(texto, k):\n    c = Counter(re.findall(r'\\w+', texto.lower()))\n    return [w for w, _ in sorted(c.items(), key=lambda x: (-x[1], x[0]))[:k]]\n",
     "from solution import top_palavras\nassert top_palavras('O gato, o rato. O gato!', 2) == ['o', 'gato']\n")
task("feat-validade-email", "feature", "email_valido(s): exatamente um @, domínio com ponto, sem espaços.",
     "def email_valido(s):\n    return '@' in s\n",
     "import re\ndef email_valido(s):\n    return bool(re.fullmatch(r'[^@\\s]+@[^@\\s]+\\.[^@\\s]+', s))\n",
     "from solution import email_valido\nassert email_valido('a@b.com')\nassert not email_valido('a@b')\nassert not email_valido('a b@c.com')\nassert not email_valido('a@@b.com')\n")
task("ref-duplicacao", "refactor", "total_com_imposto deve dar o mesmo resultado sem as duas cópias da regra (uma função).",
     "def total_com_imposto(itens):\n    t = 0\n    for p, q in itens:\n        t += p * q\n    return round(t * 1.1, 2)\n",
     "def subtotal(itens):\n    return sum(p * q for p, q in itens)\ndef total_com_imposto(itens, taxa=0.1):\n    return round(subtotal(itens) * (1 + taxa), 2)\n",
     "from solution import total_com_imposto, subtotal\nassert total_com_imposto([(10, 2)]) == 22.0\nassert subtotal([(1, 3)]) == 3\nassert total_com_imposto([(10, 1)], taxa=0) == 10\n")
task("ref-classe-dados", "refactor", "Ponto deve ser imutável e comparável por valor.",
     "class Ponto:\n    def __init__(self, x, y):\n        self.x, self.y = x, y\n",
     "from dataclasses import dataclass\n@dataclass(frozen=True)\nclass Ponto:\n    x: float\n    y: float\n",
     "from solution import Ponto\nassert Ponto(1, 2) == Ponto(1, 2)\ntry:\n    Ponto(1, 2).x = 3\n    raise AssertionError\nexcept AttributeError:\n    pass\nassert len({Ponto(1, 2), Ponto(1, 2)}) == 1\n")
task("ref-sem-global", "refactor", "Contador sem variável global: cada instância conta sozinha.",
     "N = 0\ndef conta():\n    global N\n    N += 1\n    return N\nclass Contador:\n    def conta(self):\n        return conta()\n",
     "class Contador:\n    def __init__(self):\n        self.n = 0\n    def conta(self):\n        self.n += 1\n        return self.n\n",
     "from solution import Contador\na, b = Contador(), Contador()\na.conta(); a.conta()\nassert b.conta() == 1\nassert a.conta() == 3\n")
task("perf-pertence", "perf", "comuns(a, b) com listas de 200 mil itens deve rodar em menos de 1 s.",
     "def comuns(a, b):\n    return sorted(x for x in a if x in b)\n",
     "def comuns(a, b):\n    sb = set(b)\n    return sorted(x for x in a if x in sb)\n",
     "import time\nfrom solution import comuns\na = list(range(0, 200000, 2)); b = list(range(0, 200000, 3))\nt = time.perf_counter(); r = comuns(a, b)\nassert time.perf_counter() - t < 1.0\nassert r[:3] == [0, 6, 12]\n")
task("perf-concatenacao", "perf", "junta(n) monta string de n números separados por vírgula de forma linear.",
     "def junta(n):\n    s = ''\n    for i in range(n):\n        s = s + str(i) + ','\n    return s[:-1]\n",
     "def junta(n):\n    return ','.join(map(str, range(n)))\n",
     "import time\nfrom solution import junta\nassert junta(3) == '0,1,2'\nassert junta(0) == ''\nt = time.perf_counter(); junta(300000)\nassert time.perf_counter() - t < 0.5\n")
task("perf-fibonacci", "perf", "fib(80) deve sair instantâneo.",
     "def fib(n):\n    return n if n < 2 else fib(n - 1) + fib(n - 2)\n",
     "def fib(n):\n    a, b = 0, 1\n    for _ in range(n):\n        a, b = b, a + b\n    return a\n",
     "import time\nfrom solution import fib\nt = time.perf_counter()\nassert fib(80) == 23416728348467685\nassert time.perf_counter() - t < 0.5\n")
task("sec-caminho", "security", "abre_seguro(base, nome) recusa nomes que saem da pasta base (../, absolutos).",
     "import os\ndef abre_seguro(base, nome):\n    return os.path.join(base, nome)\n",
     "import os\ndef abre_seguro(base, nome):\n    base = os.path.realpath(base)\n    alvo = os.path.realpath(os.path.join(base, nome))\n    if os.path.commonpath([base, alvo]) != base:\n        raise ValueError('fora da base')\n    return alvo\n",
     "import os, tempfile\nfrom solution import abre_seguro\nb = tempfile.mkdtemp()\nassert abre_seguro(b, 'a.txt').endswith('a.txt')\nfor ruim in ('../x', os.path.abspath(os.sep + 'x')):\n    try:\n        abre_seguro(b, ruim)\n        raise AssertionError(ruim)\n    except ValueError:\n        pass\n")
task("sec-sql", "security", "busca(con, nome) não pode concatenar texto na SQL.",
     "def busca(con, nome):\n    return con.execute(\"SELECT id FROM p WHERE nome = '\" + nome + \"'\").fetchall()\n",
     "def busca(con, nome):\n    return con.execute('SELECT id FROM p WHERE nome = ?', (nome,)).fetchall()\n",
     "import sqlite3\nfrom solution import busca\nc = sqlite3.connect(':memory:'); c.execute('CREATE TABLE p (id, nome)'); c.execute(\"INSERT INTO p VALUES (1, 'ana')\")\nassert busca(c, 'ana') == [(1,)]\nassert busca(c, \"x' OR '1'='1\") == []\n")
task("sec-html", "security", "cartao(nome) deve escapar HTML.",
     "def cartao(nome):\n    return '<p>' + nome + '</p>'\n",
     "import html\ndef cartao(nome):\n    return '<p>' + html.escape(nome) + '</p>'\n",
     "from solution import cartao\nassert cartao('<b>') == '<p>&lt;b&gt;</p>'\nassert cartao('Ana') == '<p>Ana</p>'\n")
task("sec-comparacao-token", "security", "confere(token, esperado) em tempo constante e falso para vazio.",
     "def confere(token, esperado):\n    return token == esperado\n",
     "import hmac\ndef confere(token, esperado):\n    return bool(token) and bool(esperado) and hmac.compare_digest(token, esperado)\n",
     "from solution import confere\nimport inspect, solution\nassert confere('a', 'a') and not confere('a', 'b') and not confere('', '')\nassert 'compare_digest' in inspect.getsource(solution)\n")
task("test-escrever-casos", "test", "Implemente eh_bissexto(ano) seguindo as regras do calendário gregoriano.",
     "def eh_bissexto(ano):\n    return ano % 4 == 0\n",
     "def eh_bissexto(ano):\n    return ano % 4 == 0 and (ano % 100 != 0 or ano % 400 == 0)\n",
     "from solution import eh_bissexto\nassert eh_bissexto(2024) and eh_bissexto(2000)\nassert not eh_bissexto(1900) and not eh_bissexto(2026)\n")
task("api-erro-explicito", "api", "parse_idade(s) devolve int ou levanta ValueError com mensagem em PT-BR.",
     "def parse_idade(s):\n    return int(s)\n",
     "def parse_idade(s):\n    try:\n        n = int(str(s).strip())\n    except ValueError:\n        raise ValueError('idade inválida') from None\n    if not 0 <= n <= 150:\n        raise ValueError('idade fora do intervalo')\n    return n\n",
     "from solution import parse_idade\nassert parse_idade(' 30 ') == 30\nfor ruim, msg in (('x', 'inválida'), ('-1', 'intervalo'), ('200', 'intervalo')):\n    try:\n        parse_idade(ruim)\n        raise AssertionError(ruim)\n    except ValueError as e:\n        assert msg in str(e)\n")
task("api-idempotente", "api", "registra(store, chave, valor) é idempotente: repetir a mesma chave não duplica.",
     "def registra(store, chave, valor):\n    store.append((chave, valor))\n    return len(store)\n",
     "def registra(store, chave, valor):\n    if not any(k == chave for k, _ in store):\n        store.append((chave, valor))\n    return len(store)\n",
     "from solution import registra\ns = []\nregistra(s, 'a', 1); registra(s, 'a', 1); registra(s, 'b', 2)\nassert s == [('a', 1), ('b', 2)]\n")
task("api-timeout", "api", "com_prazo(f, segundos) devolve o resultado ou levanta TimeoutError sem esperar f terminar.",
     "def com_prazo(f, segundos):\n    return f()\n",
     "from concurrent.futures import ThreadPoolExecutor, TimeoutError as T\ndef com_prazo(f, segundos):\n    ex = ThreadPoolExecutor(max_workers=1)\n    fut = ex.submit(f)\n    try:\n        return fut.result(timeout=segundos)\n    except T:\n        raise TimeoutError('prazo esgotado') from None\n    finally:\n        ex.shutdown(wait=False)\n",
     "import time\nfrom solution import com_prazo\nassert com_prazo(lambda: 2, 1) == 2\nt = time.perf_counter()\ntry:\n    com_prazo(lambda: time.sleep(2), 0.1)\n    raise AssertionError\nexcept TimeoutError:\n    pass\nassert time.perf_counter() - t < 1.0\n")

TASKS = T
