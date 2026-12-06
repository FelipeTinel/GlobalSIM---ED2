# GlobalSIM — Serviço Internacional de Internet por eSIM (ED II)

Aplicação Web desenvolvida em **Python/Flask** para administração de países atendidos, clientes e eSIMs, pacotes de serviço e rede internacional simulada, aplicando, integrando e instrumentando as estruturas de dados estudadas na disciplina **Estruturas de Dados II**.

---

## Identificação

- **Instituição:** Universidade do Estado da Bahia (UNEB) — DCET/I — Sistemas de Informação
- **Disciplina:** Estruturas de Dados II
- **Docente:** Prof. Maria Inés Restovic
- **Equipe:**
  - Enzo Schubach
  - Felipe Tinel
  - Mirella Costa

---

## Como Executar o Projeto

### 1. Criar e ativar o ambiente virtual

```bash
python3 -m venv venv
source venv/bin/activate
```

### 2. Instalar as dependências

```bash
pip install -r requirements.txt
```

> As dependências incluem `Flask`, `Jinja2`, `igraph` e `pytest`.

### 3. Iniciar o servidor Flask

```bash
python run.py
```

Acesse no navegador:
- **Página Inicial (Mapa, Cobertura, Consulta Integrada e Grafos):** `http://127.0.0.1:5000/`
- **Sessão / Login do Cliente:** `http://127.0.0.1:5000/session`
- **Painel Administrativo e Instrumentação das Estruturas:** `http://127.0.0.1:5000/admin/`

### 4. Executar os testes automatizados

```bash
python -m pytest -v
```

---

## Arquitetura do Projeto

A lógica das estruturas de dados e a camada de persistência ficam totalmente desacopladas das rotas Flask:

```text
GlobalSIM---ED2/
├── run.py                            # Ponto de entrada da aplicação Flask
├── requirements.txt                  # Dependências (Flask, igraph, pytest, ...)
├── scripts/
│   ├── generate_clients.py           # Gerador de ~1.000 clientes em JSONL
│   └── generate_connections.py       # Gerador de conexões ponderadas do grafo
└── app/
    ├── data/
    │   ├── countries.json            # Persistência dos países atendidos (Tabela Hash)
    │   ├── clients.jsonl             # Persistência dos clientes (Árvore B principal)
    │   ├── country_clients.jsonl     # Índice secundário de clientes por país (Diferencial)
    │   ├── packages.json             # Catálogo de pacotes de serviço
    │   └── connections.json          # Persistência das arestas ponderadas (Grafo)
    ├── models/
    │   ├── hash_table.py             # Implementação própria da Tabela Hash e instrumentação
    │   ├── country.py                # Gerenciador de países (CountriesManager)
    │   ├── btree.py                  # Implementação própria da Árvore B e instrumentação
    │   ├── client.py                 # Gerenciador de clientes e índice secundário (ClientManager)
    │   ├── package.py                # Gerenciador de pacotes (PackagesManager)
    │   ├── connection.py             # Grafo ponderado via igraph (ConnectionsManager)
    │   └── connectivity.py           # Consulta final integrada (Árvore B × Hash × Grafo)
    ├── repository/                   # Camada de leitura/escrita em JSON e JSONL
    ├── routes/
    │   ├── home.py                   # Home, cobertura e consulta integrada (/api/connectivity)
    │   ├── admin.py                  # Painel administrativo e CRUD de países (PRG)
    │   ├── client.py                 # Sessão/login, CRUD de clientes e consultas na Árvore B
    │   └── connection.py             # CRUD de conexões, Dijkstra, BFS, DFS e instrumentação
    ├── templates/                    # Templates Jinja (home.html, admin.html, session.html)
    ├── static/                       # CSS e módulos JavaScript (Leaflet, UI e instrumentação)
    └── tests/
        ├── test_country.py           # Testes da Tabela Hash, persistência e rotas admin
        ├── test_client.py            # Testes da Árvore B, índice secundário e pacotes
        ├── test_connection.py        # Testes do Grafo (igraph), BFS, DFS, Dijkstra e rotas
        └── test_connectivity.py      # Testes da Consulta Final Integrada (3 estruturas)
```

---

## Estruturas de Dados Implementadas

### Etapa 1 — Tabela Hash (`app/models/hash_table.py` e `app/models/country.py`)

Gerencia os países atendidos pela GlobalSIM e a consulta de cobertura por código internacional (`BR`, `PT`, `ES`, `IT`, `US`, `CA`, `JP`, etc.):

- **Capacidade Inicial ($M = 11$):** número primo para distribuir chaves e permitir observar colisões reais.
- **Normalização de Chaves:** `strip().upper()` para buscas *case-insensitive*.
- **Função de Espalhamento:** hash polinomial com multiplicador primo $31$:
  $$h(k) = \left(\sum_{i=0}^{|k|-1} \text{hash\_prev} \cdot 31 + \text{ord}(k_i)\right) \bmod M$$
