from flask import Flask, request, session, redirect, jsonify, send_from_directory
from flask_socketio import SocketIO, emit, join_room, leave_room
from datetime import datetime, timedelta
import os
import json
import urllib.request
import urllib.error
import sqlite3
from contextlib import contextmanager
import csv
from io import StringIO
import hashlib

app = Flask(__name__, static_folder='static', template_folder='pages')
app.secret_key = 'supersecretkey'
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['SESSION_PERMANENT'] = True
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(hours=2)

# Configuração do SocketIO para WebSockets
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='threading')

# Configuração do banco de dados
DATABASE = 'telemetria.db'

# --- Sistema de usuários inicial ---
USERS = {
    'gustavo': {
        'password': 'gotoso',
        'role': 'owner',
        'name': 'Gustavo'
    },
    'admin': {
        'password': 'robux',
        'role': 'admin',
        'name': 'Administrador'
    },
    'viewer': {
        'password': 'person@',
        'role': 'spectator',
        'name': 'Visualizador'
    },
    'vanio': {
        'password': 'c@m!nh0s',
        'role': 'owner',
        'name': 'Vanio'
    }
}

# --- Banco de Dados ---
@contextmanager
def get_db():
    """Context manager para conexões com o banco de dados."""
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()

def init_db():
    """Inicializa o banco de dados com as tabelas necessárias."""
    with get_db() as conn:
        cursor = conn.cursor()
        
        # Tabela de usuários
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL,
                name TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Tabela de ocorrências - ADICIONADO CAMPO STATUS
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS occurrences (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                data DATE NOT NULL,
                hora TIME NOT NULL,
                tipo TEXT NOT NULL,
                prioridade TEXT NOT NULL,
                status TEXT DEFAULT 'aberto',
                endereco TEXT,
                rua TEXT,
                bairro TEXT,
                cidade TEXT NOT NULL,
                estado TEXT NOT NULL,
                cep TEXT,
                lat REAL NOT NULL,
                lon REAL NOT NULL,
                criado_por TEXT NOT NULL,
                criado_role TEXT NOT NULL,
                atualizado_por TEXT,
                atualizado_em TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Adicionar coluna status se não existir
        cursor.execute("PRAGMA table_info(occurrences)")
        columns = [column[1] for column in cursor.fetchall()]
        if 'status' not in columns:
            cursor.execute('ALTER TABLE occurrences ADD COLUMN status TEXT DEFAULT "aberto"')
        if 'atualizado_por' not in columns:
            cursor.execute('ALTER TABLE occurrences ADD COLUMN atualizado_por TEXT')
        if 'atualizado_em' not in columns:
            cursor.execute('ALTER TABLE occurrences ADD COLUMN atualizado_em TIMESTAMP')
        
        # Tabela de logs
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                data DATE NOT NULL,
                hora TIME NOT NULL,
                usuario TEXT NOT NULL,
                role TEXT NOT NULL,
                acao TEXT NOT NULL,
                raw TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Tabela de mensagens do chat
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS chat_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                usuario TEXT NOT NULL,
                nome TEXT NOT NULL,
                role TEXT NOT NULL,
                mensagem TEXT NOT NULL,
                data DATE NOT NULL,
                hora TIME NOT NULL,
                lido_por TEXT DEFAULT '[]',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        conn.commit()
        
        # Inserir usuários padrão se a tabela estiver vazia
        cursor.execute('SELECT COUNT(*) as count FROM users')
        if cursor.fetchone()['count'] == 0:
            for username, user_data in USERS.items():
                password_hash = hashlib.sha256(user_data['password'].encode()).hexdigest()
                cursor.execute('''
                    INSERT INTO users (username, password_hash, role, name)
                    VALUES (?, ?, ?, ?)
                ''', (username, password_hash, user_data['role'], user_data['name']))
            
            # Migrar ocorrências do arquivo JSON se existir
            if os.path.exists('ocorrencias.json'):
                try:
                    with open('ocorrencias.json', 'r', encoding='utf-8') as f:
                        ocorrencias = json.load(f)
                        for occ in ocorrencias:
                            cursor.execute('''
                                INSERT INTO occurrences 
                                (id, data, hora, tipo, prioridade, status, endereco, rua, bairro, cidade, estado, cep, lat, lon, criado_por, criado_role)
                                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            ''', (
                                occ.get('id'), occ.get('data'), occ.get('hora'), 
                                occ.get('tipo', 'Outros'), occ.get('prioridade', 'Baixa'),
                                occ.get('status', 'aberto'),
                                occ.get('endereco', ''), occ.get('rua', ''), occ.get('bairro', ''),
                                occ.get('cidade', ''), occ.get('estado', ''), occ.get('cep', ''),
                                occ.get('lat', 0), occ.get('lon', 0),
                                occ.get('criado_por', ''), occ.get('criado_role', '')
                            ))
                except:
                    pass
            
            # Migrar logs do arquivo JSON se existir
            if os.path.exists('logs.json'):
                try:
                    with open('logs.json', 'r', encoding='utf-8') as f:
                        for line in f:
                            line = line.strip()
                            if line:
                                try:
                                    log = json.loads(line)
                                    cursor.execute('''
                                        INSERT INTO logs (data, hora, usuario, role, acao, raw)
                                        VALUES (?, ?, ?, ?, ?, ?)
                                    ''', (
                                        log.get('data'), log.get('hora'), log.get('usuario'),
                                        log.get('role'), log.get('acao'), log.get('raw', '{}')
                                    ))
                                except:
                                    continue
                except:
                    pass
            
            # Migrar chat do arquivo JSON se existir
            if os.path.exists('chat.json'):
                try:
                    with open('chat.json', 'r', encoding='utf-8') as f:
                        chat_messages = json.load(f)
                        for msg in chat_messages:
                            cursor.execute('''
                                INSERT INTO chat_messages (usuario, nome, role, mensagem, data, hora, lido_por)
                                VALUES (?, ?, ?, ?, ?, ?, ?)
                            ''', (
                                msg.get('usuario'), msg.get('nome'), msg.get('role'),
                                msg.get('mensagem'), msg.get('data'), msg.get('hora'),
                                json.dumps(msg.get('lido_por', []))
                            ))
                except:
                    pass
        
        conn.commit()

# --- Funções auxiliares do banco de dados ---
def verify_password(username, password):
    """Verifica se a senha está correta."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT password_hash FROM users WHERE username = ?', (username,))
        result = cursor.fetchone()
        if result:
            password_hash = hashlib.sha256(password.encode()).hexdigest()
            return password_hash == result['password_hash']
    return False

def get_user_info(username):
    """Obtém informações do usuário."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT username, role, name FROM users WHERE username = ?', (username,))
        return cursor.fetchone()

def add_user(username, password, role, name):
    """Adiciona um novo usuário."""
    with get_db() as conn:
        cursor = conn.cursor()
        password_hash = hashlib.sha256(password.encode()).hexdigest()
        cursor.execute('''
            INSERT INTO users (username, password_hash, role, name)
            VALUES (?, ?, ?, ?)
        ''', (username, password_hash, role, name))
        conn.commit()

# --- Geolocalização reversa ---
def reverse_geocode(lat, lon):
    try:
        url = f"https://nominatim.openstreetmap.org/reverse?lat={lat}&lon={lon}&format=json&addressdetails=1"
        req = urllib.request.Request(
            url,
            headers={'User-Agent': 'TelemetriaSystem/1.0'}
        )
        
        with urllib.request.urlopen(req, timeout=10) as response:
            data = json.loads(response.read().decode())
            address = data.get('address', {})
            
            endereco_info = {
                'rua': address.get('road', ''),
                'bairro': address.get('suburb') or address.get('neighbourhood', ''),
                'cidade': address.get('city') or address.get('town') or address.get('village', ''),
                'estado': address.get('state', ''),
                'cep': address.get('postcode', ''),
                'pais': address.get('country', ''),
                'endereco_completo': data.get('display_name', '')
            }
            
            partes = []
            if endereco_info['rua']:
                partes.append(endereco_info['rua'])
            if endereco_info['bairro']:
                partes.append(endereco_info['bairro'])
            if endereco_info['cidade']:
                partes.append(endereco_info['cidade'])
            if endereco_info['estado']:
                partes.append(endereco_info['estado'])
            if endereco_info['cep']:
                partes.append(f"CEP: {endereco_info['cep']}")
            
            endereco_info['endereco_formatado'] = ', '.join(partes)
            
            return endereco_info
    except Exception as e:
        print(f"Erro na geolocalização: {e}")
    
    return None

# --- Logs ---
def add_log(user, action, raw_data=None):
    now = datetime.now()
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT role FROM users WHERE username = ?', (user,))
        result = cursor.fetchone()
        user_role = result['role'] if result else 'unknown'
        
        cursor.execute('''
            INSERT INTO logs (data, hora, usuario, role, acao, raw)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (
            now.strftime("%Y-%m-%d"),
            now.strftime("%H:%M:%S"),
            user,
            user_role,
            action,
            json.dumps(raw_data, indent=2, ensure_ascii=False) if raw_data else "{}"
        ))
        conn.commit()

# --- Verificação de permissões ---
def check_permission(required_role='spectator'):
    user = session.get('user')
    if not user:
        return False
    
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT role FROM users WHERE username = ?', (user,))
        result = cursor.fetchone()
        if not result:
            return False
    
    user_role = result['role']
    
    role_hierarchy = {
        'spectator': 1,
        'admin': 2,
        'owner': 3
    }
    
    user_level = role_hierarchy.get(user_role, 0)
    required_level = role_hierarchy.get(required_role, 0)
    
    return user_level >= required_level

# --- Segurança e autenticação ---
@app.before_request
def check_auth():
    allowed_routes = ['static', 'login_page', 'login_action', 'root', 'exportar_ocorrencias_csv', 'exportar_logs_csv']
    if request.endpoint in allowed_routes:
        return None
    if not session.get('user'):
        return redirect('/login')
    return None

@app.after_request
def set_secure_headers(response):
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    csp = "default-src 'self' https://unpkg.com https://*.openstreetmap.org; "
    csp += "style-src 'self' 'unsafe-inline' https://unpkg.com; "
    csp += "script-src 'self' 'unsafe-inline' https://unpkg.com; "
    csp += ("img-src 'self' data: https://unpkg.com https://*.openstreetmap.org "
            "https://*.tile.openstreetmap.org https://raw.githubusercontent.com; ")
    csp += "font-src 'self' data:;"
    response.headers['Content-Security-Policy'] = csp
    return response

# --- Login ---
@app.route('/login', methods=['GET'])
def login_page():
    if session.get('user'):
        return redirect('/index')
    return send_from_directory('pages', 'login.html')

@app.route('/login', methods=['POST'])
def login_action():
    data = request.get_json() or {}
    username = data.get('username')
    password = data.get('password')
    
    if verify_password(username, password):
        user_info = get_user_info(username)
        if user_info:
            session['user'] = username
            session['role'] = user_info['role']
            session['name'] = user_info['name']
            add_log(username, 'Login Realizado', {'ip': request.remote_addr, 'role': user_info['role']})
            return jsonify({'ok': True, 'role': user_info['role']})
    
    return jsonify({'ok': False, 'error': 'Credenciais inválidas'}), 401

@app.route('/logout')
def logout():
    user = session.get('user')
    if user:
        add_log(user, 'Logout Realizado')
    session.clear()
    return redirect('/login')

@app.route('/user_info')
def user_info():
    if not session.get('user'):
        return jsonify({'error': 'Não autorizado'}), 401
    
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT username, role, name FROM users WHERE username = ?', (session['user'],))
        user = cursor.fetchone()
        
    if user:
        return jsonify({
            'username': user['username'],
            'role': user['role'],
            'name': user['name']
        })
    return jsonify({'error': 'Usuário não encontrado'}), 404

# --- Rotas principais ---
@app.route('/')
def root():
    if not session.get('user'):
        return redirect('/login')
    return redirect('/index')

@app.route('/index')
def index():
    return send_from_directory('pages', 'index.html')

@app.route('/mapa')
def mapa():
    return send_from_directory('pages', 'mapa.html')

@app.route('/lista')
def lista():
    return send_from_directory('pages', 'lista.html')

@app.route('/logs')
def logs_page():
    return send_from_directory('pages', 'logs.html')

@app.route('/chat')
def chat_page():
    if not session.get('user'):
        return redirect('/login')
    
    # TODOS os usuários autenticados podem acessar a página do chat
    return send_from_directory('pages', 'chat.html')

@app.route('/<path:filename>')
def serve_static(filename):
    return send_from_directory('static', filename)

# --- API ---
@app.route('/ocorrencias', methods=['GET'])
def get_ocorrencias():
    if not session.get('user'):
        return jsonify({'error': 'Não autorizado'}), 401
    
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            SELECT * FROM occurrences 
            ORDER BY 
                CASE status
                    WHEN 'aberto' THEN 1
                    WHEN 'em_andamento' THEN 2
                    WHEN 'concluido' THEN 3
                    WHEN 'cancelado' THEN 4
                    ELSE 5
                END,
                created_at DESC
        ''')
        ocorrencias = [dict(row) for row in cursor.fetchall()]
    
    return jsonify(ocorrencias)

@app.route('/ocorrencias/<int:ocorrencia_id>', methods=['GET'])
def get_ocorrencia(ocorrencia_id):
    if not session.get('user'):
        return jsonify({'error': 'Não autorizado'}), 401
    
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM occurrences WHERE id = ?', (ocorrencia_id,))
        ocorrencia = cursor.fetchone()
        
        if not ocorrencia:
            return jsonify({'error': 'Ocorrência não encontrada'}), 404
        
    return jsonify(dict(ocorrencia))

@app.route('/geolocalizar', methods=['POST'])
def geolocalizar():
    if not session.get('user'):
        return jsonify({'error': 'Não autorizado'}), 401
    
    data = request.get_json() or {}
    lat = data.get('lat')
    lon = data.get('lon')
    
    try:
        lat_float = float(lat)
        lon_float = float(lon)
    except (ValueError, TypeError):
        return jsonify({'error': 'Coordenadas inválidas'}), 400
    
    endereco_info = reverse_geocode(lat_float, lon_float)
    
    if endereco_info:
        return jsonify({'ok': True, 'endereco': endereco_info})
    else:
        return jsonify({'ok': False, 'error': 'Não foi possível geolocalizar'})

@app.route('/registrar_ocorrencia', methods=['POST'])
def registrar_ocorrencia():
    if not session.get('user'):
        return jsonify({'error': 'Não autorizado'}), 401
    
    if not check_permission('admin'):
        return jsonify({'ok': False, 'error': 'Permissão negada. Apenas admin/owner podem criar ocorrências.'}), 403

    data = request.get_json() or {}
    
    try:
        lat = float(data.get('lat', 0))
        lon = float(data.get('lon', 0))
    except (ValueError, TypeError):
        return jsonify({'ok': False, 'error': 'Coordenadas inválidas'}), 400

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO occurrences 
            (data, hora, tipo, prioridade, status, endereco, rua, bairro, cidade, estado, cep, lat, lon, criado_por, criado_role)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            datetime.now().strftime("%Y-%m-%d"),
            datetime.now().strftime("%H:%M:%S"),
            data.get('tipo', 'Outros'),
            data.get('prioridade', 'Baixa'),
            'aberto',  # Status padrão
            data.get('endereco', ''),
            data.get('rua', ''),
            data.get('bairro', ''),
            data.get('cidade', ''),
            data.get('estado', ''),
            data.get('cep', ''),
            lat,
            lon,
            session.get('user'),
            session.get('role')
        ))
        
        ocorrencia_id = cursor.lastrowid
        conn.commit()
        
        # Notificar via WebSocket
        socketio.emit('nova_ocorrencia', {
            'id': ocorrencia_id,
            'tipo': data.get('tipo', 'Outros'),
            'prioridade': data.get('prioridade', 'Baixa'),
            'status': 'aberto',
            'criado_por': session.get('user')
        })
        
        add_log(session['user'], f'Nova Ocorrência #{ocorrencia_id}', {
            'tipo': data.get('tipo', 'Outros'),
            'prioridade': data.get('prioridade', 'Baixa'),
            'status': 'aberto',
            'localizacao': data.get('endereco', '')
        })
        
        return jsonify({'ok': True, 'id': ocorrencia_id})

