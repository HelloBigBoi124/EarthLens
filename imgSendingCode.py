from pystac_client import Client
import mysql.connector
import requests
from PIL import Image
from io import BytesIO

# === Configurações ===
STAC_URL = "https://data.inpe.br/bdc/stac/v1"
COLECAO = "CBERS-4A/WFI"
BANDA = "BAND16"
MAX_IMAGENS = 10 #Quantidade de imagens máximas

# === Conexão à API STAC ===
client = Client.open(STAC_URL)

# === Conexão com Banco XAMPP -> MySQL ===
try: 
    conexao=mysql.connector.connect(
        host="localhost",
        user="root",
        password="",
        database="satelitedata"
    )
    print("Conexão com o banco de dados estabelecida com sucesso!")
    cursor = conexao.cursor()
    try:
        if conexao: 
        
            # Cria tabela caso não exista
            cursor.execute("""
                    CREATE TABLE IF NOT EXISTS imgdata(
                    idimg INT PRIMARY KEY AUTO_INCREMENT,
                    name VARCHAR(255) NOT NULL UNIQUE,
                    capture_date DATE NOT NULL,
                    img LONGBLOB
                );
            """)

            search = client.search(
                collections=[COLECAO],
                datetime="2018-01-01/2025-09-17",
                max_items=MAX_IMAGENS
            )

            print(f"Busca retornou {search.matched()} itens correspondentes")

            count = 0
            items_processed = 0
            for item in search.get_items():

                items_processed += 1
                print(f"\nProcessando item {items_processed}/{search.matched()}: {item.id}")

                asset = item.assets.get(BANDA)
                if not asset:
                    print(f"  ❌ Banda {BANDA} não encontrada neste item")
                    continue

                url = asset.href
                file_name = url.split("/")[-1]
                capture_date = item.datetime.date()

                try:
                    # === Baixa imagem original ===
                    print(f"[{count+1}] Baixando {file_name} ...")
                    response = requests.get(url, timeout=60)
                    if response.status_code != 200:
                        print(f"Erro ao baixar {url}")
                        continue

                    # === Reduz o tamanho da imagem ===
                    img = Image.open(BytesIO(response.content))
                    nova_res = (img.width // 4, img.height // 4)
                    img_resized = img.resize(nova_res, Image.Resampling.LANCZOS)

                    # === Converte para JPEG em memória (reduz muito o peso) ===
                    buffer = BytesIO()
                    img_resized.save(buffer, format="JPEG", quality=75)
                    image_bytes = buffer.getvalue()

                    # === Código para Inserir no MySQL ===
                    cursor.execute("""
                    INSERT INTO imgdata (name, capture_date, img) 
                    VALUES (%s, %s, %s)
                    """, (file_name, capture_date, image_bytes))
                    conexao.commit()

                    print(f"✔ Imagem {file_name} salva no banco com sucesso!")
                    count += 1
                except Exception as commitError:
                    print(f"Erro ao processar {file_name}: {commitError}")
            cursor.close()
            conexao.close()
            print(f"\nProcessamento concluído. {count} imagens salvas no banco.")
            print("Processo concluído e conexão fechada!")        

    except Exception as processError:
        print(f"Erro no processamento: {processError}")

except mysql.connector.Error as connectDBError: 
    print(f"Erro ao conectar ao banco de dados: {connectDBError}")
    conexao = None