import pytest

from app.models.client import ClientManager
from app.models.connection import ConnectionsManager
from app.models.connectivity import ConnectivityManager
from app.models.country import CountriesManager
from app.models.package import PackagesManager


@pytest.fixture
def integrated_env(tmp_path):
    clients_path = tmp_path / "clients.jsonl"
    countries_path = tmp_path / "countries.json"
    connections_path = tmp_path / "connections.json"

    client_mgr = ClientManager(filepath=str(clients_path), order=5)
    country_mgr = CountriesManager(filepath=str(countries_path), capacity=11)
    pkg_mgr = PackagesManager()
    conn_mgr = ConnectionsManager(filepath=str(connections_path))

    # Países do exemplo do PDF + um país isolado (CA) sem arestas
    countries = [
        {"code": "BR", "country": "Brasil", "continent": "América do Sul", "provider": "Operadora BR", "tech": "5G", "coordinates": [-14.235, -51.9253]},
        {"code": "PT", "country": "Portugal", "continent": "Europa", "provider": "Operadora PT", "tech": "5G", "coordinates": [39.3999, -8.2245]},
        {"code": "FR", "country": "França", "continent": "Europa", "provider": "Operadora FR", "tech": "5G", "coordinates": [46.2276, 2.2137]},
        {"code": "IT", "country": "Itália", "continent": "Europa", "provider": "Operadora IT", "tech": "5G", "coordinates": [41.8719, 12.5674]},
        {"code": "ES", "country": "Espanha", "continent": "Europa", "provider": "Operadora ES", "tech": "5G", "coordinates": [40.4637, -3.7492]},
        {"code": "CA", "country": "Canadá", "continent": "América do Norte", "provider": "Operadora CA", "tech": "5G", "coordinates": [56.1304, -106.3468]},
    ]
    for c in countries:
        country_mgr.create(c["code"], c)

    # Grafo ponderado igual ao exemplo da pág. 6/7 do PDF (BR -> PT -> FR -> IT = 185 ms)
    conn_mgr.create_connection("BR", "PT", 120.0)
    conn_mgr.create_connection("PT", "ES", 30.0)
    conn_mgr.create_connection("PT", "FR", 40.0)
    conn_mgr.create_connection("FR", "IT", 25.0)
    # Rota alternativa mais cara (BR -> ES -> IT = 260 ms) para validar escolha do Dijkstra
    conn_mgr.create_connection("BR", "ES", 150.0)
    conn_mgr.create_connection("ES", "IT", 110.0)

    client_mgr.create({
        "id": 58372,
        "name": "Maria Silva",
        "email": "maria@email.com",
        "esim": "ESIM-83921",
        "pkg": 102,
        "country": "BR",
        "status": "ativo",
    })
    client_mgr.create({
        "id": 58373,
        "name": "João Inativo",
        "email": "joao@email.com",
        "esim": "ESIM-99999",
        "pkg": 101,
        "country": "",
        "status": "inativo",
    })

    connectivity = ConnectivityManager(
        client_manager=client_mgr,
        countries_manager=country_mgr,
        packages_mgr=pkg_mgr,
        connections_manager=conn_mgr,
    )
    return connectivity, client_mgr, country_mgr, conn_mgr


