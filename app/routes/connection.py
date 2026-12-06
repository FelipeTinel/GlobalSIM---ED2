from flask import Blueprint, jsonify, request
from app.models.connection import ConnectionsManager

connections_bp = Blueprint('connection', __name__)
connections_manager = ConnectionsManager()


def _extract_payload() -> dict:
    if request.is_json:
        return request.get_json(silent=True) or {}
    return request.form.to_dict()


@connections_bp.route('/api/connections', methods=['GET'])
def list_connections():
    return jsonify(connections_manager.get_all()), 200


@connections_bp.route('/api/connections', methods=['POST'])
def create_connection():
    data = _extract_payload()
    if not data:
        return jsonify({"error": "Dados da conexão não informados."}), 400

    source = data.get("source", "")
    target = data.get("target", "")
    try:
        latency = float(data.get("latency", 0))
    except (TypeError, ValueError):
        return jsonify({"error": "Latência inválida."}), 400

    try:
        connection = connections_manager.create_connection(source, target, latency)
    except ValueError as err:
        return jsonify({"error": str(err)}), 400

    return jsonify(connection), 201


@connections_bp.route('/api/connections/instrumentation', methods=['GET'])
def get_graph_instrumentation():
    return jsonify(connections_manager.get_instrumentation()), 200


@connections_bp.route('/api/connections/<int:connection_id>', methods=['DELETE'])
@connections_bp.route('/api/connections/<int:connection_id>/delete', methods=['POST'])
def delete_connection(connection_id: int):
    try:
        connections_manager.delete_connection(connection_id)
    except ValueError as err:
        return jsonify({"error": str(err)}), 404

    return jsonify({"deleted": connection_id}), 200


@connections_bp.route('/api/connections/lower-latency', methods=['GET'])
def get_lower_latency():
    source = request.args.get('source', '').strip().upper()
    target = request.args.get('target', '').strip().upper()
    if not source or not target:
        return jsonify({"error": "Parâmetros 'source' e 'target' são obrigatórios."}), 400

    result = connections_manager.get_lower_latency(source, target)
    if not result:
        return jsonify({
            "found": False,
            "algorithm": "Dijkstra",
            "error": f"Nenhuma rota encontrada entre {source} e {target}.",
        }), 404

    return jsonify({"found": True, "algorithm": "Dijkstra", **result}), 200


@connections_bp.route('/api/connections/fewer-edges', methods=['GET'])
def get_fewer_edges():
    source = request.args.get('source', '').strip().upper()
    target = request.args.get('target', '').strip().upper()
    if not source or not target:
        return jsonify({"error": "Parâmetros 'source' e 'target' são obrigatórios."}), 400

    result = connections_manager.get_fewer_edges(source, target)
    if not result:
        return jsonify({
            "found": False,
            "algorithm": "BFS",
            "error": f"Nenhuma rota encontrada entre {source} e {target}.",
        }), 404

    return jsonify({"found": True, "algorithm": "BFS", **result}), 200


@connections_bp.route('/api/connections/have-connection', methods=['GET'])
def have_connection():
    source = request.args.get('source', '').strip().upper()
    target = request.args.get('target', '').strip().upper()
    if not source or not target:
        return jsonify({"error": "Parâmetros 'source' e 'target' são obrigatórios."}), 400

    dfs_result = connections_manager.get_dfs_connection(source, target)
    return jsonify({
        "connected": dfs_result["connected"],
        "traversal": dfs_result["traversal"],
        "algorithm": "DFS",
        "source": source,
        "target": target,
    }), 200
