import { state } from './state.js';
import { getCoords } from '../shared/coords.js';

let connMap = null;
let markerLayer = null;
let edgeLayer = null;
let connections = [];

function findCountryCoords(code) {
    if (!code || !state.countries) return null;
    const upper = code.trim().toUpperCase();
    const entry = Object.entries(state.countries).find(
        ([k]) => k.toUpperCase() === upper
    );
    return entry ? getCoords(entry[1]) : null;
}

function isEdgeInPath(conn, path) {
    if (!path || path.length < 2) return false;
    const s = conn.source.toUpperCase();
    const t = conn.target.toUpperCase();
    for (let i = 0; i < path.length - 1; i++) {
        const a = path[i].toUpperCase();
        const b = path[i + 1].toUpperCase();
        if ((s === a && t === b) || (s === b && t === a)) return true;
    }
    return false;
}

function showFeedback(el, message, type = 'info') {
    if (!el) return;
    el.className = `feedback-msg ${type}`;
    el.textContent = message;
    el.hidden = false;
}

function initConnectionsMap() {
    const container = document.getElementById('admin-connections-map');
    if (!container || connMap) return;

    connMap = L.map('admin-connections-map').setView([20, 0], 2);
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        minZoom: 2,
        maxZoom: 10,
        attribution: '&copy; OpenStreetMap contributors',
    }).addTo(connMap);

    markerLayer = L.layerGroup().addTo(connMap);
    edgeLayer = L.layerGroup().addTo(connMap);
}

function renderConnectionsMap(highlightPath = null) {
    if (!connMap || !markerLayer || !edgeLayer) return;

    markerLayer.clearLayers();
    edgeLayer.clearLayers();

    Object.entries(state.countries || {}).forEach(([id, country]) => {
        const coords = getCoords(country);
        if (!coords) return;
        const marker = L.circleMarker(coords, {
            radius: 6,
            color: '#1d4ed8',
            fillColor: '#3b82f6',
            fillOpacity: 0.9,
            weight: 2,
        }).addTo(markerLayer);
        marker.bindTooltip(`${country.name || id} (${id.toUpperCase()})`);
    });

    connections.forEach((conn) => {
        const srcCoords = findCountryCoords(conn.source);
        const dstCoords = findCountryCoords(conn.target);
        if (!srcCoords || !dstCoords) return;

        const highlighted = isEdgeInPath(conn, highlightPath);
        const line = L.polyline([srcCoords, dstCoords], {
            color: highlighted ? '#10b981' : (highlightPath ? '#94a3b8' : '#2563eb'),
            weight: highlighted ? 5 : 2.5,
            opacity: highlighted ? 0.95 : (highlightPath ? 0.4 : 0.8),
        }).addTo(edgeLayer);

        line.bindTooltip(`${conn.source} ↔ ${conn.target} • ${conn.latency} ms`, {
            sticky: true,
        });
    });
}

function renderConnectionsList() {
    const listEl = document.getElementById('admin-connections-list');
    const countEl = document.getElementById('admin-connections-count');
    if (countEl) countEl.textContent = String(connections.length);
    if (!listEl) return;

    if (!connections.length) {
        listEl.innerHTML = '<li class="placeholder">Nenhuma conexão cadastrada no grafo.</li>';
        return;
    }

    listEl.innerHTML = connections
        .map(
            (conn) => `
            <li class="country-item" style="justify-content: space-between; cursor: default;">
                <div style="display: flex; align-items: center; gap: 10px;">
                    <span class="country-code">#${conn.id}</span>
                    <div class="country-main">
                        <span class="country-name">${conn.source} ↔ ${conn.target}</span>
                        <span class="country-meta">Latência: ${conn.latency} ms</span>
                    </div>
                </div>
                <button type="button" class="btn-danger btn-delete-conn" data-id="${conn.id}" style="padding: 5px 10px; font-size: 0.8rem;">
                    Excluir
                </button>
            </li>`
        )
        .join('');

    listEl.querySelectorAll('.btn-delete-conn').forEach((btn) => {
        btn.addEventListener('click', async () => {
            const id = Number(btn.getAttribute('data-id'));
            if (!confirm(`Remover conexão #${id}?`)) return;
            const res = await fetch(`/api/connections/${id}/delete`, { method: 'POST' });
            if (res.ok) {
                await loadConnections();
            }
        });
    });
}

