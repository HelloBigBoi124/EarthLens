from pystac_client import Client
import mysql.connector
import requests
from PIL import Image
from io import BytesIO
import rasterio
from rasterio.io import MemoryFile
import numpy as np

# === Configurações ===
STAC_URL = "https://data.inpe.br/bdc/stac/v1"
COLECAO = "CB4A-MUX-L4-DN-1"
BANDA = "BAND5"  
MAX_IMAGENS = 100           
BBOX = [-60.0, -23.0, -40.0, -2.0]  

# === Conexão à API STAC ===
client = Client.open(STAC_URL)

# === Conexão MySQL ===
try:
    conexao = mysql.connector.connect(
        host="localhost",
        user="root",
        password="",
        database="satelitedata"
    )
    print("Conexão com o banco de dados estabelecida com sucesso!")
    cursor = conexao.cursor()

    # Cria tabela caso não exista
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS imgdata(
            idimg INT PRIMARY KEY AUTO_INCREMENT,
            name VARCHAR(255) NOT NULL UNIQUE,
            capture_date DATE NOT NULL,
            img LONGBLOB
        );
    """)

    # === Busca imagens CBERS Cerrado ===
    search = client.search(
        collections=[COLECAO],
        datetime="2020-01-01/2025-09-17",
        bbox=BBOX,
        max_items=MAX_IMAGENS
    )

    items = list(search.items())
    print(f"Busca retornou {len(items)} itens")

    count = 0
    items_processed = 0
    for item in items:
        items_processed += 1
        print(f"\nProcessando item {items_processed}/{len(items)}: {item.id}")
        print("Assets disponíveis:", list(item.assets.keys()))

        asset = item.assets.get(BANDA)
        if not asset:
            print(f"Banda {BANDA} não encontrada neste item")
            continue

        url = asset.href
        file_name = url.split("/")[-1]
        capture_date = item.datetime.date()

        try:
            # === Baixa GeoTIFF ===
            print(f"[{count+1}] Baixando {file_name} ...")
            response = requests.get(url, timeout=120)
            if response.status_code != 200:
                print(f"Erro ao baixar {url}")
                continue

            # === Lê GeoTIFF com rasterio ===
            with MemoryFile(response.content) as memfile:
                with memfile.open() as dataset:
                    array = dataset.read(1)  # lê a primeira banda
                    # Normaliza para 0-255
                    array = ((array - array.min()) / (array.max() - array.min()) * 255).astype(np.uint8)
                    img = Image.fromarray(array)
                    img_resized = img.resize((img.width//4, img.height//4), Image.Resampling.LANCZOS)

            # === Salva em JPEG na memória ===
            buffer = BytesIO()
            img_resized.save(buffer, format="JPEG", quality=75)
            image_bytes = buffer.getvalue()

            # === Inserção no MySQL ===
            cursor.execute("""
                INSERT INTO imgdata (name, capture_date, img)
                VALUES (%s, %s, %s)
            """, (file_name, capture_date, image_bytes))
            conexao.commit()

            print(f"Imagem {file_name} salva no banco com sucesso!")
            count += 1

        except Exception as e:
            print(f"Erro ao processar {file_name}: {e}")

    cursor.close()
    conexao.close()
    print(f"\nProcessamento concluído. {count} imagens salvas no banco.")

except mysql.connector.Error as connectDBError:
    print(f"Erro ao conectar ao banco de dados: {connectDBError}")