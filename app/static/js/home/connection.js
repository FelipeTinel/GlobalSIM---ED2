/**
 * Visualização e consulta de Grafos (Conexões e Latência) no mapa da Home
 */

import { state } from './state.js';
import { renderPlaceholder } from './details.js';

let graphLayer = null;
let connectionsCache = [];
let activeHighlightPath = null;
let clickTargetsSourceNext = true;

function findCoords(code) {
    if (!code || !state.countries) return null;
    const upper = code.trim().toUpperCase();
    const entry = Object.entries(state.countries).find(
        ([k]) => k.toUpperCase() === upper
    );
    return entry && entry[1]?.coordinates ? entry[1].coordinates : null;
}

function isEdgeInPath(conn, path) {
    if (!path || path.length < 2) return false;
    const s = conn.source.toUpperCase();
    const t = conn.target.toUpperCase();
    for (let i = 0; i < path.length - 1; i++) {
        const a = path[i].toUpperCase();
        const b = path[i + 1].toUpperCase();
        if ((s === a && t === b) || (s === b && t === a)) {
            return true;
        }
    }
    return false;
}

export async function fetchConnections() {
    const res = await fetch('/api/connections');
    if (!res.ok) return [];
    const data = await res.json();
    connectionsCache = Array.isArray(data) ? data : [];
    return connectionsCache;
}

export function clearGraphOverlay() {
    if (graphLayer && state.map) {
        graphLayer.clearLayers();
    }
}

export function renderGraphOverlay(highlightPath = null) {
    if (!state.map) return;
    if (!graphLayer) {
        graphLayer = L.layerGroup().addTo(state.map);
    }
    graphLayer.clearLayers();
    activeHighlightPath = highlightPath;

    const summaryEl = document.getElementById('home-graph-summary');
    if (summaryEl) {
        summaryEl.textContent = connectionsCache.length
            ? `${connectionsCache.length} conexão(ões) ativa(s) no grafo global.`
            : 'Nenhuma conexão cadastrada ainda. Adicione conexões no Painel Admin.';
    }

    connectionsCache.forEach((conn) => {
        const srcCoords = findCoords(conn.source);
        const dstCoords = findCoords(conn.target);
        if (!srcCoords || !dstCoords) return;

        const highlighted = isEdgeInPath(conn, highlightPath);
        const line = L.polyline([srcCoords, dstCoords], {
            color: highlighted ? '#10b981' : (highlightPath ? '#94a3b8' : '#2563eb'),
            weight: highlighted ? 5 : 2.5,
            opacity: highlighted ? 0.95 : (highlightPath ? 0.35 : 0.75),
            dashArray: highlighted ? null : '6, 6',
        }).addTo(graphLayer);

        line.bindTooltip(
            `${conn.source} ↔ ${conn.target} • ${conn.latency} ms`,
            { sticky: true }
        );
    });
}

function renderGraphResult(title, badgeText, badgeClass, fields) {
    const detailsPanel = document.getElementById('details-panel');
    if (!detailsPanel) return;

    const gridItems = fields
        .map(
            ([label, value]) => `
            <div>
                <span class="label">${label}</span>
                <span class="value">${value}</span>
            </div>`
        )
        .join('');

    detailsPanel.innerHTML = `
        <div class="details-header-row">
            <h2>${title}</h2>
            <span class="coverage-badge ${badgeClass}">${badgeText}</span>
        </div>
        <div class="details-grid">${gridItems}</div>
    `;
    detailsPanel.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
}