def test_integrated_connectivity_full_flow_dijkstra(integrated_env):
    connectivity, _, _, _ = integrated_env

    result = connectivity.check(58372, "IT", origin_code="BR")
    assert result is not None

    # 1. Árvore B (Cliente) + 3. Pacote
    assert result["client"]["name"] == "Maria Silva"
    assert result["client"]["esim"] == "ESIM-83921"
    assert result["client"]["pkg_name"] == "Europa Plus"
    assert result["client"]["pkg_data"] == "10 GB"
    assert result["client"]["pkg_validity"] == "30 dias"
    assert result["client"]["btree_search"]["comparisons"] >= 1

    # 2. Tabela Hash (Destino)
    assert result["destination"]["available"] is True
    assert result["destination"]["name"] == "Itália"
    assert result["destination"]["tech"] == "5G"
    assert result["destination"]["hash_search"]["bucket"] is not None
    assert result["destination"]["hash_search"]["comparisons"] >= 1

    # 4 e 5. Grafo (Dijkstra: BR -> PT -> FR -> IT = 185 ms)
    assert result["route"]["algorithm"] == "Dijkstra"
    assert result["route"]["found"] is True
    assert result["route"]["origin"] == "BR"
    assert result["route"]["origin_name"] == "Brasil"
    assert result["route"]["path"] == ["BR", "PT", "FR", "IT"]
    assert result["route"]["path_names"] == ["Brasil", "Portugal", "França", "Itália"]
    assert result["route"]["total_latency"] == 185.0
    assert result["route"]["edges"] == 3

    # 6. Resultado final
    assert result["connectivity"]["status"] == "guaranteed"
    assert result["connectivity"]["guaranteed"] is True
    assert "Brasil → Portugal → França → Itália" in result["connectivity"]["message"]
    assert "185.0 ms" in result["connectivity"]["message"]


def test_integrated_connectivity_origin_resolution_fallback(integrated_env):
    connectivity, _, _, _ = integrated_env

    # Sem origin_code explícito, usa o país do cliente ("BR")
    res_client_country = connectivity.check(58372, "FR")
    assert res_client_country["route"]["origin"] == "BR"
    assert res_client_country["route"]["path"] == ["BR", "PT", "FR"]
    assert res_client_country["route"]["total_latency"] == 160.0

    # Com origin_code explícito ("PT"), sobrescreve o país do cliente
    res_explicit = connectivity.check(58372, "IT", origin_code="PT")
    assert res_explicit["route"]["origin"] == "PT"
    assert res_explicit["route"]["path"] == ["PT", "FR", "IT"]
    assert res_explicit["route"]["total_latency"] == 65.0

    # Cliente sem país cadastrado e sem origin_code faz fallback para "BR"
    res_default = connectivity.check(58373, "PT")
    assert res_default["route"]["origin"] == "BR"
    assert res_default["route"]["found"] is True
    assert res_default["connectivity"]["status"] == "inactive"
    assert res_default["connectivity"]["guaranteed"] is False


def test_integrated_connectivity_no_route_in_graph(integrated_env):
    connectivity, _, _, _ = integrated_env

    # CA está na Tabela Hash (cobertura disponível), mas isolado no Grafo
    result = connectivity.check(58372, "CA", origin_code="BR")
    assert result is not None
    assert result["destination"]["available"] is True
    assert result["route"]["found"] is False
    assert result["route"]["path"] == []
    assert result["route"]["total_latency"] is None
    assert result["connectivity"]["status"] == "no_route"
    assert result["connectivity"]["guaranteed"] is False


def test_integrated_connectivity_uncovered_destination(integrated_env):
    connectivity, _, _, _ = integrated_env

    result = connectivity.check(58372, "XX", origin_code="BR")
    assert result is not None
    assert result["destination"]["available"] is False
    assert result["route"]["found"] is False
    assert result["connectivity"]["status"] == "unavailable"
    assert result["connectivity"]["guaranteed"] is False


def test_integrated_connectivity_client_not_found(integrated_env):
    connectivity, _, _, _ = integrated_env
    assert connectivity.check(999999, "IT", origin_code="BR") is None


def test_home_connectivity_route_and_origin_field(monkeypatch, integrated_env):
    import app.routes.home as home_module
    from run import app

    connectivity, _, _, _ = integrated_env
    monkeypatch.setattr(home_module, "connectivity_manager", connectivity)

    client = app.test_client()

    # Verifica campo de país de origem na Home
    home_resp = client.get("/")
    assert home_resp.status_code == 200
    assert 'id="conn-origin-code"' in home_resp.get_data(as_text=True)

    # Verifica API integrada com origin_code
    api_resp = client.get("/api/connectivity?client_id=58372&country_code=IT&origin_code=BR")
    assert api_resp.status_code == 200
    payload = api_resp.get_json()
    assert payload["route"]["found"] is True
    assert payload["route"]["path"] == ["BR", "PT", "FR", "IT"]
    assert payload["route"]["total_latency"] == 185.0
    assert payload["connectivity"]["guaranteed"] is True
