// Ícones simplificados usando emojis
const redIcon = L.divIcon({
    html: '📍',
    iconSize: [30, 30],
    className: 'red-marker'
});

const blueIcon = L.divIcon({
    html: '📌',
    iconSize: [30, 30],
    className: 'blue-marker'
});

// Inicializa o mapa
let map;
let tempMarker = null;
let userRole = 'spectator';

// Aguardar DOM carregar
document.addEventListener('DOMContentLoaded', function() {
    // Primeiro, obter o cargo do usuário
    fetch('/user_info', { credentials: 'include' })
        .then(res => res.json())
        .then(userData => {
            if (userData.role) {
                userRole = userData.role;
            }
            // Se o usuário for spectator, desabilitar o formulário
            if (userRole === 'spectator') {
                document.getElementById('formOcorrencia').style.opacity = '0.5';
                document.getElementById('formOcorrencia').querySelectorAll('input, select, button').forEach(el => {
                    el.disabled = true;
                });
                alert('Você não tem permissão para registrar ocorrências.');
            }
            // Inicializar o mapa
            initMap();
        })
        .catch(error => {
            console.error('Erro ao obter informações do usuário:', error);
            initMap();
        });
});

function initMap() {
    map = L.map('map').setView([-14.235, -51.925], 4);

    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        attribution: '&copy; OpenStreetMap contributors',
        maxZoom: 19
    }).addTo(map);

    carregarOcorrencias();
    configurarEventos();
}

// 1. Carregar Ocorrências já salvas
function carregarOcorrencias() {
    fetch('/ocorrencias', {
            credentials: 'include'
        })
        .then(res => {
            if (res.status === 401) {
                window.location.href = '/login';
                return;
            }
            return res.json();
        })
        .then(data => {
            if (data && !data.error) {
                data.forEach(occ => {
                    const m = L.marker([occ.lat, occ.lon], { icon: blueIcon }).addTo(map);
                    m.bindPopup(`
                    <b>${occ.tipo}</b><br>
                    <small>${occ.endereco}</small><br>
                    <small>Prioridade: ${occ.prioridade}</small><br>
                    <small>${occ.data} ${occ.hora}</small>
                `);
                });
            }
        })
        .catch(error => {
            console.error('Erro ao carregar ocorrências:', error);
        });
}

// 2. Configurar eventos
function configurarEventos() {
    // Clique no Mapa (Gera endereço automático)
    map.on('click', function(e) {
        if (userRole === 'spectator') {
            alert('Você não tem permissão para adicionar ocorrências.');
            return;
        }
        const lat = e.latlng.lat.toFixed(6);
        const lon = e.latlng.lng.toFixed(6);

        // Atualiza visual e inputs
        document.getElementById('displayLat').textContent = lat;
        document.getElementById('displayLon').textContent = lon;
        document.getElementById('latitude').value = lat;
        document.getElementById('longitude').value = lon;

        const enderecoInput = document.getElementById('endereco');

        // Simplifica o endereço - não faz geolocalização detalhada
        enderecoInput.value = `Local: ${lat}, ${lon}`;

        // Alternativa: usa apenas coordenadas básicas
        // Se quiser um nome mais amigável:
        const opcoes = [
            "Trecho da estrada",
            "Localização na via",
            "Ponto da rodovia",
            "Área da estrada",
            "Segmento viário"
        ];
        const nomeAleatorio = opcoes[Math.floor(Math.random() * opcoes.length)];
        enderecoInput.value = `${nomeAleatorio} (${lat}, ${lon})`;

        // Marcador Vermelho
        if (tempMarker) {
            map.removeLayer(tempMarker);
        }
        tempMarker = L.marker(e.latlng, { icon: redIcon }).addTo(map);
        tempMarker.bindPopup('📍 Local selecionado').openPopup();
    });

    // Botão Salvar
    document.getElementById('salvarBtn').onclick = function() {
        if (userRole === 'spectator') {
            alert('Você não tem permissão para registrar ocorrências.');
            return;
        }

        const tipo = document.getElementById('tipo').value;
        const prioridade = document.getElementById('prioridade').value;
        const endereco = document.getElementById('endereco').value;
        const lat = document.getElementById('latitude').value;
        const lon = document.getElementById('longitude').value;

        if (!tipo || !lat || !lon) {
            alert('Por favor, clique no mapa para selecionar um local e preencha o tipo.');
            return;
        }

        fetch('/registrar_ocorrencia', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                credentials: 'include',
                body: JSON.stringify({
                    tipo: tipo,
                    prioridade: prioridade,
                    endereco: endereco || `Local: ${lat}, ${lon}`,
                    lat: parseFloat(lat),
                    lon: parseFloat(lon)
                })
            })
            .then(res => res.json())
            .then(data => {
                if (data.ok) {
                    alert("✅ Ocorrência registrada com sucesso! ID: #" + data.id);
                    setTimeout(() => {
                        window.location.href = '/lista';
                    }, 1000);
                } else {
                    alert("❌ Erro ao salvar: " + (data.error || "Tente novamente"));
                }
            })
            .catch(() => {
                alert("❌ Erro de conexão");
            });
    };
}