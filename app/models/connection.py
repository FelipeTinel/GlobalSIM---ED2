from typing import Any, TypedDict
import igraph as ig
from app.repository.connection import ConnectionRepository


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

    def __init__(
        self,
        filepath: str | None = "app/data/connections.json",
        connections: list[tuple[str, str, float]] | None = None,
    ):
        self.graph = ig.Graph(directed=False)
        self._next_id = 1
        self.last_query_algorithm: str | None = None
        self.last_query_source: str | None = None
        self.last_query_target: str | None = None
        self.last_query_result: str | None = None
        self.repo = ConnectionRepository(filepath) if filepath else None

        if self.repo:
            self._load_from_json()

        if connections:
            for source, target, latency in connections:
                self.create_connection(source, target, latency)

    def _load_from_json(self) -> None:
        saved_connections = self.repo.load_all()
        max_id = 0

        for item in saved_connections:
            src = self._normalize_code(str(item.get("source", "")))
            dst = self._normalize_code(str(item.get("target", "")))
            latency = float(item.get("latency", 0))
            if src == dst or latency <= 0:
                continue

            src_idx = self._ensure_vertex(src)
            dst_idx = self._ensure_vertex(dst)
            if self.graph.get_eid(src_idx, dst_idx, error=False) != -1:
                continue

            conn_id = int(item.get("id") or (max_id + 1))
            max_id = max(max_id, conn_id)
            self.graph.add_edge(src_idx, dst_idx, weight=latency, id=conn_id)

        self._next_id = max_id + 1

    def _persist(self) -> None:
        if self.repo:
            self.repo.save_all(self.get_all())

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
        self._persist()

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
        self._persist()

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

    def _record_query(self, algorithm: str, source: str, target: str, result: str) -> None:
        self.last_query_algorithm = algorithm
        self.last_query_source = source
        self.last_query_target = target
        self.last_query_result = result

    def get_lower_latency(self, source: str, target: str) -> dict[str, Any] | None:
        """Retorna o caminho de menor latência total entre dois países usando Dijkstra."""
        src = self._normalize_code(source)
        dst = self._normalize_code(target)

        src_idx = self._find_vertex(src)
        dst_idx = self._find_vertex(dst)
        if src_idx is None or dst_idx is None:
            self._record_query("Dijkstra", src, dst, "Sem rota")
            return None

        if src_idx == dst_idx:
            self._record_query("Dijkstra", src, dst, f"{src} (0.0 ms)")
            return {"path": [src], "total_latency": 0.0, "edges": 0}

        epath = self.graph.get_shortest_paths(
            src_idx, to=dst_idx, weights="weight", output="epath"
        )[0]
        if not epath:
            self._record_query("Dijkstra", src, dst, "Sem rota")
            return None

        path_indices = [src_idx]
        curr = src_idx
        total_latency = 0.0
        for eid in epath:
            edge = self.graph.es[eid]
            total_latency += edge["weight"]
            curr = edge.target if edge.source == curr else edge.source
            path_indices.append(curr)

        path_names = [self.graph.vs[vid]["name"] for vid in path_indices]
        rounded_latency = round(total_latency, 2)
        self._record_query("Dijkstra", src, dst, f"{' → '.join(path_names)} ({rounded_latency} ms)")

        return {
            "path": path_names,
            "total_latency": rounded_latency,
            "edges": len(epath),
        }

    def get_fewer_edges(self, source: str, target: str) -> dict[str, Any] | None:
        """Retorna o caminho com menor quantidade de arestas entre dois países usando BFS."""
        src = self._normalize_code(source)
        dst = self._normalize_code(target)

        src_idx = self._find_vertex(src)
        dst_idx = self._find_vertex(dst)
        if src_idx is None or dst_idx is None:
            self._record_query("BFS", src, dst, "Sem rota")
            return None

        vids, _, parents = self.graph.bfs(src_idx)
        traversal = [self.graph.vs[vid]["name"] for vid in vids]

        if src_idx == dst_idx:
            self._record_query("BFS", src, dst, f"{src} (0 arestas)")
            return {"path": [src], "edges": 0, "traversal": traversal}

        if dst_idx not in vids:
            self._record_query("BFS", src, dst, "Sem rota")
            return None

        path_indices: list[int] = []
        curr = dst_idx
        while curr != -1:
            path_indices.append(curr)
            curr = parents[curr]
        path_indices.reverse()

        path_names = [self.graph.vs[vid]["name"] for vid in path_indices]
        edges_count = len(path_indices) - 1
        self._record_query("BFS", src, dst, f"{' → '.join(path_names)} ({edges_count} aresta(s))")

        return {
            "path": path_names,
            "edges": edges_count,
            "traversal": traversal,
        }

    def get_dfs_connection(self, source: str, target: str) -> dict[str, Any]:
        """Executa DFS a partir da origem, retornando conectividade e ordem de visitação."""
        src = self._normalize_code(source)
        dst = self._normalize_code(target)

        src_idx = self._find_vertex(src)
        dst_idx = self._find_vertex(dst)
        if src_idx is None:
            self._record_query("DFS", src, dst, "Desconectados")
            return {"connected": False, "traversal": []}

        vids, _ = self.graph.dfs(src_idx)
        traversal = [self.graph.vs[vid]["name"] for vid in vids]
        connected = dst_idx is not None and dst_idx in vids
        self._record_query("DFS", src, dst, "Conectados" if connected else "Desconectados")
        return {"connected": connected, "traversal": traversal}

    def have_connection(self, source: str, target: str) -> bool:
        """Verifica se existe conexão direta ou indireta entre dois países usando DFS."""
        return self.get_dfs_connection(source, target)["connected"]

    def get_instrumentation(self) -> dict[str, Any]:
        """Retorna métricas estruturais e da última consulta realizada no grafo."""
        vcount = self.graph.vcount()
        ecount = self.graph.ecount()
        weights = list(self.graph.es["weight"]) if ecount > 0 else []

        degrees = sorted(
            [
                {"code": v["name"], "degree": int(self.graph.degree(v.index))}
                for v in self.graph.vs
            ],
            key=lambda item: (-item["degree"], item["code"]),
        )

        return {
            "vertices": vcount,
            "edges": ecount,
            "density": round(self.graph.density(), 4) if vcount >= 2 else 0.0,
            "connected_components": len(self.graph.connected_components()) if vcount > 0 else 0,
            "avg_latency": round(sum(weights) / len(weights), 2) if weights else 0.0,
            "min_latency": round(min(weights), 2) if weights else 0.0,
            "max_latency": round(max(weights), 2) if weights else 0.0,
            "most_connected": degrees[0] if degrees else None,
            "degrees": degrees,
            "last_query": {
                "algorithm": self.last_query_algorithm,
                "source": self.last_query_source,
                "target": self.last_query_target,
                "result": self.last_query_result,
            },
        }