@app.route('/editar_ocorrencia', methods=['POST'])
def editar_ocorrencia():
    if not session.get('user'):
        return jsonify({'error': 'Não autorizado'}), 401
    
    if not check_permission('admin'):
        return jsonify({'ok': False, 'error': 'Permissão negada. Apenas admin/owner podem editar ocorrências.'}), 403

    data = request.get_json() or {}
    ocorrencia_id = data.get('id')
    
    if not ocorrencia_id:
        return jsonify({'ok': False, 'error': 'ID não fornecido'}), 400

    # Verificar se a ocorrência existe
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM occurrences WHERE id = ?', (ocorrencia_id,))
        ocorrencia = cursor.fetchone()
        
        if not ocorrencia:
            return jsonify({'ok': False, 'error': 'Ocorrência não encontrada'}), 404
        
        # Atualizar a ocorrência
        cursor.execute('''
            UPDATE occurrences SET
                tipo = ?,
                prioridade = ?,
                status = ?,
                endereco = ?,
                rua = ?,
                bairro = ?,
                cidade = ?,
                estado = ?,
                cep = ?,
                atualizado_por = ?,
                atualizado_em = ?
            WHERE id = ?
        ''', (
            data.get('tipo', ocorrencia['tipo']),
            data.get('prioridade', ocorrencia['prioridade']),
            data.get('status', ocorrencia['status']),
            data.get('endereco', ocorrencia['endereco']),
            data.get('rua', ocorrencia['rua']),
            data.get('bairro', ocorrencia['bairro']),
            data.get('cidade', ocorrencia['cidade']),
            data.get('estado', ocorrencia['estado']),
            data.get('cep', ocorrencia['cep']),
            session.get('user'),
            datetime.now(),
            ocorrencia_id
        ))
        
        conn.commit()
        
        # Buscar ocorrência atualizada
        cursor.execute('SELECT * FROM occurrences WHERE id = ?', (ocorrencia_id,))
        ocorrencia_atualizada = dict(cursor.fetchone())
        
        # Notificar via WebSocket
        socketio.emit('ocorrencia_atualizada', ocorrencia_atualizada)
        
        add_log(session['user'], f'Editou Ocorrência #{ocorrencia_id}', {
            'ocorrencia_id': ocorrencia_id,
            'alteracoes': data,
            'anterior': dict(ocorrencia)
        })
        
        return jsonify({'ok': True, 'ocorrencia': ocorrencia_atualizada})

