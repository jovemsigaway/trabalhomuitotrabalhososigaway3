// mapa.js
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
let userName = '';
let lastLat = null;
let lastLon = null;

// Aguardar DOM carregar
document.addEventListener('DOMContentLoaded', function() {
    // Primeiro, verificar permissões do usuário
    fetch('/user_info', { credentials: 'include' })
        .then(res => {
            if (res.status === 401) {
                window.location.href = '/login';
                throw new Error('Não autenticado');
            }
            return res.json();
        })
        .then(data => {
            if (data.role) {
                userRole = data.role;
                userName = data.name || data.username;
                
                // Atualizar display do usuário
                const userDisplay = document.getElementById('user-display');
                userDisplay.textContent = `${userName} (${getRoleEmoji(userRole)} ${userRole})`;
                userDisplay.style.background = getRoleColor(userRole);
                
                // Desabilitar formulário para spectators
                if (userRole === 'spectator') {
                    document.getElementById('formOcorrencia').classList.add('disabled-form');
                    document.getElementById('salvarBtn').disabled = true;
                    document.getElementById('salvarBtn').style.backgroundColor = '#6c757d';
                    document.getElementById('salvarBtn').textContent = '⛔ Apenas Visualização';
                    document.getElementById('permission-warning').style.display = 'block';
                    document.getElementById('btnGeolocate').disabled = true;
                }
            }
            
            // Inicializar mapa
            initMap();
            configurarEventos();
            carregarOcorrencias();
        })
        .catch(error => {
            console.error('Erro ao carregar usuário:', error);
            window.location.href = '/login';
        });
});

function initMap() {
    map = L.map('map', {
        tap: false,
        touchZoom: true,
        scrollWheelZoom: true,
        doubleClickZoom: true,
        boxZoom: true,
        keyboard: true,
        dragging: true,
        zoomControl: true,
        zoomControlPosition: 'bottomright'
    }).setView([-14.235, -51.925], 4);

    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        attribution: '&copy; OpenStreetMap contributors',
        maxZoom: 19,
        detectRetina: true
    }).addTo(map);

    // Ajustar mapa quando a janela for redimensionada
    window.addEventListener('resize', function() {
        map.invalidateSize();
    });
}

// Funções auxiliares
function getRoleEmoji(role) {
    switch(role) {
        case 'owner': return '👑';
        case 'admin': return '🛡️';
        case 'spectator': return '👀';
        default: return '👤';
    }
}

function getRoleColor(role) {
    switch(role) {
        case 'owner': return 'rgba(220, 53, 69, 0.3)';
        case 'admin': return 'rgba(255, 193, 7, 0.3)';
        case 'spectator': return 'rgba(23, 162, 184, 0.3)';
        default: return 'rgba(108, 117, 125, 0.3)';
    }
}

function getPriorityClass(prioridade) {
    switch(prioridade) {
        case 'Alta': return 'btn-danger';
        case 'Média': return 'btn-warning';
        case 'Baixa': return 'btn-success';
        default: return 'btn-secondary';
    }
}

function getPriorityEmoji(prioridade) {
    switch(prioridade) {
        case 'Alta': return '🔴';
        case 'Média': return '🟡';
        case 'Baixa': return '🟢';
        default: return '⚪';
    }
}

// Função para mostrar notificação
function mostrarNotificacao(mensagem, tipo = 'info') {
    const notificacoesAntigas = document.querySelectorAll('.notification');
    notificacoesAntigas.forEach(n => n.remove());
    
    const notification = document.createElement('div');
    notification.className = `notification ${tipo}`;
    notification.textContent = mensagem;
    
    document.body.appendChild(notification);
    
    setTimeout(() => {
        notification.style.animation = 'slideOut 0.3s ease';
        setTimeout(() => {
            if (notification.parentNode) {
                notification.parentNode.removeChild(notification);
            }
        }, 300);
    }, 5000);
}

