from typing import Any, TypedDict
import igraph as ig


class Connection(TypedDict):
    id: int
    source: str
    target: str
    latency: float


class ConnectionsManager:
    """
    Gerenciador da rede de conexões entre países usando um único grafo
    não-direcionado e ponderado (via igraph).
    """

    def __init__(self, connections: list[tuple[str, str, float]] | None = None):
        self.graph = ig.Graph(directed=False)
        self._next_id = 1

        if connections:
            for source, target, latency in connections:
                self.create_connection(source, target, latency)

    def _normalize_code(self, code: str) -> str:
        normalized = (code or "").strip().upper()
        if not normalized:
            raise ValueError("Código de país inválido.")
        return normalized

    def _find_vertex(self, code: str) -> int | None:
        try:
            return self.graph.vs.find(name=code).index
        except ValueError:
            return None

    def _ensure_vertex(self, code: str) -> int:
        idx = self._find_vertex(code)
        if idx is None:
            self.graph.add_vertex(name=code)
            idx = self.graph.vcount() - 1
        return idx

    def create_connection(self, source: str, target: str, latency: float) -> Connection:
        src = self._normalize_code(source)
        dst = self._normalize_code(target)

        if src == dst:
            raise ValueError("Os países de origem e destino devem ser diferentes.")
        if latency <= 0:
            raise ValueError("A latência deve ser maior que zero.")

        src_idx = self._ensure_vertex(src)
        dst_idx = self._ensure_vertex(dst)

        if self.graph.get_eid(src_idx, dst_idx, error=False) != -1:
            raise ValueError(f"Conexão entre {src} e {dst} já existe.")

        conn_id = self._next_id
        self._next_id += 1
        self.graph.add_edge(src_idx, dst_idx, weight=float(latency), id=conn_id)

        return {
            "id": conn_id,
            "source": src,
            "target": dst,
            "latency": float(latency),
        }

    def delete_connection(self, connection_id: int) -> None:
        try:
            edge = self.graph.es.find(id=connection_id)
        except ValueError as exc:
            raise ValueError(f"Conexão #{connection_id} não encontrada.") from exc

        self.graph.delete_edges(edge.index)

    def get_all(self) -> list[Connection]:
        return [
            {
                "id": edge["id"],
                "source": self.graph.vs[edge.source]["name"],
                "target": self.graph.vs[edge.target]["name"],
                "latency": edge["weight"],
            }
            for edge in self.graph.es
        ]

    def get_lower_latency(self, source: str, target: str) -> dict[str, Any] | None:
        """Retorna o caminho de menor latência total entre dois países usando Dijkstra."""
        src = self._normalize_code(source)
        dst = self._normalize_code(target)

        src_idx = self._find_vertex(src)
        dst_idx = self._find_vertex(dst)
        if src_idx is None or dst_idx is None:
            return None

        if src_idx == dst_idx:
            return {"path": [src], "total_latency": 0.0, "edges": 0}

        epath = self.graph.get_shortest_paths(
            src_idx, to=dst_idx, weights="weight", output="epath"
        )[0]
        if not epath:
            return None

        vpath = self.graph.get_shortest_paths(
            src_idx, to=dst_idx, weights="weight", output="vpath"
        )[0]
        total_latency = sum(self.graph.es[eid]["weight"] for eid in epath)

        return {
            "path": [self.graph.vs[vid]["name"] for vid in vpath],
            "total_latency": total_latency,
            "edges": len(epath),
        }

    def get_fewer_edges(self, source: str, target: str) -> dict[str, Any] | None:
        """Retorna o caminho com menor quantidade de arestas entre dois países usando BFS."""
        src = self._normalize_code(source)
        dst = self._normalize_code(target)

        src_idx = self._find_vertex(src)
        dst_idx = self._find_vertex(dst)
        if src_idx is None or dst_idx is None:
            return None

        if src_idx == dst_idx:
            return {"path": [src], "edges": 0}

        vids, _, parents = self.graph.bfs(src_idx)
        if dst_idx not in vids:
            return None

        path_indices: list[int] = []
        curr = dst_idx
        while curr != -1:
            path_indices.append(curr)
            curr = parents[curr]
        path_indices.reverse()

        return {
            "path": [self.graph.vs[vid]["name"] for vid in path_indices],
            "edges": len(path_indices) - 1,
        }

    def have_connection(self, source: str, target: str) -> bool:
        """Verifica se existe conexão direta ou indireta entre dois países usando DFS."""
        src = self._normalize_code(source)
        dst = self._normalize_code(target)

        src_idx = self._find_vertex(src)
        dst_idx = self._find_vertex(dst)
        if src_idx is None or dst_idx is None:
            return False

        vids, _ = self.graph.dfs(src_idx)
        return dst_idx in vids