@app.route('/atualizar_status', methods=['POST'])
def atualizar_status():
    """Atualiza apenas o status de uma ocorrência"""
    if not session.get('user'):
        return jsonify({'error': 'Não autorizado'}), 401
    
    if not check_permission('admin'):
        return jsonify({'ok': False, 'error': 'Permissão negada. Apenas admin/owner podem atualizar status.'}), 403

    data = request.get_json() or {}
    ocorrencia_id = data.get('id')
    novo_status = data.get('status')
    
    if not ocorrencia_id or not novo_status:
        return jsonify({'ok': False, 'error': 'ID e status são obrigatórios'}), 400
    
    # Validar status
    status_validos = ['aberto', 'em_andamento', 'concluido', 'cancelado']
    if novo_status not in status_validos:
        return jsonify({'ok': False, 'error': f'Status inválido. Use: {", ".join(status_validos)}'}), 400

    with get_db() as conn:
        cursor = conn.cursor()
        
        # Verificar se a ocorrência existe
        cursor.execute('SELECT * FROM occurrences WHERE id = ?', (ocorrencia_id,))
        ocorrencia = cursor.fetchone()
        
        if not ocorrencia:
            return jsonify({'ok': False, 'error': 'Ocorrência não encontrada'}), 404
        
        # Atualizar status
        cursor.execute('''
            UPDATE occurrences SET
                status = ?,
                atualizado_por = ?,
                atualizado_em = ?
            WHERE id = ?
        ''', (
            novo_status,
            session.get('user'),
            datetime.now(),
            ocorrencia_id
        ))
        
        conn.commit()
        
        # Buscar ocorrência atualizada
        cursor.execute('SELECT * FROM occurrences WHERE id = ?', (ocorrencia_id,))
        ocorrencia_atualizada = dict(cursor.fetchone())
        
        # Notificar via WebSocket
        socketio.emit('status_atualizado', {
            'id': ocorrencia_id,
            'status': novo_status,
            'atualizado_por': session.get('user'),
            'atualizado_em': datetime.now().isoformat()
        })
        
        add_log(session['user'], f'Atualizou Status Ocorrência #{ocorrencia_id}', {
            'ocorrencia_id': ocorrencia_id,
            'status_anterior': ocorrencia['status'],
            'status_novo': novo_status
        })
        
        return jsonify({'ok': True, 'ocorrencia': ocorrencia_atualizada})