- **Tratamento de Colisões:** Encadeamento Separado (*Separate Chaining*).
- **Persistência:** carga inicial de `app/data/countries.json` para a `HashTable` em memória e sincronização a cada alteração via `POST` (*Post/Redirect/Get*).
- **Instrumentação (`/admin/`):** elementos ($N$), capacidade ($M$), fator de carga ($\alpha = N / M$), buckets ocupados/livres, total de colisões, distribuição visual dos buckets e métricas da última busca.

---

### Etapa 2 — Árvore B e Gerenciamento de Clientes (`app/models/btree.py` e `app/models/client.py`)

Administra grande volume de clientes e eSIMs (~1.000 registros gerados em `app/data/clients.jsonl`) com busca em $O(\log_M N)$:

- **Implementação Própria (`BTree`, `BTreeNode`, `Record`):** sem uso de listas/dicionários ou bibliotecas prontas como mecanismo principal de busca.
- **Chave Primária e Offset:** a Árvore B armazena pares `(id_cliente, byte_offset)`, permitindo localizar o registro diretamente no arquivo `clients.jsonl` via `seek(offset)`.
- **Operações:** carga inicial, cadastro, busca por ID, listagem ordenada (*in-order*), edição, remoção e associação de eSIM e pacote de serviço (`packages.json`).
- **Instrumentação (`/admin/`):** total de clientes indexados ($N$), ordem ($M$), altura ($h$), contagem de divisões (*splits*), comparações e nós visitados na última busca.

---

### Etapa 3 — Grafo Ponderado com `igraph` (`app/models/connection.py` e `app/routes/connection.py`)

Representa a rede internacional da GlobalSIM como um **grafo não-direcionado e ponderado** construído com a biblioteca **`igraph`**, carregado e persistido em `app/data/connections.json`:

- **Modelo:** cada **vértice** representa um país atendido; cada **aresta** representa uma conexão entre pontos da infraestrutura com peso igual à **latência simulada em milissegundos (ms)**.
- **Algoritmos Implementados:**
  - **Dijkstra (`get_lower_latency`):** utiliza `graph.get_shortest_paths(..., weights="weight", output="epath")` para encontrar a rota cuja soma das latências das arestas é mínima.
  - **BFS — Busca em Largura (`get_fewer_edges`):** utiliza `graph.bfs()` para encontrar o caminho com **menor número de saltos (arestas)** entre origem e destino, retornando também a ordem de visitação por camadas.
  - **DFS — Busca em Profundidade (`get_dfs_connection` / `have_connection`):** utiliza `graph.dfs()` para verificar conectividade (alcance direto ou indireto entre países) e retornar a ordem de travessia em profundidade.
- **Visualização e Gerenciamento:** visualização interativa do grafo sobre o mapa (Leaflet) na Home e no Painel Admin, destacando a rota mínima em verde com tooltip de latência nas arestas, além de cadastro e remoção de conexões via `POST`.
- **Instrumentação do Grafo (`/admin/`):** número de vértices ($|V|$), arestas ($|E|$), densidade, componentes conexos, latência média/mínima/máxima, hub principal (vértice de maior grau), grau de cada país e histórico da última consulta executada.

---

## Consulta Final Integrada (`app/models/connectivity.py` e `/api/connectivity`)

Na aba **Simular Viagem** da página inicial, uma única consulta integra todas as estruturas da aplicação:

1. **Árvore B:** busca o cliente pelo `id` e recupera dados pessoais, código eSIM e status da linha.
2. **Tabela Hash:** verifica em $O(1)$ médio se o país de destino possui cobertura, operadora e tecnologia (ex.: 5G).
3. **Pacotes:** identifica nome, franquia de dados e validade do pacote associado ao cliente.
4. **Grafo (`igraph`):** localiza origem e destino na rede e calcula com **Dijkstra** a rota de menor latência total em `ms`.
5. **Resultado e Visualização:** exibe os 3 cards lado a lado (Cliente/Árvore B, Destino/Tabela Hash e Rota/Grafo) com suas respectivas métricas e destaca automaticamente a melhor rota no mapa.

---

## Diferencial da Equipe: Árvore B Secundária para Agrupamento de Clientes por País

### Problema Resolvido
Na Árvore B principal, os clientes são indexados por `id`. Responder a consultas administrativas como *"Quais e quantos clientes utilizam eSIM em determinado país?"* exigiria varrer todos os registros em $O(n)$.

### Solução e Integração
A equipe implementou uma **Árvore B Secundária** (`country_btree` em `ClientManager`) cuja chave é o código do país (`BR`, `IT`, `US`, ...) e cujo valor é o `offset` do grupo de IDs em `app/data/country_clients.jsonl`. Assim:
- A consulta por país localiza o grupo em $O(\log n)$ na Árvore B secundária e recupera os registros completos pela Árvore B principal.
- Toda criação, edição ou remoção de cliente atualiza automaticamente o índice secundário.
- O Painel Administrativo (`/admin/`) exibe a instrumentação dedicada da Árvore B secundária (países indexados, altura, splits, comparações e consulta interativa de clientes por país).
