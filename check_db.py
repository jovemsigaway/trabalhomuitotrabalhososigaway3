import sqlite3
import os

def check_database_status():
    db_file = 'telemetria.db'
    
    if not os.path.exists(db_file):
        print("❌ Banco de dados não encontrado!")
        return
    
    print("=" * 50)
    print("📊 STATUS DO BANCO DE DADOS")
    print("=" * 50)
    
    conn = sqlite3.connect(db_file)
    cursor = conn.cursor()
    
    # Tamanho do banco
    db_size = os.path.getsize(db_file) / (1024 * 1024)  # MB
    print(f"📁 Tamanho do arquivo: {db_size:.2f} MB")
    
    # Contagem de registros
    tabelas = ['users', 'occurrences', 'logs', 'chat_messages']
    
    for tabela in tabelas:
        cursor.execute(f'SELECT COUNT(*) FROM {tabela}')
        count = cursor.fetchone()[0]
        print(f"📈 {tabela:15}: {count:5} registros")
    
    # Última ocorrência
    cursor.execute('SELECT MAX(created_at) FROM occurrences')
    ultima_ocorrencia = cursor.fetchone()[0]
    print(f"🕐 Última ocorrência: {ultima_ocorrencia}")
    
    # Último log
    cursor.execute('SELECT MAX(created_at) FROM logs')
    ultimo_log = cursor.fetchone()[0]
    print(f"📝 Último log: {ultimo_log}")
    
    # Usuários ativos
    cursor.execute('SELECT role, COUNT(*) FROM users GROUP BY role')
    print(f"👥 Distribuição de usuários:")
    for role, count in cursor.fetchall():
        print(f"   • {role:10}: {count}")
    
    conn.close()
    
    print("=" * 50)
    print("✅ Banco de dados funcionando perfeitamente!")

if __name__ == '__main__':
     check_database_status()