@app.route('/excluir_ocorrencia', methods=['POST'])
def excluir_ocorrencia():
    if not session.get('user'):
        return jsonify({'error': 'Não autorizado'}), 401
    
    if not check_permission('owner'):
        return jsonify({'ok': False, 'error': 'Permissão negada. Apenas owner pode excluir ocorrências.'}), 403

    data = request.get_json() or {}
    occ_id = data.get('id')

    if not occ_id:
        return jsonify({'ok': False, 'error': 'ID não fornecido'}), 400

    with get_db() as conn:
        cursor = conn.cursor()
        
        # Obter dados da ocorrência antes de excluir (para log)
        cursor.execute('SELECT * FROM occurrences WHERE id = ?', (occ_id,))
        item_deleted = cursor.fetchone()
        
        if not item_deleted:
            return jsonify({'ok': False, 'error': 'Ocorrência não encontrada'}), 404

        cursor.execute('DELETE FROM occurrences WHERE id = ?', (occ_id,))
        conn.commit()
        
        # Notificar via WebSocket
        socketio.emit('ocorrencia_excluida', {'id': occ_id})
        
        add_log(session['user'], f'Excluiu Ocorrência #{occ_id}', {
            'ocorrencia_id': occ_id,
            'tipo': item_deleted['tipo'],
            'status': item_deleted['status'],
            'localizacao': item_deleted['endereco'],
            'data_criacao': item_deleted['data'],
            'criado_por': item_deleted['criado_por']
        })
        
        return jsonify({'ok': True})