// Carregar Ocorrências já salvas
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
                    <div style="max-width: 250px;">
                        <b>${occ.tipo}</b><br>
                        <small>📍 ${occ.endereco || 'Sem endereço'}</small><br>
                        <span class="btn ${getPriorityClass(occ.prioridade)}" style="padding: 2px 6px; font-size: 11px; margin: 3px 0;">
                            ${getPriorityEmoji(occ.prioridade)} ${occ.prioridade}
                        </span><br>
                        <small>📅 ${occ.data} ${occ.hora}</small><br>
                        <small>👤 Por: ${occ.criado_por || 'Sistema'}</small>
                    </div>
                `);
                });
            }
        })
        .catch(error => {
            console.error('Erro ao carregar ocorrências:', error);
        });
}

// Função para buscar endereço pelas coordenadas - CORRIGIDA
function buscarEndereco(lat, lon, limparCampos = true) {
    if (userRole === 'spectator') return;
    
    // Mostrar loading
    document.getElementById('geoloading').style.display = 'block';
    document.getElementById('address-fields').style.opacity = '0.5';
    document.getElementById('btnGeolocate').disabled = true;
    document.getElementById('btnGeolocate').textContent = '🔄 Buscando...';
    
    fetch('/geolocalizar', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({
            lat: lat,
            lon: lon
        })
    })
    .then(res => res.json())
    .then(data => {
        // Esconder loading
        document.getElementById('geoloading').style.display = 'none';
        document.getElementById('address-fields').style.opacity = '1';
        document.getElementById('btnGeolocate').disabled = false;
        document.getElementById('btnGeolocate').textContent = '🗺️ Buscar Endereço';
        
        if (data.ok && data.endereco) {
            const addr = data.endereco;
            
            // Preencher campos com base na flag limparCampos
            if (limparCampos) {
                // Limpar e preencher tudo
                document.getElementById('rua').value = addr.rua || '';
                document.getElementById('bairro').value = addr.bairro || '';
                document.getElementById('cidade').value = addr.cidade || '';
                document.getElementById('estado').value = addr.estado || '';
                document.getElementById('cep').value = addr.cep || '';
                document.getElementById('endereco').value = addr.endereco_formatado || addr.endereco_completo || '';
            } else {
                // Somente preencher campos que estão vazios ou contêm apenas espaços
                const preencherSeVazio = (elementId, value) => {
                    const element = document.getElementById(elementId);
                    if (element.value.trim() === '') {
                        element.value = value || '';
                    }
                };
                
                preencherSeVazio('rua', addr.rua);
                preencherSeVazio('bairro', addr.bairro);
                preencherSeVazio('cidade', addr.cidade);
                preencherSeVazio('estado', addr.estado);
                preencherSeVazio('cep', addr.cep);
                
                const enderecoElement = document.getElementById('endereco');
                if (enderecoElement.value.trim() === '') {
                    // Criar endereço formatado
                    const partes = [];
                    if (addr.rua) partes.push(addr.rua);
                    if (addr.bairro) partes.push(addr.bairro);
                    if (addr.cidade) partes.push(addr.cidade);
                    if (addr.estado) partes.push(addr.estado);
                    
                    const enderecoFormatado = partes.join(', ');
                    enderecoElement.value = enderecoFormatado || `Local: ${lat}, ${lon}`;
                }
            }
            
            // Atualizar popup do marcador
            if (tempMarker) {
                const enderecoParaPopup = addr.endereco_formatado || addr.endereco_completo || `Local: ${lat}, ${lon}`;
                tempMarker.setPopupContent(`📍 ${enderecoParaPopup}`);
            }
            
            mostrarNotificacao('Endereço encontrado!', 'success');
        } else {
            // Se não conseguir geolocalizar
            if (limparCampos || document.getElementById('endereco').value.trim() === '') {
                document.getElementById('endereco').value = `Local: ${lat}, ${lon}`;
            }
            if (tempMarker) {
                tempMarker.setPopupContent(`📍 Local: ${lat}, ${lon}`);
            }
            mostrarNotificacao('Usando coordenadas como endereço', 'warning');
        }
    })
    .catch(error => {
        console.error('Erro na geolocalização:', error);
        document.getElementById('geoloading').style.display = 'none';
        document.getElementById('address-fields').style.opacity = '1';
        document.getElementById('btnGeolocate').disabled = false;
        document.getElementById('btnGeolocate').textContent = '🗺️ Buscar Endereço';
        
        if (document.getElementById('endereco').value.trim() === '') {
            document.getElementById('endereco').value = `Local: ${lat}, ${lon}`;
        }
        if (tempMarker) {
            tempMarker.setPopupContent(`📍 Local: ${lat}, ${lon}`);
        }
        mostrarNotificacao('Erro ao buscar endereço', 'error');
    });
}

// Função para compor endereço a partir dos campos
function comporEndereco() {
    const rua = document.getElementById('rua').value.trim();
    const bairro = document.getElementById('bairro').value.trim();
    const cidade = document.getElementById('cidade').value.trim();
    const estado = document.getElementById('estado').value.trim();
    const cep = document.getElementById('cep').value.trim();
    
    const partes = [];
    if (rua) partes.push(rua);
    if (bairro) partes.push(bairro);
    if (cidade) partes.push(cidade);
    if (estado) partes.push(estado);
    if (cep) partes.push(`CEP: ${cep}`);
    
    const enderecoFormatado = partes.join(', ');
    document.getElementById('endereco').value = enderecoFormatado || 'Endereço não especificado';
    
    mostrarNotificacao('Endereço composto a partir dos campos', 'info');
}

// Configurar eventos
function configurarEventos() {
    // Clique no Mapa
    map.on('click', function(e) {
        // Verificar permissão
        if (userRole === 'spectator') {
            mostrarNotificacao('⚠️ Modo de visualização apenas. Não pode marcar locais.', 'warning');
            return;
        }

        const lat = e.latlng.lat.toFixed(6);
        const lon = e.latlng.lng.toFixed(6);
        
        // Guardar coordenadas
        lastLat = lat;
        lastLon = lon;

        // Atualiza visual e inputs
        document.getElementById('displayLat').textContent = lat;
        document.getElementById('displayLon').textContent = lon;
        document.getElementById('latitude').value = lat;
        document.getElementById('longitude').value = lon;
        
        // Habilitar botão de geolocalização
        document.getElementById('btnGeolocate').disabled = false;
        document.getElementById('btnGeolocate').textContent = '🗺️ Buscar Endereço';

        // VERIFICAR SE É UM NOVO CLIQUE OU SE JÁ HÁ DADOS
        // Se já houver um marcador, é um novo clique e devemos limpar os campos
        if (tempMarker) {
            // É um novo clique - limpar os campos
            document.getElementById('rua').value = '';
            document.getElementById('bairro').value = '';
            document.getElementById('cidade').value = '';
            document.getElementById('estado').value = '';
            document.getElementById('cep').value = '';
            document.getElementById('endereco').value = '';
        }

        // Marcador Vermelho
        if (tempMarker) {
            map.removeLayer(tempMarker);
        }
        tempMarker = L.marker(e.latlng, { icon: redIcon }).addTo(map);
        tempMarker.bindPopup('📍 Local selecionado<br><small>Clique para fechar</small>').openPopup();
        
        // Buscar endereço automaticamente (preenche apenas campos vazios)
        buscarEndereco(lat, lon, false);
        
        // Focar no campo de tipo após selecionar local
        setTimeout(() => {
            document.getElementById('tipo').focus();
        }, 500);
    });

    // Botão para buscar endereço manualmente
    document.getElementById('btnGeolocate').onclick = function() {
        if (lastLat && lastLon) {
            // Ao clicar manualmente, SEMPRE limpar e preencher tudo
            buscarEndereco(lastLat, lastLon, true);
        } else {
            mostrarNotificacao('Por favor, clique no mapa primeiro para selecionar um local.', 'warning');
        }
    };

    // Botão Salvar
    document.getElementById('salvarBtn').onclick = function() {
        // Verificar permissão
        if (userRole === 'spectator') {
            mostrarNotificacao('❌ Permissão negada. Apenas admin e owner podem criar ocorrências.', 'error');
            return;
        }

        const tipo = document.getElementById('tipo').value.trim();
        const prioridade = document.getElementById('prioridade').value;
        const endereco = document.getElementById('endereco').value.trim();
        const rua = document.getElementById('rua').value.trim();
        const bairro = document.getElementById('bairro').value.trim();
        const cidade = document.getElementById('cidade').value.trim();
        const estado = document.getElementById('estado').value.trim();
        const cep = document.getElementById('cep').value.trim();
        const lat = document.getElementById('latitude').value;
        const lon = document.getElementById('longitude').value;

        if (!tipo) {
            mostrarNotificacao('Por favor, preencha o tipo da ocorrência.', 'warning');
            document.getElementById('tipo').focus();
            return;
        }

        if (!lat || !lon || lat === '0.000000' || lon === '0.000000') {
            mostrarNotificacao('Por favor, clique no mapa para selecionar um local.', 'warning');
            return;
        }

        // Desabilitar botão durante a requisição
        const salvarBtn = document.getElementById('salvarBtn');
        const originalText = salvarBtn.innerHTML;
        const originalBg = salvarBtn.style.backgroundColor;
        
        salvarBtn.disabled = true;
        salvarBtn.innerHTML = '⏳ Salvando...';
        salvarBtn.style.backgroundColor = '#6c757d';

        fetch('/registrar_ocorrencia', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                credentials: 'include',
                body: JSON.stringify({
                    tipo: tipo,
                    prioridade: prioridade,
                    endereco: endereco || `Local: ${lat}, ${lon}`,
                    rua: rua,
                    bairro: bairro,
                    cidade: cidade,
                    estado: estado,
                    cep: cep,
                    lat: parseFloat(lat),
                    lon: parseFloat(lon)
                })
            })
            .then(res => {
                if (res.status === 403) {
                    return res.json().then(data => {
                        throw new Error(data.error || 'Permissão negada');
                    });
                }
                if (res.status === 401) {
                    throw new Error('Não autenticado');
                }
                return res.json();
            })
            .then(data => {
                if (data.ok) {
                    salvarBtn.innerHTML = '✅ Salvo!';
                    salvarBtn.style.backgroundColor = '#28a745';
                    
                    mostrarNotificacao(`✅ Ocorrência registrada com sucesso! ID: #${data.id}`, 'success');
                    
                    setTimeout(() => {
                        window.location.href = '/lista';
                    }, 1500);
                } else {
                    throw new Error(data.error || "Erro ao salvar");
                }
            })
            .catch((error) => {
                mostrarNotificacao("❌ Erro: " + error.message, 'error');
                
                // Reabilitar botão
                salvarBtn.disabled = false;
                salvarBtn.innerHTML = originalText;
                salvarBtn.style.backgroundColor = originalBg;
            });
    };
    
    // Permitir salvar com Enter no campo tipo
    document.getElementById('tipo').addEventListener('keypress', function(e) {
        if (e.key === 'Enter') {
            e.preventDefault();
            document.getElementById('salvarBtn').click();
        }
    });
}

// Adicionar função global para ser acessível pelo HTML
window.comporEndereco = comporEndereco;
