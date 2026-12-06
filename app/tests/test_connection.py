import pytest

from app.models.connection import ConnectionsManager


@pytest.fixture
def graph_manager(tmp_path):
    filepath = tmp_path / "connections.json"
    mgr = ConnectionsManager(filepath=str(filepath))
    # Grafo de teste com caminho direto caro (BR-IT: 300ms) e caminho indireto barato (BR-PT-FR-IT: 185ms)
    mgr.create_connection("BR", "PT", 120.0)
    mgr.create_connection("PT", "FR", 40.0)
    mgr.create_connection("FR", "IT", 25.0)
    mgr.create_connection("BR", "IT", 300.0)
    mgr.create_connection("US", "CA", 20.0)  # Componente desconexo de BR/PT/FR/IT
    return mgr


def test_create_validations_and_persistence(tmp_path):
    filepath = tmp_path / "persist_connections.json"
    mgr = ConnectionsManager(filepath=str(filepath))

    conn = mgr.create_connection("br", "pt", 120.5)
    assert conn == {"id": 1, "source": "BR", "target": "PT", "latency": 120.5}

    with pytest.raises(ValueError):
        mgr.create_connection("BR", "PT", 90.0)  # duplicada

    with pytest.raises(ValueError):
        mgr.create_connection("BR", "BR", 10.0)  # mesmo país

    with pytest.raises(ValueError):
        mgr.create_connection("BR", "US", 0)  # latência inválida

    # Recarrega de disco em nova instância
    reloaded = ConnectionsManager(filepath=str(filepath))
    assert reloaded.get_all() == [{"id": 1, "source": "BR", "target": "PT", "latency": 120.5}]


def test_dijkstra_prefers_lower_latency_over_fewer_edges(graph_manager):
    result = graph_manager.get_lower_latency("BR", "IT")
    assert result is not None
    assert result["path"] == ["BR", "PT", "FR", "IT"]
    assert result["total_latency"] == 185.0
    assert result["edges"] == 3

    # Componente desconexo retorna None
    assert graph_manager.get_lower_latency("BR", "US") is None


def test_bfs_prefers_fewer_edges_and_returns_traversal(graph_manager):
    result = graph_manager.get_fewer_edges("BR", "IT")
    assert result is not None
    assert result["path"] == ["BR", "IT"]
    assert result["edges"] == 1
    assert result["traversal"][0] == "BR"
    assert set(result["traversal"]) == {"BR", "PT", "FR", "IT"}

    assert graph_manager.get_fewer_edges("BR", "CA") is None


def test_dfs_connectivity_and_traversal(graph_manager):
    connected = graph_manager.get_dfs_connection("BR", "FR")
    assert connected["connected"] is True
    assert connected["traversal"][0] == "BR"
    assert set(connected["traversal"]) == {"BR", "PT", "FR", "IT"}

    disconnected = graph_manager.get_dfs_connection("BR", "US")
    assert disconnected["connected"] is False
    assert "US" not in disconnected["traversal"]

    assert graph_manager.have_connection("US", "CA") is True
    assert graph_manager.have_connection("US", "BR") is False


def test_delete_connection_and_instrumentation(graph_manager):
    graph_manager.get_lower_latency("BR", "IT")
    inst = graph_manager.get_instrumentation()

    assert inst["vertices"] == 6
    assert inst["edges"] == 5
    assert inst["connected_components"] == 2
    assert inst["min_latency"] == 20.0
    assert inst["max_latency"] == 300.0
    assert inst["avg_latency"] == 101.0
    assert inst["most_connected"]["degree"] == 2
    assert inst["last_query"]["algorithm"] == "Dijkstra"
    assert inst["last_query"]["source"] == "BR"
    assert inst["last_query"]["target"] == "IT"

    # Remove a conexão BR-PT (id=1) e verifica atualização
    graph_manager.delete_connection(1)
    assert graph_manager.get_instrumentation()["edges"] == 4
    with pytest.raises(ValueError):
        graph_manager.delete_connection(999)


def test_connection_routes_and_post_delete(tmp_path, monkeypatch):
    import app.routes.admin as admin_module
    import app.routes.connection as conn_module
    from run import app

    isolated_mgr = ConnectionsManager(filepath=str(tmp_path / "api_conns.json"))
    monkeypatch.setattr(conn_module, "connections_manager", isolated_mgr)
    monkeypatch.setattr(admin_module, "connections_manager", isolated_mgr)

    client = app.test_client()

    # POST cria conexão
    res_create = client.post("/api/connections", json={"source": "BR", "target": "PT", "latency": 120})
    assert res_create.status_code == 201
    created = res_create.get_json()
    assert created["id"] == 1

    # GET instrumentação
    res_inst = client.get("/api/connections/instrumentation")
    assert res_inst.status_code == 200
    assert res_inst.get_json()["edges"] == 1

    # GET DFS retorna traversal
    res_dfs = client.get("/api/connections/have-connection?source=BR&target=PT")
    assert res_dfs.status_code == 200
    dfs_json = res_dfs.get_json()
    assert dfs_json["connected"] is True
    assert dfs_json["traversal"] == ["BR", "PT"]

    # Admin renderiza card de instrumentação do grafo
    res_admin = client.get("/admin/")
    assert res_admin.status_code == 200
    assert "Instrumentação do Grafo (igraph)" in res_admin.get_data(as_text=True)

    # POST remove conexão (conforme regra geral do trabalho)
    res_del = client.post("/api/connections/1/delete")
    assert res_del.status_code == 200
    assert isolated_mgr.get_all() == []