# --- Exportação de Dados ---
def exportar_ocorrencias_csv():
    if not session.get('user'):
        return jsonify({'error': 'Não autorizado'}), 401
    
    if not check_permission('admin'):
        return jsonify({'error': 'Permissão negada'}), 403
    
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            SELECT * FROM occurrences 
            ORDER BY created_at DESC
        ''')
        ocorrencias = [dict(row) for row in cursor.fetchall()]
    
    # Criar CSV em memória
    output = StringIO()
    writer = csv.writer(output)
    
    # Cabeçalho (incluindo status)
    writer.writerow([
        'ID', 'Data', 'Hora', 'Tipo', 'Prioridade', 'Status', 'Endereço', 
        'Rua', 'Bairro', 'Cidade', 'Estado', 'CEP', 
        'Latitude', 'Longitude', 'Criado por', 'Cargo', 'Atualizado por', 'Atualizado em', 'Data Registro'
    ])
    
    # Dados
    for occ in ocorrencias:
        writer.writerow([
            occ['id'], occ['data'], occ['hora'], occ['tipo'], occ['prioridade'], occ['status'],
            occ['endereco'] or '', occ['rua'] or '', occ['bairro'] or '',
            occ['cidade'], occ['estado'], occ['cep'] or '',
            occ['lat'], occ['lon'], occ['criado_por'], occ['criado_role'],
            occ.get('atualizado_por', ''), occ.get('atualizado_em', ''),
            occ['created_at']
        ])
    
    output.seek(0)
    
    # Criar resposta com o CSV
    filename = f'ocorrencias_{datetime.now().strftime("%Y%m%d_%H%M%S")}.csv'
    
    return send_from_directory(
        directory='',
        path=output.getvalue(),
        as_attachment=True,
        download_name=filename,
        mimetype='text/csv'
    )

# --- API Logs com Paginação ---
@app.route('/logs_data', methods=['GET'])
def get_logs():
    if not session.get('user'):
        return jsonify({'error': 'Não autorizado'}), 401
    
    if not check_permission('admin'):
        return jsonify({'error': 'Permissão negada'}), 403
    
    # Adicionar parâmetros de paginação
    page = request.args.get('page', 1, type=int)
    limit = request.args.get('limit', 10, type=int)
    offset = (page - 1) * limit
    
    with get_db() as conn:
        cursor = conn.cursor()
        
        # Contar total de logs
        cursor.execute('SELECT COUNT(*) as total FROM logs')
        total = cursor.fetchone()['total']
        
        # Buscar logs com paginação
        cursor.execute('''
            SELECT * FROM logs 
            ORDER BY created_at DESC
            LIMIT ? OFFSET ?
        ''', (limit, offset))
        logs = [dict(row) for row in cursor.fetchall()]
    
    return jsonify({
        'logs': logs,
        'page': page,
        'limit': limit,
        'total': total,
        'has_more': offset + len(logs) < total
    })

@app.route('/logs_busca', methods=['GET'])
def busca_logs():
    if not session.get('user'):
        return jsonify({'error': 'Não autorizado'}), 401
    
    if not check_permission('admin'):
        return jsonify({'error': 'Permissão negada'}), 403
    
    termo = request.args.get('termo', '').strip()
    tipo = request.args.get('tipo', '')
    usuario = request.args.get('usuario', '')
    data_inicio = request.args.get('data_inicio', '')
    data_fim = request.args.get('data_fim', '')
    
    page = request.args.get('page', 1, type=int)
    limit = request.args.get('limit', 20, type=int)
    offset = (page - 1) * limit
    
    with get_db() as conn:
        cursor = conn.cursor()
        
        query = '''
            SELECT * FROM logs 
            WHERE 1=1
        '''
        params = []
        
        if termo:
            query += ' AND (acao LIKE ? OR usuario LIKE ? OR raw LIKE ?)'
            params.extend([f'%{termo}%', f'%{termo}%', f'%{termo}%'])
        
        if tipo:
            query += ' AND acao LIKE ?'
            params.append(f'%{tipo}%')
        
        if usuario:
            query += ' AND usuario = ?'
            params.append(usuario)
        
        if data_inicio:
            query += ' AND data >= ?'
            params.append(data_inicio)
        
        if data_fim:
            query += ' AND data <= ?'
            params.append(data_fim)
        
        # Contar total
        count_query = 'SELECT COUNT(*) as total FROM (' + query + ')'
        cursor.execute(count_query, params)
        total = cursor.fetchone()['total']
        
        # Adicionar ordenação e paginação
        query += ' ORDER BY created_at DESC LIMIT ? OFFSET ?'
        params.extend([limit, offset])
        
        cursor.execute(query, params)
        logs = [dict(row) for row in cursor.fetchall()]
    
    return jsonify({
        'logs': logs,
        'page': page,
        'limit': limit,
        'total': total,
        'has_more': offset + len(logs) < total
    })

# --- API Chat ---
@app.route('/chat/enviar', methods=['POST'])
def chat_enviar():
    if not session.get('user'):
        return jsonify({'error': 'Não autorizado'}), 401
    
    # Permitir que admin e owner enviem mensagens
    if not check_permission('admin'):
        return jsonify({'error': 'Permissão negada. Apenas administradores podem enviar mensagens.'}), 403
    
    data = request.get_json() or {}
    mensagem = data.get('mensagem', '').strip()
    
    if not mensagem:
        return jsonify({'ok': False, 'error': 'Mensagem vazia'}), 400
    
    user = session.get('user')
    user_name = session.get('name', user)
    user_role = session.get('role')
    
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO chat_messages (usuario, nome, role, mensagem, data, hora)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (
            user,
            user_name,
            user_role,
            mensagem,
            datetime.now().strftime("%Y-%m-%d"),
            datetime.now().strftime("%H:%M:%S")
        ))
        
        message_id = cursor.lastrowid
        conn.commit()
        
        # Obter mensagem completa
        cursor.execute('SELECT * FROM chat_messages WHERE id = ?', (message_id,))
        chat_entry = dict(cursor.fetchone())
        
        # Converter lido_por de string JSON para lista
        chat_entry['lido_por'] = json.loads(chat_entry['lido_por'] or '[]')
        
        # Enviar via WebSocket para todos os usuários conectados
        socketio.emit('nova_mensagem', chat_entry)
        
        add_log(user, 'Mensagem no Chat', {
            'mensagem_id': message_id,
            'tamanho': len(mensagem)
        })
        
        return jsonify({'ok': True, 'id': message_id})

@app.route('/chat/mensagens', methods=['GET'])
def chat_mensagens():
    if not session.get('user'):
        return jsonify({'error': 'Não autorizado'}), 401
    
    # Permitir que todos os usuários vejam as mensagens
    # Mas apenas admin/owner podem marcar como lida
    user = session.get('user')
    
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            SELECT * FROM chat_messages 
            ORDER BY created_at DESC 
            LIMIT 100
        ''')
        mensagens = []
        for row in cursor.fetchall():
            msg = dict(row)
            msg['lido_por'] = json.loads(msg['lido_por'] or '[]')
            
            # Marcar como lida pelo usuário atual (apenas para admin/owner)
            if user not in msg['lido_por'] and check_permission('admin'):
                msg['lido_por'].append(user)
                cursor.execute('''
                    UPDATE chat_messages 
                    SET lido_por = ? 
                    WHERE id = ?
                ''', (json.dumps(msg['lido_por']), msg['id']))
            
            mensagens.append(msg)
        
        conn.commit()
    
    return jsonify(mensagens[::-1])  # Inverter para ordem cronológica