async function runGraphQuery(endpoint, mode) {
    const src = document.getElementById('graph-source')?.value?.trim().toUpperCase();
    const dst = document.getElementById('graph-target')?.value?.trim().toUpperCase();
    if (!src || !dst) {
        renderPlaceholder('Selecione o país de origem e o país de destino para consultar o grafo.');
        return;
    }

    renderPlaceholder(`Executando consulta no grafo (${mode})...`);
    const res = await fetch(`${endpoint}?source=${encodeURIComponent(src)}&target=${encodeURIComponent(dst)}`);
    const data = await res.json();

    if (mode === 'DFS') {
        renderGraphOverlay(null);
        const traversalStr = data.traversal?.length ? data.traversal.join(' → ') : '—';
        if (res.ok && data.connected) {
            renderGraphResult(
                `Conexão ${src} ↔ ${dst}`,
                'CONECTADOS (DFS)',
                'available',
                [
                    ['Algoritmo', 'Busca em Profundidade (DFS)'],
                    ['Origem', src],
                    ['Destino', dst],
                    ['Status', 'Existe caminho entre os países'],
                    ['Ordem de Visitação (DFS)', traversalStr],
                ]
            );
        } else {
            renderGraphResult(
                `Conexão ${src} ↔ ${dst}`,
                'SEM CONEXÃO (DFS)',
                'unavailable',
                [
                    ['Algoritmo', 'Busca em Profundidade (DFS)'],
                    ['Origem', src],
                    ['Destino', dst],
                    ['Status', 'Nenhum caminho disponível no grafo'],
                    ['Ordem de Visitação (DFS)', traversalStr],
                ]
            );
        }
        return;
    }

    if (res.ok && data.found) {
        renderGraphOverlay(data.path);
        const fields = [
            ['Algoritmo', data.algorithm],
            ['Rota', data.path.join(' → ')],
            ['Arestas (Saltos)', String(data.edges)],
        ];
        if (data.total_latency !== undefined) {
            fields.push(['Latência Total', `${data.total_latency} ms`]);
        }
        if (data.traversal?.length) {
            fields.push(['Ordem de Visitação (BFS)', data.traversal.join(' → ')]);
        }
        renderGraphResult(
            `Rota ${src} → ${dst}`,
            `ROTA ENCONTRADA (${data.algorithm})`,
            'available',
            fields
        );
    } else {
        renderGraphOverlay(null);
        renderGraphResult(
            `Rota ${src} → ${dst}`,
            `SEM ROTA (${mode})`,
            'unavailable',
            [
                ['Algoritmo', mode],
                ['Origem', src],
                ['Destino', dst],
                ['Detalhe', data?.error || 'Nenhuma rota encontrada.'],
            ]
        );
    }
}

export function handleMapSelectionForGraph(countryId) {
    const tabConnections = document.getElementById('tab-home-connections');
    if (!tabConnections?.classList.contains('active')) return false;

    const code = countryId.toUpperCase();
    const srcSelect = document.getElementById('graph-source');
    const dstSelect = document.getElementById('graph-target');
    if (!srcSelect || !dstSelect) return false;

    if (clickTargetsSourceNext || !srcSelect.value) {
        srcSelect.value = code;
        clickTargetsSourceNext = false;
    } else {
        dstSelect.value = code;
        clickTargetsSourceNext = true;
    }
    return true;
}

export async function focusRouteOnMap(path) {
    if (!path || !path.length) {
        clearGraphOverlay();
        return;
    }

    await fetchConnections();
    renderGraphOverlay(path);

    if (!state.map) return;
    const coordsList = path.map((code) => findCoords(code)).filter(Boolean);
    if (coordsList.length >= 2) {
        state.map.fitBounds(coordsList, { padding: [45, 45], maxZoom: 5 });
    } else if (coordsList.length === 1) {
        state.map.setView(coordsList[0], 4);
    }
}

export async function activateHomeGraphTab() {
    await fetchConnections();
    renderGraphOverlay(activeHighlightPath);
}

export function initHomeConnections() {
    document.getElementById('btn-graph-dijkstra')?.addEventListener('click', () => {
        runGraphQuery('/api/connections/lower-latency', 'Dijkstra');
    });
    document.getElementById('btn-graph-bfs')?.addEventListener('click', () => {
        runGraphQuery('/api/connections/fewer-edges', 'BFS');
    });
    document.getElementById('btn-graph-dfs')?.addEventListener('click', () => {
        runGraphQuery('/api/connections/have-connection', 'DFS');
    });
}