function renderGraphInstrumentation(inst) {
    if (!inst) return;
    const setText = (id, val) => {
        const el = document.getElementById(id);
        if (el) el.textContent = val;
    };

    setText('graph-components-badge', `${inst.connected_components ?? 0} comp.`);
    setText('graph-metric-vertices', String(inst.vertices ?? 0));
    setText('graph-metric-edges', String(inst.edges ?? 0));
    setText('graph-metric-density', String(inst.density ?? 0));
    setText('graph-metric-avg-latency', `${inst.avg_latency ?? 0} ms`);
    setText(
        'graph-metric-minmax-latency',
        inst.edges > 0
            ? `Mín: ${inst.min_latency} ms · Máx: ${inst.max_latency} ms`
            : 'Sem conexões cadastradas'
    );
    setText(
        'graph-metric-hub',
        inst.most_connected
            ? `${inst.most_connected.code} (grau ${inst.most_connected.degree})`
            : '—'
    );

    const lastQ = inst.last_query || {};
    setText('graph-metric-last-algo', lastQ.algorithm || '—');
    setText(
        'graph-metric-last-detail',
        lastQ.result
            ? `${lastQ.source} → ${lastQ.target}: ${lastQ.result}`
            : 'Nenhuma consulta executada'
    );

    const degreesEl = document.getElementById('graph-degrees-list');
    if (degreesEl) {
        if (inst.degrees && inst.degrees.length) {
            degreesEl.innerHTML = inst.degrees
                .map(
                    (item) => `
                    <span class="badge" style="padding: 5px 10px; font-size: 0.82rem;">
                        ${item.code} · grau ${item.degree}
                    </span>`
                )
                .join('');
        } else {
            degreesEl.innerHTML = '<span class="metric-sub">Nenhum vértice no grafo.</span>';
        }
    }
}

async function loadGraphInstrumentation() {
    try {
        const res = await fetch('/api/connections/instrumentation');
        if (res.ok) {
            renderGraphInstrumentation(await res.json());
        }
    } catch (err) {
        console.warn('Erro ao carregar instrumentação do grafo:', err);
    }
}

async function loadConnections() {
    const res = await fetch('/api/connections');
    connections = res.ok ? await res.json() : [];
    renderConnectionsList();
    renderConnectionsMap();
    await loadGraphInstrumentation();
}

async function handleCreateConnection(e) {
    e.preventDefault();
    const source = document.getElementById('admin-conn-source')?.value;
    const target = document.getElementById('admin-conn-target')?.value;
    const latency = document.getElementById('admin-conn-latency')?.value;
    const feedback = document.getElementById('admin-conn-feedback');

    const res = await fetch('/api/connections', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ source, target, latency: Number(latency) }),
    });
    const data = await res.json();

    if (res.ok) {
        showFeedback(feedback, `Conexão #${data.id} (${data.source} ↔ ${data.target}, ${data.latency} ms) adicionada!`, 'success');
        document.getElementById('admin-connection-form')?.reset();
        await loadConnections();
    } else {
        showFeedback(feedback, data?.error || 'Erro ao adicionar conexão.', 'error');
    }
}

async function runAdminQuery(endpoint, mode) {
    const source = document.getElementById('admin-query-source')?.value;
    const target = document.getElementById('admin-query-target')?.value;
    const resultEl = document.getElementById('admin-conn-query-result');

    if (!source || !target) {
        showFeedback(resultEl, 'Selecione origem e destino para consultar.', 'error');
        return;
    }

    const res = await fetch(`${endpoint}?source=${encodeURIComponent(source)}&target=${encodeURIComponent(target)}`);
    const data = await res.json();

    if (mode === 'DFS') {
        renderConnectionsMap(null);
        const traversalTxt = data.traversal?.length
            ? ` | Ordem visitada: ${data.traversal.join(' → ')}`
            : '';
        showFeedback(
            resultEl,
            data.connected
                ? `DFS: Existe conexão entre ${source} e ${target}.${traversalTxt}`
                : `DFS: Não existe conexão entre ${source} e ${target}.${traversalTxt}`,
            data.connected ? 'success' : 'error'
        );
        await loadGraphInstrumentation();
        return;
    }

    if (res.ok && data.found) {
        renderConnectionsMap(data.path);
        const latencyTxt = data.total_latency !== undefined ? ` | Latência: ${data.total_latency} ms` : '';
        const traversalTxt = data.traversal?.length ? ` | Visitação BFS: ${data.traversal.join(' → ')}` : '';
        showFeedback(
            resultEl,
            `${data.algorithm}: ${data.path.join(' → ')} (${data.edges} aresta(s)${latencyTxt}${traversalTxt})`,
            'success'
        );
    } else {
        renderConnectionsMap(null);
        showFeedback(resultEl, data?.error || 'Nenhuma rota encontrada.', 'error');
    }
    await loadGraphInstrumentation();
}

export function refreshAdminConnectionsTab() {
    initConnectionsMap();
    setTimeout(() => {
        if (connMap) {
            connMap.invalidateSize();
            renderConnectionsMap();
        }
    }, 50);
}

export async function initAdminConnections() {
    initConnectionsMap();
    document.getElementById('admin-connection-form')?.addEventListener('submit', handleCreateConnection);
    document.getElementById('btn-admin-dijkstra')?.addEventListener('click', () => {
        runAdminQuery('/api/connections/lower-latency', 'Dijkstra');
    });
    document.getElementById('btn-admin-bfs')?.addEventListener('click', () => {
        runAdminQuery('/api/connections/fewer-edges', 'BFS');
    });
    document.getElementById('btn-admin-dfs')?.addEventListener('click', () => {
        runAdminQuery('/api/connections/have-connection', 'DFS');
    });
    await loadConnections();
}