@app.route('/chat/mensagens/visualizar', methods=['GET'])
def chat_mensagens_visualizar():
    """Permite que visualizadores vejam as mensagens do chat (somente leitura)"""
    if not session.get('user'):
        return jsonify({'error': 'Não autorizado'}), 401
    
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            SELECT * FROM chat_messages 
            ORDER BY created_at DESC 
            LIMIT 50
        ''')
        mensagens = []
        for row in cursor.fetchall():
            msg = dict(row)
            msg['lido_por'] = json.loads(msg['lido_por'] or '[]')
            mensagens.append(msg)
    
    return jsonify(mensagens[::-1])  # Inverter para ordem cronológica

@app.route('/chat/limpar', methods=['POST'])
def chat_limpar():
    if not session.get('user'):
        return jsonify({'error': 'Não autorizado'}), 401
    
    if not check_permission('owner'):
        return jsonify({'error': 'Permissão negada'}), 403
    
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('DELETE FROM chat_messages')
        conn.commit()
    
    # Notificar via WebSocket
    socketio.emit('chat_limpo')
    
    add_log(session['user'], 'Chat Limpo')
    
    return jsonify({'ok': True})

# --- WebSocket Handlers ---
@socketio.on('connect')
def handle_connect():
    if session.get('user'):
        user = session.get('user')
        user_role = session.get('role')
        
        join_room('admin_chat')
        
        # Notificar que usuário está online
        emit('usuario_online', {
            'usuario': user,
            'nome': session.get('name', user),
            'role': user_role
        }, room='admin_chat', include_self=False)
        
        # Enviar lista de usuários online para o novo usuário
        # (Em produção, você armazenaria isso em memória ou Redis)
        emit('usuarios_online', {
            'usuarios': [{
                'usuario': user,
                'nome': session.get('name', user),
                'role': user_role
            }]
        })

@socketio.on('disconnect')
def handle_disconnect():
    if session.get('user'):
        user = session.get('user')
        leave_room('admin_chat')
        
        # Notificar que usuário está offline
        emit('usuario_offline', {
            'usuario': user
        }, room='admin_chat')

@socketio.on('digitando')
def handle_digitando(data):
    if session.get('user'):
        emit('usuario_digitando', {
            'usuario': session.get('user'),
            'nome': session.get('name', session.get('user'))
        }, room='admin_chat', include_self=False)

@app.errorhandler(Exception)
def handle_exception(e):
    user = session.get('user') or 'Desconhecido'
    add_log(user, 'Exceção Não Tratada', {'error': str(e)})
    return jsonify({'error': 'Internal Server Error'}), 500

# --- Rotas de gerenciamento ---
@app.route('/admin/usuarios', methods=['GET'])
def listar_usuarios():
    if not session.get('user'):
        return jsonify({'error': 'Não autorizado'}), 401
    
    if not check_permission('owner'):
        return jsonify({'error': 'Permissão negada'}), 403
    
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT id, username, role, name, created_at FROM users ORDER BY username')
        usuarios = [dict(row) for row in cursor.fetchall()]
    
    return jsonify(usuarios)

@app.route('/admin/adicionar_usuario', methods=['POST'])
def adicionar_usuario():
    if not session.get('user'):
        return jsonify({'error': 'Não autorizado'}), 401
    
    if not check_permission('owner'):
        return jsonify({'error': 'Permissão negada'}), 403
    
    data = request.get_json() or {}
    username = data.get('username')
    password = data.get('password')
    role = data.get('role', 'spectator')
    name = data.get('name', username)
    
    if not username or not password:
        return jsonify({'ok': False, 'error': 'Usuário e senha são obrigatórios'}), 400
    
    try:
        add_user(username, password, role, name)
        add_log(session['user'], f'Adicionou usuário {username}', {
            'username': username,
            'role': role,
            'name': name
        })
        return jsonify({'ok': True})
    except sqlite3.IntegrityError:
        return jsonify({'ok': False, 'error': 'Usuário já existe'}), 400
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500

# --- Exportação de Logs em CSV ---
def exportar_logs_csv():
    if not session.get('user'):
        return jsonify({'error': 'Não autorizado'}), 401
    
    if not check_permission('admin'):
        return jsonify({'error': 'Permissão negada'}), 403
    
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM logs ORDER BY created_at DESC')
        logs = [dict(row) for row in cursor.fetchall()]
    
    # Criar CSV em memória
    output = StringIO()
    writer = csv.writer(output)
    
    # Cabeçalho
    writer.writerow([
        'ID', 'Data', 'Hora', 'Usuário', 'Cargo', 'Ação', 
        'Detalhes', 'Data Registro'
    ])
    
    # Dados
    for log in logs:
        writer.writerow([
            log['id'], log['data'], log['hora'], log['usuario'],
            log['role'], log['acao'], log['raw'] or '',
            log['created_at']
        ])
    
    output.seek(0)
    
    # Criar resposta com o CSV
    filename = f'logs_{datetime.now().strftime("%Y%m%d_%H%M%S")}.csv'
    
    return send_from_directory(
        directory='',
        path=output.getvalue(),
        as_attachment=True,
        download_name=filename,
        mimetype='text/csv'
    )

# --- Exportação de Logs em JSON ---
def exportar_logs_json():
    if not session.get('user'):
        return jsonify({'error': 'Não autorizado'}), 401
    
    if not check_permission('admin'):
        return jsonify({'error': 'Permissão negada'}), 403
    
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM logs ORDER BY created_at DESC')
        logs = [dict(row) for row in cursor.fetchall()]
    
    # Criar JSON
    logs_data = []
    for log in logs:
        logs_data.append({
            'id': log['id'],
            'data': log['data'],
            'hora': log['hora'],
            'usuario': log['usuario'],
            'role': log['role'],
            'acao': log['acao'],
            'raw': log['raw'],
            'created_at': log['created_at']
        })
    
    # Criar resposta com o JSON
    filename = f'logs_{datetime.now().strftime("%Y%m%d_%H%M%S")}.json'
    response = jsonify(logs_data)
    response.headers['Content-Disposition'] = f'attachment; filename={filename}'
    response.headers['Content-Type'] = 'application/json'
    
    return response

# --- Exportação de Logs em TXT ---
def exportar_logs_txt():
    if not session.get('user'):
        return jsonify({'error': 'Não autorizado'}), 401
    
    if not check_permission('admin'):
        return jsonify({'error': 'Permissão negada'}), 403
    
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM logs ORDER BY created_at DESC')
        logs = [dict(row) for row in cursor.fetchall()]
    
    # Criar TXT formatado
    output = StringIO()
    output.write("=" * 60 + "\n")
    output.write("LOGS DO SISTEMA - TELEMETRIA\n")
    output.write(f"Exportado em: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}\n")
    output.write("=" * 60 + "\n\n")
    
    for i, log in enumerate(logs, 1):
        output.write(f"LOG #{i}\n")
        output.write("-" * 40 + "\n")
        output.write(f"ID: {log['id']}\n")
        output.write(f"Data: {log['data']} {log['hora']}\n")
        output.write(f"Usuário: {log['usuario']} ({log['role']})\n")
        output.write(f"Ação: {log['acao']}\n")
        output.write(f"Detalhes: {log['raw']}\n")
        output.write(f"Registrado em: {log['created_at']}\n")
        output.write("\n")
    
    output.seek(0)
    
    # Criar resposta com o TXT
    filename = f'logs_{datetime.now().strftime("%Y%m%d_%H%M%S")}.txt'
    
    return send_from_directory(
        directory='',
        path=output.getvalue(),
        as_attachment=True,
        download_name=filename,
        mimetype='text/plain'
    )

# --- Inicialização ---
if __name__ == '__main__':
    os.makedirs('pages', exist_ok=True)
    os.makedirs('static/js', exist_ok=True)
    os.makedirs('static/css', exist_ok=True)
    
    # Inicializar banco de dados
    init_db()
    
    print("=" * 50)
    print("🚗 SISTEMA DE TELEMETRIA - Versão 4.0")
    print("=" * 50)
    print("\n📡 Servidor rodando em: http://localhost:8000")
    print("\n👥 USUÁRIOS DISPONÍVEIS:")
    print("-" * 40)
    
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT username, role, name FROM users')
        for user in cursor.fetchall():
            role_icon = "👑" if user['role'] == 'owner' else "🛡️" if user['role'] == 'admin' else "👀"
            print(f"  {role_icon} {user['username']:10} - Cargo: {user['role']:10} - Nome: {user['name']}")
    
    print("\n📊 STATUS DISPONÍVEIS:")
    print("-" * 40)
    print("  🔵 Aberto")
    print("  🟡 Em andamento")
    print("  🟢 Concluído")
    print("  🔴 Cancelado")
    
    print("\n📍 ENDPOINTS PRINCIPAIS:")
    print("-" * 40)
    print("  /                         → Login")
    print("  /index                    → Dashboard principal")
    print("  /mapa                     → Mapa com geolocalização")
    print("  /lista                    → Lista de ocorrências")
    print("  /logs                     → Logs do sistema")
    print("  /chat                     → Chat administrativo")
    print("  /editar_ocorrencia        → Editar ocorrência")
    print("  /atualizar_status         → Atualizar status")
    print("\n⚡ WebSockets ativos:")
    print("  • Atualização em tempo real do chat")
    print("  • Notificação de novas ocorrências")
    print("  • Atualização de status")
    print("\n⚠️  Use Ctrl+C para parar o servidor")
    print("=" * 50)
    
    socketio.run(app, host='0.0.0.0', port=8000, debug=False, allow_unsafe_werkzeug=True)
