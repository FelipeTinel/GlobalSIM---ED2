from typing import Any
from app.models.client import ClientManager
from app.models.connection import ConnectionsManager
from app.models.country import CountriesManager
from app.models.package import PackagesManager, packages_manager

PACKAGE_NAMES: dict[int, str] = {
    pkg["code"]: f"{pkg['name']} ({pkg['data']} • {pkg['validity']})"
    for pkg in packages_manager.get_all()
}

DEFAULT_ORIGIN_COUNTRY = "BR"


class ConnectivityManager:

    def __init__(
        self,
        client_manager: ClientManager | None = None,
        countries_manager: CountriesManager | None = None,
        packages_mgr: PackagesManager | None = None,
        connections_manager: ConnectionsManager | None = None,
    ):
        self.client_manager = client_manager or ClientManager()
        self.countries_manager = countries_manager or CountriesManager()
        self.packages_manager = packages_mgr or packages_manager
        self.connections_manager = connections_manager or ConnectionsManager()

    def _evaluate_connectivity(
        self,
        client: dict[str, Any],
        country: dict[str, Any] | None,
        code: str,
        route_info: dict[str, Any],
    ) -> dict[str, Any]:
        is_client_active = (client.get("status") or "").lower() == "ativo"

        if not is_client_active:
            return {
                "status": "inactive",
                "label": "eSIM Inativo",
                "message": f"O eSIM ({client.get('esim')}) de {client.get('name')} está inativo. Ative sua linha antes de viajar.",
                "guaranteed": False,
            }

        if not country:
            return {
                "status": "unavailable",
                "label": "Sem Cobertura no Destino",
                "message": f"O destino '{code}' não possui cobertura disponível na rede GlobalSIM.",
                "guaranteed": False,
            }

        if not route_info.get("found"):
            return {
                "status": "no_route",
                "label": "Sem Rota na Rede",
                "message": (
                    f"{country.get('country')} possui cobertura, mas não há rota disponível no grafo "
                    f"entre {route_info['origin_name']} ({route_info['origin']}) e "
                    f"{country.get('country')} ({code})."
                ),
                "guaranteed": False,
            }

        route_text = " → ".join(route_info["path_names"])
        return {
            "status": "guaranteed",
            "label": "Conectividade Garantida!",
            "message": (
                f"O plano de {client.get('name')} funcionará normalmente em {country.get('country')} "
                f"via rede {country.get('tech')} da operadora {country.get('provider')}. "
                f"Melhor rota: {route_text} ({route_info['total_latency']} ms)."
            ),
            "guaranteed": True,
        }

    def check(
        self,
        client_id: int,
        country_code: str,
        origin_code: str | None = None,
    ) -> dict[str, Any] | None:

        code = country_code.strip().upper()

        # 1. Pesquisar o cliente na Árvore B
        client = self.client_manager.get(client_id)
        if not client:
            return None

        btree_inst = self.client_manager.get_instrumentation()

        # 2. Verificar na Tabela Hash se o destino é atendido
        country = self.countries_manager.get(code)
        hash_inst = self.countries_manager.get_instrumentation()

        # 3. Identificar o pacote associado ao cliente
        pkg_code = client.get("pkg")
        pkg_info = self.packages_manager.get(pkg_code)
        pkg_name = pkg_info["name"] if pkg_info else f"Pacote #{pkg_code}"
        pkg_data = pkg_info["data"] if pkg_info else "—"
        pkg_validity = pkg_info["validity"] if pkg_info else "—"

        # 4 e 5. Localizar origem e destino no Grafo e calcular menor latência com Dijkstra
        resolved_origin = (
            (origin_code or "").strip().upper()
            or str(client.get("country") or "").strip().upper()
            or DEFAULT_ORIGIN_COUNTRY
        )

        # Mapa auxiliar via get_all() para não alterar a instrumentação da última busca na Tabela Hash
        country_names: dict[str, str] = {
            c["code"].strip().upper(): (c.get("country") or c["code"].strip().upper())
            for c in self.countries_manager.get_all()
            if c.get("code")
        }

        route_result = (
            self.connections_manager.get_lower_latency(resolved_origin, code)
            if country is not None
            else None
        )

        path_codes = route_result["path"] if route_result else []
        route_info = {
            "algorithm": "Dijkstra",
            "origin": resolved_origin,
            "origin_name": country_names.get(resolved_origin, resolved_origin),
            "destination": country.get("code", code).upper() if country else code,
            "destination_name": country.get("country") if country else country_names.get(code, code),
            "found": route_result is not None,
            "path": path_codes,
            "path_names": [country_names.get(c, c) for c in path_codes],
            "total_latency": route_result["total_latency"] if route_result else None,
            "edges": route_result["edges"] if route_result else None,
        }

        connectivity_info = self._evaluate_connectivity(client, country, code, route_info)

        return {
            "client": {
                "id": client["id"],
                "name": client["name"],
                "email": client.get("email"),
                "esim": client.get("esim"),
                "country": str(client.get("country") or "").strip().upper(),
                "pkg": pkg_code,
                "pkg_name": pkg_name,
                "pkg_data": pkg_data,
                "pkg_validity": pkg_validity,
                "status": client.get("status"),
                "btree_search": {
                    "key": btree_inst.get("last_search_key"),
                    "comparisons": btree_inst.get("last_search_comparisons"),
                    "nodes_visited": btree_inst.get("last_search_nodes_visited"),
                },
            },
            "destination": {
                "code": country.get("code", code).upper() if country else code,
                "name": country.get("country") if country else None,
                "continent": country.get("continent") if country else None,
                "provider": country.get("provider") if country else None,
                "tech": country.get("tech") if country else None,
                "available": country is not None,
                "hash_search": {
                    "bucket": hash_inst.get("last_search_bucket"),
                    "comparisons": hash_inst.get("last_search_comparisons"),
                },
            },
            "route": route_info,
            "connectivity": connectivity_info,
        }
